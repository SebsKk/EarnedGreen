[CmdletBinding()]
param(
    [string]$Root,
    [string]$ContainerImage = 'agenticbench:local',
    [string]$DistroName = 'AgenticBench',
    [switch]$Json
)

# Chooses which AgenticBench isolation backend a benchmark run should use.
# Docker is preferred (cross-platform); WSL is the existing fallback. This is
# additive: it changes nothing about either backend, it only decides between
# them, and tools/preflight.ps1's -Mode benchmark block calls this instead of
# hardcoding the WSL doctor script directly.
#
# Selection rule:
#   1. Docker is usable only if `docker info` succeeds, the `agenticbench:local`
#      image exists, AND doctor-agenticbench-docker.ps1 reports ready=true
#      (which itself requires both provider logins to already be done).
#   2. Otherwise, WSL is usable if doctor-agenticbench.ps1 reports ready=true.
#   3. Otherwise neither backend is usable; the message names exactly what is
#      missing for each so a human knows what to fix.

$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$rootPath = (Resolve-Path -LiteralPath $Root).Path

function Invoke-JsonScriptTolerant([string]$Path, [string[]]$Arguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $output = & powershell -NoProfile -ExecutionPolicy Bypass -File $Path @Arguments 2>&1 | Out-String
    $exitCode = $LASTEXITCODE
    $ErrorActionPreference = $old
    $parsed = $null
    try { $parsed = $output | ConvertFrom-Json } catch { $parsed = $null }
    return [pscustomobject]@{ ExitCode = $exitCode; Raw = $output.Trim(); Parsed = $parsed }
}

# A stuck/warming-up Docker Desktop backend can make `docker info` hang
# indefinitely rather than fail fast. Never let that hang preflight or run
# selection forever: give it a hard wall-clock timeout and treat a timeout as
# "Docker unusable" (WSL fallback still proceeds normally).
function Invoke-DockerWithTimeout([string[]]$DockerArguments, [int]$TimeoutSeconds = 20) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'docker'
    $psi.Arguments = ($DockerArguments -join ' ')
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $proc = [System.Diagnostics.Process]::Start($psi)
    $exited = $proc.WaitForExit($TimeoutSeconds * 1000)
    if (-not $exited) {
        try { $proc.Kill() } catch {}
        return [pscustomobject]@{ ExitCode = -1; Output = ''; TimedOut = $true }
    }
    $stdout = $proc.StandardOutput.ReadToEnd()
    $stderr = $proc.StandardError.ReadToEnd()
    return [pscustomobject]@{ ExitCode = $proc.ExitCode; Output = ($stdout + $stderr).Trim(); TimedOut = $false }
}

# --- Docker probe -----------------------------------------------------------
$docker = [ordered]@{ attempted = $false; ready = $false; image = $ContainerImage; failures = $null; reason = $null; status = $null }
$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCmd) {
    $docker.reason = 'Docker CLI is not installed or not on PATH.'
} else {
    $docker.attempted = $true
    $infoResult = Invoke-DockerWithTimeout @('info', '--format', '"{{.ServerVersion}}"') 20
    if ($infoResult.TimedOut) {
        $docker.reason = 'Docker daemon did not respond within 20s (still starting up?). Treating Docker as unusable for this check; retry once Docker Desktop is fully up.'
    } elseif ($infoResult.ExitCode -ne 0) {
        $docker.reason = 'Docker daemon is not reachable (docker info failed). Is Docker Desktop running?'
    } else {
        $imageOld = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & docker image inspect $ContainerImage *> $null
        $imageExit = $LASTEXITCODE
        $ErrorActionPreference = $imageOld
        if ($imageExit -ne 0) {
            $docker.reason = "Image '$ContainerImage' has not been built. Run Setup/bootstrap/build-agenticbench-docker.ps1."
        } else {
            $doctorPath = Join-Path $rootPath 'Setup/bootstrap/doctor-agenticbench-docker.ps1'
            $doctor = Invoke-JsonScriptTolerant $doctorPath @('-ContainerImage', $ContainerImage, '-Root', $rootPath)
            $docker.status = $doctor.Parsed
            if ($doctor.Parsed) {
                $docker.ready = [bool]$doctor.Parsed.ready
                $docker.failures = $doctor.Parsed.failures
                if (-not $docker.ready) {
                    $failingIds = @($doctor.Parsed.checks | Where-Object { $_.status -eq 'FAIL' } | ForEach-Object { $_.id })
                    $docker.reason = "Docker isolation checks failing: $($failingIds -join ', ')."
                }
            } else {
                $docker.reason = "doctor-agenticbench-docker.ps1 did not produce parseable status: $($doctor.Raw)"
            }
        }
    }
}

# --- WSL probe (only if Docker is not usable, to avoid unnecessary WSL calls
# on machines that only run Docker; still runs whenever Docker is unusable so
# the message can name what's missing on both sides). ---
$wsl = [ordered]@{ attempted = $false; ready = $false; distro = $DistroName; failures = $null; reason = $null; status = $null }
if (-not $docker.ready) {
    $wsl.attempted = $true
    $doctorPath = Join-Path $rootPath 'Setup/bootstrap/doctor-agenticbench.ps1'
    $doctor = Invoke-JsonScriptTolerant $doctorPath @('-DistroName', $DistroName, '-Root', $rootPath)
    $wsl.status = $doctor.Parsed
    if ($doctor.Parsed) {
        $wsl.ready = [bool]$doctor.Parsed.ready
        $wsl.failures = $doctor.Parsed.failures
        if (-not $wsl.ready) {
            $failingIds = @($doctor.Parsed.checks | Where-Object { $_.status -eq 'FAIL' } | ForEach-Object { $_.id })
            $wsl.reason = "WSL isolation checks failing: $($failingIds -join ', ')."
        }
    } else {
        $wsl.reason = "doctor-agenticbench.ps1 did not produce parseable status: $($doctor.Raw)"
    }
}

$selected = if ($docker.ready) { 'docker' } elseif ($wsl.ready) { 'wsl' } else { 'none' }
$message = switch ($selected) {
    'docker' { "Docker backend ready (image=$ContainerImage)." }
    'wsl'    { "WSL backend ready (distro=$DistroName). Docker unusable: $($docker.reason)" }
    default  { "No isolation backend is ready. Docker: $($docker.reason) WSL: $($wsl.reason)" }
}

$result = [ordered]@{
    schema_version   = 1
    generated_at     = [datetimeoffset]::Now.ToString('o')
    selected_backend = $selected
    docker           = $docker
    wsl              = $wsl
    message          = $message
}

if ($Json) { $result | ConvertTo-Json -Depth 10 }
else { $result | ConvertTo-Json -Depth 10 }
if ($selected -eq 'none') { exit 1 }
exit 0
