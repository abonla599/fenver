"""Synthetic timing evidence only. No Android screenshots, device or model."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "android-native/tests/ime-capture/timing.py"
PACK = SCRIPT.with_name("capture.py")


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


capture = module(PACK)
samples = module(Path(__file__).with_name("test_android_frame_evidence.py"))
MS = 1_000_000


def make_inputs(tmp_path, label, *, open_wait_ms=100, meta_change=None):
    apk = tmp_path / f"{label}.apk"
    apk.write_bytes(f"synthetic APK {label}".encode())
    receipt = dict(capture_kind="synthetic", device_label="fixture", ime_package="synthetic.ime",
                   ime_version="1", refresh_hz=60, measurement_conditions="synthetic only",
                   app_version=label, app_commit=("a" if label == "baseline" else "b") * 40,
                   apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest(),
                   fixture_sha256=hashlib.sha256(capture.fixture()).hexdigest(),
                   benchmark_version="1.3.4", target_package=capture.TARGET,
                   rounds=[dict(phase=phase, index=i, states=capture.STATES)
                           for phase in ("warmup", "measure") for i in range(1, 6)])
    if meta_change:
        meta_change(receipt)

    def configure(doc):
        doc["benchmarks"][0].update(className=capture.CLASS, name=capture.METHOD,
                                    params={}, warmupIterations=5)

    report, _ = samples.write_pair(tmp_path, label, change=configure)
    log = tmp_path / f"{label}.receipt.json"
    log.write_bytes(capture.encode(receipt))
    bundle = tmp_path / f"{label}.zip"
    run = subprocess.run([sys.executable, "-B", str(PACK), "pack", str(report), str(log),
                          str(apk), str(bundle)], capture_output=True, timeout=10)
    assert run.returncode == 0, run.stderr

    timing = dict(schema_version=1, clock="android.elapsedRealtimeNanos",
                  stable_frame_count=3, capture_kind=receipt["capture_kind"],
                  target_package=receipt["target_package"], fixture_sha256=receipt["fixture_sha256"],
                  benchmark_json_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
                  app_commit=receipt["app_commit"], apk_sha256=receipt["apk_sha256"],
                  rounds=[])
    seq = 1
    for ordinal, (phase, index) in enumerate((phase, i)
                                            for phase in ("warmup", "measure") for i in range(1, 6)):
        ready = (10_000 + ordinal * 1_000) * MS
        tap = ready + 10 * MS
        first_open = tap + open_wait_ms * MS
        # Deliberately different clocks: only elapsedRealtimeNanos differences
        # measure latency; Choreographer time identifies consecutive frames.
        def frame(at, visible, px, animating):
            nonlocal seq
            result = dict(seq=seq, at_ns=at, frame_time_ns=at - 2_000 * MS,
                          ime_visible=visible, ime_bottom_px=px, ime_animating=animating,
                          composer_visible=True, same_dialog=True)
            seq += 1
            return result

        ready_hidden = frame(ready, False, 0, False)
        opened = [frame(tap + lag * MS, False, 0, False)
                  for lag in range(17, open_wait_ms - 1, 17)]
        for j, px in enumerate([100, 284, 284, 284]):
            opened.append(frame(first_open + j * 17 * MS, True, px, j == 0))
        ready_visible = copy.deepcopy(opened[-1])
        back = ready_visible["at_ns"] + 12 * MS
        closed = [frame(back + (70 + j * 17) * MS, False, px, j == 0)
                  for j, px in enumerate([10, 0, 0, 0])]
        timing["rounds"].append(dict(phase=phase, index=index, ready_hidden=ready_hidden,
                                     open_dispatch_ns=tap, open_frames=opened, ready_visible=ready_visible,
                                     close_dispatch_ns=back, close_frames=closed))
    sidecar = tmp_path / f"{label}.timing.json"
    sidecar.write_bytes(capture.encode(timing))
    return bundle, sidecar, timing, receipt


def cli(baseline, candidate):
    paths = (*baseline[:2], *candidate[:2])
    before = [path.read_bytes() for path in paths]
    run = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, paths)],
                         capture_output=True, timeout=15)
    assert before == [path.read_bytes() for path in paths]
    return run


def test_same_frame_metrics_can_hide_delayed_keyboard(tmp_path):
    baseline = make_inputs(tmp_path, "baseline", open_wait_ms=100)
    candidate = make_inputs(tmp_path, "candidate", open_wait_ms=430)
    # Exact raw report bytes are the same synthetic rendering metrics.
    with zipfile.ZipFile(baseline[0]) as a, zipfile.ZipFile(candidate[0]) as b:
        assert a.read("report.json") == b.read("report.json")
    run = cli(baseline, candidate)
    assert run.returncode == 0, run.stderr or run.stdout
    result = json.loads(run.stdout)
    assert result["status"] == "comparable"
    assert result["evidence_kind"] == "synthetic"
    assert result["physical_acceptance_verified"] is False
    assert result["baseline"]["open_first_observed_ms"]["samples_ms"] == [100.0] * 5
    assert result["baseline"]["open_settled_ms"]["median_ms"] == 151.0
    assert result["candidate"]["open_settled_ms"]["median_ms"] == 481.0
    assert result["delta_ms"]["open_settled_ms"] == {"median_ms": 330.0, "max_ms": 330.0}
    assert result["delta_ms"]["close_settled_ms"] == {"median_ms": 0.0, "max_ms": 0.0}


@pytest.mark.parametrize("change", [
    lambda d: d.update(clock="host.time"),
    lambda d: d.update(stable_frame_count=2),
    lambda d: d.update(benchmark_json_sha256="a" * 64),
    lambda d: d.update(apk_sha256="0" * 64),
    lambda d: d.update(app_commit="0" * 40),
    lambda d: d.update(capture_kind="physical-device"),
    lambda d: d["rounds"].pop(),
    lambda d: d["rounds"][5].update(index=2),
    lambda d: d["rounds"][5].update(open_dispatch_ns=d["rounds"][5]["ready_hidden"]["at_ns"]-1),
    lambda d: d["rounds"][5]["ready_hidden"].update(ime_visible=True),
    lambda d: d["rounds"][5]["open_frames"][0].update(seq=d["rounds"][5]["ready_hidden"]["seq"]+2),
    lambda d: d["rounds"][5]["open_frames"].pop(0),
    lambda d: d["rounds"][5]["open_frames"][1].update(frame_time_ns=d["rounds"][5]["open_frames"][0]["frame_time_ns"]),
    lambda d: d["rounds"][5]["open_frames"][1].update(seq=99),
    lambda d: d["rounds"][5]["open_frames"][1].update(at_ns=d["rounds"][5]["open_frames"][0]["at_ns"]),
    lambda d: d["rounds"][5]["open_frames"][-1].update(ime_animating=True),
    lambda d: d["rounds"][5]["open_frames"][-1].update(ime_bottom_px=0),
    lambda d: d["rounds"][5]["ready_visible"].update(ime_bottom_px=300),
    lambda d: d["rounds"][5]["close_frames"][-1].update(ime_visible=True),
    lambda d: d["rounds"][5]["close_frames"][-1].update(ime_animating=True),
    lambda d: d["rounds"][5]["close_frames"][-1].update(same_dialog=False),
    lambda d: d["rounds"][5]["close_frames"][-1].update(composer_visible=False),
    lambda d: d["rounds"][5]["close_frames"][-1].update(at_ns=d["rounds"][5]["close_dispatch_ns"]+5_001*MS),
    lambda d: d["rounds"][9]["close_frames"][-1].update(at_ns=d["rounds"][9]["close_dispatch_ns"]+5_001*MS),
    lambda d: d["rounds"][5]["open_frames"][1].update(at_ns=True),
    lambda d: d["rounds"][5]["open_frames"].append({**d["rounds"][5]["open_frames"][-1],
                                                     "seq": d["rounds"][5]["open_frames"][-1]["seq"]+1,
                                                     "at_ns": d["rounds"][5]["open_frames"][-1]["at_ns"]+17*MS,
                                                     "frame_time_ns": d["rounds"][5]["open_frames"][-1]["frame_time_ns"]+17*MS}),
])
def test_invalid_observation_cannot_be_zero_latency(tmp_path, change):
    baseline = make_inputs(tmp_path, "baseline")
    candidate = make_inputs(tmp_path, "candidate")
    change(candidate[2])
    candidate[1].write_bytes(capture.encode(candidate[2]))
    run = cli(baseline, candidate)
    assert run.returncode == 2, run.stderr
    result = json.loads(run.stdout)
    assert result["status"] == "invalid"
    assert "delta_ms" not in result


def test_existing_comparability_gate_is_retained(tmp_path):
    baseline = make_inputs(tmp_path, "baseline")
    candidate = make_inputs(tmp_path, "candidate", meta_change=lambda m: m.update(ime_version="2"))
    run = cli(baseline, candidate)
    assert run.returncode == 2
    result = json.loads(run.stdout)
    assert result["status"] == "not_comparable"
    assert "ime_version" in result["differences"]
    assert "delta_ms" not in result


def test_changed_packed_fixture_or_receipt_is_not_accepted(tmp_path):
    baseline = make_inputs(tmp_path, "baseline")
    candidate = make_inputs(tmp_path, "candidate")
    with zipfile.ZipFile(candidate[0]) as z:
        packed = {name: z.read(name) for name in z.namelist()}
    packed["receipt.json"] = capture.encode(dict(candidate[3], app_commit="c" * 40))
    with zipfile.ZipFile(candidate[0], "w") as z:
        for name, raw in packed.items():
            z.writestr(name, raw)
    run = cli(baseline, candidate)
    assert run.returncode == 2
    assert json.loads(run.stdout)["status"] == "invalid"


def test_same_report_physical_claim_remains_incomparable(tmp_path):
    physical = lambda m: m.update(capture_kind="physical-device")
    baseline = make_inputs(tmp_path, "baseline", meta_change=physical)
    candidate = make_inputs(tmp_path, "candidate", meta_change=physical)
    run = cli(baseline, candidate)
    assert run.returncode == 2
    result = json.loads(run.stdout)
    assert result["status"] == "not_comparable"
    assert "same_report_bytes" in result["differences"]
