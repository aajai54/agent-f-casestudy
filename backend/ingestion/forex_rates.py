"""Import of fx_rates.csv."""

from ingestion import normalize
from ingestion.base import EntitySpec
from schemas.ingestion import ForexRateRecord

SPEC = EntitySpec(
    table="fx_rates",
    model=ForexRateRecord,
    key=("rate_date", "currency"),
    normalizers={
        "rate_date": normalize.date,
        "currency": normalize.text,
        # Assumption: decimal point. A decimal comma is rejected, not guessed.
        "rate": normalize.plain_decimal,
    },
)
