"""
LangSmith observability setup for Talent Market Scout.

Configures the LangSmith SDK from application Settings and ensures tracing
is enabled *before* any LangChain/LangGraph operations occur.

Key design decisions:
- `pydantic-settings` loads `.env` into the Settings model but does NOT
  populate `os.environ`. The LangSmith SDK reads `LANGSMITH_*` variables
  directly from `os.environ` (via an `lru_cache`d helper), so we explicitly
  mirror the relevant settings into `os.environ` at startup.
- All failures are swallowed: if LangSmith is unavailable or misconfigured,
  tracing is silently disabled and the research workflow continues unaffected.
- No second tracing system is created; we rely on LangSmith's automatic
  tracing for LangChain and LangGraph operations.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LangSmithTracingConfig:
    """Result of LangSmith tracing setup."""

    enabled: bool
    project: str
    endpoint: str
    agent_id: str
    environment: str


def _set_env_if_missing(key: str, value: str | None) -> None:
    """Set an environment variable only if it is not already set in `os.environ`.

    Existing OS-level environment variables take precedence over `.env` values,
    matching the principle that the runtime environment wins.
    """
    if value and key not in os.environ:
        os.environ[key] = value


def setup_langsmith_tracing(
    settings: Settings | None = None,
) -> LangSmithTracingConfig:
    """Configure LangSmith tracing from application Settings.

    Call this once at application startup (before any LangChain/LangGraph
    model invocation) so that the LangSmith SDK picks up the tracing
    configuration from `os.environ` and the global tracing context.

    Returns a :class:`LangSmithTracingConfig` describing the effective state.
    Never raises — observability failures are logged and tracing is disabled
    gracefully so the research workflow is never blocked.
    """
    settings = settings or get_settings()

    disabled_config = LangSmithTracingConfig(
        enabled=False,
        project=settings.langsmith_project,
        endpoint=settings.langsmith_endpoint,
        agent_id=settings.langsmith_agent_id,
        environment=settings.langsmith_agent_environment,
    )

    try:
        if not settings.langsmith_tracing:
            logger.info("LangSmith tracing is disabled (LANGSMITH_TRACING=false).")
            return disabled_config

        if not settings.langsmith_api_key:
            logger.warning(
                "LangSmith tracing requested but LANGSMITH_API_KEY is not set. "
                "Tracing will be disabled; research workflow continues unaffected."
            )
            return disabled_config

        api_key = settings.langsmith_api_key.get_secret_value()
        if not api_key or not api_key.strip():
            logger.warning(
                "LANGSMITH_API_KEY is empty. LangSmith tracing will be disabled."
            )
            return disabled_config

        # Mirror Settings into os.environ so the LangSmith SDK (which reads
        # os.environ directly, not pydantic-settings) sees the values.
        #
        # NOTE: We intentionally do NOT mirror LANGSMITH_AGENT_ID or
        # LANGSMITH_AGENT_ENVIRONMENT into os.environ, because the LangSmith
        # SDK treats them as an AgentAddress that conflicts with LANGSMITH_PROJECT
        # when both are set globally. Instead, we pass agent_id and environment
        # as trace metadata in the graph config and in langsmith.configure().
        _set_env_if_missing("LANGSMITH_TRACING", "true")
        _set_env_if_missing("LANGSMITH_API_KEY", api_key)
        _set_env_if_missing("LANGSMITH_PROJECT", settings.langsmith_project)
        _set_env_if_missing("LANGSMITH_ENDPOINT", settings.langsmith_endpoint)

        # Configure the global LangSmith tracing context. Pass agent_id and
        # environment as metadata so they appear on every trace without
        # conflicting with the project destination.
        import langsmith

        langsmith.configure(
            enabled=True,
            project_name=settings.langsmith_project,
            metadata={
                "agent_id": settings.langsmith_agent_id,
                "environment": settings.langsmith_agent_environment,
            },
        )

        config = LangSmithTracingConfig(
            enabled=True,
            project=settings.langsmith_project,
            endpoint=settings.langsmith_endpoint,
            agent_id=settings.langsmith_agent_id,
            environment=settings.langsmith_agent_environment,
        )

        logger.info(
            "LangSmith tracing enabled",
            extra={
                "extra_data": {
                    "project": settings.langsmith_project,
                    "endpoint": settings.langsmith_endpoint,
                    "agent_id": settings.langsmith_agent_id,
                    "environment": settings.langsmith_agent_environment,
                }
            },
        )
        return config

    except Exception as exc:  # noqa: BLE001 — tracing must never break the app
        logger.warning(
            "Failed to initialize LangSmith tracing; tracing disabled. "
            "Research workflow continues without observability.",
            extra={"extra_data": {"error": type(exc).__name__}},
        )
        return disabled_config


def is_langsmith_tracing_enabled() -> bool:
    """Return True if LangSmith tracing is currently enabled.

    Safe to call at any time; returns False on any error.
    """
    try:
        from langsmith.utils import tracing_is_enabled

        return bool(tracing_is_enabled())
    except Exception:  # noqa: BLE001
        return False


def get_research_trace_metadata(
    research_id: str,
    thread_id: str,
    *,
    job_role: str | None = None,
    location: str | None = None,
    llm_provider: str | None = None,
    job_api_provider: str | None = None,
    environment: str | None = None,
    agent_id: str | None = None,
) -> dict[str, str]:
    """Build safe, non-sensitive trace metadata for a research run.

    Only non-sensitive identifiers and configuration are included. Secrets,
    access tokens, and applicant data are never included.
    """
    metadata: dict[str, str] = {
        "research_id": research_id,
        "thread_id": thread_id,
        "environment": environment or "development",
    }
    if agent_id:
        metadata["agent_id"] = agent_id
    if job_role:
        metadata["job_role"] = job_role
    if location:
        metadata["location"] = location
    if llm_provider:
        metadata["llm_provider"] = llm_provider
    if job_api_provider:
        metadata["job_api_provider"] = job_api_provider
    return metadata


def get_research_trace_tags(
    research_id: str,
    thread_id: str,
    *,
    job_role: str | None = None,
    location: str | None = None,
) -> list[str]:
    """Build safe trace tags for a research run."""
    tags: list[str] = [f"research_id:{research_id}", f"thread_id:{thread_id}"]
    if job_role:
        tags.append(f"role:{job_role}")
    if location:
        tags.append(f"location:{location}")
    return tags
