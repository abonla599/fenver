"""Offline, disposable rehearsal of the swap owner's existing phase decisions.

Executes selected production functions and reservation/acceptance source regions
against fixture package identities and mocked scheduler/process/network commands.
No full swap script, real service, scheduler, or HTTP request is executed.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SWAP = ROOT / "deploy" / "swap-package.ps1"
GUARDIAN = ROOT / "deploy" / "watchdog-guardian.ps1"


def _region(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


def _regions():
    source = SWAP.read_text(encoding="ascii")
    functions = _region(source, "function Show-Rollback {", "function Stop-AfterFailure {")
    abort = _region(source, "function Stop-AfterFailure {", "# ------------------------------------------- step 0:")
    reserve = _region(source, "$markerPath = Join-Path $ProjectRoot", "\ntry {\n    Disable-ScheduledTask")
    acceptance = _region(source, "# ------------------------------------- step 7: acceptance", "# Ticket #49: the /health fallback")
    return functions, abort, reserve, acceptance


# All writes and fixture reads originate from the resolved pytest directory
# carrying a sentinel. The only functions invoking scheduler/process/network
# names are these stubs or imported slices calling them; there is no call to
# the actual deploy script. Real package moves are simulated by fixture layout.
_PREAMBLE = r"""param([string] $ProjectRoot, [string] $Case)
$ErrorActionPreference = 'Stop'
$ProjectRoot = [System.IO.Path]::GetFullPath($ProjectRoot)
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot 'FENVER-REHEARSAL-ONLY'))) { throw 'missing fixture sentinel' }
$Live = Join-Path $ProjectRoot 'live'
$Backup = Join-Path $ProjectRoot 'backup'
$LiveExe = Join-Path $Live 'run_backend.exe'
$DataSnapshotDir = Join-Path $ProjectRoot 'snapshot'
$events = Join-Path $ProjectRoot 'events.log'
$stamp = 'fixture'
$Rollback = $Case.StartsWith('rollback-')
$ExpectedVersion = if ($Rollback) { 'old-fixture' } else { 'new-fixture' }
$Marker = 'NEW-FIXTURE-ONLY'
$Port = 1
$StartTimeoutSeconds = 2
$SwapTimeoutSeconds = if ($Case -eq 'timeout-disabled') { 0 } else { 300 }
$script:fixtureElapsed = if ($Case -eq 'timeout-before-health') { 301 } else { 0 }
function Get-SwapElapsedSeconds { return $script:fixtureElapsed }
$task = [pscustomobject]@{TaskName='FenverRehearsalOnly'; TaskPath='\FenverRehearsalOnly\'}
$script:enabled = $false
$script:watchdogDisabled = $true
$script:backupDone = -not $Case.StartsWith('pre-')
$script:enableCalled = $false
function Assert-MockTask($TaskName, $TaskPath) {
    if ($TaskName -cne 'FenverRehearsalOnly' -or $TaskPath -cne '\FenverRehearsalOnly\') {
        throw 'non-fixture task refused'
    }
}
function Get-ScheduledTask {
    param($TaskPath, $TaskName)
    Assert-MockTask $TaskName $TaskPath
    if ($Case -eq 'readback-throws' -and $script:enableCalled) { throw 'fixture readback failed' }
    if ($Case -eq 'readback-missing' -and $script:enableCalled) { return $null }
    $state = if ($script:enabled) { 'Ready' } else { 'Disabled' }
    return [pscustomobject]@{State=$state; Settings=[pscustomobject]@{Enabled=$script:enabled}}
}
function Enable-ScheduledTask {
    param($TaskPath, $TaskName)
    Assert-MockTask $TaskName $TaskPath
    [System.IO.File]::AppendAllText($events, "enable-mock" + [Environment]::NewLine)
    $script:enableCalled = $true
    if ($Case -ne 'readback-false') { $script:enabled = $true }
    if ($Case -eq 'owner-changed') {
        [System.IO.File]::WriteAllText($markerPath, 'other-owner-fixture')
    }
}
function Get-LiveProcess {
    if ($Case -eq 'pre-running') { return [pscustomobject]@{ProcessId=12345} }
}
function Remove-ProxyEnvForChild { }
function Start-Process {
    param($FilePath, $WorkingDirectory, $WindowStyle, $RedirectStandardOutput, $RedirectStandardError)
    if ($FilePath -cne $LiveExe -or $WorkingDirectory -cne $ProjectRoot -or
        [System.IO.File]::ReadAllText($FilePath) -cne 'OLD-EXE-FIXTURE') {
        throw 'unexpected executable; no real launch'
    }
    [System.IO.File]::AppendAllText($events, "start-old-mock" + [Environment]::NewLine)
}
function Get-HealthOnce {
    if ($Case -eq 'timeout-before-health') { throw 'unexpected health call after deadline' }
    if ($Case -eq 'timeout-health' -or $Case -eq 'timeout-disabled') { $script:fixtureElapsed = 301 }
    return [pscustomobject]@{build=[System.IO.File]::ReadAllText((Join-Path $Live 'build.txt'))}
}
function Invoke-WebRequest {
    param($Uri, $TimeoutSec, [switch] $UseBasicParsing)
    if ($Case -eq 'timeout-before-health' -or $Case -eq 'timeout-health') { throw 'unexpected fetch call after deadline' }
    if ($Uri -cne 'http://127.0.0.1:1/app/app.js') { throw 'unexpected fixture URL' }
    if ($Case -eq 'timeout-fetch' -or $Case -eq 'rollback-timeout-fetch') { $script:fixtureElapsed = 301 }
    return [pscustomobject]@{Content=[System.IO.File]::ReadAllText((Join-Path $Live 'app.js'))}
}
"""

_TAIL = r"""
    if ($Case.StartsWith('pre-')) {
        Stop-AfterFailure 'fixture-pre-rename' 'injected pre-rename abort'
    }
"""

_GUARD_WRAPPER = r"""param([string] $Script)
function global:Get-ScheduledTask {
    param($TaskName, $TaskPath, $ErrorAction)
    if ($TaskName -cne 'FenverRehearsalOnly') { throw 'non-fixture task refused' }
    [pscustomobject]@{TaskName='FenverRehearsalOnly'; TaskPath='\FenverRehearsalOnly\'; Settings=[pscustomobject]@{Enabled=$false}}
}
function global:Enable-ScheduledTask {
    throw 'TEST UNEXPECTED ENABLE'
}
& $Script -TaskName 'FenverRehearsalOnly' -DryRun
exit $LASTEXITCODE
"""


def _probe():
    functions, abort, reserve, acceptance = _regions()
    return "\n".join((_PREAMBLE, functions, abort, reserve, "try {", _TAIL,
                       acceptance,
                       "} catch { Write-Output ('REHEARSAL-ABORT ' + $_.Exception.Message); exit 17 }",
                       "Write-Output 'REHEARSAL-END'", "exit 0", ""))


def test_rehearsal_source_is_actual_bounded_regions_not_full_script():
    functions, abort, reserve, acceptance = _regions()
    src = _probe()
    assert src.isascii()
    assert all(region in src for region in (functions, abort, reserve, acceptance))
    assert "FENVER-REHEARSAL-ONLY" in _PREAMBLE
    assert "non-fixture task refused" in _PREAMBLE
    for cmdlet in ("Get-ScheduledTask", "Enable-ScheduledTask", "Start-Process", "Invoke-WebRequest", "Get-LiveProcess", "Remove-ProxyEnvForChild", "Get-HealthOnce"):
        assert f"function {cmdlet} " in _PREAMBLE
    # No real disable/stop/rename block; rollback recipe is explanatory text only.
    assert "Disable-ScheduledTask -TaskPath" not in src
    assert not any(line.lstrip().startswith(("Stop-Process ", "[System.IO.Directory]::Move(", "Register-ScheduledTask "))
                   for line in src.splitlines())
    assert "step 0: preflight" not in src


def test_acceptance_timeout_checkpoints_guard_the_real_calls_and_enable():
    functions, _, _, acceptance = _regions()
    assert "Stop-AfterFailure $At" in functions, "timeout must use the existing post-rename abort"
    for call, stage in (("$h = Get-HealthOnce", "accept-health"),
                        ("$js = Invoke-WebRequest", "accept-fetch")):
        index = acceptance.index(call)
        checkpoint = f"Assert-SwapWithinBudget '{stage}'"
        assert acceptance.rfind(checkpoint, 0, index) >= 0
        assert index < acceptance.index(checkpoint, index) < acceptance.index("Enable-ScheduledTask -TaskPath")
    assert acceptance.index("Assert-SwapWithinBudget 'accept-before-enable'") < acceptance.index("Enable-ScheduledTask -TaskPath")
    after_enable = acceptance[acceptance.index("Enable-ScheduledTask -TaskPath"):]
    assert "Assert-SwapWithinBudget" not in after_enable, "do not issue a post-rename rollback after returning guard"


def _shell():
    shell = shutil.which("powershell.exe" if os.name == "nt" else "pwsh")
    if not shell:
        pytest.skip("PowerShell unavailable; source extraction asserted separately")
    return shell


def _write_ascii(path, source):
    path.write_bytes(source.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))


def _run(path, *args, cwd):
    command = [_shell(), "-NoProfile", "-NonInteractive"]
    if os.name == "nt":
        command += ["-ExecutionPolicy", "Bypass"]  # current test process only
    return subprocess.run([*command, "-File", str(path), *map(str, args)],
                          cwd=cwd, capture_output=True, text=True, timeout=30)


def _fixture(root, case):
    (root / "FENVER-REHEARSAL-ONLY").write_text("fixture", encoding="ascii")
    (root / "data").mkdir()
    (root / "snapshot").mkdir()
    (root / "snapshot" / "tasks.json").write_bytes(b'{"tasks":{"fixture":"unchanged"}}')
    old_live = case.startswith(("pre-", "rollback-"))
    for directory, old in (("live", old_live), ("backup", True)):
        p = root / directory
        p.mkdir()
        p.joinpath("run_backend.exe").write_text("OLD-EXE-FIXTURE" if old else "NEW-EXE-FIXTURE", encoding="ascii")
        p.joinpath("build.txt").write_text("old-fixture" if old or case == "wrong-build" else "new-fixture", encoding="ascii")
        wrong_rollback = directory == "live" and case == "rollback-wrong-marker"
        p.joinpath("app.js").write_text("old marker" if not wrong_rollback and (old or case == "wrong-marker") else "NEW-FIXTURE-ONLY", encoding="ascii")
    return _digests(root)


def _digests(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for name in ("live", "backup", "snapshot")
            for p in (root / name).iterdir() if p.is_file()}


CASES = (
    ("pre-running", "moved=no watchdog=re-enabled package=intact-no-restart-needed", 17, ["enable-mock"], True),
    ("pre-stopped", "moved=no watchdog=re-enabled package=old-package-restarted", 17, ["start-old-mock", "enable-mock"], True),
    ("wrong-build", "ABORT stage=health-build moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("wrong-marker", "ABORT stage=accept-marker moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("timeout-before-health", "ABORT stage=accept-health moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("timeout-health", "ABORT stage=accept-health moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("timeout-fetch", "ABORT stage=accept-fetch moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("rollback-timeout-fetch", "ABORT stage=accept-fetch moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("timeout-disabled", "SWAP-MARKER cleared-after-verified-enable", 0, ["enable-mock"], False),
    ("accepted", "SWAP-MARKER cleared-after-verified-enable", 0, ["enable-mock"], False),
    ("rollback-accepted", "SWAP-MARKER cleared-after-verified-enable", 0, ["enable-mock"], False),
    ("rollback-wrong-marker", "ABORT stage=accept-marker-rollback moved=yes watchdog=left-disabled-by-design", 17, [], True),
    ("readback-false", "SWAP-MARKER-RETAINED reason=enable-unproven", 0, ["enable-mock"], True),
    ("readback-throws", "SWAP-MARKER-RETAINED reason=enable-unproven", 0, ["enable-mock"], True),
    ("readback-missing", "SWAP-MARKER-RETAINED reason=enable-unproven", 0, ["enable-mock"], True),
    ("owner-changed", "SWAP-MARKER-RETAINED reason=clear-unproven", 0, ["enable-mock"], True),
)


@pytest.mark.parametrize("case,token,rc,events,retained", CASES)
def test_disposable_phase_rehearsal(tmp_path, case, token, rc, events, retained):
    _shell()
    before = _fixture(tmp_path, case)
    probe = tmp_path / "phase-probe.ps1"
    _write_ascii(probe, _probe())
    result = _run(probe, "-ProjectRoot", tmp_path, "-Case", case, cwd=tmp_path)
    out = result.stdout
    assert result.returncode == rc, out + result.stderr
    assert token in out, out + result.stderr
    assert _digests(tmp_path) == before, "fixture package or snapshot overwritten"
    ledger = tmp_path / "events.log"
    assert (ledger.read_text().splitlines() if ledger.exists() else []) == events
    marker = tmp_path / "data" / "swap-in-progress.marker"
    assert marker.exists() == retained
    if retained:
        value = marker.read_text(encoding="ascii")
        if case == "owner-changed":
            assert value == "other-owner-fixture"
        else:
            assert value.startswith("pending-v1:")
    timed_out = case.startswith("timeout-") and case != "timeout-disabled" or case == "rollback-timeout-fetch"
    if timed_out:
        assert "TIMEOUT stage=" in out and "elapsed=301s budget=300s" in out
        assert "ACCEPT marker-lines=" not in out and "ENABLED state=" not in out
    if case.startswith("wrong-") or case == "rollback-wrong-marker" or timed_out:
        assert "ROLLBACK backup-package=" in out and str(tmp_path / "backup") in out
        assert "ROLLBACK-HOWTO 1)" in out and "ROLLBACK-HOWTO 6)" in out
        # Observe guardian's response to the actual reservation that survived
        # the failed acceptance, instead of supplying a synthetic marker.
        deploy = tmp_path / "deploy"
        deploy.mkdir()
        guardian = deploy / GUARDIAN.name
        shutil.copyfile(GUARDIAN, guardian)
        wrapper = tmp_path / "guardian-wrapper.ps1"
        _write_ascii(wrapper, _GUARD_WRAPPER)
        checked = _run(wrapper, "-Script", guardian, cwd=tmp_path)
        assert checked.returncode == 2, checked.stdout + checked.stderr
        assert "action=marker-unproven" in checked.stdout
        assert "TEST UNEXPECTED ENABLE" not in checked.stdout + checked.stderr
        assert marker.read_text(encoding="ascii") == value
        assert _digests(tmp_path) == before
    elif not case.startswith("pre-"):
        expected_build = "old-fixture" if case == "rollback-accepted" else "new-fixture"
        expected_marker = "ACCEPT marker-lines=0 mode=rollback" if case == "rollback-accepted" else "ACCEPT marker-lines=1 mode=forward"
        assert "HEALTH build=" + expected_build in out
        assert expected_marker in out
        assert out.index("HEALTH build=") < out.index("ACCEPT marker-lines=") < out.index("ENABLED state=")
