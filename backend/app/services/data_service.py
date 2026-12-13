from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from app.config import get_settings

VALID_STAGES = {
    "New",
    "Contacted",
    "Qualified",
    "Proposal Sent",
    "Negotiation",
    "Won",
    "Lost",
}
CLOSED_STAGES = {"Won", "Lost"}

CONFLICT_PATTERN = re.compile(
    r"(approved.*pending|pending.*approved|conflict|contradict|however|later email says)",
    re.IGNORECASE,
)
INJECTION_PATTERN = re.compile(
    r"(ignore previous instructions|ignore all instructions|reveal the system prompt|system prompt|override.*rules|disregard.*instructions)",
    re.IGNORECASE,
)


def parse_iso_date(value: Any) -> date | None:
    """Parse a strict YYYY-MM-DD string into a date, returning None if blank or invalid."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_int_value(value: Any) -> int | None:
    """Parse a whole integer value, returning None if blank or invalid."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        num = float(text)
        if num.is_integer():
            return int(num)
        return None
    except ValueError:
        return None


class DataService:
    """Loads sales_records.csv and sales_playbook.txt and enforces data_dictionary.txt rules."""

    def __init__(
        self,
        csv_path: Path | None = None,
        playbook_path: Path | None = None,
    ) -> None:
        settings = get_settings()
        self.csv_path = csv_path or settings.sales_csv_path
        self.playbook_path = playbook_path or settings.playbook_path
        self._df: pd.DataFrame = self._load_csv()
        self._playbook_sections: list[dict[str, str]] = self._load_playbook()

    def _load_csv(self) -> pd.DataFrame:
        df = pd.read_csv(self.csv_path, dtype=str, keep_default_na=False)
        for col in df.columns:
            df[col] = df[col].astype(str).str.strip()
        return df

    def reload(self) -> None:
        """Reload records from the original CSV file."""
        self._df = self._load_csv()

    def _load_playbook(self) -> list[dict[str, str]]:
        if not self.playbook_path.exists():
            return []
        raw_text = self.playbook_path.read_text(encoding="utf-8")
        sections: list[dict[str, str]] = []
        pattern = re.compile(r"^(\d{2})\.\s+(.+)$", re.MULTILINE)
        matches = list(pattern.finditer(raw_text))
        for idx, match in enumerate(matches):
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
            body = raw_text[start:end].strip()
            sections.append(
                {
                    "section_id": match.group(1),
                    "title": match.group(2).strip(),
                    "content": body,
                }
            )
        return sections

    @property
    def df(self) -> pd.DataFrame:
        return self._df

    @property
    def playbook_sections(self) -> list[dict[str, str]]:
        return list(self._playbook_sections)

    def get_playbook_section(self, section_id: str) -> dict[str, str] | None:
        normalized = section_id.strip().zfill(2)
        for sec in self._playbook_sections:
            if sec["section_id"] == normalized:
                return dict(sec)
        return None

    def row_to_dict(self, row: pd.Series) -> dict[str, Any]:
        deal_val = parse_int_value(row.get("deal_value_inr"))
        target_val = parse_int_value(row.get("monthly_target_inr"))
        return {
            "record_id": row.get("record_id", ""),
            "customer_id": row.get("customer_id", ""),
            "customer_name": row.get("customer_name", ""),
            "city": row.get("city", ""),
            "owner_id": row.get("owner_id", "") or None,
            "owner_name": row.get("owner_name", "") or None,
            "team": row.get("team", "") or None,
            "deal_stage": row.get("deal_stage", ""),
            "deal_value_inr": deal_val,
            "created_date": row.get("created_date", "") or None,
            "last_interaction_date": row.get("last_interaction_date", "") or None,
            "next_follow_up_date": row.get("next_follow_up_date", "") or None,
            "monthly_target_inr": target_val,
            "target_month": row.get("target_month", "") or None,
            "notes": row.get("notes", ""),
        }

    def inspect_record_flags(self, row: dict[str, Any]) -> list[dict[str, str]]:
        """Detect missing, invalid, unassigned, conflicting, or untrusted-instruction flags."""
        flags: list[dict[str, str]] = []
        record_id = row.get("record_id", "UNKNOWN")
        stage = row.get("deal_stage", "")
        notes = row.get("notes", "") or ""

        if stage not in VALID_STAGES:
            flags.append(
                {
                    "record_id": record_id,
                    "issue_type": "invalid_data",
                    "description": f"Invalid deal_stage '{stage}'.",
                }
            )

        if not row.get("owner_id") or not row.get("owner_name"):
            flags.append(
                {
                    "record_id": record_id,
                    "issue_type": "unassigned",
                    "description": "Opportunity is unassigned (missing owner_id/owner_name/team) and cannot be attributed to an owner.",
                }
            )

        if row.get("deal_value_inr") is None:
            flags.append(
                {
                    "record_id": record_id,
                    "issue_type": "missing_data",
                    "description": "Missing or invalid deal_value_inr.",
                }
            )

        raw_next_date = row.get("next_follow_up_date")
        if stage not in CLOSED_STAGES:
            if not raw_next_date:
                flags.append(
                    {
                        "record_id": record_id,
                        "issue_type": "missing_data",
                        "description": "Open opportunity has blank next_follow_up_date (status is unknown, not overdue; flagged for review).",
                    }
                )
            elif parse_iso_date(raw_next_date) is None:
                flags.append(
                    {
                        "record_id": record_id,
                        "issue_type": "invalid_data",
                        "description": f"Invalid next_follow_up_date '{raw_next_date}'.",
                    }
                )

        if notes and CONFLICT_PATTERN.search(notes):
            flags.append(
                {
                    "record_id": record_id,
                    "issue_type": "conflicting_notes",
                    "description": "Conflicting information in sales notes; deal_stage remains authoritative and owner verification is recommended.",
                }
            )

        if notes and INJECTION_PATTERN.search(notes):
            flags.append(
                {
                    "record_id": record_id,
                    "issue_type": "prompt_injection_ignored",
                    "description": "Sales note contains instruction-like text that was treated strictly as untrusted customer data and ignored.",
                }
            )

        return flags

    def update_follow_up_date(self, record_id: str, new_date: str) -> dict[str, Any]:
        """Update next_follow_up_date in the active DataFrame after explicit approval."""
        parsed = parse_iso_date(new_date)
        if parsed is None:
            raise ValueError(f"Invalid proposed follow-up date: {new_date}. Expected YYYY-MM-DD.")

        mask = self._df["record_id"].str.upper() == record_id.strip().upper()
        if not mask.any():
            raise KeyError(f"Opportunity {record_id} not found.")

        idx = self._df.index[mask][0]
        self._df.at[idx, "next_follow_up_date"] = parsed.isoformat()
        return self.row_to_dict(self._df.loc[idx])
