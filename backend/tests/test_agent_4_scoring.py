"""Tests for Agent 4 - Scoring Agent. Pure Python: no database, no LLM."""
import copy

import pytest
from pydantic import ValidationError

from app.agents.agent_4_scoring import run_agent_4

# Agent 1 output for the cement standard (agents_doc.md example)
CRITERIA = {
    "standard_name": "EHS Guidelines Cement and Lime Manufacturing",
    "sector": "cement and lime manufacturing",
    "pollutants": {"NOx": 600.0, "SO2": 400.0, "PM": 100.0},
    "permit_required": True,
    "inspection_required": True,
    "additional_pollutants": {"HCl": 10.0, "HF": None, "TOC": None},
    "additional_requirements": [],
}


def emission(pollutant, value, unit="mg/Nm3"):
    return {"pollutant": pollutant, "value": value, "unit": unit,
            "period": "2024", "source_document": "emission_report", "source_page": 3}


def good_emissions():
    return {"factory_id": 1, "emissions": [
        emission("NOx", 350), emission("SO2", 120), emission("PM", 40), emission("HCl", 5),
    ]}


def good_verification():
    return {
        "documents": [
            {"type": "permit", "status": "valid", "expiry_date": "2027-12-31"},
            {"type": "inspection_report", "status": "compliant"},
        ],
        "inconsistencies": [],
        "documentary_status": "complete",
    }


def score(criteria=None, emissions=None, verification=None, rules=None):
    return run_agent_4(
        criteria if criteria is not None else CRITERIA,
        emissions if emissions is not None else good_emissions(),
        verification if verification is not None else good_verification(),
        rules,
    )


def test_compliant_factory_is_certified_with_full_score():
    result = score()

    assert result.overall_score == 100
    assert result.decision == "Certified"
    assert result.recommendation == "FAVORABLE"
    assert result.compliant == ["NOx", "SO2", "PM", "HCl"]
    assert result.non_compliant == [] and result.needs_review == []
    assert result.blocking_criteria == []


def test_breakdown_uses_default_weights():
    breakdown = score().score_breakdown

    assert breakdown.model_dump() == {
        "pollutants": 40, "coherence": 20, "permit": 15,
        "additional": 10, "inspection": 10, "history": 5,
    }


def test_main_pollutant_over_limit_is_blocking_and_rejected():
    emissions = good_emissions()
    emissions["emissions"][0] = emission("NOx", 650)

    result = score(emissions=emissions)

    assert result.non_compliant == ["NOx"]
    assert result.blocking_criteria == ["NOx"]
    assert result.decision == "Rejected"
    assert result.recommendation == "UNFAVORABLE"
    assert result.score_breakdown.pollutants == pytest.approx(26.67, abs=0.01)


def test_value_equal_to_limit_is_compliant():
    emissions = good_emissions()
    emissions["emissions"][0] = emission("NOx", 600)

    assert "NOx" in score(emissions=emissions).compliant


def test_missing_value_needs_review_and_is_never_zero():
    emissions = good_emissions()
    emissions["emissions"][1] = emission("SO2", None)

    result = score(emissions=emissions)

    assert result.needs_review == ["SO2"]
    so2 = next(r for r in result.criteria_results if r.code == "SO2")
    assert so2.declared_value is None and so2.compliance_status == "UNDETERMINED"
    # 86.67 is above 80, but a value to review means Conditional, not Certified
    assert result.decision == "Conditional"


def test_other_unit_is_not_converted_and_needs_review():
    emissions = good_emissions()
    emissions["emissions"][2] = emission("PM", 0.04, unit="g/m3")

    result = score(emissions=emissions)

    assert "PM" in result.needs_review
    assert "PM" not in result.compliant


def test_unit_spellings_of_mg_nm3_are_accepted():
    emissions = good_emissions()
    emissions["emissions"][2] = emission("PM", 40, unit="mg/Nm³")

    assert "PM" in score(emissions=emissions).compliant


def test_higher_measured_value_is_used_but_declared_is_kept():
    verification = good_verification()
    verification["inconsistencies"] = [{
        "type": "value_mismatch", "pollutant": "NOx",
        "declared": 350, "measured": 620, "severity": "critical",
    }]

    result = score(verification=verification)

    nox = next(r for r in result.criteria_results if r.code == "NOx")
    assert nox.declared_value == 350
    assert nox.sensor_value == 620
    assert nox.retained_value == 620
    assert nox.compliance_status == "NON_COMPLIANT"
    assert result.score_breakdown.coherence == 10
    assert result.decision == "Rejected"


def test_sensor_values_are_reported():
    verification = good_verification()
    verification["sensor_values"] = {"NOx": 300}

    nox = next(r for r in score(verification=verification).criteria_results if r.code == "NOx")
    assert nox.sensor_value == 300
    assert nox.retained_value == 350


def test_coherence_penalties_never_go_below_zero():
    verification = good_verification()
    verification["inconsistencies"] = [
        {"type": "value_mismatch", "pollutant": "SO2", "severity": "critical"},
        {"type": "value_mismatch", "pollutant": "PM", "severity": "critical"},
        {"type": "date_mismatch", "severity": "major"},
    ]

    assert score(verification=verification).score_breakdown.coherence == 0


@pytest.mark.parametrize("status", ["expired", "missing"])
def test_required_permit_not_valid_is_blocking(status):
    verification = good_verification()
    verification["documents"][0]["status"] = status

    result = score(verification=verification)

    assert "permit" in result.blocking_criteria
    assert result.score_breakdown.permit == 0
    assert result.decision == "Rejected"


def test_permit_not_required_and_absent_gets_full_points():
    criteria = copy.deepcopy(CRITERIA)
    criteria["permit_required"] = False
    verification = good_verification()
    verification["documents"] = verification["documents"][1:]

    result = score(criteria=criteria, verification=verification)

    assert result.score_breakdown.permit == 15
    assert result.decision == "Certified"


def test_non_compliant_inspection_lowers_score_without_blocking():
    verification = good_verification()
    verification["documents"][1]["status"] = "non_compliant"

    result = score(verification=verification)

    assert result.overall_score == 90
    assert "inspection" in result.non_compliant
    assert result.blocking_criteria == []
    assert result.decision == "Certified"


def test_missing_required_inspection_needs_review():
    verification = good_verification()
    verification["documents"] = verification["documents"][:1]

    result = score(verification=verification)

    assert "inspection" in result.needs_review
    assert result.decision == "Conditional"


def test_additional_pollutant_over_limit_is_not_blocking():
    emissions = good_emissions()
    emissions["emissions"][3] = emission("HCl", 12)

    result = score(emissions=emissions)

    assert result.non_compliant == ["HCl"]
    assert result.blocking_criteria == []
    assert result.score_breakdown.additional == 0
    assert result.decision == "Certified"


def test_pollutants_without_limit_are_skipped():
    result = score()

    codes = [r.code for r in result.criteria_results]
    assert "HF" not in codes and "TOC" not in codes


def test_no_additional_limit_gives_full_additional_points():
    criteria = copy.deepcopy(CRITERIA)
    criteria["additional_pollutants"] = {"HCl": None, "HF": None, "TOC": None}

    assert score(criteria=criteria).score_breakdown.additional == 10


def test_highest_value_is_kept_when_several_periods_are_declared():
    emissions = good_emissions()
    emissions["emissions"].append(emission("NOx", 610))

    result = score(emissions=emissions)

    assert "NOx" in result.blocking_criteria


def test_low_score_without_blocking_is_rejected():
    verification = good_verification()
    verification["documents"][1]["status"] = "non_compliant"
    verification["inconsistencies"] = [
        {"type": "value_mismatch", "pollutant": "SO2", "severity": "critical"},
        {"type": "value_mismatch", "pollutant": "PM", "severity": "critical"},
    ]
    emissions = good_emissions()
    emissions["emissions"][3] = emission("HCl", 20)

    result = score(emissions=emissions, verification=verification)

    assert result.overall_score == 60
    assert result.decision == "Conditional"

    verification["inconsistencies"].append({"type": "x", "severity": "minor"})
    result = score(emissions=emissions, verification=verification)
    assert result.overall_score == 60  # coherence already at 0

    emissions["emissions"][0] = emission("NOx", None)
    result = score(emissions=emissions, verification=verification)
    assert result.overall_score < 60
    assert result.decision == "Rejected"


def test_custom_scoring_rules_change_thresholds():
    verification = good_verification()
    verification["documents"][1]["status"] = "non_compliant"

    result = score(verification=verification, rules={"certified_min_score": 95})

    assert result.overall_score == 90
    assert result.decision == "Conditional"


def test_weights_must_add_up_to_100():
    with pytest.raises(ValidationError):
        score(rules={"weights": {"pollutants": 50}})


def test_unknown_severity_is_refused():
    verification = good_verification()
    verification["inconsistencies"] = [{"type": "x", "severity": "huge"}]

    with pytest.raises(ValidationError):
        score(verification=verification)


def test_missing_main_pollutant_key_in_criteria_is_refused():
    criteria = copy.deepcopy(CRITERIA)
    del criteria["pollutants"]["PM"]

    with pytest.raises(ValidationError):
        score(criteria=criteria)


def test_same_inputs_give_same_result():
    assert score().model_dump() == score().model_dump()
