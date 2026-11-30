"""Read source files into records keyed by database column.

Unknown or missing headers fail the whole file: a changed export format must be
looked at instead of being loaded with data missing.
"""

import csv
import io
import json
import re
from decimal import Decimal
from typing import Any

from ingestion.base import ImportFileError, SourceRecord

DELIMITERS = ("\t", ";", ",")
JSON_TOP_LEVEL = {"account_iban", "currency", "transactions"}

# Order matters. UTF-8 is strict, so other files fail it. cp1252 rejects only five
# bytes and latin-1 none, so either would turn UTF-8 umlauts into garbage.
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
UTF8_GERMAN = re.compile("|".join("äöüÄÖÜß€").encode("utf-8"))


def detect_encoding(content: bytes) -> str:
    """Return the first supported encoding that can read the whole file."""
    for encoding in ENCODINGS:
        try:
            content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding != "utf-8-sig" and UTF8_GERMAN.search(content):
            raise ImportFileError(
                "MIXED_ENCODING",
                "File mixes UTF-8 with another encoding, so its text cannot be "
                "read reliably. Export it again.",
            )
        return encoding
    raise AssertionError("latin-1 decodes any bytes")


def _decode(content: bytes, encoding: str) -> str:
    try:
        return content.decode(encoding)
    except UnicodeDecodeError:
        raise ImportFileError(
            "INVALID_ENCODING",
            f"File is not valid {encoding}. Check it or use --encoding auto.",
        ) from None


def read_csv(content: bytes, mapping: dict[str, str], encoding: str) -> list[SourceRecord]:
    decoded = _decode(content, encoding)
    header_line = decoded.split("\n", 1)[0]
    delimiter = max(DELIMITERS, key=header_line.count)
    reader = csv.reader(io.StringIO(decoded, newline=""), delimiter=delimiter, strict=True)
    try:
        rows = list(reader)
    except csv.Error:
        raise ImportFileError("INVALID_CSV", f"Malformed CSV near line {reader.line_num}.") from None
    if not rows:
        raise ImportFileError("EMPTY_FILE", "File has no header row.")

    headers = [header.strip() for header in rows[0]]
    if sorted(headers) != sorted(mapping):
        missing = sorted(set(mapping) - set(headers))
        unknown = len(set(headers) - set(mapping))
        raise ImportFileError(
            "HEADER_MISMATCH",
            f"Missing headers: {missing}; unknown headers: {unknown}; "
            f"duplicate headers: {len(headers) - len(set(headers))}.",
        )

    records = []
    # Row 1 is the header, so numbers match what a spreadsheet shows.
    for number, cells in enumerate(rows[1:], start=2):
        if not cells:
            continue  # blank line
        if len(cells) != len(headers):
            error = f"Expected {len(headers)} columns, found {len(cells)}."
            records.append(SourceRecord(number, {}, cells, error))
            continue
        raw = dict(zip(headers, cells, strict=True))
        values = {column: raw[header] for header, column in mapping.items()}
        records.append(SourceRecord(number, values, raw))
    return records


def _reject_constant(name: str) -> Any:
    raise ValueError(f"{name} is not allowed")


def read_transactions_json(
    content: bytes, mapping: dict[str, str], encoding: str
) -> list[SourceRecord]:
    try:
        document = json.loads(
            _decode(content, encoding),
            parse_float=Decimal,
            parse_constant=_reject_constant,
        )
    except (ValueError, RecursionError):
        raise ImportFileError("INVALID_JSON", "File is not valid JSON.") from None
    if not isinstance(document, dict) or set(document) != JSON_TOP_LEVEL:
        raise ImportFileError(
            "HEADER_MISMATCH", f"Top level must contain exactly {sorted(JSON_TOP_LEVEL)}."
        )
    transactions = document["transactions"]
    if not isinstance(transactions, list):
        raise ImportFileError("HEADER_MISMATCH", "'transactions' must be a list.")

    account = {"account_iban": document["account_iban"], "account_currency": document["currency"]}
    records = []
    for position, item in enumerate(transactions, start=1):
        raw = {**account, "transaction": item}
        if not isinstance(item, dict):
            records.append(SourceRecord(position, {}, raw, "Transaction is not an object."))
        elif unknown := set(item) - set(mapping):
            error = f"Transaction has {len(unknown)} unknown fields."
            records.append(SourceRecord(position, {}, raw, error))
        else:
            # An absent key is a missing value; the schema decides if that is valid.
            values = {column: item.get(key) for key, column in mapping.items()}
            records.append(SourceRecord(position, values, raw))
    return records
