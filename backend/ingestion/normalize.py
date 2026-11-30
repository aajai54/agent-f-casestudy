"""Source-format conversion. Messages never repeat the offending value.

Assumption until the exports can be inspected: dates are YYYY-MM-DD or DD.MM.YYYY,
which cannot be confused with each other. Anything else is rejected, not guessed.
"""

import datetime as dt
import re
from decimal import Decimal
from typing import Any

ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})", re.ASCII)
GERMAN_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})", re.ASCII)
GERMAN_NUMBER = re.compile(r"-?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?", re.ASCII)
PLAIN_NUMBER = re.compile(r"-?\d+(\.\d+)?", re.ASCII)


def text(value: Any) -> str | None:
    """Trim; an empty value is missing. JSON integers are kept as their digits."""
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError("must be text")
    return value.strip() or None


def date(value: Any) -> dt.date | None:
    value = text(value)
    if value is None:
        return None
    if match := ISO_DATE.fullmatch(value):
        year, month, day = match.groups()
    elif match := GERMAN_DATE.fullmatch(value):
        day, month, year = match.groups()
    else:
        raise ValueError("date must be YYYY-MM-DD or DD.MM.YYYY")
    try:
        return dt.date(int(year), int(month), int(day))
    except ValueError:
        raise ValueError("date does not exist") from None


def german_decimal(value: Any) -> Decimal | None:
    """1.234,56 -> 1234.56. A dot is only ever a thousands separator."""
    value = text(value)
    if value is None:
        return None
    if not GERMAN_NUMBER.fullmatch(value):
        raise ValueError("number must use the German format, e.g. 1.234,56")
    return Decimal(value.replace(".", "").replace(",", "."))


def plain_decimal(value: Any) -> Decimal | None:
    """1234.56, as text or as a JSON number (read as Decimal, never as float)."""
    if isinstance(value, Decimal):
        return value
    value = text(value)
    if value is None:
        return None
    if not PLAIN_NUMBER.fullmatch(value):
        raise ValueError("number must use a decimal point and no separators")
    return Decimal(value)
