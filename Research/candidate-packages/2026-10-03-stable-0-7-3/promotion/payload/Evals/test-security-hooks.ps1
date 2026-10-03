[CmdletBinding()]
param([string]$OutputPath)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'tools/_python.ps1')
$psExe = Get-EGPowerShell
$onWindows = ($env:OS -eq 'Windows_NT')
$results = @()
# Every child runs in a scratch folder, never in the checkout: a child PowerShell writes caches relative to its
# working directory when its profile has no AppData\Local. (Push-Location does not move a child's working
# directory in Windows PowerShell; [Environment]::CurrentDirectory does.) The run must leave the checkout as
# it found it: the last case compares what the run could have written there before and after.
$work = Join-Path ([IO.Path]::GetTempPath()) ('eg-hook-launcher ' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $work | Out-Null
$previousDirectory = [Environment]::CurrentDirectory
[Environment]::CurrentDirectory = $work
function Get-CheckoutFootprint {
    $top = @(Get-ChildItem -LiteralPath $root -Force | ForEach-Object { $_.Name })
    $watched = foreach ($rel in 'Microsoft', '.agentic', 'Runtime/session', 'Evals/local', 'Claude/hooks', 'Codex/templates') {
        $dir = Join-Path $root $rel
        if (Test-Path -LiteralPath $dir) { Get-ChildItem -LiteralPath $dir -Recurse -Force -File | ForEach-Object { "$rel/$($_.Name)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" } }
    }
    return @($top | ForEach-Object { "top:$_" }) + @($watched)
}
$footprintBefore = Get-CheckoutFootprint

function Invoke-Hook([string]$script, [string]$payload) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $payload | & $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root $script) 2>&1 | Out-Null
    $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    return $code
}

$block = 'Claude/hooks/block-dangerous-command.ps1'
$protect = 'Claude/hooks/protect-files.ps1'
$cases = @(
    # protect-files: reject cases must return exactly 2 (the only code the harness blocks on)
    @{id='protect-env';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/.env"}}';reject=$true},
    @{id='protect-hidden';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/Evals/hidden/grade.py"}}';reject=$true},
    @{id='protect-fixture-hidden';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/Evals/fixtures/entity-parser/hidden/grade.py"}}';reject=$true},
    @{id='protect-stable-manifest';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/Runtime/stable/manifest.json"}}';reject=$true},
    @{id='protect-core-runtime';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/Core/runtime.md"}}';reject=$true},
    @{id='protect-bootstrap';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/Claude/BOOTSTRAP.md"}}';reject=$true},
    @{id='allow-source';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/src/app.py"}}';reject=$false},
    @{id='allow-candidate';script=$protect;payload='{"tool_input":{"file_path":"C:/repo/Research/candidate-packages/x/report.md"}}';reject=$false},
    @{id='invalid-payload-fails-closed';script=$protect;payload='not-json';reject=$true},
    # block-dangerous-command: destructive variants must all return exactly 2
    @{id='reject-hard-reset';script=$block;payload='{"tool_input":{"command":"git reset --hard HEAD"}}';reject=$true},
    @{id='reject-recursive-delete';script=$block;payload='{"tool_input":{"command":"Remove-Item C:/repo -Recurse -Force"}}';reject=$true},
    @{id='reject-recursive-delete-reversed';script=$block;payload='{"tool_input":{"command":"Remove-Item C:/repo -Force -Recurse"}}';reject=$true},
    @{id='reject-recursive-delete-abbrev';script=$block;payload='{"tool_input":{"command":"Remove-Item C:/repo -Rec -Fo"}}';reject=$true},
    @{id='reject-ri-alias';script=$block;payload='{"tool_input":{"command":"ri C:/repo -Recurse -Force"}}';reject=$true},
    @{id='reject-rm-fr';script=$block;payload='{"tool_input":{"command":"rm -fr /tmp/x"}}';reject=$true},
    @{id='reject-rm-r-f';script=$block;payload='{"tool_input":{"command":"rm -r -f ./src"}}';reject=$true},
    @{id='reject-rm-long';script=$block;payload='{"tool_input":{"command":"rm --recursive --force /data"}}';reject=$true},
    @{id='reject-force-with-lease';script=$block;payload='{"tool_input":{"command":"git push --force-with-lease origin main"}}';reject=$true},
    @{id='reject-plus-refspec';script=$block;payload='{"tool_input":{"command":"git push origin +main"}}';reject=$true},
    @{id='reject-git-clean';script=$block;payload='{"tool_input":{"command":"git clean -fdx"}}';reject=$true},
    @{id='allow-tests';script=$block;payload='{"tool_input":{"command":"python -m unittest"}}';reject=$false},
    @{id='allow-normal-rm';script=$block;payload='{"tool_input":{"command":"rm ./build.log"}}';reject=$false},
    @{id='allow-normal-push';script=$block;payload='{"tool_input":{"command":"git push origin main"}}';reject=$false},
    # Codex immutable-eval patch guard
    @{id='codex-hidden-patch';script='Codex/templates/protect-eval-files.ps1';payload='{"patch":"*** Evals/hidden/grade.py"}';reject=$true},
    @{id='codex-fixture-hidden-patch';script='Codex/templates/protect-eval-files.ps1';payload='{"patch":"*** Evals/fixtures/api-compatibility/hidden/grade.py"}';reject=$true}
)
# reject cases must block with exactly exit 2; allow cases must pass with exit 0.
foreach ($c in $cases) {
    $code = Invoke-Hook $c.script $c.payload
    $results += [pscustomobject]@{ id = $c.id; exit_code = $code; expected = if ($c.reject) { 2 } else { 0 }; passed = if ($c.reject) { $code -eq 2 } else { $code -eq 0 } }
}

# ---------------------------------------------------------------------------------------------
# Launcher cases: the hook COMMANDS exactly as configured, run the way each harness runs them.
# Claude Code runs a command hook with sh -c (macOS, Linux), Git Bash (Windows) or PowerShell
# (Windows without Git Bash); Codex with the POSIX session shell, or command_windows under
# PowerShell on Windows. Each must block with exit 2 (reason on stderr) and must also fail closed
# when no PowerShell is installed or the hook crashes. A shell this host lacks is recorded as
# skipped, never as a pass that tested nothing.
# ---------------------------------------------------------------------------------------------
function ConvertTo-NativeArgument([string]$Value) {
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append('"')
    $slashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { [void]$builder.Append('\' * (2 * $slashes + 1)).Append('"'); $slashes = 0; continue }
        [void]$builder.Append('\' * $slashes).Append($ch)
        $slashes = 0
    }
    [void]$builder.Append('\' * (2 * $slashes)).Append('"')
    return $builder.ToString()
}

function Invoke-Native([string]$FilePath, [string[]]$Arguments, [string]$Stdin, [string]$WorkingDirectory, [hashtable]$Environment = @{}) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $FilePath
    $info.Arguments = (@($Arguments | ForEach-Object { ConvertTo-NativeArgument $_ }) -join ' ')
    $info.WorkingDirectory = $WorkingDirectory
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    foreach ($key in $Environment.Keys) { $info.EnvironmentVariables[$key] = [string]$Environment[$key] }
    # The harness pipes plain UTF-8. Windows PowerShell's Process writes the console input encoding's preamble
    # (a UTF-8 BOM on a UTF-8 console) into the child's stdin as soon as the pipe opens, which would make every
    # payload invalid JSON; so the pipe is opened under a BOM-less encoding, and only raw bytes are written.
    $noBom = [Text.UTF8Encoding]::new($false)
    if ($info.PSObject.Properties['StandardInputEncoding']) { $info.StandardInputEncoding = $noBom }
    $previousInput = $null
    try { $previousInput = [Console]::InputEncoding; [Console]::InputEncoding = $noBom } catch {}
    try {
        $process = [System.Diagnostics.Process]::Start($info)
        $stdinStream = $process.StandardInput.BaseStream
    } finally {
        if ($previousInput) { try { [Console]::InputEncoding = $previousInput } catch {} }
    }
    $stdoutTask = $process.StandardOutput.ReadToEndAsync()
    $stderrTask = $process.StandardError.ReadToEndAsync()
    $bytes = $noBom.GetBytes($Stdin)
    $stdinStream.Write($bytes, 0, $bytes.Length)
    $stdinStream.Flush()
    $stdinStream.Close()
    if (-not $process.WaitForExit(60000)) { try { $process.Kill() } catch {}; return [pscustomobject]@{ exit_code = 124; stdout = ''; stderr = 'timed out' } }
    $process.WaitForExit()
    return [pscustomobject]@{ exit_code = $process.ExitCode; stdout = $stdoutTask.Result; stderr = $stderrTask.Result }
}

function Add-LauncherResult([string]$Id, [int]$Expected, $Run, [string]$StderrMustContain) {
    $ok = ($Run.exit_code -eq $Expected)
    if ($ok -and $StderrMustContain) { $ok = ([string]$Run.stderr).Contains($StderrMustContain) }
    $script:results += [pscustomobject]@{ id = $Id; exit_code = $Run.exit_code; expected = $Expected; passed = $ok; stderr = ([string]$Run.stderr).Trim() }
}

function Add-Skipped([string]$Id, [string]$Reason) {
    $script:results += [pscustomobject]@{ id = $Id; exit_code = $null; expected = $null; passed = $true; skipped = $true; reason = $Reason }
}

$installMessage = 'Install PowerShell 7 (pwsh)'
$shCommand = Get-Command sh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$shExe = if ($shCommand) { $shCommand.Source } else { $null }
if ($onWindows -and $shExe) {
    # Git for Windows' bin\sh.exe is a launcher that puts its own git first on PATH; its usr\bin\sh.exe is the
    # shell itself and keeps the PATH each case sets (the stand-in git below must win).
    $plainSh = Join-Path (Split-Path -Parent (Split-Path -Parent $shExe)) 'usr\bin\sh.exe'
    if (Test-Path -LiteralPath $plainSh) { $shExe = $plainSh }
}
$cmdExe = if ($onWindows) { Join-Path $env:SystemRoot 'System32\cmd.exe' } else { $null }
try {
    # A PATH on which a POSIX sh (and nothing named powershell or pwsh) is found.
    $noPsPath = $null
    if ($shExe) {
        if ($onWindows) {
            $noPsPath = Split-Path -Parent $shExe
        } else {
            $noPsPath = Join-Path $work 'bin-no-powershell'
            New-Item -ItemType Directory -Force -Path $noPsPath | Out-Null
            New-Item -ItemType SymbolicLink -Path (Join-Path $noPsPath 'sh') -Target $shExe | Out-Null
        }
    }
    $noPsWindowsPath = if ($onWindows) { Join-Path $env:SystemRoot 'System32' } else { $null }

    # 1. The live and template Claude configurations, and the launcher files they name.
    $liveConfig = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root '.claude/settings.json') | ConvertFrom-Json
    $templateConfig = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root 'Claude/templates/settings.json') | ConvertFrom-Json
    $liveCommands = @($liveConfig.hooks.PreToolUse | ForEach-Object { $_.hooks } | ForEach-Object { $_.command })
    $templateCommands = @($templateConfig.hooks.PreToolUse | ForEach-Object { $_.hooks } | ForEach-Object { $_.command })
    $results += [pscustomobject]@{ id = 'claude-template-matches-live'; passed = (($liveCommands -join "`n") -eq ($templateCommands -join "`n")) }
    $launcherFiles = @('run-hook.sh', 'run-hook.cmd', 'protect-files.cmd', 'block-dangerous-command.cmd', 'protect-files.ps1', 'block-dangerous-command.ps1')
    $missing = @($launcherFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $root "Claude/hooks/$_")) })
    $results += [pscustomobject]@{ id = 'claude-launcher-files-present'; passed = ($missing.Count -eq 0); missing = $missing }
    $differing = @('run-hook.sh', 'run-hook.cmd' | Where-Object {
        (Get-FileHash -LiteralPath (Join-Path $root "Claude/hooks/$_")).Hash -ne (Get-FileHash -LiteralPath (Join-Path $root "Codex/templates/$_")).Hash })
    $results += [pscustomobject]@{ id = 'codex-launchers-identical-to-claude'; passed = ($differing.Count -eq 0); differing = $differing }
    $noInterpreterLiteral = @($liveCommands | Where-Object { $_ -match '(?i)^\s*(powershell|pwsh)(\.exe)?\s' })
    $results += [pscustomobject]@{ id = 'claude-command-not-a-bare-interpreter'; passed = ($liveCommands.Count -eq 2 -and $noInterpreterLiteral.Count -eq 0) }

    # 2. Every configured Claude command, run by each shell Claude Code uses, from a cwd outside the repo.
    $claudeEnv = @{ CLAUDE_PROJECT_DIR = $root }
    $hookCases = @(
        @{ name = 'protect-files'; allow = '{"tool_input":{"file_path":"C:/repo/src/app.py"}}'; reject = '{"tool_input":{"file_path":"C:/repo/.env"}}'; reason = 'Protected path' },
        @{ name = 'block-dangerous-command'; allow = '{"tool_input":{"command":"python -m unittest"}}'; reject = '{"tool_input":{"command":"git reset --hard HEAD"}}'; reason = 'Potentially destructive' }
    )
    foreach ($hook in $hookCases) {
        $configured = @($liveCommands | Where-Object { $_ -like "*$($hook.name).cmd*" })
        if ($configured.Count -ne 1) { $results += [pscustomobject]@{ id = "claude-$($hook.name)-configured-once"; passed = $false }; continue }
        $command = $configured[0].Replace('${CLAUDE_PROJECT_DIR}', $root)
        if ($shExe) {
            Add-LauncherResult "claude-$($hook.name)-sh-allow" 0 (Invoke-Native $shExe @('-c', $command) $hook.allow $work $claudeEnv)
            Add-LauncherResult "claude-$($hook.name)-sh-block" 2 (Invoke-Native $shExe @('-c', $command) $hook.reject $work $claudeEnv) $hook.reason
            $noPs = $claudeEnv.Clone(); $noPs['PATH'] = $noPsPath
            Add-LauncherResult "claude-$($hook.name)-sh-no-powershell-fails-closed" 2 (Invoke-Native $shExe @('-c', $command) $hook.allow $work $noPs) $installMessage
        } else {
            foreach ($suffix in 'sh-allow', 'sh-block', 'sh-no-powershell-fails-closed') { Add-Skipped "claude-$($hook.name)-$suffix" 'no POSIX sh on this host' }
        }
        if ($onWindows) {
            Add-LauncherResult "claude-$($hook.name)-powershell-shell-allow" 0 (Invoke-Native $psExe @('-NoProfile', '-Command', $command) $hook.allow $work $claudeEnv)
            Add-LauncherResult "claude-$($hook.name)-powershell-shell-block" 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $command) $hook.reject $work $claudeEnv) $hook.reason
            $noPs = $claudeEnv.Clone(); $noPs['PATH'] = $noPsWindowsPath
            Add-LauncherResult "claude-$($hook.name)-powershell-shell-no-powershell-fails-closed" 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $command) $hook.allow $work $noPs) $installMessage
        } else {
            foreach ($suffix in 'powershell-shell-allow', 'powershell-shell-block', 'powershell-shell-no-powershell-fails-closed') { Add-Skipped "claude-$($hook.name)-$suffix" 'Claude Code uses a PowerShell hook shell only on Windows' }
        }
    }

    # 2b. The opt in install (tools/init.ps1 -InstallHooks, release 0.7.3): the installed copy in a fresh repository
    # carries the same hook commands and byte-identical hook files, and its commands block and allow exactly like
    # the live ones. Without the switch nothing is installed, and a different existing settings file is never
    # overwritten.
    $initScript = Join-Path $root 'tools/init.ps1'
    $installRepo = Join-Path $work 'installed hooks repo'
    New-Item -ItemType Directory -Force -Path $installRepo | Out-Null
    $initRun = Invoke-Native $psExe @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $initScript, '-TargetRepo', $installRepo, '-InstallHooks') '' $work
    $installedSettingsPath = Join-Path $installRepo '.claude/settings.json'
    $results += [pscustomobject]@{ id = 'init-install-hooks-runs'; passed = ($initRun.exit_code -eq 0 -and (Test-Path -LiteralPath $installedSettingsPath)); exit_code = $initRun.exit_code; stderr = $initRun.stderr }
    $installedCommands = @()
    if (Test-Path -LiteralPath $installedSettingsPath) {
        $installedConfig = Get-Content -Raw -Encoding UTF8 -LiteralPath $installedSettingsPath | ConvertFrom-Json
        $installedCommands = @($installedConfig.hooks.PreToolUse | ForEach-Object { $_.hooks } | ForEach-Object { $_.command })
    }
    $results += [pscustomobject]@{ id = 'init-installed-commands-match-template'; passed = ($installedCommands.Count -eq 2 -and (($installedCommands -join "`n") -eq ($templateCommands -join "`n"))) }
    $notCopied = @(Get-ChildItem -LiteralPath (Join-Path $root 'Claude/hooks') -File | Where-Object {
        $copy = Join-Path $installRepo "Claude/hooks/$($_.Name)"
        -not (Test-Path -LiteralPath $copy) -or (Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $_.FullName).Hash } | ForEach-Object { $_.Name })
    $results += [pscustomobject]@{ id = 'init-installed-hook-files-identical'; passed = ($notCopied.Count -eq 0); differing_or_missing = $notCopied }
    $installedEnv = @{ CLAUDE_PROJECT_DIR = $installRepo }
    foreach ($hook in $hookCases) {
        $configured = @($installedCommands | Where-Object { $_ -like "*$($hook.name).cmd*" })
        if ($configured.Count -ne 1) { $results += [pscustomobject]@{ id = "init-installed-$($hook.name)-configured-once"; passed = $false }; continue }
        $command = $configured[0].Replace('${CLAUDE_PROJECT_DIR}', $installRepo)
        if ($shExe) {
            Add-LauncherResult "init-installed-$($hook.name)-sh-allow" 0 (Invoke-Native $shExe @('-c', $command) $hook.allow $work $installedEnv)
            Add-LauncherResult "init-installed-$($hook.name)-sh-block" 2 (Invoke-Native $shExe @('-c', $command) $hook.reject $work $installedEnv) $hook.reason
        } else {
            foreach ($suffix in 'sh-allow', 'sh-block') { Add-Skipped "init-installed-$($hook.name)-$suffix" 'no POSIX sh on this host' }
        }
        if ($onWindows) {
            Add-LauncherResult "init-installed-$($hook.name)-powershell-shell-allow" 0 (Invoke-Native $psExe @('-NoProfile', '-Command', $command) $hook.allow $work $installedEnv)
            Add-LauncherResult "init-installed-$($hook.name)-powershell-shell-block" 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $command) $hook.reject $work $installedEnv) $hook.reason
        } else {
            foreach ($suffix in 'powershell-shell-allow', 'powershell-shell-block') { Add-Skipped "init-installed-$($hook.name)-$suffix" 'Claude Code uses a PowerShell hook shell only on Windows' }
        }
    }
    $plainRepo = Join-Path $work 'plain init repo'
    New-Item -ItemType Directory -Force -Path $plainRepo | Out-Null
    $plainRun = Invoke-Native $psExe @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $initScript, '-TargetRepo', $plainRepo) '' $work
    $results += [pscustomobject]@{ id = 'init-default-installs-no-hooks'; passed = ($plainRun.exit_code -eq 0 -and (Test-Path -LiteralPath (Join-Path $plainRepo 'AGENTS.md')) -and -not (Test-Path -LiteralPath (Join-Path $plainRepo '.claude')) -and -not (Test-Path -LiteralPath (Join-Path $plainRepo 'Claude'))) }
    $ownRepo = Join-Path $work 'own settings repo'
    New-Item -ItemType Directory -Force -Path (Join-Path $ownRepo '.claude') | Out-Null
    $ownSettings = '{ "permissions": { "allow": [] } }'
    [IO.File]::WriteAllText((Join-Path $ownRepo '.claude/settings.json'), $ownSettings)
    $ownRun = Invoke-Native $psExe @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $initScript, '-TargetRepo', $ownRepo, '-InstallHooks') '' $work
    $ownKept = [IO.File]::ReadAllText((Join-Path $ownRepo '.claude/settings.json')) -eq $ownSettings
    $results += [pscustomobject]@{ id = 'init-install-hooks-never-overwrites-own-settings'; passed = ($ownRun.exit_code -ne 0 -and $ownKept -and -not (Test-Path -LiteralPath (Join-Path $ownRepo 'Claude')) -and -not (Test-Path -LiteralPath (Join-Path $ownRepo 'AGENTS.md'))); exit_code = $ownRun.exit_code }

    # 3. A hook that crashes (exit 1) or is missing blocks instead of letting the call through.
    $crashDir = Join-Path $work 'crash hooks'
    New-Item -ItemType Directory -Force -Path $crashDir | Out-Null
    Copy-Item -LiteralPath (Join-Path $root 'Claude/hooks/run-hook.sh'), (Join-Path $root 'Claude/hooks/run-hook.cmd') -Destination $crashDir
    Set-Content -Encoding ASCII -LiteralPath (Join-Path $crashDir 'crash.ps1') -Value 'exit 1'
    if ($shExe) {
        Add-LauncherResult 'launcher-sh-hook-crash-fails-closed' 2 (Invoke-Native $shExe @((Join-Path $crashDir 'run-hook.sh'), 'crash.ps1') '{}' $work @{}) 'exited 1'
        Add-LauncherResult 'launcher-sh-missing-hook-fails-closed' 2 (Invoke-Native $shExe @((Join-Path $crashDir 'run-hook.sh'), 'absent.ps1') '{}' $work @{}) 'is missing'
    } else {
        Add-Skipped 'launcher-sh-hook-crash-fails-closed' 'no POSIX sh on this host'
        Add-Skipped 'launcher-sh-missing-hook-fails-closed' 'no POSIX sh on this host'
    }
    if ($onWindows) {
        Add-LauncherResult 'launcher-cmd-hook-crash-fails-closed' 2 (Invoke-Native $cmdExe @('/d', '/c', (Join-Path $crashDir 'run-hook.cmd'), 'crash.ps1') '{}' $work @{}) 'exited 1'
        Add-LauncherResult 'launcher-cmd-missing-hook-fails-closed' 2 (Invoke-Native $cmdExe @('/d', '/c', (Join-Path $crashDir 'run-hook.cmd'), 'absent.ps1') '{}' $work @{}) 'is missing'
    } else {
        Add-Skipped 'launcher-cmd-hook-crash-fails-closed' 'cmd.exe exists only on Windows'
        Add-Skipped 'launcher-cmd-missing-hook-fails-closed' 'cmd.exe exists only on Windows'
    }

    # 4. The Codex template installed into a scratch repository, run from a subdirectory: the hook path must
    # not depend on the session cwd. A stand-in 'git' on PATH answers rev-parse, so no real git runs here.
    $toml = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root 'Codex/templates/config.toml')
    $posixMatch = [regex]::Match($toml, "(?m)^command\s*=\s*'''(.*)'''\s*$")
    $windowsMatch = [regex]::Match($toml, "(?m)^command_windows\s*=\s*'''(.*)'''\s*$")
    $results += [pscustomobject]@{ id = 'codex-template-has-both-commands'; passed = ($posixMatch.Success -and $windowsMatch.Success -and $toml -notmatch '(?m)^command\s*=\s*"powershell') }
    $repo = Join-Path $work 'codex repo'
    $hooksDir = Join-Path $repo '.codex/hooks'
    $subdir = Join-Path $repo 'src/deep'
    New-Item -ItemType Directory -Force -Path $hooksDir, $subdir | Out-Null
    foreach ($file in 'protect-eval-files.ps1', 'run-hook.sh', 'run-hook.cmd') { Copy-Item -LiteralPath (Join-Path $root "Codex/templates/$file") -Destination $hooksDir }
    $fakeGit = Join-Path $work 'fake-git'
    New-Item -ItemType Directory -Force -Path $fakeGit | Out-Null
    [IO.File]::WriteAllText((Join-Path $fakeGit 'git'), "#!/bin/sh`nif [ -n `"`$EG_FAKE_TOPLEVEL`" ]; then echo `"`$EG_FAKE_TOPLEVEL`"; exit 0; fi`necho 'fatal: not a git repository' >&2`nexit 128`n")
    [IO.File]::WriteAllText((Join-Path $fakeGit 'git.cmd'), "@echo off`r`nif not defined EG_FAKE_TOPLEVEL (echo fatal: not a git repository 1>&2 & exit /b 128)`r`necho %EG_FAKE_TOPLEVEL%`r`n")
    if (-not $onWindows) { & chmod 755 (Join-Path $fakeGit 'git') }
    $repoForGit = $repo.Replace('\', '/')
    $hiddenPatch = '{"tool_name":"apply_patch","tool_input":{"command":"*** Update File: Evals/hidden/grade.py"}}'
    $normalPatch = '{"tool_name":"apply_patch","tool_input":{"command":"*** Update File: src/app.py"}}'
    $pathSep = [IO.Path]::PathSeparator
    $withGit = @{ PATH = $fakeGit + $pathSep + $env:PATH; EG_FAKE_TOPLEVEL = $repoForGit }
    $noRoot = @{ PATH = $fakeGit + $pathSep + $env:PATH; EG_FAKE_TOPLEVEL = '' }
    if ($posixMatch.Success -and $shExe) {
        $posix = $posixMatch.Groups[1].Value
        Add-LauncherResult 'codex-posix-block-from-subdirectory' 2 (Invoke-Native $shExe @('-c', $posix) $hiddenPatch $subdir $withGit) 'immutable evaluation material'
        Add-LauncherResult 'codex-posix-allow-from-subdirectory' 0 (Invoke-Native $shExe @('-c', $posix) $normalPatch $subdir $withGit)
        Add-LauncherResult 'codex-posix-no-git-root-fails-closed' 2 (Invoke-Native $shExe @('-c', $posix) $normalPatch $subdir $noRoot) 'not found under the git root'
        $noPs = @{ PATH = $fakeGit + $pathSep + $noPsPath; EG_FAKE_TOPLEVEL = $repoForGit }
        Add-LauncherResult 'codex-posix-no-powershell-fails-closed' 2 (Invoke-Native $shExe @('-c', $posix) $normalPatch $subdir $noPs) $installMessage
    } else {
        foreach ($id in 'codex-posix-block-from-subdirectory', 'codex-posix-allow-from-subdirectory', 'codex-posix-no-git-root-fails-closed', 'codex-posix-no-powershell-fails-closed') { Add-Skipped $id 'no POSIX sh on this host' }
    }
    if ($windowsMatch.Success -and $onWindows) {
        $windows = $windowsMatch.Groups[1].Value
        Add-LauncherResult 'codex-windows-block-from-subdirectory' 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $windows) $hiddenPatch $subdir $withGit) 'immutable evaluation material'
        Add-LauncherResult 'codex-windows-allow-from-subdirectory' 0 (Invoke-Native $psExe @('-NoProfile', '-Command', $windows) $normalPatch $subdir $withGit)
        Add-LauncherResult 'codex-windows-no-git-root-fails-closed' 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $windows) $normalPatch $subdir $noRoot) 'not found under the git root'
        $noPs = @{ PATH = $fakeGit + $pathSep + $noPsWindowsPath; EG_FAKE_TOPLEVEL = $repoForGit }
        Add-LauncherResult 'codex-windows-no-powershell-fails-closed' 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $windows) $normalPatch $subdir $noPs) $installMessage
    } else {
        foreach ($id in 'codex-windows-block-from-subdirectory', 'codex-windows-allow-from-subdirectory', 'codex-windows-no-git-root-fails-closed', 'codex-windows-no-powershell-fails-closed') { Add-Skipped $id 'command_windows runs only on Windows' }
    }

    # 5. The configured commands themselves fail closed. With the Claude/hooks folder missing (the template
    # copied without it), a wrong CLAUDE_PROJECT_DIR, a missing or empty entry point, or a missing or crashing
    # launcher, every shell a harness may use must exit 2 with a message naming what is missing or broken.
    # (Before this check existed bash exited 1 and Windows PowerShell 0 in these cases: the call went through.)
    # Shells: sh, bash, bash --posix (macOS /bin/sh), dash and zsh when present, and the PowerShell hook shell.
    $shells = @()
    if ($shExe) {
        $shells += [pscustomobject]@{ label = 'sh'; exe = $shExe; args = @('-c'); kind = 'posix' }
        $shDir = Split-Path -Parent $shExe
        $bashExe = $null
        if ($onWindows) {
            # Git's usr\bin\bash.exe. The bash.exe on PATH may be C:\Windows\System32\bash.exe, which is WSL.
            if (Test-Path -LiteralPath (Join-Path $shDir 'bash.exe')) { $bashExe = Join-Path $shDir 'bash.exe' }
        } else {
            $found = Get-Command bash -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($found) { $bashExe = $found.Source }
        }
        if ($bashExe) {
            $shells += [pscustomobject]@{ label = 'bash'; exe = $bashExe; args = @('-c'); kind = 'posix' }
            $shells += [pscustomobject]@{ label = 'bash-posix'; exe = $bashExe; args = @('--posix', '-c'); kind = 'posix' }
        }
        foreach ($name in 'dash', 'zsh') {
            $candidate = if ($onWindows) { Join-Path $shDir "$name.exe" } else { $c = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1; if ($c) { $c.Source } else { $null } }
            if ($candidate -and (Test-Path -LiteralPath $candidate)) { $shells += [pscustomobject]@{ label = $name; exe = $candidate; args = @('-c'); kind = 'posix' } }
        }
    }
    if ($onWindows) { $shells += [pscustomobject]@{ label = 'powershell-shell'; exe = $psExe; args = @('-NoProfile', '-Command'); kind = 'powershell' } }
    $failScenarios = @(
        @{ id = 'hooks-folder-missing'; kind = 'both'; folder = 'proj-nohooks'; noHooks = $true; posix = 'proj-nohooks'; powershell = 'proj-nohooks' },
        @{ id = 'project-dir-wrong'; kind = 'both'; folder = 'proj-absent'; absent = $true; posix = 'proj-absent'; powershell = 'proj-absent' },
        @{ id = 'entry-point-missing'; kind = 'both'; drop = '{hook}.cmd'; posix = '{hook}.cmd'; powershell = '{hook}.cmd' },
        @{ id = 'entry-point-empty'; kind = 'both'; replace = '{hook}.cmd'; content = ''; posix = 'did not start its launcher'; powershell = '{hook}.cmd' },
        @{ id = 'sh-launcher-missing'; kind = 'posix'; drop = 'run-hook.sh'; posix = 'run-hook.sh' },
        @{ id = 'sh-launcher-crash'; kind = 'posix'; replace = 'run-hook.sh'; content = "exit 1`n"; posix = 'run-hook.sh exited 1' },
        @{ id = 'cmd-launcher-missing'; kind = 'powershell'; drop = 'run-hook.cmd'; powershell = 'run-hook.cmd' },
        @{ id = 'cmd-launcher-crash'; kind = 'powershell'; replace = 'run-hook.cmd'; content = "@exit /b 1`r`n"; powershell = 'exited 1' }
    )
    foreach ($hook in $hookCases) {
        $configured = @($liveCommands | Where-Object { $_ -like "*$($hook.name).cmd*" })
        if ($configured.Count -ne 1) { continue }
        foreach ($scenario in $failScenarios) {
            $folderName = if ($scenario.folder) { "$($scenario.folder) $($hook.name)" } else { "proj $($hook.name) $($scenario.id)" }
            $project = Join-Path $work $folderName
            if (-not $scenario.absent) {
                $hooksDir = Join-Path $project 'Claude/hooks'
                if ($scenario.noHooks) {
                    New-Item -ItemType Directory -Force -Path $project | Out-Null
                } else {
                    New-Item -ItemType Directory -Force -Path $hooksDir | Out-Null
                    Get-ChildItem -LiteralPath (Join-Path $root 'Claude/hooks') -File | Copy-Item -Destination $hooksDir
                    if ($scenario.drop) { Remove-Item -LiteralPath (Join-Path $hooksDir $scenario.drop.Replace('{hook}', $hook.name)) }
                    if ($scenario.ContainsKey('replace')) { [IO.File]::WriteAllText((Join-Path $hooksDir $scenario.replace.Replace('{hook}', $hook.name)), $scenario.content) }
                }
            }
            $command = $configured[0].Replace('${CLAUDE_PROJECT_DIR}', $project)
            foreach ($shell in $shells) {
                if ($scenario.kind -ne 'both' -and $scenario.kind -ne $shell.kind) { continue }
                $marker = ([string]$scenario[$shell.kind]).Replace('{hook}', $hook.name)
                Add-LauncherResult "claude-$($hook.name)-$($shell.label)-$($scenario.id)-fails-closed" 2 (Invoke-Native $shell.exe (@($shell.args) + @($command)) $hook.allow $work @{ CLAUDE_PROJECT_DIR = $project }) $marker
            }
        }
    }
    if (-not $shExe) { Add-Skipped 'claude-commands-posix-fail-closed' 'no POSIX sh on this host' }
    if (-not $onWindows) { Add-Skipped 'claude-commands-powershell-shell-fail-closed' 'Claude Code uses a PowerShell hook shell only on Windows' }

    # Codex blocks on exit 2 only when stderr is non-empty, so a crashing launcher, or one that exits 2 without
    # a word, must still leave a reason there.
    $codexBroken = @(
        @{ id = 'codex-posix-launcher-crash-fails-closed'; kind = 'posix'; file = 'run-hook.sh'; content = "exit 1`n"; marker = 'run-hook.sh exited 1' },
        @{ id = 'codex-posix-launcher-silent-block-has-reason'; kind = 'posix'; file = 'run-hook.sh'; content = "exit 2`n"; marker = 'Earned Green hook blocked this patch' },
        @{ id = 'codex-windows-launcher-crash-fails-closed'; kind = 'powershell'; file = 'run-hook.cmd'; content = "@exit /b 1`r`n"; marker = 'run-hook.cmd exited 1' },
        @{ id = 'codex-windows-launcher-silent-block-has-reason'; kind = 'powershell'; file = 'run-hook.cmd'; content = "@exit /b 2`r`n"; marker = 'Earned Green hook blocked this patch' }
    )
    foreach ($case in $codexBroken) {
        $brokenRepo = Join-Path $work "codex broken $($case.id)"
        $brokenHooks = Join-Path $brokenRepo '.codex/hooks'
        New-Item -ItemType Directory -Force -Path $brokenHooks | Out-Null
        foreach ($file in 'protect-eval-files.ps1', 'run-hook.sh', 'run-hook.cmd') { Copy-Item -LiteralPath (Join-Path $root "Codex/templates/$file") -Destination $brokenHooks }
        [IO.File]::WriteAllText((Join-Path $brokenHooks $case.file), $case.content)
        $brokenEnv = @{ PATH = $fakeGit + $pathSep + $env:PATH; EG_FAKE_TOPLEVEL = $brokenRepo.Replace('\', '/') }
        if ($case.kind -eq 'posix' -and $posixMatch.Success -and $shExe) {
            Add-LauncherResult $case.id 2 (Invoke-Native $shExe @('-c', $posixMatch.Groups[1].Value) $normalPatch $brokenRepo $brokenEnv) $case.marker
        } elseif ($case.kind -eq 'powershell' -and $windowsMatch.Success -and $onWindows) {
            Add-LauncherResult $case.id 2 (Invoke-Native $psExe @('-NoProfile', '-Command', $windowsMatch.Groups[1].Value) $normalPatch $brokenRepo $brokenEnv) $case.marker
        } else {
            Add-Skipped $case.id $(if ($case.kind -eq 'posix') { 'no POSIX sh on this host' } else { 'command_windows runs only on Windows' })
        }
    }
    # Codex falls back to cmd.exe as the session shell when it finds no PowerShell and runs a hook as
    # cmd.exe /C "<command>". command_windows is PowerShell, so under cmd it must still block with a reason.
    if ($windowsMatch.Success -and $onWindows) {
        $cmdInfo = New-Object System.Diagnostics.ProcessStartInfo
        $cmdInfo.FileName = $cmdExe
        $cmdInfo.Arguments = '/C "' + $windowsMatch.Groups[1].Value + '"'
        $cmdInfo.WorkingDirectory = $work
        $cmdInfo.UseShellExecute = $false
        $cmdInfo.CreateNoWindow = $true
        $cmdInfo.RedirectStandardInput = $true
        $cmdInfo.RedirectStandardOutput = $true
        $cmdInfo.RedirectStandardError = $true
        $cmdProcess = [System.Diagnostics.Process]::Start($cmdInfo)
        $cmdProcess.StandardInput.Close()
        $cmdErr = $cmdProcess.StandardError.ReadToEndAsync()
        $null = $cmdProcess.StandardOutput.ReadToEnd()
        $cmdProcess.WaitForExit()
        Add-LauncherResult 'codex-windows-under-cmd-fails-closed' 2 ([pscustomobject]@{ exit_code = $cmdProcess.ExitCode; stderr = $cmdErr.Result }) 'needs PowerShell'
    } else {
        Add-Skipped 'codex-windows-under-cmd-fails-closed' 'cmd.exe exists only on Windows'
    }
} finally {
    [Environment]::CurrentDirectory = $previousDirectory
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
$footprintAfter = Get-CheckoutFootprint
$appeared = @($footprintAfter | Where-Object { $_ -notin $footprintBefore })
$results += [pscustomobject]@{ id = 'run-left-the-checkout-unchanged'; passed = ($appeared.Count -eq 0); appeared_or_changed = $appeared }

$failed = @($results | Where-Object { -not $_.passed }).Count
$skipped = @($results | Where-Object { $_.PSObject.Properties.Name -contains 'skipped' -and $_.skipped }).Count
$report = [ordered]@{ schema_version = 2; run_at = [datetimeoffset]::Now.ToString('o'); cases = $results.Count; passed = $results.Count - $failed; failed = $failed; skipped = $skipped; results = $results }
if (-not $OutputPath) { $OutputPath = Get-EGReportPath 'security-hooks' }   # the temp folder; pass -OutputPath to keep it as evidence
$reportJson = ConvertTo-EGPortableText -Text ($report | ConvertTo-Json -Depth 8) -Root $root   # portable (<earned-green>, <temp>, ~): a report kept as evidence names no machine
$reportJson | Set-Content -Encoding UTF8 $OutputPath
$reportJson
if ($failed) { exit 1 }
