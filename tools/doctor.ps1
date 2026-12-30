[CmdletBinding()]
param(
    [string]$TargetRepo = (Get-Location).Path,
    [switch]$Json
)

$ErrorActionPreference = "Stop"
$sourceRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "_python.ps1")
$checks = @()

# Every row is about the repository or about this machine. Machine rows (global pointers, installed commands,
# platform, execution policy, long paths, OneDrive) describe the operator's setup, not the repository or a
# release: tools/release-gate.ps1 -Mode promotion records them instead of blocking on them. This is the one list.
function Get-DoctorScope([string]$id) {
    if ($id -like 'global-*' -or $id -like 'command:*' -or $id -in @('onedrive', 'platform', 'powershell-execution-policy', 'windows-long-paths')) { return 'machine' }
    return 'repository'
}

function Add-Check([string]$id, [string]$status, [string]$message) {
    $script:checks += [pscustomobject]@{ id=$id; status=$status; message=$message; scope=(Get-DoctorScope $id) }
}

# The active objective is the one the stable manifest names (as preflight and the MCP server read it).
$objectivePath = "Objectives/active/OBJ-20260712-agentic-work-best-practices.json"
try {
    $named = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Runtime/stable/manifest.json") | ConvertFrom-Json).objective
    if ($named) { $objectivePath = [string]$named }
} catch {}
foreach ($path in @("Runtime/stable/manifest.json", "Core/runtime.md", "Router/catalog/modules.json", $objectivePath)) {
    $full = Join-Path $sourceRoot $path
    Add-Check "file:$path" $(if (Test-Path -LiteralPath $full) { "PASS" } else { "FAIL" }) $full
}

try {
    $manifest = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Runtime/stable/manifest.json") | ConvertFrom-Json
    Add-Check "stable-manifest" "PASS" "release=$($manifest.release), status=$($manifest.status)"
} catch { Add-Check "stable-manifest" "FAIL" $_.Exception.Message }

# A global pointer is required only for an agent installed on this machine (its CLI on PATH or its home folder
# present); a Claude-only or Codex-only engineer must not fail on the other one.
$globalPointers = @(
    @{ id="global-claude"; agent="Claude Code"; cli="claude"; home=Join-Path $HOME ".claude"; path=Join-Path $HOME ".claude/CLAUDE.md" },
    @{ id="global-codex"; agent="Codex"; cli="codex"; home=Join-Path $HOME ".codex"; path=Join-Path $HOME ".codex/AGENTS.md" }
)
foreach ($p in $globalPointers) {
    $cli = Get-Command $p.cli -ErrorAction SilentlyContinue
    $installed = [bool]$cli -or (Test-Path -LiteralPath $p.home)
    if (-not $installed) { Add-Check $p.id "INFO" "$($p.agent) not detected ($($p.cli) not on PATH, no $($p.home)); its global pointer is not required"; continue }
    if (-not (Test-Path -LiteralPath $p.path)) { Add-Check $p.id "FAIL" "missing: $($p.path) ($($p.agent) is installed; run setup.ps1 -GlobalPointers or tools/init.ps1 -Global)"; continue }
    $body = Get-Content -Raw -Encoding UTF8 -LiteralPath $p.path
    # init.ps1 writes the source root with forward slashes; older pointers have backslashes.
    $mentions = $body.Contains($sourceRoot) -or $body.Contains($sourceRoot.Replace('\', '/'))
    Add-Check $p.id $(if ($mentions) { "PASS" } else { "WARN" }) $(if ($mentions) { "points to source root" } else { "does not mention current source root" })
}

foreach ($command in @("git", "pwsh", "powershell", "node", "python", "python3", "jq", "npx")) {
    $found = Get-Command $command -ErrorAction SilentlyContinue
    Add-Check "command:$command" $(if ($found) { "PASS" } else { "INFO" }) $(if ($found) { $found.Source } else { "not found" })
}

if ($sourceRoot -match "OneDrive") { Add-Check "onedrive" "WARN" "Source root is under OneDrive; test file locks, sync conflicts, long paths and concurrent writers." }
if ($IsWindows -or $env:OS -eq "Windows_NT") {
    Add-Check "platform" "PASS" "Windows/PowerShell detected; Unix-only hooks require an explicit compatible runtime."
    $policy = Get-ExecutionPolicy
    Add-Check "powershell-execution-policy" $(if ($policy -eq "Restricted") { "WARN" } else { "PASS" }) "policy=$policy; use signed scripts or an explicitly scoped process-level bypass for trusted repo tooling"
    $longPaths = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -ErrorAction SilentlyContinue).LongPathsEnabled
    Add-Check "windows-long-paths" $(if ($longPaths -eq 1) { "PASS" } else { "WARN" }) "LongPathsEnabled=$longPaths; keep benchmark workspaces shallow or enable the Windows long-path policy"
}

try {
    $reviewed = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Research/sources/registry.json") | ConvertFrom-Json).sources
    $migrated = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Research/sources/claude-v1-migration.json") | ConvertFrom-Json).sources
    # The migrated corpus is frozen at 47; reviewing a migrated source puts its reviewed version in the
    # registry under the same id (Research/engine/new-candidate.ps1 merges the two by URL, the registry's
    # active entry winning). So: no duplicate URL inside either inventory, and a URL in both must carry
    # the same id there; one registered under two ids is reported by name.
    $dupReviewed = @($reviewed.url).Count - @($reviewed.url | Sort-Object -Unique).Count
    $dupMigrated = @($migrated.url).Count - @($migrated.url | Sort-Object -Unique).Count
    $migratedById = @{}; foreach ($m in @($migrated)) { $migratedById[[string]$m.url] = [string]$m.id }
    $overlap = @($reviewed | Where-Object { $migratedById.ContainsKey([string]$_.url) })
    $idMismatch = @($overlap | Where-Object { $migratedById[[string]$_.url] -ne [string]$_.id } | ForEach-Object { "$($_.id) (migration id $($migratedById[[string]$_.url]))" })
    $status = if (@($migrated).Count -ne 47 -or $dupReviewed -gt 0 -or $dupMigrated -gt 0) { "FAIL" } elseif ($idMismatch.Count) { "WARN" } else { "PASS" }
    $detail = "reviewed=$(@($reviewed).Count) migrated=$(@($migrated).Count) duplicates_within=$($dupReviewed + $dupMigrated) reviewed_from_migration=$($overlap.Count)"
    if ($idMismatch.Count) { $detail += "; same URL under two ids: " + ($idMismatch -join ", ") }
    Add-Check "source-memory" $status $detail
} catch { Add-Check "source-memory" "FAIL" $_.Exception.Message }

try {
    $providers = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Models/providers.json") | ConvertFrom-Json
    $profiles = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Models/profiles.json") | ConvertFrom-Json
    $expired = [datetimeoffset]::Now -gt ([datetimeoffset]$providers.expires_at)
    Add-Check "model-catalog" $(if ($expired) { "WARN" } else { "PASS" }) "profiles=$(@($profiles.profiles).Count) providers=$(@($providers.providers).Count) expires=$($providers.expires_at) recommendation_only=$($providers.policy.recommendation_only)"
} catch { Add-Check "model-catalog" "FAIL" $_.Exception.Message }

$target = Resolve-Path -LiteralPath $TargetRepo -ErrorAction SilentlyContinue
if (-not $target) { Add-Check "target-repo" "FAIL" "Target repository does not exist: $TargetRepo" }
else {
    $hasAgent = Test-Path -LiteralPath (Join-Path $target.Path "AGENTS.md")
    $hasClaude = Test-Path -LiteralPath (Join-Path $target.Path "CLAUDE.md")
    Add-Check "target-pointers" $(if ($hasAgent -and $hasClaude) { "PASS" } else { "WARN" }) "AGENTS=$hasAgent CLAUDE=$hasClaude"
}

# The agent-facing knowledge layer (Knowledge/). `awbp knowledge check` sorts what it finds (awbp/knowledge.py
# check_report) and prints "by kind: N broken, N drift, N coverage, N generated; N warnings" before its last line
# "N cards, M problems". BROKEN data (a missing card, an invalid field, a quote no longer at its source) means
# the layer can serve wrong answers: a strong warning. DRIFT only (a quoted section changed since review) means
# cards still serve their reviewed text and MCP answers name the pending cards: a mild warning. Read-only.
function Get-KnowledgeLayerCheck([string[]]$Lines, [int]$ExitCode) {
    $summary = @($Lines | Where-Object { $_ -match '^\d+ cards, \d+ problems' })[-1]
    if ($ExitCode -eq 0) { return [pscustomobject]@{ status = "PASS"; message = $summary } }
    $counts = @{ installed = 0; broken = 0; drift = 0; coverage = 0; generated = 0 }
    $byKind = @($Lines | Where-Object { $_ -match '^by kind: ' })[-1]
    if ($byKind) {
        foreach ($m in [regex]::Matches($byKind, '(\d+) (installed|broken|drift|coverage|generated)\b')) { $counts[$m.Groups[2].Value] = [int]$m.Groups[1].Value }
    }
    $fails = @($Lines | Where-Object { $_ -like 'FAIL *' } | ForEach-Object { $_.Substring(5) })
    $kindText = if ($byKind) { $byKind.Substring(9) } else { "no 'by kind' line" }
    $parts = @()
    if ($counts.broken -gt 0 -or $counts.installed -gt 0) {
        $parts += "BROKEN DATA: $($counts.broken + $counts.installed) problem(s) mean the layer can serve wrong answers (a missing card, an invalid field, or a quote no longer at its source); first: $($fails[0]). Fix each in Knowledge/data/cards (correct the quote or locator, or restore the source), then python -B awbp/awbp.py knowledge ack <card> and python -B awbp/awbp.py knowledge build"
    }
    if ($counts.drift -gt 0) {
        $firstDrift = @($fails | Where-Object { $_ -match 'changed since it was reviewed' })[0]
        $lead = if ($parts.Count) { "Also drift" } else { "Drift only" }
        $parts += "${lead}: $($counts.drift) quoted source section(s) changed since review; the cards still serve their reviewed text and MCP answers name the pending cards$(if ($firstDrift) { "; first: $firstDrift" }). Re-read each changed source and, where the card still holds, python -B awbp/awbp.py knowledge ack <card>"
    }
    if ($counts.coverage -gt 0) { $parts += "$($counts.coverage) coverage gap(s): a Core section or release note no card cites; cite it in a card or list it in Knowledge/data/exclusions.json" }
    if ($counts.generated -gt 0) { $parts += "$($counts.generated) rendered file(s) out of date: python -B awbp/awbp.py knowledge build" }
    if (-not $parts.Count) { $parts += "knowledge check exited $ExitCode; first: $($fails[0])" }
    return [pscustomobject]@{ status = "WARN"; message = "$summary ($kindText). " + ($parts -join ". ") + "." }
}
$awbp = Join-Path $sourceRoot "awbp/awbp.py"
$py = Get-EGPython -Optional
if (-not $py) { Add-Check "knowledge-layer" "INFO" "no Python 3.11+ found (python3, python, py -3); cannot run awbp knowledge check" }
elseif (-not (Test-Path -LiteralPath $awbp)) { Add-Check "knowledge-layer" "WARN" "missing: $awbp" }
else {
    try {
        $out = @(& $py.Path @($py.Arguments) -B $awbp knowledge check | ForEach-Object { "$_" })
        $knowledge = Get-KnowledgeLayerCheck $out $LASTEXITCODE
        Add-Check "knowledge-layer" $knowledge.status $knowledge.message
    } catch { Add-Check "knowledge-layer" "WARN" "knowledge check could not run: $($_.Exception.Message)" }
}

$contractChars =(Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Claude/OPERATING_CONTRACT.md")).Length + (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $sourceRoot "Codex/OPERATING_CONTRACT.md")).Length
Add-Check "legacy-contract-size" $(if ($contractChars -gt 30000) { "WARN" } else { "PASS" }) "$contractChars characters; long contracts are reference-only until routed"

$fail = @($checks | Where-Object { $_.status -eq "FAIL" }).Count
$warn = @($checks | Where-Object { $_.status -eq "WARN" }).Count
$repoFail = @($checks | Where-Object { $_.status -eq "FAIL" -and $_.scope -eq "repository" }).Count
$result = [ordered]@{ source_root=$sourceRoot; target_repo=$TargetRepo; passed=($fail -eq 0); failures=$fail; warnings=$warn; repository_passed=($repoFail -eq 0); repository_failures=$repoFail; checks=$checks }
if ($Json) { $result | ConvertTo-Json -Depth 6 }
else {
    foreach ($c in $checks) { Write-Host ("[{0}] {1}: {2}" -f $c.status, $c.id, $c.message) }
    Write-Host "Doctor result: failures=$fail warnings=$warn"
}
if ($fail -gt 0) { exit 2 }
exit 0
