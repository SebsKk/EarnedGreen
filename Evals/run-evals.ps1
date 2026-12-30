[CmdletBinding()]
param(
    [ValidateSet("routing", "validate")][string]$Mode = "routing",
    [string]$CasesPath = "Evals/cases.json",
    [string]$OutputPath
)

$ErrorActionPreference = "Stop"
. (Join-Path (Split-Path -Parent $PSScriptRoot) 'tools/_python.ps1'); $psExe = Get-EGPowerShell   # the running PowerShell, not the literal 'powershell' (absent on macOS/Linux)
$root = Split-Path -Parent $PSScriptRoot
$cases = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root $CasesPath) | ConvertFrom-Json).cases
$results = @()

foreach ($case in $cases) {
    if ($Mode -eq "validate") {
        $passed = $case.id -and $case.task -and $case.required_modules -and $case.hidden_grader
        $results += [pscustomobject]@{ id=$case.id; passed=[bool]$passed; missing=@() }
        continue
    }
    $routeText = & $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "tools/route.ps1") -Task $case.task -Repo $root -NoWrite
    $route = $routeText | ConvertFrom-Json
    $selected = @($route.selected_modules.id)
    $missing = @($case.required_modules | Where-Object { $_ -notin $selected })
    $forbidden = @($case.forbidden_modules | Where-Object { $_ -in $selected })
    $results += [pscustomobject]@{
        id = $case.id
        passed = ($missing.Count -eq 0 -and $forbidden.Count -eq 0)
        selected = $selected
        missing = $missing
        forbidden_selected = $forbidden
        confidence = $route.routing_confidence
    }
}

$failed = @($results | Where-Object { -not $_.passed }).Count
$report = [ordered]@{
    schema_version=1
    run_at=(Get-Date).ToString("o")
    mode=$Mode
    cases=$results.Count
    passed=$results.Count-$failed
    failed=$failed
    results=$results
}
if (-not $OutputPath) { $OutputPath = Get-EGReportPath 'routing' }   # the temp folder; pass -OutputPath to keep it as evidence
$reportJson = ConvertTo-EGPortableText -Text ($report | ConvertTo-Json -Depth 10) -Root $root   # portable (<earned-green>, <temp>, ~): a report kept as evidence names no machine
$reportJson | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
$reportJson
if ($failed -gt 0) { exit 1 }
exit 0
