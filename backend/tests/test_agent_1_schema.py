from app.agents.output_schemas.agent_1_schema import StandardCriteria
from app.agents.agent_1_std import _select_relevant_text


def test_null_requirement_flags_use_safe_defaults():
    criteria = StandardCriteria(
        standard_name="Test standard",
        sector="cement",
        pollutants={"NOx": 400, "SO2": 50, "PM": 20},
        permit_required=None,
        inspection_required=None,
    )

    assert criteria.permit_required is True
    assert criteria.inspection_required is True


def test_relevant_text_includes_late_emission_criteria():
    document = (
        "Standard introduction. "
        + ("background information " * 1200)
        + "Table 4: NOx 450 mg/Nm3, SO2 50 mg/Nm3, PM 30 mg/Nm3."
    )

    selected = _select_relevant_text(document, max_chars=12000)

    assert len(selected) <= 12000
    assert "NOx 450 mg/Nm3" in selected
    assert "SO2 50 mg/Nm3" in selected
    assert "PM 30 mg/Nm3" in selected


def test_relevant_text_prioritizes_emission_limit_tables():
    document = (
        "Standard introduction. "
        + ("NOx discussion without limits. " * 500)
        + "Table 4: NOx 450 mg/Nm3, SO2 50 mg/Nm3, PM 30 mg/Nm3."
    )

    selected = _select_relevant_text(document, max_chars=12000)

    assert "450 mg/Nm3" in selected
