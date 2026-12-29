"""Synthetic offline job logs only."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools import backend_ci_digest as digest

ROOT = Path(__file__).resolve().parents[2]
HEAD = "ab" * 20
COMMAND = ('python -m pytest backend/tests/ -q --tb=short --durations=25 '
           '--durations-min=0.5 2>&1 | tee "$RUNNER_TEMP/pytest.log"')
LINES = [
    "Current runner version: synthetic",
    "##[group]Run actions/checkout@v1",
    "##[group]Run actions/setup-python@v1",
    "##[group]Run python -m pip install --upgrade pip",
    "##[group]Run python tools/check_requirements_lock.py backend/requirements.txt backend/requirements.lock",
    "##[group]Run docker build -t ai-sandbox:latest -f docker/sandbox/Dockerfile docker/sandbox",
    "##[group]Run set +e",
    COMMAND,
    "raw_marker",
    "=== slowest 25 durations ===",
    "1.50s call backend/tests/test_sample.py::test_case[node_marker]",
    "0.50s setup backend/tests/test_sample.py::test_case[node_marker]",
    "2 passed, 1 skipped, 1 warning in 4.00s",
    "Post job cleanup.",
    "Cleaning up orphan processes",
]


def log(lines=LINES):
    return "".join(
        f"2025-01-01T00:00:{i:02d}Z {line}\n" for i, line in enumerate(lines)
    ).encode("utf-8-sig")


def parse(data, run=1, job=2, head=HEAD):
    return digest.parse(data, run_id=run, job_id=job, head=head)


def cli(*args, code=0):
    result = subprocess.run(
        [sys.executable, "tools/backend_ci_digest.py", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == code
    for marker in ("raw_marker", "node_marker", "Traceback"):
        assert marker not in result.stdout + result.stderr
    if code:
        assert not result.stdout and result.stderr
    else:
        return json.loads(result.stdout)


def test_cli(tmp_path):
    path = tmp_path / "raw_marker"
    files = []
    for i in (1, 2):
        data = log().replace(b"4.00s", f"{i+2}.00s".encode())
        path.write_bytes(data)
        item = cli("inspect", path, "--run-id", str(i), "--job-id", str(i+2), "--head", HEAD)
        assert (item["run_id"], item["job_id"], item["head"]) == (i, i+2, HEAD)
        assert item["input_sha256"] == hashlib.sha256(data).hexdigest()
        assert item["test_command"] == COMMAND
        assert item["pytest_counts"] == {"passed": 2, "skipped": 1, "warnings": 1}
        assert item["phase_marker_seconds"]["runner_to_summary"] == 12
        assert item["slow_profile"]["by_file_seconds"] == {"test_sample.py": 2}
        assert item["slow_profile"]["by_phase_seconds"] == {"call": 1.5, "setup": 0.5}
        files.append(tmp_path / f"{i}.json")
        files[-1].write_text(json.dumps(item))
    delta, = cli("compare", *files)
    assert delta["observed_pytest_delta_seconds"] == 1
    assert (delta["from_job"], delta["to_job"]) == (3, 4)
    cli("compare", path, *files, code=2)
    cli("inspect", path, "--run-id", "1", "--job-id", "2", code=2)
    cli("inspect", tmp_path / "node_marker", "--run-id", "1", "--job-id", "2",
        "--head", HEAD, code=2)


@pytest.mark.parametrize("index", [*range(8), 12])
def test_required_markers(index):
    with pytest.raises(digest.DigestError):
        parse(log(LINES[:index] + LINES[index+1:]))


@pytest.mark.parametrize("old,new", [
    (COMMAND, COMMAND + " -k sample"),
    (COMMAND, COMMAND.replace("--durations=25", "--durations=1")),
    ("raw_marker", COMMAND),
    ("raw_marker", LINES[12]),
    ("00:00:09Z", "00:00:01Z"),
    ("00:00:09Z", "99:00:09Z"),
    ("slowest 25", "slowest 10"),
    ("1.50s call", "1.50s other"),
    ("backend/tests/test_sample", "other/test_sample"),
    ("4.00s", "80.00s"),
])
def test_invalid_log(old, new):
    with pytest.raises(digest.DigestError):
        parse(log().replace(old.encode(), new.encode()))


def test_partial_failure():
    item = parse(log(LINES[:9] + ["\x1b[31m1 failed in 1.00s\x1b[0m"]))
    assert item["pytest_counts"] == {"failed": 1}
    assert item["slow_profile"] is None
    assert item["phase_marker_seconds"]["runner_to_last_observed_cleanup_marker"] is None


@pytest.mark.parametrize("kwargs", [{"run": True}, {"job": 0}, {"head": HEAD[:7]}, {"head": None}])
def test_identity(kwargs):
    with pytest.raises(digest.DigestError):
        parse(log(), **kwargs)


@pytest.mark.parametrize("key", [
    "head", "run_id", "job_id", "input_sha256", "test_command",
    "pytest_counts", "pytest_seconds", "phase_marker_seconds",
])
def test_missing_field(key):
    other = parse(log().replace(b"4.00", b"3.00"), 3, 4)
    del other[key]
    with pytest.raises(digest.DigestError):
        digest.compare([parse(log()), other])


def test_deduplication():
    first = parse(log())
    with pytest.raises(digest.DigestError):
        digest.compare([first, parse(log(), 3, 4)])
    with pytest.raises(digest.DigestError):
        digest.compare([first, parse(log().replace(b"4.00", b"3.00"), 3, 2)])


def test_phase_order():
    lines = LINES.copy()
    lines[3], lines[4] = lines[4], lines[3]
    with pytest.raises(digest.DigestError):
        parse(log(lines))


@pytest.mark.parametrize("value", [None, -1, True, float("inf"), float("nan")])
def test_invalid_duration(value):
    other = parse(log().replace(b"4.00", b"3.00"), 3, 4)
    other["pytest_seconds"] = value
    with pytest.raises(digest.DigestError):
        digest.compare([parse(log()), other])
