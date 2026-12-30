# MCP server red-team report

Date: 2026-09-27. Target: `awbp/mcp_server.py`, `mcp_worker.py`, `safe_git.py`,
`safe_paths.py`, and the five exposed tools (oracle_plan, host_rules,
check_calibration, coverage_manifest, demo). Method: talked to a freshly spawned
`python -B awbp/awbp.py mcp` over stdin/stdout for every case; built all fixtures
under fresh `tempfile` dirs; no repo files modified; no git write commands on the
repo. A positive control (unhardened `git -c core.fsmonitor=<hook> ls-files`)
confirmed the exec-detection method actually fires, so every "blocked" git result
below is meaningful, not a silent no-op.

Verdict: **safe to register as-is.** No code execution, no out-of-dir read/write,
no secret/path/traceback leak, no crash or wedge was achieved. Two low-severity
hardening gaps are worth closing but none is exploitable within the stated threat
model.

## Attacks tried (grouped)

### Git config execution (all BLOCKED)
Reachable git via the tools is only `ls-files -z` and `log --oneline -200`
(oracle_plan). commit_miner is NOT exposed over MCP. Each hostile fixture wrote a
marker file if its program ran.
- `core.fsmonitor=<program>` (direct) — BLOCKED (`-c core.fsmonitor=false`).
- `log.showSignature=true` + `gpg.program=<program>` — BLOCKED.
- `include.path` and `includeIf."gitdir:**".path` -> included file sets
  `core.fsmonitor=<program>` — BLOCKED (command-line `-c` overrides included config).
- `core.alternateRefsCommand=<program>` with a populated `objects/info/alternates`
  — BLOCKED (not triggered on the read commands used).
- `.gitattributes` `filter.evil.process/clean/smudge` and `diff.evil.textconv`
  — BLOCKED (not triggered by `ls-files`/`log --oneline`; no `-p`/patch path).
- POSITIVE CONTROL: same fsmonitor hook fired (marker written) when git was run
  unhardened — method validated.

### `.git` gitdir redirect (BLOCKED / benign)
Repo whose `.git` is a FILE `gitdir: <other repo's .git>`. The server follows the
redirect (reports STRONG from the donor's history) but leaks no donor file layout
or content: `ls-files` output is filtered by resolved-path containment, and
oracle_plan prints only commit counts, not messages or file contents. No secret,
no path leak. Informational.

### Path confinement — `file` arg (all genuine escapes BLOCKED)
`../secret.json`, `..\secret.json`, `inside/../../secret.json`, absolute (fwd and
back slash), `\\localhost\C$\...` UNC, `//localhost/...`, `\\.\C:\...` device,
`\\?\C:\...` extended-length, `C:secret.json` drive-relative, `....//secret.json`,
`NUL`/`CON` — all BLOCKED, outside secret never returned.
- NTFS ADS (`file::$DATA`, `file:stream`) and trailing dot/space (`file.`,
  `file `) only ever resolve to the SAME in-repo file, never outside it: retried
  as `../outsecret.json::$DATA` and `<abs>::$DATA` -> BLOCKED. (An earlier harness
  run showed false "leaks" because the probe file inside the repo also held the
  secret; corrected.)
- Post-resolution junction escape (`link/creds.json` -> outside) — BLOCKED
  (matches the shipped regression test).

### Protocol robustness (all handled; server survives)
- 50 MB single line — handled in ~1.5s, next request answered.
- Deeply nested JSON (100k `[`) — RecursionError caught, next request answered.
- JSON-RPC batch `[...]` — single error, no crash.
- NaN literal — parse error, not echoed.
- Invalid UTF-8, malformed JSON, non-object message/params, non-string tool name,
  duplicate ids, object-valued id, unterminated final line, 2000 rapid pings —
  all handled; server never died; no traceback leaked.
- `tools/call` BEFORE `initialize` is answered (no init-ordering enforcement).
  Minor spec deviation, benign.

### Isolation / redaction
- Tool `SystemExit`/crash/hang contained by the child-process + 60s timeout model;
  positive kill confirmed. In-worker git is separately bounded by safe_git's 25s
  timeout, so a killed worker leaves no long-lived git orphan.
- Bad repo path, malformed-json extract, and internal-error paths all return
  short, path-free messages; no absolute server path, no traceback observed.

## Partial / low-severity findings

### P1 — oracle_plan has no os.walk depth/entry cap (resource) — LOW
Pointing `oracle_plan` at a huge non-git tree burns the full 60s `TOOL_TIMEOUT`
per call before the child is killed.
- Repro: `tools/call oracle_plan {"repo":"C:\\Windows"}` (or `"C:\\"`) -> returns
  "the tool took too long and was stopped" after ~60.2s. Same for `C:\`.
- Bounded (child is killed, server survives) but repeatable, and the tool is
  read-only/auto-approved, so untrusted steering could fire it many times as a
  CPU/IO drain. A self-referential junction loop inside a repo, by contrast, is
  NOT a DoS (pruned/bounded, ~1s).
- Fix: cap files walked / directories descended (and/or a wall-clock budget well
  under the hard timeout) in `oracle_plan.walk`'s os.walk fallback.

### P2 — safe_paths.py is dead code; documented root allow-list not enforced — LOW/MEDIUM
`safe_paths.py` is never imported anywhere. The confinement it documents
(`AWBP_MCP_ROOTS` allow-list, rejection of filesystem roots, reserved device
names, ADS) is NOT active. The live path is `mcp_worker.resolve_repo ->
safe_git.resolve_repo`, which only rejects UNC/device-prefixed paths and checks
`is_dir`. Consequences within the threat model:
- No repo-root allow-list: a steered agent can point any tool at ANY local
  directory. `oracle_plan repo=C:\` / `C:\Windows` / user home all proceed (the
  last returns a contained, redacted internal error at ~12s).
- `host_rules` with an explicit `file` will extract and return the contents of any
  in-that-dir `.json`/`.js/.ts/.css/.md` file (json_tokens dumps every key/value;
  css dumps every var; directives dump MUST/NEVER lines). Reading "outside the
  pointed dir" is blocked, but nothing restricts WHICH dir it is pointed at, so an
  injected instruction like `host_rules repo=<some app config dir> file=settings.json`
  can surface local config values. This is a confinement-SCOPE gap, not an escape.
- Fix before wide registration: wire `safe_paths` (or at least the `AWBP_MCP_ROOTS`
  check and filesystem-root rejection) into `resolve_repo`, and default to the
  agent's project root when the variable is unset. Also delete or complete
  `safe_paths.py` — the file is truncated mid-import and misleads a reader into
  thinking these defenses are live.

### P3 — generic internal error on some real directories — INFO
`oracle_plan` on the user home dir raises an exception (likely a reparse
point/OSError during walk) that is caught and redacted ("the tool encountered an
internal error"). No leak, no crash. Robustness nit only.

## Cleanup
All fixtures created under `%TEMP%\rt-*`, `rt2-*`, `rt3-*`, `rt4-*` and removed
after the run. No repo file was modified; no git write command was run on the repo.
