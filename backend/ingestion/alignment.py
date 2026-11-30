"""Check that mapping, Pydantic schema and SQL table agree before loading."""

from typing import Any

from annotated_types import MaxLen
from pydantic import BaseModel
from pydantic.fields import FieldInfo
from pydantic.types import StringConstraints
from sqlalchemy import Numeric, String, Table

from ingestion.base import EntitySpec, ImportFileError

# Written by the importer or the database, never by the source.
MANAGED = {"id", "batch_id", "source_file", "source_row", "created_at", "updated_at"}


def _find(value: Any, attribute: str) -> Any:
    """Find a constraint anywhere in a field's (possibly nested) annotation."""
    if isinstance(value, (StringConstraints, MaxLen)) or hasattr(value, attribute):
        found = getattr(value, attribute, None)
        if isinstance(found, int):
            return found
    nested = [*getattr(value, "__metadata__", ()), *getattr(value, "__args__", ())]
    if isinstance(value, FieldInfo):
        nested = [*value.metadata, value.annotation]
    elif hasattr(value, "metadata") and isinstance(value.metadata, (list, tuple)):
        nested += value.metadata
    for item in nested:
        if (found := _find(item, attribute)) is not None:
            return found
    return None


def mismatches(spec: EntitySpec, mapping: dict[str, str], table: Table) -> list[str]:
    model: type[BaseModel] = spec.model
    fields = model.model_fields
    problems = [
        f"mapped column {name} is missing from the {place}"
        for name in mapping.values()
        for place, names in (
            ("table", set(table.columns.keys())),
            ("schema", set(fields)),
            ("normalizers", set(spec.normalizers)),
        )
        if name not in names
    ]
    problems += [
        f"column {name} is missing from the table"
        for name in {*fields, "batch_id", "source_file", "source_row", "updated_at"}
        if name not in table.columns
    ]
    for column in table.columns:
        if column.name in MANAGED:
            continue
        field = fields.get(column.name)
        if field is None:
            if not column.nullable and column.server_default is None:
                problems.append(f"required column {column.name} is missing from the schema")
            continue
        if not column.nullable and column.server_default is None and not field.is_required():
            problems.append(f"{column.name} is required in SQL but optional in the schema")
        if isinstance(column.type, Numeric):
            digits = (_find(field, "max_digits"), _find(field, "decimal_places"))
            if digits != (column.type.precision, column.type.scale):
                problems.append(f"{column.name} precision differs")
        elif isinstance(column.type, String) and column.type.length:
            limit = _find(field, "max_length")
            options = getattr(field.annotation, "__members__", None)
            if options:
                limit = max(len(str(option.value)) for option in options.values())
            if limit is None or limit > column.type.length:
                problems.append(f"{column.name} may exceed its SQL length")
    return sorted(set(problems))


def check(spec: EntitySpec, mapping: dict[str, str], table: Table) -> None:
    if problems := mismatches(spec, mapping, table):
        raise ImportFileError(
            "SCHEMA_MISMATCH", f"{spec.table}: " + "; ".join(problems)
        )
