[CmdletBinding()]
param(
    [string]$OutputPath,
    # WSL distribution to probe; default: the WSL default distribution (the same default as setup.ps1).
    [string]$Distro
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'tools/_python.ps1')   # Invoke-EGNative, ConvertTo-EGWslPath
$env:WSL_UTF8 = '1'   # wsl.exe's own messages in UTF-8 instead of UTF-16
$wslTarget = if ($Distro) { @('-d', $Distro) } else { @() }
$isolationType = 'wsl-bubblewrap'

# Every property the sandbox promises (Evals/isolation/wsl-sandbox.sh), each checked directly by
# Evals/isolation/proof/driver.sh (outside the sandbox) and proof/probe.py (inside it). Each one is its own
# field of the report: pass, fail with what went wrong, or untested with why.
$propertyNames = @(
    'fail_closed', 'filesystem_read_only', 'home_and_credentials_hidden', 'windows_mounts_hidden', 'git_read_only',
    'provider_read_only', 'private_home', 'network_no_direct', 'network_allowlisted_reachable', 'network_other_refused',
    'seccomp_filter', 'windows_launch_blocked', 'no_new_privileges', 'pid_ipc_isolated', 'relay_protected', 'process_tree_killed',
    'exit_code_passthrough'
)

# Every wsl call goes through Invoke-EGNative, which reads the output as UTF-8. Read through the PowerShell
# pipeline it is decoded in the console code page, and a checkout under a non-ASCII path came back from
# wslpath as mojibake (the sandbox then failed with 'wsl-sandbox.sh: No such file').
function Invoke-Wsl([string[]]$Arguments, [int]$TimeoutSeconds = 600) {
    $run = Invoke-EGNative -FilePath 'wsl' -ArgumentList (@($wslTarget) + @($Arguments)) -Environment @{ WSL_UTF8 = '1' } -TimeoutSeconds $TimeoutSeconds
    return [pscustomobject]@{ ExitCode = $run.ExitCode; Output = $run.Output.Trim() }
}

function Write-Report($Result) {
    if (-not $OutputPath) { $script:OutputPath = Get-EGReportPath 'wsl-isolation' }   # the temp folder; pass -OutputPath to keep it as evidence
    $resultJson = ConvertTo-EGPortableText -Text ($Result | ConvertTo-Json -Depth 6) -Root $root   # portable (<earned-green>, <temp>, ~): a report kept as evidence names no machine
    $resultJson | Set-Content -Encoding UTF8 $OutputPath
    $resultJson
}

function New-Report([bool]$Passed, [bool]$Skipped, [bool]$Available, [string]$Reason) {
    $properties = [ordered]@{}
    foreach ($name in $propertyNames) { $properties[$name] = [ordered]@{ status = 'untested'; detail = $Reason } }
    return [ordered]@{
        schema_version = 2; run_at = [datetimeoffset]::Now.ToString('o'); passed = $Passed; skipped = $Skipped
        available = $Available; reason = $Reason; type = $isolationType; exit_code = $null; evidence = $null
        cases = 0; failed = 0; properties = $properties; failed_properties = @(); untested_properties = @()
        missing_packages = @(); windows_mount_hidden = $null; reachable_windows_mounts = @()
    }
}

# WSL is an optional capability (Codex-in-WSL and provider isolation). Where it does not exist the proof is
# recorded as not applicable, never as a pass of something that ran.
$reason = $null
if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
    $reason = 'wsl is not available on this machine'
} else {
    $probeDistro = Invoke-Wsl @('-e', 'printenv', 'WSL_DISTRO_NAME') 120
    if ($probeDistro.ExitCode -ne 0 -or -not $probeDistro.Output) { $reason = "no usable WSL distribution$(if ($Distro) { " named $Distro" }): $($probeDistro.Output)" }
}
if ($reason -and $Distro) {
    # A distribution the caller named explicitly must exist: that is a failure, not "not applicable".
    Write-Report (New-Report $false $false $false $reason)
    exit 1
}
if ($reason) {
    Write-Report (New-Report $true $true $false $reason)
    exit 0
}
$distroName = ($probeDistro.Output -split "`r?`n")[-1].Trim()

$isolationWsl = "$(ConvertTo-EGWslPath -Path $root -WslTarget $wslTarget)/Evals/isolation"
$temp = Join-Path ([IO.Path]::GetTempPath()) ('agentic-isolation-' + [guid]::NewGuid().ToString('N'))
$workspace = Join-Path $temp 'workspace'
New-Item -ItemType Directory -Path (Join-Path $workspace '.git') | Out-Null
Set-Content -Encoding UTF8 -LiteralPath (Join-Path $workspace 'VISIBLE.txt') -Value 'visible'
[IO.File]::WriteAllText((Join-Path $workspace '.git/HEAD'), "ref: refs/heads/main`n", [Text.UTF8Encoding]::new($false))
# A nested repository present at the start: its .git must be read only too.
New-Item -ItemType Directory -Path (Join-Path $workspace 'nested/.git') | Out-Null
[IO.File]::WriteAllText((Join-Path $workspace 'nested/.git/HEAD'), "ref: refs/heads/main`n", [Text.UTF8Encoding]::new($false))
Copy-Item -LiteralPath (Join-Path $root 'Evals/isolation/proof/probe.py') -Destination (Join-Path $workspace 'probe.py')
try {
    $workspaceWsl = ConvertTo-EGWslPath -Path $workspace -WslTarget $wslTarget
    $run = Invoke-Wsl @('-e', 'timeout', '900', 'bash', "$isolationWsl/proof/driver.sh", "$isolationWsl/wsl-sandbox.sh", $workspaceWsl) 960
} finally {
    if (Test-Path $temp) { Remove-Item $temp -Recurse -Force }
}
$out = $run.Output
$lines = @($out -split "`r?`n")

# One status per property: fail when any check of it failed, pass when it was checked and nothing failed.
$seen = [ordered]@{}
foreach ($line in $lines) {
    if ($line -match '^prop\.([a-z0-9_]+)=(pass|fail)(?::\s*(.*))?$') {
        $name = $Matches[1]
        if (-not $seen.Contains($name)) { $seen[$name] = [ordered]@{ status = 'pass'; detail = '' } }
        if ($Matches[2] -eq 'fail') {
            $seen[$name].status = 'fail'
            $seen[$name].detail = (@($seen[$name].detail, $Matches[3]) | Where-Object { $_ }) -join '; '
        }
    }
}
$missing = @(($lines | Where-Object { $_ -match '^missing_packages=' } | Select-Object -First 1) -replace '^missing_packages=', '' -split '\s+' | Where-Object { $_ })
$untestedReason = if ($missing.Count) { "not run: $($missing -join ' and ') not installed in $distroName (sudo apt-get install -y $($missing -join ' '))" } else { "the proof printed no result for it (driver exit $($run.ExitCode))" }
$properties = [ordered]@{}
foreach ($name in @($propertyNames) + @($seen.Keys | Where-Object { $propertyNames -notcontains $_ })) {
    $properties[$name] = if ($seen.Contains($name)) { $seen[$name] } else { [ordered]@{ status = 'untested'; detail = $untestedReason } }
}
$failedProperties = @($properties.Keys | Where-Object { $properties[$_].status -eq 'fail' })
$untestedProperties = @($properties.Keys | Where-Object { $properties[$_].status -eq 'untested' })
$reachable = @(([regex]::Matches($out, 'reachable_windows_mounts=(.*)') | ForEach-Object { $_.Groups[1].Value.Trim() -split '\s+' }) | Where-Object { $_ })
$reasonText = if ($missing.Count) {
    "the sandbox refuses to run in ${distroName}: $($missing -join ' and ') not installed; install with: sudo apt-get install -y $($missing -join ' ')"
} elseif ($failedProperties.Count) { "failed: $($failedProperties -join ', ')" }
elseif ($untestedProperties.Count) { "untested: $($untestedProperties -join ', ')" } else { $null }
$result = [ordered]@{
    schema_version = 2
    run_at = [datetimeoffset]::Now.ToString('o')
    passed = ($run.ExitCode -eq 0 -and $failedProperties.Count -eq 0 -and $untestedProperties.Count -eq 0)
    skipped = $false
    available = ($missing.Count -eq 0)
    reason = $reasonText
    distro = $distroName
    type = $isolationType
    exit_code = $run.ExitCode
    evidence = $out
    cases = $properties.Count
    failed = $failedProperties.Count + $untestedProperties.Count
    properties = $properties
    failed_properties = $failedProperties
    untested_properties = $untestedProperties
    missing_packages = $missing
    windows_mount_hidden = if ($properties['windows_mounts_hidden'].status -eq 'untested') { $null } else { $properties['windows_mounts_hidden'].status -eq 'pass' }
    reachable_windows_mounts = $reachable
}
Write-Report $result
if (-not $result.passed) { exit 1 }
