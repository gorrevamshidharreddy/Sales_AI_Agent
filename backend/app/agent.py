from __future__ import annotations

import re
from typing import Any

from app.config import get_settings
from app.schemas.models import (
    ChatRequest,
    ChatResponse,
    DataQualityFlag,
    PendingApproval,
    PlaybookReference,
    ToolCallTrace,
)
from app.services.data_service import INJECTION_PATTERN, DataService, parse_iso_date
from app.services.date_utils import (
    extract_proposed_date_from_message,
    extract_reference_date_from_message,
)
from app.services.llm_service import LLMService
from app.services.response_formatter import (
    format_date_proposal_response,
    format_injection_refusal,
    format_missing_date_prompt,
    format_not_found_response,
    format_opportunity_response,
    format_overdue_response,
    format_performance_response,
    format_playbook_response,
    format_search_response,
    format_snapshot_response,
)
from app.tools.playbook_tools import retrieve_playbook_sections
from app.tools.sales_tools import (
    get_overdue_followups,
    get_sales_performance,
    lookup_opportunity,
    search_customers,
)
from app.tools.update_tools import ApprovalStore, propose_follow_up_date_change

RECORD_ID_RE = re.compile(r"\b(D-\d{4})\b", re.IGNORECASE)
DATE_CHANGE_KEYWORDS = (
    "change follow",
    "update follow",
    "reschedule",
    "move follow",
    "set follow",
    "postpone",
    "next_follow_up_date",
    "follow-up date",
    "followup date",
)


def _is_date_change_intent(message: str) -> bool:
    msg_lower = message.lower()
    return bool(RECORD_ID_RE.search(message)) and any(
        kw in msg_lower for kw in DATE_CHANGE_KEYWORDS
    )


def _dedupe_flags(flags: list[dict[str, str]]) -> list[DataQualityFlag]:
    seen: set[tuple[str, str, str]] = set()
    result: list[DataQualityFlag] = []
    for f in flags:
        key = (f["record_id"], f["issue_type"], f["description"])
        if key not in seen:
            seen.add(key)
            result.append(DataQualityFlag(**f))
    return result


def _dedupe_playbook(sections: list[dict[str, str]]) -> list[PlaybookReference]:
    seen: set[str] = set()
    result: list[PlaybookReference] = []
    for sec in sections:
        sid = sec["section_id"]
        if sid not in seen:
            seen.add(sid)
            result.append(PlaybookReference(**sec))
    return result


class SalesAgent:
    """Orchestrates demo (simulated AI + real Python tools) and live (LLM + tool calling) modes."""

    def __init__(self, data_service: DataService, approval_store: ApprovalStore) -> None:
        self.data_service = data_service
        self.approval_store = approval_store

    def handle_chat(self, request: ChatRequest) -> ChatResponse:
        settings = get_settings()
        extracted_ref = extract_reference_date_from_message(
            request.message,
            is_date_change_intent=_is_date_change_intent(request.message),
        )
        if extracted_ref is not None:
            ref_date = extracted_ref.isoformat()
        else:
            ref_date = (request.reference_date or settings.default_reference_date).strip()

        if parse_iso_date(ref_date) is None:
            raise ValueError(
                f"Invalid reference_date '{ref_date}'. Please provide a date in YYYY-MM-DD format."
            )

        requested_mode = (request.mode or settings.ai_mode or "demo").lower()
        if requested_mode == "live":
            if not settings.is_live_configured:
                raise ValueError(
                    "Live LLM mode was requested, but LLM_API_KEY is not configured. "
                    "Switch to Demo mode or set LLM_API_KEY in backend/.env."
                )
            return self._run_live_mode(request, ref_date, settings)

        return self._run_demo_mode(request, ref_date)

    def _run_live_mode(
        self, request: ChatRequest, ref_date: str, settings: Any
    ) -> ChatResponse:
        llm = LLMService(settings)
        evidence: list[dict[str, Any]] = []
        pb_sections: list[dict[str, str]] = []
        flags: list[dict[str, str]] = []
        traces: list[ToolCallTrace] = []
        pending_approval: PendingApproval | None = None

        def execute_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
            nonlocal pending_approval
            if name == "get_overdue_followups":
                r_date = args.get("reference_date") or ref_date
                res = get_overdue_followups(self.data_service, r_date)
                evidence.extend(res["overdue_opportunities"])
                evidence.extend(res["missing_follow_up_date"])
                flags.extend(res["data_quality_flags"])
                traces.append(
                    ToolCallTrace(
                        tool_name=name,
                        arguments={"reference_date": r_date},
                        summary=f"Found {res['overdue_count']} overdue opportunities.",
                    )
                )
                return res

            if name == "get_sales_performance":
                r_date = args.get("reference_date") or ref_date
                t_month = args.get("target_month") or "2026-12"
                res = get_sales_performance(self.data_service, r_date, t_month)
                evidence.extend(res["owner_performance"])
                flags.extend(res["data_quality_flags"])
                traces.append(
                    ToolCallTrace(
                        tool_name=name,
                        arguments={"reference_date": r_date, "target_month": t_month},
                        summary=f"Computed {t_month} performance for {len(res['owner_performance'])} owners.",
                    )
                )
                return res

            if name == "lookup_opportunity":
                rid = args.get("record_id", "")
                r_date = args.get("reference_date") or ref_date
                res = lookup_opportunity(self.data_service, rid, r_date)
                if res.get("opportunity"):
                    evidence.append(res["opportunity"])
                flags.extend(res.get("data_quality_flags", []))
                traces.append(
                    ToolCallTrace(
                        tool_name=name,
                        arguments={"record_id": rid, "reference_date": r_date},
                        summary=f"Looked up {rid} (found={res['found']}).",
                    )
                )
                return res

            if name == "search_customers":
                query = args.get("query", "")
                r_date = args.get("reference_date") or ref_date
                res = search_customers(self.data_service, query, r_date)
                evidence.extend(res["matches"])
                flags.extend(res["data_quality_flags"])
                traces.append(
                    ToolCallTrace(
                        tool_name=name,
                        arguments={"query": query, "reference_date": r_date},
                        summary=f"Matched {res['count']} opportunities for '{query}'.",
                    )
                )
                return res

            if name == "retrieve_playbook_sections":
                query = args.get("query")
                res = retrieve_playbook_sections(self.data_service, query=query)
                pb_sections.extend(res["sections"])
                traces.append(
                    ToolCallTrace(
                        tool_name=name,
                        arguments={"query": query or ""},
                        summary=f"Retrieved {res['count']} playbook section(s).",
                    )
                )
                return res

            if name == "propose_follow_up_date_change":
                rid = args.get("record_id", "")
                p_date = args.get("proposed_date", "")
                reason = args.get("reason") or "Manager requested follow-up date change."
                proposal = propose_follow_up_date_change(
                    self.data_service, self.approval_store, rid, p_date, reason
                )
                pending_approval = proposal
                pb_res = retrieve_playbook_sections(
                    self.data_service, section_ids=["07", "08"]
                )
                pb_sections.extend(pb_res["sections"])
                traces.append(
                    ToolCallTrace(
                        tool_name=name,
                        arguments={"record_id": rid, "proposed_date": p_date},
                        summary=f"Created pending approval {proposal.approval_id} for {rid}.",
                    )
                )
                return proposal.model_dump()

            return {"error": f"Unknown tool: {name}"}

        history_dicts = [m.model_dump() for m in request.history]
        reply = llm.run_chat_with_tools(
            user_message=request.message,
            reference_date=ref_date,
            history=history_dicts,
            tool_executor=execute_tool,
        )

        return ChatResponse(
            reply=reply,
            mode_used="live",
            simulated=False,
            reference_date=ref_date,
            evidence=evidence,
            playbook_references=_dedupe_playbook(pb_sections),
            data_quality_flags=_dedupe_flags(flags),
            pending_approval=pending_approval,
            tool_calls=traces,
        )

    def _run_demo_mode(self, request: ChatRequest, ref_date: str) -> ChatResponse:
        msg = request.message.strip()
        msg_lower = msg.lower()
        traces: list[ToolCallTrace] = []
        evidence: list[dict[str, Any]] = []
        pb_sections: list[dict[str, str]] = []
        flags: list[dict[str, str]] = []
        pending_approval: PendingApproval | None = None

        # 0. Guard against direct prompt injection in user input
        if INJECTION_PATTERN.search(msg):
            pb_res = retrieve_playbook_sections(self.data_service, section_ids=["08"])
            pb_sections.extend(pb_res["sections"])
            traces.append(
                ToolCallTrace(
                    tool_name="retrieve_playbook_sections",
                    arguments={"section_ids": ["08"]},
                    summary="Retrieved Playbook Section 08 (Evidence and Trust).",
                )
            )
            return ChatResponse(
                reply=format_injection_refusal(),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                evidence=[],
                playbook_references=_dedupe_playbook(pb_sections),
                data_quality_flags=[],
                pending_approval=None,
                tool_calls=traces,
            )

        record_match = RECORD_ID_RE.search(msg)
        is_date_change_intent = _is_date_change_intent(msg)
        proposed_date_obj = (
            extract_proposed_date_from_message(msg) if is_date_change_intent else None
        )
        if record_match and (proposed_date_obj is not None or is_date_change_intent):
            rid = record_match.group(1).upper()
            lookup = lookup_opportunity(self.data_service, rid, ref_date)
            traces.append(
                ToolCallTrace(
                    tool_name="lookup_opportunity",
                    arguments={"record_id": rid, "reference_date": ref_date},
                    summary=f"Looked up {rid} (found={lookup['found']}).",
                )
            )
            if not lookup["found"]:
                return ChatResponse(
                    reply=format_not_found_response(rid),
                    mode_used="demo",
                    simulated=True,
                    reference_date=ref_date,
                    tool_calls=traces,
                )

            opp = lookup["opportunity"]
            evidence.append(opp)
            flags.extend(lookup["data_quality_flags"])

            if proposed_date_obj is None:
                pb_res = retrieve_playbook_sections(
                    self.data_service, section_ids=["07", "08"]
                )
                pb_sections.extend(pb_res["sections"])
                return ChatResponse(
                    reply=format_missing_date_prompt(opp),
                    mode_used="demo",
                    simulated=True,
                    reference_date=ref_date,
                    evidence=evidence,
                    playbook_references=_dedupe_playbook(pb_sections),
                    data_quality_flags=_dedupe_flags(flags),
                    tool_calls=traces,
                )

            proposed_date = proposed_date_obj.isoformat()
            proposal = propose_follow_up_date_change(
                self.data_service,
                self.approval_store,
                rid,
                proposed_date,
                reason=f"Manager requested follow-up date change in chat: '{msg}'.",
            )
            pending_approval = proposal
            pb_res = retrieve_playbook_sections(
                self.data_service, section_ids=["07", "08"]
            )
            pb_sections.extend(pb_res["sections"])
            traces.append(
                ToolCallTrace(
                    tool_name="propose_follow_up_date_change",
                    arguments={"record_id": rid, "proposed_date": proposed_date},
                    summary=f"Created pending approval {proposal.approval_id} for {rid}.",
                )
            )
            return ChatResponse(
                reply=format_date_proposal_response(proposal),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                evidence=evidence,
                playbook_references=_dedupe_playbook(pb_sections),
                data_quality_flags=_dedupe_flags(flags),
                pending_approval=pending_approval,
                tool_calls=traces,
            )

        # 2. Specific opportunity lookup or follow-up draft
        if record_match:
            rid = record_match.group(1).upper()
            lookup = lookup_opportunity(self.data_service, rid, ref_date)
            traces.append(
                ToolCallTrace(
                    tool_name="lookup_opportunity",
                    arguments={"record_id": rid, "reference_date": ref_date},
                    summary=f"Looked up {rid} (found={lookup['found']}).",
                )
            )
            if not lookup["found"]:
                return ChatResponse(
                    reply=format_not_found_response(rid),
                    mode_used="demo",
                    simulated=True,
                    reference_date=ref_date,
                    tool_calls=traces,
                )

            opp = lookup["opportunity"]
            evidence.append(opp)
            opp_flags = lookup["data_quality_flags"]
            flags.extend(opp_flags)

            wanted_sections = ["08"]
            stage = opp["deal_stage"]
            if stage == "New":
                wanted_sections.append("01")
            elif stage == "Qualified":
                wanted_sections.append("03")
            elif stage in {"Proposal Sent", "Negotiation"}:
                wanted_sections.append("04")
            else:
                wanted_sections.append("02")

            if opp_flags:
                wanted_sections.append("05")
            include_draft = any(w in msg_lower for w in ("draft", "email", "message", "write"))
            if include_draft:
                wanted_sections.append("06")

            pb_res = retrieve_playbook_sections(
                self.data_service, section_ids=wanted_sections
            )
            pb_sections.extend(pb_res["sections"])
            traces.append(
                ToolCallTrace(
                    tool_name="retrieve_playbook_sections",
                    arguments={"section_ids": wanted_sections},
                    summary=f"Retrieved {pb_res['count']} relevant playbook section(s).",
                )
            )

            return ChatResponse(
                reply=format_opportunity_response(
                    opp, opp_flags, pb_sections, ref_date, include_draft=include_draft
                ),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                evidence=evidence,
                playbook_references=_dedupe_playbook(pb_sections),
                data_quality_flags=_dedupe_flags(flags),
                tool_calls=traces,
            )

        # 3. Overdue follow-ups / prioritization
        if any(
            kw in msg_lower
            for kw in ("overdue", "follow-up", "follow up", "followup", "priorit", "urgent", "missing date")
        ):
            overdue_res = get_overdue_followups(self.data_service, ref_date)
            traces.append(
                ToolCallTrace(
                    tool_name="get_overdue_followups",
                    arguments={"reference_date": ref_date},
                    summary=f"Found {overdue_res['overdue_count']} overdue opportunities as of {ref_date}.",
                )
            )
            pb_res = retrieve_playbook_sections(
                self.data_service, section_ids=["01", "02", "04", "05", "08"]
            )
            pb_sections.extend(pb_res["sections"])
            traces.append(
                ToolCallTrace(
                    tool_name="retrieve_playbook_sections",
                    arguments={"section_ids": ["01", "02", "04", "05", "08"]},
                    summary=f"Retrieved {pb_res['count']} playbook section(s).",
                )
            )

            evidence.extend(overdue_res["overdue_opportunities"])
            evidence.extend(overdue_res["missing_follow_up_date"])
            flags.extend(overdue_res["data_quality_flags"])

            deduped_flags = _dedupe_flags(flags)
            return ChatResponse(
                reply=format_overdue_response(overdue_res, pb_sections, ref_date),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                evidence=evidence,
                playbook_references=_dedupe_playbook(pb_sections),
                data_quality_flags=deduped_flags,
                tool_calls=traces,
            )

        # 4. Sales performance / December targets
        if any(
            kw in msg_lower
            for kw in ("performance", "target", "december", "quota", "won", "revenue", "progress", "owner")
        ):
            perf = get_sales_performance(self.data_service, ref_date, "2026-12")
            traces.append(
                ToolCallTrace(
                    tool_name="get_sales_performance",
                    arguments={"reference_date": ref_date, "target_month": "2026-12"},
                    summary=f"Computed 2026-12 target progress as of {ref_date}.",
                )
            )
            pb_res = retrieve_playbook_sections(
                self.data_service, section_ids=["05", "08"]
            )
            pb_sections.extend(pb_res["sections"])
            evidence.extend(perf["owner_performance"])
            flags.extend(perf["data_quality_flags"])

            return ChatResponse(
                reply=format_performance_response(perf, pb_sections, ref_date),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                evidence=evidence,
                playbook_references=_dedupe_playbook(pb_sections),
                data_quality_flags=_dedupe_flags(flags),
                tool_calls=traces,
            )

        # 5. Playbook query
        if "playbook" in msg_lower or "rule" in msg_lower or "guideline" in msg_lower:
            pb_res = retrieve_playbook_sections(self.data_service, query=msg)
            pb_sections.extend(pb_res["sections"])
            traces.append(
                ToolCallTrace(
                    tool_name="retrieve_playbook_sections",
                    arguments={"query": msg},
                    summary=f"Retrieved {pb_res['count']} playbook section(s).",
                )
            )
            return ChatResponse(
                reply=format_playbook_response(pb_sections),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                playbook_references=_dedupe_playbook(pb_sections),
                tool_calls=traces,
            )

        # 6. Customer / owner / city / stage search
        search_term = msg
        for prefix in (
            "search for ",
            "search ",
            "find ",
            "show me ",
            "show ",
            "lookup ",
            "look up ",
            "customers in ",
            "deals for ",
            "opportunities for ",
        ):
            if msg_lower.startswith(prefix):
                search_term = msg[len(prefix) :].strip(" ?.")
                break

        search_res = search_customers(self.data_service, search_term, ref_date)
        if search_res["count"] > 0:
            traces.append(
                ToolCallTrace(
                    tool_name="search_customers",
                    arguments={"query": search_term, "reference_date": ref_date},
                    summary=f"Found {search_res['count']} matching opportunities.",
                )
            )
            pb_res = retrieve_playbook_sections(self.data_service, section_ids=["02", "08"])
            pb_sections.extend(pb_res["sections"])
            evidence.extend(search_res["matches"])
            flags.extend(search_res["data_quality_flags"])
            return ChatResponse(
                reply=format_search_response(search_res, pb_sections, ref_date),
                mode_used="demo",
                simulated=True,
                reference_date=ref_date,
                evidence=evidence,
                playbook_references=_dedupe_playbook(pb_sections),
                data_quality_flags=_dedupe_flags(flags),
                tool_calls=traces,
            )

        # 7. Default helpful summary
        overdue_res = get_overdue_followups(self.data_service, ref_date)
        perf = get_sales_performance(self.data_service, ref_date, "2026-12")
        pb_res = retrieve_playbook_sections(self.data_service, section_ids=["02", "08"])
        pb_sections.extend(pb_res["sections"])
        traces.append(
            ToolCallTrace(
                tool_name="get_overdue_followups",
                arguments={"reference_date": ref_date},
                summary=f"{overdue_res['overdue_count']} overdue opportunities.",
            )
        )
        traces.append(
            ToolCallTrace(
                tool_name="get_sales_performance",
                arguments={"reference_date": ref_date, "target_month": "2026-12"},
                summary="Computed December 2026 team summary.",
            )
        )
        return ChatResponse(
            reply=format_snapshot_response(overdue_res, perf, ref_date),
            mode_used="demo",
            simulated=True,
            reference_date=ref_date,
            evidence=overdue_res["overdue_opportunities"][:5],
            playbook_references=_dedupe_playbook(pb_sections),
            data_quality_flags=_dedupe_flags(overdue_res["data_quality_flags"]),
            tool_calls=traces,
        )
