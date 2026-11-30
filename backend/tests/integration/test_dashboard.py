"""Dashboard numbers against real PostgreSQL. All data here is made up."""

import os
from decimal import Decimal

import pytest
from sqlalchemy import inspect

from database import connection
from models.views import ViewBase
from tests.integration.test_views import invoice, named, pay, rate, run, sql

pytestmark = pytest.mark.skipif(
    "TEST_POSTGRES_HOST" not in os.environ, reason="TEST_POSTGRES_* is not set"
)


@pytest.fixture(autouse=True)
def partners(isolated_database):
    for number, kind in (("K1", "customer"), ("K2", "customer"), ("L1", "supplier")):
        sql(
            "INSERT INTO partners (partner_no, name, partner_type, created_date, source_file, source_row) "
            "VALUES (:n, :name, :k, '2020-05-01', 'f', 2)",
            n=number,
            name=f"Name {number}",
            k=kind,
        )


@pytest.fixture
def get(client):
    def call(path, **params):
        response = client.get(f"/api/v1/dashboard/{path}", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    return call


@pytest.fixture
def book():
    """January to March 2026, plus one old unpaid invoice. Reporting date: 31 March."""
    invoice("RE-1", 100, day="2026-01-10", due="2026-01-31")  # paid
    pay("RE-1", 100)
    invoice("RE-2", 200, day="2026-01-31", due="2026-02-28", partner="K2")  # 31 days
    pay("RE-2", 50, day="2026-02-10")
    invoice("RE-3", -30, day="2026-03-01", due="2026-03-15")  # open credit note
    invoice("ER-1", 80, day="2026-03-31", due="2026-04-30")  # not due
    invoice("RE-4", 1000, day="2025-06-01", due="2025-06-30")  # old, unpaid


Q1 = {"from_date": "2026-01-01", "to_date": "2026-03-31"}


def kpis(get, **params):
    return get("kpi", **params)["metrics"]


def test_kpi_response_shape(get, book):
    run(1, "COMPLETED", at="2026-02-02T10:00:00Z")
    body = get("kpi", **Q1)
    assert set(body) == {"period", "currency", "metrics"}
    assert body["period"] == {**Q1, "reporting_date": "2026-03-31"}
    assert body["currency"] == "EUR"
    assert body["metrics"] == {
        "total_invoices": 4,
        "total_invoiced_eur": 350.0,  # 100 + 200 + 80 - 30
        "total_receivables": 300.0,  # 100 + 200
        "outstanding_receivables_eur": 1150.0,  # 300 - 100 - 50 + 1000 from 2025
        "outstanding_payables_eur": 110.0,  # 80 + 30
        "overdue_receivables_eur": 1150.0,  # 1000 + 150
        "overdue_payables_eur": 30.0,
        "unmatched_transactions": 0,
        "import_errors": 0,
        "last_imported_at": "2026-02-02T10:00:00Z",
        "latest_record_at": "2026-03-31T00:00:00Z",
    }


def test_kpi_without_dates_uses_everything_and_today(get, book):
    body = kpis(get)
    assert body["total_invoiced_eur"] == 1350.0
    assert body["total_invoices"] == 5
    assert body["overdue_payables_eur"] == 110.0


def test_kpi_uses_no_view(client, book):
    names = [r["table_name"] for r in sql("SELECT table_name FROM information_schema.views WHERE table_name LIKE 'vw\\_%'")]
    assert len(names) == 4
    expected = client.get("/api/v1/dashboard/kpi").json()
    for name in names:
        sql(f"ALTER VIEW {name} RENAME TO hidden_{name}")
    try:
        assert client.get("/api/v1/dashboard/filters").status_code == 500
        response = client.get("/api/v1/dashboard/kpi")
    finally:
        for name in names:
            sql(f"ALTER VIEW hidden_{name} RENAME TO {name}")
    assert response.status_code == 200
    assert response.json() == expected


@pytest.mark.parametrize(
    ("params", "count"),
    [
        ({"from_date": "2026-01-31"}, 3),
        ({"from_date": "2026-02-01"}, 2),
        ({"to_date": "2026-01-31"}, 3),
        ({"to_date": "2026-01-30"}, 2),
        ({"from_date": "2026-01-31", "to_date": "2026-01-31"}, 1),
        ({"from_date": "0001-01-01", "to_date": "9999-12-31"}, 5),
    ],
)
def test_invoice_dates_are_inclusive(get, book, params, count):
    assert kpis(get, **params)["total_invoices"] == count
    assert get("invoices/summary", **params)["total_invoice_count"] == count
    trend = get("charts/invoice-trend", **params)["items"]
    assert sum(item["invoice_count"] for item in trend) == count


def test_kpi_period_without_dates(get):
    (today,) = sql("SELECT CURRENT_DATE::text AS d")
    assert get("kpi")["period"] == {"from_date": None, "to_date": None, "reporting_date": today["d"]}


def kpi(get, name, **params):
    return kpis(get, **params)[f"{name}_eur"]


@pytest.mark.parametrize("from_date", [None, "2026-01-01", "2026-01-30"])
def test_kpi_balances_include_older_invoices_but_no_later_ones(get, book, from_date):
    params = {"to_date": "2026-01-30"} | ({"from_date": from_date} if from_date else {})
    assert kpi(get, "outstanding_receivables", **params) == 1000.0
    assert kpi(get, "overdue_receivables", **params) == 1000.0
    assert kpi(get, "outstanding_payables", **params) == 0.0


def test_older_supplier_invoices_and_credit_notes_stay_payable(get):
    invoice("ER-1", 80, day="2020-01-01", due="2020-01-31")
    invoice("RE-1", -30, day="2020-01-01", due="2020-01-31")
    body = kpis(get, **Q1)
    assert body["total_invoices"] == 0
    assert body["total_receivables"] == 0.0
    assert body["outstanding_payables_eur"] == body["overdue_payables_eur"] == 110.0
    assert body["outstanding_receivables_eur"] == 0.0


def test_balances_without_to_date_stop_today(get):
    (day,) = sql("SELECT CURRENT_DATE AS today, CURRENT_DATE + 1 AS tomorrow")
    invoice("RE-1", 100, day=day["today"])
    invoice("RE-2", 40, day=day["tomorrow"])
    assert kpis(get)["total_invoices"] == 2
    assert kpi(get, "outstanding_receivables") == 100.0


def test_old_invoice_without_a_rate_makes_the_balance_unknown(get):
    invoice("RE-1", 100, "USD", day="2020-01-01")
    body = kpis(get, **Q1)
    assert body["total_invoiced_eur"] == 0.0
    assert body["outstanding_receivables_eur"] is None


def amounts(items, name):
    return sum(Decimal(i[name]) for i in items)


def test_charts_match_the_kpis(get, book):
    body = kpis(get, **Q1)
    ageing = get("charts/overdue-ageing", **Q1)["items"]
    overdue = [i for i in ageing if i["days_overdue"] > 0]
    assert float(amounts(ageing, "receivables_eur")) == body["outstanding_receivables_eur"]
    assert float(amounts(ageing, "payables_eur")) == body["outstanding_payables_eur"]
    assert float(amounts(overdue, "receivables_eur")) == body["overdue_receivables_eur"]
    assert float(amounts(overdue, "payables_eur")) == body["overdue_payables_eur"]
    trend = get("charts/invoice-trend", **Q1)["items"]
    assert float(amounts(trend, "customer_invoice_amount")) == body["total_receivables"]
    assert float(amounts(trend, "total_invoice_amount")) == body["total_invoiced_eur"]


@pytest.mark.parametrize(("paid", "payable"), [(0, "30.00"), (-10, "20.00"), (-30, None), (-40, None)])
def test_credit_note_is_payable_in_the_ageing_until_refunded(get, paid, payable):
    invoice("RE-1", -30, due="2026-01-31")
    if paid:
        named("RE-1", paid)
    items = get("charts/overdue-ageing")["items"]
    assert [(i["receivables_eur"], i["payables_eur"]) for i in items] == ([("0.00", payable)] if payable else [])


def test_payment_after_the_period_still_counts(get):
    invoice("RE-1", 100, day="2026-01-10")
    invoice("ER-1", 80, day="2026-01-10")
    pay("RE-1", 60, day="2026-09-01")
    named("ER-1", -80, day="2026-09-01")
    january = {"from_date": "2026-01-01", "to_date": "2026-01-31"}
    assert kpi(get, "outstanding_receivables", **january) == 40.0
    assert kpi(get, "outstanding_payables", **january) == 0.0


def test_payments_never_multiply_invoices(get):
    invoice("RE-1", 100)
    for _ in range(5):
        pay("RE-1", 10)
    body = kpis(get)
    assert body["total_invoiced_eur"] == 100.0
    assert body["outstanding_receivables_eur"] == 50.0
    assert body["total_invoices"] == 1


@pytest.mark.parametrize(
    ("payment", "receivables", "payables"),
    [
        (lambda: named("RE-1", 100), 0.0, 80.0),
        (lambda: named("ER-1", -80), 100.0, 0.0),
        (lambda: named("RE-1", -100), 100.0, 80.0),  # debit on a receivable
        (lambda: named("ER-1", 80), 100.0, 80.0),  # credit on a payable
        (lambda: pay("RE-1", -100), 100.0, 80.0),
        (lambda: named("RE-1", 150), -50.0, 80.0),
        (lambda: named("RE-1", 100, status="suggested"), 100.0, 80.0),
        (lambda: named("RE-1", 100, status="manual_review"), 100.0, 80.0),
        (lambda: pay(None, 100, note="RE-1"), 100.0, 80.0),  # matched without invoice
        (lambda: named("RE-9", 100), 100.0, 80.0),
        (lambda: named("RE-1 RE-9", 100), 100.0, 80.0),
        (lambda: named("RE-1 ER-1", 180), 100.0, 80.0),
        (lambda: named(None, 100), 100.0, 80.0),
    ],
)
def test_which_payments_settle_what(get, payment, receivables, payables):
    invoice("RE-1", 100)
    invoice("ER-1", 80)
    payment()
    assert kpi(get, "outstanding_receivables") == receivables
    assert kpi(get, "outstanding_payables") == payables


def test_confirmed_invoice_beats_the_reference(get):
    invoice("RE-1", 100, day="2026-01-10")
    invoice("RE-2", 100, day="2026-02-10")
    pay("RE-2", 100, note="RE-1")
    assert kpi(get, "outstanding_receivables", to_date="2026-01-31") == 100.0
    assert kpi(get, "outstanding_receivables", from_date="2026-02-01") == 100.0


def test_split_payment_counts_once_and_only_for_the_invoice_in_range(get):
    invoice("RE-1", 100, day="2026-01-10")
    invoice("RE-2", 50, day="2026-02-10")
    named("RE-1 RE-2", 150)
    assert kpi(get, "outstanding_receivables") == 0.0
    assert kpi(get, "outstanding_receivables", to_date="2026-01-31") == 0.0
    assert kpi(get, "outstanding_receivables", from_date="2026-02-01") == 0.0


@pytest.mark.parametrize(("amount", "currency"), [(149, "EUR"), (151, "EUR"), (150, "USD")])
def test_split_payment_must_add_up_in_one_currency(get, amount, currency):
    rate("2026-01-01", "1")
    invoice("RE-1", 100)
    invoice("RE-2", 50)
    named("RE-1 RE-2", amount, currency)
    assert kpi(get, "outstanding_receivables") == 150.0


def test_customer_credit_note_is_payable_only_until_refunded(get):
    invoice("RE-1", 100)
    invoice("RE-2", -30)
    body = kpis(get)
    assert body["total_receivables"] == body["outstanding_receivables_eur"] == body["overdue_receivables_eur"] == 100.0
    assert body["outstanding_payables_eur"] == body["overdue_payables_eur"] == 30.0
    assert body["total_invoiced_eur"] == 70.0
    named("RE-2", -30)
    assert kpi(get, "outstanding_receivables") == 100.0
    assert kpi(get, "outstanding_payables") == 0.0


def test_supplier_credit_note_never_touches_receivables(get):
    invoice("ER-1", -30)
    assert kpis(get)["total_receivables"] == 0.0
    assert kpi(get, "outstanding_receivables") == 0.0
    assert kpi(get, "outstanding_payables") == 30.0


@pytest.mark.parametrize(
    ("to_date", "overdue"), [("2026-01-30", 0.0), ("2026-01-31", 0.0), ("2026-02-01", 100.0)]
)
@pytest.mark.parametrize(("number", "name"), [("RE-1", "overdue_receivables"), ("ER-1", "overdue_payables")])
def test_overdue_starts_the_day_after_the_due_date(get, number, name, to_date, overdue):
    invoice(number, 100, due="2026-01-31")
    assert kpi(get, name, to_date=to_date) == overdue


def test_overdue_is_the_unpaid_part_of_expired_documents(get):
    invoice("RE-1", 100, due="2026-01-31")
    invoice("RE-2", 40, due="2026-12-31")
    invoice("RE-3", 7, due=None)
    named("RE-1", 60, day="2026-11-01")
    params = {"to_date": "2026-03-31"}
    assert kpi(get, "outstanding_receivables", **params) == 87.0
    assert kpi(get, "overdue_receivables", **params) == 40.0


def test_paid_overdue_invoice_is_not_overdue(get):
    invoice("ER-1", 100, due="2020-01-01")
    pay("ER-1", -100)
    assert kpi(get, "overdue_payables") == 0.0


def test_settled_usd_invoice_is_settled_whatever_the_rate_did(get):
    rate("2026-01-01", "1.00")
    rate("2026-01-20", "1.25")
    invoice("RE-1", 100, "USD")
    named("RE-1", 100, "USD")
    assert kpi(get, "outstanding_receivables") == 0.0


def test_partial_usd_payments_use_the_invoice_rate(get):
    rate("2026-01-01", "3")
    rate("2026-01-20", "9")
    invoice("RE-1", 100, "USD")
    for _ in range(3):
        named("RE-1", 10, "USD")
    assert kpi(get, "outstanding_receivables") == 23.33  # 70 / 3


def test_payment_in_another_currency_uses_its_booking_date(get):
    rate("2026-01-01", "1")
    rate("2026-01-20", "2")
    rate("2026-01-21", "4")
    invoice("RE-1", 100)
    named("RE-1", 100, "USD", day="2026-01-20")
    assert kpi(get, "outstanding_receivables") == 50.0


def test_missing_payment_rate_makes_only_its_balance_unknown(get):
    invoice("RE-1", 100)
    invoice("ER-1", 80)
    named("RE-1", 10, "GBP")
    body = kpis(get)
    assert body["total_invoiced_eur"] == 180.0
    assert body["outstanding_receivables_eur"] is None
    assert body["outstanding_payables_eur"] == 80.0


def test_unmatched_transactions_is_a_placeholder(get):
    pay(None, 5, status="unmatched")
    assert kpis(get)["unmatched_transactions"] == 0


def test_latest_record_is_the_latest_invoice_date_in_the_range(get, book):
    named(None, 1, day="2026-12-31")
    assert kpis(get)["latest_record_at"] == "2026-03-31T00:00:00Z"
    assert kpis(get, to_date="2026-02-15")["latest_record_at"] == "2026-01-31T00:00:00Z"
    assert kpis(get, from_date="2030-01-01")["latest_record_at"] is None


def test_latest_record_does_not_depend_on_the_session_time_zone(get, book):
    (row,) = sql("SELECT current_database() AS d")
    sql(f'ALTER DATABASE "{row["d"]}" SET timezone = \'Pacific/Auckland\'')
    try:
        connection.get_engine().dispose()
        assert kpis(get, to_date="2026-01-31")["latest_record_at"] == "2026-01-31T00:00:00Z"
    finally:
        sql(f'ALTER DATABASE "{row["d"]}" RESET timezone')
        connection.get_engine().dispose()


def test_import_kpis_cover_all_imports_and_count_once(get):
    run(1, "FAILED", (None, "INVALID_ENCODING"), at="2026-02-01T00:00:00Z")
    run(2, "COMPLETED_WITH_ERRORS", (2, "X"), (3, "X"), (4, "WARNING_X"), at="2026-02-02T10:00:00Z")
    run(3, "COMPLETED_WITH_ERRORS", (2, "X"), at="2026-02-03T23:59:59Z")
    run(4, "FAILED", at="2026-02-04T00:00:00Z", digest="b")
    body = kpis(get, from_date="2030-01-01")
    assert body["import_errors"] == 3
    assert body["last_imported_at"] == "2026-02-03T23:59:59Z"


def test_missing_rates_are_counted_and_never_zero(get):
    invoice("RE-1", 100, "USD")
    body = kpis(get)
    for name in ("total_invoiced_eur", "total_receivables", "outstanding_receivables_eur", "overdue_receivables_eur"):
        assert body[name] is None
    assert body["outstanding_payables_eur"] == 0.0
    invoice("RE-2", 40)
    assert kpis(get)["total_invoiced_eur"] is None  # never a silent partial total
    assert get("invoices/summary")["missing_fx_rate_count"] == 1
    assert get("charts/invoice-trend")["items"][0]["missing_fx_rate_count"] == 1


def test_usd_uses_the_historical_rate(get):
    rate("2026-01-09", "1.25")
    rate("2026-01-11", "2")
    invoice("RE-1", 100, "USD", day="2026-01-10")
    assert kpis(get)["total_invoiced_eur"] == 80.0


def test_invoice_summary(get, book):
    body = get("invoices/summary", **Q1)
    del body["period"], body["currency"]
    assert body == {
        "total_invoice_count": 4,
        "total_gross_amount_eur": "350.00",
        "customer_invoice_amount_eur": "270.00",
        "supplier_invoice_amount_eur": "80.00",
        "credit_note_amount_eur": "-30.00",
        "fully_paid_count": 1,
        "partially_paid_count": 1,
        "pending_count": 2,
        "overdue_count": 1,
        "total_pending_amount_eur": "200.00",
        "total_paid_amount_eur": "150.00",
        "missing_fx_rate_count": 0,
    }


@pytest.mark.parametrize(
    ("params", "count", "amount"),
    [
        ({"partner_type": "customer"}, 3, "270.00"),
        ({"partner_type": "supplier"}, 1, "80.00"),
        ({"transaction_status": "completed"}, 1, "100.00"),
        ({"transaction_status": "overpaid"}, 0, "0.00"),
        ({"invoice_type": "Gutschrift"}, 1, "-30.00"),
        ({"partner_type": "customer", "invoice_type": "Rechnung", "transaction_status": "pending"}, 0, "0.00"),
    ],
)
def test_invoice_summary_filters(get, book, params, count, amount):
    body = get("invoices/summary", **Q1, **params)
    assert body["total_invoice_count"] == count
    assert body["total_gross_amount_eur"] == amount


def test_trend(get, book):
    items = get("charts/invoice-trend", **Q1)["items"]
    assert items == [
        {"period": "2026-01", "customer_invoice_amount": "300.00", "supplier_invoice_amount": "0.00", "credit_notes": "0.00",
         "total_invoice_amount": "300.00", "invoice_count": 2, "missing_fx_rate_count": 0},
        {"period": "2026-02", "customer_invoice_amount": "0.00", "supplier_invoice_amount": "0.00", "credit_notes": "0.00",
         "total_invoice_amount": "0.00", "invoice_count": 0, "missing_fx_rate_count": 0},
        {"period": "2026-03", "customer_invoice_amount": "0.00", "supplier_invoice_amount": "80.00", "credit_notes": "30.00",
         "total_invoice_amount": "50.00", "invoice_count": 2, "missing_fx_rate_count": 0},
    ]  # fmt: skip
    assert len(get("charts/invoice-trend")["items"]) == 10


@pytest.mark.parametrize("credit_note", ["RE-3", "ER-3"])
def test_trend_counts_every_document_in_exactly_one_series(get, credit_note):
    rate("2026-01-01", "2")
    invoice("RE-1", 100)
    invoice("ER-1", 80, "USD")
    invoice(credit_note, -30, "USD")
    (item,) = get("charts/invoice-trend")["items"]
    assert [item[n] for n in ("customer_invoice_amount", "supplier_invoice_amount", "credit_notes")] == ["100.00", "40.00", "15.00"]
    assert item["total_invoice_amount"] == "125.00"
    assert item["invoice_count"] == 3


def test_payment_status(get, book):
    items = get("charts/invoice-payment-status", **Q1)["items"]
    assert items == [
        {"status": "pending", "partner_number": "L1", "partner_name": "Name L1", "invoice_count": 1, "amount_eur": "80.00", "missing_fx_rate_count": 0},
        {"status": "pending", "partner_number": "K1", "partner_name": "Name K1", "invoice_count": 1, "amount_eur": "-30.00", "missing_fx_rate_count": 0},
        {"status": "partially_completed", "partner_number": "K2", "partner_name": "Name K2", "invoice_count": 1, "amount_eur": "150.00", "missing_fx_rate_count": 0},
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("paid", "status"),
    [
        ([], ("pending", "100.00")),
        ([40], ("partially_completed", "60.00")),
        ([40, 30], ("partially_completed", "30.00")),
        ([100], None),
        ([60, 40], None),
        ([120], ("overpaid", "-20.00")),
        ([-5], None),
    ],
)
def test_payment_status_comes_from_the_payments(get, paid, status):
    invoice("RE-1", 100)
    for amount in paid:
        pay("RE-1", amount)
    items = get("charts/invoice-payment-status")["items"]
    assert [(i["status"], i["amount_eur"]) for i in items] == ([status] if status else [])


def test_payment_status_groups_by_partner_in_a_fixed_order(get):
    sql("UPDATE partners SET name = 'Same'")
    invoice("RE-1", 10, partner="K1")
    invoice("RE-2", 20, partner="K1")
    invoice("RE-3", 30, partner="K2")
    invoice("RE-4", 5, partner="")
    invoice("RE-5", 500, partner="K2")
    pay("RE-5", 600)
    invoice("RE-6", 900, partner="K1")
    pay("RE-6", 1)
    items = get("charts/invoice-payment-status")["items"]
    assert [(i["status"], i["partner_number"], i["invoice_count"], i["amount_eur"]) for i in items] == [
        ("pending", "K1", 2, "30.00"),
        ("pending", "K2", 1, "30.00"),
        ("pending", None, 1, "5.00"),
        ("partially_completed", "K1", 1, "899.00"),
        ("overpaid", "K2", 1, "-100.00"),
    ]


@pytest.mark.parametrize(("refund", "expected"), [(None, ("pending", "-30.00")), (-10, ("partially_completed", "-20.00")), (-30, None), (-40, ("overpaid", "10.00"))])
def test_payment_status_of_a_credit_note(get, refund, expected):
    invoice("RE-1", -30)
    if refund:
        named("RE-1", refund)
    items = get("charts/invoice-payment-status")["items"]
    assert [(i["status"], i["amount_eur"]) for i in items] == ([expected] if expected else [])


def test_payment_status_ignores_exchange_differences(get):
    rate("2026-01-01", "1")
    rate("2026-01-20", "2")
    invoice("RE-1", 100, "USD")
    named("RE-1", 40, "USD")
    (item,) = get("charts/invoice-payment-status")["items"]
    assert item["amount_eur"] == "60.00"


def test_payment_status_without_a_rate_is_null(get):
    invoice("RE-1", 100, "USD")
    (item,) = get("charts/invoice-payment-status")["items"]
    assert (item["amount_eur"], item["missing_fx_rate_count"]) == (None, 1)


def test_ageing(get, book):
    body = get("charts/overdue-ageing", **Q1)
    assert body["reporting_date"] == "2026-03-31"
    assert body["currency"] == "EUR"
    assert body["items"][0] == {
        "age": "More than 90 days",
        "days_overdue": 274,
        "due_date": "2025-06-30",
        "invoice_no": "RE-4",
        "partner_number": "K1",
        "partner_name": "Name K1",
        "receivables_eur": "1000.00",
        "payables_eur": "0.00",
    }
    assert [(i["age"], i["invoice_no"], i["partner_name"], i["receivables_eur"], i["payables_eur"]) for i in body["items"][1:]] == [
        ("31-60 days", "RE-2", "Name K2", "150.00", "0.00"),
        ("1-30 days", "RE-3", "Name K1", "0.00", "30.00"),
        ("Not overdue", "ER-1", "Name L1", "0.00", "80.00"),
    ]


def test_ageing_ignores_from_date_and_later_invoices(get, book):
    items = get("charts/overdue-ageing", from_date="2026-01-30", to_date="2026-01-30")["items"]
    assert [i["invoice_no"] for i in items] == ["RE-4"]


@pytest.mark.parametrize(("number", "sign"), [("RE-1", 1), ("ER-1", -1)])
@pytest.mark.parametrize(("paid", "left"), [([], "100.00"), ([40], "60.00"), ([40, 30], "30.00"), ([40, 60], None), ([120], None)])
def test_ageing_accounts_for_partial_and_full_payments(get, number, sign, paid, left):
    invoice(number, 100)
    for amount in paid:
        named(number, sign * amount, day="2026-11-01")
    items = get("charts/overdue-ageing", to_date="2026-03-31")["items"]
    sides = (left, "0.00") if sign > 0 else ("0.00", left)
    assert [(i["receivables_eur"], i["payables_eur"]) for i in items] == ([sides] if left else [])


def test_ageing_shows_a_missing_rate_as_unknown(get):
    invoice("RE-1", 100, "USD")
    (item,) = get("charts/overdue-ageing")["items"]
    assert (item["receivables_eur"], item["payables_eur"]) == (None, "0.00")


def test_ageing_has_one_row_per_document_however_many_payments(get):
    invoice("RE-1", 100)
    for _ in range(4):
        pay("RE-1", 10)
    (item,) = get("charts/overdue-ageing")["items"]
    assert item["receivables_eur"] == "60.00"


@pytest.mark.parametrize(
    ("to_date", "age", "days"),
    [
        ("2026-01-31", "Not overdue", 0),
        ("2026-02-01", "1-30 days", 1),
        ("2026-03-02", "1-30 days", 30),
        ("2026-03-03", "31-60 days", 31),
        ("2026-04-01", "31-60 days", 60),
        ("2026-04-02", "61-90 days", 61),
        ("2026-05-01", "61-90 days", 90),
        ("2026-05-02", "More than 90 days", 91),
    ],
)
def test_ageing_boundaries(get, to_date, age, days):
    invoice("RE-1", 100, day="2026-01-10", due="2026-01-31")
    (item,) = get("charts/overdue-ageing", to_date=to_date)["items"]
    assert (item["age"], item["days_overdue"]) == (age, days)


def test_invoice_without_due_date_or_partner(get):
    invoice("RE-1", 100, due=None, partner="")
    (item,) = get("charts/overdue-ageing")["items"]
    assert (item["age"], item["days_overdue"], item["due_date"]) == ("Not overdue", 0, None)
    assert item["partner_number"] is item["partner_name"] is None


def test_top_customers_are_ranked_by_invoices_minus_credit_notes(get, book):
    items = get("charts/top-customers", **Q1)["items"]
    assert [
        (i["partner_number"], i["partner_name"], i["invoice_count"], i["total_invoiced_eur"], i["paid_amount_eur"], i["outstanding_amount_eur"])
        for i in items
    ] == [
        ("K2", "Name K2", 1, "200.00", "50.00", "150.00"),
        ("K1", "Name K1", 2, "70.00", "100.00", "-30.00"),
    ]
    assert [i["partner_number"] for i in get("charts/top-customers", limit=1, **Q1)["items"]] == ["K2"]
    assert [i["partner_number"] for i in get("charts/top-customers", limit=1)["items"]] == ["K1"]


def test_top_customers_convert_credit_notes_to_eur(get):
    rate("2026-01-01", "2")
    invoice("RE-1", 100, "USD")
    invoice("RE-2", -40, "USD")
    (item,) = get("charts/top-customers")["items"]
    assert (item["total_invoiced_eur"], item["outstanding_amount_eur"]) == ("30.00", "30.00")


def test_top_suppliers_contain_supplier_invoices_only(get, book):
    invoice("ER-2", -30, day="2026-03-01")
    items = get("charts/top-suppliers", **Q1)["items"]
    assert [(i["partner_number"], i["invoice_count"], i["total_invoiced_eur"], i["outstanding_amount_eur"]) for i in items] == [
        ("L1", 1, "80.00", "80.00")
    ]


def test_top_lists_have_a_stable_order_and_put_unknown_totals_last(get):
    invoice("RE-1", 100, partner="K2")
    invoice("RE-2", 100, partner="K1")
    assert [i["partner_number"] for i in get("charts/top-customers")["items"]] == ["K1", "K2"]
    sql("UPDATE invoices SET currency = 'USD' WHERE partner_no = 'K1'")
    items = get("charts/top-customers")["items"]
    assert [(i["partner_number"], i["total_invoiced_eur"]) for i in items] == [("K2", "100.00"), ("K1", None)]


def test_top_lists_skip_invoices_of_the_wrong_kind(get):
    invoice("RE-1", 100, partner="L1")
    invoice("RE-2", 100, partner="")
    assert get("charts/top-customers")["items"] == get("charts/top-suppliers")["items"] == []


def test_transaction_matching(get):
    rate("2026-01-19", "2")
    rate("2026-01-21", "4")
    invoice("RE-1", 100)
    invoice("ER-1", 50)
    pay("RE-1", 100)
    named("ER-1", -50)
    pay(None, 10)  # marked matched, but no invoice
    pay(None, 100, "USD", status="suggested")
    pay(None, -20, status="manual_review")
    pay(None, 5, "GBP", status="unmatched")
    body = get("charts/bank-reconciliation")
    assert [
        (i["status"], i["transaction_count"], i["total_amount_eur"], i["missing_fx_rate_count"])
        for i in body["items"]
    ] == [
        ("matched", 2, "150.00", 0),
        ("suggested", 1, "50.00", 0),
        ("unmatched", 2, "10.00", 1),
        ("manual_review", 1, "20.00", 0),
    ]
    assert body["missing_fx_rate_count"] == 1


def statuses(get, **params):
    items = get("charts/bank-reconciliation", **params)["items"]
    return {i["status"]: i["transaction_count"] for i in items if i["transaction_count"]}


@pytest.mark.parametrize("assign", [named, pay], ids=["reference", "confirmed"])
@pytest.mark.parametrize(("number", "sign"), [("RE-1", 1), ("ER-1", -1)])
@pytest.mark.parametrize(
    ("payments", "expected"),
    [
        ([100], {"matched": 1}),
        ([40, 60], {"matched": 2}),
        (["99.99"], {"manual_review": 1}),
        (["100.01"], {"manual_review": 1}),
        ([40], {"manual_review": 1}),
        ([100, 20], {"manual_review": 2}),
    ],
)
def test_matched_requires_an_equal_amount(get, assign, number, sign, payments, expected):
    invoice(number, 100)
    for amount in payments:
        assign(number, sign * Decimal(amount))
    assert statuses(get) == expected


def test_refund_of_a_credit_note_is_matched_if_equal(get):
    invoice("RE-1", -30)
    invoice("RE-2", -30)
    named("RE-1", -30)
    named("RE-2", -10)
    assert statuses(get) == {"matched": 1, "manual_review": 1}


def test_split_payment_is_matched_only_if_every_invoice_is_equal(get):
    invoice("RE-1", 100)
    invoice("RE-2", 50)
    named("RE-1 RE-2", 150)
    assert statuses(get) == {"matched": 1}
    named("RE-2", 1)
    assert statuses(get) == {"manual_review": 2}


def test_equal_figure_in_another_currency_is_not_equal(get):
    rate("2026-01-01", "2")
    invoice("RE-1", 100)
    named("RE-1", 100, "USD")
    assert statuses(get) == {"manual_review": 1}


def test_equality_counts_payments_outside_the_range(get):
    invoice("RE-1", 100)
    named("RE-1", 40, day="2026-01-20")
    named("RE-1", 60, day="2026-05-20")
    assert statuses(get, to_date="2026-01-31") == {"matched": 1}


def test_equal_amount_rule_does_not_change_balances(get):
    invoice("RE-1", 100)
    named("RE-1", 40)
    assert statuses(get) == {"manual_review": 1}
    assert kpi(get, "outstanding_receivables") == 60.0
    (item,) = get("charts/overdue-ageing")["items"]
    assert item["receivables_eur"] == "60.00"
    (row,) = sql("SELECT * FROM vw_unmatched_payments")
    assert row["review_reason"] == "amount_differs"


def test_transaction_matching_without_any_rate_is_null(get):
    pay(None, 5, "GBP", status="unmatched")
    items = {i["status"]: i for i in get("charts/bank-reconciliation")["items"]}
    assert items["unmatched"]["total_amount_eur"] is None
    assert items["matched"]["total_amount_eur"] == "0.00"


def test_split_payment_counts_once(get):
    invoice("RE-1", 100)
    invoice("RE-2", 50)
    named("RE-1 RE-2", 150)
    item = get("charts/bank-reconciliation")["items"][0]
    assert (item["transaction_count"], item["total_amount_eur"]) == (1, "150.00")


def test_transaction_matching_uses_booking_date(get):
    for day in ("2026-01-31", "2026-02-01", "2026-02-28", "2026-03-01"):
        pay(None, 1, day=day, status="unmatched")
    body = get("charts/bank-reconciliation", from_date="2026-02-01", to_date="2026-02-28")
    assert body["items"][2]["transaction_count"] == 2


def test_filters(get, book):
    rate("2026-01-01", "1.1")
    invoice("ER-2", 10, "USD", day="2026-02-02")
    body = get("filters")
    assert body["invoice_types"] == ["Gutschrift", "Rechnung"]
    assert body["transaction_statuses"] == ["completed", "partially_completed", "pending"]
    assert body["partner_types"] == ["customer", "supplier"]
    assert body["currencies"] == ["EUR", "USD"]
    assert (body["earliest_invoice_date"], body["latest_invoice_date"]) == ("2025-06-01", "2026-03-31")


def test_empty_database(get):
    sql("TRUNCATE partners CASCADE")
    metrics = kpis(get)
    assert metrics["total_invoiced_eur"] == metrics["overdue_payables_eur"] == 0.0
    assert metrics["total_invoices"] == metrics["import_errors"] == 0
    assert metrics["last_imported_at"] is metrics["latest_record_at"] is None
    for path in ("charts/invoice-trend", "charts/top-customers", "charts/top-suppliers", "charts/invoice-payment-status", "charts/overdue-ageing"):
        assert get(path)["items"] == []
    assert len(get("charts/bank-reconciliation")["items"]) == 4
    assert get("invoices/summary")["total_gross_amount_eur"] == "0.00"
    assert get("filters")["currencies"] == []


def test_responses_contain_no_raw_data(client, book):
    run(1, "COMPLETED_WITH_ERRORS", (2, "X"))
    sql("UPDATE import_errors SET raw_record = '{\"a\": \"SECRET\"}'")
    sql("UPDATE partners SET iban = 'SECRET', email = 'SECRET'")
    for path in ("kpi", "charts/overdue-ageing", "charts/invoice-payment-status", "charts/top-customers", "charts/top-suppliers"):
        assert "SECRET" not in client.get(f"/api/v1/dashboard/{path}").text


def test_view_model_matches_the_view():
    inspector = inspect(connection.get_engine())
    schema = connection.get_settings().db_schema
    for table in ViewBase.metadata.tables.values():
        actual = {c["name"]: c for c in inspector.get_columns(table.name, schema=schema)}
        assert set(table.c.keys()) <= set(actual)
        for column in table.c:
            assert column.type._type_affinity is actual[column.name]["type"]._type_affinity, column


def test_top_lists_skip_partners_without_invoices_in_the_period(get, book):
    items = get("charts/top-customers", from_date="2026-01-31", to_date="2026-01-31")["items"]
    assert [i["partner_number"] for i in items] == ["K2"]
    # K1 has only a credit note in March.
    (item,) = get("charts/top-customers", from_date="2026-03-01", to_date="2026-03-31")["items"]
    assert (item["partner_number"], item["total_invoiced_eur"]) == ("K1", "-30.00")


@pytest.mark.parametrize("status", ["unmatched", "suggested", "manual_review"])
def test_invoice_on_an_unconfirmed_transaction_settles_nothing(get, status):
    invoice("RE-1", 100)
    pay("RE-1", 100, status=status)
    assert kpi(get, "outstanding_receivables") == 100.0


def test_warnings_and_file_level_entries_are_not_counted_as_rejections(get):
    run(1, "COMPLETED_WITH_ERRORS", (2, "X"), (3, "WARNING_X"), (None, "X"))
    assert kpis(get)["import_errors"] == 1


def test_todo_list_has_exactly_the_payments_that_are_not_matched(get):
    invoice("RE-1", 100)
    invoice("RE-2", 100)
    named("RE-1", 100)
    named("RE-2", 40)
    named(None, 5)
    pay(None, 10)
    named("RE-1", 1, status="suggested")
    named("RE-1", 1, status="manual_review")
    found = statuses(get)
    assert found == {"matched": 1, "suggested": 1, "unmatched": 2, "manual_review": 2}
    assert len(sql("SELECT * FROM vw_unmatched_payments")) == sum(found.values()) - found["matched"]
