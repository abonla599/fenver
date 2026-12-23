"""Pure readout contracts: payer grouping and owner-scoped row projections."""
from copy import deepcopy

from app.core import usage, usage_readout


def test_admin_totals_preserve_exact_legacy_keys_and_payer_fallback():
    rows = [
        {"calls": 2, "total_tokens": 12, "unknown_usage": 1, "tool_rounds": 99},
        {"paid_by": None, "calls": 3, "total_tokens": 7},
        {"paid_by": "", "failed": 1, "unknown_usage": 2},
        {"paid_by": "user", "calls": 1, "total_tokens": 5},
        {"paid_by": "historic-payer", "calls": 4, "reasoning_tokens": 3},
    ]
    before = deepcopy(rows)
    totals = usage_readout.admin_totals(iter(rows))
    expected_zero = {
        "calls": 0, "ok": 0, "failed": 0, "prompt_tokens": 0,
        "completion_tokens": 0, "total_tokens": 0, "reasoning_tokens": 0,
        "cached_tokens": 0, "unknown_usage": 0,
    }
    assert totals == {
        "operator": {**expected_zero, "calls": 5, "total_tokens": 19,
                     "failed": 1, "unknown_usage": 3},
        "user": {**expected_zero, "calls": 1, "total_tokens": 5},
        "historic-payer": {**expected_zero, "calls": 4, "reasoning_tokens": 3},
    }
    assert rows == before
    empty = usage_readout.admin_totals([])
    empty["operator"]["calls"] = 7
    assert empty["user"] == expected_zero
    assert usage_readout.admin_totals([]) == {
        "operator": expected_zero, "user": expected_zero,
    }


def test_personal_projection_only_whitelists_fields_and_preserves_order():
    source = [
        {"provider_id": "p1", "calls": 2, "tool_rounds": 3,
         "unknown_usage": 1, "api_key": "must-not-leak", "user_id": "internal"},
        {"provider_id": "gone", "paid_by": None, "total_tokens": 10,
         "secret": "internal"},
    ]
    before = deepcopy(source)
    lookups = []

    def name_for(provider_id):
        lookups.append(provider_id)
        return {"p1": "Model A"}.get(provider_id, provider_id)

    rows, totals = usage_readout.personal_rows_and_totals(
        iter(source), provider_name=name_for, fields=usage.FIELDS)
    counters = {field: 0 for field in usage.FIELDS}
    assert rows == [
        {"provider": {"id": "p1", "name": "Model A"}, "paid_by": "operator",
         **counters, "calls": 2, "tool_rounds": 3, "unknown_usage": 1,
         "tokens_are_floor": True},
        {"provider": {"id": "gone", "name": "gone"}, "paid_by": None,
         **counters, "total_tokens": 10, "tokens_are_floor": False},
    ]
    assert totals == {**counters, "calls": 2, "tool_rounds": 3, "unknown_usage": 1,
                      "total_tokens": 10, "tokens_are_floor": True}
    assert lookups == ["p1", "gone"]
    assert source == before


def test_empty_personal_readout_has_full_zero_shape_without_provider_lookup():
    def forbidden(_):
        raise AssertionError("No provider name lookup on an empty readout")

    rows, totals = usage_readout.personal_rows_and_totals(
        [], provider_name=forbidden, fields=usage.FIELDS)
    assert rows == []
    assert totals == {**dict.fromkeys(usage.FIELDS, 0), "tokens_are_floor": False}
