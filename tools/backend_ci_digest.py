"""Read an already obtained FENVER Backend Tests job log. No network or CI actions.

Use externally verified identifiers and keep inputs and outputs outside the repo.
  python tools/backend_ci_digest.py inspect JOB.log --run-id RUN --job-id JOB --head SHA
  python tools/backend_ci_digest.py compare FIRST.json SECOND.json

Save inspect stdout as JSON for comparison in argument order. Missing profile
or cleanup data stays unknown. The log cannot authenticate its supplied IDs.
"""
import argparse
import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024
COMMAND = ('python -m pytest backend/tests/ -q --tb=short --durations=25 '
           '--durations-min=0.5 2>&1 | tee "$RUNNER_TEMP/pytest.log"')
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d\d:\d\d:\d\d(?:\.\d+)?Z) (.*)$")
SUMMARY = re.compile(r"^([0-9]+ [a-z ]+(?:, [0-9]+ [a-z ]+)*) in (\d+(?:\.\d+)?)s(?: \([^)]*\))?$")
TOKENS = re.compile(r"^(\d+) (passed|failed|skipped|xfailed|xpassed|error|errors|warning|warnings|subtests passed|subtests failed|subtests skipped)$")
ROW = re.compile(r"^(\d+(?:\.\d+)?)s\s+(call|setup|teardown)\s+backend/tests/(?:[A-Za-z0-9_]+/)*(test_[A-Za-z0-9_]+\.py)::.*$")
ROW_ANY = re.compile(r"^\S+s\s+(?:(?:call|setup|teardown)\s+|\S+\s+.*::)")
HEADER = re.compile(r"^=+ slowest (\d+) durations =+$")


class DigestError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise DigestError(message)


def seconds(a, b):
    return round((b - a).total_seconds(), 2)


def parse(data, *, run_id, job_id, head):
    require(type(run_id) is int and run_id > 0 and type(job_id) is int and job_id > 0,
            "run/job IDs must be positive externally verified integers")
    require(isinstance(head, str) and re.fullmatch(r"[a-f0-9]{40}", head), "head must be exact SHA")
    require(isinstance(data, bytes) and 0 < len(data) <= MAX_BYTES, "bounded nonempty log required")
    rows = []
    for line in data.decode("utf-8-sig", errors="replace").splitlines():
        m = STAMP.fullmatch(ANSI.sub("", line))
        if m:
            try:
                stamp = datetime.fromisoformat(m[1].replace("Z", "+00:00"))
            except ValueError as exc:
                raise DigestError("invalid timestamp") from exc
            rows.append((stamp, m[2].strip()))
    require(rows and all(b[0] >= a[0] for a, b in zip(rows, rows[1:])), "timestamp sequence missing or regressed")

    def one(predicate, label):
        indices = [i for i, (_, m) in enumerate(rows) if predicate(m)]
        require(len(indices) == 1, label + " must occur exactly once")
        return indices[0]

    def matches(prefix):
        return lambda s: s.startswith(prefix)

    runner = one(matches("Current runner version:"), "runner start")
    checkout = one(matches("##[group]Run actions/checkout@"), "checkout")
    py = one(matches("##[group]Run actions/setup-python@"), "setup-python")
    install = one(lambda s: s == "##[group]Run python -m pip install --upgrade pip", "install")
    lock = one(lambda s: s == "##[group]Run python tools/check_requirements_lock.py backend/requirements.txt backend/requirements.lock", "lock")
    image = one(lambda s: s == "##[group]Run docker build -t ai-sandbox:latest -f docker/sandbox/Dockerfile docker/sandbox", "sandbox image")
    invocation = one(matches("python -m pytest "), "pytest command")
    require(rows[invocation][1] == COMMAND, "unfiltered pytest command required")
    groups = [i for i, (_, m) in enumerate(rows[:invocation]) if m.startswith("##[group]Run ")]
    require(groups, "test step marker missing")
    test = groups[-1]
    # Do not conflate group markers printed by GitHub with CPU execution times.
    require(runner < checkout < py < install < lock < image < test <= invocation,
            "phase markers missing or reordered")
    candidates = []
    for i, (_, s) in enumerate(rows[invocation + 1:], invocation + 1):
        m = SUMMARY.fullmatch(s.strip("= "))
        if not m:
            continue
        pairs = [TOKENS.fullmatch(t) for t in m[1].split(", ")]
        if not all(pairs):
            continue
        counts = {}
        for p in pairs:
            key = {"warning": "warnings", "error": "errors"}.get(p[2], p[2]).replace(" ", "_")
            require(key not in counts, "duplicate pytest count")
            counts[key] = int(p[1])
        if not any(k in counts for k in ("passed", "failed", "errors", "skipped", "xfailed", "xpassed")):
            continue
        candidates.append((i, counts, float(m[2])))
    require(len(candidates) == 1, "terminal pytest summary missing, unrecognized or ambiguous")
    finish, counts, pytest_seconds = candidates[0]
    require(pytest_seconds >= 0 and pytest_seconds <= seconds(rows[test][0], rows[finish][0]) + 2,
            "pytest duration inconsistent with observed window")
    cleanups = [i for i, (_, m) in enumerate(rows) if m == "Post job cleanup."]
    endmarks = [i for i, (_, m) in enumerate(rows) if m == "Cleaning up orphan processes"]
    cleanup = cleanups[0] if cleanups and all(i > finish for i in cleanups) else None
    last = endmarks[0] if len(endmarks) == 1 and cleanup is not None and endmarks[0] >= cleanup else None

    headers = [(i, int(HEADER.fullmatch(m)[1])) for i, (_, m) in enumerate(rows) if HEADER.fullmatch(m)]
    require(len(headers) <= 1, "multiple duration profiles in one log")
    profile = None
    if headers:
        h, n = headers[0]
        require(n == 25 and invocation < h < finish, "unexpected profile limit/order")
        by_file = defaultdict(float)
        by_phase = defaultdict(float)
        count = 0
        total = 0.0
        for _, line in rows[h + 1:finish]:
            m = ROW.fullmatch(line)
            if not m:
                require(not ROW_ANY.match(line), "unrecognized slow-phase row; digest withheld")
                continue
            value, phase, filename = float(m[1]), m[2], m[3]
            require(math.isfinite(value) and value >= 0.5, "invalid duration")
            total += value
            count += 1
            by_file[filename] += value
            by_phase[phase] += value
        require(math.isfinite(total) and count <= n, "slow profile exceeds declared limit")
        profile = {"limit": n, "observed_rows": count, "observed_seconds": round(total, 2),
                 "observed_share_of_pytest_wall_pct": round(100 * total / pytest_seconds, 2) if pytest_seconds else None,
                 "by_file_seconds": dict(sorted(((k, round(v, 2)) for k, v in by_file.items()), key=lambda x:(-x[1], x[0]))),
                 "by_phase_seconds": {k:round(v, 2) for k, v in sorted(by_phase.items())},
                 "interpretation": "observed top phases only; not complete file timings, CPU share or causation"}
    def ts(i):
        return rows[i][0]

    elapsed = {"runner_to_checkout_marker": seconds(ts(runner), ts(checkout)),
             "checkout_marker_to_setup_python_marker": seconds(ts(checkout), ts(py)),
             "setup_python_marker_to_install_marker": seconds(ts(py), ts(install)),
             "dependency_install_marker_to_lock_marker": seconds(ts(install), ts(lock)),
             "lock_marker_to_image_marker": seconds(ts(lock), ts(image)),
             "sandbox_image_marker_to_test_marker": seconds(ts(image), ts(test)),
             "runner_to_test_marker": seconds(ts(runner), ts(test)),
             "test_marker_to_summary": seconds(ts(test), ts(finish)),
             "runner_to_summary": seconds(ts(runner), ts(finish)),
             "summary_to_last_observed_cleanup_marker": seconds(ts(finish), ts(last)) if last is not None else None,
             "runner_to_last_observed_cleanup_marker": seconds(ts(runner), ts(last)) if last is not None else None}
    return {"schema": "fenver-offline-backend-ci-digest-v2", "run_id": run_id, "job_id": job_id, "head": head,
            "input_sha256": hashlib.sha256(data).hexdigest(), "input_bytes": len(data),
            "test_command": COMMAND,
            "pytest_seconds": pytest_seconds, "pytest_counts": counts, "phase_marker_seconds": elapsed,
            "slow_profile": profile, "job_conclusion": "verify from official job API; not inferred from text",
            "unknown": ["runner CPU utilization", "memory peak", "queue delay", "actual billable runner seconds", "cache hit rate", "causal speedup"],
            "interpretation": "observed timestamp intervals, not CPU or billing time; no release authorization"}


def validate_digest_for_comparison(x):
    require(isinstance(x, dict), "digest object required")
    require(x.get("schema") == "fenver-offline-backend-ci-digest-v2"
            and x.get("test_command") == COMMAND,
            "incomparable schemas or suite commands")

    def numeric(v):
        return type(v) in (float, int) and math.isfinite(v) and v >= 0

    require(type(x.get("run_id")) is int and x["run_id"] > 0
            and type(x.get("job_id")) is int and x["job_id"] > 0, "invalid digest identity")
    require(isinstance(x.get("head"), str) and re.fullmatch(r"[a-f0-9]{40}", x["head"]),
            "invalid digest head")
    require(isinstance(x.get("input_sha256"), str) and re.fullmatch(r"[a-f0-9]{64}", x["input_sha256"]),
            "invalid digest checksum")
    phases = x.get("phase_marker_seconds")
    require(numeric(x.get("pytest_seconds")) and isinstance(phases, dict)
            and numeric(phases.get("dependency_install_marker_to_lock_marker")),
            "missing or invalid comparison duration")
    counts = x.get("pytest_counts")
    require(isinstance(counts, dict) and counts and all(type(v) is int and v >= 0 for v in counts.values())
            and any(k in counts for k in ("passed", "failed", "errors", "skipped", "xfailed", "xpassed")),
            "missing or invalid comparison counts")


def compare(items):
    require(len(items) >= 2, "at least two digests")
    for x in items:
        validate_digest_for_comparison(x)
    require(len({x["job_id"] for x in items}) == len(items), "duplicate run/job")
    require(len({x["input_sha256"] for x in items}) == len(items), "duplicate input under different identifiers")
    install = "dependency_install_marker_to_lock_marker"
    out = []
    for a, b in zip(items, items[1:]):
        before = a["pytest_seconds"]
        after = b["pytest_seconds"]
        out.append({"from_job": a["job_id"], "to_job": b["job_id"],
                    "from_run": a["run_id"], "to_run": b["run_id"], "from_head": a["head"], "to_head": b["head"],
                    "observed_pytest_delta_seconds": round(after - before, 2),
                    "observed_pytest_delta_pct": round((after - before) / before * 100, 2) if before else None,
                    "observed_dependency_install_delta_seconds": round(b["phase_marker_seconds"][install] - a["phase_marker_seconds"][install], 2),
                    "passed_delta": b["pytest_counts"].get("passed", 0) - a["pytest_counts"].get("passed", 0),
                    "interpretation": "observed differences only; workload/runner/cache variation unknown; no causal improvement claim"})
    return out


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help for usage.\n")


def main():
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect", allow_abbrev=False)
    inspect.add_argument("log", type=Path)
    inspect.add_argument("--run-id", type=int, required=True)
    inspect.add_argument("--job-id", type=int, required=True)
    inspect.add_argument("--head", required=True)
    sub.add_parser("compare").add_argument("digests", type=Path, nargs="+")
    args = ap.parse_args()
    try:
        if args.command == "inspect":
            with args.log.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
            result = parse(data, run_id=args.run_id, job_id=args.job_id, head=args.head)
        else:
            result = compare([json.loads(p.read_text(encoding="utf-8")) for p in args.digests])
        output = json.dumps(result, allow_nan=False, indent=2, sort_keys=True)
    except DigestError as exc:
        ap.exit(2, f"digest unavailable: {exc}\n")
    except (OSError, ValueError, OverflowError, RecursionError):
        ap.exit(2, "digest unavailable: unreadable or invalid input\n")
    print(output)


if __name__ == "__main__":
    main()
