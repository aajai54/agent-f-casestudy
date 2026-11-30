from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError

from database import connection
from database.connection import (
    DatabaseConfigurationError,
    get_db,
    get_engine,
    get_session_factory,
    get_settings,
)
from main import app
from tests.conftest import DummySession


def test_dependency_can_be_overridden_and_session_is_closed(client):
    session = DummySession()

    def override():
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override
    assert client.get("/readyz").status_code == 200
    assert session.statements == ["SELECT 1"]
    assert session.closed


@pytest.mark.parametrize(
    ("error", "status"),
    [(None, 200), (OperationalError(None, None, Exception("down")), 503)],
)
def test_real_get_db_closes_session(client, monkeypatch, error, status):
    session = DummySession(error)
    monkeypatch.setattr(connection, "get_session_factory", lambda: lambda: session)
    assert client.get("/readyz").status_code == status
    assert session.closed


def test_engine_is_created_once_and_shared(monkeypatch):
    create = Mock(wraps=connection.create_engine)
    monkeypatch.setattr(connection, "create_engine", create)
    with get_session_factory()() as first, get_session_factory()() as second:
        assert first is not second
        assert first.get_bind() is second.get_bind() is get_engine()
    create.assert_called_once()


def test_database_url_comes_from_environment():
    url = get_settings().database_url
    assert url.drivername == "postgresql+psycopg"
    assert url.password == "p@ss/word"
    assert (url.username, url.host, url.port, url.database) == (
        "dummy_user",
        "db.invalid",
        5432,
        "dummy_db",
    )
    assert "p@ss" not in repr(get_settings())


def test_invalid_settings_are_named_without_values(monkeypatch):
    monkeypatch.setenv("POSTGRES_PORT", "not_a_port")
    monkeypatch.delenv("POSTGRES_HOST")
    with pytest.raises(DatabaseConfigurationError) as error:
        get_settings()
    assert "POSTGRES_HOST, POSTGRES_PORT" in str(error.value)
    assert "not_a_port" not in str(error.value)


@pytest.mark.parametrize("value", ["", "Upper", "a b", "x,public", "1abc", "a" * 64])
def test_invalid_schema_name_is_rejected(monkeypatch, value):
    monkeypatch.setenv("POSTGRES_SCHEMA", value)
    with pytest.raises(DatabaseConfigurationError, match="settings: POSTGRES_SCHEMA"):
        get_settings()


def test_missing_schema_name_is_rejected(monkeypatch):
    monkeypatch.delenv("POSTGRES_SCHEMA")
    with pytest.raises(DatabaseConfigurationError, match="settings: POSTGRES_SCHEMA"):
        get_settings()


def test_connections_use_the_configured_schema(monkeypatch):
    create = Mock(wraps=connection.create_engine)
    monkeypatch.setattr(connection, "create_engine", create)
    get_engine()
    options = create.call_args.kwargs["connect_args"]["options"]
    assert options == "-csearch_path=dummy_schema,public"
