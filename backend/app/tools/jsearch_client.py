"""
Optional JSearch (RapidAPI) fallback job search client.

Used only when Adzuna fails (e.g. quota exhausted / 429) AND `JSEARCH_API_KEY`
is configured in the environment. Never fabricates postings.
"""

from datetime import datetime, timezone
import logging
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


class JSearchConfigurationError(AppError):
    """Raised when JSearch fallback is requested without JSEARCH_API_KEY."""

    def __init__(self) -> None:
        super().__init__(
            message="JSearch fallback is not configured (JSEARCH_API_KEY is missing).",
            code="jsearch_configuration_error",
            status_code=503,
        )


class JSearchClient:
    """Thin HTTPX client for JSearch RapidAPI endpoint."""

    ENDPOINT = "https://jsearch.p.rapidapi.com/search"

    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None) -> None:
        self.settings = settings or get_settings()
        self._external_client = http_client

    def is_configured(self) -> bool:
        """Return True if JSEARCH_API_KEY is configured."""
        return (
            self.settings.jsearch_api_key is not None
            and bool(self.settings.jsearch_api_key.get_secret_value().strip())
        )

    def search_jobs(self, query: str, location: str | None = None, num_pages: int = 1) -> dict[str, Any]:
        """Search jobs via JSearch RapidAPI and return raw items with provider tag."""
        if not self.is_configured():
            raise JSearchConfigurationError()
        assert self.settings.jsearch_api_key is not None

        full_query = f"{query} in {location}" if location else query
        headers = {
            "x-rapidapi-key": self.settings.jsearch_api_key.get_secret_value(),
            "x-rapidapi-host": self.settings.jsearch_api_host,
        }
        params = {
            "query": full_query,
            "page": "1",
            "num_pages": str(max(1, min(num_pages, 2))),
        }

        def _call(client: httpx.Client) -> dict[str, Any]:
            response = client.get(self.ENDPOINT, headers=headers, params=params, timeout=20.0)
            if response.status_code >= 400:
                raise AppError(
                    message=f"JSearch API returned HTTP {response.status_code}.",
                    code="jsearch_api_error",
                    status_code=response.status_code,
                )
            return response.json()

        if self._external_client is not None:
            payload = _call(self._external_client)
        else:
            with httpx.Client() as client:
                payload = _call(client)

        results = payload.get("data") or []
        logger.info("JSearch fallback completed", extra={"extra_data": {"results_count": len(results)}})
        return {
            "provider": "jsearch",
            "results": results,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
