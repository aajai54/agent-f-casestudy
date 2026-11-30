"""Reporting views against real PostgreSQL. All data here is made up."""

import datetime as dt
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from database import connection
from ingestion.bank_transactions import extract_references

pytestmark = pytest.mark.skipif(
    "TEST_POSTGRES_HOST" not in os.environ, reason="TEST_POSTGRES_* is not set"
)

KPI_FILE = Path(connection.__file__).parent / "dashboard_kpis.sql"
KPIS = dict(re.findall(r"-- name: (\w+)\n(.*?;)", KPI_FILE.read_text(encoding="utf-8"), re.DOTALL))
YEAR = {
    "date_from": dt.date(2026, 1, 1),
    "date_until": dt.date(2026, 12, 31),
    "reporting_date": dt.date(2026, 12, 31),
}


def sql(statement, **params):
    with connection.get_engine().begin() as c:
        result = c.execute(text(statement), params)
        return [dict(row) for row in result.mappings()] if result.returns_rows else None


@pytest.fixture(autouse=True)
def partners(isolated_database):
    for number, kind in (("K1", "customer"), ("L1", "supplier")):
        sql(
            "INSERT INTO partners (partner_no, name, partner_type, source_file, source_row) "
            "VALUES (:n, 'Test', :k, 'f', 2)",
            n=number,
            k=kind,
        )


def invoice(number, gross, currency="EUR", day="2026-01-10", due="2026-01-31", partner=None, kind=None):
    if partner is None:
        partner = "K1" if number.startswith("RE") else "L1"
    sql(
        "INSERT INTO invoices (invoice_no, partner_no, invoice_date, due_date, currency, net_amount, "
        "vat_rate_pct, vat_amount, gross_amount, document_type, status, source_file, source_row, direction) "
        "VALUES (:n, NULLIF(:p, ''), :d, :due, :c, :g, 0, 0, :g, :k, 'open', 'f', 2, :direction)",
        n=number, p=partner, d=day, due=due, c=currency, g=abs(Decimal(str(gross))),
        direction="payable" if number.startswith("ER") or kind == "Gutschrift" or Decimal(str(gross)) < 0 else "receivable",
        k=kind or ("Gutschrift" if Decimal(str(gross)) < 0 else "Rechnung"),
    )  # fmt: skip


def pay(number, amount, currency="EUR", day="2026-01-20", status="matched", note=None):
    sql(
        "INSERT INTO bank_transactions (external_tx_id, booking_date, currency, amount, "
        "matched_invoice_no, reconciliation_status, remittance_info, source_file, source_row, "
        "transaction_type, document_references) "
        "VALUES (gen_random_uuid()::text, :d, :c, :a, :n, :s, :note, 'f', 1, :type, :refs)",
        d=day, c=currency, a=abs(Decimal(str(amount))), n=number, s=status, note=note,
        type="debit" if Decimal(str(amount)) < 0 else "credit", refs=extract_references(note),
    )  # fmt: skip


def rate(day, value, currency="USD"):
    sql(
        "INSERT INTO fx_rates (rate_date, currency, rate, source_file, source_row) VALUES (:d, :c, :r, 'f', 2)",
        d=day, c=currency, r=Decimal(value),
    )  # fmt: skip


def view(number="RE-1"):
    (row,) = sql("SELECT * FROM vw_invoice_financials WHERE invoice_number = :n", n=number)
    return row


def kpi(name, **params):
    statement = KPIS[name]
    used = {k: v for k, v in (YEAR | params).items() if f":{k}" in statement}
    (row,) = sql(statement, **used)
    return row


def total(name, **params):
    row = kpi(name, **params)
    return row["total_eur"] if "total_eur" in row else row["total"]


def money(value):
    return Decimal(value)


@pytest.mark.parametrize(
    ("payments", "status", "pending"),
    [
        ([], "pending", "100.00"),
        (["100"], "completed", "0.00"),
        (["40"], "partially_completed", "60.00"),
        (["40", "30"], "partially_completed", "30.00"),
        (["40", "60"], "completed", "0.00"),
        (["99.99"], "partially_completed", "0.01"),
        (["100.01"], "overpaid", "-0.01"),
        (["100", "50"], "overpaid", "-50.00"),
        (["100", "-100"], "pending", "100.00"),
        (["100", "-30"], "partially_completed", "30.00"),
        (["-100"], "requires_review", "200.00"),
    ],
)
@pytest.mark.parametrize(
    ("number", "sign"), [("RE-1", 1), ("ER-1", -1)], ids=["customer", "supplier"]
)
def test_payment_status(number, sign, payments, status, pending):
    invoice(number, 100)
    for amount in payments:
        pay(number, sign * Decimal(amount))
    row = view(number)
    assert row["transaction_status"] == status
    assert row["pending_amount"] == money(pending)
    assert row["pending_amount_eur"] == money(pending)
    assert row["pending_amount_eur_signed"] == money(pending)
    assert row["transaction_count"] == len(payments)
    assert row["is_open"] is (money(pending) > 0)
    assert row["is_fully_paid"] is (status == "completed")
    assert row["is_partially_paid"] is (status == "partially_completed")


@pytest.mark.parametrize(
    ("payments", "status", "pending"),
    [
        ([], "pending", "-100.00"),
        (["-100"], "completed", "0.00"),
        (["-40"], "partially_completed", "-60.00"),
        (["-120"], "overpaid", "20.00"),
        (["100"], "requires_review", "-200.00"),
    ],
)
@pytest.mark.parametrize(("number", "sign"), [("RE-1", 1), ("ER-1", -1)])
@pytest.mark.parametrize("stored", [-100, 100])
def test_credit_note_is_negative_however_it_is_stored(number, sign, stored, payments, status, pending):
    invoice(number, stored, kind="Gutschrift")
    for amount in payments:
        pay(number, sign * Decimal(amount))
    row = view(number)
    assert row["is_credit_note"] is True
    assert row["gross_amount"] == 100
    assert row["gross_amount_eur_signed"] == money("-100.00")
    assert row["transaction_status"] == status
    assert row["pending_amount_eur_signed"] == money(pending)


@pytest.mark.parametrize("status", ["unmatched", "suggested", "manual_review"])
def test_unconfirmed_transactions_do_not_count(status):
    invoice("RE-1", 100)
    pay("RE-1", 100, status=status)
    row = view()
    assert row["paid_amount"] == 0
    assert row["transaction_count"] == 0
    assert row["transaction_status"] == "pending"


def test_matched_without_invoice_does_not_count_and_is_unmatched():
    invoice("RE-1", 100)
    pay(None, 100)
    assert view()["paid_amount"] == 0
    assert total("unmatched_transactions") == 1


def test_one_row_per_invoice_and_totals_are_not_duplicated():
    rate("2026-01-01", "1.1")
    for day in ("2026-01-02", "2026-01-03"):
        rate(day, "1.2")
    for number in ("RE-1", "RE-2", "ER-1"):
        invoice(number, 100)
    invoice("RE-3", 120, "USD")
    for amount in (10, 20, 30):
        pay("RE-1", amount)
    assert len(sql("SELECT * FROM vw_invoice_financials")) == 4
    assert total("total_invoiced") == money("400.00")
    assert total("outstanding_receivables") == money("240.00")
    assert total("outstanding_payables") == money("100.00")
    assert total("total_invoices") == 4


def test_eur_needs_no_rate():
    invoice("RE-1", 100)
    row = view()
    assert row["fx_rate"] == 1
    assert row["fx_rate_date"] is None
    assert row["fx_status"] == "not_required"
    assert row["is_missing_fx_rate"] is False


def test_latest_rate_on_or_before_the_invoice_date():
    rate("2026-01-08", "1.0889")
    rate("2026-01-11", "2")
    invoice("RE-1", "1088.90", "USD", day="2026-01-10")
    row = view()
    assert row["fx_rate"] == money("1.0889")
    assert row["fx_rate_date"] == dt.date(2026, 1, 8)
    assert row["gross_amount_eur"] == money("1000.00")
    assert row["fx_status"] == "available"


def test_settled_usd_invoice_is_not_open_because_of_the_rate():
    rate("2026-01-01", "1.00")
    rate("2026-01-20", "1.25")
    invoice("RE-1", 100, "USD")
    pay("RE-1", 100, "USD")
    row = view()
    assert row["paid_amount_eur"] == money("80.00")
    assert row["pending_amount_eur"] == money("20.00")
    assert row["pending_amount_eur_signed"] == 0
    assert row["fx_difference_eur"] == money("20.00")
    assert row["transaction_status"] == "completed"
    assert row["is_open"] is False
    assert total("outstanding_receivables") == 0


def test_partial_usd_balance_uses_the_invoice_rate():
    rate("2026-01-01", "1.25")
    rate("2026-01-20", "2")
    invoice("RE-1", 100, "USD")
    pay("RE-1", 50, "USD")
    row = view()
    assert row["pending_amount"] == money("50.00")
    assert row["pending_amount_eur_signed"] == money("40.00")


def test_each_payment_is_converted_at_its_own_booking_date():
    rate("2026-01-01", "1")
    rate("2026-02-01", "2")
    invoice("RE-1", 100, "USD")
    pay("RE-1", 50, "USD", day="2026-01-15")
    pay("RE-1", 50, "USD", day="2026-02-15")
    row = view()
    assert row["paid_amount_eur"] == money("75.00")
    assert row["latest_transaction_date"] == dt.date(2026, 2, 15)


@pytest.mark.parametrize(
    ("invoice_currency", "payment_currency"), [("USD", "EUR"), ("EUR", "USD")]
)
@pytest.mark.parametrize(
    ("offset", "status"), [("0", "completed"), ("-0.01", "completed"), ("-5", "requires_review"), ("5", "requires_review")]
)
def test_currency_mismatch_is_compared_in_eur(invoice_currency, payment_currency, offset, status):
    rate("2026-01-01", "1")
    invoice("RE-1", 100, invoice_currency)
    pay("RE-1", 100 + Decimal(offset), payment_currency)
    row = view()
    assert row["has_currency_mismatch"] is True
    assert row["paid_amount"] is None
    assert row["pending_amount"] is None
    assert row["pending_amount_eur"] == -Decimal(offset)
    assert row["transaction_status"] == status
    assert row["fx_status"] == "available"


def test_mixed_payment_currencies_are_not_added_up():
    rate("2026-01-01", "2")
    invoice("RE-1", 100)
    pay("RE-1", 50, "EUR")
    pay("RE-1", 100, "USD")
    row = view()
    assert row["paid_amount"] is None
    assert row["paid_amount_eur"] == money("100.00")
    assert row["transaction_status"] == "completed"


def test_missing_invoice_rate_is_visible_and_never_zero():
    rate("2026-01-11", "1.1")  # after the invoice
    invoice("RE-1", 100, "USD")
    row = view()
    for column in ("fx_rate", "gross_amount_eur", "pending_amount_eur", "pending_amount_eur_signed"):
        assert row[column] is None
    assert row["fx_status"] == "missing_rate"
    assert row["is_missing_fx_rate"] is True
    assert row["is_open"] is True
    for name in ("total_invoiced", "outstanding_receivables", "overdue_receivables"):
        row = kpi(name)
        assert row["total_eur"] == 0
        assert row["without_rate"] == 1


def test_missing_payment_rate_makes_the_whole_paid_amount_unknown():
    invoice("RE-1", 100)
    pay("RE-1", 50, "EUR")
    pay("RE-1", 50, "USD")
    row = view()
    assert row["paid_amount_eur"] is None
    assert row["pending_amount_eur_signed"] is None
    assert row["transaction_status"] == "requires_review"
    assert row["fx_status"] == "missing_rate"
    assert row["is_open"] is True


def test_rate_of_another_currency_is_not_used():
    rate("2026-01-01", "2", "GBP")
    invoice("RE-1", 100, "USD")
    assert view()["fx_status"] == "missing_rate"


def test_classification():
    invoice("RE-1", 100)
    invoice("ER-1", 100)
    customer, supplier = view("RE-1"), view("ER-1")
    assert (customer["is_customer_invoice"], customer["is_supplier_invoice"]) == (True, False)
    assert (supplier["is_customer_invoice"], supplier["is_supplier_invoice"]) == (False, True)
    assert (customer["partner_type"], supplier["partner_type"]) == ("customer", "supplier")


def test_invoice_without_partner_is_included():
    invoice("RE-1", 100, partner="")
    row = view()
    assert row["partner_name"] is None
    assert row["has_direction_conflict"] is False
    assert row["transaction_status"] == "pending"


def test_partner_of_the_wrong_kind_requires_review():
    invoice("RE-1", 100, partner="L1")
    assert view()["transaction_status"] == "requires_review"


def test_paid_overdue_invoice_is_not_overdue():
    invoice("RE-1", 100, due="2020-01-01")
    pay("RE-1", 100)
    row = view()
    assert row["is_overdue"] is False
    assert row["days_overdue"] == 0
    assert total("overdue_receivables") == 0


@pytest.mark.parametrize(("days", "overdue"), [(-3, 3), (0, 0), (3, 0)])
def test_overdue_starts_the_day_after_the_due_date(days, overdue):
    (today,) = sql("SELECT CURRENT_DATE AS d")
    due = today["d"] + dt.timedelta(days=days)
    invoice("RE-1", 100, day="2020-01-01", due=due)
    row = view()
    assert row["days_overdue"] == overdue
    assert row["is_overdue"] is (overdue > 0)
    at_due = {"reporting_date": due}
    after = {"reporting_date": due + dt.timedelta(days=1)}
    assert total("overdue_receivables", **at_due) == 0
    assert total("overdue_receivables", **after) == money("100.00")


def test_missing_due_date_is_never_overdue():
    invoice("RE-1", 100, due=None)
    row = view()
    assert row["is_overdue"] is False
    assert row["days_overdue"] == 0


def test_old_unpaid_invoice_stays_outstanding():
    invoice("RE-1", 100, day="2020-01-01", due="2020-01-31")
    assert total("total_invoiced") == 0
    assert total("outstanding_receivables") == money("100.00")
    assert total("overdue_receivables") == money("100.00")


def test_future_invoices_are_not_outstanding_yet():
    invoice("RE-1", 100, day="2027-01-01")
    assert total("outstanding_receivables") == 0


def test_credit_notes_reduce_outstanding_but_are_never_overdue():
    invoice("RE-1", 100)
    invoice("RE-2", -30)
    assert total("total_invoiced") == money("70.00")
    assert total("outstanding_receivables") == money("70.00")
    assert total("overdue_receivables") == money("100.00")
    assert kpi("total_invoices") == {"total": 2, "credit_notes": 1}


def test_receivables_and_payables_are_separate():
    invoice("RE-1", 100)
    invoice("ER-1", 40)
    pay("ER-1", -15)
    assert kpi("total_invoiced") == {
        "total_eur": money("140.00"),
        "total_supplier": money("40.00"),
        "total_customer": money("100.00"),
        "without_rate": 0,
    }
    assert total("outstanding_payables") == money("25.00")
    assert total("overdue_payables") == money("25.00")
    assert total("overdue_receivables") == money("100.00")


def test_date_range_includes_both_ends():
    for n, day in enumerate(("2026-01-31", "2026-02-01", "2026-02-28", "2026-03-01")):
        invoice(f"RE-{n}", 100, day=day)
        pay(None, 1, day=day, status="unmatched")
    february = {"date_from": dt.date(2026, 2, 1), "date_until": dt.date(2026, 2, 28)}
    assert total("total_invoiced", **february) == money("200.00")
    assert total("total_invoices", **february) == 2
    assert total("unmatched_transactions", **february) == 2


def run(n, status, *errors, source="f.csv", digest="a", at="2026-02-01T10:00:00Z"):
    (row,) = sql(
        "INSERT INTO import_history (batch_name, source_file, file_hash, source_format, status, started_at, completed_at) "
        "VALUES (:n, :f, repeat(:h, 64), 'csv', :s, :at, :at) RETURNING id",
        n=str(n), f=source, h=digest, s=status, at=at,
    )  # fmt: skip
    for source_row, code in errors:
        sql(
            "INSERT INTO import_errors (batch_id, source_file, source_row, error_code, error_message) "
            "VALUES (:b, :f, :r, :c, 'm')",
            b=row["id"], f=source, r=source_row, c=code,
        )  # fmt: skip


def metrics():
    (row,) = sql("SELECT * FROM vw_import_metrics")
    return row


def test_import_errors_are_counted_once():
    run(1, "FAILED", (None, "INVALID_ENCODING"))
    run(2, "COMPLETED_WITH_ERRORS", (2, "X"), (3, "X"), (4, "WARNING_X"), at="2026-02-02T10:00:00Z")
    run(3, "COMPLETED_WITH_ERRORS", (2, "X"), (3, "X"), at="2026-02-03T10:00:00Z")  # retry
    run(4, "COMPLETED_WITH_ERRORS", (2, "X"), digest="b", at="2026-02-04T10:00:00Z")
    row = metrics()
    assert row["rejected_records"] == 3
    assert row["failed_imports"] == 1
    assert row["unresolved_failed_imports"] == 0
    assert row["import_errors"] == 4
    assert row["warnings"] == 1
    assert kpi("import_errors") == {"rejected_records": 3, "failed_imports": 1, "total": 4}


def test_retry_replaces_earlier_rejections():
    run(1, "COMPLETED_WITH_ERRORS", (2, "X"), (3, "X"), at="2026-02-01T10:00:00Z")
    run(2, "COMPLETED_WITH_ERRORS", (3, "X"), (4, "X"), at="2026-02-02T10:00:00Z")
    run(3, "RUNNING", at="2026-02-03T10:00:00Z")
    assert metrics()["rejected_records"] == 2
    assert kpi("import_errors")["rejected_records"] == 2
    first = dt.date(2026, 2, 1)
    assert kpi("import_errors", date_until=first)["rejected_records"] == 2
    run(4, "COMPLETED", at="2026-02-04T10:00:00Z")
    assert metrics()["rejected_records"] == 0


def test_import_error_days_are_inclusive_utc():
    run(1, "FAILED", at="2026-02-01T23:59:59Z")
    run(2, "FAILED", at="2026-02-02T00:00:00Z")
    day = dt.date(2026, 2, 1)
    assert total("import_errors", date_from=day, date_until=day) == 1


def test_last_attempt_and_last_success_differ():
    run(1, "COMPLETED", at="2026-02-01T10:00:00Z")
    run(2, "FAILED", at="2026-02-02T10:00:00Z")
    row = kpi("last_imported")
    assert row["last_import_started_at"].day == 2
    assert row["last_import_completed_at"].day == 1
    assert metrics()["unresolved_failed_imports"] == 1


def test_latest_record_dates():
    invoice("RE-1", 100, day="2026-03-01")
    pay(None, 1, day="2026-03-05")
    rate("2026-03-09", "1")
    row = kpi("latest_record")
    assert row["latest_invoice_date"] == dt.date(2026, 3, 1)
    assert row["latest_booking_date"] == dt.date(2026, 3, 5)
    assert row["latest_business_date"] == dt.date(2026, 3, 9)


def test_empty_database():
    assert sql("SELECT * FROM vw_invoice_financials") == []
    row = metrics()
    assert row["import_errors"] == row["unmatched_transactions"] == 0
    assert row["last_import_started_at"] is None
    for name in KPIS:
        kpi(name)


def test_views_are_in_the_configured_schema_and_use_exact_types():
    rows = sql("SELECT table_schema, table_name FROM information_schema.views WHERE table_name LIKE 'vw\\_%'")
    schema = connection.get_settings().db_schema
    assert {(r["table_schema"], r["table_name"]) for r in rows} == {
        (schema, "vw_invoice_financials"),
        (schema, "vw_import_metrics"),
        (schema, "vw_invoice_payment_allocations"),
        (schema, "vw_unmatched_payments"),
    }
    floats = sql(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name LIKE 'vw\\_%' AND data_type IN ('real', 'double precision')"
    )
    assert floats == []


def test_every_required_column_exists():
    required = """
        invoice_number invoice_date due_date invoice_type partner_number partner_name partner_type
        currency gross_amount gross_amount_eur paid_amount paid_amount_eur pending_amount
        pending_amount_eur transaction_status transaction_count latest_transaction_date fx_rate
        fx_status verified_status batch_id source_file source_row created_at updated_at
        is_customer_invoice is_supplier_invoice is_credit_note is_open is_overdue days_overdue
        is_fully_paid is_partially_paid is_missing_fx_rate invoice_count gross_amount_eur_signed
        pending_amount_eur_signed
    """.split()
    invoice("RE-1", 100)
    assert set(required) <= set(view())
    assert "invoice_status" not in view()


def named(note, amount, currency="EUR", status="unmatched", day="2026-01-20"):
    pay(None, amount, currency, day, status, note)


def allocations():
    rows = sql("SELECT * FROM vw_invoice_payment_allocations ORDER BY invoice_no")
    return [(r["invoice_no"], str(r["amount"]), r["match_method"]) for r in rows]


@pytest.mark.parametrize(("number", "sign"), [("RE-1", 1), ("ER-1", -1)])
@pytest.mark.parametrize(
    ("paid", "verified", "status"),
    [
        ("100", "verified", "completed"),
        ("99.99", "amount_mismatch", "partially_completed"),
        ("50", "amount_mismatch", "partially_completed"),
        ("100.01", "amount_mismatch", "overpaid"),
    ],
)
def test_named_payment_is_verified_by_amount(number, sign, paid, verified, status):
    invoice(number, 100)
    named(f"Payment {number}, thanks", sign * Decimal(paid))
    row = view(number)
    assert row["verified_status"] == verified
    assert row["transaction_status"] == status
    assert row["pending_amount"] == 100 - money(paid)
    assert row["match_methods"] == "reference"
    assert total("unmatched_transactions") == metrics()["unmatched_transactions"] == 0


@pytest.mark.parametrize("file_status", ["open", "corrected", "anything"])
def test_status_in_the_invoice_file_is_ignored(file_status):
    invoice("RE-1", 100)
    invoice("RE-2", 100)
    sql("UPDATE invoices SET status = :s", s=file_status)
    named("RE-1", 100)
    assert view("RE-1")["verified_status"] == "verified"
    assert view("RE-2")["verified_status"] == "unverified"
    assert view("RE-2")["match_methods"] is None


@pytest.mark.parametrize(
    "note",
    [None, "", "Test", "100", "RE-", "RE-10", "RE-1-2", "re-1", "RE 1", "RE1", "XRE-1", "RE-1X", "RE-1x", "RE-1_", "RE-1-2x", "RE-1-x", "RE-1ü", "RE-1 RE-9"],
)
def test_amount_or_inexact_text_alone_is_not_a_match(note):
    invoice("RE-1", 100)
    named(note, 100)
    assert allocations() == []
    assert view()["verified_status"] == "unverified"
    assert total("unmatched_transactions") == metrics()["unmatched_transactions"] == 1


@pytest.mark.parametrize("note", ["RE-1", "x RE-1 y", "RE-1, RE-1", "Nr.RE-1.", "(RE-1)", "INV/RE-1/2026", "RE-1-", "RE-1 - x", "RE-1\nx"])
def test_exact_number_is_found_in_text(note):
    invoice("RE-1", 100)
    named(note, 100)
    assert allocations() == [("RE-1", "100.00", "reference")]


@pytest.mark.parametrize(("number", "amount"), [("RE-1", -100), ("ER-1", 100)])
def test_payment_in_the_wrong_direction_is_not_matched(number, amount):
    invoice(number, 100)
    named(number, amount)
    assert allocations() == []


@pytest.mark.parametrize(("number", "amount"), [("RE-1", -100), ("ER-1", 100)])
@pytest.mark.parametrize("stored", [100, -100])
def test_refund_verifies_a_credit_note(number, amount, stored):
    invoice(number, stored, kind="Gutschrift")
    named(number, amount)
    assert view(number)["verified_status"] == "verified"
    assert view(number)["pending_amount_eur_signed"] == 0


@pytest.mark.parametrize("status", ["suggested", "manual_review"])
def test_payments_waiting_for_a_decision_are_not_derived(status):
    invoice("RE-1", 100)
    named("RE-1", 100, status=status)
    assert allocations() == []


def test_confirmed_match_beats_the_text():
    invoice("RE-1", 100)
    invoice("RE-2", 100)
    pay("RE-2", 100, note="RE-1")
    assert allocations() == [("RE-2", "100.00", "confirmed")]


def test_confirmed_and_named_payments_add_up():
    invoice("RE-1", 100)
    pay("RE-1", 40)
    named("RE-1", 60)
    row = view()
    assert row["verified_status"] == "verified"
    assert row["transaction_count"] == 2
    assert row["match_methods"] == "confirmed, reference"


@pytest.mark.parametrize(("kind", "sign"), [("RE", 1), ("ER", -1)])
def test_split_payment_settles_every_named_invoice(kind, sign):
    invoice(f"{kind}-1", 100)
    invoice(f"{kind}-2", 50)
    named(f"{kind}-1 / {kind}-2", sign * 150)
    assert allocations() == [
        (f"{kind}-1", f"{sign * 100}.00", "split_reference"),
        (f"{kind}-2", f"{sign * 50}.00", "split_reference"),
    ]
    for number in (f"{kind}-1", f"{kind}-2"):
        assert view(number)["verified_status"] == "verified"
        assert view(number)["transaction_count"] == 1
    assert len(sql("SELECT * FROM vw_invoice_financials")) == 2
    assert metrics()["unmatched_transactions"] == 0


def test_split_payment_can_include_a_credit_note():
    invoice("RE-1", 100)
    invoice("RE-2", -20)
    named("RE-1 RE-2", 80)
    assert [a[1] for a in allocations()] == ["100.00", "-20.00"]
    assert view("RE-2")["verified_status"] == "verified"


@pytest.mark.parametrize("amount", ["149.99", "150.01", "-150"])
def test_split_payment_must_add_up_exactly(amount):
    invoice("RE-1", 100)
    invoice("RE-2", 50)
    named("RE-1 RE-2", amount)
    assert allocations() == []
    assert total("unmatched_transactions") == 1


@pytest.mark.parametrize(("second", "payment"), [("USD", "EUR"), ("EUR", "USD")])
def test_split_payment_needs_one_currency(second, payment):
    invoice("RE-1", 100)
    invoice("RE-2", 50, second)
    named("RE-1 RE-2", 150, payment)
    assert allocations() == []


def test_named_payment_in_another_currency_requires_review():
    rate("2026-01-01", "2")
    invoice("RE-1", 100)
    named("RE-1", 100, "USD")
    assert view()["verified_status"] == "requires_review"
    assert view()["has_currency_mismatch"] is True


def test_reversed_payment_is_a_mismatch():
    invoice("RE-1", 100)
    pay("RE-1", 100)
    pay("RE-1", -100)
    assert view()["verified_status"] == "amount_mismatch"


def test_allocations_are_a_view_and_follow_the_data():
    invoice("RE-1", 100)
    named("RE-1", 100)
    sql("UPDATE invoices SET gross_amount = 120")
    assert view()["verified_status"] == "amount_mismatch"
    (row,) = sql(
        "SELECT table_type FROM information_schema.tables WHERE table_schema = :s AND table_name LIKE '%allocations'",
        s=connection.get_settings().db_schema,
    )
    assert row["table_type"] == "VIEW"


def todo():
    return [row["review_reason"] for row in sql("SELECT * FROM vw_unmatched_payments")]


@pytest.mark.parametrize(
    ("note", "reason"),
    [
        (None, "no_reference"),
        ("Rent", "no_reference"),
        ("Rest 12", "no_reference"),
        ("re-1", "similar_reference"),
        ("RE 1", "similar_reference"),
        ("ER_L1", "similar_reference"),
        ("RE-1x", "similar_reference"),
        ("RE-9", "reference_not_usable"),
        ("RE-1 RE-2", "reference_not_usable"),
    ],
)
def test_unmatched_payment_is_on_the_todo_list(note, reason):
    invoice("RE-1", 100)
    invoice("RE-2", 100)
    named(note, 100)
    assert todo() == [reason]


@pytest.mark.parametrize(
    ("status", "reason"),
    [("suggested", "awaiting_decision"), ("manual_review", "awaiting_decision"), ("matched", "matched_without_invoice")],
)
def test_undecided_payment_is_on_the_todo_list(status, reason):
    invoice("RE-1", 100)
    named("RE-1", 100, status=status)
    assert todo() == [reason]


def test_payment_leaves_the_todo_list_when_matched():
    invoice("RE-1", 100)
    invoice("RE-2", 100)
    named("RE-1", 100)
    named("RE 2", 100)
    assert todo() == ["similar_reference"]
    assert len(todo()) == metrics()["unmatched_transactions"]
    sql("UPDATE bank_transactions SET reconciliation_status = 'matched', matched_invoice_no = 'RE-2' WHERE remittance_info = 'RE 2'")
    assert todo() == []


@pytest.mark.parametrize("assign", [named, pay], ids=["reference", "confirmed"])
@pytest.mark.parametrize(
    ("payments", "reasons"),
    [([100], 0), ([40, 60], 0), ([40], 1), (["99.99"], 1), ([100, 20], 2)],
)
@pytest.mark.parametrize(("number", "sign"), [("RE-1", 1), ("ER-1", -1)])
def test_payment_with_another_amount_is_on_the_todo_list(assign, number, sign, payments, reasons):
    invoice(number, 100)
    for amount in payments:
        assign(number, sign * Decimal(amount))
    rows = sql("SELECT * FROM vw_unmatched_payments")
    assert [(r["review_reason"], r["invoice_numbers"]) for r in rows] == [("amount_differs", number)] * reasons
    assert metrics()["unmatched_transactions"] == 0


def test_partial_payment_leaves_the_todo_list_when_the_rest_arrives():
    invoice("RE-1", 100)
    named("RE-1", 40)
    assert todo() == ["amount_differs"]
    named("RE-1", 60)
    assert todo() == []


def test_split_payment_on_the_todo_list_names_every_invoice():
    invoice("RE-1", 100)
    invoice("RE-2", 50)
    named("RE-2 RE-1", 150)
    assert todo() == []
    named("RE-2", 1)
    rows = sql("SELECT * FROM vw_unmatched_payments ORDER BY transaction_id")
    assert [(r["review_reason"], r["invoice_numbers"]) for r in rows] == [("amount_differs", "RE-1, RE-2"), ("amount_differs", "RE-2")]


def test_payment_in_another_currency_is_on_the_todo_list():
    rate("2026-01-01", "2")
    invoice("RE-1", 100)
    named("RE-1", 100, "USD")
    assert todo() == ["amount_differs"]


def test_no_invoice_numbers_without_an_invoice():
    named("RE-9", 100)
    (row,) = sql("SELECT * FROM vw_unmatched_payments")
    assert (row["review_reason"], row["invoice_numbers"]) == ("reference_not_usable", None)


def test_todo_list_has_no_iban():
    named(None, 100)
    (row,) = sql("SELECT * FROM vw_unmatched_payments")
    assert not [column for column in row if "iban" in column]
