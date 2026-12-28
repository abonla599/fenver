"""Exercise both actual YAML entry points with local Git and synthetic GitHub."""
from copy import deepcopy
import json
import shlex

import pytest
import yaml

from backend.tests.test_v045_promotion_preflight import candidate, final, ci_records, context, git
import promote_v045_candidate as lane

gate = lane.gate
JOBS = yaml.safe_load((gate.ROOT / gate.WORKFLOW).read_text())["jobs"]


def test_isolated_official_tag_jobs():
    for mode in ("check", "publish"):
        job = JOBS["code85_" + mode]
        assert job["if"] == ("github.event_name == 'push' && github.repository == 'abonla599/fenver' "
                             "&& github.ref == 'refs/tags/v0.45.0' && github.event.created == true "
                             "&& !github.event.deleted && !github.event.forced")
        assert job["permissions"] == {"contents": "write" if mode == "publish" else "read", "actions": "read"}
        checkout, step = job["steps"]
        assert checkout["uses"] == "actions/checkout@11d5960a326750d5838078e36cf38b85af677262"
        assert checkout["with"] == {"ref": "${{ github.sha }}", "fetch-depth": 0, "persist-credentials": False}
        assert step["run"] == "python3 tools/promote_v045_candidate.py " + mode
        assert step["env"]["V045_APPROVAL"] == "${{ vars.V045_APPROVAL }}"
        assert "secrets.APK" not in str(job) and "cache" not in str(job)
    pub = JOBS["code85_publish"]
    assert pub["needs"] == "code85_check" and pub["environment"] == "fenver-v045-production"
    assert pub["concurrency"]["cancel-in-progress"] is False
    assert pub["steps"][-1]["env"]["V045_ACCEPTED_COMMIT"] == "${{ vars.V045_ACCEPTED_COMMIT }}"


def invoke(mode):
    command = JOBS["code85_" + mode]["steps"][-1]["run"]
    return lane.main(shlex.split(command)[2:])


@pytest.fixture
def github(final, monkeypatch, tmp_path):
    root, built, source, pin, run, artifact, seed, archive = final
    monkeypatch.setattr(gate, "ROOT", root)
    monkeypatch.setattr(lane, "OFFICIAL_REPO_ID", 3)
    event = tmp_path / "event.json"
    event.write_text(json.dumps(dict(ref=lane.REF, before="0"*40, after=source["commit"], created=True, deleted=False, forced=False)))
    approval = dict(source=source, verify_run=4, acceptance=dict.fromkeys(lane.ACCEPTANCE, True))
    routes = {"actions/artifacts/2": artifact, "releases?per_page=50&page=1": []}
    writes = []
    for ref in (lane.REF, "refs/heads/" + gate.BRANCH):
        routes["git/ref/" + ref[5:]] = dict(ref=ref, object=dict(type="commit", sha=source["commit"]))

    def register(record, name, steps=None):
        path = f"actions/runs/{record['id']}"
        routes[path] = record
        job = dict(name=name, head_sha=record["head_sha"], run_id=record["id"], steps=steps,
                   status="completed", conclusion="success")
        routes[path + "/jobs?filter=latest&per_page=100"] = dict(total_count=1, jobs=[job])

    for phase, identity, start in (("candidate_ci", built, 10), ("final_ci", source, 20)):
        approval[phase] = {}
        for row, key, name in zip(ci_records(identity, start), lane.CI, ("test", "apk", "responsive", "gitleaks")):
            register(row, name)
            approval[phase][key] = [row["id"], 1]
    for number in (1, 4):
        steps = [dict(name=s["name"], conclusion="skipped" if number == 4 and "if" in s else "success")
                 for s in JOBS["code85_candidate"]["steps"] if "name" in s]
        register(dict(run, id=number, updated_at="2026-12-27T01:00:00Z", created_at="2026-12-27T02:00:00Z"),
                 "code85_candidate", steps)
    register(dict(run, id=30, event="push", head_sha=source["commit"], status="in_progress", conclusion=None),
             "code85_check")
    env = context(lane.REF, source, "push")
    env.update(GITHUB_API_URL="https://api.github.com", GITHUB_SERVER_URL="https://github.com",
               GITHUB_REPOSITORY_ID="3", GITHUB_REF_TYPE="tag", GITHUB_REF_NAME=gate.TAG,
               GITHUB_WORKFLOW_REF=f"{gate.REPO}/{gate.WORKFLOW}@{lane.REF}", GITHUB_WORKFLOW_SHA=source["commit"],
               GITHUB_RUN_ID="30", GITHUB_RUN_ATTEMPT="1", GITHUB_EVENT_PATH=str(event),
               V045_APPROVAL=json.dumps(approval), V045_ACCEPTED_COMMIT=source["commit"])
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    def api(path, method="GET", data=None):
        if method == "GET":
            return deepcopy(routes[path])
        writes.append((method, path))
        releases = routes["releases?per_page=50&page=1"]
        if path == "releases":
            assert data["draft"] is True and data["body"].endswith("APK-SHA256: " + pin["apk_sha256"])
            releases.append(dict(data, id=99, assets=[]))
            return deepcopy(releases[0])
        if path == "releases/99/assets?name=" + gate.APK:
            assert data == b"synthetic APK content, NOT AN APK"
            asset = dict(id=98, name=gate.APK, state="uploaded", size=len(data), digest="sha256:"+pin["apk_sha256"])
            releases[0]["assets"].append(asset)
            return deepcopy(asset)
        assert path == "releases/99" and data == {"draft": False}
        releases[0].update(data)
        return deepcopy(releases[0])

    def download(path, dest, size):
        if path == "actions/artifacts/2/zip":
            dest.write_bytes(archive.read_bytes())
        else:
            assert path == "releases/assets/98"
            dest.write_bytes(b"synthetic APK content, NOT AN APK")
        assert dest.stat().st_size == size

    monkeypatch.setattr(lane, "api", api)
    monkeypatch.setattr(lane, "download", download)
    return routes, writes, approval


def test_read_only_then_create_once(github):
    routes, writes, _ = github
    assert invoke("check") == 0 and not writes
    assert invoke("publish") == 0
    expected = [("POST", "releases"), ("POST", "releases/99/assets?name="+gate.APK), ("PATCH", "releases/99")]
    assert writes == expected
    assert invoke("publish") == 1 and writes == expected


@pytest.mark.parametrize("key", sorted(lane.ACCEPTANCE))
def test_acceptance_is_independent(github, key, monkeypatch):
    _, writes, approval = github
    approval["acceptance"][key] = 1
    monkeypatch.setenv("V045_APPROVAL", json.dumps(approval))
    assert invoke("publish") == 1 and not writes


@pytest.mark.parametrize("mutation", [
    "branch", "tag", "expired", "digest", "wrong-ci", "skipped-ci", "spoof", "retry", "signed-twice",
    "existing", "ref", "event", "environment", "tree", "duplicate-tag", "archive", "check-skipped",
])
def test_no_mutation_on_invalid_provenance(github, mutation, monkeypatch):
    routes, writes, approval = github
    if mutation == "branch": routes["git/ref/heads/"+gate.BRANCH]["object"]["sha"] = "a"*40
    if mutation == "tag": routes["git/ref/tags/"+gate.TAG]["object"]["sha"] = "b"*40
    if mutation == "expired": routes["actions/artifacts/2"]["expired"] = True
    if mutation == "digest": routes["actions/artifacts/2"]["digest"] = "sha256:"+"c"*64
    if mutation == "wrong-ci": routes["actions/runs/20"]["workflow_id"] = 1
    if mutation == "skipped-ci": routes["actions/runs/11/jobs?filter=latest&per_page=100"]["jobs"][0]["conclusion"] = "skipped"
    if mutation == "spoof": routes["actions/runs/23"]["head_repository"]["id"] = 999
    if mutation == "retry": routes["actions/runs/1"]["run_attempt"] = 2
    if mutation == "signed-twice": routes["actions/runs/4/jobs?filter=latest&per_page=100"]["jobs"][0]["steps"][-1]["conclusion"] = "success"
    if mutation == "existing": routes["releases?per_page=50&page=1"].append(dict(tag_name=gate.TAG, draft=True))
    if mutation == "ref": monkeypatch.setenv("GITHUB_REF", "refs/heads/"+gate.BRANCH)
    if mutation == "event": monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    if mutation == "environment": monkeypatch.delenv("V045_ACCEPTED_COMMIT")
    if mutation == "tree":
        approval["source"]["tree"] = "c"*40
        monkeypatch.setenv("V045_APPROVAL", json.dumps(approval))
    if mutation == "duplicate-tag": git(gate.ROOT, "tag", "v0.45.1")
    if mutation == "archive": monkeypatch.setattr(lane, "download", lambda _, dest, size: dest.write_bytes(b"x"*size))
    if mutation == "check-skipped": routes["actions/runs/30/jobs?filter=latest&per_page=100"]["jobs"][0]["conclusion"] = "skipped"
    assert invoke("publish") == 1 and not writes


@pytest.mark.parametrize("mutation", ["tag", "ci", "asset", "draft", "bytes"])
def test_recheck_before_publishing_new_draft(github, monkeypatch, mutation):
    routes, writes, _ = github
    original = lane.download

    def change_after_upload(path, dest, size):
        original(path, dest, size)
        if path == "releases/assets/98":
            draft = routes["releases?per_page=50&page=1"][0]
            if mutation == "tag": routes["git/ref/tags/"+gate.TAG]["object"]["sha"] = "c"*40
            if mutation == "ci": routes["actions/runs/20"]["run_attempt"] = 2
            if mutation == "asset": draft["assets"][0]["id"] += 1
            if mutation == "draft": draft["id"] += 1
            if mutation == "bytes": dest.write_bytes(b"x"*size)

    monkeypatch.setattr(lane, "download", change_after_upload)
    assert invoke("publish") == 1
    assert [method for method, _ in writes] == ["POST", "POST"]

@pytest.mark.parametrize("mutation", ["forced", "wrong-after", "rerun", "late-ci", "late-head"])
def test_refuse_before_create(github, monkeypatch, mutation):
    import os
    from pathlib import Path

    routes, writes, _ = github
    path = Path(os.environ["GITHUB_EVENT_PATH"])
    event = json.loads(path.read_text())
    if mutation == "forced":
        event["forced"] = True
    if mutation == "wrong-after":
        event["after"] = "a"*40
    if mutation == "rerun":
        monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    path.write_text(json.dumps(event))
    original = lane.download

    def changed(*args):
        original(*args)
        if mutation == "late-ci":
            routes["actions/runs/20"]["conclusion"] = "failure"
        if mutation == "late-head":
            routes["git/ref/heads/"+gate.BRANCH]["object"]["sha"] = "c"*40

    monkeypatch.setattr(lane, "download", changed)
    assert invoke("publish") == 1 and not writes
