"""Unknown marker state is not permission to re-arm the watchdog.

Static regression always runs; the behavior cases run only with PowerShell.
The script copy, marker, log path and mock task are wholly disposable.
"""
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GUARDIAN = ROOT / "deploy" / "watchdog-guardian.ps1"


def test_unknown_marker_aborts_before_any_enable():
    source = GUARDIAN.read_text(encoding="ascii")
    decision = source[source.index("$age = Get-MarkerAgeMinutes"):]
    gate = re.search(r"if \(\$null -ne \$age -and \$age -lt 0\) \{\s*(.*?)\s*\}", decision, re.S)
    assert gate, "unknown marker must be explicitly rejected"
    assert "action=marker-unproven" in gate[1]
    assert "exit 2" in gate[1]
    assert gate.end() < decision.index("Enable-ScheduledTask")
    assert "Get-Item -LiteralPath $MarkerPath -ErrorAction Stop" in source
    assert "catch [System.Management.Automation.ItemNotFoundException]" in source


def test_dry_run_log_returns_before_any_file_write():
    source = GUARDIAN.read_text(encoding="ascii")
    function = source[source.index("function Write-Log"):source.index("function Find-GuardTask")]
    assert function.index("if ($DryRun) { Write-Output $line; return }") < function.index("New-Item")
    assert function.index("if ($DryRun) { Write-Output $line; return }") < function.index("Add-Content")


@pytest.mark.parametrize("marker", ["not-an-epoch", "", str(int(time.time()) + 86400)])
@pytest.mark.parametrize("dry_run", [False, True])
def test_unknown_marker_behavior_in_disposable_copy(tmp_path, marker, dry_run):
    shell = shutil.which("powershell") if os.name == "nt" else shutil.which("pwsh")
    if not shell:
        pytest.skip("PowerShell unavailable; source contract remains active")
    deploy = tmp_path / "deploy"
    data = tmp_path / "data"
    deploy.mkdir()
    data.mkdir()
    copy = deploy / GUARDIAN.name
    shutil.copyfile(GUARDIAN, copy)
    path = data / "swap-in-progress.marker"
    path.write_text(marker, encoding="ascii")
    wrapper = tmp_path / "mock.ps1"
    wrapper.write_text(
        """param([string] $Script, [switch] $DryRun)
function global:Get-ScheduledTask {
    param($TaskName, $TaskPath, $ErrorAction)
    [pscustomobject]@{ TaskName='FenverGuardianMockOnly'; TaskPath='\\'; Settings=[pscustomobject]@{ Enabled=$false } }
}
function global:Enable-ScheduledTask {
    param($TaskName, $TaskPath, $ErrorAction)
    Write-Output 'TEST UNEXPECTED ENABLE'
    throw 'mock-only: never enable a real scheduled task'
}
& $Script -TaskName 'FenverGuardianMockOnly' -DryRun:$DryRun
exit $LASTEXITCODE
""", encoding="ascii"
    )
    command = [shell, "-NoProfile", "-NonInteractive", "-File", str(wrapper), "-Script", str(copy)]
    if dry_run:
        command.append("-DryRun")
    result = subprocess.run(command, capture_output=True, text=True, timeout=20, cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "action=marker-unproven" in result.stdout
    assert "TEST UNEXPECTED ENABLE" not in result.stdout
    assert path.read_text(encoding="ascii") == marker
    if dry_run:
        assert not (tmp_path / "logs").exists()
