# B3d: the final 0.7.0 re-verification (brief)

You refresh the Stable 0.7.0 candidate on the FINAL code and prove it, exactly as B3c did, so the owner
can approve it tonight. Read first, in this order:

1. `workstreams/2026-09-27-agent-knowledge-layer/artifacts/owner-decisions/B3c-candidate-refresh.json`
   (the procedure, the sandbox, the short-path lesson, what each eval checks).
2. `Research/candidate-packages/2026-09-28-stable-0-7-0/report.md` and
   `promotion/release_0_7_0_delta.txt` (item (9) and the VERIFIED / AFTER PROMOTION paragraphs).
3. The logs of everything that landed after B3c's snapshot (2026-09-28T20:02:47+02:00), listed below.

Repository root: `C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen`. Package:
`Research/candidate-packages/2026-09-28-stable-0-7-0`.

## What changed since B3c (all code and documents, no Stable file)

Each needs to be either recorded in delta item (9) (a sub-item naming its tests, or a clause in an
existing sub-item it refines) or shown to be already covered. Check every existing (9.x) sentence
against the code as it is now; one known case: (9.7) says setup's core_ready rests on "the
infrastructure gate", but since R2 the gate's knowledge-check row, like wsl-isolation, is a WARN for
core_ready (the release gate keeps both blocking).

- R-round, `owner-decisions/R-small-fixes.json`: core_ready no longer depends on the WSL isolation
  proof; tools/init.ps1 accepts an empty AGENTS.md or CLAUDE.md; route.ps1 lower-cases -ForceMode;
  oracle guide wording. Test: `awbp/tests/test_org_platform_r_small_fixes.py`.
- K, `owner-decisions/K-card-workflow.json`: `Knowledge/AUTHORING.md` and `awbp knowledge round`.
  Test: `awbp/tests/test_org_knowledge_round.py`.
- S, `owner-decisions/S-posix-mcp.json`: MCP capability checks SKIP with a reason where no PowerShell
  exists; answers show the server's temp folder as `<temp>`. Tests: `test_mcp_capabilities.py`,
  `test_org_cli2_shells.py` (POSIX branch).
- R2, `owner-decisions/R2-setup-hygiene.json`: run_all and the release gate FAIL when a run leaves a new
  top-level entry in the checkout (the PowerShell module-cache culprit); knowledge-check is a WARN row
  for setup's core_ready; -InstallCodex without WSL; benchmark preflight names the missing field.
  Tests: `test_org_platform_r2_hygiene.py`, `test_org_platform_r2_setup.py`.
- The lead's fixes after B3c (README log entries of 2026-09-28 from "R-ROUND" on):
  `test_org_preflight_target.py` (preflight -TargetRepo `.`), `test_org_strategy_cli_errors.py`,
  `test_org_probe_test_only_message.py`, `test_org_harness_messages.py` (capture quoting).
- The stranger-run fixes (README log entry "STRANGER RUNS DONE"; `org-readiness/stranger-windows.json`,
  `stranger-linux.json`): `awbp task --state-lives-in` answers for the live task
  (`test_org_state_lives_in_live.py`); a PASSing gate says how it accepted a requirement proven by an
  evidence row (`coverage_manifest.proven_by_gate`; `test_org_gate_manifest_wording.py`); a malformed
  evidence.json is a FAIL naming the fix, never a traceback (`test_org_evidence_shape_errors.py`); the
  README's raw stdio MCP script runs as printed (`test_org_readme_mcp_example.py`); `knowledge ack`
  hashes a newly added claim (`test_knowledge.py`).

Some of these may predate B3c's snapshot; check each against item (9) before adding anything. Keep
the delta short: the manifest is read at every bootstrap. ASCII, plain words, no em dashes, the same
style as (9.1) to (9.10). NOT CLAIMED stays: no correctness lift.

## What to do

1. Edit only inside the package: the delta (item (9) and the VERIFIED / AFTER PROMOTION numbers),
   `release_evals.py` (EV-DELTA-FACTS item9_facts extended to every new sub-item: each test named
   exists and PASSES, not SKIPs, on the payload copy; each log named exists), `new_case_mutations.py`
   (new cases seen failing first: a wrong delta naming a missing test, a named test that is red, one
   that only SKIPs, plus a control), `build_manifest.py` / the payload through the package's own
   scripts, `report.md`, `evidence/`, `claims.json` and `run-manifest.json` where they carry numbers.
2. Run the whole battery on two fresh scratch copies of the whole repository without `.git`,
   workstreams included, taken at the same moment, the payload applied to one (`run_verify.py`,
   `release_evals.py`, as B3c did). Scratch folders OUTSIDE the repository with short paths (B3c's
   lesson: TEMP past about 140 characters hangs a nested suite). Blocking evals must be 19 of 19 (or
   the new total, all passing).
3. Count the post-promotion card re-sync on the payload copy (cards citing a changed section, claims
   whose quote is gone) and put those numbers in AFTER PROMOTION.
4. Dry run `tools/promote-candidate.ps1 -Candidate 2026-09-28-stable-0-7-0` WITHOUT -Approve.
5. Log everything to `owner-decisions/B3d-candidate-final.json` (same fields as B3c's log: what
   changed, each eval result, suite totals on both copies, the dry run, the live-state check).

## Hard rules

- NEVER run promote-candidate with -Approve. Never edit a live Stable file (Runtime/, Core/, Router/,
  Models/, Research/sources/, AGENTS.md, CLAUDE.md, Claude/BOOTSTRAP.md, Codex/BOOTSTRAP.md).
- Never edit awbp code, tests, docs or cards. If a check fails on the final code, stop and report it
  with the exact output; do not work around it.
- Write nothing outside the package and your log file, except scratch folders outside the repository.
- No git commands that write. Never read anything under `workstreams/*/artifacts/sealed/` or `graded/`.
- Every child process runs with the sandboxed environment of `run_verify.py` (home, TEMP, LOCALAPPDATA,
  APPDATA, AWBP_ANCHOR_DIR inside scratch). Never touch the real `~/.claude`, `~/.agents`,
  `%APPDATA%\Claude`, OneDrive, or `~/.claude/skills/claude-sync`.
- Record path, size and mtime of every live repository file (without .git) before you start and after
  the dry run; the only differences allowed are inside the package, your log, and other agents' work
  (name them).
- Never restore, move or bulk-rewrite a folder. Kill a stuck process by PID and verify it is gone.
- Zero provider calls.

Report back: DONE or BLOCKED first, then the blocking eval tally, the suite totals on both copies, the
new VERIFIED and AFTER PROMOTION numbers, the dry run's result, and any failure verbatim.
