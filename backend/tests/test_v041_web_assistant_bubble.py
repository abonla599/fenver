"""The app's editorial override must keep a real, responsive assistant bubble."""
import re
from pathlib import Path


def test_assistant_message_keeps_a_bounded_rounded_surface():
    css = (Path(__file__).resolve().parents[1] / "app/web/static/style.css").read_text(encoding="utf-8")
    blocks = re.findall(r"\.app \.msg\.assistant \.msg-body\s*\{([^}]+)\}", css)
    assert len(blocks) in (2, 3), "unexpected assistant app style override"
    # Mobile may adjust padding/line height, never undo the surface or width.
    actual = {}
    for i, block in enumerate(blocks):
        block = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
        actual.update((key.strip(), value.strip()) for key, value in re.findall(r"([\w-]+)\s*:\s*([^;]+);", block))
        assert actual["background"] == "var(--fv-surface)"
        assert actual["border"] == "1px solid var(--fv-line)"
        assert actual["width"] == "fit-content"
        assert actual["min-width"] == "0"
        if i < 2:
            assert "var(--fv-radius-md)" in actual["border-radius"]
            assert actual["padding"] == ("14px 18px" if i == 0 else "12px 14px")
            assert actual["max-width"] == "100%"
        else:
            # Mobile uses the actual Android WorkspaceResponse shape and bounds;
            # desktop retains the previous token-driven style. Neither may overflow.
            native = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ConversationPresentation.kt").read_text(encoding="utf-8")
            shape = re.search(r"RoundedCornerShape\(topStart = 6\.dp, topEnd = 20\.dp,\s*bottomStart = 20\.dp, bottomEnd = 20\.dp\)", native)
            assert shape and "widthIn(max = 560.dp)" in native
            assert ".padding(horizontal = 16.dp, vertical = 12.dp)" in native
            assert actual["border-radius"] == "6px 20px 20px 20px"
            assert actual["padding"] == "12px 16px"
            assert actual["max-width"] == "min(100%, 560px)"
            assert actual["font-size"] == "16px" and actual["line-height"] == "24px"
