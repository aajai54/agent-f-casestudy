"""API against real PostgreSQL. All data here is made up."""

import os

import pytest
from sqlalchemy import Numeric, String, inspect, text

import models
from database import connection

pytestmark = pytest.mark.skipif(
    "TEST_POSTGRES_HOST" not in os.environ, reason="TEST_POSTGRES_* is not set"
)

LISTS = ["import-history", "import-errors", "invoices", "partners", "fx-rates", "chart-of-accounts", "bank-transactions"]
UNMAPPED = {"users": {"password_hash", "session_token", "session_expiry", "updated_at", "last_login_at"}}


@pytest.fixture
def sql():
    def run(statement, **params):
        with connection.get_engine().begin() as c:
            c.execute(text(statement), params)

    return run


@pytest.fixture
def data(sql):
    for n in (1, 2):
        sql(
            "INSERT INTO import_history (id, batch_name, source_file, file_hash, source_format, started_at) "
            "VALUES (:id, :n, 'f.csv', repeat('a', 64), 'csv', :at)",
            id=f"00000000-0000-0000-0000-00000000000{n}", n=str(n), at=f"2026-01-0{n}T23:30:00Z",
        )  # fmt: skip
        sql(
            "INSERT INTO import_errors (batch_id, source_file, error_code, error_message, raw_record, created_at) "
            "VALUES (:id, 'f.csv', 'C', 'm', '{\"secret\": 1}', :at)",
            id=f"00000000-0000-0000-0000-00000000000{n}", at=f"2026-01-0{n}T23:30:00Z",
        )  # fmt: skip
        sql("INSERT INTO partners (partner_no, name, partner_type, created_date, source_file, source_row) VALUES (:k, 'n', 'customer', :d, 'f', 2)", k=f"K{n}", d=f"2026-01-0{n}")
        sql("INSERT INTO fx_rates (rate_date, currency, rate, source_file, source_row) VALUES (:d, 'USD', 1.0825, 'f', 2)", d=f"2026-01-0{n}")
        sql("INSERT INTO chart_of_accounts (account_code, name, account_type, source_file, source_row, created_at) VALUES (:k, 'n', 'asset', 'f', 2, :at)", k=str(n), at=f"2026-01-0{n}T23:30:00Z")
        sql("INSERT INTO invoices (direction, invoice_no, partner_no, invoice_date, currency, net_amount, vat_rate_pct, vat_amount, gross_amount, document_type, status, source_file, source_row) VALUES ('receivable', :k, 'K1', :d, 'EUR', 0.10, 0, 0, 0.10, 'Rechnung', 's', 'f', 2)", k=f"RE-{n}", d=f"2026-01-0{n}")
        sql("INSERT INTO bank_transactions (transaction_type, external_tx_id, booking_date, currency, amount, source_file, source_row) VALUES ('debit', :k, :d, 'EUR', 0.10, 'f', 1)", k=str(n), d=f"2026-01-0{n}")


def test_models_match_the_tables():
    inspector = inspect(connection.get_engine())
    schema = connection.get_settings().db_schema
    for table in models.Base.metadata.tables.values():
        actual = {c["name"]: c for c in inspector.get_columns(table.name, schema=schema)}
        assert set(table.c.keys()) == set(actual) - UNMAPPED.get(table.name, set())
        for column in table.c:
            real = actual[column.name]
            assert column.nullable == real["nullable"], column
            assert column.type._type_affinity is real["type"]._type_affinity, column
            if isinstance(column.type, Numeric):
                assert (column.type.precision, column.type.scale) == (real["type"].precision, real["type"].scale)
            elif isinstance(column.type, String):
                assert column.type.length == real["type"].length, column


@pytest.mark.parametrize("name", LISTS)
def test_empty_tables(client, name):
    body = client.get(f"/api/v1/{name}").json()
    assert body["items"] == []
    assert body["pagination"] == {"page": 1, "count": 100, "total": 0, "total_pages": 0}


@pytest.mark.parametrize("name", LISTS)
def test_pages_cover_every_record_once(client, data, name):
    pages = [client.get(f"/api/v1/{name}?count=1&page={n}").json() for n in (1, 2, 3)]
    assert [len(page["items"]) for page in pages] == [1, 1, 0]
    assert pages[0]["items"] != pages[1]["items"]
    assert all(page["pagination"]["total"] == page["pagination"]["total_pages"] == 2 for page in pages)
    assert client.get(f"/api/v1/{name}").json()["items"] == [*pages[0]["items"], *pages[1]["items"]]


@pytest.mark.parametrize("name", LISTS)
@pytest.mark.parametrize(
    ("query", "total"),
    [
        ("date_from=2026-01-01&date_until=2026-01-01", 1),
        ("date_from=2026-01-02&date_until=2026-01-02", 1),
        ("date_from=2026-01-01&date_until=2026-01-02", 2),
        ("date_from=2026-01-02", 1),
        ("date_until=2026-01-01", 1),
        ("date_until=2025-12-31", 0),
        ("date_from=0001-01-01&date_until=9999-12-31", 2),
        ("page=1000000000&count=500", 2),
    ],
)
def test_inclusive_dates(client, data, name, query, total):
    response = client.get(f"/api/v1/{name}?{query}")
    assert response.status_code == 200
    assert response.json()["pagination"]["total"] == total


def test_history_is_newest_first(client, data):
    items = client.get("/api/v1/import-history").json()["items"]
    assert [item["batch_name"] for item in items] == ["2", "1"]


def test_errors_by_run(client, data):
    run = "00000000-0000-0000-0000-000000000002"
    body = client.get(f"/api/v1/import-errors?import_run_id={run}").json()
    assert [item["batch_id"] for item in body["items"]] == [run]
    assert body["pagination"]["total"] == 1
    other = client.get("/api/v1/import-errors?import_run_id=00000000-0000-0000-0000-000000000009")
    assert other.json()["items"] == []


def test_me(client):
    response = client.get("/api/v1/users/me")
    assert response.status_code == 200
    assert set(response.json()) == {"email", "name"}


def test_me_without_users(client, sql):
    sql("ALTER TABLE users RENAME TO users_hidden")
    sql("CREATE TABLE users (LIKE users_hidden)")
    try:
        assert client.get("/api/v1/users/me").status_code == 404
    finally:
        sql("DROP TABLE users")
        sql("ALTER TABLE users_hidden RENAME TO users")


def test_missing_bank_transactions_table(client, sql):
    sql("ALTER TABLE bank_transactions RENAME TO hidden")
    try:
        response = client.get("/api/v1/bank-transactions")
    finally:
        sql("ALTER TABLE hidden RENAME TO bank_transactions")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert client.get("/api/v1/bank-transactions").status_code == 200


def test_connections_are_returned_to_one_pool(client, data):
    engine = connection.get_engine()
    for _ in range(30):  # more than the pool could serve if any leaked
        assert client.get("/api/v1/invoices").status_code == 200
        assert client.get("/api/v1/invoices?page=0").status_code == 422
    assert connection.get_engine() is engine
    assert engine.pool.checkedout() == 0
