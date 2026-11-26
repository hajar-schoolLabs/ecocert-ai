"""PDF export of the AI report of an analysis (admin "Download PDF" button).

Built with reportlab only (already in requirements.txt). The PDF holds what the
admin page shows: score, score breakdown, the explanation of each pollutant
(spec §9), the analysis, the inconsistencies, the conclusion and the decision.
"""
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

LOGO = Path(__file__).resolve().parent.parent / "assets" / "ecocert-icon-light.png"

# The palette of the web app (frontend/static/css/app.css)
FOREST = colors.HexColor("#162a1c")
GREEN = colors.HexColor("#234736")
GREEN_SOFT = colors.HexColor("#789e8a")
CREAM = colors.HexColor("#f6f1e7")
CREAM_DARK = colors.HexColor("#e6dcc8")
GOLD = colors.HexColor("#997857")
BROWN = colors.HexColor("#5e4330")
TONES = {
    "success": (colors.HexColor("#2f7a52"), colors.HexColor("#dbede2"), colors.HexColor("#1f5138")),
    "warning": (colors.HexColor("#d08a2e"), colors.HexColor("#fbe8cf"), colors.HexColor("#7a3a0a")),
    "danger": (colors.HexColor("#b4472f"), colors.HexColor("#f7ddd5"), colors.HexColor("#7a2a1b")),
    "neutral": (colors.HexColor("#bba284"), colors.HexColor("#ebe3d4"), colors.HexColor("#4a3121")),
}
COMPLIANCE_TONE = {"COMPLIANT": "success", "NON_COMPLIANT": "danger", "UNDETERMINED": "warning"}
PERMIT = {"valid": ("success", "Valid"), "expired": ("danger", "Expired"),
          "missing": ("danger", "Missing"), "needs_review": ("warning", "To review")}
INSPECTION = {"compliant": ("success", "Compliant"), "non_compliant": ("danger", "Non-compliant"),
              "needs_review": ("warning", "To review")}
DECISIONS = {"GRANTED": "Certified", "CONDITIONAL": "Certified with conditions",
             "REJECTED": "Rejected", "CORRECTIONS_REQUESTED": "Corrections requested"}
SCORE_PARTS = [("pollutants", "Pollutants", 40), ("coherence", "Declared vs measured", 20),
               ("permit", "Permit", 15), ("additional", "Other pollutants", 10),
               ("inspection", "Inspection", 10), ("history", "History", 5)]

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=FOREST)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10.5, textColor=BROWN)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=11.5, leading=15,
                    textColor=GREEN, spaceBefore=10, spaceAfter=6)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.5, leading=11)
CELL_BOLD = ParagraphStyle("cellb", parent=CELL, fontName="Helvetica-Bold")


def score_tone(score) -> str:
    if score is None:
        return "neutral"
    return "success" if score >= 80 else "warning" if score >= 60 else "danger"


def _plain(value):
    """Enum members (Recommendation.FAVORABLE) are written as their value."""
    return getattr(value, "value", value)


def _number(value) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return "-"


def _text(value) -> str:
    return escape(str(_plain(value))) if value is not None else "-"


def _score_ring(score) -> Drawing:
    size = 34 * mm
    tone, soft, dark = TONES[score_tone(score)]
    drawing = Drawing(size, size)
    cx = cy = size / 2
    radius = size / 2 - 1
    drawing.add(Circle(cx, cy, radius, fillColor=soft, strokeColor=None))
    if score:
        extent = 360 * max(0, min(100, score)) / 100
        drawing.add(Wedge(cx, cy, radius, 90 - extent, 90, fillColor=tone, strokeColor=None))
    drawing.add(Circle(cx, cy, radius - 3.2 * mm, fillColor=colors.white, strokeColor=None))
    value = "-" if score is None else f"{score:.1f}".rstrip("0").rstrip(".")
    drawing.add(String(cx, cy - 1 * mm, value, fontName="Helvetica-Bold", fontSize=22,
                       fillColor=dark, textAnchor="middle"))
    drawing.add(String(cx, cy - 6.5 * mm, "out of 100", fontName="Helvetica", fontSize=7,
                       fillColor=BROWN, textAnchor="middle"))
    return drawing


def _bar(ratio: float, tone: str, width: float, height: float = 2.6 * mm) -> Drawing:
    ratio = max(0.0, min(1.0, ratio))
    fill, soft, _ = TONES[tone]
    drawing = Drawing(width, height)
    drawing.add(Rect(0, 0, width, height, rx=height / 2, ry=height / 2, fillColor=TONES["neutral"][1],
                     strokeColor=None))
    if ratio > 0:
        drawing.add(Rect(0, 0, max(height, width * ratio), height, rx=height / 2, ry=height / 2,
                         fillColor=fill, strokeColor=None))
    return drawing


def _chip(text: str, tone: str) -> Table:
    _, soft, dark = TONES[tone]
    chip = Table([[Paragraph(f'<font color="{dark.hexval()}"><b>{escape(text)}</b></font>', CELL)]])
    chip.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), soft),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return chip


def _fact_boxes(report: dict) -> Table:
    def box(label, tone, value):
        _, soft, dark = TONES[tone]
        return Paragraph(
            f'<font size="7" color="{dark.hexval()}">{escape(label.upper())}</font><br/>'
            f'<font size="10.5" color="{dark.hexval()}"><b>{escape(value)}</b></font>', CELL), soft

    compliant = report.get("compliant_pollutants") or []
    non_compliant = report.get("non_compliant_pollutants") or []
    cells = [
        box("Compliant", "success" if compliant else "neutral", ", ".join(compliant) or "None"),
        box("Non-compliant", "danger" if non_compliant else "neutral", ", ".join(non_compliant) or "None"),
        box("Permit", *PERMIT.get(report.get("permit_status"), ("neutral", report.get("permit_status") or "-"))),
        box("Inspection", *INSPECTION.get(report.get("inspection_status"),
                                          ("neutral", report.get("inspection_status") or "-"))),
    ]
    gap = 3 * mm
    width = (CONTENT_W - 3 * gap) / 4
    table = Table([[c[0] for c in cells]], colWidths=[width] * 4)
    style = [("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("ROUNDEDCORNERS", [8, 8, 8, 8])]
    for index, (_, soft) in enumerate(cells):
        style.append(("BACKGROUND", (index, 0), (index, 0), soft))
    table.setStyle(TableStyle(style))
    return table


def _breakdown(breakdown: dict) -> Table:
    rows = []
    bar_width = CONTENT_W - 70 * mm
    for key, label, maximum in SCORE_PARTS:
        if key not in breakdown:
            continue
        points = float(breakdown[key])
        ratio = points / maximum if maximum else 0
        tone = "success" if ratio >= 0.8 else "warning" if ratio >= 0.4 else "danger"
        rows.append([Paragraph(label, CELL), _bar(ratio, tone, bar_width),
                     Paragraph(f"<b>{points:g}</b> / {maximum}", CELL)])
    table = Table(rows, colWidths=[42 * mm, bar_width + 4 * mm, 24 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                               ("TOPPADDING", (0, 0), (-1, -1), 3),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return table


def _pollutant_table(details: list[dict]) -> Table:
    header = [Paragraph(f"<b>{h}</b>", SMALL) for h in
              ("Pollutant", "Value", "Limit", "Gap", "Points", "Explanation")]
    rows = [header]
    style = [
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, CREAM_DARK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for index, row in enumerate(details, start=1):
        unit = row.get("unit") or ""
        tone = COMPLIANCE_TONE.get(row.get("compliance_status"), "warning")
        gap = row.get("gap_percent")
        if gap is None:
            gap_chip = _chip("No value", "warning")
        else:
            gap_chip = _chip(f"{abs(gap):g}% {'above' if gap > 0 else 'below'}", "danger" if gap > 0 else "success")
        max_points = float(row.get("max_points") or 0)
        points = float(row.get("points") or 0)
        ratio = points / max_points if max_points else 0
        name = f"<b>{_text(row.get('code'))}</b>"
        if row.get("is_blocking"):
            name += f'<br/><font size="6.5" color="{TONES["danger"][2].hexval()}">BLOCKING</font>'
        rows.append([
            Paragraph(name, CELL),
            Paragraph(f"{_number(row.get('value'))} {escape(unit)}" if row.get("value") is not None else "-", CELL),
            Paragraph(f"{_number(row.get('limit'))} {escape(unit)}" if row.get("limit") is not None else "-", CELL),
            gap_chip,
            [_bar(ratio, "success" if ratio >= 0.999 else "warning" if ratio > 0 else "danger", 18 * mm, 2 * mm),
             Paragraph(f"{points:g} / {max_points:g}", SMALL)],
            Paragraph(_text(row.get("explanation")), SMALL),
        ])
        style += [("LINEBEFORE", (0, index), (0, index), 3, TONES[tone][0]),
                  ("LINEBELOW", (0, index), (-1, index), 0.4, CREAM_DARK)]
    table = Table(rows, colWidths=[19 * mm, 21 * mm, 21 * mm, 29 * mm, 24 * mm, CONTENT_W - 114 * mm],
                  repeatRows=1)
    table.setStyle(TableStyle(style))
    return table


def _callout(html: str, accent=GREEN, background=CREAM) -> Table:
    table = Table([[Paragraph(html, BODY)]], colWidths=[CONTENT_W])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), background),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, accent),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return table


def build_report_pdf(data: dict) -> bytes:
    """data: factory, standard, version_number, application_id, analysis (dict), report, decision."""
    report = data.get("report") or {}
    analysis = data.get("analysis") or {}
    scoring = data.get("scoring") or {}
    score = analysis.get("global_score")
    score = float(score) if score is not None else report.get("score")
    tone = score_tone(score)
    details = report.get("pollutant_details") or scoring.get("pollutant_details") or []
    breakdown = report.get("score_breakdown") or scoring.get("score_breakdown") or {}
    factory = data.get("factory") or {}
    generated = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")

    def decorate(canvas, doc):
        canvas.saveState()
        # Header band
        canvas.setFillColor(FOREST)
        canvas.rect(0, PAGE_H - 24 * mm, PAGE_W, 24 * mm, stroke=0, fill=1)
        canvas.setFillColor(GOLD)
        canvas.rect(0, PAGE_H - 24.8 * mm, PAGE_W, 0.8 * mm, stroke=0, fill=1)
        if LOGO.is_file():
            canvas.drawImage(str(LOGO), MARGIN, PAGE_H - 19 * mm, 13 * mm, 13 * mm, mask="auto")
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 15)
        canvas.drawString(MARGIN + 16 * mm, PAGE_H - 12 * mm, "EcoCert AI")
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor("#d9cfbb"))
        canvas.drawString(MARGIN + 16 * mm, PAGE_H - 16.5 * mm, "Environmental certification report")
        canvas.setFont("Helvetica", 8.5)
        canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 12 * mm, f"Request #{data.get('application_id')}")
        canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 16.5 * mm,
                               f"Analysis attempt {analysis.get('attempt_number', '-')}")
        # Footer
        canvas.setStrokeColor(CREAM_DARK)
        canvas.line(MARGIN, 13 * mm, PAGE_W - MARGIN, 13 * mm)
        canvas.setFillColor(BROWN)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(MARGIN, 9 * mm,
                          f"Generated on {generated}. The AI recommends; the decision belongs to the administrator.")
        canvas.drawRightString(PAGE_W - MARGIN, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=32 * mm, bottomMargin=20 * mm,
                            title=f"EcoCert AI report - request {data.get('application_id')}",
                            author="EcoCert AI")
    story = []

    # Hero: score ring + factory + recommendation
    recommendation = _plain(analysis.get("recommendation") or report.get("recommendation")) or "-"
    hero_text = [
        Paragraph(f'<font size="7.5" color="{GOLD.hexval()}"><b>AI REPORT · AGENT 5</b></font>', BODY),
        Paragraph(f'<font size="16"><b>{_text(factory.get("name"))}</b></font>',
                  ParagraphStyle("t", parent=BODY, leading=21, spaceBefore=2)),
        Paragraph(f'{_text(factory.get("sector"))} · {_text(factory.get("country"))}', SMALL),
        Spacer(1, 3 * mm),
        Paragraph(f'Standard: <b>{_text(data.get("standard"))}</b> (version {_text(data.get("version_number"))})', BODY),
        Spacer(1, 3 * mm),
        Table([[_chip(f"Recommendation: {recommendation}", tone),
                _chip(f"Proposed: {report.get('decision') or '-'}", tone)]],
              style=TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]),
              hAlign="LEFT"),
    ]
    hero = Table([[_score_ring(score), hero_text]], colWidths=[40 * mm, CONTENT_W - 40 * mm])
    hero.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROUNDEDCORNERS", [10, 10, 10, 10]),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story += [hero, Spacer(1, 5 * mm)]

    if report.get("factory_summary"):
        story += [Paragraph(_text(report["factory_summary"]), BODY), Spacer(1, 4 * mm)]
    story += [_fact_boxes(report)]

    if breakdown:
        story += [Paragraph("Score breakdown", H2), _breakdown(breakdown)]
    if details:
        story += [Paragraph("Why this score: pollutant by pollutant", H2), _pollutant_table(details)]

    points = report.get("analysis") or []
    if points:
        story.append(Paragraph("Analysis", H2))
        story += [Paragraph(f"•&nbsp;&nbsp;{_text(p)}", ParagraphStyle("li", parent=BODY, leftIndent=8,
                                                                         spaceAfter=2)) for p in points]
    inconsistencies = report.get("inconsistencies") or []
    if inconsistencies:
        warn = TONES["warning"]
        story.append(KeepTogether([
            Paragraph("Inconsistencies", H2),
            _callout("<br/>".join(f"•&nbsp;&nbsp;{_text(i)}" for i in inconsistencies),
                     accent=warn[0], background=warn[1])]))

    if report.get("conclusion"):
        story += [Spacer(1, 3 * mm),
                  KeepTogether([Paragraph("Conclusion", H2), _callout(_text(report["conclusion"]))])]

    decision = data.get("decision")
    if decision:
        code = str(_plain(decision.get("decision")))
        label = DECISIONS.get(code, code)
        validity = f" · valid until {decision['valid_until']}" if decision.get("valid_until") else ""
        decided = decision.get("decided_at")
        decided = decided.strftime("%d %b %Y") if hasattr(decided, "strftime") else _text(decided)
        story.append(KeepTogether([
            Paragraph("Decision of the administrator", H2),
            _callout(f"<b>{escape(label)}</b>{escape(validity)}<br/>{_text(decision.get('justification'))}"
                     f'<br/><font size="7.5" color="{BROWN.hexval()}">Decided on {decided}</font>',
                     accent=TONES[{"GRANTED": "success", "CONDITIONAL": "warning"}.get(code, "danger")][0]),
        ]))
    else:
        story += [Spacer(1, 3 * mm),
                  Paragraph("No decision has been recorded yet: this report is a recommendation only.", SMALL)]

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()
