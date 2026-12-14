"""
LangGraph persistence layer: Checkpointer + Long-Term Store.

Separation of responsibilities:
1. Checkpointer (`PostgresSaver`, using `CHECKPOINT_DATABASE_URL`):
   Persists paused/running StateGraph execution state by `thread_id` so
   human-in-the-loop interrupts survive server restarts.
2. Store (`PostgresStore`, using `CHECKPOINT_DATABASE_URL`):
   Persists long-term reusable user preferences scoped by `user_id`,
   independent of individual research threads.
3. Application tables (`DATABASE_URL` via SQLAlchemy):
   Stores users, research_runs, job_postings, market_reports, and research_events.
"""

import logging
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.memory import InMemoryStore
from langgraph.store.postgres import PostgresStore
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)

_pool: ConnectionPool | None = None
_checkpointer: PostgresSaver | MemorySaver | None = None
_store: PostgresStore | InMemoryStore | None = None


def _get_checkpoint_pool() -> ConnectionPool | None:
    """Create a shared psycopg ConnectionPool for CHECKPOINT_DATABASE_URL."""
    global _pool
    if _pool is not None:
        return _pool

    settings = get_settings()
    conn_str = settings.checkpoint_database_url.strip()
    if not conn_str:
        return None

    try:
        _pool = ConnectionPool(
            conninfo=conn_str,
            min_size=1,
            max_size=5,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            open=True,
        )
        return _pool
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to connect to CHECKPOINT_DATABASE_URL", extra={"extra_data": {"error": str(exc)}})
        raise AppError(
            message="Failed to initialize checkpoint database connection.",
            code="checkpoint_connection_error",
            status_code=503,
        ) from exc


def get_checkpointer() -> PostgresSaver | MemorySaver:
    """
    Return the initialized LangGraph checkpointer.

    Uses `PostgresSaver` with `.setup()` when `CHECKPOINT_DATABASE_URL` is set,
    and falls back to `MemorySaver` only when `CHECKPOINT_DATABASE_URL` is unset
    (such as local unit tests).
    """
    global _checkpointer
    if _checkpointer is not None:
        return _checkpointer

    pool = _get_checkpoint_pool()
    if pool is None:
        logger.warning("CHECKPOINT_DATABASE_URL not set; using in-memory checkpointer (dev/test only).")
        _checkpointer = MemorySaver()
        return _checkpointer

    saver = PostgresSaver(pool)
    saver.setup()
    _checkpointer = saver
    return _checkpointer


def get_preference_store() -> PostgresStore | InMemoryStore:
    """
    Return the initialized LangGraph Store for long-term user preferences.

    Uses `PostgresStore` with `.setup()` when `CHECKPOINT_DATABASE_URL` is set,
    and falls back to `InMemoryStore` only in unit tests.
    """
    global _store
    if _store is not None:
        return _store

    pool = _get_checkpoint_pool()
    if pool is None:
        _store = InMemoryStore()
        return _store

    pg_store = PostgresStore(pool)
    pg_store.setup()
    _store = pg_store
    return _store


def save_user_preferences_to_store(
    user_id: str,
    preferences: dict[str, Any],
    store: PostgresStore | InMemoryStore | None = None,
) -> None:
    """Persist user-scoped preferences in LangGraph Store under `('preferences', user_id)`."""
    active_store = store or get_preference_store()
    active_store.put(("preferences", str(user_id)), "profile", preferences)


def load_user_preferences_from_store(
    user_id: str,
    store: PostgresStore | InMemoryStore | None = None,
) -> dict[str, Any]:
    """Load user-scoped preferences from LangGraph Store, returning {} if absent."""
    active_store = store or get_preference_store()
    item = active_store.get(("preferences", str(user_id)), "profile")
    if item is None:
        return {}
    return dict(item.value) if isinstance(item.value, dict) else {}


def delete_user_preferences_from_store(
    user_id: str,
    store: PostgresStore | InMemoryStore | None = None,
) -> None:
    """Delete user-scoped preferences from LangGraph Store."""
    active_store = store or get_preference_store()
    active_store.delete(("preferences", str(user_id)), "profile")


def reset_persistence_singletons() -> None:
    """Close pool and reset singletons (used in tests)."""
    global _pool, _checkpointer, _store
    if _pool is not None:
        _pool.close()
    _pool = None
    _checkpointer = None
    _store = None
