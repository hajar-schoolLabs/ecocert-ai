"""Agent 5 explainability (spec §9): gap to the limit and score contribution per pollutant."""
from app.agents.agent_5_report import _facts_from_agents, _pollutant_details
from app.agents.output_schemas.agent_5_schema import ReportResult

AGENT_4 = {
    "overall_score": 51.67, "decision": "Rejected", "recommendation": "UNFAVORABLE",
    "score_breakdown": {"pollutants": 26.67, "coherence": 20.0, "permit": 0.0,
                        "additional": 0.0, "inspection": 0.0, "history": 5.0},
    "criteria_results": [
        {"code": "NOx", "unit": "mg/Nm3", "limit": 400.0, "points": 0.0, "max_points": 13.33,
         "is_blocking": True, "declared_value": 450.0, "retained_value": 450.0,
         "compliance_status": "NON_COMPLIANT"},
        {"code": "SO2", "unit": "mg/Nm3", "limit": 400.0, "points": 13.33, "max_points": 13.33,
         "is_blocking": True, "declared_value": 280.0, "retained_value": 280.0,
         "compliance_status": "COMPLIANT"},
        {"code": "HCl", "unit": "mg/Nm3", "limit": 10.0, "points": 0.0, "max_points": 10.0,
         "is_blocking": False, "declared_value": None, "retained_value": None,
         "compliance_status": "UNDETERMINED"},
    ],
}


def test_each_pollutant_gets_its_gap_and_points():
    nox, so2, hcl = _pollutant_details(AGENT_4)
    assert (nox["gap_percent"], nox["points"], nox["max_points"]) == (12.5, 0.0, 13.33)
    assert "12.5% above the limit" in nox["explanation"]
    assert "Blocking criterion" in nox["explanation"]
    assert so2["gap_percent"] == -30.0
    assert "30% below the limit" in so2["explanation"]
    assert "Blocking" not in so2["explanation"]
    assert hcl["gap_percent"] is None and hcl["value"] is None
    assert "no value declared" in hcl["explanation"]


def test_the_report_carries_the_details_and_the_breakdown():
    facts = _facts_from_agents({"documents": []}, AGENT_4)
    report = ReportResult(factory_summary="s", analysis=["a"], conclusion="c", **facts)
    data = report.to_db_format()
    assert [row["code"] for row in data["pollutant_details"]] == ["NOx", "SO2", "HCl"]
    assert data["score_breakdown"]["pollutants"] == 26.67
    assert sum(data["score_breakdown"].values()) == 51.67


def test_an_old_agent_4_output_without_results_gives_an_empty_list():
    assert _pollutant_details({"overall_score": 80, "decision": "Certified"}) == []
