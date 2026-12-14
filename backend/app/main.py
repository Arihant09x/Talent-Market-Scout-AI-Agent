"""
FastAPI application entry point for Talent Market Scout.

Configures structured logging, CORS from `FRONTEND_URL`, exception handlers,
and registers Phase 1 API routes.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, health, preferences, research
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.tracing import setup_langsmith_tracing


def create_app() -> FastAPI:
    """Application factory creating and configuring the FastAPI instance."""
    settings = get_settings()
    configure_logging()

    # Initialize LangSmith observability BEFORE any LangChain/LangGraph
    # model invocation so the SDK reads LANGSMITH_* from os.environ.
    tracing_config = setup_langsmith_tracing(settings)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "AI-powered talent and labour market research platform (Phase 1 Foundation)."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Top-level health endpoint
    app.include_router(health.router)

    # Versioned API endpoints
    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(research.router, prefix=settings.api_v1_prefix)
    app.include_router(preferences.router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
