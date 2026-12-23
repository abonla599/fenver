"""Read the real admin HTML's script list in load order (including split helpers).

Source-based security locks should cover every loaded file, not just the original
monolith. Reject remote/unexpected references rather than quietly skipping them.
"""
from html.parser import HTMLParser
from pathlib import Path


class _Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            src = dict(attrs).get("src")
            if src:
                self.refs.append(src)


def admin_script_paths(directory: Path) -> list[Path]:
    parser = _Scripts()
    parser.feed((directory / "index.html").read_text(encoding="utf-8"))
    assert parser.refs, "管理台没有加载脚本"
    paths = []
    for ref in parser.refs:
        assert ref == Path(ref).name and ref.endswith(".js"), f"非本地管理台脚本：{ref}"
        path = directory / ref
        assert path.is_file(), f"管理台加载了不存在的脚本：{ref}"
        paths.append(path)
    assert len(paths) == len(set(paths)), "管理台重复加载同一脚本"
    assert paths[-1].name == "admin.js", "管理台业务入口须在显示工具之后加载"
    return paths


def admin_script_source(directory: Path) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in admin_script_paths(directory))
