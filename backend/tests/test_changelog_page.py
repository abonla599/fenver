"""Public website release notes and installer announcement contracts."""


import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


from app.core.releases import compare, normalize_version


from tests.test_web_pwa import _strip_html_comments, _strip_js_comments

REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR = REPO_ROOT / "tools" / "gen_changelog.py"
ARTIFACT = REPO_ROOT / "backend" / "app" / "web" / "site" / "changelog.json"
PAGE = REPO_ROOT / "backend" / "app" / "web" / "site" / "changelog.html"


MANIFEST = REPO_ROOT / "backend" / "app" / "web" / "site" / "version.json"

SCOPE_SERVER_ONLY = "<!-- scope: server-only -->"


WEB = REPO_ROOT / "backend" / "app" / "web"

SCANNED_DIRS = ("site", "static", "admin")
SCANNED_SUFFIXES = {".html", ".js"}


EXCLUDED_PARTS = {"vendor"}


REPO_HOME = "https://github.com/abonla599/fenver"


_CLICKABLE_RE = re.compile(
    r"""(?:href|src|action)\s*=\s*["']([^"']*)["']"""
    r"""|['"`](https?://[^'"`\s]*)['"`]""")


def _clickable_github_links() -> list:
    """Regression contract:  clickable github links."""
    hits = []
    for d in SCANNED_DIRS:
        root = WEB / d
        assert root.is_dir(), f"死链扫描的面少了目录 {d}：面塌了不等于没违例"
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(WEB).as_posix()
            if not path.is_file() or path.suffix not in SCANNED_SUFFIXES:
                continue
            if EXCLUDED_PARTS & set(rel.split("/")[:-1]):
                continue
            text = path.read_text(encoding="utf-8")
            text = (_strip_html_comments(text) if path.suffix == ".html"
                    else _strip_js_comments(text))
            for groups in _CLICKABLE_RE.findall(text):
                url = next((g for g in groups if g), "")
                if "github.com" in url:
                    hits.append((path.relative_to(REPO_ROOT).as_posix(), url))
    return hits


client = TestClient(app)


def _load_generator():
    spec = importlib.util.spec_from_file_location("gen_changelog", str(GENERATOR))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_script_is_in_the_repo_not_only_on_this_machine():
    """Regression contract: the script is in the repo not only on this machine."""
    assert GENERATOR.is_file(), "tools/gen_changelog.py 必须入库"
    res = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "-q", "--stdin"],
                         input=b"tools/gen_changelog.py\n", capture_output=True, timeout=60)
    assert res.returncode != 0, (
        "tools/gen_changelog.py 被 .gitignore 挡住了：CI 那次 checkout 里没有这个文件，"
        "同步锁必然空转。加一行 !/tools/gen_changelog.py"
    )


def test_the_artifact_is_in_sync_with_the_release_notes():
    """Regression contract: the artifact is in sync with the release notes."""
    gen = _load_generator()
    expected = gen.render(gen.build(str(REPO_ROOT)))
    assert ARTIFACT.is_file(), "site/changelog.json 不在：跑一次 python tools/gen_changelog.py"
    have = ARTIFACT.read_text(encoding="utf-8")
    assert have == expected, (
        "site/changelog.json 与 docs/releases/*.md 不同步——"
        "跑一次 python tools/gen_changelog.py 再提交那份产物"
    )


def test_the_artifact_carries_every_release_newest_first():
    data = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    releases = data["releases"]
    gen = _load_generator()
    notes = (REPO_ROOT / "docs" / "releases").glob("*.md")
    # Public release coverage remains exact; only explicit drafts are absent.
    expected = {p.stem[1:] for p in notes
                if not gen.note_is_draft(p.read_text(encoding="utf-8"))}
    assert {r["version"] for r in releases} == expected
    assert len(releases) == len(expected), "公开日志不可遗漏正式说明或重复版本"
    keys = [[int(x) for x in r["version"].split(".")] for r in releases]
    assert keys == sorted(keys, reverse=True), "更新日志没有按版本从新到旧排"
    for rel in releases:
        assert rel["title"], rel
        assert rel["sections"], f"{rel['version']} 一个能读的小节都没有"
        for sec in rel["sections"]:
            assert sec["heading"] and sec["items"], sec


def _version_order(newest_entry: str, version_name: str) -> int:
    """Regression contract:  version order."""


    return compare(normalize_version(newest_entry), normalize_version(version_name))


def _changelog_is_not_behind(newest_entry: str, version_name: str) -> bool:
    """Regression contract:  changelog is not behind."""
    return _version_order(newest_entry, version_name) >= 0


def _draft_development_consistent(public, drafts, declared, manifest, ref, base_ref=""):
    # The exact code85/code86 signing-candidate branches remain unpublished
    # draft, with the prior signed download seed. This is not a formal
    # release-prep allowance for any other branch, tag, version or PR base.
    exact_candidate = (
        not base_ref and (ref, declared, manifest) in {
            ("refs/heads/release-prep/v0450-final-code85-candidate", "0.45.0", "0.44.0"),
            ("refs/heads/release-prep/v0460-final-code86-candidate", "0.46.0", "0.45.0"),
        }
    )
    development = (
        ref != "refs/heads/main" and base_ref != "main"
        and not ref.startswith(("refs/tags/", "refs/heads/release-prep/"))
    )
    return (
        (development or exact_candidate)
        and len(drafts) == 1 and drafts[0]["version"] == declared
        and not drafts[0]["server_only"]
        and _version_order(declared, manifest) > 0
        and _installable_head(public) == manifest
        and all(row["version"] != declared for row in public)
        and len(drafts[0]["sections"]) > 0
    )


def test_the_current_version_is_the_newest_entry():
    """Regression contract: the current version is the newest entry."""


    import re
    gradle = (REPO_ROOT / "android-native" / "app" / "build.gradle").read_text(encoding="utf-8")
    m = re.search(r'^\s*versionName\s+"([^"]+)"', gradle, re.M)
    assert m, "读不到 versionName"
    head = _installable_head(_artifact_releases())
    assert head, "更新日志里一条可安装的条目都没有：安卓线无从比起（头条锁也会红）"
    gen = _load_generator()
    public = _artifact_releases()
    all_notes = gen.load_releases(str(REPO_ROOT / "docs" / "releases"), include_drafts=True)
    drafts = [row for row in all_notes if row["version"] not in {r["version"] for r in public}]
    # A development draft must document exactly the declared newer installer.
    # Public history still matches the signed actual download. This is NOT a
    # publishing exception: main and tag builds cannot use the draft state.
    if drafts:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        from verify_release_apk import verify_signature
        verify_signature(manifest)
        assert _draft_development_consistent(public, drafts, m.group(1),
                                             manifest["version"], os.environ.get("GITHUB_REF", ""),
                                             os.environ.get("GITHUB_BASE_REF", ""))
        assert _android_line_is_not_behind(all_notes, m.group(1))
    else:
        assert _android_line_is_not_behind(public, m.group(1)), (
            f"更新日志落后于代码：安卓线最新是 v{head}，而 versionName 已经是 "
            f"v{m.group(1)}——本版说明没写（补 docs/releases/v{m.group(1)}.md），"
            "或写了没重新生成产物（跑一次 python tools/gen_changelog.py）")


def test_the_lock_still_bites_when_the_changelog_falls_behind():
    """Regression contract: the lock still bites when the changelog falls behind."""


    allowed = [("0.34.1", "0.34.0"),
               ("0.34.0", "0.34.0"),
               ("0.34.10", "0.34.9")]
    must_die = [("0.34.0", "0.34.1"),
                ("0.34.9", "0.34.10")]

    for newest, ver in allowed:
        assert _changelog_is_not_behind(newest, ver), \
            f"日志 {newest} 不比 versionName {ver} 旧，这条锁却判了死——误伤会把" \
            "服务端单独发版堵死"
        assert _version_order(newest, ver) >= 0, (newest, ver)

    for newest, ver in must_die:
        assert not _changelog_is_not_behind(newest, ver), \
            f"日志 {newest} 落后于 versionName {ver} 却没被判死——这条锁已经咬不到" \
            "『发版说明漏写』了（多半是有人把版本序换成了字符串序）"
        assert _version_order(newest, ver) < 0, (newest, ver)


    assert _version_order("0.34.10", "0.34.9") == compare("0.34.10", "0.34.9") > 0
    assert "0.34.10" < "0.34.9", "上面那两组的前提没了：字符串序恰好等价于版本序，" \
        "这条用例就不再证明任何事——等它重新有区别时把这条一起改掉"


def _manifest_installable() -> str:
    """Regression contract:  manifest installable."""
    return str(json.loads(MANIFEST.read_text(encoding="utf-8"))["version"])


def _installable_head(releases) -> str:
    """Regression contract:  installable head."""


    for rel in releases:
        if not rel.get("server_only"):
            return rel["version"]
    return ""


def _android_line_is_not_behind(releases, version_name: str) -> bool:
    """Regression contract:  android line is not behind."""


    head = _installable_head(releases)
    return bool(head) and _changelog_is_not_behind(head, version_name)


def _undeclared_leaders(releases, version_name: str) -> list:
    """Regression contract:  undeclared leaders."""
    return [rel["version"] for rel in releases
            if _version_order(rel["version"], version_name) > 0 and not rel.get("server_only")]


def _gradle_version_name() -> str:
    gradle = (REPO_ROOT / "android-native" / "app" / "build.gradle").read_text(encoding="utf-8")
    m = re.search(r'^\s*versionName\s+"([^"]+)"', gradle, re.M)
    assert m, "读不到 versionName"
    return m.group(1)


def _artifact_releases() -> list:
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))["releases"]


def test_a_note_ahead_of_the_installable_version_declares_itself_server_only():
    """Regression contract: a note ahead of the installable version declares itself server only."""


    leaders = _undeclared_leaders(_artifact_releases(), _gradle_version_name())
    assert not leaders, (
        f"这几版的说明领先于 versionName 却没带 scope 标记：{leaders}——"
        f"领先就只能是没有安装包的一版，请在 docs/releases/v{leaders[0]}.md 的标题之后、"
        f"第一个小节之前补一行 {SCOPE_SERVER_ONLY}")


def _pending_code83_candidate(releases, manifest, declared, code, ref,
                              repository, event, github_actions, pin_present,
                              verified_previous_seed):
    """Regression contract:  pending code83 candidate."""


    installable = [r["version"] for r in releases if not r.get("server_only")]
    return (
        github_actions == "true"
        and repository == "abonla599/fenver"
        and event == "push"
        and ref in {
            "refs/heads/release-prep/v0430-final-code83-candidate",
            "refs/heads/test/v043-code83-windows-lifecycle",
        }
        and declared == "0.43.0" and code == "83"
        and manifest == "0.42.0"
        and installable[:2] == ["0.43.0", "0.42.0"]
        and installable.count("0.43.0") == 1
        and not pin_present
        and verified_previous_seed
    )


def _real_pending_code83_candidate(releases, manifest):
    ref = os.environ.get("GITHUB_REF")
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or ref not in {
                "refs/heads/release-prep/v0430-final-code83-candidate",
                "refs/heads/test/v043-code83-windows-lifecycle",
            }):
        return False
    gradle = (REPO_ROOT / "android-native/app/build.gradle").read_text(encoding="utf-8")
    codes = re.findall(r'^\s*versionCode\s+(\d+)\s*$', gradle, re.M)
    if len(codes) != 1:
        return False


    try:
        tag = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "refs/tags/v0.42.0^{commit}"],
            timeout=30,
        ).decode("ascii").strip()
        seed = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "show",
             "refs/tags/v0.42.0:backend/app/web/site/version.json"],
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    verified = (tag == "9fc76c06e9fe36854bc464eff3cbfae0bee5c202"
                and seed == MANIFEST.read_bytes())
    return _pending_code83_candidate(
        releases, manifest, _gradle_version_name(), codes[0], ref,
        os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_EVENT_NAME"),
        os.environ.get("GITHUB_ACTIONS"),
        (REPO_ROOT / "docs/v043-code83-candidate-artifact.json").exists(),
        verified,
    )


def test_code83_pre_sign_exception_is_strictly_limited_to_candidate_ci():
    releases = [
        {"version": "0.43.0", "server_only": False},
        {"version": "0.42.0", "server_only": False},
    ]
    args = dict(releases=releases, manifest="0.42.0", declared="0.43.0",
                code="83", ref="refs/heads/release-prep/v0430-final-code83-candidate",
                repository="abonla599/fenver", event="push", github_actions="true",
                pin_present=False, verified_previous_seed=True)
    assert _pending_code83_candidate(**args)
    assert _pending_code83_candidate(**(args | {
        "ref": "refs/heads/test/v043-code83-windows-lifecycle"}))
    for difference in (
        {"ref": "refs/heads/main"}, {"ref": "refs/tags/v0.43.0"},
        {"ref": "refs/heads/develop"}, {"repository": "other/fenver"},
        {"event": "pull_request"}, {"github_actions": "false"},
        {"declared": "0.44.0"}, {"code": "84"}, {"manifest": "0.41.0"},
        {"verified_previous_seed": False}, {"pin_present": True},
        {"releases": releases[:1]}, {"releases": releases[1:]},
        {"releases": [releases[0], releases[0], releases[1]]},
    ):
        assert not _pending_code83_candidate(**(args | difference)), difference


def _pending_code84_candidate(releases, manifest, declared, code, ref,
                              repository, event, github_actions, pin_present,
                              verified_previous_seed):
    """Regression contract:  pending code84 candidate."""


    installable = [r["version"] for r in releases if not r.get("server_only")]
    return (
        github_actions == "true"
        and repository == "abonla599/fenver"
        and event == "push"
        and ref == "refs/heads/release-prep/v0440-final-code84-candidate"
        and declared == "0.44.0" and code == "84"
        and manifest == "0.43.0"
        and installable[:2] == ["0.44.0", "0.43.0"]
        and installable.count("0.44.0") == 1
        and not pin_present
        and verified_previous_seed
    )


def _real_pending_code84_candidate(releases, manifest):
    ref = os.environ.get("GITHUB_REF")
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or ref != "refs/heads/release-prep/v0440-final-code84-candidate"):
        return False
    gradle = (REPO_ROOT / "android-native/app/build.gradle").read_text(encoding="utf-8")
    codes = re.findall(r'^\s*versionCode\s+(\d+)\s*$', gradle, re.M)
    if len(codes) != 1:
        return False


    try:
        tag = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "refs/tags/v0.43.0^{commit}"],
            timeout=30,
        ).decode("ascii").strip()
        seed = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "show",
             "refs/tags/v0.43.0:backend/app/web/site/version.json"],
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    verified = (tag == "8ba03053d55176348e61c8a7b1979f7fbc5c3d53"
                and seed == MANIFEST.read_bytes())
    return _pending_code84_candidate(
        releases, manifest, _gradle_version_name(), codes[0], ref,
        os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_EVENT_NAME"),
        os.environ.get("GITHUB_ACTIONS"),
        (REPO_ROOT / "tools/v044-code84-candidate-artifact.json").exists(),
        verified,
    )


def test_code84_pre_sign_exception_is_strictly_limited_to_candidate_ci():
    releases = [
        {"version": "0.44.0", "server_only": False},
        {"version": "0.43.0", "server_only": False},
    ]
    args = dict(releases=releases, manifest="0.43.0", declared="0.44.0",
                code="84", ref="refs/heads/release-prep/v0440-final-code84-candidate",
                repository="abonla599/fenver", event="push", github_actions="true",
                pin_present=False, verified_previous_seed=True)
    assert _pending_code84_candidate(**args)
    assert not _pending_code84_candidate(**(args | {
        "ref": "refs/heads/test/v044-code84-windows-lifecycle"}))
    for difference in (
        {"ref": "refs/heads/main"}, {"ref": "refs/tags/v0.44.0"},
        {"ref": "refs/heads/develop"}, {"repository": "other/fenver"},
        {"event": "pull_request"}, {"github_actions": "false"},
        {"declared": "0.45.0"}, {"code": "85"}, {"manifest": "0.41.0"},
        {"verified_previous_seed": False}, {"pin_present": True},
        {"releases": releases[:1]}, {"releases": releases[1:]},
        {"releases": [releases[0], releases[0], releases[1]]},
    ):
        assert not _pending_code84_candidate(**(args | difference)), difference


_CODE84_STAGE2_REF = "refs/heads/test/natural-chat-interaction-stage2"
_CODE84_STAGE2_QA_REF = "refs/heads/test/cloud-natural-chat-interaction-stage2-qa"
_CODE84_STAGE2_BASE = "ab7163f8105f5a86f5bc313cee8b1504466d202f"
# Product subtree identities are independent of this test file, so they can
# pin the reviewed source without referring circularly to its own commit.
_CODE84_STAGE2_PRODUCT_OBJECTS = {
    "android-native": "2c082af8f01947f9623d9cd88368a54c4ec4b6c5",
    "backend/app": "479924314cc4438e024a62baf2f455af28040717",
    ".env.example": "e476b808afae5fb207382bdc2e298fcb5351a142",
}
_CODE84_STAGE2_QA_FILES = frozenset({
    ".github/workflows/cloud-emulator-smoke.yml",
    "tools/cloud-emulator-qa/queue_fixture.py",
    "tools/cloud-emulator-qa/queue_smoke.py",
    "tools/cloud-emulator-qa/run_queue_lane.sh",
    "tools/cloud-emulator-qa/staging_gate_smoke.py",
})


def _stage2_qa_paths_match(paths):
    return len(paths) == len(_CODE84_STAGE2_QA_FILES) and set(paths) == _CODE84_STAGE2_QA_FILES


def _stage2_git(*args):
    return subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), *args], timeout=30, stderr=subprocess.DEVNULL)


def _stage2_is_ancestor(ancestor, descendant):
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), "merge-base", "--is-ancestor", ancestor, descendant],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
    ).returncode == 0


def _stage2_product_objects_match(commit):
    return all(
        _stage2_git("rev-parse", f"{commit}:{path}").decode("ascii").strip() == sha
        for path, sha in _CODE84_STAGE2_PRODUCT_OBJECTS.items()
    )


def _stage2_preview_source_verified(ref, head):
    """Require the reviewed product objects and a QA-only overlay, if present."""
    try:
        if ref == _CODE84_STAGE2_REF:
            product = head
        elif ref == _CODE84_STAGE2_QA_REF:
            # The full-history CI checkout must contain the actual product ref;
            # a locally fabricated ancestor from another branch is insufficient.
            product = _stage2_git(
                "rev-parse", "refs/remotes/origin/test/natural-chat-interaction-stage2"
            ).decode("ascii").strip()
            if product == head or not _stage2_is_ancestor(product, head):
                return False
            changed = _stage2_git("diff", "--name-only", "-z", product, head).decode("utf-8")
            paths = changed.rstrip("\0").split("\0") if changed else []
            if not _stage2_qa_paths_match(paths):
                return False
            # The QA files must all remain regular blobs, not missing or links.
            for path in paths:
                entry = _stage2_git("ls-tree", head, "--", path).decode("utf-8")
                if not entry.startswith(("100644 blob ", "100755 blob ")):
                    return False
        else:
            return False

        if not _stage2_is_ancestor(_CODE84_STAGE2_BASE, product):
            return False
        chain = _stage2_git("rev-list", "--first-parent", "--reverse",
                            f"{_CODE84_STAGE2_BASE}..{product}").decode("ascii").splitlines()
        if not chain:
            return False
        first_parents = _stage2_git("rev-list", "--parents", "-n", "1", chain[0]).decode("ascii").split()
        if first_parents != [chain[0], _CODE84_STAGE2_BASE]:
            return False
        return _stage2_product_objects_match(product) and _stage2_product_objects_match(head)
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return False


def _pending_code84_stage2_preview(releases, manifest, declared, code, ref,
                                   repository, event, github_actions, pin_present,
                                   verified_previous_seed, verified_preview_source):
    """Isolated test branches may describe a candidate, never a current download."""
    android = [r for r in releases if not r.get("server_only")]
    versions = [r["version"] for r in android]
    return (
        github_actions == "true"
        and repository == "abonla599/fenver"
        and event == "push"
        and ref in (_CODE84_STAGE2_REF, _CODE84_STAGE2_QA_REF)
        and declared == "0.44.0" and code == "84"
        and manifest == "0.43.0"
        and versions[:2] == ["0.44.0", "0.43.0"]
        and versions.count("0.44.0") == 1
        and str(android[0].get("intro", "")).startswith("候选说明（尚未发布）：")
        and not pin_present
        and verified_previous_seed
        and verified_preview_source
    )


def _real_pending_code84_stage2_preview(releases, manifest):
    ref = os.environ.get("GITHUB_REF")
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "abonla599/fenver"
            or os.environ.get("GITHUB_EVENT_NAME") != "push"
            or ref not in (_CODE84_STAGE2_REF, _CODE84_STAGE2_QA_REF)):
        return False
    gradle = (REPO_ROOT / "android-native/app/build.gradle").read_text(encoding="utf-8")
    codes = re.findall(r'^\s*versionCode\s+(\d+)\s*$', gradle, re.M)
    if len(codes) != 1:
        return False
    try:
        head = _stage2_git("rev-parse", "HEAD").decode("ascii").strip()
        if head != os.environ.get("GITHUB_SHA") or not _stage2_preview_source_verified(ref, head):
            return False
        tag = _stage2_git("rev-parse", "refs/tags/v0.43.0^{commit}").decode("ascii").strip()
        seed = _stage2_git("show", "refs/tags/v0.43.0:backend/app/web/site/version.json")
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return False
    verified_previous_seed = (
        tag == "8ba03053d55176348e61c8a7b1979f7fbc5c3d53"
        and seed == MANIFEST.read_bytes()
    )
    return _pending_code84_stage2_preview(
        releases, manifest, _gradle_version_name(), codes[0], ref,
        os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_EVENT_NAME"),
        os.environ.get("GITHUB_ACTIONS"),
        (REPO_ROOT / "tools/v044-code84-candidate-artifact.json").exists(),
        verified_previous_seed, True,
    )


def test_stage2_preview_requires_honest_note_and_does_not_expand_formal_gate():
    releases = [
        {"version": "0.44.0", "server_only": False,
         "intro": "候选说明（尚未发布）：交互测试。"},
        {"version": "0.43.0", "server_only": False, "intro": "已发布。"},
    ]
    args = dict(releases=releases, manifest="0.43.0", declared="0.44.0",
                code="84", ref=_CODE84_STAGE2_REF, repository="abonla599/fenver",
                event="push", github_actions="true", pin_present=False,
                verified_previous_seed=True, verified_preview_source=True)
    for ref in (_CODE84_STAGE2_REF, _CODE84_STAGE2_QA_REF):
        assert _pending_code84_stage2_preview(**(args | {"ref": ref}))
        assert not _pending_code84_candidate(**{
            k: v for k, v in (args | {"ref": ref}).items() if k != "verified_preview_source"})
    for difference in (
        {"ref": "refs/heads/main"}, {"ref": "refs/tags/v0.44.0"},
        {"ref": "refs/heads/develop"},
        {"ref": "refs/heads/release-prep/v0440-final-code84-candidate"},
        {"ref": "refs/heads/test/natural-chat-compact-stage1"},
        {"ref": "refs/heads/test/other"},
        {"repository": "other/fenver"}, {"event": "pull_request"},
        {"github_actions": "false"}, {"declared": "0.45.0"},
        {"code": "85"}, {"manifest": "0.41.0"}, {"pin_present": True},
        {"verified_previous_seed": False}, {"verified_preview_source": False},
        {"releases": []}, {"releases": releases[:1]}, {"releases": releases[1:]},
        {"releases": [releases[0], releases[0], releases[1]]},
        {"releases": [releases[0] | {"intro": "已发布。"}, releases[1]]},
        {"releases": [releases[0] | {"server_only": True}, releases[1]]},
    ):
        assert not _pending_code84_stage2_preview(**(args | difference)), difference


def test_stage2_qa_overlay_requires_exact_paths_without_product_modifications():
    paths = sorted(_CODE84_STAGE2_QA_FILES)
    assert _stage2_qa_paths_match(paths)
    assert not _stage2_qa_paths_match(paths[:-1])
    assert not _stage2_qa_paths_match(paths + [paths[0]])
    assert not _stage2_qa_paths_match(paths[:-1] + ["android-native/app/build.gradle"])
    assert not _stage2_qa_paths_match(paths + ["backend/app/main.py"])


def test_the_headline_version_is_one_people_can_actually_install():
    """Regression contract: the headline version is one people can actually install."""


    head = _installable_head(_artifact_releases())
    manifest = _manifest_installable()
    assert head, "更新日志里一条可安装的条目都没有：页面那句「最新版本」将无处可取"
    assert (head == manifest or _real_pending_code83_candidate(_artifact_releases(), manifest)
            or _real_pending_code84_candidate(_artifact_releases(), manifest)
            or _real_pending_code84_stage2_preview(_artifact_releases(), manifest)), (
        f"更新日志播的最新可安装版本是 v{head}，而清单里能下载的包是 v{manifest}——"
        "要么有一版服务端单独发版的说明漏了 scope 标记（它被当成可安装的那一版播出去了），"
        "要么最新那条可安装的说明/清单被删改过。用户点「下载安卓版」拿到的一定要是"
        "页面上那个号，否则这一页就是在把人送去装一个装不上的版本")


def test_the_scope_marker_is_parsed_into_a_boolean_and_not_left_in_the_prose():
    """Regression contract: the scope marker is parsed into a boolean and not left in the prose."""


    note = (REPO_ROOT / "docs" / "releases" / "v0.34.1.md").read_text(encoding="utf-8")
    assert SCOPE_SERVER_ONLY in note.splitlines(), \
        "v0.34.1 的说明没带机器读的 scope 标记（那一版就是「只换服务端」的定义样例）"
    entry = [rel for rel in _artifact_releases() if rel["version"] == "0.34.1"]
    assert entry, "产物里没有 0.34.1 这一条"
    assert entry[0]["server_only"] is True, \
        f"生成器没把标记读成布尔值：{entry[0]['server_only']!r}"
    for rel in _artifact_releases():
        assert "scope:" not in rel["intro"], \
            f"v{rel['version']} 的 intro 里混进了 scope 那行：官网会原样印出来"
    assert "只换服务端" in entry[0]["intro"], \
        "v0.34.1 引言里那句给人读的话被删了：补机器标记不是拿机器标记换掉人话"


def _page_splits_the_two_groups(html: str) -> bool:
    """Regression contract:  page splits the two groups."""
    code = _strip_html_comments(html)
    return bool(
        re.search(r"releases\.filter\(function \(rel\) \{\s*return !rel\.server_only;\s*\}\)",
                  code)
        and re.search(r"releases\.filter\(function \(rel\) \{\s*return !!rel\.server_only;\s*\}\)",
                      code)
        and "installable[0].version" in code
        and "releases[0].version" not in code
        and "仅服务端修正（无安装包）" in code
        and "articleFor" in code)


_RENDER_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const htmlPath = process.argv[2], dataPath = process.argv[3];
const DATA = JSON.parse(fs.readFileSync(dataPath, "utf8"));
const html = fs.readFileSync(htmlPath, "utf8");
const blocks = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
const code = blocks.find((b) => b.indexOf("function render(") >= 0);
if (!code) { console.error("no inline script with function render()"); process.exit(3); }

function makeEl(tag) {
  const el = { tag: tag, id: "", className: "", children: [], attrs: {}, dataset: {},
               hidden: false, value: "", _own: "" };
  const listeners = {};
  el.addEventListener = (kind, fn) => { (listeners[kind] ||= []).push(fn); };
  el.fire = (kind) => {
    if (!listeners[kind]?.length) throw new Error("missing event handler: " + el.id + "/" + kind);
    listeners[kind].forEach((fn) => fn({ target: el }));
  };
  el.querySelectorAll = (selector) => {
    if (selector !== "article") throw new Error("unsupported test DOM selector: " + selector);
    return walk(el, []).slice(1).filter((n) => n.tag === selector);
  };
  el.focus = () => {};
  el.appendChild = (c) => { el.children.push(c); return c; };
  el.setAttribute = (k, v) => { el.attrs[k] = v; };
  el.scrollIntoView = () => {};
  Object.defineProperty(el, "textContent", {
    get() {
      if (el.tag === "#text") return el._own;
      return el._own + el.children.map((c) => c.textContent).join("");
    },
    set(v) { el._own = String(v); el.children = []; },
  });
  return el;
}
function walk(node, out) {
  out.push(node);
  node.children.forEach((c) => walk(c, out));
  return out;
}
const root = makeEl("body");
const byId = {};
const tags = { logHint: "p", installableLine: "p", logList: "div", logControls: "div",
               logSearch: "input", logKind: "select", logMatches: "p", logClear: "button" };
Object.entries(tags).forEach(([id, tag]) => {
  if (!html.includes('id="' + id + '"')) throw new Error("missing page element: " + id);
  const el = makeEl(tag);
  el.id = id;
  byId[id] = el;
  root.appendChild(el);
});
byId.logControls.hidden = true;
byId.logKind.value = "all";
const document = {
  createElement: makeEl,
  createTextNode: (t) => { const el = makeEl("#text"); el._own = String(t); return el; },
  getElementById: (id) => byId[id] || walk(root, []).find((n) => n.id === id) || null,
  documentElement: makeEl("html"),
};
document.documentElement.setAttribute = () => {};
const sandbox = {
  document,
  location: { hash: "" },
  fetch: () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(DATA) }),
  Promise, JSON, Object, Array, String, Number, Boolean, Error, RegExp, Math, console,
  setTimeout, decodeURIComponent,
  window: { matchMedia: () => ({ matches: false }) },
  localStorage: { getItem: () => null, setItem: () => {} },
};
vm.createContext(sandbox);
vm.runInContext(code, sandbox);
// 页面走的是 fetch().then(render)，微任务得先落地再收 DOM
setTimeout(() => {
  const all = walk(root, []);
  const text = (id) => { const n = byId[id]; return n ? n.textContent : null; };
  const visible = () => walk(byId.logList, []).filter((n) => n.tag === "article" && !n.hidden).map((n) => n.id);
  const serverGroupVisible = () => {
    const group = document.getElementById("serverGroup");
    return group ? !group.hidden : false;
  };
  const snapshot = () => ({ visible: visible(), matches: text("logMatches"),
                            serverGroupVisible: serverGroupVisible() });
  if (DATA.releases.length && (byId.logControls.hidden || !text("logMatches"))) {
    throw new Error("page render did not complete: " + text("logHint"));
  }
  const out = {
    hint: text("logHint"),
    headline: text("installableLine"),
    articles: all.filter((n) => n.tag === "article").map((n) => n.id),
    headings: all.filter((n) => n.tag === "h2").map((n) => n.textContent),
    listKids: byId.logList.children.map((n) => n.tag + "|" + n.id + "|" + n.textContent.slice(0, 24)),
    initial: snapshot(),
  };
  if (process.argv.length > 4) {
    byId.logKind.value = "server";
    byId.logKind.fire("change");
    out.server = snapshot();
    byId.logKind.value = "all";
    byId.logKind.fire("change");
    byId.logSearch.value = process.argv[4];
    byId.logSearch.fire("input");
    out.search = snapshot();
    byId.logSearch.value = "__no_such_release_fixture__";
    byId.logSearch.fire("input");
    out.empty = snapshot();
    byId.logClear.fire("click");
    out.cleared = snapshot();
    out.clearedValues = [byId.logSearch.value, byId.logKind.value];
  }
  process.stdout.write(JSON.stringify(out));
}, 30);
"""


def _render_page(html_text: str, releases: list, search: str = None) -> dict:
    """Regression contract:  render page."""
    node = shutil.which("node")
    if not node:
        pytest.skip("这台机器上没有 node，跑不了这段页面 JS；文本判据那几条照跑")
    work = Path(tempfile.mkdtemp(prefix="changelog-render-"))
    page = work / "changelog.html"
    page.write_text(html_text, encoding="utf-8")
    data = work / "changelog.json"
    data.write_text(json.dumps({"generated_from": "test", "releases": releases},
                               ensure_ascii=False), encoding="utf-8")
    harness = work / "harness.cjs"
    harness.write_text(_RENDER_HARNESS, encoding="utf-8")
    args = [node, str(harness), str(page), str(data)]
    if search is not None:
        args.append(search)
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    assert r.returncode == 0, f"harness 自己就红了：\n{r.stdout}\n{r.stderr}"
    return json.loads(r.stdout)


def test_the_rendered_page_headlines_the_version_people_can_install():
    """Regression contract: the rendered page headlines the version people can install."""


    releases = _artifact_releases()
    out = _render_page(PAGE.read_text(encoding="utf-8"), releases)
    installable = [rel for rel in releases if not rel.get("server_only")]
    server_only = [rel for rel in releases if rel.get("server_only")]
    assert installable and server_only, (
        f"现网形状没了（可安装 {len(installable)} 条 / 只换服务端 {len(server_only)} 条）："
        "这条用例的判据前提是两个分组都得非空，回去读 v0.34.1 那条说明")

    assert "v" + installable[0]["version"] in out["headline"], \
        f"页面头条报的不是可安装那一版：{out['headline']!r}"
    for rel in server_only:
        assert "v" + rel["version"] not in out["headline"], \
            f"页面把一个没有安装包的版本（v{rel['version']}）报成了最新可安装"

    assert len(out["articles"]) == len(releases), (
        f"产物里 {len(releases)} 条，页面上只剩 {len(out['articles'])} 条：分栏不许吞内容")
    assert out["articles"] == ["v" + r["version"] for r in installable + server_only]
    assert out["initial"]["visible"] == out["articles"], "默认筛选不许隐藏任何发版说明"
    assert out["initial"]["matches"] == f"显示 {len(releases)} / {len(releases)} 个版本"
    assert any("仅服务端修正（无安装包）" in h for h in out["headings"]), \
        f"页面上没有那个分栏标题：{out['headings']}"

    order = out["listKids"]
    group_at = [i for i, k in enumerate(order) if "仅服务端修正（无安装包）" in k]
    assert group_at, "分栏标题不在渲染出来的列表里"
    first_server_at = [i for i, k in enumerate(order)
                       if k.split("|")[1] == "v" + server_only[0]["version"]]
    assert first_server_at and first_server_at[0] > group_at[0], \
        f"只换服务端的那几条没有排在分栏标题之后：{order[:4]}…{order[group_at[0]:group_at[0] + 3]}"


def test_the_rendered_page_filter_and_clear_keep_entries_and_visibility_separate():
    releases = [
        {"version": "0.9.9", "title": "服务端", "server_only": True,
         "sections": [{"heading": "修正", "items": ["服务端内容"]}]},
        {"version": "0.9.8", "title": "安卓", "server_only": False,
         "sections": [{"heading": "修正", "items": ["精确搜索探针"]}]},
        {"version": "0.9.7", "title": "旧版", "server_only": False,
         "sections": [{"heading": "修正", "items": ["其它内容"]}]},
    ]
    out = _render_page(PAGE.read_text(encoding="utf-8"), releases, search="精确搜索探针")
    all_ids = ["v0.9.8", "v0.9.7", "v0.9.9"]
    assert out["articles"] == out["initial"]["visible"] == all_ids
    assert out["server"]["visible"] == ["v0.9.9"] and out["server"]["serverGroupVisible"]
    assert out["search"]["visible"] == ["v0.9.8"] and not out["search"]["serverGroupVisible"]
    assert out["search"]["matches"] == "显示 1 / 3 个版本"
    assert out["empty"]["visible"] == [] and not out["empty"]["serverGroupVisible"]
    assert "没有符合条件的版本" in out["empty"]["matches"]
    assert out["cleared"] == out["initial"] and out["clearedValues"] == ["", "all"]


def test_the_rendered_page_goes_red_when_the_headline_follows_the_newest_entry(tmp_path):
    """Regression contract: the rendered page goes red when the headline follows the newest entry."""


    page = PAGE.read_text(encoding="utf-8")
    mutated = page.replace("installable[0].version", "releases[0].version")
    assert mutated != page, "变异样本没生效：页面里那一处 installable[0].version 不在了"

    gen = _load_generator()
    root = _fake_release_root(tmp_path, {

        "v0.9.8.md": _FAKE_FULL.format(ver="0.9.8", scope=""),

        "v0.9.9.md": _FAKE_FULL.format(ver="0.9.9", scope=SCOPE_SERVER_ONLY + "\n\n"),
    })
    releases = gen.build(str(root))["releases"]
    server_only = [rel for rel in releases if rel.get("server_only")]
    installable = [rel for rel in releases if not rel.get("server_only")]
    assert server_only and installable, (
        f"合成语料塌了（只换服务端 {len(server_only)} 条 / 可安装 {len(installable)} 条）："
        "两个分组都得非空，本用例才有东西可判")
    assert releases[0]["version"] == server_only[0]["version"], (
        "合成语料没排成「最新那一条正是只换服务端的那一条」——变异与真文件将无从分辨")
    assert installable[0]["version"] != server_only[0]["version"], (
        "两个分组同号：那两句头条断言读的是同一个字符串，本用例已经在空转")

    out = _render_page(mutated, releases)
    assert "v" + server_only[0]["version"] in out["headline"], (
        f"把头条退回 releases[0] 之后，渲染出来那行字里竟然没出现装不上的版本号："
        f"{out['headline']!r} —— 说明这条判据读的不是它声称读的那一行")

    real = _render_page(page, releases)
    assert "v" + server_only[0]["version"] not in real["headline"], \
        f"真文件的渲染结果就把那个版本当头条播出去了：{real['headline']!r}"


    assert "v" + installable[0]["version"] in real["headline"], \
        f"真文件的头条报的不是可安装那一版：{real['headline']!r}"


def test_the_page_splits_server_only_notes_out_of_the_headline():
    """Regression contract: the page splits server only notes out of the headline."""


    assert PAGE.is_file(), "site/changelog.html 不见了"
    assert _page_splits_the_two_groups(PAGE.read_text(encoding="utf-8")), (
        "更新日志页不再按 server_only 分栏了：头条会重新跟着 releases[0] 走，"
        "而那正是「把一个装不上的版本号播成最新版本」的那个形状")


    page = PAGE.read_text(encoding="utf-8")
    back_to_newest = page.replace('installable[0].version', 'releases[0].version')
    assert back_to_newest != page, "变异样本没生效：installable[0] 那一处不在了"
    assert not _page_splits_the_two_groups(back_to_newest), \
        "把头条退回 releases[0]，这条锁必须红"


    no_filter = page.replace("releases.filter(function (rel) { return !rel.server_only; })",
                             "releases")
    assert no_filter != page and not _page_splits_the_two_groups(no_filter), \
        "撤掉可安装那一组的筛子，这条锁必须红"


    no_label = page.replace('"仅服务端修正（无安装包）"', '"改过的版本"')
    assert no_label != page and not _page_splits_the_two_groups(no_label), \
        "分栏标签被换成中性说法，这条锁必须红：用户分不出哪一版装得上"


def _fake_release_root(tmp_path: Path, notes: dict) -> Path:
    """Regression contract:  fake release root."""
    root = tmp_path / "fake-repo"
    out = root / "docs" / "releases"
    out.mkdir(parents=True, exist_ok=True)
    for name, body in notes.items():
        (out / name).write_text(body, encoding="utf-8")
    return root


_FAKE_FULL = """# v{ver} 更新说明

{scope}## 修复了什么

- 这一版有安装包，改动都在壳里。
"""


def test_the_declaration_lock_bites_when_a_leading_note_forgets_the_marker(tmp_path):
    """Regression contract: the declaration lock bites when a leading note forgets the marker."""


    gen = _load_generator()
    root = _fake_release_root(tmp_path, {
        "v0.9.8.md": _FAKE_FULL.format(ver="0.9.8", scope=""),
        "v0.9.9.md": _FAKE_FULL.format(ver="0.9.9", scope=""),
    })
    releases = gen.build(str(root))["releases"]
    assert _undeclared_leaders(releases, "0.9.8") == ["0.9.9"], \
        "领先一版却没写 scope 标记，声明锁没判红——它已经在空转"
    assert _installable_head(releases) == "0.9.9", \
        "没标记时这条本该被当成可安装的那一版（头条锁因此也必须红）"

    fixed = _fake_release_root(tmp_path / "fixed", {
        "v0.9.8.md": _FAKE_FULL.format(ver="0.9.8", scope=""),
        "v0.9.9.md": _FAKE_FULL.format(ver="0.9.9", scope=SCOPE_SERVER_ONLY + "\n\n"),
    })
    releases2 = gen.build(str(fixed))["releases"]
    assert _undeclared_leaders(releases2, "0.9.8") == [], \
        "补了标记还判红：声明锁会把人推回去删标记而不是补标记"
    assert _installable_head(releases2) == "0.9.8", \
        "补了标记之后，可安装头条应退回 0.9.8（清单那一版），这才对得上"


def test_the_headline_lock_bites_when_the_newest_installable_note_disappears(tmp_path):
    """Regression contract: the headline lock bites when the newest installable note disappears."""


    gen = _load_generator()
    root = _fake_release_root(tmp_path, {
        "v0.9.8.md": _FAKE_FULL.format(ver="0.9.8", scope=SCOPE_SERVER_ONLY + "\n\n"),
        "v0.9.9.md": _FAKE_FULL.format(ver="0.9.9", scope=SCOPE_SERVER_ONLY + "\n\n"),
    })
    releases = gen.build(str(root))["releases"]
    head = _installable_head(releases)
    assert head == "", "两条都声明只换服务端时，可安装头必须是空串（页面那句要走的分支）"


    assert not _android_line_is_not_behind(releases, "0.9.9"), (
        "两条都只换服务端时，安卓线判据应判红（无可安装头条）")
    assert _changelog_is_not_behind(releases[0]["version"], "0.9.9"), (
        "前提塌了：旧 releases[0] 判据在这个形状上不再是绿的，上面的对照失去参照")
    assert head != "0.9.9", "清单那一版仍然被页面当头条播出去——这条锁没牙了"

    real_releases = _artifact_releases()
    real_manifest = _manifest_installable()
    assert (_installable_head(real_releases) == real_manifest
            or _real_pending_code83_candidate(real_releases, real_manifest)
            or _real_pending_code84_candidate(real_releases, real_manifest)
            or _real_pending_code84_stage2_preview(real_releases, real_manifest))


def test_the_not_behind_lock_bites_when_the_android_line_falls_behind(tmp_path):
    """Regression contract: the not behind lock bites when the android line falls behind."""


    gen = _load_generator()
    root = _fake_release_root(tmp_path, {
        "v0.36.5.md": _FAKE_FULL.format(ver="0.36.5", scope=""),
        "v0.39.2.md": _FAKE_FULL.format(ver="0.39.2", scope=SCOPE_SERVER_ONLY + "\n\n"),
    })
    releases = gen.build(str(root))["releases"]
    assert releases[0]["version"] == "0.39.2", "语料没排成服务端线最高：对照失去前提"
    assert _installable_head(releases) == "0.36.5"
    assert not _android_line_is_not_behind(releases, "0.36.6"), (
        "安卓线 0.36.5 落后于 versionName 0.36.6 却没被判红：遮蔽又回来了")

    assert _changelog_is_not_behind(releases[0]["version"], "0.36.6"), (
        "前提塌了：旧 releases[0] 判据在这个语料上不再是绿的，上面的对照失去参照")


def test_an_android_only_note_at_versionname_is_installable_not_an_undeclared_leader(tmp_path):
    """Regression contract: an android only note at versionname is installable not an undeclared leader."""


    gen = _load_generator()
    root = _fake_release_root(tmp_path, {
        "v0.36.5.md": _FAKE_FULL.format(ver="0.36.5", scope=""),
        "v0.36.6.md": _FAKE_FULL.format(ver="0.36.6",
                                        scope="<!-- scope: android-only -->\n\n"),
    })
    releases = gen.build(str(root))["releases"]
    entry = [rel for rel in releases if rel["version"] == "0.36.6"][0]
    assert entry["server_only"] is False, "生成器把 android-only 读成了只换服务端"
    assert _undeclared_leaders(releases, "0.36.6") == [], (
        "android-only 版被误判为未声明的领先者：声明锁会逼人补一个错误的 server-only 标记")
    assert _installable_head(releases) == "0.36.6", "android-only 就是最新可安装版"
    assert _android_line_is_not_behind(releases, "0.36.6")


def test_the_generator_refuses_an_unknown_scope_value(tmp_path):
    """Regression contract: the generator refuses an unknown scope value."""
    gen = _load_generator()
    root = _fake_release_root(tmp_path, {
        "v0.9.9.md": _FAKE_FULL.format(ver="0.9.9",
                                       scope="<!-- scope: serverOnly -->\n\n"),
    })
    with pytest.raises(ValueError) as e:
        gen.build(str(root))
    assert "server-only" in str(e.value), f"报错没说清只认哪些值：{e.value}"


def test_the_changelog_page_is_served_with_the_same_page_policy_as_the_homepage():
    """Regression contract: the changelog page is served with the same page policy as the homepage."""


    res = client.get("/changelog")
    assert res.status_code == 200, res.text
    home = client.get("/")
    assert res.headers["cache-control"] == home.headers["cache-control"], \
        "更新日志页的缓存口径和首页走岔了"

    def _without_script_src(csp):
        return [d.strip() for d in csp.split(";")
                if d.strip() and not d.strip().startswith("script-src ")]

    assert _without_script_src(res.headers["content-security-policy"]) == \
        _without_script_src(home.headers["content-security-policy"]), \
        "两页的 CSP 除了各自的内联脚本哈希之外走岔了"
    assert "frame-src 'none'" in res.headers["content-security-policy"]


def test_the_page_reads_the_artifact_from_its_own_directory():
    """Regression contract: the page reads the artifact from its own directory."""
    assert PAGE.is_file(), "site/changelog.html 不见了"
    html = PAGE.read_text(encoding="utf-8")
    assert "/site/changelog.json" in html, "页面不去读产物 JSON"
    assert "fetch(" in html, "页面没有把 JSON 取回来"

    assert not __import__("re").search(r"v\d+\.\d+", html), "页面里写死了版本号"


def test_the_page_and_artifact_travel_with_the_package():
    """Regression contract: the page and artifact travel with the package."""
    spec = (REPO_ROOT / "run_backend.spec").read_text(encoding="utf-8")
    assert "backend/app/web/site" in spec and "'app/web/site'" in spec


def test_the_homepage_links_to_the_changelog():
    """Regression contract: the homepage links to the changelog."""
    index = (REPO_ROOT / "backend" / "app" / "web" / "site" / "index.html").read_text(
        encoding="utf-8")
    assert 'href="/changelog"' in index, "首页没有指向更新日志页的链接"


def test_the_web_offers_no_apk_download_except_the_single_latest_endpoint():
    """Regression contract: the web offers no apk download except the single latest endpoint."""


    web_roots = [
        REPO_ROOT / "backend" / "app" / "web" / "site",
        REPO_ROOT / "backend" / "app" / "web" / "static",
        REPO_ROOT / "backend" / "app" / "web" / "admin",
    ]
    offenders = []
    surfaces_with_endpoint = []
    for root in web_roots:
        for path in root.rglob("*.html"):
            html = _strip_html_comments(path.read_text(encoding="utf-8", errors="replace"))
            hrefs = re.findall(r'href="([^"]+)"', html)
            expected = "/site/download/android.apk" if root.name == "site" else "/site/android.apk"
            for href in hrefs:
                if href.endswith(".apk") or "/releases/download/" in href:
                    if href != expected:
                        offenders.append((path.relative_to(REPO_ROOT).as_posix(), href))
            if expected in hrefs:
                surfaces_with_endpoint.append(path.relative_to(REPO_ROOT).as_posix())

    assert not offenders, (
        "官网/网页端出现了未经批准的 APK 下载入口；"
        "旧包与站外 release 下载链接必须清掉：" + repr(offenders))
    assert "backend/app/web/site/index.html" in surfaces_with_endpoint
    assert "backend/app/web/site/changelog.html" in surfaces_with_endpoint


def test_the_dead_github_hyperlinks_are_gone_from_the_web():
    """Regression contract: the dead github hyperlinks are gone from the web."""


    hits = _clickable_github_links()
    off_home = [(f, u) for f, u in hits if u != REPO_HOME]
    assert not off_home, (
        "这些是可点的 github.com 链接，而站外地址的可用性不归我们控（随时可能变成 404）——"
        "更新链的出口在自家端点上（/site/android.apk、/changelog），别指回站外："
        f"{off_home}")
    homes = [f for f, u in hits if u == REPO_HOME]
    assert homes == ["backend/app/web/static/index.html"], (
        f"仓库主叶那一颗的豁免必须恰好一处、且只在 PWA 的「关于」屏，实际在：{homes}——"
        "多了就说明有人又给 github 挂了一颗链，少了说明「关于」屏的源码入口被顺手删了")


def test_the_changelog_page_keeps_release_notes_as_plain_text():
    """Regression contract: the changelog page keeps release notes as plain text."""


    page = PAGE.read_text(encoding="utf-8")
    assert "function inline(" in page, "更新日志页的行内渲染被换了，本条的判据对象没了"
    assert 'createElement("a")' not in page, \
        "changelog.html 开始自己造 <a>：历史正文里的地址会变成可点死链"
    assert "innerHTML" not in page, \
        "更新日志页改用 innerHTML：Markdown/HTML 里的链接会被浏览器原样点亮"
    assert "createTextNode" in page, \
        "行内渲染不再走 createTextNode：上面那两句判的前提已经不成立了"


def test_the_generated_artifact_is_a_project_file_not_a_runtime_asset():
    """Regression contract: the generated artifact is a project file not a runtime asset."""
    assert ARTIFACT.is_file()
    res = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "-q",
                          "backend/app/web/site/changelog.json"],
                         capture_output=True, timeout=60)
    assert res.returncode != 0, "changelog.json 被 .gitignore 挡住了：CI 那次 checkout 里不会有它"


def test_code84_stage2_preview_renders_pending_record_not_current_download():
    releases = _artifact_releases()
    manifest = _manifest_installable()
    if os.environ.get("GITHUB_REF") not in (_CODE84_STAGE2_REF, _CODE84_STAGE2_QA_REF):
        return
    assert _real_pending_code84_stage2_preview(releases, manifest)
    out = _render_page(PAGE.read_text(encoding="utf-8"), releases)
    assert manifest == "0.43.0"
    assert "v0.44.0（候选说明，尚未发布）" in out["headline"]
    assert "实际下载以当前发布通道为准" in out["headline"]
    item = next(row for row in out["listKids"] if row.startswith("article|v0.44.0|"))
    assert "候选说明 · 尚未发布" in item


def test_candidate_log_is_not_a_claim_about_current_download():

    releases = [
        {"version": "1.0.0", "title": "未来版", "server_only": False,
         "intro": "候选说明（尚未发布）：待真机验证。", "sections": []},
        {"version": "0.9.0", "title": "历史版", "server_only": False,
         "intro": "历史更新；扫描功能尚未发布。", "sections": []},
    ]
    output = _render_page(PAGE.read_text(encoding="utf-8"), releases)
    assert "v1.0.0" in output["headline"]
    assert "候选说明，尚未发布" in output["headline"]
    assert "实际下载以当前发布通道为准" in output["headline"]
    assert "给的就是这一版" not in output["headline"]
    candidate = next(row for row in output["listKids"] if row.startswith("article|v1.0.0|"))
    historical = next(row for row in output["listKids"] if row.startswith("article|v0.9.0|"))
    assert "候选说明 · 尚未发布" in candidate
    assert "候选说明 · 尚未发布" not in historical


def test_exact_code85_candidate_draft_context_stays_private():
    ref = "refs/heads/release-prep/v0450-final-code85-candidate"
    official = [{"version": "0.44.0", "server_only": False}]
    draft = {"version": "0.45.0", "server_only": False, "sections": [{"heading": "Draft"}]}
    assert _draft_development_consistent(official, [draft], "0.45.0", "0.44.0", ref)
    # No other release-prep branch, tag, main or PR base receives this exact exception.
    for wrong in ("refs/heads/main", "refs/tags/v0.45.0",
                  "refs/heads/release-prep/v0.45.0", ref + "-copy", ref + "/extra"):
        assert not _draft_development_consistent(official, [draft], "0.45.0", "0.44.0", wrong)
    for base in ("main", "dev/unpublished"):
        assert not _draft_development_consistent(official, [draft], "0.45.0", "0.44.0", ref, base)
    # Other version pairs are independently internally consistent; the candidate
    # exception must nevertheless refuse them, not rely on another check to fail.
    for declared, manifest in (("0.46.0", "0.45.0"), ("0.45.0", "0.43.0"), ("0.46.0", "0.44.0")):
        assert not _draft_development_consistent(
            [{"version": manifest, "server_only": False}], [dict(draft, version=declared)],
            declared, manifest, ref)
    for bad_drafts in ([], [draft, draft], [dict(draft, server_only=True)],
                       [dict(draft, sections=[])], [dict(draft, version="0.46.0")]):
        assert not _draft_development_consistent(official, bad_drafts, "0.45.0", "0.44.0", ref)
    for bad_public in ([], [dict(official[0], version="0.43.0")], official + [draft]):
        assert not _draft_development_consistent(bad_public, [draft], "0.45.0", "0.44.0", ref)


def test_development_draft_cannot_relax_formal_version_gate(tmp_path):
    """An explicit draft preserves development coverage but never publicizes it."""
    gen = _load_generator()
    root = _fake_release_root(tmp_path, {
        "v0.9.8.md": _FAKE_FULL.format(ver="0.9.8", scope="<!-- scope: installer -->\n"),
        "v0.9.9.md": _FAKE_FULL.format(
            ver="0.9.9", scope="<!-- scope: installer -->\n<!-- publication: draft -->\n"),
    })
    public = gen.build(str(root))["releases"]
    all_notes = gen.load_releases(str(root / "docs/releases"), include_drafts=True)
    drafts = [row for row in all_notes if row["version"] == "0.9.9"]
    assert [row["version"] for row in public] == ["0.9.8"]
    assert _android_line_is_not_behind(all_notes, "0.9.9")
    assert _installable_head(public) == "0.9.8"
    assert _draft_development_consistent(public, drafts, "0.9.9", "0.9.8", "refs/heads/dev/example")
    for ref in ("refs/tags/v0.9.9", "refs/heads/main", "refs/heads/release-prep/v0.9.9"):
        assert not _draft_development_consistent(public, drafts, "0.9.9", "0.9.8", ref)
    assert not _draft_development_consistent(public, drafts, "0.9.9", "0.9.8",
                                             "refs/pull/1/merge", "main")
    assert not _draft_development_consistent(public, [], "0.9.9", "0.9.8", "")
    assert not _draft_development_consistent(public, drafts, "0.9.8", "0.9.8", "")
    assert not _draft_development_consistent(public, drafts, "0.9.9", "0.9.9", "")
    assert not _draft_development_consistent([], drafts, "0.9.9", "0.9.8", "")
    assert not _draft_development_consistent(all_notes, drafts, "0.9.9", "0.9.8", "")
    assert not _draft_development_consistent(public, drafts + drafts, "0.9.9", "0.9.8", "")
    artifact = Path(gen.output_path(str(root)))
    artifact.parent.mkdir(parents=True)
    artifact.write_text(gen.render(gen.build(str(root))), encoding="utf-8")
    assert gen.require_public_installable(root, "0.9.8") == "0.9.8"
    with pytest.raises(ValueError, match="public installable changelog does not match"):
        gen.require_public_installable(root, "0.9.9")
    from release_marker import note_scope_value
    assert note_scope_value(str(root), "0.9.9") == ("installer", None)
    assert note_scope_value(str(root), "0.9.9", True)[1].startswith("release-note-draft:")
    # Actual promotion must update the note and generated JSON before signing.
    note = root / "docs/releases/v0.9.9.md"
    note.write_text(note.read_text(encoding="utf-8").replace("<!-- publication: draft -->\n", ""),
                    encoding="utf-8")
    assert note_scope_value(str(root), "0.9.9", True) == ("installer", None)
    with pytest.raises(ValueError, match="stale public changelog"):
        gen.require_public_installable(root, "0.9.9")
    artifact.write_text(gen.render(gen.build(str(root))), encoding="utf-8")
    assert gen.require_public_installable(root, "0.9.9") == "0.9.9"
    # The unchanged installed-head check must still disagree with old manifest after promotion.
    assert _installable_head(gen.build(str(root))["releases"]) != "0.9.8"


@pytest.mark.parametrize("scope", [
    "<!-- scope: server-only -->\n<!-- publication: draft -->\n",
    "<!-- publication: draft -->\n",
    "<!-- scope: installer -->\n<!-- publication: draft -->\n<!-- publication: draft -->\n",
    "<!-- scope: installer -->\n<!-- publication: published -->\n",
    "<!-- scope: installer -->\n<!-- publication: drfat -->\n",
    "<!-- scope: installer -->\n## Wrong placement\n<!-- publication: draft -->\n",
])
def test_bad_draft_markers_cannot_hide_a_release(tmp_path, scope):
    gen = _load_generator()
    root = _fake_release_root(tmp_path, {"v0.9.9.md": _FAKE_FULL.format(ver="0.9.9", scope=scope)})
    with pytest.raises(ValueError):
        gen.build(str(root))


def test_removing_only_the_marker_cannot_publish_draft_prose(tmp_path):
    gen = _load_generator()
    note = "# v0.9.9\n<!-- scope: installer -->\n候选草稿（未发布、不可安装）：fixture\n## 修复了什么\n- fixture\n"
    root = _fake_release_root(tmp_path, {"v0.9.9.md": note})
    with pytest.raises(ValueError, match="remove draft disclaimer"):
        gen.build(str(root))


def test_exact_code86_candidate_draft_context_stays_private():
    ref = "refs/heads/release-prep/v0460-final-code86-candidate"
    official = [{"version": "0.45.0", "server_only": False}]
    draft = {"version": "0.46.0", "server_only": False, "sections": [{"heading": "Draft"}]}
    assert _draft_development_consistent(official, [draft], "0.46.0", "0.45.0", ref)
    for wrong in ("refs/heads/main", "refs/tags/v0.46.0",
                  "refs/heads/release-prep/v0450-final-code85-candidate", ref + "-copy", ref + "/extra"):
        assert not _draft_development_consistent(official, [draft], "0.46.0", "0.45.0", wrong)
    for base in ("main", "dev/unpublished"):
        assert not _draft_development_consistent(official, [draft], "0.46.0", "0.45.0", ref, base)
    for declared, manifest in (("0.45.0", "0.44.0"), ("0.46.0", "0.44.0"), ("0.47.0", "0.46.0")):
        assert not _draft_development_consistent(
            [{"version": manifest, "server_only": False}], [dict(draft, version=declared)],
            declared, manifest, ref)
    for bad_drafts in ([], [draft, draft], [dict(draft, server_only=True)],
                       [dict(draft, sections=[])], [dict(draft, version="0.47.0")]):
        assert not _draft_development_consistent(official, bad_drafts, "0.46.0", "0.45.0", ref)
