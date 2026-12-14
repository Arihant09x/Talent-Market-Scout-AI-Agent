"""Add Phase 2 research run tracking columns.

Revision ID: 0002_phase2_research_fields
Revises: 0001_initial_schema
Create Date: 2026-12-13 07:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase2_research_fields"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

jsonb_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.add_column("research_runs", sa.Column("normalized_request", sa.Text(), nullable=True))
    op.add_column("research_runs", sa.Column("search_plan_edits", jsonb_type, nullable=True))
    op.add_column(
        "research_runs",
        sa.Column("postings_fetched", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "research_runs",
        sa.Column("duplicates_removed", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("research_runs", "duplicates_removed")
    op.drop_column("research_runs", "postings_fetched")
    op.drop_column("research_runs", "search_plan_edits")
    op.drop_column("research_runs", "normalized_request")
