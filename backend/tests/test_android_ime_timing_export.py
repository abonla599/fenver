"""Synthetic host import tests only; no device observations are generated."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "android-native/tests/ime-capture/export_timing.py"
spec = importlib.util.spec_from_file_location("samples", Path(__file__).with_name("test_android_ime_latency.py"))
samples = importlib.util.module_from_spec(spec)
spec.loader.exec_module(samples)
MS = samples.MS


def records(tmp_path):
    pack, _, sidecar, receipt = samples.make_inputs(tmp_path, "baseline")
    run = str(uuid.UUID(int=1))
    driver = dict(run=run, target_package=receipt["target_package"],
                  fixture_sha256=receipt["fixture_sha256"],
                  benchmark_version=receipt["benchmark_version"], rounds=[])
    chunks = []
    for ordinal, row in enumerate(sidecar["rounds"]):
        session = str(uuid.UUID(int=ordinal + 2))
        # Simulate raw stream with several stable idle callbacks between UI
        # observation and the driver pressing back. Retain all action frames.
        raw = [copy.deepcopy(row["ready_hidden"]), *copy.deepcopy(row["open_frames"])]
        visible = copy.deepcopy(raw[-1])
        idle = []
        for i in range(1, 4):
            idle.append(dict(visible, at_ns=visible["at_ns"] + i * 3 * MS,
                             frame_time_ns=visible["frame_time_ns"] + i * 3 * MS))
        raw.extend(idle)
        raw.extend(copy.deepcopy(row["close_frames"]))
        for i, frame in enumerate(raw, 1):
            frame["seq"] = i
        driver["rounds"].append(dict(session=session, phase=row["phase"], index=row["index"],
                                     open_dispatch_ns=row["open_dispatch_ns"],
                                     close_dispatch_ns=row["close_dispatch_ns"]))
        parts = [raw[i:i+10] for i in range(0, len(raw), 10)]
        for i, part in enumerate(parts, 1):
            chunks.append(dict(run=run, session=session, apk_sha256=receipt["apk_sha256"],
                               chunk=i, chunks=len(parts), frames=part))
    return pack, driver, chunks, sidecar


def invoke(tmp_path, pack, driver, chunks, *, extra="", output=None):
    log = tmp_path / "original.log"
    lines = ["I/FEI9: FEI9_TIMING_FRAMES " + json.dumps(item) for item in chunks]
    lines.append("I/FEI9: FEI9_TIMING_DRIVER " + json.dumps(driver))
    log.write_text("\n".join(lines) + "\n" + extra, encoding="utf-8")
    output = output or tmp_path / "imported.json"
    before = [pack.read_bytes(), log.read_bytes()]
    run = subprocess.run([sys.executable, "-B", str(SCRIPT), str(pack), str(log), str(output)],
                         capture_output=True, timeout=15)
    assert before == [pack.read_bytes(), log.read_bytes()]
    return run, output


def test_complete_raw_import_matches_original_action_values(tmp_path):
    pack, driver, chunks, old_sidecar = records(tmp_path)
    run, out = invoke(tmp_path, pack, driver, chunks)
    assert run.returncode == 0, run.stderr
    assert b"physical acceptance is NOT verified" in run.stdout
    doc = json.loads(out.read_bytes())
    for key in ("apk_sha256", "fixture_sha256", "benchmark_json_sha256", "app_commit"):
        assert doc[key] == old_sidecar[key]
    assert doc["capture_kind"] == "synthetic"
    for actual, previous in zip(doc["rounds"], old_sidecar["rounds"]):
        for key in ("open_dispatch_ns", "close_dispatch_ns"):
            assert actual[key] == previous[key]
        for key in ("open_frames", "close_frames"):
            assert [{k:v for k,v in f.items() if k != "seq"} for f in actual[key]] == [
                {k:v for k,v in f.items() if k != "seq"} for f in previous[key]]
    before = out.read_bytes()
    second, _ = invoke(tmp_path, pack, driver, chunks, output=out)
    assert second.returncode == 2 and out.read_bytes() == before


@pytest.mark.parametrize("change", [
    lambda d,c: d["rounds"].pop(),
    lambda d,c: d["rounds"][1].update(session=d["rounds"][0]["session"]),
    lambda d,c: d.update(fixture_sha256="0"*64),
    lambda d,c: d["rounds"][0].update(open_dispatch_ns=1),
    lambda d,c: c.pop(0),
    lambda d,c: c.append(copy.deepcopy(c[0])),
    lambda d,c: c[0].update(run=str(uuid.UUID(int=999))),
    lambda d,c: c[0].update(apk_sha256="f"*64),
    lambda d,c: c[0]["frames"][1].update(seq=99),
    lambda d,c: c[0]["frames"][1].update(frame_time_ns=c[0]["frames"][0]["frame_time_ns"]),
    lambda d,c: c[0]["frames"][1].update(composer_visible=False),
    lambda d,c: c[0]["frames"][1].update(same_dialog=False),
    lambda d,c: c[0]["frames"][1].update(ime_bottom_px=-1),
    lambda d,c: c[0]["frames"][1].update(at_ns=c[0]["frames"][0]["at_ns"]),
])
def test_invalid_log_never_writes_sidecar(tmp_path, change):
    pack, driver, chunks, _ = records(tmp_path)
    change(driver, chunks)
    run, out = invoke(tmp_path, pack, driver, chunks)
    assert run.returncode == 2, run.stderr
    assert not out.exists()


def test_idle_state_change_and_truncated_records_refused(tmp_path):
    pack, driver, chunks, _ = records(tmp_path)
    session = driver["rounds"][0]["session"]
    close = driver["rounds"][0]["close_dispatch_ns"]
    # Last frame immediately preceding close is a stable idle frame.
    idle = max((f for c in chunks if c["session"] == session for f in c["frames"] if f["at_ns"] < close),
               key=lambda f: f["at_ns"])
    idle["ime_animating"] = True
    run, out = invoke(tmp_path, pack, driver, chunks)
    assert run.returncode == 2 and not out.exists()
    idle["ime_animating"] = False
    run, out = invoke(tmp_path, pack, driver, chunks, extra="I/FEI9: FEI9_TIMING_FRAMES {")
    assert run.returncode == 2 and not out.exists()


def test_opt_in_source_and_privacy_boundary():
    android = ROOT / "android-native/ime-benchmark"
    driver = (android / "src/main/java/KeyboardBenchmark.kt").read_text()
    target = (android / "target/src/main/java/OfflineActivity.kt").read_text()
    recorder = (android / "target/src/main/java/TimingFrames.kt").read_text()
    assert 'getString("fenverImeTiming") == "true"' in driver
    assert "SystemClock.elapsedRealtimeNanos()" in driver and "SystemClock.elapsedRealtimeNanos()" in target
    assert "frameTimeNanos" in target and "boundsInWindow()" in target
    assert "active.isNotEmpty()" in target and "hasWindowFocus()" in target
    assert "applicationInfo.sourceDir" in target and "splitSourceDirs.isNullOrEmpty()" in target
    assert "Thread {" in recorder and "FEI9_TIMING_FRAMES " in recorder
    assert "fun abort()" in recorder and "frames.size >= 5001" in recorder
    assert "TextFieldValue" not in recorder and "android.permission" not in recorder


def test_future_hosted_probe_gate_source_remains_intact():
    # The existing 0.52 source-bound synthetic harness expects this exact
    # adjacent focus/semantics gate; don't change its default path.
    target = (ROOT / "android-native/ime-benchmark/target/src/main/java/OfflineActivity.kt").read_text()
    gate = """.onFocusChanged {
                        focused = it.isFocused
                        if (focused) started = true
                    }
                    .semantics {
                        if (atEnd && (focused || (!started && probe.state == "hidden"))) {
                            contentDescription = "$HASH/$session/composer:${probe.state}"
                        }
                    }"""
    assert target.count(gate) == 1
