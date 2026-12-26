"""The disposable Windows lifecycle lane cannot run on production or tag refs."""
from copy import deepcopy
from pathlib import Path
import json
import re
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
FLOW = ROOT / ".github/workflows/windows-real-lifecycle-rehearsal.yml"
BRANCH = "test/v044-code84-real-windows-lifecycle"
GUARD = (f"github.event_name == 'push' && github.ref == 'refs/heads/{BRANCH}'"
         " && github.repository == 'abonla599/fenver'")
JOB = "windows-real-lifecycle"


def _config():
    return yaml.load(FLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def _assert_scope(doc):
    assert doc["on"] == {"push": {"branches": [BRANCH]}}
    assert doc["permissions"] == {"contents": "read"}
    assert set(doc["jobs"]) == {JOB}
    job = doc["jobs"][JOB]
    assert job["if"] == GUARD
    assert job["runs-on"] == "windows-2022"
    assert 0 < int(job["timeout-minutes"]) <= 65
    assert "environment" not in job and "permissions" not in job
    assert job["defaults"] == {"run": {"shell": "powershell"}}
    assert not any("continue-on-error" in step for step in job["steps"])
    assert all("env" not in step for step in job["steps"])
    assert not any("secrets." in str(value) for value in job.values())
    checkout = job["steps"][0]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"fetch-depth": "0", "persist-credentials": "false"}


def test_exact_branch_runner_permissions_and_scope():
    _assert_scope(_config())


@pytest.mark.parametrize("mutation", [
    "main", "tag", "self-hosted", "writable-token", "no-branch-job-guard",
    "secret-environment", "credential-persistence", "skip-on-failure",
])
def test_scope_rejects_unsafe_workflow_mutations(mutation):
    doc = deepcopy(_config())
    job = doc["jobs"][JOB]
    if mutation == "main":
        doc["on"]["push"]["branches"].append("main")
    elif mutation == "tag":
        doc["on"]["push"]["tags"] = ["v*"]
    elif mutation == "self-hosted":
        job["runs-on"] = "self-hosted"
    elif mutation == "writable-token":
        doc["permissions"]["contents"] = "write"
    elif mutation == "no-branch-job-guard":
        job["if"] = "always()"
    elif mutation == "secret-environment":
        job["environment"] = "production"
    elif mutation == "credential-persistence":
        job["steps"][0]["with"]["persist-credentials"] = "true"
    elif mutation == "skip-on-failure":
        job["steps"][-2]["continue-on-error"] = "true"
    with pytest.raises(AssertionError):
        _assert_scope(doc)


def test_actual_packaged_sources_and_evidence_are_fail_closed():
    job = _config()["jobs"][JOB]
    assert job["env"]["OLD_COMMIT"] == "8ba03053d55176348e61c8a7b1979f7fbc5c3d53"
    assert job["env"]["OLD_TREE"] == "5006c22d9ca5c59f98e28aea380f2e090a822005"
    assert job["env"]["NEW_COMMIT"] == "c71a9cce94034896d4c08390c9763aee345d6af8"
    assert job["env"]["NEW_TREE"] == "504e87c5b952a5fd286a7f742b39af1a0c01ae0f"
    assert job["env"]["NEW_FRONTEND_MARKER"] == "release-marker-v0.44.0"
    assert job["env"]["NEW_FRONTEND_MARKER"] in (ROOT / "backend/app/web/static/app.js").read_text(encoding="utf-8-sig")
    steps = {step["name"]: step for step in job["steps"] if "name" in step}
    scope = steps["Fail closed unless hosted Windows scope and resources are available"]["run"]
    for predicate in ("RUNNER_ENVIRONMENT -ne 'github-hosted'", "PSVersionTable.PSEdition -ne 'Desktop'",
                      "RUNNER_TEMP", "Get-Volume", "8GB", "6GB", "Administrator", "ImageOS -ne 'win22'", "GITHUB_EVENT_NAME -ne 'push'",
                      "GITHUB_REPOSITORY -ne 'abonla599/fenver'", f"GITHUB_REF -ne 'refs/heads/{BRANCH}'",
                      "Parser]::ParseFile", "$parseErrors.Count -ne 0",
                      "test-rehearsal-guard-matches.ps1", "offline mixed action regression failed",
                      "test-rehearsal-health-gate.ps1", "offline exact health gate regression failed",
                      "test-rehearsal-child-exit.ps1", "offline native child exit regression failed"):
        assert predicate in scope
    build = steps["Build two actual onedir packages from frozen source commits"]["run"]
    for predicate in ("refs/tags/v0.43.0^{commit}", "merge-base --is-ancestor", "HEAD^{tree}",
                      "git worktree add --detach", "--require-hashes", "--only-binary=:all:",
                      "-m pip check", "-m PyInstaller run_backend.spec", "run_backend.exe",
                      "_internal\\version.txt", "NEW_FRONTEND_MARKER", "provenance.json", "package_tree_inventory_sha256",
                      "FILE_ATTRIBUTE_REPARSE_POINT", "content.update(chunk)",
                      "old source marker mismatch", "new source marker mismatch", "marker_kind"):
        assert predicate in build
    assert len(re.findall(r"(?m)^\S+==\S+ --hash=sha256:[0-9a-f]{64}$", build)) == 5
    assert int(steps["Build two actual onedir packages from frozen source commits"]["timeout-minutes"]) == 36
    assert int(steps["Actual forward swap, rollback, and forward recovery"]["timeout-minutes"]) == 24
    assert int(job["timeout-minutes"]) == 65
    run = steps["Actual forward swap, rollback, and forward recovery"]["run"]
    for predicate in ("powershell.exe -NoProfile -ExecutionPolicy Bypass -File",
                      "rehearse-real-windows-lifecycle.ps1", "old-dist\\run_backend",
                      "new-dist\\run_backend", "-EvidenceDir", "$env:CI = 'false'",
                      "$env:USE_FAKE_STORE = 'false'", "provenance.json",
                      "$LASTEXITCODE -ne 0"):
        assert predicate in run
    archive = steps["Archive only isolated rehearsal evidence"]
    assert archive["if"] == "always()"
    assert archive["with"]["if-no-files-found"] == "error"
    assert archive["with"]["retention-days"] == "3"
    assert archive["with"]["path"].splitlines() == [
        "${{ runner.temp }}/fenver-real-lifecycle-${{ github.run_id }}-${{ github.run_attempt }}/provenance.json",
        "${{ runner.temp }}/fenver-real-lifecycle-${{ github.run_id }}-${{ github.run_attempt }}/evidence/",
    ]
    assert "gh release" not in FLOW.read_text(encoding="utf-8")


def test_package_inventory_detects_changed_dependency_and_rejects_links(tmp_path):
    build = next(step["run"] for step in _config()["jobs"][JOB]["steps"]
                 if step.get("name") == "Build two actual onedir packages from frozen source commits")
    program = build.split("$inventoryProgram = @'\n", 1)[1].split("\n'@", 1)[0]
    package = tmp_path / "run_backend"
    package.mkdir()
    (package / "run_backend.exe").write_bytes(b"synthetic EXE fixture")
    dll = package / "dependency.dll"
    dll.write_bytes(b"version one")

    def scan():
        return subprocess.run([sys.executable, "-c", program, str(package)],
                              capture_output=True, text=True, timeout=10)

    first = scan()
    assert first.returncode == 0, first.stderr
    prior = json.loads(first.stdout)
    assert prior["files"] == 2
    dll.write_bytes(b"version two")
    second = scan()
    assert second.returncode == 0, second.stderr
    assert json.loads(second.stdout)["sha256"] != prior["sha256"]

    link = package / "unsafe-link"
    try:
        link.symlink_to(dll)
    except (OSError, NotImplementedError):
        # Windows test environments might not permit creating a symlink. The
        # hosted workflow checks actual reparse attributes before packaging.
        return
    rejected = scan()
    assert rejected.returncode != 0
    assert "reparse point" in rejected.stderr


def test_harness_runtime_guard_matches_workflow_if_harness_is_present():
    # Different agents authored these two files in isolated worktrees.
    # Integrated checkout must exercise the same exact branch/repo/event.
    harness = ROOT / "deploy/rehearse-real-windows-lifecycle.ps1"
    if not harness.is_file():
        return
    code = harness.read_text(encoding="utf-8-sig")
    for predicate in (
        "$env:GITHUB_EVENT_NAME -cne 'push'",
        "$env:GITHUB_REPOSITORY -cne 'abonla599/fenver'",
        f"$env:GITHUB_REF -cne 'refs/heads/{BRANCH}'",
        "$env:RUNNER_ENVIRONMENT -cne 'github-hosted'",
        "$env:ImageOS -ne 'win22'",
        "$Marker = 'release-marker-v0.44.0'",
        "$NewVersion -cne 'v0.44.0'",
    ):
        assert predicate in code

def test_scheduler_restart_requires_fresh_window_and_post_stop_metadata():
    """Do not treat a stale/future Scheduler snapshot as a periodic restart."""
    code = (ROOT / "deploy/rehearse-real-windows-lifecycle.ps1").read_text(encoding="utf-8-sig")
    window = code.split("function Test-QuietPeriodicWindow", 1)[1].split("function Test-PeriodicCompletion", 1)[0]
    done = code.split("function Test-PeriodicCompletion", 1)[1].split("function Assert-ScheduledRestart", 1)[0]
    stop = code.split("function Assert-ScheduledRestart", 1)[1].split("\ntry {", 1)[0]
    for guard in ("$Guard.State -eq 'Ready'", "$Guard.Settings.Enabled", "$Info.LastTaskResult -eq 0",
                  "$Info.LastRunTime -le $Now", "$Info.NextRunTime -gt $Info.LastRunTime", ".TotalSeconds -ge 15"):
        assert guard in window
    for guard in ("$Guard.State -eq 'Ready'", "$Guard.Settings.Enabled", "$After.LastTaskResult -eq 0",
                  "$After.LastRunTime -gt $Before.LastRunTime", "$After.LastRunTime -ge $Stopped",
                  "$After.LastRunTime -le $Now"):
        assert guard in done
    assert stop.count("Test-QuietPeriodicWindow") == 2
    assert stop.index("Test-QuietPeriodicWindow", stop.index("Test-QuietPeriodicWindow") + 1) < stop.index("Stop-OwnProcesses")
    assert stop.index("Stop-OwnProcesses") < stop.index("Wait-Health") < stop.index("Test-PeriodicCompletion")
    assert "Start-ScheduledTask" not in stop
    assert "$newPid -eq $PriorPid" in stop and "$newEntries.Count -ne 1" in stop
    assert "SCHEDULER-OBSERVED" in stop and "Assert-Data" in stop
