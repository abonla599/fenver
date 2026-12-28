"""Contract for the dedicated GitHub-hosted Windows rehearsal workflow."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/windows-guardian-rehearsal.yml"


def test_windows_rehearsal_is_hosted_read_only_and_scoped():
    text = WORKFLOW.read_text(encoding="utf-8")
    doc = yaml.load(text, Loader=yaml.BaseLoader)
    assert doc["permissions"] == {"contents": "read"}
    assert set(doc["on"]) == {"push", "pull_request", "workflow_dispatch"}
    assert doc["on"]["workflow_dispatch"] == ""
    expected_paths = {
        ".github/workflows/windows-guardian-rehearsal.yml", ".github/workflows/release-apk.yml",
        ".gitattributes", "backend/requirements.lock",
        "backend/tests/test_v041_guardian_*.py",
        "deploy/swap-package.ps1", "deploy/watchdog-guardian.ps1",
        "deploy/register-guardian.ps1", "deploy/guardian-hidden.vbs",
    }
    for trigger in ("push", "pull_request"):
        assert set(doc["on"][trigger]["paths"]) == expected_paths
    job = doc["jobs"]["windows-mock-rehearsal"]
    assert job["if"] == ("github.event_name != 'workflow_dispatch' || (github.repository == 'abonla599/fenver' "
                         "&& github.ref == 'refs/heads/release-prep/v0460-final-code86-candidate')")
    assert job["runs-on"] == "windows-2022"
    assert 0 < int(job["timeout-minutes"]) <= 15
    assert job["defaults"]["run"]["shell"] == "powershell"
    checkout = job["steps"][0]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["persist-credentials"] == "false"
    assert checkout["with"]["fetch-depth"] == "0"
    assert "secrets." not in text and "self-hosted" not in text
    assert "pull_request_target" not in text and "workflow_run" not in text


def test_windows_rehearsal_requires_desktop_5_1_and_all_mock_cases():
    job = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["jobs"]["windows-mock-rehearsal"]
    steps = {step.get("name"): step.get("run") for step in job["steps"] if "run" in step}
    assert set(steps) == {
        "Require Windows PowerShell 5.1 Desktop",
        "Install hash-locked pytest dependencies only",
        "Run only disposable guardian tests and reject skipped cases",
    }
    version = steps["Require Windows PowerShell 5.1 Desktop"]
    assert "$PSVersionTable.PSEdition -ne 'Desktop'" in version
    assert "$PSVersionTable.PSVersion.Major -ne 5" in version
    assert "$PSVersionTable.PSVersion.Minor -ne 1" in version
    install = steps["Install hash-locked pytest dependencies only"]
    assert "--require-hashes" in install and "--only-binary=:all:" in install
    test = steps["Run only disposable guardian tests and reject skipped cases"]
    command, = [line.strip() for line in test.splitlines() if "python -m pytest" in line]
    assert "--noconftest" in command and "--junitxml" in command
    assert command.split()[-3:] == [
        "backend/tests/test_v041_guardian_phase_rehearsal.py",
        "backend/tests/test_v041_guardian_unknown_marker.py",
        "backend/tests/test_v041_guardian_contract.py",
    ]
    assert 'case.find("skipped") is not None' in test
    assert "if not tests or any(" in test and "phase runtime scenarios did not run" in test
    assert "RUNNER_TEMP" in test
