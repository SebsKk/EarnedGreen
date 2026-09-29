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

# Every wsl call goes through Invoke-EGNative, which reads the output as UTF-8. Read through the PowerShell
# pipeline it is decoded in the console code page, and a checkout under a non-ASCII path came back from
# wslpath as mojibake (the sandbox then failed with 'wsl-sandbox.sh: No such file').
function Invoke-Wsl([string[]]$Arguments) {
    $run = Invoke-EGNative -FilePath 'wsl' -ArgumentList (@($wslTarget) + @($Arguments)) -Environment @{ WSL_UTF8 = '1' }
    return [pscustomobject]@{ ExitCode = $run.ExitCode; Output = $run.Output.Trim() }
}

function Write-Report($Result) {
    if (-not $OutputPath) { $script:OutputPath = Get-EGReportPath 'wsl-isolation' }   # the temp folder; pass -OutputPath to keep it as evidence
    $Result | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 $OutputPath
    $Result | ConvertTo-Json -Depth 6
}

# WSL is an optional capability (Codex-in-WSL and provider isolation). Where it does not exist the proof is
# recorded as not applicable, never as a pass of something that ran.
$reason = $null
if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
    $reason = 'wsl is not available on this machine'
} else {
    $probeDistro = Invoke-Wsl @('-e', 'printenv', 'WSL_DISTRO_NAME')
    if ($probeDistro.ExitCode -ne 0 -or -not $probeDistro.Output) { $reason = "no usable WSL distribution$(if ($Distro) { " named $Distro" }): $($probeDistro.Output)" }
}
if ($reason -and $Distro) {
    # A distribution the caller named explicitly must exist: that is a failure, not "not applicable".
    Write-Report ([ordered]@{ schema_version = 1; run_at = [datetimeoffset]::Now.ToString('o'); passed = $false; skipped = $false; available = $false; reason = $reason; exit_code = $null; evidence = $null; type = 'wsl-user-mount-namespace'; windows_mount_hidden = $null })
    exit 1
}
if ($reason) {
    Write-Report ([ordered]@{ schema_version = 1; run_at = [datetimeoffset]::Now.ToString('o'); passed = $true; skipped = $true; available = $false; reason = $reason; exit_code = $null; evidence = $null; type = 'wsl-user-mount-namespace'; windows_mount_hidden = $null })
    exit 0
}
$distroName = ($probeDistro.Output -split "`r?`n")[-1].Trim()

$script = "$(ConvertTo-EGWslPath -Path $root -WslTarget $wslTarget)/Evals/isolation/wsl-sandbox.sh"
$temp = Join-Path ([IO.Path]::GetTempPath()) ('agentic-isolation-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
Set-Content -Encoding UTF8 -LiteralPath (Join-Path $temp 'VISIBLE.txt') -Value 'visible'
# The probe runs inside the sandbox. Every drvfs or 9p mount that /proc/mounts lists (a Windows drive, or the
# Windows driver store) must be unreachable there, except the workspace itself; a path that still resolves to
# such a mount is reported by name. The probe is a file (LF endings) so no shell quoting is involved.
$probe = @(
    'set -u',
    'test -f VISIBLE.txt',
    'test ! -e Evals/fixtures/entity-parser/hidden/grade.py',
    'workspace=$(pwd -P)',
    'reachable=',
    'while read -r source target fstype options rest; do',
    '  case "$fstype" in drvfs|9p) ;; *) continue ;; esac',
    '  target=$(printf ''%s'' "$target" | sed ''s/\\040/ /g; s/\\011/\t/g; s/\\134/\\/g'')',
    '  [ "$target" = "$workspace" ] && continue',
    '  if [ -e "$target" ] && mountpoint -q "$target" 2>/dev/null; then reachable="$reachable $target"; fi',
    'done < /proc/mounts',
    'if [ -n "$reachable" ]; then echo "reachable_windows_mounts=$reachable"; exit 1; fi',
    'printf "workspace_visible=yes\nwindows_mount_hidden=yes\nhidden_relative_unavailable=yes\n"'
) -join "`n"
[IO.File]::WriteAllText((Join-Path $temp 'probe.sh'), $probe + "`n", [Text.UTF8Encoding]::new($false))
try {
    $workspaceWsl = ConvertTo-EGWslPath -Path $temp -WslTarget $wslTarget
    $run = Invoke-Wsl @('-e', 'bash', $script, $workspaceWsl, 'bash', 'probe.sh')
} finally {
    if (Test-Path $temp) { Remove-Item $temp -Recurse -Force }
}
$out = $run.Output
$reachable = @(([regex]::Matches($out, 'reachable_windows_mounts=(.*)') | ForEach-Object { $_.Groups[1].Value.Trim() -split '\s+' }) | Where-Object { $_ })
$result = [ordered]@{
    schema_version = 1
    run_at = [datetimeoffset]::Now.ToString('o')
    passed = ($run.ExitCode -eq 0 -and $out.Contains('workspace_visible=yes') -and $out.Contains('windows_mount_hidden=yes') -and $out.Contains('hidden_relative_unavailable=yes'))
    distro = $distroName
    exit_code = $run.ExitCode
    evidence = $out
    type = 'wsl-user-mount-namespace'
    windows_mount_hidden = $out.Contains('windows_mount_hidden=yes')
    reachable_windows_mounts = $reachable
}
Write-Report $result
if (-not $result.passed) { exit 1 }
