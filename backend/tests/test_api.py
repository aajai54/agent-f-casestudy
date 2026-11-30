"""List and user endpoints against a dummy session. All data here is made up."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError, ProgrammingError

from api.auth import login_required
from database import connection
from main import app
from schemas.api import mask_iban
from tests.conftest import DummySession
from tests.test_dashboard import PATHS as DASHBOARD_PATHS

RUN = UUID("00000000-0000-0000-0000-000000000001")
NOW = dt.datetime(2026, 1, 31, tzinfo=dt.UTC)
LISTS = [
    "import-history",
    "import-errors",
    "invoices",
    "partners",
    "fx-rates",
    "chart-of-accounts",
    "bank-transactions",
]
LINEAGE = {"batch_id": RUN, "source_file": "f.csv", "source_row": 2, "created_at": NOW, "updated_at": NOW}
PARTNER = SimpleNamespace(
    **LINEAGE, partner_no="K1", name="Test", partner_type="customer", country=None, vat_id=None,
    iban="DE00 1234 5678 9012 3456 78", email=None, contact_person=None, city=None, created_date=None,
)  # fmt: skip
TRANSACTION = SimpleNamespace(
    **LINEAGE, id=1, external_tx_id="t1", booking_date=NOW.date(), value_date=None, currency="EUR",
    amount=Decimal("0.10"), transaction_type="debit", document_references=["RE-1"], counterparty_name=None, counterparty_iban="DE00123456789012345678",
    remittance_info=None, matched_invoice_no=None, account_code=None,
    reconciliation_status="unmatched", raw_payload={"secret": "SECRET"},
)  # fmt: skip
INVOICE = SimpleNamespace(
    **LINEAGE, invoice_no="RE-1", partner_no="K1", invoice_date=NOW.date(), due_date=None, currency="EUR",
    direction="receivable", net_amount=Decimal("1.00"), vat_rate_pct=Decimal(0), vat_amount=Decimal(0),
    gross_amount=Decimal("1.00"), document_type="Rechnung", description=None, status="open",
    offset_account_code=None,
)  # fmt: skip
ERROR = SimpleNamespace(
    id=1, batch_id=RUN, source_file="f.csv", source_row=2, business_key="K1", error_code="C",
    error_message="m", raw_record={"secret": "SECRET"}, created_at=NOW,
)  # fmt: skip
USER = SimpleNamespace(email="a@example.test", password_hash="SECRET", session_token="SECRET")


class ApiSession(DummySession):
    """Answers the count and the item query, and records both."""

    def __init__(self, rows=(), total=None, error=None):
        super().__init__(error)
        self.rows = list(rows)
        self.total = len(self.rows) if total is None else total
        self.queries = []

    def _record(self, statement):
        if self.error:
            raise self.error
        self.queries.append(statement.compile(dialect=postgresql.dialect()))

    def scalar(self, statement):
        self._record(statement)
        return self.total

    def scalars(self, statement):
        self._record(statement)
        return SimpleNamespace(all=lambda: self.rows, first=lambda: next(iter(self.rows), None))


@pytest.fixture
def use(monkeypatch):
    """Put a session behind the real get_db, so its cleanup is tested too."""

    def install(session):
        monkeypatch.setattr(connection, "get_session_factory", lambda: lambda: session)
        return session

    return install


def test_me_returns_only_email_and_name(client, use):
    session = use(ApiSession([USER]))
    response = client.get("/api/v1/users/me")
    assert response.status_code == 200
    assert response.json() == {"email": "a@example.test", "name": "Admin"}
    (query,) = session.queries
    assert "ORDER BY users.created_at, users.id" in str(query)
    assert "password" not in str(query)
    assert "session" not in str(query)


def test_me_returns_404_without_users(client, use):
    session = use(ApiSession())
    response = client.get("/api/v1/users/me")
    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}
    assert session.closed


@pytest.mark.parametrize("name", LISTS)
def test_empty_list_with_default_pagination(client, use, name):
    session = use(ApiSession())
    response = client.get(f"/api/v1/{name}")
    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "pagination": {"page": 1, "count": 100, "total": 0, "total_pages": 0},
    }
    items = session.queries[1]
    assert " ORDER BY " in str(items)
    assert sorted(items.params.values()) == [0, 100]
    assert session.closed


@pytest.mark.parametrize("name", LISTS)
def test_custom_page_is_applied_in_sql(client, use, name):
    session = use(ApiSession(total=250))
    response = client.get(f"/api/v1/{name}?page=3&count=40")
    expected = {"page": 3, "count": 40, "total": 250, "total_pages": 7}
    assert response.json()["pagination"] == expected
    assert sorted(session.queries[1].params.values()) == [40, 80]


@pytest.mark.parametrize(
    ("total", "count", "pages"), [(0, 100, 0), (1, 100, 1), (100, 100, 1), (101, 100, 2), (250, 100, 3)]
)
def test_total_pages(client, use, total, count, pages):
    use(ApiSession(total=total))
    body = client.get(f"/api/v1/invoices?count={count}").json()
    assert body["pagination"]["total_pages"] == pages


@pytest.mark.parametrize("name", LISTS)
@pytest.mark.parametrize(
    "query",
    [
        "page=0", "page=-1", "page=x", "page=99999999999", "count=0", "count=501", "count=1.5",
        "date_from=x", "date_from=1700000000", "date_from=31.01.2026", "date_until=2026-02-30",
        "date_from=2026-02-01&date_until=2026-01-31",
    ],
)  # fmt: skip
def test_invalid_parameters_return_422(client, use, name, query):
    session = use(ApiSession())
    assert client.get(f"/api/v1/{name}?{query}").status_code == 422
    assert session.queries == []


@pytest.mark.parametrize(
    ("name", "column"),
    [
        ("import-history", "import_history.started_at"),
        ("import-errors", "import_errors.created_at"),
        ("invoices", "invoices.invoice_date"),
        ("partners", "partners.created_date"),
        ("fx-rates", "fx_rates.rate_date"),
        ("chart-of-accounts", "chart_of_accounts.created_at"),
        ("bank-transactions", "bank_transactions.booking_date"),
    ],
)
def test_dates_filter_both_count_and_items(client, use, name, column):
    session = use(ApiSession())
    client.get(f"/api/v1/{name}?date_from=2026-01-01&date_until=2026-01-31")
    for query in session.queries:
        assert f"{column} >= " in str(query)
        assert f"{column} <" in str(query)


def test_last_possible_date_does_not_overflow(client, use):
    use(ApiSession())
    response = client.get("/api/v1/import-history?date_until=9999-12-31")
    assert response.status_code == 200


def test_errors_can_be_filtered_by_run(client, use):
    session = use(ApiSession([ERROR]))
    response = client.get(f"/api/v1/import-errors?import_run_id={RUN}")
    assert response.json()["items"][0]["batch_id"] == str(RUN)
    assert len(session.queries) == 2
    for query in session.queries:
        assert "import_errors.batch_id = " in str(query)
        assert RUN in query.params.values()


def test_invalid_run_id_returns_422(client, use):
    use(ApiSession())
    assert client.get("/api/v1/import-errors?import_run_id=x").status_code == 422


@pytest.mark.parametrize(
    ("name", "row"),
    [("partners", PARTNER), ("bank-transactions", TRANSACTION), ("import-errors", ERROR)],
)
def test_confidential_values_are_not_returned(client, use, name, row):
    session = use(ApiSession([row]))
    response = client.get(f"/api/v1/{name}")
    assert response.status_code == 200
    assert "SECRET" not in response.text
    assert "1234" not in response.text
    assert "raw_" not in str(session.queries[1])


def test_amounts_are_exact_strings(client, use):
    use(ApiSession([TRANSACTION]))
    item = client.get("/api/v1/bank-transactions").json()["items"][0]
    assert item["amount"] == "0.10"
    assert item["transaction_type"] == "debit"
    assert item["document_references"] == ["RE-1"]


def test_invoice_response_has_direction_but_no_batch_or_row(client, use):
    use(ApiSession([INVOICE]))
    item = client.get("/api/v1/invoices").json()["items"][0]
    assert item["direction"] == "receivable"
    assert item["source_file"] == "f.csv"
    assert "batch_id" not in item
    assert "source_row" not in item
    schema = app.openapi()["components"]["schemas"]["InvoiceResponse"]["properties"]
    assert not {"batch_id", "source_row"} & set(schema)


@pytest.mark.parametrize(
    ("value", "masked"),
    [(None, None), ("DE00 1234 5678 9012 3456 78", "DE00****5678"), ("DE001234", "****"), ("", "****")],
)
def test_iban_masking(value, masked):
    assert mask_iban(value) == masked


def api_routes():
    paths = app.openapi()["paths"]
    return [path for path in paths if path not in ("/health", "/readyz")]


def test_all_api_routes_are_under_v1():
    assert set(api_routes()) == {
        *(f"/api/v1/dashboard/{path}" for path in DASHBOARD_PATHS),
        "/api/v1/users/me",
        *(f"/api/v1/{name}" for name in LISTS),
    }


def test_login_required_allows_requests_by_default():
    assert login_required() is True
    paths = app.openapi()["paths"]
    assert all("parameters" not in paths[p]["get"] for p in ("/api/v1/users/me",))


@pytest.mark.parametrize("path", ["users/me", *LISTS])
def test_every_route_is_protected(client, use, path):
    """Replacing the placeholder must be enough to close every route."""
    from fastapi import HTTPException

    def deny():
        raise HTTPException(401, "Not authenticated")

    use(ApiSession([USER]))
    app.dependency_overrides[login_required] = deny
    assert client.get(f"/api/v1/{path}").status_code == 401


@pytest.mark.parametrize("path", ["users/me", *LISTS])
@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ProgrammingError("SECRET", None, Exception("SECRET")), 500),
        (OperationalError("SECRET", None, Exception("SECRET")), 503),
        (RuntimeError("SECRET"), 500),
    ],
)
def test_failures_are_safe_and_clean_up(use, caplog, path, error, status):
    session = use(ApiSession(error=error))
    response = TestClient(app, raise_server_exceptions=False).get(f"/api/v1/{path}")
    assert response.status_code == status
    assert set(response.json()) == {"detail"}
    assert "SECRET" not in response.text
    assert session.rolled_back
    assert session.closed
    if isinstance(error, ProgrammingError):
        assert "SECRET" not in caplog.text


def test_missing_bank_transactions_table_returns_500(client, use, caplog):
    class UndefinedTable(Exception):
        sqlstate = "42P01"

    use(ApiSession(error=ProgrammingError("SECRET", None, UndefinedTable())))
    response = client.get("/api/v1/bank-transactions")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "42P01" in caplog.text
