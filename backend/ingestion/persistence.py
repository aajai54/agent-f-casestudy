"""Write records and errors. Every chunk is one transaction."""

import datetime as dt
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Table, and_, func, literal_column, not_, or_, select, true, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError

from ingestion.base import INVALID_CODES, Counts, EntitySpec, Issue
from ingestion.validation import Candidate, validate


@dataclass(frozen=True)
class RunContext:
    batch_id: UUID
    source_file: str
    file_hash: str
    # When this exact file was first attempted; None if this is the first attempt.
    first_attempt: dt.datetime | None
    spec: EntitySpec
    table: Table
    history: Table
    errors: Table
    # column -> existing referenced values
    references: dict[str, set[Any]]


def to_json(value: Any) -> Any:
    """Make a raw record storable as JSONB: exact decimals, no NUL characters."""

    def clean(item: Any) -> Any:
        if isinstance(item, str):
            return item.replace("\x00", "�")
        if isinstance(item, dict):
            return {clean(key): clean(inner) for key, inner in item.items()}
        if isinstance(item, list):
            return [clean(inner) for inner in item]
        return item

    return clean(json.loads(json.dumps(value, default=str)))


def write_error(
    connection: Connection, context: RunContext, candidate: Candidate, issue: Issue
) -> None:
    code, message = issue.code, issue.message
    if context.spec.invalid_code and code in INVALID_CODES:
        code, message = context.spec.invalid_code, f"{code}: {message}"
    _insert_error(
        connection, context, context.source_file, candidate.source.row,
        candidate.business_key, code, message, candidate.source.raw,
    )  # fmt: skip


def _insert_error(
    connection: Connection, context: RunContext, source_file: str, row: int,
    key: str | None, code: str, message: str, raw: Any,
) -> None:  # fmt: skip
    connection.execute(
        context.errors.insert().values(
            batch_id=context.batch_id,
            source_file=source_file,
            source_row=row,
            business_key=key.replace("\x00", "�") if key else None,
            error_code=code,
            error_message=message,
            raw_record=to_json(raw),
        )
    )


def _stored(connection: Connection, context: RunContext, values: dict[str, Any]) -> Any:
    table = context.table
    match = [table.c[name] == values[name] for name in context.spec.key]
    return connection.execute(select(table).where(*match)).mappings().first()


def missing_reference(context: RunContext, values: dict[str, Any]) -> Issue | None:
    for column, existing in context.references.items():
        if values.get(column) is not None and values[column] not in existing:
            table, _ = context.spec.references[column]
            message = f"{column} does not exist in {table}."
            return Issue("REFERENCE_NOT_FOUND", message)
    return None


def _newer_file(context: RunContext):
    """The stored row came from another file first loaded after this one."""
    history = context.history
    return (
        select(literal_column("1"))
        .where(
            history.c.id == context.table.c.batch_id,
            history.c.started_at > context.first_attempt,
            or_(
                history.c.source_file != context.source_file,
                history.c.file_hash != context.file_hash,
            ),
        )
        .correlate(context.table)
        .exists()
    )


def upsert(
    connection: Connection, context: RunContext, values: dict[str, Any], row: int
) -> str:
    """Return inserted, updated, unchanged, newer_kept or precedence_kept.

    Only source columns are compared and updated, so reconciliation results and
    other enrichment survive a re-import. An unchanged row keeps its lineage: that
    is the file its values came from.
    """
    table, spec = context.table, context.spec
    lineage = {
        "batch_id": context.batch_id,
        "source_file": context.source_file,
        "source_row": row,
    }
    statement = insert(table).values(**values, **lineage)
    columns = [name for name in values if name not in spec.key]
    stored = tuple_(*(table.c[name] for name in columns))
    incoming = tuple_(*(statement.excluded[name] for name in columns))
    condition = stored.is_distinct_from(incoming)
    allowed = true()
    if context.first_attempt is not None:
        allowed = not_(_newer_file(context))
    if spec.precedence:
        column, winning, losing = spec.precedence
        if values[column] == losing:
            allowed = and_(allowed, table.c[column] != winning)
        elif values[column] == winning:  # even over a newer file
            allowed = or_(allowed, table.c[column] == losing)
    condition = and_(condition, allowed)
    statement = statement.on_conflict_do_update(
        index_elements=list(spec.key),
        set_={name: statement.excluded[name] for name in (*columns, *lineage)}
        | {"updated_at": func.now()},
        where=condition,
    ).returning(literal_column("(xmax = 0)").label("inserted"))

    result = connection.execute(statement).first()
    if result is not None:
        return "inserted" if result.inserted else "updated"
    match_key = [table.c[name] == values[name] for name in spec.key]
    if spec.precedence:
        column, winning, losing = spec.precedence
        if values[column] == losing:
            kept = select(table.c[column]).where(*match_key)
            if connection.scalar(kept) == winning:
                return "precedence_kept"
    if context.first_attempt is not None:
        newer = select(table).where(*match_key, _newer_file(context))
        current = connection.execute(newer).mappings().first()
        if current and any(current[name] != values[name] for name in columns):
            return "newer_kept"
    return "unchanged"


def _database_issue(exc: IntegrityError | DataError) -> Issue:
    # The driver's detail contains row values, so only names are kept.
    sqlstate = getattr(exc.orig, "sqlstate", None)
    diag = getattr(exc.orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    code = "REFERENCE_NOT_FOUND" if sqlstate == "23503" else "DATABASE_REJECTED"
    return Issue(code, f"Database rejected the row (SQLSTATE {sqlstate}, constraint {constraint}).")


def load_chunk(
    connection: Connection, context: RunContext, candidates: list[Candidate]
) -> Counts:
    counts = Counts()
    spec = context.spec
    for candidate in candidates:
        issues: list[Issue] = []
        outcome = "rejected"
        record = validate(spec, candidate)
        if isinstance(record, Issue):
            issues.append(record)
        else:
            values = {name: getattr(record, name) for name in candidate.values}
            values = {
                name: getattr(value, "value", value) for name, value in values.items()
            }
            if spec.raw_column:
                values[spec.raw_column] = to_json(candidate.source.raw)
            if problem := missing_reference(context, values):
                issues.append(problem)
            else:
                try:
                    with connection.begin_nested():  # savepoint per row
                        stored = _stored(connection, context, values) if spec.compare_stored else None
                        load, replaced = spec.compare_stored(stored, values) if stored else (True, None)
                        if load:
                            outcome = upsert(connection, context, values, candidate.source.row)
                            if replaced and outcome == "updated":
                                # The record that is no longer stored, from its own file.
                                _insert_error(
                                    connection, context, stored["source_file"], stored["source_row"],
                                    candidate.business_key, replaced.code, replaced.message,
                                    {name: stored[name] for name in values},
                                )  # fmt: skip
                                counts.flagged += not spec.warnings(record)
                        else:
                            issues.append(replaced)
                    if load:
                        issues.extend(spec.warnings(record))
                except (IntegrityError, DataError) as exc:
                    issues.append(_database_issue(exc))
        if outcome == "newer_kept":
            message = "A newer file already changed this record; its values were kept."
            issues.append(Issue("WARNING_NEWER_VALUE_KEPT", message))
        if outcome == "precedence_kept":
            column, winning, _ = spec.precedence
            message = f"The stored record has {column} {winning}; its values were kept."
            issues.append(Issue("WARNING_PRECEDENCE_KEPT", message))
        if outcome in ("unchanged", "newer_kept", "precedence_kept"):
            outcome = "skipped"
        setattr(counts, outcome, getattr(counts, outcome) + 1)
        counts.flagged += bool(issues)
        for issue in issues:
            write_error(connection, context, candidate, issue)
    return counts
