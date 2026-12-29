"""Run the isolated display suites through the existing backend pytest entry point."""

import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DISPLAY = Path("tools/readonly-display")


def test_python_readonly_display():
    # Discovery alone exits successfully when the test file is missing.
    assert (ROOT / DISPLAY / "test_readonly_display.py").is_file()
    subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(DISPLAY), "-v"],
        cwd=ROOT, check=True,
    )


def test_web_readonly_display():
    node = shutil.which("node")
    assert node, "Node.js is required to run the read-only display contract"
    subprocess.run([node, "--test", str(DISPLAY / "display.test.js")], cwd=ROOT, check=True)


def test_shared_fixture_triggers_android_contract_ci():
    import yaml

    # The shared corpus is also consumed by Android's debug unit test.
    workflow = yaml.load(
        (ROOT / ".github/workflows/build-native-apk.yml").read_text(encoding="utf-8"),
        Loader=yaml.BaseLoader,
    )
    assert "tools/readonly-display/contract.json" in workflow["on"]["push"]["paths"]
    steps = workflow["jobs"]["apk"]["steps"]
    assert any("testDebugUnitTest" in step.get("run", "") for step in steps)


def test_readonly_display_sidecar_is_explicit_and_keeps_plain_text_separate():
    import json
    from backend.app.core.readonly_display import display_sidecar, readonly_display

    corpus = json.loads((ROOT / DISPLAY / "contract.json").read_text(encoding="utf-8"))
    original = corpus["original"]
    for data in corpus["accepted"].values():
        source = json.dumps(data, ensure_ascii=False)
        assert display_sidecar(source) is None
        assert display_sidecar(source, enabled=False) is None
        assert display_sidecar(source, enabled=True) == data
    for data in corpus["fallback"].values():
        source = json.dumps(data, ensure_ascii=False)
        assert display_sidecar(source, enabled=True) is None
        assert readonly_display(source, original) == original
