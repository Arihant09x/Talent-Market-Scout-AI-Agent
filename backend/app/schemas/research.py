"""Research run, job posting, timeline event, and market report schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ResearchCreateRequest(BaseModel):
    """Payload to create a new talent market research run."""

    original_request: str = Field(min_length=3, max_length=2000)
    role: str | None = Field(default=None, max_length=255)
    alternative_job_titles: list[str] = Field(default_factory=list)
    location: str | None = Field(default=None, max_length=255)
    comparison_location: str | None = Field(default=None, max_length=255)
    seniority: str | None = Field(default=None, max_length=50)
    work_mode: str | None = Field(default=None, max_length=50)
    employment_type: str | None = Field(default=None, max_length=100)
    currency: str | None = Field(default=None, max_length=10)
    date_range: str | None = Field(default=None, max_length=50)


class ResearchCompareRequest(BaseModel):
    """Payload to launch a two-location comparison research run."""

    role: str = Field(min_length=2, max_length=255)
    location: str = Field(min_length=2, max_length=255)
    comparison_location: str = Field(min_length=2, max_length=255)
    seniority: str | None = Field(default=None, max_length=50)
    work_mode: str | None = Field(default=None, max_length=50)
    currency: str | None = Field(default=None, max_length=10)
    date_range: str | None = Field(default="30d", max_length=50)


class ResearchResumeRequest(BaseModel):
    """Payload to resume a paused LangGraph research run via Command(resume=...)."""

    resume_data: dict[str, Any]


class ResearchRunResponse(BaseModel):
    """Database-backed representation of a research run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    original_request: str
    normalized_request: str | None = None
    status: str
    current_step: str | None
    thread_id: str | None
    role: str | None
    location: str | None
    comparison_location: str | None
    seniority: str | None
    work_mode: str | None
    currency: str | None
    date_range: str | None
    clarification_data: dict[str, Any] | None
    search_plan: dict[str, Any] | None
    search_plan_edits: dict[str, Any] | None = None
    postings_fetched: int = 0
    duplicates_removed: int = 0
    retry_count: int
    primary_provider: str | None
    fallback_provider: str | None
    actual_provider_used: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ResearchListResponse(BaseModel):
    """Paginated/list wrapper for research runs."""

    items: list[ResearchRunResponse]
    total: int


class JobPostingResponse(BaseModel):
    """Normalized job posting persisted for a research run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    research_id: UUID
    provider: str
    external_job_id: str
    title: str
    company: str | None
    location: str | None
    salary_min: float | None
    salary_max: float | None
    salary_currency: str | None
    salary_period: str | None
    employment_type: str | None
    posted_at: datetime | None
    source_url: str | None
    created_at: datetime


class ResearchEventResponse(BaseModel):
    """Timeline event emitted during agent execution."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    research_id: UUID
    event_type: str
    step_name: str | None
    message: str
    event_metadata: dict[str, Any] | None
    provider: str | None
    duration_ms: int | None
    created_at: datetime


class MarketReportResponse(BaseModel):
    """Market report associated with a research run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    research_id: UUID
    report_json: dict[str, Any] | None
    report_markdown: str | None
    pdf_path: str | None
    created_at: datetime
