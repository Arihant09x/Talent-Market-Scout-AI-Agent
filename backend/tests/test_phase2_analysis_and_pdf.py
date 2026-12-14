"""Phase 2 tests for Adzuna tool, normalization, deduplication, salary outliers, skills, and PDF export."""

from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import AppError
from app.schemas.report import (
    EmployerSummary,
    EvidenceReference,
    HiringOutlook,
    MarketBriefReport,
    SkillFrequency,
    render_report_markdown,
)
from app.services.analysis import (
    analyze_demand,
    analyze_employers,
    analyze_salaries,
    analyze_skills,
    classify_hiring_outlook,
    compare_location_analyses,
    deduplicate_jobs,
    normalize_job_posting,
)
from app.services.pdf_export import export_report_to_pdf, sanitize_pdf_text
from app.tools.adzuna_client import AdzunaClient, AdzunaPermanentError, AdzunaSearchInput


def test_adzuna_client_handles_401_and_429() -> None:
    """Adzuna client classifies 401 auth errors as permanent and 429 as transient."""
    settings = Settings(_env_file=None, adzuna_app_id="id", adzuna_app_key="secret")

    def handler_401(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    client_401 = AdzunaClient(settings=settings, http_client=httpx.Client(transport=httpx.MockTransport(handler_401)))
    with pytest.raises(AdzunaPermanentError):
        client_401.search_jobs(AdzunaSearchInput(query="Python", location="London"))

    calls = {"n": 0}

    def handler_429_then_ok(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(200, json={"count": 1, "results": [{"id": "1", "title": "Python Dev"}]})

    client_retry = AdzunaClient(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler_429_then_ok)),
    )
    res = client_retry.search_jobs(AdzunaSearchInput(query="Python", location="London"))
    assert calls["n"] == 2
    assert len(res["results"]) == 1


def test_normalization_and_deduplication_preserves_distinct_jobs() -> None:
    """Deduplication removes exact ID/signature duplicates without dropping distinct employers."""
    raw = [
        {"id": "101", "title": "Python Developer", "company": {"display_name": "Acme"}, "location": {"display_name": "Bengaluru"}},
        {"id": "101", "title": "Python Developer", "company": {"display_name": "Acme"}, "location": {"display_name": "Bengaluru"}},
        {"id": "102", "title": "Python Developer", "company": {"display_name": "BetaCorp"}, "location": {"display_name": "Bengaluru"}},
    ]
    norm = [normalize_job_posting(r, provider="adzuna", default_currency="INR") for r in raw]
    unique, removed = deduplicate_jobs(norm)
    assert removed == 1
    assert len(unique) == 2


def test_salary_analysis_currency_separation_and_outlier_flagging() -> None:
    """Salaries never mix currencies and extreme IQR outliers are flagged and excluded from median."""
    jobs = [
        {"salary_min": 1000000, "salary_max": 1200000, "salary_currency": "INR", "salary_period": "annual"},
        {"salary_min": 1100000, "salary_max": 1300000, "salary_currency": "INR", "salary_period": "annual"},
        {"salary_min": 1200000, "salary_max": 1400000, "salary_currency": "INR", "salary_period": "annual"},
        {"salary_min": 1300000, "salary_max": 1500000, "salary_currency": "INR", "salary_period": "annual"},
        {"salary_min": 90000000, "salary_max": 95000000, "salary_currency": "INR", "salary_period": "annual"},  # Extreme outlier
        {"salary_min": 80000, "salary_max": 100000, "salary_currency": "USD", "salary_period": "annual"},
        {"salary_min": None, "salary_max": None, "salary_currency": None, "salary_period": None},
    ]
    sal = analyze_salaries(jobs)
    assert sal["disclosed_count"] == 6
    assert len(sal["currency_groups"]) == 2
    inr = next(g for g in sal["currency_groups"] if g["currency"] == "INR")
    assert inr["outlier_count"] == 1
    assert inr["clean_sample_size"] == 4
    assert inr["median"] == 1250000.0


def test_skill_synonym_mapping_and_location_comparison() -> None:
    """Skill synonyms group Postgres/PostgreSQL and AWS/Amazon Web Services while preserving wording."""
    jobs = [
        {"title": "Backend Dev", "description": "Need Postgres and Amazon Web Services plus JS", "company": "A", "location": "Bengaluru"},
        {"title": "Backend Dev", "description": "Need PostgreSQL and AWS and TypeScript", "company": "B", "location": "Bengaluru"},
    ]
    skills = analyze_skills(jobs)
    by_name = {s["skill"]: s for s in skills}
    assert by_name["PostgreSQL"]["count"] == 2
    assert "Postgres" in by_name["PostgreSQL"]["matched_variants"]
    assert by_name["AWS"]["count"] == 2

    comp = compare_location_analyses(
        "Bengaluru, India",
        {"demand": analyze_demand(jobs), "salary": analyze_salaries(jobs), "skills": skills, "employers": analyze_employers(jobs)},
        "London, UK",
        {"demand": analyze_demand([]), "salary": analyze_salaries([]), "skills": [], "employers": []},
    )
    assert comp["same_currency_comparable"] is False


def test_pdf_export_and_sanitization(tmp_path: Path) -> None:
    """PDF export succeeds for completed reports, sanitizes secrets, and rejects incomplete runs."""
    assert "AIzaSy" not in sanitize_pdf_text("Secret AIzaSyDummyKey123456789012345 <thought>internal</thought>")

    outlook, reason = classify_hiring_outlook({"total_postings": 30}, {"disclosure_rate_percent": 50.0}, [{"posting_count": 3}])
    report = MarketBriefReport(
        report_metadata={"research_id": "123", "role": "Python Engineer"},
        original_research_question="Research Python Engineer in London",
        executive_summary="Strong market demand for Python Engineers in London across 30 postings.",
        hiring_outlook=HiringOutlook(classification=outlook, justification=reason),
        research_scope_and_assumptions={"location": "London"},
        job_posting_demand={"total_postings": 30},
        compensation_and_salary_methodology={"methodology": "Advertised midpoints", "currency_groups": []},
        salary_disclosure_rate_percent=50.0,
        in_demand_skills=[SkillFrequency(skill="Python", count=30, percentage=100.0, matched_variants=["Python"])],
        top_employers=[EmployerSummary(employer="Acme", posting_count=3, titles={"Python Engineer": 3})],
        seniority_and_work_mode_breakdowns={"seniority": {"senior": 10}, "work_mode": {"hybrid": 15}},
        market_observations=["High demand for FastAPI and PostgreSQL."],
        recommendations=["Benchmark compensation against P50-P75 bands."],
        confidence_and_sample_sizes={"total_postings": 30, "confidence": "high"},
        evidence_references=[
            EvidenceReference(
                evidence_id="EV-001",
                finding="Active posting",
                source_job_title="Python Engineer",
                employer="Acme",
                location="London",
                source_url="https://example.com/job/1",
                method="Adzuna",
                sample_size=30,
                confidence_level="high",
                limitations="Public postings only",
            )
        ],
        limitations_and_missing_data=["Advertised ranges only."],
        data_source_and_collection_date={"provider": "adzuna", "collected_at": "2026-12-13"},
        llm_provider_metadata={"provider_used": "gemini"},
    )

    md = render_report_markdown(report)
    assert "Hiring Outlook" in md

    out_pdf = tmp_path / "brief.pdf"
    export_report_to_pdf(report, out_pdf, run_status="completed")
    assert out_pdf.exists() and out_pdf.stat().st_size > 1000

    with pytest.raises(AppError):
        export_report_to_pdf(report, out_pdf, run_status="failed")
