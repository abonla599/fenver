"""Official code85 signing-dispatch verification and artifact-only staging.

The calling job has read-only repository/Actions permissions. Inputs are
addresses (exact source hashes and four numeric CI run IDs), NEVER evidence.
Re-fetch authoritative GitHub metadata before the key is exposed and after
the build, with no caller-supplied receipt or alternate host. This tool reads
no signing credentials, cannot sign, and has no tag/Release/deployment command.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

import preflight_v045_promotion as gate
import release_marker
from promote_v044_candidate import MAX_ARCHIVE, require, unique_object

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_REPO_ID = 1395293569  # independently observed official GitHub repository
BRANCH_PATH = "git/ref/heads/" + gate.BRANCH
TAG_MATCH_PATH = "git/matching-refs/tags/" + gate.TAG
BUILT_APK = "android-native/app/build/outputs/apk/release/app-release.apk"
CI_ID_INPUTS = {
    "V045_CI_BACKEND": ".github/workflows/tests.yml",
    "V045_CI_ANDROID": ".github/workflows/build-native-apk.yml",
    "V045_CI_WEB": ".github/workflows/web-mobile-browser.yml",
    "V045_CI_SECRET": ".github/workflows/gitleaks.yml",
}
SOURCE_INPUTS = {
    "commit": "V045_EXPECTED_COMMIT",
    "tree": "V045_EXPECTED_TREE",
    "android_tree": "V045_EXPECTED_ANDROID_TREE",
}
NUMERIC = re.compile(r"[1-9][0-9]{0,18}")


def positive_id(value):
    require(isinstance(value, str) and NUMERIC.fullmatch(value) is not None
            and int(value) <= (1 << 63) - 1, "invalid numeric run or repository identity")
    return int(value)


def api(path):
    require(isinstance(path, str)
            and (path in {BRANCH_PATH, TAG_MATCH_PATH}
                 or re.fullmatch(r"actions/runs/[1-9][0-9]{0,18}", path)),
            "unexpected official API route")
    result = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "--method", "GET",
         f"repos/{gate.REPO}/{path}"],
        capture_output=True, timeout=60, check=False,
    )
    # Never echo raw CLI stderr (which may contain environmental details).
    require(result.returncode == 0 and 0 < len(result.stdout) <= 2 * 1024 * 1024,
            "official API request failed or returned invalid size")
    return json.loads(result.stdout, object_pairs_hook=unique_object)


def exact_dispatch_context(env):
    source = {field: env.get(name) for field, name in SOURCE_INPUTS.items()}
    gate.verify_context(env, source)
    ref = "refs/heads/" + gate.BRANCH
    require(env.get("GITHUB_SERVER_URL") == "https://github.com"
            and env.get("GITHUB_API_URL") == "https://api.github.com"
            and positive_id(env.get("GITHUB_REPOSITORY_ID")) == OFFICIAL_REPO_ID
            and env.get("GITHUB_REF_TYPE") == "branch" and env.get("GITHUB_REF_NAME") == gate.BRANCH
            and env.get("GITHUB_WORKFLOW_REF") == f"{gate.REPO}/{gate.WORKFLOW}@{ref}"
            and env.get("GITHUB_WORKFLOW_SHA") == source["commit"],
            "incorrect official workflow context")
    require(env.get("V045_CANDIDATE_SIGN") in ("true", "false"), "invalid candidate signing intent")
    run_id = positive_id(env.get("GITHUB_RUN_ID"))
    attempt = positive_id(env.get("GITHUB_RUN_ATTEMPT"))
    ci_ids = [positive_id(env.get(name)) for name in CI_ID_INPUTS]
    require(len(set(ci_ids)) == len(CI_ID_INPUTS) and run_id not in ci_ids,
            "duplicate CI or signing run identity")
    return source, run_id, attempt, ci_ids


def verify_current_branch(source):
    branch = api(BRANCH_PATH)
    require(isinstance(branch, dict) and branch.get("ref") == "refs/heads/" + gate.BRANCH
            and isinstance(branch.get("object"), dict)
            and branch["object"].get("type") == "commit"
            and branch["object"].get("sha") == source["commit"],
            "candidate branch moved or official branch identity differs")
    tags = api(TAG_MATCH_PATH)
    require(isinstance(tags, list) and all(isinstance(record, dict)
            and isinstance(record.get("ref"), str)
            and record["ref"].startswith("refs/tags/" + gate.TAG) for record in tags),
            "invalid official tag lookup")
    require(all(record["ref"] != "refs/tags/" + gate.TAG for record in tags),
            "official version tag already exists; candidate signing refused")


def verify_current_run(source, run_id, attempt):
    run = api(f"actions/runs/{run_id}")
    require(isinstance(run, dict)
            and type(run.get("id")) is int and run["id"] == run_id
            and type(run.get("run_attempt")) is int and run["run_attempt"] == attempt
            and type(run.get("workflow_id")) is int and run["workflow_id"] == gate.WORKFLOW_ID
            and run.get("path") == gate.WORKFLOW and run.get("event") == "workflow_dispatch"
            and run.get("status") == "in_progress" and run.get("conclusion") is None
            and run.get("head_branch") == gate.BRANCH and run.get("head_sha") == source["commit"],
            "current official signing run identity differs or is not active")
    require(gate.verify_repo_record(run) == OFFICIAL_REPO_ID, "wrong official signing repository")


def verify_dispatch(root, env):
    source, run_id, attempt, ci_ids = exact_dispatch_context(env)
    # Wrong workflow input or local source must not trigger an API request.
    root = Path(root)
    gate.verify_checkout(root, source)
    verify_current_branch(source)
    verify_current_run(source, run_id, attempt)
    records = [api(f"actions/runs/{ci_id}") for ci_id in ci_ids]
    # The supplied CI input identities name a particular workflow, not just
    # four interchangeable successful runs.
    require(all(isinstance(record, dict) and record.get("path") == expected_path
                for record, expected_path in zip(records, CI_ID_INPUTS.values())),
            "CI run inputs do not match their named official workflows")
    gate.check_signing_materials(root, env, source, records)
    rid, verified_ids = gate.verify_ci_records(source, records)
    require(rid == OFFICIAL_REPO_ID and verified_ids == set(ci_ids),
            "official CI repository or run identities differ")
    # Recheck the moving ref/tag after potentially slow CI queries. This is
    # not an external atomic lock; the stored artifact still binds immutable
    # source identity and a genuinely moved ref will fail the post-build check.
    verify_current_branch(source)
    return source


def bounded_copy(source, destination, size):
    require(type(size) is int and 0 < size <= MAX_ARCHIVE, "invalid candidate APK size")
    digest = hashlib.sha256()
    count = 0
    with source.open("rb") as infile, destination.open("xb") as outfile:
        while chunk := infile.read(1024 * 1024):
            count += len(chunk)
            require(count <= size, "candidate APK grew during copy")
            outfile.write(chunk)
            digest.update(chunk)
    require(count == size, "candidate APK was truncated")
    return digest.hexdigest()


def stage_candidate(root, env):
    require(env.get("V045_CANDIDATE_SIGN") == "true", "verify-only dispatch cannot stage")
    root = Path(root).resolve()
    # Re-fetch all identities after the signing step (and after the separate
    # secret step has terminated). An obsolete branch or stale CI is refused.
    verify_dispatch(root, env)
    source = root / BUILT_APK
    info = source.lstat()
    require(stat.S_ISREG(info.st_mode) and source.resolve() == source,
            "candidate APK is not a regular in-workspace file")
    require(0 < info.st_size <= MAX_ARCHIVE, "invalid candidate APK size")
    folder = root / "candidate-output"
    require(not folder.exists() and not folder.is_symlink(), "candidate output already exists")
    # Verify the exact copied bytes BEFORE the upload directory is created;
    # failed SDK verification leaves no apparently usable output.
    with tempfile.TemporaryDirectory(prefix="fenver-code85-stage-") as td:
        verified = Path(td) / gate.APK
        digest = bounded_copy(source, verified, info.st_size)
        gate.sdk_verify(verified)
        with verified.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                    "verified APK bytes changed")
        folder.mkdir()
        apk = folder / gate.APK
        require(bounded_copy(verified, apk, info.st_size) == digest, "staged APK bytes differ")
        checksum = folder / (gate.APK + ".sha256")
        with checksum.open("x", encoding="ascii", newline="\n") as stream:
            stream.write(f"{digest}  {gate.APK}\n")
    return info.st_size, digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("verify", "stage"))
    args = parser.parse_args(argv)
    try:
        if args.mode == "verify":
            source = verify_dispatch(ROOT, os.environ)
            intent = "CANDIDATE" if os.environ["V045_CANDIDATE_SIGN"] == "true" else "VERIFY_ONLY"
            print("V045-CANDIDATE=SOURCE_AND_CI_VERIFIED " + source["commit"] + " intent=" + intent)
        else:
            size, sha = stage_candidate(ROOT, os.environ)
            print(f"V045-CANDIDATE=STAGED_ONLY size={size} sha256={sha}")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError,
            subprocess.SubprocessError, release_marker.MarkerSourceError) as exc:
        print("V045-CANDIDATE=REFUSED: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
