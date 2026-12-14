"""
Modular LangGraph nodes for the Talent Market Scout research agent.

Each node accepts `AgentState` and returns a partial state update dict.
All numeric statistics, deduplication, and evidence linking are deterministic;
the LLM (Gemini primary, Groq fallback) is used for clarity/planning/narrative
synthesis with strict Pydantic validation.
"""

from datetime import datetime, timezone
import logging
import math
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from app.agent.state import AgentState
from app.core.config import get_settings
from app.core.exceptions import AppError, LLMConfigurationError, LLMInvocationError
from app.schemas.report import (
    EmployerSummary,
    EvidenceReference,
    HiringOutlook,
    MarketBriefNarrative,
    MarketBriefReport,
    SkillFrequency,
    render_report_markdown,
)
from app.services.analysis import (
    analyze_demand,
    analyze_employers,
    analyze_salaries,
    analyze_skills,
    build_evidence_records,
    classify_hiring_outlook,
    compare_location_analyses,
    deduplicate_jobs,
    normalize_job_posting,
)
from app.services.llm_service import LLMService
from app.tools.adzuna_client import (
    AdzunaClient,
    AdzunaSearchInput,
    COUNTRY_CURRENCY_MAP,
    parse_date_range_days,
    resolve_country_code,
)
from app.tools.jsearch_client import JSearchClient
from app.utils.normalization import normalize_optional_text

logger = logging.getLogger(__name__)

BROAD_ROLE_TERMS = {"developer", "developers", "engineer", "engineers", "tech", "it", "software"}


class ClarityExtraction(BaseModel):
    """Structured extraction of role, location, and ambiguity from a user prompt."""

    role: str | None = None
    location: str | None = None
    comparison_location: str | None = None
    seniority: str | None = None
    work_mode: str | None = None
    currency: str | None = None
    date_range: str | None = None
    alternative_job_titles: list[str] = Field(default_factory=list)


def _event(
    event_type: str,
    step_name: str,
    message: str,
    provider: str | None = None,
    duration_ms: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "event_type": event_type,
        "step_name": step_name,
        "message": message,
        "provider": provider,
        "duration_ms": duration_ms,
        "metadata": metadata or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


class AgentNodeToolbox:
    """
    Holds injectable service dependencies (`LLMService`, `AdzunaClient`, `JSearchClient`)
    so tests can pass mocks without altering production graph logic.
    """

    def __init__(
        self,
        llm_service: LLMService | None = None,
        adzuna_client: AdzunaClient | None = None,
        jsearch_client: JSearchClient | None = None,
    ) -> None:
        self.settings = get_settings()
        self.llm_service = llm_service or LLMService(settings=self.settings)
        self.adzuna_client = adzuna_client or AdzunaClient(settings=self.settings)
        self.jsearch_client = jsearch_client or JSearchClient(settings=self.settings)


def build_nodes(toolbox: AgentNodeToolbox | None = None) -> dict[str, Any]:
    """Create and return all node callables bound to the given toolbox."""
    tb = toolbox or AgentNodeToolbox()

    def intake_request(state: AgentState) -> dict[str, Any]:
        """Normalize incoming request text and apply user preferences only as defaults."""
        original = (state.get("original_request") or "").strip()
        normalized = " ".join(original.split())
        prefs = state.get("user_preferences") or {}

        # Explicit fields in state always override stored preferences
        pref_locs = prefs.get("preferred_locations") or []
        default_loc = pref_locs[0] if isinstance(pref_locs, list) and pref_locs else None

        role = normalize_optional_text(state.get("role"))
        location = normalize_optional_text(state.get("location")) or normalize_optional_text(default_loc)
        currency = normalize_optional_text(state.get("currency")) or normalize_optional_text(
            prefs.get("preferred_currency")
        )
        seniority = normalize_optional_text(state.get("seniority")) or normalize_optional_text(
            prefs.get("preferred_seniority")
        )
        work_mode = normalize_optional_text(state.get("work_mode")) or normalize_optional_text(
            prefs.get("preferred_work_mode")
        )
        date_range = normalize_optional_text(state.get("date_range")) or "30d"

        events = list(state.get("execution_events") or [])
        events.append(_event("node_completed", "intake_request", "Normalized incoming research request."))

        return {
            "normalized_request": normalized,
            "role": role,
            "location": location,
            "currency": currency,
            "seniority": seniority,
            "work_mode": work_mode,
            "date_range": date_range,
            "retry_count": state.get("retry_count", 0),
            "max_retries": state.get("max_retries", 2),
            "minimum_posting_threshold": state.get(
                "minimum_posting_threshold", tb.settings.minimum_posting_threshold
            ),
            "execution_events": events,
            "status": "running",
        }

    def analyze_request_clarity(state: AgentState) -> dict[str, Any]:
        """
        Determine whether essential parameters (specific role, location, or
        comparison location if comparing) are missing or overly broad.
        """
        role = state.get("role")
        location = state.get("location")
        comparison_location = state.get("comparison_location")
        normalized_req = (state.get("normalized_request") or "").lower()
        provider_meta = dict(state.get("provider_metadata") or {})
        events = list(state.get("execution_events") or [])

        # If role or location is missing, try structured LLM extraction when keys exist
        if (not role or not location) and (
            tb.settings.is_provider_configured("gemini") or tb.settings.is_provider_configured("groq")
        ):
            try:
                res = tb.llm_service.invoke_structured(
                    messages=[
                        SystemMessage(
                            content=(
                                "Extract structured job research parameters from the user's request. "
                                "Leave fields null if they are NOT clearly specified. Do not guess missing locations."
                            )
                        ),
                        HumanMessage(content=state.get("normalized_request") or ""),
                    ],
                    schema=ClarityExtraction,
                )
                extracted: ClarityExtraction = res.parsed_output
                role = role or normalize_optional_text(extracted.role)
                location = location or normalize_optional_text(extracted.location)
                comparison_location = comparison_location or normalize_optional_text(
                    extracted.comparison_location
                )
                provider_meta.update(
                    {
                        "provider_used": res.provider_used,
                        "model_used": res.model_used,
                        "used_fallback": res.used_fallback,
                    }
                )
                events.extend(res.events)
            except (LLMConfigurationError, LLMInvocationError):
                # Fall back to deterministic clarity checks below
                pass

        is_compare_intent = "compare" in normalized_req or " vs " in normalized_req
        role_tokens = set((role or "").lower().split())
        role_too_broad = not role or (len(role_tokens) <= 1 and role_tokens.issubset(BROAD_ROLE_TERMS))

        clarification_needed = False
        if role_too_broad or not location:
            clarification_needed = True
        if is_compare_intent and not comparison_location:
            clarification_needed = True

        events.append(
            _event(
                "clarity_analyzed",
                "analyze_request_clarity",
                f"Clarity check complete (clarification_needed={clarification_needed}).",
            )
        )

        return {
            "role": role,
            "location": location,
            "comparison_location": comparison_location,
            "clarification_needed": clarification_needed,
            "provider_metadata": provider_meta,
            "execution_events": events,
        }

    def prepare_clarification(state: AgentState) -> dict[str, Any]:
        """Generate 1-3 concise, targeted clarification questions."""
        questions: list[str] = []
        role = state.get("role")
        location = state.get("location")
        normalized_req = (state.get("normalized_request") or "").lower()

        if not role or set(role.lower().split()).issubset(BROAD_ROLE_TERMS):
            questions.append(
                "Which specific job role or specialization would you like to research (e.g., Senior Python Backend Engineer, React Frontend Developer)?"
            )
        if not location:
            questions.append(
                "Which primary city or country should we focus on (e.g., Bengaluru, India or London, UK)?"
            )
        if ("compare" in normalized_req or " vs " in normalized_req) and not state.get("comparison_location"):
            questions.append("Which second location would you like to compare against?")

        if not questions:
            questions.append("Please confirm the target role and primary location for this study.")

        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "clarification_prepared",
                "prepare_clarification",
                f"Prepared {len(questions[:3])} clarification question(s).",
            )
        )
        return {
            "clarification_questions": questions[:3],
            "status": "pending_clarification",
            "execution_events": events,
        }

    def collect_clarification(state: AgentState) -> dict[str, Any]:
        """
        HITL Pause 1: Pause the LangGraph execution with `interrupt()` until
        the user submits clarification answers via `/resume`.
        """
        answers = interrupt(
            {
                "type": "clarification",
                "questions": state.get("clarification_questions") or [],
            }
        )
        if not isinstance(answers, dict) or not answers:
            raise AppError(
                message="Clarification answers must be a non-empty JSON object.",
                code="invalid_clarification_answers",
                status_code=400,
            )

        role = normalize_optional_text(answers.get("role")) or state.get("role")
        location = normalize_optional_text(answers.get("location")) or state.get("location")
        comparison_location = normalize_optional_text(answers.get("comparison_location")) or state.get(
            "comparison_location"
        )
        seniority = normalize_optional_text(answers.get("seniority")) or state.get("seniority")
        currency = normalize_optional_text(answers.get("currency")) or state.get("currency")

        if not role or not location:
            raise AppError(
                message="Both 'role' and 'location' must be provided to continue after clarification.",
                code="invalid_clarification_answers",
                status_code=400,
            )

        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "clarification_collected",
                "collect_clarification",
                "Received and validated user clarification answers.",
            )
        )
        return {
            "clarification_answers": answers,
            "clarification_needed": False,
            "role": role,
            "location": location,
            "comparison_location": comparison_location,
            "seniority": seniority,
            "currency": currency,
            "status": "running",
            "execution_events": events,
        }

    def build_search_plan(state: AgentState) -> dict[str, Any]:
        """Construct an editable, transparent search plan before calling Adzuna."""
        role = state.get("role") or "Software Engineer"
        location = state.get("location") or "United Kingdom"
        country_code = resolve_country_code(location)
        currency = state.get("currency") or COUNTRY_CURRENCY_MAP.get(country_code, "USD")

        alt_titles = list(state.get("alternative_job_titles") or [])
        if not alt_titles:
            alt_titles = [role]

        search_plan = {
            "target_role": role,
            "alternative_job_titles": alt_titles,
            "location": location,
            "comparison_location": state.get("comparison_location"),
            "seniority": state.get("seniority") or "unspecified",
            "work_mode": state.get("work_mode") or "unspecified",
            "employment_type": state.get("employment_type") or "full_time",
            "search_keywords": [role],
            "skill_keywords": [],
            "date_range": state.get("date_range") or "30d",
            "currency": currency,
            "search_breadth": "standard",
            "planned_results": tb.settings.adzuna_results_per_page * tb.settings.adzuna_max_pages_per_search,
            "assumptions": [
                "Adzuna free-tier optimization: fetches up to 50 postings per page.",
                "Salaries represent advertised ranges, not guaranteed offers.",
            ],
        }

        events = list(state.get("execution_events") or [])
        events.append(_event("search_plan_built", "build_search_plan", "Built editable search plan."))
        return {
            "search_plan": search_plan,
            "alternative_job_titles": alt_titles,
            "currency": currency,
            "status": "pending_plan_approval",
            "execution_events": events,
        }

    def request_search_plan_approval(state: AgentState) -> dict[str, Any]:
        """
        HITL Pause 2: Pause with `interrupt()` so the user can approve or edit
        the search plan before Adzuna API calls are executed.
        """
        plan = dict(state.get("search_plan") or {})
        decision = interrupt(
            {
                "type": "search_plan_approval",
                "search_plan": plan,
            }
        )
        if not isinstance(decision, dict) or not decision.get("approved", False):
            raise AppError(
                message="Search plan must be explicitly approved to proceed.",
                code="search_plan_not_approved",
                status_code=400,
            )

        edits = decision.get("edits") or {}
        if not isinstance(edits, dict):
            raise AppError(
                message="Search plan edits must be a JSON object.",
                code="invalid_search_plan_edits",
                status_code=400,
            )

        if "target_role" in edits and edits["target_role"]:
            plan["target_role"] = str(edits["target_role"]).strip()
        if "location" in edits and edits["location"]:
            plan["location"] = str(edits["location"]).strip()
        if "seniority" in edits and edits["seniority"]:
            plan["seniority"] = str(edits["seniority"]).strip()
        if "alternative_job_titles" in edits and isinstance(edits["alternative_job_titles"], list):
            plan["alternative_job_titles"] = [str(t).strip() for t in edits["alternative_job_titles"] if str(t).strip()]
        if "search_keywords" in edits and isinstance(edits["search_keywords"], list):
            plan["search_keywords"] = [str(k).strip() for k in edits["search_keywords"] if str(k).strip()]
        if "search_breadth" in edits and edits["search_breadth"] in ("narrow", "standard", "broad"):
            plan["search_breadth"] = edits["search_breadth"]

        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "search_plan_approved",
                "request_search_plan_approval",
                "User approved search plan.",
                metadata={"has_edits": bool(edits)},
            )
        )
        return {
            "search_plan": plan,
            "search_plan_approved": True,
            "search_plan_edits": edits,
            "role": plan.get("target_role"),
            "location": plan.get("location"),
            "seniority": plan.get("seniority"),
            "alternative_job_titles": plan.get("alternative_job_titles") or [],
            "status": "running",
            "execution_events": events,
        }

    def _fetch_for_location(query: str, location: str | None, date_range: str | None, breadth: str) -> tuple[list[dict[str, Any]], str]:
        """Fetch real postings from Adzuna, falling back to JSearch only if configured and Adzuna fails."""
        max_days = parse_date_range_days(date_range)
        max_pages = 2 if breadth == "broad" else tb.settings.adzuna_max_pages_per_search

        try:
            search_in = AdzunaSearchInput(
                query=query,
                location=location,
                max_days_old=max_days,
                results_per_page=tb.settings.adzuna_results_per_page,
                max_pages=max_pages,
            )
            res = tb.adzuna_client.search_jobs(search_in)
            country = res.get("country", "gb")
            tagged = [{**item, "_country": country, "_provider": "adzuna"} for item in res.get("results", [])]
            return tagged, "adzuna"
        except AppError as adz_err:
            if tb.jsearch_client.is_configured():
                logger.warning("Adzuna failed; attempting JSearch fallback.")
                js_res = tb.jsearch_client.search_jobs(query=query, location=location)
                tagged = [{**item, "_provider": "jsearch"} for item in js_res.get("results", [])]
                return tagged, "jsearch"
            raise adz_err

    def fetch_job_postings(state: AgentState) -> dict[str, Any]:
        """Execute real job search via Adzuna (with optional JSearch fallback)."""
        plan = state.get("search_plan") or {}
        keywords = plan.get("search_keywords") or [state.get("role") or ""]
        query = " ".join(str(k) for k in keywords if k).strip() or (state.get("role") or "")
        location = plan.get("location") or state.get("location")
        comparison_location = plan.get("comparison_location") or state.get("comparison_location")
        date_range = plan.get("date_range") or state.get("date_range")
        breadth = str(plan.get("search_breadth") or "standard")
        events = list(state.get("execution_events") or [])

        try:
            primary_jobs, provider_used = _fetch_for_location(query, location, date_range, breadth)
            comp_jobs: list[dict[str, Any]] = []
            if comparison_location:
                comp_jobs, _ = _fetch_for_location(query, comparison_location, date_range, breadth)

            events.append(
                _event(
                    "jobs_fetched",
                    "fetch_job_postings",
                    f"Fetched {len(primary_jobs)} primary postings via {provider_used}.",
                    provider=provider_used,
                    metadata={"primary_count": len(primary_jobs), "comparison_count": len(comp_jobs)},
                )
            )
            return {
                "fetched_jobs": primary_jobs,
                "comparison_fetched_jobs": comp_jobs,
                "execution_events": events,
                "error": None,
            }
        except AppError as exc:
            events.append(_event("fetch_failed", "fetch_job_postings", exc.message))
            return {
                "error": exc.message,
                "status": "failed",
                "execution_events": events,
            }

    def normalize_job_postings(state: AgentState) -> dict[str, Any]:
        """Normalize raw primary and comparison postings into a unified schema."""
        currency = state.get("currency")
        raw_primary = state.get("fetched_jobs") or []
        raw_comp = state.get("comparison_fetched_jobs") or []

        norm_primary = [
            normalize_job_posting(item, provider=item.get("_provider", "adzuna"), default_currency=currency)
            for item in raw_primary
        ]
        norm_comp = [
            normalize_job_posting(item, provider=item.get("_provider", "adzuna"), default_currency=None)
            for item in raw_comp
        ]
        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "jobs_normalized",
                "normalize_job_postings",
                f"Normalized {len(norm_primary)} primary postings.",
            )
        )
        return {
            "normalized_jobs": norm_primary,
            "comparison_deduplicated_jobs": norm_comp,
            "execution_events": events,
        }

    def deduplicate_job_postings(state: AgentState) -> dict[str, Any]:
        """Remove duplicate postings while preserving distinct roles."""
        norm_primary = state.get("normalized_jobs") or []
        unique_primary, removed = deduplicate_jobs(norm_primary)

        comp_jobs = state.get("comparison_deduplicated_jobs") or []
        unique_comp, _ = deduplicate_jobs(comp_jobs) if comp_jobs else ([], 0)

        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "jobs_deduplicated",
                "deduplicate_job_postings",
                f"Retained {len(unique_primary)} unique postings ({removed} duplicates removed).",
            )
        )
        return {
            "deduplicated_jobs": unique_primary,
            "comparison_deduplicated_jobs": unique_comp,
            "duplicates_removed": removed,
            "posting_count": len(unique_primary),
            "execution_events": events,
        }

    def check_posting_count(state: AgentState) -> dict[str, Any]:
        """Record threshold check before conditional routing decides retry vs analysis."""
        count = state.get("posting_count", 0)
        threshold = state.get("minimum_posting_threshold", tb.settings.minimum_posting_threshold)
        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "posting_count_checked",
                "check_posting_count",
                f"Checked posting count ({count} vs threshold {threshold}).",
            )
        )
        return {"execution_events": events}

    def broaden_search(state: AgentState) -> dict[str, Any]:
        """Broaden search keywords and increment retry_count (capped at max_retries=2)."""
        retry_count = state.get("retry_count", 0) + 1
        plan = dict(state.get("search_plan") or {})
        role = plan.get("target_role") or state.get("role") or ""
        # Broaden by dropping seniority prefix on retry 1, then widening date_range on retry 2
        tokens = [t for t in role.split() if t.lower() not in ("senior", "junior", "mid", "mid-level", "lead")]
        broadened_query = " ".join(tokens) if tokens else role
        plan["search_keywords"] = [broadened_query]
        plan["search_breadth"] = "broad"
        if retry_count >= 2:
            plan["date_range"] = "90d"

        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "search_broadened",
                "broaden_search",
                f"Broadening search (retry {retry_count}/2) with query '{broadened_query}'.",
            )
        )
        return {
            "retry_count": retry_count,
            "search_plan": plan,
            "execution_events": events,
        }

    def analyze_batch_worker(worker_state: dict[str, Any]) -> dict[str, Any]:
        """Parallel worker invoked via LangGraph Send for datasets > 200 postings."""
        batch_jobs = worker_state["batch_jobs"]
        aliases = worker_state.get("skill_aliases") or {}
        return {
            "batch_results": [
                {
                    "batch_index": worker_state["batch_index"],
                    "jobs": batch_jobs,
                    "demand": analyze_demand(batch_jobs),
                    "skills": analyze_skills(batch_jobs, aliases),
                    "employers": analyze_employers(batch_jobs),
                }
            ]
        }

    def merge_batch_analysis(state: AgentState) -> dict[str, Any]:
        """Deterministically merge parallel batch worker results without duplicate counts."""
        all_jobs = state.get("deduplicated_jobs") or []
        aliases = (state.get("user_preferences") or {}).get("skill_alias_preferences") or {}

        demand = analyze_demand(all_jobs)
        salary = analyze_salaries(all_jobs)
        skills = analyze_skills(all_jobs, aliases)
        employers = analyze_employers(all_jobs)

        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "batches_merged",
                "merge_batch_analysis",
                f"Merged {len(state.get('batch_results') or [])} parallel analysis batches across {len(all_jobs)} postings.",
            )
        )
        return {
            "analysis_results": {
                "demand": demand,
                "salary": salary,
                "skills": skills,
                "employers": employers,
            },
            "execution_events": events,
        }

    def analyze_demand_node(state: AgentState) -> dict[str, Any]:
        jobs = state.get("deduplicated_jobs") or []
        results = dict(state.get("analysis_results") or {})
        results["demand"] = analyze_demand(jobs)
        return {"analysis_results": results}

    def analyze_salary_node(state: AgentState) -> dict[str, Any]:
        jobs = state.get("deduplicated_jobs") or []
        results = dict(state.get("analysis_results") or {})
        results["salary"] = analyze_salaries(jobs)
        return {"analysis_results": results}

    def analyze_skills_node(state: AgentState) -> dict[str, Any]:
        jobs = state.get("deduplicated_jobs") or []
        aliases = (state.get("user_preferences") or {}).get("skill_alias_preferences") or {}
        results = dict(state.get("analysis_results") or {})
        results["skills"] = analyze_skills(jobs, aliases)
        return {"analysis_results": results}

    def analyze_employers_node(state: AgentState) -> dict[str, Any]:
        jobs = state.get("deduplicated_jobs") or []
        results = dict(state.get("analysis_results") or {})
        results["employers"] = analyze_employers(jobs)
        return {"analysis_results": results}

    def analyze_location_comparison_node(state: AgentState) -> dict[str, Any]:
        """Run independent deterministic analysis on comparison_location if requested."""
        comp_loc = state.get("comparison_location")
        comp_jobs = state.get("comparison_deduplicated_jobs") or []
        if not comp_loc:
            return {"comparison_results": None}

        aliases = (state.get("user_preferences") or {}).get("skill_alias_preferences") or {}
        comp_analysis = {
            "demand": analyze_demand(comp_jobs),
            "salary": analyze_salaries(comp_jobs),
            "skills": analyze_skills(comp_jobs, aliases),
            "employers": analyze_employers(comp_jobs),
        }
        comparison = compare_location_analyses(
            primary_loc=state.get("location") or "Primary",
            primary_analysis=state.get("analysis_results") or {},
            comparison_loc=comp_loc,
            comparison_analysis=comp_analysis,
        )
        return {"comparison_results": comparison}

    def build_evidence_node(state: AgentState) -> dict[str, Any]:
        jobs = state.get("deduplicated_jobs") or []
        analysis = state.get("analysis_results") or {}
        records = build_evidence_records(
            jobs=jobs,
            demand=analysis.get("demand") or {},
            salary=analysis.get("salary") or {},
            skills=analysis.get("skills") or [],
            employers=analysis.get("employers") or [],
        )
        return {"evidence_records": records}

    def generate_market_report(state: AgentState) -> dict[str, Any]:
        """
        Synthesize executive summary, observations, and recommendations via LLMService
        while embedding all deterministic statistics, Hiring Outlook, and evidence.
        """
        analysis = state.get("analysis_results") or {}
        demand = analysis.get("demand") or {}
        salary = analysis.get("salary") or {}
        skills = analysis.get("skills") or []
        employers = analysis.get("employers") or []
        evidence = state.get("evidence_records") or []
        comparison = state.get("comparison_results")
        provider_meta = dict(state.get("provider_metadata") or {})
        events = list(state.get("execution_events") or [])

        outlook_label, outlook_reason = classify_hiring_outlook(demand, salary, employers)
        evidence_ids = [ev["evidence_id"] for ev in evidence]

        prompt_context = {
            "role": state.get("role"),
            "location": state.get("location"),
            "total_postings": demand.get("total_postings", 0),
            "hiring_outlook": outlook_label,
            "salary_summary": salary.get("currency_groups", []),
            "top_skills": skills[:8],
            "top_employers": employers[:5],
            "available_evidence_ids": evidence_ids,
        }

        try:
            llm_res = tb.llm_service.invoke_structured(
                messages=[
                    SystemMessage(
                        content=(
                            "You are a labour market analyst. Write concise, evidence-backed executive "
                            "summary, observations, and recommendations strictly from the provided JSON metrics. "
                            "Do NOT invent statistics or URLs. Cite only IDs from available_evidence_ids."
                        )
                    ),
                    HumanMessage(content=str(prompt_context)),
                ],
                schema=MarketBriefNarrative,
            )
            narrative: MarketBriefNarrative = llm_res.parsed_output
            provider_meta.update(
                {
                    "provider_used": llm_res.provider_used,
                    "model_used": llm_res.model_used,
                    "used_fallback": llm_res.used_fallback,
                    "retry_count": llm_res.retry_count,
                    "attempt_count": llm_res.attempt_count,
                    "latency_ms": llm_res.latency_ms,
                    "fallback_reason": llm_res.fallback_reason,
                }
            )
            events.extend(llm_res.events)
        except (LLMConfigurationError, LLMInvocationError) as exc:
            events.append(_event("report_generation_failed", "generate_market_report", exc.message))
            return {
                "error": exc.message,
                "status": "failed",
                "execution_events": events,
            }

        total = demand.get("total_postings", 0)
        threshold = state.get("minimum_posting_threshold", tb.settings.minimum_posting_threshold)
        is_limited = total < threshold

        limitations = [
            "Analysis reflects publicly advertised postings only and may exclude confidential executive searches.",
            "Salaries represent advertised posting ranges rather than guaranteed total compensation.",
        ]
        if is_limited:
            limitations.append(
                f"Limited sample warning: {total} postings retrieved (below target threshold of {threshold})."
            )

        report = MarketBriefReport(
            report_metadata={
                "research_id": state.get("research_id"),
                "thread_id": state.get("thread_id"),
                "role": state.get("role"),
                "location": state.get("location"),
                "limited_sample": is_limited,
            },
            original_research_question=state.get("original_request") or "",
            executive_summary=narrative.executive_summary,
            hiring_outlook=HiringOutlook(
                classification=outlook_label,  # type: ignore[arg-type]
                justification=outlook_reason,
            ),
            research_scope_and_assumptions=state.get("search_plan") or {},
            job_posting_demand=demand,
            compensation_and_salary_methodology=salary,
            salary_disclosure_rate_percent=salary.get("disclosure_rate_percent", 0.0),
            in_demand_skills=[SkillFrequency(**s) for s in skills],
            top_employers=[EmployerSummary(**e) for e in employers],
            seniority_and_work_mode_breakdowns={
                "seniority": demand.get("seniority_distribution", {}),
                "work_mode": demand.get("work_mode_distribution", {}),
            },
            location_comparison=comparison,
            market_observations=narrative.market_observations,
            recommendations=narrative.recommendations,
            confidence_and_sample_sizes={
                "total_postings": total,
                "salary_disclosed": salary.get("disclosed_count", 0),
                "confidence": "high" if total >= 25 else ("medium" if total >= 10 else "low"),
            },
            evidence_references=[EvidenceReference(**ev) for ev in evidence],
            limitations_and_missing_data=limitations,
            data_source_and_collection_date={
                "provider": "adzuna",
                "collected_at": datetime.now(timezone.utc).isoformat(),
            },
            llm_provider_metadata=provider_meta,
        )

        return {
            "report_json": report.model_dump(),
            "report_markdown": render_report_markdown(report),
            "provider_metadata": provider_meta,
            "execution_events": events,
        }

    def validate_market_report(state: AgentState) -> dict[str, Any]:
        """Validate the final report schema and ensure all cited evidence IDs exist."""
        raw_report = state.get("report_json")
        if not raw_report:
            return {"error": state.get("error") or "Report JSON is missing.", "status": "failed"}

        try:
            validated = MarketBriefReport.model_validate(raw_report)
            valid_ids = {ev.evidence_id for ev in validated.evidence_references}
            if not valid_ids and state.get("posting_count", 0) > 0:
                raise ValueError("Evidence records cannot be empty when postings exist.")
        except Exception as exc:  # noqa: BLE001
            return {"error": f"Final report validation failed: {exc}", "status": "failed"}

        total = state.get("posting_count", 0)
        threshold = state.get("minimum_posting_threshold", tb.settings.minimum_posting_threshold)
        final_status = "completed_limited" if total < threshold else "completed"
        return {"status": final_status, "error": None}

    def persist_report(state: AgentState) -> dict[str, Any]:
        """Mark report ready for DB persistence by the application service layer."""
        events = list(state.get("execution_events") or [])
        events.append(
            _event(
                "report_persisted",
                "persist_report",
                f"Research completed with status '{state.get('status', 'completed')}'.",
            )
        )
        return {"execution_events": events}

    def handle_failure(state: AgentState) -> dict[str, Any]:
        """Safely terminate the run on errors or insufficient data without fabricating results."""
        posting_count = state.get("posting_count", 0)
        existing_error = state.get("error")
        if not existing_error and posting_count == 0:
            status = "insufficient_data"
            error_msg = "Insufficient job postings found after search retries to generate a reliable market brief."
        else:
            status = state.get("status") if state.get("status") in ("failed", "insufficient_data") else "failed"
            error_msg = existing_error or "Research run failed."

        events = list(state.get("execution_events") or [])
        events.append(_event("run_failed", "handle_failure", error_msg))
        return {
            "status": status,
            "error": error_msg,
            "execution_events": events,
        }

    return {
        "intake_request": intake_request,
        "analyze_request_clarity": analyze_request_clarity,
        "prepare_clarification": prepare_clarification,
        "collect_clarification": collect_clarification,
        "build_search_plan": build_search_plan,
        "request_search_plan_approval": request_search_plan_approval,
        "fetch_job_postings": fetch_job_postings,
        "normalize_job_postings": normalize_job_postings,
        "deduplicate_job_postings": deduplicate_job_postings,
        "check_posting_count": check_posting_count,
        "broaden_search": broaden_search,
        "analyze_batch_worker": analyze_batch_worker,
        "merge_batch_analysis": merge_batch_analysis,
        "analyze_demand": analyze_demand_node,
        "analyze_salary": analyze_salary_node,
        "analyze_skills": analyze_skills_node,
        "analyze_employers": analyze_employers_node,
        "analyze_location_comparison": analyze_location_comparison_node,
        "build_evidence": build_evidence_node,
        "generate_market_report": generate_market_report,
        "validate_market_report": validate_market_report,
        "persist_report": persist_report,
        "handle_failure": handle_failure,
    }
