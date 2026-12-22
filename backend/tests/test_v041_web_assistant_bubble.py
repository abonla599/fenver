"""The app's editorial override must keep a real, responsive assistant bubble."""
import re
from pathlib import Path


def test_assistant_message_keeps_a_bounded_rounded_surface():
    css = (Path(__file__).resolve().parents[1] / "app/web/static/style.css").read_text(encoding="utf-8")
    blocks = re.findall(r"\.app \.msg\.assistant \.msg-body\s*\{([^}]+)\}", css)
    assert blocks, "assistant app style override missing"
    # Mobile may adjust padding/line height, never undo the surface or width.
    actual = {}
    for i, block in enumerate(blocks):
        block = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
        actual.update((key.strip(), value.strip()) for key, value in re.findall(r"([\w-]+)\s*:\s*([^;]+);", block))
        assert actual["background"] == "var(--fv-surface)"
        assert actual["border"] == "1px solid var(--fv-line)"
        assert "var(--fv-radius-md)" in actual["border-radius"]
        assert actual["padding"] == ("14px 18px" if i == 0 else "12px 14px")
        assert actual["width"] == "fit-content"
        assert actual["max-width"] == "100%"
        assert actual["min-width"] == "0"
