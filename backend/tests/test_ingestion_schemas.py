import datetime as dt
from decimal import Decimal

import pytest
from pydantic import ValidationError

from schemas.ingestion import BankTransactionRecord, ForexRateRecord, InvoiceRecord

DAY = dt.date(2026, 1, 31)
INVOICE = {
    "invoice_no": "RE-TEST-1",
    "invoice_date": DAY,
    "currency": "EUR",
    "direction": "receivable",
    "net_amount": Decimal("100.00"),
    "vat_rate_pct": Decimal("19"),
    "vat_amount": Decimal("19.00"),
    "gross_amount": Decimal("119.00"),
    "document_type": "Rechnung",
    "status": "test",
}
RATE = {"rate_date": DAY, "currency": "USD", "rate": Decimal("1.0825")}
TRANSACTION = {
    "external_tx_id": "TEST-1",
    "booking_date": DAY,
    "currency": "EUR",
    "amount": Decimal("119.00"),
    "transaction_type": "debit",
}
ALL = [(InvoiceRecord, INVOICE), (ForexRateRecord, RATE), (BankTransactionRecord, TRANSACTION)]


def assert_rejected(model, data, field):
    with pytest.raises(ValidationError) as error:
        model.model_validate(data)
    assert {e["loc"][0] for e in error.value.errors()} == {field}


@pytest.mark.parametrize(("model", "data"), ALL)
def test_valid_record_is_accepted(model, data):
    record = model.model_validate(data)
    assert all(getattr(record, field) == value for field, value in data.items())


@pytest.mark.parametrize(("model", "data"), ALL)
def test_currency_is_mandatory(model, data):
    without = {k: v for k, v in data.items() if k != "currency"}
    assert_rejected(model, without, "currency")


@pytest.mark.parametrize("currency", ["foo", "", "eur", None])
@pytest.mark.parametrize(("model", "data"), ALL)
def test_unsupported_currency_is_rejected(model, data, currency):
    assert_rejected(model, data | {"currency": currency}, "currency")


@pytest.mark.parametrize(("model", "data"), ALL)
def test_unknown_field_is_reported(model, data):
    assert_rejected(model, data | {"surprise": 1}, "surprise")


@pytest.mark.parametrize("document_type", ["Rechnung", "Gutschrift"])
@pytest.mark.parametrize("vat_rate", ["0", "7", "19", "100"])
def test_valid_invoice_types_and_vat_rates(document_type, vat_rate):
    data = {"document_type": document_type, "vat_rate_pct": vat_rate}
    InvoiceRecord.model_validate(INVOICE | data)


@pytest.mark.parametrize(
    ("field", "value"),
    [("amount", Decimal("-0.01")), ("transaction_type", "in"), ("transaction_type", None), ("document_references", ["x"])],
)
def test_invalid_transaction_value_is_rejected(field, value):
    with pytest.raises(ValidationError) as error:
        BankTransactionRecord.model_validate(TRANSACTION | {field: value})
    assert {e["loc"][0] for e in error.value.errors()} == {field}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("document_type", "nonsense"),
        ("document_type", "rechnung"),
        ("vat_rate_pct", Decimal("-5")),
        ("vat_rate_pct", Decimal("100.01")),
        ("invoice_no", "XX-1"),
        ("invoice_no", "RE-"),
        ("invoice_no", "re-1"),
        ("invoice_no", "RE-1\n"),
        ("invoice_no", "RE-" + "1" * 62),
        ("net_amount", 100.0),
        ("net_amount", True),
        ("net_amount", "1.234,56"),
        ("net_amount", Decimal("0.001")),
        ("net_amount", Decimal("NaN")),
        ("net_amount", Decimal("1000000000000.00")),
        ("invoice_date", 1700000000),
        ("invoice_date", "1700000000"),
        ("invoice_date", dt.datetime(2026, 1, 31, 12)),
        ("status", "  "),
        ("direction", "outgoing"),
        ("direction", None),
        ("net_amount", Decimal("-0.01")),
        ("vat_amount", Decimal("-0.01")),
        ("gross_amount", Decimal("-0.01")),
    ],
)
def test_invalid_invoice_value_is_rejected(field, value):
    assert_rejected(InvoiceRecord, INVOICE | {field: value}, field)


@pytest.mark.parametrize(
    "rate",
    [Decimal("-1"), Decimal("0"), 1.08, Decimal("Infinity"), Decimal("0.0000001")],
)
def test_invalid_fx_rate_is_rejected(rate):
    assert_rejected(ForexRateRecord, RATE | {"rate": rate}, "rate")


def test_fx_rate_direction_is_documented():
    description = ForexRateRecord.model_fields["rate"].description
    assert "USD per 1 EUR" in description


@pytest.mark.parametrize("tx_id", [None, "", "  "])
def test_transaction_id_is_mandatory(tx_id):
    data = TRANSACTION | {"external_tx_id": tx_id}
    assert_rejected(BankTransactionRecord, data, "external_tx_id")


def test_errors_do_not_contain_source_values():
    with pytest.raises(ValidationError) as error:
        InvoiceRecord.model_validate(INVOICE | {"invoice_no": "SECRET"})
    assert "SECRET" not in str(error.value)
