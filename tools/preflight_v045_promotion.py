"""Read-only 0.45/code85 signing-source and promotion-material preflight.

This script never signs, deploys, downloads or publishes anything. Its inputs
are exact source identities and GitHub metadata captured independently from the
official repository; local JSON is not itself an authentication mechanism.
A passing result is NOT release authorization. Physical-device acceptance,
controlled production deployment/rollback, local and live health, and actual
platform permission must be checked by the final release operator/gate.

The historical release workflow deliberately remains closed for this version
until the new path has been independently reviewed and wired. Nothing here
changes previous version gates.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

import gen_changelog
import preflight_v045_candidate as draft
import release_marker
from promote_v044_candidate import (
    CERT, REPO, WORKFLOW, WORKFLOW_ID, _literal_version_declarations,
    read_json, require, validate_pin,
)
from verify_release_apk import (
    _gradle_release_identity, require_public_release_docs, verify_release_apk,
    verify_signature,
)

ROOT = Path(__file__).resolve().parents[1]
VERSION = draft.VERSION
TAG = "v" + VERSION
CODE = draft.CODE
BRANCH = "release-prep/v0450-final-code85-candidate"
APK = f"fenver-{VERSION}.apk"
ARTIFACT = f"fenver-{VERSION}-code{CODE}-signed-candidate"
PIN = draft.PIN_PATH.as_posix()
SEED = draft.SEED_PATH.as_posix()
GRADLE = "android-native/app/build.gradle"
NOTE = f"docs/releases/{TAG}.md"
CHANGELOG = "backend/app/web/site/changelog.json"
README = "README.md"
NATIVE_GUIDE = "android-native/README.md"
USER_GUIDE = "docs/用户手册.md"
# README must link the new note while historical versions may remain listed.
REQUIRED_FINAL_CHANGES = {PIN, SEED, NOTE, CHANGELOG, README, NATIVE_GUIDE, USER_GUIDE}
REQUIRED_CI = {
    ".github/workflows/tests.yml": "Backend Tests",
    ".github/workflows/build-native-apk.yml": "Build Native Android APK",
    ".github/workflows/web-mobile-browser.yml": "Web Mobile Browser QA",
    ".github/workflows/gitleaks.yml": "Secret Scan Gate",
}
# Exact IDs observed from the official repository's 0ed18c2 push run
# records. Recreating a workflow must be independently reviewed, not inferred
# from its friendly name.
CI_WORKFLOW_IDS = {
    ".github/workflows/tests.yml": 370160504,
    ".github/workflows/build-native-apk.yml": 370160497,
    ".github/workflows/web-mobile-browser.yml": 469986003,
    ".github/workflows/gitleaks.yml": 370160499,
}
# Android/Web explicitly support workflow_dispatch in the current repository;
# a metadata-only final push does not satisfy the Web workflow path filter.
# Backend/secret still require the ordinary push (both run on every push).
MANUALLY_DISPATCHABLE_CI = {
    ".github/workflows/build-native-apk.yml",
    ".github/workflows/web-mobile-browser.yml",
}
SHA40 = re.compile(r"[0-9a-f]{40}")
IDENTITY_FIELDS = {"commit", "tree", "android_tree"}


def valid_sha(value):
    return isinstance(value, str) and SHA40.fullmatch(value) is not None and int(value, 16) > 0


def validate_identity(source):
    require(isinstance(source, dict) and set(source) == IDENTITY_FIELDS
            and all(valid_sha(source[k]) for k in IDENTITY_FIELDS),
            "invalid independent source identity")


def git_bytes(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=root, timeout=60)


def git(root, *args):
    return git_bytes(root, *args).decode("utf-8").strip()


def verify_checkout(root, source):
    validate_identity(source)
    require(git(root, "status", "--porcelain=v1", "--untracked-files=all") == "",
            "candidate checkout is not clean")
    observed = dict(commit=git(root, "rev-parse", "HEAD"),
                    tree=git(root, "rev-parse", "HEAD^{tree}"),
                    android_tree=git(root, "rev-parse", "HEAD:android-native"))
    require(observed == source, "checkout differs from independently approved source identity")


def verify_context(env, source, final=False):
    validate_identity(source)
    ref = "refs/tags/" + TAG if final else "refs/heads/" + BRANCH
    event = "push" if final else "workflow_dispatch"
    require(env.get("GITHUB_REPOSITORY") == REPO and env.get("GITHUB_EVENT_NAME") == event
            and env.get("GITHUB_REF") == ref and env.get("GITHUB_SHA") == source["commit"]
            and not env.get("GITHUB_BASE_REF"), "incorrect 0.45 repository/event/ref/source context")


def verify_ci_records(source, records):
    """Verify a complete snapshot of actual official-branch CI run records.

    A caller must fetch these records from the authoritative API, not mint a
    receipt. This checks identity, workflow, outcome and completeness only.
    """
    validate_identity(source)
    require(isinstance(records, list) and len(records) == len(REQUIRED_CI), "incomplete CI snapshot")
    seen_paths, seen_ids, repo_ids = set(), set(), set()
    for run in records:
        require(isinstance(run, dict), "invalid CI record")
        path, run_id = run.get("path"), run.get("id")
        require(isinstance(path, str) and path in REQUIRED_CI and path not in seen_paths
                and run.get("name") == REQUIRED_CI[path]
                and type(run.get("workflow_id")) is int and run["workflow_id"] == CI_WORKFLOW_IDS[path],
                "wrong or duplicate CI workflow")
        require(type(run_id) is int and run_id > 0 and run_id not in seen_ids
                and type(run.get("run_attempt")) is int and run["run_attempt"] > 0,
                "invalid or duplicate CI run identity")
        events = {"push", "workflow_dispatch"} if path in MANUALLY_DISPATCHABLE_CI else {"push"}
        require(run.get("head_sha") == source["commit"] and run.get("head_branch") == BRANCH
                and run.get("event") in events and run.get("status") == "completed"
                and run.get("conclusion") == "success", "CI is not successful for exact candidate")
        rid = verify_repo_record(run)
        seen_paths.add(path)
        seen_ids.add(run_id)
        repo_ids.add(rid)
    require(seen_paths == set(REQUIRED_CI) and len(repo_ids) == 1, "incomplete or inconsistent CI snapshot")
    return next(iter(repo_ids)), seen_ids


def verify_repo_record(run):
    repo, head = run.get("repository"), run.get("head_repository")
    require(isinstance(repo, dict) and isinstance(head, dict), "missing repository provenance")
    rid = repo.get("id")
    require(type(rid) is int and rid > 0 and repo.get("full_name") == REPO
            and type(head.get("id")) is int and head["id"] == rid
            and head.get("full_name") == REPO, "wrong repository provenance")
    return rid


def check_signing_materials(root, env, source, ci):
    root = Path(root)
    verify_context(env, source)
    verify_checkout(root, source)
    verify_public_inputs(root)
    # Candidate is still private to the candidate publication lane: old
    # official seed and guides stay 0.44, note stays explicitly draft.
    draft.check_draft_materials(root)
    verify_ci_records(source, ci)


def require_seed_binding(pin, manifest):
    validate_pin(pin)
    require(isinstance(manifest, dict) and manifest.get("version") == VERSION
            and manifest.get("apk_name") == APK, "wrong code85 seed identity")
    require(type(manifest.get("size")) is int and manifest["size"] == pin["apk_size"]
            and manifest.get("sha256") == pin["apk_sha256"], "signed seed differs from candidate")
    verify_signature(manifest)


def verify_metadata(pin, run, artifact):
    """Strict version-specific binding of exact GitHub run and artifact."""
    validate_pin(pin)
    require(isinstance(run, dict) and isinstance(artifact, dict), "invalid artifact metadata")
    for key in ("id", "run_attempt"):
        require(type(run.get(key)) is int and run[key] == pin["run_id" if key == "id" else key],
                "candidate run/attempt mismatch")
    require(run.get("head_sha") == pin["head_sha"] and run.get("head_branch") == BRANCH,
            "candidate head/branch mismatch")
    require(run.get("event") == "workflow_dispatch" and run.get("status") == "completed"
            and run.get("conclusion") == "success", "candidate signing run not successful")
    require(type(run.get("workflow_id")) is int and run["workflow_id"] == WORKFLOW_ID
            and run.get("path") == WORKFLOW, "wrong signing workflow")
    rid = verify_repo_record(run)
    require(type(artifact.get("id")) is int and artifact["id"] == pin["artifact_id"]
            and artifact.get("name") == ARTIFACT and artifact.get("expired") is False,
            "wrong or expired candidate artifact")
    require(artifact.get("digest") == "sha256:" + pin["archive_sha256"], "archive API digest differs")
    require(type(artifact.get("size_in_bytes")) is int
            and artifact["size_in_bytes"] == pin["archive_size"], "archive API size differs")
    origin = artifact.get("workflow_run")
    require(isinstance(origin, dict) and type(origin.get("id")) is int
            and origin["id"] == pin["run_id"] and origin.get("head_sha") == pin["head_sha"]
            and origin.get("head_branch") == BRANCH
            and type(origin.get("repository_id")) is int and origin["repository_id"] == rid
            and type(origin.get("head_repository_id")) is int and origin["head_repository_id"] == rid,
            "artifact origin differs")
    return rid


def verify_tracked_regular(root, name):
    # NUL-separated output prevents quote/locale issues in the Chinese guide.
    row = git_bytes(root, "ls-tree", "-z", "HEAD", "--", name)
    match = re.fullmatch(rb"100644 blob ([0-9a-f]{40})\t" + re.escape(name.encode()) + b"\0", row)
    require(match is not None and stat.S_ISREG((root / name).lstat().st_mode),
            "release material is not a tracked regular blob")
    require(git(root, "hash-object", "--path=" + name, name) == match.group(1).decode(),
            "working release material differs from committed blob")


def verify_public_inputs(root):
    """Refuse uncommitted or symlinked publication inputs before reading them."""
    root = Path(root)
    for name in (GRADLE, NOTE, SEED, CHANGELOG, README, NATIVE_GUIDE, USER_GUIDE,
                 "backend/app/web/static/app.js"):
        verify_tracked_regular(root, name)
    folder = root / "docs/releases"
    require(stat.S_ISDIR((root / "docs").lstat().st_mode) and stat.S_ISDIR(folder.lstat().st_mode),
            "release notes directory is not a real directory")
    tracked = {}
    for entry in git_bytes(root, "ls-tree", "-r", "-z", "HEAD", "--", "docs/releases").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        path = name.decode("utf-8")
        if not re.fullmatch(r"docs/releases/v[^/]*[.]md", path):
            continue
        match = re.fullmatch(rb"100644 blob ([0-9a-f]{40})", meta)
        require(match is not None and "\n" not in path and "\r" not in path,
                "release note is not a tracked regular blob")
        tracked[path] = match.group(1).decode()
    actual = {path.relative_to(root).as_posix() for path in folder.iterdir()
              if path.name.startswith("v") and path.suffix == ".md"}
    require(set(tracked) == actual and NOTE in actual,
            "release notes do not match committed source")
    paths = sorted(actual)
    require(all(stat.S_ISREG((root / name).lstat().st_mode) for name in paths),
            "release note is not a regular file")
    # Batch hashing saves a process per historical note. Normal Git filters
    # preserve tracked byte identity on both LF and CRLF checkouts.
    hashes = subprocess.check_output(
        ["git", "--no-optional-locks", "hash-object", "--stdin-paths"],
        cwd=root, input=("\n".join(paths) + "\n").encode(), timeout=60,
    ).decode("ascii").splitlines()
    require(hashes == [tracked[name] for name in paths], "release note bytes differ from committed source")


def verify_candidate_source(root, pin):
    """Allow only reviewed distribution metadata to change after signing.

    The built Android tree is pinned. Its README may change at publication
    (the draft truthfully names 0.44), but NO Android build input may change.
    The additional independent final tree identity guards all metadata bytes.
    """
    root = Path(root)
    validate_pin(pin)
    head = pin["head_sha"]
    require(git(root, "status", "--porcelain=v1", "--untracked-files=all") == "",
            "final checkout is not clean")
    git(root, "merge-base", "--is-ancestor", draft.PUBLISHED_HEAD, head)
    git(root, "merge-base", "--is-ancestor", head, "HEAD")
    require(git(root, "rev-parse", head + "^{tree}") == pin["built_tree"]
            and git(root, "rev-parse", head + ":android-native") == pin["android_tree"],
            "built source tree differs")
    require(git_bytes(root, "show", head + ":" + SEED) == draft.published_seed(root),
            "built source did not retain the official previous seed")
    note = git_bytes(root, "show", head + ":" + NOTE).decode("utf-8")
    require(release_marker.note_is_draft(note) and release_marker.scope_from_text(note) == (True, "installer"),
            "built source was not the paired installer draft")
    gradle = git_bytes(root, "show", head + ":" + GRADLE).decode("utf-8")
    active = re.sub(r"/\*.*?\*/", "", gradle, flags=re.S)
    active = re.sub(r"(?m)//[^\r\n]*", "", active)
    require(_literal_version_declarations(active) == {"versionName": VERSION, "versionCode": str(CODE)},
            "built source has incorrect code85 declarations")
    paths = git_bytes(root, "diff", "--name-only", "--no-renames", "-z", head, "HEAD")
    changed = {part.decode("utf-8") for part in paths.split(b"\0") if part}
    require(changed == REQUIRED_FINAL_CHANGES, "final tree differs beyond required metadata-only changes")
    for name in sorted(changed):
        verify_tracked_regular(root, name)


def verify_archive(archive, dest, pin, manifest):
    # The historical archive verifier is version-hardcoded; keep its existing
    # lane untouched. These are the same bounded ZIP rules for code85.
    require_seed_binding(pin, manifest)
    archive, dest = Path(archive), Path(dest)
    info = archive.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size == pin["archive_size"], "archive length or type differs")
    require(dest.name == APK and not dest.exists() and not dest.is_symlink(), "unsafe destination")
    with archive.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == pin["archive_sha256"],
                "archive bytes differ")
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        require(len(entries) == 2 and {entry.filename for entry in entries} == {APK, APK + ".sha256"},
                "unexpected archive entries")
        for entry in entries:
            mode = entry.external_attr >> 16
            limit = pin["apk_size"] if entry.filename == APK else 256
            require(not entry.is_dir() and stat.S_IFMT(mode) in (0, stat.S_IFREG)
                    and not entry.flag_bits & 1 and 0 < entry.file_size <= limit,
                    "unsafe archive member")
        require(bundle.getinfo(APK).file_size == pin["apk_size"], "APK length differs")
        require(bundle.read(APK + ".sha256").decode("ascii") == f"{pin['apk_sha256']}  {APK}\n",
                "checksum sidecar differs")
        with bundle.open(APK) as src, dest.open("xb") as out:
            count = 0
            while chunk := src.read(1024 * 1024):
                count += len(chunk)
                require(count <= pin["apk_size"], "unbounded archive member")
                out.write(chunk)
            require(count == pin["apk_size"], "truncated APK member")
    verify_release_apk(TAG, dest, manifest)


def verify_badging(badging, certs):
    packages = [line for line in badging.splitlines() if line.startswith("package:")]
    expected = (r"^package: name='xyz[.]fenever[.]assistant[.]native' "
                r"versionCode='85' versionName='0[.]45[.]0'(?: |$)")
    require(len(packages) == 1 and re.match(expected, packages[0])
            and all(len(re.findall(r"\b" + field + "=", packages[0])) == 1
                    for field in ("name", "versionCode", "versionName")),
            "wrong candidate package metadata")
    require(not any(line.startswith("application-debuggable") for line in badging.splitlines()),
            "debuggable candidate")
    lines = certs.splitlines()
    require([line for line in lines if line.startswith("Verified using v2 scheme (APK Signature Scheme v2):")]
            == ["Verified using v2 scheme (APK Signature Scheme v2): true"]
            and [line for line in lines if line.startswith("Number of signers:")] == ["Number of signers: 1"],
            "not single signer v2 candidate")
    digests = [line for line in lines if "certificate SHA-256 digest:" in line]
    require(digests in (["Signer #1 certificate SHA-256 digest: " + CERT],
                        ["V2 Signer: certificate SHA-256 digest: " + CERT]), "wrong official certificate")


def sdk_verify(apk):
    sdk = Path(os.environ["ANDROID_HOME"]) / "build-tools"
    bt = max((p for p in sdk.iterdir() if (p / "aapt").is_file()
              and (p / "apksigner").is_file() and re.fullmatch(r"[0-9]+(?:[.][0-9]+)+", p.name)),
             key=lambda p: tuple(map(int, p.name.split("."))))
    def run(*args):
        return subprocess.check_output(args, text=True, timeout=60)
    verify_badging(run(str(bt / "aapt"), "dump", "badging", str(apk)),
                   run(str(bt / "apksigner"), "verify", "--verbose", "--print-certs", str(apk)))


def check_promotion_materials(root, env, approved, candidate_ci, final_ci, run, artifact, archive):
    root = Path(root)
    verify_context(env, approved, final=True)
    verify_checkout(root, approved)
    require(git(root, "rev-parse", "refs/tags/" + TAG + "^{commit}") == approved["commit"],
            "local tag differs from approved final source")
    verify_public_inputs(root)
    require(_gradle_release_identity(root) == (VERSION, CODE), "incorrect final code85 declaration")
    require(release_marker.note_scope_value(str(root), TAG, True) == ("installer", None),
            "publishable paired installer note required")
    require(gen_changelog.require_public_installable(root, VERSION) == VERSION, "wrong public changelog")
    require_public_release_docs(root, VERSION)
    readme = (root / README).read_text(encoding="utf-8")
    require("**" + VERSION + "**" in readme and readme.count(f"({NOTE})") == 1,
            "README missing exact new public release identity")
    require(release_marker.evaluate(str(root), TAG)[0] == 0, "invalid final release marker")

    for name in (PIN, SEED):
        verify_tracked_regular(root, name)
    pin, manifest = read_json(root / PIN), read_json(root / SEED)
    require_seed_binding(pin, manifest)
    verify_candidate_source(root, pin)
    built = dict(commit=pin["head_sha"], tree=pin["built_tree"], android_tree=pin["android_tree"])
    candidate_rid, candidate_ids = verify_ci_records(built, candidate_ci)
    final_rid, final_ids = verify_ci_records(approved, final_ci)
    rid = verify_metadata(pin, run, artifact)
    require(candidate_rid == final_rid == rid and candidate_ids.isdisjoint(final_ids)
            and pin["run_id"] not in candidate_ids | final_ids,
            "CI/signing snapshots do not bind distinct official runs")
    with tempfile.TemporaryDirectory(prefix="fenver-v045-materials-") as tmp:
        apk = Path(tmp) / APK
        verify_archive(Path(archive), apk, pin, manifest)
        sdk_verify(apk)


def external_json(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 2 * 1024 * 1024,
            "invalid or oversized external metadata input")
    return read_json(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_subparsers(dest="mode", required=True)
    signing = mode.add_parser("signing-materials", allow_abbrev=False)
    signing.add_argument("--source", type=Path, required=True)
    signing.add_argument("--ci", type=Path, required=True)
    promotion = mode.add_parser("promotion-materials", allow_abbrev=False)
    promotion.add_argument("--source", type=Path, required=True)
    promotion.add_argument("--candidate-ci", type=Path, required=True)
    promotion.add_argument("--final-ci", type=Path, required=True)
    promotion.add_argument("--run", type=Path, required=True)
    promotion.add_argument("--artifact", type=Path, required=True)
    promotion.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        source = external_json(args.source)
        if args.mode == "signing-materials":
            check_signing_materials(ROOT, os.environ, source, external_json(args.ci))
        else:
            check_promotion_materials(ROOT, os.environ, source,
                                      external_json(args.candidate_ci), external_json(args.final_ci),
                                      external_json(args.run), external_json(args.artifact), args.archive)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError,
            release_marker.MarkerSourceError, zipfile.BadZipFile) as exc:
        print("V045-MATERIALS=REFUSED: " + str(exc), file=sys.stderr)
        return 1
    print("V045-MATERIALS=CHECKED_ONLY: no signing or release authority; "
          "independent physical, deployment, rollback and live acceptance still required")
    return 0


if __name__ == "__main__":
    sys.exit(main())
