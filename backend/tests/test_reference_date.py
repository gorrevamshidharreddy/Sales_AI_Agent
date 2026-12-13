from __future__ import annotations

import pytest

from app.agent import SalesAgent
from app.schemas.models import ChatRequest
from app.services.data_service import DataService
from app.services.date_utils import parse_flexible_date
from app.tools.update_tools import ApprovalStore


@pytest.mark.parametrize(
    ("raw_date", "expected_iso"),
    [
        ("2026-12-05", "2026-12-05"),
        ("2026/12/05", "2026-12-05"),
        ("5 December 2026", "2026-12-05"),
        ("5th December 2026", "2026-12-05"),
        ("05 Dec 2026", "2026-12-05"),
        ("December 5, 2026", "2026-12-05"),
        ("Dec 5th, 2026", "2026-12-05"),
        ("05/12/2026", "2026-12-05"),
        ("12-12-2026", "2026-12-12"),
    ],
)
def test_parse_flexible_date_formats(raw_date: str, expected_iso: str) -> None:
    parsed = parse_flexible_date(raw_date)
    assert parsed is not None
    assert parsed.isoformat() == expected_iso


@pytest.mark.parametrize(
    ("question", "expected_ref_date"),
    [
        ("Which follow-ups are overdue as of 5 December 2026?", "2026-12-05"),
        ("Show overdue follow-ups on December 5, 2026", "2026-12-05"),
        ("Overdue deals for 05 Dec 2026", "2026-12-05"),
        ("What is overdue on 2026-12-08?", "2026-12-08"),
        ("Check overdue follow-ups on 12/12/2026", "2026-12-12"),
        ("Which follow-ups are overdue?", "2026-12-11"),
    ],
)
def test_agent_resolves_reference_date_from_message_or_default(
    question: str, expected_ref_date: str
) -> None:
    ds = DataService()
    agent = SalesAgent(ds, ApprovalStore())
    # Simulate UI sending its default reference_date while user types a date in chat
    resp = agent.handle_chat(
        ChatRequest(message=question, reference_date="2026-12-11", mode="demo")
    )
    assert resp.reference_date == expected_ref_date
    assert expected_ref_date in resp.reply
    assert resp.tool_calls[0].arguments["reference_date"] == expected_ref_date


def test_different_user_dates_produce_different_calculations() -> None:
    ds = DataService()
    agent = SalesAgent(ds, ApprovalStore())

    # On 2026-12-01, fewer deals are overdue and 0 Dec Won deals qualify
    resp_dec1 = agent.handle_chat(
        ChatRequest(message="Which follow-ups are overdue on 1 December 2026?", mode="demo")
    )
    # On 2026-12-12, D-1013 and D-1017 (due 2026-12-11) are also overdue
    resp_dec12 = agent.handle_chat(
        ChatRequest(message="Which follow-ups are overdue on Dec 12, 2026?", mode="demo")
    )
    assert resp_dec1.reference_date == "2026-12-01"
    assert resp_dec12.reference_date == "2026-12-12"
    assert len(resp_dec1.evidence) < len(resp_dec12.evidence)

    # Sales performance on 2026-12-05 includes D-1014 (2026-12-03) but excludes D-1019 (2026-12-08)
    perf_dec5 = agent.handle_chat(
        ChatRequest(message="December target progress as of 5 December 2026", mode="demo")
    )
    assert perf_dec5.reference_date == "2026-12-05"
    assert "INR 125,000" in perf_dec5.reply
    assert "INR 200,000" not in perf_dec5.reply

    # Sales performance on 2026-12-11 includes both D-1014 and D-1019
    perf_dec11 = agent.handle_chat(
        ChatRequest(message="December target progress", mode="demo")
    )
    assert perf_dec11.reference_date == "2026-12-11"
    assert "INR 200,000" in perf_dec11.reply


def test_date_change_proposal_does_not_override_reference_date() -> None:
    ds = DataService()
    agent = SalesAgent(ds, ApprovalStore())
    resp = agent.handle_chat(
        ChatRequest(
            message="Change follow-up date for D-1002 to 18 December 2026",
            mode="demo",
        )
    )
    assert resp.reference_date == "2026-12-11"
    assert resp.pending_approval is not None
    assert resp.pending_approval.proposed_follow_up_date == "2026-12-18"


def test_configurable_default_reference_date(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEFAULT_REFERENCE_DATE", "2026-12-09")
    ds = DataService()
    agent = SalesAgent(ds, ApprovalStore())
    resp = agent.handle_chat(
        ChatRequest(message="Which follow-ups are overdue?", mode="demo")
    )
    assert resp.reference_date == "2026-12-09"
    assert "2026-12-09" in resp.reply
