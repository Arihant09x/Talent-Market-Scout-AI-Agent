"""User-scoped research run, resume, jobs, timeline events, PDF export, and comparison endpoints."""

import csv
import io
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.database.models import JobPosting, MarketReport, ResearchEvent, ResearchRun, User
from app.database.session import get_db, get_session_factory
from app.schemas.report import MarketBriefReport
from app.schemas.research import (
    JobPostingResponse,
    MarketReportResponse,
    ResearchCompareRequest,
    ResearchCreateRequest,
    ResearchEventResponse,
    ResearchListResponse,
    ResearchResumeRequest,
    ResearchRunResponse,
)
from app.services.analysis import analyze_skills
from app.services.pdf_export import export_report_to_pdf
from app.services.research_runner import (
    resume_research_in_background,
    run_research_in_background,
)
from app.utils.normalization import normalize_optional_text

router = APIRouter(prefix="/research", tags=["Research"])

PAUSED_STATUSES = {"pending_clarification", "pending_plan_approval"}


def _get_user_run_or_404(db: Session, research_id: UUID, user: User) -> ResearchRun:
    """Fetch a research run strictly scoped to the authenticated user."""
    run = db.scalar(
        select(ResearchRun).where(
            ResearchRun.id == research_id,
            ResearchRun.user_id == user.id,
        )
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research run not found.",
        )
    return run


def _resolve_session_factory(db: Session) -> sessionmaker[Session]:
    """Bind background sessions to the active request database engine (Neon in prod, SQLite in tests)."""
    return sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind())


@router.post("", response_model=ResearchRunResponse, status_code=status.HTTP_201_CREATED)
def create_research_run(
    payload: ResearchCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchRunResponse:
    """
    Create a research run and launch the LangGraph agent in FastAPI BackgroundTasks.

    Returns immediately with `research_id`, `thread_id`, and initial `status` so
    clients can poll `/events` or `/research/{id}` without blocking.
    """
    settings = get_settings()
    initial_plan_seed = (
        {
            "alternative_job_titles": [t.strip() for t in payload.alternative_job_titles if t.strip()],
            "employment_type": normalize_optional_text(payload.employment_type),
        }
        if (payload.alternative_job_titles or payload.employment_type)
        else None
    )

    run = ResearchRun(
        user_id=current_user.id,
        original_request=payload.original_request.strip(),
        status="pending",
        current_step="queued",
        thread_id=str(uuid4()),
        role=normalize_optional_text(payload.role),
        location=normalize_optional_text(payload.location),
        comparison_location=normalize_optional_text(payload.comparison_location),
        seniority=normalize_optional_text(payload.seniority),
        work_mode=normalize_optional_text(payload.work_mode),
        currency=normalize_optional_text(payload.currency),
        date_range=normalize_optional_text(payload.date_range),
        search_plan=initial_plan_seed,
        primary_provider=settings.primary_llm_provider,
        fallback_provider=settings.fallback_llm_provider,
    )
    db.add(run)
    db.flush()

    db.add(
        ResearchEvent(
            research_id=run.id,
            event_type="research_created",
            step_name="queued",
            message="Research run created and queued for background LangGraph execution.",
        )
    )
    db.commit()
    db.refresh(run)

    background_tasks.add_task(
        run_research_in_background,
        run.id,
        _resolve_session_factory(db),
    )
    return ResearchRunResponse.model_validate(run)


@router.post("/compare", response_model=ResearchRunResponse, status_code=status.HTTP_201_CREATED)
def create_comparison_run(
    payload: ResearchCompareRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchRunResponse:
    """Create and launch a two-location comparison research run."""
    request_text = (
        f"Compare {payload.role.strip()} talent market between "
        f"{payload.location.strip()} and {payload.comparison_location.strip()}."
    )
    create_payload = ResearchCreateRequest(
        original_request=request_text,
        role=payload.role,
        location=payload.location,
        comparison_location=payload.comparison_location,
        seniority=payload.seniority,
        work_mode=payload.work_mode,
        currency=payload.currency,
        date_range=payload.date_range,
    )
    return create_research_run(
        payload=create_payload,
        background_tasks=background_tasks,
        current_user=current_user,
        db=db,
    )


@router.get("", response_model=ResearchListResponse)
def list_research_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchListResponse:
    """List research runs belonging to the authenticated user, newest first."""
    total = (
        db.scalar(
            select(func.count()).select_from(ResearchRun).where(ResearchRun.user_id == current_user.id)
        )
        or 0
    )

    runs = db.scalars(
        select(ResearchRun)
        .where(ResearchRun.user_id == current_user.id)
        .order_by(ResearchRun.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return ResearchListResponse(
        items=[ResearchRunResponse.model_validate(run) for run in runs],
        total=total,
    )


@router.get("/{research_id}", response_model=ResearchRunResponse)
def get_research_run(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchRunResponse:
    """Retrieve a single research run owned by the authenticated user."""
    run = _get_user_run_or_404(db, research_id, current_user)
    return ResearchRunResponse.model_validate(run)


@router.post("/{research_id}/resume", response_model=ResearchRunResponse, status_code=status.HTTP_202_ACCEPTED)
def resume_research_run(
    research_id: UUID,
    payload: ResearchResumeRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchRunResponse:
    """
    Resume a paused LangGraph research run (`pending_clarification` or
    `pending_plan_approval`) using `Command(resume=...)` and the same `thread_id`.
    """
    run = _get_user_run_or_404(db, research_id, current_user)
    if run.status not in PAUSED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Research run cannot be resumed from status '{run.status}'.",
        )
    if not run.thread_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Research run has no associated LangGraph thread_id.",
        )

    run.status = "running"
    db.add(
        ResearchEvent(
            research_id=run.id,
            event_type="research_resumed",
            step_name=run.current_step,
            message="User submitted resume payload; resuming LangGraph execution.",
        )
    )
    db.commit()
    db.refresh(run)

    background_tasks.add_task(
        resume_research_in_background,
        run.id,
        payload.resume_data,
        _resolve_session_factory(db),
    )
    return ResearchRunResponse.model_validate(run)


@router.get("/{research_id}/report", response_model=MarketReportResponse)
def get_research_report(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MarketReportResponse:
    """Retrieve the generated market report for a user-owned research run."""
    run = _get_user_run_or_404(db, research_id, current_user)
    report = db.scalar(select(MarketReport).where(MarketReport.research_id == run.id))
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Market report has not been generated for this research run yet.",
        )
    return MarketReportResponse.model_validate(report)


@router.get("/{research_id}/jobs", response_model=list[JobPostingResponse])
def get_research_jobs(
    research_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobPostingResponse]:
    """List normalized job postings retrieved for a user-owned research run."""
    run = _get_user_run_or_404(db, research_id, current_user)
    postings = db.scalars(
        select(JobPosting)
        .where(JobPosting.research_id == run.id)
        .order_by(JobPosting.created_at.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [JobPostingResponse.model_validate(job) for job in postings]


@router.get("/{research_id}/events", response_model=list[ResearchEventResponse])
def get_research_events(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResearchEventResponse]:
    """Return the chronological execution timeline events for a user-owned research run."""
    run = _get_user_run_or_404(db, research_id, current_user)
    events = db.scalars(
        select(ResearchEvent)
        .where(ResearchEvent.research_id == run.id)
        .order_by(ResearchEvent.created_at.asc())
    ).all()
    return [ResearchEventResponse.model_validate(ev) for ev in events]


@router.get("/{research_id}/export/pdf")
def export_research_pdf(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Generate (or serve) a sanitized ReportLab PDF for a completed research report."""
    run = _get_user_run_or_404(db, research_id, current_user)
    if run.status not in ("completed", "completed_limited"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot export PDF while research status is '{run.status}'.",
        )

    report_row = db.scalar(select(MarketReport).where(MarketReport.research_id == run.id))
    if report_row is None or not report_row.report_json:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Market report not found for this research run.",
        )

    settings = get_settings()
    export_dir = Path(settings.pdf_export_dir)
    pdf_path = export_dir / f"market_brief_{run.id}.pdf"

    validated_report = MarketBriefReport.model_validate(report_row.report_json)
    export_report_to_pdf(validated_report, pdf_path, run_status=run.status)

    report_row.pdf_path = str(pdf_path)
    db.commit()

    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"talent_market_brief_{run.id}.pdf",
    )


@router.get("/{research_id}/export/csv")
def export_research_csv(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export normalized job postings for a user-owned research run as CSV."""
    run = _get_user_run_or_404(db, research_id, current_user)
    postings = db.scalars(
        select(JobPosting)
        .where(JobPosting.research_id == run.id)
        .order_by(JobPosting.created_at.asc())
    ).all()

    if not postings:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No job postings available to export for this research run.",
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Job Title",
        "Employer",
        "Location",
        "Salary Min",
        "Salary Max",
        "Currency",
        "Pay Period",
        "Employment Type",
        "Publication Date",
        "Source",
        "Posting URL",
        "Matched Skills",
    ])

    for job in postings:
        matched = analyze_skills([{"title": job.title, "description": job.description or ""}])
        matched_str = "; ".join(s["skill"] for s in matched)
        writer.writerow([
            job.title,
            job.company or "",
            job.location or "",
            job.salary_min if job.salary_min is not None else "",
            job.salary_max if job.salary_max is not None else "",
            job.salary_currency or "",
            job.salary_period or "",
            job.employment_type or "",
            job.posted_at.isoformat() if job.posted_at else "",
            job.provider,
            job.source_url or "",
            matched_str,
        ])

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="talent_market_jobs_{run.id}.csv"'
        },
    )


@router.post("/{research_id}/cancel", response_model=ResearchRunResponse)
def cancel_research_run(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchRunResponse:
    """Cancel an active or paused research run and persist a cancellation event."""
    run = _get_user_run_or_404(db, research_id, current_user)
    cancellable = {"pending", "running", "pending_clarification", "pending_plan_approval"}
    if run.status not in cancellable:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot cancel research run in status '{run.status}'.",
        )

    run.status = "cancelled"
    run.current_step = "cancelled"
    db.add(
        ResearchEvent(
            research_id=run.id,
            event_type="research_cancelled",
            step_name="cancelled",
            message="Research run cancelled by user.",
        )
    )
    db.commit()
    db.refresh(run)
    return ResearchRunResponse.model_validate(run)


@router.post("/{research_id}/retry", response_model=ResearchRunResponse, status_code=status.HTTP_201_CREATED)
def retry_research_run(
    research_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchRunResponse:
    """
    Create a new research run reusing a failed, cancelled, or insufficient-data run's
    configuration while preserving the original run in history.
    """
    source_run = _get_user_run_or_404(db, research_id, current_user)
    retryable = {"failed", "cancelled", "insufficient_data"}
    if source_run.status not in retryable:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Retry is supported only for failed, cancelled, or insufficient_data runs (got '{source_run.status}').",
        )

    settings = get_settings()
    new_run = ResearchRun(
        user_id=current_user.id,
        original_request=source_run.original_request,
        status="pending",
        current_step="queued",
        thread_id=str(uuid4()),
        role=source_run.role,
        location=source_run.location,
        comparison_location=source_run.comparison_location,
        seniority=source_run.seniority,
        work_mode=source_run.work_mode,
        currency=source_run.currency,
        date_range=source_run.date_range,
        search_plan=source_run.search_plan,
        primary_provider=settings.primary_llm_provider,
        fallback_provider=settings.fallback_llm_provider,
    )
    db.add(new_run)
    db.flush()

    db.add(
        ResearchEvent(
            research_id=new_run.id,
            event_type="research_retried",
            step_name="queued",
            message=f"Retried from previous research run {source_run.id}.",
            event_metadata={"source_research_id": str(source_run.id)},
        )
    )
    db.commit()
    db.refresh(new_run)

    background_tasks.add_task(
        run_research_in_background,
        new_run.id,
        _resolve_session_factory(db),
    )
    return ResearchRunResponse.model_validate(new_run)


@router.delete("/{research_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_research_run(
    research_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a user-owned research run if it is not currently running."""
    run = _get_user_run_or_404(db, research_id, current_user)
    if run.status == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete an actively running research run. Cancel it first.",
        )

    db.delete(run)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
