"""Compare caller-declared device-monotonic IME observations bound to frame packs.

Read-only host tool. No screenshots, ADB, Android configuration or device proof.
The instrumentation timestamp producer is separate and not implemented here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import tempfile
import zipfile

import capture

NS_PER_MS = 1_000_000
TIMEOUT_NS = 5_000 * NS_PER_MS
MAX_NS = (1 << 63) - 1
MAX_TIMING_BYTES = 4 * 1024 * 1024
MAX_METADATA_BYTES = 64 * 1024
MAX_ROUND_FRAMES = 5_001
STABLE = 3
CLOCK = "android.elapsedRealtimeNanos"
BUNDLE_FIELDS = {"report.json", "report.meta.json", "fixture.json", "receipt.json"}
IDENTITY_FIELDS = {"capture_kind", "target_package", "fixture_sha256",
                   "benchmark_json_sha256", "app_commit", "apk_sha256"}
TIMING_FIELDS = {"schema_version", "clock", "stable_frame_count", "rounds"} | IDENTITY_FIELDS
ROUND_FIELDS = {"phase", "index", "ready_hidden", "open_dispatch_ns",
                "open_frames", "ready_visible", "close_dispatch_ns", "close_frames"}
FRAME_FIELDS = {"seq", "at_ns", "frame_time_ns", "ime_visible", "ime_bottom_px", "ime_animating",
                "composer_visible", "same_dialog"}


class TimingError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise TimingError(message)


def exact_mapping(value, keys, where):
    require(isinstance(value, dict) and value.keys() == keys, f"{where}: missing or unexpected fields")
    return value


def integer(value, where, low=0, high=MAX_NS):
    require(type(value) is int and low <= value <= high, f"{where}: invalid integer")
    return value


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load_validator():
    path = Path(__file__).resolve().parents[3] / "tools/compare_android_frame_evidence.py"
    spec = importlib.util.spec_from_file_location("frame_validator", path)
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    return validator


def parse(raw, validator):
    return json.loads(raw, object_pairs_hook=validator.unique_keys, parse_constant=validator.reject_nonfinite)


def limited_read(path, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, "sidecar exceeds size limit")
    return raw


def load_pack(path, validator, output):
    """Read an exact original pack, never extract arbitrary archive paths."""
    limits = {"report.json": validator.MAX_FILE_BYTES, "report.meta.json": MAX_METADATA_BYTES,
              "receipt.json": MAX_METADATA_BYTES, "fixture.json": len(capture.fixture())}
    with zipfile.ZipFile(path, "r") as archive:
        infos = archive.infolist()
        require(len(infos) == len(BUNDLE_FIELDS) and {i.filename for i in infos} == BUNDLE_FIELDS,
                "unexpected archive entries")
        payload = {}
        for info in infos:
            limit = limits[info.filename]
            require(0 < info.file_size <= limit, "archive entry exceeds size limit")
            with archive.open(info, "r") as stream:
                raw = stream.read(limit + 1)
            require(len(raw) == info.file_size <= limit, "archive entry size mismatch")
            payload[info.filename] = raw

    fixture = payload["fixture.json"]
    require(fixture == capture.fixture(), "keyboard fixture bytes differ")
    plan = json.loads(fixture)
    receipt = exact_mapping(parse(payload["receipt.json"], validator),
                            capture.DECLARED | capture.OBSERVED, "receipt")
    meta = parse(payload["report.meta.json"], validator)
    # The APK itself is not present in the pack. These remain declarations.
    expected = {key: receipt[key] for key in capture.DECLARED}
    for key in ("scenario_id", "scenario_revision", "build_type", "benchmark_class",
                "benchmark_name", "benchmark_version"):
        expected[key] = plan[key]
    expected.update(schema_version=1, benchmark_fixture_sha256=digest(fixture),
                    pre_measurement_warmup_rounds=capture.WARMUPS,
                    benchmark_json_sha256=digest(payload["report.json"]))
    require(capture.encode(meta) == capture.encode(expected), "pack metadata/receipt mismatch")
    require(receipt["target_package"] == plan["target_package"] and
            receipt["fixture_sha256"] == digest(fixture) and
            receipt["benchmark_version"] == plan["benchmark_version"], "receipt fixture mismatch")
    require(capture.encode(receipt["rounds"]) == capture.encode([
        {"phase": phase, "index": i, "states": capture.STATES}
        for phase, count in (("warmup", capture.WARMUPS), ("measure", capture.REPEATS))
        for i in range(1, count + 1)
    ]), "incomplete keyboard journey receipt")
    require(receipt["capture_kind"] in ("synthetic", "physical-device"), "unsupported capture kind")

    report_path = output / "report.json"
    meta_path = output / "report.meta.json"
    report_path.write_bytes(payload["report.json"])
    meta_path.write_bytes(payload["report.meta.json"])
    conditions, _ = validator.load_evidence(report_path, meta_path)
    require(conditions["framework_warmup_iterations"] == capture.WARMUPS and
            conditions["repeat_iterations"] == capture.REPEATS and
            not conditions["benchmark_params"], "unexpected benchmark configuration")
    report_doc = parse(payload["report.json"], validator)
    require(len(report_doc["benchmarks"]) == 1, "expected one isolated benchmark")
    return receipt, meta, report_path, meta_path


def target_frame(frame, opened):
    return (frame["ime_visible"] is opened and
            (frame["ime_bottom_px"] > 0 if opened else frame["ime_bottom_px"] == 0))


def check_frame(frame):
    exact_mapping(frame, FRAME_FIELDS, "frame")
    integer(frame["seq"], "frame sequence", low=1)
    integer(frame["at_ns"], "observation clock", low=1)
    integer(frame["frame_time_ns"], "Choreographer frame clock", low=1)
    integer(frame["ime_bottom_px"], "IME inset", high=32768)
    for name in ("ime_visible", "ime_animating", "composer_visible", "same_dialog"):
        require(type(frame[name]) is bool, "frame state must be observed boolean")
    require(frame["composer_visible"] and frame["same_dialog"], "composer hidden or dialogue changed")
    return frame


def after_frame(frame, previous, contiguous=False):
    # Distinct clocks: frameTimeNanos orders frames, never subtract it from
    # elapsedRealtimeNanos action/observation timestamps.
    seq = frame["seq"]
    require(seq > previous["seq"] and (not contiguous or seq == previous["seq"] + 1),
            "frame order has gaps or duplicates")
    require(frame["frame_time_ns"] > previous["frame_time_ns"], "duplicate or reversed frame time")
    require(frame["at_ns"] > previous["at_ns"], "observation clock reversed")


def ready_frame(frame, previous, opened):
    frame = check_frame(frame)
    require(target_frame(frame, opened) and not frame["ime_animating"], "action started from an unready IME state")
    if previous is not None:
        after_frame(frame, previous)
    return frame


def phase_frames(frames, dispatch, ready, opened):
    """Return first observed target, first stable triple and last frame."""
    require(isinstance(frames, list) and STABLE <= len(frames) <= MAX_ROUND_FRAMES,
            "missing or excessive frame observations")
    previous = ready
    first = None
    streak = 0
    stable_height = None
    for index, frame in enumerate(frames):
        frame = check_frame(frame)
        after_frame(frame, previous, contiguous=True)
        at = frame["at_ns"]
        require(dispatch < at <= dispatch + TIMEOUT_NS, "observation before action or timeout")
        previous = frame
        height = frame["ime_bottom_px"]
        target = target_frame(frame, opened)
        if target and first is None:
            first = at
        # One visibility event or plateau during animation is not completion.
        stable = target and not frame["ime_animating"]
        if stable:
            streak = streak + 1 if stable_height == height else 1
            stable_height = height
        else:
            streak, stable_height = 0, None
        if streak == STABLE:
            require(index == len(frames) - 1, "observations continue after first stable state")
            return first - dispatch, at - dispatch, frame
    raise TimingError("keyboard target did not settle")


def load_timing(path, receipt, meta, validator):
    sidecar = exact_mapping(parse(limited_read(path, MAX_TIMING_BYTES), validator),
                            TIMING_FIELDS, "timing sidecar")
    require(type(sidecar["schema_version"]) is int and sidecar["schema_version"] == 1,
            "unsupported timing schema")
    require(sidecar["clock"] == CLOCK and type(sidecar["stable_frame_count"]) is int and
            sidecar["stable_frame_count"] == STABLE, "wrong timing clock or stability policy")
    expected = {key: receipt[key] for key in IDENTITY_FIELDS - {"benchmark_json_sha256"}}
    expected["benchmark_json_sha256"] = meta["benchmark_json_sha256"]
    require(all(sidecar[key] == expected[key] for key in IDENTITY_FIELDS), "timing belongs to a different pack")

    rounds = sidecar["rounds"]
    require(isinstance(rounds, list) and len(rounds) == capture.WARMUPS + capture.REPEATS,
            "missing timing rounds")
    out = {key: [] for key in ("open_first_observed_ms", "open_settled_ms",
                               "close_first_observed_ms", "close_settled_ms")}
    last_frame = None
    for round_doc, observed in zip(rounds, receipt["rounds"]):
        exact_mapping(round_doc, ROUND_FIELDS, "round")
        require(round_doc["phase"] == observed["phase"] and type(round_doc["index"]) is int and
                round_doc["index"] == observed["index"], "timing round order differs from receipt")
        hidden = ready_frame(round_doc["ready_hidden"], last_frame, False)
        tap = integer(round_doc["open_dispatch_ns"], "open dispatch clock", low=1)
        back = integer(round_doc["close_dispatch_ns"], "close dispatch clock", low=1)
        require(hidden["at_ns"] < tap <= hidden["at_ns"] + TIMEOUT_NS, "invalid open action order")
        first_open, settled_open, last_open = phase_frames(round_doc["open_frames"], tap, hidden, True)
        visible = check_frame(round_doc["ready_visible"])
        # JSON bool/int equality is loose, so compare encoded strict values.
        if capture.encode(visible) != capture.encode(last_open):
            visible = ready_frame(visible, last_open, True)
            require(visible["ime_bottom_px"] == last_open["ime_bottom_px"], "settled inset changed before close")
        require(visible["at_ns"] < back <= visible["at_ns"] + TIMEOUT_NS, "invalid close action order")
        first_close, settled_close, last_frame = phase_frames(round_doc["close_frames"], back, visible, False)
        if round_doc["phase"] == "measure":
            for series, value in zip(out.values(), (first_open, settled_open, first_close, settled_close)):
                series.append(value)
    require(all(len(series) == capture.REPEATS for series in out.values()), "missing measured timing samples")
    return out


def summary(series):
    return {key: {"samples_ms": [n / NS_PER_MS for n in values],
                  "median_ms": statistics.median(values) / NS_PER_MS,
                  "max_ms": max(values) / NS_PER_MS}
            for key, values in series.items()}


def compare(baseline_zip, baseline_timing, candidate_zip, candidate_timing):
    validator = load_validator()
    with tempfile.TemporaryDirectory(prefix="fenver-ime-timing-") as dirname:
        root = Path(dirname)
        a, b = root / "baseline", root / "candidate"
        a.mkdir(); b.mkdir()
        old_receipt, old_meta, old_report, old_meta_path = load_pack(baseline_zip, validator, a)
        new_receipt, new_meta, new_report, new_meta_path = load_pack(candidate_zip, validator, b)
        baseline = load_timing(baseline_timing, old_receipt, old_meta, validator)
        candidate = load_timing(candidate_timing, new_receipt, new_meta, validator)
        comparison = validator.compare(old_report, old_meta_path, new_report, new_meta_path)
        if comparison["status"] != "comparable":
            return {"status": "not_comparable", "differences": comparison["differences"],
                    "physical_acceptance_verified": False}
    deltas = {key: {"median_ms": (statistics.median(candidate[key]) - statistics.median(values)) / NS_PER_MS,
                    "max_ms": (max(candidate[key]) - max(values)) / NS_PER_MS}
              for key, values in baseline.items()}
    return {"status": "comparable", "evidence_kind": old_receipt["capture_kind"],
            "provenance": "caller-declared device-monotonic observations; original instrumentation unverified",
            "physical_acceptance_verified": False, "scenario_id": "keyboard-open-close",
            "baseline": summary(baseline), "candidate": summary(candidate), "delta_ms": deltas}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline_pack", "baseline_timing", "candidate_pack", "candidate_timing"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.baseline_pack, args.baseline_timing, args.candidate_pack, args.candidate_timing)
    except (TimingError, ValueError, TypeError, KeyError, OSError, RuntimeError, ImportError,
            zipfile.BadZipFile, NotImplementedError, OverflowError, RecursionError) as exc:
        # Never echo raw evidence, such as user-supplied values or local paths.
        result = {"status": "invalid",
                  "reason": str(exc) if isinstance(exc, TimingError) else "cannot validate packed evidence",
                  "physical_acceptance_verified": False}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0 if result["status"] == "comparable" else 2


if __name__ == "__main__":
    sys.exit(main())
