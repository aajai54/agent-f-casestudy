"""Runs against the database named by TEST_POSTGRES_*."""

import os

import pytest
from sqlalchemy import text

from database import connection


@pytest.fixture(autouse=True)
def isolated_database(monkeypatch, tmp_path):
    """Replaces the unit-test fixture that blocks all connections."""
    for name in ("DB", "USER", "PASSWORD", "HOST", "PORT", "SCHEMA"):
        monkeypatch.setenv(f"POSTGRES_{name}", os.environ[f"TEST_POSTGRES_{name}"])
    monkeypatch.setitem(connection.Settings.model_config, "env_file", None)
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path))
    assert os.environ["POSTGRES_DB"].endswith("_test"), "refusing to truncate this database"
    caches = (connection.get_session_factory, connection.get_engine, connection.get_settings)
    for cached in caches:
        cached.cache_clear()
    with connection.get_engine().begin() as c:
        c.execute(
            text(
                "TRUNCATE import_errors, bank_transactions, invoices, fx_rates, "
                "partners, chart_of_accounts, import_history"
            )
        )
    yield
    connection.get_engine().dispose()
    for cached in caches:
        cached.cache_clear()
