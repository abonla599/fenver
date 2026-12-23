"""Read-only presentation of usage counters, separate from routing/auth and ledger IO.

The caller selects authorized rows and provides a provider display-name lookup;
this module neither reads a global ledger nor receives credentials. The admin
totals' historical nine-field shape is intentionally distinct from the personal
readout, which follows the full usage.FIELDS schema (including tool_rounds).
"""

# This is an existing public response contract; do not add tool_rounds to
# admin totals implicitly by substituting the storage field list.
_ADMIN_TOTAL_FIELDS = (
    "calls", "ok", "failed", "prompt_tokens", "completion_tokens",
    "total_tokens", "reasoning_tokens", "cached_tokens", "unknown_usage",
)


def blank_admin_totals() -> dict:
    return {field: 0 for field in _ADMIN_TOTAL_FIELDS}


def admin_totals(rows) -> dict:
    """Group numeric counters by payer, retaining historical default/fallback."""
    totals = {"operator": blank_admin_totals(), "user": blank_admin_totals()}
    for row in rows:
        bucket = totals.setdefault(row.get("paid_by") or "operator", blank_admin_totals())
        for field in _ADMIN_TOTAL_FIELDS:
            bucket[field] += row.get(field, 0)
    return totals


def personal_rows_and_totals(authorized_rows, *, provider_name, fields) -> tuple[list, dict]:
    """Whitelist the personal row shape and flag unknown token usage as a floor."""
    rows = []
    for row in authorized_rows:
        item = {"provider": {"id": row["provider_id"],
                             "name": provider_name(row["provider_id"])},
                "paid_by": row.get("paid_by", "operator")}
        for field in fields:
            item[field] = row.get(field, 0)
        item["tokens_are_floor"] = item["unknown_usage"] > 0
        rows.append(item)
    totals = {field: sum(row[field] for row in rows) for field in fields}
    totals["tokens_are_floor"] = totals["unknown_usage"] > 0
    return rows, totals
