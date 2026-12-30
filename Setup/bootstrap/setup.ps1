[CmdletBinding()]
param(
    [switch]$InstallCodex,
    [switch]$LoginCodex,
    [switch]$GlobalPointers,
    [switch]$SkipSelfTest,
    # WSL distribution for the optional Codex-in-WSL capability; default: the WSL default distribution.
    [string]$Distro
)
# What decides core_ready (written to Evals/local/setup-status.json): it is true exactly when no row is FAIL, and
# only these four rows can be FAIL:
#   command:git          git is on PATH
#   command:python       a Python 3.11 or newer (python3, python or py -3, found by tools/_python.ps1 Get-EGPython)
#   repo-pointers        tools/init.ps1 exited 0 (-TargetRepo <this checkout>; with -GlobalPointers, -Global only)
#   infrastructure-gate  tools/release-gate.ps1 -Mode infrastructure passed every check except wsl-isolation and
#                        knowledge-check (not run with -SkipSelfTest)
# The exit code agrees with core_ready: 0 when it is true (however the optional capabilities and the knowledge
# data fared), 1 when not.
# Setup answers "is this machine ready", not "is the knowledge data perfect": the gate's knowledge-check (awbp
# knowledge check: cards that drift from what they quote, stale generated knowledge files) is reported in setup's
# own knowledge-check row, PASS or WARN and named in next_action when it fails, and never decides core_ready. The
# release gate itself keeps it blocking: run on its own, and as -Mode promotion for a promotion, it still fails on it.
# WSL, the Codex CLI inside WSL, its login and the WSL isolation proof are optional capabilities: reported as
# PASS, WARN or INFO, never gating core_ready, so Claude-only, macOS and Linux machines can be set up. Setup runs
# the isolation proof itself (for -Distro when given) and reports it in its own wsl-isolation row, so the gate's
# copy of that check is left out of the infrastructure-gate row. The gate itself is unchanged: run on its own,
# and as -Mode promotion for a promotion, it still fails when the proof fails.
# optional_failed lists every optional capability that was requested and failed, plus the isolation proof when it
# ran and failed, each with a WARN row: codex-install (-InstallCodex with no usable WSL distribution, or Codex
# still missing after the installer), codex-login (-LoginCodex with no Codex CLI to log in with, or still not
# logged in), command:wsl (-Distro names a distribution that is not usable) and wsl-isolation. next_action then
# says what failed and what to do. benchmark_ready also needs the Codex login and no failed optional capability.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$checks = @()
$optionalFailed = @()
$optionalAdvice = @{}
function Add([string]$id, [string]$status, [string]$message) {
    $script:checks += [pscustomobject]@{ id = $id; status = $status; message = $message }
}
# An optional capability that was requested (or, for the isolation proof, run) and failed: named once in
# optional_failed, with what failed and what to do for next_action.
function Add-OptionalFailure([string]$id, [string]$advice) {
    if ($script:optionalFailed -notcontains $id) { $script:optionalFailed += $id }
    $script:optionalAdvice[$id] = $advice
}
function Invoke-Quiet([scriptblock]$Command) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = & $Command 2>&1 | Out-String
    $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    return [pscustomobject]@{ ExitCode = $code; Output = ($out -replace "`0", '').Trim() }
}
function Invoke-WslQuiet([string[]]$Arguments) {
    # wsl's output read as UTF-8 by Invoke-EGNative (tools/_python.ps1). Through the PowerShell pipeline it is
    # decoded in the console code page, which garbles every non-ASCII letter (paths, and the quotes in Linux
    # messages). Without the resolver file (a broken checkout) it falls back to the pipeline.
    if (Get-Command Invoke-EGNative -ErrorAction SilentlyContinue) {
        $run = Invoke-EGNative -FilePath 'wsl' -ArgumentList (@($wslTarget) + @($Arguments)) -Environment @{ WSL_UTF8 = '1' }
        return [pscustomobject]@{ ExitCode = $run.ExitCode; Output = $run.Output.Trim() }
    }
    return Invoke-Quiet { wsl @wslTarget @Arguments }
}

# --- core ---------------------------------------------------------------------------------------------
$psExe = (Get-Process -Id $PID).Path
$resolver = Join-Path $root 'tools/_python.ps1'
if (Test-Path -LiteralPath $resolver) {
    . $resolver
    $psExe = Get-EGPowerShell
}
$git = Get-Command git -ErrorAction SilentlyContinue
Add 'command:git' $(if ($git) { 'PASS' } else { 'FAIL' }) $(if ($git) { $git.Source } else { 'missing' })
Add 'powershell-host' 'PASS' $psExe
if (-not (Get-Command Get-EGPython -ErrorAction SilentlyContinue)) {
    Add 'command:python' 'FAIL' "tools/_python.ps1 is missing next to this setup: $resolver"
} else {
    $python = Get-EGPython -Optional
    Add 'command:python' $(if ($python) { 'PASS' } else { 'FAIL' }) $(if ($python) { "$($python.Display) $($python.Version) at $($python.Path)" } else { 'no Python 3.11+ (python3, python or py -3); install it from https://www.python.org/downloads/' })
}

# --- optional: WSL, Codex inside WSL, its login ---------------------------------------------------------
$onWindows = ($env:OS -eq 'Windows_NT')
$env:WSL_UTF8 = '1'
$wslTarget = if ($Distro) { @('-d', $Distro) } else { @() }
$wslReady = $false
$version = $null
$loginExit = $null
$distroName = $null
# How to get a usable WSL distribution: part of the advice when a requested capability needs one.
$wslFix = 'enable WSL with a distribution (wsl --install)'
if (-not $onWindows) {
    Add 'command:wsl' 'INFO' 'not Windows: the Codex-in-WSL and WSL isolation capabilities do not apply'
    $wslFix = 'Codex-in-WSL is for Windows; on this system install the Codex CLI with its own installer instead'
} elseif (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
    Add 'command:wsl' $(if ($Distro) { 'WARN' } else { 'INFO' }) 'wsl not found: optional Codex-in-WSL and WSL isolation are unavailable (wsl --install enables them)'
    if ($Distro) { Add-OptionalFailure 'command:wsl' "-Distro $Distro was given but wsl is not installed: enable WSL (wsl --install), then rerun setup" }
} else {
    $probe = Invoke-WslQuiet @('-e', 'printenv', 'WSL_DISTRO_NAME')
    if ($probe.ExitCode -ne 0 -or -not $probe.Output) {
        Add 'command:wsl' 'WARN' "wsl found but no usable distribution$(if ($Distro) { " named $Distro" }): $($probe.Output)"
        if ($Distro) {
            $wslFix = 'name a usable distribution with -Distro (wsl -l -v lists them)'
            Add-OptionalFailure 'command:wsl' "the WSL distribution $Distro is not usable: wsl -l -v lists the installed ones; rerun setup with -Distro <name>, or without -Distro for the WSL default"
        } else {
            $wslFix = 'install or repair a WSL distribution (wsl --install; wsl -l -v lists them, -Distro picks one)'
        }
    } else {
        $wslReady = $true
        $distroName = ($probe.Output -split "`r?`n")[-1].Trim()
        Add 'command:wsl' 'PASS' "distribution $distroName$(if (-not $Distro) { ' (the WSL default; choose another with -Distro)' })"
    }
}
if ($InstallCodex -and -not $wslReady) {
    Add 'codex-install' 'WARN' '-InstallCodex needs a usable WSL distribution; nothing was installed'
    Add-OptionalFailure 'codex-install' "-InstallCodex needs a usable WSL distribution and found none, so nothing was installed: $wslFix, then rerun setup.ps1 -InstallCodex"
}
if ($wslReady) {
    $wslHome = (Invoke-WslQuiet @('-e', 'printenv', 'HOME')).Output
    $codexWsl = "$wslHome/.local/bin/codex"
    $wslPath = "$wslHome/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    $installExit = $null
    if ($InstallCodex) {
        # wslpath's answer is read as UTF-8 (ConvertTo-EGWslPath): through the PowerShell pipeline a checkout
        # path with non-ASCII letters came back garbled and the installer was not found.
        $rootWsl = $null
        if (Get-Command ConvertTo-EGWslPath -ErrorAction SilentlyContinue) {
            try { $rootWsl = ConvertTo-EGWslPath -Path $root -WslTarget $wslTarget } catch {
                Add 'codex-install' 'WARN' "Codex was not installed: $($_.Exception.Message)"
                Add-OptionalFailure 'codex-install' "the checkout path could not be converted for WSL $distroName, so the installer did not run ($($_.Exception.Message)): make this drive visible in $distroName, then rerun setup.ps1 -InstallCodex"
            }
        } else {
            Add 'codex-install' 'WARN' "Codex was not installed: tools/_python.ps1 is missing next to this setup: $resolver"
            Add-OptionalFailure 'codex-install' 'tools/_python.ps1 is missing next to this setup, so the installer did not run: restore it (a complete clone has it), then rerun setup.ps1 -InstallCodex'
        }
        if ($rootWsl) {
            wsl @wslTarget -e bash "$rootWsl/Setup/bootstrap/install-codex-wsl.sh"
            $installExit = $LASTEXITCODE
        }
    }
    $versionRun = Invoke-WslQuiet @('--', 'env', "PATH=$wslPath", $codexWsl, '--version')
    $version = $versionRun.Output
    $codexPresent = ($versionRun.ExitCode -eq 0 -and $version -match 'codex-cli')
    Add 'codex-wsl' $(if ($codexPresent) { 'PASS' } else { 'WARN' }) $(if ($codexPresent) { $version } else { "Codex CLI not installed in WSL $distroName (optional; setup.ps1 -InstallCodex): $version" })
    if ($null -ne $installExit -and -not $codexPresent) {
        Add 'codex-install' 'WARN' "the installer ran in $distroName (Setup/bootstrap/install-codex-wsl.sh, exit $installExit) but codex --version still fails"
        Add-OptionalFailure 'codex-install' "the installer ran in $distroName (exit $installExit) but Codex is still missing from ~/.local/bin: read the installer's output above, then rerun setup.ps1 -InstallCodex"
    }
    if ($codexPresent) {
        if ($LoginCodex) { wsl @wslTarget -- env "PATH=$wslPath" $codexWsl login --device-auth }
        $loginExit = (Invoke-WslQuiet @('--', 'env', "PATH=$wslPath", $codexWsl, 'login', 'status')).ExitCode
        Add 'codex-login' $(if ($loginExit -eq 0) { 'PASS' } else { 'WARN' }) $(if ($loginExit -eq 0) { 'Logged in' } else { 'Not logged in (optional; setup.ps1 -LoginCodex)' })
        if ($LoginCodex -and $loginExit -ne 0) {
            Add-OptionalFailure 'codex-login' "the device login in $distroName did not complete (codex login status exit $loginExit): rerun setup.ps1 -LoginCodex and finish the sign-in in the browser"
        }
    } elseif ($LoginCodex) {
        Add 'codex-login' 'WARN' "-LoginCodex needs the Codex CLI in WSL $distroName; there is none, so no login was attempted"
        Add-OptionalFailure 'codex-login' "there is no Codex CLI in $distroName to log in with: rerun setup.ps1 -InstallCodex -LoginCodex"
    } else {
        Add 'codex-login' 'INFO' 'no Codex CLI in WSL, so no login to check'
    }
} else {
    Add 'codex-wsl' 'INFO' 'no usable WSL distribution; Codex-in-WSL is optional'
    if ($LoginCodex) {
        Add 'codex-login' 'WARN' '-LoginCodex needs the Codex CLI in a usable WSL distribution; there is none, so no login was attempted'
        Add-OptionalFailure 'codex-login' "-LoginCodex needs the Codex CLI in a usable WSL distribution and found none: $wslFix, then rerun setup.ps1 -InstallCodex -LoginCodex"
    } else {
        Add 'codex-login' 'INFO' 'no usable WSL distribution; Codex-in-WSL is optional'
    }
}

# --- pointers, isolation proof, self-test ---------------------------------------------------------------
# @(...) around the if: a one-item array coming out of an if is a plain string, and a string splatted to a native
# command is passed one character per argument.
$initArgs = @(if ($GlobalPointers) { '-Global' } else { '-TargetRepo'; $root })
$old = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$initOut = @(& $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'tools/init.ps1') @initArgs 2>&1 | ForEach-Object { "$_" })
$initExit = $LASTEXITCODE
$ErrorActionPreference = $old
if ($initExit -eq 0) {
    Add 'repo-pointers' 'PASS' $(if ($GlobalPointers) { 'global pointers refreshed (~/.claude/CLAUDE.md, ~/.codex/AGENTS.md); repository pointers not touched' } else { 'repository pointers refreshed' })
} else {
    $initFirst = @($initOut | Where-Object { $_.Trim() }) | Select-Object -First 1
    Add 'repo-pointers' 'FAIL' "tools/init.ps1 $(if ($GlobalPointers) { '-Global' } else { '-TargetRepo <this checkout>' }) exited ${initExit}: $initFirst"
}
if ($wslReady) {
    $isolationReport = Join-Path $root 'Evals/local/isolation-proof.json'
    # A report left by an earlier run must not stand in for this one.
    if (Test-Path -LiteralPath $isolationReport) { Remove-Item -LiteralPath $isolationReport -Force }
    $isolationArgs = @('-OutputPath', $isolationReport)
    if ($Distro) { $isolationArgs += @('-Distro', $Distro) }
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $isolationOut = & $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Evals/test-wsl-isolation.ps1') @isolationArgs 2>&1 | Out-String
    $isolationExit = $LASTEXITCODE
    $ErrorActionPreference = $old
    $proof = $null
    if (Test-Path -LiteralPath $isolationReport) {
        try { $proof = Get-Content -Raw -Encoding UTF8 -LiteralPath $isolationReport | ConvertFrom-Json } catch { $proof = $null }
    }
    if ($proof -and $proof.skipped) {
        # A skipped proof checked nothing: it is never shown as PASS.
        Add 'wsl-isolation' 'INFO' "optional WSL isolation proof skipped (nothing was checked): $($proof.reason)"
    } elseif ($proof -and $proof.passed) {
        Add 'wsl-isolation' 'PASS' "$($proof.type): $($proof.cases) sandbox properties proven (optional provider isolation)"
    } elseif ($proof) {
        $detail = if ($proof.reason) { [string]$proof.reason } elseif ($proof.evidence) { @(([string]$proof.evidence -split "`r?`n") | Where-Object { $_.Trim() })[-1] } else { "exit $isolationExit" }
        Add 'wsl-isolation' 'WARN' "optional WSL isolation proof FAILED in $distroName ($($proof.type)): $detail. Core setup is not affected; details in Evals/local/isolation-proof.json"
        Add-OptionalFailure 'wsl-isolation' "the WSL isolation proof failed in ${distroName} ($detail): it matters only for Codex-in-WSL benchmark runs; Evals/local/isolation-proof.json has the details"
    } else {
        $lastLine = @(($isolationOut -split "`r?`n") | Where-Object { $_.Trim() }) | Select-Object -Last 1
        Add 'wsl-isolation' 'WARN' "optional WSL isolation proof FAILED in ${distroName}: Evals/test-wsl-isolation.ps1 exited $isolationExit and wrote no report ($lastLine). Core setup is not affected"
        Add-OptionalFailure 'wsl-isolation' "the WSL isolation proof in ${distroName} wrote no report (exit $isolationExit): it matters only for Codex-in-WSL benchmark runs; run Evals/test-wsl-isolation.ps1 on its own to see why"
    }
} else {
    Add 'wsl-isolation' 'INFO' 'no usable WSL distribution; provider isolation in WSL is optional'
}
$knowledgeNote = $null
if (-not $SkipSelfTest) {
    # Every gate check counts except two. wsl-isolation: that proof is the optional capability reported in the
    # wsl-isolation row above (setup's own run, for -Distro when given; the gate probes the WSL default).
    # knowledge-check: it judges this checkout's knowledge data (card drift, stale generated files), not this
    # machine, so it gets its own reported row below.
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $gateOut = (& $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'tools/release-gate.ps1') -Mode infrastructure 2>$null | Out-String)
    $gateExit = $LASTEXITCODE
    $ErrorActionPreference = $old
    $gate = $null
    $gateStart = $gateOut.IndexOf('{')
    if ($gateStart -ge 0) {
        try { $gate = $gateOut.Substring($gateStart) | ConvertFrom-Json } catch { $gate = $null }
    }
    $gateChecks = if ($gate) { @($gate.checks | Where-Object { $_ -and $_.id }) } else { @() }
    $coreChecks = @($gateChecks | Where-Object { $_.id -notin @('wsl-isolation', 'knowledge-check') })
    if ($coreChecks.Count -eq 0) {
        $gateLast = @(($gateOut -split "`r?`n") | Where-Object { $_.Trim() }) | Select-Object -Last 1
        Add 'infrastructure-gate' 'FAIL' "tools/release-gate.ps1 -Mode infrastructure exited $gateExit with no valid report ($gateLast)"
    } else {
        $coreFailed = @($coreChecks | Where-Object { -not $_.passed } | ForEach-Object { [string]$_.id })
        $gateMessage = "$($coreChecks.Count - $coreFailed.Count)/$($coreChecks.Count) core checks passed"
        # Each failed check with the gate's own summary (awbp-tests carries run_all's reason per failing suite), so a
        # failure seen once is diagnosable from setup-status.json.
        if ($coreFailed.Count) { $gateMessage += "; failed: $((@($coreChecks | Where-Object { -not $_.passed } | ForEach-Object { "$($_.id) ($($_.summary))" })) -join '; ')" }
        $gateIsolation = @($gateChecks | Where-Object { $_.id -eq 'wsl-isolation' }) | Select-Object -First 1
        if ($gateIsolation) {
            $gateMessage += "; wsl-isolation not counted (optional, see its own row; the gate's run $(if ($gateIsolation.passed) { 'passed' } else { 'failed' }))"
        }
        $gateKnowledge = @($gateChecks | Where-Object { $_.id -eq 'knowledge-check' }) | Select-Object -First 1
        if ($gateKnowledge) {
            $gateMessage += "; knowledge-check not counted (the knowledge data, not this machine: see its own row)"
        }
        Add 'infrastructure-gate' $(if ($coreFailed.Count) { 'FAIL' } else { 'PASS' }) $gateMessage
        if ($gateKnowledge -and $gateKnowledge.passed) {
            Add 'knowledge-check' 'PASS' "awbp knowledge check: $($gateKnowledge.summary)"
        } elseif ($gateKnowledge) {
            $knowledgeCommand = if ($python) { "$($python.Display) -B awbp/awbp.py knowledge check" } else { 'python -B awbp/awbp.py knowledge check' }
            Add 'knowledge-check' 'WARN' "awbp knowledge check failed ($($gateKnowledge.summary)): cards drift from what they quote or generated knowledge files are stale. That is this checkout's knowledge data, not this machine, so core_ready does not depend on it; the release gate for promotion still fails on it"
            $knowledgeNote = "The knowledge data check failed ($($gateKnowledge.summary)); it is not about this machine: $knowledgeCommand lists the problems (a maintainer re-syncs the cards and rebuilds the generated files)."
        }
    }
}
if ($wslReady) {
    $provider = [ordered]@{ schema_version = 1; generated_at = [datetimeoffset]::Now.ToString('o'); providers = @([ordered]@{ id = 'codex-wsl'; adapter = 'Evals/adapters/providers/invoke-codex-wsl.ps1'; distro = $distroName; version = $version; authenticated = ($loginExit -eq 0); isolation = 'wsl-bubblewrap'; model = 'set per experiment from current provider catalog'; effort = 'set per experiment' }) }
    $provider | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $root 'Evals/local/provider-settings.json')
}
$failedRows = @($checks | Where-Object status -eq 'FAIL' | ForEach-Object { [string]$_.id })
$fail = $failedRows.Count
# When the core is ready, next_action names each optional capability that failed (what failed, what to do), a
# failed knowledge data check, and the Codex login still to do; only with none of them is the environment ready.
$notes = @()
if ($optionalFailed.Count) {
    $notes += "Optional capabilities that failed (see their WARN rows): $(@($optionalFailed | ForEach-Object { "${_}: $($optionalAdvice[$_])" }) -join '; ')."
}
if ($knowledgeNote) { $notes += $knowledgeNote }
if ($wslReady -and $null -ne $loginExit -and $loginExit -ne 0 -and $optionalFailed -notcontains 'codex-login') {
    $notes += 'For Codex-in-WSL benchmark runs: setup.ps1 -LoginCodex, then rerun setup.'
}
$next = if ($fail) { "Resolve the failed checks ($($failedRows -join ', ')) and rerun setup." }
    elseif ($notes.Count) { "Core setup is ready. $($notes -join ' ')" }
    else { 'Environment is ready for full-gate fixture work.' }
$result = [ordered]@{
    schema_version = 1
    root = $root
    core_ready = ($fail -eq 0)
    benchmark_ready = ($fail -eq 0 -and $loginExit -eq 0 -and $optionalFailed.Count -eq 0)
    failures = $fail
    optional_failed = @($optionalFailed)
    checks = $checks
    next_action = $next
}
$result | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $root 'Evals/local/setup-status.json')
$result | ConvertTo-Json -Depth 8
# Explicit in both cases: the root setup.ps1 runs this script in-process and exits with $LASTEXITCODE, which
# would otherwise still hold the last child's exit code (a failed optional isolation proof exits 1).
if ($fail) { exit 1 }
exit 0
