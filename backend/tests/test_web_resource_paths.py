"""The three public resource mounts retain their existing lookup paths."""

import os
from pathlib import Path

import pytest

from app.web import web_router


@pytest.mark.parametrize(
    "lookup,name",
    [
        (web_router._static_dir, "static"),
        (web_router._admin_dir, "admin"),
        (web_router._site_dir, "site"),
    ],
)
def test_web_resources_source_and_frozen_paths(monkeypatch, tmp_path, lookup, name):
    monkeypatch.setattr(web_router.sys, "frozen", False, raising=False)
    source_dir = Path(web_router.__file__).resolve().parent
    assert lookup() == str(source_dir / name)

    # PyInstaller onedir extraction path; don't touch any deployed assets.
    monkeypatch.setattr(web_router.sys, "frozen", True)
    monkeypatch.setattr(web_router.sys, "_MEIPASS", str(tmp_path / "extraction"),
                        raising=False)
    assert lookup() == os.path.join(str(tmp_path / "extraction"), "app", "web", name)

    # Existing fallback for frozen processes without _MEIPASS.
    monkeypatch.delattr(web_router.sys, "_MEIPASS")
    monkeypatch.setattr(web_router.sys, "executable", str(tmp_path / "bin" / "fenver.exe"))
    assert lookup() == os.path.join(str(tmp_path / "bin"), "app", "web", name)
