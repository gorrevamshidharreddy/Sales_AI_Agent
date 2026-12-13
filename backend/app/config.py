from __future__ import annotations

import os
from pathlib import Path
from dataclasses import dataclass
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BACKEND_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)


@dataclass(frozen=True)
class Settings:
    ai_mode: str = os.getenv("AI_MODE", "demo").strip().lower()
    llm_api_key: str = os.getenv("LLM_API_KEY", "").strip()
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()
    default_reference_date: str = os.getenv("DEFAULT_REFERENCE_DATE", "2026-12-11").strip()
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    )
    data_dir: Path = BACKEND_DIR / "data"
    sales_csv_path: Path = BACKEND_DIR / "data" / "sales_records.csv"
    data_dictionary_path: Path = BACKEND_DIR / "data" / "data_dictionary.txt"
    playbook_path: Path = BACKEND_DIR / "data" / "sales_playbook.txt"

    @property
    def is_live_configured(self) -> bool:
        return bool(self.llm_api_key)


def get_settings() -> Settings:
    """Return fresh settings reading current environment variables."""
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=False)
    return Settings(
        ai_mode=os.getenv("AI_MODE", "demo").strip().lower(),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip(),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip(),
        default_reference_date=os.getenv("DEFAULT_REFERENCE_DATE", "2026-12-11").strip(),
        cors_origins=tuple(
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if origin.strip()
        ),
    )
