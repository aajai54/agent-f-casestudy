"""Shared fixtures. No test may open a real PostgreSQL connection."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from database import connection
from main import app


class DummySession:
    """Minimal stand-in for a SQLAlchemy session."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.statements: list[str] = []
        self.closed = False
        self.rolled_back = False

    def execute(self, statement) -> None:
        self.statements.append(str(statement))
        if self.error:
            raise self.error

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        self.closed = True


def _clear_caches() -> None:
    connection.get_session_factory.cache_clear()
    connection.get_engine.cache_clear()
    connection.get_settings.cache_clear()


@pytest.fixture(autouse=True)
def isolated_database(monkeypatch):
    """Use dummy settings, ignore .env, and fail on any real connection attempt."""

    def refuse(*args, **kwargs):
        pytest.fail("test attempted a real PostgreSQL connection")

    monkeypatch.setattr(psycopg.Connection, "connect", refuse)
    monkeypatch.setitem(connection.Settings.model_config, "env_file", None)
    for name, value in {
        "DB": "dummy_db",
        "USER": "dummy_user",
        "PASSWORD": "p@ss/word",
        "HOST": "db.invalid",
        "PORT": "5432",
        "SCHEMA": "dummy_schema",
    }.items():
        monkeypatch.setenv(f"POSTGRES_{name}", value)
    _clear_caches()
    yield
    app.dependency_overrides.clear()
    # Tests may have patched these functions; undo that before clearing.
    monkeypatch.undo()
    _clear_caches()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
