"""Database settings, engine and session handling.

The engine and settings are created lazily, so importing this module neither
requires configuration nor connects to PostgreSQL. One engine, and therefore one
connection pool, is shared by the whole process.
"""

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class DatabaseConfigurationError(RuntimeError):
    """The POSTGRES_* settings are missing or invalid."""


class Settings(BaseSettings):
    """Environment variables take precedence over backend/.env."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="POSTGRES_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    db: str = Field(min_length=1)
    user: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    host: str = Field(min_length=1)
    port: int = Field(ge=1, le=65535)
    # Not named 'schema', which would shadow a BaseModel attribute. The pattern
    # keeps the value safe to pass as a connection option.
    db_schema: str = Field(
        validation_alias="POSTGRES_SCHEMA", pattern=r"^[a-z_][a-z0-9_]{0,62}$"
    )

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in credentials.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.db,
        )


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        fields = ", ".join(
            sorted(
                "POSTGRES_" + str(e["loc"][0]).upper().removeprefix("POSTGRES_")
                for e in exc.errors()
            )
        )
        raise DatabaseConfigurationError(
            f"Missing or invalid database settings: {fields}. See .env.example."
        ) from None


@lru_cache
def get_engine() -> Engine:
    """Return the process-wide engine. Connections open on first use."""
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        hide_parameters=True,  # keep financial data out of SQL errors and logs
        connect_args={
            "connect_timeout": 5,
            "options": f"-csearch_path={settings.db_schema},public",
        },
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """A session that rolls back on error and always closes. The caller commits."""
    session = get_session_factory()()
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request, on the shared engine."""
    with session_scope() as session:
        yield session
