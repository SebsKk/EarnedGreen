# MCP server hardening report

Date: 2026-09-27. Scope: `awbp/mcp_server.py` and the capability modules reachable
from it. Two independent audits (`exposure-audit.json`, `design-review.md` M7/M6)
found and reproduced the vulnerabilities below. Every fix ships with a regression
test built from the exploit, in `awbp/tests/test_mcp_security.py` (stdlib only,
direct-run style). Each test was proved real by reproducing the exploit against a
copy of the original files first (`scratchpad/orig/awbp`), then confirmed fixed.

Constraints honoured: stdlib only; protocol version handling untouched; server not
registered anywhere; no writes to `Runtime/stable`, `Core`, `Models`, `Router`,
`Research/sources`; no git write commands; no tool run in a writing mode outside a
temp dir.

## Architecture change
- New `awbp/safe_git.py`: the ONE hardened way to run git. New `awbp/mcp_worker.py`:
  the capability tools, run in a child process. `mcp_server.py` is now only the
  protocol loop; every tool call is executed via `python -B mcp_worker.py` with a
  timeout, so a hang/crash/SystemExit in a tool cannot take the server down, and
  `-B` keeps demo's `exec_module` from writing bytecode into the repo.

## Findings, fixes, tests

### 1. Git executes target-repo-configured programs (unsafe)
- Evidence: `oracle_plan._run` ran `git ls-files`/`git log` with no hardening; a
  repo's own `core.fsmonitor` / `log.showSignature`+`gpg.program` then executed.
- Fix: all git routed through `safe_git.run/capture` (`oracle_plan.detect`/`walk`,
  `commit_miner._git`). Every call runs `git --no-optional-locks -c core.fsmonitor=false
  -c log.showSignature=false -c core.pager=cat -c diff.external= -c core.hooksPath=<empty dir>`
  with env `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=<empty file>`, `GIT_TERMINAL_PROMPT=0`,
  `GIT_OPTIONAL_LOCKS=0`, `GIT_ATTR_NOSYSTEM=1`, no shell, a timeout. Exec-capable
  keys per subcommand (fsmonitor, log.showSignature+gpg.program, core.pager,
  core.hooksPath, diff.external, diff.*.textconv/command, system/global config) are
  documented in the helper header; verified by a probe that each fired unhardened
  and none fired hardened.
- Tests: `test_git_config_cannot_execute_via_server`, `test_safe_git_neutralises_hooks_directly`.
  Before: `git_config_exec` marker `fsmonitor` fired. After: no marker.

### 2. commit_miner integer injection (unsafe)
- Evidence: `limit` reached git as `f"-{limit}"`; `limit="-output=PATH"` became
  `--output=PATH` and `git log` WROTE that file.
- Fix: `commit_miner._bounded_int` validates `limit`, `max_source_files`, `top` as
  bounded ints before git; `safe_git._validate_args` also refuses any option-shaped
  token not on its allow-list (defence in depth).
- Test: `test_commit_miner_limit_injection_refused`, `test_safe_git_refuses_unc_and_options`.
  Before: `written.txt` created. After: `ValueError`, no file; valid int still mines.

### 3. Path confinement (host_rules escape + junction escape)
- Evidence: `host_rules` honoured absolute and `../` `file` args; returned an
  outside file's full contents (secrets). glob/os.walk follow junctions out of repo.
- Fix: `mcp_worker.resolve_repo` uses `safe_git.resolve_repo` (existing local dir;
  rejects UNC `\\`, `\\?\`, device paths, non-dirs). `mcp_worker.resolve_file_within`
  rejects absolute/`..`/UNC and requires the REALPATH (post symlink/junction) inside
  the repo. `oracle_plan.walk` and `host_rules.discover` filter by resolved
  containment. Output reports repo-relative paths only.
- Tests: `test_host_rules_rejects_relative_escape`, `_absolute_path`, `_junction_escape`.
  Before: `host_rules_abs_escape` returned the secret. After: refused, secret absent.

### 4. Server robustness
- Evidence: non-object message, non-object params, non-string tool name each
  crashed (`AttributeError`/`TypeError`); invalid UTF-8 killed the stdin loop.
- Fix: `handle` type-checks message/params/method/name; batches (arrays) get a
  single error; `serve` reads bytes and decodes leniently; `_handle_message` wraps
  the handler in `except BaseException`; worker `dispatch` catches `BaseException`
  (incl. `SystemExit`); output uses `allow_nan=False` with a safe fallback; input
  NaN/Infinity rejected via `parse_constant`.
- Tests: `test_malformed_messages_are_handled_and_server_survives` (8 cases),
  `test_nan_is_rejected_not_echoed`, `test_worker_contains_systemexit`,
  `test_worker_exit_does_not_kill_server`. Before: `handle({})`/`[]`/`"s"` raised;
  real server crashed on FF FE bytes (exit 1) and never answered the next ping.
  After: each yields an error and the next request is answered (verified end-to-end).

### 5. Error redaction
- Evidence: tool errors returned `traceback.format_exc()` with absolute server
  paths and the caller's path; parse errors quoted the file.
- Fix: worker returns short path-free messages; unexpected detail goes to stderr
  only; parse-error text is generic; commit_miner/RuntimeError no longer include
  repo path or git stderr.
- Test: `test_bad_path_error_leaks_no_paths`. Before: traceback + absolute path
  present. After: "not a directory: ..." with no traceback, no server path.

### 6. Isolation and timeouts
- Fix: `_run_tool` runs each tool in `python -B mcp_worker.py`, `TOOL_TIMEOUT=60`,
  killed on timeout (`subprocess.run` kills the child). Protocol loop stays in parent.
- Tests: `test_hanging_tool_is_killed_by_timeout` (2s cap, killed ~2.0s),
  `test_worker_exit_does_not_kill_server`.

### 7. No writes by the server
- Fix: `sys.dont_write_bytecode = True` at server (and worker) start; workers use `-B`.
- Test: `test_server_writes_no_bytecode_into_repo` (no `.pyc` added or rewritten
  under `awbp` during a demo call). Pre-existing stale caches under
  `awbp/__pycache__` and `awbp/demo/**` are dated 2026-08-23..2026-09-27 09:58 —
  they PREDATE this work (present at session start), so they were left in place and
  are reported here rather than deleted. No `.pyc` was written or rewritten during
  any of this work's runs (verified: even edited modules keep their old mtimes).

### 8. Version from manifest
- Fix: `_read_version()` reads `Runtime/stable/manifest.json` `release`
  (now `0.6.7`) instead of hard-coded `0.6.6`; falls back safely if absent.
  Verified over `initialize`.

### 9. PowerShell tools
- Not reachable from the server. The MCP surface exposes only oracle_plan,
  host_rules, check_calibration, coverage_manifest, demo (pure Python). `cmd_mcp`
  invokes `mcp_server` only. The 9 `tools/*.ps1` scripts are audited but never
  invoked by the server, so no `-NoProfile -NonInteractive -ExecutionPolicy Bypass`
  wiring was needed here. Noted for whoever later exposes any of them.

## Test results
- `awbp/tests/test_mcp_security.py`: 44 passed, 0 failed (after fixes).
- Existing suites kept green: test_mcp_server 46/0, test_fact_ledger_and_host_rules
  32/0, test_oracle_plan_ownership 14/0, test_test_discovery 40/0, test_demo 27/0,
  test_facts_store 19/0, test_independence_and_calibration OK, test_knowledge 39/0,
  test_strategy_proposal 22/0.
- `test_api_catalog`: 2 pre-existing failures in `test_real_backend_exact_count`,
  which scans the external `VextrumBackend` repo (drifted 152 -> 372 endpoints).
  `api_catalog.py` is byte-identical to the original (hash match) and imports
  nothing changed here; the failure is unrelated to this task and was NOT introduced
  by it (the original "passes" only because the scratchpad copy has no sibling
  VextrumBackend, so the check skips).

## Not fixed / out of scope
- git callers NOT reachable from the server were left as-is per scope: `oracle_cli`
  (does `git worktree add/remove`, i.e. writes), `diff_oracle`, `project_detect`.
  If any is later exposed, route it through `safe_git` too.
- Injection-through-cards and the stateless-era protocol work (M6, `server/discover`)
  belong to the knowledge-layer task and were left untouched per the constraint not
  to change protocol version handling or add knowledge tools.
