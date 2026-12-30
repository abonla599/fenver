#Requires -Version 5.1
# Offline regression only. Never imports/runs the harness or scheduler cmdlets.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$tokens = $null
$parseErrors = $null
$harness = Join-Path $PSScriptRoot 'rehearse-real-windows-lifecycle.ps1'
$ast = [System.Management.Automation.Language.Parser]::ParseFile($harness,[ref]$tokens,[ref]$parseErrors)
if ($parseErrors.Count) { throw 'Harness has parse errors.' }
foreach ($name in @('Get-ExecActionInfo','Find-GuardMatches','Get-OwnGuard')) {
    $nodes = @($ast.FindAll({
        param($node)
        $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -ceq $name
    }, $false))
    if ($nodes.Count -ne 1) { throw "Unexpected function definition count: $name" }
    . ([scriptblock]::Create($nodes[0].Extent.Text))
}
function Exec([string] $File,[string] $Arguments,[string] $Workdir='') {
    [pscustomobject]@{
        CimClass=[pscustomobject]@{CimClassName='MSFT_TaskExecAction'}
        Execute=$File; Arguments=$Arguments; WorkingDirectory=$Workdir
    }
}
function NonExec([string] $Class) { [pscustomobject]@{CimClass=[pscustomobject]@{CimClassName=$Class}} }
function FixtureTask([string]$Name,[object[]]$Actions) {
    [pscustomobject]@{TaskName=$Name;TaskPath='\';Actions=$Actions}
}
function Assert-Refused([scriptblock]$Case,[string]$Expected) {
    $refused = $false
    try { & $Case | Out-Null } catch {
        if ($_.Exception.Message -notlike "*$Expected*") { throw }
        $refused = $true
    }
    if (-not $refused) { throw "Expected refusal: $Expected" }
}
$Root = 'C:\fixture-root'
$TaskName = 'only-test-guard'
$ActionArg = '"C:\fixture-root\deploy\watchdog-hidden.vbs"'
$com = NonExec 'MSFT_TaskComHandlerAction'
$email = NonExec 'MSFT_TaskSendEmailAction'
$message = NonExec 'MSFT_TaskShowMessageAction'
$ordinary = Exec 'powershell.exe' '-NoProfile'
$guardAction = Exec 'wscript.exe' $ActionArg $Root
$otherScript = Exec 'wscript.exe' '"C:\unrelated.vbs"'
$falseArg = Exec 'cmd.exe' '/c echo watchdog-hidden.vbs'
$knownNonExecTask = FixtureTask 'other' @($com,$email,$message)
$owned = FixtureTask $TaskName @($guardAction)
$crossAction = FixtureTask 'mixed-cross-action' @($com,$otherScript,$falseArg)
if (@(Find-GuardMatches @($knownNonExecTask,(FixtureTask 'regular' @($ordinary)))).Count -ne 0) { throw 'Known non-exec or unrelated exec action yielded false match.' }
$found = @(Find-GuardMatches @($knownNonExecTask,$owned,$crossAction))
if ($found.Count -ne 2 -or $found[0].TaskName -ne $TaskName -or $found[1].TaskName -ne 'mixed-cross-action') { throw 'Mixed task-level watchdog matches not preserved.' }
Assert-Refused { Find-GuardMatches @((FixtureTask 'unknown' @((NonExec 'MSFT_UnknownAction')))) } 'unknown scheduled task action class'
Assert-Refused { Find-GuardMatches @((FixtureTask 'missing-exec' @((NonExec 'MSFT_TaskExecAction')))) } 'metadata missing'
$missingArgument = NonExec 'MSFT_TaskExecAction'
$missingArgument | Add-Member -MemberType NoteProperty -Name Execute -Value 'wscript.exe'
Assert-Refused { Find-GuardMatches @((FixtureTask 'missing-argument' @($missingArgument))) } 'metadata missing'
Assert-Refused { Find-GuardMatches @((FixtureTask 'no-class' @([pscustomobject]@{Execute='wscript.exe';Arguments=$ActionArg}))) } 'unknown scheduled task action class'
Assert-Refused { Find-GuardMatches @([pscustomobject]@{TaskName='no-actions'}) } 'unreadable scheduled task action list'
Assert-Refused { Find-GuardMatches @((FixtureTask 'null-action' @($null))) } 'unreadable scheduled task action.'
$contradictory = NonExec 'MSFT_TaskComHandlerAction'
$contradictory | Add-Member -MemberType NoteProperty -Name Execute -Value 'wscript.exe'
Assert-Refused { Find-GuardMatches @((FixtureTask 'contradictory' @($contradictory))) } 'contradictory non-executable'
# Stub only the already tested enumeration result. No actual task operations.
$script:FixtureTasks=@($knownNonExecTask,$owned)
function Get-GuardMatches { Find-GuardMatches $script:FixtureTasks }
if ((Get-OwnGuard).TaskName -cne $TaskName) { throw 'Single exact fixture guard refused.' }
$script:FixtureTasks=@($owned,$crossAction)
Assert-Refused { Get-OwnGuard } 'no longer uniquely belongs'
$script:FixtureTasks=@((FixtureTask $TaskName @($guardAction,$com)))
Assert-Refused { Get-OwnGuard } 'no longer uniquely belongs'
$script:FixtureTasks=@((FixtureTask $TaskName @((Exec 'wscript.exe' $ActionArg 'C:\wrong'))))
Assert-Refused { Get-OwnGuard } 'identity changed'
$script:FixtureTasks=@((FixtureTask $TaskName @((Exec 'wscript.exe' '"C:\wrong\watchdog-hidden.vbs"' $Root))))
Assert-Refused { Get-OwnGuard } 'identity changed'
Write-Output 'OFFLINE-GUARD-ACTION-REGRESSION-PASS (no real Scheduler or lifecycle exercised)'
