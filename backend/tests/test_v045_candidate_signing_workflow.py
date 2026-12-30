"""Code85 candidate-only lane: no real key, signed APK, network or dispatch."""
import base64
import hashlib
from pathlib import Path
import subprocess
import sys
import os

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import verify_v045_candidate_dispatch as lane
import preflight_v045_promotion as gate
import preflight_v045_candidate as draft
from backend.tests.test_v045_promotion_preflight import candidate, ci_records, context, put, commit, identity, git


WORKFLOW = ROOT / ".github/workflows/release-apk.yml"
REF = "refs/heads/" + gate.BRANCH
JOB = "code85_candidate"


def workflow():
    return yaml.safe_load(WORKFLOW.read_text())


def test_historical_scope_and_release_steps_are_byte_equivalent():
    old = yaml.safe_load(subprocess.check_output(
        ["git", "-C", str(ROOT), "show", draft.PUBLISHED_HEAD + ":.github/workflows/release-apk.yml"],
        text=True))
    new = workflow()
    for job in ("scope", "release"):
        assert old["jobs"][job]["steps"] == new["jobs"][job]["steps"]
        for key in ("needs", "outputs", "runs-on"):
            assert old["jobs"][job].get(key) == new["jobs"][job].get(key)
    predicate = "github.ref != '" + REF + "' && github.ref != 'refs/tags/v0.45.0'"
    assert new["jobs"]["scope"]["if"] == (predicate
            + " && github.ref != 'refs/heads/release-prep/v0460-final-code86-candidate'"
            + " && github.ref != 'refs/tags/v0.46.0'"
            + " && github.ref != 'refs/heads/dev/v046-final-publication-20261230'")
    # The unchanged release job needs successful scope. GHA implicitly
    # skips dependent jobs when a dependency is skipped (no always()).
    assert new["jobs"]["release"]["if"] == old["jobs"]["release"]["if"]
    assert new["jobs"]["release"]["needs"] == "scope"
    assert "always()" not in new["jobs"]["release"]["if"]
    # Even if the legacy job were misrouted, its old exact pre-sign gate
    # independently rejects code85; this is not a new approval path.


def test_only_exact_code85_dispatch_job_and_read_only_permissions():
    job = workflow()["jobs"][JOB]
    assert job["if"] == ("github.event_name == 'workflow_dispatch' && "
                         "github.repository == 'abonla599/fenver' && "
                         "github.ref == '" + REF + "'")
    assert job["permissions"] == {"contents": "read", "actions": "read"}
    assert "needs" not in job
    assert job["concurrency"]["cancel-in-progress"] is False
    steps = job["steps"]
    assert steps[0]["with"]["persist-credentials"] is False
    assert steps[0]["with"]["fetch-depth"] == 0
    assert steps[0]["with"]["ref"] == "${{ github.sha }}"
    named = {step["name"]: step for step in steps if "name" in step}
    names = list(named)
    verify = "Verify code85 dispatch and authoritative CI"
    sign = "Build exact code85 candidate with existing signing key"
    stage = "Recheck and stage official code85 candidate"
    upload = "Upload code85 candidate only"
    assert names.index(verify) + 1 == names.index(sign)
    assert names.index(sign) < names.index(stage) < names.index(upload)
    assert steps.index(named[verify]) + 1 == steps.index(named[sign])  # no action between gate and keys
    assert "tools/verify_v045_candidate_dispatch.py verify" in named[verify]["run"]
    assert "tools/verify_v045_candidate_dispatch.py stage" in named[stage]["run"]
    assert named[upload]["with"]["name"] == gate.ARTIFACT
    assert named[upload]["with"]["path"].splitlines() == [
        "candidate-output/" + gate.APK, "candidate-output/" + gate.APK + ".sha256"]
    assert named[upload]["with"]["if-no-files-found"] == "error"
    assert not named[upload]["with"].get("overwrite", False)
    assert all(not s.get("continue-on-error") for s in steps)
    assert not steps[0].get("if") and not named[verify].get("if")
    for step in steps:
        if step is steps[0] or step is named[verify]:
            continue
        assert step["if"] == "inputs.candidate_sign == true"
    body = "\n".join(step.get("run", "") for step in steps)
    for forbidden in ("gh release", "git tag", "git push", "--publish", "deploy/", "GITHUB_ENV",
                      "SIGNATURE_GUARD_EXEMPT", "assembleDebug"):
        assert forbidden not in body
    assert all("contents: write" not in str(step) for step in steps)
    assert set(named[sign]["env"]) == {
        "KEY_B64", "APK_KEYSTORE_PASSWORD", "APK_KEY_ALIAS", "APK_KEY_PASSWORD", "EXPECTED_SHA"}
    legacy_pin = next(step["env"]["EXPECTED_SHA"]
                      for step in workflow()["jobs"]["release"]["steps"]
                      if "EXPECTED_SHA" in step.get("env", {}))
    assert named[sign]["env"]["EXPECTED_SHA"] == legacy_pin
    for step in steps:
        if step is named[sign]:
            continue
        assert "secrets.APK_" not in str(step)


@pytest.mark.parametrize("path", ["build-native-apk.yml", "web-mobile-browser.yml"])
def test_signing_workflow_change_triggers_ordinary_exact_head_ci(path):
    doc = yaml.safe_load((ROOT / ".github/workflows" / path).read_text())
    triggers = doc.get("on", doc.get(True))
    assert "workflow_dispatch" in triggers
    paths = triggers["push"]["paths"]
    assert ".github/workflows/" + path in paths
    assert paths.count(".github/workflows/release-apk.yml") == 1


def test_optional_inputs_preserve_old_dispatch_and_never_enter_shell():
    doc = workflow()
    triggers = doc.get("on", doc.get(True))
    inputs = triggers["workflow_dispatch"]["inputs"]
    assert set(inputs) == {"expected_commit", "expected_tree", "expected_android_tree",
                           "ci_backend", "ci_android", "ci_web", "ci_secret", "ci_cloud",
                           "ci_guardian", "candidate_sign"}
    assert inputs["candidate_sign"]["type"] == "boolean"
    assert inputs["candidate_sign"]["default"] is False and not inputs["candidate_sign"]["required"]
    assert all(not v.get("required") and v["type"] == "string"
               for key, v in inputs.items() if key != "candidate_sign")
    steps = doc["jobs"][JOB]["steps"]
    assert all("inputs." not in step.get("run", "") for step in steps)
    assert any("cache-disabled" in step.get("with", {}) and step["with"]["cache-disabled"] is True
               for step in steps)


def fixture_env(source):
    env = context(REF, source)
    env.update(
        GITHUB_REPOSITORY_ID=str(lane.OFFICIAL_REPO_ID), GITHUB_REF_TYPE="branch",
        GITHUB_REF_NAME=gate.BRANCH, GITHUB_WORKFLOW_REF=f"{gate.REPO}/{gate.WORKFLOW}@{REF}",
        GITHUB_WORKFLOW_SHA=source["commit"], GITHUB_RUN_ID="100", GITHUB_RUN_ATTEMPT="1",
        GITHUB_SERVER_URL="https://github.com", GITHUB_API_URL="https://api.github.com",
        V045_EXPECTED_COMMIT=source["commit"], V045_EXPECTED_TREE=source["tree"],
        V045_EXPECTED_ANDROID_TREE=source["android_tree"], V045_CANDIDATE_SIGN="false",
    )
    for n, key in enumerate(lane.CI_ID_INPUTS, 10):
        env[key] = str(n)
    return env


def api_records(source):
    repo = {"id": lane.OFFICIAL_REPO_ID, "full_name": gate.REPO}
    data = {
        lane.BRANCH_PATH: {"ref": REF, "object": {"type": "commit", "sha": source["commit"]}},
        lane.TAG_MATCH_PATH: [],
        "actions/runs/100": dict(id=100, run_attempt=1, event="workflow_dispatch",
            status="in_progress", conclusion=None, workflow_id=gate.WORKFLOW_ID, path=gate.WORKFLOW,
            head_sha=source["commit"], head_branch=gate.BRANCH, repository=repo, head_repository=repo),
    }
    for row in ci_records(source):
        row["repository"] = repo.copy()
        row["head_repository"] = repo.copy()
        data[f"actions/runs/{row['id']}"] = row
    return data


def mock_api(monkeypatch, source):
    rows = api_records(source)
    calls = []
    def read(path):
        calls.append(path)
        return rows[path]
    monkeypatch.setattr(lane, "api", read)
    return rows, calls


def test_candidate_preflight_verifies_real_git_and_current_official_records(candidate, monkeypatch):
    root, source = candidate
    rows, calls = mock_api(monkeypatch, source)
    assert lane.verify_dispatch(root, fixture_env(source)) == source
    assert set(calls) == set(rows)
    assert calls.count(lane.BRANCH_PATH) == calls.count(lane.TAG_MATCH_PATH) == 2
    assert len(calls) == len(rows) + 2
    assert git(root, "status", "--porcelain") == ""


@pytest.mark.parametrize("key,value", [
    ("GITHUB_REPOSITORY", "fake/fenver"), ("GITHUB_REPOSITORY_ID", "1"),
    ("GITHUB_EVENT_NAME", "push"), ("GITHUB_REF_TYPE", "tag"),
    ("GITHUB_REF", "refs/tags/v0.45.0"), ("GITHUB_REF_NAME", "main"),
    ("GITHUB_WORKFLOW_REF", "wrong"), ("GITHUB_WORKFLOW_SHA", "a"*40),
    ("GITHUB_RUN_ID", "1; echo unsafe"), ("GITHUB_RUN_ATTEMPT", "0"),
    ("GITHUB_SERVER_URL", "https://fake.invalid"), ("GITHUB_API_URL", "https://fake.invalid"),
    ("V045_EXPECTED_TREE", "a"*40), ("V045_EXPECTED_ANDROID_TREE", "b"*40),
    ("V045_EXPECTED_COMMIT", "c"*40), ("V045_CI_BACKEND", "1/../../fake"),
    ("V045_CI_WEB", "10"), ("V045_CANDIDATE_SIGN", "yes"),
])
def test_invalid_dispatch_input_or_context_rejected_before_api(candidate, monkeypatch, key, value):
    root, source = candidate
    env = fixture_env(source)
    env[key] = value
    monkeypatch.setattr(lane, "api", lambda _: pytest.fail("API before exact local context"))
    with pytest.raises(ValueError):
        lane.verify_dispatch(root, env)


@pytest.mark.parametrize("mutation", [
    "moved-branch", "wrong-ref", "tag-exists", "bad-tag-response", "wrong-run-attempt",
    "wrong-run-workflow", "wrong-run-repo", "run-not-active", "wrong-run-branch",
    "failed-ci", "wrong-ci-head", "wrong-ci-workflow", "wrong-ci-repo",
])
def test_official_api_mismatch_fails_closed(candidate, monkeypatch, mutation):
    root, source = candidate
    rows, calls = mock_api(monkeypatch, source)
    if mutation == "moved-branch": rows[lane.BRANCH_PATH]["object"]["sha"] = "a"*40
    elif mutation == "wrong-ref": rows[lane.BRANCH_PATH]["ref"] = "refs/heads/main"
    elif mutation == "tag-exists": rows[lane.TAG_MATCH_PATH] = [{"ref": "refs/tags/"+gate.TAG}]
    elif mutation == "bad-tag-response": rows[lane.TAG_MATCH_PATH] = {}
    elif mutation == "wrong-run-attempt": rows["actions/runs/100"]["run_attempt"] = 2
    elif mutation == "wrong-run-workflow": rows["actions/runs/100"]["workflow_id"] = 1
    elif mutation == "wrong-run-repo": rows["actions/runs/100"]["head_repository"] = {"id": 1, "full_name": gate.REPO}
    elif mutation == "run-not-active": rows["actions/runs/100"]["status"] = "completed"
    elif mutation == "wrong-run-branch": rows["actions/runs/100"]["head_branch"] = "main"
    elif mutation == "failed-ci": rows["actions/runs/10"]["conclusion"] = "failure"
    elif mutation == "wrong-ci-head": rows["actions/runs/10"]["head_sha"] = "a"*40
    elif mutation == "wrong-ci-workflow": rows["actions/runs/10"]["workflow_id"] = 0
    elif mutation == "wrong-ci-repo": rows["actions/runs/10"]["repository"] = {"id": 1, "full_name": gate.REPO}
    with pytest.raises(ValueError):
        lane.verify_dispatch(root, fixture_env(source))


def test_api_helper_requests_only_pinned_host_and_route(monkeypatch):
    def run(args, **kwargs):
        assert args == ["gh", "api", "--hostname", "github.com", "--method", "GET",
                        "repos/abonla599/fenver/actions/runs/12"]
        assert kwargs["capture_output"] and kwargs["timeout"] == 60
        return subprocess.CompletedProcess(args, 0, b'{"id":12}', b"")
    monkeypatch.setattr(lane.subprocess, "run", run)
    assert lane.api("actions/runs/12") == {"id": 12}


@pytest.mark.parametrize("response", [b'{"id":1,"id":2}', b"not json"])
def test_api_malformed_or_duplicate_records_refused(monkeypatch, response):
    monkeypatch.setattr(lane.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([],0,response,b""))
    with pytest.raises(ValueError):
        lane.api("actions/runs/12")


def test_api_error_and_arbitrary_route_refused(monkeypatch):
    monkeypatch.setattr(lane.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([],1,b"",b"synthetic error"))
    with pytest.raises(ValueError, match="API"):
        lane.api("actions/runs/12")
    monkeypatch.setattr(lane.subprocess, "run", lambda *a, **k: pytest.fail("arbitrary API path"))
    with pytest.raises(ValueError):
        lane.api("https://fake.invalid")
    with pytest.raises(ValueError):
        lane.api("actions/runs/12?field=wrong")


def stage_fixture(candidate, monkeypatch):
    root, source = candidate
    put(root, ".gitignore", "/android-native/app/build/\n/candidate-output/\n")
    source = commit(root)
    data = b"SYNTHETIC NOT A SIGNED APK"
    apk = put(root, lane.BUILT_APK, data)
    rows, calls = mock_api(monkeypatch, source)
    monkeypatch.setattr(gate, "sdk_verify", lambda path: path.read_bytes() == data or pytest.fail("wrong file bytes"))
    return root, source, apk, data, rows, calls


def test_stage_rechecks_source_api_and_exact_two_outputs(candidate, monkeypatch):
    root, source, apk, data, rows, calls = stage_fixture(candidate, monkeypatch)
    signing_env = dict(fixture_env(source), V045_CANDIDATE_SIGN="true")
    result = lane.stage_candidate(root, signing_env)
    assert set(calls) == set(rows)
    output = root / "candidate-output"
    assert {p.name for p in output.iterdir()} == {gate.APK, gate.APK + ".sha256"}
    assert (output / gate.APK).read_bytes() == data
    sha = hashlib.sha256(data).hexdigest()
    assert (output / (gate.APK + ".sha256")).read_text() == f"{sha}  {gate.APK}\n"
    assert result == (len(data), sha)
    with pytest.raises((ValueError, FileExistsError)):
        lane.stage_candidate(root, signing_env)


@pytest.mark.parametrize("scenario", ["changed-branch", "wrong-cert", "symlink", "parent-symlink", "empty-apk", "stale-folder"])
def test_stage_never_accepts_wrong_source_or_artifact(candidate, monkeypatch, tmp_path, scenario):
    root, source, apk, data, rows, calls = stage_fixture(candidate, monkeypatch)
    if scenario == "changed-branch": rows[lane.BRANCH_PATH]["object"]["sha"] = "a"*40
    elif scenario == "wrong-cert":
        def bad(_): raise ValueError("synthetic wrong official certificate")
        monkeypatch.setattr(gate, "sdk_verify", bad)
    elif scenario == "symlink":
        outside = put(tmp_path, "outside.apk", data)
        apk.unlink()
        apk.symlink_to(outside)
    elif scenario == "parent-symlink":
        moved = root / "android-native/app/build/alias"
        apk.parent.rename(moved)
        apk.parent.symlink_to(moved, target_is_directory=True)
    elif scenario == "empty-apk": apk.write_bytes(b"")
    elif scenario == "stale-folder": put(root, "candidate-output/stale.apk", b"stale")
    with pytest.raises((ValueError, OSError)):
        lane.stage_candidate(root, dict(fixture_env(source), V045_CANDIDATE_SIGN="true"))
    assert not (root / "candidate-output" / gate.APK).exists()


def signing_shell():
    return next(s["run"] for s in workflow()["jobs"][JOB]["steps"]
                if s.get("name") == "Build exact code85 candidate with existing signing key")


@pytest.mark.parametrize("scenario", ["success", "gradle-failure", "wrong-digest", "missing-secret", "verify-only"])
def test_signing_shell_uses_only_synthetic_fixture_and_cleans_key(tmp_path, scenario):
    # No real key or signing command. A fake gradle executable checks its
    # temporary key lease and emits synthetic sensitive-looking text which
    # must never reach the captured workflow output.
    fixture = b"synthetic key test only"
    runner_temp = tmp_path / "runner"
    runner_temp.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gradle = bin_dir / "gradle"
    gradle.write_text("""#!/bin/sh
set -eu
test -z "${KEY_B64+x}"
test -f "$APK_KEYSTORE"
test "$(stat -c %a "$APK_KEYSTORE")" = 600
printf '%s' "$APK_KEYSTORE" > "$RUNNER_TEMP/called"
printf '%s\n' "synthetic-sensitive-marker-$APK_KEYSTORE_PASSWORD"
exit "${FAKE_GRADLE_EXIT}"
""")
    gradle.chmod(0o755)
    expected = hashlib.sha256(fixture).hexdigest()
    env = dict(PATH=str(bin_dir)+os.pathsep+os.environ["PATH"],
               RUNNER_TEMP=str(runner_temp), KEY_B64=base64.b64encode(fixture).decode(),
               EXPECTED_SHA=expected, V045_CANDIDATE_SIGN="false" if scenario=="verify-only" else "true",
               APK_KEYSTORE_PASSWORD="fixture-secret",
               APK_KEY_ALIAS="fixture-alias", APK_KEY_PASSWORD="fixture-password",
               FAKE_GRADLE_EXIT="1" if scenario=="gradle-failure" else "0")
    if scenario == "wrong-digest": env["EXPECTED_SHA"] = "0"*64
    if scenario == "missing-secret": env["APK_KEY_PASSWORD"] = ""
    result = subprocess.run(["bash","-c",signing_shell()], env=env, cwd=tmp_path, capture_output=True,text=True)
    assert (result.returncode==0) is (scenario=="success")
    assert "fixture-secret" not in result.stdout+result.stderr
    assert "fixture-alias" not in result.stdout+result.stderr
    assert "synthetic-sensitive-marker" not in result.stdout+result.stderr
    called = runner_temp / "called"
    if scenario in ("success","gradle-failure"):
        key = Path(called.read_text())
        assert key.parent == runner_temp and not key.exists()
    else:
        assert not called.exists()
    assert not list(runner_temp.glob("fenver-code85-key-*"))


@pytest.mark.parametrize("argv", [["publish"], ["verify", "--ci", "forged.json"],
                                  ["stage", "--archive", "forged.zip"], ["--pre-tag"]])
def test_no_external_receipt_or_publish_entry_point(argv):
    with pytest.raises(SystemExit) as failure:
        lane.main(argv)
    assert failure.value.code != 0


def test_verify_only_dispatch_refuses_stage_before_network(candidate, monkeypatch):
    root, source = candidate
    monkeypatch.setattr(lane, "api", lambda _: pytest.fail("verify-only cannot stage"))
    with pytest.raises(ValueError, match="verify-only"):
        lane.stage_candidate(root, fixture_env(source))


def test_old_installers_still_independently_refuse_code85_release_ref():
    import promote_v043_candidate as old43
    import promote_v044_candidate as old44
    declaration = 'versionName "0.45.0"\nversionCode 85'
    for old in (old43, old44):
        with pytest.raises(ValueError):
            old.validate_dispatch_declarations(declaration, REF)
        with pytest.raises(ValueError):
            old.validate_installer_tag(declaration, "refs/tags/v0.45.0")


def test_branch_moves_while_ci_is_being_verified(candidate, monkeypatch):
    root, source = candidate
    rows = api_records(source)
    calls = []
    def read(path):
        calls.append(path)
        if path == lane.BRANCH_PATH and calls.count(path) > 1:
            return {"ref": REF, "object": {"type": "commit", "sha": "f"*40}}
        return rows[path]
    monkeypatch.setattr(lane, "api", read)
    with pytest.raises(ValueError, match="branch moved"):
        lane.verify_dispatch(root, fixture_env(source))


def test_swapped_ci_inputs_cannot_substitute_other_workflow(candidate, monkeypatch):
    root, source = candidate
    mock_api(monkeypatch, source)
    env = fixture_env(source)
    env["V045_CI_BACKEND"], env["V045_CI_WEB"] = env["V045_CI_WEB"], env["V045_CI_BACKEND"]
    with pytest.raises(ValueError, match="named official workflows"):
        lane.verify_dispatch(root, env)


def test_verified_candidate_mutation_during_sdk_read_refused(candidate, monkeypatch):
    root, source, apk, data, rows, calls = stage_fixture(candidate, monkeypatch)
    # Synthetic mutation in verifier: real stage should not trust the previous
    # hash if the bytes change while SDK verification is being performed.
    monkeypatch.setattr(gate, "sdk_verify", lambda path: path.write_bytes(b"modified"))
    with pytest.raises(ValueError, match="verified APK bytes changed"):
        lane.stage_candidate(root, dict(fixture_env(source), V045_CANDIDATE_SIGN="true"))
    assert not (root / "candidate-output").exists()
