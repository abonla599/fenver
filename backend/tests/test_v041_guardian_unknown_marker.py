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
SWAP = ROOT / "deploy" / "swap-package.ps1"


def _run_disposable_probe(command, cwd):
    # Windows PowerShell 5.1 can report localized stderr in the active code page.
    # Decode diagnostics explicitly; a decoding error must not mask the exit code
    # or the ASCII machine-readable tokens.
    result = subprocess.run(command, capture_output=True, timeout=20, cwd=cwd)
    result.stdout = result.stdout.decode("utf-8", "replace")
    result.stderr = result.stderr.decode("utf-8", "replace")
    return result


def test_unknown_marker_aborts_before_any_enable():
    source = GUARDIAN.read_text(encoding="ascii")
    decision = source[source.index("$age = Get-MarkerAgeMinutes"):]
    gate = re.search(r"if \(\$null -ne \$age -and \$age -lt 0\) \{\s*(.*?)\s*\}", decision, re.S)
    assert gate, "unknown marker must be explicitly rejected"
    assert "action=marker-unproven" in gate[1]
    assert "exit 2" in gate[1]
    assert not re.search(r"(?m)^\s*Enable-ScheduledTask\b", decision)
    assert "Get-Item -LiteralPath $MarkerPath -ErrorAction Stop" in source
    assert "catch [System.Management.Automation.ItemNotFoundException]" in source


def test_dry_run_log_returns_before_any_file_write():
    source = GUARDIAN.read_text(encoding="ascii")
    function = source[source.index("function Write-Log"):source.index("function Find-GuardTask")]
    assert function.index("if ($DryRun) { Write-Output $line; return }") < function.index("New-Item")
    assert function.index("if ($DryRun) { Write-Output $line; return }") < function.index("Add-Content")


@pytest.mark.parametrize("marker", ["not-an-epoch", "", str(int(time.time()) + 86400), "pending-v1:fake-owner", str(int(time.time()) - 86400), None])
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
    if marker is not None:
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
    result = _run_disposable_probe(command, tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    expected = "manual-recovery" if marker is None or marker.isdigit() and int(marker) < int(time.time()) else "marker-unproven"
    assert f"action={expected}" in result.stdout
    assert "TEST UNEXPECTED ENABLE" not in result.stdout
    if marker is None:
        assert not path.exists()
    else:
        assert path.read_text(encoding="ascii") == marker
    if dry_run:
        assert not (tmp_path / "logs").exists()

@pytest.mark.parametrize("existing", [False, True])
def test_reservation_is_exclusive_in_disposable_root(tmp_path, existing):
    """Execute only reservation block, never the scheduled-task or swap code."""
    shell = shutil.which("powershell") if os.name == "nt" else shutil.which("pwsh")
    if not shell:
        pytest.skip("PowerShell unavailable; source contract remains active")
    source = SWAP.read_text(encoding="ascii")
    start = source.index("$markerPath = Join-Path $ProjectRoot")
    stop = source.index("\ntry {\n    Disable-ScheduledTask", start)
    snippet = source[start:stop]
    assert "Disable-ScheduledTask" not in snippet
    data = tmp_path / "data"
    data.mkdir()
    marker = data / "swap-in-progress.marker"
    if existing:
        marker.write_text("legacy-evidence", encoding="ascii")
    wrapper = tmp_path / "reservation.ps1"
    wrapper.write_text(
        "param([string] $ProjectRoot)\n$ErrorActionPreference = 'Stop'\n"
        + snippet + "\nexit 0\n", encoding="ascii"
    )
    command = [shell, "-NoProfile", "-NonInteractive", "-File", str(wrapper),
               "-ProjectRoot", str(tmp_path)]
    first = _run_disposable_probe(command, tmp_path)
    if existing:
        assert first.returncode != 0, first.stdout + first.stderr
        assert "SWAP-MARKER-FAILED before-disable=yes" in first.stdout
        assert marker.read_text(encoding="ascii") == "legacy-evidence"
        return
    assert first.returncode == 0, first.stdout + first.stderr
    owner = marker.read_text(encoding="ascii")
    assert re.fullmatch(r"pending-v1:[0-9a-f]{32}", owner)
    second = _run_disposable_probe(command, tmp_path)
    assert second.returncode != 0, second.stdout + second.stderr
    assert "SWAP-MARKER-FAILED before-disable=yes" in second.stdout
    assert marker.read_text(encoding="ascii") == owner
