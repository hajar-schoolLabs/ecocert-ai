"""PDF export of the AI report (admin "Download PDF")."""
from app.models.enums import DecisionStatus, Recommendation
from app.services.report_pdf import build_report_pdf, score_tone

REPORT = {
    "factory_summary": "Atlas Cement, 2024 emissions.", "analysis": ["NOx is above the limit."],
    "compliant_pollutants": ["SO2"], "non_compliant_pollutants": ["NOx"],
    "inconsistencies": ["value_mismatch for NOx"], "permit_status": "valid",
    "inspection_status": "needs_review", "score": 52, "recommendation": "UNFAVORABLE",
    "decision": "Rejected", "conclusion": "Rejected because of NOx.",
    "pollutant_details": [{"code": "NOx", "unit": "mg/Nm3", "value": 450.0, "limit": 400.0,
                           "gap_percent": 12.5, "compliance_status": "NON_COMPLIANT", "points": 0,
                           "max_points": 13.33, "is_blocking": True, "explanation": "NOx above."}],
    "score_breakdown": {"pollutants": 26.67, "coherence": 20, "permit": 15,
                        "additional": 0, "inspection": 0, "history": 5},
}


def build(**extra):
    return build_report_pdf({
        "application_id": 12, "factory": {"name": "Atlas", "sector": "Cement", "country": "Morocco"},
        "standard": "EHS Cement", "version_number": 1,
        "analysis": {"global_score": 51.67, "recommendation": Recommendation.UNFAVORABLE,
                     "attempt_number": 1},
        "report": REPORT, **extra,
    })


def test_the_pdf_is_built():
    pdf = build(decision={"decision": DecisionStatus.REJECTED, "justification": "NOx too high.",
                          "decided_at": None, "valid_until": None})
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 3000


def test_a_report_without_details_or_decision_still_builds():
    pdf = build_report_pdf({"application_id": 1, "factory": {}, "analysis": {},
                            "report": {"conclusion": "Short."}})
    assert pdf.startswith(b"%PDF")


def test_the_score_colors_follow_the_spec_thresholds():
    assert [score_tone(s) for s in (92, 80, 79.9, 60, 59, None)] == [
        "success", "success", "warning", "warning", "danger", "neutral"]


def test_the_route_needs_a_report(client, login, admin):
    assert client.get("/api/admin/applications/999/report.pdf",
                      headers=login(admin.email)).status_code == 404
