"""
Agent 4 - Scoring Agent
Compares the declared emissions (Agent 2) with the limits of the standard (Agent 1),
using the document checks (Agent 3), and returns a score from 0 to 100 and a decision.

Deterministic Python only: no LLM, no database. The same inputs always give the same result.
Agent 2 values are never changed: a higher measured value is used for the comparison,
but the declared value is kept as declared.
"""
from typing import Dict, List, Optional, Tuple

from app.agents.output_schemas.agent_1_schema import StandardCriteria
from app.agents.output_schemas.agent_4_schema import (
    ADDITIONAL_POLLUTANTS,
    MAIN_POLLUTANTS,
    CriterionScore,
    EmissionsInput,
    ScoreBreakdown,
    ScoringResult,
    ScoringRules,
    VerificationInput,
)

LIMIT_UNIT = "mg/Nm3"
OPERATOR = "<="

RECOMMENDATION_BY_DECISION = {
    "Certified": "FAVORABLE",
    "Conditional": "CONDITIONAL",
    "Rejected": "UNFAVORABLE",
}


def _same_unit(unit: Optional[str]) -> bool:
    """mg/Nm3 written in any common way. No conversion: other units do not match."""
    if not unit:
        return False
    return unit.strip().lower().replace("³", "3").replace(" ", "") == "mg/nm3"


def _declared_value(code: str, emissions: EmissionsInput) -> Tuple[Optional[float], bool]:
    """Highest declared value for a pollutant, and whether its unit can be compared.

    Several values (several periods) are possible: the highest one is kept.
    """
    values = [e for e in emissions.emissions if e.pollutant == code and e.value is not None]
    if not values:
        return None, True
    if any(not _same_unit(e.unit) for e in values):
        return None, False
    return max(e.value for e in values), True


def _measured_value(code: str, verification: VerificationInput) -> Optional[float]:
    """Highest value measured by sensors or reported in an Agent 3 inconsistency."""
    measured = [verification.sensor_values.get(code)]
    measured += [i.measured for i in verification.inconsistencies if i.pollutant == code]
    measured = [value for value in measured if value is not None]
    return max(measured) if measured else None


def _score_pollutants(
    codes: Tuple[str, ...],
    limits: Dict[str, Optional[float]],
    weight: float,
    blocking: bool,
    emissions: EmissionsInput,
    verification: VerificationInput,
) -> Tuple[float, List[CriterionScore]]:
    """Share the weight between the pollutants that have a limit."""
    applicable = [code for code in codes if limits.get(code) is not None]
    if not applicable:
        return weight, []

    share = weight / len(applicable)
    total = 0.0  # exact sum: rounding each share first would give 39.99 instead of 40
    results = []
    for code in applicable:
        limit = float(limits[code])
        declared, unit_ok = _declared_value(code, emissions)
        measured = _measured_value(code, verification)

        if not unit_ok:
            status, points, retained = "UNDETERMINED", 0.0, None
            justification = f"{code}: unit is not {LIMIT_UNIT}, values are not converted. Needs review."
        elif declared is None:
            status, points, retained = "UNDETERMINED", 0.0, None
            justification = f"{code}: no declared value. Needs review."
        else:
            retained = max(declared, measured) if measured is not None else declared
            source = "measured" if retained != declared else "declared"
            if retained <= limit:
                status, points = "COMPLIANT", share
                justification = f"{code} {source} {retained:g} {OPERATOR} {limit:g} {LIMIT_UNIT}."
            else:
                status, points = "NON_COMPLIANT", 0.0
                justification = f"{code} {source} {retained:g} > {limit:g} {LIMIT_UNIT}."

        total += points
        results.append(
            CriterionScore(
                code=code,
                limit=limit,
                unit=LIMIT_UNIT,
                declared_value=declared,
                sensor_value=measured,
                retained_value=retained,
                compliance_status=status,
                points=round(points, 2),
                max_points=round(share, 2),
                is_blocking=blocking,
                justification=justification,
            )
        )
    return total, results


def _find_document(verification: VerificationInput, doc_type: str):
    return next((d for d in verification.documents if d.type == doc_type), None)


def run_agent_4(
    criteria: dict,
    emissions: dict,
    verification: dict,
    scoring_rules: Optional[dict] = None,
) -> ScoringResult:
    """
    Execute Agent 4.

    Args:
        criteria: StandardVersion.extracted_criteria (Agent 1 output)
        emissions: Agent 2 output
        verification: Agent 3 output
        scoring_rules: StandardVersion.scoring_rules, or None for the default rules

    Returns:
        ScoringResult: score, breakdown, compliant / non-compliant lists and decision

    Raises:
        pydantic.ValidationError: if an input does not follow its schema
    """
    standard = StandardCriteria(**criteria)
    declared = EmissionsInput(**emissions)
    checks = VerificationInput(**verification)
    rules = ScoringRules(**(scoring_rules or {}))
    weights = rules.weights

    compliant: List[str] = []
    non_compliant: List[str] = []
    needs_review: List[str] = []
    blocking_criteria: List[str] = []

    # 1. Main pollutants (blocking) and additional pollutants (not blocking)
    pollutant_points, main_results = _score_pollutants(
        MAIN_POLLUTANTS, standard.pollutants, weights.pollutants, True, declared, checks
    )
    additional_points, additional_results = _score_pollutants(
        ADDITIONAL_POLLUTANTS, standard.additional_pollutants, weights.additional, False,
        declared, checks,
    )
    criteria_results = main_results + additional_results
    for result in criteria_results:
        if result.compliance_status == "COMPLIANT":
            compliant.append(result.code)
        elif result.compliance_status == "NON_COMPLIANT":
            non_compliant.append(result.code)
            if result.is_blocking:
                blocking_criteria.append(result.code)
        else:
            needs_review.append(result.code)

    # 2. Coherence: points taken off for each inconsistency found by Agent 3
    penalty = sum(rules.severity_penalties.get(i.severity, 0) for i in checks.inconsistencies)
    coherence_points = max(0.0, weights.coherence - penalty)

    # 3. Permit
    permit = _find_document(checks, "permit")
    permit_status = permit.status.lower() if permit else "missing"
    if permit_status == "valid" or (permit is None and not standard.permit_required):
        permit_points = weights.permit
    else:
        permit_points = 0.0
        non_compliant.append("permit")
        if standard.permit_required:
            blocking_criteria.append("permit")

    # 4. Inspection
    inspection = _find_document(checks, "inspection_report")
    inspection_status = inspection.status.lower() if inspection else "missing"
    if inspection_status == "compliant" or (inspection is None and not standard.inspection_required):
        inspection_points = weights.inspection
    elif inspection_status == "non_compliant":
        inspection_points = 0.0
        non_compliant.append("inspection")
    else:
        inspection_points = 0.0
        needs_review.append("inspection")

    if (checks.documentary_status or "").lower() == "needs_review":
        needs_review.append("documents")

    # 5. History: no history data in the project yet, so full points
    history_points = weights.history

    breakdown = ScoreBreakdown(
        pollutants=round(pollutant_points, 2),
        coherence=round(coherence_points, 2),
        permit=round(permit_points, 2),
        additional=round(additional_points, 2),
        inspection=round(inspection_points, 2),
        history=round(history_points, 2),
    )
    exact_total = (pollutant_points + coherence_points + permit_points
                   + additional_points + inspection_points + history_points)
    overall_score = min(100.0, round(exact_total, 2))

    # 6. Decision
    if blocking_criteria:
        decision = "Rejected"
    elif overall_score >= rules.certified_min_score and not needs_review:
        decision = "Certified"
    elif overall_score >= rules.conditional_min_score:
        decision = "Conditional"
    else:
        decision = "Rejected"

    return ScoringResult(
        overall_score=overall_score,
        score_breakdown=breakdown,
        compliant=compliant,
        non_compliant=non_compliant,
        needs_review=needs_review,
        decision=decision,
        recommendation=RECOMMENDATION_BY_DECISION[decision],
        blocking_criteria=blocking_criteria,
        criteria_results=criteria_results,
    )
