"""Candidate declaration checks do not grant signing or publication authority."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import gen_changelog
import preflight_v045_candidate as gate
import promote_v044_candidate as historical


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    # The fixture is version-bound, not linked to whatever future release
    # state happens to be checked out when the historical check is run.
    previous = gate.published_seed(ROOT)
    files = {
        "android-native/app/build.gradle": 'versionName "0.45.0"\nversionCode 85\n',
        "backend/app/web/static/app.js": "/* release-marker-v0.45.0 */\n",
        "android-native/README.md": (
            "0.44.0 正式版安装包\n"
            "- 正式 0.44.0：`versionName` 为 `0.44.0`、`versionCode` 为 84。\n"
        ),
        "docs/用户手册.md": "本手册面向 **0.44.0 正式版**\n`fenver-0.44.0.apk`\n",
        "docs/releases/v0.44.0.md": "# v0.44.0\n<!-- scope: installer -->\n## 修复了什么\n- fixture\n",
        "docs/releases/v0.45.0.md": (
            "# v0.45.0\n<!-- scope: installer -->\n<!-- publication: draft -->\n"
            "候选草稿（未发布、不可安装）：fixture\n## 优化了什么\n- fixture\n"
        ),
    }
    for path, body in files.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    (tmp_path / gate.SEED_PATH).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / gate.SEED_PATH).write_bytes(previous)
    Path(gen_changelog.output_path(str(tmp_path))).write_text(
        gen_changelog.render(gen_changelog.build(str(tmp_path))), encoding="utf-8")
    monkeypatch.setattr(gate, "published_seed", lambda _root: previous)
    return tmp_path


def test_candidate_keeps_formal_distribution_at_previous_version(candidate):
    gate.check_draft(candidate, {})
    assert gen_changelog.require_public_installable(candidate, "0.44.0") == "0.44.0"
    with pytest.raises(ValueError, match="public installable changelog"):
        gen_changelog.require_public_installable(candidate, "0.45.0")
    with pytest.raises(ValueError, match="incorrect code84"):
        historical.validate_installer_tag(
            (candidate / "android-native/app/build.gradle").read_text(), "refs/tags/v0.44.0")


@pytest.mark.parametrize("ref, base", [
    ("refs/heads/main", ""), ("refs/tags/v0.45.0", ""),
    ("refs/heads/release-prep/v0450-final-code85-candidate", ""),
    ("refs/pull/1/merge", "main"),
])
def test_draft_rejects_formal_and_signing_context(candidate, ref, base):
    with pytest.raises(ValueError, match="development-only"):
        gate.check_draft(candidate, {"GITHUB_REF": ref, "GITHUB_BASE_REF": base})


@pytest.mark.parametrize("change", [
    "wrong-version", "wrong-code", "duplicate-code", "changed-seed",
    "missing-draft", "early-publication", "wrong-marker", "stale-guide",
    "unexpected-pin", "changed-anchor",
])
def test_preparation_fails_closed_on_mutated_candidate(candidate, monkeypatch, change):
    tmp_path = candidate
    if change == "changed-anchor":
        monkeypatch.setattr(gate, "published_seed", lambda _root: b"wrong-anchor")
    gradle = tmp_path / "android-native/app/build.gradle"
    draft = tmp_path / "docs/releases/v0.45.0.md"
    js = tmp_path / "backend/app/web/static/app.js"
    if change == "wrong-version":
        gradle.write_text(gradle.read_text().replace('versionName "0.45.0"', 'versionName "0.44.0"'))
    elif change == "wrong-code":
        gradle.write_text(gradle.read_text().replace("versionCode 85", "versionCode 84"))
    elif change == "duplicate-code":
        gradle.write_text(gradle.read_text() + "\nversionCode 85\n")
    elif change == "changed-seed":
        seed = tmp_path / gate.SEED_PATH
        data = json.loads(seed.read_text())
        data["version"] = "0.45.0"
        seed.write_text(json.dumps(data))
    elif change == "missing-draft":
        draft.unlink()
    elif change == "early-publication":
        draft.write_text(draft.read_text().replace("<!-- publication: draft -->\n", ""))
    elif change == "wrong-marker":
        js.write_text(js.read_text().replace("release-marker-v0.45.0", "release-marker-v0.45.1"))
    elif change == "stale-guide":
        guide = tmp_path / "android-native/README.md"
        guide.write_text(guide.read_text().replace("0.44.0", "0.45.0"))
    elif change == "unexpected-pin":
        pin = tmp_path / gate.PIN_PATH
        pin.parent.mkdir(parents=True, exist_ok=True)
        pin.write_text("{}")
    with pytest.raises((ValueError, OSError)):
        gate.check_draft(tmp_path, {})
