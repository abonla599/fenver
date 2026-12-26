#Requires -Version 5.1
# Pure offline health verdict regression; never executes the harness or HTTP.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'rehearse-real-windows-lifecycle.ps1'),[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw 'Harness parse errors' }
$functions=@($ast.FindAll({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -ceq 'Assert-HealthChecks'},$false))
if ($functions.Count -ne 1) { throw 'Missing unique verdict function' }
. ([scriptblock]::Create($functions[0].Extent.Text))
$script:Notes=@()
function Note([string]$Message) { $script:Notes+= $Message }
function Make-Health([string]$Top='ok',[string]$Check='ok',[int]$Count=6,[string]$Build='v0.44.0') {
    $checks=[ordered]@{}
    for($i=0;$i -lt $Count;$i++){ $checks["c$i"]=[pscustomobject]@{status=$Check; detail='DO-NOT-LOG-DETAIL'} }
    [pscustomobject]@{build=$Build;status=$Top;checks=[pscustomobject]$checks}
}
function Assert-Refused([object]$Health) {
    $failed=$false
    try { Assert-HealthChecks $Health 'v0.44.0' } catch { $failed=$true }
    if(-not $failed){throw 'Bad health unexpectedly passed'}
}
Assert-HealthChecks (Make-Health) 'v0.44.0'
Assert-Refused (Make-Health 'broken')
Assert-Refused (Make-Health 'degraded')
Assert-Refused (Make-Health 'ok' 'broken')
Assert-Refused (Make-Health 'ok' 'not_configured')
Assert-Refused (Make-Health 'ok' 'ok' 5)
Assert-Refused (Make-Health 'ok' 'ok' 6 'v0.43.0')
Assert-Refused ([pscustomobject]@{status='ok';build='v0.44.0'})
if ($script:Notes -match 'DO-NOT-LOG-DETAIL') { throw 'Private health detail logged' }
Write-Output 'OFFLINE-HEALTH-GATE-REGRESSION-PASS'

# Pure scheduler metadata regression. No scheduler or process is touched.
foreach ($name in @('Test-QuietPeriodicWindow','Test-PeriodicCompletion')) {
    $found=@($ast.FindAll({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -ceq $name},$false))
    if ($found.Count -ne 1) { throw "Missing unique scheduler predicate: $name" }
    . ([scriptblock]::Create($found[0].Extent.Text))
}
$now=[DateTime]'2026-12-26T09:32:30'
function Make-Guard([string]$State='Ready',[bool]$Enabled=$true) {
    [pscustomobject]@{State=$State;Settings=[pscustomobject]@{Enabled=$Enabled}}
}
function Make-Info([int]$LastOffset,[int]$NextOffset,[int]$Result=0) {
    [pscustomobject]@{LastRunTime=$now.AddSeconds($LastOffset);NextRunTime=$now.AddSeconds($NextOffset);LastTaskResult=$Result}
}
$guard=Make-Guard
$before=Make-Info -30 30
if (-not (Test-QuietPeriodicWindow $guard $before $now)) { throw 'Healthy quiet window rejected' }
if (Test-QuietPeriodicWindow $guard (Make-Info 2 30) $now) { throw 'Future last-run accepted' }
if (Test-QuietPeriodicWindow $guard (Make-Info -30 3) $now) { throw 'Near trigger accepted' }
if (Test-QuietPeriodicWindow $guard (Make-Info -20 -10) $now) { throw 'Expired trigger accepted' }
if (Test-QuietPeriodicWindow (Make-Guard 'Running') $before $now) { throw 'Running guard accepted' }
if (Test-QuietPeriodicWindow (Make-Guard 'Ready' $false) $before $now) { throw 'Disabled guard accepted' }
if (Test-QuietPeriodicWindow $guard (Make-Info -30 30 1) $now) { throw 'Failed task accepted' }
$stopped=$now.AddSeconds(-10)
if (-not (Test-PeriodicCompletion $guard $before (Make-Info -5 55) $stopped $now)) { throw 'Valid periodic completion rejected' }
if (Test-PeriodicCompletion $guard $before (Make-Info -30 30) $stopped $now) { throw 'Stale result accepted' }
if (Test-PeriodicCompletion $guard $before (Make-Info -15 45) $stopped $now) { throw 'Pre-stop result accepted' }
if (Test-PeriodicCompletion $guard $before (Make-Info 2 62) $stopped $now) { throw 'Future result accepted' }
if (Test-PeriodicCompletion $guard $before (Make-Info -5 55 1) $stopped $now) { throw 'Failed result accepted' }
if (Test-PeriodicCompletion (Make-Guard 'Running') $before (Make-Info -5 55) $stopped $now) { throw 'Running result accepted' }
if (Test-PeriodicCompletion (Make-Guard 'Ready' $false) $before (Make-Info -5 55) $stopped $now) { throw 'Disabled result accepted' }
Write-Output 'OFFLINE-SCHEDULER-WINDOW-REGRESSION-PASS'
