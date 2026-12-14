r"""
Standalone integration script to verify a single real HTTP call to the Adzuna API
using credentials from `.env` (never printing secrets).

Usage (from backend/):
    .\.venv\Scripts\python.exe scripts\test_adzuna_live.py
"""

from pathlib import Path
import sys

# Ensure backend/ is on sys.path when executed directly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.services.analysis import normalize_job_posting
from app.tools.adzuna_client import AdzunaClient, AdzunaSearchInput


def main() -> int:
    settings = get_settings()
    client = AdzunaClient(settings=settings)
    if not client.is_configured():
        print("ERROR: ADZUNA_APP_ID / ADZUNA_APP_KEY not set in .env")
        return 1

    # Single-page request (max_pages=1, results_per_page=10) to conserve the 25-call quota
    search_input = AdzunaSearchInput(
        query="Python Backend Developer",
        location="Bengaluru",
        country="in",
        max_days_old=90,
        results_per_page=10,
        max_pages=1,
    )
    result = client.search_jobs(search_input)
    raw_items = result.get("results", [])
    print(f"Adzuna live check OK: country={result['country']}, total_available={result['total_available']}, fetched={len(raw_items)}")

    if raw_items:
        norm = normalize_job_posting({**raw_items[0], "_country": result["country"]}, provider="adzuna")
        print(f"Sample normalized posting: title={norm['title']!r}, company={norm['company']!r}, location={norm['location']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
