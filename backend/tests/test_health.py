import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from database.connection import get_db
from main import app
from tests.conftest import DummySession

OK = {"status": "ok", "application": "accounting-migration-engine"}
UNAVAILABLE = {"status": "unavailable", "application": "accounting-migration-engine"}


def test_health_works_without_database_configuration(client, monkeypatch):
    monkeypatch.delenv("POSTGRES_PASSWORD")
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == OK


def test_readyz_queries_database(client):
    session = DummySession()
    app.dependency_overrides[get_db] = lambda: session
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == OK
    assert session.statements == ["SELECT 1"]


@pytest.mark.parametrize(
    "error",
    [
        OperationalError(None, None, Exception("user=secret_user")),
        PoolTimeoutError("pool exhausted for secret_user"),
    ],
)
def test_readyz_returns_503_without_leaking_details(client, caplog, error):
    app.dependency_overrides[get_db] = lambda: DummySession(error)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == UNAVAILABLE
    assert "secret_user" not in caplog.text


def test_readyz_returns_503_when_settings_are_missing(client, monkeypatch, caplog):
    monkeypatch.delenv("POSTGRES_PASSWORD")
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == UNAVAILABLE
    assert "POSTGRES_PASSWORD" in caplog.text
