# Shared helpers for the Earned Green Claude Code hooks, dot-sourced by protect-files.ps1,
# block-dangerous-command.ps1 and stop-checks.ps1. Read only: nothing here writes the repository.
# A missing copy of this file makes a hook crash (exit 1), which the launcher turns into a block (exit 2),
# so the safety hooks still fail closed.

function Get-EGProjectDir($Payload) {
    # The project the session works in: CLAUDE_PROJECT_DIR (set by Claude Code), else the payload's cwd,
    # else the current folder.
    $dir = [string]$env:CLAUDE_PROJECT_DIR
    if ([string]::IsNullOrWhiteSpace($dir) -and $Payload -and $Payload.PSObject.Properties['cwd']) { $dir = [string]$Payload.cwd }
    if ([string]::IsNullOrWhiteSpace($dir)) { $dir = (Get-Location).Path }
    return $dir
}

function Read-EGJson([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    $text = [IO.File]::ReadAllText($Path)
    if ([string]::IsNullOrWhiteSpace($text)) { return $null }
    return ($text | ConvertFrom-Json)
}

function Get-EGRelativePath([string]$Path, [string]$ProjectDir, [string]$Cwd) {
    # The path relative to the project, with forward slashes, or $null when it lies outside the project.
    $p = $Path.Replace('\', '/')
    $isAbsolute = ($p -match '^[A-Za-z]:/') -or $p.StartsWith('/')
    if (-not $isAbsolute) {
        $base = if ([string]::IsNullOrWhiteSpace($Cwd)) { $ProjectDir } else { $Cwd }
        $p = ($base.Replace('\', '/').TrimEnd('/') + '/' + $p)
    }
    # Collapse ./ and ../ without touching the disk.
    $parts = New-Object System.Collections.Generic.List[string]
    foreach ($segment in $p.Split('/')) {
        if ($segment -eq '.' ) { continue }
        if ($segment -eq '..') { if ($parts.Count -gt 1) { $parts.RemoveAt($parts.Count - 1) }; continue }
        $parts.Add($segment)
    }
    $full = ($parts -join '/')
    $root = $ProjectDir.Replace('\', '/').TrimEnd('/')
    $comparison = if ($env:OS -eq 'Windows_NT') { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
    if (-not $full.StartsWith($root + '/', $comparison)) { return $null }
    return $full.Substring($root.Length + 1)
}

function Get-EGHookConfig([string]$ProjectDir) {
    # The repository's own hook settings: <project>/.claude/earned-green-hooks.json (committed with the repo).
    # Returns path, config ($null when absent) and error (a sentence when the file is unreadable).
    $path = Join-Path $ProjectDir '.claude/earned-green-hooks.json'
    $result = [pscustomobject]@{ path = $path; config = $null; error = $null }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $result }
    try { $result.config = Read-EGJson $path }
    catch { $result.error = "$path is not valid JSON ($($_.Exception.Message))" }
    return $result
}

function ConvertTo-EGTime($Value) {
    if ($null -eq $Value) { return $null }
    $parsed = [DateTimeOffset]::MinValue
    if ([DateTimeOffset]::TryParse([string]$Value, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::AssumeUniversal, [ref]$parsed)) { return $parsed.UtcDateTime }
    return $null
}

function Get-EGTaskState([string]$ProjectDir) {
    # Whether an awbp task is LIVE in this working copy, read from what awbp already writes in .agentic:
    # task.lock (finished_at, last_activity), AWBP_TASK_IDLE_HOURS (default 4) and pre-submit-result.json.
    # It mirrors awbp.previous_task: finished once task --finish ran or the gate passed on a change that is
    # not empty after the last activity, abandoned after the idle limit, otherwise live. An unreadable lock
    # counts as live from the lock file's write time (a task claimed this copy; what it says is unknown).
    $agentic = Join-Path $ProjectDir '.agentic'
    $lockPath = Join-Path $agentic 'task.lock'
    $state = [pscustomobject]@{ live = $false; why = 'no awbp task (.agentic/task.lock is absent)'; task_id = $null; agentic = $agentic }
    if (-not (Test-Path -LiteralPath $lockPath -PathType Leaf)) { return $state }
    $now = [DateTime]::UtcNow
    $lockTime = (Get-Item -LiteralPath $lockPath).LastWriteTimeUtc
    $lock = $null
    try { $lock = Read-EGJson $lockPath } catch { $lock = $null }
    if ($lock -and $lock.PSObject.Properties['finished_at'] -and $lock.finished_at) {
        $state.why = "the awbp task finished at $($lock.finished_at)"; return $state
    }
    if ($lock -and $lock.PSObject.Properties['task_id']) { $state.task_id = [string]$lock.task_id }
    $last = if ($lock -and $lock.PSObject.Properties['last_activity']) { ConvertTo-EGTime $lock.last_activity } else { $null }
    if ($null -eq $last) { $last = $lockTime }
    if ($last -gt $now) { $last = if ($lockTime -lt $now) { $lockTime } else { $now } }
    $idle = 4.0
    $parsedIdle = 0.0
    if ([double]::TryParse([string]$env:AWBP_TASK_IDLE_HOURS, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$parsedIdle) -and $parsedIdle -gt 0) { $idle = $parsedIdle }
    if (($now - $last).TotalHours -gt $idle) {
        $state.why = "the awbp task is abandoned (no awbp activity for more than $idle h)"; return $state
    }
    $gatePath = Join-Path $agentic 'pre-submit-result.json'
    if (Test-Path -LiteralPath $gatePath -PathType Leaf) {
        $gate = $null
        try { $gate = Read-EGJson $gatePath } catch { $gate = $null }
        $written = (Get-Item -LiteralPath $gatePath).LastWriteTimeUtc
        $floor = $last.AddTicks(-($last.Ticks % [TimeSpan]::TicksPerSecond))
        $nonEmpty = $false
        if ($gate) {
            if ($gate.PSObject.Properties['change'] -and $gate.change) { $nonEmpty = ($gate.change.empty -ne $true) }
            else { $nonEmpty = -not ($gate.PSObject.Properties['change_unmeasured'] -and $gate.change_unmeasured) }
        }
        if ($gate -and $gate.verdict -eq 'PASS' -and $gate.completion_allowed -ne $false -and $nonEmpty -and $written -ge $floor) {
            $state.why = 'the pre-submit gate passed for the awbp task after its last activity'; return $state
        }
    }
    $state.live = $true
    $state.why = "awbp task $($state.task_id) is live"
    return $state
}

function Get-EGHookLogPath {
    # Where every block, ask, skip and hook error is counted on this machine (owner rule D6.5), so the keep
    # review can see which hooks are noisy: EG_HOOK_LOG, else ~/.earned-green/hook-events.jsonl. The git
    # pre-push hook writes the same file. Demoting a noisy hook stays an owner ruling (O6).
    if ($env:EG_HOOK_LOG) { return $env:EG_HOOK_LOG }
    $home_ = if ($env:HOME) { $env:HOME } elseif ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }
    return (Join-Path $home_ '.earned-green/hook-events.jsonl')
}

function Write-EGHookEvent([string]$Hook, [string]$Decision, [string]$Rule, [string]$ProjectDir, [string]$Reason) {
    # One JSON line per event. Never fails the hook: a log that cannot be written is skipped.
    try {
        $path = Get-EGHookLogPath
        $dir = Split-Path -Parent $path
        if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        $short = if ($Reason -and $Reason.Length -gt 200) { $Reason.Substring(0, 200) } else { $Reason }
        $repo = if ($ProjectDir) { Split-Path -Leaf $ProjectDir } else { $null }
        $line = [ordered]@{ time = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ'); hook = $Hook; decision = $Decision; rule = $Rule; repo = $repo; reason = $short } | ConvertTo-Json -Compress
        [IO.File]::AppendAllText($path, $line + "`n", (New-Object System.Text.UTF8Encoding($false)))
    } catch {}
}

function Exit-EGDeny([string]$Hook, [string]$Rule, [string]$Reason, [string]$ProjectDir) {
    Write-EGHookEvent $Hook 'deny' $Rule $ProjectDir $Reason
    [Console]::Error.WriteLine($Reason)
    exit 2
}

function Exit-EGAsk([string]$Hook, [string]$Rule, [string]$Reason, [string]$ProjectDir) {
    # The human decides in one click (PreToolUse permissionDecision "ask", printed as JSON with exit 0).
    # Under the PowerShell hook shell (Windows without Git Bash; the .cmd shim sets EG_HOOK_VIA=cmd) the
    # configured command prints a stray line before any JSON, so an ask cannot be carried; it is refused
    # there with exit 2 and a reason saying how to go ahead.
    Write-EGHookEvent $Hook 'ask' $Rule $ProjectDir $Reason
    if ($env:EG_HOOK_VIA -eq 'cmd') {
        [Console]::Error.WriteLine("$Reason Claude Code runs hooks under PowerShell on this machine, which cannot ask you, so the agent may not run it; run it yourself if you want it, or install Git Bash so the hook can ask.")
        exit 2
    }
    $json = @{ hookSpecificOutput = @{ hookEventName = 'PreToolUse'; permissionDecision = 'ask'; permissionDecisionReason = $Reason } } | ConvertTo-Json -Compress -Depth 4
    [Console]::Out.WriteLine($json)
    exit 0
}

function Invoke-EGGit([string]$Directory, [string[]]$Arguments) {
    # One read only git query. Returns its trimmed output, or $null when git is missing or the query fails.
    # Local Continue: under Stop, Windows PowerShell turns a native stderr line into a terminating error.
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return $null }
        $where = if ($Directory -and (Test-Path -LiteralPath $Directory -PathType Container)) { $Directory } else { (Get-Location).Path }
        $out = & git -C $where @Arguments 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        return (@($out) -join "`n").TrimEnd()   # TrimEnd only: git status --porcelain lines start with a space
    } catch { return $null }
    finally { $ErrorActionPreference = $old }
}
