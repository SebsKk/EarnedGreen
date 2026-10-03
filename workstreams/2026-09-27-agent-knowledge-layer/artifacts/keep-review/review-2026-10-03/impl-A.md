# Implementer A: author, admit, evidence (keep review 2026-10-03)

Decisions applied from noncard-decisions.json and check-K4.json. Where the drafter and the checker differed, the checker's narrower version was applied.

## What changed in code

### command:author, deprecated
- awbp/awbp.py: new AUTHOR_DEPRECATED line. awbp author prints it first, then still writes the brief. It says author is deprecated, that self-authored checks measured no correctness lift (BENCHMARKS.md, Null 1), and what to do instead: write the check as a test that fails on the old code, then admit it (with the runnable admit command).
- awbp/awbp.py: the author help and the module docstring say deprecated.
- Every place that sent agents to author now points to the replacement:
  - awbp/awbp.py: probe next command for NOT EARNED is now the probe again (add a test, then probe); for CANNOT PROBE it is admit (the suite has no behavioural check, so a frozen check is needed and only admit adds one). The CANNOT PROBE text, not_earned_remedy, the task's Prepared list (the optional author line is gone), and admit's own follow up lines.
  - awbp/pre_submit_gate.py: UNPROVEN and the weak proof note in _requirement_proof.
  - awbp/necessity_probe.py: both remedies (no behavioural check, and NOT EARNED).
  - awbp/prepare_context.py: the lean appendix.
- Kept: check_authoring.py and its helpers (check_adversary imports _FENCE and _CHECK_ROOT) and the reply format admit reads. check_authoring.py's docstring now documents that format as admit's input, so author can be removed next release.
- awbp/mcp_exclusions.json: both entries kept (both commands still exist), reasons updated. test_mcp_parity has no new failure from this.

### command:admit, changed (protected)
- Fully working, unchanged in behaviour. Help now reads "opt in: add checks to the frozen suite, each run against the pre-change code first (a verified refreeze)"; the response argument names the JSON reply format.
- No default next step recommends it, except where a frozen check is needed: CANNOT PROBE (no behavioural check), and the gate's UNPROVEN and weak proof texts (a requirement needs a check), where it is named as opt in.

### command:evidence, the checker's narrower change
- awbp/pre_submit_gate.py: _verification_runs no longer demands a run in a task without harness evidence (lite); recorded runs are still re-run and still fail when they fail now. _completion_claim demands nothing. A lite task stays proven row by row by _requirement_evidence (the ledger is never empty: objective_compiler adds a whole task requirement, and _ledger_structure fails an empty ledger), so the gate still never accepts nothing.
- Kept: `evidence run`, `evidence done` (callable; done still refuses on the gate's recorded evidence findings and now says the gate does not read the claim), and _lean_runs_missing (a harness evidence suite with no executable check still needs a recorded run).
- awbp/prepare_context.py: the non lean appendix no longer tells the agent to record a run and mark the claim ready; it says the gate re-runs each recorded command and not to transcribe results by hand.
- awbp/awbp.py: docstring and help for run and done.

## Tests (each new one proven by putting the bug back on a copy)

Copy at scratchpad bugback/eg (checkout without .git, workstreams, Evals, Research, node_modules). Driver scratchpad bugback.py: each bug is written into the copy, the test run there, the copy file restored and compared byte for byte with the real one. All 14 caught:

| bug put back | caught by |
|---|---|
| B1 probe next command is author again | test_fix_batch2_followups [14] NOT EARNED next command |
| B2 author prints no deprecation line | [14] its first line says it is deprecated |
| B3 task output names author/admit as optional again | [2] off the default path |
| B4 admit freezes nothing | [14] admit still admits a check |
| B5 gate demands a run from a lite task | [14] lite: no recorded run is not a failure |
| B5b same, end to end | test_org_evidence_command lite: the gate demands no verification run |
| B6 gate demands the completion claim from a lite task | test_org_evidence_command lite: the gate PASSes on rows and ambiguities alone |
| B7 empty suite fallback dropped | [14] kept: a harness evidence suite with no executable check |
| B8 UNPROVEN names author | test_org_gate_proof_advice: no longer sends the agent to author |
| B9 appendix demands run and claim | test_org_gate_proof_advice: appendix no longer demands |
| B10 necessity remedy names author | test_org_harness_probe_test_hunks B: never names author |
| B10b same, seen in probe output | test_org_cli_finish: remedy no longer names author |
| B11 author help loses deprecated | [14] author's help says deprecated |
| B12 docstring loses deprecated | [4] docstring marks author deprecated |

New and updated tests:
- awbp/tests/test_fix_batch2_followups.py: [2] and [4] updated; new [14] item14_probe_next, item14_author_deprecated, item14_admit_works (a real admit end to end: a red check is admitted and frozen, a vacuous one rejected), item14_evidence_demands.
- awbp/tests/test_org_evidence_command.py: lite end to end no longer expects run and claim failures; the gate passes on rows and ambiguities alone, then run and done still work.
- awbp/tests/test_org_gate_proof_advice.py, test_org_harness_probe_test_hunks.py, test_org_cli_finish.py: old author assertions replaced.

Affected suites after the change: batch2 184/0, evidence_command 111/0, gate_proof_advice 9/0, probe_test_hunks 17/0, cli_finish 22/0, cli_runnable 64/0, lite_messages 8/0, gate_weak_proof 8/0, harness_gate_change 20/0, strategy_archive 104/0, demo 27/0, evidence_shape_errors 19/0, mcp_parity 134/1 (the one failure predates this work, see below).

run_all: TOTAL 115 rows: 3 FAIL, 4 SKIP, 108 PASS; suite checks 5381 passed, 1 failed. The three FAIL rows are not from this change:
- awbp knowledge check: 41 generated file lines (build not run, as instructed) and 6 drift lines from CAPABILITIES.md (the MCP tool count, the other implementer's change).
- tracked files: awbp/keep_review.py, awbp/tests/test_execution_strategy_floor.py, awbp/tests/test_keep_review.py are untracked (need git add by the owner).
- test_mcp_parity: py:knowledge review (new in awbp/knowledge.py) is neither exposed nor excluded. Failing before this work started.

## Cards

Edited, acked, last_review 2026-10-03, status unchanged: tool-awbp-author-admit, tool-awbp-probe, tool-awbp-evidence, tool-awbp-evidence-done, tool-pre-submit-gate (also the coordinator's fix: limits[2] now says a lite task has no anchor and its gate prints no anchor warning, with claims quoting _unanchored_task and _unanchored_protected), lesson-check-must-be-seen-red, lesson-check-author-without-your-reasoning, rule-check-author-without-your-reasoning (superseded, status kept), rule-prove-every-ledger-requirement, procedure-awbp-harness-workflow, definition-vacuity-gate, definition-awbp-no-model-calls, rule-protect-existing-test-files, rule-eg-frozen-suite-add-only.

Re-read and acked only (claims still true, sections moved): definition-necessity-probe, lesson-run-artifacts-can-leak-credentials, lesson-verify-refactor-by-differential, rule-requirement-ledger, rule-verdicts-need-evidence, tool-coverage-manifest, tool-awbp-check, tool-facts-store, tool-awbp-task.

Not touched (other implementer): tool-mcp-server, tool-execution-strategy, deadend-strategy-proposal-picked-losing-arm, tool-route-context-pack, and the six CAPABILITIES.md drift cards (finding-forcing-loop-hard-families, lesson-admit-fixture-before-paid-runs, tool-api-catalog, tool-fixture-admission, tool-process-metrics).

knowledge check now: no broken line, no drift line from this work; 6 drift lines remain from CAPABILITIES.md.

## Open, outside my files
- START-HERE.md (lines near 231, 274, 311 to 313) still sends agents to awbp author and tells a lite task to record a run and the completion claim. Setup/earned-green.md (117, 127) names author as optional. Both need the same rewrite; test_org_evidence_command checks that START-HERE's lite route mentions evidence run and evidence done, so that check changes with it. procedure-awbp-harness-workflow dropped its START-HERE claims for the lite run and claim for this reason.
- mcp_exclusions.json has no entry for py:knowledge review; whoever owns knowledge review decides expose or exclude.
- Removal of awbp author next release: delete cmd_author, its parser entry, AUTHOR_DEPRECATED and the cli:awbp author exclusion; keep check_authoring.py for admit and check_adversary.
