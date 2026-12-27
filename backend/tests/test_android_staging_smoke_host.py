"""Run the Android host guards in the normal pytest suite, without a device."""
from pathlib import Path
import subprocess
import sys


def test_staging_smoke_host_guards():
    suite = Path(__file__).resolve().parents[2] / "android-native/tests/staging-smoke"
    subprocess.run(
        [sys.executable, "-E", "-B", "test_run.py", "-v"],
        cwd=suite, check=True, timeout=30,
    )
