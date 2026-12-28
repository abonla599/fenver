"""Fail-closed tag publication check against the repository's signed seed manifest.

Uses only Python stdlib and the runner's system OpenSSL. No private key is
required. This is additional to the local deployment pre-tag gate, never a
replacement for live deployment, physical upgrade or rollback checks.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))
from app.core.release_signature import (  # noqa: E402
    PUBLIC_KEY_HEX, canonical_for_manifest, signature_shape_ok,
)

SEED = REPO / "backend/app/web/site/version.json"


def verify_signature(manifest):
    signature = manifest.get("signature")
    if not signature_shape_ok(signature):
        raise ValueError("manifest signature missing or malformed")
    # The canonical public key is the identical trust anchor used by Android.
    # PEM wrapping is just an encoding of the repository's DER bytes.
    encoded = base64.b64encode(bytes.fromhex(PUBLIC_KEY_HEX)).decode("ascii")
    pem = "-----BEGIN PUBLIC KEY-----\n" + "\n".join(textwrap.wrap(encoded, 64)) + "\n-----END PUBLIC KEY-----\n"
    with tempfile.TemporaryDirectory(prefix="fenver-manifest-verify-") as tmp:
        key = Path(tmp) / "public.pem"
        sig = Path(tmp) / "manifest.sig"
        payload = Path(tmp) / "payload"
        key.write_text(pem, encoding="ascii")
        sig.write_bytes(bytes.fromhex(signature))
        payload.write_bytes(canonical_for_manifest(manifest))
        result = subprocess.run(
            ["openssl", "dgst", "-sha256", "-verify", str(key),
             "-signature", str(sig), str(payload)],
            capture_output=True, timeout=30, check=False,
        )
        if result.returncode != 0:
            raise ValueError("manifest signature verification failed")


def verify_release_apk(tag, apk, manifest):
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a JSON object")
    if not re.fullmatch(r"v[0-9]+(?:\.[0-9]+)+", tag):
        raise ValueError("invalid release tag")
    version = tag[1:]
    name = f"fenver-{version}.apk"
    if manifest.get("version") != version:
        raise ValueError("manifest version does not match tag")
    if manifest.get("apk_name") != name or apk.name != name:
        raise ValueError("manifest/APK filename does not match tag")
    expected_size = manifest.get("size")
    expected_sha = manifest.get("sha256")
    if type(expected_size) is not int or expected_size <= 0:
        raise ValueError("manifest size must be a positive integer")
    if not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise ValueError("manifest SHA256 is invalid")
    verify_signature(manifest)

    digest = hashlib.sha256()
    size = 0
    with apk.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            digest.update(chunk)
    if size != expected_size:
        raise ValueError("APK byte size differs from signed manifest")
    if digest.hexdigest() != expected_sha:
        raise ValueError("APK SHA256 differs from signed manifest")
    return size, digest.hexdigest()


_VERSION = r"(?:0|[1-9][0-9]*)[.](?:0|[1-9][0-9]*)[.](?:0|[1-9][0-9]*)"
_MANUAL = "docs/用户手册.md"
_NATIVE_GUIDE = "android-native/README.md"
_GRADLE = "android-native/app/build.gradle"


def _one_fact(text, pattern, source, fact):
    matches = re.findall(pattern, text, flags=re.M)
    if len(matches) != 1:
        raise ValueError(f"{source}: missing or ambiguous {fact}")
    return matches[0]


def require_public_guide_versions(repo_root, version):
    """Check explicit formal-guide claims, not incidental historical mentions.

    A development checkout may legitimately have a newer Gradle version than
    its published seed. This function checks the guides against the caller's
    public version and returns the guide's documented installer versionCode.
    Actual tag publication additionally calls require_public_release_docs.
    """
    if not isinstance(version, str) or not re.fullmatch(_VERSION, version):
        raise ValueError("invalid public guide version")
    root = Path(repo_root)
    manual = (root / _MANUAL).read_text(encoding="utf-8")
    native = (root / _NATIVE_GUIDE).read_text(encoding="utf-8")
    manual_version = _one_fact(
        manual, r"^本手册面向[ \t]+\*\*(" + _VERSION + r")[ \t]+正式版\*\*",
        _MANUAL, "formal version",
    )
    if manual_version != version:
        raise ValueError(f"{_MANUAL}: formal version {manual_version} != {version}")
    examples = re.findall(r"`fenver-(" + _VERSION + r")[.]apk`", manual)
    if set(examples) != {version}:
        raise ValueError(f"{_MANUAL}: installed APK example must be fenver-{version}.apk")
    intro_version = _one_fact(
        native, r"(" + _VERSION + r")[ \t]+正式版安装包", _NATIVE_GUIDE,
        "formal installation version",
    )
    declared_version, version_name, version_code = _one_fact(
        native,
        r"^[ \t]*-[ \t]+正式[ \t]+(" + _VERSION + r")[：:][ \t]*"
        r"`versionName`[ \t]+为[ \t]+`(" + _VERSION + r")`[、，,][ \t]*"
        r"`versionCode`[ \t]+为[ \t]+([1-9][0-9]*)(?![0-9])(?=[ \t。，、,;；]|$)",
        _NATIVE_GUIDE, "formal Android versionName/versionCode declaration",
    )
    if any(claim != version for claim in (intro_version, declared_version, version_name)):
        raise ValueError(f"{_NATIVE_GUIDE}: formal version declarations must equal {version}")
    return int(version_code)


def _gradle_release_identity(repo_root):
    text = (Path(repo_root) / _GRADLE).read_text(encoding="utf-8")
    active = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    active = re.sub(r"(?m)//[^\r\n]*", "", active)
    values = {}
    for field, pattern in (
        ("versionName", r'"(' + _VERSION + r')"'),
        ("versionCode", r"([1-9][0-9]*)"),
    ):
        if len(re.findall(r"\b" + field + r"\b", active)) != 1:
            raise ValueError(f"{_GRADLE}: missing or ambiguous {field}")
        values[field] = _one_fact(
            active, r"^[ \t]*" + field + r"[ \t]+" + pattern + r"[ \t]*$",
            _GRADLE, field,
        )
    return values["versionName"], int(values["versionCode"])


def require_public_release_docs(repo_root, version):
    """Installer publication must agree with both formal guides and Gradle.

    The tag flow has already verified the signed seed and exact APK bytes.
    This extra read-only gate catches stale public declarations even when the
    signed seed and generated changelog agree. It cannot prove that every
    prose feature claim is implemented or replace physical-device acceptance.
    """
    guide_code = require_public_guide_versions(repo_root, version)
    gradle_version, gradle_code = _gradle_release_identity(repo_root)
    if gradle_version != version:
        raise ValueError(f"{_GRADLE}: versionName {gradle_version} != {version}")
    if guide_code != gradle_code:
        raise ValueError(f"{_NATIVE_GUIDE}: formal versionCode {guide_code} != {gradle_code} from {_GRADLE}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--apk", required=True, type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads(SEED.read_text(encoding="utf-8"))
        # Verify real signed bytes, then the actual public generated material.
        # A draft/omitted or stale note cannot authorize public publication.
        size, sha = verify_release_apk(args.tag, args.apk, manifest)
        from release_marker import note_scope_value
        from gen_changelog import require_public_installable
        _, reason = note_scope_value(str(REPO), args.tag, True)
        if reason is not None:
            raise ValueError(reason)
        require_public_installable(REPO, manifest["version"])
        require_public_release_docs(REPO, manifest["version"])
        from public_apk import required, verify_public_distribution
        if required(args.tag):
            verify_public_distribution(args.tag, manifest)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        print(f"RELEASE-APK-PROVENANCE=fail: {exc}", file=sys.stderr)
        return 1
    print(f"RELEASE-APK-PROVENANCE=ok size={size} sha256={sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
