"""PDF evidence package generation using reportlab."""
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)

NAVY = colors.HexColor("#0f172a")
BLUE = colors.HexColor("#2563eb")
SLATE = colors.HexColor("#475569")
LIGHT = colors.HexColor("#f1f5f9")

TIER_COLOR = {
    "Low": colors.HexColor("#059669"),
    "Medium": colors.HexColor("#d97706"),
    "High": colors.HexColor("#e11d48"),
    "Prohibited": colors.HexColor("#1e293b"),
}


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H1S", parent=ss["Heading1"], textColor=NAVY, fontSize=20, spaceAfter=4))
    ss.add(ParagraphStyle("Sub", parent=ss["Normal"], textColor=SLATE, fontSize=9, spaceAfter=2))
    ss.add(ParagraphStyle("Sect", parent=ss["Heading2"], textColor=BLUE, fontSize=12, spaceBefore=14, spaceAfter=6))
    ss.add(ParagraphStyle("Body", parent=ss["Normal"], fontSize=9, textColor=colors.HexColor("#1e293b"), leading=13))
    ss.add(ParagraphStyle("Label", parent=ss["Normal"], fontSize=7.5, textColor=SLATE))
    return ss


def _kv_table(rows, ss):
    data = [[Paragraph(f"<b>{k}</b>", ss["Label"]), Paragraph(str(v if v not in (None, "") else "—"), ss["Body"])]
            for k, v in rows]
    t = Table(data, colWidths=[1.9 * inch, 4.4 * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def _header(story, ss, title, subtitle):
    story.append(Paragraph("STACKLIGHT", ParagraphStyle("brand", textColor=BLUE, fontSize=10, leading=12)))
    story.append(Paragraph(title, ss["H1S"]))
    story.append(Paragraph(subtitle, ss["Sub"]))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#e2e8f0"), spaceBefore=6, spaceAfter=4))


def tool_evidence_pdf(tool, org, events, incidents, reviews, approval) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            leftMargin=0.8 * inch, rightMargin=0.8 * inch)
    ss = _styles()
    story = []
    ra = tool.get("risk_assessment", {})
    tier = tool.get("risk_tier", "—")

    _header(story, ss, "AI Use Governance Evidence Package",
            f"{org.get('name', '')} · Generated for audit & regulatory review")

    story.append(Spacer(1, 6))
    badge = Table([[Paragraph(f"<b>{tier} Risk</b>", ParagraphStyle('b', textColor=colors.white, fontSize=10, alignment=1))]],
                  colWidths=[1.4 * inch])
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TIER_COLOR.get(tier, SLATE)),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(badge)

    story.append(Paragraph("1. Tool Registration", ss["Sect"]))
    story.append(_kv_table([
        ("Tool Name", tool.get("name")), ("Vendor", tool.get("vendor")),
        ("Use Case", tool.get("use_case_category")),
        ("Description", tool.get("use_case_description")),
        ("Business Unit", tool.get("business_unit")),
        ("User Population", tool.get("user_population")),
        ("Data Inputs", ", ".join(tool.get("data_inputs", []) or [])),
        ("Decision Impact", tool.get("decision_impact")),
        ("Human Oversight", tool.get("human_oversight_level")),
        ("Status", tool.get("status")),
        ("Registered", (tool.get("created_at") or "")[:10]),
    ], ss))

    story.append(Paragraph("2. Automated Risk Assessment", ss["Sect"]))
    dim_rows = [["Dimension", "Score (1-5)", "Rationale"]]
    for d in ra.get("dimensions", []):
        dim_rows.append([d["name"], str(d["score"]), d.get("rationale", "")])
    dt = Table(dim_rows, colWidths=[1.7 * inch, 0.9 * inch, 3.7 * inch])
    dt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
    ]))
    story.append(dt)
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"<b>Overall composite score:</b> {ra.get('overall_score', '—')} / {ra.get('max_score', 25)} "
                           f"&nbsp;&nbsp; <b>Resulting tier:</b> {tier}", ss["Body"]))

    reg = ra.get("regulatory", {})
    story.append(Paragraph("3. Regulatory Mapping", ss["Sect"]))
    sect = reg.get("sectoral", {})
    story.append(_kv_table([
        ("EU AI Act Category", reg.get("eu_ai_act", {}).get("category")),
        ("Annex III Area", reg.get("eu_ai_act", {}).get("annex_area")),
        ("HIPAA Flag", "Yes" if sect.get("hipaa") else "No"),
        ("NYC Local Law 144 Flag", "Yes" if sect.get("ll144") else "No"),
        ("Financial Services / DORA Flag", "Yes" if sect.get("financial_services") else "No"),
    ], ss))
    if reg.get("eu_articles"):
        art_rows = [["EU AI Act High-Risk Requirement", "Documentation Status"]]
        for a in reg["eu_articles"]:
            art_rows.append([a["label"], "Documented" if a["documented"] else "Outstanding"])
        at = Table(art_rows, colWidths=[4.6 * inch, 1.7 * inch])
        at.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(Spacer(1, 6))
        story.append(at)

    story.append(Paragraph("4. Approval Chain & Conditions", ss["Sect"]))
    if approval:
        story.append(_kv_table([
            ("Decision", approval.get("decision")),
            ("Decided By", approval.get("decided_by_name")),
            ("Decided At", (approval.get("decided_at") or "")[:19].replace("T", " ")),
            ("Reviewer Notes", approval.get("notes")),
        ], ss))
        conds = tool.get("conditions", []) or []
        if conds:
            story.append(Spacer(1, 4))
            story.append(Paragraph("<b>Approval conditions imposed:</b>", ss["Body"]))
            for c in conds:
                story.append(Paragraph(f"• {c}", ss["Body"]))
    else:
        story.append(Paragraph("No formal approval record (auto-handled tier or pending).", ss["Body"]))

    story.append(Paragraph("5. Periodic Reviews", ss["Sect"]))
    if reviews:
        for r in reviews:
            status = r.get("status")
            line = f"• {(r.get('due_date') or '')[:10]} — {status}"
            if r.get("completed_at"):
                line += f" (completed {r['completed_at'][:10]} by {r.get('completed_by_name', '')})"
            story.append(Paragraph(line, ss["Body"]))
    else:
        story.append(Paragraph("No periodic reviews scheduled yet.", ss["Body"]))

    story.append(Paragraph("6. Incidents", ss["Sect"]))
    if incidents:
        for i in incidents:
            story.append(Paragraph(f"• [{i.get('severity')}] {i.get('title') or i.get('type')} — {i.get('status')} "
                                   f"({(i.get('created_at') or '')[:10]})", ss["Body"]))
    else:
        story.append(Paragraph("No incidents logged.", ss["Body"]))

    story.append(Paragraph("7. Evidence Chain (Audit Trail)", ss["Sect"]))
    for e in events:
        story.append(Paragraph(f"• {(e.get('created_at') or '')[:19].replace('T', ' ')} — "
                               f"{e.get('description')} ({e.get('actor_name', 'system')})", ss["Body"]))

    story.append(Spacer(1, 16))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e2e8f0")))
    story.append(Paragraph("This document was generated automatically by Stacklight as a structured governance "
                           "evidence record. It reflects the documentation status of the registered AI system and "
                           "does not constitute a legal determination of compliance.", ss["Label"]))

    doc.build(story)
    return buf.getvalue()


def org_summary_pdf(org, tools, stats) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            leftMargin=0.8 * inch, rightMargin=0.8 * inch)
    ss = _styles()
    story = []
    _header(story, ss, "AI Governance Inventory Summary",
            f"{org.get('name', '')} · Organization-wide audit export")

    story.append(Paragraph("Portfolio Overview", ss["Sect"]))
    story.append(_kv_table([
        ("Total registered AI tools", stats.get("total")),
        ("Approved", stats.get("approved")),
        ("Pending review", stats.get("pending")),
        ("Declined", stats.get("declined")),
        ("Due for reassessment", stats.get("review_due")),
        ("High-risk systems (EU AI Act Annex III)", stats.get("high_risk")),
    ], ss))

    story.append(Paragraph("Registered AI Tools", ss["Sect"]))
    rows = [["Tool", "Vendor", "Risk", "Status", "Business Unit"]]
    for t in tools:
        rows.append([t.get("name"), t.get("vendor"), t.get("risk_tier"), t.get("status"), t.get("business_unit") or "—"])
    tbl = Table(rows, colWidths=[1.7 * inch, 1.5 * inch, 0.8 * inch, 1.1 * inch, 1.3 * inch])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 14))
    story.append(Paragraph("Generated by Stacklight — continuous compliance evidence platform.", ss["Label"]))
    doc.build(story)
    return buf.getvalue()
