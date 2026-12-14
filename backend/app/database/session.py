"""
Database engine, session factory, FastAPI dependency, and health check.

Uses `DATABASE_URL` (pooled Neon PostgreSQL URL in production) for SQLAlchemy
application tables. LangGraph checkpoints use `CHECKPOINT_DATABASE_URL` separately
in Phase 2.
"""

from collections.abc import Generator
import logging

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine | None:
    """
    Lazily create and cache the SQLAlchemy engine.

    Returns None if `DATABASE_URL` is not configured so the application can still
    start for basic health checks and frontend development.
    """
    global _engine, _SessionLocal
    if _engine is not None:
        return _engine

    settings = get_settings()
    db_url = settings.get_sqlalchemy_database_url()
    if not db_url:
        return None

    connect_args: dict[str, object] = {}
    if db_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    _engine = create_engine(
        db_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )
    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    return _engine


def get_session_factory() -> sessionmaker[Session] | None:
    """Return the configured sessionmaker, initializing the engine if needed."""
    if _SessionLocal is None:
        get_engine()
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session and closes it after use."""
    session_factory = get_session_factory()
    if session_factory is None:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in your .env file."
        )
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> dict[str, str]:
    """
    Verify database connectivity by executing `SELECT 1`.

    Returns a status dictionary safe to expose from `/health`.
    """
    engine = get_engine()
    if engine is None:
        return {"status": "unconfigured", "detail": "DATABASE_URL is not set"}

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "detail": "connected"}
    except Exception as exc:  # noqa: BLE001
        logger.error("Database health check failed", extra={"extra_data": {"error": str(exc)}})
        return {"status": "error", "detail": "Database connection failed"}


def reset_database_engine() -> None:
    """Dispose and clear cached engine/sessionmaker (useful in tests)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
