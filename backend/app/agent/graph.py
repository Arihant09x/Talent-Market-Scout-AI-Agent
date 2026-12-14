"""
LangGraph StateGraph assembly for Talent Market Scout.

Connects all modular nodes with conditional routing for:
1. Request clarity -> Clarification interrupt() vs direct Search Plan.
2. Search Plan approval interrupt() -> Adzuna job retrieval.
3. Posting threshold check -> Broaden & retry (max 2) vs Parallel Send (>200) vs Sequential analysis.
4. Report validation -> Persist vs safe failure handling.
"""

import math
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agent.nodes import AgentNodeToolbox, build_nodes
from app.agent.persistence import get_checkpointer, get_preference_store
from app.agent.state import AgentState
from app.core.config import get_settings


def build_research_graph(
    checkpointer: Any = None,
    store: Any = None,
    toolbox: AgentNodeToolbox | None = None,
):
    """Compile and return the Talent Market Scout LangGraph StateGraph."""
    settings = get_settings()
    nodes = build_nodes(toolbox=toolbox)

    graph = StateGraph(AgentState)

    for name, fn in nodes.items():
        graph.add_node(name, fn)

    # 1. Intake & clarity
    graph.add_edge(START, "intake_request")
    graph.add_edge("intake_request", "analyze_request_clarity")

    def route_after_clarity(state: AgentState) -> str:
        if state.get("clarification_needed"):
            return "prepare_clarification"
        return "build_search_plan"

    graph.add_conditional_edges(
        "analyze_request_clarity",
        route_after_clarity,
        {
            "prepare_clarification": "prepare_clarification",
            "build_search_plan": "build_search_plan",
        },
    )

    graph.add_edge("prepare_clarification", "collect_clarification")
    graph.add_edge("collect_clarification", "build_search_plan")

    # 2. Search plan approval & retrieval
    graph.add_edge("build_search_plan", "request_search_plan_approval")
    graph.add_edge("request_search_plan_approval", "fetch_job_postings")

    def route_after_fetch(state: AgentState) -> str:
        if state.get("error"):
            return "handle_failure"
        return "normalize_job_postings"

    graph.add_conditional_edges(
        "fetch_job_postings",
        route_after_fetch,
        {
            "handle_failure": "handle_failure",
            "normalize_job_postings": "normalize_job_postings",
        },
    )

    graph.add_edge("normalize_job_postings", "deduplicate_job_postings")
    graph.add_edge("deduplicate_job_postings", "check_posting_count")

    # 3. Posting-count threshold, retry (max 2), and parallel Send (>200) routing
    def route_after_posting_check(state: AgentState) -> str | list[Send]:
        if state.get("error"):
            return "handle_failure"

        count = state.get("posting_count", 0)
        threshold = state.get("minimum_posting_threshold", settings.minimum_posting_threshold)
        retry_count = state.get("retry_count", 0)
        max_retries = state.get("max_retries", 2)

        if count < threshold and retry_count < max_retries:
            return "broaden_search"

        if count == 0:
            return "handle_failure"

        if count > settings.large_dataset_threshold:
            jobs = state.get("deduplicated_jobs") or []
            aliases = (state.get("user_preferences") or {}).get("skill_alias_preferences") or {}
            num_workers = max(1, min(settings.max_parallel_analysis_workers, 8))
            batch_size = max(1, math.ceil(len(jobs) / num_workers))
            sends: list[Send] = []
            for idx in range(0, len(jobs), batch_size):
                sends.append(
                    Send(
                        "analyze_batch_worker",
                        {
                            "batch_index": idx // batch_size,
                            "batch_jobs": jobs[idx : idx + batch_size],
                            "skill_aliases": aliases,
                        },
                    )
                )
            return sends

        return "analyze_demand"

    graph.add_conditional_edges(
        "check_posting_count",
        route_after_posting_check,
        [
            "broaden_search",
            "handle_failure",
            "analyze_batch_worker",
            "analyze_demand",
        ],
    )

    graph.add_edge("broaden_search", "fetch_job_postings")

    # Parallel branch
    graph.add_edge("analyze_batch_worker", "merge_batch_analysis")
    graph.add_edge("merge_batch_analysis", "analyze_location_comparison")

    # Sequential branch
    graph.add_edge("analyze_demand", "analyze_salary")
    graph.add_edge("analyze_salary", "analyze_skills")
    graph.add_edge("analyze_skills", "analyze_employers")
    graph.add_edge("analyze_employers", "analyze_location_comparison")

    # Evidence & report generation
    graph.add_edge("analyze_location_comparison", "build_evidence")
    graph.add_edge("build_evidence", "generate_market_report")

    def route_after_generation(state: AgentState) -> str:
        if state.get("error"):
            return "handle_failure"
        return "validate_market_report"

    graph.add_conditional_edges(
        "generate_market_report",
        route_after_generation,
        {
            "handle_failure": "handle_failure",
            "validate_market_report": "validate_market_report",
        },
    )

    def route_after_validation(state: AgentState) -> str:
        if state.get("error") or state.get("status") == "failed":
            return "handle_failure"
        return "persist_report"

    graph.add_conditional_edges(
        "validate_market_report",
        route_after_validation,
        {
            "handle_failure": "handle_failure",
            "persist_report": "persist_report",
        },
    )

    graph.add_edge("persist_report", END)
    graph.add_edge("handle_failure", END)

    active_checkpointer = checkpointer if checkpointer is not None else get_checkpointer()
    active_store = store if store is not None else get_preference_store()

    return graph.compile(checkpointer=active_checkpointer, store=active_store)
