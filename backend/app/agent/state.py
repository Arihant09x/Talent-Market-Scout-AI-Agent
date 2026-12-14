"""
Typed LangGraph state definitions for the Talent Market Scout research agent.

Every field passed between graph nodes is explicitly typed here so the
workflow is predictable, inspectable, and easy to debug.
"""

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    """Main state object flowing through the Talent Market Scout StateGraph."""

    # Identifiers
    research_id: str
    thread_id: str
    user_id: str

    # Request & extracted parameters
    original_request: str
    normalized_request: str
    role: str | None
    alternative_job_titles: list[str]
    location: str | None
    comparison_location: str | None
    seniority: str | None
    work_mode: str | None
    employment_type: str | None
    currency: str | None
    date_range: str | None
    user_preferences: dict[str, Any]

    # Clarification (HITL Pause 1)
    clarification_needed: bool
    clarification_questions: list[str]
    clarification_answers: dict[str, Any]

    # Search plan (HITL Pause 2)
    search_plan: dict[str, Any]
    search_plan_approved: bool
    search_plan_edits: dict[str, Any]

    # Job collection & deduplication
    fetched_jobs: list[dict[str, Any]]
    normalized_jobs: list[dict[str, Any]]
    deduplicated_jobs: list[dict[str, Any]]
    comparison_fetched_jobs: list[dict[str, Any]]
    comparison_deduplicated_jobs: list[dict[str, Any]]
    duplicates_removed: int
    posting_count: int
    minimum_posting_threshold: int
    retry_count: int
    max_retries: int

    # Parallel batch analysis accumulator (used by LangGraph Send API)
    batch_results: Annotated[list[dict[str, Any]], operator.add]

    # Analysis & evidence
    analysis_results: dict[str, Any]
    evidence_records: list[dict[str, Any]]
    comparison_results: dict[str, Any] | None

    # Final validated output
    report_json: dict[str, Any] | None
    report_markdown: str | None

    # Audit & execution status
    provider_metadata: dict[str, Any]
    execution_events: list[dict[str, Any]]
    error: str | None
    status: str


class BatchWorkerState(TypedDict):
    """Isolated payload sent to each parallel worker via LangGraph Send."""

    batch_index: int
    batch_jobs: list[dict[str, Any]]
    skill_aliases: dict[str, Any]
