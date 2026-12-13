from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.agent import SalesAgent
from app.config import get_settings
from app.schemas.models import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ChatRequest,
    ChatResponse,
)
from app.services.data_service import CLOSED_STAGES, DataService, parse_iso_date
from app.tools.update_tools import ApprovalStore, resolve_follow_up_approval

settings = get_settings()

app = FastAPI(
    title="Infinitology AI — Sales Operations Agent",
    version="1.0.0",
    description="Sales Operations AI Agent with Pandas analytics, Playbook grounding, and approval-gated updates.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

data_service = DataService()
approval_store = ApprovalStore()
sales_agent = SalesAgent(data_service=data_service, approval_store=approval_store)


@app.get("/api/health")
def health() -> dict[str, object]:
    current_settings = get_settings()
    return {
        "status": "ok",
        "default_reference_date": current_settings.default_reference_date,
        "ai_mode": current_settings.ai_mode,
        "live_configured": current_settings.is_live_configured,
        "llm_model": current_settings.llm_model,
        "record_count": len(data_service.df),
    }


@app.get("/api/opportunities")
def list_opportunities(
    reference_date: str | None = Query(default=None),
) -> dict[str, object]:
    effective_ref = (reference_date or get_settings().default_reference_date).strip()
    ref_date = parse_iso_date(effective_ref)
    if ref_date is None:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid reference_date '{effective_ref}'. Expected YYYY-MM-DD.",
        )

    records = []
    for _, raw_row in data_service.df.iterrows():
        row = data_service.row_to_dict(raw_row)
        next_date = parse_iso_date(row.get("next_follow_up_date"))
        is_open = row["deal_stage"] not in CLOSED_STAGES
        is_overdue = bool(is_open and next_date is not None and next_date < ref_date)
        row["is_open"] = is_open
        row["is_overdue"] = is_overdue
        row["days_overdue"] = (ref_date - next_date).days if is_overdue and next_date else 0
        row["flags"] = data_service.inspect_record_flags(row)
        records.append(row)

    return {
        "reference_date": ref_date.isoformat(),
        "count": len(records),
        "opportunities": records,
    }


@app.get("/api/playbook")
def get_playbook() -> dict[str, object]:
    return {
        "count": len(data_service.playbook_sections),
        "sections": data_service.playbook_sections,
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    try:
        return sales_agent.handle_chat(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent error: {exc}") from exc


@app.post("/api/approvals", response_model=ApprovalDecisionResponse)
def decide_approval(request: ApprovalDecisionRequest) -> ApprovalDecisionResponse:
    try:
        return resolve_follow_up_approval(
            data_service=data_service,
            approval_store=approval_store,
            approval_id=request.approval_id,
            decision=request.decision,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/reset")
def reset_data() -> dict[str, str]:
    data_service.reload()
    return {"status": "reset", "message": "Reloaded original sales_records.csv into memory."}
