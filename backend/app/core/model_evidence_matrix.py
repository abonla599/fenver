"""Read-only, offline evidence matrix; never a model availability or billing gate.

Inputs are synthetic records or operator-attested snapshots. A separately
supplied digest allowlist pins reviewed bytes, not the truth of their claims.
Do not derive the allowlist from untrusted chat input or the submitted rows.
No credentials, provider store, network, runtime admission, or price lookup.
"""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from urllib.parse import urlsplit


MAX_ROWS = 200
ROW_FIELDS = {
    "schema_version", "region", "endpoint", "model_id", "evidence_kind",
    "observed_on", "source", "capabilities", "pricing", "performance",
}
CAPABILITY_FIELDS = {"method", "vision", "tools", "max_context_tokens"}
PRICE_FIELDS = {
    "mode", "tier", "basis", "currency", "input_per_m", "output_per_m",
    "cache_policy", "reasoning_policy",
}
PERFORMANCE_FIELDS = {
    "method", "metric", "fixture_sha256", "conditions_sha256",
    "sample_count", "value",
}


def _hash(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _identifier(value):
    return (type(value) is str and len(value) <= 200
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@-]*", value) is not None)


def _https(value):
    # Exact endpoint identity: reject aliases, user info, query, opaque path
    # encodings and noncanonical host spelling rather than guessing equivalence.
    if type(value) is not str or len(value) > 512 or not value.isascii():
        return False
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return False
    if (parsed.scheme != "https" or parsed.username is not None or port is not None
            or parsed.hostname != parsed.netloc or not parsed.hostname
            or parsed.query or parsed.fragment or "?" in value or "#" in value
            or value != "https://" + parsed.netloc + parsed.path):
        return False
    labels = parsed.hostname.split(".")
    if len(labels) < 2 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in labels
    ):
        return False
    if not parsed.path or parsed.path.endswith("/"):
        return False
    return all(re.fullmatch(r"[A-Za-z0-9._~-]+", part) and part not in (".", "..")
               for part in parsed.path[1:].split("/"))


def _identity(row):
    if type(row) is not dict:
        return None
    region, endpoint, model = (row.get(k) for k in ("region", "endpoint", "model_id"))
    if (not _identifier(region) or not re.fullmatch(r"[A-Za-z0-9._-]+", region)
            or not _https(endpoint) or not _identifier(model)):
        return None
    return region, endpoint, model


def _date(value):
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _decimal(value, *, positive=False):
    # JSON decimal strings, bounded and exact: no bool, binary float,
    # scientific notation, nonfinite values, or implicit currency conversions.
    if (type(value) is not str or len(value) > 40
            or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value)):
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if number > Decimal("1000000000000") or (positive and number <= 0):
        return None
    return value


def evidence_digest(row):
    """SHA-256 of canonical JSON (sorted keys, UTF-8, no nonfinite values).

    Approval pins the exact supplied snapshot. It cannot authenticate a source,
    prove measurement/availability, grant permissions, or establish a price.
    """
    raw = json.dumps(row, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(raw) > 64 * 1024:
        raise ValueError("evidence record too large")
    return hashlib.sha256(raw).hexdigest()


def _status(status="unknown"):
    return {"status": status}


def _capabilities(value):
    if type(value) is not dict or set(value) - CAPABILITY_FIELDS:
        return _status()
    if value.get("method") != "measured":
        return _status()
    result = {}
    for key in ("vision", "tools"):
        if type(value.get(key)) is bool:
            result[key] = value[key]
    context = value.get("max_context_tokens")
    if type(context) is int and 0 < context <= 100_000_000:
        result["max_context_tokens"] = context
    if not result:
        return _status()
    return {"status": "available" if len(result) == 3 else "limited", **result}


def _pricing(value):
    if value is None:
        return _status()
    if type(value) is not dict:
        return _status()
    # Only a flat, explicitly documented standard token price is supported.
    # Reject subscriptions, tiers, per-call and special cache/reasoning rates;
    # never silently treat the rate as free or estimate a discounted tariff.
    if (set(value) - PRICE_FIELDS or value.get("mode") != "token"
            or value.get("tier") != "flat" or value.get("basis") != "public-list"
            or value.get("cache_policy") != "standard-input-no-discount"
            or value.get("reasoning_policy") != "included-in-output"):
        return _status("limited")
    currency = value.get("currency")
    if type(currency) is not str or currency not in ("CNY", "USD"):
        return _status("limited")
    input_rate = _decimal(value.get("input_per_m"))
    output_rate = _decimal(value.get("output_per_m"))
    if input_rate is None or output_rate is None:
        return _status()
    return {"status": "available", "currency": currency, "mode": "token",
            "input_per_m": input_rate, "output_per_m": output_rate}


def _performance(value):
    if type(value) is not dict or set(value) != PERFORMANCE_FIELDS:
        return _status()
    samples = value.get("sample_count")
    latency = _decimal(value.get("value"), positive=True)
    if (value.get("method") != "measured" or value.get("metric") != "ttft_p50_ms"
            or not _hash(value.get("fixture_sha256"))
            or not _hash(value.get("conditions_sha256"))
            or type(samples) is not int or not 5 <= samples <= 1_000_000
            or latency is None):
        return _status()
    return {"status": "available", "metric": "ttft_p50_ms",
            "fixture_sha256": value["fixture_sha256"],
            "conditions_sha256": value["conditions_sha256"],
            "sample_count": samples, "value": latency}


def _unknown_row(identity, status):
    return {"identity": identity, "status": status, "evidence_kind": None,
            "real_model_verified": False, "capabilities": _status(),
            "pricing": _status(), "performance": _status()}


def _groups(groups):
    return sorted((indexes for indexes in groups.values() if len(indexes) > 1),
                  key=lambda indexes: indexes[0])


def evaluate_matrix(rows, *, approved_digests, as_of, max_age_days=30):
    """Evaluate caller-supplied snapshots; no ordering/routing or spend decision.

    Available means an approved snapshot supplies compatible evidence fields,
    not that a model is currently callable. Dates apply to all claims in a row;
    operator must use the oldest observation date if claims were collected on
    different days. Groups compare rates or latency only under matched declared
    conditions and never mix synthetic/attested evidence or currencies.
    """
    today = _date(as_of)
    if (today is None or type(max_age_days) is not int or not 0 <= max_age_days <= 90
            or type(rows) not in (list, tuple) or len(rows) > MAX_ROWS
            or type(approved_digests) not in (list, tuple, set, frozenset)
            or len(approved_digests) > MAX_ROWS
            or not all(_hash(value) for value in approved_digests)):
        raise ValueError("invalid offline matrix policy")
    approved = set(approved_digests)
    identities = [_identity(row) for row in rows]
    counts = Counter(identity for identity in identities if identity is not None)
    report = []
    price_groups, perf_groups = defaultdict(list), defaultdict(list)
    for index, (row, identity) in enumerate(zip(rows, identities)):
        if identity is None:
            result = _unknown_row(None, "invalid")
        elif counts[identity] > 1:
            # Even an unapproved duplicate makes this exact model ambiguous.
            result = _unknown_row(identity, "duplicate")
        elif (set(row) - ROW_FIELDS or type(row.get("schema_version")) is not int
                or row["schema_version"] != 1):
            result = _unknown_row(identity, "invalid")
        else:
            try:
                digest = evidence_digest(row)
            except (TypeError, ValueError, UnicodeError, RecursionError):
                digest = None
            observed = _date(row.get("observed_on"))
            kind = row.get("evidence_kind")
            source = row.get("source")
            if (observed is None or observed > today
                    or kind not in ("synthetic", "operator-attested")
                    or not (_identifier(source) if kind == "synthetic" else _https(source))
                    or digest is None):
                result = _unknown_row(identity, "invalid")
            elif digest not in approved:
                result = _unknown_row(identity, "unverified")
            elif (today - observed).days > max_age_days:
                result = _unknown_row(identity, "expired")
            else:
                capabilities = _capabilities(row.get("capabilities"))
                pricing = _pricing(row.get("pricing"))
                performance = _performance(row.get("performance"))
                statuses = [part["status"] for part in (capabilities, pricing, performance)]
                status = ("limited" if "limited" in statuses else
                          "unknown" if "unknown" in statuses else "available")
                result = {"identity": identity, "status": status,
                          "evidence_kind": kind, "evidence_sha256": digest,
                          "observed_on": observed.isoformat(), "real_model_verified": False,
                          "capabilities": capabilities, "pricing": pricing,
                          "performance": performance}
                region = identity[0]
                if pricing["status"] == "available":
                    price_groups[(kind, region, observed, pricing["currency"])].append(index)
                if performance["status"] == "available":
                    perf_groups[(kind, region, observed, performance["metric"],
                                 performance["fixture_sha256"],
                                 performance["conditions_sha256"])].append(index)
        report.append(result)
    return {"rows": report, "runtime_admission_authorized": False,
            "pricing_comparable_groups": _groups(price_groups),
            "performance_comparable_groups": _groups(perf_groups)}
