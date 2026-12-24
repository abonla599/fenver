#Requires -Version 5.1
# Offline actual process regression. Imports only the bounded child helper,
# never runs the lifecycle harness or invokes Scheduler/production commands.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'rehearse-real-windows-lifecycle.ps1'),[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw 'Harness parse errors.' }
$functions=@($ast.FindAll({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -ceq 'Invoke-BoundedSwapChild'},$false))
if ($functions.Count -ne 1) { throw 'Missing unique child helper.' }
. ([scriptblock]::Create($functions[0].Extent.Text))
function Note([string]$Message) { Write-Host $Message }
$root=Join-Path ([IO.Path]::GetTempPath()) ("fenver-exit-helper-"+[Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null
try {
    $exe=[System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
    foreach($wanted in @(0,19)) {
        $payload="Start-Sleep -Milliseconds 350; [Console]::WriteLine('stdout-fixture'); [Console]::Error.WriteLine('stderr-fixture'); exit $wanted"
        $encoded=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($payload))
        $argsLine="-NoProfile -NonInteractive -EncodedCommand $encoded"
        $stdout=Join-Path $root "child-$wanted.out"
        $stderr=Join-Path $root "child-$wanted.err"
        $actual=Invoke-BoundedSwapChild $exe $argsLine $stdout $stderr 10 "fixture-$wanted"
        if ($actual -isnot [int] -or $actual -ne $wanted) { throw "Actual child exit $wanted not proven." }
        if ((Get-Content -LiteralPath $stdout -Raw) -notmatch 'stdout-fixture' -or
            (Get-Content -LiteralPath $stderr -Raw) -notmatch 'stderr-fixture') { throw 'Redirected diagnostic streams missing.' }
    }
    $encoded=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes("Start-Sleep -Seconds 15; exit 0"))
    $timedOut=$false
    try {
        Invoke-BoundedSwapChild $exe "-NoProfile -NonInteractive -EncodedCommand $encoded" (Join-Path $root 'timeout.out') (Join-Path $root 'timeout.err') 1 'fixture-timeout' | Out-Null
    } catch {
        if ($_.Exception.Message -notlike '*Swap parent process timed out*') { throw }
        $timedOut=$true
    }
    if (-not $timedOut) { throw 'Bounded child timeout not enforced.' }
    Write-Output 'OFFLINE-CHILD-EXIT-REGRESSION-PASS (actual child 0/19 and timeout, no Scheduler or swap)'
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}
