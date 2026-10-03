# Org-readiness fix round (O1-O6), 2026-09-28

Owner bar: verified in every detail, nothing hard-coded, maintainable, agent-accessible, ready for the
whole organisation. Inputs: three read-only audits (scratchpad `audit-hardcoding.json` 31 findings,
`audit-agent-access.json` 16 findings + 26 coverage gaps, `audit-maintainability.json` 24 findings),
copied here as `audit-*.json`.

## Rules for every owner

- Edit only the files you own (below), plus new test files `awbp/tests/test_org_<area>_*.py`.
- Never edit Stable: `Runtime/`, `Core/`, `Router/`, `Models/`, `Research/sources/`, `AGENTS.md`, `CLAUDE.md`,
  `Claude/BOOTSTRAP.md`, `Codex/BOOTSTRAP.md`; never `Knowledge/data/cards/`. No git. `python -B`.
- Test-first: each fix has a check seen failing on the current code, then passing, then proven to bite by
  reverting in a scratch process. Full suites at the end. Log to `owner-decisions/O<n>-*.json`.
- Routing decisions must not change (the 0.7.0 candidate verifies 344 decisions identical).
- A behaviour change that other code or scripts consume (exit codes, JSON fields, file locations) lists its
  consumers (grep) and keeps each working.

## Ownership

| owner | files |
|---|---|
| O1 CLI and pack | awbp/awbp.py, awbp/prepare_context.py, awbp/verification_loop.py, awbp/__main__.py |
| O2 MCP, skill, knowledge | awbp/mcp_server.py, awbp/mcp_capabilities.py, awbp/mcp_worker.py, awbp/mcp_exclusions.json, awbp/safe_paths.py, awbp/knowledge.py, Knowledge/data/skill.template.md, awbp/tests/test_mcp_*.py, awbp/tests/test_knowledge.py |
| O3 harness core | awbp/harness_checks.py, awbp/necessity_probe.py, awbp/pre_submit_gate.py, awbp/coverage_manifest.py, awbp/oracle_plan.py, awbp/host_rules.py, awbp/project_detect.py, awbp/api_catalog.py, awbp/check_admission.py, awbp/check_authoring.py, awbp/check_adversary.py |
| O4 routing and strategy | awbp/adaptive_router.py, awbp/execution_strategy.py, awbp/resolve_capability_profile.py, awbp/claims_ledger.py, awbp/vault_hygiene.py, awbp/fixture_admission.py, awbp/modules/, new awbp/eg_paths.py, new awbp/risk-signals.json |
| O5 PowerShell, platform, setup | every *.ps1 (tools/, Evals/, Setup/, awbp/awbp.ps1, Claude/hooks/, Codex/hooks/), *.sh, .claude/settings.json, Claude/templates/, Codex/templates/, .gitignore, .gitattributes, new tools/_python.ps1, new Claude/hooks launcher |
| O6 test infrastructure | new awbp/tests/run_all.py, new awbp/tests/conftest.py (or pytest.ini), awbp/tests/test_api_catalog.py, the five powershell-calling tests, awbp/tests/test_fix_batch2_followups.py timestamps, awbp/safe_git.py |

## Contracts between owners (fixed here so owners work in parallel)

- C1 (O4 creates first, O1 and O2 import): `awbp/eg_paths.py` with `find_root(start=None) -> Path` (walks up to
  the folder holding `Runtime/stable/manifest.json`; else raises RuntimeError "Earned Green checkout
  (Runtime/stable/manifest.json) not found above <path>") and `cli_command() -> str` (the runnable command:
  the running interpreter, `-B`, and the absolute path of `awbp/awbp.py`, quoted for the platform).
- C2 (O4 creates first, O5 reads in route.ps1): `awbp/risk-signals.json` `{"schema_version": 1, "vocabularies":
  {"<name>": [phrases]}, "consumers": {"<name>": ["route.ps1", "adaptive_router.py", ...]}}`, built from the
  lists in route.ps1, adaptive_router.py and execution_strategy.py without changing any routing decision.
- C3 (O3 writes, O1 reads): `.agentic/pre-submit-result.json` gains `"change": {"empty": bool,
  "substantive_hunks": int}` and `"necessity": {"verdict": "EARNED|NOT EARNED|NOTHING TO PROBE|missing|stale", ...}`.
  A gate PASS finishes a task only when `change.empty` is false; an absent field keeps today's behaviour.
- C4 (O6 creates, O5 calls from tools/release-gate.ps1): `python -B awbp/tests/run_all.py [--jobs N] [--json PATH]`,
  exit 0 only when every suite passes; sandboxes HOME, TEMP and AWBP_ANCHOR_DIR itself.
- C5 (O5 creates): `tools/_python.ps1` exposing `Get-EGPython` (python3, python, py -3; version >= 3.11 checked).

## O7 docs (after O1-O6 land; the docs describe the final behaviour)

Owns README.md, START-HERE.md, CAPABILITIES.md, BENCHMARKS.md, Setup/*.md, package.json. Inputs: the O1-O6
logs, `owner-decisions/audit-W5.json` (problems and the START-HERE walkthrough), and the three audits.
- START-HERE end to end for a new agent in a foreign repository: runnable commands (no bare `awbp`), the lite
  route (what to do when `awbp task` routes lite: `--force-mode standard` or proceed with the gate only), the
  pre-submit gate as a numbered step, `awbp task --finish`, adding a repo test (now credited by the probe), one
  task per working copy and the worktree rule, `--json` and the exit-code table.
- README: replace `python -m awbp` with the runnable form; Python version (what is tested); PowerShell 7 on
  macOS/Linux for the bootstrap and hooks; MCP registration for Claude Code and Codex; `install-skill`; the
  eg_ tool list matching the server; one onboarding path (Setup/quickstart.md and Setup/README.md point at it).
- audit-W5 precision items: unparseable reverts are unjudgeable only for .py files; the vanilla-loop 0.125
  trial was invalidated by the protected-files check (say so wherever the number appears); CAPABILITIES'
  "only wins come from a mechanism nothing calls" vs its section A rows 2-3; CAPABILITIES line 52 "admits only
  discriminating ones" (regression guards too); earned-green.md H1 (no card cites it).
- package.json: name, description and scripts true to the repository (no missing main, no failing test script).
- awbp/MCP-PROTOCOL-NOTES.md:31 says every cacheable result is public; server/discover and tools/list are now
  private-cached (O2). README's MCP tool list: the 34 eg_ names in O2-mcp.json item 4; AWBP_MCP_ALL_TOOLS=1
  lists all 34 outside the checkout (25 by default); eg_status `cli` and roots.

## Lead follow-ups (collected from the owners' logs)

- 0.7.0 candidate `promotion/release_evals.py` ~235-236 regex-scrapes the security list from adaptive_router.py:
  read `awbp/risk-signals.json` instead (O4 moved the vocabulary), then re-run the candidate's verification.
- DONE `awbp/findings-index.json`: unread (policy_path returns only the promoted path; vault_hygiene checks the
  stable path; test_org_routing_roots proves it with decoys) and byte-identical to
  Research/knowledge-base/findings-index.json: moved to scratchpad/removed-dead-copies; routing, security-slot,
  router-signal and vault suites green.
- DONE test_fix_check_exit_codes.py moved to the one exit-code table (loop 3 -> 4 integrity, 2 -> 5 stopped,
  unknown -> 1 red labelled NOT an integrity failure with the loop's code named); 9/0.
- DONE project_detect.py wrote bytecode when run directly (O1 report): test_fix_no_bytecode now DISCOVERS every
  awbp module with a __main__ block instead of a hand list (red on project_detect only), flag added; 39/0.
- DONE owner kept the stricter gate: the gate's proof advice and the lean pack text now agree
  (test_org_gate_proof_advice.py, 3 red before, 6/0 after). Run for real (scratchpad gate-proof-exp): an agent
  check with requirement_ref alone proves the requirement, a verified evidence row proves it, and an appended
  check carrying "authored_by": "harness" fails the gate for integrity, so the advice now warns against it.
- DONE the repo-root `Microsoft/` PowerShell ModuleAnalysisCache: O5's baseline run (fresh USERPROFILE, repo cwd);
  fixed with a guard case; folder removed; a full run_all afterwards left the repo root unchanged.
- DONE eg_validate_spec echoes /tmp paths on WSL: the S-round shows the server's temp folder as `<temp>`.
- DONE test_org_routing_eg_paths failed only inside the release gate: when no one line runs in every shell,
  eg_paths prints the calling shell's form (P2 design) and the gate launches Python from PowerShell; the test
  now pins AWBP_SHELL for its plain-form checks (14/0 from PowerShell and bash; cli2 shells 47/0).
- OWNER STEP doctor's only FAIL on this machine: Codex is installed and ~/.codex/AGENTS.md (the global pointer)
  is missing: `tools/init.ps1 -Global` or `setup.ps1 -GlobalPointers` (the owner's machine config).
- DONE issues.json D-strategy-default and D-model-switching-vs-pack-selectors retired (settled by #42/#41);
  round 4b wrote the cards the new-cards slice asked for (requirement proofs, protected test files, maintaining
  Earned Green).
- DONE card re-sync (rounds 4 to 4f), knowledge build, skill reinstall; both stranger runs completed and their
  friction was fixed (README log, 2026-09-28 STRANGER RUNS DONE).
- OPEN (issue-setup-gate-platform-tools-intermittent; a plain run after -InstallCodex failed the same way once, so not -LoginCodex alone), unexplained (2026-09-29): a card fixer ran `setup.ps1 -LoginCodex` twice in a sandbox and setup exited 1
  both times because the infrastructure gate's awbp-tests row failed on test_org_platform_tools.py; plain setup
  between them passed 16/16, and the suite passes alone and three times in parallel (54/54 each). -LoginCodex starts
  a real `codex login --device-auth` in WSL that waits for a person, which is the likely difference; reproducing it
  needs the owner at the device login. Next: run `setup.ps1 -LoginCodex` once with the owner present and read the
  gate's awbp-tests row in Evals/local/setup-status.json.
- DONE 0.7.0 re-verification on the final code (B3d-candidate-final.json: 19/19, 98/98 suites, dry run clean);
  DONE 2026-09-29: approved and promoted (release gate -Mode promotion 18/18, no skip); card round 5 re-synced 96 cards, independently re-audited.
- OPEN (owner said do it, 2026-09-29): an `awbp evidence add` helper (Linux stranger: consumer_inspections and requirement rows
  are hand-written JSON copied from the error text). Since 2026-09-28 check and the gate name every mistake in
  the file with the right shape (evidence-json), so this is convenience, not safety.

## Protected-files anchor (2026-09-29/30): done, code frozen

Owner ruling T1 (owner-decisions/T1-protected-files-threat-model.json): the gate states its limit (it cannot
stop an agent that rewrites the gate code in .agentic, the external anchor or git history); carried test
changes are a WARNING in every mode; honest users never FAIL. Seven adversarial code reviews
(card-pass/round6c-pre-071/code-review-anchor-*.json); review 7 found no high or medium issue (FREEZE OK).
The promise and the limit are START-HERE.md step 3.

Deferred low items (code-review-anchor-7.json), for a later round, none blocking:
- awbp task's own no-git warning still advises "restore ... start again" for a file this task no longer
  protects (the gate's warning is fixed).
- The dropped warning says "no longer tracked" when there is no git.
- "protected file changed" gives no advice when the file is data; adding a snapshot to a tracked .snap file
  fails by design (owner may rule).
- Maven/Gradle src/test/java and Go tests beside the code are never protected and awbp task says nothing
  (step 3 states it).
- In the fallback, a coverage report under tests/htmlcov counts its .js files as test code.
- A workspace pinned by the round-5 code gets one dropped warning (pins now keep the Tests/ case).
- START-HERE line 160 is 134 characters.
- Runtime/adaptive-modes.json continuity condition must say standard or critical (Stable file: 0.7.1 candidate).
- tools/test-wsl-isolation.ps1 fails on this machine: Docker Desktop's WSL integration exposes /Docker/host
  (machine setting, not code; blocks the release gate's isolation proof here).

Found by the v10 content re-audit (retrieval-095/content-v10-reaudit.json), deferred, none blocking:
- awbp/pre_submit_gate.py `_coverage`: its comment says coverage_manifest.build raises ONLY on a duplicate
  id or an id-less check; build also raises on an id-less dimension, an off-ladder provenance and a non-list
  covers (stale comment).
- `recorded_evidence_findings` (what `awbp evidence done` uses) drops the coverage bookkeeping-defect
  failure; only the full gate shows it.
- The gate silently drops ledger requirements that have no id.

Found during P1 (hybrid retrieval), deferred:
- A paid embedding call cut at the wall-time limit is stored by HermesAIMeter as an error row with no tokens,
  even when the provider had answered, so its cost is missing from the meter (cost-tracking owner).
- The adaptive router routes "write a plan to deploy to production ..." as critical: the non-executing
  vocabulary does not catch "write a plan" (safe direction, but over-escalates).

- Claim coverage of card text (found by the v14 split re-audits, 2026-10-01): a strict re-auditor requiring every fact in a card's title, summary, limits and evidence.detail to be carried by a claim on that card found unsourced facts that predate the split in all three parents (budgets, run figures, dates, a release number). The rest of the catalogue was never audited to that standard. Next card round: apply it to every current card (re-auditor brief retrieval-095/SPLIT-REAUDIT-BRIEF.md test 3), add claims or trim.

- Next Stable release (found by the 0.7.1 card round, 2026-10-01): three texts say a gate PASS finishes a task:
  0.7.1 notes item (3), START-HERE step 2 and the awbp.py _answer_for_live_task docstring. The code
  (gate_change_known_nonempty, _unfinishing_pass) counts only a PASS on a change it measured as not empty, so a
  lite task (no snapshot) is never finished by its PASS; shown in a sandbox. The cards lesson-ask-where-state-lives
  and tool-awbp-task now say so with code claims. START-HERE and the notes are Stable: correct them in the next
  candidate; the docstring with them. Also: CAPABILITIES.md still names the manifest keys 0.7.1 moved
  (release_0_6_2_delta, release_0_6_4_delta, "manifest 0.6.0 notes"); tool-commit-miner quotes it, re-quote when
  it is reworded.

- Not cards (owner ruling 2026-10-02: cards guide real use cases, never small details). The three gaps a real
  agent named on the hosted path (time zones and date boundaries, an alert when a scheduled run never lands,
  money as decimals) are details: where they belong, they are examples inside the broader cards that already
  cover the moment (rule-behaviour-changing-ambiguity-blocks-completion and rule-settle-domain-invariants-up-front
  for definitions; lesson-capability-must-run-unprompted for a job nobody sees run), added in a normal card round.
- Card usefulness (retrieval-095/card-usefulness.json, v12 and v13 graded runs, 68 task runs): 45 of 171 cards
  never opened, mostly the harness manual (16 tool cards and most procedure and definition cards, needed only
  when an agent runs awbp); a few narrow rules never opened (rule-claude-code-permission-rules-use-edit-read,
  rule-regex-challenge-tests, rule-platform-features-only-when-confirmed, rule-design-references-with-consumer,
  rule-model-switching-recommendation-only) to review for merge, retire or reference; rule-verify-final-state and
  rule-no-completion-without-proof opened often but judged relevant 0 of 14 and 0 of 8 times (they apply to every
  task, so they belong in the always-loaded basics, not the catalogue). Decide in the scaling work: the harness
  manual out of the default catalogue (it stays reachable by id and search).

- DONE 2026-10-02: tool-mcp-server carries the hosted path (re-audit 2 PASS). Lows: add a claim at
  awbp/eg_service.py > call quoting `if name not in HOSTED_TOOLS:` for "only those ten"; the "ten tools in all"
  count needs both HOSTED_TOOLS claims (one-line quotes, the tuple spans two lines); the summary could name the
  hosted path.

- 0.7.1 card round lows (round-071 re-audits, all cards PASS): lesson-ask-where-state-lives claims[3] text
  "With no task text" is not in its quote; its do[2] "leaving out .env files" (also .env.*, templates kept, over
  the cap skipped). tool-awbp-task do[4] "no awbp command after it" means no awbp activity. tool-awbp-evidence-done
  is 156 characters under the card limit; its 2026-10-01 note could say "among its failures". tool-commit-miner new
  claim text says "the repository's own fixture" (quote: "a fixture"); before_ref `sha^` needs quoting in cmd.exe.
  procedure-earned-green-startup: AGENTS.md keeps the tools/init.ps1 block. Missing backlinks (C11): rule-never-
  weaken-checks and tool-execution-strategy to tool-awbp-task; rule-protect-existing-test-files to tool-awbp-
  evidence-done; procedure-oracle-cli-pins and finding-diff-derived-predicates-narrow to tool-commit-miner;
  tool-awbp-task to deadend-strategy-proposal-picked-losing-arm.

- tool-mcp-server lows (eg_catalogue re-audit 2, 2026-10-01, PASS): the claim "With AWBP_MCP_ALL_TOOLS=1 it
  lists all 36." quotes a line that does not name the variable; drop ", paged" from the eg_catalogue claim
  text (the next claim carries it); add the README line "Nine more read the Earned Green checkout itself" as
  the claim for "nine"; the summary has two colons in a row.

- v14 split lows (retrieval-095/split-v14/verdicts-R5.json, 2026-10-01; no high or medium remained):
  tool-awbp-ingest-findings: the re-freeze happens only when at least one finding is added; severity comes
  from the row and only defaults to blocking; add claims for `"kind": "finding",` and for
  `problem = _append_anchor_step(suite, step)`; with an external anchor the gate starts from the anchored
  digest (pre_submit_gate.py), so say "the task-time digest (the anchored copy when there is one)".
  tool-awbp-check: unchanged parent do and limits items carry no claim though true in the code (MCP
  integrity check, exit 5 after the budget, UNEXPECTED EXIT, bytecode removal, diff_oracle in every pack,
  exit 2 with no suite, task.lock activity); the run dates were dropped in the split.

- eg_retrieve worst case (measured 2026-10-01 after v13): the 30 largest retrieve entries sum to about 40,000 characters, over RESPONSE_CAP 36,000, so a query that ranks them all trims (the server now drops dense_matched, then differs_from, then summaries, from the tail). It was over before v13 too. If eg_retrieve stays the product path: page it (offset and next_offset, as eg_list_cards does) instead of trimming.

- Card sourcing (found by the v13 summary verifier A3, 2026-10-01): lesson-run-artifacts-can-leak-credentials says "eight retained run workspaces", but no claim, do, check or limit supports the number. Source it from its run record or drop it. (Corrected the same day: "4,925-commit" on lesson-execute-instructions-on-unseen-repo is in the manifest, release_0_6_6_delta, and the v14 split adds that claim.)

- DONE 2026-10-02, claim coverage round (artifacts/claim-coverage/): every current card audited for facts its claims do not carry (about 1,250 findings on 208 cards), fixed by batch, re-audited independently, one medium fix pass and a final targeted check. Stopping rule applied: high and medium findings fixed (false statements, overstated wording, claims beyond their quotes, harmful trims); LOW findings (true details with no claim, 270) are logged in artifacts/claim-coverage/known-low-gaps.json and not chased round after round, because each fresh strict reader finds new ones (B2: 101 of 103 re-audit findings were new, not repeats). Next card round: work through known-low-gaps.json a batch at a time.
- Facts that live only in top-level script code (tools/*.ps1 without functions, module docstrings, `+=` lines) cannot be cited narrowly, so the round trimmed them from cards. Wrapping that code in named functions would let cards cite it. tool-agentic-dispatcher keeps two whole-file claims on tools/init.ps1 (the @AGENTS.md exception; knowledge check warns), accepted because a reviewer flagged the trim as harm.
- Several cards sit within 300 characters of the 24,000 limit (procedure-awbp-harness-workflow, tool-pre-submit-gate, tool-awbp-task, rule-prove-every-ledger-requirement): candidates to split in the next round rather than trim.
- The catalogue changed after the v18 confirmation (8 merges, wording trims): 136 cards, 85,710 characters. Re-measure recall on TUNE and dev before the next retrieval claim.

## Deferred to the owner (Stable or product decisions)

- Release deltas out of the manifest into Runtime/releases/<v>/ (manifest 36.6 KB read at every bootstrap).
- Runtime/adaptive-modes.json policy fields the code re-implements (durable-checkpoints: JSON says
  multi-session alone, code also needs mode >= standard): which wins.
- A pip-installable `awbp` command (pyproject) versus the runnable-path messages this round adds.
- The tracked files: commit the untracked working tree (the knowledge layer, MCP v2, 32 test files, releases
  0.6.8/0.6.9); untrack node_modules; decide whether sealed evaluation sets belong in the organisation's repo.

## Logged lows from the keep review (2026-10-03)

- admit classification (keep-review/review-2026-10-03/reaudit-final-T3.json): a test that prints a fake pytest summary line can be admitted under the default traceback (needs an adversarial author); pytest -rN --tb=no on a real assertion is refused as unknown (fails safe); node's spec reporter has no name field (TAP, the harness default, has it).
- test_gate_new_tests_red N17 skips inside a private APPDATA (PYTHONUSERBASE from site.getuserbase()).
- Card lows in reaudit-F1, F2, F3 and reaudit-final-A, B (wording, leftover covers on superseded cards).
