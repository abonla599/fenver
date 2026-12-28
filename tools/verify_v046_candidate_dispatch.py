"""Official code86 signing-dispatch verification and artifact-only staging.

The calling job has read-only repository/Actions permissions. Inputs are
addresses (exact source hashes and six numeric CI run IDs), NEVER evidence.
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
import preflight_v046_candidate as draft
import release_marker
from promote_v044_candidate import MAX_ARCHIVE, require, unique_object

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_REPO_ID = 1395293569  # independently observed official GitHub repository
BRANCH = "release-prep/v0460-final-code86-candidate"
TAG = draft.TAG
APK = f"fenver-{draft.VERSION}.apk"
BRANCH_PATH = "git/ref/heads/" + BRANCH
TAG_MATCH_PATH = "git/matching-refs/tags/" + TAG
BUILT_APK = "android-native/app/build/outputs/apk/release/app-release.apk"
CI_ID_INPUTS = {
    "V046_CI_BACKEND": ".github/workflows/tests.yml",
    "V046_CI_ANDROID": ".github/workflows/build-native-apk.yml",
    "V046_CI_WEB": ".github/workflows/web-mobile-browser.yml",
    "V046_CI_SECRET": ".github/workflows/gitleaks.yml",
    "V046_CI_CLOUD": ".github/workflows/android-cloud-smoke.yml",
    "V046_CI_GUARDIAN": ".github/workflows/windows-guardian-rehearsal.yml",
}
# Fixed names, official workflow IDs, actual job names/required steps, and
# allowed events. A successful workflow must not hide a skipped test job.
CI_WORKFLOWS = {
    ".github/workflows/tests.yml": (370160504, "Backend Tests", "test", ("Run tests",)),
    ".github/workflows/build-native-apk.yml": (
        370160497, "Build Native Android APK", "apk",
        ("Unit tests (pure JVM)", "Assemble debug APK",
         "Test and assemble staging-only APK (compile verification)")),
    ".github/workflows/web-mobile-browser.yml": (
        469986003, "Web Mobile Browser QA", "responsive",
        ("Verify actual Chromium and WebKit responsive layout",)),
    ".github/workflows/gitleaks.yml": (370160499, "Secret Scan Gate", "gitleaks", ("gitleaks detect",)),
    ".github/workflows/android-cloud-smoke.yml": (
        470977416, "Android isolated cloud emulator smoke", "staging-gate-emulator",
        ("Build staging-only APK and record provenance",
         "Cold-start and rejection/retry smoke (loopback-only isolated namespace)")),
    ".github/workflows/windows-guardian-rehearsal.yml": (
        463557286, "Windows Guardian Rehearsal", "windows-mock-rehearsal",
        ("Require Windows PowerShell 5.1 Desktop",
         "Run only disposable guardian tests and reject skipped cases")),
}
MANUAL_CI = gate.MANUALLY_DISPATCHABLE_CI | {".github/workflows/windows-guardian-rehearsal.yml"}
SOURCE_INPUTS = {
    "commit": "V046_EXPECTED_COMMIT",
    "tree": "V046_EXPECTED_TREE",
    "android_tree": "V046_EXPECTED_ANDROID_TREE",
}
NUMERIC = re.compile(r"[1-9][0-9]{0,18}")


def positive_id(value):
    require(isinstance(value, str) and NUMERIC.fullmatch(value) is not None
            and int(value) <= (1 << 63) - 1, "invalid numeric run or repository identity")
    return int(value)


def api(path):
    require(isinstance(path, str)
            and (path in {BRANCH_PATH, TAG_MATCH_PATH}
                 or re.fullmatch(r"actions/runs/[1-9][0-9]{0,18}(?:/attempts/[1-9][0-9]{0,18}/jobs[?]per_page=100)?", path)),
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
    gate.validate_identity(source)
    ref = "refs/heads/" + BRANCH
    require(env.get("GITHUB_REPOSITORY") == gate.REPO
            and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and env.get("GITHUB_REF") == ref
            and env.get("GITHUB_SHA") == source["commit"]
            and not env.get("GITHUB_BASE_REF"), "incorrect code86 candidate context")
    require(env.get("GITHUB_SERVER_URL") == "https://github.com"
            and env.get("GITHUB_API_URL") == "https://api.github.com"
            and positive_id(env.get("GITHUB_REPOSITORY_ID")) == OFFICIAL_REPO_ID
            and env.get("GITHUB_REF_TYPE") == "branch" and env.get("GITHUB_REF_NAME") == BRANCH
            and env.get("GITHUB_WORKFLOW_REF") == f"{gate.REPO}/{gate.WORKFLOW}@{ref}"
            and env.get("GITHUB_WORKFLOW_SHA") == source["commit"],
            "incorrect official workflow context")
    require(env.get("V046_CANDIDATE_SIGN") in ("true", "false"), "invalid candidate signing intent")
    run_id = positive_id(env.get("GITHUB_RUN_ID"))
    attempt = positive_id(env.get("GITHUB_RUN_ATTEMPT"))
    # A re-run can create ambiguous second artifacts. Start a new independent
    # verify/sign dispatch explicitly instead of re-running a signing attempt.
    require(attempt == 1, "signing dispatch retry refused")
    ci_ids = [positive_id(env.get(name)) for name in CI_ID_INPUTS]
    require(len(set(ci_ids)) == len(CI_ID_INPUTS) and run_id not in ci_ids,
            "duplicate CI or signing run identity")
    return source, run_id, attempt, ci_ids


def verify_current_branch(source):
    branch = api(BRANCH_PATH)
    require(isinstance(branch, dict) and branch.get("ref") == "refs/heads/" + BRANCH
            and isinstance(branch.get("object"), dict)
            and branch["object"].get("type") == "commit"
            and branch["object"].get("sha") == source["commit"],
            "candidate branch moved or official branch identity differs")
    tags = api(TAG_MATCH_PATH)
    require(isinstance(tags, list) and all(isinstance(record, dict)
            and isinstance(record.get("ref"), str)
            and record["ref"].startswith("refs/tags/" + TAG) for record in tags),
            "invalid official tag lookup")
    require(all(record["ref"] != "refs/tags/" + TAG for record in tags),
            "official version tag already exists; candidate signing refused")


def verify_current_run(source, run_id, attempt):
    run = api(f"actions/runs/{run_id}")
    require(isinstance(run, dict)
            and type(run.get("id")) is int and run["id"] == run_id
            and type(run.get("run_attempt")) is int and run["run_attempt"] == attempt
            and type(run.get("workflow_id")) is int and run["workflow_id"] == gate.WORKFLOW_ID
            and run.get("path") == gate.WORKFLOW and run.get("event") == "workflow_dispatch"
            and run.get("status") == "in_progress" and run.get("conclusion") is None
            and run.get("head_branch") == BRANCH and run.get("head_sha") == source["commit"],
            "current official signing run identity differs or is not active")
    require(gate.verify_repo_record(run) == OFFICIAL_REPO_ID, "wrong official signing repository")


def verify_ci(source, ci_ids):
    """Validate every selected authoritative run and the actual successful job."""
    for ci_id, path in zip(ci_ids, CI_ID_INPUTS.values(), strict=True):
        expected_id, name, job_name, step_names = CI_WORKFLOWS[path]
        row = api(f"actions/runs/{ci_id}")
        require(isinstance(row, dict)
                and type(row.get("id")) is int and row["id"] == ci_id
                and type(row.get("workflow_id")) is int and row["workflow_id"] == expected_id
                and type(row.get("run_attempt")) is int and row["run_attempt"] > 0
                and row.get("path") == path and row.get("name") == name
                and row.get("head_sha") == source["commit"] and row.get("head_branch") == BRANCH
                and row.get("event") in ({"push", "workflow_dispatch"} if path in MANUAL_CI else {"push"})
                and row.get("status") == "completed" and row.get("conclusion") == "success",
                "CI is not successful for the exact named candidate workflow")
        require(gate.verify_repo_record(row) == OFFICIAL_REPO_ID, "wrong official CI repository")
        jobs = api(f"actions/runs/{ci_id}/attempts/{row['run_attempt']}/jobs?per_page=100")
        require(isinstance(jobs, dict) and type(jobs.get("total_count")) is int
                and isinstance(jobs.get("jobs"), list) and jobs["total_count"] == len(jobs["jobs"]) == 1,
                "incomplete or unexpected CI jobs")
        job, = jobs["jobs"]
        require(isinstance(job, dict) and job.get("name") == job_name
                and job.get("run_id") == ci_id and job.get("head_sha") == source["commit"]
                and job.get("status") == "completed" and job.get("conclusion") == "success",
                "missing successful CI job")
        steps = job.get("steps")
        require(isinstance(steps, list) and all(isinstance(step, dict) for step in steps),
                "invalid CI job steps")
        for step_name in step_names:
            require([(step.get("status"), step.get("conclusion")) for step in steps
                     if step.get("name") == step_name] == [("completed", "success")],
                    "required actual test step was skipped or unsuccessful")
        # Prevent accepting an older successful attempt after a newer rerun
        # commenced while the jobs request was in flight.
        require(api(f"actions/runs/{ci_id}") == row, "official CI run changed during observation")


def verify_dispatch(root, env):
    source, run_id, attempt, ci_ids = exact_dispatch_context(env)
    root = Path(root)
    # Wrong context, checkout, or public material fails before making any API
    # request. No supplied run ID is treated as evidence in itself.
    draft.check_materials(root, source)
    verify_current_branch(source)
    verify_current_run(source, run_id, attempt)
    verify_ci(source, ci_ids)
    # Recheck the moving ref/tag and active signing run after slower queries.
    verify_current_branch(source)
    verify_current_run(source, run_id, attempt)
    gate.verify_checkout(root, source)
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
    require(env.get("V046_CANDIDATE_SIGN") == "true", "verify-only dispatch cannot stage")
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
    with tempfile.TemporaryDirectory(prefix="fenver-code86-stage-") as td:
        verified = Path(td) / APK
        digest = bounded_copy(source, verified, info.st_size)
        sdk_verify(verified)
        with verified.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                    "verified APK bytes changed")
        folder.mkdir()
        apk = folder / APK
        require(bounded_copy(verified, apk, info.st_size) == digest, "staged APK bytes differ")
        checksum = folder / (APK + ".sha256")
        with checksum.open("x", encoding="ascii", newline="\n") as stream:
            stream.write(f"{digest}  {APK}\n")
    return info.st_size, digest


def verify_badging(badging, certs):
    packages = [line for line in badging.splitlines() if line.startswith("package:")]
    expected = (r"^package: name='xyz[.]fenever[.]assistant[.]native' "
                r"versionCode='86' versionName='0[.]46[.]0'(?: |$)")
    require(len(packages) == 1 and re.match(expected, packages[0])
            and all(len(re.findall(r"\b" + field + "=", packages[0])) == 1
                    for field in ("name", "versionCode", "versionName")),
            "wrong code86 candidate package metadata")
    require(not any(line.startswith("application-debuggable") for line in badging.splitlines()),
            "debuggable candidate")
    lines = certs.splitlines()
    require([line for line in lines if line.startswith("Verified using v2 scheme (APK Signature Scheme v2):")]
            == ["Verified using v2 scheme (APK Signature Scheme v2): true"]
            and [line for line in lines if line.startswith("Number of signers:")] == ["Number of signers: 1"],
            "not single signer v2 candidate")
    digests = [line for line in lines if "certificate SHA-256 digest:" in line]
    require(digests in (["Signer #1 certificate SHA-256 digest: " + gate.CERT],
                        ["V2 Signer: certificate SHA-256 digest: " + gate.CERT]), "wrong official certificate")


def sdk_verify(apk):
    sdk = Path(os.environ["ANDROID_HOME"]) / "build-tools"
    bt = max((p for p in sdk.iterdir() if (p / "aapt").is_file()
              and (p / "apksigner").is_file() and re.fullmatch(r"[0-9]+(?:[.][0-9]+)+", p.name)),
             key=lambda p: tuple(map(int, p.name.split("."))))
    def run(*args):
        return subprocess.check_output(args, text=True, timeout=60)
    verify_badging(run(str(bt / "aapt"), "dump", "badging", str(apk)),
                   run(str(bt / "apksigner"), "verify", "--verbose", "--print-certs", str(apk)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("verify", "stage"))
    args = parser.parse_args(argv)
    try:
        if args.mode == "verify":
            source = verify_dispatch(ROOT, os.environ)
            intent = "CANDIDATE" if os.environ["V046_CANDIDATE_SIGN"] == "true" else "VERIFY_ONLY"
            print("V046-CANDIDATE=SOURCE_AND_CI_VERIFIED " + source["commit"] + " intent=" + intent)
        else:
            size, sha = stage_candidate(ROOT, os.environ)
            print(f"V046-CANDIDATE=STAGED_ONLY size={size} sha256={sha}")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError,
            subprocess.SubprocessError, release_marker.MarkerSourceError) as exc:
        print("V046-CANDIDATE=REFUSED: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
