"""
Adzuna Jobs API client and LangChain @tool implementation.

Optimized for Adzuna's free-tier quota (25 API calls):
- Requests up to 50 results per page (`results_per_page=50`) so a single
  API call yields maximum coverage.
- Caps `max_pages` deterministically via `ADZUNA_MAX_PAGES_PER_SEARCH`.
- Uses bounded retries with tenacity for 429/5xx/timeouts.
- Never invents job postings or masks API failures.
"""

from datetime import datetime, timezone
import logging
from typing import Any

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


class AdzunaConfigurationError(AppError):
    """Raised when Adzuna credentials are missing."""

    def __init__(self) -> None:
        super().__init__(
            message=(
                "Adzuna API credentials are not configured. "
                "Set ADZUNA_APP_ID and ADZUNA_APP_KEY in your .env file."
            ),
            code="adzuna_configuration_error",
            status_code=503,
        )


class AdzunaTransientError(AppError):
    """Recoverable Adzuna error (429 rate limit, 5xx, timeout) eligible for retry."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message=message, code="adzuna_transient_error", status_code=status_code)


class AdzunaPermanentError(AppError):
    """Non-recoverable Adzuna error (401/403 auth, 4xx bad request)."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message=message, code="adzuna_api_error", status_code=status_code)


# Maps common country/city references to Adzuna 2-letter country endpoints.
COUNTRY_CODE_MAP: dict[str, str] = {
    "india": "in",
    "bengaluru": "in",
    "bangalore": "in",
    "mumbai": "in",
    "delhi": "in",
    "hyderabad": "in",
    "pune": "in",
    "chennai": "in",
    "uk": "gb",
    "united kingdom": "gb",
    "london": "gb",
    "manchester": "gb",
    "edinburgh": "gb",
    "birmingham": "gb",
    "usa": "us",
    "united states": "us",
    "new york": "us",
    "san francisco": "us",
    "austin": "us",
    "seattle": "us",
    "canada": "ca",
    "toronto": "ca",
    "vancouver": "ca",
    "australia": "au",
    "sydney": "au",
    "melbourne": "au",
    "germany": "de",
    "berlin": "de",
    "munich": "de",
    "france": "fr",
    "paris": "fr",
    "netherlands": "nl",
    "amsterdam": "nl",
    "singapore": "sg",
}

COUNTRY_CURRENCY_MAP: dict[str, str] = {
    "in": "INR",
    "gb": "GBP",
    "us": "USD",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "sg": "SGD",
}


def resolve_country_code(location: str | None) -> str:
    """Resolve a free-text location string to an Adzuna country code (default 'gb')."""
    if not location:
        return "gb"
    lowered = location.lower()
    for token, code in COUNTRY_CODE_MAP.items():
        if token in lowered:
            return code
    return "gb"


def parse_date_range_days(date_range: str | None) -> int | None:
    """Convert strings like '30d', '90d', '7' into an integer max_days_old for Adzuna."""
    if not date_range:
        return None
    digits = "".join(ch for ch in date_range if ch.isdigit())
    if not digits:
        return None
    days = int(digits)
    return max(1, min(days, 365))


class AdzunaSearchInput(BaseModel):
    """Validated input contract for Adzuna job searches."""

    query: str = Field(min_length=2, max_length=200, description="Role or keyword query.")
    location: str | None = Field(default=None, max_length=120, description="City or country.")
    country: str | None = Field(default=None, max_length=5, description="2-letter Adzuna country code.")
    max_days_old: int | None = Field(default=None, ge=1, le=365)
    results_per_page: int = Field(default=50, ge=1, le=50)
    max_pages: int = Field(default=1, ge=1, le=5)


class AdzunaClient:
    """HTTPX client for the Adzuna Jobs API with bounded retries and normalization."""

    BASE_URL = "https://api.adzuna.com/v1/api/jobs"

    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None) -> None:
        self.settings = settings or get_settings()
        self._external_client = http_client

    def is_configured(self) -> bool:
        """Return True if both ADZUNA_APP_ID and ADZUNA_APP_KEY are set."""
        return bool(
            self.settings.adzuna_app_id
            and self.settings.adzuna_app_id.strip()
            and self.settings.adzuna_app_key is not None
            and self.settings.adzuna_app_key.get_secret_value().strip()
        )

    def ensure_configured(self) -> None:
        """Raise AdzunaConfigurationError if credentials are missing."""
        if not self.is_configured():
            raise AdzunaConfigurationError()

    @retry(
        retry=retry_if_exception_type(AdzunaTransientError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.8, min=0.5, max=5.0),
        reraise=True,
    )
    def _fetch_page(
        self,
        client: httpx.Client,
        country: str,
        page: int,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute a single Adzuna page request with bounded retries on transient errors."""
        url = f"{self.BASE_URL}/{country}/search/{page}"
        try:
            response = client.get(url, params=params, timeout=20.0)
        except httpx.TimeoutException as exc:
            raise AdzunaTransientError("Adzuna API request timed out.") from exc
        except httpx.HTTPError as exc:
            raise AdzunaTransientError(f"Adzuna HTTP transport error: {exc}") from exc

        if response.status_code in (401, 403):
            raise AdzunaPermanentError(
                "Adzuna authentication failed. Verify ADZUNA_APP_ID and ADZUNA_APP_KEY.",
                status_code=response.status_code,
            )
        if response.status_code == 429:
            raise AdzunaTransientError("Adzuna API rate limit exceeded (429).", status_code=429)
        if 500 <= response.status_code < 600:
            raise AdzunaTransientError(
                f"Adzuna server error ({response.status_code}).",
                status_code=response.status_code,
            )
        if response.status_code >= 400:
            raise AdzunaPermanentError(
                f"Adzuna rejected the search request ({response.status_code}).",
                status_code=response.status_code,
            )

        data = response.json()
        if not isinstance(data, dict):
            raise AdzunaPermanentError("Unexpected non-object response from Adzuna.", status_code=502)
        return data

    def search_jobs(self, search_input: AdzunaSearchInput) -> dict[str, Any]:
        """
        Search Adzuna jobs using validated inputs and deterministic page/result limits.

        Returns a dict containing `results` (list of raw Adzuna items), `total_available`,
        `pages_fetched`, `country`, and `currency`.
        """
        self.ensure_configured()
        assert self.settings.adzuna_app_key is not None

        country = (search_input.country or resolve_country_code(search_input.location)).lower()
        effective_per_page = min(search_input.results_per_page, self.settings.adzuna_results_per_page)
        effective_max_pages = min(search_input.max_pages, self.settings.adzuna_max_pages_per_search)

        collected: list[dict[str, Any]] = []
        total_available = 0
        pages_fetched = 0

        def _run_with_client(client: httpx.Client) -> None:
            nonlocal total_available, pages_fetched
            for page in range(1, effective_max_pages + 1):
                params: dict[str, Any] = {
                    "app_id": self.settings.adzuna_app_id,
                    "app_key": self.settings.adzuna_app_key.get_secret_value(),
                    "what": search_input.query,
                    "results_per_page": effective_per_page,
                }
                if search_input.location:
                    params["where"] = search_input.location
                if search_input.max_days_old is not None:
                    params["max_days_old"] = search_input.max_days_old

                payload = self._fetch_page(client=client, country=country, page=page, params=params)
                pages_fetched += 1
                total_available = int(payload.get("count") or total_available)
                page_results = payload.get("results") or []
                collected.extend(page_results)

                if len(page_results) < effective_per_page:
                    break

        if self._external_client is not None:
            _run_with_client(self._external_client)
        else:
            with httpx.Client() as client:
                _run_with_client(client)

        logger.info(
            "Adzuna search completed",
            extra={
                "extra_data": {
                    "country": country,
                    "pages_fetched": pages_fetched,
                    "results_count": len(collected),
                }
            },
        )
        return {
            "provider": "adzuna",
            "country": country,
            "currency": COUNTRY_CURRENCY_MAP.get(country, "USD"),
            "total_available": total_available,
            "pages_fetched": pages_fetched,
            "results": collected,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }


@tool("search_adzuna_jobs")
def search_adzuna_jobs_tool(
    query: str,
    location: str | None = None,
    max_days_old: int | None = 30,
) -> dict[str, Any]:
    """
    Search real job postings on Adzuna for a target role query and location.

    Deterministic application settings enforce results_per_page and max_pages
    to protect the Adzuna API quota.
    """
    settings = get_settings()
    validated = AdzunaSearchInput(
        query=query,
        location=location,
        max_days_old=max_days_old,
        results_per_page=settings.adzuna_results_per_page,
        max_pages=settings.adzuna_max_pages_per_search,
    )
    return AdzunaClient(settings=settings).search_jobs(validated)
