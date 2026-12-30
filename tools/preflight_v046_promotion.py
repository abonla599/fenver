"""LOCAL-ONLY code86 publication material preflight.

The explicit source identity, independently captured official API observations,
and the actual ZIP/manifest are all required. This module cannot authenticate an
offline API snapshot, sign or publish an APK, open the closed tag lane, deploy,
or prove rollout/upgrade/rollback. Successful checks are *not* release approval.
A future reviewed publication controller must re-read the official data itself
and independently verify actual production acceptance before tag publication.
"""
import argparse
from datetime import datetime
import hashlib
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

import gen_changelog
import preflight_v045_promotion as old
import preflight_v046_candidate as draft
import release_marker
import verify_v046_candidate_dispatch as lane
from promote_v044_candidate import _literal_version_declarations, require, validate_pin
from verify_release_apk import require_public_release_docs, verify_release_apk

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = {
    "commit": "9cdf54f30c1ea40535c4ed23a824037c501f21dd",
    "tree": "9d6d531f3504aa1f5eec1a32748b068b73f7008c",
    "android_tree": "b71ac26b0136a59deced18657138bf5089191ec0",
}
TAG, APK, VERSION, CODE = draft.TAG, lane.APK, draft.VERSION, draft.CODE
ARTIFACT = f"fenver-{VERSION}-code{CODE}-signed-candidate"
REQUIRED_CHANGES = {
    draft.PIN, old.SEED, draft.NOTE, old.CHANGELOG, old.README,
    old.NATIVE_GUIDE, old.USER_GUIDE,
}
# The signed candidate had all six exact jobs. Final metadata-only commits
# still require the existing release four; no old record can substitute for it.
FINAL_CI = frozenset(old.REQUIRED_CI)
CANDIDATE_CI = frozenset(lane.CI_WORKFLOWS)
FINAL_BRANCH = "dev/v046-final-publication-20261230"
# These are release-only checks and test/trigger isolation. The exact final
# commit/tree is independently selected and CI-bound; no runtime changes.
INTEGRATION_PATHS = frozenset({
    "tools/preflight_v046_promotion.py", "tools/check_v046_official_materials.py",
    "tools/check_v046_prepublication.py", "backend/tests/test_v046_promotion_preflight.py",
    "backend/tests/test_v046_official_materials.py", "backend/tests/test_v046_prepublication.py",
    "backend/tests/test_v046_candidate_signing_workflow.py", "backend/tests/test_v045_candidate_signing_workflow.py",
    ".github/workflows/release-apk.yml", ".github/workflows/v046-prepublication.yml",
    "backend/tests/test_v0350_lock_comment_stripping_scope.py",
})
SIGN_STEPS = (
    "Build exact code86 candidate with existing signing key",
    "Recheck and stage official code86 candidate",
    "Upload code86 candidate only",
)


def positive_id(value):
    require(type(value) is int and 0 < value <= (1 << 63) - 1, "invalid numeric identity")
    return value


def candidate_identity(pin):
    validate_pin(pin)
    require(pin["run_attempt"] == 1, "candidate signing retry refused")
    built = dict(commit=pin["head_sha"], tree=pin["built_tree"], android_tree=pin["android_tree"])
    require(built == CANDIDATE, "pin is not the exact approved code86 candidate")
    return built


def require_manifest_pin(pin, manifest):
    candidate_identity(pin)
    require(isinstance(manifest, dict) and manifest.get("version") == VERSION
            and manifest.get("apk_name") == APK and type(manifest.get("size")) is int
            and manifest["size"] == pin["apk_size"] and manifest.get("sha256") == pin["apk_sha256"],
            "new seed does not bind exact signed candidate")
    require(manifest.get("url") == "https://ai.fenever.xyz/site/android.apk"
            and manifest.get("changelog") == TAG, "unexpected public download or changelog target")


def check_final_source(root, approved, *, integrated=False):
    """Verify the exact final commit and permit distribution metadata only."""
    root = Path(root)
    old.verify_checkout(root, approved)
    require(approved["commit"] != CANDIDATE["commit"], "staged candidate is not final")
    for commit, tree in ((draft.PUBLISHED, draft.PUBLISHED_TREE),
                         (CANDIDATE["commit"], CANDIDATE["tree"])):
        old.git(root, "merge-base", "--is-ancestor", commit, "HEAD")
        require(old.git(root, "rev-parse", commit + "^{tree}") == tree, "wrong source anchor tree")
    require(old.git(root, "rev-parse", CANDIDATE["commit"] + ":android-native")
            == CANDIDATE["android_tree"], "built Android tree differs")
    # Exact code86 source was independently validated, including the old formal
    # distribution bytes. Explicitly preserve that ancestry and draft identity.
    head = CANDIDATE["commit"]
    for path in (old.SEED, old.PIN, old.NOTE, old.CHANGELOG, old.README,
                 old.NATIVE_GUIDE, old.USER_GUIDE, draft.SERVICE_NOTE):
        require(old.git_bytes(root, "show", head + ":" + path)
                == old.git_bytes(root, "show", draft.PUBLISHED + ":" + path),
                "candidate changed formal previous material")
    candidate_note = old.git_bytes(root, "show", head + ":" + draft.NOTE).decode("utf-8")
    require(release_marker.note_is_draft(candidate_note)
            and release_marker.scope_from_text(candidate_note) == (True, "installer"),
            "built source was not an installer draft")
    builds = old.git_bytes(root, "show", head + ":" + old.GRADLE).decode("utf-8")
    active = re.sub(r"/\*.*?\*/", "", builds, flags=re.S)
    active = re.sub(r"(?m)//[^\r\n]*", "", active)
    require(_literal_version_declarations(active) == {"versionName": VERSION, "versionCode": str(CODE)},
            "built source has wrong Android identity")
    changed = {part.decode("utf-8") for part in
               old.git_bytes(root, "diff", "--name-only", "--no-renames", "-z", head, "HEAD").split(b"\0")
               if part}
    require(changed == REQUIRED_CHANGES | (INTEGRATION_PATHS if integrated else set()),
            "final source differs beyond required metadata-only changes and reviewed tooling")
    if integrated:
        original = old.git_bytes(root, "show", head + ":" + old.WORKFLOW)
        # The legacy/signing workflow is byte-identical except this new ref
        # exclusion: final development dispatch cannot enter legacy publishing.
        marker = b" && github.ref != 'refs/tags/v0.46.0'"
        insertion = marker + b" && github.ref != 'refs/heads/" + FINAL_BRANCH.encode() + b"'"
        require(original.count(marker) == 1 and (root / old.WORKFLOW).read_bytes() == original.replace(marker, insertion),
                "existing candidate or historical release workflow differs")
        # Extend only the literal audited inventory for the newly reviewed
        # workflow; the ban, expected hits, reader and all assertions remain
        # byte-identical to the signed candidate source.
        inventory = "backend/tests/test_v0350_lock_comment_stripping_scope.py"
        prior_inventory = old.git_bytes(root, "show", head + ":" + inventory)
        marker = (b'                                 "release-apk.yml", "tests.yml",\n'
                  b'                                 "web-mobile-browser.yml", "windows-guardian-rehearsal.yml")')
        addition = (b'                                 "release-apk.yml", "tests.yml",\n'
                    b'                                 "v046-prepublication.yml",\n'
                    b'                                 "web-mobile-browser.yml", "windows-guardian-rehearsal.yml")')
        require(prior_inventory.count(marker) == 1
                and (root / inventory).read_bytes() == prior_inventory.replace(marker, addition),
                "workflow ban inventory differs beyond the reviewed addition")
    # Android README is the single documentation exception; all Kotlin/Gradle,
    # resources, manifests, native libraries and build inputs are unchanged.
    require({path for path in changed if path.startswith("android-native/")} == {old.NATIVE_GUIDE},
            "Android build inputs changed")
    old.verify_public_inputs(root)
    for path in sorted(changed | {draft.SERVICE_NOTE}):
        old.verify_tracked_regular(root, path)
    require((root / draft.SERVICE_NOTE).read_bytes() ==
            old.git_bytes(root, "show", draft.PUBLISHED + ":" + draft.SERVICE_NOTE),
            "previous server-only release note changed")
    require(release_marker.note_scope_value(str(root), TAG, True) == ("installer", None),
            "publishable paired installer note required")
    require(release_marker.evaluate(str(root), TAG)[0] == 0, "invalid release marker")
    require(gen_changelog.require_public_installable(root, VERSION) == VERSION, "wrong public changelog")
    require_public_release_docs(root, VERSION)
    require(old._gradle_release_identity(root) == (VERSION, CODE), "wrong final Android identity")
    readme = (root / old.README).read_text(encoding="utf-8")
    require("**" + VERSION + "**" in readme and readme.count(f"({draft.NOTE})") == 1,
            "README does not claim the exact publication identity")
    pin, manifest = old.read_json(root / draft.PIN), old.read_json(root / old.SEED)
    require_manifest_pin(pin, manifest)
    old.verify_checkout(root, approved)
    return pin, manifest


def successful_job(row, jobs, name, required_steps):
    require(isinstance(jobs, dict) and type(jobs.get("total_count")) is int
            and isinstance(jobs.get("jobs"), list)
            and jobs["total_count"] == len(jobs["jobs"]) and all(isinstance(j, dict) for j in jobs["jobs"]),
            "incomplete job snapshot")
    matches = [job for job in jobs["jobs"] if job.get("name") == name]
    require(len(matches) == 1, "missing or duplicate required job")
    job = matches[0]
    require(type(job.get("run_id")) is int and job["run_id"] == row["id"]
            and job.get("head_sha") == row["head_sha"] and job.get("status") == "completed"
            and job.get("conclusion") == "success", "required actual job did not succeed")
    steps = job.get("steps")
    require(isinstance(steps, list) and all(isinstance(step, dict) for step in steps), "invalid job steps")
    for step_name, conclusion in required_steps.items():
        require([(step.get("status"), step.get("conclusion")) for step in steps if step.get("name") == step_name]
                == [("completed", conclusion)], "missing, skipped or incorrect required job step")
    return job


def verify_ci_snapshot(source, records, expected):
    """Check exact paths, run identities, successful job and actual test steps."""
    old.validate_identity(source)
    require(isinstance(records, list) and len(records) == len(expected), "incomplete CI snapshot")
    seen_paths, seen_ids = set(), set()
    for record in records:
        require(isinstance(record, dict) and set(record) == {"run", "jobs"}, "invalid CI observation")
        row = record["run"]
        require(isinstance(row, dict), "invalid CI run")
        path, run_id = row.get("path"), positive_id(row.get("id"))
        require(path in expected and path not in seen_paths and run_id not in seen_ids,
                "wrong or duplicate CI workflow/run")
        wid, name, job, steps = lane.CI_WORKFLOWS[path]
        positive_id(row.get("run_attempt"))
        require(type(row.get("workflow_id")) is int and row["workflow_id"] == wid
                and row.get("name") == name and row.get("head_sha") == source["commit"]
                and row.get("head_branch") == (lane.BRANCH if source == CANDIDATE else FINAL_BRANCH)
                and row.get("event") in ({"push", "workflow_dispatch"} if path in lane.MANUAL_CI else {"push"})
                and row.get("status") == "completed" and row.get("conclusion") == "success",
                "CI is not successful for exact source")
        require(old.verify_repo_record(row) == lane.OFFICIAL_REPO_ID, "wrong official CI repository")
        successful_job(row, record["jobs"], job, {s: "success" for s in steps})
        require(len(record["jobs"]["jobs"]) == 1, "unexpected CI job")
        # Callers must capture the latest attempt and its actual jobs
        # independently. Offline validation cannot detect a subsequent rerun.
        seen_paths.add(path)
        seen_ids.add(run_id)
    require(seen_paths == set(expected), "incomplete CI snapshot")
    return seen_ids


def timestamp(value):
    require(isinstance(value, str) and value.endswith("Z"), "invalid official timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def verify_signing_snapshot(pin, verify, sign, artifact):
    candidate_identity(pin)
    require(all(isinstance(record, dict) and set(record) == {"run", "jobs"}
                for record in (verify, sign)), "invalid signing observations")
    vr, sr = verify["run"], sign["run"]
    for row in (vr, sr):
        require(isinstance(row, dict), "invalid signing run")
        positive_id(row.get("id"))
        require(type(row.get("run_attempt")) is int and row["run_attempt"] == 1
                and type(row.get("workflow_id")) is int and row["workflow_id"] == old.WORKFLOW_ID
                and row.get("path") == old.WORKFLOW and row.get("event") == "workflow_dispatch"
                and row.get("head_sha") == CANDIDATE["commit"] and row.get("head_branch") == lane.BRANCH
                and row.get("status") == "completed" and row.get("conclusion") == "success",
                "wrong successful signing or verify-only run")
        require(old.verify_repo_record(row) == lane.OFFICIAL_REPO_ID, "wrong official signing repository")
    require(sr["id"] == pin["run_id"] and vr["id"] != sr["id"]
            and timestamp(vr["updated_at"]) <= timestamp(sr["created_at"]),
            "verify-only must precede separate signing run")
    for row, record, outcome in ((vr, verify, "skipped"), (sr, sign, "success")):
        required = {"Verify code86 dispatch and authoritative CI": "success"}
        required.update({name: outcome for name in SIGN_STEPS})
        successful_job(row, record["jobs"], "code86_candidate", required)
    require(isinstance(artifact, dict) and positive_id(artifact.get("id")) == pin["artifact_id"]
            and artifact.get("name") == ARTIFACT and artifact.get("expired") is False
            and type(artifact.get("size_in_bytes")) is int and artifact["size_in_bytes"] == pin["archive_size"]
            and artifact.get("digest") == "sha256:" + pin["archive_sha256"], "wrong candidate artifact")
    origin = artifact.get("workflow_run")
    require(isinstance(origin, dict) and positive_id(origin.get("id")) == pin["run_id"]
            and origin.get("head_sha") == CANDIDATE["commit"] and origin.get("head_branch") == lane.BRANCH
            and positive_id(origin.get("repository_id")) == lane.OFFICIAL_REPO_ID
            and positive_id(origin.get("head_repository_id")) == lane.OFFICIAL_REPO_ID,
            "wrong artifact origin")
    return {vr["id"], sr["id"]}


def verify_archive(archive, destination, pin, manifest):
    """Bound untrusted ZIP data, verify actual manifest signature and SDK cert."""
    require_manifest_pin(pin, manifest)
    archive, destination = Path(archive), Path(destination)
    info = archive.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size == pin["archive_size"], "archive length/type differs")
    require(destination.name == APK and not destination.exists() and not destination.is_symlink(),
            "unsafe extraction target")
    # Keep the same open archive across hash, extraction and recheck.
    with archive.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == pin["archive_sha256"],
                "archive bytes differ")
        stream.seek(0)
        with zipfile.ZipFile(stream) as bundle:
            entries = bundle.infolist()
            require(len(entries) == 2 and {e.filename for e in entries} == {APK, APK + ".sha256"},
                    "unexpected archive entries")
            for entry in entries:
                limit = pin["apk_size"] if entry.filename == APK else 256
                require(not entry.is_dir() and stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG)
                        and not entry.flag_bits & 1 and 0 < entry.file_size <= limit, "unsafe archive member")
            require(bundle.getinfo(APK).file_size == pin["apk_size"], "APK length differs")
            require(bundle.read(APK + ".sha256").decode("ascii") == f"{pin['apk_sha256']}  {APK}\n",
                    "checksum sidecar differs")
            with bundle.open(APK) as src, destination.open("xb") as dst:
                count = 0
                while chunk := src.read(1024 * 1024):
                    count += len(chunk)
                    require(count <= pin["apk_size"], "unbounded APK member")
                    dst.write(chunk)
                require(count == pin["apk_size"], "truncated APK member")
        stream.seek(0)
        require(hashlib.file_digest(stream, "sha256").hexdigest() == pin["archive_sha256"],
                "archive bytes changed")
    verify_release_apk(TAG, destination, manifest)
    lane.sdk_verify(destination)
    # The SDK check must act on the same bytes as the signed manifest.
    verify_release_apk(TAG, destination, manifest)


def check_materials(root, approved, candidate_ci, final_ci, verify, sign, artifact, archive, *, integrated=False):
    pin, manifest = check_final_source(root, approved, integrated=integrated)
    cid = verify_ci_snapshot(CANDIDATE, candidate_ci, CANDIDATE_CI)
    fid = verify_ci_snapshot(approved, final_ci, FINAL_CI)
    sid = verify_signing_snapshot(pin, verify, sign, artifact)
    require(cid.isdisjoint(fid) and sid.isdisjoint(cid | fid), "CI or signing run reused")
    with tempfile.TemporaryDirectory(prefix="fenver-v046-promotion-check-") as folder:
        verify_archive(archive, Path(folder) / APK, pin, manifest)
    old.verify_checkout(root, approved)
    # No acceptance object, command or boolean here can prove independent
    # production deployment, rollback, public compatibility or release approval.


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", type=Path, required=True, help="separate clean final checkout")
    for name in ("source", "candidate-ci", "final-ci", "verify", "sign", "artifact", "archive"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        check_materials(args.root, old.external_json(args.source), old.external_json(args.candidate_ci),
                        old.external_json(args.final_ci), old.external_json(args.verify),
                        old.external_json(args.sign), old.external_json(args.artifact), args.archive)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError,
            release_marker.MarkerSourceError, zipfile.BadZipFile) as exc:
        print("V046-PROMOTION-MATERIALS=REFUSED: " + type(exc).__name__, file=sys.stderr)
        return 1
    print("V046-PROMOTION-MATERIALS=CHECKED_ONLY: offline snapshots not authenticated; "
          "actual deployment, rollback, upgrade compatibility, live acceptance and guarded publication remain required")
    return 0


if __name__ == "__main__":
    sys.exit(main())
