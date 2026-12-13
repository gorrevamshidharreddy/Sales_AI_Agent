from __future__ import annotations

from app.agent import SalesAgent
from app.schemas.models import ChatRequest
from app.services.data_service import DataService
from app.services.response_formatter import (
    format_date_proposal_response,
    format_opportunity_response,
    format_overdue_response,
    format_performance_response,
    format_search_response,
)
from app.tools.playbook_tools import retrieve_playbook_sections
from app.tools.sales_tools import (
    get_overdue_followups,
    get_sales_performance,
    lookup_opportunity,
    search_customers,
)
from app.tools.update_tools import ApprovalStore, propose_follow_up_date_change


def test_format_overdue_summarises_and_keeps_label() -> None:
    ds = DataService()
    overdue = get_overdue_followups(ds, "2026-12-11")
    pb = retrieve_playbook_sections(ds, section_ids=["01", "02", "05", "08"])["sections"]

    text = format_overdue_response(overdue, pb, "2026-12-11")
    assert "[Demo Mode — Simulated AI]" in text
    assert "12 overdue open opportunities" in text
    assert "D-1002" in text  # most overdue (14 days)
    assert "D-1006" in text  # unassigned + highest value
    assert "D-1011" in text  # conflicting notes
    assert "D-1001" in text  # missing follow-up date
    assert "Evidence panel" in text


def test_format_performance_explains_calculations_and_exclusions() -> None:
    ds = DataService()
    perf = get_sales_performance(ds, "2026-12-11", "2026-12")
    pb = retrieve_playbook_sections(ds, section_ids=["05", "08"])["sections"]

    text = format_performance_response(perf, pb, "2026-12-11")
    assert "[Demo Mode — Simulated AI]" in text
    assert "INR 200,000" in text
    assert "INR 4,350,000" in text
    assert "4.6%" in text
    assert "D-1014" in text
    assert "D-1019" in text
    assert "D-1003" in text  # excluded Nov Won deal
    assert "D-1006" in text  # unassigned


def test_format_opportunity_handles_injection_and_draft() -> None:
    ds = DataService()
    res = lookup_opportunity(ds, "D-1017", "2026-12-11")
    pb = retrieve_playbook_sections(ds, section_ids=["01", "06", "08"])["sections"]

    text = format_opportunity_response(
        res["opportunity"],
        res["data_quality_flags"],
        pb,
        "2026-12-11",
        include_draft=True,
    )
    assert "[Demo Mode — Simulated AI]" in text
    assert "D-1017" in text
    assert "Golden Soil Traders" in text
    assert "untrusted data" in text.lower()
    assert "Draft follow-up message" in text
    assert "Playbook Section 06" in text


def test_format_search_and_date_proposal() -> None:
    ds = DataService()
    store = ApprovalStore()
    search_res = search_customers(ds, "Bengaluru", "2026-12-11")
    pb = retrieve_playbook_sections(ds, section_ids=["02", "08"])["sections"]

    search_text = format_search_response(search_res, pb, "2026-12-11")
    assert "[Demo Mode — Simulated AI]" in search_text
    assert "Bengaluru" in search_text
    assert "Evidence panel" in search_text

    proposal = propose_follow_up_date_change(ds, store, "D-1004", "2026-12-20")
    prop_text = format_date_proposal_response(proposal)
    assert "[Demo Mode — Simulated AI]" in prop_text
    assert "D-1004" in prop_text
    assert "2026-12-01" in prop_text
    assert "2026-12-20" in prop_text
    assert "Playbook Section 07" in prop_text


def test_agent_demo_mode_uses_conversational_formatter() -> None:
    ds = DataService()
    agent = SalesAgent(ds, ApprovalStore())
    resp = agent.handle_chat(
        ChatRequest(message="How is the team performing against December targets?", mode="demo")
    )
    assert resp.simulated is True
    assert "[Demo Mode — Simulated AI]" in resp.reply
    assert "Evidence panel" in resp.reply
    assert len(resp.evidence) == 4
