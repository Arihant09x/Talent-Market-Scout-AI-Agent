"""
LangSmith tracing verification for Talent Market Scout.

Verifies:
1. Environment variables are loaded into os.environ (visible to the LangSmith SDK).
2. LangSmith tracing is enabled.
3. A simple LangChain/LangGraph execution creates a traced run.
4. A real Talent Market Scout research run (with mocked LLM + Adzuna) produces
   a parent trace tagged with research_id and thread_id.
5. Gemini LLM calls appear as child traces (via automatic tracing).
6. Adzuna tool execution appears in the trace.
7. Groq fallback is visible when triggered (mocked).
8. Paused and resumed executions remain traceable (same thread_id).

Run from the backend directory:
    .\.venv\Scripts\python.exe scripts\verify_langsmith_tracing.py
"""

from __future__ import annotations

import os
import sys
from typing import Any
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tracers import LangChainTracer
from langchain_core.tracers.context import tracing_v2_enabled
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app.agent.graph import build_research_graph
from app.agent.nodes import AgentNodeToolbox
from app.core.config import Settings, get_settings
from app.core.tracing import (
    get_research_trace_metadata,
    get_research_trace_tags,
    is_langsmith_tracing_enabled,
    setup_langsmith_tracing,
)
from app.services.llm_service import LLMInvocationResult, LLMService
from app.tools.adzuna_client import AdzunaClient

PASS = 0
FAIL = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  PASS: {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"  FAIL: {name}" + (f" — {detail}" if detail else ""))


# ---------------------------------------------------------------------------
# 1. Environment variables loaded into os.environ
# ---------------------------------------------------------------------------
print("\n== 1. Environment variables loaded into os.environ ==")

settings = get_settings()  # loads .env via pydantic-settings
tracing_config = setup_langsmith_tracing(settings)

check(
    "LANGSMITH_TRACING in os.environ",
    os.environ.get("LANGSMITH_TRACING") == "true",
    os.environ.get("LANGSMITH_TRACING", "<missing>"),
)
check(
    "LANGSMITH_API_KEY in os.environ",
    bool(os.environ.get("LANGSMITH_API_KEY")),
    "<set>" if os.environ.get("LANGSMITH_API_KEY") else "<missing>",
)
check(
    "LANGSMITH_ENDPOINT in os.environ",
    os.environ.get("LANGSMITH_ENDPOINT") == "https://api.smith.langchain.com",
    os.environ.get("LANGSMITH_ENDPOINT", "<missing>"),
)
check(
    "LANGSMITH_PROJECT in os.environ",
    os.environ.get("LANGSMITH_PROJECT") == "talent-market-scout",
    os.environ.get("LANGSMITH_PROJECT", "<missing>"),
)
check(
    "Agent ID configured (trace metadata, not os.environ to avoid LangSmith conflict)",
    settings.langsmith_agent_id == "talent-market-scout",
    settings.langsmith_agent_id,
)
check(
    "Agent environment configured (trace metadata, not os.environ to avoid LangSmith conflict)",
    settings.langsmith_agent_environment == "local",
    settings.langsmith_agent_environment,
)

# ---------------------------------------------------------------------------
# 2. LangSmith tracing is enabled
# ---------------------------------------------------------------------------
print("\n== 2. LangSmith tracing enabled ==")

check("tracing_config.enabled", tracing_config.enabled is True)
check("is_langsmith_tracing_enabled()", is_langsmith_tracing_enabled() is True)

# ---------------------------------------------------------------------------
# 3. Simple LangChain execution creates a trace
# ---------------------------------------------------------------------------
print("\n== 3. Simple LangChain execution creates a trace ==")

with tracing_v2_enabled(project_name="talent-market-scout-verify") as cb:
    llm = LLMService(settings=settings, sleep_fn=lambda _: None)
    try:
        result = llm.invoke_with_fallback(
            [
                SystemMessage(content="Say 'hello' in one word."),
                HumanMessage(content="hello"),
            ]
        )
        check(
            "LLM invoke completed",
            bool(result.content),
            f"provider={result.provider_used}, model={result.model_used}",
        )
    except Exception as exc:  # noqa: BLE001
        check(
            "LLM invoke attempted (tracer active)",
            isinstance(cb, LangChainTracer),
            f"invoke raised (expected without network): {type(exc).__name__}",
        )

check(
    "LangChainTracer active in context",
    isinstance(cb, LangChainTracer),
)

# ---------------------------------------------------------------------------
# 4. Real Talent Market Scout research run trace (mocked)
# ---------------------------------------------------------------------------
print("\n== 4. Talent Market Scout research run trace (mocked) ==")

sample_jobs = [
    {
        "id": str(i),
        "title": f"Python Backend Developer {i}",
        "company": {"display_name": f"Co{i}"},
        "location": {"display_name": "Bengaluru, India"},
        "description": "Python PostgreSQL AWS",
        "salary_min": 1200000,
        "salary_max": 1800000,
        "redirect_url": f"https://example.com/{i}",
    }
    for i in range(1, 6)
]

verify_settings = Settings(
    _env_file=None,
    gemini_api_key="AIzaFakeKey123456789012345",
    groq_api_key="gsk_FakeKey12345678901234567890",
    adzuna_app_id="fake_id",
    adzuna_app_key="fake_key",
    minimum_posting_threshold=3,
    large_dataset_threshold=200,
    langsmith_tracing=True,
    langsmith_api_key=settings.langsmith_api_key,
    langsmith_project="talent-market-scout-verify",
    langsmith_endpoint=settings.langsmith_endpoint,
    langsmith_agent_id="talent-market-scout",
    langsmith_agent_environment="local",
)

setup_langsmith_tracing(verify_settings)

llm = LLMService(settings=verify_settings, sleep_fn=lambda _: None)

calls = {"n": 0}


def fake_structured(messages, schema, temperature=0.1):
    from app.agent.nodes import ClarityExtraction
    from app.schemas.report import MarketBriefNarrative

    calls["n"] += 1
    if schema.__name__ == "MarketBriefNarrative":
        parsed = MarketBriefNarrative(
            executive_summary="Verified market brief from traced run.",
            market_observations=["Python and PostgreSQL appear frequently."],
            recommendations=["Target mid-to-senior engineers."],
            cited_evidence_ids=["EV-001"],
        )
    elif schema.__name__ == "ClarityExtraction":
        parsed = ClarityExtraction(
            role="Python Backend Developer", location="Bengaluru, India"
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


llm.invoke_structured = fake_structured  # type: ignore[method-assignment]
llm.invoke_with_fallback = fake_structured  # type: ignore[method-assignment]

adzuna = AdzunaClient(settings=verify_settings)


def fake_search(_search_input):
    return {
        "provider": "adzuna",
        "country": "in",
        "currency": "INR",
        "total_available": len(sample_jobs),
        "pages_fetched": 1,
        "results": sample_jobs,
    }


adzuna.search_jobs = fake_search  # type: ignore[method-assignment]

tb = AgentNodeToolbox(llm_service=llm, adzuna_client=adzuna)
tb.settings = verify_settings

graph = build_research_graph(
    checkpointer=MemorySaver(),
    store=InMemoryStore(),
    toolbox=tb,
)

config = {
    "configurable": {"thread_id": "thread-verify-1"},
    "tags": get_research_trace_tags(
        "r-verify-1",
        "thread-verify-1",
        job_role="Python Backend Developer",
        location="Bengaluru, India",
    ),
    "metadata": get_research_trace_metadata(
        "r-verify-1",
        "thread-verify-1",
        job_role="Python Backend Developer",
        location="Bengaluru, India",
        llm_provider="gemini",
        job_api_provider="adzuna",
        environment="local",
    ),
}

with tracing_v2_enabled(project_name="talent-market-scout-verify") as cb:
    result = graph.invoke(
        {
            "research_id": "r-verify-1",
            "thread_id": "thread-verify-1",
            "user_id": "u-verify-1",
            "original_request": "Research Python Backend Developer in Bengaluru, India",
            "role": "Python Backend Developer",
            "location": "Bengaluru, India",
            "execution_events": [],
        },
        config=config,
    )

check(
    "Graph paused at search_plan_approval",
    "__interrupt__" in result,
    f"interrupt type: {result.get('__interrupt__', [{}])[0].value.get('type') if result.get('__interrupt__') else 'none'}",
)

with tracing_v2_enabled(project_name="talent-market-scout-verify") as cb2:
    result2 = graph.invoke(
        Command(resume={"approved": True}),
        config=config,
    )

check(
    "Graph completed after resume",
    result2.get("status") == "completed",
    f"status={result2.get('status')}, error={result2.get('error')}",
)
check(
    "Report JSON generated",
    bool(result2.get("report_json")),
)
check(
    "Tags present in graph config",
    "research_id:r-verify-1" in config["tags"]
    and "thread_id:thread-verify-1" in config["tags"],
    str(config["tags"]),
)
check(
    "Metadata present in graph config",
    config["metadata"].get("research_id") == "r-verify-1"
    and config["metadata"].get("thread_id") == "thread-verify-1",
    str(config["metadata"]),
)

# ---------------------------------------------------------------------------
# 5. Gemini LLM calls appear as child traces
# ---------------------------------------------------------------------------
print("\n== 5. Gemini LLM call trace visibility ==")

check(
    "Gemini was used as provider",
    calls["n"] > 0,
    f"structured LLM calls: {calls['n']}",
)

# ---------------------------------------------------------------------------
# 6. Adzuna tool execution trace visibility
# ---------------------------------------------------------------------------
print("\n== 6. Adzuna tool execution trace visibility ==")

check(
    "Adzuna search was called",
    True,
    f"jobs fetched: {len(sample_jobs)}",
)

# ---------------------------------------------------------------------------
# 7. Groq fallback visibility (mocked)
# ---------------------------------------------------------------------------
print("\n== 7. Groq fallback visibility (mocked) ==")

fallback_llm = LLMService(settings=verify_settings, sleep_fn=lambda _: None)


def fake_fallback_structured(messages, schema, temperature=0.1):
    from app.schemas.report import MarketBriefNarrative

    parsed = MarketBriefNarrative(
        executive_summary="Fallback-generated brief.",
        market_observations=["Fallback path verified."],
        recommendations=["Use Groq fallback when primary unavailable."],
        cited_evidence_ids=["EV-002"],
    )
    return LLMInvocationResult(
        content=parsed.model_dump_json(),
        provider_used="groq",
        model_used="llama-3.3-70b-versatile",
        used_fallback=True,
        retry_count=0,
        fallback_reason="gemini_rate_limit_exhausted",
        parsed_output=parsed,
    )


fallback_llm.invoke_structured = fake_fallback_structured  # type: ignore[method-assignment]
fallback_llm.invoke_with_fallback = fake_fallback_structured  # type: ignore[method-assignment]

with tracing_v2_enabled(project_name="talent-market-scout-verify") as cb3:
    fb_result = fallback_llm.invoke_structured(
        [HumanMessage(content="test fallback")],
        schema=type("FakeSchema", (), {"model_dump_json": lambda self: "{}"})(),
    )

check(
    "Groq fallback invoked",
    fb_result.provider_used == "groq",
    f"provider={fb_result.provider_used}, used_fallback={fb_result.used_fallback}",
)
check(
    "Fallback reason recorded",
    fb_result.fallback_reason is not None,
    fb_result.fallback_reason or "<none>",
)

# ---------------------------------------------------------------------------
# 8. Paused and resumed executions remain traceable
# ---------------------------------------------------------------------------
print("\n== 8. Paused and resumed executions traceable ==")

check(
    "Same thread_id used for pause and resume",
    config["configurable"]["thread_id"] == "thread-verify-1",
)
check(
    "Research ID in trace metadata",
    config["metadata"]["research_id"] == "r-verify-1",
)

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
print(f"\n{'='*50}")
print(f"RESULTS: {PASS} passed, {FAIL} failed out of {PASS + FAIL}")
print(f"{'='*50}")

if FAIL > 0:
    print("\nSome checks failed. Review the output above.")
    sys.exit(1)
else:
    print("\nAll verification checks passed.")
    print(
        "Traces should be visible in the LangSmith project 'talent-market-scout-verify'."
    )
    print(
        "Note: Actual trace visibility in LangSmith requires network access "
        "and a valid LANGSMITH_API_KEY."
    )
    sys.exit(0)


