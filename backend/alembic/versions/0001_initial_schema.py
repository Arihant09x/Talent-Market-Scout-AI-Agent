"""Initial schema for Talent Market Scout application tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-13 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

jsonb_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("preferred_locations", jsonb_type, nullable=False),
        sa.Column("preferred_currency", sa.String(length=10), nullable=True),
        sa.Column("preferred_seniority", sa.String(length=50), nullable=True),
        sa.Column("preferred_work_mode", sa.String(length=50), nullable=True),
        sa.Column("preferred_job_titles", jsonb_type, nullable=False),
        sa.Column("skill_alias_preferences", jsonb_type, nullable=False),
        sa.Column("other_preferences", jsonb_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_preferences_user_id", "user_preferences", ["user_id"], unique=True)

    op.create_table(
        "research_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("original_request", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("current_step", sa.String(length=100), nullable=True),
        sa.Column("thread_id", sa.String(length=100), nullable=True),
        sa.Column("role", sa.String(length=255), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("comparison_location", sa.String(length=255), nullable=True),
        sa.Column("seniority", sa.String(length=50), nullable=True),
        sa.Column("work_mode", sa.String(length=50), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=True),
        sa.Column("date_range", sa.String(length=50), nullable=True),
        sa.Column("clarification_data", jsonb_type, nullable=True),
        sa.Column("search_plan", jsonb_type, nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("primary_provider", sa.String(length=50), nullable=True),
        sa.Column("fallback_provider", sa.String(length=50), nullable=True),
        sa.Column("actual_provider_used", sa.String(length=50), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_research_runs_user_id", "research_runs", ["user_id"], unique=False)
    op.create_index("ix_research_runs_status", "research_runs", ["status"], unique=False)
    op.create_index("ix_research_runs_thread_id", "research_runs", ["thread_id"], unique=False)
    op.create_index(
        "ix_research_runs_user_id_created_at",
        "research_runs",
        ["user_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "job_postings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("research_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("external_job_id", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("company", sa.String(length=255), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("salary_min", sa.Float(), nullable=True),
        sa.Column("salary_max", sa.Float(), nullable=True),
        sa.Column("salary_currency", sa.String(length=10), nullable=True),
        sa.Column("salary_period", sa.String(length=50), nullable=True),
        sa.Column("employment_type", sa.String(length=100), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("raw_data", jsonb_type, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["research_id"], ["research_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "research_id",
            "provider",
            "external_job_id",
            name="uq_job_postings_research_provider_external_id",
        ),
    )
    op.create_index("ix_job_postings_research_id", "job_postings", ["research_id"], unique=False)
    op.create_index("ix_job_postings_created_at", "job_postings", ["created_at"], unique=False)
    op.create_index(
        "ix_job_postings_research_id_created_at",
        "job_postings",
        ["research_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "market_reports",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("research_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("report_json", jsonb_type, nullable=True),
        sa.Column("report_markdown", sa.Text(), nullable=True),
        sa.Column("pdf_path", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["research_id"], ["research_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_market_reports_research_id", "market_reports", ["research_id"], unique=True)
    op.create_index("ix_market_reports_created_at", "market_reports", ["created_at"], unique=False)

    op.create_table(
        "research_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("research_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("step_name", sa.String(length=100), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata", jsonb_type, nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["research_id"], ["research_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_research_events_research_id", "research_events", ["research_id"], unique=False)
    op.create_index("ix_research_events_created_at", "research_events", ["created_at"], unique=False)
    op.create_index(
        "ix_research_events_research_id_created_at",
        "research_events",
        ["research_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("research_events")
    op.drop_table("market_reports")
    op.drop_table("job_postings")
    op.drop_table("research_runs")
    op.drop_table("user_preferences")
    op.drop_table("users")
