"""Real OpenSSL checks with the tracked production public signature, and
test-only ephemeral keys to exercise byte comparison without any release key.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("verify_release_apk", ROOT / "tools/verify_release_apk.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

requires_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="tag gate uses system OpenSSL on Ubuntu")


@requires_openssl
def test_tracked_seed_uses_actual_trusted_key():
    seed = json.loads(gate.SEED.read_text(encoding="utf-8"))
    gate.verify_signature(seed)
    tampered = dict(seed, sha256="0" * 64)
    with pytest.raises(ValueError, match="signature verification failed"):
        gate.verify_signature(tampered)


@pytest.fixture
def synthetic_manifest(tmp_path, monkeypatch):
    # Explicit synthetic signing key; no private release key is accessed.
    private = ec.generate_private_key(ec.SECP256R1())
    public_der = private.public_key().public_bytes(serialization.Encoding.DER,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo)
    monkeypatch.setattr(gate, "PUBLIC_KEY_HEX", public_der.hex())
    apk = tmp_path / "fenver-0.41.0.apk"
    blob = b"synthetic artifact bytes only; not an APK"
    apk.write_bytes(blob)
    manifest = {
        "version": "0.41.0", "apk_name": apk.name,
        "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob),
    }
    signature = private.sign(gate.canonical_for_manifest(manifest), ec.ECDSA(hashes.SHA256()))
    manifest["signature"] = signature.hex()
    return apk, manifest


@requires_openssl
def test_real_signature_and_exact_synthetic_bytes_pass(synthetic_manifest):
    apk, manifest = synthetic_manifest
    assert gate.verify_release_apk("v0.41.0", apk, manifest) == (manifest["size"], manifest["sha256"])


@requires_openssl
@pytest.mark.parametrize("case,error", [
    ("version", "version does not match"),
    ("tag", "invalid release tag"),
    ("filename", "filename does not match"),
    ("missing_signature", "signature missing"),
    ("invalid_signature", "signature verification failed"),
    ("size", "byte size differs"),
    ("digest", "SHA256 differs"),
    ("wrong_file", "filename does not match"),
    ("invalid_size", "size must be"),
    ("invalid_sha", "SHA256 is invalid"),
])
def test_fail_closed(synthetic_manifest, case, error):
    apk, manifest = synthetic_manifest
    tag = "v0.41.0"
    if case == "version":
        manifest["version"] = "0.42.0"
    elif case == "tag":
        tag = "release-prep/v0410-stability"
    elif case == "filename":
        manifest["apk_name"] = "different.apk"
    elif case == "missing_signature":
        del manifest["signature"]
    elif case == "invalid_signature":
        manifest["signature"] = "00" * 70
    elif case == "size":
        apk.write_bytes(apk.read_bytes() + b"!")
    elif case == "digest":
        original = apk.read_bytes()
        apk.write_bytes(b"!" + original[1:])
    elif case == "wrong_file":
        apk = apk.with_name("other.apk")
    elif case == "invalid_size":
        manifest["size"] = True
    elif case == "invalid_sha":
        manifest["sha256"] = "x" * 64
    with pytest.raises(ValueError, match=error):
        gate.verify_release_apk(tag, apk, manifest)


@pytest.fixture
def synthetic_publication(tmp_path, monkeypatch, synthetic_manifest):
    """Exercise the existing tag entry point with a truly signed synthetic blob.

    The current real release had matching seed/changelog/installer but lagging
    guide versions. Retain that shape without touching public data or key material.
    """
    import sys

    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    import gen_changelog

    apk, manifest = synthetic_manifest
    checkout = tmp_path / "repo"
    files = {
        "android-native/app/build.gradle": 'defaultConfig {\n    versionCode 80\n    versionName "0.41.0"\n}\n',
        "docs/releases/v0.41.0.md": "# v0.41.0 更新说明\n\n<!-- scope: installer -->\n\n## 优化了什么\n\n- 合成验收说明。\n",
        "docs/用户手册.md": "# Fenver 用户手册\n\n本手册面向 **0.41.0 正式版**。\n\n- Android：下载 `fenver-0.41.0.apk`。\n",
        "android-native/README.md": "# Android\n\n本工程使用 Kotlin 和 Jetpack Compose。0.41.0 正式版安装包是原生客户端。\n\n- 正式 0.41.0：`versionName` 为 `0.41.0`、`versionCode` 为 80。\n\n0.40.0 增加历史功能。\n",
        "backend/app/web/site/version.json": json.dumps(manifest),
    }
    for relative, content in files.items():
        path = checkout / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (checkout / "backend/app/web/site/changelog.json").write_text(
        gen_changelog.render(gen_changelog.build(checkout)), encoding="utf-8"
    )
    monkeypatch.setattr(gate, "REPO", checkout)
    monkeypatch.setattr(gate, "SEED", checkout / "backend/app/web/site/version.json")
    monkeypatch.setattr(sys, "argv", ["verify_release_apk.py", "--tag", "v0.41.0", "--apk", str(apk)])
    return checkout


@requires_openssl
def test_tag_publication_accepts_matched_guides(synthetic_publication, capsys):
    assert gate.main() == 0
    assert "RELEASE-APK-PROVENANCE=ok" in capsys.readouterr().out


@requires_openssl
@pytest.mark.parametrize("relative,old,new,expected", [
    ("docs/用户手册.md", "0.41.0 正式版", "0.40.0 正式版", "用户手册"),
    ("docs/用户手册.md", "fenver-0.41.0.apk", "fenver-0.40.0.apk", "用户手册"),
    ("android-native/README.md", "0.41.0 正式版安装包", "0.40.0 正式版安装包", "android-native/README.md"),
    ("android-native/README.md", "正式 0.41.0：", "正式 0.40.0：", "android-native/README.md"),
    ("android-native/README.md", "为 `0.41.0`", "为 `0.40.0`", "android-native/README.md"),
    ("android-native/README.md", "为 80", "为 79", "android-native/README.md"),
    ("android-native/README.md", "正式 0.41.0：", "开发预览 0.41.0：", "android-native/README.md"),
    ("android-native/app/build.gradle", 'versionName "0.41.0"', 'versionName "0.40.0"', "build.gradle"),
])
def test_tag_publication_refuses_stale_or_missing_release_fact(synthetic_publication, capsys, relative, old, new, expected):
    path = synthetic_publication / relative
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    assert gate.main() == 1
    captured = capsys.readouterr()
    assert expected in captured.err
    assert "RELEASE-APK-PROVENANCE=ok" not in captured.out


def test_checked_out_guides_follow_public_seed_not_unreleased_gradle():
    # Development branches may carry a later candidate/versionName; that does
    # not make the candidate a formally published installer. Their public
    # guides need to agree with the tracked signed seed, not versionName.
    seed = json.loads(gate.SEED.read_text(encoding="utf-8"))
    guide_code = gate.require_public_guide_versions(ROOT, seed["version"])
    gradle_version, gradle_code = gate._gradle_release_identity(ROOT)
    if seed["version"] == gradle_version:
        assert guide_code == gradle_code


@requires_openssl
@pytest.mark.parametrize("relative,suffix", [
    ("docs/用户手册.md", "\n本手册面向 **0.40.0 正式版**。\n"),
    ("docs/用户手册.md", "\n旧版安装链接：`fenver-0.40.0.apk`\n"),
    ("android-native/README.md", "\n0.40.0 正式版安装包是原生客户端。\n"),
    ("android-native/app/build.gradle", '\nversionName "0.40.0"\n'),
    ("android-native/app/build.gradle", '\nversionCode 79\n'),
])
def test_tag_publication_refuses_ambiguous_release_facts(synthetic_publication, capsys, relative, suffix):
    path = synthetic_publication / relative
    with path.open("a", encoding="utf-8") as stream:
        stream.write(suffix)
    assert gate.main() == 1
    captured = capsys.readouterr()
    assert relative in captured.err
    assert "RELEASE-APK-PROVENANCE=ok" not in captured.out


@requires_openssl
@pytest.mark.parametrize("relative", ["docs/用户手册.md", "android-native/README.md", "android-native/app/build.gradle"])
def test_tag_publication_refuses_missing_guide_or_gradle(synthetic_publication, capsys, relative):
    (synthetic_publication / relative).unlink()
    assert gate.main() == 1
    captured = capsys.readouterr()
    assert relative in captured.err
    assert "RELEASE-APK-PROVENANCE=ok" not in captured.out


def test_development_guide_ahead_of_public_seed_is_not_allowed(synthetic_publication):
    # The draft notes and Gradle can move ahead; official manuals cannot.
    manual = synthetic_publication / "docs/用户手册.md"
    manual.write_text(manual.read_text(encoding="utf-8").replace("0.41.0", "0.42.0"), encoding="utf-8")
    with pytest.raises(ValueError, match="docs/用户手册.md"):
        gate.require_public_guide_versions(synthetic_publication, "0.41.0")


def test_development_gradle_ahead_of_seed_keeps_guides_on_published_version(synthetic_publication):
    gradle = synthetic_publication / "android-native/app/build.gradle"
    gradle.write_text(
        gradle.read_text(encoding="utf-8").replace('versionName "0.41.0"', 'versionName "0.42.0"')
        .replace("versionCode 80", "versionCode 81"),
        encoding="utf-8",
    )
    assert gate.require_public_guide_versions(synthetic_publication, "0.41.0") == 80
    assert gate._gradle_release_identity(synthetic_publication) == ("0.42.0", 81)
    with pytest.raises(ValueError, match="docs/用户手册.md"):
        gate.require_public_release_docs(synthetic_publication, "0.42.0")


@requires_openssl
def test_publication_cli_refuses_live_mismatch_after_local_checks(synthetic_publication, monkeypatch, capsys):
    import public_apk

    assert not public_apk.required("v0.45.0")
    assert public_apk.required("v0.46.0") and public_apk.required("v1.0.0")
    # Use the existing historical fixture to exercise the future publication branch.
    monkeypatch.setattr(public_apk, "required", lambda tag: True)

    def mismatch(tag, manifest):
        raise ValueError("/v1/update/info differs from signed seed")

    monkeypatch.setattr(public_apk, "verify_public_distribution", mismatch)
    assert gate.main() == 1
    assert "/v1/update/info" in capsys.readouterr().err
