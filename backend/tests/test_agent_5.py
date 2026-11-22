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


@pytest.mark.asyncio
async def test_agent_5_rejects_score_mismatch(monkeypatch):
    """Test report generation for a rejected factory (PM over limit)."""
    scenario = ALL_SCENARIOS["atlas_cement"]
    monkeypatch.setattr(
        agent_5_report,
        "_get_ollama_client",
        lambda: FakeClient({
            "factory_summary": "Summary",
            "analysis": ["Analysis"],
            "permit_status": "valid",
            "inspection_status": "compliant",
            "score": 45,
            # "recommendation": "defavorable",
            "recommendation": "UNFAVORABLE",
            "decision": "Rejected",
            "conclusion": "Conclusion",
        }),
    )
    with pytest.raises(ValueError, match="does not match Agent 4 score"):
        await run_agent_5(
            agent_1_output=scenario["agent_1"],
            agent_2_output=scenario["agent_2"],
            agent_3_output=scenario["agent_3"],
            agent_4_output=scenario["agent_4"],
        )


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