from __future__ import annotations

from app.agent import SalesAgent
from app.schemas.models import ChatRequest
from app.services.data_service import DataService
from app.tools.sales_tools import lookup_opportunity
from app.tools.update_tools import (
    ApprovalStore,
    propose_follow_up_date_change,
    resolve_follow_up_approval,
)


def test_follow_up_date_rejection_leaves_record_unchanged() -> None:
    ds = DataService()
    store = ApprovalStore()
    before = lookup_opportunity(ds, "D-1002", "2026-12-11")["opportunity"]
    assert before["next_follow_up_date"] == "2026-11-27"

    proposal = propose_follow_up_date_change(
        ds, store, "D-1002", "2026-12-18", reason="Manager reschedule"
    )
    # Before approval/rejection, record must still be unchanged
    still_before = lookup_opportunity(ds, "D-1002", "2026-12-11")["opportunity"]
    assert still_before["next_follow_up_date"] == "2026-11-27"

    result = resolve_follow_up_approval(ds, store, proposal.approval_id, "reject")
    assert result.status == "rejected"
    assert result.new_follow_up_date == "2026-11-27"

    after = lookup_opportunity(ds, "D-1002", "2026-12-11")["opportunity"]
    assert after["next_follow_up_date"] == "2026-11-27"


def test_follow_up_date_approval_updates_record() -> None:
    ds = DataService()
    store = ApprovalStore()
    agent = SalesAgent(ds, store)

    chat_resp = agent.handle_chat(
        ChatRequest(
            message="Change follow-up date for D-1002 to 2026-12-19",
            mode="demo",
        )
    )
    assert chat_resp.pending_approval is not None
    assert chat_resp.pending_approval.record_id == "D-1002"
    assert chat_resp.pending_approval.current_follow_up_date == "2026-11-27"
    assert chat_resp.pending_approval.proposed_follow_up_date == "2026-12-19"

    # Must not be updated before explicit approval
    pre_check = lookup_opportunity(ds, "D-1002", "2026-12-11")["opportunity"]
    assert pre_check["next_follow_up_date"] == "2026-11-27"

    decision = resolve_follow_up_approval(
        ds, store, chat_resp.pending_approval.approval_id, "approve"
    )
    assert decision.status == "approved"
    assert decision.new_follow_up_date == "2026-12-19"
    assert decision.playbook_reference is not None
    assert decision.playbook_reference.section_id == "07"

    post_check = lookup_opportunity(ds, "D-1002", "2026-12-11")["opportunity"]
    assert post_check["next_follow_up_date"] == "2026-12-19"
