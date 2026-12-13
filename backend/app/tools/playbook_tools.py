from __future__ import annotations

from typing import Any

from app.services.data_service import DataService

SECTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "01": ("first contact", "new", "enquir", "unassigned", "assign"),
    "02": ("overdue", "open follow-up", "follow-up", "missing date", "priority", "urgent"),
    "03": ("qualified", "next step", "requirements", "timeline"),
    "04": ("proposal", "negotiation", "delivery", "payment", "concession"),
    "05": ("uncertainty", "conflict", "missing", "contradict", "notes"),
    "06": ("draft", "message", "email", "follow-up draft"),
    "07": ("date change", "reschedule", "approve", "approval", "postpone", "update follow-up"),
    "08": ("evidence", "trust", "cite", "untrusted", "prompt injection", "override"),
}


def retrieve_playbook_sections(
    data_service: DataService,
    query: str | None = None,
    section_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Retrieve relevant sales_playbook.txt sections by ID or keyword query."""
    all_sections = data_service.playbook_sections

    if section_ids:
        wanted = {sid.strip().zfill(2) for sid in section_ids}
        matched = [sec for sec in all_sections if sec["section_id"] in wanted]
        return {
            "count": len(matched),
            "sections": matched,
        }

    if not query or not query.strip():
        return {
            "count": len(all_sections),
            "sections": all_sections,
        }

    q_lower = query.strip().lower()
    matched_ids: list[str] = []
    for sec in all_sections:
        sid = sec["section_id"]
        text_blob = f"{sid} {sec['title']} {sec['content']}".lower()
        keywords = SECTION_KEYWORDS.get(sid, ())
        if (
            sid in q_lower
            or any(kw in q_lower for kw in keywords)
            or any(word in text_blob for word in q_lower.split() if len(word) > 3)
        ):
            matched_ids.append(sid)

    if not matched_ids:
        matched_ids = ["02", "08"]
    elif "08" not in matched_ids:
        matched_ids.append("08")

    matched = [sec for sec in all_sections if sec["section_id"] in matched_ids]
    return {
        "count": len(matched),
        "sections": matched,
    }
