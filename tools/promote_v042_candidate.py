"""Retrieve only the immutable, previously tested 0.42.0 signing artifact.

No private signing key is used. A pinned artifact ID and archive digest, exact
run/head, and independently signed seed are mandatory. Missing or expired
artifacts fail; never rebuild as a fallback. This does not replace deployment
or physical-device acceptance. The pin is populated after artifact verification.
"""
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

from verify_release_apk import verify_release_apk

ROOT = Path(__file__).resolve().parents[1]
REPO = "abonla599/fenver"
TAG = "v0.42.0"
RUN = 51378529908
HEAD = "cabde5a1558d2dc8cf94d241df0603550acbd761"
BRANCH = "release-prep/v0420-candidate"
ARTIFACT = "fenver-0.42.0-code77-signed-candidate"
APK = "fenver-0.42.0.apk"
CERT = "3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002"
PIN = ROOT / "docs/v042-candidate-artifact.json"
SEED = ROOT / "backend/app/web/site/version.json"
MAX_ARCHIVE = 100 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_pin(pin):
    require(isinstance(pin, dict) and set(pin) == {"artifact_id", "archive_sha256", "run_attempt"}, "missing or unexpected promotion pin fields")
    require(type(pin["artifact_id"]) is int and pin["artifact_id"] > 0, "invalid artifact ID")
    require(type(pin["run_attempt"]) is int and pin["run_attempt"] > 0, "invalid run attempt")
    require(isinstance(pin["archive_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", pin["archive_sha256"]), "invalid archive digest")


def verify_metadata(pin, run, artifact):
    validate_pin(pin)
    require(run.get("id") == RUN and run.get("run_attempt") == pin["run_attempt"], "run/attempt mismatch")
    require(run.get("head_sha") == HEAD and run.get("head_branch") == BRANCH, "candidate branch/head mismatch")
    require(run.get("event") == "workflow_dispatch" and run.get("status") == "completed" and run.get("conclusion") == "success", "candidate did not complete successfully")
    require(run.get("workflow_id") == 370160503 and run.get("path") == ".github/workflows/release-apk.yml", "wrong workflow path")
    require(run.get("repository", {}).get("full_name") == REPO and run.get("head_repository", {}).get("full_name") == REPO, "wrong repository")
    require(artifact.get("id") == pin["artifact_id"] and artifact.get("name") == ARTIFACT and artifact.get("expired") is False, "wrong or expired artifact")
    require(artifact.get("digest") == "sha256:" + pin["archive_sha256"], "artifact digest metadata mismatch")
    origin = artifact.get("workflow_run") or {}
    rid = run.get("repository", {}).get("id")
    require(type(rid) is int and rid > 0 and origin.get("id") == RUN and origin.get("head_sha") == HEAD and origin.get("head_branch") == BRANCH and origin.get("repository_id") == rid and origin.get("head_repository_id") == rid, "artifact run provenance mismatch")
    size = artifact.get("size_in_bytes")
    require(type(size) is int and 0 < size <= MAX_ARCHIVE, "invalid archive size")
    return size


def verify_archive(archive, dest, pin, size, manifest):
    require(archive.stat().st_size == size and size <= MAX_ARCHIVE, "archive length mismatch")
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    require(digest == pin["archive_sha256"], "archive bytes differ from pin")
    with zipfile.ZipFile(archive) as bundle:
        files = bundle.infolist()
        require(len(files) == 2 and {f.filename for f in files} == {APK, APK + ".sha256"}, "unexpected archive entries")
        for entry in files:
            mode = (entry.external_attr >> 16) & 0xffff
            require(not entry.is_dir() and stat.S_IFMT(mode) in (0, stat.S_IFREG) and not entry.flag_bits & 1, "unsafe archive entry")
            limit = MAX_ARCHIVE if entry.filename == APK else 256
            require(0 < entry.file_size <= limit, "unsafe archive member length")
        expected = manifest.get("size")
        require(type(expected) is int and bundle.getinfo(APK).file_size == expected, "APK length differs from signed seed")
        sidecar = bundle.read(APK + ".sha256").decode("ascii")
        require(sidecar == f"{manifest.get('sha256')}  {APK}\n", "candidate checksum sidecar mismatch")
        # Explicit filenames only. No extraction into the checkout or resolving paths.
        with bundle.open(APK) as src, dest.open("xb") as output:
            total = 0
            while chunk := src.read(1024 * 1024):
                total += len(chunk)
                require(total <= expected, "unbounded archive member")
                output.write(chunk)
    verify_release_apk(TAG, dest, manifest)


def verify_badging(badging, certs):
    packages = [line for line in badging.splitlines() if line.startswith("package:")]
    require(len(packages) == 1 and re.match(r"^package: name='xyz[.]fenever[.]assistant[.]native' versionCode='77' versionName='0[.]42[.]0'( |$)", packages[0]), "wrong candidate package metadata")
    require(not any(line.startswith("application-debuggable") for line in badging.splitlines()), "debuggable candidate")
    lines = certs.splitlines()
    require(lines.count("Verified using v2 scheme (APK Signature Scheme v2): true") == 1 and lines.count("Number of signers: 1") == 1, "not single signer v2 candidate")
    digests = [line for line in lines if "certificate SHA-256 digest:" in line]
    require(digests in (["Signer #1 certificate SHA-256 digest: " + CERT], ["V2 Signer: certificate SHA-256 digest: " + CERT]), "wrong official certificate")


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True, timeout=60).strip()


def api(path):
    return json.loads(command("gh", "api", f"repos/{REPO}/{path}"))


def main():
    import os
    try:
        require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/tags/" + TAG, "not official v0.42 tag context")
        pin = json.loads(PIN.read_text(encoding="utf-8"))
        validate_pin(pin)
        # Full history checkout; fail closed if ancestry cannot be proved.
        command("git", "merge-base", "--is-ancestor", HEAD, "HEAD")
        require(command("git", "rev-parse", HEAD + ":android-native") == command("git", "rev-parse", "HEAD:android-native"), "Android source differs from tested candidate")
        manifest = json.loads(SEED.read_text(encoding="utf-8"))
        size = verify_metadata(pin, api(f"actions/runs/{RUN}"), api(f"actions/artifacts/{pin['artifact_id']}"))
        with tempfile.TemporaryDirectory(prefix="fenver-promotion-") as td:
            tmp = Path(td)
            archive = tmp / "candidate.zip"
            with archive.open("xb") as stream:
                subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{pin['artifact_id']}/zip"], stdout=stream, cwd=ROOT, timeout=180, check=True)
            candidate = tmp / APK
            verify_archive(archive, candidate, pin, size, manifest)
            sdk = Path(os.environ["ANDROID_HOME"]) / "build-tools"
            bt = max((p for p in sdk.iterdir() if (p / "aapt").is_file() and (p / "apksigner").is_file()), key=lambda p: tuple(map(int, p.name.split("."))))
            verify_badging(command(str(bt / "aapt"), "dump", "badging", str(candidate)), command(str(bt / "apksigner"), "verify", "--verbose", "--print-certs", str(candidate)))
            target = ROOT / "android-native/app/build/outputs/apk/release/app-release.apk"
            target.parent.mkdir(parents=True, exist_ok=True)
            # No overwrite of a previous build; the tag promotion lane never builds.
            with target.open("xb") as out, candidate.open("rb") as src:
                while chunk := src.read(1024 * 1024):
                    out.write(chunk)
        print("V042-PROMOTION=ok exact tested candidate bytes")
        return 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print(f"V042-PROMOTION=fail: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
