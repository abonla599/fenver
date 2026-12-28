"""One-time HTTP415 artifact transport recovery; original tag and APK remain immutable."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = "abonla599/fenver"
REPO_ID = 1395293569
BRANCH = "release-recovery/v0450-code85"
TAG = "v0.45.0"
SOURCE = "530072a8c42f98dcc5828bf38a5140eff2825c5d"
ORIGINAL_RUN = 52278459891
ORIGINAL_JOB = 161672498080
WORKFLOW = ".github/workflows/release-apk.yml"
WORKFLOW_ID = 370160503


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=root, timeout=60).decode().strip()


def recovery_context(root, env):
    approved = env["V045_RECOVERY_COMMIT"]
    require(len(approved) == 40 and all(c in "0123456789abcdef" for c in approved), "invalid recovery identity")
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REPOSITORY_ID"] == str(REPO_ID)
            and env["GITHUB_SERVER_URL"] == "https://github.com"
            and env["GITHUB_API_URL"] == "https://api.github.com"
            and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and env["GITHUB_REF"] == "refs/heads/" + BRANCH
            and env["GITHUB_REF_TYPE"] == "branch" and env["GITHUB_REF_NAME"] == BRANCH
            and env["GITHUB_SHA"] == env["GITHUB_WORKFLOW_SHA"] == approved
            and env["GITHUB_WORKFLOW_REF"] == f"{REPO}/{WORKFLOW}@refs/heads/{BRANCH}"
            and env["GITHUB_RUN_ATTEMPT"] == "1" and not env.get("GITHUB_BASE_REF"),
            "wrong official recovery dispatch")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    require(event.get("inputs", {}).get("expected_commit") == approved,
            "recovery input does not bind approved commit")
    require(git(root, "rev-parse", "HEAD") == approved
            and git(root, "status", "--porcelain=v1", "--untracked-files=all") == "",
            "recovery checkout not exact and clean")
    require(git(root, "rev-parse", f"refs/tags/{TAG}^{{commit}}") == SOURCE,
            "original local tag differs")
    return approved, int(env["GITHUB_RUN_ID"])


def verify_original_and_refs(p, approved, current, approved_source):
    require(approved_source["commit"] == SOURCE, "wrong original approval")
    original = p.official_run(ORIGINAL_RUN, 1)
    require(original["workflow_id"] == WORKFLOW_ID and original["path"] == WORKFLOW
            and original["event"] == "push" and original["head_branch"] == TAG
            and original["head_sha"] == SOURCE and original["status"] == "completed"
            and original["conclusion"] == "failure", "first official tag attempt does not match")
    jobs = p.api(f"actions/runs/{ORIGINAL_RUN}/jobs?filter=latest&per_page=100")
    require(jobs["total_count"] == len(jobs["jobs"]), "incomplete original jobs")
    check, = [j for j in jobs["jobs"] if j["name"] == "code85_check"]
    publish, = [j for j in jobs["jobs"] if j["name"] == "code85_publish"]
    require(check["id"] == ORIGINAL_JOB and check["conclusion"] == "failure"
            and check["head_sha"] == SOURCE and check["run_id"] == ORIGINAL_RUN
            and publish["conclusion"] == "skipped", "original attempt not proven unpublished")
    logs = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "--allow-escape-sequences", "--method", "GET",
         "-H", "Accept: application/vnd.github+json", f"repos/{REPO}/actions/jobs/{ORIGINAL_JOB}/logs"],
        stderr=subprocess.DEVNULL, timeout=60)
    require(len(logs) < 2_000_000
            and b"Unsupported 'Accept' header: 'application/octet-stream'" in logs
            and b"HTTP 415" in logs, "original transport failure not independently observed")
    row = p.official_run(current, 1)
    require(row["workflow_id"] == WORKFLOW_ID and row["path"] == WORKFLOW
            and row["event"] == "workflow_dispatch" and row["head_branch"] == BRANCH
            and row["head_sha"] == approved and row["status"] == "in_progress"
            and row["conclusion"] is None, "wrong active recovery run")
    for ref, expected in (("heads/main", SOURCE), ("heads/" + p.gate.BRANCH, SOURCE),
                          ("tags/" + TAG, SOURCE), ("heads/" + BRANCH, approved)):
        remote = p.api("git/ref/" + ref)
        require(remote["ref"] == "refs/" + ref and remote["object"]["sha"] == expected
                and remote["object"]["type"] == "commit", "official reference moved")


def download_artifact(p, pin, dest):
    # Artifact ZIP redirect accepts JSON; release asset download is a different endpoint.
    p.download_bounded(
        ["gh", "api", "--hostname", "github.com", "--method", "GET",
         "-H", "Accept: application/vnd.github+json",
         f"repos/{REPO}/actions/artifacts/{pin['artifact_id']}/zip"],
        dest, pin["archive_size"])


def verify_materials(g, root, approved, candidate_ci, final_ci, run, artifact, archive):
    # All the source, package, signed manifest, CI and Android checks from the
    # original official promotion remain. The event/context is separately
    # established by recovery_context and verify_original_and_refs above.
    g.verify_checkout(root, approved)
    require(git(root, "rev-parse", f"refs/tags/{TAG}^{{commit}}") == approved["commit"], "original tag mismatch")
    g.verify_public_inputs(root)
    require(g._gradle_release_identity(root) == (g.VERSION, g.CODE), "bad code85 declaration")
    require(g.release_marker.note_scope_value(str(root), TAG, True) == ("installer", None), "bad release scope")
    require(g.gen_changelog.require_public_installable(root, g.VERSION) == g.VERSION, "bad changelog")
    g.require_public_release_docs(root, g.VERSION)
    readme = (root / g.README).read_text(encoding="utf-8")
    require("**" + g.VERSION + "**" in readme and readme.count(f"({g.NOTE})") == 1, "bad release README")
    require(g.release_marker.evaluate(str(root), TAG)[0] == 0, "bad release marker")
    for name in (g.PIN, g.SEED):
        g.verify_tracked_regular(root, name)
    pin, manifest = g.read_json(root / g.PIN), g.read_json(root / g.SEED)
    g.require_seed_binding(pin, manifest)
    g.verify_candidate_source(root, pin)
    built = dict(commit=pin["head_sha"], tree=pin["built_tree"], android_tree=pin["android_tree"])
    candidate_rid, candidate_ids = g.verify_ci_records(built, candidate_ci)
    final_rid, final_ids = g.verify_ci_records(approved, final_ci)
    rid = g.verify_metadata(pin, run, artifact)
    require(candidate_rid == final_rid == rid == REPO_ID and candidate_ids.isdisjoint(final_ids)
            and pin["run_id"] not in candidate_ids | final_ids, "invalid CI/signing snapshots")
    with tempfile.TemporaryDirectory(prefix="fenver-recovery-materials-") as folder:
        apk = Path(folder) / g.APK
        g.verify_archive(archive, apk, pin, manifest)
        g.sdk_verify(apk)


def run(p, root, env, approved, current, publish):
    g = p.gate
    approval = json.loads(env["V045_APPROVAL"], object_pairs_hook=p.unique_object)
    require(set(approval) == {"source", "verify_run", "candidate_ci", "final_ci", "acceptance"}
            and set(approval["acceptance"]) == p.ACCEPTANCE
            and all(v is True for v in approval["acceptance"].values()), "missing independent acceptance")
    source = approval["source"]
    require(source["commit"] == SOURCE, "wrong approved source")
    g.verify_checkout(root, source)
    tags = git(root, "tag", "--points-at", "HEAD").splitlines()
    require([t for t in tags if g.release_marker.FULL_TAG_RE.fullmatch(t)] == [TAG], "non-unique server tag")
    if publish:
        require(env["V045_ACCEPTED_COMMIT"] == SOURCE, "missing reviewed environment acceptance")
        p.successful_job({"id": current, "head_sha": approved}, "code85_recovery_check")
    verify_original_and_refs(p, approved, current, source)
    require(not p.matching_releases(), "release or draft already exists")
    g.verify_tracked_regular(root, g.PIN)
    pin = g.read_json(root / g.PIN)
    g.validate_pin(pin)
    require(pin["run_attempt"] == 1, "signing retry forbidden")
    g.verify_candidate_source(root, pin)
    with tempfile.TemporaryDirectory(prefix="fenver-code85-recovery-") as folder:
        archive = Path(folder) / "candidate.zip"
        p.signing_materials(pin)
        download_artifact(p, pin, archive)
        verify_materials(g, root, source, *p.snapshot(approval, pin), archive)
        apk = Path(folder) / g.APK
        manifest = g.read_json(root / g.SEED)
        g.verify_archive(archive, apk, pin, manifest)
        note = (root / g.NOTE).read_text(encoding="utf-8").rstrip()
        require("APK-SHA256:" not in note, "ambiguous checksum")
        body = f"{note}\n\n---\n\n安卓安装包：`{g.APK}`\n\nAPK-SHA256: {pin['apk_sha256']}"
        payload = dict(tag_name=TAG, target_commitish=SOURCE, name=p.TITLE, body=body,
                       draft=True, prerelease=False)
        verify_original_and_refs(p, approved, current, source)
        if not publish:
            return
        require(not p.matching_releases(), "concurrent release")
        g.verify_release_apk(TAG, apk, manifest)
        verify_original_and_refs(p, approved, current, source)
        created = p.api("releases", "POST", payload)
        rid = created["id"]
        require(type(rid) is int and rid > 0 and created["draft"] is True
                and created["tag_name"] == TAG and created["assets"] == [], "unexpected draft")
        uploaded = p.api(f"releases/{rid}/assets?name={g.APK}", "POST", apk.read_bytes())
        aid = p.verify_asset(uploaded, pin)
        copy = Path(folder) / "uploaded" / g.APK
        copy.parent.mkdir()
        p.download(f"releases/assets/{aid}", copy, pin["apk_size"])
        g.verify_release_apk(TAG, copy, manifest)
        verify_materials(g, root, source, *p.snapshot(approval, pin), archive)
        draft, = p.matching_releases()
        require(draft["id"] == rid and draft["draft"] is True and draft["prerelease"] is False
                and draft["tag_name"] == TAG and draft["name"] == p.TITLE
                and draft["body"].replace("\r\n", "\n") == body, "new draft changed")
        asset, = draft["assets"]
        require(p.verify_asset(asset, pin) == aid, "draft asset changed")
        verify_original_and_refs(p, approved, current, source)
        result = p.api(f"releases/{rid}", "PATCH", {"draft": False})
        require(result["id"] == rid and result["draft"] is False
                and result["tag_name"] == TAG, "publication not confirmed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("check", "publish"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        approved, current = recovery_context(root, os.environ)
        with tempfile.TemporaryDirectory(prefix="fenver-exact-tag-") as folder:
            tag_src = Path(folder) / "source"
            subprocess.run(["git", "worktree", "add", "--detach", str(tag_src), SOURCE],
                           cwd=root, check=True, stdout=subprocess.DEVNULL)
            sys.path.insert(0, str(tag_src / "tools"))
            import promote_v045_candidate as promotion
            run(promotion, tag_src, os.environ, approved, current, args.mode == "publish")
        print(f"controlled code85 recovery {args.mode} passed")
        return 0
    except Exception as exc:
        print(f"controlled code85 recovery {args.mode} failed ({type(exc).__name__})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
