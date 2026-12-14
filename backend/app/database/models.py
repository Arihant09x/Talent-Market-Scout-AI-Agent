"""
SQLAlchemy ORM models for Talent Market Scout.

Tables:
1. users
2. user_preferences
3. research_runs
4. job_postings
5. market_reports
6. research_events
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import (
    Base,
    JSONBType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Registered platform user."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    preferences: Mapped["UserPreference | None"] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    research_runs: Mapped[list["ResearchRun"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class UserPreference(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Long-term user recruiting preferences used to personalize research runs."""

    __tablename__ = "user_preferences"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    preferred_locations: Mapped[list[str]] = mapped_column(JSONBType, default=list, nullable=False)
    preferred_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    preferred_seniority: Mapped[str | None] = mapped_column(String(50), nullable=True)
    preferred_work_mode: Mapped[str | None] = mapped_column(String(50), nullable=True)
    preferred_job_titles: Mapped[list[str]] = mapped_column(JSONBType, default=list, nullable=False)
    skill_alias_preferences: Mapped[dict[str, Any]] = mapped_column(JSONBType, default=dict, nullable=False)
    other_preferences: Mapped[dict[str, Any]] = mapped_column(JSONBType, default=dict, nullable=False)

    user: Mapped["User"] = relationship(back_populates="preferences")


class ResearchRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tracks a single talent market research request and its execution metadata."""

    __tablename__ = "research_runs"
    __table_args__ = (
        Index("ix_research_runs_user_id_created_at", "user_id", "created_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_request: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    current_step: Mapped[str | None] = mapped_column(String(100), nullable=True)
    thread_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    comparison_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    seniority: Mapped[str | None] = mapped_column(String(50), nullable=True)
    work_mode: Mapped[str | None] = mapped_column(String(50), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    date_range: Mapped[str | None] = mapped_column(String(50), nullable=True)

    clarification_data: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    search_plan: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    search_plan_edits: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    postings_fetched: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    primary_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fallback_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    actual_provider_used: Mapped[str | None] = mapped_column(String(50), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship(back_populates="research_runs")
    job_postings: Mapped[list["JobPosting"]] = relationship(
        back_populates="research_run",
        cascade="all, delete-orphan",
    )
    market_report: Mapped["MarketReport | None"] = relationship(
        back_populates="research_run",
        uselist=False,
        cascade="all, delete-orphan",
    )
    events: Mapped[list["ResearchEvent"]] = relationship(
        back_populates="research_run",
        cascade="all, delete-orphan",
    )


class JobPosting(Base, UUIDPrimaryKeyMixin):
    """Normalized job posting retrieved from an external provider for a research run."""

    __tablename__ = "job_postings"
    __table_args__ = (
        UniqueConstraint(
            "research_id",
            "provider",
            "external_job_id",
            name="uq_job_postings_research_provider_external_id",
        ),
        Index("ix_job_postings_research_id_created_at", "research_id", "created_at"),
    )

    research_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    external_job_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    salary_period: Mapped[str | None] = mapped_column(String(50), nullable=True)
    employment_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    research_run: Mapped["ResearchRun"] = relationship(back_populates="job_postings")


class MarketReport(Base, UUIDPrimaryKeyMixin):
    """Generated structured and narrative market brief for a research run."""

    __tablename__ = "market_reports"

    research_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    report_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    report_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    research_run: Mapped["ResearchRun"] = relationship(back_populates="market_report")


class ResearchEvent(Base, UUIDPrimaryKeyMixin):
    """Audit and progress event emitted during a research run."""

    __tablename__ = "research_events"
    __table_args__ = (
        Index("ix_research_events_research_id_created_at", "research_id", "created_at"),
    )

    research_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    step_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    # Mapped to DB column "metadata" while avoiding SQLAlchemy's reserved Base.metadata attribute.
    event_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONBType, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    research_run: Mapped["ResearchRun"] = relationship(back_populates="events")
