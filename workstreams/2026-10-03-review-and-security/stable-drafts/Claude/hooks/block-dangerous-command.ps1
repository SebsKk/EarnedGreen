# PreToolUse hook (Bash|PowerShell): hold back destructive shell commands for a human decision.
#
# Owner rule D6 (2026-10-04): hooks never permanently block people and stay as quiet as possible.
#   deny (exit 2)  only clear harm: a force push to the default branch, or deleting the default branch.
#   ask            everything else this hook catches, so the human decides in one click: a direct push to the
#                  default branch, another force push, --no-verify on commit or push, -c core.hooksPath,
#                  rm -rf and its PowerShell and cmd forms, git reset --hard, git clean -f, disk formatting,
#                  a download piped into a shell or Invoke-Expression, drop table and truncate table.
#   allow          the rest, silently.
# Every deny and ask is counted locally (eg-hook-lib.ps1, Write-EGHookEvent). A failure inside this hook
# lets the command through with a one line note (D6.4); it does not guard secrets.
# The harness treats ONLY exit code 2 as a block. Do NOT use Write-Error to emit the reason: under
# $ErrorActionPreference='Stop' it throws, the process exits 1 and the reason is lost.
$ErrorActionPreference = "Stop"
$hookName = 'block-dangerous-command'

function Exit-FailOpen([string]$Note) {
    try { Write-EGHookEvent $hookName 'hook-error' 'hook-error' $env:CLAUDE_PROJECT_DIR $Note } catch {}
    [Console]::Error.WriteLine("Earned Green command hook: $Note; the command was not checked.")
    exit 0
}

try { . (Join-Path $PSScriptRoot 'eg-hook-lib.ps1') } catch { Exit-FailOpen "eg-hook-lib.ps1 could not be loaded ($($_.Exception.Message))" }
try { $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json } catch { Exit-FailOpen 'the hook input was not readable JSON' }
$command = [string]$payload.tool_input.command
if ([string]::IsNullOrWhiteSpace($command)) { exit 0 }

function Split-Words([string]$Segment) {
    # Shell words, good enough for flag detection: quoted strings stay one word, quotes removed.
    $words = @()
    foreach ($m in [regex]::Matches($Segment, '"(?:[^"\\]|\\.)*"|''[^'']*''|\S+')) {
        $w = $m.Value
        if ($w.Length -ge 2 -and (($w[0] -eq '"' -and $w[-1] -eq '"') -or ($w[0] -eq "'" -and $w[-1] -eq "'"))) { $w = $w.Substring(1, $w.Length - 2) }
        $words += $w
    }
    return ,$words
}
function Test-NoVerifyFlag([string]$Word) { return ($Word -match '^--no-veri(f|fy)?$') }

try {
    $projectDir = Get-EGProjectDir $payload
    $denies = New-Object System.Collections.Generic.List[object]
    $asks = New-Object System.Collections.Generic.List[object]

    # Destructive commands: ask. Each pattern is scoped with [^|;&]* so a lookahead cannot leak across a pipe
    # or command separator; flag order and abbreviation are handled (`-Force -Recurse`, `rm -fr`, `ri`).
    $askPatterns = @(
        @{ rule = 'git-reset-hard'; re = "(?i)\bgit\s+reset\s+--hard\b" },
        @{ rule = 'git-clean-force'; re = "(?i)\bgit\s+clean\b[^|;&]*-[A-Za-z]*f" },
        @{ rule = 'rm-recursive-force'; re = "(?i)\brm\b(?=[^|;&]*(-{1,2}[A-Za-z]*r|--recursive))(?=[^|;&]*(-{1,2}[A-Za-z]*f|--force))" },
        @{ rule = 'remove-item-recurse-force'; re = "(?i)\b(Remove-Item|ri|rmdir|rd|del|erase)\b(?=[^|;&]*-Rec)(?=[^|;&]*-Fo)" },
        @{ rule = 'rd-s'; re = "(?i)\b(rd|rmdir)\b[^|;&]*\s/s\b" },
        @{ rule = 'disk-format'; re = "(?i)\bFormat-Volume\b|\bClear-Disk\b|\bmkfs\b" },
        @{ rule = 'download-to-shell'; re = "(?i)\b(curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^;&\r\n]*\|\s*(sudo\s+)?(ba|z|da|k)?sh\b" },
        @{ rule = 'download-to-iex'; re = "(?i)\b(curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^;&\r\n]*\|\s*(iex|Invoke-Expression)\b" },
        @{ rule = 'sql-drop'; re = "(?i)\bdrop\s+(table|database|schema)\b" },
        @{ rule = 'sql-truncate'; re = "(?i)\btruncate\s+table\b" }
    )
    foreach ($p in $askPatterns) {
        if ($command -match $p.re) { $asks.Add(@{ rule = $p.rule; reason = "Potentially destructive command, needs your review: $command" }) }
    }

    # Git: hook bypass and pushes. A pre-commit or pre-push hook "can be bypassed with the --no-verify option"
    # (git docs) and -c core.hooksPath=<elsewhere> turns hooks off for one command. With no server side branch
    # protection (O1) this hook is what keeps a force push or a deletion off the default branch.
    $pushes = @()
    foreach ($segment in [regex]::Split($command, '\|\||&&|[|;&\r\n]')) {
        $words = Split-Words $segment
        $at = -1
        for ($i = 0; $i -lt $words.Count; $i++) { if ($words[$i] -match '(?i)(^|[\\/])git(\.exe)?$') { $at = $i; break } }
        if ($at -lt 0) { continue }
        $gitDir = $null; $sub = $null
        $i = $at + 1
        while ($i -lt $words.Count) {
            $w = $words[$i]
            if ($w -ceq '-C' -and $i + 1 -lt $words.Count) { $gitDir = $words[$i + 1]; $i += 2; continue }
            if ($w -ceq '-c' -and $i + 1 -lt $words.Count) {
                if ($words[$i + 1] -match '(?i)^core\.hookspath') { $asks.Add(@{ rule = 'hookspath-override'; reason = "This turns the repository's git hooks off for one command (-c core.hooksPath): $command" }) }
                $i += 2; continue
            }
            if ($w -match '(?i)^--config-env=core\.hookspath') { $asks.Add(@{ rule = 'hookspath-override'; reason = "This turns the repository's git hooks off for one command: $command" }) }
            if ($w.StartsWith('-')) { $i++; continue }
            $sub = $w.ToLowerInvariant(); $i++; break
        }
        if (-not $sub) { continue }
        $rest = @(if ($i -lt $words.Count) { $words[$i..($words.Count - 1)] })
        if ($sub -eq 'commit') {
            for ($k = 0; $k -lt $rest.Count; $k++) {
                $w = $rest[$k]
                if ($w -eq '--') { break }
                if (Test-NoVerifyFlag $w) { $asks.Add(@{ rule = 'commit-no-verify'; reason = "git commit --no-verify skips the repository's commit checks: $command" }); break }
                if ($w -match '^-[A-Za-z]+$') {
                    # A short flag cluster: -n is --no-verify; a value taking letter (m, F, C, c, t) ends the cluster.
                    $hit = $false
                    foreach ($ch in $w.Substring(1).ToCharArray()) {
                        if ('mFCct'.Contains([string]$ch)) { $k++; break }
                        if ($ch -ceq 'n') { $hit = $true; break }
                    }
                    if ($hit) { $asks.Add(@{ rule = 'commit-no-verify'; reason = "git commit -n (--no-verify) skips the repository's commit checks: $command" }); break }
                }
            }
        } elseif ($sub -eq 'push') {
            $positional = @(); $force = $false; $delete = $false; $noVerify = $false; $everything = $null; $tagsOnly = $false
            for ($k = 0; $k -lt $rest.Count; $k++) {
                $w = $rest[$k]
                if ($w -in @('--repo', '-o', '--push-option', '--receive-pack', '--exec')) { $k++; continue }
                if ($w -match '^--force(-with-lease(=.*)?|-if-includes)?$') { $force = $true; continue }
                if ($w -eq '--delete') { $delete = $true; continue }
                if (Test-NoVerifyFlag $w) { $noVerify = $true; continue }
                if ($w -in @('--all', '--mirror', '--branches')) { $everything = $w; continue }
                if ($w -eq '--tags') { $tagsOnly = $true; continue }
                if ($w -cmatch '^-[A-Za-z]+$') { if ($w.Contains('f')) { $force = $true }; if ($w.Contains('d')) { $delete = $true }; continue }
                if ($w.StartsWith('-')) { continue }
                $positional += $w
            }
            $specs = @($positional | Select-Object -Skip 1)
            if (@($specs | Where-Object { $_.StartsWith('+') }).Count) { $force = $true }
            if (@($specs | Where-Object { $_.StartsWith(':') }).Count) { $delete = $true }
            $pushes += [pscustomobject]@{ dir = $gitDir; specs = $specs; force = $force; delete = $delete; no_verify = $noVerify; everything = $everything; tags_only = $tagsOnly }
        }
    }

    if ($pushes.Count) {
        # Read only git queries, run only when the command pushes. The default branch is
        # .claude/earned-green-hooks.json git.default_branch (a name or a list), else origin's HEAD, else main
        # and master.
        $cwd = if ($payload.PSObject.Properties['cwd'] -and $payload.cwd) { [string]$payload.cwd } else { $projectDir }
        $configured = @()
        try {
            $cfg = (Get-EGHookConfig $projectDir).config
            if ($cfg -and $cfg.git -and $cfg.git.default_branch) { $configured = @($cfg.git.default_branch | ForEach-Object { [string]$_ }) }
        } catch {}
        foreach ($p in $pushes) {
            $dir = $cwd
            if ($p.dir) { $dir = if ([IO.Path]::IsPathRooted($p.dir)) { $p.dir } else { Join-Path $cwd $p.dir } }
            $defaults = $configured
            if (-not $defaults.Count) {
                $originHead = Invoke-EGGit $dir @('symbolic-ref', '--short', 'refs/remotes/origin/HEAD')
                $defaults = if ($originHead) { @($originHead -replace '^[^/]+/', '') } else { @('main', 'master') }
            }
            $current = $null
            if ((-not $p.specs.Count -and -not $p.tags_only -and -not $p.everything) -or @($p.specs | Where-Object { ($_ -replace '^\+', '') -eq 'HEAD' }).Count) {
                $current = Invoke-EGGit $dir @('rev-parse', '--abbrev-ref', 'HEAD')
            }
            $targets = @(); $unknown = $false
            if ($p.everything) { $targets += $defaults }
            elseif (-not $p.specs.Count) { if (-not $p.tags_only) { if ($current) { $targets += $current } else { $unknown = $true } } }
            foreach ($spec in $p.specs) {
                $s = $spec -replace '^\+', ''
                if ($p.delete -and -not $s.Contains(':')) { $targets += ($s -replace '^refs/heads/', ''); continue }
                if ($s.Contains(':')) { $dst = $s.Substring($s.IndexOf(':') + 1) } else { $dst = $s; if ($s -eq 'HEAD') { $dst = $current; if (-not $dst) { $unknown = $true } } }
                if ($dst) { $targets += ($dst -replace '^refs/heads/', '') }
            }
            $hit = @($targets | Where-Object { $defaults -contains $_ } | Select-Object -First 1)
            if (($p.force -or $p.delete) -and $hit.Count) {
                $what = if ($p.delete) { 'Deleting' } else { 'A force push to' }
                $denies.Add(@{ rule = $(if ($p.delete) { 'delete-default-branch' } else { 'force-push-default-branch' }); reason = "$what the default branch ($($hit[0])) is refused: it rewrites shared history that cannot be recovered from here. A person can do it outside the agent if it is really meant: $command" })
                continue
            }
            if ($p.force -or $p.delete) {
                $where = if ($unknown) { 'a branch this hook cannot see' } else { ($targets -join ', ') }
                $asks.Add(@{ rule = $(if ($p.delete) { 'delete-branch' } else { 'force-push' }); reason = "This force pushes or deletes $($where): $command" })
            } elseif ($hit.Count) {
                $asks.Add(@{ rule = 'push-default-branch'; reason = "This pushes straight to the default branch ($($hit[0])) instead of a feature branch and a pull request: $command" })
            } elseif ($p.everything) {
                $asks.Add(@{ rule = 'push-everything'; reason = "git push $($p.everything) pushes every branch, the default branch too: $command" })
            }
            if ($p.no_verify) { $asks.Add(@{ rule = 'push-no-verify'; reason = "git push --no-verify skips the repository's pre-push checks (secret scan, test integrity): $command" }) }
        }
    }
} catch {
    Exit-FailOpen "an error inside the hook ($($_.Exception.Message))"
}

if ($denies.Count) { Exit-EGDeny $hookName $denies[0].rule $denies[0].reason $projectDir }
if ($asks.Count) {
    $reason = $asks[0].reason
    if ($asks.Count -gt 1) { $reason = "$reason (and $($asks.Count - 1) more reason(s) in the same command)" }
    Exit-EGAsk $hookName $asks[0].rule $reason $projectDir
}
exit 0
