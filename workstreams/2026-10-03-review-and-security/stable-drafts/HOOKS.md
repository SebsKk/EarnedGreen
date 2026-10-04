# G4 hooks and O4 default on: drafts for Stable candidate B

Status 2026-10-04: drafted and proven on a copy of the repository. Nothing live was edited, no git was run on the repository, no paid calls. Every file below is a draft at the same path under `stable-drafts/`; promotion goes through a candidate package as usual.

Design rule: owner decision D6 (2026-10-04), which overrides the synthesis where they conflict. Hooks never permanently stop a person and stay as quiet as possible. A person can always go ahead. Agents get a hard deny only for clear harm; borderline actions get an ask, so the person decides in one click. The Stop hook nudges once and lets go. A hook that breaks fails open with a one line note, except where it guards secrets. Every block, ask and skip is counted locally so the keep review can see which hooks are noisy; demoting one stays an owner ruling (O6).

## Files

| Draft | What changed |
|---|---|
| `Claude/hooks/eg-hook-lib.ps1` | New. Shared helpers: project dir, hook settings file, awbp task state, read only git queries, local event log, deny and ask exits. |
| `Claude/hooks/block-dangerous-command.ps1` | Rewritten around deny, ask, allow (draft 3). |
| `Claude/hooks/protect-files.ps1` | Test freeze during a live awbp task (draft 2); NotebookEdit path fix. |
| `Claude/hooks/stop-checks.ps1`, `stop-checks.cmd` | New Stop hook (draft 1). |
| `Claude/hooks/protect-files.cmd`, `block-dangerous-command.cmd` | The cmd half sets `EG_HOOK_VIA=cmd` (see the ask limit below). |
| `Claude/templates/settings.json`, `.claude/settings.json` | Stop hook entry (same fail closed command shape, timeout 60); notes updated. PreToolUse commands unchanged. |
| `Claude/templates/pre-push` | New git pre-push hook (draft 4). |
| `Claude/templates/earned-green-hooks.json` | New example of the per repository hook settings. |
| `tools/init.ps1` | Hooks on by default, `-NoHooks` opt out, pre-push install (draft 5). |
| `Claude/OPERATING_CONTRACT.md` | Line 85 and the Stop paragraph now describe what the hooks do (draft 6). |
| `Evals/test-security-hooks.ps1` | 225 cases, including every case named in D6; the destructive command cases now expect an ask. |
| `awbp/tests/test_org_platform_hooks.py`, `test_org_platform_hook_failclosed.py` | Their block example was `git reset --hard`, which is now an ask; it is now `git push --force origin main master`, a deny. |

## Per repository settings

`<repo>/.claude/earned-green-hooks.json`, committed with the repository (example in `Claude/templates/earned-green-hooks.json`):

* `stop.checks`: list of `{name, argv, timeout_seconds, cwd}`. argv runs without a shell, so nothing is guessed or interpolated.
* `stop.enabled` (default true), `stop.code_extensions` (replaces the default code extension list).
* `git.default_branch`: a name or a list. Without it the hook asks git for origin's HEAD, else uses main and master.

## Draft 1. Stop hook (`stop-checks.ps1`)

A nudge, not a wall. It runs only when all of these hold, else it allows and says nothing:

1. `stop.checks` is configured, `stop.enabled` is not false, and `EG_STOP_CHECKS` is not `off` (the person's off switch).
2. `stop_hook_active` is false. The second attempt always goes through.
3. git shows changed code files (by extension), and that set of files (path, size, write time) differs from the last time this session was nudged. One nudge per state of the code.

Then it runs the checks: 10 s each by default, 30 s for all. If one fails it exits 2 with the check name, the command and the last 30 lines of output on stderr, which Claude Code hands to Claude as feedback; the message says to fix the code, not the tests, and that the next attempt to finish will go through.

Decisions and why:

* No checks configured: allow silently (D6.3). The hook never guesses a command: a guessed one may run the full suite every turn, or run nothing and pass forever (the same reason `project_detect.py` never guesses an invocation).
* A check that times out or whose program is missing does not count; it is written to the local log as `slow` or `missing` so the keep review sees it, and the stop goes through silently.
* Loops: no counter is needed. `stop_hook_active` true always allows, and the fingerprint stops a second nudge for the same code. Claude Code's own cap is a further backstop (the hooks reference read on 2026-10-04 says 10 consecutive blocks on the same rule; the contract said 8).
* Blocking uses exit 2 and stderr, which the docs allow for Stop. A JSON decision is not used because the configured command prints a stray line to stdout under the PowerShell hook shell (measured), which would spoil the JSON.
* Errors inside the hook and an unreadable settings file let the stop through with a one line `systemMessage` (D6.4). A missing launcher, hook folder or PowerShell still blocks, as for every Earned Green hook, because then the safety hooks are broken too.
* The earlier option to run the awbp pre-submit gate on Stop was dropped: it is slow and fails early in every task, which D6 rules out.

## Draft 2. Existing tests frozen during an awbp task (`protect-files.ps1`)

"Implementing" is read from what awbp already writes in `.agentic`, mirroring `awbp.previous_task`: `task.lock` present, `finished_at` empty, last activity within `AWBP_TASK_IDLE_HOURS` (default 4), and no pre-submit gate PASS on a non empty change after the last activity. An unreadable lock counts as live, as in awbp. awbp records no finer phase than live, so live is treated as the implement phase.

While the task is live:

* deny an Edit, Write, MultiEdit or NotebookEdit of a file `.agentic/baseline.json` pins, or of an existing file that looks like a test (`test_*.py`, `*_test.py`, `*_test.go`, `*.test.*`, `*.spec.*`, `*Test.cs` and similar, anything under `tests/`, `test/`, `__tests__/` or the detected test folder);
* ask before an edit of the hook settings (`.claude/earned-green-hooks.json`, `.claude/settings.json`, `.claude/settings.local.json`);
* allow new test files (tests first) and everything else.

In an ordinary session (no live task) nothing here applies (D6.2). Owner override: start Claude Code with `EG_ALLOW_TEST_EDIT=1`. If reading the task state fails, this rule steps aside (the gate is the backstop) while the secret and Stable rules still apply. protect-files as a whole keeps failing closed, because it guards secrets (the D6.4 exception).

Also fixed: NotebookEdit names its file in `notebook_path`; the shipped hook read only `file_path` and so refused every notebook edit.

## Draft 3. Command hook (`block-dangerous-command.ps1`)

| Decision | Commands |
|---|---|
| deny (exit 2) | a force push to the default branch (`--force`, `-f` in a flag cluster, `--force-with-lease`, a `+` refspec, `--all --force`, an implicit `git push -f` while on it); deleting the default branch (`:main`, `--delete`, `-d`) |
| ask | a direct push to the default branch (explicit, `HEAD:main`, `refs/heads/main`, implicit while on it); `--all`, `--mirror`; any other force push or branch deletion; `git push --no-verify`; `git commit --no-verify`, `--no-verif`, `-n` alone or in a cluster such as `-anm`; `-c core.hooksPath=...`; `git reset --hard`; `git clean -f`; `rm -rf` in every flag form; `Remove-Item -Recurse -Force` and aliases; `rd /s`; disk formatting; `curl` or `wget` piped into a shell; `iwr` or `irm` piped into `iex`; `drop table`, `drop database`, `drop schema`, `truncate table` |
| allow | everything else, silently, including a push to a feature branch, `--tags`, a dry run, and a commit message that merely contains `-n` |

Git global options (`-C dir`, `-c key=value`) and commands joined with `&&`, `;` or pipes are parsed. The default branch comes from the settings file, else `git symbolic-ref refs/remotes/origin/HEAD`, else main and master; git is asked only when the command pushes, and an unknown answer never denies. Errors inside the hook let the command through with a one line note and a `hook-error` log entry (D6.4).

Ask limit, measured: an ask is JSON on stdout. Under the PowerShell hook shell (Windows without Git Bash) the configured command prints a stray line before it, so the ask cannot be carried. The `.cmd` shims set `EG_HOOK_VIA=cmd`, and there the hook refuses instead, with a reason saying the person can run the command themselves or install Git Bash so the hook can ask. Under Git Bash, macOS and Linux the ask reaches the harness (tested).

## Draft 4. Git pre-push hook (`Claude/templates/pre-push`)

Installed by init into the clone's hooks folder with this machine's Earned Green path written in. For each pushed ref (deletions skipped) it calls, by path, `awbp/secret_scan.py` and `awbp/test_integrity.py` as `secret_scan.py --root <root> --diff <base> --head <sha>` and `test_integrity.py --repo <root> --base <base> --head <sha>` (matched 2026-10-04); with no base, or a script not yet in the checkout, it skips with a note.

* Secret scan: a finding stops the push, and so does a scan that cannot run (no Python, timeout): it fails closed (D6.4).
* Test integrity: a finding is printed and logged as a warning; the push goes on. People legitimately change tests, and D6 limits hard stops to clear harm.
* A person can always go ahead: `EG_SKIP_CHECKS="<why>" git push` skips both checks and logs the skip with its reason; `git push --no-verify` makes git skip the hook (git never runs it, so that skip cannot be logged). An agent using `--no-verify` meets an ask in the command hook.
* Each scan gets 60 s through GNU timeout when present. Found while testing: on Windows the first `timeout` on PATH can be `TIMEOUT.EXE`, which broke every scan, so the hook now uses `timeout` only after checking it is the GNU one.

## Draft 5. init: hooks on by default (O4)

Since P4b (2026-10-04) the init draft is a wrapper over awbp/repo_setup.py; the behaviour below is kept (checked on 22 fixtures and these 225 cases, artifacts/build-P4b.md). The replaced draft is at artifacts/p4b/init-hooks-builder-draft.ps1.

* Repository setup installs the hooks unless `-NoHooks` is given: `.claude/settings.json`, `Claude/hooks/`, and the pre-push hook.
* A different existing `.claude/settings.json` is never overwritten (today's hand merge rule). By default init keeps it, installs no Claude hook files, prints the merge to do by hand, and still writes the pointer block and the pre-push hook. Naming `-InstallHooks` keeps today's behaviour: stop before writing anything. `-InstallHooks -NoHooks` is refused.
* The pre-push hook is found without running git (`.git/hooks`, or the common dir for a worktree). An existing pre-push hook Earned Green did not write is kept with a note; a clone with `core.hooksPath` set (a hook manager) gets a note naming the lines to add; a folder that is not a clone gets none. The hook is written with LF endings.
* In the Earned Green checkout itself nothing is installed, as today.

## Draft 6. Contract drift

`Claude/OPERATING_CONTRACT.md` line 85 promised that protect-files blocks test files and that the command hook catches `curl | bash` and `drop table`; the shipped hooks did neither. The hooks now catch both commands (as asks), and the contract text is corrected for the test rule: it applies only during a live awbp task, by D6. The Stop paragraph now describes the shipped nudge hook instead of a hypothetical verify script. The file is reference only, so the correction rides with this candidate.

## Local counts (D6.5)

Every deny, ask, Stop nudge, slow or missing check, hook error, pre-push stop, warning and skip appends one JSON line to `EG_HOOK_LOG`, else `~/.earned-green/hook-events.jsonl`: time, hook, decision, rule, repository folder name, short reason. Command text is cut to 200 characters. A log that cannot be written never fails a hook. Nothing leaves the machine; no hook uses the network.

## Proof

On a copy of the repository without `.git` and without any `hidden` eval set, with the drafts applied and a private HOME and TEMP:

* `Evals/test-security-hooks.ps1`: 225 cases, 225 passed, 0 failed, 0 skipped (Windows, Git Bash sh, bash, dash where present, and the PowerShell hook shell).
* `python -B awbp/tests/run_all.py --only "test_org_*hook*"`: 2 suites, 135 checks passed, 0 failed. With the private TEMP deep inside the scratchpad, three Codex cmd.exe cases failed on path length (cmd cannot run a hook path over 260 characters); with a short private TEMP they pass. Nothing Codex related was changed.
* Bugs put back, each seen caught: the shipped protect-files, block-dangerous-command and init, asks turned into denies, logging removed and the code filter removed together failed 46 cases; `stop_hook_active` ignored, the human skip ignored and test integrity made blocking failed 4 more (`stop-active-flag-alone-allows`, `pre-push-human-skip-goes-ahead-and-is-logged`, `pre-push-test-integrity-only-warns`, `every-block-ask-and-skip-counted-locally`). With the drafts restored, all 225 passed again.

Cases D6 asked for, by id: `pre-push-human-skip-goes-ahead-and-is-logged`, `stop-second-attempt-allowed`, `stop-active-flag-alone-allows`, `stop-non-code-change-triggers-nothing`, plus `stop-human-off-switch-allows`, `stop-unconfigured-allows-silently`, `stop-slow-check-allows-silently-and-is-counted`, `command-hook-error-fails-open-with-note` and `every-block-ask-and-skip-counted-locally`.

The copy and the private HOME and TEMP were deleted at the end.

## Left open

1. Resolved 2026-10-04: the command lines are matched with the built scripts, and test_integrity's default makes an ordinary test edit a warning (D6).
2. bypassPermissions: the contract (line 61) says a PreToolUse deny holds even in bypassPermissions, citing the hooks guide. One read of the hooks reference on 2026-10-04 came back saying hooks do not run in that mode; a second read did not find the sentence. The page is too long for the fetch tool to read whole, so a person should check the current wording before the contract repeats either claim.
3. Stop limit: the reference read gave 10 consecutive blocks; the contract said 8 with `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`. The hook no longer depends on either number.
4. Asks under the PowerShell hook shell become refusals (see draft 3). Fixing it needs a launcher command that prints nothing to stdout under PowerShell; the launcher is shared with Codex and heavily tested, so it was not changed here.
5. D6.4 says a broken hook fails open. Inside the scripts it does. A missing launcher, hook folder or PowerShell still blocks every hook, because the same launcher guards secrets; splitting that is an owner call.
6. Agents can still change a frozen test through the shell (`sed -i`, redirection). The pre-submit gate catches it at the end of the task; a shell rule would be guesswork, so none was drafted.
7. `Claude/templates/pre-push` has no file extension, so `.gitattributes` gives it `text=auto`; init writes LF regardless. Adding `Claude/templates/pre-push text eol=lf` to `.gitattributes` would keep the source LF on Windows clones too.
8. Draft `.ps1` files use LF endings; `.gitattributes` normalises `*.ps1`, so this changes no committed bytes.
9. Nothing yet reads the local event log. A small summary for the keep review (counts per hook, decision and rule) is the natural next step.
10. Owner questions: should a person's `--no-verify` push also be visible somewhere (git cannot tell the hook)? Should `drop table` and `rm -rf` stay asks, or become silent for paths inside a scratch or build folder?
