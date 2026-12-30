"""The disposable Windows lifecycle lane cannot run on production or tag refs."""
from copy import deepcopy
from pathlib import Path
import ast
import json
import re
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
FLOW = ROOT / ".github/workflows/windows-real-lifecycle-rehearsal.yml"
BRANCH = "dev/v046-release-rehearsals-20261230"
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
    assert job["env"]["OLD_COMMIT"] == "b689d3f00b359449c2bc2754ab48540125a498e1"
    assert job["env"]["OLD_TREE"] == "fd8bbf2c250a9c568d6bad6f715a45ac328edcdd"
    assert job["env"]["NEW_COMMIT"] == "1dbc79cb74a9f661f0071feebf0d47b56712d736"
    assert job["env"]["NEW_TREE"] == "316713299d7b9e935014a02a21f9fde6678f3176"
    assert job["env"]["NEW_FRONTEND_MARKER"] == "release-marker-v0.46.0"
    assert job["env"]["NEW_FRONTEND_MARKER"] in (ROOT / "backend/app/web/static/app.js").read_text(encoding="utf-8-sig")
    steps = {step["name"]: step for step in job["steps"] if "name" in step}
    scope = steps["Fail closed unless hosted Windows scope and resources are available"]["run"]
    for predicate in ("RUNNER_ENVIRONMENT -ne 'github-hosted'", "PSVersionTable.PSEdition -ne 'Desktop'",
                      "RUNNER_TEMP", "Get-Volume", "8GB", "6GB", "Administrator", "ImageOS -ne 'win22'", "GITHUB_EVENT_NAME -ne 'push'",
                      "GITHUB_REPOSITORY -ne 'abonla599/fenver'", f"GITHUB_REF -ne 'refs/heads/{BRANCH}'",
                      "qa.verify_windows_checkout(os.environ)", "combined QA exact source scope refused",
                      "Parser]::ParseFile", "$parseErrors.Count -ne 0",
                      "test-rehearsal-guard-matches.ps1", "offline mixed action regression failed",
                      "test-rehearsal-health-gate.ps1", "offline exact health gate regression failed",
                      "test-rehearsal-child-exit.ps1", "offline native child exit regression failed"):
        assert predicate in scope
    build = steps["Build two actual onedir packages from frozen source commits"]["run"]
    for predicate in ("refs/tags/v0.45.1^{commit}", "merge-base --is-ancestor", "HEAD^{tree}",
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
        "$Marker = 'release-marker-v0.46.0'",
        "$NewVersion -cne 'v0.46.0'",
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


def test_frozen_source_program_rejects_wrong_tree_bytes_or_shared_marker(tmp_path):
    import hashlib
    import os

    job = _config()["jobs"][JOB]
    env = dict(os.environ, **job["env"])
    build = job["steps"][3]["run"]
    program = build.split("$sourceProgram = @'\n", 1)[1].split("\n'@", 1)[0]

    # Real local Git blobs even in shallow CI. No branch or ref updates.
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args]).decode().strip()

    git("init", "-q")
    git("config", "core.autocrlf", "false")
    path = tmp_path / "backend/app/web/static/app.js"
    path.parent.mkdir(parents=True)
    shared = b"// release-marker-v0.45.1\r\n"
    marker = env["NEW_FRONTEND_MARKER"].encode()

    def snapshot(side, data):
        path.write_bytes(data)
        git("add", "backend/app/web/static/app.js")
        tree = git("write-tree")
        env[side + "_TREE"] = tree
        env[side + "_COMMIT"] = git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                    "commit-tree", tree, "-m", "synthetic fixture")
        env[side + "_JS_SHA256"] = hashlib.sha256(data).hexdigest()

    def check(error=None, **changes):
        run = subprocess.run([sys.executable, "-I", "-"], input=program, cwd=tmp_path,
                             text=True, capture_output=True, timeout=10, env=dict(env, **changes))
        if error is None:
            assert run.returncode == 0, run.stderr
        else:
            assert run.returncode != 0 and error in run.stderr

    snapshot("OLD", shared)
    snapshot("NEW", shared + marker)
    check()
    check("unexpected swap predicate", NEW_FRONTEND_MARKER="release-marker-v0.45.1")
    for side in ("OLD", "NEW"):
        check("wrong source tree", **{side + "_TREE": "0" * 40})
        check("wrong source digest", **{side + "_JS_SHA256": "0" * 64})
    snapshot("NEW", shared + marker * 2)
    check("new source marker mismatch")
    snapshot("NEW", shared)
    check("new source marker mismatch")
    snapshot("OLD", shared + marker.lower())
    check("old source marker mismatch")


def test_exact_frontend_bytes_required_on_both_sides_and_after_restart():
    job = _config()["jobs"][JOB]
    code = (ROOT / "deploy/rehearse-real-windows-lifecycle.ps1").read_text(encoding="ascii")
    for pin in ("OLD_COMMIT", "OLD_TREE", "NEW_COMMIT", "NEW_TREE"):
        assert f"$env:{pin} -cne '{job["env"][pin]}'" in code
    build, run = (step["run"] for step in job["steps"][3:5])
    for side, digest in (
        ("Old", "b1f620f6467d519acd277953dccf19abfa7eb86f03815423920c45b5944e80c7"),
        ("New", "925f44a6d1c974232131d0396fa9fc026da688241401ae1144b20d14f2a48f39"),
    ):
        assert job["env"][side.upper() + "_JS_SHA256"] == digest
        assert "$" + side + "JsHash = '" + digest + "'" in code
    assert "release-marker-v0.45.1" not in build + code
    assert "-OldVersion 'v0.45.1' -NewVersion 'v0.46.0'" in run
    assert build.index("$sourceProgram | & python -I -") < build.index("git worktree add")
    assert build.index("checkout bytes mismatch") < build.index("PyInstaller") < build.index("packaged bytes mismatch")
    for token in ("Assert-Inventory $Path $HasMarker", "Assert-Inventory $Live $cycle.Marker",
                  "Assert-Inventory $added[0].FullName $cycle.Rollback", "Assert-Package $Live $OldVersion $false",
                  "$actual.sha256 -cne $record.package_tree_inventory_sha256", "$env:REHEARSAL_SCANNER_SHA256",
                  "Wait-Health $OldVersion $false", "Wait-Health $cycle.Version $cycle.Marker",
                  "Wait-Health $Version $HasMarker 200", "'-Marker',$Marker", "'-RollbackEvidence'"):
        assert token in code
    assert code.count("Assert-Package $stage $cycle.Version $cycle.Marker") == 2
    wait = code.split("function Wait-Health", 1)[1].split("\n}", 1)[0]
    for token in ("-MaximumRedirection 0", "$js.StatusCode -ne 200", "$js.RawContentStream.ToArray()",
                  "$sha.ComputeHash($bytes)", "if ($HasMarker) { $NewJsHash } else { $OldJsHash }",
                  "if ($served -cne $expected) { throw", "frontend-sha256=$served"):
        assert wait.index(token) < wait.index("return [int]")


FIXTURE = ROOT / "deploy/rehearsal-embedding-fixture.py"


def _assert_fixture_guard(source):
    # Inspect the first executable statement without importing or starting the server.
    main, = (node for node in ast.parse(source).body
             if isinstance(node, ast.FunctionDef) and node.name == "main")
    guard = main.body[0]
    assert isinstance(guard, ast.If) and not guard.orelse
    assert isinstance(guard.test, ast.BoolOp) and isinstance(guard.test.op, ast.Or)
    assert [ast.unparse(term) for term in guard.test.values] == [
        "os.name != 'nt'",
        "os.environ.get('GITHUB_ACTIONS') != 'true'",
        "os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'",
        "os.environ.get('RUNNER_OS') != 'Windows'",
        "os.environ.get('ImageOS') != 'win22'",
        "os.environ.get('GITHUB_EVENT_NAME') != 'push'",
        "os.environ.get('GITHUB_REPOSITORY') != 'abonla599/fenver'",
        f"os.environ.get('GITHUB_REF') != 'refs/heads/{BRANCH}'",
    ]
    assert [ast.unparse(stmt) for stmt in guard.body] == [
        "raise SystemExit('REFUSED: not the isolated Windows rehearsal job')"
    ]


def test_single_rehearsal_ref_across_workflow_harness_and_fixture():
    assert BRANCH == "dev/v046-release-rehearsals-20261230"
    doc = _config()
    _assert_scope(doc)
    scope = doc["jobs"][JOB]["steps"][2]["run"]
    harness = (ROOT / "deploy/rehearse-real-windows-lifecycle.ps1").read_text(encoding="ascii")
    for code, op in ((scope, "-ne"), (harness, "-cne")):
        assert [line.strip() for line in code.splitlines() if "GITHUB_REF" in line] == [
            f"$env:GITHUB_REF {op} 'refs/heads/{BRANCH}' -or"
        ]
    _assert_fixture_guard(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("literal", "invalid"), [
    (f"refs/heads/{BRANCH}", "refs/heads/test/v045-code85-real-windows-lifecycle"),
    (f"refs/heads/{BRANCH}", "refs/heads/main"),
    (f"refs/heads/{BRANCH}", "refs/tags/v0.45.1"),
    ("abonla599/fenver", "other/fenver"),
    ("push", "pull_request"),
    ("github-hosted", "self-hosted"),
    ("Windows", "Linux"),
    ("win22", "win25"),
    ("true", "false"),
])
def test_reject_fixture_guard_drift(literal, invalid):
    source = FIXTURE.read_text(encoding="utf-8")
    assert source.count(f'"{literal}"') == 1
    with pytest.raises(AssertionError):
        _assert_fixture_guard(source.replace(f'"{literal}"', f'"{invalid}"'))


def test_reject_multiple_fixture_refs():
    source = FIXTURE.read_text(encoding="utf-8")
    changed = source.replace(f'!= "refs/heads/{BRANCH}"',
                             f'not in ("refs/heads/{BRANCH}", "refs/heads/main")')
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_fixture_guard(changed)
