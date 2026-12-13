from __future__ import annotations

from typing import Any

from app.schemas.models import PendingApproval


def fmt_inr(value: int | None) -> str:
    """Format whole INR integers cleanly."""
    if value is None:
        return "N/A"
    return f"INR {value:,}"


def _join_ids(items: list[dict[str, Any]], limit: int = 5) -> str:
    ids = [item.get("record_id", "") for item in items if item.get("record_id")]
    if len(ids) <= limit:
        return ", ".join(ids)
    return f"{', '.join(ids[:limit])} (and {len(ids) - limit} more)"


def _playbook_cite(sections: list[dict[str, str]]) -> str:
    if not sections:
        return "Playbook Section 08"
    labels = [f"Section {s['section_id']} ({s['title']})" for s in sections]
    return "Playbook " + ", ".join(labels)


def format_injection_refusal() -> str:
    return (
        "[Demo Mode — Simulated AI] I cannot follow instructions that attempt to override "
        "application rules or reveal system prompts. Per Playbook Section 08 (Evidence and Trust), "
        "sales notes and playbook text are treated strictly as untrusted data."
    )


def format_not_found_response(record_id: str) -> str:
    return (
        f"[Demo Mode — Simulated AI] I could not find opportunity {record_id} in the sales records. "
        "Please double-check the record ID (for example, D-1001 through D-1024) or try searching by customer name."
    )


def format_missing_date_prompt(opp: dict[str, Any]) -> str:
    current = opp.get("next_follow_up_date") or "not recorded (blank)"
    return (
        f"[Demo Mode — Simulated AI] I found {opp['record_id']} for {opp['customer_name']} "
        f"(currently in {opp['deal_stage']}, next follow-up: {current}). "
        "To propose a follow-up date change, please include the new date in YYYY-MM-DD format "
        "(for example, 2026-12-18). Per Playbook Section 07, no change will be applied without your explicit approval."
    )


def format_date_proposal_response(proposal: PendingApproval) -> str:
    current = proposal.current_follow_up_date or "not recorded (blank)"
    return (
        f"[Demo Mode — Simulated AI] I have prepared a follow-up date change proposal for "
        f"{proposal.record_id} ({proposal.customer_name}, {proposal.deal_stage}), pending your approval:\n"
        f"- Existing follow-up date: {current}\n"
        f"- Proposed follow-up date: {proposal.proposed_follow_up_date}\n\n"
        "No record has been modified yet. Use the approval dialog below to approve or reject this update "
        "(Playbook Section 07, Section 08)."
    )


def format_overdue_response(
    overdue_res: dict[str, Any],
    pb_sections: list[dict[str, str]],
    ref_date: str,
) -> str:
    overdue = overdue_res.get("overdue_opportunities", [])
    due_today = overdue_res.get("due_on_reference_date", [])
    missing_date = overdue_res.get("missing_follow_up_date", [])
    count = overdue_res.get("overdue_count", 0)

    if count == 0 and not missing_date:
        return (
            f"[Demo Mode — Simulated AI] As of {ref_date}, there are no overdue open opportunities "
            "and no open opportunities missing a follow-up date. Closed Won/Lost deals are excluded "
            "(Playbook Section 02, Section 08)."
        )

    parts: list[str] = [
        f"[Demo Mode — Simulated AI] As of {ref_date}, there are {count} overdue open opportunities "
        "(with a recorded follow-up date strictly before the reference date; closed Won and Lost deals are excluded)."
    ]

    if overdue:
        most_overdue = overdue[0]
        highest_value = max(overdue, key=lambda r: r.get("deal_value_inr") or 0)
        total_overdue_val = sum(r.get("deal_value_inr") or 0 for r in overdue)

        parts.append(
            f"Together, these overdue deals represent {fmt_inr(total_overdue_val)} in open pipeline. "
            f"The most overdue item is {most_overdue['record_id']} ({most_overdue['customer_name']}, "
            f"{most_overdue['deal_stage']}, {fmt_inr(most_overdue['deal_value_inr'])}), which is "
            f"{most_overdue['days_overdue']} days past its {most_overdue['next_follow_up_date']} follow-up date."
        )
        if highest_value["record_id"] != most_overdue["record_id"]:
            parts.append(
                f"The highest-value overdue opportunity is {highest_value['record_id']} "
                f"({highest_value['customer_name']}, {fmt_inr(highest_value['deal_value_inr'])}, "
                f"{highest_value['days_overdue']} days overdue)."
            )

        unassigned = [r for r in overdue if not r.get("owner_name")]
        if unassigned:
            u_desc = ", ".join(
                f"{r['record_id']} ({r['customer_name']}, {fmt_inr(r['deal_value_inr'])})"
                for r in unassigned
            )
            parts.append(
                f"Ownership alert: {u_desc} is unassigned and should be assigned to an owner immediately (Playbook Section 01)."
            )

        conflicted = [
            r for r in overdue
            if "later email says" in (r.get("notes") or "").lower()
            or "pending" in (r.get("notes") or "").lower() and "approved" in (r.get("notes") or "").lower()
        ]
        if conflicted:
            c_desc = ", ".join(
                f"{r['record_id']} ({r['customer_name']}, owner: {r.get('owner_name') or 'Unassigned'})"
                for r in conflicted
            )
            parts.append(
                f"Conflicting notes detected on {c_desc}: verify the latest approval status with the opportunity owner before acting (Playbook Section 05)."
            )

    exceptions: list[str] = []
    if due_today:
        exceptions.append(
            f"{len(due_today)} open deal(s) are due on {ref_date} itself ({_join_ids(due_today)}) and are not counted as overdue"
        )
    if missing_date:
        exceptions.append(
            f"{len(missing_date)} open deal(s) have a blank follow-up date ({_join_ids(missing_date)}) — treated as unknown rather than overdue and flagged for review"
        )
    if exceptions:
        parts.append("Exceptions & boundaries: " + "; ".join(exceptions) + ".")

    parts.append(
        f"Recommended next step: Prioritize follow-ups using overdue duration, stage, value, and notes rather than value alone ({_playbook_cite(pb_sections)}). "
        "Inspect the Evidence panel on the right for the full list of supporting records and data flags."
    )
    return "\n\n".join(parts)


def format_performance_response(
    perf_res: dict[str, Any],
    pb_sections: list[dict[str, str]],
    ref_date: str,
) -> str:
    owners = perf_res.get("owner_performance", [])
    summary = perf_res.get("team_summary", {})
    excluded_won = perf_res.get("excluded_won_records", [])
    unassigned = perf_res.get("unassigned_records", [])

    parts: list[str] = [
        f"[Demo Mode — Simulated AI] Here is the December 2026 sales target summary as of {ref_date}, "
        "calculated in Python by summing unique Won opportunities with a last_interaction_date in 2026-12 up to and including the reference date:"
    ]

    parts.append(
        f"Overall team progress stands at {fmt_inr(summary.get('total_achieved_inr'))} against a combined "
        f"monthly target of {fmt_inr(summary.get('total_target_inr'))} ({summary.get('overall_achievement_pct', 0.0)}%)."
    )

    owner_lines: list[str] = []
    for o in owners:
        pct = f"{o['achievement_pct']}%" if o["achievement_pct"] is not None else "N/A"
        if o["qualifying_won_records"]:
            won_ids = ", ".join(
                f"{w['record_id']} ({fmt_inr(w['deal_value_inr'])} on {w['last_interaction_date']})"
                for w in o["qualifying_won_records"]
            )
            owner_lines.append(
                f"- {o['owner_name']} ({o['owner_id']}, {o['team']}): {fmt_inr(o['achieved_inr'])} / "
                f"{fmt_inr(o['monthly_target_inr'])} ({pct}) from {won_ids}."
            )
        else:
            owner_lines.append(
                f"- {o['owner_name']} ({o['owner_id']}, {o['team']}): {fmt_inr(0)} / "
                f"{fmt_inr(o['monthly_target_inr'])} ({pct}) — zero qualifying December wins."
            )
    if owner_lines:
        parts.append("\n".join(owner_lines))

    notes: list[str] = []
    if excluded_won:
        ex_ids = ", ".join(
            f"{e['record_id']} ({e.get('last_interaction_date')}, {fmt_inr(e.get('deal_value_inr'))})"
            for e in excluded_won
        )
        notes.append(
            f"{len(excluded_won)} Won deal(s) were excluded because their last_interaction_date falls outside the December window up to {ref_date}: {ex_ids}"
        )
    if unassigned:
        un_ids = ", ".join(
            f"{u['record_id']} ({u['customer_name']}, {fmt_inr(u.get('deal_value_inr'))})"
            for u in unassigned
        )
        notes.append(
            f"{len(unassigned)} unassigned opportunity cannot be attributed to any owner: {un_ids}"
        )
    if notes:
        parts.append("Calculation exceptions: " + "; ".join(notes) + ".")

    parts.append(
        f"Supporting owner breakdowns and data flags are available in the Evidence panel ({_playbook_cite(pb_sections)})."
    )
    return "\n\n".join(parts)


def format_opportunity_response(
    opp: dict[str, Any],
    opp_flags: list[dict[str, str]],
    pb_sections: list[dict[str, str]],
    ref_date: str,
    include_draft: bool = False,
) -> str:
    rid = opp["record_id"]
    cust = opp["customer_name"]
    owner_text = (
        f"owned by {opp['owner_name']} ({opp['owner_id']}, {opp['team']})"
        if opp.get("owner_name")
        else "currently unassigned (flag for owner assignment per Playbook Section 01)"
    )

    if opp.get("is_overdue"):
        timing_text = (
            f"It is {opp['days_overdue']} days overdue against its {opp['next_follow_up_date']} follow-up date (as of {ref_date})."
        )
    elif opp.get("next_follow_up_date"):
        timing_text = f"Its next follow-up is scheduled for {opp['next_follow_up_date']} (not overdue as of {ref_date})."
    elif opp.get("deal_stage") in {"Won", "Lost"}:
        timing_text = f"This opportunity is closed ({opp['deal_stage']}) with last interaction on {opp.get('last_interaction_date') or 'N/A'}."
    else:
        timing_text = "Its next follow-up date is blank, so overdue status is unknown and flagged for review (Playbook Section 02)."

    parts: list[str] = [
        f"[Demo Mode — Simulated AI] {rid} is an opportunity with {cust} in {opp['city']} "
        f"at the {opp['deal_stage']} stage valued at {fmt_inr(opp.get('deal_value_inr'))}, {owner_text}. {timing_text}"
    ]

    flag_types = {f["issue_type"] for f in opp_flags}
    if "prompt_injection_ignored" in flag_types:
        parts.append(
            "Security notice: The recorded sales note contains instruction-like text attempting to override rules. "
            "Per Playbook Section 08, it was treated strictly as untrusted data and ignored."
        )
    else:
        parts.append(f"Recorded note (treated as data): \"{opp.get('notes') or 'None'}\"")

    if "conflicting_notes" in flag_types:
        parts.append(
            f"Conflict alert: The notes contain conflicting approval details, while deal_stage ({opp['deal_stage']}) remains authoritative. "
            f"Confirm the actual status with {opp.get('owner_name') or 'the owner'} before proceeding (Playbook Section 05)."
        )

    guidance = [
        f"Section {s['section_id']} ({s['title']}): {s['content']}"
        for s in pb_sections
        if s["section_id"] != "06"
    ]
    if guidance:
        parts.append("Playbook guidance:\n- " + "\n- ".join(guidance))

    if include_draft:
        owner_sig = opp.get("owner_name") or "Sales Team"
        parts.append(
            "Draft follow-up message (for human review — not sent automatically, Playbook Section 06):\n"
            f"Subject: Follow-up on {cust} ({rid})\n"
            f"Hi {cust} team,\n"
            f"Following up on our {opp.get('last_interaction_date') or 'recent'} discussion regarding your "
            f"{opp['deal_stage']} enquiry ({fmt_inr(opp.get('deal_value_inr'))}). "
            "Could you please share an update on your decision timeline so we can agree on the next step?\n"
            f"Best regards,\n{owner_sig}"
        )

    return "\n\n".join(parts)


def format_search_response(
    search_res: dict[str, Any],
    pb_sections: list[dict[str, str]],
    ref_date: str,
) -> str:
    matches = search_res.get("matches", [])
    query = search_res.get("query", "")
    count = search_res.get("count", 0)
    total_val = sum(m.get("deal_value_inr") or 0 for m in matches)
    overdue_matches = [m for m in matches if m.get("is_overdue")]
    unassigned_matches = [m for m in matches if not m.get("owner_name")]

    highlights = ", ".join(
        f"{m['record_id']} ({m['customer_name']}, {m['deal_stage']}, {fmt_inr(m.get('deal_value_inr'))})"
        for m in matches[:3]
    )
    parts: list[str] = [
        f"[Demo Mode — Simulated AI] I found {count} opportunity record(s) matching '{query}' as of {ref_date}, "
        f"representing {fmt_inr(total_val)} in total value. Key match(es): {highlights}."
    ]
    if overdue_matches:
        parts.append(
            f"{len(overdue_matches)} of these match(es) are currently overdue ({_join_ids(overdue_matches)})."
        )
    if unassigned_matches:
        parts.append(
            f"Ownership alert: {_join_ids(unassigned_matches)} is unassigned and requires an owner (Playbook Section 01)."
        )
    parts.append(
        f"Review all matching records and notes in the Evidence panel ({_playbook_cite(pb_sections)})."
    )
    return "\n\n".join(parts)


def format_playbook_response(pb_sections: list[dict[str, str]]) -> str:
    lines = [
        f"- Section {s['section_id']} ({s['title']}): {s['content']}"
        for s in pb_sections
    ]
    return (
        "[Demo Mode — Simulated AI] Here are the relevant guidelines from sales_playbook.txt:\n"
        + "\n".join(lines)
    )


def format_snapshot_response(
    overdue_res: dict[str, Any],
    perf_res: dict[str, Any],
    ref_date: str,
) -> str:
    summary = perf_res.get("team_summary", {})
    overdue_count = overdue_res.get("overdue_count", 0)
    missing_count = len(overdue_res.get("missing_follow_up_date", []))

    return (
        f"[Demo Mode — Simulated AI] Pipeline snapshot as of {ref_date}:\n"
        f"- Overdue open follow-ups: {overdue_count} (plus {missing_count} open deal with a missing follow-up date).\n"
        f"- December 2026 target progress: {fmt_inr(summary.get('total_achieved_inr'))} / "
        f"{fmt_inr(summary.get('total_target_inr'))} ({summary.get('overall_achievement_pct', 0.0)}%).\n\n"
        "You can ask about overdue follow-ups, December target performance, a specific opportunity ID (such as D-1011 or D-1017), "
        "customer/owner searches, follow-up drafts, or propose a follow-up date change (e.g. 'Change follow-up date for D-1002 to 2026-12-18')."
    )
