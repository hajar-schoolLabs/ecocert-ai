"""Test Agent 5 standalone with all 5 scenarios."""
import asyncio
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.agents.agent_5_report import run_agent_5
from app.agents.mocks.agent_5_mocks import ALL_SCENARIOS


async def main():
    print("=" * 60)
    print("🧪 Test Agent 5 - Report Generation")
    print("=" * 60)
    
    for scenario_name, scenario in ALL_SCENARIOS.items():
        print(f"\n{'─' * 60}")
        print(f"📋 Scenario: {scenario_name}")
        print(f"   Expected score: {scenario['agent_4']['overall_score']}")
        print(f"   Expected decision: {scenario['agent_4']['decision']}")
        print(f"{'─' * 60}")
        
        try:
            result = await run_agent_5(
                agent_1_output=scenario["agent_1"],
                agent_2_output=scenario["agent_2"],
                agent_3_output=scenario["agent_3"],
                agent_4_output=scenario["agent_4"],
            )
            
            print(f"✅ Success!")
            print(f"   Recommendation: {result.recommendation}")
            print(f"   Decision: {result.decision}")
            print(f"   Permit status: {result.permit_status}")
            print(f"   Inspection status: {result.inspection_status}")
            print(f"   Compliant pollutants: {result.compliant_pollutants}")
            print(f"   Non-compliant pollutants: {result.non_compliant_pollutants}")
            print(f"   Inconsistencies: {len(result.inconsistencies)}")
            print(f"   Analysis points: {len(result.analysis)}")
            print(f"   Conclusion: {result.conclusion[:100]}...")
            
        except Exception as e:
            print(f"❌ Failed: {e}")
    
    print(f"\n{'=' * 60}")
    print("Done!")


if __name__ == "__main__":
    asyncio.run(main())