"""Immutable 0.43 candidate staging and promotion. No pin is shipped before
independent candidate acceptance. Missing or invalid pin/seed always fails.
No signing keys are read here, and promotion never rebuilds an APK.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile

from verify_release_apk import verify_release_apk, verify_signature

ROOT = Path(__file__).resolve().parents[1]
REPO = "abonla599/fenver"
TAG = "v0.43.0"
CODE = 83
BRANCH = "release-prep/v0430-final-code83-candidate"
WORKFLOW = ".github/workflows/release-apk.yml"
WORKFLOW_ID = 370160503
APK = "fenver-0.43.0.apk"
ARTIFACT = "fenver-0.43.0-code83-signed-candidate"
CERT = "3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002"
PIN_PATH = Path("docs/v043-code83-candidate-artifact.json")
SEED_PATH = Path("backend/app/web/site/version.json")
MAX_ARCHIVE = 100 * 1024 * 1024
PIN_FIELDS = {"run_id", "run_attempt", "head_sha", "built_tree", "android_tree",
              "artifact_id", "archive_sha256", "archive_size", "apk_sha256", "apk_size"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _literal_version_declarations(active):
    """Parse only unambiguous literal Gradle version declarations."""
    values = {}
    for field, pattern in (
            ("versionName", r'"((?:0|[1-9][0-9]*)(?:[.](?:0|[1-9][0-9]*))+)"'),
            ("versionCode", r"([1-9][0-9]*)")):
        require(len(re.findall(r"\b" + field + r"\b", active)) == 1,
                "missing or duplicate " + field)
        match = re.search(r"(?m)^[ \t]*" + field + r"[ \t]+" + pattern
                          + r"[ \t]*$", active)
        require(match is not None, "malformed or incorrect " + field)
        values[field] = match.group(1)
    return values


def _reject_unwired_versions(values):
    # Only versions with an explicitly wired release path can enter the
    # signing lane. Compare numeric components, not lexicographic strings.
    # This protects both accidental tag pushes and manual signing dispatches.
    declared = tuple(map(int, values["versionName"].split(".")))
    accepted = tuple(map(int, TAG[1:].split(".")))
    require(declared <= accepted and int(values["versionCode"]) <= CODE,
            "installer version has no verified candidate promotion path")


def validate_installer_tag(text, ref):
    """Reject any newer installer tag before a signing secret is read."""
    active = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    active = re.sub(r"(?m)//[^\r\n]*", "", active)
    values = _literal_version_declarations(active)
    require(ref == "refs/tags/v" + values["versionName"],
            "installer tag does not match declared version")
    _reject_unwired_versions(values)
    if tuple(map(int, values["versionName"].split("."))) >= (0, 43):
        require(values == {"versionName": TAG[1:], "versionCode": str(CODE)},
                "installer version has no verified candidate promotion path")
    if values["versionCode"] == str(CODE):
        require(values["versionName"] == TAG[1:],
                "reserved version code does not match installer tag")
    return values


def pre_tag():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO,
            "not official installer tag context")
    text = (ROOT / "android-native/app/build.gradle").read_text(encoding="utf-8")
    validate_installer_tag(text, os.environ.get("GITHUB_REF"))


def validate_dispatch_declarations(text, ref):
    """Reserve 0.43/code83 to one manual branch, even for malformed declarations.

    Match declaration hints separately from the strict anchored syntax. A
    duplicate, partial line or wrong branch must fail before a secret is read.
    """
    # Ignore ordinary comments, while multiline and nonstandard assignments
    # remain visible to the hint scanner (and fail the strict syntax check).
    active = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    active = re.sub(r"(?m)//[^\r\n]*", "", active)
    name_hint = re.search(r"\bversionName\b(?:[^\r\n]*|\W*)0[.]43(?![0-9])", active)
    code_hint = re.search(r"\bversionCode\b(?:[^\r\n]*|\W*)(?<![0-9])83(?![0-9])", active)
    expected_ref = "refs/heads/" + BRANCH
    if ref != expected_ref and (name_hint or code_hint):
        raise ValueError("0.43/code83 may only be signed on its candidate branch")
    values = _literal_version_declarations(active)
    _reject_unwired_versions(values)
    reserved = values["versionName"].split(".")[:2] == ["0", "43"] or values["versionCode"] == str(CODE)
    if ref != expected_ref:
        require(not reserved, "0.43/code83 may only be signed on its candidate branch")
        return False
    require(values == {"versionName": TAG[1:], "versionCode": str(CODE)}, "incorrect candidate version")
    return True


def pre_sign():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch",
            "not manual dispatch context")
    text = (ROOT / "android-native/app/build.gradle").read_text(encoding="utf-8")
    if validate_dispatch_declarations(text, os.environ.get("GITHUB_REF")):
        from release_marker import note_scope_value
        require(note_scope_value(str(ROOT), TAG) == ("installer", None),
                "0.43 requires paired installer release notes")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def validate_pin(pin):
    require(isinstance(pin, dict) and set(pin) == PIN_FIELDS, "missing or unexpected pin fields")
    for key in ("run_id", "run_attempt", "artifact_id"):
        require(type(pin[key]) is int and pin[key] > 0, "invalid " + key)
    for key in ("archive_size", "apk_size"):
        require(type(pin[key]) is int and 0 < pin[key] <= MAX_ARCHIVE, "invalid " + key)
    for key in ("head_sha", "built_tree", "android_tree", "archive_sha256", "apk_sha256"):
        width = 40 if key in ("head_sha", "built_tree", "android_tree") else 64
        require(isinstance(pin[key], str) and re.fullmatch(r"[0-9a-f]{%s}" % width, pin[key])
                and int(pin[key], 16) > 0, "invalid " + key)


def require_seed_binding(pin, manifest):
    validate_pin(pin)
    require(isinstance(manifest, dict) and manifest.get("version") == TAG[1:]
            and manifest.get("apk_name") == APK, "wrong candidate seed identity")
    require(type(manifest.get("size")) is int and manifest["size"] == pin["apk_size"]
            and manifest.get("sha256") == pin["apk_sha256"], "seed differs from candidate")
    verify_signature(manifest)


def load_candidate_materials(root=ROOT):
    # Validate both paths before opening either one; symlinks and untracked
    # materials must never become a local release authority.
    verify_material_files(root)
    pin = read_json(root / PIN_PATH)
    manifest = read_json(root / SEED_PATH)
    require_seed_binding(pin, manifest)
    return pin, manifest


def verify_metadata(pin, run, artifact):
    validate_pin(pin)
    require(run.get("id") == pin["run_id"] and run.get("run_attempt") == pin["run_attempt"], "run/attempt mismatch")
    require(run.get("head_sha") == pin["head_sha"] and run.get("head_branch") == BRANCH, "candidate head/branch mismatch")
    require(run.get("event") == "workflow_dispatch" and run.get("status") == "completed"
            and run.get("conclusion") == "success", "candidate run not successful")
    require(run.get("workflow_id") == WORKFLOW_ID and run.get("path") == WORKFLOW, "wrong workflow")
    repo = run.get("repository") or {}
    head_repo = run.get("head_repository") or {}
    rid = repo.get("id")
    require(type(rid) is int and rid > 0 and repo.get("full_name") == REPO
            and head_repo.get("full_name") == REPO and head_repo.get("id") == rid, "wrong run repository")
    require(artifact.get("id") == pin["artifact_id"] and artifact.get("name") == ARTIFACT
            and artifact.get("expired") is False, "wrong or expired artifact")
    require(artifact.get("digest") == "sha256:" + pin["archive_sha256"], "artifact digest differs")
    origin = artifact.get("workflow_run") or {}
    require(origin.get("id") == pin["run_id"] and origin.get("head_sha") == pin["head_sha"]
            and origin.get("head_branch") == BRANCH and origin.get("repository_id") == rid
            and origin.get("head_repository_id") == rid, "artifact origin differs")
    require(type(artifact.get("size_in_bytes")) is int and artifact["size_in_bytes"] == pin["archive_size"], "archive size differs")
    return pin["archive_size"]


def verify_archive(archive, dest, pin, manifest):
    require_seed_binding(pin, manifest)
    require(archive.stat().st_size == pin["archive_size"], "archive length differs")
    with archive.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == pin["archive_sha256"], "archive bytes differ")
    with zipfile.ZipFile(archive) as bundle:
        files = bundle.infolist()
        require(len(files) == 2 and {entry.filename for entry in files} == {APK, APK + ".sha256"}, "unexpected archive entries")
        for entry in files:
            mode = entry.external_attr >> 16
            require(not entry.is_dir() and stat.S_IFMT(mode) in (0, stat.S_IFREG)
                    and not entry.flag_bits & 1, "unsafe archive member")
            limit = pin["apk_size"] if entry.filename == APK else 256
            require(0 < entry.file_size <= limit, "unsafe archive member length")
        require(bundle.getinfo(APK).file_size == pin["apk_size"], "APK length differs")
        sidecar = bundle.read(APK + ".sha256").decode("ascii")
        require(sidecar == f"{pin['apk_sha256']}  {APK}\n", "checksum sidecar differs")
        with bundle.open(APK) as src, dest.open("xb") as out:
            total = 0
            while chunk := src.read(1024 * 1024):
                total += len(chunk)
                require(total <= pin["apk_size"], "unbounded archive member")
                out.write(chunk)
    verify_release_apk(TAG, dest, manifest)


def verify_badging(badging, certs):
    packages = [line for line in badging.splitlines() if line.startswith("package:")]
    require(len(packages) == 1 and re.match(r"^package: name='xyz[.]fenever[.]assistant[.]native' versionCode='83' versionName='0[.]43[.]0'( |$)", packages[0]), "wrong candidate package metadata")
    require(not any(line.startswith("application-debuggable") for line in badging.splitlines()), "debuggable candidate")
    lines = certs.splitlines()
    require([line for line in lines if line.startswith("Verified using v2 scheme (APK Signature Scheme v2):")]
            == ["Verified using v2 scheme (APK Signature Scheme v2): true"]
            and [line for line in lines if line.startswith("Number of signers:")] == ["Number of signers: 1"], "not single signer v2 candidate")
    digests = [line for line in lines if "certificate SHA-256 digest:" in line]
    require(digests in (["Signer #1 certificate SHA-256 digest: " + CERT],
                        ["V2 Signer: certificate SHA-256 digest: " + CERT]), "wrong official certificate")


def command(*args, root=ROOT):
    return subprocess.check_output(args, cwd=root, text=True, timeout=60).strip()


def verify_material_files(root=ROOT):
    for path in (PIN_PATH, SEED_PATH):
        name = path.as_posix()
        entry = command("git", "ls-tree", "HEAD", "--", name, root=root)
        match = re.fullmatch(r"100(?:644|755) blob ([0-9a-f]{40})\t" + re.escape(name), entry)
        require(match is not None and stat.S_ISREG((root / path).lstat().st_mode),
                "candidate material is not a tracked regular blob")
        require(command("git", "hash-object", "--path=" + name, name, root=root) == match.group(1),
                "working candidate material differs from committed blob")


def verify_candidate_source(pin, root=ROOT):
    validate_pin(pin)
    head = pin["head_sha"]
    require(command("git", "status", "--porcelain=v1", "--untracked-files=all", root=root) == "",
            "final worktree is not clean")
    verify_material_files(root)
    command("git", "merge-base", "--is-ancestor", head, "HEAD", root=root)
    require(command("git", "rev-parse", head + "^{tree}", root=root) == pin["built_tree"], "built tree differs")
    require(command("git", "rev-parse", head + ":android-native", root=root)
            == pin["android_tree"] == command("git", "rev-parse", "HEAD:android-native", root=root), "Android tree differs")
    changed = set(command("git", "diff", "--name-only", "--no-renames", head, "HEAD", root=root).splitlines())
    # Only signed seed and independently recorded pin may follow the accepted build.
    require(changed == {PIN_PATH.as_posix(), SEED_PATH.as_posix()}, "release tree differs beyond pin and signed seed")


def api(path):
    return json.loads(command("gh", "api", f"repos/{REPO}/{path}"), object_pairs_hook=unique_object)


def sdk_verify(apk):
    sdk = Path(os.environ["ANDROID_HOME"]) / "build-tools"
    bt = max((p for p in sdk.iterdir() if (p / "aapt").is_file()
              and (p / "apksigner").is_file() and re.fullmatch(r"[0-9]+(?:[.][0-9]+)+", p.name)),
             key=lambda p: tuple(map(int, p.name.split("."))))
    verify_badging(command(str(bt / "aapt"), "dump", "badging", str(apk)),
                   command(str(bt / "apksigner"), "verify", "--verbose", "--print-certs", str(apk)))


def copy_exact(source, dest):
    with source.open("rb") as src, dest.open("xb") as out:
        while chunk := src.read(1024 * 1024):
            out.write(chunk)


def stage():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("GITHUB_REF") == "refs/heads/" + BRANCH, "not candidate dispatch context")
    source = ROOT / "android-native/app/build/outputs/apk/release/app-release.apk"
    require(0 < source.stat().st_size <= MAX_ARCHIVE, "invalid APK size")
    sdk_verify(source)
    folder = ROOT / "candidate-output"
    folder.mkdir()
    apk = folder / APK
    copy_exact(source, apk)
    with apk.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    (folder / (APK + ".sha256")).write_text(f"{digest}  {APK}\n", encoding="ascii")


def download_bounded(args, dest, size, root=ROOT, timeout=180):
    """Limit bytes written even if the archive endpoint exceeds its metadata."""
    require(type(size) is int and 0 < size <= MAX_ARCHIVE, "invalid download size")
    errors = []
    with subprocess.Popen(args, cwd=root, stdout=subprocess.PIPE) as proc:
        def consume():
            try:
                with dest.open("xb") as out:
                    total = 0
                    while chunk := proc.stdout.read(min(1024 * 1024, size - total + 1)):
                        total += len(chunk)
                        require(total <= size, "archive download exceeded pinned size")
                        out.write(chunk)
                    require(total == size, "archive download was truncated")
            except (OSError, ValueError) as exc:
                errors.append(exc)
                proc.kill()
        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        try:
            result = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        finally:
            reader.join(timeout=5)
        require(not reader.is_alive(), "archive download did not close")
        if errors:
            raise errors[0]
        require(result == 0, "archive download failed")


def promote():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/tags/" + TAG, "not official tag context")
    pin, manifest = load_candidate_materials()
    verify_candidate_source(pin)
    verify_metadata(pin, api(f"actions/runs/{pin['run_id']}"), api(f"actions/artifacts/{pin['artifact_id']}"))
    with tempfile.TemporaryDirectory(prefix="fenver-promotion-") as td:
        tmp = Path(td)
        archive = tmp / "candidate.zip"
        download_bounded(["gh", "api", f"repos/{REPO}/actions/artifacts/{pin['artifact_id']}/zip"],
                         archive, pin["archive_size"])
        candidate = tmp / APK
        verify_archive(archive, candidate, pin, manifest)
        sdk_verify(candidate)
        target = ROOT / "android-native/app/build/outputs/apk/release/app-release.apk"
        target.parent.mkdir(parents=True, exist_ok=True)
        copy_exact(candidate, target)


def api_pages(path):
    """A complete successful listing is evidence of absence; errors are not."""
    records = []
    # Explicit pages also work with the older gh versions used by project
    # tooling. Exhaustion or malformed pages fail rather than imply absence.
    for page in range(1, 101):
        batch = api(path + f"&page={page}")
        require(isinstance(batch, list) and len(batch) <= 100
                and all(isinstance(record, dict) for record in batch),
                "incomplete or invalid API listing")
        records.extend(batch)
        if len(batch) < 100:
            return records
    raise ValueError("API listing exceeded safety bound")


def find_release(*, created_draft=False):
    releases = api_pages("releases?per_page=100")
    require(all(isinstance(record.get("tag_name"), str) for record in releases), "invalid release record")
    matches = [record for record in releases if record["tag_name"] == TAG]
    require(len(matches) <= 1, "duplicate release tag")
    if not matches:
        return None
    release = matches[0]
    require(type(release.get("id")) is int and release["id"] > 0
            and release.get("draft") is created_draft and release.get("prerelease") is False,
            "invalid or unexpected release visibility")
    return release["id"]


def verify_existing_asset(release_id, pin, manifest):
    """Return false only for a verified empty release, true for exact bytes."""
    assets = api_pages(f"releases/{release_id}/assets?per_page=100")
    if not assets:
        return False
    require(len(assets) == 1, "unexpected or duplicate release assets")
    asset = assets[0]
    require(asset.get("name") == APK and type(asset.get("id")) is int and asset["id"] > 0
            and asset.get("state") == "uploaded" and type(asset.get("size")) is int
            and asset["size"] == pin["apk_size"], "unexpected or mismatched release asset")
    # A missing digest is not proof of integrity. Always compare downloaded bytes;
    # a conflicting advertised digest is an immediate failure, never a repair.
    digest = asset.get("digest")
    require(digest is None or digest == "sha256:" + pin["apk_sha256"],
            "release asset digest differs from pin")
    with tempfile.TemporaryDirectory(prefix="fenver-release-verify-") as td:
        apk = Path(td) / APK
        download_bounded(["gh", "api", "-H", "Accept: application/octet-stream",
                          f"repos/{REPO}/releases/assets/{asset['id']}"],
                         apk, pin["apk_size"])
        verify_release_apk(TAG, apk, manifest)
    return True


def publish_exact(notes):
    """Never replace an existing 0.43 asset. Inspect every asset before mutation."""
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/tags/" + TAG,
            "not official tag context")
    pin, manifest = load_candidate_materials()
    apk = ROOT / APK
    verify_release_apk(TAG, apk, manifest)
    release_id = find_release()
    if release_id is None:
        # No release exists according to a complete successful list; create
        # uses the existing verified tag and cannot overwrite another release.
        command("gh", "release", "create", TAG, str(apk), "--verify-tag", "--draft",
                "--title", "Fenver 0.43.0（安卓原生）", "--notes-file", str(notes))
        release_id = find_release(created_draft=True)
        require(release_id is not None and verify_existing_asset(release_id, pin, manifest),
                "created draft or uploaded asset unverified")
        # Only the newly created draft can be made public, after exact bytes
        # have been verified. Failed verification leaves an unpublished draft.
        command("gh", "api", "--method", "PATCH", f"repos/{REPO}/releases/{release_id}",
                "-F", "draft=false")
        return
    if not verify_existing_asset(release_id, pin, manifest):
        # Never use --clobber. A concurrent same-name upload causes a hard error.
        command("gh", "release", "upload", TAG, str(apk))
    # Recheck identity and bytes immediately before any notes edit. Use
    # the immutable release ID, not just the mutable tag, for the edit.
    require(find_release() == release_id and verify_existing_asset(release_id, pin, manifest),
            "release identity or uploaded asset changed")
    command("gh", "api", "--method", "PATCH", f"repos/{REPO}/releases/{release_id}",
            "-F", "body=@" + str(notes))


def main():
    try:
        if sys.argv[1:] == ["--pre-sign"]:
            pre_sign()
        elif sys.argv[1:] == ["--pre-tag"]:
            pre_tag()
        elif sys.argv[1:] == ["--stage"]:
            stage()
        elif len(sys.argv) == 3 and sys.argv[1] == "--publish":
            publish_exact(Path(sys.argv[2]).resolve())
        elif not sys.argv[1:]:
            promote()
        else:
            raise ValueError("unknown argument")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print(f"V043-CANDIDATE=fail: {exc}", file=sys.stderr)
        return 1
    print("V043-CANDIDATE=ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
