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