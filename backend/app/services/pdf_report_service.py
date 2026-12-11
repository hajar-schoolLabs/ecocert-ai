"""Generate professional certification report PDF using ReportLab."""
import json
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models.application import Application
from app.models.analysis import Analysis


PRIMARY_COLOR = colors.HexColor("#2D5A43")
SECONDARY_COLOR = colors.HexColor("#3F7D5C")
DARK_TEXT = colors.HexColor("#222222")
MUTED_TEXT = colors.HexColor("#666666")
BORDER_COLOR = colors.HexColor("#E2E8F0")
BG_LIGHT = colors.HexColor("#F8FAFC")
BG_SUCCESS = colors.HexColor("#EBF5F0")
TEXT_SUCCESS = colors.HexColor("#1E7E4E")
BG_DANGER = colors.HexColor("#FDE8E8")
TEXT_DANGER = colors.HexColor("#B91C1C")
BG_WARNING = colors.HexColor("#FEF3C7")
TEXT_WARNING = colors.HexColor("#B45309")


def _get_badge_colors(recommendation: str):
    rec = (recommendation or "").upper()
    if rec in ("FAVORABLE", "CERTIFIED", "GRANTED"):
        return BG_SUCCESS, TEXT_SUCCESS
    elif rec in ("CONDITIONAL", "CONDITIONALLY_CERTIFIED", "CORRECTIONS_REQUESTED"):
        return BG_WARNING, TEXT_WARNING
    return BG_DANGER, TEXT_DANGER


def generate_certification_report_pdf(
    application: Application,
    analysis: Analysis,
    report_data: dict[str, Any],
) -> bytes:
    """Build a complete, formatted PDF certification report."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=40,
        bottomMargin=40,
    )

    base_styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "DocTitle",
        parent=base_styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=PRIMARY_COLOR,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=11,
        leading=15,
        textColor=MUTED_TEXT,
        spaceAfter=12,
    )
    section_heading = ParagraphStyle(
        "SectionHeading",
        parent=base_styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=PRIMARY_COLOR,
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=DARK_TEXT,
    )
    bullet_style = ParagraphStyle(
        "ReportBullet",
        parent=body_style,
        leftIndent=14,
        firstLineIndent=-10,
        spaceAfter=3,
    )
    meta_label_style = ParagraphStyle(
        "MetaLabel",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=MUTED_TEXT,
    )
    meta_val_style = ParagraphStyle(
        "MetaVal",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=DARK_TEXT,
    )

    story = []

    # 1. Header Banner
    story.append(Paragraph("EcoCert AI — Industrial Certification Platform", title_style))
    story.append(
        Paragraph(
            f"Official Assessment Report · Request #{application.id}",
            subtitle_style,
        )
    )
    story.append(
        HRFlowable(
            width="100%",
            thickness=2,
            color=PRIMARY_COLOR,
            spaceBefore=0,
            spaceAfter=12,
        )
    )

    # 2. Application & Factory Meta Table
    factory_name = application.factory.name if application.factory else "N/A"
    factory_sector = application.factory.sector if application.factory else "N/A"
    factory_country = application.factory.country if application.factory else "N/A"
    standard_name = (
        application.standard_version.standard.name
        if application.standard_version and application.standard_version.standard
        else "N/A"
    )
    version_num = (
        application.standard_version.version_number
        if application.standard_version
        else 1
    )
    eval_date = (
        analysis.finished_at.strftime("%Y-%m-%d %H:%M UTC")
        if analysis.finished_at
        else datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    )

    meta_data = [
        [
            Paragraph("Factory / Facility", meta_label_style),
            Paragraph(f"<b>{escape(str(factory_name))}</b>", meta_val_style),
            Paragraph("Standard / Label", meta_label_style),
            Paragraph(f"<b>{escape(str(standard_name))}</b> (v{escape(str(version_num))})", meta_val_style),
        ],
        [
            Paragraph("Sector & Country", meta_label_style),
            Paragraph(f"{escape(str(factory_sector))} · {escape(str(factory_country))}", meta_val_style),
            Paragraph("Analysis Attempt", meta_label_style),
            Paragraph(f"Attempt #{escape(str(analysis.attempt_number))}", meta_val_style),
        ],
        [
            Paragraph("Submission Date", meta_label_style),
            Paragraph(
                application.submitted_at.strftime("%Y-%m-%d")
                if application.submitted_at
                else "-",
                meta_val_style,
            ),
            Paragraph("Evaluation Date", meta_label_style),
            Paragraph(escape(str(eval_date)), meta_val_style),
        ],
    ]

    meta_table = Table(meta_data, colWidths=[105, 150, 105, 155])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BG_LIGHT),
                ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 12))

    # 3. Overall Scorecard Box
    score_val = (
        f"{float(analysis.global_score):.1f}"
        if analysis.global_score is not None
        else f"{report_data.get('score', '-')}"
    )
    rec_val = report_data.get("recommendation") or (
        analysis.recommendation.value if analysis.recommendation else "PENDING"
    )
    decision_obj = analysis.decision

    score_box_style = ParagraphStyle(
        "ScoreBox",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=28,
        textColor=PRIMARY_COLOR,
        alignment=1,
    )
    badge_bg, badge_text_color = _get_badge_colors(rec_val)
    badge_style = ParagraphStyle(
        "BadgeText",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=badge_text_color,
        alignment=1,
    )

    card_data = [
        [
            Paragraph("OVERALL SCORE", meta_label_style),
            Paragraph("AI RECOMMENDATION", meta_label_style),
            Paragraph("DECISION STATUS", meta_label_style),
        ],
        [
            Paragraph(f"{score_val} <font size=12>/ 100</font>", score_box_style),
            Paragraph(f"{rec_val}", badge_style),
            Paragraph(
                f"<b>{decision_obj.decision.value if decision_obj else 'PENDING REVIEW'}</b>",
                badge_style,
            ),
        ],
    ]
    card_table = Table(card_data, colWidths=[170, 172, 173])
    card_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BG_LIGHT),
                ("BOX", (0, 0), (-1, -1), 1.5, PRIMARY_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(card_table)
    story.append(Spacer(1, 10))

    # 4. Summary & Context
    summary_text = report_data.get("factory_summary") or "No factory summary available."
    story.append(Paragraph("1. Executive Summary", section_heading))
    story.append(Paragraph(escape(str(summary_text)), body_style))
    story.append(Spacer(1, 8))

    # 5. Key Analysis Points
    analysis_points = report_data.get("analysis") or []
    if analysis_points:
        story.append(Paragraph("2. Detailed Findings", section_heading))
        for pt in analysis_points:
            story.append(Paragraph(f"• {escape(str(pt))}", bullet_style))
        story.append(Spacer(1, 8))

    # 6. Environmental Criteria & Compliance Status
    story.append(Paragraph("3. Environmental Compliance Breakdown", section_heading))
    compliant_pollutants = report_data.get("compliant_pollutants") or []
    non_compliant_pollutants = report_data.get("non_compliant_pollutants") or []
    permit_status = (report_data.get("permit_status") or "-").replace("_", " ").title()
    inspection_status = (report_data.get("inspection_status") or "-").replace("_", " ").title()

    comp_str = ", ".join(escape(str(p)) for p in compliant_pollutants) if compliant_pollutants else "None declared / verified"
    non_comp_str = ", ".join(escape(str(p)) for p in non_compliant_pollutants) if non_compliant_pollutants else "None (All compliant)"

    criteria_table_data = [
        [Paragraph("Compliant Pollutants", meta_label_style), Paragraph(comp_str, body_style)],
        [Paragraph("Exceeded Pollutants", meta_label_style), Paragraph(f"<font color='#B91C1C'><b>{non_comp_str}</b></font>", body_style)],
        [Paragraph("Operating Permit Status", meta_label_style), Paragraph(escape(permit_status), body_style)],
        [Paragraph("Inspection Report Status", meta_label_style), Paragraph(escape(inspection_status), body_style)],
    ]
    crit_table = Table(criteria_table_data, colWidths=[160, 355])
    crit_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), BG_LIGHT),
                ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(crit_table)
    story.append(Spacer(1, 8))

    # Explainability: score breakdown and pollutant-by-pollutant table (when present)
    breakdown = report_data.get("score_breakdown") or {}
    if isinstance(breakdown, dict) and breakdown:
        score_parts = [
            ("pollutants", "Pollutants", 40),
            ("coherence", "Declared vs measured", 20),
            ("permit", "Permit", 15),
            ("additional", "Other pollutants", 10),
            ("inspection", "Inspection", 10),
            ("history", "History", 5),
        ]
        bd_rows = [[
            Paragraph("Score Component", meta_label_style),
            Paragraph("Points", meta_label_style),
            Paragraph("Maximum", meta_label_style),
        ]]
        for key, label, max_pts in score_parts:
            if key in breakdown:
                bd_rows.append([
                    Paragraph(label, body_style),
                    Paragraph(f"{float(breakdown[key]):g}", body_style),
                    Paragraph(f"{max_pts}", body_style),
                ])
        if len(bd_rows) > 1:
            bd_table = Table(bd_rows, colWidths=[275, 120, 120])
            bd_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), BG_LIGHT),
                        ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
                        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(bd_table)
            story.append(Spacer(1, 8))

    pollutant_details = report_data.get("pollutant_details") or []
    if pollutant_details:
        p_rows = [[
            Paragraph("Pollutant", meta_label_style),
            Paragraph("Value", meta_label_style),
            Paragraph("Limit", meta_label_style),
            Paragraph("Gap", meta_label_style),
            Paragraph("Points", meta_label_style),
            Paragraph("Explanation", meta_label_style),
        ]]
        for row in pollutant_details:
            unit = row.get("unit") or ""
            val = "-" if row.get("value") is None else f"{float(row['value']):g} {unit}".strip()
            lim = "-" if row.get("limit") is None else f"{float(row['limit']):g} {unit}".strip()
            gap = row.get("gap_percent")
            gap_str = "-" if gap is None else f"{abs(float(gap)):g}% {'above' if float(gap) > 0 else 'below'}"
            pts_str = f"{float(row.get('points') or 0):g} / {float(row.get('max_points') or 0):g}"
            code_lbl = escape(str(row.get("code") or "-"))
            if row.get("is_blocking"):
                code_lbl += " (Blocking)"
            p_rows.append([
                Paragraph(f"<b>{code_lbl}</b>", body_style),
                Paragraph(escape(val), body_style),
                Paragraph(escape(lim), body_style),
                Paragraph(escape(gap_str), body_style),
                Paragraph(escape(pts_str), body_style),
                Paragraph(escape(str(row.get("explanation") or "")), body_style),
            ])
        p_table = Table(p_rows, colWidths=[68, 62, 62, 68, 55, 200])
        p_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), BG_LIGHT),
                    ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(p_table)
        story.append(Spacer(1, 8))

    # 7. Inconsistencies (if any)
    inconsistencies = report_data.get("inconsistencies") or []
    story.append(Paragraph("4. Data Inconsistencies & Verification Alerts", section_heading))
    if inconsistencies:
        for inc in inconsistencies:
            story.append(Paragraph(f"• <font color='#B45309'>{escape(str(inc))}</font>", bullet_style))
    else:
        story.append(Paragraph("No sensor-to-declaration inconsistencies detected.", body_style))
    story.append(Spacer(1, 8))

    # 8. Administrator Decision (if present)
    if decision_obj:
        story.append(Paragraph("5. Official Administrator Decision", section_heading))
        dec_date = decision_obj.decided_at.strftime("%Y-%m-%d") if decision_obj.decided_at else "-"
        valid_until = decision_obj.valid_until.strftime("%Y-%m-%d") if decision_obj.valid_until else "N/A"
        dec_data = [
            [
                Paragraph("Decision Awarded", meta_label_style),
                Paragraph(f"<b>{escape(str(decision_obj.decision.value))}</b>", body_style),
                Paragraph("Decided Date", meta_label_style),
                Paragraph(dec_date, body_style),
            ],
            [
                Paragraph("Valid Until", meta_label_style),
                Paragraph(valid_until, body_style),
                Paragraph("Evaluator", meta_label_style),
                Paragraph("Accredited Certification Administrator", body_style),
            ],
            [
                Paragraph("Official Justification", meta_label_style),
                Paragraph(escape(str(decision_obj.justification or "-")), body_style),
                Paragraph("", meta_label_style),
                Paragraph("", body_style),
            ],
        ]
        dec_table = Table(dec_data, colWidths=[110, 145, 110, 150])
        dec_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), BG_LIGHT),
                    ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                    ("SPAN", (1, 2), (3, 2)),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(dec_table)
        story.append(Spacer(1, 8))

    # 9. Conclusion
    conclusion_text = report_data.get("conclusion") or "No conclusion provided."
    story.append(
        KeepTogether(
            [
                Paragraph(
                    "6. Conclusion" if decision_obj else "5. Conclusion",
                    section_heading,
                ),
                Paragraph(escape(str(conclusion_text)), body_style),
                Spacer(1, 14),
                HRFlowable(
                    width="100%",
                    thickness=0.5,
                    color=BORDER_COLOR,
                    spaceBefore=0,
                    spaceAfter=6,
                ),
                Paragraph(
                    "<i>This document was generated by the EcoCert AI platform. All assessments are confidential and subject to official regulatory audit.</i>",
                    ParagraphStyle(
                        "FooterText",
                        parent=base_styles["Normal"],
                        fontName="Helvetica-Oblique",
                        fontSize=8,
                        textColor=MUTED_TEXT,
                        alignment=1,
                    ),
                ),
            ]
        )
    )

    doc.build(story)
    return buffer.getvalue()
