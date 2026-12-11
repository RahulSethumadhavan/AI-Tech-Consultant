"""DOCX and PDF proposal document exporters for ScopeVersion snapshots."""

import io
from typing import Any, Optional
from xml.sax.saxutils import escape

from docx import Document as DocxDocument
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.scope import Project, ScopeVersion


def _safe_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _format_num(value: Any) -> str:
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return "0.00"


def export_scope_to_docx(
    scope_version: ScopeVersion,
    project: Optional[Project] = None,
) -> bytes:
    """Render a ScopeVersion snapshot and proposal markdown into a downloadable DOCX binary."""
    doc = DocxDocument()
    snapshot: dict[str, Any] = dict(scope_version.snapshot_json or {})

    project_name = project.name if project else snapshot.get("project_name", "Consulting Project")
    client_name = (
        project.client_name if project and project.client_name else snapshot.get("client_name", "Client")
    )

    title_para = doc.add_heading(f"{project_name} — Scope Proposal", level=0)
    if title_para.runs:
        title_para.runs[0].font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    meta_para = doc.add_paragraph()
    meta_run = meta_para.add_run(
        f"Client: {client_name}  |  Version: {scope_version.label} (v{scope_version.version_number})  |  "
        f"Status: {'Locked Baseline' if scope_version.is_locked else 'Draft'}"
    )
    meta_run.font.size = Pt(10)
    meta_run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    notice = doc.add_paragraph()
    notice_run = notice.add_run(
        "AI-Assisted Scope & Effort Proposal — All requirements, feasibility notes, and PERT estimates require human consultant review before client sign-off."
    )
    notice_run.italic = True
    notice_run.font.size = Pt(9.5)

    summary = _safe_str(snapshot.get("meeting_summary"))
    if summary:
        doc.add_heading("Executive Summary", level=1)
        doc.add_paragraph(summary)

    requirements: list[dict[str, Any]] = list(snapshot.get("requirements") or [])
    if requirements:
        doc.add_heading("Requirements & Knowledge Brain Feasibility", level=1)
        table = doc.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        headers = ["Code", "Title", "Certainty", "Priority", "Feasibility"]
        for idx, text in enumerate(headers):
            cell = table.rows[0].cells[idx]
            cell.text = text
            if cell.paragraphs and cell.paragraphs[0].runs:
                cell.paragraphs[0].runs[0].bold = True

        for req in requirements:
            row_cells = table.add_row().cells
            row_cells[0].text = _safe_str(req.get("code"))
            row_cells[1].text = _safe_str(req.get("title"))
            row_cells[2].text = _safe_str(req.get("category"))
            row_cells[3].text = _safe_str(req.get("priority"))
            row_cells[4].text = _safe_str(req.get("feasibility_status"))

    for heading, key in (
        ("Open Questions (Missing Info)", "open_questions"),
        ("Dependencies", "dependencies"),
        ("Constraints", "constraints"),
        ("Risks", "risks"),
        ("Acceptance Criteria", "acceptance_criteria"),
    ):
        items = list(snapshot.get(key) or [])
        if items:
            doc.add_heading(heading, level=2)
            for item in items:
                doc.add_paragraph(str(item), style="List Bullet")

    timeline = _safe_str(snapshot.get("timeline"))
    if timeline:
        doc.add_heading("Proposed Timeline", level=1)
        doc.add_paragraph(timeline)

    estimate: dict[str, Any] = dict(snapshot.get("estimate") or {})
    if estimate:
        doc.add_heading("3-Point PERT Effort Estimate (AI-Assisted)", level=1)
        doc.add_paragraph(
            f"Optimistic: {_format_num(estimate.get('optimistic_hours'))} hrs  |  "
            f"Most Likely: {_format_num(estimate.get('likely_hours'))} hrs  |  "
            f"Pessimistic: {_format_num(estimate.get('pessimistic_hours'))} hrs  |  "
            f"PERT Expected: {_format_num(estimate.get('expected_hours'))} hrs"
        )
        if estimate.get("total_cost_estimate") is not None:
            doc.add_paragraph(
                f"Estimated Cost ({_safe_str(estimate.get('currency'), 'USD')}): "
                f"{_format_num(estimate.get('total_cost_estimate'))}"
            )

        breakdown = list(estimate.get("breakdown") or [])
        if breakdown:
            est_table = doc.add_table(rows=1, cols=5)
            est_table.style = "Table Grid"
            for idx, text in enumerate(["Workstream", "Optimistic", "Likely", "Pessimistic", "Expected"]):
                est_table.rows[0].cells[idx].text = text
            for item in breakdown:
                row_cells = est_table.add_row().cells
                row_cells[0].text = _safe_str(item.get("workstream"))
                row_cells[1].text = _format_num(item.get("optimistic_hours"))
                row_cells[2].text = _format_num(item.get("likely_hours"))
                row_cells[3].text = _format_num(item.get("pessimistic_hours"))
                row_cells[4].text = _format_num(item.get("expected_hours"))

    changes: list[dict[str, Any]] = list(snapshot.get("changes") or [])
    if changes:
        doc.add_heading("Scope Changes vs Previous Baseline", level=1)
        for ch in changes:
            doc.add_paragraph(
                f"[{_safe_str(ch.get('change_type')).upper()}] {_safe_str(ch.get('entity_ref'))}: {_safe_str(ch.get('summary'))}",
                style="List Bullet",
            )

    if scope_version.proposal_markdown:
        doc.add_heading("Full Proposal Narrative", level=1)
        for block in scope_version.proposal_markdown.splitlines():
            line = block.strip()
            if not line:
                continue
            if line.startswith("### "):
                doc.add_heading(line[4:], level=3)
            elif line.startswith("## "):
                doc.add_heading(line[3:], level=2)
            elif line.startswith("# "):
                doc.add_heading(line[2:], level=1)
            elif line.startswith("- ") or line.startswith("* "):
                doc.add_paragraph(line[2:], style="List Bullet")
            else:
                doc.add_paragraph(line)

    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_scope_to_pdf(
    scope_version: ScopeVersion,
    project: Optional[Project] = None,
) -> bytes:
    """Render a ScopeVersion snapshot and proposal markdown into a downloadable PDF binary."""
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ScopeTitle",
        parent=styles["Title"],
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    h1_style = ParagraphStyle(
        "ScopeH1",
        parent=styles["Heading1"],
        fontSize=13,
        textColor=colors.HexColor("#1D4ED8"),
        spaceBefore=12,
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "ScopeH2",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=8,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "ScopeBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#0F172A"),
    )
    muted_style = ParagraphStyle(
        "ScopeMuted",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#64748B"),
    )

    snapshot: dict[str, Any] = dict(scope_version.snapshot_json or {})
    project_name = project.name if project else snapshot.get("project_name", "Consulting Project")
    client_name = (
        project.client_name if project and project.client_name else snapshot.get("client_name", "Client")
    )

    story: list[Any] = [
        Paragraph(escape(f"{project_name} — Scope Proposal"), title_style),
        Paragraph(
            escape(
                f"Client: {client_name} | Version: {scope_version.label} (v{scope_version.version_number}) | "
                f"Status: {'Locked Baseline' if scope_version.is_locked else 'Draft'}"
            ),
            muted_style,
        ),
        Spacer(1, 6),
        Paragraph(
            escape(
                "AI-Assisted Scope & Effort Proposal — Requires Human Consultant Review before client commitment."
            ),
            muted_style,
        ),
        Spacer(1, 10),
    ]

    summary = _safe_str(snapshot.get("meeting_summary"))
    if summary:
        story.append(Paragraph("Executive Summary", h1_style))
        story.append(Paragraph(escape(summary), body_style))

    requirements: list[dict[str, Any]] = list(snapshot.get("requirements") or [])
    if requirements:
        story.append(Paragraph("Requirements & Feasibility Matrix", h1_style))
        table_data = [["Code", "Title", "Certainty", "Priority", "Feasibility"]]
        for req in requirements:
            table_data.append(
                [
                    Paragraph(escape(_safe_str(req.get("code"))), body_style),
                    Paragraph(escape(_safe_str(req.get("title"))), body_style),
                    Paragraph(escape(_safe_str(req.get("category"))), body_style),
                    Paragraph(escape(_safe_str(req.get("priority"))), body_style),
                    Paragraph(escape(_safe_str(req.get("feasibility_status"))), body_style),
                ]
            )
        req_table = Table(
            table_data,
            colWidths=[0.8 * inch, 2.3 * inch, 1.3 * inch, 0.7 * inch, 1.7 * inch],
            repeatRows=1,
        )
        req_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF6FF")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(req_table)

    for heading, key in (
        ("Open Questions (Missing Info)", "open_questions"),
        ("Dependencies", "dependencies"),
        ("Constraints", "constraints"),
        ("Risks", "risks"),
        ("Acceptance Criteria", "acceptance_criteria"),
    ):
        items = list(snapshot.get(key) or [])
        if items:
            story.append(Paragraph(escape(heading), h2_style))
            for item in items:
                story.append(Paragraph(escape(f"• {item}"), body_style))

    estimate: dict[str, Any] = dict(snapshot.get("estimate") or {})
    if estimate:
        story.append(Paragraph("3-Point PERT Effort Estimate (AI-Assisted)", h1_style))
        story.append(
            Paragraph(
                escape(
                    f"Optimistic: {_format_num(estimate.get('optimistic_hours'))} hrs | "
                    f"Likely: {_format_num(estimate.get('likely_hours'))} hrs | "
                    f"Pessimistic: {_format_num(estimate.get('pessimistic_hours'))} hrs | "
                    f"PERT Expected: {_format_num(estimate.get('expected_hours'))} hrs"
                ),
                body_style,
            )
        )
        breakdown = list(estimate.get("breakdown") or [])
        if breakdown:
            est_rows = [["Workstream", "Optimistic", "Likely", "Pessimistic", "Expected"]]
            for item in breakdown:
                est_rows.append(
                    [
                        Paragraph(escape(_safe_str(item.get("workstream"))), body_style),
                        _format_num(item.get("optimistic_hours")),
                        _format_num(item.get("likely_hours")),
                        _format_num(item.get("pessimistic_hours")),
                        _format_num(item.get("expected_hours")),
                    ]
                )
            est_table = Table(
                est_rows,
                colWidths=[2.8 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch],
                repeatRows=1,
            )
            est_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                    ]
                )
            )
            story.append(Spacer(1, 6))
            story.append(est_table)

    changes: list[dict[str, Any]] = list(snapshot.get("changes") or [])
    if changes:
        story.append(Paragraph("Scope Changes vs Previous Baseline", h1_style))
        for ch in changes:
            story.append(
                Paragraph(
                    escape(
                        f"[{_safe_str(ch.get('change_type')).upper()}] "
                        f"{_safe_str(ch.get('entity_ref'))}: {_safe_str(ch.get('summary'))}"
                    ),
                    body_style,
                )
            )

    if scope_version.proposal_markdown:
        story.append(Paragraph("Proposal Narrative", h1_style))
        for raw_line in scope_version.proposal_markdown.splitlines():
            line = raw_line.strip()
            if not line:
                story.append(Spacer(1, 4))
            elif line.startswith("### ") or line.startswith("## ") or line.startswith("# "):
                heading_text = line.lstrip("#").strip()
                story.append(Paragraph(escape(heading_text), h2_style))
            else:
                story.append(Paragraph(escape(line), body_style))

    pdf.build(story)
    return buf.getvalue()
