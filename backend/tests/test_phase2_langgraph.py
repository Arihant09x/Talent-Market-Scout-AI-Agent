"""Phase 2 tests for LangGraph StateGraph: interrupt/resume, retries, parallel Send, and Store isolation."""

from types import SimpleNamespace

from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app.agent.graph import build_research_graph
from app.agent.nodes import AgentNodeToolbox
from app.agent.persistence import (
    delete_user_preferences_from_store,
    load_user_preferences_from_store,
    save_user_preferences_to_store,
)
from app.core.config import Settings
from app.schemas.report import MarketBriefNarrative
from app.services.llm_service import LLMInvocationResult, LLMService
from app.tools.adzuna_client import AdzunaClient


def _make_fake_toolbox(postings_per_call: list[list[dict]], settings: Settings | None = None) -> AgentNodeToolbox:
    active_settings = settings or Settings(
        _env_file=None,
        gemini_api_key="AIzaFakeKey123456789012345",
        adzuna_app_id="id",
        adzuna_app_key="key",
        minimum_posting_threshold=3,
        large_dataset_threshold=200,
    )
    llm = LLMService(settings=active_settings, sleep_fn=lambda _: None)

    def fake_structured(messages, schema, temperature=0.1):
        if schema.__name__ == "MarketBriefNarrative":
            parsed = MarketBriefNarrative(
                executive_summary="Validated market brief generated from real postings.",
                market_observations=["Python and PostgreSQL appear frequently."],
                recommendations=["Target mid-to-senior engineers with hybrid flexibility."],
                cited_evidence_ids=["EV-001"],
            )
        else:
            parsed = schema()
        return LLMInvocationResult(
            content=parsed.model_dump_json(),
            provider_used="gemini",
            model_used="gemini-2.5-flash",
            used_fallback=False,
            retry_count=0,
            parsed_output=parsed,
        )

    llm.invoke_structured = fake_structured  # type: ignore[method-assign]

    call_idx = {"i": 0}
    adzuna = AdzunaClient(settings=active_settings)

    def fake_search(_search_input):
        idx = min(call_idx["i"], len(postings_per_call) - 1)
        call_idx["i"] += 1
        return {
            "provider": "adzuna",
            "country": "in",
            "currency": "INR",
            "total_available": len(postings_per_call[idx]),
            "pages_fetched": 1,
            "results": postings_per_call[idx],
        }

    adzuna.search_jobs = fake_search  # type: ignore[method-assign]
    tb = AgentNodeToolbox(llm_service=llm, adzuna_client=adzuna)
    tb.settings = active_settings
    return tb


def test_clarification_and_plan_approval_interrupt_resume_same_thread() -> None:
    """Ambiguous request pauses twice (clarification -> plan approval) and resumes on same thread_id."""
    sample_jobs = [
        {"id": str(i), "title": "Python Backend Developer", "company": {"display_name": f"Co{i}"}, "location": {"display_name": "Bengaluru"}, "description": "Python PostgreSQL AWS", "salary_min": 1200000, "salary_max": 1800000, "redirect_url": f"https://example.com/{i}"}
        for i in range(1, 6)
    ]
    tb = _make_fake_toolbox([sample_jobs])
    graph = build_research_graph(checkpointer=MemorySaver(), store=InMemoryStore(), toolbox=tb)
    config = {"configurable": {"thread_id": "thread-hitl-1"}}

    # 1. Start with ambiguous request ("Find developers")
    out1 = graph.invoke(
        {
            "research_id": "r-1",
            "thread_id": "thread-hitl-1",
            "user_id": "u-1",
            "original_request": "Find developers",
        },
        config=config,
    )
    assert "__interrupt__" in out1
    assert out1["__interrupt__"][0].value["type"] == "clarification"

    # 2. Resume with clarification answers -> should pause at search_plan_approval
    out2 = graph.invoke(
        Command(resume={"role": "Python Backend Developer", "location": "Bengaluru, India", "currency": "INR"}),
        config=config,
    )
    assert "__interrupt__" in out2
    assert out2["__interrupt__"][0].value["type"] == "search_plan_approval"

    # 3. Resume with plan approval + edits -> completes report
    out3 = graph.invoke(
        Command(resume={"approved": True, "edits": {"seniority": "mid"}}),
        config=config,
    )
    assert out3["status"] == "completed"
    assert out3["report_json"]["hiring_outlook"]["classification"] in ("Favourable", "Competitive", "Hard to fill")
    assert len(out3["evidence_records"]) >= 1


def test_broaden_search_max_two_retries_then_insufficient_data() -> None:
    """When postings remain 0, broaden_search runs at most 2 retries and stops with insufficient_data."""
    tb = _make_fake_toolbox([[], [], []])
    graph = build_research_graph(checkpointer=MemorySaver(), store=InMemoryStore(), toolbox=tb)
    config = {"configurable": {"thread_id": "thread-retry-1"}}

    out1 = graph.invoke(
        {
            "research_id": "r-2",
            "thread_id": "thread-retry-1",
            "user_id": "u-1",
            "original_request": "Research Rust Kernel Engineer in Antarctica",
            "role": "Rust Kernel Engineer",
            "location": "Antarctica",
        },
        config=config,
    )
    assert out1["__interrupt__"][0].value["type"] == "search_plan_approval"

    out2 = graph.invoke(Command(resume={"approved": True}), config=config)
    assert out2["retry_count"] == 2
    assert out2["status"] == "insufficient_data"


def test_parallel_send_analysis_for_large_dataset() -> None:
    """Datasets > 200 postings fan out via LangGraph Send and merge without duplicate counts."""
    large_jobs = [
        {
            "id": str(i),
            "title": "Python Engineer",
            "company": {"display_name": f"Corp{i}"},
            "location": {"display_name": "London"},
            "description": "Python SQL Docker",
            "salary_min": 70000,
            "salary_max": 90000,
            "redirect_url": f"https://example.com/{i}",
        }
        for i in range(1, 211)
    ]
    tb = _make_fake_toolbox([large_jobs])
    graph = build_research_graph(checkpointer=MemorySaver(), store=InMemoryStore(), toolbox=tb)
    config = {"configurable": {"thread_id": "thread-send-210"}}

    graph.invoke(
        {
            "research_id": "r-3",
            "thread_id": "thread-send-210",
            "user_id": "u-1",
            "original_request": "Research Python Engineer in London",
            "role": "Python Engineer",
            "location": "London",
        },
        config=config,
    )
    out = graph.invoke(Command(resume={"approved": True}), config=config)
    assert out["status"] == "completed"
    assert len(out["batch_results"]) > 1
    assert out["analysis_results"]["demand"]["total_postings"] == 210


def test_long_term_store_user_isolation() -> None:
    """Preferences stored in LangGraph Store are strictly isolated per user_id."""
    store = InMemoryStore()
    save_user_preferences_to_store("user-a", {"preferred_currency": "INR"}, store=store)
    save_user_preferences_to_store("user-b", {"preferred_currency": "GBP"}, store=store)

    assert load_user_preferences_from_store("user-a", store=store)["preferred_currency"] == "INR"
    assert load_user_preferences_from_store("user-b", store=store)["preferred_currency"] == "GBP"
    delete_user_preferences_from_store("user-a", store=store)
    assert load_user_preferences_from_store("user-a", store=store) == {}
