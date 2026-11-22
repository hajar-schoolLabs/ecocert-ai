from app.agents.output_schemas.agent_1_schema import StandardCriteria
from app.agents.agent_1_std import _parse_json_object, _select_relevant_text


def test_null_requirement_flags_remain_unknown():
    criteria = StandardCriteria(
        standard_name="Test standard",
        sector="cement",
        pollutants={"NOx": 400, "SO2": 50, "PM": 20},
        permit_required=None,
        inspection_required=None,
    )

    assert criteria.permit_required is None
    assert criteria.inspection_required is None


def test_source_wrapper_is_normalized():
    criteria = StandardCriteria(
        source={
            "name": "Environmental, Health, and Safety Guidelines",
            "sector": "cement",
            "emission_control": {
                "NOx": "450 mg/Nm3",
                "SO2": "400 mg/Nm3",
                "PM": "50 mg/Nm3",
            },
        }
    )

    assert criteria.standard_name == "Environmental, Health, and Safety Guidelines"
    assert criteria.sector == "cement"
    assert criteria.pollutants["NOx"] == 450.0
    assert criteria.pollutants["SO2"] == 400.0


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


def test_pollutant_key_normalization_and_number_cleaning():
    criteria = StandardCriteria(
        standard_name="Cement Standard",
        sector="cement",
        pollutants={
            "nox": "450 mg/Nm3",
            "so2": "50,5",
            "dust": "20",
        },
        additional_pollutants={
            "hcl": "10 mg/Nm3",
            "hf": "null",
            "toc": None,
        },
    )

    assert criteria.pollutants["NOx"] == 450.0
    assert criteria.pollutants["SO2"] == 50.5
    assert criteria.pollutants["PM"] == 20.0
    assert criteria.additional_pollutants["HCl"] == 10.0
    assert criteria.additional_pollutants["HF"] is None
    assert criteria.additional_pollutants["TOC"] is None


def test_missing_main_pollutants_auto_filled_with_none():
    criteria = StandardCriteria(
        standard_name="Gas Turbine Standard",
        sector="energy",
        pollutants={"nox": "150"},
    )

    assert criteria.pollutants["NOx"] == 150.0
    assert criteria.pollutants["SO2"] is None
    assert criteria.pollutants["PM"] is None


def test_parse_json_object_strips_markdown_and_trailing_comma():
    parsed = _parse_json_object(
        '```json\n{"standard_name":"Test","sector":"cement",'
        '"pollutants":{"NOx":400,"SO2":50,"PM":20},}\n```'
    )

    assert parsed["standard_name"] == "Test"
    assert parsed["pollutants"]["PM"] == 20


def test_parse_json_object_repairs_truncated_closing_structures():
    parsed = _parse_json_object(
        '{"standard_name":"Test","sector":"cement","pollutants":'
        '{"NOx":400,"SO2":50,"PM":20}'
    )

    assert parsed["pollutants"]["NOx"] == 400


def test_to_db_format():
    criteria = StandardCriteria(
        standard_name="Test Standard",
        sector="cement",
        pollutants={"NOx": 400.0, "SO2": 100.0, "PM": 30.0},
        permit_required=True,
        inspection_required=False,
    )
    db_format = criteria.to_db_format()

    assert db_format["standard_name"] == "Test Standard"
    assert db_format["sector"] == "cement"
    assert db_format["pollutants"] == {"NOx": 400.0, "SO2": 100.0, "PM": 30.0}
    assert db_format["permit_required"] is True
    assert db_format["inspection_required"] is False
    assert db_format["additional_pollutants"] == {}
    assert db_format["additional_requirements"] == []
