"""Code86 source and CI gate tests. All API responses/APK bytes synthetic."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import preflight_v046_candidate as draft
import preflight_v045_promotion as previous
import verify_v046_candidate_dispatch as lane
from backend.tests.test_v045_promotion_preflight import put, git, commit, identity, render_changelog


def workflow():
    return yaml.safe_load((ROOT / previous.WORKFLOW).read_text())


REF = "refs/heads/" + lane.BRANCH
JOB = "code86_candidate"


def test_old_lanes_and_guarded_new_lane():
    old = yaml.safe_load(subprocess.check_output(
        ["git", "-C", str(ROOT), "show", "340dd1b7532781e8b358bae876b2cdfbffd8ce8a:" + previous.WORKFLOW],
        text=True))
    new = workflow()
    for key in ("release", "code85_candidate", "code85_check", "code85_publish"):
        assert old["jobs"][key] == new["jobs"][key]
    assert old["jobs"]["scope"]["steps"] == new["jobs"]["scope"]["steps"]
    assert new["jobs"]["scope"]["if"] == (old["jobs"]["scope"]["if"] +
        " && github.ref != '" + REF + "' && github.ref != 'refs/tags/v0.46.0'"
        + " && github.ref != 'refs/heads/dev/v046-final-publication-20261230'")
    assert new["jobs"]["release"]["needs"] == "scope"
    assert "always()" not in new["jobs"]["release"]["if"]
    blocked = new["jobs"]["code86_tag_closed"]
    assert bloqueado(blocked)
    job = new["jobs"][JOB]
    assert job["if"] == ("github.event_name == 'workflow_dispatch' && "
                         "github.repository == 'abonla599/fenver' && github.ref == '" + REF + "'")
    assert job["permissions"] == {"contents": "read", "actions": "read"}
    assert job["concurrency"]["cancel-in-progress"] is False
    assert not job.get("needs")
    inputs = new.get("on", new.get(True))["workflow_dispatch"]["inputs"]
    assert len(inputs) == 10 and inputs["candidate_sign"]["default"] is False
    assert all(not x.get("required") for x in inputs.values())
    assert set(job["env"]) == set(lane.SOURCE_INPUTS.values()) | set(lane.CI_ID_INPUTS) | {"V046_CANDIDATE_SIGN"}
    steps = job["steps"]
    assert steps[0]["with"] == {"ref": "${{ github.sha }}", "fetch-depth": 0, "persist-credentials": False}
    named = {s["name"]: s for s in steps if "name" in s}
    verify, sign, stage, upload = (
        named["Verify code86 dispatch and authoritative CI"],
        named["Build exact code86 candidate with existing signing key"],
        named["Recheck and stage official code86 candidate"],
        named["Upload code86 candidate only"],
    )
    assert steps.index(verify) + 1 == steps.index(sign)
    assert steps.index(sign) + 1 == steps.index(stage)
    assert steps.index(stage) + 1 == steps.index(upload)
    assert verify["run"] == "python3 tools/verify_v046_candidate_dispatch.py verify"
    assert stage["run"] == "python3 tools/verify_v046_candidate_dispatch.py stage"
    for step in steps:
        assert not step.get("continue-on-error")
        assert "inputs." not in step.get("run", "")
        assert step.get("if") == (None if step in (steps[0], verify) else "inputs.candidate_sign == true")
        if step is not sign:
            assert "secrets.APK_" not in str(step)
    old_pin = next(s["env"]["EXPECTED_SHA"] for s in old["jobs"]["code85_candidate"]["steps"]
                   if "EXPECTED_SHA" in s.get("env", {}))
    assert sign["env"]["EXPECTED_SHA"] == old_pin
    assert 'trap \'rm -f -- "$key"\' EXIT' in sign["run"] and "umask 077" in sign["run"]
    assert upload["with"]["name"] == "fenver-0.46.0-code86-signed-candidate"
    assert upload["with"]["path"].splitlines() == ["candidate-output/" + lane.APK,
                                                    "candidate-output/" + lane.APK + ".sha256"]
    assert upload["with"]["if-no-files-found"] == "error" and not upload["with"].get("overwrite")
    body = "\n".join(s.get("run", "") for s in steps)
    assert all(x not in body for x in ("git push", "git tag", "gh release", "--publish", "deploy/", "GITHUB_ENV"))


def bloqueado(job):
    return (job["if"] == ("github.event_name == 'push' && github.repository == 'abonla599/fenver' "
                           "&& github.ref == 'refs/tags/v0.46.0'")
            and job["permissions"] == {"contents": "read", "actions": "read"}
            and len(job["steps"]) == 1 and "exit 1" in job["steps"][0]["run"]
            and "secrets." not in str(job))


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    # Real signed previous seed+pin from the exact already released source.
    # Build a small independent Git history for mutations, not a fake signature.
    root = tmp_path / "candidate"
    root.mkdir()
    git(root, "init")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    for name in (previous.SEED, previous.PIN, previous.NOTE, previous.NATIVE_GUIDE,
                 previous.USER_GUIDE, previous.README, draft.SERVICE_NOTE):
        put(root, name, previous.git_bytes(ROOT, "show", draft.PUBLISHED + ":" + name))
    put(root, previous.GRADLE, 'versionName "0.45.0"\nversionCode 85\n')
    put(root, "backend/app/web/static/app.js", "/* release-marker-v0.45.0 */\n")
    put(root, ".gitignore", "/android-native/app/build/\n/candidate-output/\n")
    render_changelog(root)
    baseline = commit(root)
    monkeypatch.setattr(draft, "PUBLISHED", baseline["commit"])
    monkeypatch.setattr(draft, "PUBLISHED_TREE", baseline["tree"])
    monkeypatch.setattr(draft, "BASE", baseline["commit"])
    monkeypatch.setattr(draft, "BASE_TREE", baseline["tree"])
    put(root, previous.GRADLE, 'versionName "0.46.0"\nversionCode 86\n')
    put(root, "backend/app/web/static/app.js", "/* release-marker-v0.46.0 */\n")
    put(root, draft.NOTE, "# v0.46.0\n<!-- scope: installer -->\n<!-- publication: draft -->\n"
        "候选草稿\n## 修复了什么\n- fixture\n")
    source = commit(root)
    return root, source


def api_records(source):
    repo = {"id": lane.OFFICIAL_REPO_ID, "full_name": previous.REPO}
    records = {
        lane.BRANCH_PATH: {"ref": REF, "object": {"type": "commit", "sha": source["commit"]}},
        lane.TAG_MATCH_PATH: [],
        "actions/runs/100": dict(id=100, workflow_id=previous.WORKFLOW_ID, run_attempt=1,
            path=previous.WORKFLOW, event="workflow_dispatch", status="in_progress",
            conclusion=None, head_branch=lane.BRANCH, head_sha=source["commit"],
            repository=repo, head_repository=repo),
    }
    for number, path in enumerate(lane.CI_ID_INPUTS.values(), 10):
        wid, name, job, required = lane.CI_WORKFLOWS[path]
        records[f"actions/runs/{number}"] = dict(id=number, workflow_id=wid, name=name,
            path=path, run_attempt=1, event="push", status="completed", conclusion="success",
            head_branch=lane.BRANCH, head_sha=source["commit"], repository=repo, head_repository=repo)
        records[f"actions/runs/{number}/attempts/1/jobs?per_page=100"] = {
            "total_count": 1, "jobs": [{"name": job, "run_id": number, "head_sha": source["commit"],
                "status": "completed", "conclusion": "success", "steps": [
                    {"name": step, "status": "completed", "conclusion": "success"} for step in required]}]}
    return records


def env_for(source, sign=False):
    env = dict(GITHUB_REPOSITORY=previous.REPO, GITHUB_REPOSITORY_ID=str(lane.OFFICIAL_REPO_ID),
        GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF=REF, GITHUB_REF_NAME=lane.BRANCH,
        GITHUB_REF_TYPE="branch", GITHUB_SHA=source["commit"], GITHUB_WORKFLOW_SHA=source["commit"],
        GITHUB_WORKFLOW_REF=f"{previous.REPO}/{previous.WORKFLOW}@{REF}",
        GITHUB_SERVER_URL="https://github.com", GITHUB_API_URL="https://api.github.com",
        GITHUB_RUN_ID="100", GITHUB_RUN_ATTEMPT="1", V046_CANDIDATE_SIGN="true" if sign else "false")
    env.update({name: source[field] for field, name in lane.SOURCE_INPUTS.items()})
    env.update({key: str(i) for i, key in enumerate(lane.CI_ID_INPUTS, 10)})
    return env


def mock_api(monkeypatch, source):
    rows, calls = api_records(source), []
    def read(path):
        calls.append(path)
        return deepcopy(rows[path])
    monkeypatch.setattr(lane, "api", read)
    return rows, calls


def test_fixture_passes_before_mutations(candidate, monkeypatch):
    root, source = candidate
    rows, calls = mock_api(monkeypatch, source)
    assert lane.verify_dispatch(root, env_for(source)) == source
    assert set(calls) == set(rows)


def test_exact_candidate_tree_materials_and_synthetic_official_runs(monkeypatch, tmp_path):
    # A finalized publication branch has real signed material, not the draft.
    # Keep the real-source candidate test strict by checking the immutable exact
    # candidate in a disposable independent checkout, never the final tree.
    candidate_sha = "9cdf54f30c1ea40535c4ed23a824037c501f21dd"
    root = tmp_path / "exact-candidate"
    subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(ROOT), str(root)], check=True)
    git(root, "checkout", "--detach", candidate_sha)
    source = identity(root)
    assert source == {"commit": candidate_sha, "tree": "9d6d531f3504aa1f5eec1a32748b068b73f7008c",
                      "android_tree": "b71ac26b0136a59deced18657138bf5089191ec0"}
    rows, calls = mock_api(monkeypatch, source)
    assert lane.verify_dispatch(root, env_for(source)) == source
    assert set(calls) == set(rows)
    assert calls.count(lane.BRANCH_PATH) == calls.count(lane.TAG_MATCH_PATH) == 2


@pytest.mark.parametrize("key,value", [
    ("GITHUB_REPOSITORY", "fake/fenver"), ("GITHUB_EVENT_NAME", "push"),
    ("GITHUB_REF", "refs/tags/v0.46.0"), ("GITHUB_REF", "refs/heads/main"),
    ("GITHUB_REF", "refs/heads/release-prep/v0450-final-code85-candidate"),
    ("GITHUB_WORKFLOW_SHA", "a"*40), ("GITHUB_BASE_REF", "main"),
    ("GITHUB_REPOSITORY_ID", "1"), ("GITHUB_API_URL", "https://fake.invalid"),
    ("GITHUB_WORKFLOW_REF", "wrong"), ("GITHUB_RUN_ATTEMPT", "2"),
    ("V046_EXPECTED_COMMIT", "a"*40), ("V046_EXPECTED_TREE", "b"*40),
    ("V046_EXPECTED_ANDROID_TREE", "c"*40), ("V046_CANDIDATE_SIGN", "TRUE"),
    ("V046_CI_CLOUD", "10"), ("V046_CI_GUARDIAN", "1/../../fake"),
])
def test_invalid_context_rejected_before_api(candidate, monkeypatch, key, value):
    root, source = candidate
    env = env_for(source)
    env[key] = value
    monkeypatch.setattr(lane, "api", lambda _: pytest.fail("API before context, source and materials"))
    with pytest.raises(ValueError):
        lane.verify_dispatch(root, env)


@pytest.mark.parametrize("mutation", [
    "moved-branch", "tag-exists", "wrong-run-attempt", "wrong-workflow", "wrong-repo",
    "not-active", "failed-ci", "wrong-ci-head", "wrong-ci-branch", "wrong-ci-name",
    "wrong-ci-workflow", "wrong-ci-repo", "skip-cloud-job", "skip-guardian-step",
    "missing-step", "incomplete-jobs", "cloud-manual-event", "wrong-returned-id", "wrong-job-head",
])
def test_authoritative_evidence_rejects_mismatches(candidate, monkeypatch, mutation):
    root, source = candidate
    rows, _ = mock_api(monkeypatch, source)
    if mutation == "moved-branch": rows[lane.BRANCH_PATH]["object"]["sha"] = "a"*40
    if mutation == "tag-exists": rows[lane.TAG_MATCH_PATH] = [{"ref": "refs/tags/v0.46.0"}]
    if mutation == "wrong-run-attempt": rows["actions/runs/100"]["run_attempt"] = 2
    if mutation == "wrong-workflow": rows["actions/runs/100"]["workflow_id"] = 1
    if mutation == "wrong-repo": rows["actions/runs/100"]["repository"] = {"id": 1, "full_name": previous.REPO}
    if mutation == "not-active": rows["actions/runs/100"]["status"] = "completed"
    if mutation == "failed-ci": rows["actions/runs/10"]["conclusion"] = "failure"
    if mutation == "wrong-ci-head": rows["actions/runs/10"]["head_sha"] = "a"*40
    if mutation == "wrong-ci-branch": rows["actions/runs/10"]["head_branch"] = "dev/v046-hosted-smoke"
    if mutation == "wrong-ci-name": rows["actions/runs/10"]["name"] = "Wrong"
    if mutation == "wrong-ci-workflow": rows["actions/runs/10"]["workflow_id"] = 1
    if mutation == "wrong-ci-repo": rows["actions/runs/10"]["head_repository"] = {"id": 2, "full_name": previous.REPO}
    if mutation == "skip-cloud-job": rows["actions/runs/14/attempts/1/jobs?per_page=100"]["jobs"][0]["conclusion"] = "skipped"
    if mutation == "skip-guardian-step": rows["actions/runs/15/attempts/1/jobs?per_page=100"]["jobs"][0]["steps"][1]["conclusion"] = "skipped"
    if mutation == "missing-step": rows["actions/runs/11/attempts/1/jobs?per_page=100"]["jobs"][0]["steps"].pop()
    if mutation == "incomplete-jobs": rows["actions/runs/10/attempts/1/jobs?per_page=100"]["total_count"] = 2
    if mutation == "cloud-manual-event": rows["actions/runs/14"]["event"] = "workflow_dispatch"
    if mutation == "wrong-returned-id": rows["actions/runs/15"]["id"] = 17
    if mutation == "wrong-job-head": rows["actions/runs/11/attempts/1/jobs?per_page=100"]["jobs"][0]["head_sha"] = "b"*40
    with pytest.raises(ValueError):
        lane.verify_dispatch(root, env_for(source))


@pytest.mark.parametrize("mutation", ["modified-seed", "changed-public-pin", "changed-service-note", "code85", "published-note", "pin-present", "dirty"])
def test_old_public_material_and_draft_guards(candidate, monkeypatch, mutation):
    root, source = candidate
    if mutation == "modified-seed": put(root, previous.SEED, "{}")
    if mutation == "changed-public-pin": put(root, previous.PIN, "{}")
    if mutation == "changed-service-note": put(root, draft.SERVICE_NOTE, "# changed service note")
    if mutation == "code85": put(root, previous.GRADLE, 'versionName "0.45.0"\nversionCode 85\n')
    if mutation == "published-note":
        p = root / draft.NOTE
        p.write_text(p.read_text().replace("<!-- publication: draft -->\n", ""))
    if mutation == "pin-present": put(root, draft.PIN, "{}")
    if mutation == "dirty": put(root, "untracked", "not clean")
    else: source = commit(root)
    monkeypatch.setattr(lane, "api", lambda _: pytest.fail("API before exact materials"))
    with pytest.raises(ValueError):
        lane.verify_dispatch(root, env_for(source))


def test_stage_only_after_explicit_sign_and_real_recheck(candidate, monkeypatch):
    root, source = candidate
    rows, calls = mock_api(monkeypatch, source)
    synthetic = b"SYNTHETIC TEST ONLY, NOT APK"
    apk = put(root, lane.BUILT_APK, synthetic)
    monkeypatch.setattr(lane, "sdk_verify", lambda path: path.read_bytes() == synthetic or pytest.fail("wrong bytes"))
    with pytest.raises(ValueError, match="verify-only"):
        lane.stage_candidate(root, env_for(source))
    assert calls == [] and not (root / "candidate-output").exists()
    size, digest = lane.stage_candidate(root, env_for(source, sign=True))
    assert size == len(synthetic) and set(calls) == set(rows)
    folder = root / "candidate-output"
    assert {p.name for p in folder.iterdir()} == {lane.APK, lane.APK + ".sha256"}
    assert (folder / lane.APK).read_bytes() == synthetic
    assert (folder / (lane.APK + ".sha256")).read_text() == f"{digest}  {lane.APK}\n"


def test_sdk_failure_produces_no_staged_files(candidate, monkeypatch):
    root, source = candidate
    mock_api(monkeypatch, source)
    put(root, lane.BUILT_APK, b"SYNTHETIC")
    def fail(_):
        raise ValueError("SDK verification failed")
    monkeypatch.setattr(lane, "sdk_verify", fail)
    with pytest.raises(ValueError, match="SDK"):
        lane.stage_candidate(root, env_for(source, sign=True))
    assert not (root / "candidate-output").exists()


@pytest.mark.parametrize("mutation", ["old-code", "old-version", "debuggable", "wrong-cert", "v2-false", "extra-signer"])
def test_badging_requires_true_code86_and_same_single_signer(mutation):
    metadata = "package: name='xyz.fenever.assistant.native' versionCode='86' versionName='0.46.0'"
    cert = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
            "Number of signers: 1\nSigner #1 certificate SHA-256 digest: " + previous.CERT)
    lane.verify_badging(metadata, cert)
    if mutation == "old-code": metadata = metadata.replace("86", "85")
    if mutation == "old-version": metadata = metadata.replace("0.46.0", "0.45.0")
    if mutation == "debuggable": metadata += "\napplication-debuggable"
    if mutation == "wrong-cert": cert = cert.replace(previous.CERT, "a"*64)
    if mutation == "v2-false": cert = cert.replace("true", "false")
    if mutation == "extra-signer": cert = cert.replace("Number of signers: 1", "Number of signers: 2")
    with pytest.raises(ValueError):
        lane.verify_badging(metadata, cert)


def test_wrong_published_service_tree_rejected_before_api(candidate, monkeypatch):
    root, source = candidate
    monkeypatch.setattr(draft, "PUBLISHED_TREE", "f" * 40)
    monkeypatch.setattr(lane, "api", lambda _: pytest.fail("API before formal source identity"))
    with pytest.raises(ValueError, match="wrong published service baseline"):
        lane.verify_dispatch(root, env_for(source))
