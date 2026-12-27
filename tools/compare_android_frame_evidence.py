"""Read-only comparison of AndroidX Macrobenchmark FrameTimingMetric exports.

The caller supplies two original benchmark JSON files and two metadata sidecars.
This is a validation/reporting tool, not a device runner or release gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_SAMPLES = 1_000_000
PERCENTILES = (50, 90, 95, 99)
METRICS = ("frameDurationCpuMs", "frameOverrunMs")
CONDITIONS = ("capture_kind", "device_label", "scenario_id", "scenario_revision",
              "ime_package", "ime_version", "refresh_hz", "benchmark_version",
              "benchmark_fixture_sha256", "measurement_conditions",
              "build_type", "pre_measurement_warmup_rounds", "benchmark_class",
              "benchmark_name")


class EvidenceError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise EvidenceError(message)


def obj(value, where):
    require(isinstance(value, dict), f"{where}: expected object")
    return value


def integer(value, where, minimum=0):
    require(type(value) is int and value >= minimum, f"{where}: invalid integer")
    return value


def number(value, where, minimum=None):
    require(type(value) in (int, float) and abs(value) <= 1e12,
            f"{where}: invalid or out-of-range number")
    require(math.isfinite(value) and (minimum is None or value >= minimum),
            f"{where}: nonfinite or invalid range")
    return value


def string(value, where):
    require(isinstance(value, str) and 0 < len(value) <= 512
            and value == value.strip() and value.isprintable(), f"{where}: missing or invalid text")
    return value


def exact_hash(value, where, length):
    require(isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{length}}}", value),
            f"{where}: expected lowercase digest")
    return value


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def reject_nonfinite(_):
    raise EvidenceError("nonfinite JSON numeric value")


def read_json(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    require(len(raw) <= MAX_FILE_BYTES, "evidence file exceeds size limit")
    return (json.loads(raw, object_pairs_hook=unique_keys, parse_constant=reject_nonfinite),
            hashlib.sha256(raw).hexdigest())


def validate_metadata(value, digest):
    value = obj(value, "metadata")
    require(type(value.get("schema_version")) is int and value["schema_version"] == 1,
            "unsupported metadata schema version")
    for key in CONDITIONS:
        if key == "refresh_hz":
            require(number(value.get(key), key, minimum=1) <= 1000, "refresh_hz out of range")
        elif key == "benchmark_fixture_sha256":
            exact_hash(value.get(key), key, 64)
        elif key == "pre_measurement_warmup_rounds":
            integer(value.get(key), key, minimum=5)
        else:
            string(value.get(key), key)
    require(value["capture_kind"] in ("physical-device", "emulator", "synthetic"),
            "unknown capture kind")
    string(value.get("app_version"), "app_version")
    exact_hash(value.get("app_commit"), "app_commit", 40)
    exact_hash(value.get("apk_sha256"), "apk_sha256", 64)
    require(exact_hash(value.get("benchmark_json_sha256"), "benchmark_json_sha256", 64) == digest,
            "benchmark JSON digest does not match metadata")
    return value


def validate_context(report):
    context = obj(report.get("context"), "context")
    build = obj(context.get("build"), "context.build")
    result = {key: string(build.get(key), f"build.{key}") for key in
              ("brand", "device", "fingerprint", "id", "model", "type")}
    version = obj(build.get("version"), "build.version")
    result["sdk"] = integer(version.get("sdk"), "build.version.sdk", minimum=31)
    result["codename"] = string(version.get("codename"), "build.version.codename")
    # CPU timing is only meaningfully comparable with the same configuration.
    for key in ("cpuCoreCount", "cpuMaxFreqHz", "memTotalBytes"):
        result[key] = integer(context.get(key), f"context.{key}", minimum=1)
    for key in ("cpuLocked", "sustainedPerformanceModeEnabled"):
        require(type(context.get(key)) is bool, f"context.{key}: unknown setting")
        result[key] = context[key]
    result["compilationMode"] = string(context.get("compilationMode"), "context.compilationMode")
    if "artMainlineVersion" in context:
        require(type(context["artMainlineVersion"]) is int, "context.artMainlineVersion invalid")
        result["artMainlineVersion"] = context["artMainlineVersion"]
    return result


def select_benchmark(report, meta):
    tests = report.get("benchmarks")
    require(isinstance(tests, list), "benchmarks must be an array")
    matches = [test for test in tests if isinstance(test, dict)
               and test.get("className") == meta["benchmark_class"]
               and test.get("name") == meta["benchmark_name"]]
    require(len(matches) == 1, "benchmark selection missing or ambiguous")
    return matches[0]


def percentile(sorted_samples, quantile):
    # AndroidX MetricResult uses linear interpolation of sorted measurement data.
    index = quantile / 100 * (len(sorted_samples) - 1)
    lower = math.floor(index)
    upper = math.ceil(index)
    fraction = index - lower
    return sorted_samples[lower] * (1 - fraction) + sorted_samples[upper] * fraction


def validate_sampled_metric(metric, name, iterations):
    metric = obj(metric, name)
    runs = metric.get("runs")
    require(isinstance(runs, list) and len(runs) == iterations,
            f"{name}: missing or mismatched iterations")
    samples = []
    for run in runs:
        require(isinstance(run, list) and bool(run), f"{name}: empty or invalid iteration")
        require(len(samples) + len(run) <= MAX_SAMPLES, f"{name}: too many samples")
        samples.extend(number(sample, name, 0 if name == "frameDurationCpuMs" else None)
                       for sample in run)
    ordered = sorted(samples)
    reported = {}
    for quantile in PERCENTILES:
        key = f"P{quantile}"
        value = number(metric.get(key), f"{name}.{key}")
        require(math.isclose(value, percentile(ordered, quantile), rel_tol=1e-9, abs_tol=1e-6),
                f"{name}.{key}: disagrees with raw measurement samples")
        reported[key] = value
    result = {"percentiles_ms": reported, "sample_count": len(samples),
              "iteration_count": len(runs), "small_tail_sample": len(samples) < 100}
    if name == "frameOverrunMs":
        positive = sum(sample > 0 for sample in samples)
        result.update(positive_samples=positive, positive_sample_fraction=positive / len(samples))
    return result


def load_evidence(report_path, metadata_path):
    raw, digest = read_json(report_path)
    report = obj(raw, "benchmark report")
    metadata, _ = read_json(metadata_path)
    meta = validate_metadata(metadata, digest)
    context = validate_context(report)
    test = select_benchmark(report, meta)
    params = obj(test.get("params"), "benchmark.params")
    require(all(isinstance(k, str) and isinstance(v, str) for k, v in params.items()),
            "benchmark.params: expected text parameters")
    repeat = integer(test.get("repeatIterations"), "repeatIterations", minimum=5)
    warmup = integer(test.get("warmupIterations"), "warmupIterations")
    require(integer(test.get("thermalThrottleSleepSeconds"), "thermalThrottleSleepSeconds") == 0,
            "thermal throttle sleep: repeat under controlled conditions")
    metrics = obj(test.get("sampledMetrics"), "sampledMetrics")
    result = {name: validate_sampled_metric(metrics.get(name), name, repeat) for name in METRICS}
    identity = {key: meta[key] for key in ("app_version", "app_commit", "apk_sha256",
                                          "benchmark_json_sha256")}
    # Avoid echoing device fingerprints and unnecessary metadata into reports.
    conditions = {key: meta[key] for key in CONDITIONS}
    conditions.update(context=context, benchmark_params=params, repeat_iterations=repeat,
                      framework_warmup_iterations=warmup)
    return conditions, {"identity": identity, "metrics": result}


def compare(baseline_report, baseline_meta, candidate_report, candidate_meta):
    old_conditions, baseline = load_evidence(baseline_report, baseline_meta)
    new_conditions, candidate = load_evidence(candidate_report, candidate_meta)
    differences = [key for key in old_conditions if old_conditions[key] != new_conditions[key]]
    same_report = baseline["identity"]["benchmark_json_sha256"] == candidate["identity"]["benchmark_json_sha256"]
    if same_report and old_conditions["capture_kind"] == "physical-device":
        differences.append("same_report_bytes")
    if differences:
        return {"status": "not_comparable", "differences": differences,
                "physical_acceptance_verified": False}
    deltas = {name: {key: candidate["metrics"][name]["percentiles_ms"][key]
                          - baseline["metrics"][name]["percentiles_ms"][key]
                     for key in baseline["metrics"][name]["percentiles_ms"]} for name in METRICS}
    return {"status": "comparable", "evidence_kind": old_conditions["capture_kind"],
            "provenance": "caller-declared; verify original device, APK and trace separately",
            "physical_acceptance_verified": False, "same_report_bytes": same_report,
            "scenario_id": old_conditions["scenario_id"],
            "baseline": baseline, "candidate": candidate, "delta_ms": deltas}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_report")
    parser.add_argument("baseline_metadata")
    parser.add_argument("candidate_report")
    parser.add_argument("candidate_metadata")
    args = parser.parse_args()
    try:
        result = compare(args.baseline_report, args.baseline_metadata,
                         args.candidate_report, args.candidate_metadata)
    except (EvidenceError, OSError, UnicodeError, ValueError, RecursionError) as exc:
        # Local OS errors may expose private paths; structural validation errors do not.
        message = str(exc) if isinstance(exc, EvidenceError) else "cannot decode or read evidence"
        result = {"status": "invalid", "reason": message, "physical_acceptance_verified": False}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0 if result["status"] == "comparable" else 2


if __name__ == "__main__":
    sys.exit(main())
