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
function Make-Health([string]$Top='ok',[string]$Check='ok',[int]$Count=6,[string]$Build='v0.43.0') {
    $checks=[ordered]@{}
    for($i=0;$i -lt $Count;$i++){ $checks["c$i"]=[pscustomobject]@{status=$Check; detail='DO-NOT-LOG-DETAIL'} }
    [pscustomobject]@{build=$Build;status=$Top;checks=[pscustomobject]$checks}
}
function Assert-Refused([object]$Health) {
    $failed=$false
    try { Assert-HealthChecks $Health 'v0.43.0' } catch { $failed=$true }
    if(-not $failed){throw 'Bad health unexpectedly passed'}
}
Assert-HealthChecks (Make-Health) 'v0.43.0'
Assert-Refused (Make-Health 'broken')
Assert-Refused (Make-Health 'degraded')
Assert-Refused (Make-Health 'ok' 'broken')
Assert-Refused (Make-Health 'ok' 'not_configured')
Assert-Refused (Make-Health 'ok' 'ok' 5)
Assert-Refused (Make-Health 'ok' 'ok' 6 'v0.42.0')
Assert-Refused ([pscustomobject]@{status='ok';build='v0.43.0'})
if ($script:Notes -match 'DO-NOT-LOG-DETAIL') { throw 'Private health detail logged' }
Write-Output 'OFFLINE-HEALTH-GATE-REGRESSION-PASS'
