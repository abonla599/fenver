"""Import opt-in same-run numeric Android observations; never run ADB or infer frames.

Accept the complete original FEI9 tagged log and the already packed benchmark.
The only generated file is a validated timing sidecar, not a receipt or proof
of physical provenance. Caller still verifies device, report and run origin.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile
import uuid
import zipfile

import capture
import timing

DRIVER = "FEI9_TIMING_DRIVER "
FRAMES = "FEI9_TIMING_FRAMES "
MAX_LOG_BYTES = 16 * 1024 * 1024
DRIVER_KEYS = {"run", "target_package", "fixture_sha256", "benchmark_version", "rounds"}
ACTION_KEYS = {"session", "phase", "index", "open_dispatch_ns", "close_dispatch_ns"}
CHUNK_KEYS = {"run", "session", "apk_sha256", "chunk", "chunks", "frames"}


def uuid_value(value):
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        return False


def read_records(raw, validator):
    driver = None
    chunks = []
    for line in raw.decode("utf-8").splitlines():
        if DRIVER in line:
            timing.require(driver is None, "multiple driver runs")
            driver = timing.exact_mapping(timing.parse(line.split(DRIVER, 1)[1], validator),
                                          DRIVER_KEYS, "driver record")
        elif FRAMES in line:
            chunks.append(timing.exact_mapping(timing.parse(line.split(FRAMES, 1)[1], validator),
                                                CHUNK_KEYS, "frame chunk"))
    timing.require(driver is not None and chunks and uuid_value(driver["run"]),
                   "missing original timing records")
    return driver, chunks


def flatten(driver, chunks, receipt):
    timing.require(driver["target_package"] == receipt["target_package"] and
                   driver["fixture_sha256"] == receipt["fixture_sha256"] and
                   driver["benchmark_version"] == receipt["benchmark_version"],
                   "driver belongs to a different fixture")
    rounds = driver["rounds"]
    timing.require(isinstance(rounds, list) and len(rounds) == capture.WARMUPS + capture.REPEATS,
                   "missing driver rounds")
    groups = {}
    for item in chunks:
        timing.require(item["run"] == driver["run"] and uuid_value(item["session"]) and
                       item["apk_sha256"] == receipt["apk_sha256"],
                       "foreign run, session or installed APK")
        idx = timing.integer(item["chunk"], "chunk", low=1, high=501)
        count = timing.integer(item["chunks"], "chunks", low=1, high=501)
        frames = item["frames"]
        timing.require(idx <= count and isinstance(frames, list) and 1 <= len(frames) <= 10 and
                       (idx == count or len(frames) == 10), "invalid frame chunk")
        expected, found = groups.setdefault(item["session"], (count, {}))
        timing.require(expected == count and idx not in found, "duplicate/conflicting frame chunk")
        found[idx] = frames
    result = []
    sessions = set()
    prev_frame = None
    for action, observed in zip(rounds, receipt["rounds"]):
        timing.exact_mapping(action, ACTION_KEYS, "driver action")
        session = action["session"]
        timing.require(uuid_value(session) and session not in sessions and session in groups and
                       action["phase"] == observed["phase"] and type(action["index"]) is int and
                       action["index"] == observed["index"], "round session/order differs from receipt")
        sessions.add(session)
        count, found = groups[session]
        timing.require(set(found) == set(range(1, count + 1)), "lost frame chunks")
        frames = [f for i in range(1, count + 1) for f in found[i]]
        timing.require(1 <= len(frames) <= timing.MAX_ROUND_FRAMES,
                       "invalid raw frame sequence")
        for i, frame in enumerate(frames):
            timing.check_frame(frame)
            if i == 0:
                timing.require(frame["seq"] == 1, "raw sequence does not start at one")
            if i:
                timing.after_frame(frame, frames[i - 1], contiguous=True)
            if i == 0 and prev_frame is not None:
                timing.require(frame["at_ns"] > prev_frame["at_ns"] and
                               frame["frame_time_ns"] > prev_frame["frame_time_ns"],
                               "reused or reordered activity timestamps")
        prev_frame = frames[-1]
        result.append((action, frames))
    timing.require(sessions == groups.keys(), "unexpected session frame records")
    return result


def before_action(frames, dispatch, opened):
    timing.integer(dispatch, "dispatch clock", low=1)
    index = next((i for i, f in enumerate(frames) if f["at_ns"] >= dispatch), len(frames))
    timing.require(0 < index < len(frames) and frames[index]["at_ns"] > dispatch,
                   "action outside continuous observation window or ambiguous clock")
    ready = frames[index - 1]
    timing.require(timing.target_frame(ready, opened) and not ready["ime_animating"] and
                   ready["at_ns"] < dispatch <= ready["at_ns"] + timing.TIMEOUT_NS,
                   "action started from an unready frame")
    return index, ready


def first_settled(frames, start, dispatch, opened):
    streak, height = 0, None
    for i in range(start, len(frames)):
        frame = frames[i]
        timing.require(dispatch < frame["at_ns"] <= dispatch + timing.TIMEOUT_NS,
                       "frame before dispatch or after timeout")
        target = timing.target_frame(frame, opened) and not frame["ime_animating"]
        if target:
            next_height = frame["ime_bottom_px"]
            streak = streak + 1 if next_height == height else 1
            height = next_height
        else:
            streak, height = 0, None
        if streak == timing.STABLE:
            return i
    raise timing.TimingError("keyboard did not settle")


def round_sidecar(action, frames, next_seq):
    open_dispatch, close_dispatch = action["open_dispatch_ns"], action["close_dispatch_ns"]
    timing.require(type(open_dispatch) is int and type(close_dispatch) is int and open_dispatch < close_dispatch,
                   "action order invalid")
    start_open, hidden = before_action(frames, open_dispatch, False)
    end_open = first_settled(frames, start_open, open_dispatch, True)
    start_close, visible = before_action(frames, close_dispatch, True)
    timing.require(end_open < start_close, "close started before open settled")
    # The raw stream must be contiguous even during the driver's UI polling.
    # The unmeasured idle gap must remain in the exact same settled state.
    for frame in frames[end_open:start_close]:
        timing.require(timing.target_frame(frame, True) and not frame["ime_animating"] and
                       frame["ime_bottom_px"] == frames[end_open]["ime_bottom_px"],
                       "IME changed during unmeasured idle interval")
    end_close = first_settled(frames, start_close, close_dispatch, False)
    timing.require(end_close == len(frames) - 1, "raw records continue after first closed stable triple")

    def keep(frame):
        nonlocal next_seq
        next_seq += 1
        return {**frame, "seq": next_seq}

    # Sequence counts retained observations across the run. Raw per-session
    # sequence remains intact in the original log and was checked above.
    # Only proven-stable idle frames are omitted; every action frame is kept.
    hidden_out = keep(hidden)
    open_out = [keep(f) for f in frames[start_open:end_open + 1]]
    visible_out = open_out[-1] if end_open == start_close - 1 else keep(visible)
    close_out = [keep(f) for f in frames[start_close:end_close + 1]]
    return {"phase": action["phase"], "index": action["index"], "ready_hidden": hidden_out,
            "open_dispatch_ns": open_dispatch, "open_frames": open_out, "ready_visible": visible_out,
            "close_dispatch_ns": close_dispatch, "close_frames": close_out}, next_seq


def export(pack, log, output):
    validator = timing.load_validator()
    with tempfile.TemporaryDirectory(prefix="fenver-ime-export-") as directory:
        root = Path(directory)
        receipt, meta, _, _ = timing.load_pack(pack, validator, root)
        driver, chunks = read_records(timing.limited_read(log, MAX_LOG_BYTES), validator)
        rounds, seq = [], 0
        for action, frames in flatten(driver, chunks, receipt):
            row, seq = round_sidecar(action, frames, seq)
            rounds.append(row)
        sidecar = {key: receipt[key] for key in timing.IDENTITY_FIELDS - {"benchmark_json_sha256"}}
        sidecar.update(benchmark_json_sha256=meta["benchmark_json_sha256"], schema_version=1,
                       clock=timing.CLOCK, stable_frame_count=timing.STABLE, rounds=rounds)
        raw = capture.encode(sidecar)
        candidate = root / "timing.json"
        candidate.write_bytes(raw)
        timing.load_timing(candidate, receipt, meta, validator)
        # Never overwrite a previous sidecar; validation happens first.
        with Path(output).open("xb") as stream:
            stream.write(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("original_log", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        export(args.pack, args.original_log, args.output)
    except (ValueError, OSError, UnicodeError, OverflowError, zipfile.BadZipFile) as exc:
        print("timing export refused:", exc, file=sys.stderr)
        return 2
    print("validated declared observations; physical acceptance is NOT verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
