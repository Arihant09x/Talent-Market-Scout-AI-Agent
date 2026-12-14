"""
Background execution and PostgreSQL synchronization for the LangGraph research agent.

Handles:
- Starting a new graph execution in FastAPI `BackgroundTasks` without blocking HTTP.
- Resuming a paused graph execution (`interrupt()`) using `Command(resume=...)` and
  the exact same `thread_id`.
- Persisting intermediate pause states (`pending_clarification`, `pending_plan_approval`),
  deduplicated `JobPosting` rows, `MarketReport`, and `ResearchEvent` timeline entries.
"""

from datetime import datetime
import logging
from typing import Any
from uuid import UUID

from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.graph import build_research_graph
from app.agent.persistence import load_user_preferences_from_store
from app.core.config import get_settings
from app.core.tracing import get_research_trace_metadata, get_research_trace_tags
from app.database.models import JobPosting, MarketReport, ResearchEvent, ResearchRun
from app.database.session import get_session_factory

logger = logging.getLogger(__name__)


def _parse_posted_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _sync_graph_result_to_db(
    db: Session,
    run: ResearchRun,
    result: dict[str, Any],
    existing_event_count: int = 0,
) -> None:
    """Persist LangGraph output (pause interrupt, completion, or failure) into PostgreSQL."""
    db.refresh(run)
    if run.status == "cancelled":
        logger.info("Skipping DB sync for cancelled research run", extra={"extra_data": {"research_id": str(run.id)}})
        return
    run.normalized_request = result.get("normalized_request") or run.normalized_request
    run.role = result.get("role") or run.role
    run.location = result.get("location") or run.location
    run.comparison_location = result.get("comparison_location") or run.comparison_location
    run.seniority = result.get("seniority") or run.seniority
    run.work_mode = result.get("work_mode") or run.work_mode
    run.currency = result.get("currency") or run.currency
    run.date_range = result.get("date_range") or run.date_range
    run.retry_count = int(result.get("retry_count") or 0)
    run.postings_fetched = len(result.get("fetched_jobs") or [])
    run.duplicates_removed = int(result.get("duplicates_removed") or 0)

    provider_meta = result.get("provider_metadata") or {}
    if provider_meta.get("provider_used"):
        run.actual_provider_used = str(provider_meta["provider_used"])

    if result.get("search_plan"):
        run.search_plan = result["search_plan"]
    if result.get("search_plan_edits"):
        run.search_plan_edits = result["search_plan_edits"]

    # Check if LangGraph paused on an interrupt()
    interrupts = result.get("__interrupt__")
    if interrupts:
        payload = interrupts[0].value if hasattr(interrupts[0], "value") else interrupts[0]
        if isinstance(payload, dict) and payload.get("type") == "clarification":
            run.status = "pending_clarification"
            run.current_step = "collect_clarification"
            run.clarification_data = {
                "questions": payload.get("questions", []),
                "answers": result.get("clarification_answers") or {},
            }
        elif isinstance(payload, dict) and payload.get("type") == "search_plan_approval":
            run.status = "pending_plan_approval"
            run.current_step = "request_search_plan_approval"
            run.search_plan = payload.get("search_plan") or run.search_plan
        else:
            run.status = "pending_clarification"
    else:
        run.status = result.get("status") or ("failed" if result.get("error") else "completed")
        run.error_message = result.get("error")
        run.current_step = "persist_report" if run.status.startswith("completed") else "handle_failure"

        if result.get("clarification_questions") or result.get("clarification_answers"):
            run.clarification_data = {
                "questions": result.get("clarification_questions") or [],
                "answers": result.get("clarification_answers") or {},
            }

        # Persist deduplicated job postings if not already saved
        dedup_jobs = result.get("deduplicated_jobs") or []
        if dedup_jobs:
            existing_keys = set(
                db.execute(
                    select(JobPosting.provider, JobPosting.external_job_id).where(
                        JobPosting.research_id == run.id
                    )
                ).all()
            )
            for job in dedup_jobs:
                key = (job.get("provider", "adzuna"), job.get("external_job_id") or "")
                if key[1] and key in existing_keys:
                    continue
                db.add(
                    JobPosting(
                        research_id=run.id,
                        provider=key[0],
                        external_job_id=key[1] or f"anon-{hash(job.get('title', ''))}",
                        title=str(job.get("title") or "Untitled")[:500],
                        company=job.get("company"),
                        location=job.get("location"),
                        description=job.get("description"),
                        salary_min=job.get("salary_min"),
                        salary_max=job.get("salary_max"),
                        salary_currency=job.get("salary_currency"),
                        salary_period=job.get("salary_period"),
                        employment_type=job.get("employment_type"),
                        posted_at=_parse_posted_at(job.get("posted_at")),
                        source_url=job.get("source_url"),
                        raw_data=job.get("raw_data"),
                    )
                )

        # Persist validated MarketReport
        if result.get("report_json"):
            existing_report = db.scalar(
                select(MarketReport).where(MarketReport.research_id == run.id)
            )
            if existing_report is None:
                db.add(
                    MarketReport(
                        research_id=run.id,
                        report_json=result["report_json"],
                        report_markdown=result.get("report_markdown"),
                    )
                )
            else:
                existing_report.report_json = result["report_json"]
                existing_report.report_markdown = result.get("report_markdown")

    # Append any new execution events to research_events
    all_events = result.get("execution_events") or []
    for ev in all_events[existing_event_count:]:
        db.add(
            ResearchEvent(
                research_id=run.id,
                event_type=str(ev.get("event_type") or "agent_event"),
                step_name=ev.get("step_name"),
                message=str(ev.get("message") or ""),
                event_metadata=ev.get("metadata"),
                provider=ev.get("provider"),
                duration_ms=ev.get("duration_ms"),
            )
        )

    db.commit()


def run_research_in_background(
    research_id: UUID,
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    """Start a research run in the background using its associated thread_id."""
    factory = session_factory or get_session_factory()
    if factory is None:
        return

    with factory() as db:
        run = db.get(ResearchRun, research_id)
        if run is None or run.status == "cancelled":
            return

        run.status = "running"
        db.commit()

        try:
            prefs = load_user_preferences_from_store(str(run.user_id))
            graph = build_research_graph()
            config = {
                "configurable": {"thread_id": run.thread_id},
                "tags": get_research_trace_tags(
                    str(run.id),
                    run.thread_id,
                    job_role=run.role,
                    location=run.location,
                ),
                "metadata": get_research_trace_metadata(
                    str(run.id),
                    run.thread_id,
                    job_role=run.role,
                    location=run.location,
                    llm_provider=get_settings().primary_llm_provider,
                    job_api_provider="adzuna",
                    environment=get_settings().app_env,
                    agent_id=get_settings().langsmith_agent_id,
                ),
            }
            seed = run.search_plan or {}
            initial_state = {
                "research_id": str(run.id),
                "thread_id": run.thread_id,
                "user_id": str(run.user_id),
                "original_request": run.original_request,
                "role": run.role,
                "alternative_job_titles": seed.get("alternative_job_titles") or [],
                "location": run.location,
                "comparison_location": run.comparison_location,
                "seniority": run.seniority,
                "work_mode": run.work_mode,
                "employment_type": seed.get("employment_type"),
                "currency": run.currency,
                "date_range": run.date_range,
                "user_preferences": prefs,
                "execution_events": [],
            }
            result = graph.invoke(initial_state, config=config)
            _sync_graph_result_to_db(db, run, result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Background research run failed", extra={"extra_data": {"research_id": str(research_id)}})
            run.status = "failed"
            run.error_message = str(exc)
            db.add(
                ResearchEvent(
                    research_id=run.id,
                    event_type="run_failed",
                    step_name="background_runner",
                    message=str(exc),
                )
            )
            db.commit()


def resume_research_in_background(
    research_id: UUID,
    resume_data: dict[str, Any],
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    """Resume an interrupted LangGraph run with `Command(resume=...)` and the same thread_id."""
    factory = session_factory or get_session_factory()
    if factory is None:
        return

    with factory() as db:
        run = db.get(ResearchRun, research_id)
        if run is None or run.status == "cancelled":
            return

        run.status = "running"
        db.commit()

        try:
            graph = build_research_graph()
            config = {
                "configurable": {"thread_id": run.thread_id},
                "tags": get_research_trace_tags(
                    str(run.id),
                    run.thread_id,
                    job_role=run.role,
                    location=run.location,
                ),
                "metadata": get_research_trace_metadata(
                    str(run.id),
                    run.thread_id,
                    job_role=run.role,
                    location=run.location,
                    llm_provider=get_settings().primary_llm_provider,
                    job_api_provider="adzuna",
                    environment=get_settings().app_env,
                    agent_id=get_settings().langsmith_agent_id,
                ),
            }
            existing_events = len(
                db.scalars(select(ResearchEvent).where(ResearchEvent.research_id == run.id)).all()
            )
            result = graph.invoke(Command(resume=resume_data), config=config)
            _sync_graph_result_to_db(db, run, result, existing_event_count=existing_events)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Background research resume failed", extra={"extra_data": {"research_id": str(research_id)}})
            run.status = "failed"
            run.error_message = str(exc)
            db.add(
                ResearchEvent(
                    research_id=run.id,
                    event_type="resume_failed",
                    step_name="background_runner",
                    message=str(exc),
                )
            )
            db.commit()
