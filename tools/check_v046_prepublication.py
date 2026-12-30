"""Official read-only, exact code86 prepublication check. Tag remains CLOSED.

A successful invocation verifies official signed artifact, exact sources/CI,
and live public distribution. It is not rollout, local health, upgrade or
rollback acceptance. It cannot authorize tagging or create a release. The
production operator and a separately reviewed protected publisher must still
prove those acceptance gates, with fresh observations at publication time.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

import check_v046_official_materials as live
import preflight_v046_promotion as gate
from promote_v044_candidate import download_bounded, require, unique_object
import public_apk

WORKFLOW = ".github/workflows/v046-prepublication.yml"
CANDIDATE_SELECTION = dict(zip(gate.lane.CI_ID_INPUTS.values(), (
    [52692749576, 1], [52693065359, 1], [52692749491, 1], [52692749481, 1],
    [52692749494, 1], [52693071382, 1]), strict=True))
EXACT_PIN = dict(head_sha=gate.CANDIDATE["commit"], built_tree=gate.CANDIDATE["tree"],
                 android_tree=gate.CANDIDATE["android_tree"], run_id=52695250305, run_attempt=1,
                 artifact_id=18218122390, archive_size=8405317, apk_size=8772547,
                 archive_sha256="04511d0db24ee0fd538cd5f0c16294826c731672d2eb921bf4659cf73755418f",
                 apk_sha256="518642b543c466e2fd18fe9ce2ac84ed6de39fc9119f38135614854e65384826")


def context(env):
    raw = env.get("V046_FINAL_SELECTION", "")
    require(isinstance(raw, str) and 0 < len(raw) <= 8192, "missing bounded final selection")
    selection = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(selection, dict) and set(selection) == {"source", "final_ci"}, "unexpected selection fields")
    source = selection["source"]
    gate.old.validate_identity(source)
    live.select(selection["final_ci"], gate.FINAL_CI)
    ref = "refs/heads/" + gate.FINAL_BRANCH
    require(env.get("GITHUB_REPOSITORY") == gate.old.REPO and env.get("GITHUB_REPOSITORY_ID") == str(gate.lane.OFFICIAL_REPO_ID)
            and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and not env.get("GITHUB_BASE_REF")
            and env.get("GITHUB_REF") == ref and env.get("GITHUB_REF_NAME") == gate.FINAL_BRANCH
            and env.get("GITHUB_REF_TYPE") == "branch" and env.get("GITHUB_SHA") == source["commit"]
            and env.get("GITHUB_WORKFLOW_SHA") == source["commit"]
            and env.get("GITHUB_WORKFLOW_REF") == f"{gate.old.REPO}/{WORKFLOW}@{ref}"
            and env.get("GITHUB_SERVER_URL") == "https://github.com" and env.get("GITHUB_API_URL") == "https://api.github.com"
            and env.get("GITHUB_RUN_ATTEMPT") == "1", "wrong official final check context")
    rid = gate.lane.positive_id(env.get("GITHUB_RUN_ID"))
    selection.update(candidate_ci=CANDIDATE_SELECTION, verify_run=52695121666)
    require(rid not in {v[0] for key in ("candidate_ci", "final_ci") for v in selection[key].values()}
            | {selection["verify_run"], EXACT_PIN["run_id"]}, "current run reused as evidence")
    return selection, rid


def current_run(source, rid):
    row = live.api(f"actions/runs/{rid}")
    require(isinstance(row, dict) and gate.positive_id(row.get("id")) == rid
            and gate.positive_id(row.get("run_attempt")) == 1 and row.get("path") == WORKFLOW
            and row.get("event") == "workflow_dispatch" and row.get("head_branch") == gate.FINAL_BRANCH
            and row.get("head_sha") == source["commit"] and row.get("status") == "in_progress"
            and row.get("conclusion") is None and gate.old.verify_repo_record(row) == gate.lane.OFFICIAL_REPO_ID,
            "current final check is not the expected active official run")


def live_public(seed):
    # Existing published-APK checker verifies signed manifest, update info both
    # aliases, fixed download and version/SHA-pinned download, website hop and
    # bytes. Health is read via its same fixed-origin no-redirect bounded client.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), public_apk._Direct())
    health = public_apk._read(opener, "/health", 65536, 30)
    require(health.get("build") == gate.TAG, "public live build differs")
    public_apk.verify_public_distribution(gate.TAG, seed)
    health = public_apk._read(opener, "/health", 65536, 30)
    require(health.get("build") == gate.TAG, "public live build changed")


def check(root, env):
    selection, rid = context(env)
    source = selection["source"]
    pin, manifest = gate.check_final_source(root, source, integrated=True)
    require(pin == EXACT_PIN, "pin differs from independently verified signed candidate")
    current_run(source, rid)
    live.current_ref(source)
    live.no_existing_release()
    # The prior archive identity is independently verified and fixed above.
    # Download it again on the official runner; no artifact from another run
    # or unsigned local bytes may replace it. The read-only checker separately
    # downloads and rechecks official observations and verifies both copies.
    with tempfile.TemporaryDirectory(prefix="fenver-code86-prepublication-") as tmp:
        archive = Path(tmp) / "candidate.zip"
        download_bounded(["gh", "api", "--hostname", "github.com", "--method", "GET",
            "-H", "Accept: application/octet-stream", f"repos/{gate.old.REPO}/actions/artifacts/{pin['artifact_id']}/zip"],
            archive, pin["archive_size"], root=root)
        live.check(root, selection, archive, integrated=True)
    live_public(manifest)
    current_run(source, rid)
    live.current_ref(source)
    live.no_existing_release()
    gate.old.verify_checkout(root, source)


def main():
    try:
        check(gate.ROOT, os.environ)
    except Exception as exc:
        print("V046-PREPUBLICATION=REFUSED: " + type(exc).__name__, file=sys.stderr)
        return 1
    print("V046-PREPUBLICATION=CHECKED_ONLY: tag closed; local health, rollback, upgrade and protected publisher remain required")
    return 0


if __name__ == "__main__":
    sys.exit(main())
