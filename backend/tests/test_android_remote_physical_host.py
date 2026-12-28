"""Run remote physical-device preflight host tests, never a real device."""
from pathlib import Path
import subprocess
import sys


def test_remote_physical_host_guards():
    suite = Path(__file__).resolve().parents[2] / "android-native/tests/remote-physical"
    for name in ("test_preflight.py", "test_gallery_fixture.py"):
        subprocess.run([sys.executable, "-E", "-B", name, "-v"],
                       cwd=suite, check=True, timeout=30)
