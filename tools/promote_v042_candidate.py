"""Retrieve only the immutable, previously tested 0.42.0 signing artifact.

No private signing key is used. A pinned artifact ID and archive digest, exact
run/head, and independently signed seed are mandatory. Missing or expired
artifacts fail; never rebuild as a fallback. This does not replace deployment
or physical-device acceptance. The code82 pin and immutable run/head
are populated only after actual artifact verification. Code77/78/79/80/81 pins and the
old seed are historical records, never fallback candidates.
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

from verify_release_apk import verify_release_apk, verify_signature

ROOT = Path(__file__).resolve().parents[1]
REPO = "abonla599/fenver"
TAG = "v0.42.0"
# Filled with the immutable code82 workflow_dispatch run and source commit
# only after independent artifact/APK verification. No old candidate fallback.
RUN = 51518860861
HEAD = "c1caecba70b87c61f22b9170b53d45f312a01ad4"
BUILT_TREE = "220cdf8d1dd3f5e91b9587fc02b4f17b8e4aef28"
ANDROID_TREE = "82a982fd471303079ac761043245e3090961a4d8"
BRANCH = "release-prep/v0420-final-code82-candidate"
ARTIFACT = "fenver-0.42.0-code82-signed-candidate"
APK = "fenver-0.42.0.apk"
CERT = "3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002"
PIN_PATH = Path("docs/v042-code82-candidate-artifact.json")
SEED_PATH = Path("backend/app/web/site/version.json")
OLD_APK_SHA256 = "d58329b9a50cd5d87c2a40285ee4a534745566418c82b8d158163eb639c2b4e0"
OLD_ARCHIVE_SHA256 = "c1619b73731057d950c5f97c3315403ea688dc89a3dbe53aa01cb636d7d5352b"
OLD_ARTIFACT_ID = 17681867395
CODE78_PIN = {
    "artifact_id": 17722462265,
    "archive_sha256": "8e6ff3cae137514d33e2ba5bb16c08dddd99949ed5332f59cdc65e54c3fddaa0",
    "run_attempt": 1,
    "apk_sha256": "507bfdfb658f90dd3f8bb58b53c17efc1d03969c34eedbce72d9ae191079d6bf",
    "apk_size": 8269595
}
CODE79_PIN = {
    "artifact_id": 17734232762,
    "archive_sha256": "db9426fdce355f5af622560bddae916448511f6388542ecc0072af99956d4903",
    "run_attempt": 1,
    "apk_sha256": "ab1363a5a75c437daaa9f7ed5a82a706a6bf8c7021dc9061d418560b9cea233e",
    "apk_size": 8318227
}
CODE80_PIN = {
    "artifact_id": 17736519379,
    "archive_sha256": "b2e61bf1386667d59c5207a59378ff2bf203b2d440d339ba294eb64e5c5466f3",
    "run_attempt": 1,
    "apk_sha256": "ff00c31c0af38ea4da41567a229b37ee255938c197345e0de72c74172dc53791",
    "apk_size": 8321879
}
CODE81_PIN = {
    "artifact_id": 17739616163,
    "archive_sha256": "246399262b137d80f282c539434f9cab89ad6a5d7c5e7b0579c8f63691c0eb2f",
    "run_attempt": 1,
    "apk_sha256": "bbb086ccf9d7712985b95173eeec8471892682159308c15d51aa2ae1513d8c53",
    "apk_size": 8332815
}
# Observed first dispatch; verify_metadata still requires the exact raw API attempt.
VERIFIED_PIN = {
    "artifact_id": 17740534263,
    "archive_sha256": "5031c9dbff12fc17558cc6515d60ef1ad1132ffa081204c7f12753fe40cedeff",
    "run_attempt": 1,
    "apk_sha256": "6da0418f2b7a8d69f33502e913c44e1941e3796e743df40012cb1867376c050b",
    "apk_size": 8321227
}
VERIFIED_ARCHIVE_SIZE = 7958804
MAX_ARCHIVE = 100 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_binding():
    require(type(RUN) is int and RUN > 0, "code82 candidate run not verified")
    require(isinstance(HEAD, str) and re.fullmatch(r"[0-9a-f]{40}", HEAD), "code82 candidate head not verified")
    require(RUN != 51378529908 and HEAD != "cabde5a1558d2dc8cf94d241df0603550acbd761", "retired code77 candidate binding")
    require(RUN != 51474335912 and HEAD != "0a2cb9e4d165bea03c56bb47197cd6041f681862", "retired code78 candidate binding")
    require(RUN != 51504348918 and HEAD != "29deb5fb78d68234ff9d1d3ea9b063a29026f926", "retired code79 candidate binding")
    require(RUN != 51511953420 and HEAD != "f91de76b1790d3edc3987f9bafe46aa8762282b4", "retired code80 candidate binding")
    require(RUN != 51514836285 and HEAD != "9a1932939019a05cfae4a8d2d8c198f0ad6d171d", "retired code81 candidate binding")


def validate_pin(pin):
    require(isinstance(pin, dict) and set(pin) == {"artifact_id", "archive_sha256", "run_attempt", "apk_sha256", "apk_size"}, "missing or unexpected promotion pin fields")
    require(type(pin["artifact_id"]) is int and pin["artifact_id"] > 0, "invalid artifact ID")
    require(type(pin["run_attempt"]) is int and pin["run_attempt"] > 0, "invalid run attempt")
    require(isinstance(pin["archive_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", pin["archive_sha256"]), "invalid archive digest")
    require(isinstance(pin["apk_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", pin["apk_sha256"]), "invalid APK digest")
    require(type(pin["apk_size"]) is int and 0 < pin["apk_size"] <= MAX_ARCHIVE, "invalid APK size")
    require(pin["artifact_id"] != OLD_ARTIFACT_ID and pin["archive_sha256"] != OLD_ARCHIVE_SHA256
            and pin["apk_sha256"] != OLD_APK_SHA256, "retired code77 candidate pin")
    require(all(pin[key] != CODE78_PIN[key] for key in ("artifact_id", "archive_sha256", "apk_sha256")), "retired code78 candidate pin")
    require(all(pin[key] != CODE79_PIN[key] for key in ("artifact_id", "archive_sha256", "apk_sha256")), "retired code79 candidate pin")
    require(all(pin[key] != CODE80_PIN[key] for key in ("artifact_id", "archive_sha256", "apk_sha256")), "retired code80 candidate pin")
    require(all(pin[key] != CODE81_PIN[key] for key in ("artifact_id", "archive_sha256", "apk_sha256")), "retired code81 candidate pin")
    require(pin == VERIFIED_PIN, "pin differs from independently verified code82 artifact")


def require_seed_binding(pin, manifest):
    validate_pin(pin)
    require(isinstance(manifest, dict) and manifest.get("version") == TAG[1:]
            and manifest.get("apk_name") == APK, "wrong revised candidate seed identity")
    require(manifest.get("sha256") == pin["apk_sha256"] and type(manifest.get("size")) is int
            and manifest["size"] == pin["apk_size"], "seed does not match verified code82 pin")


def load_candidate_materials(root=ROOT):
    """Read only the revised pin and repository signed seed; fail before API/build."""
    validate_binding()
    pin = json.loads((root / PIN_PATH).read_text(encoding="utf-8"))
    manifest = json.loads((root / SEED_PATH).read_text(encoding="utf-8"))
    require_seed_binding(pin, manifest)
    verify_signature(manifest)
    return pin, manifest


def verify_metadata(pin, run, artifact):
    validate_binding()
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
    require(type(size) is int and size == VERIFIED_ARCHIVE_SIZE and 0 < size <= MAX_ARCHIVE, "invalid or unexpected archive size")
    return size


def verify_archive(archive, dest, pin, size, manifest):
    require_seed_binding(pin, manifest)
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
    require(len(packages) == 1 and re.match(r"^package: name='xyz[.]fenever[.]assistant[.]native' versionCode='82' versionName='0[.]42[.]0'( |$)", packages[0]), "wrong candidate package metadata")
    require(not any(line.startswith("application-debuggable") for line in badging.splitlines()), "debuggable candidate")
    lines = certs.splitlines()
    require([line for line in lines if line.startswith("Verified using v2 scheme (APK Signature Scheme v2):")] ==
            ["Verified using v2 scheme (APK Signature Scheme v2): true"] and
            [line for line in lines if line.startswith("Number of signers:")] == ["Number of signers: 1"],
            "not single signer v2 candidate")
    digests = [line for line in lines if "certificate SHA-256 digest:" in line]
    require(digests in (["Signer #1 certificate SHA-256 digest: " + CERT], ["V2 Signer: certificate SHA-256 digest: " + CERT]), "wrong official certificate")


def command(*args, root=ROOT):
    return subprocess.check_output(args, cwd=root, text=True, timeout=60).strip()


def verify_candidate_source(root=ROOT):
    validate_binding()
    # The new promotion pin binds the exact built source and Android subtree.
    command("git", "merge-base", "--is-ancestor", HEAD, "HEAD", root=root)
    require(command("git", "rev-parse", HEAD + "^{tree}", root=root) == BUILT_TREE,
            "candidate build tree differs from independently verified source")
    require(command("git", "rev-parse", HEAD + ":android-native", root=root) == ANDROID_TREE
            == command("git", "rev-parse", "HEAD:android-native", root=root),
            "Android source differs from tested candidate")


def api(path):
    return json.loads(command("gh", "api", f"repos/{REPO}/{path}"))


def main():
    import os
    try:
        require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/tags/" + TAG, "not official v0.42 tag context")
        pin, manifest = load_candidate_materials()
        # Full history checkout; fail closed if ancestry cannot be proved.
        verify_candidate_source()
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
