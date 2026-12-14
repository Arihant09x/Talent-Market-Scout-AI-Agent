"""
Deterministic job normalization, deduplication, and market analysis engine.

All numeric statistics (counts, medians, percentiles, outlier detection,
skill frequencies, employer rankings, and evidence records) are computed
deterministically in Python from real job postings—never guessed by an LLM.
"""

from collections import Counter, defaultdict
from datetime import datetime
import math
import re
from typing import Any

from app.tools.adzuna_client import COUNTRY_CURRENCY_MAP

DEFAULT_SKILL_SYNONYMS: dict[str, list[str]] = {
    "Python": ["python"],
    "SQL": ["sql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "Node.js": ["node.js", "nodejs", "node js"],
    "React": ["react.js", "reactjs", "react"],
    "AWS": ["amazon web services", "aws"],
    "JavaScript": ["javascript", "js"],
    "TypeScript": ["typescript", "ts"],
    "FastAPI": ["fastapi"],
    "Django": ["django"],
    "Flask": ["flask"],
    "Docker": ["docker"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Redis": ["redis"],
    "Kafka": ["kafka"],
    "GraphQL": ["graphql"],
    "Git": ["git"],
    "CI/CD": ["ci/cd", "cicd", "github actions", "gitlab ci"],
    "Terraform": ["terraform"],
    "GCP": ["google cloud", "gcp"],
    "Azure": ["azure", "microsoft azure"],
    "Go": ["golang", "go"],
    "Java": ["java"],
    "Microservices": ["microservices", "micro-services"],
    "REST APIs": ["rest api", "restful", "rest apis"],
}


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def _infer_seniority(title: str, description: str) -> str:
    text = f"{title} {description}".lower()
    if any(k in text for k in ("staff", "principal", "distinguished")):
        return "staff+"
    if any(k in text for k in ("lead", "tech lead", "team lead", "head of")):
        return "lead"
    if any(k in text for k in ("senior", "sr.", "sr ")):
        return "senior"
    if any(k in text for k in ("junior", "jr.", "entry", "graduate", "intern")):
        return "junior"
    if any(k in text for k in ("mid-level", "mid level", "intermediate", "ii", "2+ years", "3+ years")):
        return "mid"
    return "unspecified"


def _infer_work_mode(title: str, description: str, location: str) -> str:
    text = f"{title} {description} {location}".lower()
    if "hybrid" in text:
        return "hybrid"
    if "remote" in text or "work from home" in text or "wfh" in text:
        return "remote"
    if "on-site" in text or "onsite" in text or "in-office" in text:
        return "onsite"
    return "unspecified"


def normalize_job_posting(
    raw: dict[str, Any],
    provider: str = "adzuna",
    default_currency: str | None = None,
) -> dict[str, Any]:
    """
    Normalize a raw Adzuna or JSearch posting dict into a unified schema.
    """
    if provider == "jsearch":
        title = _clean_text(raw.get("job_title") or "Untitled Role")
        company = _clean_text(raw.get("employer_name")) or None
        city = _clean_text(raw.get("job_city"))
        country = _clean_text(raw.get("job_country"))
        location = _clean_text(", ".join(p for p in (city, country) if p)) or None
        description = _clean_text(raw.get("job_description")) or None
        salary_min = _to_float(raw.get("job_min_salary"))
        salary_max = _to_float(raw.get("job_max_salary"))
        salary_currency = _clean_text(raw.get("job_salary_currency") or default_currency).upper() or None
        salary_period = _clean_text(raw.get("job_salary_period")).lower() or ("annual" if (salary_min or salary_max) else None)
        employment_type = _clean_text(raw.get("job_employment_type")).lower() or None
        posted_at = _clean_text(raw.get("job_posted_at_datetime_utc")) or None
        source_url = _clean_text(raw.get("job_apply_link")) or None
        external_job_id = _clean_text(raw.get("job_id"))
    else:
        title = _clean_text(raw.get("title") or "Untitled Role")
        company_obj = raw.get("company")
        company = (
            _clean_text(company_obj.get("display_name"))
            if isinstance(company_obj, dict)
            else _clean_text(company_obj)
        ) or None
        loc_obj = raw.get("location")
        location = (
            _clean_text(loc_obj.get("display_name"))
            if isinstance(loc_obj, dict)
            else _clean_text(loc_obj)
        ) or None
        description = _clean_text(raw.get("description")) or None
        salary_min = _to_float(raw.get("salary_min"))
        salary_max = _to_float(raw.get("salary_max"))
        country_code = _clean_text(raw.get("_country") or "").lower()
        inferred_currency = COUNTRY_CURRENCY_MAP.get(country_code) if country_code else None
        salary_currency = (default_currency or inferred_currency or "USD").upper() if (salary_min or salary_max) else None
        salary_period = "annual" if (salary_min or salary_max) else None
        contract_time = _clean_text(raw.get("contract_time"))
        contract_type = _clean_text(raw.get("contract_type"))
        employment_type = _clean_text(f"{contract_time} {contract_type}") or None
        posted_at = _clean_text(raw.get("created")) or None
        source_url = _clean_text(raw.get("redirect_url")) or None
        external_job_id = _clean_text(raw.get("id"))

    return {
        "provider": provider,
        "external_job_id": external_job_id,
        "title": title,
        "company": company,
        "location": location,
        "description": description,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": salary_currency,
        "salary_period": salary_period,
        "employment_type": employment_type,
        "posted_at": posted_at,
        "source_url": source_url,
        "seniority": _infer_seniority(title, description or ""),
        "work_mode": _infer_work_mode(title, description or "", location or ""),
        "raw_data": raw,
    }


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) and num > 0 else None
    except (TypeError, ValueError):
        return None


def deduplicate_jobs(jobs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """
    Deduplicate normalized jobs by:
    1. `(provider, external_job_id)` when `external_job_id` is present.
    2. `(normalized_title, normalized_company, normalized_location)` only when
       both company and location are known, so distinct jobs aren't lost.

    Returns `(deduplicated_jobs, duplicates_removed)`.
    """
    seen_ids: set[tuple[str, str]] = set()
    seen_signatures: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    removed = 0

    for job in jobs:
        provider = _clean_text(job.get("provider")).lower()
        ext_id = _clean_text(job.get("external_job_id"))
        if ext_id:
            id_key = (provider, ext_id)
            if id_key in seen_ids:
                removed += 1
                continue
            seen_ids.add(id_key)

        title = _clean_text(job.get("title")).lower()
        company = _clean_text(job.get("company")).lower()
        location = _clean_text(job.get("location")).lower()
        if company and location:
            sig_key = (title, company, location)
            if sig_key in seen_signatures:
                removed += 1
                continue
            seen_signatures.add(sig_key)

        unique.append(job)

    return unique, removed


def analyze_demand(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute demand counts and distributions across titles, locations, seniority, and work mode."""
    total = len(jobs)
    title_counts = Counter(_clean_text(j.get("title")) or "Unspecified" for j in jobs)
    location_counts = Counter(_clean_text(j.get("location")) or "Unspecified" for j in jobs)
    seniority_counts = Counter(_clean_text(j.get("seniority")) or "unspecified" for j in jobs)
    work_mode_counts = Counter(_clean_text(j.get("work_mode")) or "unspecified" for j in jobs)

    date_buckets: Counter[str] = Counter()
    for j in jobs:
        posted = j.get("posted_at")
        if isinstance(posted, str) and len(posted) >= 10:
            try:
                dt = datetime.fromisoformat(posted.replace("Z", "+00:00"))
                date_buckets[dt.strftime("%Y-%m-%d")] += 1
            except ValueError:
                pass

    return {
        "total_postings": total,
        "title_distribution": dict(title_counts.most_common(15)),
        "location_distribution": dict(location_counts.most_common(15)),
        "seniority_distribution": dict(seniority_counts),
        "work_mode_distribution": dict(work_mode_counts),
        "date_trend": dict(sorted(date_buckets.items())) if len(date_buckets) >= 3 else {},
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Linearly interpolated percentile on a non-empty sorted list."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


def analyze_salaries(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compute salary statistics grouped strictly by `(currency, pay_period)`.

    - Excludes postings without salary data.
    - Never mixes currencies or pay periods.
    - Flags extreme IQR outliers (`< Q1 - 1.5*IQR` or `> Q3 + 1.5*IQR`) and
      excludes them from the primary median/range so extreme values do not distort results.
    """
    total = len(jobs)
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    disclosed_count = 0

    for job in jobs:
        s_min = _to_float(job.get("salary_min"))
        s_max = _to_float(job.get("salary_max"))
        if s_min is None and s_max is None:
            continue
        disclosed_count += 1
        midpoint = (s_min + s_max) / 2.0 if (s_min is not None and s_max is not None) else (s_min or s_max)
        assert midpoint is not None
        currency = (_clean_text(job.get("salary_currency")) or "UNKNOWN").upper()
        period = (_clean_text(job.get("salary_period")) or "annual").lower()
        grouped[(currency, period)].append(midpoint)

    groups_output: list[dict[str, Any]] = []
    for (currency, period), values in sorted(grouped.items()):
        sorted_vals = sorted(values)
        outliers: list[float] = []
        clean_vals = sorted_vals

        if len(sorted_vals) >= 4:
            q1 = _percentile(sorted_vals, 25.0)
            q3 = _percentile(sorted_vals, 75.0)
            iqr = q3 - q1
            if iqr > 0:
                lower = q1 - 1.5 * iqr
                upper = q3 + 1.5 * iqr
                outliers = [v for v in sorted_vals if v < lower or v > upper]
                filtered = [v for v in sorted_vals if lower <= v <= upper]
                if filtered:
                    clean_vals = filtered

        groups_output.append(
            {
                "currency": currency,
                "pay_period": period,
                "sample_size": len(sorted_vals),
                "clean_sample_size": len(clean_vals),
                "outlier_count": len(outliers),
                "outlier_values": [round(o, 2) for o in outliers],
                "min": round(clean_vals[0], 2),
                "p25": round(_percentile(clean_vals, 25.0), 2),
                "median": round(_percentile(clean_vals, 50.0), 2),
                "p75": round(_percentile(clean_vals, 75.0), 2),
                "max": round(clean_vals[-1], 2),
            }
        )

    disclosure_rate = round((disclosed_count / total) * 100.0, 1) if total > 0 else 0.0
    return {
        "total_postings": total,
        "disclosed_count": disclosed_count,
        "disclosure_rate_percent": disclosure_rate,
        "currency_groups": groups_output,
        "methodology": (
            "Salary statistics are computed from advertised posting midpoints grouped strictly by "
            "currency and pay period (no cross-currency mixing). Postings without salary data are "
            "excluded. When sample size >= 4, extreme IQR outliers (< Q1 - 1.5*IQR or > Q3 + 1.5*IQR) "
            "are flagged and excluded from median/percentile calculations. Advertised ranges are not guaranteed offers."
        ),
    }


def analyze_skills(
    jobs: list[dict[str, Any]],
    user_skill_aliases: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Extract in-demand skills from job titles and descriptions using a
    configurable synonym dictionary, preserving original matched wording.
    """
    synonym_map: dict[str, list[str]] = {k: list(v) for k, v in DEFAULT_SKILL_SYNONYMS.items()}
    if user_skill_aliases:
        for alias, canonical in user_skill_aliases.items():
            if isinstance(canonical, str) and isinstance(alias, str):
                synonym_map.setdefault(canonical, []).append(alias.lower())

    total = len(jobs)
    skill_counts: Counter[str] = Counter()
    matched_variants: dict[str, set[str]] = defaultdict(set)

    # Precompile word-boundary patterns for safe matching
    compiled: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
    for canonical, aliases in synonym_map.items():
        compiled[canonical] = [
            (alias, re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", re.IGNORECASE))
            for alias in dict.fromkeys(aliases)
        ]

    for job in jobs:
        text = f"{job.get('title') or ''} {job.get('description') or ''}"
        for canonical, patterns in compiled.items():
            matched_this_job = False
            for alias, pattern in patterns:
                match = pattern.search(text)
                if match:
                    matched_this_job = True
                    matched_variants[canonical].add(match.group(0))
            if matched_this_job:
                skill_counts[canonical] += 1

    results: list[dict[str, Any]] = []
    for skill, count in skill_counts.most_common(20):
        pct = round((count / total) * 100.0, 1) if total > 0 else 0.0
        results.append(
            {
                "skill": skill,
                "count": count,
                "percentage": pct,
                "matched_variants": sorted(matched_variants[skill]),
            }
        )
    return results


def analyze_employers(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank top hiring employers with posting counts and role distributions."""
    employer_jobs: dict[str, list[str]] = defaultdict(list)
    for job in jobs:
        company = _clean_text(job.get("company"))
        if not company or company.lower() in ("unknown", "confidential"):
            continue
        employer_jobs[company].append(_clean_text(job.get("title")) or "Unspecified")

    ranked = sorted(employer_jobs.items(), key=lambda kv: len(kv[1]), reverse=True)[:15]
    return [
        {
            "employer": company,
            "posting_count": len(titles),
            "titles": dict(Counter(titles).most_common(5)),
        }
        for company, titles in ranked
    ]


def classify_hiring_outlook(
    demand: dict[str, Any],
    salary: dict[str, Any],
    employers: list[dict[str, Any]],
) -> tuple[str, str]:
    """
    Deterministically classify the Hiring Outlook as:
    'Favourable', 'Competitive', or 'Hard to fill' with a one-line justification.
    """
    total = int(demand.get("total_postings", 0))
    disclosure = float(salary.get("disclosure_rate_percent", 0.0))
    top_share = (employers[0]["posting_count"] / total) if (employers and total > 0) else 0.0

    if total >= 25 and disclosure >= 40.0 and top_share < 0.35:
        return (
            "Favourable",
            f"Healthy supply signal with {total} active postings across diverse employers and {disclosure}% salary transparency.",
        )
    if total >= 10:
        return (
            "Competitive",
            f"Moderate market activity ({total} postings, {disclosure}% salary disclosure), requiring targeted sourcing and competitive bands.",
        )
    return (
        "Hard to fill",
        f"Limited active posting volume ({total} postings found), indicating scarce public supply or narrow market liquidity.",
    )


def build_evidence_records(
    jobs: list[dict[str, Any]],
    demand: dict[str, Any],
    salary: dict[str, Any],
    skills: list[dict[str, Any]],
    employers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Build traceable EvidenceRecord entries backed by actual source job postings.
    """
    records: list[dict[str, Any]] = []
    sample_size = len(jobs)
    confidence = "high" if sample_size >= 25 else ("medium" if sample_size >= 10 else "low")

    for idx, job in enumerate(jobs[:10], start=1):
        ev_id = f"EV-{idx:03d}"
        sal_str = None
        if job.get("salary_min") or job.get("salary_max"):
            sal_str = f"{job.get('salary_currency') or ''} {job.get('salary_min') or '?'} - {job.get('salary_max') or '?'} ({job.get('salary_period') or 'annual'})"
        records.append(
            {
                "evidence_id": ev_id,
                "finding": f"Active posting for {job.get('title')} at {job.get('company') or 'Undisclosed employer'}",
                "source_job_title": job.get("title") or "Untitled",
                "employer": job.get("company") or "Undisclosed",
                "location": job.get("location") or "Unspecified",
                "source_url": job.get("source_url") or "",
                "supporting_values": {
                    "salary": sal_str,
                    "work_mode": job.get("work_mode"),
                    "seniority": job.get("seniority"),
                },
                "method": f"Direct job posting retrieval ({job.get('provider', 'adzuna')})",
                "sample_size": sample_size,
                "confidence_level": confidence,
                "limitations": "Reflects advertised online postings only.",
            }
        )
    return records


def compare_location_analyses(
    primary_loc: str,
    primary_analysis: dict[str, Any],
    comparison_loc: str,
    comparison_analysis: dict[str, Any],
) -> dict[str, Any]:
    """
    Compare two independent location analyses without mixing currencies.
    """
    p_demand = primary_analysis["demand"]
    c_demand = comparison_analysis["demand"]
    p_salary = primary_analysis["salary"]
    c_salary = comparison_analysis["salary"]

    p_groups = p_salary.get("currency_groups", [])
    c_groups = c_salary.get("currency_groups", [])
    same_currency = (
        bool(p_groups)
        and bool(c_groups)
        and p_groups[0]["currency"] == c_groups[0]["currency"]
        and p_groups[0]["pay_period"] == c_groups[0]["pay_period"]
    )

    comp_volume = c_demand["total_postings"]
    comp_insufficient = comp_volume == 0
    if comp_insufficient:
        salary_note = (
            f"Insufficient data for {comparison_loc} (0 postings retrieved); "
            "location comparison cannot be completed reliably."
        )
    elif same_currency:
        salary_note = f"Both markets report in {p_groups[0]['currency']} ({p_groups[0]['pay_period']})."
    else:
        salary_note = "Currencies or pay periods differ (or salary data is missing); values are shown separately without unverified FX conversion."

    return {
        "primary_location": primary_loc,
        "comparison_location": comparison_loc,
        "primary_volume": p_demand["total_postings"],
        "comparison_volume": comp_volume,
        "comparison_insufficient_data": comp_insufficient,
        "primary_disclosure_rate": p_salary["disclosure_rate_percent"],
        "comparison_disclosure_rate": c_salary["disclosure_rate_percent"],
        "primary_salary_groups": p_groups,
        "comparison_salary_groups": c_groups,
        "same_currency_comparable": same_currency,
        "salary_comparison_note": salary_note,
        "primary_top_skills": [s["skill"] for s in primary_analysis["skills"][:5]],
        "comparison_top_skills": [s["skill"] for s in comparison_analysis["skills"][:5]],
        "primary_top_employers": [e["employer"] for e in primary_analysis["employers"][:5]],
        "comparison_top_employers": [e["employer"] for e in comparison_analysis["employers"][:5]],
        "limitation": "Posting volume alone does not determine hiring ease; compare compensation, skills, and employer concentration together.",
    }
