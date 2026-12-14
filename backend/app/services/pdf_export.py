"""
ReportLab PDF export service for validated MarketBriefReport documents.

Features:
- Clean cover/header with Research ID and generation date.
- Running header and page-numbered footer on every page.
- Human-readable scope labels (no raw Python dicts/lists or 'unspecified' tokens).
- Clickable external source URLs in the Evidence table.
- Wrapped multi-page tables (`repeatRows=1`, `splitByRow=1`).
- Strict sanitization so secrets and internal thought markers never appear.
"""

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.exceptions import AppError
from app.core.logging import redact_secrets
from app.schemas.report import MarketBriefReport

_INTERNAL_ARTIFACT_RE = re.compile(
    r"(<thought>.*?</thought>|SYSTEM_PROMPT:.*?$)",
    re.IGNORECASE | re.DOTALL | re.MULTILINE,
)


def sanitize_pdf_text(text: object) -> str:
    """Redact API keys, strip internal prompt/thought markers, and escape XML for ReportLab."""
    raw = "" if text is None else str(text)
    cleaned = redact_secrets(raw)
    cleaned = _INTERNAL_ARTIFACT_RE.sub("", cleaned).strip()
    return escape(cleaned)


def _format_human_value(value: Any) -> str:
    """Convert raw scope values (lists, 'unspecified', underscores) into readable prose."""
    if value is None or value == "" or str(value).lower() == "unspecified":
        return "Not specified"
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(items) if items else "None"
    return str(value).replace("_", " ").strip()


def _format_scope_rows(scope: dict[str, Any]) -> list[tuple[str, str]]:
    """Map internal search_plan keys to clean human-readable labels."""
    label_map = [
        ("target_role", "Target Role"),
        ("alternative_job_titles", "Alternative Titles"),
        ("location", "Primary Location"),
        ("comparison_location", "Comparison Location"),
        ("seniority", "Seniority Level"),
        ("work_mode", "Work Mode"),
        ("employment_type", "Employment Type"),
        ("date_range", "Date Range"),
        ("currency", "Salary Currency"),
        ("search_breadth", "Search Breadth"),
    ]
    rows: list[tuple[str, str]] = []
    for key, label in label_map:
        if key in scope and scope[key] is not None:
            rows.append((label, _format_human_value(scope[key])))
    return rows


def export_report_to_pdf(
    report: MarketBriefReport,
    output_path: Path,
    run_status: str = "completed",
) -> Path:
    """
    Render a validated `MarketBriefReport` to a formatted PDF file.

    Raises `AppError` if the run status is not completed/limited or PDF generation fails.
    """
    if run_status not in ("completed", "completed_limited"):
        raise AppError(
            message=f"Cannot export PDF for research run in status '{run_status}'.",
            code="pdf_export_incomplete_report",
            status_code=400,
        )

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        research_id = str(report.report_metadata.get("research_id") or "N/A")
        generated_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        def _draw_page_chrome(canvas: Any, doc_obj: Any) -> None:
            canvas.saveState()
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(colors.HexColor("#64748b"))
            canvas.drawString(1.8 * cm, A4[1] - 1.1 * cm, "Talent Market Scout — Market Intelligence Brief")
            canvas.drawRightString(A4[0] - 1.8 * cm, A4[1] - 1.1 * cm, f"ID: {research_id[:12]}")
            canvas.line(1.8 * cm, A4[1] - 1.25 * cm, A4[0] - 1.8 * cm, A4[1] - 1.25 * cm)

            canvas.line(1.8 * cm, 1.3 * cm, A4[0] - 1.8 * cm, 1.3 * cm)
            canvas.drawString(1.8 * cm, 0.95 * cm, f"Generated {generated_str} · Advertised ranges are not guaranteed offers")
            canvas.drawRightString(A4[0] - 1.8 * cm, 0.95 * cm, f"Page {doc_obj.page}")
            canvas.restoreState()

        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=A4,
            leftMargin=1.8 * cm,
            rightMargin=1.8 * cm,
            topMargin=1.9 * cm,
            bottomMargin=1.8 * cm,
        )
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("CoverH1", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#0f172a"), spaceAfter=4)
        h2 = ParagraphStyle("SectionH2", parent=styles["Heading2"], fontSize=12.5, textColor=colors.HexColor("#1e293b"), spaceBefore=12, spaceAfter=5)
        body = ParagraphStyle("BodyWrap", parent=styles["BodyText"], fontSize=9.5, leading=13.5, textColor=colors.HexColor("#334155"))
        cell_style = ParagraphStyle("TableCell", parent=styles["BodyText"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#1e293b"))
        link_style = ParagraphStyle("LinkCell", parent=cell_style, textColor=colors.HexColor("#4f46e5"))

        story: list[object] = []
        role_title = sanitize_pdf_text(report.report_metadata.get("role") or "Market Research Brief")
        location_str = sanitize_pdf_text(report.report_metadata.get("location") or "Multiple Locations")
        collected_raw = report.data_source_and_collection_date.get("collected_at") or generated_str
        collected_at = sanitize_pdf_text(str(collected_raw)[:10])

        story.append(Paragraph(f"Talent Market Brief: {role_title}", h1))
        story.append(Paragraph(f"<b>Location:</b> {location_str} &nbsp;|&nbsp; <b>Collected:</b> {collected_at} &nbsp;|&nbsp; <b>Research ID:</b> {sanitize_pdf_text(research_id)}", body))
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                f"<b>Hiring Outlook:</b> {sanitize_pdf_text(report.hiring_outlook.classification)} — "
                f"{sanitize_pdf_text(report.hiring_outlook.justification)}",
                body,
            )
        )
        story.append(Spacer(1, 10))

        # Executive Summary
        story.append(Paragraph("Executive Summary", h2))
        story.append(Paragraph(sanitize_pdf_text(report.executive_summary), body))

        # Research Scope (human-readable table)
        scope_rows = _format_scope_rows(report.research_scope_and_assumptions)
        if scope_rows:
            story.append(Paragraph("Research Scope & Parameters", h2))
            table_data = [
                [Paragraph(f"<b>{sanitize_pdf_text(label)}</b>", cell_style), Paragraph(sanitize_pdf_text(val), cell_style)]
                for label, val in scope_rows
            ]
            scope_table = Table(table_data, colWidths=[5.0 * cm, 12.2 * cm], splitByRow=1)
            scope_table.setStyle(
                TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(scope_table)

        # Demand & Salary
        story.append(Paragraph("Demand & Compensation Analysis", h2))
        total_postings = report.job_posting_demand.get("total_postings", 0)
        story.append(
            Paragraph(
                f"<b>Total Postings Analyzed:</b> {sanitize_pdf_text(total_postings)} &nbsp;|&nbsp; "
                f"<b>Salary Disclosure Rate:</b> {sanitize_pdf_text(report.salary_disclosure_rate_percent)}%",
                body,
            )
        )
        methodology = report.compensation_and_salary_methodology.get("methodology", "")
        if methodology:
            story.append(Paragraph(f"<b>Methodology:</b> {sanitize_pdf_text(methodology)}", body))

        groups = report.compensation_and_salary_methodology.get("currency_groups", [])
        if groups:
            salary_rows = [[
                Paragraph("<b>Currency / Period</b>", cell_style),
                Paragraph("<b>N (Clean)</b>", cell_style),
                Paragraph("<b>Outliers</b>", cell_style),
                Paragraph("<b>P25</b>", cell_style),
                Paragraph("<b>Median</b>", cell_style),
                Paragraph("<b>P75</b>", cell_style),
            ]]
            for grp in groups:
                salary_rows.append([
                    Paragraph(sanitize_pdf_text(f"{grp['currency']} ({grp['pay_period']})"), cell_style),
                    Paragraph(sanitize_pdf_text(grp["clean_sample_size"]), cell_style),
                    Paragraph(sanitize_pdf_text(grp["outlier_count"]), cell_style),
                    Paragraph(sanitize_pdf_text(f"{grp['p25']:,.0f}"), cell_style),
                    Paragraph(sanitize_pdf_text(f"{grp['median']:,.0f}"), cell_style),
                    Paragraph(sanitize_pdf_text(f"{grp['p75']:,.0f}"), cell_style),
                ])
            table = Table(
                salary_rows,
                colWidths=[3.8 * cm, 2.2 * cm, 2.0 * cm, 3.0 * cm, 3.2 * cm, 3.0 * cm],
                repeatRows=1,
                splitByRow=1,
            )
            table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(Spacer(1, 6))
            story.append(table)

        # Skills
        if report.in_demand_skills:
            story.append(Paragraph("Top In-Demand Skills", h2))
            skill_rows = [[
                Paragraph("<b>Skill</b>", cell_style),
                Paragraph("<b>Postings</b>", cell_style),
                Paragraph("<b>Share</b>", cell_style),
                Paragraph("<b>Matched Variants</b>", cell_style),
            ]]
            for sk in report.in_demand_skills[:12]:
                skill_rows.append([
                    Paragraph(sanitize_pdf_text(sk.skill), cell_style),
                    Paragraph(sanitize_pdf_text(sk.count), cell_style),
                    Paragraph(sanitize_pdf_text(f"{sk.percentage}%"), cell_style),
                    Paragraph(sanitize_pdf_text(", ".join(sk.matched_variants)), cell_style),
                ])
            sk_table = Table(
                skill_rows,
                colWidths=[4.0 * cm, 2.2 * cm, 2.2 * cm, 8.8 * cm],
                repeatRows=1,
                splitByRow=1,
            )
            sk_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(sk_table)

        # Employers
        if report.top_employers:
            story.append(Paragraph("Top Hiring Employers", h2))
            for emp in report.top_employers[:10]:
                story.append(
                    Paragraph(
                        f"• <b>{sanitize_pdf_text(emp.employer)}</b>: {sanitize_pdf_text(emp.posting_count)} postings",
                        body,
                    )
                )

        # Location Comparison
        if report.location_comparison:
            lc = report.location_comparison
            story.append(Paragraph("Location Comparison", h2))
            comp_vol_text = (
                "Insufficient data"
                if lc.get("comparison_insufficient_data")
                else f"{sanitize_pdf_text(lc.get('comparison_volume'))} postings"
            )
            story.append(
                Paragraph(
                    f"<b>{sanitize_pdf_text(lc.get('primary_location'))}:</b> {sanitize_pdf_text(lc.get('primary_volume'))} postings vs. "
                    f"<b>{sanitize_pdf_text(lc.get('comparison_location'))}:</b> {comp_vol_text}. "
                    f"{sanitize_pdf_text(lc.get('salary_comparison_note'))}",
                    body,
                )
            )

        # Market Observations & Recommendations
        if report.market_observations:
            story.append(Paragraph("Market Observations", h2))
            for obs in report.market_observations:
                story.append(Paragraph(f"• {sanitize_pdf_text(obs)}", body))

        if report.recommendations:
            story.append(Paragraph("Recommendations", h2))
            for rec in report.recommendations:
                story.append(Paragraph(f"• {sanitize_pdf_text(rec)}", body))

        # Limitations
        if report.limitations_and_missing_data:
            story.append(Paragraph("Limitations & Missing Data", h2))
            for lim in report.limitations_and_missing_data:
                story.append(Paragraph(f"• {sanitize_pdf_text(lim)}", body))

        # Evidence with clickable links
        if report.evidence_references:
            story.append(Paragraph("Evidence References", h2))
            ev_rows = [[
                Paragraph("<b>ID</b>", cell_style),
                Paragraph("<b>Title & Employer</b>", cell_style),
                Paragraph("<b>Location</b>", cell_style),
                Paragraph("<b>Source</b>", cell_style),
            ]]
            for ev in report.evidence_references[:10]:
                safe_url = sanitize_pdf_text(ev.source_url or "")
                url_cell = (
                    Paragraph(f'<link href="{safe_url}">Open posting</link>', link_style)
                    if safe_url.startswith("http")
                    else Paragraph("Not available", cell_style)
                )
                ev_rows.append([
                    Paragraph(sanitize_pdf_text(ev.evidence_id), cell_style),
                    Paragraph(sanitize_pdf_text(f"{ev.source_job_title} ({ev.employer})"), cell_style),
                    Paragraph(sanitize_pdf_text(ev.location), cell_style),
                    url_cell,
                ])
            ev_table = Table(
                ev_rows,
                colWidths=[1.8 * cm, 7.5 * cm, 4.2 * cm, 3.7 * cm],
                repeatRows=1,
                splitByRow=1,
            )
            ev_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(ev_table)

        doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)
        return output_path
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AppError(
            message=f"Failed to generate PDF export: {exc}",
            code="pdf_generation_error",
            status_code=500,
        ) from exc
