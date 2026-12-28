"""Promote the accepted code85 artifact on the first official tag push only.

Repository variable V045_APPROVAL is independent operator evidence, frozen
before the push. Keys: source (commit/tree/android_tree), verify_run (ID),
candidate_ci and final_ci (backend/android/web/secret -> [run ID, attempt]),
acceptance (each ACCEPTANCE key true). The approved tree binds the entire
pin, signed seed and copy. Configure required reviewers and tag restrictions
on fenver-v045-production and set its V045_ACCEPTED_COMMIT variable. Only approve after device/account acceptance,
production swap, rollback readiness and both health/pre-tag gates.
"""
import argparse
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile

import preflight_v045_promotion as gate
from promote_v044_candidate import download_bounded, read_json, require, unique_object
from verify_v045_candidate_dispatch import CI_ID_INPUTS, OFFICIAL_REPO_ID, positive_id

REF = "refs/tags/" + gate.TAG
ACCEPTANCE = {"device", "physical_account", "production", "rollback", "local_health",
              "live_health", "pre_tag_gate", "release_authorized"}
CI = {key.removeprefix("V045_CI_").lower(): path for key, path in CI_ID_INPUTS.items()}
TITLE = f"Fenver {gate.VERSION}（安卓原生）"


def api(path, method="GET", data=None):
    # Fixed destinations only. Never follow redirects with the release token.
    upload = isinstance(data, bytes)
    host = "uploads.github.com" if upload else "api.github.com"
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "User-Agent": "fenver-code85-promotion",
               "Content-Type": "application/vnd.android.package-archive" if upload else "application/json"}
    body = data if upload or data is None else json.dumps(data).encode()
    conn = http.client.HTTPSConnection(host, timeout=90)
    try:
        conn.request(method, f"/repos/{gate.REPO}/{path}", body, headers)
        response = conn.getresponse()
        require(response.status == (201 if method == "POST" else 200), "official API request failed")
        raw = response.read(8 * 1024 * 1024 + 1)
        require(len(raw) <= 8 * 1024 * 1024, "oversized metadata")
        return json.loads(raw, object_pairs_hook=unique_object)
    finally:
        conn.close()


def download(path, dest, size):
    download_bounded(["gh", "api", "--hostname", "github.com", "--method", "GET",
                      "-H", "Accept: application/octet-stream", f"repos/{gate.REPO}/{path}"], dest, size)


def context(root, env):
    approval = json.loads(env["V045_APPROVAL"], object_pairs_hook=unique_object)
    require(set(approval) == {"source", "verify_run", "candidate_ci", "final_ci", "acceptance"}
            and set(approval["acceptance"]) == ACCEPTANCE
            and all(v is True for v in approval["acceptance"].values()), "missing independent acceptance")
    source = approval["source"]
    gate.verify_context(env, source, final=True)
    require(env["GITHUB_SERVER_URL"] == "https://github.com"
            and env["GITHUB_API_URL"] == "https://api.github.com"
            and env["GITHUB_REPOSITORY_ID"] == str(OFFICIAL_REPO_ID)
            and env["GITHUB_REF_TYPE"] == "tag" and env["GITHUB_REF_NAME"] == gate.TAG
            and env["GITHUB_WORKFLOW_REF"] == f"{gate.REPO}/{gate.WORKFLOW}@{REF}"
            and env["GITHUB_WORKFLOW_SHA"] == source["commit"]
            and env["GITHUB_RUN_ATTEMPT"] == "1", "wrong official workflow or retry")
    event = read_json(Path(env["GITHUB_EVENT_PATH"]))
    require(event["ref"] == REF and event["created"] is True and event["deleted"] is False
            and event["after"] in (source["commit"], gate.git(root, "rev-parse", REF))
            and event["forced"] is False and event["before"] == "0"*40, "not a new tag")
    gate.verify_checkout(root, source)
    tags = gate.git(root, "tag", "--points-at", "HEAD").splitlines()
    require([t for t in tags if gate.release_marker.FULL_TAG_RE.fullmatch(t)] == [gate.TAG],
            "non-unique server tag")
    gate.verify_tracked_regular(root, gate.PIN)
    pin = read_json(root / gate.PIN)
    gate.validate_pin(pin)
    require(pin["run_attempt"] == 1, "signing retry not accepted")
    gate.verify_candidate_source(root, pin)
    return approval, pin, positive_id(env["GITHUB_RUN_ID"])


def official_run(number, attempt):
    require(type(number) is int and number > 0 and type(attempt) is int and attempt > 0,
            "invalid run selection")
    row = api(f"actions/runs/{number}")
    require(gate.verify_repo_record(row) == OFFICIAL_REPO_ID and type(row["id"]) is int
            and row["id"] == number and type(row["run_attempt"]) is int
            and row["run_attempt"] == attempt, "official run or attempt changed")
    return row


def successful_job(run, name):
    jobs = api(f"actions/runs/{run['id']}/jobs?filter=latest&per_page=100")
    require(jobs["total_count"] == len(jobs["jobs"]), "incomplete jobs")
    job, = [j for j in jobs["jobs"] if j["name"] == name]
    require(job["run_id"] == run["id"] and job["head_sha"] == run["head_sha"]
            and job["status"] == "completed" and job["conclusion"] == "success",
            "missing successful job")
    return job


def ci_runs(selection):
    require(set(selection) == set(CI), "wrong CI selection")
    records = []
    for key, path in CI.items():
        row = official_run(*selection[key])
        require(row["path"] == path, "CI workflow differs")
        successful_job(row, {"backend": "test", "android": "apk", "web": "responsive",
                             "secret": "gitleaks"}[key])
        records.append(row)
    return records


def signing_materials(pin):
    run = official_run(pin["run_id"], 1)
    artifact = api(f"actions/artifacts/{pin['artifact_id']}")
    require(gate.verify_metadata(pin, run, artifact) == OFFICIAL_REPO_ID, "wrong artifact repository")
    return run, artifact


def snapshot(approval, pin):
    run, artifact = signing_materials(pin)
    verify = official_run(approval["verify_run"], 1)
    for key in ("workflow_id", "path", "head_sha", "head_branch", "event", "status", "conclusion"):
        require(verify[key] == run[key], "different verify-only provenance")
    require(verify["id"] != run["id"] and verify["updated_at"] <= run["created_at"],
            "verify-only must precede signing")
    for record, outcome in ((verify, "skipped"), (run, "success")):
        steps = successful_job(record, "code85_candidate")["steps"]
        for name, expected in (
                ("Verify code85 dispatch and authoritative CI", "success"),
                ("Build exact code85 candidate with existing signing key", outcome),
                ("Recheck and stage official code85 candidate", outcome),
                ("Upload code85 candidate only", outcome)):
            require([s["conclusion"] for s in steps if s["name"] == name] == [expected],
                    "wrong verification or signing steps")
    return ci_runs(approval["candidate_ci"]), ci_runs(approval["final_ci"]), run, artifact


def check_refs(root, source, current):
    row = official_run(current, 1)
    require(row["workflow_id"] == gate.WORKFLOW_ID and row["path"] == gate.WORKFLOW
            and row["event"] == "push" and row["head_sha"] == source["commit"]
            and row["status"] == "in_progress" and row["conclusion"] is None, "wrong active run")
    for ref in ("refs/heads/" + gate.BRANCH, REF):
        remote = api("git/ref/" + ref.removeprefix("refs/"))
        obj = remote["object"]
        expected = gate.git(root, "rev-parse", REF) if ref == REF else source["commit"]
        require(remote["ref"] == ref and obj["sha"] == expected
                and obj["type"] == ("commit" if expected == source["commit"] else "tag"),
                "official branch or tag moved")


def matching_releases():
    found = []
    for page in range(1, 101):
        rows = api(f"releases?per_page=50&page={page}")
        require(isinstance(rows, list) and len(rows) <= 50, "invalid release list")
        for row in rows:
            require(isinstance(row["tag_name"], str), "missing release tag")
            if row["tag_name"].casefold() == gate.TAG.casefold():
                found.append(row)
        if len(rows) < 50:
            return found
    raise ValueError("incomplete release list")


def verify_asset(asset, pin):
    require(type(asset["id"]) is int and asset["id"] > 0 and asset["name"] == gate.APK
            and asset["state"] == "uploaded" and asset["size"] == pin["apk_size"]
            and asset["digest"] == "sha256:" + pin["apk_sha256"], "uploaded asset differs")
    return asset["id"]


def promote(root, env, publish):
    approval, pin, current = context(root, env)
    source = approval["source"]
    if publish:
        require(env["V045_ACCEPTED_COMMIT"] == source["commit"], "missing environment acceptance")
    check_refs(root, source, current)
    if publish:
        successful_job({"id": current, "head_sha": source["commit"]}, "code85_check")
    require(not matching_releases(), "release or draft already exists")
    with tempfile.TemporaryDirectory(prefix="fenver-code85-") as folder:
        archive = Path(folder) / "candidate.zip"
        signing_materials(pin)
        download(f"actions/artifacts/{pin['artifact_id']}/zip", archive, pin["archive_size"])
        gate.check_promotion_materials(root, env, source, *snapshot(approval, pin), archive)
        apk = Path(folder) / gate.APK
        manifest = read_json(root / gate.SEED)
        gate.verify_archive(archive, apk, pin, manifest)
        note = (root / gate.NOTE).read_text(encoding="utf-8").rstrip()
        require("APK-SHA256:" not in note, "ambiguous checksum")
        body = f"{note}\n\n---\n\n安卓安装包：`{gate.APK}`\n\nAPK-SHA256: {pin['apk_sha256']}"
        payload = dict(tag_name=gate.TAG, target_commitish=source["commit"], name=TITLE,
                       body=body, draft=True, prerelease=False)
        check_refs(root, source, current)
        if not publish:
            return
        require(not matching_releases(), "concurrent release")
        gate.verify_release_apk(gate.TAG, apk, manifest)
        check_refs(root, source, current)
        created = api("releases", "POST", payload)
        rid = created["id"]
        require(type(rid) is int and rid > 0 and created["draft"] is True
                and created["tag_name"] == gate.TAG and created["assets"] == [], "unexpected draft")
        uploaded = api(f"releases/{rid}/assets?name={gate.APK}", "POST", apk.read_bytes())
        aid = verify_asset(uploaded, pin)
        copy = Path(folder) / "uploaded" / gate.APK
        copy.parent.mkdir()
        download(f"releases/assets/{aid}", copy, pin["apk_size"])
        gate.verify_release_apk(gate.TAG, copy, manifest)
        # Re-run all authoritative checks after upload, including CI attempts.
        gate.check_promotion_materials(root, env, source, *snapshot(approval, pin), archive)
        draft, = matching_releases()
        require(draft["id"] == rid and draft["draft"] is True and draft["prerelease"] is False
                and draft["tag_name"] == gate.TAG and draft["name"] == TITLE
                and draft["body"].replace("\r\n", "\n") == body, "new draft changed")
        asset, = draft["assets"]
        require(verify_asset(asset, pin) == aid, "draft asset changed")
        check_refs(root, source, current)
        result = api(f"releases/{rid}", "PATCH", {"draft": False})
        require(result["id"] == rid and result["draft"] is False
                and result["tag_name"] == gate.TAG, "publication not confirmed")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("check", "publish"))
    mode = parser.parse_args(argv).mode
    try:
        promote(gate.ROOT, os.environ, mode == "publish")
    except Exception as exc:
        # API failures, event data and environment values must never enter logs.
        print(f"code85 {mode} failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    print(f"code85 {mode} passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
