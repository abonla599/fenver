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
    assert '<figure class="preview-stage" aria-labelledby="previewCaption">' in PAGE
    assert 'class="skip" href="#can-do"' in PAGE
    assert len(re.findall(r'<h1\b', PAGE)) == 1


def test_product_copy_is_concise_and_future_features_stay_explicit():
    assert "0.42 预览 · 界面示意（尚未发布）" in PAGE
    limits = PAGE.split('<section id="not-now">', 1)[1].split("</section>", 1)[0]
    assert "后台任务接续与跨端恢复" in limits
    assert "正在开发和验收" in limits
    assert "实际可用能力以在线版本与更新日志为准" in limits
    assert "默认关闭自助注册" in PAGE
    assert "管理员" not in PAGE and "/admin" not in PAGE
    assert 'href="/site/privacy.html"' in PAGE
    privacy = (SITE / "privacy.html").read_text(encoding="utf-8")
    assert "服务提供者可查看反馈正文及附图、任务目标、状态与结果" in privacy
    assert "相关请求内容仍会发送给所选服务商" in privacy
    for filler in ("不止一轮", "从问题到日常", "需要什么", "让下一次对话", "带在身边", "从一个问题开始"):
        assert filler not in PAGE


def test_paper_composition_is_landing_only_and_preserves_shared_dark_theme():
    assert '<body class="landing">' in PAGE
    assert 'class="landing"' not in (SITE / "changelog.html").read_text(encoding="utf-8")
    assert '.landing .hero {' in CSS
    assert '.landing #different {' in CSS
    assert '.landing .feature-grid {' in CSS
    assert 'gradient' not in CSS.lower()
    assert 'prefers-color-scheme' not in CSS
    assert 'name="color-scheme" content="dark"' in PAGE


def _contrast(one, other):
    def luminance(color):
        srgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
                  for c in srgb]
        return sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))
    values = sorted((luminance(one), luminance(other)))
    return (values[1] + .05) / (values[0] + .05)


def test_landing_sage_surfaces_are_subtle_but_text_remains_accessible():
    colors = dict(re.findall(r'(--[\w-]+):\s*(#[0-9a-f]{6});', CSS))
    def ratio(a, b):
        return _contrast(colors[a], colors[b])
    # Large surface transitions should be subtle rather than light slabs.
    for a, b in (('--bg', '--field-surface'), ('--field-surface', '--field-notes')):
        assert ratio(a, b) < 1.6
    # WCAG AA 4.5:1 for all normal-size text on the editorial surfaces.
    for surface in ('--field-surface', '--field-notes'):
        for text in ('--field-ink', '--field-soft', '--field-accent'):
            assert ratio(surface, text) >= 4.5
    assert ratio('--field-hover', '--field-ink') >= 4.5
    for fill in ('--field-button', '--field-button-hover'):
        assert ratio(fill, '--field-button-ink') >= 4.5
        assert ratio(fill, '--field-surface') >= 3
    # Secondary CTA boundaries and keyboard focus indicators.
    for surface in ('--field-surface', '--field-hover'):
        assert ratio(surface, '--field-accent') >= 3


def test_bold_editorial_layout_keeps_mobile_and_archive_navigation():
    assert '<h1 class="hero-title"><span>个人 AI</span><span class="hero-emphasis">智能助手</span>' in PAGE
    assert '<div class="preview-phone" aria-hidden="true">' in PAGE
    assert "0.42 预览 · 界面示意（尚未发布）" in PAGE
    assert "今天，想推进哪件事？" in PAGE and "问问 Fenver" in PAGE
    assert PAGE.index('class="preview-stage"') < PAGE.index('id="shots"') < PAGE.index('id="can-do"')
    assert '<a class="nav-action" href="https://ai.fenever.xyz/app/">' in PAGE
    assert 'grid-template-columns: repeat(3, minmax(0,1fr))' in CSS
    assert '.landing .feature-grid { grid-template-columns: 1fr; }' in CSS
    assert '.landing .shot-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }' in CSS
    assert '.landing .shot-grid { grid-template-columns: 1fr; }' in CSS
    assert PAGE.count('<li class="feature feature-pair">') == 3
    assert PAGE.count('<div class="feature-pair-row">') == 6
    for title in ("多模型切换", "联网搜索", "文件阅读", "计算工具", "长期记忆", "日程管理"):
        assert f"<h4>{title}</h4>" in PAGE
    assert '<dl class="deployment-stack">' in PAGE
    archive = (SITE / "changelog.html").read_text(encoding="utf-8")
    assert '<body class="archive">' in archive
    assert 'class="brand-symbol"' in archive
    assert 'href="/site/android.apk" download' in archive
    assert 'id="logSearch"' in archive and 'id="logKind"' in archive
    assert 'prefers-reduced-motion: reduce' in CSS
    js = (SITE / "site.js").read_text(encoding="utf-8")
    assert 'if (ev.key === "Escape" && nav.classList.contains("is-open"))' in js
    assert 'menuBtn.focus();' in js



def test_preview_and_historical_evidence_are_distinct_and_safe():
    preview = PAGE.split('<figure class="preview-stage"', 1)[1].split("</figure>", 1)[0]
    assert "尚未发布" in preview and "界面示意" in preview
    assert "<img" not in preview and "<button" not in preview and "<input" not in preview
    historical = PAGE.split('<section id="shots"', 1)[1].split("</section>", 1)[0]
    assert "历史版本实拍" in historical
    images = re.findall(r'<img[^>]*src="([^"]+)"', PAGE)
    assert images == ["/site/img/chat.jpg", "/site/img/memory.jpg"]
    for name in ("chat", "memory"):
        assert historical.count(f'src="/site/img/{name}.jpg"') == 1
        assert f'href="/site/img/{name}.jpg"' in historical
    for name in ("register", "settings"):
        assert f"/site/img/{name}.jpg" not in PAGE
        assert (SITE / "img" / f"{name}.jpg").is_file()
