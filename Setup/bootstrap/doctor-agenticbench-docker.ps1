[CmdletBinding()]
param(
    [string]$ContainerImage = 'agenticbench:local',
    [string]$OutputPath,
    [string]$Root
)

# Docker-backend sibling of Setup/bootstrap/doctor-agenticbench.ps1. Checks the
# SAME isolation properties, translated to Docker terms, and writes the same
# machine-readable status JSON shape (schema_version, backend id, ready,
# failures, checks[]) so downstream tooling (see
# Evals/adapters/select-isolation-backend.ps1 and tools/preflight.ps1) can
# treat either backend uniformly.
#
# Every check here actually runs a throwaway container and inspects it with
# `docker inspect` / `docker exec` -- it never just reads the Dockerfile and
# assumes the build did what it says.

$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$rootPath = (Resolve-Path -LiteralPath $Root).Path
if (-not $OutputPath) { $OutputPath = Join-Path $rootPath 'Evals/local/agenticbench-docker-status.json' }
$checks = @()

function Add-Check([string]$Id, [bool]$Passed, [string]$Message) {
    $script:checks += [ordered]@{ id = $Id; status = if ($Passed) { 'PASS' } else { 'FAIL' }; message = $Message }
}

function Invoke-Docker([string[]]$DockerArguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $output = & docker @DockerArguments 2>&1 | Out-String
    $exitCode = $LASTEXITCODE
    $ErrorActionPreference = $old
    return [pscustomobject]@{ ExitCode = $exitCode; Output = $output.Trim() }
}

function Test-DockerInfoWithTimeout([int]$TimeoutSeconds = 20) {
    # A warming-up Docker Desktop backend can make `docker info` hang instead
    # of failing fast. Bound the wait so this doctor script never hangs.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'docker'
    $psi.Arguments = 'info --format "{{.ServerVersion}}"'
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $proc = [System.Diagnostics.Process]::Start($psi)
    $exited = $proc.WaitForExit($TimeoutSeconds * 1000)
    if (-not $exited) { try { $proc.Kill() } catch {}; return $false }
    return ($proc.ExitCode -eq 0)
}

$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
$dockerAvailable = $false
if ($dockerCmd) {
    $dockerAvailable = Test-DockerInfoWithTimeout 20
}
Add-Check 'docker-available' $dockerAvailable $(if ($dockerAvailable) { 'docker info succeeded' } else { 'docker CLI missing or daemon unreachable' })

$imageExists = $false
if ($dockerAvailable) {
    $imageInspect = Invoke-Docker @('image', 'inspect', $ContainerImage)
    $imageExists = ($imageInspect.ExitCode -eq 0)
}
Add-Check 'image-present' $imageExists $ContainerImage

$testContainer = 'agenticbench-doctor-' + [guid]::NewGuid().ToString('N').Substring(0, 12)
$mountTestContainer = 'agenticbench-doctor-mount-' + [guid]::NewGuid().ToString('N').Substring(0, 12)
$authTestContainer = 'agenticbench-doctor-auth-' + [guid]::NewGuid().ToString('N').Substring(0, 12)
$tempWorkspace = $null

if ($dockerAvailable -and $imageExists) {
    try {
        # --- A single long-lived, unmounted throwaway container for identity,
        # capability, tool and privilege checks. ---
        $run = Invoke-Docker @('run', '-d', '--name', $testContainer, '--cap-drop=ALL', '--security-opt', 'no-new-privileges', $ContainerImage, 'sleep', '120')
        if ($run.ExitCode -ne 0) { throw "Could not start throwaway container: $($run.Output)" }

        $user = Invoke-Docker @('exec', $testContainer, 'id', '-un')
        Add-Check 'dedicated-user' ($user.ExitCode -eq 0 -and $user.Output -eq 'agenticbench') $user.Output

        $groups = Invoke-Docker @('exec', $testContainer, 'id', '-nG')
        Add-Check 'unprivileged-groups' ($groups.ExitCode -eq 0 -and $groups.Output -eq 'agenticbench') $groups.Output

        $homeMode = Invoke-Docker @('exec', $testContainer, 'stat', '-c', '%a', '/home/agenticbench')
        Add-Check 'private-home' ($homeMode.ExitCode -eq 0 -and $homeMode.Output -eq '700') $homeMode.Output

        $sudoBin = Invoke-Docker @('exec', $testContainer, 'sh', '-c', 'test -e /usr/bin/sudo -o -e /usr/sbin/sudo && echo present || echo absent')
        Add-Check 'sudo-absent' ($sudoBin.ExitCode -eq 0 -and $sudoBin.Output -eq 'absent') $sudoBin.Output

        $sudoPath = Invoke-Docker @('exec', $testContainer, 'sh', '-c', 'command -v sudo >/dev/null 2>&1 && echo present || echo absent')
        Add-Check 'sudo-not-on-path' ($sudoPath.ExitCode -eq 0 -and $sudoPath.Output -eq 'absent') $sudoPath.Output

        $dockerSock = Invoke-Docker @('exec', $testContainer, 'sh', '-c', 'test -e /var/run/docker.sock && echo present || echo absent')
        Add-Check 'docker-socket-absent' ($dockerSock.ExitCode -eq 0 -and $dockerSock.Output -eq 'absent') 'Docker socket must never be reachable from inside the container'

        $codex = Invoke-Docker @('exec', $testContainer, '/home/agenticbench/.local/bin/codex', '--version')
        Add-Check 'codex-cli' ($codex.ExitCode -eq 0 -and $codex.Output -match '^codex-cli ') $codex.Output

        $claude = Invoke-Docker @('exec', $testContainer, '/home/agenticbench/.local/bin/claude', '--version')
        Add-Check 'claude-cli' ($claude.ExitCode -eq 0 -and $claude.Output -match 'Claude Code') $claude.Output

        $runtime = Invoke-Docker @('exec', $testContainer, 'test', '-x', '/opt/agenticbench/bin/agenticbench-run-provider.sh')
        Add-Check 'root-owned-runtime' ($runtime.ExitCode -eq 0) '/opt/agenticbench/bin'

        $runtimeOwner = Invoke-Docker @('exec', $testContainer, 'stat', '-c', '%U:%G', '/opt/agenticbench/bin/agenticbench-run-provider.sh')
        Add-Check 'runtime-scripts-root-owned' ($runtimeOwner.ExitCode -eq 0 -and $runtimeOwner.Output -eq 'root:root') $runtimeOwner.Output

        # --- Inspect the container itself: no root user, no privileged mode,
        # no added capabilities, and (since we passed none) no bind mounts at
        # all beyond the image's own layers. ---
        $inspectUser = Invoke-Docker @('inspect', '--format', '{{.Config.User}}', $testContainer)
        Add-Check 'image-default-user-non-root' ($inspectUser.ExitCode -eq 0 -and $inspectUser.Output -eq 'agenticbench') $inspectUser.Output

        $inspectPrivileged = Invoke-Docker @('inspect', '--format', '{{.HostConfig.Privileged}}', $testContainer)
        Add-Check 'not-privileged' ($inspectPrivileged.ExitCode -eq 0 -and $inspectPrivileged.Output -eq 'false') $inspectPrivileged.Output

        $inspectCapAdd = Invoke-Docker @('inspect', '--format', '{{.HostConfig.CapAdd}}', $testContainer)
        $capAddEmpty = ($inspectCapAdd.ExitCode -eq 0 -and ($inspectCapAdd.Output -eq '[]' -or $inspectCapAdd.Output -eq '<no value>' -or [string]::IsNullOrWhiteSpace($inspectCapAdd.Output)))
        Add-Check 'no-added-capabilities' $capAddEmpty $inspectCapAdd.Output

        $inspectMountsBare = Invoke-Docker @('inspect', '--format', '{{json .Mounts}}', $testContainer)
        $bareMounts = $null
        if ($inspectMountsBare.ExitCode -eq 0) { try { $bareMounts = $inspectMountsBare.Output | ConvertFrom-Json } catch { $bareMounts = $null } }
        Add-Check 'no-unintended-mounts-bare-container' ($inspectMountsBare.ExitCode -eq 0 -and @($bareMounts).Count -eq 0) $inspectMountsBare.Output

        # --- Second throwaway container: bind-mount exactly one scratch
        # directory at the fixed workspace path, and prove that is the ONLY
        # mount, its source is exactly that directory (never the repo root,
        # never a drive root), and it is read-write for the run. ---
        $tempWorkspace = Join-Path ([IO.Path]::GetTempPath()) ('agenticbench-doctor-ws-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force -Path $tempWorkspace | Out-Null
        $mountRun = Invoke-Docker @('run', '-d', '--name', $mountTestContainer, '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '-v', "${tempWorkspace}:/srv/agenticbench/workspace", $ContainerImage, 'sleep', '60')
        if ($mountRun.ExitCode -ne 0) { throw "Could not start mount-test container: $($mountRun.Output)" }
        $mountsJson = Invoke-Docker @('inspect', '--format', '{{json .Mounts}}', $mountTestContainer)
        $mounts = $null
        if ($mountsJson.ExitCode -eq 0) { try { $mounts = @($mountsJson.Output | ConvertFrom-Json) } catch { $mounts = @() } }
        $rootPathLower = $rootPath.ToLowerInvariant()
        $onlyOneScopedMount = $false
        if ($mounts -and $mounts.Count -eq 1) {
            $src = [string]$mounts[0].Source
            $srcNormalized = $src -replace '/', '\'
            $notRepoRoot = -not ($srcNormalized.ToLowerInvariant() -eq $rootPathLower -or $rootPathLower.StartsWith($srcNormalized.ToLowerInvariant()))
            $notDriveRoot = ($srcNormalized.TrimEnd('\').Length -gt 3)
            $isTempWorkspace = ($srcNormalized.TrimEnd('\').ToLowerInvariant() -eq $tempWorkspace.TrimEnd('\').ToLowerInvariant())
            $onlyOneScopedMount = $isTempWorkspace -and $notRepoRoot -and $notDriveRoot -and $mounts[0].RW -eq $true
        }
        Add-Check 'workspace-mount-scoped-to-single-run-dir' $onlyOneScopedMount ($mountsJson.Output)

        $noSockMount = -not (@($mounts | Where-Object { [string]$_.Source -match 'docker\.sock' -or [string]$_.Destination -match 'docker\.sock' }).Count)
        Add-Check 'no-docker-socket-mount' $noSockMount 'no mount references docker.sock'

        # --- Auth checks against the two named, backend-exclusive volumes.
        # These volumes hold ONLY that CLI's config directory and are never a
        # host bind mount of a real ~/.codex or ~/.claude. ---
        $authRun = Invoke-Docker @('run', '-d', '--name', $authTestContainer, '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
            '-v', 'agenticbench-codex-home:/home/agenticbench/.codex',
            '-v', 'agenticbench-claude-home:/home/agenticbench/.claude',
            $ContainerImage, 'sleep', '60')
        if ($authRun.ExitCode -ne 0) { throw "Could not start auth-test container: $($authRun.Output)" }

        $codexAuth = Invoke-Docker @('exec', $authTestContainer, '/home/agenticbench/.local/bin/codex', 'login', 'status')
        Add-Check 'codex-auth' ($codexAuth.ExitCode -eq 0) $(if ($codexAuth.ExitCode -eq 0) { 'authenticated' } else { 'login required' })

        $claudeAuth = Invoke-Docker @('exec', $authTestContainer, '/home/agenticbench/.local/bin/claude', 'auth', 'status', '--json')
        $claudeLoggedIn = $false
        if ($claudeAuth.ExitCode -eq 0) {
            try { $claudeLoggedIn = [bool](($claudeAuth.Output | ConvertFrom-Json).loggedIn) } catch { $claudeLoggedIn = $false }
        }
        Add-Check 'claude-auth' $claudeLoggedIn $(if ($claudeLoggedIn) { 'authenticated' } else { 'login required' })

        $authMountsJson = Invoke-Docker @('inspect', '--format', '{{json .Mounts}}', $authTestContainer)
        $authMounts = @()
        if ($authMountsJson.ExitCode -eq 0) { try { $authMounts = @($authMountsJson.Output | ConvertFrom-Json) } catch { $authMounts = @() } }
        $namedVolumesOnly = ($authMounts.Count -eq 2 -and @($authMounts | Where-Object { $_.Type -eq 'volume' -and $_.Name -in @('agenticbench-codex-home', 'agenticbench-claude-home') }).Count -eq 2)
        Add-Check 'credential-volumes-are-named-docker-volumes' $namedVolumesOnly $authMountsJson.Output
    } finally {
        Invoke-Docker @('rm', '-f', $testContainer) | Out-Null
        Invoke-Docker @('rm', '-f', $mountTestContainer) | Out-Null
        Invoke-Docker @('rm', '-f', $authTestContainer) | Out-Null
        if ($tempWorkspace -and (Test-Path -LiteralPath $tempWorkspace)) { Remove-Item -LiteralPath $tempWorkspace -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

$failures = @($checks | Where-Object status -eq 'FAIL').Count
$result = [ordered]@{
    schema_version = 1
    generated_at   = [datetimeoffset]::Now.ToString('o')
    backend        = 'docker'
    image          = $ContainerImage
    ready          = ($failures -eq 0)
    failures       = $failures
    checks         = $checks
}

$parent = Split-Path -Parent $OutputPath
if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
$result | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
$result | ConvertTo-Json -Depth 8
if ($failures) { exit 1 }
