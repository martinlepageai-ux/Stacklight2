"""Prooflight — Proof Packet PDF builder (reportlab)."""
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, ListFlowable, ListItem,
)
from xml.sax.saxutils import escape

NAVY = colors.HexColor("#0f172a")
BLUE = colors.HexColor("#2563eb")
VIOLET = colors.HexColor("#7c3aed")
SLATE = colors.HexColor("#475569")
GREY = colors.HexColor("#e2e8f0")

CONF_COLOR = {
    "verified": colors.HexColor("#059669"),
    "claimed": colors.HexColor("#2563eb"),
    "inferred": colors.HexColor("#d97706"),
    "stale": colors.HexColor("#b45309"),
    "missing": colors.HexColor("#64748b"),
    "blocked": colors.HexColor("#e11d48"),
    "not_claimed": colors.HexColor("#94a3b8"),
}


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H1S", parent=ss["Heading1"], textColor=NAVY, fontSize=19, spaceAfter=2))
    ss.add(ParagraphStyle("Sub", parent=ss["Normal"], textColor=SLATE, fontSize=9, spaceAfter=2))
    ss.add(ParagraphStyle("Sect", parent=ss["Heading2"], textColor=BLUE, fontSize=12, spaceBefore=14, spaceAfter=5))
    ss.add(ParagraphStyle("Body", parent=ss["Normal"], fontSize=9, textColor=colors.HexColor("#1e293b"), leading=13))
    ss.add(ParagraphStyle("Mono", parent=ss["Normal"], fontName="Courier", fontSize=7.5, textColor=SLATE, leading=10))
    ss.add(ParagraphStyle("Label", parent=ss["Normal"], fontSize=7.5, textColor=SLATE))
    return ss


def _p(text, ss, style="Body"):
    return Paragraph(escape(str(text if text not in (None, "") else "—")), ss[style])


def _kv(rows, ss):
    data = [[Paragraph(f"<b>{escape(k)}</b>", ss["Label"]), _p(v, ss)] for k, v in rows]
    t = Table(data, colWidths=[1.7 * inch, 4.6 * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, GREY),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _conf_chip(c, ss):
    col = CONF_COLOR.get(c, SLATE)
    return Paragraph(f'<font color="#{col.hexval()[2:]}"><b>{escape(c)}</b></font>', ss["Label"])


def build_proof_packet_pdf(packet: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            title=f"Proof Packet {packet.get('task', {}).get('task_id', '')}")
    ss = _styles()
    s = []
    t = packet.get("task", {})
    auth = packet.get("authorization", {})
    scope = packet.get("scope", {})
    integ = packet.get("integrity", {})
    co = packet.get("closeout") or {}

    # Header
    s.append(Paragraph('PROOFLIGHT &nbsp;·&nbsp; <font color="#7c3aed">PROOF DESK</font>',
                       ParagraphStyle("brand", textColor=BLUE, fontSize=10, leading=12)))
    s.append(Paragraph(f"Proof Packet — {escape(t.get('task_id', ''))}", ss["H1S"]))
    s.append(Paragraph(escape(t.get("title", "")), ss["Sub"]))
    s.append(Paragraph(f"Reconstruct AI-assisted work from instruction to proof packet · generated {escape(packet.get('generated_utc', packet.get('generated_at', '')))}", ss["Sub"]))
    s.append(Paragraph(f"{escape(packet.get('product_id', 'if.blackboard'))} · {escape(packet.get('artifact_kind', 'proof_packet'))} · tenant {escape(packet.get('tenant_id', ''))}", ss["Sub"]))
    s.append(HRFlowable(width="100%", thickness=1, color=GREY, spaceBefore=6, spaceAfter=4))

    # Authorization & scope
    s.append(Paragraph("Authorization &amp; Scope", ss["Sect"]))
    cb_creator = (auth.get("created_by") or {})
    s.append(_kv([
        ("Status", t.get("status")),
        ("Priority", t.get("priority")),
        ("Owner", auth.get("owner")),
        ("Created by", f"{cb_creator.get('name', '—')} ({cb_creator.get('type', '—')})"),
        ("Created at", auth.get("created_at")),
        ("Linked tool", scope.get("linked_tool")),
        ("Linked incident", scope.get("linked_incident")),
        ("Intent", t.get("intent")),
    ], ss))

    # Acceptance criteria
    ac = scope.get("acceptance_criteria", [])
    if ac:
        s.append(Paragraph("Definition of Done", ss["Sect"]))
        s.append(ListFlowable(
            [ListItem(_p(("[x] " if c.get("done") else "[ ] ") + c.get("text", ""), ss)) for c in ac],
            bulletType="bullet", start="square", leftIndent=10))

    # Result / closeout
    s.append(Paragraph("Result &amp; Closeout", ss["Sect"]))
    if co:
        s.append(_kv([
            ("Outcome", co.get("outcome")),
            ("Result", co.get("result")),
            ("Closed at", co.get("closed_at")),
            ("Closed by", (co.get("closed_by") or {}).get("name")),
        ], ss))
        s.append(Spacer(1, 3))
        s.append(Paragraph("SHA-256 result hash", ss["Label"]))
        s.append(Paragraph(escape(co.get("result_hash", "—")), ss["Mono"]))
    else:
        s.append(_p("Not yet closed out.", ss))

    # Evidence + confidence
    s.append(Paragraph("Evidence &amp; Confidence", ss["Sect"]))
    summ = packet.get("confidence_summary", {})
    s.append(_p("Summary: " + ", ".join(f"{k}: {v}" for k, v in summ.items() if v), ss))
    ev = packet.get("evidence", [])
    if ev:
        rows = [[Paragraph("<b>Source</b>", ss["Label"]), Paragraph("<b>Reference</b>", ss["Label"]), Paragraph("<b>Confidence</b>", ss["Label"])]]
        for e in ev:
            rows.append([_p(e.get("source"), ss), _p(e.get("label"), ss), _conf_chip(e.get("confidence"), ss)])
        tbl = Table(rows, colWidths=[1.3 * inch, 3.6 * inch, 1.4 * inch])
        tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, GREY),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8fafc")),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        s.append(tbl)
    else:
        s.append(_p("No evidence items recorded.", ss))

    # Claim boundary
    cb = packet.get("claim_boundary", {})
    s.append(Paragraph("Claim Boundary", ss["Sect"]))
    labels = [("verified", "Verified now"), ("design_partner", "Design-partner only"),
              ("roadmap", "Roadmap"), ("not_claimed", "Not claimed")]
    any_claim = False
    for key, lab in labels:
        items = cb.get(key, [])
        if items:
            any_claim = True
            s.append(Paragraph(f"<b>{lab}</b>", ss["Label"]))
            s.append(ListFlowable([ListItem(_p(x, ss)) for x in items], bulletType="bullet", leftIndent=10))
    if not any_claim:
        s.append(_p("No claim-boundary statements recorded.", ss))

    # Integrity
    s.append(Paragraph("Integrity", ss["Sect"]))
    verdict = "VERIFIED INTACT" if integ.get("intact") else ("BROKEN" if integ.get("chained") else "NO CHAIN")
    s.append(_kv([
        ("Append-only events", integ.get("total")),
        ("Cryptographically chained", integ.get("chained")),
        ("Chain status", verdict),
        ("Chain head", integ.get("head") or "—"),
    ], ss))

    # Proof Packet v1 — contract truth (IF-3857 canonical)
    v1 = packet.get("v1") or {}
    if v1:
        v1_integ = v1.get("integrity", {})
        v1_cb = v1.get("claim_boundary", {})
        v1_summary = v1_cb.get("summary", {})
        v1_red = (v1.get("redaction_manifest") or {}).get("summary", {})
        v1_range = v1.get("event_range", {})
        ver = packet.get("verification", {})
        s.append(Paragraph("Proof Packet v1 — Contract Truth", ss["Sect"]))
        s.append(_kv([
            ("Schema", v1.get("schema_version")),
            ("Packet id", v1.get("packet_id")),
            ("Integrity class", v1_integ.get("integrity_class")),
            ("Contract valid", "YES" if ver.get("ok") else "NO"),
            ("Event range", f"{v1_range.get('first_event_id', '—')} → {v1_range.get('last_event_id', '—')} ({v1_range.get('event_count', 0)})"),
        ], ss))
        s.append(Spacer(1, 3))
        s.append(Paragraph("Claim-boundary summary", ss["Label"]))
        s.append(_p(", ".join(f"{k}: {v}" for k, v in v1_summary.items()), ss))
        s.append(Paragraph("Redaction manifest", ss["Label"]))
        s.append(_p("none: {none}, partial: {partial}, removed: {removed}".format(
            none=v1_red.get("none", 0), partial=v1_red.get("partial", 0), removed=v1_red.get("removed", 0)), ss))
        s.append(Paragraph("packet_sha256", ss["Label"]))
        s.append(Paragraph(escape(v1_integ.get("packet_sha256", "—")), ss["Mono"]))
        s.append(Paragraph("hash_chain_root", ss["Label"]))
        s.append(Paragraph(escape(v1.get("hash_chain_root", "—")), ss["Mono"]))
        nc = v1.get("non_claims", [])
        if nc:
            s.append(Paragraph("Non-claims", ss["Label"]))
            s.append(ListFlowable([ListItem(_p(x, ss)) for x in nc], bulletType="bullet", leftIndent=10))

    # Receipts
    receipts = packet.get("receipts", [])
    if receipts:
        s.append(Paragraph("Receipts", ss["Sect"]))
        for r in receipts:
            s.append(Paragraph(f"<b>{escape(r.get('kind'))}</b> ({escape(r.get('scope'))}) — {escape(r.get('note', ''))}", ss["Label"]))
            s.append(Paragraph(escape(r.get("ref", "")), ss["Mono"]))

    # Access log summary
    access = packet.get("access_log_summary", [])
    s.append(Paragraph("Access Log", ss["Sect"]))
    if access:
        for a in access[:12]:
            s.append(_p(f"{a.get('ts', '')} · {a.get('viewer', '—')} · {a.get('surface', '')}", ss))
    else:
        s.append(_p("No proof-surface access recorded yet.", ss))

    s.append(Spacer(1, 10))
    s.append(HRFlowable(width="100%", thickness=0.5, color=GREY, spaceAfter=4))
    s.append(Paragraph(escape(packet.get("disclaimer", "")), ss["Label"]))

    doc.build(s)
    pdf = buf.getvalue()
    buf.close()
    return pdf
