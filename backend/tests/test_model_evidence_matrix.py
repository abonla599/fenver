"""Synthetic offline evidence only: no credentials, models, or external calls."""
from copy import deepcopy

import pytest

from app.core.model_evidence_matrix import evidence_digest, evaluate_matrix


def record(**changes):
    row = {
        "schema_version": 1,
        "region": "cn-example",
        "endpoint": "https://models.example.invalid/v1",
        "model_id": "synthetic-a",
        "evidence_kind": "synthetic",
        "observed_on": "2026-12-01",
        "source": "fixture-model-a-v1",
        "capabilities": {
            "method": "measured", "vision": True, "tools": False,
            "max_context_tokens": 4096,
        },
        "pricing": {
            "mode": "token", "tier": "flat", "basis": "public-list",
            "currency": "CNY", "input_per_m": "1.25", "output_per_m": "5",
            "cache_policy": "standard-input-no-discount",
            "reasoning_policy": "included-in-output",
        },
        "performance": {
            "method": "measured", "metric": "ttft_p50_ms",
            "fixture_sha256": "a" * 64, "conditions_sha256": "b" * 64,
            "sample_count": 5, "value": "245",
        },
    }
    row.update(changes)
    return row


def matrix(*rows, approved=None, as_of="2026-12-10"):
    if approved is None:
        approved = [evidence_digest(row) for row in rows]
    return evaluate_matrix(list(rows), approved_digests=approved,
                           as_of=as_of, max_age_days=30)


def test_complete_synthetic_record_is_not_real_availability():
    report = matrix(record())
    row = report["rows"][0]
    assert row["status"] == "available"
    assert row["evidence_kind"] == "synthetic"
    assert row["real_model_verified"] is False
    assert row["pricing"]["input_per_m"] == "1.25"
    assert row["capabilities"]["vision"] is True
    assert row["capabilities"]["tools"] is False
    assert report["runtime_admission_authorized"] is False


def test_missing_claims_are_unknown_never_free():
    row = matrix(record(pricing=None, performance=None,
                        capabilities={"method": "catalog", "vision": True}))["rows"][0]
    assert row["status"] == "unknown"
    assert row["pricing"] == {"status": "unknown"}
    assert row["performance"] == {"status": "unknown"}
    assert row["capabilities"] == {"status": "unknown"}


@pytest.mark.parametrize("pricing", [
    {"mode": "per_call"},
    {"mode": "token", "tier": "context-length"},
    {"mode": "token", "tier": "flat", "basis": "subscription"},
    {"mode": "token", "tier": "flat", "basis": "discount"},
])
def test_unsupported_pricing_is_restricted(pricing):
    result = matrix(record(pricing=pricing))["rows"][0]
    assert result["status"] == "limited"
    assert result["pricing"] == {"status": "limited"}


@pytest.mark.parametrize("field,value", [
    ("currency", "???"), ("currency", "XXX"), ("currency", "JPY"),
    ("input_per_m", None), ("input_per_m", True), ("input_per_m", "-1"),
    ("input_per_m", "NaN"), ("output_per_m", "Infinity"),
    ("input_per_m", "1e9999"), ("output_per_m", 0),
    ("reasoning_policy", "unknown"), ("cache_policy", "unknown"),
])
def test_malformed_or_unsupported_price_produces_no_values(field, value):
    row = record()
    row["pricing"][field] = value
    pricing = matrix(row)["rows"][0]["pricing"]
    assert pricing["status"] in ("unknown", "limited")
    assert "input_per_m" not in pricing
    assert "output_per_m" not in pricing


def test_explicit_zero_price_is_distinct_from_missing():
    row = record()
    row["pricing"].update(input_per_m="0", output_per_m="0")
    assert matrix(row)["rows"][0]["pricing"]["input_per_m"] == "0"


def test_unapproved_mutation_or_self_asserted_digest_is_not_attested():
    row = record()
    approved = evidence_digest(row)
    row["pricing"]["input_per_m"] = "0"
    changed = matrix(row, approved=[approved])["rows"][0]
    assert changed["status"] == "unverified"
    assert changed["pricing"] == {"status": "unknown"}
    row["approved_digest"] = evidence_digest(row)
    assert matrix(row, approved=[approved])["rows"][0]["status"] != "available"


@pytest.mark.parametrize("observed", ["2026-10-01", "2026-12-11", "bad", "20261201"])
def test_expired_future_invalid_date_block_claims(observed):
    result = matrix(record(observed_on=observed))["rows"][0]
    assert result["status"] in ("expired", "invalid")
    assert result["pricing"] == {"status": "unknown"}


@pytest.mark.parametrize("endpoint", [
    "http://example.invalid/v1", "https://token@example.invalid/v1",
    "https://example.invalid/v1?key=secret", "https://example.invalid/v1#x",
    "https://EXAMPLE.invalid/v1", "https://example.invalid/v1/",
])
def test_endpoint_ambiguous_or_credential_bearing_rejected(endpoint):
    result = matrix(record(endpoint=endpoint))["rows"][0]
    assert result["status"] == "invalid"
    assert result["identity"] is None
    assert "secret" not in str(result)


def test_duplicate_identity_blocks_both_including_unapproved_duplicate():
    a = record()
    b = deepcopy(a)
    b["pricing"]["input_per_m"] = "0"
    result = matrix(a, b, approved=[evidence_digest(a)])
    assert [row["status"] for row in result["rows"]] == ["duplicate", "duplicate"]
    assert all(row["pricing"] == {"status": "unknown"} for row in result["rows"])


def test_operator_attestation_is_not_independent_real_verification():
    row = record(evidence_kind="operator-attested", source="https://example.invalid/docs")
    result = matrix(row)["rows"][0]
    assert result["status"] == "available"
    assert result["real_model_verified"] is False


def test_performance_comparison_only_same_fixture_conditions_kind_and_region():
    a = record()
    b = record(model_id="synthetic-b")
    c = record(model_id="synthetic-c")
    c["performance"]["conditions_sha256"] = "c" * 64
    d = record(model_id="synthetic-d", region="other")
    e = record(model_id="synthetic-e", evidence_kind="operator-attested",
               source="https://models.example.invalid/docs")
    report = matrix(a, b, c, d, e)
    assert report["performance_comparable_groups"] == [[0, 1]]
    assert report["pricing_comparable_groups"] == [[0, 1, 2]]


@pytest.mark.parametrize("field,value", [
    ("method", "catalog"), ("metric", "latency"), ("sample_count", 4),
    ("value", "0"), ("fixture_sha256", "fake"), ("conditions_sha256", ""),
])
def test_insufficient_performance_not_comparable(field, value):
    row = record()
    row["performance"][field] = value
    report = matrix(row, record(model_id="b"))
    assert report["rows"][0]["performance"]["status"] != "available"
    assert report["performance_comparable_groups"] == []


def test_different_observation_dates_or_currencies_never_compare_prices():
    a = record()
    b = record(model_id="b", observed_on="2026-12-02")
    c = record(model_id="c")
    c["pricing"]["currency"] = "USD"
    report = matrix(a, b, c)
    assert report["pricing_comparable_groups"] == []
    assert report["performance_comparable_groups"] == [[0, 2]]


def test_canonical_digest_is_order_insensitive_and_changes_with_claim():
    a = record()
    b = dict(reversed(list(a.items())))
    assert evidence_digest(a) == evidence_digest(b)
    b["pricing"] = {**b["pricing"], "output_per_m": "7"}
    assert evidence_digest(a) != evidence_digest(b)


@pytest.mark.parametrize("endpoint", [
    "HTTPS://models.example.invalid/v1",
    "https://models.example.invalid:443/v1",
    "https://models.example.invalid/v1/../v2",
    "https://models.example.invalid//v2",
    "https://models.example.invalid/v%31",
    "https://models.example.invalid/v1\n",
])
def test_endpoint_aliases_are_not_separate_models(endpoint):
    assert matrix(record(endpoint=endpoint))["rows"][0]["status"] == "invalid"


@pytest.mark.parametrize("policy", [
    {"approved_digests": "a" * 64}, {"approved_digests": ["not-a-hash"]},
    {"max_age_days": -1}, {"max_age_days": 91}, {"as_of": "yesterday"},
])
def test_matrix_policy_must_be_explicit_and_valid(policy):
    args = {"approved_digests": [], "as_of": "2026-12-10"}
    args.update(policy)
    with pytest.raises(ValueError):
        evaluate_matrix([record()], **args)


def test_unknown_fields_do_not_allow_complex_pricing_or_fake_capabilities():
    row = record()
    row["pricing"]["cached_input_per_m"] = "0.01"
    row["capabilities"]["unverified_extra"] = True
    result = matrix(row)["rows"][0]
    assert result["pricing"] == {"status": "limited"}
    assert result["capabilities"] == {"status": "unknown"}
