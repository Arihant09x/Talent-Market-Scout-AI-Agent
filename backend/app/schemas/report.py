"""
Strict Pydantic v2 schemas for the Market Brief Report and Markdown renderer.

Includes all 18 required sections plus the Hiring Outlook classification
(`Favourable`, `Competitive`, or `Hard to fill`) with justification.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field


class EvidenceReference(BaseModel):
    """Source-backed evidence record linked to an actual job posting."""

    evidence_id: str
    finding: str
    source_job_title: str
    employer: str
    location: str
    source_url: str = ""
    supporting_values: dict[str, Any] = Field(default_factory=dict)
    method: str
    sample_size: int
    confidence_level: Literal["high", "medium", "low"]
    limitations: str


class SalaryCurrencyGroup(BaseModel):
    """Salary statistics for a single currency and pay period."""

    currency: str
    pay_period: str
    sample_size: int
    clean_sample_size: int
    outlier_count: int = 0
    outlier_values: list[float] = Field(default_factory=list)
    min: float
    p25: float
    median: float
    p75: float
    max: float


class SkillFrequency(BaseModel):
    """In-demand skill extracted from job descriptions."""

    skill: str
    count: int
    percentage: float
    matched_variants: list[str] = Field(default_factory=list)


class EmployerSummary(BaseModel):
    """Hiring activity summary for a single employer."""

    employer: str
    posting_count: int
    titles: dict[str, int] = Field(default_factory=dict)


class HiringOutlook(BaseModel):
    """Hiring outlook classification with one-line justification."""

    classification: Literal["Favourable", "Competitive", "Hard to fill"]
    justification: str = Field(min_length=5, max_length=400)


class MarketBriefNarrative(BaseModel):
    """LLM-synthesized narrative sections validated strictly before merging."""

    executive_summary: str = Field(min_length=20)
    market_observations: list[str] = Field(min_length=1, max_length=8)
    recommendations: list[str] = Field(min_length=1, max_length=8)
    cited_evidence_ids: list[str] = Field(default_factory=list)


class MarketBriefReport(BaseModel):
    """Complete 18-section + Hiring Outlook validated market brief."""

    report_metadata: dict[str, Any]
    original_research_question: str
    executive_summary: str
    hiring_outlook: HiringOutlook
    research_scope_and_assumptions: dict[str, Any]
    job_posting_demand: dict[str, Any]
    compensation_and_salary_methodology: dict[str, Any]
    salary_disclosure_rate_percent: float
    in_demand_skills: list[SkillFrequency]
    top_employers: list[EmployerSummary]
    seniority_and_work_mode_breakdowns: dict[str, Any]
    location_comparison: dict[str, Any] | None = None
    market_observations: list[str]
    recommendations: list[str]
    confidence_and_sample_sizes: dict[str, Any]
    evidence_references: list[EvidenceReference]
    limitations_and_missing_data: list[str]
    data_source_and_collection_date: dict[str, Any]
    llm_provider_metadata: dict[str, Any]


def render_report_markdown(report: MarketBriefReport) -> str:
    """Render a validated MarketBriefReport into clean, readable Markdown."""
    lines: list[str] = [
        f"# Talent Market Brief: {report.report_metadata.get('role') or 'Target Role'}",
        "",
        f"**Research ID:** `{report.report_metadata.get('research_id')}`  ",
        f"**Generated At:** {report.data_source_and_collection_date.get('collected_at', 'N/A')}  ",
        f"**Hiring Outlook:** **{report.hiring_outlook.classification}** — {report.hiring_outlook.justification}",
        "",
        "## 1. Original Research Question",
        report.original_research_question,
        "",
        "## 2. Executive Summary",
        report.executive_summary,
        "",
        "## 3. Research Scope & Assumptions",
    ]

    for key, val in report.research_scope_and_assumptions.items():
        lines.append(f"- **{key}:** {val}")

    lines.extend(
        [
            "",
            "## 4. Job-Posting Demand",
            f"- **Total Matching Postings:** {report.job_posting_demand.get('total_postings', 0)}",
            "",
            "## 5. Compensation & Salary Methodology",
            f"- **Salary Disclosure Rate:** {report.salary_disclosure_rate_percent}%",
            f"- **Methodology:** {report.compensation_and_salary_methodology.get('methodology', '')}",
        ]
    )

    for grp in report.compensation_and_salary_methodology.get("currency_groups", []):
        lines.append(
            f"- **{grp['currency']} ({grp['pay_period']}, n={grp['clean_sample_size']}, "
            f"outliers_flagged={grp['outlier_count']}):** "
            f"Min {grp['min']:,.0f} | P25 {grp['p25']:,.0f} | Median {grp['median']:,.0f} | "
            f"P75 {grp['p75']:,.0f} | Max {grp['max']:,.0f}"
        )

    lines.extend(["", "## 6. In-Demand Skills"])
    if report.in_demand_skills:
        for skill in report.in_demand_skills[:12]:
            variants = ", ".join(skill.matched_variants)
            lines.append(f"- **{skill.skill}**: {skill.count} postings ({skill.percentage}%) [matched: {variants}]")
    else:
        lines.append("- No standardized skills matched in available descriptions.")

    lines.extend(["", "## 7. Top Employers"])
    if report.top_employers:
        for emp in report.top_employers[:10]:
            lines.append(f"- **{emp.employer}**: {emp.posting_count} postings")
    else:
        lines.append("- Employer names were not disclosed in the retrieved postings.")

    lines.extend(["", "## 8. Seniority & Work-Mode Breakdowns"])
    lines.append(f"- **Seniority:** {report.seniority_and_work_mode_breakdowns.get('seniority', {})}")
    lines.append(f"- **Work Mode:** {report.seniority_and_work_mode_breakdowns.get('work_mode', {})}")

    if report.location_comparison:
        lc = report.location_comparison
        lines.extend(
            [
                "",
                "## 9. Location Comparison",
                f"- **{lc.get('primary_location')} Volume:** {lc.get('primary_volume')}",
                f"- **{lc.get('comparison_location')} Volume:** {lc.get('comparison_volume')}",
                f"- **Salary Comparison Note:** {lc.get('salary_comparison_note')}",
            ]
        )

    lines.extend(["", "## 10. Market Observations"])
    for obs in report.market_observations:
        lines.append(f"- {obs}")

    lines.extend(["", "## 11. Recommendations"])
    for rec in report.recommendations:
        lines.append(f"- {rec}")

    lines.extend(["", "## 12. Limitations & Missing Data"])
    for lim in report.limitations_and_missing_data:
        lines.append(f"- {lim}")

    lines.extend(["", "## 13. Evidence References"])
    for ev in report.evidence_references:
        url_part = f" ([source]({ev.source_url}))" if ev.source_url else ""
        lines.append(
            f"- **{ev.evidence_id}** [{ev.confidence_level}]: {ev.source_job_title} at {ev.employer} ({ev.location}){url_part}"
        )

    lines.extend(
        [
            "",
            "## 14. Data Source & LLM Provider Metadata",
            f"- **Data Source:** {report.data_source_and_collection_date}",
            f"- **LLM Provider:** {report.llm_provider_metadata}",
        ]
    )
    return "\n".join(lines)
