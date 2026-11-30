"""Command-line entry point for source-data imports.

    docker exec app_backend python cli.py export
    docker exec app_backend python cli.py export --file partners.csv

Exit codes: 0 success or duplicate, 1 rows rejected, 2 failed or not started.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from database.connection import DatabaseConfigurationError, get_engine, get_settings
from ingestion.readers import ENCODINGS
from ingestion.runner import (
    MAX_WORKERS,
    FileResult,
    ImportRequestError,
    recover,
    resolve_files,
    run_imports,
)

# Source header -> database column, one dictionary per source file.
PARTNERS_MAPPING = {
    "partner_no": "partner_no",
    "name": "name",
    "type": "partner_type",
    "country": "country",
    "vat_id": "vat_id",
    "iban": "iban",
    "email": "email",
    "contact_person": "contact_person",
    "city": "city",
    "created": "created_date",
}
FX_RATES_MAPPING = {
    "date": "rate_date",
    "currency": "currency",
    "rate": "rate",
}
CHART_OF_ACCOUNTS_MAPPING = {
    "account": "account_code",
    "name": "name",
    "type": "account_type",
}
# Also used for invoices_delta_[DATE].csv.
INVOICES_MAPPING = {
    "Rechnungsnr": "invoice_no",
    "Partnernr": "partner_no",
    "Datum": "invoice_date",
    "Faellig": "due_date",
    "Waehrung": "currency",
    "Netto": "net_amount",
    "USt-Satz": "vat_rate_pct",
    "USt": "vat_amount",
    "Brutto": "gross_amount",
    "Art": "document_type",
    "Beschreibung": "description",
    "Status": "status",
}
# Keys of each item in "transactions".
BANK_TRANSACTIONS_MAPPING = {
    "id": "external_tx_id",
    "booking_date": "booking_date",
    "value_date": "value_date",
    "amount": "amount",
    "currency": "currency",
    "counterparty_name": "counterparty_name",
    "counterparty_iban": "counterparty_iban",
    "reference": "remittance_info",
}
MAPPINGS = {
    "partners": PARTNERS_MAPPING,
    "fx_rates": FX_RATES_MAPPING,
    "chart_of_accounts": CHART_OF_ACCOUNTS_MAPPING,
    "invoices": INVOICES_MAPPING,
    "bank_transactions": BANK_TRANSACTIONS_MAPPING,
}


def _workers(value: str) -> int:
    number = int(value)
    if not 1 <= number <= MAX_WORKERS:
        raise argparse.ArgumentTypeError(f"must be between 1 and {MAX_WORKERS}")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py", description="Accounting Migration Engine"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="import the source export files")
    selection = export.add_mutually_exclusive_group()
    selection.add_argument("--file", metavar="FILENAME", help="import only this file")
    selection.add_argument(
        "--all", action="store_true", help="import all files in order (default)"
    )
    export.add_argument(
        "--workers", type=_workers, default=4, help="parallel workers (default: 4)"
    )
    export.add_argument(
        "--encoding",
        choices=("auto", *ENCODINGS),
        default="auto",
        help="file encoding; the default detects it for each file",
    )
    commands.add_parser("recover", help="mark runs interrupted by a crash as FAILED")
    return parser


def _report(result: FileResult) -> None:
    counts = result.counts
    print(f"{result.filename}: {result.status}")
    if result.status != "DUPLICATE":
        print(
            f"  read {result.read}, inserted {counts.inserted}, updated {counts.updated}, "
            f"skipped {counts.skipped}, rejected {counts.rejected}, flagged {counts.flagged}"
        )
    print(f"  {result.message}", flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    exit_code = 0
    print(f"Using database schema: {get_settings().db_schema}")
    try:
        if args.command == "recover":
            count = recover(get_engine(), get_settings().db_schema)
            print(f"Interrupted runs marked FAILED: {count}")
            return 0
        paths = resolve_files(Path(os.environ.get("EXPORT_DIR", "/export")), args.file)
        results = run_imports(
            get_engine(),
            get_settings().db_schema,
            paths,
            MAPPINGS,
            args.workers,
            args.encoding,
        )
        for result in results:
            _report(result)
            codes = {"COMPLETED_WITH_ERRORS": 1, "FAILED": 2}
            exit_code = max(exit_code, codes.get(result.status, 0))
    except (ImportRequestError, DatabaseConfigurationError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:  # the text may contain connection or row data
        print(f"Error: database problem ({type(exc).__name__}).", file=sys.stderr)
        return 2
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
