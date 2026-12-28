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
    for href in ("/site/download/android.apk", "https://ai.fenever.xyz/app/", "/changelog"):
        assert any(a.get("href") == href for a in page.links)
    assert all("download" in a for a in page.links if a.get("href") == "/site/download/android.apk")
    assert all(path.startswith("/site/") for path in page.resources)
    assert '<section id="shots" class="demo-panel" aria-labelledby="proofTitle">' in PAGE
    assert 'class="skip" href="#can-do"' in PAGE
    assert len(re.findall(r'<h1\b', PAGE)) == 1


def test_product_copy_is_concise_and_future_features_stay_explicit():
    assert "界面交互示意（非实机画面）" in PAGE
    limits = PAGE.split('<section id="not-now">', 1)[1].split("</section>", 1)[0]
    assert "后台任务接续与跨端恢复" in limits
    assert "当前正式版不提供完整的后台任务接续与跨端恢复" in limits
    assert "未提供服务端自主定时唤醒和推送提醒" in limits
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
    assert 'id="different"' not in PAGE
    assert '跨设备访问已保存的会话与记忆' in PAGE
    assert '.landing .feature-grid {' in CSS
    assert 'gradient' not in CSS.split('/* Public editorial pages.', 1)[0].lower()
    assert 'gradient' not in CSS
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
    assert '<div class="demo-phone" aria-describedby="previewCaption demoNotice">' in PAGE
    assert "界面交互示意（非实机画面）" in PAGE
    assert "今天，想推进哪件事？" in PAGE and "问问 Fenver" in PAGE
    assert PAGE.index('id="shots"') < PAGE.index('id="can-do"')
    assert 'id="demoAvatar"' in PAGE and 'id="demoDeckToggle"' in PAGE
    assert '<a class="nav-action" href="https://ai.fenever.xyz/app/">' in PAGE
    assert 'grid-template-columns: repeat(3, minmax(0,1fr))' in CSS
    assert '.landing .feature-grid { grid-template-columns: 1fr; }' in CSS
    assert '.product-intro { grid-template-columns: 1fr;' in CSS
    assert '.landing #shots.demo-panel' in CSS
    assert PAGE.count('<li class="feature feature-pair">') == 3
    assert PAGE.count('<div class="feature-pair-row">') == 6
    for title in ("多模型切换", "联网搜索", "文件阅读", "计算工具", "长期记忆", "日程管理"):
        assert f"<h4>{title}</h4>" in PAGE
    assert '<dl class="deployment-stack">' in PAGE
    archive = (SITE / "changelog.html").read_text(encoding="utf-8")
    assert '<body class="archive">' in archive
    assert 'class="brand-symbol"' in archive
    assert 'href="/site/download/android.apk" download' in archive
    assert 'id="logSearch"' in archive and 'id="logKind"' in archive
    assert 'prefers-reduced-motion: reduce' in CSS
    js = (SITE / "site.js").read_text(encoding="utf-8")
    assert 'if (ev.key === "Escape" && nav.classList.contains("is-open"))' in js
    assert 'menuBtn.focus();' in js



def test_current_preview_is_interactive_local_and_old_images_absent():
    demo = PAGE.split('<section id="shots"', 1)[1].split("</section>", 1)[0]
    assert "非实机画面" in demo and "交互示意" in demo and "不会发送消息" in demo
    caption = re.search(r'id="previewCaption">(.*?)</p>', demo)
    assert caption and caption.group(1) == "界面交互示意（非实机画面）"
    assert "<img" not in demo and "<form" not in demo
    assert 'id="demoInput"' in demo and 'id="demoProfileClose"' in demo
    assert "data-demo-topic" in demo and "data-demo-prompt" in demo
    for name in ("chat", "memory", "register", "settings"):
        assert f"/site/img/{name}.jpg" not in PAGE
        assert (SITE / "img" / f"{name}.jpg").is_file()


def test_public_android_claims_are_bounded_by_current_manifest_and_file_flow():
    mobile = PAGE.split('<section id="shell-only"', 1)[1].split("</section>", 1)[0]
    manifest = (ROOT / "android-native/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    if "android.intent.action.SEND" not in manifest:
        assert "系统分享" not in mobile
    if "android.appwidget.action.APPWIDGET_UPDATE" not in manifest:
        assert "桌面小组件" not in mobile
    assert all(term in mobile for term in ("查找已选文件", "主动选择", "确认", "文件名片段",
                                           "末尾字", "声明类型", "大小", "不扫描其他文件",
                                           "不读取正文", "不上传文件内容"))
    assert "未授予精准闹钟权限" in mobile and "提醒可能延迟" in mobile
    assert "通知权限" in mobile and "通知渠道" in mobile and "无法正常收到提醒" in mobile
    assert "附件上传" in mobile and "会话导出" in mobile


def test_public_document_formats_and_privacy_explain_distinct_data_flows():
    assert "有文本层的 PDF" in PAGE and "Word（.docx）" in PAGE and "部分代码文件" in PAGE
    assert "暂未接入 OCR" in PAGE
    faq = PAGE.split("谁能看到我的数据？", 1)[1].split("</details>", 1)[0]
    assert 'href="/site/privacy.html"' in faq and "服务提供者" in faq and "外部服务商" in faq
    privacy = (SITE / "privacy.html").read_text(encoding="utf-8")
    assert "普通对话附件" in privacy and "上传至 Fenver 服务端" in privacy
    assert "查找已选文件" in privacy and "不读取正文" in privacy and "不上传文件内容" in privacy
    assert "运行日志" in privacy and "可能包含记忆内容片段" in privacy
    assert "自部署不意味着所有数据都不出网" in privacy
