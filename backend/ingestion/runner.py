"""Coordinates source-file imports: duplicate check, history and parallel loading."""

import datetime as dt
import hashlib
import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, MetaData, Table, func, select, text

from ingestion import alignment, bank_transactions, chart_of_accounts, forex_rates, invoices, partners
from ingestion.base import Counts, EntitySpec, ImportFileError
from ingestion.persistence import RunContext, load_chunk, write_error
from ingestion.readers import detect_encoding, read_csv, read_transactions_json
from ingestion.validation import Plan, build_plan

# Dependency order: referenced data is imported before the rows that use it.
DEFAULT_IMPORT_ORDER = (
    "partners.csv",
    "fx_rates.csv",
    "chart_of_accounts.csv",
    "invoices.csv",
    "bank_transactions.json",
)
SPECS = {
    "partners.csv": partners.SPEC,
    "fx_rates.csv": forex_rates.SPEC,
    "chart_of_accounts.csv": chart_of_accounts.SPEC,
    "invoices.csv": invoices.SPEC,
    "bank_transactions.json": bank_transactions.SPEC,
}
DELTA_NAME = re.compile(r"invoices_delta_(\d{4}-\d{2}-\d{2})\.csv", re.ASCII)
IMPORT_LOCK = 7_215_304_118  # arbitrary; only one importer may run at a time
CHUNK_SIZE = 250
MAX_WORKERS = 8


class ImportRequestError(Exception):
    """The request cannot be carried out; nothing was imported."""


@dataclass
class FileResult:
    filename: str
    status: str  # an import_history status, or DUPLICATE
    read: int = 0
    counts: Counts = field(default_factory=Counts)
    message: str = ""


@dataclass(frozen=True)
class Tables:
    by_name: dict[str, Table]

    def __getitem__(self, name: str) -> Table:
        return self.by_name[name]


def spec_for(filename: str) -> EntitySpec:
    if DELTA_NAME.fullmatch(filename):
        return invoices.SPEC
    try:
        return SPECS[filename]
    except KeyError:
        raise ImportRequestError(
            f"Unsupported file. Supported: {', '.join(DEFAULT_IMPORT_ORDER)}, "
            "invoices_delta_YYYY-MM-DD.csv."
        ) from None


def resolve_files(directory: Path, filename: str | None) -> list[Path]:
    """Check every requested file before anything is imported."""
    names = DEFAULT_IMPORT_ORDER if filename is None else (filename,)
    for name in names:
        spec_for(name)  # also rejects paths: only plain known names match
    paths = [directory / name for name in names]
    if missing := [path.name for path in paths if not path.is_file()]:
        raise ImportRequestError(f"Not found in {directory}: {', '.join(missing)}.")
    return paths


def load_tables(engine: Engine, schema: str) -> Tables:
    names = [*{spec.table for spec in SPECS.values()}, "import_history", "import_errors"]
    metadata = MetaData()
    with engine.connect() as connection:
        existing = set(engine.dialect.get_table_names(connection, schema=schema))
        if missing := sorted(set(names) - existing):
            raise ImportRequestError(f"Tables missing from the database: {', '.join(missing)}.")
        tables = Tables(
            {name: Table(name, metadata, schema=schema, autoload_with=connection) for name in names}
        )
    if "records_rejected" not in tables["import_history"].c:
        raise ImportRequestError(
            "The database schema is outdated. Recreate it with database/init.sql."
        )
    return tables


@contextmanager
def import_lock(engine: Engine) -> Iterator[None]:
    """Hold a database lock for the import. PostgreSQL frees it if we crash."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        if not connection.scalar(select(func.pg_try_advisory_lock(IMPORT_LOCK))):
            raise ImportRequestError("Another import is running.")
        try:
            yield
        finally:
            connection.execute(select(func.pg_advisory_unlock(IMPORT_LOCK)))


def recover(engine: Engine, schema: str) -> int:
    """Mark runs left RUNNING by a crash as FAILED. Returns how many there were."""
    history = load_tables(engine, schema)["import_history"]
    with import_lock(engine), engine.begin() as connection:
        result = connection.execute(
            history.update()
            .where(history.c.status == "RUNNING")
            .values(
                status="FAILED",
                completed_at=func.now(),
                summary="Marked FAILED by recover: the import process ended unexpectedly. "
                "Counts are unknown; rows already committed remain loaded.",
            )
        )
        return result.rowcount


def run_imports(
    engine: Engine,
    schema: str,
    paths: list[Path],
    mappings: dict[str, dict[str, str]],
    workers: int = 4,
    encoding: str = "auto",
) -> Iterator[FileResult]:
    """Import files in order, stopping at the first one that fails."""
    tables = load_tables(engine, schema)
    with import_lock(engine):
        for path in paths:
            result = _import_file(engine, tables, path, mappings, workers, encoding)
            yield result
            if result.status == "FAILED":
                return


def _import_file(
    engine: Engine,
    tables: Tables,
    path: Path,
    mappings: dict[str, dict[str, str]],
    workers: int,
    encoding: str,
) -> FileResult:
    spec = spec_for(path.name)
    mapping = mappings[spec.table]
    history = tables["import_history"]
    try:
        content = path.read_bytes()  # hash and import exactly the same bytes
    except OSError as exc:
        raise ImportRequestError(f"Cannot read {path.name}: {type(exc).__name__}.") from None
    file_hash = hashlib.sha256(content).hexdigest()

    with engine.begin() as connection:
        previous = connection.execute(
            select(history.c.batch_name, history.c.status, history.c.started_at)
            .where(history.c.source_file == path.name, history.c.file_hash == file_hash)
            .order_by(history.c.started_at)
        ).all()
        for run in previous:
            if run.status in ("RUNNING", "COMPLETED"):
                hint = (
                    " If no import is active, run 'cli.py recover'."
                    if run.status == "RUNNING"
                    else ""
                )
                message = f"Same file and hash as {run.batch_name} ({run.status}).{hint}"
                return FileResult(path.name, "DUPLICATE", message=message)
        if not previous:
            _check_delta_order(connection, history, path.name)
        batch_id = _start_run(connection, history, path, file_hash)

    result = FileResult(path.name, "RUNNING")
    try:
        context = RunContext(
            batch_id=batch_id,
            source_file=path.name,
            file_hash=file_hash,
            first_attempt=previous[0].started_at if previous else None,
            spec=spec,
            table=tables[spec.table],
            history=history,
            errors=tables["import_errors"],
            references=_load_references(engine, tables, spec),
        )
        alignment.check(spec, mapping, tables[spec.table])
        reader = read_transactions_json if path.suffix == ".json" else read_csv
        if encoding == "auto":
            encoding = detect_encoding(content)
        records = reader(content, mapping, encoding)
        result.read = len(records)
        _load(engine, context, build_plan(spec, records), workers, result.counts)
        result.status = "COMPLETED_WITH_ERRORS" if result.counts.rejected else "COMPLETED"
        result.message = f"All records processed. Encoding: {encoding}."
        if encoding == "latin-1":
            result.message += " Check special characters: latin-1 accepts any byte."
    except BaseException as exc:
        result.status = "FAILED"
        if isinstance(exc, ImportFileError):
            code, reason = exc.code, str(exc)
        else:  # exception text may contain row data
            code, reason = "UNEXPECTED_ERROR", f"Unexpected {type(exc).__name__}."
        result.message = f"{reason} Rows counted as inserted or updated remain loaded."
        _finish_run(engine, tables, batch_id, result, code)
        if not isinstance(exc, Exception):
            raise
        return result
    _finish_run(engine, tables, batch_id, result)
    return result


def _check_delta_order(connection: Connection, history: Table, filename: str) -> None:
    """A delta needs the base file, and must not follow a later delta."""
    loaded = connection.scalars(
        select(history.c.source_file)
        .where(history.c.status.in_(("COMPLETED", "COMPLETED_WITH_ERRORS")))
        .distinct()
    ).all()
    if match := DELTA_NAME.fullmatch(filename):
        if "invoices.csv" not in loaded:
            raise ImportRequestError("Import invoices.csv before a delta file.")
        dates = [m.group(1) for name in loaded if (m := DELTA_NAME.fullmatch(name))]
        if any(date > match.group(1) for date in dates):
            raise ImportRequestError("A delta with a later date is already loaded.")


def _start_run(connection: Connection, history: Table, path: Path, file_hash: str) -> UUID:
    batch_id = uuid4()
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S%fZ")
    connection.execute(
        history.insert().values(
            id=batch_id,
            batch_name=f"{path.stem}_{stamp}",
            source_file=path.name,
            file_hash=file_hash,
            source_format=path.suffix.removeprefix("."),
            status="RUNNING",
            started_at=func.clock_timestamp(),
        )
    )
    return batch_id


def _finish_run(
    engine: Engine,
    tables: Tables,
    batch_id: UUID,
    result: FileResult,
    error_code: str | None = None,
) -> None:
    history, counts = tables["import_history"], result.counts
    with engine.begin() as connection:
        connection.execute(
            history.update()
            .where(history.c.id == batch_id)
            .values(
                status=result.status,
                completed_at=func.clock_timestamp(),
                records_read=result.read,
                records_loaded=counts.inserted + counts.updated,
                records_inserted=counts.inserted,
                records_updated=counts.updated,
                records_skipped=counts.skipped,
                records_rejected=counts.rejected,
                records_flagged=counts.flagged,
                summary=result.message,
            )
        )
        if error_code:
            connection.execute(
                tables["import_errors"].insert().values(
                    batch_id=batch_id,
                    source_file=result.filename,
                    error_code=error_code,
                    error_message=result.message,
                )
            )


def _load_references(engine: Engine, tables: Tables, spec: EntitySpec) -> dict[str, set[Any]]:
    # The import lock keeps this snapshot valid; SQL foreign keys remain the backstop.
    with engine.connect() as connection:
        return {
            column: set(connection.scalars(select(tables[table].c[target])))
            for column, (table, target) in spec.references.items()
        }


def _load(
    engine: Engine, context: RunContext, plan: Plan, workers: int, counts: Counts
) -> None:
    """Load chunks in parallel, adding to `counts` only what was committed.

    Keys are unique across the plan, so workers never touch the same record.
    """
    with engine.begin() as connection:
        for candidate, issue in plan.rejected:
            write_error(connection, context, candidate, issue)
    counts.add(
        Counts(
            rejected=len(plan.rejected),
            flagged=len(plan.rejected),
            skipped=len(plan.repeats),
        )
    )

    def work(chunk) -> Counts:
        with engine.begin() as connection:
            return load_chunk(connection, context, chunk)

    chunks = [
        plan.to_load[start : start + CHUNK_SIZE]
        for start in range(0, len(plan.to_load), CHUNK_SIZE)
    ]
    failure: BaseException | None = None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, chunk) for chunk in chunks]
        for future in as_completed(futures):
            if future.cancelled():
                continue
            if (error := future.exception()) is None:
                counts.add(future.result())
            elif failure is None:
                failure = error
                for pending in futures:
                    pending.cancel()
    if failure:
        raise failure
