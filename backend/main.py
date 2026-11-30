"""FastAPI application entry point.

Nothing here connects to PostgreSQL or creates tables at startup.
"""

import logging

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import Session

from api.dashboard import router as dashboard_router
from api.v1 import router as v1_router
from database.connection import DatabaseConfigurationError, get_db
from schemas import StatusResponse

APPLICATION_NAME = "accounting-migration-engine"

logger = logging.getLogger(__name__)

app = FastAPI(title="Accounting Migration Engine", version="0.1.0")
app.include_router(dashboard_router)
app.include_router(v1_router)


@app.exception_handler(DatabaseConfigurationError)
@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeoutError)
def database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    """Map database availability failures to 503.

    Driver messages can contain host and user names, so they are neither logged
    nor returned. Configuration errors only name settings and are safe to log.
    """
    detail = (
        str(exc)
        if isinstance(exc, DatabaseConfigurationError)
        else type(exc).__name__
    )
    logger.error("Database unavailable on %s: %s", request.url.path, detail)
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=503, content={"detail": "Service unavailable"})
    body = StatusResponse(status="unavailable", application=APPLICATION_NAME)
    return JSONResponse(status_code=503, content=body.model_dump())


@app.exception_handler(SQLAlchemyError)
def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Any other database failure, such as a missing table (SQLSTATE 42P01)."""
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    logger.error(
        "Database error on %s: %s, SQLSTATE %s",
        request.url.path,
        type(exc).__name__,
        sqlstate,
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Last resort. The server logs the traceback itself."""
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health", tags=["operations"])
def health() -> StatusResponse:
    """Liveness probe; does not touch the database."""
    return StatusResponse(status="ok", application=APPLICATION_NAME)


@app.get("/readyz", tags=["operations"], responses={503: {"model": StatusResponse}})
def readyz(db: Session = Depends(get_db)) -> StatusResponse:
    """Readiness probe; fails with 503 when PostgreSQL cannot be queried."""
    db.execute(text("SELECT 1"))
    return StatusResponse(status="ok", application=APPLICATION_NAME)
