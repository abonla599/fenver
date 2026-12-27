"""Static public-site layout and local controls after mobile performance simplification."""
from pathlib import Path
import re

SITE = Path(__file__).resolve().parents[2] / "backend/app/web/site"
CSS = (SITE / "site.css").read_text(encoding="utf-8")
JS = (SITE / "site.js").read_text(encoding="utf-8")


def test_public_rounding_and_unnumbered_faq_layout():
    assert "--public-panel-radius: 26px;" in CSS
    assert "--public-card-radius: 20px;" in CSS
    assert "--public-pill-radius: 999px;" in CSS
    assert ".landing .btn, .archive .btn {\n  border-radius: var(--public-pill-radius)" in CSS
    assert ".landing .faq-list summary {\n  grid-template-columns: minmax(0,1fr) 30px;" in CSS
    assert ".landing .faq-list details p { font-size: .91rem; padding: 0 20px 20px; }" in CSS
    assert "grid-template-columns: minmax(0,1fr) 28px;" in CSS
    assert ".landing #shots.demo-panel {" in CSS and ".demo-phone {" in CSS
    assert "backdrop-filter" not in CSS
    assert ".archive .release { border-radius: var(--public-panel-radius);" in CSS
    assert '<details><summary>谁能看到我的数据？</summary>' in (SITE / "index.html").read_text()


def test_site_has_no_scroll_animation_work():
    assert ".js .reveal { opacity: 0" not in CSS
    assert "@keyframes" not in CSS and "gradient" not in CSS
    assert "backdrop-filter" not in CSS and "filter: blur" not in CSS
    assert "scroll-behavior: smooth" not in CSS
    for forbidden in ("requestAnimationFrame", "IntersectionObserver", "setInterval",
                      'addEventListener("scroll"', "motionToggle", "progressBar"):
        assert forbidden not in JS
    assert "prefers-reduced-motion: reduce" in CSS


def test_android_panel_ends_cleanly_and_privacy_is_linked_from_faq_and_footer():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    assert ".landing .mobile-list li:last-child { border-bottom: 0; padding-bottom: 0; }" in CSS
    assert re.search(r"\.landing #not-now \{[^}]*margin-top:[^}]*border-top: 0;", CSS)
    assert 'id="different"' not in page
    assert page.count('href="/site/privacy.html"') == 2
    faq = page.split("谁能看到我的数据？", 1)[1].split("</details>", 1)[0]
    assert 'href="/site/privacy.html"' in faq
    assert 'href="/site/privacy.html"' in page.split("<footer", 1)[1]


def test_demo_interaction_does_not_send_or_replace_draft_on_card_body():
    demo = JS.split("/* ---------- 官网互动示意", 1)[1].split("/* ---------- 复制链接", 1)[0]
    body = demo.split('querySelectorAll("[data-demo-topic]")', 1)[1].split('querySelectorAll("[data-demo-prompt]")', 1)[0]
    filling = demo.split('querySelectorAll("[data-demo-prompt]")', 1)[1].split('demoInput.addEventListener("keydown"', 1)[0]
    assert 'demoInput.placeholder = "围绕此内容展开对话"' in body
    assert "demoInput.value =" not in body
    assert 'demoInput.value = button.getAttribute("data-demo-prompt")' in filling
    assert 'if (ev.key === "Enter") { ev.preventDefault();' in demo
    assert "demoHome.hidden = open" in demo and "demoProfile.hidden = !open" in demo
    for forbidden in ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "WebSocket", "navigator.sendBeacon"):
        assert forbidden not in demo
    assert 'inset: auto 9px -6px; height: 6px;' in CSS
    assert 'inset: auto 17px -12px;' in CSS
