# Admission mirror for the self-tests. Dot-source it; it defines one function and runs nothing on load.
#
# The campaign builders and approve-benchmark-stage.ps1 admit a fixture only when <root>/Evals/reports holds a
# fresh outcome-harness validity record for it (Evals/tools/fixture-admission.ps1). test-benchmark-safety.ps1 and
# test-real-world-battery.ps1 build and approve campaigns over the real fixtures to test that lifecycle, and used
# to regenerate any stale record into the checkout, which dirtied every fresh clone (git gives every file the
# checkout time, so every tracked record is older than its fixture). They now run the builders with -Root set to
# a mirror made here: a scratch copy of what admission and the builders read, holding its own fresh records.
# The checkout is only read.

function New-EGAdmissionMirror {
    [CmdletBinding()]
    param(
        # The checkout whose fixtures are mirrored.
        [Parameter(Mandatory = $true)][string]$RootPath,
        # An empty scratch folder to build the mirror in.
        [Parameter(Mandatory = $true)][string]$Destination,
        # The fixtures that must be admitted in the mirror.
        [Parameter(Mandatory = $true)][string[]]$FixtureIds,
        # Further files the builder reads, relative to the root (for example an evidence report).
        [string[]]$ExtraFiles = @()
    )
    # Evals/fixtures and Evals/baselines are what admission and the builders read; Evals/tools and
    # Evals/adapters hold the harness files the builders pin by hash. Copy-Item keeps each file's write time,
    # so a record that is fresh for the checkout is fresh for the mirror too.
    foreach ($rel in 'Evals/fixtures', 'Evals/baselines', 'Evals/tools', 'Evals/adapters') {
        $target = Join-Path $Destination $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
        Copy-Item -LiteralPath (Join-Path $RootPath $rel) -Destination $target -Recurse
    }
    $reports = Join-Path $Destination 'Evals/reports'
    New-Item -ItemType Directory -Force -Path $reports | Out-Null
    foreach ($rel in $ExtraFiles) {
        $target = Join-Path $Destination $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
        Copy-Item -LiteralPath (Join-Path $RootPath $rel) -Destination $target
    }
    . (Join-Path $RootPath 'Evals/tools/fixture-admission.ps1')
    . (Join-Path $RootPath 'tools/_python.ps1')
    $psExe = Get-EGPowerShell
    $produced = @()
    foreach ($fixtureId in @($FixtureIds | Sort-Object -Unique)) {
        $fresh = Get-FreshFixtureValidityRecord -RootPath $RootPath -FixtureId $fixtureId
        if ($fresh) {
            # The checkout already holds a fresh record: the mirror gets a copy of it.
            $copy = Join-Path $reports (Split-Path -Leaf $fresh.report)
            if (-not (Test-Path -LiteralPath $copy)) { Copy-Item -LiteralPath $fresh.report -Destination $copy }
            continue
        }
        # Stale or missing: produce one the honest way (run the harness on the fixture), into the mirror only.
        $record = Join-Path $reports ("{0}-{1}-outcome-harness.json" -f (Get-Date -Format 'yyyy-MM-dd-HHmmss'), $fixtureId)
        & $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $RootPath 'Evals/validate-outcome-harness.ps1') -Fixture $fixtureId -OutputPath $record | Out-Null
        $produced += $fixtureId
    }
    return [pscustomobject]@{ root = $Destination; regenerated = @($produced) }
}
