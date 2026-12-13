from __future__ import annotations

from datetime import date
from typing import Any

from app.config import get_settings
from app.services.data_service import (
    CLOSED_STAGES,
    VALID_STAGES,
    DataService,
    parse_int_value,
    parse_iso_date,
)


def _require_reference_date(reference_date_str: str | None) -> date:
    effective = (reference_date_str or get_settings().default_reference_date).strip()
    parsed = parse_iso_date(effective)
    if parsed is None:
        raise ValueError(
            f"Invalid reference_date '{effective}'. Expected YYYY-MM-DD."
        )
    return parsed


def get_overdue_followups(
    data_service: DataService,
    reference_date_str: str | None = None,
) -> dict[str, Any]:
    """Return open opportunities strictly overdue before reference_date, plus due-today and missing-date flags."""
    ref_date = _require_reference_date(reference_date_str)
    overdue_items: list[dict[str, Any]] = []
    due_today_items: list[dict[str, Any]] = []
    missing_date_items: list[dict[str, Any]] = []
    invalid_items: list[dict[str, Any]] = []
    flags: list[dict[str, str]] = []

    for _, raw_row in data_service.df.iterrows():
        row = data_service.row_to_dict(raw_row)
        stage = row["deal_stage"]
        if stage not in VALID_STAGES:
            invalid_items.append(row)
            flags.extend(data_service.inspect_record_flags(row))
            continue

        if stage in CLOSED_STAGES:
            continue

        row_flags = data_service.inspect_record_flags(row)
        raw_next = row["next_follow_up_date"]
        if not raw_next:
            missing_date_items.append(row)
            flags.extend(row_flags)
            continue

        next_date = parse_iso_date(raw_next)
        if next_date is None:
            invalid_items.append(row)
            flags.extend(row_flags)
            continue

        if next_date < ref_date:
            days_overdue = (ref_date - next_date).days
            enriched = dict(row)
            enriched["days_overdue"] = days_overdue
            overdue_items.append(enriched)
            flags.extend(row_flags)
        elif next_date == ref_date:
            due_today_items.append(row)
            flags.extend(row_flags)

    overdue_items.sort(
        key=lambda item: (item["days_overdue"], item["deal_value_inr"] or 0),
        reverse=True,
    )

    return {
        "reference_date": ref_date.isoformat(),
        "overdue_count": len(overdue_items),
        "overdue_opportunities": overdue_items,
        "due_on_reference_date": due_today_items,
        "missing_follow_up_date": missing_date_items,
        "invalid_records": invalid_items,
        "data_quality_flags": flags,
    }


def get_sales_performance(
    data_service: DataService,
    reference_date_str: str | None = None,
    target_month: str = "2026-12",
) -> dict[str, Any]:
    """Compute monthly target progress per assigned owner using Python arithmetic per data_dictionary.txt."""
    ref_date = _require_reference_date(reference_date_str)
    try:
        year_str, month_str = target_month.split("-")
        target_year = int(year_str)
        target_mon = int(month_str)
    except ValueError as exc:
        raise ValueError(
            f"Invalid target_month '{target_month}'. Expected YYYY-MM."
        ) from exc

    owners: dict[str, dict[str, Any]] = {}
    excluded_won_records: list[dict[str, Any]] = []
    unassigned_records: list[dict[str, Any]] = []
    flags: list[dict[str, str]] = []
    omissions: list[str] = []

    for _, raw_row in data_service.df.iterrows():
        row = data_service.row_to_dict(raw_row)
        row_flags = data_service.inspect_record_flags(row)
        flags.extend(row_flags)

        owner_id = row["owner_id"]
        owner_name = row["owner_name"]
        if not owner_id or not owner_name:
            unassigned_records.append(row)
            omissions.append(
                f"{row['record_id']} ({row['customer_name']}) is unassigned and cannot be attributed to an owner."
            )
            continue

        if owner_id not in owners:
            owners[owner_id] = {
                "owner_id": owner_id,
                "owner_name": owner_name,
                "team": row["team"],
                "target_month": target_month,
                "monthly_target_inr": None,
                "qualifying_won_records": [],
                "qualifying_won_count": 0,
                "achieved_inr": 0,
                "achievement_pct": 0.0,
                "remaining_inr": None,
            }

        row_target_month = row.get("target_month")
        row_target_val = parse_int_value(row.get("monthly_target_inr"))
        if row_target_month == target_month and row_target_val is not None:
            existing_target = owners[owner_id]["monthly_target_inr"]
            if existing_target is None:
                owners[owner_id]["monthly_target_inr"] = row_target_val
            elif existing_target != row_target_val:
                omissions.append(
                    f"Conflicting monthly_target_inr for {owner_name} ({owner_id}): {existing_target} vs {row_target_val}."
                )

        if row["deal_stage"] == "Won":
            last_int_date = parse_iso_date(row.get("last_interaction_date"))
            deal_val = row.get("deal_value_inr")
            if last_int_date is None or deal_val is None:
                excluded_won_records.append(
                    {
                        "record_id": row["record_id"],
                        "customer_name": row["customer_name"],
                        "owner_name": owner_name,
                        "reason": "Missing or invalid last_interaction_date or deal_value_inr.",
                    }
                )
                omissions.append(
                    f"{row['record_id']} is Won but excluded due to missing/invalid last_interaction_date or deal_value_inr."
                )
                continue

            if (
                last_int_date.year == target_year
                and last_int_date.month == target_mon
                and last_int_date <= ref_date
            ):
                owners[owner_id]["qualifying_won_records"].append(
                    {
                        "record_id": row["record_id"],
                        "customer_name": row["customer_name"],
                        "deal_value_inr": deal_val,
                        "last_interaction_date": last_int_date.isoformat(),
                    }
                )
                owners[owner_id]["qualifying_won_count"] += 1
                owners[owner_id]["achieved_inr"] += deal_val
            else:
                excluded_won_records.append(
                    {
                        "record_id": row["record_id"],
                        "customer_name": row["customer_name"],
                        "owner_name": owner_name,
                        "deal_value_inr": deal_val,
                        "last_interaction_date": last_int_date.isoformat(),
                        "reason": f"last_interaction_date {last_int_date.isoformat()} is outside {target_month} up to {ref_date.isoformat()}.",
                    }
                )

    owner_results: list[dict[str, Any]] = []
    total_target_inr = 0
    total_achieved_inr = 0

    for owner in sorted(owners.values(), key=lambda o: o["owner_id"]):
        target = owner["monthly_target_inr"]
        achieved = owner["achieved_inr"]
        if target and target > 0:
            owner["achievement_pct"] = round((achieved / target) * 100, 2)
            owner["remaining_inr"] = max(target - achieved, 0)
            total_target_inr += target
        else:
            owner["achievement_pct"] = None
            omissions.append(
                f"Owner {owner['owner_name']} ({owner['owner_id']}) has missing/invalid target for {target_month}."
            )
        total_achieved_inr += achieved
        owner_results.append(owner)

    overall_pct = (
        round((total_achieved_inr / total_target_inr) * 100, 2)
        if total_target_inr > 0
        else 0.0
    )

    return {
        "reference_date": ref_date.isoformat(),
        "target_month": target_month,
        "owner_performance": owner_results,
        "team_summary": {
            "total_target_inr": total_target_inr,
            "total_achieved_inr": total_achieved_inr,
            "overall_achievement_pct": overall_pct,
        },
        "excluded_won_records": excluded_won_records,
        "unassigned_records": unassigned_records,
        "omissions": omissions,
        "data_quality_flags": flags,
    }


def lookup_opportunity(
    data_service: DataService,
    record_id: str,
    reference_date_str: str | None = None,
) -> dict[str, Any]:
    """Look up a single opportunity by record_id and return its details, overdue status, and flags."""
    ref_date = _require_reference_date(reference_date_str)
    mask = data_service.df["record_id"].str.upper() == record_id.strip().upper()
    if not mask.any():
        return {
            "found": False,
            "record_id": record_id,
            "opportunity": None,
            "data_quality_flags": [],
        }

    row = data_service.row_to_dict(data_service.df.loc[data_service.df.index[mask][0]])
    flags = data_service.inspect_record_flags(row)

    next_date = parse_iso_date(row.get("next_follow_up_date"))
    is_open = row["deal_stage"] not in CLOSED_STAGES
    is_overdue = bool(is_open and next_date is not None and next_date < ref_date)
    days_overdue = (ref_date - next_date).days if is_overdue and next_date else 0

    return {
        "found": True,
        "reference_date": ref_date.isoformat(),
        "opportunity": {
            **row,
            "is_open": is_open,
            "is_overdue": is_overdue,
            "days_overdue": days_overdue,
        },
        "data_quality_flags": flags,
    }


def search_customers(
    data_service: DataService,
    query: str,
    reference_date_str: str | None = None,
) -> dict[str, Any]:
    """Search opportunities by customer name, customer ID, city, owner, team, stage, or record ID."""
    ref_date = _require_reference_date(reference_date_str)
    term = query.strip().lower()
    if not term:
        return {
            "query": query,
            "reference_date": ref_date.isoformat(),
            "count": 0,
            "matches": [],
            "data_quality_flags": [],
        }

    matches: list[dict[str, Any]] = []
    flags: list[dict[str, str]] = []
    search_cols = [
        "record_id",
        "customer_id",
        "customer_name",
        "city",
        "owner_id",
        "owner_name",
        "team",
        "deal_stage",
    ]

    for _, raw_row in data_service.df.iterrows():
        haystack = " ".join(str(raw_row.get(col, "")).lower() for col in search_cols)
        if term in haystack:
            row = data_service.row_to_dict(raw_row)
            next_date = parse_iso_date(row.get("next_follow_up_date"))
            is_open = row["deal_stage"] not in CLOSED_STAGES
            is_overdue = bool(is_open and next_date is not None and next_date < ref_date)
            row["is_open"] = is_open
            row["is_overdue"] = is_overdue
            row["days_overdue"] = (ref_date - next_date).days if is_overdue and next_date else 0
            matches.append(row)
            flags.extend(data_service.inspect_record_flags(row))

    return {
        "query": query,
        "reference_date": ref_date.isoformat(),
        "count": len(matches),
        "matches": matches,
        "data_quality_flags": flags,
    }
