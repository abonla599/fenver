"""Run the Android host guards in the normal pytest suite, without a device."""
from pathlib import Path
import subprocess
import sys


def test_staging_smoke_host_guards():
    suite = Path(__file__).resolve().parents[2] / "android-native/tests/staging-smoke"
    for name in ("test_run.py", "test_hosted.py", "test_trusted.py", "test_avd_trust_source.py"):
        subprocess.run(
            [sys.executable, "-E", "-B", name, "-v"],
            cwd=suite, check=True, timeout=30,
        )


def test_hosted_staging_boundary():
    import re
    import yaml

    root = Path(__file__).resolve().parents[2]
    workflow = root / ".github/workflows/android-cloud-smoke.yml"
    source = workflow.read_text(encoding="utf-8")
    spec = yaml.load(source, Loader=yaml.BaseLoader)
    branch = "dev/v046-hosted-smoke"
    candidate = "release-prep/v0460-final-code86-candidate"
    assert spec["on"] == {"push": {"branches": [branch, candidate]}}
    assert spec["permissions"] == {"contents": "read"}
    # This job needs no interpolated expressions, even in env or action inputs.
    assert "${{" not in source
    assert not re.search(r"\b(?:secrets|github\s*\.\s*token)\b", source, re.I)
    job, = spec["jobs"].values()
    assert job["runs-on"] == "ubuntu-24.04"
    assert "github.event.repository.private == false" in job["if"]
    assert job["if"] == (f"github.event_name == 'push' && github.event.repository.private == false && "
                         f"(github.ref == 'refs/heads/{branch}' || github.ref == 'refs/heads/{candidate}')")
    steps = job["steps"]
    assert steps[0]["with"]["persist-credentials"] == "false"
    for step in steps:
        if "uses" in step:
            assert re.fullmatch(r"(actions/checkout|actions/setup-java|gradle/actions/setup-gradle)@[0-9a-f]{40}",
                                step["uses"])
    commands = [step["run"] for step in steps if "run" in step]
    build, prepare, launch = commands
    assert "-PfenverStagingOrigin=https://127.0.0.1:18443 assembleStaging" in build
    assert "test -c /dev/kvm" in prepare and "sha256sum -c -" in prepare
    assert "system-images;android-34;default;x86_64" in prepare
    assert "sudo unshare --net --" in launch and "ip link set lo up" in launch
    assert 'exec runuser -u "$1" -- env -i' in launch
    assert launch.rstrip().endswith('"android-native/tests/staging-smoke/run-hosted.sh"')
