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
    INSPECTION_CHECKED_STATUSES,
    INSPECTION_FAILED_STATUSES,
    MAIN_POLLUTANTS,
    MISSING_STATUS,
    PERMIT_EXPIRED_STATUSES,
    PERMIT_VALID_STATUSES,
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


def _comparable_unit(unit: Optional[str]) -> bool:
    """A measured value without a unit is taken as mg/Nm3 (Agent 2 and 3 default)."""
    return unit is None or _same_unit(unit)


def _declared_value(
    code: str, emissions: EmissionsInput
) -> Tuple[Optional[float], bool, bool]:
    """Highest declared value, whether its unit can be compared, and the Agent 2 review flag.

    Several values (several periods) are possible: the highest one is kept.
    Agent 2 writes "mg/Nm3" when the report gives no unit, and flags it needs_review.
    """
    entries = [e for e in emissions.emissions if e.pollutant == code]
    flagged = any(e.needs_review for e in entries)
    values = [e for e in entries if e.value is not None]
    if not values:
        return None, True, flagged
    if any(not _same_unit(e.unit) for e in values):
        return None, False, flagged
    return max(e.value for e in values), True, flagged


def _measured_values(
    code: str, verification: VerificationInput
) -> Tuple[Optional[float], Optional[float]]:
    """Highest measured value to report, and highest reliable one to compare with the limit.

    Sources: the sensor coverage of the "sensors" document, and Agent 3 inconsistencies.
    A sensor mean with incomplete coverage, or an inconsistency marked indicative,
    is reported but not used for the comparison.
    """
    measured: List[Tuple[float, bool]] = []
    for document in verification.documents:
        for coverage in document.sensor_coverage:
            if (coverage.pollutant == code and coverage.mean_value is not None
                    and _comparable_unit(coverage.unit)):
                measured.append((coverage.mean_value, coverage.coverage_complete is not False))
    for inconsistency in verification.inconsistencies:
        if (inconsistency.pollutant == code and inconsistency.measured is not None
                and _comparable_unit(inconsistency.measured_unit)):
            measured.append((inconsistency.measured, not inconsistency.is_indicative))

    if not measured:
        return None, None
    reliable = [value for value, is_reliable in measured if is_reliable]
    return max(value for value, _ in measured), (max(reliable) if reliable else None)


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
        declared, unit_ok, flagged = _declared_value(code, emissions)
        measured, reliable_measured = _measured_values(code, verification)
        review = flagged

        if not unit_ok:
            status, points, retained = "UNDETERMINED", 0.0, None
            justification = f"{code}: unit is not {LIMIT_UNIT}, values are not converted. Needs review."
        elif declared is None:
            status, points, retained = "UNDETERMINED", 0.0, None
            justification = f"{code}: no declared value. Needs review."
        else:
            retained = declared
            if reliable_measured is not None:
                retained = max(declared, reliable_measured)
            source = "measured" if retained != declared else "declared"
            if retained <= limit:
                status, points = "COMPLIANT", share
                justification = f"{code} {source} {retained:g} {OPERATOR} {limit:g} {LIMIT_UNIT}."
            else:
                status, points = "NON_COMPLIANT", 0.0
                justification = f"{code} {source} {retained:g} > {limit:g} {LIMIT_UNIT}."
            # An indicative sensor value above the limit is not used, but must be checked
            if measured is not None and measured != reliable_measured and measured > limit:
                review = True
                justification += f" Indicative sensor value {measured:g} is above the limit."
            if flagged:
                justification += " Agent 2 flagged this value for review."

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
                needs_review=review and status != "UNDETERMINED",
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
        if result.needs_review:
            needs_review.append(result.code)

    if declared.status != "OK":
        needs_review.append("emissions")

    # 2. Coherence: points taken off for each inconsistency found by Agent 3.
    # Agent 3 does not grade severity yet (null), and some differences are only
    # indicative: those cost no fixed points but must be checked by the admin.
    penalty = 0.0
    coherence_review = False
    for inconsistency in checks.inconsistencies:
        severity = (inconsistency.severity or "").lower()
        if inconsistency.is_indicative or severity not in rules.severity_penalties:
            coherence_review = True
        else:
            penalty += rules.severity_penalties[severity]
    coherence_points = max(0.0, weights.coherence - penalty)
    if coherence_review:
        needs_review.append("coherence")

    # 3. Permit
    permit = _find_document(checks, "permit")
    permit_status = permit.status.lower() if permit else MISSING_STATUS
    # Agent 1 may now return null (unknown). Same rule as the required documents
    # at publish (standard_service): the permit is required unless Agent 1 said false.
    permit_required = standard.permit_required is not False
    if permit_status in PERMIT_VALID_STATUSES:
        permit_points = weights.permit
    # elif permit_status == MISSING_STATUS and not standard.permit_required:
    elif permit_status == MISSING_STATUS and not permit_required:
        permit_points = weights.permit
    elif permit_status == MISSING_STATUS or permit_status in PERMIT_EXPIRED_STATUSES:
        permit_points = 0.0
        non_compliant.append("permit")
        # if standard.permit_required:
        if permit_required:
            blocking_criteria.append("permit")
    else:
        # needs_review: expiry date not found, unreadable document, other factory name...
        permit_points = 0.0
        needs_review.append("permit")

    # 4. Inspection. Agent 3 extracts the facts (status facts_extracted) and the
    # violations; it does not grade the conclusion. No violation = compliant.
    inspection = _find_document(checks, "inspection_report")
    inspection_status = inspection.status.lower() if inspection else MISSING_STATUS
    if inspection_status == MISSING_STATUS:
        # if standard.inspection_required:
        # The inspection report is required only when Agent 1 said true (null = optional).
        if standard.inspection_required is True:
            inspection_points = 0.0
            needs_review.append("inspection")
        else:
            inspection_points = weights.inspection
    elif inspection_status in INSPECTION_CHECKED_STATUSES and not inspection.violations:
        inspection_points = weights.inspection
    elif inspection_status in INSPECTION_CHECKED_STATUSES | INSPECTION_FAILED_STATUSES:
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
