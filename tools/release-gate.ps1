[CmdletBinding()]
# Three modes. infrastructure: setup.ps1's check that this clone works. promotion: what tools/promote-candidate.ps1
# runs before it writes a release; it blocks on everything that proves the repository and the release and RECORDS,
# with the reason, what only describes the operator's machine (doctor's machine rows) or the programme's progress
# (the objective, the fixture count, the AgenticBench proofs); -Require (comma-separated ids, from the candidate's
# release_gate_requires) makes named recorded checks block when the release depends on them. full: the programme's
# completion gate, red until the whole objective is met; it is not a release gate (promotions used it until
# 2026-09-29 and every one needed -SkipReleaseGate).
param([ValidateSet('infrastructure','promotion','full')][string]$Mode='infrastructure',[string]$OutputPath,[string]$Require)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot '_python.ps1')
$psExe=Get-EGPowerShell
$checks=@()
$recorded=@()
$requireList=@(if($Require){$Require -split ','|ForEach-Object{$_.Trim()}|Where-Object{$_}})
if($requireList.Count -and $Mode -ne 'promotion'){
    [Console]::Error.WriteLine("-Require is for -Mode promotion (in $Mode mode every check already blocks).")
    exit 2
}
# A check that promotion mode records instead of blocking on, unless the release requires it.
function Add-Gated($row,[string]$why){
    if($Mode -eq 'promotion' -and $script:requireList -notcontains $row.id){
        $row|Add-Member -NotePropertyName why_not_blocking -NotePropertyValue $why
        $script:recorded+=$row
    }else{
        $script:checks+=$row
    }
}
# The gate writes nothing into the checkout unless -OutputPath asks for it: each suite's own report goes to a
# folder in the temp directory (named in the gate report as parts_folder), and so does the gate report itself.
# The checkout-unchanged check holds it to that: a top-level entry of the checkout that was not there when the
# gate started (a stray Microsoft/ PowerShell module cache, a report) fails the gate and is named.
$topLevelBefore=@(Get-ChildItem -LiteralPath $root -Force|ForEach-Object{$_.Name})
$partsFolder=Join-Path ([IO.Path]::GetTempPath()) ("earned-green-reports/release-gate-{0}-{1}-parts" -f (Get-Date -Format 'yyyy-MM-dd-HHmmss'),$Mode)
New-Item -ItemType Directory -Force -Path $partsFolder|Out-Null
function Run-JsonTest([string]$id,[string]$script,[switch]$WithReport){
    $testArgs=@()
    if($WithReport){
        $testArgs=@('-OutputPath',(Join-Path $partsFolder "$id.json"))
    }
    $old=$ErrorActionPreference
    $ErrorActionPreference='Continue'
    $out=& $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root $script) @testArgs 2>&1|Out-String
    $code=$LASTEXITCODE
    $ErrorActionPreference=$old
    $json=$null
    try{
        $json=$out|ConvertFrom-Json
    }catch{}
    $summary='no valid report'
    if($json){
        # A report whose passed is a verdict (true/false) rather than a count, such as the WSL isolation proof,
        # is summarized by its cases and failed counts, and names the properties that failed or went untested.
        $passedCount=if($json.passed -is [bool]){[int]$json.cases-[int]$json.failed}else{$json.passed}
        $summary="$passedCount/$($json.cases)"
        if(@($json.failed_properties).Count){$summary+="; failed: $(@($json.failed_properties) -join ', ')"}
        if(@($json.untested_properties).Count){$summary+="; untested: $(@($json.untested_properties) -join ', ')"}
        if($json.reason -and $code -ne 0){$summary+="; $($json.reason)"}
        if($json.skipped -eq $true){$summary="skipped, nothing checked: $($json.reason)"}
    }
    # A skipped report checked nothing: it is recorded as not proven (skipped=true, passed=false), never a green row.
    $skipped=[bool]($json -and $json.skipped -eq $true)
    $row=[pscustomobject]@{id=$id;passed=($code -eq 0 -and $json -and [int]$json.failed -eq 0 -and -not $skipped);skipped=$skipped;exit_code=$code;summary=$summary}
    if($id -eq 'wsl-isolation' -and $skipped -and $Mode -eq 'promotion'){
        # A promotion is gated on the release, not on whether this machine has WSL: a skipped sandbox proof is
        # recorded, not proven, and blocks only when the release depends on it (-Require secure-isolation-proof,
        # or wsl-isolation). A proof that ran and failed still blocks.
        if($script:requireList -contains 'secure-isolation-proof'){
            $script:checks+=$row
        }else{
            Add-Gated $row "the sandbox proof could not run on this machine (no WSL); a release that depends on it names secure-isolation-proof in release_gate_requires"
        }
    }else{
        $script:checks+=$row
    }
}
$jsonFiles=Get-ChildItem $root -Recurse -Filter *.json|Where-Object{$_.FullName -notmatch '[\\/]\.git[\\/]' -and $_.FullName -notmatch '[\\/]Evals[\\/]runs[\\/]'}
$jsonErrors=@()
# Windows PowerShell's ConvertFrom-Json refuses valid JSON whose object has an empty key (npm's package-lock.json)
# or keys differing only in case, because it builds PowerShell objects. Validate with the serializer it is built
# on (Windows PowerShell) or as hashtables (PowerShell 7) instead: same parser, no object step.
$jsonSerializer=$null
if($PSVersionTable.PSVersion.Major -lt 6){
    Add-Type -AssemblyName System.Web.Extensions
    $jsonSerializer=New-Object System.Web.Script.Serialization.JavaScriptSerializer
    $jsonSerializer.MaxJsonLength=[int]::MaxValue
    $jsonSerializer.RecursionLimit=1024
}
foreach($f in $jsonFiles){
    try{
        $jsonText=Get-Content $f.FullName -Raw
        if($null -eq $jsonText){
            # an empty file: as before, not reported
        }elseif($jsonSerializer){
            $null=$jsonSerializer.DeserializeObject($jsonText)
        }else{
            $jsonText|ConvertFrom-Json -AsHashtable|Out-Null
        }
    }catch{
        $jsonErrors+=$f.FullName
    }
}
$checks+=[pscustomobject]@{id='json-parse';passed=($jsonErrors.Count -eq 0);exit_code=if($jsonErrors.Count){1}else{0};summary="$($jsonFiles.Count) files, $($jsonErrors.Count) errors"}
$psFiles=Get-ChildItem $root -Recurse -Filter *.ps1|Where-Object{$_.FullName -notmatch '[\\/]Evals[\\/]runs[\\/]'}
$parse=@()
foreach($f in $psFiles){
    $t=$null
    $e=$null
    [Management.Automation.Language.Parser]::ParseFile($f.FullName,[ref]$t,[ref]$e)|Out-Null
    if($e){
        $parse+=$e
    }
}
$checks+=[pscustomobject]@{id='powershell-parse';passed=($parse.Count -eq 0);exit_code=if($parse.Count){1}else{0};summary="$($psFiles.Count) files, $($parse.Count) errors"}
Run-JsonTest 'knowledge-routing' 'Evals/run-evals.ps1' -WithReport
Run-JsonTest 'model-routing' 'Evals/run-model-routing.ps1' -WithReport
Run-JsonTest 'runtime-controls' 'Evals/test-runtime-controls.ps1' -WithReport
Run-JsonTest 'fixture-discrimination' 'Evals/validate-outcome-harness.ps1' -WithReport
Run-JsonTest 'run-lifecycle' 'Evals/test-run-lifecycle.ps1' -WithReport
Run-JsonTest 'real-world-battery-lifecycle' 'Evals/test-real-world-battery.ps1'
Run-JsonTest 'benchmark-safety' 'Evals/test-benchmark-safety.ps1' -WithReport
Run-JsonTest 'security-hooks' 'Evals/test-security-hooks.ps1' -WithReport
Run-JsonTest 'windows-platform' 'Evals/test-windows-platform.ps1' -WithReport
Run-JsonTest 'wsl-isolation' 'Evals/test-wsl-isolation.ps1' -WithReport
Run-JsonTest 'secret-hygiene' 'Evals/tools/check-secret-hygiene.ps1'
Run-JsonTest 'platform-portability' 'Evals/tools/check-platform-portability.ps1' -WithReport
$doctor=& $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'tools/doctor.ps1') -TargetRepo $root -Json|ConvertFrom-Json
if($Mode -eq 'promotion'){
    # Only the repository's rows block; each machine row is recorded with its status (doctor tags every row).
    $repoPassed=if($null -ne $doctor.repository_passed){[bool]$doctor.repository_passed}else{[bool]$doctor.passed}
    $checks+=[pscustomobject]@{id='doctor';passed=$repoPassed;exit_code=if($repoPassed){0}else{2};summary="repository rows: failures=$($doctor.repository_failures); all rows: failures=$($doctor.failures), warnings=$($doctor.warnings)"}
    foreach($row in @($doctor.checks|Where-Object{$_.scope -eq 'machine'})){
        Add-Gated ([pscustomobject]@{id="doctor:$($row.id)";passed=($row.status -ne 'FAIL');exit_code=$null;summary="$($row.status): $($row.message)"}) "the operator's machine, not the repository or the release"
    }
}else{
    $checks+=[pscustomobject]@{id='doctor';passed=[bool]$doctor.passed;exit_code=if($doctor.passed){0}else{2};summary="failures=$($doctor.failures), warnings=$($doctor.warnings)"}
}
# The Python suites through the single runner (contract C4: exit 0 only when every suite passes; it sandboxes
# HOME, TEMP and AWBP_ANCHOR_DIR itself). Its knowledge row is left to the separate check below. Only the full
# (promotion) gate asks it to compare the suites with what git tracks: a work-in-progress clone that runs the
# infrastructure gate from setup.ps1 is not failed for files it has not committed yet. The promotion gate asks it too:
# a release is promoted from a committed tree, so the files a clone needs are in git before Stable changes.
$python=Get-EGPython -Optional
if(-not $python){
    $checks+=[pscustomobject]@{id='awbp-tests';passed=$false;exit_code=$null;summary='no Python 3.11+ found (python3, python, py -3)'}
    $checks+=[pscustomobject]@{id='knowledge-check';passed=$false;exit_code=$null;summary='no Python 3.11+ found (python3, python, py -3)'}
}else{
    $runAllJson=Join-Path ([IO.Path]::GetTempPath()) ("eg-release-gate-run-all-{0}.json" -f [guid]::NewGuid().ToString('N'))
    $runAllArgs=@('-B',(Join-Path $root 'awbp/tests/run_all.py'),'--no-knowledge','--json',$runAllJson)
    if($Mode -eq 'infrastructure'){
        $runAllArgs+='--no-tracked'
    }
    $old=$ErrorActionPreference
    $ErrorActionPreference='Continue'
    & $python.Path @($python.Arguments) @runAllArgs 2>&1|Out-Null
    $code=$LASTEXITCODE
    $ErrorActionPreference=$old
    $runAll=$null
    if(Test-Path -LiteralPath $runAllJson){
        try{
            $runAll=Get-Content -Raw -Encoding UTF8 -LiteralPath $runAllJson|ConvertFrom-Json
        }catch{}
        Remove-Item -LiteralPath $runAllJson -Force -ErrorAction SilentlyContinue
    }
    $summary='no valid report'
    if($runAll){
        $okRows=@($runAll.rows|Where-Object{$_.status -in @('PASS','SKIP')}).Count
        # Each failing row with run_all's reason (its failing checks), so an intermittent failure seen once explains
        # itself in the report (and in setup-status.json, which keeps this summary).
        $badRows=@($runAll.rows|Where-Object{$_.status -notin @('PASS','SKIP')}|ForEach-Object{
            $why=([string]$_.reason) -replace '\s+',' '
            # the suite's own FAIL lines (run_all keeps the output's tail), so the failing CHECK is named, not a count
            $failLines=@(([string]$_.tail) -split "`n"|Where-Object{$_ -match '^\s*FAIL\b'}|ForEach-Object{($_ -replace '\s+',' ').Trim()})
            if($failLines.Count){$why=(@($why)+$failLines|Where-Object{$_}) -join ' | '}
            if($why.Length -gt 1200){$why=$why.Substring(0,1200)+'...'}
            "$($_.name) $($_.status)$(if($why){" ($why)"})"})
        $summary="$okRows/$(@($runAll.rows).Count) rows ok"
        if($badRows.Count){
            $summary+="; not ok: $($badRows -join ', ')"
        }
    }
    $checks+=[pscustomobject]@{id='awbp-tests';passed=($code -eq 0 -and $runAll -and [bool]$runAll.ok);exit_code=$code;summary=$summary}
    $old=$ErrorActionPreference
    $ErrorActionPreference='Continue'
    $knowledgeOut=@(& $python.Path @($python.Arguments) -B (Join-Path $root 'awbp/awbp.py') knowledge check 2>&1|ForEach-Object{"$_"})
    $code=$LASTEXITCODE
    $ErrorActionPreference=$old
    $knowledgeSummary=@($knowledgeOut|Where-Object{$_ -match '^\d+ cards, \d+ problems'})
    $checks+=[pscustomobject]@{id='knowledge-check';passed=($code -eq 0);exit_code=$code;summary=if($knowledgeSummary.Count){$knowledgeSummary[-1]}else{'no summary line'}}
}
if($Mode -in @('full','promotion')){
    # The objective the stable manifest names (as preflight and doctor read it).
    $objectiveRel=[string](Get-Content -Raw -Encoding UTF8 (Join-Path $root 'Runtime/stable/manifest.json')|ConvertFrom-Json).objective
    $objective=Get-Content -Raw (Join-Path $root $objectiveRel)|ConvertFrom-Json
    $open=@($objective.pillars.requirements|Where-Object{$_.status -ne 'verified' -and $_.status -ne 'not_applicable' -and $_.status -ne 'rejected'})
    $fixtures=(Get-Content -Raw (Join-Path $root 'Evals/fixtures/catalog.json')|ConvertFrom-Json).fixtures
    Add-Gated ([pscustomobject]@{id='objective-complete';passed=($open.Count -eq 0);exit_code=if($open.Count){1}else{0};summary="$($open.Count) open requirements"}) "the programme's progress on its objective, not the release (the full gate blocks on it)"
    Add-Gated ([pscustomobject]@{id='twelve-executable-fixtures';passed=($fixtures.Count -ge 12);exit_code=if($fixtures.Count -ge 12){0}else{1};summary="$($fixtures.Count)/12 fixtures"}) "the programme's fixture target, not the release (the full gate blocks on it)"
    $agenticBench=Join-Path $root 'Evals/local/agenticbench-status.json'
    $providerValid=$false
    $proofValid=$false
    if(Test-Path $agenticBench){
        try{
            $local=Get-Content -Raw $agenticBench|ConvertFrom-Json
            $providerValid=$local.ready -eq $true
            $proofValid=@($local.checks|Where-Object{$_.id -eq 'windows-drive-not-mounted' -and $_.status -eq 'PASS'}).Count -eq 1
            # The sandbox proof of this run must have been proven too: a skipped or failed wsl-isolation row never counts.
            $isolationRow=@(@($checks)+@($recorded)|Where-Object{$_.id -eq 'wsl-isolation'})|Select-Object -First 1
            $proofValid=$proofValid -and $isolationRow -and $isolationRow.passed -and -not $isolationRow.skipped
        }catch{}
    }
    Add-Gated ([pscustomobject]@{id='verified-provider-config';passed=$providerValid;exit_code=if($providerValid){0}else{1};summary=if($providerValid){'Codex and Claude authenticated in AgenticBench'}else{'AgenticBench provider logins missing'}}) "needed only for paid AgenticBench runs, which tools/preflight.ps1 -Mode benchmark guards; a release that depends on one names it in release_gate_requires"
    Add-Gated ([pscustomobject]@{id='secure-isolation-proof';passed=$proofValid;exit_code=if($proofValid){0}else{1};summary=if($proofValid){'dedicated WSL with Windows drive unmounted'}else{'AgenticBench isolation proof missing'}}) "needed only for paid AgenticBench runs, which tools/preflight.ps1 -Mode benchmark guards; a release that depends on one names it in release_gate_requires"
}
# Before the report is written, so an -OutputPath inside the checkout is not counted.
$topLevelNew=@(Get-ChildItem -LiteralPath $root -Force|ForEach-Object{$_.Name}|Where-Object{$topLevelBefore -notcontains $_}|Sort-Object)
$checks+=[pscustomobject]@{id='checkout-unchanged';passed=($topLevelNew.Count -eq 0);exit_code=if($topLevelNew.Count){1}else{0};summary=if($topLevelNew.Count){"this run left new top-level entries in the checkout: $($topLevelNew -join ', ') (find the writer, then remove them)"}else{'no new top-level entry in the checkout'}}
$unknown=@($requireList|Where-Object{$id=$_;-not (@($checks)+@($recorded)|Where-Object{$_.id -eq $id})})
if($unknown.Count){
    $known=@(@($recorded)+@($checks)|ForEach-Object{$_.id}|Sort-Object -Unique) -join ', '
    [Console]::Error.WriteLine("-Require names no check of the promotion gate: $($unknown -join ', '). It takes: $known")
    exit 2
}
$failed=@($checks|Where-Object{-not $_.passed}).Count
$report=[ordered]@{schema_version=2;run_at=[datetimeoffset]::Now.ToString('o');mode=$Mode;passed=($failed -eq 0);checks_passed=$checks.Count-$failed;checks_failed=$failed;checks=$checks;recorded=@($recorded);required=@($requireList);parts_folder=(ConvertTo-EGPortablePath -Path $partsFolder -Root $root)}
if(-not $OutputPath){
    # The temp folder; promote-candidate.ps1 (or anyone keeping the gate as evidence) passes -OutputPath.
    $OutputPath=Get-EGReportPath "release-gate-$Mode"
}
# Portable (<earned-green>, <temp>, ~): the report can be kept as evidence, and records name no machine.
$reportJson=ConvertTo-EGPortableText -Text ($report|ConvertTo-Json -Depth 8) -Root $root
$reportJson|Set-Content -Encoding UTF8 $OutputPath
$reportJson
if($failed){
    exit 1
}
