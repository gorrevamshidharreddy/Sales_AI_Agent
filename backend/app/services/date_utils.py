from __future__ import annotations

import re
from datetime import date, datetime

# Matches:
# 1. YYYY-MM-DD or YYYY/MM/DD
# 2. DD Month YYYY or Dth Month YYYY (e.g. "5 December 2026", "11th Dec 2026", "5-Dec-2026")
# 3. Month DD, YYYY or Month Dth YYYY (e.g. "December 5, 2026", "Dec 5th 2026")
# 4. DD/MM/YYYY or DD-MM-YYYY
DATE_CANDIDATE_RE = re.compile(
    r"\b("
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|\d{1,2}(?:st|nd|rd|th)?[\s\-]+(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[\s,\-]+\d{4}"
    r"|(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[\s\-]+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+|\-)\d{4}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{4}"
    r")\b",
    re.IGNORECASE,
)

ORDINAL_SUFFIX_RE = re.compile(r"(\d{1,2})(?:st|nd|rd|th)\b", re.IGNORECASE)

_STRPTIME_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d %B %Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d-%b-%Y",
    "%B %d %Y",
    "%b %d %Y",
    "%B-%d-%Y",
    "%b-%d-%Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%m-%d-%Y",
)


def parse_flexible_date(text: str) -> date | None:
    """Parse a single date string across ISO, natural-language, and numeric formats."""
    if not text or not text.strip():
        return None
    cleaned = ORDINAL_SUFFIX_RE.sub(r"\1", text.strip())
    cleaned = re.sub(r"\s+", " ", cleaned.replace(",", " ")).strip()
    # Normalize "Sept" to "Sep" for Python's %b
    cleaned = re.sub(r"\bSept\b", "Sep", cleaned, flags=re.IGNORECASE)

    for fmt in _STRPTIME_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def extract_dates_with_positions(text: str) -> list[tuple[date, int, int]]:
    """Return all valid dates found in text along with their character spans."""
    results: list[tuple[date, int, int]] = []
    for match in DATE_CANDIDATE_RE.finditer(text):
        parsed = parse_flexible_date(match.group(1))
        if parsed is not None:
            results.append((parsed, match.start(), match.end()))
    return results


def extract_reference_date_from_message(
    message: str,
    is_date_change_intent: bool = False,
) -> date | None:
    """Extract a reference date from natural language without confusing it with a target follow-up date."""
    candidates = extract_dates_with_positions(message)
    if not candidates:
        return None

    if not is_date_change_intent:
        return candidates[0][0]

    # When proposing a follow-up date change (e.g. "change D-1002 to 2026-12-18"),
    # only treat a date as a reference date if preceded by a reference-date cue.
    ref_cue_re = re.compile(
        r"(?:as of|reference date(?:\s+is)?|on|for)\s*$",
        re.IGNORECASE,
    )
    for parsed, start, _ in candidates:
        prefix = message[max(0, start - 25) : start]
        if ref_cue_re.search(prefix) and not re.search(r"\bto\s*$", prefix, re.IGNORECASE):
            return parsed
    return None


def extract_proposed_date_from_message(message: str) -> date | None:
    """Extract the target proposed date from a follow-up date change request."""
    candidates = extract_dates_with_positions(message)
    if not candidates:
        return None
    # Prefer a date preceded by "to" (e.g., "reschedule D-1002 to 18 December 2026")
    for parsed, start, _ in candidates:
        prefix = message[max(0, start - 10) : start]
        if re.search(r"\bto\s*$", prefix, re.IGNORECASE):
            return parsed
    return candidates[-1][0]
