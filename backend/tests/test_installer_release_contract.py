"""Regression for dynamic installer-version metadata in historical UI tests.

All file writes stay in tmp_path. The seed uses a freshly generated synthetic
P-256 key, never the release signing key or actual installation package.
"""

import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
import pytest

from tests._installer_release_contract import assert_declared_installer_release

import gen_changelog
import release_marker
import verify_release_apk


def _write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _note(root, version, *, draft=False, title=None):
    publication = "<!-- publication: draft -->\n" if draft else ""
    return _write(root, f"docs/releases/v{version}.md",
                  f"# v{title or version} 更新说明\n\n"
                  f"<!-- scope: installer -->\n{publication}\n"
                  "## 修复了什么\n\n- Synthetic regression fixture.\n")


def _gradle(root, version, code):
    return _write(root, "android-native/app/build.gradle",
                  f'defaultConfig {{\n    versionCode {code}\n    versionName "{version}"\n}}\n')


@pytest.fixture
def installer_fixture(tmp_path, monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    public_der = key.public_key().public_bytes(serialization.Encoding.DER,
                                              serialization.PublicFormat.SubjectPublicKeyInfo)
    monkeypatch.setattr(verify_release_apk, "PUBLIC_KEY_HEX", public_der.hex())

    def create(public_version="0.52.0", public_code=94, *, declared=None, code=None):
        declared = declared or public_version
        code = public_code if code is None else code
        _gradle(tmp_path, declared, code)
        _write(tmp_path, "docs/用户手册.md",
               f"本手册面向 **{public_version} 正式版**。\n下载 `fenver-{public_version}.apk`。\n")
        _write(tmp_path, "android-native/README.md",
               f"本工程使用 Kotlin。{public_version} 正式版安装包。\n"
               f"- 正式 {public_version}：`versionName` 为 `{public_version}`、"
               f"`versionCode` 为 {public_code}。\n")
        manifest = {"version": public_version, "apk_name": f"fenver-{public_version}.apk",
                    "size": 12, "sha256": hashlib.sha256(b"fixture-only").hexdigest()}
        manifest["signature"] = key.sign(verify_release_apk.canonical_for_manifest(manifest),
                                             ec.ECDSA(hashes.SHA256())).hex()
        _write(tmp_path, "backend/app/web/site/version.json", json.dumps(manifest))
        _note(tmp_path, public_version)
        if declared != public_version:
            _note(tmp_path, declared, draft=True)
        versions = dict.fromkeys([declared, public_version])
        _write(tmp_path, release_marker.APP_JS_RELPATH,
               "".join(f"/* release-marker-v{version} */\n" for version in versions))
        _write(tmp_path, Path(gen_changelog.output_path(str(tmp_path))).relative_to(tmp_path),
               gen_changelog.render(gen_changelog.build(str(tmp_path))))
        return tmp_path

    return create


def test_later_published_installer_is_not_pinned_to_code85(installer_fixture):
    assert_declared_installer_release(installer_fixture())


def test_later_draft_uses_actual_declared_version_and_keeps_public_seed(installer_fixture):
    assert_declared_installer_release(installer_fixture(declared="0.53.0", code=95))


def test_missing_declared_draft_note_is_rejected_even_when_public_note_exists(installer_fixture):
    root = installer_fixture(declared="0.53.0", code=95)
    (root / "docs/releases/v0.53.0.md").unlink()
    with pytest.raises(AssertionError, match="missing declared installer release note"):
        assert_declared_installer_release(root)


def test_wrong_declared_note_title_is_rejected(installer_fixture):
    root = installer_fixture(declared="0.53.0", code=95)
    _note(root, "0.53.0", draft=True, title="0.99.0")
    with pytest.raises(AssertionError, match="release note title does not match"):
        assert_declared_installer_release(root)


def test_new_candidate_cannot_reuse_published_version_code(installer_fixture):
    root = installer_fixture(declared="0.53.0", code=94)
    with pytest.raises(AssertionError, match="versionCode must advance"):
        assert_declared_installer_release(root)


def test_signed_but_older_installer_cannot_replace_continuity_baseline(installer_fixture):
    root = installer_fixture(public_version="0.44.0", public_code=84)
    with pytest.raises(AssertionError, match="continuity floor"):
        assert_declared_installer_release(root)


def test_published_signature_still_must_verify(installer_fixture):
    root = installer_fixture()
    path = root / "backend/app/web/site/version.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["sha256"] = "0" * 64
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="signature verification failed"):
        assert_declared_installer_release(root)


def test_draft_must_not_be_duplicated_or_publicized(installer_fixture):
    root = installer_fixture(declared="0.53.0", code=95)
    _note(root, "0.54.0", draft=True)
    with pytest.raises(AssertionError, match="sole unpublished draft"):
        assert_declared_installer_release(root)


def test_canonical_generated_public_material_still_matches_seed(installer_fixture):
    root = installer_fixture(declared="0.53.0", code=95)
    _note(root, "0.53.0", draft=False)
    with pytest.raises(ValueError, match="stale public changelog"):
        assert_declared_installer_release(root)


def test_backend_only_publication_keeps_previous_installer_identity(installer_fixture):
    root = installer_fixture()
    _write(root, "docs/releases/v0.53.0.md",
           "# v0.53.0 更新说明\n\n<!-- scope: server-only -->\n\n"
           "## 修复了什么\n\n- Synthetic backend-only release.\n")
    _write(root, release_marker.APP_JS_RELPATH,
           "/* release-marker-v0.53.0 */\n/* release-marker-v0.52.0 */\n")
    _write(root, Path(gen_changelog.output_path(str(root))).relative_to(root),
           gen_changelog.render(gen_changelog.build(str(root))))
    assert_declared_installer_release(root)


def test_current_installer_marker_must_be_exact_not_a_prefix(installer_fixture):
    root = installer_fixture()
    _write(root, release_marker.APP_JS_RELPATH, "/* release-marker-v0.52.01 */\n")
    with pytest.raises((AssertionError, release_marker.MarkerSourceError), match="marker|canonical"):
        assert_declared_installer_release(root)


def test_new_published_version_must_not_reuse_known_baseline_code(installer_fixture):
    root = installer_fixture(public_version="0.52.0", public_code=85)
    with pytest.raises(AssertionError, match="continuity floor"):
        assert_declared_installer_release(root)


def test_published_legacy_default_scope_keeps_canonical_installer_semantics(installer_fixture):
    root = installer_fixture()
    _write(root, "docs/releases/v0.52.0.md",
           "# v0.52.0 更新说明\n\n## 修复了什么\n\n- Synthetic fixture.\n")
    _write(root, Path(gen_changelog.output_path(str(root))).relative_to(root),
           gen_changelog.render(gen_changelog.build(str(root))))
    assert_declared_installer_release(root)


def test_gradle_duplicate_version_code_is_rejected(installer_fixture):
    root = installer_fixture()
    gradle = root / "android-native/app/build.gradle"
    gradle.write_text(gradle.read_text(encoding="utf-8") + "\nversionCode 85\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ambiguous versionCode"):
        assert_declared_installer_release(root)
