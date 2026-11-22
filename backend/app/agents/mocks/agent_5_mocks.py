#H: an input example for the agent
"""Mocks for Agents 1-4 outputs - used until real agents are coded."""

# Mock Agent 1 (criteria) - Atlas Cement standard
MOCK_AGENT_1 = {
    "standard_name": "Gold Eco Label - Cement & Lime",
    "sector": "cement",
    "pollutants": {"NOx": 600, "SO2": 400, "PM": 25},
    "permit_required": True,
    "inspection_required": True,
}

# Mock Agent 2 (emissions) - Atlas Cement declared values
MOCK_AGENT_2 = {
    "emissions": [
        {"pollutant": "NOx", "value": 450, "unit": "mg/Nm3", "period": "2024"},
        {"pollutant": "SO2", "value": 280, "unit": "mg/Nm3", "period": "2024"},
        {"pollutant": "PM", "value": 22, "unit": "mg/Nm3", "period": "2024"},
    ]
}

# Mock Agent 3 (verification) - clean case
MOCK_AGENT_3 = {
    "documents": [
        {"type": "permit", "status": "valid", "expiry_date": "2027-12-31"},
        {"type": "inspection_report", "status": "compliant", "violations": []}
    ],
    "inconsistencies": [],
    "documentary_status": "compliant"
}

# Mock Agent 4 (score) - good case
MOCK_AGENT_4 = {
    "overall_score": 92,
    "decision": "Certified",
    "compliant": ["NOx", "SO2", "PM"],
    "non_compliant": [],
    "bloquant_criteria": []
}


def _scenario(agent_4, agent_3=None):
    return {
        "agent_1": MOCK_AGENT_1,
        "agent_2": MOCK_AGENT_2,
        "agent_3": agent_3 or MOCK_AGENT_3,
        "agent_4": agent_4,
    }


ALL_SCENARIOS = {
    "atlas_cement": _scenario(MOCK_AGENT_4),
    "beta_lime": _scenario({
        "overall_score": 45,
        "decision": "Rejected",
        "compliant": ["NOx", "SO2"],
        "non_compliant": ["PM"],
        "bloquant_criteria": ["PM"],
    }),
    "gamma_power": _scenario({
        "overall_score": 78,
        "decision": "Conditional",
        "compliant": ["NOx", "SO2", "PM"],
        "non_compliant": [],
        "bloquant_criteria": [],
    }),
    "delta_chemicals": _scenario({
        "overall_score": 55,
        "decision": "Conditional",
        "compliant": ["NOx", "SO2", "PM"],
        "non_compliant": [],
        "bloquant_criteria": ["expired permit"],
    }, {
        **MOCK_AGENT_3,
        "documents": [
            {"type": "permit", "status": "expired", "expiry_date": "2023-12-31"},
            {"type": "inspection_report", "status": "compliant", "violations": []},
        ],
    }),
    "epsilon_refinery": _scenario({
        "overall_score": 25,
        "decision": "Rejected",
        "compliant": [],
        "non_compliant": ["NOx", "SO2", "PM"],
        "bloquant_criteria": ["declared/measured mismatch"],
    }, {
        **MOCK_AGENT_3,
        "inconsistencies": [
            {
                "type": "value_mismatch",
                "pollutant": "NOx",
                "declared": 150,
                "measured": 320,
                "severity": "critical",
            }
        ],
        "documentary_status": "needs_review",
    }),
}