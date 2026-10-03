[CmdletBinding()]
param(
    [string]$Task,
    [string]$Repo = (Get-Location).Path,
    [string[]]$ChangedPath = @(),
    [string]$CatalogPath,
    [string]$OutputPath,
    [switch]$NoWrite,
    [switch]$Adaptive,
    [string]$TaskFile,
    # Must match awbp/adaptive_router.py MODE_RANK (prepare_or_route.py --force-mode choices).
    [ValidateSet('lite','standard','critical')][string]$ForceMode
)

$ErrorActionPreference = "Stop"
$sourceRoot = Split-Path -Parent $PSScriptRoot

# ---------------------------------------------------------------------------
# Adaptive path (additive, promoted from candidate 2026-07-14-adaptive-agent-
# modes-v2). The classic keyword router below remains this script's default
# (awbp task uses the adaptive one); -Adaptive shells to awbp/prepare_or_route.py and returns
# its JSON. The mode ladder is a COST ladder plus governance controls (human
# gate on critical consequence, durable checkpoints, spec-freeze); it is NOT a
# correctness-lift claim - see Setup/adaptive-modes.md.
# ---------------------------------------------------------------------------
if ($Adaptive) {
    if (-not $Task -and -not $TaskFile) { throw "-Adaptive requires -Task or -TaskFile." }
    . (Join-Path $PSScriptRoot '_python.ps1')
    try { $python = Get-EGPython } catch { throw "The adaptive path needs Python: $($_.Exception.Message) Or use the classic path (omit -Adaptive)." }
    $repoPath = (Resolve-Path -LiteralPath $Repo).Path
    $pyArgs = @((Join-Path $sourceRoot 'awbp/prepare_or_route.py'), '--workspace', $repoPath)
    if ($TaskFile) { $pyArgs += @('--task-file', $TaskFile) } else { $pyArgs += @('--task', $Task) }
    foreach ($path in $ChangedPath) { $pyArgs += @('--changed-path', $path) }
    # ValidateSet ignores case (-ForceMode Lite passes it); prepare_or_route.py's --force-mode choices are lower case.
    if ($ForceMode) { $pyArgs += @('--force-mode', $ForceMode.ToLowerInvariant()) }
    if ($NoWrite) {
        $pyArgs += '--route-only'
    } else {
        if (-not $OutputPath) { $OutputPath = Join-Path $repoPath '.agentic' }
        $output = [IO.Path]::GetFullPath($OutputPath)
        if (-not ($output -eq (Join-Path $repoPath '.agentic') -or $output.StartsWith($repoPath + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase))) { throw 'Adaptive context output must remain inside the target repository.' }
        $pyArgs += @('--output-dir', $output)
    }
    & $python.Path @($python.Arguments) @pyArgs
    exit $LASTEXITCODE
}

if (-not $Task) { throw "-Task is required." }
if ($ForceMode) { throw "-ForceMode is only valid with -Adaptive." }
if (-not $CatalogPath) { $CatalogPath = Join-Path $sourceRoot "Router/catalog/modules.json" }
$catalog = Get-Content -Raw -Encoding UTF8 -LiteralPath $CatalogPath | ConvertFrom-Json
$text = $Task.ToLowerInvariant()

# The task-risk phrase lists are read from awbp/risk-signals.json (contract C2 of the 2026-09-28 org-readiness
# round), the one file both routers and the execution strategy read; this router uses the vocabularies named
# below. A missing file or vocabulary stops routing with an error instead of routing every task as riskless.
$signalsPath = Join-Path $sourceRoot "awbp/risk-signals.json"
if (-not (Test-Path -LiteralPath $signalsPath)) { throw "Routing vocabularies not found: $signalsPath (awbp/risk-signals.json)." }
$vocabularies = (Get-Content -Raw -Encoding UTF8 -LiteralPath $signalsPath | ConvertFrom-Json).vocabularies
function Get-Vocabulary([string]$Name) {
    $property = if ($vocabularies) { $vocabularies.PSObject.Properties[$Name] } else { $null }
    $phrases = if ($property) { @($property.Value | ForEach-Object { [string]$_ } | Where-Object { $_ }) } else { @() }
    if ($phrases.Count -eq 0) { throw "Routing vocabulary '$Name' is missing or empty in $signalsPath." }
    return ,$phrases
}

function Test-Term([string]$value, [string]$term) {
    $lower = $term.ToLowerInvariant()
    if ($lower.Contains(" ")) {
        $words = @($lower -split '\s+' | Where-Object { $_ } | ForEach-Object { [regex]::Escape($_) })
        $phrase = $words -join '\s+'
        return [regex]::IsMatch($value, "(?<![a-z0-9_-])(?:$phrase)(?![a-z0-9_-])")
    }
    $variants = @($lower)
    if ($lower -match '[^aeiou]y$') { $variants += ($lower.Substring(0, $lower.Length - 1) + 'ies') }
    elseif ($lower -match '(s|x|z|ch|sh)$') { $variants += ($lower + 'es') }
    else { $variants += ($lower + 's') }
    $pattern = @($variants | Sort-Object -Unique | ForEach-Object { [regex]::Escape($_) }) -join '|'
    return [regex]::IsMatch($value, "(?<![a-z0-9_-])(?:$pattern)(?![a-z0-9_-])")
}

function Test-Any([string]$value, [string[]]$needles) {
    foreach ($needle in $needles) { if (Test-Term $value $needle) { return $true } }
    return $false
}

$taskType = if (Test-Any $text (Get-Vocabulary "classic.task-type.bugfix")) { "bugfix" }
    elseif (Test-Any $text (Get-Vocabulary "classic.task-type.refactor")) { "refactor" }
    elseif (Test-Any $text (Get-Vocabulary "classic.task-type.research")) { "research" }
    elseif (Test-Any $text (Get-Vocabulary "classic.task-type.review")) { "review" }
    elseif (Test-Any $text (Get-Vocabulary "classic.task-type.migration")) { "migration" }
    else { "feature-or-change" }

$riskFactors = New-Object System.Collections.Generic.List[string]
$riskMap = [ordered]@{
    # 'security' is one vocabulary shared with awbp/adaptive_router.py; the others are this router's own.
    "security" = Get-Vocabulary "security"
    "payments" = Get-Vocabulary "classic.payments"
    "production" = Get-Vocabulary "classic.production"
    "data-loss" = Get-Vocabulary "classic.data-loss"
    "external-side-effects" = Get-Vocabulary "classic.external-side-effects"
}
foreach ($entry in $riskMap.GetEnumerator()) { if (Test-Any $text $entry.Value) { $riskFactors.Add($entry.Key) } }
$risk = if ($riskFactors -contains "security" -or $riskFactors -contains "payments" -or $riskFactors -contains "data-loss") { "high" }
    elseif ($riskFactors.Count -gt 0) { "medium" } else { "low" }

$mechanicalLowRisk = $risk -eq "low" -and (Test-Any $text (Get-Vocabulary "classic.mechanical-low-risk"))
$modelProfile = if ($mechanicalLowRisk) { "fast-low-risk" }
    elseif ($taskType -eq "research") { "research-synthesizer" }
    elseif ($taskType -eq "review" -and $risk -eq "high") { "adversarial-review" }
    elseif ($risk -eq "high") { "architecture-high-risk" }
    elseif ($taskType -in @("refactor", "migration", "bugfix")) { "deep-implementation" }
    else { "balanced-daily" }

$scored = @()
foreach ($module in $catalog.modules) {
    $score = if ($module.always) { 1000 } else { 0 }
    $reasons = New-Object System.Collections.Generic.List[string]
    if ($module.always) { $reasons.Add("always-on routed gate") }
    foreach ($keyword in $module.keywords) {
        if (Test-Term $text $keyword) { $score += 3; $reasons.Add("task keyword: $keyword") }
    }
    foreach ($path in $ChangedPath) {
        $normPath = $path -replace '\\', '/'
        foreach ($pattern in $module.path_patterns) {
            if ($normPath -like $pattern) { $score += 2; $reasons.Add("path match: $pattern") }
        }
    }
    # Security favors recall: security/payments always pull the security module, and
    # destructive data operations (data-loss factor: migration/backfill/drop/delete data)
    # do too. The data-loss keywords are qualified phrases, so benign edits like
    # "delete the unused import" do not match and do not load security.
    if ($module.id -eq "security-boundaries" -and ($riskFactors -contains "security" -or $riskFactors -contains "payments" -or $riskFactors -contains "data-loss")) { $score += 10; $reasons.Add("risk factor recall: security/payments/data-loss") }
    if ($score -gt 0) {
        $scored += [pscustomobject]@{ module = $module; score = $score; reasons = @($reasons) }
    }
}

$rankOrder = @(@{Expression={-$_.score}}, @{Expression={-$_.module.priority}}, @{Expression={$_.module.id}})
$sorted = @($scored | Sort-Object $rankOrder)
$maxModules = $catalog.context_budget.max_modules
$hardLimit = $catalog.context_budget.hard_limit_characters
function Get-ModuleSize($module) {
    $modulePath = Join-Path $sourceRoot $module.path
    if (Test-Path -LiteralPath $modulePath) { return (Get-Item -LiteralPath $modulePath).Length }
    return 0
}
$selected = @()
$totalCharacters = 0
foreach ($item in $sorted) {
    if ($selected.Count -ge $maxModules) { break }
    $isAlways = [bool]$item.module.always
    $moduleSize = Get-ModuleSize $item.module
    if (-not $isAlways -and $hardLimit -and (($totalCharacters + $moduleSize) -gt $hardLimit)) { break }
    $totalCharacters += $moduleSize
    $selected += $item
}
$selected = @($selected)

# Reserved security slot (owner decision 2026-09-28; same rule as awbp/adaptive_router.py).
# The security signal is this router's own: security-boundaries scored above zero, i.e. one of
# its catalog keywords or path patterns, or the security/payments/data-loss risk-factor recall
# above. With a signal, security-boundaries is always selected: while the module budget or the
# character hard limit is full, the lowest-ranked non-always module is displaced. With no signal,
# nothing below runs and the selection is unchanged. Since release 0.7.3 the Stable catalog marks
# security-boundaries always on, so this slot only acts for a catalog passed with -CatalogPath that does not.
$securityItem = @($scored | Where-Object { $_.module.id -eq "security-boundaries" }) | Select-Object -First 1
if ($securityItem -and -not @($selected | Where-Object { $_.module.id -eq "security-boundaries" }).Count) {
    $securitySize = Get-ModuleSize $securityItem.module
    $displaced = @()
    while (($selected.Count -ge $maxModules) -or ($hardLimit -and (($totalCharacters + $securitySize) -gt $hardLimit))) {
        $displaceable = @($selected | Where-Object { -not $_.module.always })
        if ($displaceable.Count -eq 0) { break }
        $victim = $displaceable[-1]   # $selected keeps the rank order, so the last one ranks lowest
        $selected = @($selected | Where-Object { $_.module.id -ne $victim.module.id })
        $totalCharacters -= (Get-ModuleSize $victim.module)
        $displaced += $victim.module.id
    }
    $note = "reserved security slot (security signal)"
    if ($displaced.Count -gt 0) { $note += "; displaced " + ($displaced -join ", ") }
    $securityItem.reasons = @($securityItem.reasons) + @($note)
    $totalCharacters += $securitySize
    $selected = @(@($selected) + @($securityItem) | Sort-Object $rankOrder)
}
$rejected = @($catalog.modules | Where-Object { $_.id -notin @($selected.module.id) } | ForEach-Object { $_.id })

# Confidence derives from match strength, not module count.
$nonAlwaysScores = @($selected | Where-Object { -not $_.module.always } | ForEach-Object { $_.score })
$topScore = if ($nonAlwaysScores.Count -gt 0) { ($nonAlwaysScores | Measure-Object -Maximum).Maximum } else { 0 }
# Risk aligned: security-boundaries was selected for a reason of its own (a keyword, a path or the risk-factor
# recall), not only because it is always on (release 0.7.3); an always-on module scores exactly 1000.
$riskModuleLoaded = @($selected | Where-Object { $_.module.id -eq "security-boundaries" -and $_.score -gt $(if ($_.module.always) { 1000 } else { 0 }) }).Count -gt 0
$riskAligned = ($riskFactors.Count -gt 0 -and $riskModuleLoaded)
$routingConfidence = if (($topScore -ge 6 -and $riskAligned) -or $topScore -ge 9) { "high" }
    elseif ($topScore -ge 3) { "medium" }
    else { "low" }
$pack = [ordered]@{
    schema_version = 1
    generated_at = (Get-Date).ToString("o")
    task = $Task
    repo = (Resolve-Path -LiteralPath $Repo).Path
    fingerprint = [ordered]@{
        task_type = $taskType
        risk = $risk
        risk_factors = @($riskFactors)
        changed_paths = @($ChangedPath)
    }
    core = "Core/runtime.md"
    selected_modules = @($selected | ForEach-Object { [ordered]@{ id=$_.module.id; path=$_.module.path; score=$_.score; reasons=$_.reasons } })
    rejected_modules = $rejected
    context_budget = $catalog.context_budget
    selected_characters = $totalCharacters
    model_routing = [ordered]@{
        capability_profile = $modelProfile
        recommendation_only = $true
        note = "Resolve through tools/model-route.ps1; never persist the user's default model."
    }
    routing_confidence = $routingConfidence
}

$json = $pack | ConvertTo-Json -Depth 10
if (-not $NoWrite) {
    # Default: the target repository's own .agentic/ folder, as the adaptive path does, never the shared
    # Earned Green checkout (a pack holds the task text and local paths).
    if (-not $OutputPath) { $OutputPath = Join-Path (Resolve-Path -LiteralPath $Repo).Path ".agentic/context-pack.json" }
    $parent = Split-Path -Parent $OutputPath
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    Set-Content -LiteralPath $OutputPath -Value $json -Encoding UTF8
}
$json
