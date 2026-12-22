"""Static landing design contracts: actual claims and first-party links.

No service startup or remote request is needed for this document-level suite.
Route/CSP/cache and runtime visibility remain covered by existing site tests.
"""
from html.parser import HTMLParser
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "backend/app/web/site"
PAGE = (SITE / "index.html").read_text(encoding="utf-8")
CSS = (SITE / "site.css").read_text(encoding="utf-8")


class Landing(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.resources = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs)
        if tag in {"script", "img", "link"}:
            self.resources.append(attrs.get("src") or attrs.get("href", ""))


def test_editorial_layout_has_accessible_first_party_navigation():
    page = Landing()
    page.feed(PAGE)
    assert len(page.ids) == len(set(page.ids))
    assert all(a["href"][1:] in page.ids for a in page.links if a.get("href", "").startswith("#"))
    for href in ("/site/android.apk", "https://ai.fenever.xyz/app/", "/changelog"):
        assert any(a.get("href") == href for a in page.links)
    assert all("download" in a for a in page.links if a.get("href") == "/site/android.apk")
    assert all(path.startswith("/site/") for path in page.resources)
    assert 'aria-label="日常工作场景示意"' in PAGE
    assert 'class="skip" href="#can-do"' in PAGE
    assert len(re.findall(r'<h1\b', PAGE)) == 1


def test_narrative_is_explicit_about_demo_and_future_features():
    assert "这是日常使用场景示意，并非实时任务或正式功能界面" in PAGE
    assert "任务中心的后台接续与跨端恢复正在开发和验收" in PAGE
    assert "实际可用能力以在线版本与更新日志为准" in PAGE
    assert "外部模型、嵌入及搜索服务仍会接收相关请求" in PAGE
    assert "管理员查看任务目标、状态与结果" in PAGE
    assert "默认关闭自助注册" in PAGE


def test_paper_composition_is_landing_only_and_preserves_shared_dark_theme():
    assert '<body class="landing">' in PAGE
    assert 'class="landing"' not in (SITE / "changelog.html").read_text(encoding="utf-8")
    assert '.landing .hero {' in CSS
    assert '.landing #different {' in CSS
    assert '.landing .feature-grid {' in CSS
    assert 'gradient' not in CSS.lower()
    assert 'prefers-color-scheme' not in CSS
    assert 'name="color-scheme" content="dark"' in PAGE
