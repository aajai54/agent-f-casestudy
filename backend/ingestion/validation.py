"""Normalization, in-file duplicate handling and schema validation. No database."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from ingestion.base import EntitySpec, Issue, SourceRecord


@dataclass(frozen=True)
class Candidate:
    source: SourceRecord
    values: dict[str, Any]
    errors: dict[str, str]
    key: tuple[Any, ...] | None

    @property
    def business_key(self) -> str | None:
        return "|".join(str(part) for part in self.key) if self.key else None


@dataclass(frozen=True)
class Plan:
    to_load: list[Candidate]
    repeats: list[Candidate]
    rejected: list[tuple[Candidate, Issue]]


def normalize(spec: EntitySpec, source: SourceRecord) -> Candidate:
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for column, value in source.values.items():
        try:
            values[column] = spec.normalizers[column](value)
        except ValueError as exc:
            errors[column] = str(exc)
    if spec.derive and not source.error:
        spec.derive(values, errors)
    key = tuple(values.get(column) for column in spec.key)
    return Candidate(source, values, errors, None if None in key else key)


def build_plan(spec: EntitySpec, sources: Iterable[SourceRecord]) -> Plan:
    """Reduce the file to one candidate per key, so that chunks never overlap.

    The spec's resolve function decides between rows with the same key. Without one,
    the last row wins, even if it turns out to be invalid: loading another row would
    store a value the file itself has replaced.
    """
    plan = Plan([], [], [])
    winners: dict[tuple[Any, ...], Candidate] = {}
    keyed: list[Candidate] = []
    for source in sources:
        candidate = normalize(spec, source)
        if source.error:
            plan.rejected.append((candidate, Issue("MALFORMED_ROW", source.error)))
        elif candidate.key is None:
            plan.rejected.append((candidate, _validation_issue(spec, candidate)))
        else:
            keyed.append(candidate)
            winners[candidate.key] = candidate

    if spec.resolve:
        groups: dict[tuple[Any, ...], list[Candidate]] = {}
        for candidate in keyed:
            groups.setdefault(candidate.key, []).append(candidate)
        for group in groups.values():
            winner, losers = (group[0], []) if len(group) == 1 else spec.resolve(group)
            if winner is not None:
                plan.to_load.append(winner)
            plan.rejected.extend(losers)
        return plan

    for candidate in keyed:
        winner = winners[candidate.key]
        if candidate is winner:
            plan.to_load.append(candidate)
        # Compared raw if anything failed to parse: unparsed fields have no value.
        elif candidate.source.values == winner.source.values or (
            not candidate.errors
            and not winner.errors
            and candidate.values == winner.values
        ):
            plan.repeats.append(candidate)
        else:
            message = f"Replaced by row {winner.source.row} with the same key."
            plan.rejected.append((candidate, Issue("SUPERSEDED_IN_FILE", message)))
    return plan


def validate(spec: EntitySpec, candidate: Candidate) -> BaseModel | Issue:
    if candidate.errors:
        return _validation_issue(spec, candidate)
    try:
        return spec.model.model_validate(candidate.values)
    except ValidationError:
        return _validation_issue(spec, candidate)


def _validation_issue(spec: EntitySpec, candidate: Candidate) -> Issue:
    """Report every problem of a row at once, without repeating any value."""
    problems = dict(candidate.errors)
    try:
        spec.model.model_validate(candidate.values)
    except ValidationError as exc:
        for error in exc.errors(include_input=False, include_url=False):
            column = str(error["loc"][0])
            problems.setdefault(column, error["msg"])
    message = "; ".join(f"{column}: {text}" for column, text in sorted(problems.items()))
    return Issue("VALIDATION_ERROR", message or "Missing key.")
