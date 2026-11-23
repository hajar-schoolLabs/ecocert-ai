"""Tests for Agent 4 - Scoring Agent. Pure Python: no database, no LLM.

Inputs use the real formats: EmissionReport (Agent 2) and Agent3VerificationOutput (Agent 3).
"""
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


def emission(pollutant, value, unit="mg/Nm3", needs_review=False):
    return {"pollutant": pollutant, "value": value, "unit": unit, "period": "2024",
            "aggregation": "annual_mean", "source_document": "emission_report",
            "source_page": 3, "needs_review": needs_review}


def good_emissions():
    return {"status": "OK", "factory_id": 1, "emissions": [
        emission("NOx", 350), emission("SO2", 120), emission("PM", 40), emission("HCl", 5),
    ]}


def coverage(pollutant, mean, complete=True, unit="mg/Nm3"):
    return {"pollutant": pollutant, "mean_value": mean, "unit": unit,
            "coverage_complete": complete}


def inconsistency(pollutant, declared, measured, severity=None, indicative=False):
    return {"type": "value_mismatch", "pollutant": pollutant, "declared": declared,
            "measured": measured, "severity": severity, "is_indicative": indicative}


def good_verification(sensor_coverage=None):
    return {
        "documents": [
            {"type": "permit", "status": "not_expired_on_evaluation_date",
             "expiry_date": "2027-12-31"},
            {"type": "inspection_report", "status": "facts_extracted",
             "conclusion": "No violation found.", "violations": []},
            {"type": "sensors", "status": "data_available",
             "sensor_coverage": sensor_coverage or []},
        ],
        "inconsistencies": [],
        "documentary_status": "documents_checked",
    }


def document(verification, doc_type):
    return next(d for d in verification["documents"] if d["type"] == doc_type)


def score(criteria=None, emissions=None, verification=None, rules=None):
    return run_agent_4(
        criteria if criteria is not None else CRITERIA,
        emissions if emissions is not None else good_emissions(),
        verification if verification is not None else good_verification(),
        rules,
    )


def criterion(result, code):
    return next(r for r in result.criteria_results if r.code == code)


# ─── Score and decision ───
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


def test_same_inputs_give_same_result():
    assert score().model_dump() == score().model_dump()


# ─── Pollutants ───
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
    emissions["emissions"][1] = emission("SO2", None, needs_review=True)

    result = score(emissions=emissions)

    assert result.needs_review == ["SO2"]
    so2 = criterion(result, "SO2")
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


def test_agent_2_review_flag_keeps_the_score_but_blocks_certification():
    emissions = good_emissions()
    emissions["emissions"][0] = emission("NOx", 350, needs_review=True)  # unit assumed by Agent 2

    result = score(emissions=emissions)

    assert "NOx" in result.compliant
    assert "NOx" in result.needs_review
    assert criterion(result, "NOx").needs_review is True
    assert result.overall_score == 100
    assert result.decision == "Conditional"


def test_partial_agent_2_report_needs_review():
    emissions = good_emissions()
    emissions["status"] = "PARTIAL"

    result = score(emissions=emissions)

    assert "emissions" in result.needs_review
    assert result.decision == "Conditional"


def test_highest_value_is_kept_when_several_periods_are_declared():
    emissions = good_emissions()
    emissions["emissions"].append(emission("NOx", 610))

    assert "NOx" in score(emissions=emissions).blocking_criteria


def test_pollutants_without_limit_are_skipped():
    codes = [r.code for r in score().criteria_results]

    assert "HF" not in codes and "TOC" not in codes


def test_additional_pollutant_over_limit_is_not_blocking():
    emissions = good_emissions()
    emissions["emissions"][3] = emission("HCl", 12)

    result = score(emissions=emissions)

    assert result.non_compliant == ["HCl"]
    assert result.blocking_criteria == []
    assert result.score_breakdown.additional == 0
    assert result.decision == "Certified"


def test_no_additional_limit_gives_full_additional_points():
    criteria = copy.deepcopy(CRITERIA)
    criteria["additional_pollutants"] = {"HCl": None, "HF": None, "TOC": None}

    assert score(criteria=criteria).score_breakdown.additional == 10


# ─── Measured values (sensors and Agent 3 inconsistencies) ───
def test_sensor_mean_is_reported_and_lower_value_keeps_declared():
    result = score(verification=good_verification([coverage("NOx", 300)]))

    nox = criterion(result, "NOx")
    assert nox.sensor_value == 300
    assert nox.retained_value == 350
    assert nox.justification == "NOx declared 350 <= 600 mg/Nm3."


def test_higher_sensor_mean_is_used_but_declared_is_kept():
    result = score(verification=good_verification([coverage("NOx", 620)]))

    nox = criterion(result, "NOx")
    assert nox.declared_value == 350
    assert nox.sensor_value == 620
    assert nox.retained_value == 620
    assert nox.compliance_status == "NON_COMPLIANT"
    assert result.decision == "Rejected"


def test_incomplete_sensor_coverage_is_reported_not_compared():
    result = score(verification=good_verification([coverage("NOx", 700, complete=False)]))

    nox = criterion(result, "NOx")
    assert nox.sensor_value == 700
    assert nox.retained_value == 350
    assert nox.compliance_status == "COMPLIANT"
    assert "NOx" in result.needs_review  # indicative value above the limit
    assert result.decision == "Conditional"


def test_sensor_value_in_other_unit_is_ignored():
    result = score(verification=good_verification([coverage("NOx", 900, unit="ppm")]))

    assert criterion(result, "NOx").sensor_value is None
    assert result.decision == "Certified"


def test_higher_measured_value_in_inconsistency_is_used():
    verification = good_verification()
    verification["inconsistencies"] = [inconsistency("NOx", 350, 620, severity="critical")]

    result = score(verification=verification)

    nox = criterion(result, "NOx")
    assert nox.retained_value == 620
    assert nox.compliance_status == "NON_COMPLIANT"
    assert result.score_breakdown.coherence == 10


# ─── Coherence ───
def test_inconsistency_without_severity_needs_review_without_penalty():
    verification = good_verification()
    verification["inconsistencies"] = [inconsistency("SO2", 120, 150)]  # Agent 3: severity null

    result = score(verification=verification)

    assert result.score_breakdown.coherence == 20
    assert "coherence" in result.needs_review
    assert result.decision == "Conditional"


def test_indicative_inconsistency_costs_no_points():
    verification = good_verification()
    verification["inconsistencies"] = [inconsistency("SO2", 120, 150, "major", indicative=True)]

    result = score(verification=verification)

    assert result.score_breakdown.coherence == 20
    assert "coherence" in result.needs_review


def test_unknown_severity_needs_review():
    verification = good_verification()
    verification["inconsistencies"] = [inconsistency("SO2", 120, 150, severity="huge")]

    result = score(verification=verification)

    assert result.score_breakdown.coherence == 20
    assert "coherence" in result.needs_review


def test_coherence_penalties_never_go_below_zero():
    verification = good_verification()
    verification["inconsistencies"] = [
        inconsistency("SO2", 120, 130, "critical"),
        inconsistency("PM", 40, 45, "critical"),
        {"type": "date_mismatch", "severity": "major"},
    ]

    result = score(verification=verification)

    assert result.score_breakdown.coherence == 0
    assert "coherence" not in result.needs_review


# ─── Permit ───
@pytest.mark.parametrize("status", ["expired", "missing"])
def test_required_permit_expired_or_missing_is_blocking(status):
    verification = good_verification()
    document(verification, "permit")["status"] = status

    result = score(verification=verification)

    assert "permit" in result.blocking_criteria
    assert result.score_breakdown.permit == 0
    assert result.decision == "Rejected"


def test_required_permit_absent_from_agent_3_output_is_blocking():
    verification = good_verification()
    verification["documents"] = [d for d in verification["documents"] if d["type"] != "permit"]

    assert "permit" in score(verification=verification).blocking_criteria


def test_permit_to_review_is_not_blocking():
    verification = good_verification()
    document(verification, "permit")["status"] = "needs_review"  # expiry date not found

    result = score(verification=verification)

    assert result.blocking_criteria == []
    assert "permit" in result.needs_review
    assert result.score_breakdown.permit == 0
    assert result.decision == "Conditional"


def test_permit_not_required_and_missing_gets_full_points():
    criteria = copy.deepcopy(CRITERIA)
    criteria["permit_required"] = False
    verification = good_verification()
    document(verification, "permit")["status"] = "missing"

    result = score(criteria=criteria, verification=verification)

    assert result.score_breakdown.permit == 15
    assert result.decision == "Certified"


# ─── Inspection ───
def test_inspection_with_violations_lowers_score_without_blocking():
    verification = good_verification()
    document(verification, "inspection_report")["violations"] = ["CEMS maintenance not documented"]

    result = score(verification=verification)

    assert result.overall_score == 90
    assert "inspection" in result.non_compliant
    assert result.blocking_criteria == []
    assert result.decision == "Certified"


def test_inspection_to_review_needs_review():
    verification = good_verification()
    document(verification, "inspection_report")["status"] = "needs_review"  # no conclusion found

    result = score(verification=verification)

    assert "inspection" in result.needs_review
    assert result.decision == "Conditional"


def test_missing_required_inspection_needs_review():
    verification = good_verification()
    document(verification, "inspection_report")["status"] = "missing"

    result = score(verification=verification)

    assert "inspection" in result.needs_review
    assert result.decision == "Conditional"


def test_documentary_status_needs_review_is_reported():
    verification = good_verification()
    verification["documentary_status"] = "needs_review"

    assert "documents" in score(verification=verification).needs_review


# ─── Thresholds and rules ───
def test_low_score_without_blocking_is_rejected():
    verification = good_verification()
    document(verification, "inspection_report")["violations"] = ["Violation"]
    verification["inconsistencies"] = [
        inconsistency("SO2", 120, 130, "critical"),
        inconsistency("PM", 40, 45, "critical"),
    ]
    emissions = good_emissions()
    emissions["emissions"][3] = emission("HCl", 20)

    result = score(emissions=emissions, verification=verification)
    assert result.overall_score == 60
    assert result.decision == "Conditional"

    emissions["emissions"][0] = emission("NOx", None)
    result = score(emissions=emissions, verification=verification)
    assert result.overall_score < 60
    assert result.decision == "Rejected"


def test_custom_scoring_rules_change_thresholds():
    verification = good_verification()
    document(verification, "inspection_report")["violations"] = ["Violation"]

    result = score(verification=verification, rules={"certified_min_score": 95})

    assert result.overall_score == 90
    assert result.decision == "Conditional"


def test_weights_must_add_up_to_100():
    with pytest.raises(ValidationError):
        score(rules={"weights": {"pollutants": 50}})


# ─── Input validation (schemas of Agents 1, 2 and 3) ───
# def test_missing_main_pollutant_key_in_criteria_is_refused():
#     criteria = copy.deepcopy(CRITERIA)
#     del criteria["pollutants"]["PM"]
#
#     with pytest.raises(ValidationError):
#         score(criteria=criteria)
# The Agent 1 schema now fills a missing main pollutant with None (no limit
# found), so the standard is accepted and that pollutant is not scored.
def test_missing_main_pollutant_key_in_criteria_has_no_limit():
    criteria = copy.deepcopy(CRITERIA)
    del criteria["pollutants"]["PM"]

    result = score(criteria=criteria)

    assert [c.code for c in result.criteria_results if c.code == "PM"] == []


def test_unknown_permit_flag_keeps_the_permit_required():
    criteria = copy.deepcopy(CRITERIA)
    criteria["permit_required"] = None
    verification = good_verification()
    verification["documents"] = [d for d in verification["documents"] if d["type"] != "permit"]

    result = score(criteria=criteria, verification=verification)

    assert "permit" in result.blocking_criteria


def test_agent_3_output_with_unknown_field_is_refused():
    verification = good_verification()
    verification["sensor_values"] = {"NOx": 420}  # not in the Agent 3 schema

    with pytest.raises(ValidationError):
        score(verification=verification)


def test_agent_2_output_with_invalid_status_is_refused():
    emissions = good_emissions()
    emissions["status"] = "DONE"

    with pytest.raises(ValidationError):
        score(emissions=emissions)
