"""Dashboard validation and error handling without a database."""

import datetime as dt

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError, ProgrammingError

from api.auth import login_required
from api.dashboard_queries import Period, _months
from database import connection
from main import app
from tests.conftest import DummySession

CHARTS = [
    "invoice-trend",
    "overdue-ageing",
    "invoice-payment-status",
    "top-customers",
    "top-suppliers",
    "bank-reconciliation",
]
PATHS = ["kpi", "invoices/summary", "filters", *(f"charts/{name}" for name in CHARTS)]


class FailingSession(DummySession):
    def scalar(self, statement):
        raise self.error

    def execute(self, statement, params=None):
        raise self.error


@pytest.fixture
def session(monkeypatch):
    """Any query on this session fails the test."""
    dummy = FailingSession(AssertionError("unexpected query"))
    monkeypatch.setattr(connection, "get_session_factory", lambda: lambda: dummy)
    return dummy


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "query",
    [
        "from_date=2026-02-01&to_date=2026-01-31",
        "from_date=x",
        "to_date=31.01.2026",
        "to_date=1700000000",
        "from_date=2026-02-30",
    ],
)
def test_invalid_dates_return_422(client, session, path, query):
    assert client.get(f"/api/v1/dashboard/{path}?{query}").status_code == 422


@pytest.mark.parametrize(
    "target",
    [
        "invoices/summary?partner_type=x",
        "invoices/summary?transaction_status=x",
        "invoices/summary?invoice_type=x",
        "charts/top-customers?limit=0",
        "charts/top-customers?limit=101",
        "charts/top-suppliers?limit=0",
        "charts/top-suppliers?limit=x",
    ],
)
def test_invalid_parameters_return_422(client, session, target):
    separator = "&" if "?" in target else "?"
    url = f"/api/v1/dashboard/{target}{separator}to_date=2026-01-31"
    assert client.get(url).status_code == 422


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ProgrammingError("SECRET", None, Exception("SECRET")), 500),
        (OperationalError("SECRET", None, Exception("SECRET")), 503),
        (RuntimeError("SECRET"), 500),
    ],
)
def test_failures_return_no_values_and_no_details(session, path, error, status):
    session.error = error
    client = TestClient(app, raise_server_exceptions=False)
    response = client.get(f"/api/v1/dashboard/{path}")
    assert response.status_code == status
    assert set(response.json()) == {"detail"}
    assert "SECRET" not in response.text
    assert session.rolled_back
    assert session.closed


@pytest.mark.parametrize("path", PATHS)
def test_every_endpoint_requires_login(client, session, path):
    def deny():
        raise HTTPException(401, "Not authenticated")

    app.dependency_overrides[login_required] = deny
    assert client.get(f"/api/v1/dashboard/{path}").status_code == 401


@pytest.mark.parametrize("path", PATHS)
def test_every_endpoint_is_documented(path):
    operation = app.openapi()["paths"][f"/api/v1/dashboard/{path}"]["get"]
    assert operation["description"]
    assert {"from_date", "to_date"} <= {p["name"] for p in operation["parameters"]}
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert "$ref" in schema


def period(start, end):
    day = dt.date.fromisoformat
    return Period(start and day(start), end and day(end), dt.date(2026, 1, 1))


@pytest.mark.parametrize(
    ("start", "end", "found", "months"),
    [
        (None, None, [], []),
        (None, None, ["2026-03", "2026-01"], ["2026-01", "2026-02", "2026-03"]),
        ("2025-12-31", "2026-02-01", [], ["2025-12", "2026-01", "2026-02"]),
        ("2025-11-15", None, ["2026-01"], ["2025-11", "2025-12", "2026-01"]),
        (None, "2026-03-01", ["2026-01"], ["2026-01", "2026-02", "2026-03"]),
        ("0001-01-01", "9999-12-31", ["2026-02", "2026-01"], ["2026-01", "2026-02"]),
        ("2026-01-01", None, [], []),
    ],
)
def test_months_are_filled(start, end, found, months):
    assert _months(period(start, end), found) == months


def test_exactly_six_charts_and_no_second_group():
    paths = app.openapi()["paths"]
    charts = {path for path in paths if "/charts/" in path or "/top-" in path}
    assert charts == {f"/api/v1/dashboard/charts/{name}" for name in CHARTS}


@pytest.mark.parametrize(
    "path",
    [
        "charts/invoice-trend",
        "charts/top-customers",
        "dashboard/summary",
        "dashboard/top-customers",
        "dashboard/charts/invoice-status",
        "dashboard/charts/receivables-payables",
        "dashboard/charts/transaction-matching",
        "dashboard/charts/outstanding-balances",
        "dashboard/charts/import-results",
    ],
)
def test_removed_endpoints_are_gone(client, path):
    assert client.get(f"/api/v1/{path}").status_code == 404


def test_kpi_sql_reads_tables_only_and_binds_every_value():
    from queries import kpi_queries

    for query in (kpi_queries.INVOICE_KPIS, kpi_queries.BALANCE_KPIS, kpi_queries.IMPORT_KPIS):
        assert "vw_" not in query.text
        assert set(query.compile().params) <= {"from_date", "to_date", "reference_date"}
