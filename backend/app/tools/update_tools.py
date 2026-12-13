from __future__ import annotations

import uuid
from typing import Any

from app.schemas.models import ApprovalDecisionResponse, PendingApproval, PlaybookReference
from app.services.data_service import DataService, parse_iso_date


class ApprovalStore:
    """In-memory store for pending and resolved follow-up date change proposals."""

    def __init__(self) -> None:
        self._proposals: dict[str, PendingApproval] = {}

    def add(self, proposal: PendingApproval) -> PendingApproval:
        self._proposals[proposal.approval_id] = proposal
        return proposal

    def get(self, approval_id: str) -> PendingApproval | None:
        return self._proposals.get(approval_id)

    def list_all(self) -> list[PendingApproval]:
        return list(self._proposals.values())


def propose_follow_up_date_change(
    data_service: DataService,
    approval_store: ApprovalStore,
    record_id: str,
    proposed_date: str,
    reason: str = "Manager requested follow-up date update.",
) -> PendingApproval:
    """Create a pending approval proposal without modifying the underlying record."""
    parsed_date = parse_iso_date(proposed_date)
    if parsed_date is None:
        raise ValueError(
            f"Invalid proposed_date '{proposed_date}'. Expected YYYY-MM-DD."
        )

    mask = data_service.df["record_id"].str.upper() == record_id.strip().upper()
    if not mask.any():
        raise KeyError(f"Opportunity '{record_id}' was not found.")

    row = data_service.row_to_dict(data_service.df.loc[data_service.df.index[mask][0]])
    proposal = PendingApproval(
        approval_id=f"apr-{uuid.uuid4().hex[:8]}",
        record_id=row["record_id"],
        customer_name=row["customer_name"],
        owner_name=row["owner_name"],
        deal_stage=row["deal_stage"],
        current_follow_up_date=row["next_follow_up_date"],
        proposed_follow_up_date=parsed_date.isoformat(),
        reason=reason,
        status="pending",
    )
    return approval_store.add(proposal)


def resolve_follow_up_approval(
    data_service: DataService,
    approval_store: ApprovalStore,
    approval_id: str,
    decision: str,
) -> ApprovalDecisionResponse:
    """Apply a proposed follow-up date change only if explicitly approved; otherwise leave data unchanged."""
    proposal = approval_store.get(approval_id)
    if proposal is None:
        raise KeyError(f"Approval request '{approval_id}' was not found.")

    if proposal.status != "pending":
        raise ValueError(
            f"Approval request '{approval_id}' has already been {proposal.status}."
        )

    sec_07 = data_service.get_playbook_section("07")
    pb_ref = PlaybookReference(**sec_07) if sec_07 else None

    if decision == "reject":
        proposal.status = "rejected"
        return ApprovalDecisionResponse(
            status="rejected",
            approval_id=proposal.approval_id,
            record_id=proposal.record_id,
            previous_follow_up_date=proposal.current_follow_up_date,
            new_follow_up_date=proposal.current_follow_up_date,
            message=(
                f"Rejected follow-up date change for {proposal.record_id} ({proposal.customer_name}). "
                f"Original date ({proposal.current_follow_up_date or 'blank'}) remains unchanged."
            ),
            updated_record=None,
            playbook_reference=pb_ref,
        )

    if decision == "approve":
        updated_record = data_service.update_follow_up_date(
            proposal.record_id, proposal.proposed_follow_up_date
        )
        proposal.status = "approved"
        return ApprovalDecisionResponse(
            status="approved",
            approval_id=proposal.approval_id,
            record_id=proposal.record_id,
            previous_follow_up_date=proposal.current_follow_up_date,
            new_follow_up_date=proposal.proposed_follow_up_date,
            message=(
                f"Approved and updated {proposal.record_id} ({proposal.customer_name}) "
                f"next_follow_up_date from {proposal.current_follow_up_date or 'blank'} "
                f"to {proposal.proposed_follow_up_date}."
            ),
            updated_record=updated_record,
            playbook_reference=pb_ref,
        )

    raise ValueError(f"Unsupported decision '{decision}'. Expected 'approve' or 'reject'.")
