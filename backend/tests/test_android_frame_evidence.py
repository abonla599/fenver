"""Synthetic input only; the host validator must never certify physical tests."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "compare_android_frame_evidence.py"


def write_pair(tmp_path, label, *, change=None, meta_change=None):
    # Flattened values [-2, 0, 2] and [2, 4, 6] repeat five times.
    # All files are invented; no physical device is connected.
    doc = {
        "context": {"build": {"brand": "synthetic", "device": "fixture",
                              "fingerprint": "fixture/release", "id": "fixture",
                              "model": "Fixture", "type": "user",
                              "version": {"sdk": 34, "codename": "REL"}},
                    "cpuCoreCount": 8, "cpuLocked": False,
                    "cpuMaxFreqHz": 1000000, "memTotalBytes": 8000000000,
                    "sustainedPerformanceModeEnabled": False, "compilationMode": "None"},
        "benchmarks": [{"className": "synthetic.FrameTest", "name": "keyboard",
                        "params": {"scenario": "typing"}, "warmupIterations": 0,
                        "repeatIterations": 5, "thermalThrottleSleepSeconds": 0,
                        "sampledMetrics": {
                            "frameDurationCpuMs": {"P50": 4, "P90": 6, "P95": 6,
                                                   "P99": 6, "runs": [[2, 4, 6]] * 5},
                            "frameOverrunMs": {"P50": 0, "P90": 2, "P95": 2,
                                               "P99": 2, "runs": [[-2, 0, 2]] * 5}
                        }}]
    }
    meta = {
        "schema_version": 1, "capture_kind": "synthetic", "device_label": "fixture-01",
        "scenario_id": "typing", "scenario_revision": "fixture-v1",
        "ime_package": "synthetic.ime", "ime_version": "1",
        "refresh_hz": 60, "benchmark_version": "1.3.0", "build_type": "benchmark",
        "benchmark_fixture_sha256": "f" * 64, "measurement_conditions": "synthetic-fixture",
        "pre_measurement_warmup_rounds": 5, "app_version": label,
        "app_commit": ("a" if label == "baseline" else "b") * 40,
        "apk_sha256": ("c" if label == "baseline" else "d") * 64,
        "benchmark_class": "synthetic.FrameTest", "benchmark_name": "keyboard",
    }
    if change:
        change(doc)
    payload = json.dumps(doc).encode()
    meta["benchmark_json_sha256"] = hashlib.sha256(payload).hexdigest()
    if meta_change:
        meta_change(meta)
    report = tmp_path / f"{label}.json"
    meta_path = tmp_path / f"{label}.meta.json"
    report.write_bytes(payload)
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    return report, meta_path


def run_compare(tmp_path, *, change=None, meta_change=None):
    baseline = write_pair(tmp_path, "baseline")
    candidate = write_pair(tmp_path, "candidate", change=change, meta_change=meta_change)
    paths = (*baseline, *candidate)
    before = [p.read_bytes() for p in paths]
    run = subprocess.run([sys.executable, str(SCRIPT), *map(str, paths)],
                         cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert [p.read_bytes() for p in paths] == before
    return run


def test_reports_valid_sampled_metrics_without_certifying_device(tmp_path):
    run = run_compare(tmp_path)
    assert run.returncode == 0, run.stderr
    report = json.loads(run.stdout)
    assert report["status"] == "comparable"
    assert report["evidence_kind"] == "synthetic"
    assert report["physical_acceptance_verified"] is False
    metric = report["baseline"]["metrics"]["frameOverrunMs"]
    assert metric["percentiles_ms"] == {"P50": 0, "P90": 2, "P95": 2, "P99": 2}
    assert metric["sample_count"] == 15 and metric["iteration_count"] == 5
    assert metric["positive_samples"] == 5
    assert metric["positive_sample_fraction"] == pytest.approx(1 / 3)
    assert metric["small_tail_sample"] is True
    assert report["delta_ms"]["frameOverrunMs"]["P95"] == 0
    assert "fps" not in run.stdout.lower()


@pytest.mark.parametrize("field,new", [
    ("capture_kind", "physical-device"), ("device_label", "fixture-02"),
    ("scenario_id", "different"), ("scenario_revision", "different"),
    ("ime_package", "other.ime"), ("ime_version", "2"),
    ("refresh_hz", 120), ("benchmark_version", "1.4"), ("build_type", "debug"),
    ("benchmark_fixture_sha256", "e" * 64), ("measurement_conditions", "different"),
    ("pre_measurement_warmup_rounds", 6),
])
def test_incomparable_conditions_never_report_deltas(tmp_path, field, new):
    run = run_compare(tmp_path, meta_change=lambda m: m.update({field: new}))
    assert run.returncode == 2, run.stderr
    report = json.loads(run.stdout)
    assert report["status"] == "not_comparable"
    assert "delta_ms" not in report
    assert field in report["differences"]


@pytest.mark.parametrize("change", [
    lambda d: d["context"]["build"].update(fingerprint="different"),
    lambda d: d["benchmarks"][0]["params"].update(scenario="scroll"),
    lambda d: d["context"].update(compilationMode="Full"),
])
def test_context_and_benchmark_params_must_match(tmp_path, change):
    run = run_compare(tmp_path, change=change)
    assert run.returncode == 2
    assert json.loads(run.stdout)["status"] == "not_comparable"


@pytest.mark.parametrize("change", [
    lambda d: d["benchmarks"][0]["sampledMetrics"].pop("frameOverrunMs"),
    lambda d: d["benchmarks"][0]["sampledMetrics"]["frameOverrunMs"].update(runs=[]),
    lambda d: d["benchmarks"][0]["sampledMetrics"]["frameOverrunMs"].update(runs=[[]] * 5),
    lambda d: d["benchmarks"][0]["sampledMetrics"]["frameOverrunMs"].update(P99=999),
    lambda d: d["benchmarks"][0]["sampledMetrics"]["frameDurationCpuMs"]["runs"][0].append(-1),
    lambda d: d["benchmarks"][0]["sampledMetrics"]["frameOverrunMs"]["runs"][0].append(True),
    lambda d: d["benchmarks"][0]["sampledMetrics"]["frameOverrunMs"]["runs"][0].append(float("nan")),
    lambda d: d["benchmarks"][0].update(repeatIterations=4),
    lambda d: d["benchmarks"].append(copy.deepcopy(d["benchmarks"][0])),
    lambda d: d["context"]["build"]["version"].update(sdk=30),
    lambda d: d["benchmarks"][0].update(thermalThrottleSleepSeconds=1),
])
def test_malformed_or_insufficient_evidence_is_not_zero(tmp_path, change):
    run = run_compare(tmp_path, change=change)
    assert run.returncode == 2
    assert json.loads(run.stdout)["status"] == "invalid"
    assert "delta_ms" not in json.loads(run.stdout)


@pytest.mark.parametrize("change", [
    lambda m: m.update(benchmark_json_sha256="0" * 64),
    lambda m: m.pop("ime_version"),
    lambda m: m.update(pre_measurement_warmup_rounds=4),
    lambda m: m.update(refresh_hz=True),
])
def test_bad_provenance_is_invalid(tmp_path, change):
    run = run_compare(tmp_path, meta_change=change)
    assert run.returncode == 2
    assert json.loads(run.stdout)["status"] == "invalid"


def test_signed_overrun_delta_from_raw_sample_percentiles(tmp_path):
    def change(doc):
        metric = doc["benchmarks"][0]["sampledMetrics"]["frameOverrunMs"]
        metric.update(P50=-1, P90=1, P95=1, P99=1, runs=[[-3, -1, 1]] * 5)
    run = run_compare(tmp_path, change=change)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["delta_ms"]["frameOverrunMs"] == {key: -1 for key in ("P50", "P90", "P95", "P99")}
    assert result["candidate"]["metrics"]["frameOverrunMs"]["positive_samples"] == 5


def test_identical_physical_claims_cannot_be_independent_evidence(tmp_path):
    physical = lambda m: m.update(capture_kind="physical-device")
    a = write_pair(tmp_path, "baseline", meta_change=physical)
    b = write_pair(tmp_path, "candidate", meta_change=physical)
    run = subprocess.run([sys.executable, str(SCRIPT), *map(str, (*a, *b))],
                         cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert run.returncode == 2
    assert json.loads(run.stdout)["differences"] == ["same_report_bytes"]


def test_duplicate_json_keys_are_rejected(tmp_path):
    a = write_pair(tmp_path, "baseline")
    b = write_pair(tmp_path, "candidate")
    original = b[0].read_bytes()
    duplicate = original.replace(b'"context":', b'"context": null, "context":', 1)
    b[0].write_bytes(duplicate)
    metadata = json.loads(b[1].read_bytes())
    metadata["benchmark_json_sha256"] = hashlib.sha256(duplicate).hexdigest()
    b[1].write_text(json.dumps(metadata), encoding="utf-8")
    run = subprocess.run([sys.executable, str(SCRIPT), *map(str, (*a, *b))],
                         cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert run.returncode == 2
    assert json.loads(run.stdout)["status"] == "invalid"
