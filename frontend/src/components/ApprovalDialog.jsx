import React from "react";
import { CalendarClock, Check, X } from "lucide-react";

export default function ApprovalDialog({
  approval,
  submitting,
  onDecision,
}) {
  if (!approval) return null;

  return (
    <div className="approval-card" role="dialog" aria-label="Follow-up date change approval">
      <h3>
        <CalendarClock size={17} />
        Follow-Up Date Change Requires Approval (Playbook Section 07)
      </h3>
      <div className="approval-grid">
        <div className="approval-field">
          <span>Opportunity ID</span>
          <strong>
            {approval.record_id} · {approval.customer_name}
          </strong>
        </div>
        <div className="approval-field">
          <span>Existing Follow-Up Date</span>
          <strong>{approval.current_follow_up_date || "Not recorded (blank)"}</strong>
        </div>
        <div className="approval-field">
          <span>Proposed Follow-Up Date</span>
          <strong>{approval.proposed_follow_up_date}</strong>
        </div>
      </div>
      <div style={{ fontSize: "0.8rem", marginBottom: "10px", color: "#78350f" }}>
        <strong>Reason:</strong> {approval.reason}
      </div>
      <div className="approval-actions">
        <button
          type="button"
          className="btn-approve"
          disabled={submitting}
          onClick={() => onDecision(approval.approval_id, "approve")}
        >
          <Check size={14} style={{ verticalAlign: "middle", marginRight: 4 }} />
          {submitting ? "Applying..." : "Approve Update"}
        </button>
        <button
          type="button"
          className="btn-reject"
          disabled={submitting}
          onClick={() => onDecision(approval.approval_id, "reject")}
        >
          <X size={14} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Reject (Keep Unchanged)
        </button>
      </div>
    </div>
  );
}
