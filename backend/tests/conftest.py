"""Pytest fixtures for Talent Market Scout backend tests."""

from collections.abc import Generator
import os

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Ensure tests never depend on a developer's local .env database
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-pytest-only-32plus-bytes")

from app.core.config import get_settings
from app.database.base import Base
from app.database.session import get_db, reset_database_engine
from app.main import create_app


@pytest.fixture()
def test_session_factory(tmp_path) -> Generator[sessionmaker[Session], None, None]:
    """Create a fresh SQLite engine and sessionmaker per test."""
    db_file = tmp_path / "test_tms.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(test_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Direct SQLAlchemy session for tests that seed or assert DB rows directly."""
    session = test_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to yield a fresh test DB session per HTTP request."""
    get_settings.cache_clear()
    reset_database_engine()
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        session = test_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
