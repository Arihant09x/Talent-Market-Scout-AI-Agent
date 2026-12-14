"""Tests for the centralized LLMService and secret redaction."""

from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.core.exceptions import LLMConfigurationError
from app.core.logging import redact_secrets
from app.services.llm_service import LLMService


def test_llm_service_requires_credentials_when_invoked() -> None:
    """Attempting an AI call without keys must raise a clear configuration error."""
    settings = Settings(
        _env_file=None,
        gemini_api_key=None,
        groq_api_key=None,
    )
    service = LLMService(settings=settings)

    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        service.get_chat_model("gemini")

    with pytest.raises(LLMConfigurationError, match="GROQ_API_KEY"):
        service.get_chat_model("groq")

    with pytest.raises(LLMConfigurationError, match="No LLM provider credentials"):
        service.invoke_with_fallback("Hello")


def test_llm_service_uses_primary_gemini_first(monkeypatch) -> None:
    """Primary Gemini provider is used first and recorded in metadata."""
    settings = Settings(
        _env_file=None,
        primary_llm_provider="gemini",
        gemini_api_key="AIzaFakeKeyForUnitTest1234567890",
        gemini_model="gemini-2.5-flash",
        fallback_llm_provider="groq",
        groq_api_key="gsk_FakeKeyForUnitTest1234567890",
        groq_model="llama-3.3-70b-versatile",
    )
    service = LLMService(settings=settings)

    class FakeModel:
        def invoke(self, _messages):
            return SimpleNamespace(content="Gemini response")

    monkeypatch.setattr(service, "get_chat_model", lambda provider=None, temperature=0.2: FakeModel())

    result = service.invoke_with_fallback("Test prompt")
    assert result.content == "Gemini response"
    assert result.provider_used == "gemini"
    assert result.model_used == "gemini-2.5-flash"
    assert result.used_fallback is False
    assert result.retry_count == 0


def test_llm_service_falls_back_to_groq_when_gemini_fails(monkeypatch) -> None:
    """When Gemini raises an error, invoke_with_fallback retries with Groq."""
    settings = Settings(
        _env_file=None,
        primary_llm_provider="gemini",
        gemini_api_key="AIzaFakeKeyForUnitTest1234567890",
        gemini_model="gemini-2.5-flash",
        fallback_llm_provider="groq",
        groq_api_key="gsk_FakeKeyForUnitTest1234567890",
        groq_model="llama-3.3-70b-versatile",
    )
    service = LLMService(settings=settings)

    class FailingGeminiModel:
        def invoke(self, _messages):
            raise RuntimeError("Simulated Gemini outage")

    class WorkingGroqModel:
        def invoke(self, _messages):
            return SimpleNamespace(content="Groq fallback response")

    def fake_get_chat_model(provider=None, temperature=0.2):
        if provider == "gemini":
            return FailingGeminiModel()
        return WorkingGroqModel()

    monkeypatch.setattr(service, "get_chat_model", fake_get_chat_model)

    result = service.invoke_with_fallback("Test prompt")
    assert result.content == "Groq fallback response"
    assert result.provider_used == "groq"
    assert result.model_used == "llama-3.3-70b-versatile"
    assert result.used_fallback is True
    assert result.retry_count >= 1


def test_redact_secrets_masks_api_keys() -> None:
    """Log secret redaction should mask Gemini and Groq API key patterns."""
    raw = "Failed with AIzaSyDummyKey123456789012345 and gsk_DummyGroqKey123456789012345"
    redacted = redact_secrets(raw)
    assert "AIzaSy" not in redacted
    assert "gsk_" not in redacted
    assert "[REDACTED]" in redacted
