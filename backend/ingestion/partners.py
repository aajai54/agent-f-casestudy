"""Import of partners.csv (customers and suppliers)."""

from ingestion import normalize
from ingestion.base import EntitySpec
from schemas.ingestion import PartnerRecord

SPEC = EntitySpec(
    table="partners",
    model=PartnerRecord,
    key=("partner_no",),
    normalizers={
        "partner_no": normalize.text,
        "name": normalize.text,
        "partner_type": normalize.text,
        "country": normalize.text,
        "vat_id": normalize.text,
        "iban": normalize.text,
        "email": normalize.text,
        "contact_person": normalize.text,
        "city": normalize.text,
        "created_date": normalize.date,
    },
)
