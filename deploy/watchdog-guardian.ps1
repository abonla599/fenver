#Requires -Version 5.1
<#
==============================================================================
watchdog-guardian.ps1 - re-enable the crash guard when a swap died holding it down
==============================================================================

WHY THIS FILE EXISTS (2026-11-28)

deploy\swap-package.ps1 disables the scheduled task for the crash guard before it
stops the backend, and re-enables it at step 8, AFTER the health and marker
acceptance. That ordering is correct and deliberate (a half-baked package must not
be "protected"), and step 8 DOES restore the guard on every path that reaches it.

The hole is the window between the disable (step 3) and step 8:

  - 2026-11-13: the equivalent path hung and the guard stayed Disabled for 16 hours.
    Nothing else was watching, because the thing that watches IS the guard.
  - 2026-11-27: the v0.40.1 swap hung at Start-Process (no output redirection). The
    guard stayed Disabled and the operator re-enabled it by hand.

A disabled task cannot notice that it is disabled. Until a rehearsed phase-aware
recovery protocol can prove which package is safe, the guardian is a diagnostic
monitor: it never enables a disabled watchdog itself. The swap owner still
restores the old package on its pre-rename failure path, or enables the new
package after acceptance.

A versioned reservation is created before Disable and retained until verified
acceptance and enabled read-back. A legacy timestamp, a stale reservation, an
unreadable marker or an absent marker cannot prove package acceptance. Leave
the guard untouched and report explicit recovery status. This deliberately
trades unsafe automatic restoration for manual recovery in an ambiguous state.
See docs/guardian-recovery-design.md before claiming P0 acceptance.

USAGE

  powershell -NoProfile -ExecutionPolicy Bypass -File deploy\watchdog-guardian.ps1
  ...  -DryRun      # report what it would do, change nothing

Exit codes: 0 guard already enabled or waiting on fresh legacy marker;
2 state unproven, manual recovery required.
#>
param(
    [string] $TaskName = "",
    [int]    $StaleMinutes = 15,
    [switch] $DryRun
)

$ErrorActionPreference = 'Continue'
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$MarkerPath  = Join-Path $ProjectRoot 'data\swap-in-progress.marker'
$LogPath     = Join-Path $ProjectRoot 'logs\watchdog-guardian.log'

function Write-Log([string] $Level, [string] $Message) {
    $line = '[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $Level.PadRight(7) + ' ' + $Message
    if ($DryRun) { Write-Output $line; return }
    try {
        $dir = Split-Path -Parent $LogPath
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
        Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
    } catch { }
    Write-Output $line
}

# Located by ACTION (wscript.exe + watchdog-hidden.vbs), NOT by name: the name can be
# renamed or localized, while the action IS the identity. Same rule and same reason as
# swap-package.ps1 step 1 - two files, one lookup shape.
function Find-GuardTask {
    if ($TaskName) {
        return @(Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)
    }
    return @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object {
        $_.Actions.Execute -eq 'wscript.exe' -and $_.Actions.Arguments -like '*watchdog-hidden.vbs*'
    })
}

# Enabled lives on the Settings association, NOT on the task object: reading the bare
# $task.Enabled answers $null silently for every task on this box. That is why the
# fail-closed default here is "unreadable -> do NOT touch it", not "not enabled ->
# enable it": guessing in that direction would start a guard for an unknown identity.
function Get-GuardEnabled([object] $Task) {
    try {
        $fresh = Get-ScheduledTask -TaskPath $Task.TaskPath -TaskName $Task.TaskName -ErrorAction Stop
        $enabled = $fresh.Settings.Enabled
        if ($null -eq $enabled) { return @{ Ok = $false; Enabled = $null; Why = 'settings-enabled-absent' } }
        return @{ Ok = $true; Enabled = [bool] $enabled; Why = 'ok' }
    } catch {
        return @{ Ok = $false; Enabled = $null; Why = ('read-threw:' + $_.Exception.Message) }
    }
}

function Get-MarkerAgeMinutes {
    # Distinguish a missing file from an inaccessible marker. A read error does
    # not authorize re-enabling the guard.
    try {
        $null = Get-Item -LiteralPath $MarkerPath -ErrorAction Stop
    } catch [System.Management.Automation.ItemNotFoundException] {
        return $null
    } catch {
        return -1.0
    }
    try {
        $raw = (Get-Content -LiteralPath $MarkerPath -Raw -ErrorAction Stop).Trim()
        $epoch = 0L
        if (-not [long]::TryParse($raw, [ref] $epoch)) { return -1.0 }
        $written = [DateTimeOffset]::FromUnixTimeSeconds($epoch)
        return ([DateTimeOffset]::UtcNow - $written).TotalMinutes
    } catch {
        return -1.0
    }
}

$tasks = @(Find-GuardTask)
if ($tasks.Count -eq 0) {
    Write-Log 'ERROR' 'GUARDIAN-RESULT readable=no guard=not-found - no task matches the guard action; nothing to protect'
    exit 2
}
if ($tasks.Count -gt 1) {
    Write-Log 'WARN' ('GUARDIAN-RESULT readable=yes guard=ambiguous count=' + $tasks.Count + ' - more than one task matches the guard action; refusing to pick one')
    exit 2
}
$task = $tasks[0]

$state = Get-GuardEnabled $task
if (-not $state.Ok) {
    Write-Log 'ERROR' ('GUARDIAN-RESULT readable=no guard=unknown why=' + $state.Why + ' - cannot prove the switch, so it is not touched')
    exit 2
}

if ($state.Enabled) {
    Write-Log 'INFO' 'GUARDIAN-RESULT readable=yes guard=up action=none - already enabled'
    exit 0
}

$age = Get-MarkerAgeMinutes
if ($null -ne $age -and $age -lt 0) {
    Write-Log 'ERROR' 'GUARDIAN-RESULT readable=no guard=down action=marker-unproven - marker unreadable, invalid or future-dated; guard not touched'
    exit 2
}
if ($null -ne $age -and $age -lt $StaleMinutes) {
    Write-Log 'INFO' ('GUARDIAN-RESULT readable=yes guard=down action=wait marker-age-min=' + [math]::Round($age, 1) + ' - a swap is in progress, staying out')
    exit 0
}

$markerNote = 'absent'
if ($null -ne $age) {
    $markerNote = 'stale:' + [math]::Round($age, 1)
}
Write-Log 'ERROR' ('GUARDIAN-RESULT readable=yes guard=down action=manual-recovery marker=' + $markerNote + ' - package acceptance unproven; guard not touched')
exit 2
