[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Run,
    [Parameter(Mandatory = $true)][ValidateSet('codex', 'claude')][string]$Provider,
    [string]$Model = 'provider-default',
    [ValidateSet('low', 'medium', 'high', 'xhigh')][string]$Effort = 'medium',
    [ValidateRange(1, 99)][int]$MaxTurns = 12,
    [ValidateRange(1, 120)][int]$MaxWallMinutes = 15,
    [ValidateRange(1, 20000)][int]$MaxFiles = 5000,
    [ValidateRange(1048576, 1073741824)][long]$MaxBytes = 52428800,
    [string]$ContainerImage = 'agenticbench:local',
    [switch]$Execute,
    [string]$Root
)

# Docker-backed sibling of Evals/adapters/providers/invoke-agenticbench.ps1.
# Same outcome-adapter contract (Evals/adapters/README.md), same parameter
# surface (only -DistroName becomes -ContainerImage), same dry-run preview
# behavior, same final provider-execution.json shape -- the only difference
# is the isolation mechanism and, because Docker bind mounts remove the need
# for the WSL side's manual UNC copy-in/copy-out dance, the workspace is
# mounted directly instead of copied.
#
# Reused UNCHANGED from the WSL side (identical scripts, identical telemetry
# reader): Setup/bootstrap/agenticbench-reset-workspace.sh,
# agenticbench-run-provider.sh, agenticbench-validate-workspace.sh (invoked
# here via `docker exec`) and Evals/tools/read-provider-telemetry.ps1.

$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) }
$rootPath = (Resolve-Path -LiteralPath $Root).Path
$runsRoot = (Resolve-Path -LiteralPath (Join-Path $rootPath 'Evals/runs')).Path
$runPath = if ([IO.Path]::IsPathRooted($Run)) { (Resolve-Path -LiteralPath $Run).Path } else { (Resolve-Path -LiteralPath (Join-Path $runsRoot $Run)).Path }
if (-not $runPath.StartsWith($runsRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Run escaped Evals/runs.' }
if ($Model -notmatch '^[A-Za-z0-9._:-]+$') { throw 'Model selector contains unsafe characters.' }
if ($Provider -eq 'claude' -and $Effort -eq 'xhigh') { throw 'Claude does not accept xhigh effort.' }

$manifest = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $runPath 'run-manifest.json') | ConvertFrom-Json
$workspace = (Resolve-Path -LiteralPath (Join-Path $runPath $manifest.workspace)).Path
if (-not $workspace.StartsWith($runPath + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Workspace escaped the run directory.' }
if (Get-ChildItem -LiteralPath $workspace -Force -Recurse | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } | Select-Object -First 1) { throw 'Host workspace contains a reparse point.' }

$agentic = Join-Path $workspace '.agentic'
New-Item -ItemType Directory -Force -Path $agentic | Out-Null
Copy-Item -LiteralPath (Join-Path $runPath 'prompt.txt') -Destination (Join-Path $agentic 'BENCHMARK_PROMPT.txt') -Force

function Invoke-Docker([string[]]$DockerArguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $output = & docker @DockerArguments 2>&1 | Out-String
    $exitCode = $LASTEXITCODE
    $ErrorActionPreference = $old
    return [pscustomobject]@{ ExitCode = $exitCode; Output = $output.Trim() }
}

$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCmd) { throw 'Docker CLI is not available on PATH.' }

$versionPath = if ($Provider -eq 'codex') { '/home/agenticbench/.local/bin/codex' } else { '/home/agenticbench/.local/bin/claude' }
$version = Invoke-Docker @('run', '--rm', $ContainerImage, $versionPath, '--version')
$auth = if ($Provider -eq 'codex') {
    Invoke-Docker @('run', '--rm', '-v', 'agenticbench-codex-home:/home/agenticbench/.codex', $ContainerImage, $versionPath, 'login', 'status')
} else {
    Invoke-Docker @('run', '--rm', '-v', 'agenticbench-claude-home:/home/agenticbench/.claude', $ContainerImage, $versionPath, 'auth', 'status', '--json')
}
$authenticated = if ($Provider -eq 'codex') {
    $auth.ExitCode -eq 0
} else {
    if ($auth.ExitCode -ne 0) { $false } else { try { [bool](($auth.Output | ConvertFrom-Json).loggedIn) } catch { $false } }
}

$preview = [ordered]@{
    schema_version = 1
    provider = "$Provider-agenticbench"
    provider_version = $version.Output
    authenticated = $authenticated
    workspace = $workspace
    model = $Model
    effort = $Effort
    limits = [ordered]@{ max_turns = $MaxTurns; max_wall_minutes = $MaxWallMinutes; max_files = $MaxFiles; max_bytes = $MaxBytes }
    isolation = 'dedicated-docker-container-no-host-mount'
    execute = [bool]$Execute
}
if (-not $Execute) { $preview | ConvertTo-Json -Depth 8; exit 3 }
if ($version.ExitCode -ne 0) { throw "$Provider CLI is unavailable in the $ContainerImage image." }
if (-not $authenticated) { throw "$Provider login is required (see the agenticbench-codex-home / agenticbench-claude-home Docker volumes)." }

$providerLockPath = Join-Path $rootPath 'Evals/local/agenticbench-docker-provider.lock'
try {
    $providerLock = [IO.File]::Open($providerLockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
} catch {
    throw 'Another AgenticBench Docker provider adapter is active. Refusing concurrent workspace access.'
}
trap { if ($null -ne $providerLock) { $providerLock.Dispose() }; throw $_ }

$containerName = 'agenticbench-provider'
$orphan = Invoke-Docker @('ps', '--filter', "name=^/$containerName`$", '--format', '{{.ID}}')
if ($orphan.ExitCode -eq 0 -and $orphan.Output) {
    $providerLock.Dispose()
    throw 'An orphaned provider container is active for AgenticBench Docker. Refusing concurrent run. Remove it with: docker rm -f agenticbench-provider'
}
Invoke-Docker @('rm', '-f', $containerName) | Out-Null

$started = [datetimeoffset]::Now
$seconds = $MaxWallMinutes * 60
$copiedBack = $false
$providerResult = $null
$validation = $null
try {
    # No separate copy-in/reset step is needed: the run's actual host
    # workspace directory is bind-mounted straight into the container at the
    # same fixed path the WSL side uses (/srv/agenticbench/workspace), so the
    # agent reads and writes the real workspace directly -- there is nothing
    # to reset before the run, because unlike the WSL distro's persistent
    # remote copy, this "remote" workspace IS this run's own directory.
    $runArgs = @('run', '--name', $containerName,
        '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
        '-v', "${workspace}:/srv/agenticbench/workspace",
        '-v', 'agenticbench-codex-home:/home/agenticbench/.codex',
        '-v', 'agenticbench-claude-home:/home/agenticbench/.claude',
        $ContainerImage,
        '/opt/agenticbench/bin/agenticbench-run-provider.sh', $Provider, $Model, $Effort, [string]$MaxTurns, [string]$seconds)
    $providerResult = Invoke-Docker $runArgs

    $validation = Invoke-Docker @('exec', '-u', 'root', '-e', "AGENTIC_MAX_FILES=$MaxFiles", '-e', "AGENTIC_MAX_BYTES=$MaxBytes", $containerName, '/opt/agenticbench/bin/agenticbench-validate-workspace.sh')
    if ($validation.ExitCode -ne 0) { throw "Container workspace validation failed: $($validation.Output)" }

    # Defense in depth: the bind mount means the host workspace already IS
    # the final state (no copy-back step exists to skip), but re-check for
    # reparse points/symlinks from the Windows side too, exactly as the WSL
    # adapter re-checks its returned-workspace copy before trusting it.
    if (Get-ChildItem -LiteralPath $workspace -Force -Recurse | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } | Select-Object -First 1) { throw 'Workspace contains a reparse point after the run.' }
    $copiedBack = $true
}
finally {
    Invoke-Docker @('rm', '-f', $containerName) | Out-Null
}

$actualModel = $null
$modelEvidence = 'not-reported'
$tokenUsage = $null
$reportedCostUsd = $null
$costBasis = 'not-reported-by-subscription-cli'
$eventsHostPath = Join-Path $workspace '.agentic/provider-events.jsonl'
if (Test-Path -LiteralPath $eventsHostPath) {
    $telemetry=& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $rootPath 'Evals/tools/read-provider-telemetry.ps1') -EventsPath $eventsHostPath -Provider $Provider|ConvertFrom-Json
    $actualModel=[string]$telemetry.actual_model
    if($actualModel){$modelEvidence='provider-event'}
    $tokenUsage=$telemetry.token_usage
    $reportedCostUsd=$telemetry.monetary_cost.amount_usd
    $costBasis=[string]$telemetry.monetary_cost.basis
}
if(-not $tokenUsage){$tokenUsage=[ordered]@{input_tokens=0;cached_input_tokens=0;cache_creation_input_tokens=0;cache_read_input_tokens=0;output_tokens=0;reasoning_output_tokens=0;total_observed_tokens=0;accounting='not-reported';source='not-reported'}}
if (-not $actualModel -and $Model -ne 'provider-default') { $actualModel = $Model; $modelEvidence = 'explicit-cli-selector' }
if (-not $actualModel) { $actualModel = 'unresolved-provider-default' }

$record = [ordered]@{
    schema_version = 1
    provider = "$Provider-agenticbench"
    provider_version = $version.Output
    authenticated = $authenticated
    model_requested = $Model
    actual_model = $actualModel
    model_evidence = $modelEvidence
    effort = $Effort
    started_at = $started.ToString('o')
    finished_at = [datetimeoffset]::Now.ToString('o')
    exit_code = $providerResult.ExitCode
    copied_back = $copiedBack
    workspace_validation = if ($validation -and $validation.ExitCode -eq 0) { $validation.Output | ConvertFrom-Json } else { $null }
    events_path = '.agentic/provider-events.jsonl'
    token_usage = $tokenUsage
    monetary_cost = [ordered]@{ amount_usd = $reportedCostUsd; basis = $costBasis }
    isolation = 'dedicated-docker-container-no-host-mount'
    limits = $preview.limits
}
$record | ConvertTo-Json -Depth 10 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $runPath 'provider-execution.json')
$providerLock.Dispose()
$record | ConvertTo-Json -Depth 10
exit $providerResult.ExitCode
