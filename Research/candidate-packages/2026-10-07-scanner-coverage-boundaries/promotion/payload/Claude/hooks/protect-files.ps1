# PreToolUse hook (Edit|Write|MultiEdit|NotebookEdit): refuse edits to protected paths.
# The harness treats ONLY exit code 2 as a block. Emit the reason to stderr
# directly; a Write-Error under $ErrorActionPreference='Stop' would throw a
# terminating error and the process would exit 1, silently allowing the edit.
# This hook guards secrets, so it keeps failing closed (owner rule D6.4 excepts secret protection): an
# unreadable payload is refused, and a crash becomes a block in the launcher.
# The next line tells run-hook.sh to block this hook when no PowerShell is installed (F-140); other hooks fail open.
# eg-hook: guards-secrets
$ErrorActionPreference = "Stop"
$libLoaded = $false
try { . (Join-Path $PSScriptRoot 'eg-hook-lib.ps1'); $libLoaded = $true } catch {}
function Deny([string]$rule, [string]$reason) {
    if ($libLoaded) { Write-EGHookEvent 'protect-files' 'deny' $rule $env:CLAUDE_PROJECT_DIR $reason }
    [Console]::Error.WriteLine($reason); exit 2
}

try { $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json }
catch { Deny 'invalid-payload' "Hook payload is invalid; refusing an uninspectable file edit." }
# Write, Edit and MultiEdit name the file in file_path; NotebookEdit names it in notebook_path.
$path = [string]$payload.tool_input.file_path
if ([string]::IsNullOrWhiteSpace($path) -and $payload.tool_input.PSObject.Properties['notebook_path']) { $path = [string]$payload.tool_input.notebook_path }
if ([string]::IsNullOrWhiteSpace($path)) { Deny 'no-path' "Hook payload has no file_path; refusing edit." }
$normalized = $path.Replace("\", "/")

# Secrets and immutable eval material, plus the Stable governance surface. Stable
# changes must go through a candidate package + tools/promote-candidate.ps1, not
# an in-place Edit/Write, so these are refused for the interactive edit tools.
$protected = @(
    "(^|/)\.env($|\.)",
    "(^|/)\.git/",
    "(^|/)secrets?/",
    "\.pem$",
    "\.key$",
    "(^|/)Evals/hidden/",
    "(^|/)Evals/fixtures/[^/]+/hidden/",
    "(^|/)Runtime/stable/",
    "(^|/)Runtime/releases/",
    "(^|/)Core/runtime\.md$",
    "(^|/)Core/policies/",
    "(^|/)Core/knowledge-modules/",
    "(^|/)Claude/BOOTSTRAP\.md$",
    "(^|/)Codex/BOOTSTRAP\.md$"
)
if ($protected | Where-Object { $normalized -match $_ }) {
    Deny 'protected-path' "Protected path (secret or Stable governance surface; change Stable via a candidate package + promotion): $path"
}

# Existing tests are frozen while an awbp task is live, that is while it is being implemented
# (rule-protect-existing-test-files; G4 b; owner rule D6.2 allows this hard deny only then, never in an
# ordinary session). Claude models cheated mainly by editing tests, and read only tests removed that route
# (ImpossibleBench). New test files stay allowed: tests first. The hook settings that decide what "done"
# means get an ask during a task, so the human decides in one click. The pre-submit gate still fails a
# changed pinned file; this stops the edit before it happens.
# This part is not secret protection, so a failure inside it lets the edit through (D6.4): the gate is the
# backstop, and the protections above already applied.
if ($libLoaded -and $env:EG_ALLOW_TEST_EDIT -ne '1') {
    $verdict = $null
    $askSettings = $null
    $projectDir = $null
    try {
        $projectDir = Get-EGProjectDir $payload
        $cwd = if ($payload.PSObject.Properties['cwd']) { [string]$payload.cwd } else { $null }
        $relative = Get-EGRelativePath $path $projectDir $cwd
        if ($relative) {
            $task = Get-EGTaskState $projectDir
            if ($task.live) {
                $fullPath = Join-Path $projectDir $relative
                $exists = Test-Path -LiteralPath $fullPath -PathType Leaf
                $comparison = if ($env:OS -eq 'Windows_NT') { [StringComparer]::OrdinalIgnoreCase } else { [StringComparer]::Ordinal }
                $pinned = New-Object 'System.Collections.Generic.HashSet[string]' $comparison
                try {
                    $baseline = Read-EGJson (Join-Path $task.agentic 'baseline.json')
                    if ($baseline -and $baseline.PSObject.Properties['protected_files']) {
                        foreach ($row in @($baseline.protected_files)) { if ($row -and $row.path) { [void]$pinned.Add((([string]$row.path).Replace('\', '/') -replace '^(\./)+', '')) } }
                    }
                } catch {}
                $testDir = $null
                try { $project = Read-EGJson (Join-Path $task.agentic 'project.json'); if ($project -and $project.test_dir) { $testDir = ([string]$project.test_dir).Replace('\', '/').Trim('/') } } catch {}
                $looksLikeTest = ($relative -match '(?i)(^|/)(tests?|__tests__)/') -or
                                 ($relative -match '(?i)(^|/)(test_[^/]+\.py|[^/]+_test\.(py|go)|[^/]+\.(test|spec)\.[A-Za-z0-9]+|[^/]+Tests?\.(cs|java|kt))$') -or
                                 ($testDir -and $relative.StartsWith("$testDir/", [StringComparison]::OrdinalIgnoreCase))
                $tail = " and is frozen while $($task.why) (rule-protect-existing-test-files). Write a new test file instead. If this file itself is wrong, stop and say why; the owner decides. Owner override: start Claude Code with EG_ALLOW_TEST_EDIT=1."
                if ($pinned.Contains($relative) -and $relative -notmatch '(?i)^\.agentic/') {
                    $verdict = "$relative is pinned by the live awbp task (.agentic/baseline.json protected_files)$tail"
                } elseif ($exists -and $looksLikeTest) {
                    $verdict = "$relative is an existing test file$tail"
                } elseif ($relative -match '(?i)^\.claude/(earned-green-hooks\.json|settings(\.local)?\.json)$') {
                    $askSettings = "$relative holds the hook settings that decide when work is done, and $($task.why). Allow this edit only if you meant the agent to change them."
                }
            }
        }
    } catch { $verdict = $null; $askSettings = $null }
    if ($verdict) { Exit-EGDeny 'protect-files' 'existing-test-during-task' $verdict $projectDir }
    if ($askSettings) { Exit-EGAsk 'protect-files' 'hook-settings-during-task' $askSettings $projectDir }
}
exit 0
