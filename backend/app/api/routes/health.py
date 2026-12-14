"""Health check endpoint."""

from typing import Any

from fastapi import APIRouter

from app.core.config import get_settings
from app.database.session import check_database_health
from app.services.llm_service import LLMService

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check() -> dict[str, Any]:
    """
    Return application, database, and non-sensitive LLM provider status.

    Allows the backend to start and respond even when optional external
    credentials are not yet configured.
    """
    settings = get_settings()
    db_health = check_database_health()
    llm_status = LLMService(settings=settings).get_provider_status()

    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": db_health,
        "llm": llm_status,
    }
