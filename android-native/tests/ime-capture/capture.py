"""Offline FEI-9 keyboard fixture and single-run evidence intake. Never contacts a device."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import zipfile


TARGET = "xyz.fenever.assistant.native.staging.p8afeba6a2bcfaf73dd9c388a.imebench"
CLASS = "xyz.fenever.assistant.imebench.KeyboardBenchmark"
METHOD = "openClose"
WARMUPS = 5
REPEATS = 5
STATES = ["composer:hidden", "composer:visible", "composer:hidden"]
DECLARED = {"capture_kind", "device_label", "ime_package", "ime_version", "refresh_hz",
            "measurement_conditions", "app_version", "app_commit", "apk_sha256"}
OBSERVED = {"target_package", "fixture_sha256", "benchmark_version", "rounds"}


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def fixture():
    return encode({
        "scenario_id": "keyboard-open-close", "scenario_revision": "offline-chat-v1",
        "target_package": TARGET, "benchmark_class": CLASS, "benchmark_name": METHOD,
        "benchmark_version": "1.3.4", "build_type": "imeBenchmark",
        "compilation": "Partial(Disable,5)", "warmups": WARMUPS, "iterations": REPEATS,
        "messages": [{"role": role, "text": f"合成消息 {i:03d} · {role} · 固定长度文本"}
                     for i in range(1, 61) for role in ("user", "assistant")],
        "setup": ["reset-offline", "scroll-to-end", STATES[0]],
        "measure": ["tap-composer", STATES[1], "back", STATES[2]],
        "timeout_ms_per_state": 5000,
    })


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def metadata(receipt, apk, report):
    plan = json.loads(fixture())
    check(isinstance(receipt, dict) and receipt.keys() == DECLARED | OBSERVED,
          "unexpected or missing receipt fields")
    for key in ("target_package", "benchmark_version"):
        check(receipt[key] == plan[key], f"unexpected {key}")
    check(receipt["fixture_sha256"] == digest(fixture()), "fixture mismatch")
    check(receipt["capture_kind"] in ("synthetic", "physical-device"), "unsupported capture kind")
    check(encode(receipt["rounds"]) == encode([{"phase": phase, "index": i, "states": STATES}
                                for phase, count in (("warmup", WARMUPS), ("measure", REPEATS))
                                for i in range(1, count + 1)]), "incomplete keyboard journey")
    check(isinstance(receipt["apk_sha256"], str), "invalid expected digest")
    sha = hashlib.sha256()
    with apk.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    check(apk.stat().st_size and receipt["apk_sha256"] == sha.hexdigest(), "APK mismatch")
    meta = {key: receipt[key] for key in DECLARED}
    for key in ("scenario_id", "scenario_revision", "build_type", "benchmark_class",
                "benchmark_name", "benchmark_version"):
        meta[key] = plan[key]
    return dict(meta, schema_version=1, benchmark_fixture_sha256=digest(fixture()),
                pre_measurement_warmup_rounds=WARMUPS, benchmark_json_sha256=digest(report))


def pack(args):
    path = Path(__file__).resolve().parents[3] / "tools/compare_android_frame_evidence.py"
    if not path.is_file():
        raise ImportError
    spec = importlib.util.spec_from_file_location("frame_validator", path)
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)

    receipt, _ = validator.read_json(args.receipt)
    with args.report.open("rb") as stream:
        raw = stream.read(validator.MAX_FILE_BYTES + 1)
    check(len(raw) <= validator.MAX_FILE_BYTES, "oversize report")
    meta = metadata(receipt, args.apk, raw)
    with tempfile.TemporaryDirectory() as directory:
        report = Path(directory) / "report.json"
        sidecar = Path(directory) / "report.meta.json"
        report.write_bytes(raw)
        sidecar.write_bytes(encode(meta))
        conditions, _ = validator.load_evidence(report, sidecar)
        check(conditions["framework_warmup_iterations"] == WARMUPS and
              conditions["repeat_iterations"] == REPEATS and
              not conditions["benchmark_params"], "unexpected benchmark configuration")
        doc, _ = validator.read_json(report)
        check(len(doc["benchmarks"]) == 1, "expected one isolated benchmark")
        with args.output.open("xb") as out, zipfile.ZipFile(out, "w") as archive:
            archive.writestr(report.name, raw)
            archive.writestr(sidecar.name, encode(meta))
            archive.writestr("fixture.json", fixture())
            archive.writestr("receipt.json", encode(receipt))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("output", type=Path)
    intake = commands.add_parser("pack")
    for name in ("report", "receipt", "apk", "output"):
        intake.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            with args.output.open("xb") as stream:
                stream.write(fixture())
            print("fixture_sha256", digest(fixture()))
        else:
            pack(args)
            print("Packaged caller-declared evidence. Device and APK origin unverified.")
    except ImportError:
        parser.error("pack requires the reviewed tools/compare_android_frame_evidence.py")
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, KeyError):
        parser.error("invalid evidence, unreadable input or unavailable output")


if __name__ == "__main__":
    sys.exit(main())
