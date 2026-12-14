"""
Centralized LLM Provider Manager for Talent Market Scout.

Architecture:
- Gemini (`langchain-google-genai`) is always the PRIMARY provider by default.
- Groq (`langchain-groq`) is the SECONDARY/FALLBACK provider.
- Bounded retries with exponential backoff + jitter handle transient issues.
- Fallback to Groq happens ONLY for recoverable provider errors (rate limits,
  5xx errors, timeouts, temporary unavailability) or when the Gemini key is
  missing while a valid Groq key exists.
- Supports plain text invocation, tool calling, and structured Pydantic v2
  output with bounded malformed-output repair.
- Never logs API keys, authorization headers, or secrets.
"""

from dataclasses import dataclass, field
import json
import logging
import random
import time
from typing import Any, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, LLMConfigurationError, LLMInvocationError

logger = logging.getLogger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

RECOVERABLE_CATEGORIES = {
    "rate_limit",
    "timeout",
    "server_error",
    "unavailable",
    "invalid_structured_output",
}


@dataclass(frozen=True)
class LLMInvocationResult:
    """Result of an LLM invocation, including full provider audit metadata."""

    content: str
    provider_used: str
    model_used: str
    used_fallback: bool
    retry_count: int
    attempt_count: int = 1
    latency_ms: int = 0
    failure_category: str | None = None
    fallback_reason: str | None = None
    parsed_output: Any = None
    raw_response: Any = None
    events: list[dict[str, Any]] = field(default_factory=list)


def classify_provider_error(exc: Exception) -> str:
    """
    Classify an exception into a recoverable or non-recoverable category.

    Non-recoverable errors (invalid user input, business rules, missing config)
    must NOT trigger a provider fallback.
    """
    if isinstance(exc, (LLMConfigurationError, ValueError, AppError)):
        return "non_recoverable"

    if isinstance(exc, (ValidationError, json.JSONDecodeError)):
        return "invalid_structured_output"

    msg = str(exc).lower()
    exc_name = type(exc).__name__.lower()

    if "429" in msg or "rate limit" in msg or "ratelimit" in msg or "quota" in msg or "resourceexhausted" in exc_name:
        return "rate_limit"
    if "timeout" in msg or "timed out" in msg or "deadline" in msg:
        return "timeout"
    if any(code in msg for code in ("500", "502", "503", "504", "internal server error", "bad gateway", "service unavailable")):
        return "server_error"
    if any(term in msg for term in ("connection", "temporarily unavailable", "overloaded", "unavailable")):
        return "unavailable"
    if "api key" in msg or "authentication" in msg or "401" in msg or "403" in msg or "permission" in msg:
        return "non_recoverable"

    # Default unknown provider exceptions to unavailable so transient SDK errors can recover
    return "unavailable"


def _backoff_with_jitter(attempt: int, base_seconds: float = 0.5, max_seconds: float = 4.0) -> float:
    """Compute bounded exponential backoff with random jitter."""
    delay = min(max_seconds, base_seconds * (2 ** max(0, attempt - 1)))
    return delay + random.uniform(0.05, 0.35)


class LLMService:
    """
    Centralized provider manager for Gemini (primary) and Groq (fallback).

    Both providers share one interface for plain text, tool calling, and
    validated Pydantic structured output.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        max_provider_retries: int = 2,
        sleep_fn: Any = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.max_provider_retries = max_provider_retries
        self._sleep = sleep_fn

    def get_model_name(self, provider: str) -> str:
        """Return the configured model name for the given provider."""
        normalized = provider.strip().lower()
        if normalized == "gemini":
            return self.settings.gemini_model
        if normalized == "groq":
            return self.settings.groq_model
        raise LLMConfigurationError(f"Unsupported LLM provider: '{provider}'.")

    def get_chat_model(
        self,
        provider: str | None = None,
        temperature: float = 0.2,
        timeout: float = 45.0,
    ) -> BaseChatModel:
        """
        Instantiate a LangChain chat model for the specified provider.

        Defaults to `PRIMARY_LLM_PROVIDER` when `provider` is omitted.
        Raises `LLMConfigurationError` if credentials are missing.
        """
        target_provider = (provider or self.settings.primary_llm_provider).strip().lower()

        if target_provider == "gemini":
            if not self.settings.is_provider_configured("gemini"):
                raise LLMConfigurationError(
                    "Gemini is configured as the target LLM provider, but GEMINI_API_KEY is missing. "
                    "Set GEMINI_API_KEY in your .env file to run AI operations."
                )
            assert self.settings.gemini_api_key is not None
            return ChatGoogleGenerativeAI(
                model=self.settings.gemini_model,
                google_api_key=self.settings.gemini_api_key.get_secret_value(),
                temperature=temperature,
                timeout=timeout,
            )

        if target_provider == "groq":
            if not self.settings.is_provider_configured("groq"):
                raise LLMConfigurationError(
                    "Groq is configured as the target LLM provider, but GROQ_API_KEY is missing. "
                    "Set GROQ_API_KEY in your .env file to run AI operations."
                )
            assert self.settings.groq_api_key is not None
            return ChatGroq(
                model=self.settings.groq_model,
                api_key=self.settings.groq_api_key.get_secret_value(),
                temperature=temperature,
                timeout=timeout,
            )

        raise LLMConfigurationError(f"Unsupported LLM provider: '{target_provider}'.")

    def invoke(
        self,
        messages: list[BaseMessage] | str,
        provider: str | None = None,
        temperature: float = 0.2,
    ) -> LLMInvocationResult:
        """Invoke a single provider once without automatic fallback."""
        target_provider = (provider or self.settings.primary_llm_provider).strip().lower()
        model_name = self.get_model_name(target_provider)
        chat_model = self.get_chat_model(provider=target_provider, temperature=temperature)

        start = time.perf_counter()
        response = chat_model.invoke(messages)
        latency_ms = int((time.perf_counter() - start) * 1000)
        content = response.content if isinstance(response.content, str) else str(response.content)

        return LLMInvocationResult(
            content=content,
            provider_used=target_provider,
            model_used=model_name,
            used_fallback=False,
            retry_count=0,
            attempt_count=1,
            latency_ms=latency_ms,
            raw_response=response,
        )

    def _resolve_provider_order(self) -> tuple[list[str], str | None]:
        """Determine which providers are configured and why fallback may be needed upfront."""
        primary = self.settings.primary_llm_provider.strip().lower()
        fallback = self.settings.fallback_llm_provider.strip().lower()

        primary_ready = self.settings.is_provider_configured(primary)
        fallback_ready = fallback != primary and self.settings.is_provider_configured(fallback)

        if not primary_ready and not fallback_ready:
            raise LLMConfigurationError(
                "No LLM provider credentials are configured. "
                "Set GEMINI_API_KEY (primary) and/or GROQ_API_KEY (fallback) in your .env file."
            )

        if not primary_ready and fallback_ready:
            return [fallback], f"{primary}_key_missing"

        order = [primary]
        if fallback_ready:
            order.append(fallback)
        return order, None

    def invoke_with_fallback(
        self,
        messages: list[BaseMessage] | str,
        temperature: float = 0.2,
    ) -> LLMInvocationResult:
        """
        Invoke Gemini (primary) with bounded exponential-backoff retries,
        falling back to Groq only on recoverable provider errors or missing primary key.
        """
        provider_order, upfront_reason = self._resolve_provider_order()
        primary = self.settings.primary_llm_provider.strip().lower()
        events: list[dict[str, Any]] = []
        total_attempts = 0
        last_category: str | None = None
        fallback_reason: str | None = upfront_reason

        if upfront_reason:
            events.append(
                {
                    "event_type": "llm_fallback_selected",
                    "provider": provider_order[0],
                    "message": f"Primary provider '{primary}' key is missing; using '{provider_order[0]}'.",
                    "metadata": {"reason": upfront_reason},
                }
            )

        errors: list[str] = []
        for idx, provider in enumerate(provider_order):
            model_name = self.get_model_name(provider)
            is_fallback = provider != primary

            for attempt in range(1, self.max_provider_retries + 2):
                total_attempts += 1
                start = time.perf_counter()
                try:
                    chat_model = self.get_chat_model(provider=provider, temperature=temperature)
                    response = chat_model.invoke(messages)
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    content = (
                        response.content if isinstance(response.content, str) else str(response.content)
                    )
                    events.append(
                        {
                            "event_type": "llm_invocation_succeeded",
                            "provider": provider,
                            "duration_ms": latency_ms,
                            "message": f"LLM call succeeded on {provider} ({model_name}).",
                            "metadata": {
                                "model": model_name,
                                "attempt": attempt,
                                "used_fallback": is_fallback,
                            },
                        }
                    )
                    return LLMInvocationResult(
                        content=content,
                        provider_used=provider,
                        model_used=model_name,
                        used_fallback=is_fallback,
                        retry_count=max(0, total_attempts - 1),
                        attempt_count=total_attempts,
                        latency_ms=latency_ms,
                        failure_category=last_category,
                        fallback_reason=fallback_reason if is_fallback else None,
                        raw_response=response,
                        events=events,
                    )
                except Exception as exc:  # noqa: BLE001
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    category = classify_provider_error(exc)
                    last_category = category
                    errors.append(f"{provider}[attempt {attempt}, {category}]: {exc}")
                    events.append(
                        {
                            "event_type": "llm_invocation_failed",
                            "provider": provider,
                            "duration_ms": latency_ms,
                            "message": f"LLM attempt {attempt} failed on {provider}: {category}.",
                            "metadata": {"model": model_name, "category": category, "attempt": attempt},
                        }
                    )

                    if category == "non_recoverable":
                        raise LLMInvocationError(
                            f"Non-recoverable error on {provider}: {exc}",
                            details={"category": category, "errors": errors},
                        ) from exc

                    if attempt <= self.max_provider_retries:
                        self._sleep(_backoff_with_jitter(attempt))
                    else:
                        if idx + 1 < len(provider_order):
                            fallback_reason = f"{provider}_{category}_exhausted"

        raise LLMInvocationError(
            "All configured LLM providers failed to respond.",
            details={"category": last_category, "errors": errors},
        )

    def invoke_structured(
        self,
        messages: list[BaseMessage] | str,
        schema: type[SchemaT],
        temperature: float = 0.1,
    ) -> LLMInvocationResult:
        """
        Invoke the LLM and return a validated Pydantic v2 model instance.

        Strategy:
        1. Try `chat_model.with_structured_output(schema)`.
        2. If malformed output or validation error occurs, perform one bounded
           repair prompt asking the model to return valid JSON matching the schema.
        3. If the primary provider still fails with recoverable/structured errors,
           fall back to the secondary provider using the exact same contract.
        """
        provider_order, upfront_reason = self._resolve_provider_order()
        primary = self.settings.primary_llm_provider.strip().lower()
        events: list[dict[str, Any]] = []
        total_attempts = 0
        last_category: str | None = None
        fallback_reason: str | None = upfront_reason
        errors: list[str] = []

        base_messages = (
            [HumanMessage(content=messages)] if isinstance(messages, str) else list(messages)
        )
        schema_json = json.dumps(schema.model_json_schema(), indent=2)

        for idx, provider in enumerate(provider_order):
            model_name = self.get_model_name(provider)
            is_fallback = provider != primary

            for attempt in range(1, self.max_provider_retries + 2):
                total_attempts += 1
                start = time.perf_counter()
                try:
                    chat_model = self.get_chat_model(provider=provider, temperature=temperature)
                    structured_llm = chat_model.with_structured_output(schema)
                    parsed = structured_llm.invoke(base_messages)
                    if not isinstance(parsed, schema):
                        parsed = schema.model_validate(parsed)

                    latency_ms = int((time.perf_counter() - start) * 1000)
                    events.append(
                        {
                            "event_type": "llm_structured_succeeded",
                            "provider": provider,
                            "duration_ms": latency_ms,
                            "message": f"Structured output succeeded on {provider} ({model_name}).",
                            "metadata": {"model": model_name, "schema": schema.__name__},
                        }
                    )
                    return LLMInvocationResult(
                        content=parsed.model_dump_json(),
                        provider_used=provider,
                        model_used=model_name,
                        used_fallback=is_fallback,
                        retry_count=max(0, total_attempts - 1),
                        attempt_count=total_attempts,
                        latency_ms=latency_ms,
                        failure_category=last_category,
                        fallback_reason=fallback_reason if is_fallback else None,
                        parsed_output=parsed,
                        events=events,
                    )
                except (ValidationError, json.JSONDecodeError, TypeError, ValueError) as exc:
                    # Bounded repair attempt via JSON-schema prompt on the same provider
                    last_category = "invalid_structured_output"
                    errors.append(f"{provider}[structured]: {exc}")
                    try:
                        repair_prompt = HumanMessage(
                            content=(
                                "Your previous response did not match the required JSON schema.\n"
                                f"Validation error: {exc}\n"
                                "Return ONLY a valid JSON object matching this schema:\n"
                                f"{schema_json}"
                            )
                        )
                        chat_model = self.get_chat_model(provider=provider, temperature=0.0)
                        raw = chat_model.invoke([*base_messages, repair_prompt])
                        raw_text = raw.content if isinstance(raw.content, str) else str(raw.content)
                        cleaned = _extract_json_object(raw_text)
                        parsed = schema.model_validate_json(cleaned)
                        latency_ms = int((time.perf_counter() - start) * 1000)
                        events.append(
                            {
                                "event_type": "llm_structured_repaired",
                                "provider": provider,
                                "duration_ms": latency_ms,
                                "message": f"Structured output repaired on {provider} ({model_name}).",
                                "metadata": {"model": model_name, "schema": schema.__name__},
                            }
                        )
                        return LLMInvocationResult(
                            content=parsed.model_dump_json(),
                            provider_used=provider,
                            model_used=model_name,
                            used_fallback=is_fallback,
                            retry_count=max(0, total_attempts - 1),
                            attempt_count=total_attempts,
                            latency_ms=latency_ms,
                            failure_category=last_category,
                            fallback_reason=fallback_reason if is_fallback else None,
                            parsed_output=parsed,
                            events=events,
                        )
                    except Exception as repair_exc:  # noqa: BLE001
                        errors.append(f"{provider}[repair]: {repair_exc}")
                        if idx + 1 < len(provider_order):
                            fallback_reason = f"{provider}_invalid_structured_output"
                        break
                except Exception as exc:  # noqa: BLE001
                    category = classify_provider_error(exc)
                    last_category = category
                    errors.append(f"{provider}[attempt {attempt}, {category}]: {exc}")
                    if category == "non_recoverable":
                        raise LLMInvocationError(
                            f"Non-recoverable error on {provider}: {exc}",
                            details={"category": category, "errors": errors},
                        ) from exc
                    if attempt <= self.max_provider_retries:
                        self._sleep(_backoff_with_jitter(attempt))
                    elif idx + 1 < len(provider_order):
                        fallback_reason = f"{provider}_{category}_exhausted"

        raise LLMInvocationError(
            "Unable to obtain valid structured output from configured LLM providers.",
            details={"category": last_category, "errors": errors},
        )

    def invoke_with_tools(
        self,
        messages: list[BaseMessage],
        tools: list[Any],
        temperature: float = 0.1,
    ) -> LLMInvocationResult:
        """
        Bind LangChain tools to the active model (Gemini primary, Groq fallback)
        and invoke it with the same fallback guarantees.
        """
        provider_order, upfront_reason = self._resolve_provider_order()
        primary = self.settings.primary_llm_provider.strip().lower()
        events: list[dict[str, Any]] = []
        total_attempts = 0
        last_category: str | None = None
        fallback_reason: str | None = upfront_reason
        errors: list[str] = []

        for idx, provider in enumerate(provider_order):
            model_name = self.get_model_name(provider)
            is_fallback = provider != primary

            for attempt in range(1, self.max_provider_retries + 2):
                total_attempts += 1
                start = time.perf_counter()
                try:
                    chat_model = self.get_chat_model(provider=provider, temperature=temperature)
                    bound_model = chat_model.bind_tools(tools)
                    response = bound_model.invoke(messages)
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    content = (
                        response.content if isinstance(response.content, str) else str(response.content)
                    )
                    return LLMInvocationResult(
                        content=content,
                        provider_used=provider,
                        model_used=model_name,
                        used_fallback=is_fallback,
                        retry_count=max(0, total_attempts - 1),
                        attempt_count=total_attempts,
                        latency_ms=latency_ms,
                        failure_category=last_category,
                        fallback_reason=fallback_reason if is_fallback else None,
                        raw_response=response,
                        events=events,
                    )
                except Exception as exc:  # noqa: BLE001
                    category = classify_provider_error(exc)
                    last_category = category
                    errors.append(f"{provider}[tools attempt {attempt}, {category}]: {exc}")
                    if category == "non_recoverable":
                        raise LLMInvocationError(
                            f"Non-recoverable tool-calling error on {provider}: {exc}",
                            details={"category": category, "errors": errors},
                        ) from exc
                    if attempt <= self.max_provider_retries:
                        self._sleep(_backoff_with_jitter(attempt))
                    elif idx + 1 < len(provider_order):
                        fallback_reason = f"{provider}_{category}_exhausted"

        raise LLMInvocationError(
            "Tool-calling invocation failed across all configured providers.",
            details={"category": last_category, "errors": errors},
        )

    def get_provider_status(self) -> dict[str, Any]:
        """Return non-sensitive provider configuration status for diagnostics."""
        return {
            "primary_provider": self.settings.primary_llm_provider,
            "primary_model": self.get_model_name(self.settings.primary_llm_provider),
            "primary_configured": self.settings.is_provider_configured(self.settings.primary_llm_provider),
            "fallback_provider": self.settings.fallback_llm_provider,
            "fallback_model": self.get_model_name(self.settings.fallback_llm_provider),
            "fallback_configured": self.settings.is_provider_configured(self.settings.fallback_llm_provider),
        }


def _extract_json_object(text: str) -> str:
    """Strip markdown code fences if present to isolate a JSON object."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped
