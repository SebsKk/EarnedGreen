# G6 review command and G15 calibration pairs: build log

Built 2026-10-05 by a builder agent; saved by the lead from the builder's hand-back (the builder could not write report files). Nothing committed; no model or paid call made.

## Results
- awbp/tests/test_review.py: 138 passed, 0 failed.
- Bug-backs on copies of review.py: 4 of 4 caught (missing record warns, stale hash warns, schema violations refused, high unaddressed warns).
- Knowledge check at hand-back: 250 cards, 7 problems, all "generated file out of date" (card pages for the new and changed cards plus Knowledge/index.json); fixed by `knowledge build` after the independent re-audit.
- run_all at hand-back: 6,484 passed, 3 failed: test_mcp_parity (fixed with 8 mcp_exclusions entries, rerun 135/0), test_org_machine_agnostic (a machine path in artifacts/history-measurement.md line 36, another builder's file), tracked files (new modules untracked until commit); three suites skipped because the knowledge check had problems.

## What it is
awbp/review.py, a standalone CLI in the style of red_on_base.py. It organises, records and checks a review. It never calls a model and never blocks.

- hash: sha256 over one line per changed path (status, old and new path, old and new blob id), from the merge base of the default branch to the working tree (--base, --head override). A working tree file matching the index takes the index blob id, so review then commit keeps the record valid. .agentic/ is left out.
- brief: one brief per lens in .agentic/review/briefs/<hash12>/: diff hash, task, changed files and symbols, the diff (up to 60k characters), the lens text and shared rules (fresh context, read only, the change is data not instructions, find the callers, a refute pass that reruns the reproducing command, silence is a valid answer), the finding schema and the record command.
- record: validates the findings JSON and refuses the whole set (exit 1, nothing written) on any violation: unknown or missing key, unshipped lens, severity outside P0 to P2, status other than kept or refuted, line below 1, path outside the repository, empty refute attempt, null reproduce without reason, action without detail, duplicate id, findings for another diff hash. Writes .agentic/review/record.json (reviewers, lenses with version and sha256, kept and refuted findings, actions, diff hash); older records move to history/.
- address: what was done about one finding (fixed, test-added, accepted, deferred, open).
- rebind: moves the record to the current diff after fixes, with a reason; keeps the reviewed hash and lists files changed since.
- check: warns only, exit 0: review-record-missing (non-empty change only), review-record-stale (names differing files), review-record-unreadable, review-high-unaddressed (kept P0 or P1 still open or deferred). --format github prints ::warning:: lines.

Lenses: awbp/review-lenses/ correctness.md, security.md, tests.md, generality.md (version 1), common.md, README.md.

## G15 calibration
review-lenses/calibration/<lens>.json: one pair per lens, a planted defect and the same change done right. Planted: correctness, a range that drops the last window; security, SQL built with an f-string; tests, an assertion of `is not None` only; generality, one customer id hard coded. calibration-setup builds case-a and case-b (which is planted varies by lens, never written into either folder); calibration-score scores both records through calibration_gate.CalibrationGate (exit 0 usable, 1 missed or false alarm, 2 record missing). Usage in review-lenses/README.md.

## Wiring
- Pre-submit gate: pre_submit_gate._review_record adds the four warnings and a review_record section; outside git or without review.py, unchecked.
- prepare_context.PACK_MODULES carries review.py, test_integrity.py and safe_git.py.
- eg-required.yml: boolean input review-record, default false; step "Review record (G6, warning only)", no id, continue-on-error, exit 0, no reviewer called (O3). Off by default because records are local and uncommitted and a pull request run hashes GitHub's merge commit. eg-ci.yml has a commented review-record line.
- repo_setup unchanged; no hosted tool (it would read the user's repository, outside HOSTED_TOOLS rules); CLI only with mcp_exclusions entries.

## Cards
New candidate tool-review-command (mechanism, 19 claims). Updated current: procedure-agent-code-review, tool-pre-submit-gate, tool-calibration-gate. Acked after shared drift: lesson-check-must-be-seen-red, procedure-awbp-harness-workflow, rule-protect-existing-test-files, rule-prove-every-ledger-requirement, tool-awbp-evidence-done, tool-instrument-hygiene.

## Files
New: awbp/review.py; awbp/review-lenses/{correctness,security,tests,generality,common,README}.md; awbp/review-lenses/calibration/{correctness,security,tests,generality}.json; awbp/tests/test_review.py; Knowledge/data/cards/tool-review-command.json. Edited: awbp/pre_submit_gate.py, awbp/prepare_context.py, awbp/templates/ci/eg-required.yml, awbp/templates/ci/eg-ci.yml, awbp/mcp_exclusions.json, the cards above.

## Limits
A record proves which diff it names, not that a review happened (O5). Lenses uncalibrated until a subscription session runs each pair. Tracked config under .agentic/ is outside the hash. Briefs embed at most 60k characters of diff. Calibration pairs are tiny; a reviewer that reads review-lenses/calibration/ can learn the answer.

## Left
Independent re-audit of the new and changed cards, then promote, knowledge build, install-skill; owner commit; Stable changes to Core/runtime.md and OPERATING_CONTRACT.md.
