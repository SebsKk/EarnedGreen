<#
.SYNOPSIS
  Set up a repository with Earned Green (the pointer block, the hooks, the CI and security templates), or install
  the pointer block in the global ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md.

.DESCRIPTION
  A thin wrapper: awbp/repo_setup.py is the single source of what a repository set up with Earned Green gets
  (owner decision D5, 2026-10-04). It makes the plan (every file with its content, sha256 and action: create,
  update, same or conflict) and, unless -WhatIf or -PlanJson is given, writes the create and update files. The
  hosted read-only MCP tool eg_repo_setup makes the same plan from the same planner. Needs Python 3.11 or newer
  (python3, python or 'py -3').

  The pointer block: one managed block, between <!-- AGENTIC-WORK:BEGIN --> and <!-- AGENTIC-WORK:END -->, that
  points an agent at this checkout's Runtime/stable/manifest.json and Core/runtime.md, and names tools/route.ps1
  as on request only (release 0.7.3: agents no longer build a Context Pack for every task). A block already in the
  file is replaced in place; the rest of the file and its line ending (LF or CRLF) are kept. A missing file is
  created, and an existing empty (0-byte) file is treated as empty text: it gets the block alone.

  -TargetRepo (default: the current folder) writes <repo>/AGENTS.md and <repo>/CLAUDE.md. CLAUDE.md is left
  alone when one of its lines is exactly @AGENTS.md (spaces before or after it allowed, nothing else on the
  line): Claude Code then imports AGENTS.md, block included, so a second block would repeat it. A CLAUDE.md
  that only mentions @AGENTS.md inside other text, or not at all, gets its own block.

  -Global writes ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md only; no repository is touched.

  Hooks are ON by default when a repository is set up (owner decision O4, 2026-10-04; -NoHooks opts out). init
  then also installs the Claude Code hooks into the target: Claude/templates/settings.json becomes
  <repo>/.claude/settings.json, every file in Claude/hooks/ is copied to <repo>/Claude/hooks/, and the git
  pre-push hook (Claude/templates/pre-push, which runs Earned Green's secret scan and test integrity check) goes
  into the clone's git hooks folder. Under owner rule D6 they never permanently stop a person: the command hook asks
  the human about borderline commands and refuses only a force push to, or deletion of, the default branch; the
  Stop hook nudges once when changed code fails a fast check in <repo>/.claude/earned-green-hooks.json and lets the
  second attempt through; the pre-push hook can be skipped with EG_SKIP_CHECKS="<why>" (logged) or --no-verify.
  A <repo>/.claude/settings.json that already exists and differs from what would be written is never overwritten
  unless it is Earned Green's own copy that nobody edited (see the setup manifest below); otherwise it is kept
  (the hand merge rule). By default init then installs no Claude hook files, says so with the merge to do by hand,
  and still writes the pointer block and the pre-push hook. With -InstallHooks named explicitly it stops before
  writing anything, as before. An existing pre-push hook that Earned Green did not write is kept, with a note;
  so is a clone whose core.hooksPath points elsewhere (a hook manager), and a folder that is not a git clone gets
  no pre-push hook. The hooks folder is the one git reads (asked of git, so a linked worktree works); when that
  folder is shared with other worktrees of the clone, a hook written there would run for their pushes too, so
  init prints a warning and writes no pre-push hook unless -SharedHooks is named (D6: a note, never a block). In
  this checkout itself the hooks are already live, so nothing is copied.

  The CI and security templates (awbp/ci_templates.py) are written by default too (-NoCI opts out), fitted to the
  repository: the workflows always, the Python scanners when it is Python, the FastAPI route and tenant tests when
  it uses FastAPI, the migration check when it uses Alembic. An existing file that differs is kept unless it is
  Earned Green's own copy that nobody edited. The Python project is the repository root when it has a Python
  manifest, else the one first level folder that has one (a monorepo's backend/); -ProjectDir names it when that
  guess is wrong or there are several, and the security tests go into that project's tests folder.

  The setup manifest: init writes .earned-green/setup-manifest.json last, with the Earned Green release and the
  sha256 of each file it wrote (the pointer files excepted). On a later run .claude/settings.json, a Claude/hooks/
  file, the pre-push hook or a CI template that differs from the current template is refreshed only while it
  still hashes to its record, so nobody edited it. A file edited since then, or one that differs with no record (a
  repository set up before the manifest), is kept as a conflict with a note on what to merge by hand; move it
  aside and run init again to take Earned Green's copy.

  -WhatIf names each file it would write and writes nothing. -PlanJson prints the whole plan as JSON and writes
  nothing.

.PARAMETER TargetRepo
  The repository whose AGENTS.md and CLAUDE.md get the block. Default: the current folder.

.PARAMETER Global
  Write the user's global pointers (~/.claude/CLAUDE.md, ~/.codex/AGENTS.md) instead of a repository's.

.PARAMETER InstallHooks
  Install the hooks and stop before writing anything if a different .claude/settings.json is in the way. Hooks are
  installed by default, so this switch only makes a settings conflict an error. Not with -Global or -NoHooks.

.PARAMETER NoHooks
  Opt out: install no hooks (no .claude/settings.json, no Claude/hooks/, no pre-push hook).

.PARAMETER NoCI
  Opt out: write no CI or security templates.

.PARAMETER ProjectDir
  The folder, relative to the repository, that holds the Python project (for example backend). Default: the root
  when it has a Python manifest, else the one first level folder that has one. Not with -Global.

.PARAMETER SharedHooks
  Install the pre-push hook even when the git hooks folder is shared with other worktrees of the clone (it then
  runs for their pushes too). Without it init warns and writes no pre-push hook there. Not with -Global or -NoHooks.

.PARAMETER PlanJson
  Print the plan as JSON (content included) and write nothing.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File <earned-green>/tools/init.ps1 -TargetRepo <repo> -WhatIf

.EXAMPLE
  pwsh -File <earned-green>/tools/init.ps1 -Global

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File <earned-green>/tools/init.ps1 -TargetRepo <repo> -NoHooks -NoCI

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File <earned-green>/tools/init.ps1 -TargetRepo <monorepo> -ProjectDir backend
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$TargetRepo = (Get-Location).Path,
    [switch]$Global,
    [switch]$InstallHooks,
    [switch]$NoHooks,
    [switch]$NoCI,
    [string]$ProjectDir,
    [switch]$SharedHooks,
    [switch]$PlanJson
)

$ErrorActionPreference = "Stop"
$sourceRoot = Split-Path -Parent $PSScriptRoot

if ($Global -and $InstallHooks) { throw "-InstallHooks installs into a repository; it cannot be used with -Global." }
if ($InstallHooks -and $NoHooks) { throw "-InstallHooks and -NoHooks contradict each other; name one." }
if ($Global -and ($ProjectDir -or $SharedHooks)) { throw "-ProjectDir and -SharedHooks set up a repository; they cannot be used with -Global." }
if ($SharedHooks -and $NoHooks) { throw "-SharedHooks installs the pre-push hook and -NoHooks installs none; name one." }

. (Join-Path $PSScriptRoot '_python.ps1')
$python = Get-EGPython
$planner = Join-Path $sourceRoot "awbp/repo_setup.py"
if (-not (Test-Path -LiteralPath $planner -PathType Leaf)) { throw "The setup planner $planner is missing." }

$plannerArgs = @('-B', $planner, '--earned-green-path', $sourceRoot)
if ($Global) {
    $where = Join-Path $HOME ".claude/CLAUDE.md"
    $plannerArgs += @('--global', '--home', $HOME)
} else {
    $where = (Resolve-Path -LiteralPath $TargetRepo).Path
    $plannerArgs += @('--target', $where)
    if ($NoHooks) { $plannerArgs += '--no-hooks' }
    if ($NoCI) { $plannerArgs += '--no-ci' }
    if ($InstallHooks) { $plannerArgs += '--install-hooks' }
    if ($SharedHooks) { $plannerArgs += '--shared-hooks' }
    if ($ProjectDir) { $plannerArgs += @('--project-dir', $ProjectDir) }
}
if ($PlanJson) { $plannerArgs += '--plan-json' }
elseif ($PSCmdlet.ShouldProcess($where, "write the Earned Green setup plan (create and update files only)")) { $plannerArgs += '--apply' }

$run = Invoke-EGNative -FilePath $python.Path -ArgumentList (@($python.Arguments) + $plannerArgs) -Environment @{ PYTHONIOENCODING = 'utf-8'; PYTHONDONTWRITEBYTECODE = '1' }
if ($run.StdOut) { [Console]::Out.Write($run.StdOut) }
if ($run.StdErr) { [Console]::Error.Write($run.StdErr) }
if ($run.ExitCode -eq 1) { throw "init: the setup was refused and nothing was written (see the reason above)." }
if ($run.ExitCode -ne 0) { throw "init: the setup planner failed (exit $($run.ExitCode)); nothing was written." }
