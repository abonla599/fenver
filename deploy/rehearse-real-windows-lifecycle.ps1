#Requires -Version 5.1
# Test-only: real package moves and Windows Task Scheduler on a disposable GitHub VM.
# Never run on a developer/production machine. No deployment, tag, tunnel, or secrets.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string] $OldPackage,
    [Parameter(Mandatory=$true)][string] $NewPackage,
    [string] $OldVersion = 'v0.45.1',
    [string] $NewVersion = 'v0.46.0',
    [Parameter(Mandatory=$true)][string] $EvidenceDir
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or
    $env:RUNNER_OS -cne 'Windows' -or -not $env:RUNNER_TEMP -or
    $env:GITHUB_EVENT_NAME -cne 'push' -or
    $env:GITHUB_REPOSITORY -cne 'abonla599/fenver' -or
    $env:GITHUB_REF -cne 'refs/heads/dev/v046-release-rehearsals-20261230' -or
    -not $env:GITHUB_RUN_ID -or -not $env:ImageOS -or $env:ImageOS -ne 'win22') {
    throw 'REFUSED: only the designated push-triggered GitHub-hosted windows-2022 rehearsal job may run this harness.'
}
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'REFUSED: administrator required on ephemeral runner.' }
if ($OldVersion -cne 'v0.45.1' -or $NewVersion -cne 'v0.46.0') { throw 'REFUSED: unexpected version pair.' }
# The workflow and the harness independently refuse source identity drift.
if ($env:OLD_COMMIT -cne 'b689d3f00b359449c2bc2754ab48540125a498e1' -or
    $env:OLD_TREE -cne 'fd8bbf2c250a9c568d6bad6f715a45ac328edcdd' -or
    $env:NEW_COMMIT -cne '1dbc79cb74a9f661f0071feebf0d47b56712d736' -or
    $env:NEW_TREE -cne '316713299d7b9e935014a02a21f9fde6678f3176') {
    throw 'REFUSED: source identity differs from exact reviewed rehearsal pair.'
}
# Refuse configured service credentials without reading/printing values.
$secretNames = @(Get-ChildItem Env: | Where-Object {
    $_.Name -match '(?i)(API_KEY|API_TOKEN|AUTH_TOKEN|APP_SECRET|ADMIN_PASSWORD|SMTP_PASSWORD|CLOUDFLARE|TUNNEL_TOKEN|GITHUB_TOKEN|GH_TOKEN|OPENAI_API|DEEPSEEK_API)' -and $_.Value
})
if ($secretNames.Count) { throw 'REFUSED: credential-like environment is populated.' }
$overrides = @(Get-ChildItem Env: | Where-Object {
    $_.Name -match '(?i)^(DATA_ROOT|.*_DB_PATH|UPLOAD_DIR|FEEDBACK_FILE|USER_FEEDBACK_FILE|PREFERENCE_FILE|AUDIT_LOG_PATH|SECURITY_LOG_PATH|BACKEND_LOG_PATH|CHROMA_DB_PATH|RELEASE_MANIFEST_PATH|APK_CACHE_DIR)$' -and $_.Value
})
if ($overrides.Count) { throw 'REFUSED: preexisting runtime storage override.' }

function Assert-NoReparse([string] $Path) {
    $cursor = [IO.Path]::GetFullPath($Path)
    while ($cursor) {
        if (Test-Path -LiteralPath $cursor) {
            $item = Get-Item -LiteralPath $cursor -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'REFUSED: path contains a reparse point.' }
        }
        $parent = [IO.Path]::GetDirectoryName($cursor)
        if ($parent -eq $cursor) { break }
        $cursor = $parent
    }
}
$TempRoot = [IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\')
Assert-NoReparse $TempRoot
if (-not (Test-Path -LiteralPath $TempRoot -PathType Container) -or $TempRoot -notmatch '^[A-Za-z]:\\') {
    throw 'REFUSED: RUNNER_TEMP must be a real local directory.'
}
function Assert-TempChild([string] $Path) {
    if (-not [IO.Path]::IsPathRooted($Path)) { throw 'REFUSED: absolute path required.' }
    $full = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    if (-not $full.StartsWith($TempRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'REFUSED: path outside RUNNER_TEMP.' }
    Assert-NoReparse $full
    return $full
}
$OldPackage = Assert-TempChild $OldPackage
$NewPackage = Assert-TempChild $NewPackage
$EvidenceDir = Assert-TempChild $EvidenceDir
$paths = @($OldPackage, $NewPackage, $EvidenceDir)
foreach ($a in $paths) {
    foreach ($b in $paths) {
        if ($a -cne $b -and ($a.Equals($b,[StringComparison]::OrdinalIgnoreCase) -or
            $a.StartsWith($b+'\',[StringComparison]::OrdinalIgnoreCase))) { throw 'REFUSED: overlapping directories.' }
    }
}
if ($OldPackage -eq $NewPackage -or $OldPackage -eq $EvidenceDir -or $NewPackage -eq $EvidenceDir) { throw 'REFUSED: overlapping directories.' }
if ((Test-Path -LiteralPath $EvidenceDir) -and ((-not (Test-Path -LiteralPath $EvidenceDir -PathType Container)) -or @(Get-ChildItem -LiteralPath $EvidenceDir -Force).Count)) {
    throw 'REFUSED: evidence directory must be empty.'
}
# Only the new source has the 0.46 release marker. It is used solely for
# the native bidirectional swap gate. Pin the full bytes too.
$OldJsHash = 'b1f620f6467d519acd277953dccf19abfa7eb86f03815423920c45b5944e80c7'
$NewJsHash = '925f44a6d1c974232131d0396fa9fc026da688241401ae1144b20d14f2a48f39'
$BuildRoot = Assert-TempChild $env:FENVER_REHEARSAL_ROOT
$Scanner = Assert-TempChild (Join-Path $BuildRoot 'inventory.py')
$proof = Get-Content -LiteralPath (Assert-TempChild (Join-Path $BuildRoot 'provenance.json')) -Raw | ConvertFrom-Json
if ($proof.workflow_commit -cne $env:GITHUB_SHA -or $proof.packages.Count -ne 2 -or
    $proof.old_release_tag -cne $OldVersion -or $proof.new_rehearsal_version -cne $NewVersion) {
    throw 'REFUSED: wrong build provenance.'
}
function Assert-Inventory([string] $Path,[bool] $IsNew) {
    Assert-NoReparse $Path
    $record = $proof.packages[[int]$IsNew]
    $side = if ($IsNew) { 'new' } else { 'old' }
    $expected = if ($IsNew) { $NewJsHash } else { $OldJsHash }
    $prefix = $side.ToUpperInvariant()
    if ($record.side -cne $side -or $record.source_commit -cne [Environment]::GetEnvironmentVariable($prefix + '_COMMIT') -or
        $record.source_tree -cne [Environment]::GetEnvironmentVariable($prefix + '_TREE') -or
        $record.source_frontend_sha256 -cne $expected -or $record.frontend_sha256 -cne $expected -or
        (Get-FileHash -LiteralPath $Scanner -Algorithm SHA256).Hash -cne $env:REHEARSAL_SCANNER_SHA256) {
        throw 'REFUSED: wrong inventory provenance.'
    }
    $result = & python.exe -I $Scanner $Path
    if ($LASTEXITCODE -ne 0) { throw 'REFUSED: inventory failed.' }
    $actual = $result | ConvertFrom-Json
    if ($actual.sha256 -cne $record.package_tree_inventory_sha256 -or
        $actual.files -ne $record.package_tree_files -or $actual.bytes -ne $record.package_tree_bytes) {
        throw "REFUSED: full package mismatch ($side)."
    }
}
$Marker = 'release-marker-v0.46.0'
function Assert-Package([string] $Path,[string] $Version,[bool] $HasMarker) {
    foreach ($name in @('run_backend.exe','_internal\version.txt','_internal\app\web\static\app.js')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Path $name) -PathType Leaf)) { throw "REFUSED: missing package entry $name" }
    }
    # Real onedir package; do not accept a symlink, embedded runtime assets, or tunnel executable.
    $items = @(Get-ChildItem -LiteralPath $Path -Recurse -Force)
    if (@($items | Where-Object {
        ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $_.Name -in @('.env','cloudflared.exe','users.json','providers.json','tasks.json','approvals.json')
    }).Count) { throw 'REFUSED: package contains runtime file or reparse point.' }
    foreach ($name in @('data','chroma_db')) {
        if (Test-Path -LiteralPath (Join-Path $Path $name)) { throw 'REFUSED: packaged runtime directory.' }
    }
    if ((Get-Content -LiteralPath (Join-Path $Path '_internal\version.txt') -Raw).Trim() -cne $Version) { throw 'REFUSED: wrong baked version.' }
    Assert-Inventory $Path $HasMarker
    $expected = if ($HasMarker) { $NewJsHash } else { $OldJsHash }
    if ((Get-FileHash -LiteralPath (Join-Path $Path '_internal\app\web\static\app.js') -Algorithm SHA256).Hash -ne $expected) {
        throw 'REFUSED: packaged frontend digest mismatch.'
    }
    if (([IO.File]::ReadAllText((Join-Path $Path '_internal\app\web\static\app.js')).Contains($Marker)) -ne $HasMarker) {
        throw 'REFUSED: package marker is not discriminating.'
    }
}
Assert-Package $OldPackage $OldVersion $false
Assert-Package $NewPackage $NewVersion $true
# Task Scheduler may return COM handler, email, or message actions as well as
# exec actions. StrictMode cannot read .Execute on a COM handler. Recognize
# only the documented non-exec CIM types and refuse absent/unknown metadata.
function Get-ExecActionInfo([object] $Action) {
    if ($null -eq $Action) { throw 'REFUSED: unreadable scheduled task action.' }
    $class = $null
    if ($Action -is [Microsoft.Management.Infrastructure.CimInstance]) {
        $class = $Action.CimClass.CimClassName
    } elseif ($Action.PSObject.Properties['CimClass'] -and $Action.CimClass -and
              $Action.CimClass.PSObject.Properties['CimClassName']) {
        $class = $Action.CimClass.CimClassName
    }
    if ($class -in @('MSFT_TaskComHandlerAction','MSFT_TaskSendEmailAction','MSFT_TaskShowMessageAction')) {
        # A known non-exec action cannot start a wscript.exe command. If its
        # shape contradicts its class, however, don't treat that as proof.
        if ($Action.PSObject.Properties['Execute'] -and $Action.Execute) {
            throw 'REFUSED: contradictory non-executable scheduled task action.'
        }
        return
    }
    if ($class -ne 'MSFT_TaskExecAction') { throw 'REFUSED: unknown scheduled task action class.' }
    $executeProperty = $Action.PSObject.Properties['Execute']
    $argumentsProperty = $Action.PSObject.Properties['Arguments']
    if (-not $executeProperty -or -not $argumentsProperty -or
        [string]::IsNullOrWhiteSpace([string]$executeProperty.Value)) {
        throw 'REFUSED: executable scheduled task action metadata missing.'
    }
    $workdirProperty = $Action.PSObject.Properties['WorkingDirectory']
    return [pscustomobject]@{
        Execute = [string]$executeProperty.Value
        Arguments = [string]$argumentsProperty.Value
        WorkingDirectory = if ($workdirProperty) { [string]$workdirProperty.Value } else { $null }
    }
}
function Find-GuardMatches([object[]] $Tasks) {
    foreach ($task in $Tasks) {
        if ($null -eq $task -or -not $task.PSObject.Properties['Actions'] -or
            $null -eq $task.Actions -or @($task.Actions).Count -eq 0) {
            throw 'REFUSED: unreadable scheduled task action list.'
        }
        $hasWscript = $false
        $hasWatchdogArgument = $false
        foreach ($action in @($task.Actions)) {
            $info = Get-ExecActionInfo $action
            if ($null -eq $info) { continue }
            if ($info.Execute -eq 'wscript.exe') { $hasWscript = $true }
            if ($info.Arguments -like '*watchdog-hidden.vbs*') { $hasWatchdogArgument = $true }
        }
        # Match the production swap script's *task-level* aggregate predicate.
        # Its two matches may come from different exec actions, so preflight
        # must conservatively refuse that task too. Own-guard proof below
        # permits exactly one executable action with the exact wrapper path.
        if ($hasWscript -and $hasWatchdogArgument) { $task }
    }
}
function Get-GuardMatches {
    Find-GuardMatches @(Get-ScheduledTask -ErrorAction Stop)
}
if (@(Get-GuardMatches).Count -ne 0) { throw 'REFUSED: existing watchdog task.' }
function Get-Listeners { @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object { $_.LocalPort -eq 8000 }) }
if (@(Get-Listeners).Count) { throw 'REFUSED: port 8000 already occupied.' }
if (@(Get-CimInstance Win32_Process -Filter "Name='run_backend.exe'" -ErrorAction Stop).Count) { throw 'REFUSED: existing backend process.' }
if ((Get-Service Schedule).Status -ne 'Running' -or (Get-Service MpsSvc).Status -ne 'Running' -or
    @(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { -not $_.Enabled }).Count) {
    throw 'REFUSED: Scheduler/firewall must be active.'
}

$nonce = [Guid]::NewGuid().ToString('N')
$Root = Join-Path $TempRoot "fenver-lifecycle-$nonce"
$TaskName = "FenverRehearsalGuard-$nonce"
$FirewallName = "FenverRehearsalEgress-$nonce"
$Live = Join-Path $Root 'dist\run_backend'
$LiveExe = Join-Path $Live 'run_backend.exe'
$Data = Join-Path $Root 'data'
$Wrapper = Join-Path $Root 'deploy\watchdog-hidden.vbs'
$ActionArg = '"' + $Wrapper + '"'
$Utf8 = New-Object Text.UTF8Encoding($false)
$TaskRegistered = $false
$FirewallRegistered = $false
$Succeeded = $false
$FixtureProcess = $null
$FixturePort = 0
$FixtureBoots = @{}
New-Item -ItemType Directory -Path $EvidenceDir -Force | Out-Null
New-Item -ItemType Directory -Path $Root | Out-Null
function Note([string] $Message) {
    $line = "$(Get-Date -Format o) $Message"
    Write-Host $line
    Add-Content -LiteralPath (Join-Path $EvidenceDir 'lifecycle.log') -Value $line -Encoding UTF8
}
function Copy-Package([string] $Source,[string] $Destination) {
    if (Test-Path -LiteralPath $Destination) { throw 'Refusing existing package target.' }
    New-Item -ItemType Directory -Path $Destination -Force | Out-Null
    & robocopy.exe $Source $Destination /E /R:1 /W:1 /XJ /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Package copy failed ($LASTEXITCODE)." }
}
function Get-OwnGuard {
    $matches = @(Get-GuardMatches)
    if ($matches.Count -ne 1 -or $matches[0].TaskName -cne $TaskName -or
        $matches[0].TaskPath -ne '\' -or @($matches[0].Actions).Count -ne 1) {
        throw 'REFUSED: watchdog action no longer uniquely belongs to this rehearsal.'
    }
    $info = Get-ExecActionInfo (@($matches[0].Actions)[0])
    if ($null -eq $info -or $info.Execute -cne 'wscript.exe' -or
        $info.Arguments -cne $ActionArg -or $info.WorkingDirectory -cne $Root) {
        throw 'REFUSED: watchdog executable action identity changed.'
    }
    return $matches[0]
}
function Get-OwnProcesses {
    $all = @(Get-CimInstance Win32_Process -Filter "Name='run_backend.exe'" -ErrorAction Stop)
    if (@($all | Where-Object { $_.ExecutablePath -ne $LiveExe }).Count) { throw 'REFUSED: unrelated or unreadable backend process.' }
    return $all
}
function Assert-HealthChecks([object] $Health,[string] $Version) {
    if ($null -eq $Health -or -not $Health.PSObject.Properties['build'] -or
        -not $Health.PSObject.Properties['status'] -or -not $Health.PSObject.Properties['checks']) {
        throw 'Malformed real backend health response.'
    }
    $checks = @($Health.checks.PSObject.Properties)
    $states = @($checks | ForEach-Object {
        if ($null -eq $_.Value -or -not $_.Value.PSObject.Properties['status']) { 'missing' }
        elseif ($_.Value.status -in @('ok','broken','degraded','not_configured')) { [string]$_.Value.status }
        else { 'unknown' }
    })
    # Normalize fixed ordered check states; never log health details.
    $summary = @()
    for ($i=0; $i -lt $checks.Count; $i++) { $summary += ("check-{0}={1}" -f ($i+1),$states[$i]) }
    Note ("HEALTH-CHECKS " + ($summary -join ' '))
    if ($Health.build -cne $Version -or $Health.status -cne 'ok' -or $checks.Count -ne 6 -or
        @($states | Where-Object { $_ -cne 'ok' }).Count) {
        throw 'Real backend selfcheck is not fully OK; stopping rehearsal.'
    }
}
function Get-FixtureListener {
    if ($null -eq $script:FixtureProcess -or $script:FixtureProcess.HasExited -or $script:FixturePort -lt 1) {
        throw 'Synthetic upstream process unavailable.'
    }
    $listeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object { $_.LocalPort -eq $script:FixturePort })
    if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or
        $listeners[0].OwningProcess -ne $script:FixtureProcess.Id) {
        throw 'Synthetic upstream listener is not exact owned loopback.'
    }
}
function Wait-Health([string] $Version,[bool] $HasMarker,[int] $TimeoutSeconds=180) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        Get-FixtureListener
        $listeners = @(Get-Listeners)
        $own = @(Get-OwnProcesses)
        if ($listeners.Count) {
            if (@($listeners | Where-Object { $_.LocalAddress -ne '127.0.0.1' -or $_.OwningProcess -notin @($own | ForEach-Object { $_.ProcessId }) }).Count -or $listeners.Count -ne 1) {
                throw 'REFUSED: unexpected listener identity.'
            }
            $health = $null; $js = $null
            try {
                $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 8
                $js = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/app/app.js' -UseBasicParsing -TimeoutSec 8 -MaximumRedirection 0 -Headers @{'Accept-Encoding'='identity';'Cache-Control'='no-cache'}
            } catch { Start-Sleep -Seconds 1 }
            if ($null -ne $health) {
                Assert-HealthChecks $health $Version
                if ($null -eq $js) { Start-Sleep -Seconds 1; continue }
                if ($js.StatusCode -ne 200) { throw 'Unexpected frontend HTTP status.' }
                $sha = [Security.Cryptography.SHA256]::Create()
                try {
                    $bytes = $js.RawContentStream.ToArray()
                    $served = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','').ToLowerInvariant()
                } finally { $sha.Dispose() }
                $expected = if ($HasMarker) { $NewJsHash } else { $OldJsHash }
                if ($served -cne $expected) { throw "Unexpected served frontend digest: $served" }
                if ([Text.Encoding]::UTF8.GetString($bytes).Contains($Marker) -ne $HasMarker) { throw 'Unexpected served package marker.' }
                $still = @(Get-Listeners)
                if ($null -ne $js -and $still.Count -eq 1 -and $still[0].OwningProcess -eq $listeners[0].OwningProcess) {
                    $lock = Get-Content -LiteralPath (Join-Path $Root '.data-root.lock') -Raw | ConvertFrom-Json
                    if ([int]$lock.pid -ne $still[0].OwningProcess) { throw 'Isolated data-root lock does not bind listener PID.' }
                    $pidKey = [string]$still[0].OwningProcess
                    if (-not $script:FixtureBoots.ContainsKey($pidKey)) {
                        $script:FixtureBoots[$pidKey]=$true
                        $fixtureLines = Get-Content -LiteralPath (Join-Path $EvidenceDir 'embedding-fixture.log')
                        if (@($fixtureLines -match '^EMBEDDING-PROBE startup$').Count -lt $script:FixtureBoots.Count -or
                            @($fixtureLines -match '^EMBEDDING-PROBE dimension$').Count -lt $script:FixtureBoots.Count) {
                            throw 'Actual synthetic HTTP embedding probes not proven for every backend boot.'
                        }
                    }
                    Note "HEALTH version=$Version status=ok frontend-sha256=$served marker=$HasMarker listener-pid=$($still[0].OwningProcess) data-root-lock=verified synthetic-upstream-probes=verified"
                    return [int]$still[0].OwningProcess
                }
            }
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    throw "Real package health/marker acceptance timed out for $Version."
}
function Stop-OwnProcesses {
    # Check exact path again before stopping; no image-name kill, no other process affected.
    $deadline = (Get-Date).AddSeconds(30)
    do {
        $own = @(Get-OwnProcesses)
        if (-not $own.Count) { return }
        foreach ($p in $own) {
            $fresh = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ProcessId)" -ErrorAction Stop
            if ($fresh -and $fresh.ExecutablePath -eq $LiveExe -and $fresh.CreationDate -eq $p.CreationDate) {
                Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop
            }
        }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw 'Could not stop own backend.'
}
# Start-Process -PassThru with file redirection can return a Process whose
# ExitCode is null after exit on Windows PowerShell unless Handle is acquired
# while that exact process is alive (PowerShell issue #5421). Cache the native
# handle immediately, wait on that parent only, and require a numeric status.
function Invoke-BoundedSwapChild([string] $Exe,[string] $ArgumentLine,[string] $OutFile,[string] $ErrFile,[int] $Limit,[string] $Label) {
    if ($Limit -lt 1 -or $Limit -gt 600) { throw 'Invalid swap child wait limit.' }
    $options = @{
        FilePath=$Exe; ArgumentList=$ArgumentLine; PassThru=$true
        RedirectStandardOutput=$OutFile; RedirectStandardError=$ErrFile
    }
    # Linux is used only for the offline helper regression; the harness itself
    # is still gated to the exact disposable hosted Windows job.
    if ($env:OS -eq 'Windows_NT') { $options.WindowStyle='Hidden' }
    Note "SWAP-CHILD starting label=$Label timeout=$Limit"
    $child = Start-Process @options
    try {
        # Do not insert logging or other waits before accessing Handle.
        $nativeHandle = $child.Handle
        if ($null -eq $nativeHandle -or $nativeHandle -eq [IntPtr]::Zero) {
            throw "Cannot retain exact swap child handle: $Label"
        }
        Note "SWAP-CHILD pid=$($child.Id) label=$Label handle=retained"
        if (-not $child.WaitForExit($Limit * 1000)) {
            Note "SWAP-CHILD timeout label=$Label; retain diagnostics"
            if (-not $child.HasExited) { $child.Kill() }
            [void]$child.WaitForExit(10000)
            throw "Swap parent process timed out: $Label"
        }
        $code = $child.ExitCode
        if ($null -eq $code -or $code -isnot [int]) {
            throw "Numeric swap child exit code unavailable: $Label"
        }
        Note "SWAP-CHILD exited label=$Label code=$code"
        return $code
    } finally { $child.Dispose() }
}
function Invoke-Swap([string] $Stage,[string] $Version,[string] $Label,[bool] $Rollback,[bool] $DryRun) {
    [void](Get-OwnGuard)
    $args = @('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',(Join-Path $Root 'deploy\swap-package.ps1'),
        '-ProjectRoot',$Root,'-StageDir',$Stage,'-Port','8000','-ExpectedVersion',$Version,'-Marker',$Marker,
        '-StartTimeoutSeconds','180','-SwapTimeoutSeconds','600')
    if ($Rollback) { $args += @('-Rollback','-RollbackEvidence','Disposal-only isolated real lifecycle rehearsal') }
    if ($DryRun) { $args += '-DryRun' }
    # Native pipelines can wait for inherited pipe handles in long-lived backend
    # children. Wait on the exact swap parent only, not its process descendants.
    $outfile = Join-Path $EvidenceDir "$Label.log"
    $errfile = Join-Path $EvidenceDir "$Label.stderr.log"
    if (@($args | Where-Object { $_ -match '["\r\n]' }).Count) { throw 'Unsafe child arguments.' }
    $argumentLine = (@($args | ForEach-Object { '"' + $_ + '"' }) -join ' ')
    $psExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $limit = if ($DryRun) { 60 } else { 420 }
    $code = Invoke-BoundedSwapChild $psExe $argumentLine $outfile $errfile $limit $Label
    $lines = Get-Content -LiteralPath $outfile
    if ($code -ne 0) { throw "Swap $Label exited $code (see evidence)." }
    if ($DryRun) {
        if (-not ($lines -match '^DRYRUN ok')) { throw 'Dry-run acceptance token missing.' }
    } else {
        foreach ($pattern in @('^PRECHECK ok','^DATA-SAVED ','^DISABLED ','^STOPPED ','^BACKUP ','^SWAPPED$','^HEALTH build=','^ACCEPT ','^ENABLED state=','^SWAP-MARKER cleared-after-verified-enable$','^SWAP-DONE$')) {
            if (-not ($lines -match $pattern)) { throw "Swap $Label missing acceptance token $pattern" }
        }
        if ($lines -match '^PROCESS-VIEW=unproven|^SWAP-MARKER-RETAINED|^BUDGET .*budget-returned=false|^BUDGET state=(empty-file|unparsable)') { throw "Swap $Label has unproven recovery." }
    }
    if (-not (Get-OwnGuard).Settings.Enabled -or (Test-Path -LiteralPath (Join-Path $Data 'swap-in-progress.marker'))) {
        throw 'Scheduler enable/read-back or swap reservation verification failed.'
    }
}
function Assert-Data {
    foreach ($name in @('tasks.json','approvals.json')) {
        $p = Join-Path $Data $name
        if (-not (Test-Path -LiteralPath $p) -or (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -cne $script:DataHashes[$name]) {
            throw "Synthetic fixture changed: $name"
        }
    }
    if (@(Get-ChildItem -LiteralPath $Data -Filter '*.corrupt' -Force).Count) { throw 'Synthetic data corruption detected.' }
}
function Assert-Snapshot([int] $Count) {
    $snapshots = @(Get-ChildItem -LiteralPath (Join-Path $Data 'swap-snapshots') -Directory)
    if ($snapshots.Count -ne $Count) { throw 'Snapshot count does not match completed real swaps.' }
    foreach ($s in $snapshots) {
        foreach ($name in @('tasks.json','approvals.json')) {
            if ((Get-FileHash -LiteralPath (Join-Path $s.FullName $name) -Algorithm SHA256).Hash -cne $script:DataHashes[$name]) {
                throw 'Runtime snapshot hash mismatch.'
            }
        }
    }
    Note "SNAPSHOTS verified=$Count fixtures=2"
}
function Test-QuietPeriodicWindow([object] $Guard,[object] $Info,[DateTime] $Now) {
    return ($Guard.State -eq 'Ready' -and $Guard.Settings.Enabled -and $Info.LastTaskResult -eq 0 -and
        $Info.LastRunTime -le $Now -and $Info.NextRunTime -gt $Info.LastRunTime -and
        ($Info.NextRunTime - $Now).TotalSeconds -ge 15 -and ($Info.NextRunTime - $Now).TotalSeconds -le 120)
}
function Test-PeriodicCompletion([object] $Guard,[object] $Before,[object] $After,[DateTime] $Stopped,[DateTime] $Now) {
    return ($Guard.State -eq 'Ready' -and $Guard.Settings.Enabled -and $After.LastTaskResult -eq 0 -and
        $After.LastRunTime -gt $Before.LastRunTime -and $After.LastRunTime -ge $Stopped -and
        $After.LastRunTime -le $Now)
}
function Assert-ScheduledRestart([string] $Version,[bool] $HasMarker,[int] $PriorPid) {
    # Wait for an actual settled scheduling window. LastRunTime can be
    # observed ahead of the runner's wall clock near a trigger boundary;
    # a fixed sleep can leave a stale scheduler snapshot in the prior sample.
    # Never manually invoke the task here or relax the subsequent proof.
    $window = [Diagnostics.Stopwatch]::StartNew()
    $ready = $false
    do {
        $guard = Get-OwnGuard
        $prior = $guard | Get-ScheduledTaskInfo
        $now = Get-Date
        if ((Test-QuietPeriodicWindow $guard $prior $now) -and ($prior.NextRunTime - $now).TotalSeconds -ge 20) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 2
    } while ($window.Elapsed.TotalSeconds -lt 150)
    Note "SCHEDULER-WINDOW ready=$ready state=$($guard.State) enabled=$($guard.Settings.Enabled) prior-last=$($prior.LastRunTime.ToString('o')) next=$($prior.NextRunTime.ToString('o')) result=$($prior.LastTaskResult) observed=$($now.ToString('o'))"
    if (-not $ready) { throw 'No proven quiet interval before next periodic trigger.' }
    $live = @(Get-OwnProcesses)
    if ($PriorPid -notin @($live | ForEach-Object { $_.ProcessId })) { throw 'Prior live backend changed before stop.' }
    # Re-sample directly before stopping, and refuse a boundary or stale snapshot.
    $guard = Get-OwnGuard
    $prior = $guard | Get-ScheduledTaskInfo
    $stoppedAt = [DateTimeOffset]::Now
    if (-not (Test-QuietPeriodicWindow $guard $prior $stoppedAt.LocalDateTime)) {
        throw 'Scheduled window changed before stop.'
    }
    Note "SCHEDULER-STOP prior-pid=$PriorPid at=$($stoppedAt.ToString('o')) prior-last=$($prior.LastRunTime.ToString('o')) next=$($prior.NextRunTime.ToString('o'))"
    Stop-OwnProcesses
    $newPid = Wait-Health $Version $HasMarker 200
    $observation = [Diagnostics.Stopwatch]::StartNew()
    $completed = $false
    do {
        $guard = Get-OwnGuard
        $after = $guard | Get-ScheduledTaskInfo
        $now = Get-Date
        if (Test-PeriodicCompletion $guard $prior $after $stoppedAt.LocalDateTime $now) {
            $completed = $true
            break
        }
        Start-Sleep -Seconds 2
    } while ($observation.Elapsed.TotalSeconds -lt 90)
    Note "SCHEDULER-OBSERVED completed=$completed state=$($guard.State) enabled=$($guard.Settings.Enabled) prior-last=$($prior.LastRunTime.ToString('o')) after-last=$($after.LastRunTime.ToString('o')) after-next=$($after.NextRunTime.ToString('o')) result=$($after.LastTaskResult) observed=$($now.ToString('o')) prior-pid=$PriorPid new-pid=$newPid"
    if (-not $completed -or $newPid -eq $PriorPid) { throw 'Actual periodic Scheduler restart not proven.' }
    $budget = Get-Content -LiteralPath (Join-Path $Data 'watchdog-state.json') -Raw | ConvertFrom-Json
    $newEntries = @($budget.backend | Where-Object { [DateTimeOffset]::Parse($_) -ge $stoppedAt })
    if ($newEntries.Count -ne 1) { throw 'Expected exactly one real watchdog launch ledger entry after the test stop.' }
    Note "SCHEDULER-RESTART budget-entry=verified prior-pid=$PriorPid new-pid=$newPid last-run=$($after.LastRunTime.ToString('o')) result=$($after.LastTaskResult) enabled=$($guard.Settings.Enabled)"
    Assert-Data
}
try {
    Note "ISOLATED-REHEARSAL run=$env:GITHUB_RUN_ID; no production acceptance claim"
    New-Item -ItemType Directory -Path (Join-Path $Root 'deploy'),$Data,(Join-Path $Root 'backend\app') | Out-Null
    foreach ($name in @('swap-package.ps1','watchdog.ps1','watchdog-hidden.vbs')) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination (Join-Path $Root "deploy\$name")
    }
    # Frozen paths.py discovers parent root using this marker, including when Scheduler
    # does not inherit job environment. This file is never executed.
    [IO.File]::WriteAllText((Join-Path $Root 'backend\app\main.py'),'# isolated path marker; never imported',$Utf8)
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'rehearsal-embedding-fixture.py') -Destination (Join-Path $Root 'deploy\rehearsal-embedding-fixture.py')
    # Real actual backend probe with synthetic-only loopback upstream.
    $fixtureScript = Join-Path $Root 'deploy\rehearsal-embedding-fixture.py'
    $pythonExe = (Get-Command python.exe -CommandType Application -ErrorAction Stop).Source
    if ($fixtureScript -match '["\r\n]' -or $Root -match '["\r\n]') { throw 'Unsafe synthetic fixture arguments.' }
    $fixtureArgs = '"' + $fixtureScript + '" "' + $Root + '" ' + $nonce
    $script:FixtureProcess = Start-Process -FilePath $pythonExe -ArgumentList $fixtureArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $EvidenceDir 'embedding-fixture.log') -RedirectStandardError (Join-Path $EvidenceDir 'embedding-fixture.stderr.log')
    $portFile = Join-Path $Root 'fixture-port.txt'
    $fixtureDeadline = (Get-Date).AddSeconds(30)
    while (-not (Test-Path -LiteralPath $portFile) -and (Get-Date) -lt $fixtureDeadline) {
        if ($script:FixtureProcess.HasExited) { throw 'Synthetic upstream startup exited.' }
        Start-Sleep -Milliseconds 250
    }
    if (-not (Test-Path -LiteralPath $portFile)) { throw 'Synthetic upstream startup timed out.' }
    $portRaw = (Get-Content -LiteralPath $portFile -Raw).Trim()
    $parsedPort = 0
    if (-not [int]::TryParse($portRaw,[ref]$parsedPort) -or $parsedPort -eq 8000 -or $parsedPort -lt 1) { throw 'Invalid synthetic upstream port.' }
    $script:FixturePort = $parsedPort
    Get-FixtureListener
    Note 'SYNTHETIC-UPSTREAM ready: real HTTP embeddings to loopback fixture only; not model capability'
    $fixtureId = 'fenver-lifecycle-fixture'
    $fixtureSentinel = 'fenver-lifecycle-' + $nonce
    $provider = @{id=$fixtureId;label='Synthetic isolated fixture';model=$fixtureId;base_url='https://fenver-rehearsal.invalid/v1';is_default=$true;supports_vision=$false;max_context_k=4}
    $keyVault = @{}; $keyVault[$fixtureId]=$fixtureSentinel
    [IO.File]::WriteAllText((Join-Path $Data 'providers.json'),(ConvertTo-Json -InputObject @($provider) -Depth 5),$Utf8)
    [IO.File]::WriteAllText((Join-Path $Data 'provider_keys.json'),($keyVault | ConvertTo-Json -Depth 5),$Utf8)
    $envLines = @('CI=false','USE_FAKE_STORE=false',"EMBEDDINGS_PROVIDER_ID=$fixtureId","EMBEDDINGS_MODEL=$fixtureId","EMBEDDINGS_BASE_URL=http://127.0.0.1:$($script:FixturePort)/v1")
    [IO.File]::WriteAllLines((Join-Path $Root '.env'),[string[]]$envLines,$Utf8)
    $env:CI = 'false'
    $env:USE_FAKE_STORE = 'false'
    $env:DATA_ROOT = $Root
    Copy-Package $OldPackage $Live
    Assert-Package $Live $OldVersion $false
    # Block external network from the actual process path, including after rename swap.
    New-NetFirewallRule -Name $FirewallName -DisplayName $FirewallName -Direction Outbound -Action Block -Enabled True -Profile Any -Program $LiveExe -RemoteAddress @('0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff') | Out-Null
    $FirewallRegistered = $true
    $firewall = Get-NetFirewallRule -Name $FirewallName -PolicyStore ActiveStore
    if ($firewall.Enabled -ne 'True' -or $firewall.Action -ne 'Block' -or ($firewall | Get-NetFirewallApplicationFilter).Program -ne $LiveExe) {
        throw 'External-egress isolation not proven.'
    }
    Note 'ISOLATION firewall rule active for exact live executable (external addresses blocked)'
    # Synthetic parked task and unconsumed approval only: no model/provider access.
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $task = @{task_id='fixture-task';user_id='fixture-owner';goal='isolated synthetic task';status='waiting_user';can_resume=$true;resume_cursor=@{subtask_index=0;subtask_total=1;question='fixture only'};waiting_since=[DateTime]::UtcNow.ToString('o');subtasks=@('fixture');results=@()}
    $ticket = @{user_id='fixture-owner';tool_name='fixture-never-execute';arguments=@{};plan_summary='fixture';created_at=$now;expires_at=$now+86400;consumed=$false}
    $digest = 'sha256:' + ('a'*64)
    $tickets = @{}; $tickets[$digest]=$ticket
    [IO.File]::WriteAllText((Join-Path $Data 'tasks.json'),(@{tasks=@{'fixture-task'=$task}} | ConvertTo-Json -Depth 10),$Utf8)
    [IO.File]::WriteAllText((Join-Path $Data 'approvals.json'),(@{tickets=$tickets} | ConvertTo-Json -Depth 10),$Utf8)
    $script:DataHashes = @{}
    foreach ($name in @('tasks.json','approvals.json')) {
        $script:DataHashes[$name]=(Get-FileHash -LiteralPath (Join-Path $Data $name) -Algorithm SHA256).Hash
    }
    $script:DataHashes | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $EvidenceDir 'fixture-hashes.json') -Encoding UTF8
    if (@(Get-GuardMatches).Count -or @(Get-Listeners).Count) { throw 'REFUSED: unexpected task or listener before registration.' }
    $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument $ActionArg -WorkingDirectory $Root
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(45) -RepetitionInterval (New-TimeSpan -Minutes 1)
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U
    Register-ScheduledTask -TaskName $TaskName -TaskPath '\' -Action $action -Trigger $trigger -Settings $settings -Principal $principal | Out-Null
    $TaskRegistered = $true
    [void](Get-OwnGuard)
    Start-ScheduledTask -TaskName $TaskName -TaskPath '\'
    $initialPid = Wait-Health $OldVersion $false
    Assert-Data
    Note "INITIAL real-old pid=$initialPid"
    $cycles = @(
        @{Source=$NewPackage;Version=$NewVersion;Label='01-forward';Rollback=$false;Marker=$true},
        @{Source=$OldPackage;Version=$OldVersion;Label='02-rollback';Rollback=$true;Marker=$false},
        @{Source=$NewPackage;Version=$NewVersion;Label='03-forward';Rollback=$false;Marker=$true}
    )
    $i = 0
    foreach ($cycle in $cycles) {
        $i++
        $stage = Join-Path $Root "stage-$i"
        Note "CYCLE-BEGIN label=$($cycle.Label)"
        Copy-Package $cycle.Source $stage
        Note "CYCLE-STAGE-COPIED label=$($cycle.Label)"
        Assert-Package $stage $cycle.Version $cycle.Marker
        $before = Wait-Health $(if ($cycle.Rollback) {$NewVersion} else {$OldVersion}) $cycle.Rollback
        $beforeHash = (Get-FileHash -LiteralPath $LiveExe -Algorithm SHA256).Hash
        $stageHash = (Get-FileHash -LiteralPath (Join-Path $stage 'run_backend.exe') -Algorithm SHA256).Hash
        $beforeTask = Get-OwnGuard
        Invoke-Swap $stage $cycle.Version "$($cycle.Label)-dry" $cycle.Rollback $true
        if ((Get-FileHash -LiteralPath $LiveExe -Algorithm SHA256).Hash -cne $beforeHash -or
            (Get-FileHash -LiteralPath (Join-Path $stage 'run_backend.exe') -Algorithm SHA256).Hash -cne $stageHash -or
            (Get-OwnGuard).Settings.Enabled -ne $beforeTask.Settings.Enabled -or
            @(Get-Listeners)[0].OwningProcess -ne $before) { throw 'Dry run changed real live package/process/task.' }
        Assert-Data
        Assert-Package $stage $cycle.Version $cycle.Marker
        $distDir = Join-Path $Root 'dist'
        $priorBackups = @(Get-ChildItem -LiteralPath $distDir -Directory -Filter 'run_backend_old-*' | ForEach-Object { $_.FullName })
        Invoke-Swap $stage $cycle.Version $cycle.Label $cycle.Rollback $false
        $backups = @(Get-ChildItem -LiteralPath $distDir -Directory -Filter 'run_backend_old-*')
        $added = @($backups | Where-Object { $_.FullName -notin $priorBackups })
        if ($backups.Count -ne $i -or $added.Count -ne 1) { throw 'Expected one new package backup.' }
        Assert-Inventory $added[0].FullName $cycle.Rollback
        Assert-Inventory $Live $cycle.Marker
        $pidAfter = Wait-Health $cycle.Version $cycle.Marker
        if ($pidAfter -eq $before -or (Get-FileHash -LiteralPath $LiveExe -Algorithm SHA256).Hash -cne $stageHash) {
            throw 'Real swapped executable/hash or listener transition failed.'
        }
        Assert-Data
        Assert-Snapshot $i
        Assert-ScheduledRestart $cycle.Version $cycle.Marker $pidAfter
        Note "CYCLE-VERIFIED label=$($cycle.Label) live-exe-sha256=$stageHash"
    }
    $Succeeded=$true
} finally {
    # No broad image-name kill; only exact uniquely owned task and executable.
    try {
    if ($TaskRegistered) {
        $guard = Get-OwnGuard
        Disable-ScheduledTask -TaskName $guard.TaskName -TaskPath $guard.TaskPath | Out-Null
        Stop-ScheduledTask -TaskName $guard.TaskName -TaskPath $guard.TaskPath -ErrorAction SilentlyContinue
        Stop-OwnProcesses
        Unregister-ScheduledTask -TaskName $guard.TaskName -TaskPath $guard.TaskPath -Confirm:$false
    }
    if ($FirewallRegistered) { Remove-NetFirewallRule -Name $FirewallName }
    } finally {
        if ($null -ne $script:FixtureProcess) {
            if (-not $script:FixtureProcess.HasExited) {
                $script:FixtureProcess.Kill()
                [void]$script:FixtureProcess.WaitForExit(10000)
            }
            $script:FixtureProcess.Dispose()
        }
    }
    # Keep isolated data/package/backups on ephemeral VM, only curated evidence uploaded.
    if ($Succeeded) { Note 'ISOLATED-LIFECYCLE-PASS cycles=3 scheduled-restarts=3; not production P0 acceptance' }
    else { Note 'ISOLATED-LIFECYCLE-FAIL; inspect recorded evidence; no production state touched' }
}
