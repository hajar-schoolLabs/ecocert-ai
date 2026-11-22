from app.services.agent_orchestrator import _build_crewai_plan


def test_orchestrator_reports_crewai_or_fallback_coordinator():
    plan = _build_crewai_plan()

    assert plan["coordinator"] in {"crewai", "fallback-sequential"}
    assert [task["code"] for task in plan["tasks"]] == [
        "EMISSION",
        "VERIFICATION",
        "SCORING",
        "REPORT",
    ]
