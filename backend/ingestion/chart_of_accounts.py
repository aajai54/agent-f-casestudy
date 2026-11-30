"""Import of chart_of_accounts.csv."""

from ingestion import normalize
from ingestion.base import EntitySpec
from schemas.ingestion import ChartOfAccountRecord

SPEC = EntitySpec(
    table="chart_of_accounts",
    model=ChartOfAccountRecord,
    key=("account_code",),
    normalizers={
        "account_code": normalize.text,
        "name": normalize.text,
        "account_type": normalize.text,
    },
)
