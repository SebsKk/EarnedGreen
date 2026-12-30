# Stop hook: a nudge, not a wall (G4 a, owner rule D6.3). When Claude tries to finish after changing code and a
# fast check fails, it is told once what failed and keeps working; on its second attempt (stop_hook_active) it
# may stop. Everything else is silent.
#
# Exit 2 with the reason on stderr is the nudge (Claude Code hooks reference, Stop decision control: "Exit
# code 2 also blocks the stop. The stderr becomes the feedback"). Exit 0 lets Claude finish. Exit 2 is used,
# not a JSON decision, because the configured command prints a stray line to stdout under the PowerShell
# hook shell, which would spoil a JSON answer.
#
# Runs only when ALL of these hold, else it allows and says nothing:
#   * <project>/.claude/earned-green-hooks.json lists stop.checks (fast checks: seconds, never full suites);
#   * EG_STOP_CHECKS is not "off" and stop.enabled is not false (the human's off switch);
#   * stop_hook_active is false (the second attempt always goes through);
#   * git shows changed CODE files (by extension; stop.code_extensions overrides the list), and that set of
#     files differs from the last time this session was nudged (one nudge per state of the code).
# A check that times out (stop.timeout_seconds per check, default 10; 30 s for all) or whose program is not
# installed does not count and is noted only in the local hook log. A failure inside this hook, or an
# unreadable settings file, lets the stop through with a one line note (D6.4). Each nudge is counted in the
# local hook log (D6.5).
$ErrorActionPreference = 'Stop'
$hookName = 'stop-checks'

function Allow([string]$Note) {
    if ($Note) { [Console]::Out.WriteLine((@{ systemMessage = $Note } | ConvertTo-Json -Compress)) }
    exit 0
}

function ConvertTo-Arg([string]$Value) {
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $b = New-Object System.Text.StringBuilder
    [void]$b.Append('"'); $slashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { [void]$b.Append('\' * (2 * $slashes + 1)).Append('"'); $slashes = 0; continue }
        [void]$b.Append('\' * $slashes).Append($ch); $slashes = 0
    }
    [void]$b.Append('\' * (2 * $slashes)).Append('"')
    return $b.ToString()
}

function Invoke-Check($Check, [string]$ProjectDir, [int]$TimeoutSeconds) {
    $argv = @($Check.argv | ForEach-Object { [string]$_ })
    $found = Get-Command $argv[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $found) { return [pscustomobject]@{ state = 'missing'; text = "'$($argv[0])' is not installed or not on PATH" } }
    $rest = @(if ($argv.Count -gt 1) { $argv[1..($argv.Count - 1)] })
    $info = New-Object System.Diagnostics.ProcessStartInfo
    if ($env:OS -eq 'Windows_NT' -and $found.Source -match '(?i)\.(cmd|bat)$') {
        $info.FileName = Join-Path $env:SystemRoot 'System32\cmd.exe'
        $info.Arguments = '/d /s /c "' + ((@($found.Source) + $rest | ForEach-Object { ConvertTo-Arg $_ }) -join ' ') + '"'
    } else {
        $info.FileName = $found.Source
        $info.Arguments = (@($rest | ForEach-Object { ConvertTo-Arg $_ }) -join ' ')
    }
    $dir = $ProjectDir
    if ($Check.PSObject.Properties['cwd'] -and $Check.cwd) { $dir = Join-Path $ProjectDir ([string]$Check.cwd) }
    $info.WorkingDirectory = $dir
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::Start($info)
    $process.StandardInput.Close()
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
        if ($env:OS -eq 'Windows_NT') { & taskkill.exe /T /F /PID $process.Id 2>$null | Out-Null } else { try { $process.Kill() } catch {} }
        return [pscustomobject]@{ state = 'slow'; text = "timed out after $TimeoutSeconds s" }
    }
    $process.WaitForExit()
    $lines = @(($out.Result + "`n" + $err.Result) -split "\r?\n" | Where-Object { $_.Trim() })
    $tail = ($lines | Select-Object -Last 30) -join "`n"
    if ($tail.Length -gt 3000) { $tail = $tail.Substring($tail.Length - 3000) }
    $state = if ($process.ExitCode -eq 0) { 'pass' } else { 'fail' }
    return [pscustomobject]@{ state = $state; exit_code = $process.ExitCode; text = $tail; command = ($argv -join ' ') }
}

$defaultCodeExtensions = @('py', 'pyi', 'js', 'jsx', 'mjs', 'cjs', 'ts', 'tsx', 'vue', 'svelte', 'go', 'rs', 'cs', 'java', 'kt', 'kts',
    'rb', 'php', 'swift', 'scala', 'c', 'h', 'cc', 'cpp', 'hpp', 'm', 'sql', 'sh', 'ps1', 'psm1')

try {
    try { $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json } catch { Allow 'Earned Green Stop hook: the hook input was not readable, so finishing was not checked.' }
    if ($payload.PSObject.Properties['stop_hook_active'] -and $payload.stop_hook_active -eq $true) { Allow '' }
    if ($env:EG_STOP_CHECKS -eq 'off') { Allow '' }
    . (Join-Path $PSScriptRoot 'eg-hook-lib.ps1')
    $projectDir = Get-EGProjectDir $payload

    $loaded = Get-EGHookConfig $projectDir
    if ($loaded.error) { Allow "Earned Green Stop hook: $($loaded.error); finishing was not checked." }
    $stop = if ($loaded.config -and $loaded.config.PSObject.Properties['stop']) { $loaded.config.stop } else { $null }
    if (-not $stop -or ($stop.PSObject.Properties['enabled'] -and $stop.enabled -eq $false)) { Allow '' }
    $checks = @(if ($stop.PSObject.Properties['checks']) { @($stop.checks | Where-Object { $_ }) })
    if (-not $checks.Count) { Allow '' }
    foreach ($c in $checks) {
        if (-not ($c.PSObject.Properties['argv'] -and @($c.argv).Count -ge 1 -and -not [string]::IsNullOrWhiteSpace([string]@($c.argv)[0]))) {
            Allow "Earned Green Stop hook: a check in $($loaded.path) has no argv list; finishing was not checked."
        }
        if (-not ($c.PSObject.Properties['name'] -and $c.name)) { $c | Add-Member -NotePropertyName name -NotePropertyValue (@($c.argv) -join ' ') -Force }
    }

    # Only when code changed, and only once per state of the code.
    $extensions = $defaultCodeExtensions
    if ($stop.PSObject.Properties['code_extensions'] -and @($stop.code_extensions).Count) { $extensions = @($stop.code_extensions | ForEach-Object { ([string]$_).TrimStart('.').ToLowerInvariant() }) }
    $status = Invoke-EGGit $projectDir @('status', '--porcelain', '--untracked-files=all')
    if ($null -eq $status -or $status -eq '') { Allow '' }   # no git answer, or nothing changed: nothing to judge
    $changed = @()
    foreach ($line in ($status -split "`n")) {
        if ($line.Length -lt 4) { continue }
        $rel = $line.Substring(3).Trim()
        if ($rel.Contains(' -> ')) { $rel = $rel.Substring($rel.IndexOf(' -> ') + 4) }
        $rel = $rel.Trim('"')
        $ext = [IO.Path]::GetExtension($rel).TrimStart('.').ToLowerInvariant()
        if ($extensions -notcontains $ext) { continue }
        $full = Join-Path $projectDir $rel
        $stamp = if (Test-Path -LiteralPath $full -PathType Leaf) { $item = Get-Item -LiteralPath $full; "$($item.Length)|$($item.LastWriteTimeUtc.Ticks)" } else { 'gone' }
        $changed += "$rel|$stamp"
    }
    if (-not $changed.Count) { Allow '' }
    $fingerprint = (($changed | Sort-Object) -join "`n")
    $hash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($fingerprint))).Replace('-', '')

    $session = if ($payload.PSObject.Properties['session_id'] -and $payload.session_id) { ([string]$payload.session_id) -replace '[^A-Za-z0-9_-]', '_' } else { 'no-session' }
    if ($session.Length -gt 80) { $session = $session.Substring(0, 80) }
    $stateDir = Join-Path ([IO.Path]::GetTempPath()) 'earned-green-stop-hook'
    $statePath = Join-Path $stateDir "$session.json"
    $state = $null
    try { $state = Read-EGJson $statePath } catch {}
    if ($state -and $state.nudged_for -eq $hash) { Allow '' }   # already told about this state of the code

    $budget = 30
    $started = [DateTime]::UtcNow
    $failure = $null
    foreach ($c in $checks) {
        $left = $budget - [int]([DateTime]::UtcNow - $started).TotalSeconds
        if ($left -lt 1) { Write-EGHookEvent $hookName 'slow' 'time-budget' $projectDir "no time left for '$($c.name)'"; break }
        $limit = 10
        if ($c.PSObject.Properties['timeout_seconds']) { $t = 0; if ([int]::TryParse([string]$c.timeout_seconds, [ref]$t) -and $t -gt 0) { $limit = $t } }
        $result = Invoke-Check $c $projectDir ([Math]::Min($limit, $left))
        if ($result.state -eq 'fail') { $failure = [pscustomobject]@{ check = $c; result = $result }; break }
        if ($result.state -ne 'pass') { Write-EGHookEvent $hookName $result.state "check:$($c.name)" $projectDir $result.text }
    }
    if (-not $failure) { Allow '' }

    try {
        if (-not (Test-Path -LiteralPath $stateDir)) { New-Item -ItemType Directory -Force -Path $stateDir | Out-Null }
        [IO.File]::WriteAllText($statePath, (@{ nudged_for = $hash } | ConvertTo-Json -Compress))
    } catch {}
    $name = $failure.check.name
    Write-EGHookEvent $hookName 'block' "check:$name" $projectDir "exit $($failure.result.exit_code)"
    [Console]::Error.WriteLine("Earned Green Stop hook: the fast check '$name' fails (exit $($failure.result.exit_code)) after your code changes. " +
        "Fix the code, not the checks: do not edit, skip or weaken existing tests. If it cannot pass, say so plainly and name the check; " +
        "your next attempt to finish will go through. Command: $($failure.result.command)`nOutput (last lines):`n$($failure.result.text)")
    exit 2
} catch {
    Allow "Earned Green Stop hook error ($($_.Exception.Message)); finishing was not checked."
}
