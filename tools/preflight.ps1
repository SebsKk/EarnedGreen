[CmdletBinding()]
param(
    [ValidateSet("core", "benchmark")][string]$Mode = "core",
    [string]$TargetRepo = (Get-Location).Path,
    [switch]$Json,
    [switch]$NoWrite
)

$ErrorActionPreference = "Stop"
$sourceRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "_python.ps1")
$psExe = Get-EGPowerShell
$checks = @()

function Add-Check([string]$Id, [string]$Status, [string]$Message) {
    $script:checks += [pscustomobject]@{ id = $Id; status = $Status; message = $Message }
}

function Invoke-JsonScript([string]$Path, [string[]]$Arguments) {
    $output = & $psExe -NoProfile -ExecutionPolicy Bypass -File $Path @Arguments 2>&1 | Out-String
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) { throw "$(Split-Path -Leaf $Path) exited $exitCode`: $($output.Trim())" }
    return ($output | ConvertFrom-Json)
}

# The setup command to recommend: the core setup by default, run with this PowerShell; -GlobalPointers only when a
# supported agent (Claude Code or Codex) is installed here; Codex-in-WSL only as an optional extra on Windows.
function Test-AgentInstalled([string]$Cli, [string]$HomeFolder) {
    return [bool](Get-Command $Cli -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath (Join-Path $HOME $HomeFolder))
}
function Get-SetupCommand {
    $hostName = [IO.Path]::GetFileNameWithoutExtension($psExe)
    $command = if ($env:OS -eq "Windows_NT") { "$hostName -NoProfile -ExecutionPolicy Bypass -File setup.ps1" } else { "$hostName -NoProfile -File setup.ps1" }
    if ((Test-AgentInstalled "claude" ".claude") -or (Test-AgentInstalled "codex" ".codex")) { $command += " -GlobalPointers" }
    return $command
}
function Get-SetupOptionalAdvice {
    if ($env:OS -eq "Windows_NT" -and (Get-Command wsl -ErrorAction SilentlyContinue) -and -not (Get-Command codex -ErrorAction SilentlyContinue)) {
        return " (optional: add -InstallCodex to install the Codex CLI inside WSL)"
    }
    return ""
}

$manifestPath = Join-Path $sourceRoot "Runtime/stable/manifest.json"
try {
    $manifest = Get-Content -Raw -Encoding UTF8 -LiteralPath $manifestPath | ConvertFrom-Json
    $required = @($manifest.core, $manifest.router_catalog, $manifest.objective, $manifest.platform_adapters.codex, $manifest.platform_adapters.claude)
    $missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $sourceRoot $_)) })
    if ($missing.Count -gt 0) { Add-Check "stable-runtime" "FAIL" "missing manifest targets: $($missing -join ', ')" }
    else { Add-Check "stable-runtime" "PASS" "release=$($manifest.release); all manifest targets present" }
} catch { Add-Check "stable-runtime" "FAIL" $_.Exception.Message }

try {
    $doctor = Invoke-JsonScript (Join-Path $sourceRoot "tools/doctor.ps1") @("-TargetRepo", $TargetRepo, "-Json")
    Add-Check "doctor" $(if ($doctor.passed) { "PASS" } else { "FAIL" }) "failures=$($doctor.failures); warnings=$($doctor.warnings)"
} catch { Add-Check "doctor" "FAIL" $_.Exception.Message }

try {
    $objective = Invoke-JsonScript (Join-Path $sourceRoot "tools/objective-check.ps1") @("-ObjectivePath", (Join-Path $sourceRoot $manifest.objective), "-AllowIncomplete", "-Json")
    # objective-check exits 2 (-> Invoke-JsonScript throws -> FAIL below) on structural
    # errors even with -AllowIncomplete. A clean-but-incomplete objective returns exit 0
    # with complete=false; report that as WARN, not a hardcoded PASS.
    $structuralErrors = @($objective.errors).Count
    $status = if ($structuralErrors -gt 0) { "FAIL" } elseif (-not $objective.complete) { "WARN" } else { "PASS" }
    Add-Check "objective-integrity" $status "requirements=$($objective.requirements); complete=$($objective.complete); structural_errors=$structuralErrors"
} catch { Add-Check "objective-integrity" "FAIL" $_.Exception.Message }

# workstreams/current.json is the handoff of whoever last worked on THIS checkout. It is checked only when the
# target is this checkout, and its age is a warning, never a failure: an expiring date in someone else's record
# must not fail other people's clones or other repositories. Its next step is reported as the checkout's current
# workstream, never as the reader's own next action.
$handoffPath = Join-Path $sourceRoot "workstreams/current.json"
$handoff = $null
$resolvedTarget = try { (Resolve-Path -LiteralPath $TargetRepo -ErrorAction Stop).Path.TrimEnd([char[]]@([char]92, [char]47)) } catch { $TargetRepo }   # 92 '\', 47 '/'
$targetIsSource = [string]::Equals($resolvedTarget, $sourceRoot, [System.StringComparison]::OrdinalIgnoreCase) -or
    $resolvedTarget.StartsWith($sourceRoot + [IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)
if (-not $targetIsSource) {
    $handoffPath = $null
    Add-Check "current-workstream" "INFO" "not checked: workstreams/current.json records work on the Earned Green checkout itself, not on $TargetRepo"
} elseif (-not (Test-Path -LiteralPath $handoffPath)) {
    Add-Check "current-workstream" "INFO" "no workstreams/current.json in this checkout"
} else {
    try {
        $handoff = Invoke-JsonScript (Join-Path $sourceRoot "tools/handoff-check.ps1") @("-HandoffPath", $handoffPath, "-StaleIsWarning")
        $status = if (@($handoff.warnings).Count) { "WARN" } else { "PASS" }
        $detail = if (@($handoff.warnings).Count) { " ($(@($handoff.warnings) -join '; '))" } else { "" }
        Add-Check "current-workstream" $status "age_hours=$($handoff.age_hours)$detail; the checkout's current workstream records next: $($handoff.next_action)"
    } catch { Add-Check "current-workstream" "FAIL" $_.Exception.Message }
}

$setupRequired = $false
$setupPath = Join-Path $sourceRoot "Evals/local/setup-status.json"
if (-not (Test-Path -LiteralPath $setupPath)) {
    $setupRequired = $true
    Add-Check "local-setup" "WARN" "No machine-local setup record. On a fresh clone run $(Get-SetupCommand)."
} else {
    try {
        $setup = Get-Content -Raw -Encoding UTF8 -LiteralPath $setupPath | ConvertFrom-Json
        $sameRoot = [string]::Equals([string]$setup.root, [string]$sourceRoot, [System.StringComparison]::OrdinalIgnoreCase)
        if (-not $sameRoot -or -not $setup.core_ready) {
            $setupRequired = $true
            Add-Check "local-setup" "FAIL" "Setup record is for another root or core_ready=false; rerun setup.ps1."
        } else {
            Add-Check "local-setup" "PASS" "persistent setup found; reboot does not require reinstall or login"
        }
    } catch {
        $setupRequired = $true
        Add-Check "local-setup" "FAIL" $_.Exception.Message
    }
}

if ($Mode -eq "benchmark") {
    # The benchmark provider snapshot: written by Evals/tools/refresh-local-provider-settings.ps1, which
    # Setup/benchmark.ps1 runs. Every way it can be unusable is named with the field and what to run.
    $providerPath = Join-Path $sourceRoot "Evals/local/provider-settings.json"
    $providerFile = "Evals/local/provider-settings.json"
    $providerFix = "run powershell -ExecutionPolicy Bypass -File Setup/benchmark.ps1 -RefreshProviderCatalog (it writes the snapshot with Evals/tools/refresh-local-provider-settings.ps1; the first time add -Create -LoginCodex -LoginClaude, see Setup/README.md)"
    try {
        if (-not (Test-Path -LiteralPath $providerPath)) { throw "$providerFile is missing: $providerFix." }
        try { $provider = Get-Content -Raw -Encoding UTF8 -LiteralPath $providerPath | ConvertFrom-Json }
        catch { throw "$providerFile is not valid JSON ($($_.Exception.Message)): $providerFix." }
        $ids = @($provider.providers | ForEach-Object { [string]$_.id } | Where-Object { $_ } | Sort-Object -Unique)
        $rawExpires = $provider.expires_at
        if ($null -eq $rawExpires -or "$rawExpires" -eq '') {
            # setup.ps1 writes its Codex-in-WSL record (providers: codex-wsl, no expires_at) to this same file.
            $origin = if ($ids -contains 'codex-wsl') { " It holds the Codex-in-WSL record setup.ps1 writes to this file whenever WSL is usable (providers: $($ids -join ', ')), not the benchmark provider snapshot." } else { '' }
            throw "$providerFile has no expires_at field.$origin To write the benchmark snapshot, $providerFix (after setup.ps1, which rewrites the file)."
        }
        $expires = $null
        if ($rawExpires -is [datetimeoffset]) { $expires = $rawExpires }
        elseif ($rawExpires -is [datetime]) { $expires = [datetimeoffset]$rawExpires }
        else {
            $parsed = [datetimeoffset]::MinValue
            if ([datetimeoffset]::TryParse([string]$rawExpires, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$parsed)) { $expires = $parsed }
        }
        if ($null -eq $expires) { throw "$providerFile expires_at is not a date and time: '$rawExpires'. $providerFix." }
        if ($expires -le [datetimeoffset]::Now) { throw "The provider snapshot in $providerFile expired at $($expires.ToString('o')): $providerFix." }
        $missingIds = @(@('codex', 'claude') | Where-Object { $ids -notcontains $_ })
        if ($missingIds.Count) {
            throw "$providerFile providers must include codex and claude; missing: $($missingIds -join ', ') (found: $(if ($ids.Count) { $ids -join ', ' } else { 'none' })). $providerFix."
        }
        Add-Check "provider-record" "PASS" "providers=$($ids -join ','); expires=$($provider.expires_at); distro=$($provider.distro)"
    } catch { Add-Check "provider-record" "FAIL" $_.Exception.Message }

    try {
        $statusPath = Join-Path $sourceRoot "Evals/local/agenticbench-status.json"
        $oldPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $doctorOutput = & $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $sourceRoot "Setup/bootstrap/doctor-agenticbench.ps1") -Root $sourceRoot -OutputPath $statusPath 2>&1 | Out-String
        $doctorExit = $LASTEXITCODE
        $ErrorActionPreference = $oldPreference
        $proof = Get-Content -Raw -Encoding UTF8 -LiteralPath $statusPath | ConvertFrom-Json
        if ($doctorExit -ne 0 -or -not $proof.ready) { throw "AgenticBench doctor failed with $($proof.failures) checks" }
        Add-Check "provider-live-login" "PASS" "Codex and Claude logins are currently valid"
        Add-Check "wsl-isolation-live" "PASS" "dedicated-wsl-no-windows-mount"
    } catch {
        Add-Check "provider-live-login" "FAIL" $_.Exception.Message
        Add-Check "wsl-isolation-live" "FAIL" $_.Exception.Message
    }
}

$failures = @($checks | Where-Object { $_.status -eq "FAIL" }).Count
$warnings = @($checks | Where-Object { $_.status -eq "WARN" }).Count
$nextAction = if ($setupRequired) {
    "From the repository root run: $(Get-SetupCommand)$(Get-SetupOptionalAdvice)"
} elseif ($failures -gt 0) {
    "Resolve the failed preflight check before substantive work. Do not reinstall components that already pass."
} else {
    "Ready. Follow Core/runtime.md > Startup; tools/route.ps1 -Task <task> -Repo <repo> builds a Context Pack on request."
}
$result = [ordered]@{
    schema_version = 1
    generated_at = [datetimeoffset]::Now.ToString("o")
    source_root = $sourceRoot
    target_repo = $TargetRepo
    mode = $Mode
    passed = ($failures -eq 0)
    setup_required = $setupRequired
    failures = $failures
    warnings = $warnings
    checks = $checks
    current_workstream = $handoffPath
    current_workstream_next_action = if ($handoff) { [string]$handoff.next_action } else { $null }
    next_action = $nextAction
}

if (-not $NoWrite) {
    $localDir = Join-Path $sourceRoot "Evals/local"
    if (-not (Test-Path -LiteralPath $localDir)) { New-Item -ItemType Directory -Force -Path $localDir | Out-Null }
    $result | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $localDir "preflight-status.json")
}

if ($Json) { $result | ConvertTo-Json -Depth 8 }
else {
    foreach ($check in $checks) { Write-Host ("[{0}] {1}: {2}" -f $check.status, $check.id, $check.message) }
    Write-Host "Preflight: mode=$Mode failures=$failures warnings=$warnings"
    Write-Host "Next: $nextAction"
}
if ($failures -gt 0) { exit 2 }
exit 0
