"""Tests for the /health endpoint."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.database.session import reset_database_engine
from app.main import create_app


def test_health_starts_without_keys_or_database(monkeypatch) -> None:
    """App should start and respond on /health even without API keys or DATABASE_URL."""
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    reset_database_engine()

    app = create_app()
    with TestClient(app) as test_client:
        response = test_client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["status"] == "unconfigured"
    assert body["llm"]["primary_provider"] == "gemini"
    assert body["llm"]["fallback_provider"] == "groq"
    assert body["llm"]["primary_configured"] is False
    assert body["llm"]["fallback_configured"] is False

    get_settings.cache_clear()
    reset_database_engine()
