"""Actual browser-engine evidence for the isolated, read-only v1 preview.

No product messages, live services, account data, or model calls are used.
Chromium/WebKit are required here; missing binaries fail, as in Web QA.
"""
from pathlib import Path
import os
import unittest

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parent
PREVIEW = "http://fenver-readonly.test/preview.html"
SCRIPT = "http://fenver-readonly.test/backend/app/web/static/readonly-display.js"
FIXTURES = {
    PREVIEW: (ROOT / "preview.html", "text/html; charset=utf-8"),
    SCRIPT: (ROOT.parents[1] / "backend/app/web/static/readonly-display.js", "text/javascript; charset=utf-8"),
}
FALLBACK = "原文保留，<b>标签</b> 也按普通文本显示。"


class ReadonlyBrowserCheck(unittest.TestCase):
    def check_engine(self, name, width):
        with sync_playwright() as playwright:
            browser = getattr(playwright, name).launch()
            try:
                context = browser.new_context(viewport={"width": width, "height": 900})
                blocked = []
                errors = []

                def route_request(route):
                    if route.request.url == "http://fenver-readonly.test/favicon.ico":
                        route.fulfill(status=204, body="")
                        return
                    fixture = FIXTURES.get(route.request.url)
                    if fixture is None:
                        blocked.append(route.request.url)
                        route.abort()
                        return
                    path, mime = fixture
                    route.fulfill(status=200, body=path.read_bytes(), content_type=mime)

                context.route("**/*", route_request)
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(PREVIEW, wait_until="load")
                expect(page.get_by_role("heading", level=1)).to_have_text("只读展示样例")
                expect(page.get_by_text("今天观察了两种植物。", exact=True)).to_be_visible()
                expect(page.get_by_role("list").get_by_role("listitem")).to_have_count(2)
                expect(page.get_by_role("listitem").first).to_have_text("薄荷")
                table = page.get_by_role("table")
                expect(table).to_be_visible()
                expect(table.get_by_role("columnheader")).to_have_text(["植物", "新叶数量"])
                expect(table.get_by_role("row")).to_have_count(3)
                expect(table.get_by_role("cell")).to_have_text(["薄荷", "三片", "罗勒", "两片"])
                expect(page.get_by_text(FALLBACK, exact=True)).to_have_count(2)
                expect(page.locator("b")).to_have_count(0)
                expect(page.get_by_role("button")).to_have_count(0)
                expect(page.get_by_role("link")).to_have_count(0)
                self.assertEqual([], errors)
                self.assertEqual([], blocked)
                self.assertTrue(page.evaluate(
                    "() => document.documentElement.scrollWidth <= window.innerWidth"
                ), f"preview overflows at width={width} ({name})")
                target = os.environ.get("FENVER_READONLY_SCREENSHOTS")
                if target:
                    output = Path(target)
                    output.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(output / f"fenver-readonly-{name}-{width}.png"), full_page=True)
                # Deliberately replace a previous structured view with unsupported v2.
                # The full ordinary fallback must replace the stale structure.
                page.locator("div").nth(2).evaluate("""element => FenverReadonlyDisplay.renderDisplay(element,
                    JSON.stringify({version: 2, type:'Text', text:'ignored'}),
                    '完整原文\\n第二行')""")
                expect(page.get_by_role("table")).to_have_count(0)
                expect(page.get_by_text("完整原文", exact=False)).to_be_visible()
                self.assertEqual("完整原文\n第二行", page.locator("div").nth(2).text_content())
                self.assertEqual([], errors)
                self.assertEqual([], blocked)
            finally:
                browser.close()

    def test_chromium_mobile(self):
        self.check_engine("chromium", 390)

    def test_chromium_desktop(self):
        self.check_engine("chromium", 1440)

    def test_webkit_mobile(self):
        self.check_engine("webkit", 390)

    def test_webkit_desktop(self):
        self.check_engine("webkit", 1440)


if __name__ == "__main__":
    unittest.main(verbosity=2)
