from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class ChatMessageInput(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    reference_date: str | None = Field(
        default=None,
        description="Optional reference date in YYYY-MM-DD format; defaults to 2026-12-11.",
    )
    mode: Literal["demo", "live"] | None = Field(
        default=None,
        description="Optional override for AI mode ('demo' or 'live').",
    )
    history: list[ChatMessageInput] = Field(default_factory=list)


class PendingApproval(BaseModel):
    approval_id: str
    record_id: str
    customer_name: str
    owner_name: str | None = None
    deal_stage: str
    current_follow_up_date: str | None = None
    proposed_follow_up_date: str
    reason: str
    status: Literal["pending", "approved", "rejected"] = "pending"


class PlaybookReference(BaseModel):
    section_id: str
    title: str
    content: str


class DataQualityFlag(BaseModel):
    record_id: str
    issue_type: Literal["missing_data", "invalid_data", "conflicting_notes", "unassigned", "prompt_injection_ignored"]
    description: str


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    summary: str


class ChatResponse(BaseModel):
    reply: str
    mode_used: Literal["demo", "live"]
    simulated: bool
    reference_date: str
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    playbook_references: list[PlaybookReference] = Field(default_factory=list)
    data_quality_flags: list[DataQualityFlag] = Field(default_factory=list)
    pending_approval: PendingApproval | None = None
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)


class ApprovalDecisionRequest(BaseModel):
    approval_id: str = Field(..., min_length=1)
    decision: Literal["approve", "reject"]


class ApprovalDecisionResponse(BaseModel):
    status: Literal["approved", "rejected"]
    approval_id: str
    record_id: str
    previous_follow_up_date: str | None = None
    new_follow_up_date: str | None = None
    message: str
    updated_record: dict[str, Any] | None = None
    playbook_reference: PlaybookReference | None = None
