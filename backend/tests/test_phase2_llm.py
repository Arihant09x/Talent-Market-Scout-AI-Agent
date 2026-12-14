"""Phase 2 tests for LLM provider manager, structured output repair, and tool calling."""

from types import SimpleNamespace

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field
import pytest

from app.core.config import Settings
from app.core.exceptions import LLMConfigurationError, LLMInvocationError
from app.services.llm_service import LLMService, classify_provider_error
from app.tools.adzuna_client import search_adzuna_jobs_tool


class SampleSchema(BaseModel):
    role: str = Field(min_length=2)
    count: int = Field(ge=1)


def _both_keys_settings() -> Settings:
    return Settings(
        _env_file=None,
        primary_llm_provider="gemini",
        gemini_api_key="AIzaFakeKeyForUnitTest1234567890",
        gemini_model="gemini-2.5-flash",
        fallback_llm_provider="groq",
        groq_api_key="gsk_FakeKeyForUnitTest1234567890",
        groq_model="llama-3.3-70b-versatile",
    )


def test_missing_gemini_key_uses_valid_groq_key(monkeypatch) -> None:
    """When Gemini key is missing but Groq key exists, Groq is used and recorded."""
    settings = Settings(
        _env_file=None,
        gemini_api_key=None,
        groq_api_key="gsk_FakeKeyForUnitTest1234567890",
    )
    service = LLMService(settings=settings, sleep_fn=lambda _: None)

    class FakeGroq:
        def invoke(self, _msgs):
            return SimpleNamespace(content="Groq response")

    monkeypatch.setattr(service, "get_chat_model", lambda provider=None, temperature=0.2: FakeGroq())
    res = service.invoke_with_fallback("Hello")
    assert res.provider_used == "groq"
    assert res.used_fallback is True
    assert res.fallback_reason == "gemini_key_missing"


def test_both_providers_failing_raises_error_without_fabricating(monkeypatch) -> None:
    """If both Gemini and Groq fail, raise LLMInvocationError instead of fabricating."""
    service = LLMService(settings=_both_keys_settings(), max_provider_retries=1, sleep_fn=lambda _: None)

    class FailingModel:
        def invoke(self, _msgs):
            raise RuntimeError("503 Service Unavailable")

    monkeypatch.setattr(service, "get_chat_model", lambda provider=None, temperature=0.2: FailingModel())
    with pytest.raises(LLMInvocationError):
        service.invoke_with_fallback("Hello")


def test_non_recoverable_error_does_not_switch_providers(monkeypatch) -> None:
    """Business/input ValueError must not trigger fallback to Groq."""
    service = LLMService(settings=_both_keys_settings(), max_provider_retries=1, sleep_fn=lambda _: None)
    called_providers: list[str] = []

    class BadInputModel:
        def invoke(self, _msgs):
            raise ValueError("Invalid prompt parameter")

    def fake_get(provider=None, temperature=0.2):
        called_providers.append(provider)
        return BadInputModel()

    monkeypatch.setattr(service, "get_chat_model", fake_get)
    with pytest.raises(LLMInvocationError):
        service.invoke_with_fallback("Hello")
    assert called_providers == ["gemini"]


def test_structured_output_repair_succeeds(monkeypatch) -> None:
    """Malformed structured output triggers bounded JSON repair on the provider."""
    service = LLMService(settings=_both_keys_settings(), max_provider_retries=0, sleep_fn=lambda _: None)

    class BrokenStructured:
        def invoke(self, _msgs):
            raise ValueError("Malformed JSON")

    class RepairingModel:
        def with_structured_output(self, _schema):
            return BrokenStructured()

        def invoke(self, _msgs):
            return SimpleNamespace(content='{"role": "Backend Engineer", "count": 12}')

    monkeypatch.setattr(service, "get_chat_model", lambda provider=None, temperature=0.1: RepairingModel())
    res = service.invoke_structured("Extract", SampleSchema)
    assert res.parsed_output == SampleSchema(role="Backend Engineer", count=12)
    assert res.provider_used == "gemini"


def test_tool_binding_works_with_fallback(monkeypatch) -> None:
    """Tool-calling interface binds LangChain tools and falls back to Groq on 429."""
    service = LLMService(settings=_both_keys_settings(), max_provider_retries=0, sleep_fn=lambda _: None)

    class RateLimitedGemini:
        def bind_tools(self, _tools):
            class Bound:
                def invoke(self, _msgs):
                    raise RuntimeError("429 ResourceExhausted")
            return Bound()

    class WorkingGroq:
        def bind_tools(self, _tools):
            class Bound:
                def invoke(self, _msgs):
                    return SimpleNamespace(content="Tool call planned", tool_calls=[])
            return Bound()

    def fake_get(provider=None, temperature=0.1):
        return RateLimitedGemini() if provider == "gemini" else WorkingGroq()

    monkeypatch.setattr(service, "get_chat_model", fake_get)
    res = service.invoke_with_tools([HumanMessage(content="Search jobs")], [search_adzuna_jobs_tool])
    assert res.provider_used == "groq"
    assert res.used_fallback is True


def test_error_classifier() -> None:
    assert classify_provider_error(RuntimeError("429 rate limit")) == "rate_limit"
    assert classify_provider_error(RuntimeError("Request timed out")) == "timeout"
    assert classify_provider_error(RuntimeError("503 Service Unavailable")) == "server_error"
    assert classify_provider_error(LLMConfigurationError("missing")) == "non_recoverable"
