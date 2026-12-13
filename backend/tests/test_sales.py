from __future__ import annotations

from app.agent import SalesAgent
from app.schemas.models import ChatRequest
from app.services.data_service import DataService
from app.tools.sales_tools import get_overdue_followups, get_sales_performance
from app.tools.update_tools import ApprovalStore


def test_december_sales_performance_calculations() -> None:
    ds = DataService()
    perf = get_sales_performance(ds, reference_date_str="2026-12-11", target_month="2026-12")

    by_owner = {o["owner_id"]: o for o in perf["owner_performance"]}

    # S01 Asha Verma: 0 qualifying Dec wins, target 1,200,000 -> 0.0%
    assert by_owner["S01"]["achieved_inr"] == 0
    assert by_owner["S01"]["monthly_target_inr"] == 1200000
    assert by_owner["S01"]["achievement_pct"] == 0.0

    # S02 Kabir Shah: D-1014 (125,000 on 2026-12-03), target 1,000,000 -> 12.5%
    assert by_owner["S02"]["achieved_inr"] == 125000
    assert by_owner["S02"]["monthly_target_inr"] == 1000000
    assert by_owner["S02"]["achievement_pct"] == 12.5
    assert [r["record_id"] for r in by_owner["S02"]["qualifying_won_records"]] == ["D-1014"]

    # S03 Meera Rao: D-1019 (75,000 on 2026-12-08), target 1,100,000 -> 6.82%
    assert by_owner["S03"]["achieved_inr"] == 75000
    assert by_owner["S03"]["monthly_target_inr"] == 1100000
    assert by_owner["S03"]["achievement_pct"] == 6.82
    assert [r["record_id"] for r in by_owner["S03"]["qualifying_won_records"]] == ["D-1019"]

    # S04 Nisha Patel: D-1008 is 2026-11-27 (excluded), so 0 qualifying Dec wins -> 0.0%
    assert by_owner["S04"]["achieved_inr"] == 0
    assert by_owner["S04"]["monthly_target_inr"] == 1050000
    assert by_owner["S04"]["achievement_pct"] == 0.0


def test_overdue_followups_default_and_custom_reference_date() -> None:
    ds = DataService()
    res_default = get_overdue_followups(ds, reference_date_str="2026-12-11")
    overdue_ids = {r["record_id"] for r in res_default["overdue_opportunities"]}

    # Strictly before 2026-12-11: D-1002, D-1004, D-1005, D-1006, D-1007, D-1009, D-1010, D-1011, D-1020, D-1021, D-1022, D-1024
    expected_default = {
        "D-1002", "D-1004", "D-1005", "D-1006", "D-1007", "D-1009",
        "D-1010", "D-1011", "D-1020", "D-1021", "D-1022", "D-1024",
    }
    assert overdue_ids == expected_default
    assert res_default["overdue_count"] == 12

    # On custom reference date 2026-12-12, D-1013 and D-1017 (due 2026-12-11) become overdue
    res_custom = get_overdue_followups(ds, reference_date_str="2026-12-12")
    custom_ids = {r["record_id"] for r in res_custom["overdue_opportunities"]}
    assert "D-1013" in custom_ids
    assert "D-1017" in custom_ids
    assert res_custom["overdue_count"] == 14


def test_demo_agent_cites_records_and_playbook() -> None:
    ds = DataService()
    agent = SalesAgent(ds, ApprovalStore())
    response = agent.handle_chat(
        ChatRequest(message="Which follow-ups are overdue?", mode="demo")
    )
    assert response.mode_used == "demo"
    assert response.simulated is True
    assert response.reference_date == "2026-12-11"
    assert "D-1002" in response.reply
    assert any(pb.section_id == "02" for pb in response.playbook_references)
