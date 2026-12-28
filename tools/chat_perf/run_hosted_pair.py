"""Exact two-revision synthetic FEI-38 sampling on one standard hosted runner."""
import hashlib
import importlib.metadata
import json
import math
import os
import platform
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

BRANCH = "refs/heads/qa/fei38-web-perf-29cb2d7-20261229"
BASE = "85ebf45889bf0c5063fa99b1e50e8c2e60f1b73b"
CURRENT = "29cb2d7db76ceda70dc40b0a824a18383f43c51a"
CAPTURE = "d3b7f5a37046daf400b06ca780f584efd3df2cea0faab842b0a1cf34b015f143"
FIXTURE = "5d7b2683fb29ee9c6603382a7196ee2b42ee9388741c27e23ef103f53ec3f9c0"
BROWSER = "151.0.7922.34"
PLAYWRIGHT = "1.62.0"
LIMIT = 128 * 1024
FIXTURE_PATH = "android-native/tests/ime-capture/capture.py"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_host():
    require(os.environ.get("CI") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("GITHUB_REF") == BRANCH and os.geteuid() != 0, "dedicated standard hosted runner required")
    require(os.environ.get("HOST_NETNS") and os.readlink("/proc/self/ns/net") != os.environ["HOST_NETNS"],
            "a separate network namespace is required")
    require(os.environ.get("HOME") == os.environ["RUNNER_TEMP"] + "/fei38-home", "isolated home required")
    require(not subprocess.check_output(["ip", "route"], text=True).strip(), "unexpected network route")
    interfaces = subprocess.check_output(["ip", "-o", "link", "show"], text=True).splitlines()
    require(len(interfaces) == 1 and interfaces[0].split(":")[1].strip() == "lo", "only loopback is allowed")


def prepare(base, current):
    for root, head in ((base, BASE), (current, CURRENT)):
        require(git(root, "rev-parse", "HEAD") == head and not git(root, "status", "--porcelain"),
                "wrong or dirty product checkout")
        fixture = subprocess.check_output([sys.executable, "-I", "-c",
                                           "import runpy,sys;sys.stdout.buffer.write(runpy.run_path(sys.argv[1])['fixture']())",
                                           str(root / FIXTURE_PATH)])
        require(hashlib.sha256(fixture).hexdigest() == FIXTURE, "fixture differs")
    tool = current / "tools/chat_perf"
    require(sha(tool / "capture.py") == CAPTURE, "capture tool differs")
    require(sha(base / "tools/compare_android_frame_evidence.py") ==
            sha(current / "tools/compare_android_frame_evidence.py"), "percentile helper differs")
    baseline_tool = base / "tools/chat_perf"
    require(not baseline_tool.exists(), "unexpected pre-existing baseline tool")
    baseline_tool.mkdir()
    for filename in ("README.md", "capture.py", "test_capture.py"):
        shutil.copy2(tool / filename, baseline_tool / filename)
    require(sha(baseline_tool / "capture.py") == CAPTURE and not git(base, "diff", "--name-only", "HEAD"),
            "tracked baseline source changed")
    return {label: {"head": git(root, "rev-parse", "HEAD"), "tree": git(root, "rev-parse", "HEAD^{tree}")}
            for label, root in (("baseline", base), ("candidate", current))}


def metrics(data):
    s = data["summary"]
    result = {"empty_ready_ms": data["empty_ready_ms"], "long_ready_ms": data["long_ready_ms"],
              "send_first_dom_ms": s["long_send"]["first_dom_ms"], "retry_first_dom_ms": s["long_retry"]["first_dom_ms"],
              "send_chars_per_s": s["long_send"]["end_to_end_chars_per_s"],
              "retry_chars_per_s": s["long_retry"]["end_to_end_chars_per_s"],
              "send_raf_p95_ms": s["long_send"]["raf_p95_ms"], "send_raf_max_ms": s["long_send"]["raf_max_ms"],
              "stop_to_clear_ms": s["long_cancel"]["stop_to_clear_ms"],
              "peak_js_heap_bytes": max(v["peak_js_heap_bytes"] for v in s.values()),
              "reading_delta_px": abs(data["reading"]["settled"]["top"] - data["reading"]["anchor"]["top"])}
    require(all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in result.values()), "invalid metric")
    require(result["reading_delta_px"] <= 2, "reading anchor moved")
    return result


def validate(data, head, python_version=platform.python_version()):
    require(data["schema"] == "qa51-web-v1" and data["head"] == head
            and data["capture_sha256"] == CAPTURE and data["fixture_sha256"] == FIXTURE, "wrong run identity")
    require(data["browser"] == BROWSER and data["playwright"] == PLAYWRIGHT and data["python"] == python_version
            and data["os"] == platform.platform() and data["viewport"] == [1280, 800] and data["delay_ms"] == 15, "different run conditions")
    require(data["proofs"]["send"] == data["proofs"]["cancel"] and
            data["proofs"]["retry"] == data["proofs"]["reload"] and
            data["proofs"]["send"] != data["proofs"]["retry"], "projection chain mismatch")
    return metrics(data)


def report(groups):
    require(set(groups) == {"baseline", "candidate"} and all(len(rows) == 5 for rows in groups.values()),
            "five completed rounds per revision required")
    result = {}
    for label, rows in groups.items():
        require(all(set(row) == set(rows[0]) for row in rows), "metric names differ")
        result[label] = {k: {"median": statistics.median(row[k] for row in rows),
                             "min": min(row[k] for row in rows), "max": max(row[k] for row in rows)}
                         for k in rows[0]}
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    check_host()
    base, current, out = map(lambda x: Path(x).resolve(), sys.argv[1:])
    require(out == Path(os.environ["RUNNER_TEMP"]) / "fei38-evidence" and out.is_dir() and not any(out.iterdir()),
            "fresh dedicated output required")
    status = {"status": "in_progress", "capture_kind": "hosted-synthetic-web",
              "physical_benchmark_blocked": True, "control_sha": os.environ["CONTROL_SHA"], "completed": []}
    status_path = out / "status.json"
    write_json(status_path, status)
    try:
        status["products"] = prepare(base, current)
        status["conditions"] = {"python": platform.python_version(), "playwright": importlib.metadata.version("playwright"),
                                "os": platform.platform(), "cpu_count": len(os.sched_getaffinity(0)),
                                "memory_total": next(line.strip() for line in Path("/proc/meminfo").read_text().splitlines()
                                                     if line.startswith("MemTotal:")),
                                "image_os": os.environ.get("HOST_IMAGE_OS"), "image_version": os.environ.get("HOST_IMAGE_VERSION"),
                                "capture_sha256": CAPTURE, "fixture_sha256": FIXTURE}
        with (out / "tool-unit.log").open("w") as log:
            subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tools/chat_perf", "-v"],
                           cwd=current, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=30)
        roots = {"baseline": (base, BASE), "candidate": (current, CURRENT)}
        groups = {label: [] for label in roots}
        for pair in range(1, 6):
            labels = ("baseline", "candidate") if pair % 2 else ("candidate", "baseline")
            for label in labels:
                root, head = roots[label]
                name = f"pair{pair}-{label}"
                pending = out / (name + ".stdout")
                with pending.open("wb") as raw, (out / (name + ".log")).open("wb") as log:
                    subprocess.run([sys.executable, "tools/chat_perf/capture.py"], cwd=root,
                                   stdout=raw, stderr=log, timeout=75, check=True)
                require(0 < pending.stat().st_size <= LIMIT, "invalid raw record size")
                data = json.loads(pending.read_bytes())
                metric = validate(data, head)
                pending.rename(out / (name + ".json"))
                groups[label].append(metric)
                status["completed"].append({"pair": pair, "product": label, "head": head})
                write_json(status_path, status)
        write_json(out / "summary.json", {"kind": status["capture_kind"], "products": status["products"],
                                          "conditions": status["conditions"], "rounds_per_product": 5,
                                          "statistics": report(groups), "note": "Descriptive paired environment only; no performance thresholds or physical evidence."})
        status["status"] = "completed"
    except Exception as exc:
        status["status"] = "failed"
        status["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        write_json(status_path, status)
        with (out / "SHA256SUMS").open("w") as manifest:
            for path in sorted(out.iterdir()):
                if path.name != "SHA256SUMS" and path.is_file():
                    manifest.write(f"{sha(path)}  {path.name}\n")


if __name__ == "__main__":
    main()
