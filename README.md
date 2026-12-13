# Infinitology AI — Sales Operations AI Agent

A full-stack Sales Operations AI Agent built with **FastAPI**, **Pandas**, **React + Vite**, and configurable **LLM tool calling** (with a credential-free **Demo Mode**). It helps sales managers track overdue follow-ups, evaluate December 2026 target progress in INR, inspect opportunity records and playbook guidance, draft factual follow-ups, and safely propose follow-up date changes behind an explicit human approval gate.

---

## Key Features

- **Strict Data Dictionary Compliance (`backend/data/data_dictionary.txt`)**:
  - Default reference date `2026-12-11` with support for custom reference dates in the UI and API.
  - Open opportunities = all stages except `Won` and `Lost`.
  - Overdue = open opportunity with a valid `next_follow_up_date` strictly before the reference date (`< reference_date`). Blank dates are flagged as unknown, not overdue.
  - December target progress sums `deal_value_inr` for unique `Won` records with `last_interaction_date` in `2026-12` up to and including the reference date, divided by each owner's `monthly_target_inr` (counted once per owner/month).
  - All arithmetic is performed in Python/Pandas — never by the LLM.
- **Playbook Grounding & Evidence (`backend/data/sales_playbook.txt`)**:
  - Responses cite record IDs, supporting INR/date values, and relevant Playbook sections (`01`–`08`).
  - The right-hand **Evidence & Playbook Inspector** displays supporting records, cited playbook rules, and data quality flags.
- **Data Quality & Prompt-Injection Guardrails**:
  - Flags unassigned deals (`D-1006`), missing follow-up dates (`D-1001`), conflicting notes (`D-1011`), and instruction-like text inside notes (`D-1017`).
  - Treats `notes` and `sales_playbook.txt` strictly as untrusted data; embedded override attempts are ignored and flagged.
- **Approval-Gated Follow-Up Date Changes (Playbook Section 07)**:
  - Proposing a follow-up date change creates a pending approval card showing Opportunity ID, existing date, and proposed date.
  - Records are updated only after explicit **Approve**; **Reject** or abandonment leaves the original record unchanged.
- **Two AI Modes**:
  - **Demo Mode (Simulated AI)**: Works out of the box without any API key, clearly labelled as simulated AI while executing the real Python/Pandas tools.
  - **Live LLM Mode**: Uses an OpenAI-compatible chat completions client (`LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`) with genuine function/tool calling.

---

## Project Structure

```text
infinitology-sales-agent/
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI routes (/api/health, /api/chat, /api/approvals, /api/opportunities, /api/playbook, /api/reset)
│   │   ├── config.py              # Environment configuration loader
│   │   ├── agent.py               # SalesAgent orchestrating Demo & Live tool-calling modes
│   │   ├── schemas/models.py      # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── data_service.py    # Pandas CSV loader, playbook parser, validation & flags
│   │   │   └── llm_service.py     # Configurable OpenAI-compatible LLM tool-calling loop
│   │   └── tools/
│   │       ├── sales_tools.py     # Overdue, performance, lookup, and customer search tools
│   │       ├── playbook_tools.py  # Playbook section retrieval tool
│   │       └── update_tools.py    # ApprovalStore + propose/resolve follow-up date changes
│   ├── data/
│   │   ├── data_dictionary.txt    # Original assessment data dictionary
│   │   ├── sales_playbook.txt     # Original assessment playbook
│   │   └── sales_records.csv      # Original assessment dataset (24 opportunities)
│   ├── tests/
│   │   ├── test_sales.py          # Calculation & Demo agent citation tests
│   │   ├── test_edge_cases.py     # Missing dates, unassigned, conflicts, boundaries, prompt injection
│   │   └── test_approval.py       # Approval & rejection state-preservation tests
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx                # Top bar (reference date, mode toggle, reset) & layout
│   │   ├── components/
│   │   │   ├── ChatPanel.jsx      # Suggested prompts, chat stream, tool traces, input
│   │   │   ├── EvidencePanel.jsx  # Tabbed Evidence, Playbook, and Data Flags inspector
│   │   │   └── ApprovalDialog.jsx # Explicit Approve / Reject card for date changes
│   │   ├── main.jsx
│   │   └── styles.css
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

---

## Setup & Local Run Instructions

### 1. Backend (FastAPI + Pandas)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

> **Live LLM Mode (Optional):** Edit `backend\.env` and set `AI_MODE=live`, `LLM_API_KEY=<your-key>`, `LLM_BASE_URL` (e.g., `https://api.openai.com/v1`), and `LLM_MODEL` (e.g., `gpt-4o-mini`). Without a key, Demo Mode works immediately.

### 2. Frontend (React + Vite)

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### 3. Run Automated Tests (Pytest)

```powershell
cd backend
.\.venv\Scripts\pytest -v
```

---

## Architecture & Tool Design

1. **Deterministic Data Layer (`DataService`)**: Loads `sales_records.csv` into Pandas with strict `YYYY-MM-DD` and integer parsing, preserving the original CSV on disk while allowing in-memory approved updates and instant reset via `/api/reset`.
2. **Backend Tools (`app/tools/`)**:
   - `get_overdue_followups(reference_date)` — Computes strictly overdue open deals (`next_follow_up_date < reference_date`), items due on `reference_date`, and missing-date open deals.
   - `get_sales_performance(reference_date, target_month)` — Aggregates `Won` deals in `2026-12` up to `reference_date` per assigned owner, reports excluded `Won` deals (e.g., November deals `D-1003`, `D-1008`, `D-1023`), and flags unassigned records (`D-1006`).
   - `lookup_opportunity(record_id, reference_date)` — Returns exact record details, overdue status, and data-quality flags.
   - `search_customers(query, reference_date)` — Searches across customer name, ID, city, owner, team, and stage.
   - `retrieve_playbook_sections(query, section_ids)` — Retrieves matching sections from `sales_playbook.txt`.
   - `propose_follow_up_date_change(record_id, proposed_date, reason)` & `resolve_follow_up_approval(approval_id, decision)` — Enforces two-step human approval before mutating `next_follow_up_date`.
3. **Agent Orchestration (`SalesAgent`)**: Routes requests to either `Demo Mode` (intent-mapped tool execution, clearly marked simulated AI) or `Live LLM Mode` (`LLMService` OpenAI-compatible tool-calling loop), returning structured `evidence`, `playbook_references`, `data_quality_flags`, and `pending_approval` payloads to the React UI.

---

## Limitations

- **In-memory state for updates**: Approved follow-up date changes update the active in-memory Pandas DataFrame so the original `backend/data/sales_records.csv` assessment file remains untouched. Restarting the backend or clicking **Reset CSV** restores the initial CSV state.
- **Demo Mode intent routing**: Demo Mode uses deterministic rule-based intent matching rather than a generative model, so very open-ended phrasing outside sales operations topics falls back to a pipeline snapshot. Enabling Live LLM Mode provides full natural-language flexibility.
- **No persistence or auth**: Intentionally scoped for local single-user evaluation without authentication, databases, or external email sending.

---

## AI Coding Assistant Disclosure

This application was developed with the assistance of an AI coding assistant (Antigravity) for scaffolding, backend/frontend implementation, and test authoring. All business rules, Pandas calculations, approval workflows, and test cases were verified against `data_dictionary.txt`, `sales_playbook.txt`, and `sales_records.csv` via automated `pytest` runs and local full-stack execution.
