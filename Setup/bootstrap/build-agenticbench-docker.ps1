[CmdletBinding()]
param(
    [string]$Tag = 'agenticbench:local',
    [string]$Root,
    [switch]$NoCache
)

# Builds the Docker-based AgenticBench isolation image (see
# Setup/bootstrap/Dockerfile.agenticbench for the security contract it
# implements). This is additive to, not a replacement for, the WSL distro
# built by Setup/bootstrap/provision-agenticbench.sh.
#
# Idempotent: re-running rebuilds/retags the same image; Docker's layer cache
# makes an unchanged rebuild cheap unless -NoCache is passed.

$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$rootPath = (Resolve-Path -LiteralPath $Root).Path
$bootstrapDir = Join-Path $rootPath 'Setup/bootstrap'
$dockerfile = Join-Path $bootstrapDir 'Dockerfile.agenticbench'
if (-not (Test-Path -LiteralPath $dockerfile)) { throw "Dockerfile not found: $dockerfile" }

$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCmd) { throw 'Docker CLI is not available on PATH.' }

$buildArgs = @('build', '-f', $dockerfile, '-t', $Tag)
if ($NoCache) { $buildArgs += '--no-cache' }
$buildArgs += $bootstrapDir

Write-Host "docker $($buildArgs -join ' ')"
& docker @buildArgs
$exitCode = $LASTEXITCODE
if ($exitCode -ne 0) { throw "docker build failed with exit code $exitCode." }

$inspect = & docker image inspect $Tag 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "Built image '$Tag' but 'docker image inspect' could not find it: $inspect" }

[ordered]@{
    schema_version = 1
    image          = $Tag
    dockerfile     = $dockerfile
    context        = $bootstrapDir
    built          = $true
    built_at       = [datetimeoffset]::Now.ToString('o')
} | ConvertTo-Json -Depth 4
