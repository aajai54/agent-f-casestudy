"""Shared types for the import pipeline."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

Normalizer = Callable[[Any], Any]
INVALID_CODES = (
    "VALIDATION_ERROR",
    "MALFORMED_ROW",
    "REFERENCE_NOT_FOUND",
    "DATABASE_REJECTED",
)


class ImportFileError(Exception):
    """The whole file cannot be imported. The message must not contain row data."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SourceRecord:
    """One source row. A malformed row carries the reason in `error`."""

    row: int
    values: dict[str, Any]
    raw: Any
    error: str | None = None


@dataclass(frozen=True)
class Issue:
    """An import_errors entry. Warnings do not stop the row from loading."""

    code: str
    message: str


@dataclass(frozen=True)
class EntitySpec:
    table: str
    model: type[BaseModel]
    key: tuple[str, ...]
    normalizers: dict[str, Normalizer]
    # column -> (referenced table, referenced column)
    references: dict[str, tuple[str, str]] = field(default_factory=dict)
    warnings: Callable[[Any], list[Issue]] = lambda record: []
    # (column, winning value, losing value): a record with the winning value is
    # never replaced by one with the losing value, whatever their order.
    precedence: tuple[str, str, str] | None = None
    # Adds derived columns to the normalized values; problems go to the errors.
    derive: Callable[[dict[str, Any], dict[str, str]], None] | None = None
    # Decides between rows of one file with the same key: the row to load, if any, and
    # the others with the reason. Without it, the last row wins.
    resolve: Callable[[list[Any]], tuple[Any, list[tuple[Any, Issue]]]] | None = None
    # Compares a stored record with a changed incoming one. Returns whether to load the
    # incoming one, and the issue to record for the one that is not kept.
    compare_stored: Callable[[Any, dict[str, Any]], tuple[bool, Issue | None]] | None = None
    # Replaces the codes in INVALID_CODES, which then start the message instead.
    invalid_code: str | None = None
    # Column that stores the raw source record, if the table has one.
    raw_column: str | None = None


@dataclass
class Counts:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    rejected: int = 0
    flagged: int = 0

    def add(self, other: "Counts") -> None:
        for name, value in vars(other).items():
            setattr(self, name, getattr(self, name) + value)
