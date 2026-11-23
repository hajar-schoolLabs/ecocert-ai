"""Unit tests for Agent 5 - Report Agent."""
import json

import pytest

from app.agents import agent_5_report
from app.agents.agent_5_report import run_agent_5
from app.agents.mocks.agent_5_mocks import ALL_SCENARIOS


class FakeClient:
    def __init__(self, response):
        self.response = response

    def chat(self, **_kwargs):
        return {"message": {"content": json.dumps(self.response)}}


@pytest.mark.asyncio
async def test_agent_5_atlas_cement_certified(monkeypatch):
    """Test report generation for a clean certified factory."""
    scenario = ALL_SCENARIOS["atlas_cement"]
    monkeypatch.setattr(
        agent_5_report,
        "_get_ollama_client",
        lambda: FakeClient({
            "factory_summary": "Atlas Cement applies the Gold Eco Label.",
            "analysis": [
                "NOx is within the applicable threshold.",
                "SO2 is within the applicable threshold.",
                "PM is within the applicable threshold.",
            ],
            "compliant_pollutants": ["NOx", "SO2", "PM"],
            "non_compliant_pollutants": [],
            "inconsistencies": [],
            "permit_status": "valid",
            "inspection_status": "compliant",
            "score": 92,
            # "recommendation": "favorable",
            "recommendation": "FAVORABLE",
            "decision": "Certified",
            "conclusion": "The factory meets the applicable criteria and can be certified.",
        }),
    )
    result = await run_agent_5(
        agent_1_output=scenario["agent_1"],
        agent_2_output=scenario["agent_2"],
        agent_3_output=scenario["agent_3"],
        agent_4_output=scenario["agent_4"],
    )

    assert result.score == 92
    assert result.decision == "Certified"
    # assert result.recommendation == "favorable"
    assert result.recommendation == "FAVORABLE"
    assert "NOx" in result.compliant_pollutants
    assert len(result.analysis) >= 3
    assert len(result.conclusion) > 50


# The score is now copied from Agent 4 by the code, so a wrong LLM score is
# replaced instead of making the report fail (see the test below).
# @pytest.mark.asyncio
# async def test_agent_5_rejects_score_mismatch(monkeypatch):
#     """Test report generation for a rejected factory (PM over limit)."""
#     scenario = ALL_SCENARIOS["atlas_cement"]
#     monkeypatch.setattr(
#         agent_5_report,
#         "_get_ollama_client",
#         lambda: FakeClient({
#             "factory_summary": "Summary",
#             "analysis": ["Analysis"],
#             "permit_status": "valid",
#             "inspection_status": "compliant",
#             "score": 45,
#             # "recommendation": "defavorable",
#             "recommendation": "UNFAVORABLE",
#             "decision": "Rejected",
#             "conclusion": "Conclusion",
#         }),
#     )
#     with pytest.raises(ValueError, match="does not match Agent 4 score"):
#         await run_agent_5(
#             agent_1_output=scenario["agent_1"],
#             agent_2_output=scenario["agent_2"],
#             agent_3_output=scenario["agent_3"],
#             agent_4_output=scenario["agent_4"],
#         )


@pytest.mark.asyncio
async def test_agent_5_replaces_wrong_llm_values_with_agent_4(monkeypatch):
    """mistral copied the prompt example (92, Certified): Agent 4 values are kept."""
    scenario = ALL_SCENARIOS["beta_lime"]
    monkeypatch.setattr(
        agent_5_report,
        "_get_ollama_client",
        lambda: FakeClient({
            "factory_summary": "Summary",
            "analysis": ["Analysis"],
            "permit_status": "Not specified",
            "inspection_status": "Not specified",
            "score": 92,
            "recommendation": "FAVORABLE",
            "decision": "Certified",
            "conclusion": "Conclusion",
        }),
    )
    result = await run_agent_5(
        agent_1_output=scenario["agent_1"],
        agent_2_output=scenario["agent_2"],
        agent_3_output=scenario["agent_3"],
        agent_4_output=scenario["agent_4"],
    )

    assert result.score == 45
    assert result.decision == "Rejected"
    assert result.recommendation == "UNFAVORABLE"
    assert result.permit_status == "valid"
    assert result.inspection_status == "compliant"
    assert result.non_compliant_pollutants == ["PM"]


@pytest.mark.asyncio
async def test_agent_5_uses_real_agent_4_output(monkeypatch):
    """Real Agent 4 output: rounded score, criteria_results, expired permit, inconsistency."""
    scenario = ALL_SCENARIOS["epsilon_refinery"]
    agent_3 = {
        **scenario["agent_3"],
        "documents": [
            {"type": "permit", "status": "expired"},
            {"type": "inspection_report", "status": "facts_extracted",
             "violations": ["Stack monitoring missing"]},
        ],
    }
    agent_4 = {
        "overall_score": 51.67,
        "decision": "Rejected",
        "recommendation": "UNFAVORABLE",
        "compliant": ["SO2", "PM"],
        "non_compliant": ["NOx", "permit", "inspection"],
        "criteria_results": [
            {"code": "NOx", "compliance_status": "NON_COMPLIANT", "justification": "NOx 450 > 400"},
            {"code": "SO2", "compliance_status": "COMPLIANT", "justification": "SO2 15 <= 400"},
            {"code": "PM", "compliance_status": "COMPLIANT", "justification": "PM 1 <= 100"},
        ],
    }
    monkeypatch.setattr(
        agent_5_report, "_get_ollama_client",
        lambda: FakeClient({"factory_summary": "", "analysis": [], "conclusion": ""}),
    )
    result = await run_agent_5(scenario["agent_1"], scenario["agent_2"], agent_3, agent_4)

    assert result.score == 52
    assert result.compliant_pollutants == ["SO2", "PM"]
    assert result.non_compliant_pollutants == ["NOx"]
    assert result.permit_status == "expired"
    assert result.inspection_status == "non_compliant"
    assert result.inconsistencies and "NOx" in result.inconsistencies[0]
    # empty LLM text: plain sentences built from Agent 4
    assert result.analysis[0] == "NOx 450 > 400"
    assert "52/100" in result.conclusion


@pytest.mark.asyncio
async def test_agent_5_invalid_json_still_builds_the_report(monkeypatch):
    class BrokenClient:
        def chat(self, **_kwargs):
            return {"message": {"content": "not json at all"}}

    scenario = ALL_SCENARIOS["atlas_cement"]
    monkeypatch.setattr(agent_5_report, "_get_ollama_client", lambda: BrokenClient())
    result = await run_agent_5(
        scenario["agent_1"], scenario["agent_2"], scenario["agent_3"], scenario["agent_4"]
    )

    assert result.score == 92
    assert result.decision == "Certified"
    assert result.analysis


@pytest.mark.asyncio
async def test_agent_5_permit_unreadable_needs_review(monkeypatch):
    scenario = ALL_SCENARIOS["atlas_cement"]
    agent_3 = {"documents": [{"type": "permit", "status": "needs_review"}], "inconsistencies": []}
    monkeypatch.setattr(
        agent_5_report, "_get_ollama_client",
        lambda: FakeClient({"factory_summary": "S", "analysis": ["A"], "conclusion": "C"}),
    )
    result = await run_agent_5(scenario["agent_1"], scenario["agent_2"], agent_3, scenario["agent_4"])

    assert result.permit_status == "needs_review"
    assert result.inspection_status == "needs_review"


@pytest.mark.asyncio
async def test_agent_5_rejected_report(monkeypatch):
    scenario = ALL_SCENARIOS["beta_lime"]
    monkeypatch.setattr(
        agent_5_report,
        "_get_ollama_client",
        lambda: FakeClient({
            "factory_summary": "Beta Lime failed the applicable criteria.",
            "analysis": ["PM exceeds the applicable threshold."],
            "compliant_pollutants": ["NOx", "SO2"],
            "non_compliant_pollutants": ["PM"],
            "inconsistencies": [],
            "permit_status": "valid",
            "inspection_status": "compliant",
            "score": 45,
            # "recommendation": "defavorable",
            "recommendation": "UNFAVORABLE",
            "decision": "Rejected",
            "conclusion": "The factory cannot be certified because PM exceeds the threshold.",
        }),
    )
    result = await run_agent_5(
        agent_1_output=scenario["agent_1"],
        agent_2_output=scenario["agent_2"],
        agent_3_output=scenario["agent_3"],
        agent_4_output=scenario["agent_4"],
    )

    assert result.score == scenario["agent_4"]["overall_score"]
    assert result.decision == "Rejected"
    assert "PM" in result.non_compliant_pollutants


@pytest.mark.asyncio
async def test_agent_5_empty_inputs_raise_error():
    """Test report generation for a factory with detected inconsistencies."""
    with pytest.raises(ValueError):
        await run_agent_5(
            agent_1_output={},
            agent_2_output={},
            agent_3_output={},
            agent_4_output={},
        )