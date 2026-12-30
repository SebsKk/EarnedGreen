# Fixer F2 log, keep review 2026-10-03

Cards changed: 9 (5 receivers, 4 trims). Every changed card has last_review 2026-10-03 and was acked
(`python -B awbp/awbp.py knowledge ack <id>`, exit 0 for all nine). No status, superseded_by or related field was
touched on any card. Merged cards were left as they are for the lead to flip.

`python -B awbp/awbp.py knowledge check`: the only lines naming my cards are "generated file out of date ... run
build", one per changed card, which only `knowledge build` clears (not mine to run). No FAIL of any other kind, no
WARN, no drift on my cards.

## Receivers

### lesson-instrument-wrong-more-than-work (from lesson-grader-flags-refutations)
- do had 5 lines (the maximum), so the grader do lines were folded into do[4]: review a sample of a claims
  grader's flags by hand before counting them; quoted refutations, negations and facts newer than the ground truth
  get flagged falsely; give context for quotation and negation or exempt quoted refutations; date the ground truth.
- Added check (judgement): sample of flags reviewed and false-flag rate recorded.
- Added limit: the case is one document flagged six times (release 0.6.4).
- Added both claims verbatim with hashes, covers lesson-grader-flagged-refutation-quotes, concern
  misjudging-checks, six situations, an applies_when clause for claims graders and fact checkers, one sentence in
  evidence.detail.

### lesson-silent-under-counting (from lesson-long-warning-list-is-no-warning)
- Added do line: match near misses by whole token, not substring, and check the list's length on a real
  repository (latest-brief.ts, spec_synthesis.py, 466 near misses).
- Added check (judgement): the list is short enough to review item by item.
- Added limit: one tool's matcher; too long is a judgement.
- Added 3 claims (the fourth, NEAR MISSES ARE PRINTED, was already on the receiver with the same path, locator and
  quote, so it was not duplicated). Added covers lesson-match-by-token-not-substring, six situations, an
  applies_when clause for adding a near miss or warning list, and the 'it' token and Airflow details to
  evidence.detail. Concerns already full (3) and include observability.
- Not applied: dropping the related link to lesson-long-warning-list-is-no-warning (related is the lead's script).

### rule-behaviour-changing-ambiguity-blocks-completion (from rule-defer-ambiguous-values)
- Added do line: source values met at run time while importing or parsing that are genuinely ambiguous (dual
  rating 2,500 ekW with 2,250 standby) go to a flagged, reviewable state, with a test that they are flagged.
- Added check (mechanical): a test feeds an ambiguous value and asserts it is flagged.
- Added both limits (a documented rule resolves what it resolves; one postmortem, a seed not a rubric).
- Widened applies_when to source values met while importing or parsing (checker), added concern data-semantics,
  phase implement, covers definition-ambiguity-defer, all 5 claims, seven situations, one sentence in
  evidence.detail.

### rule-reexecution-not-reported-green (from rule-findings-close-by-proof-not-prose)
- Added both do lines (checker: the per finding command as well as the waiver): close a finding only with a named
  command re-run by the checker; otherwise a recorded owner waiver.
- Added check (mechanical): every closed finding cites a command or a waiver.
- Added limit: enforced by the finding check kind only inside an Earned Green harness task; nothing enforces it
  outside one (checker note).
- Widened applies_when to closing reviewer, audit, QA or verifier findings, added concern honest-reporting, phase
  report, the 3 covers ids, both claims, seven situations; summary now names a closed finding.
- Not applied: dropping the related link to the merged card (lead's script).

### rule-frontend-real-browser-flow (from rule-inspect-rendered-interface)
- Added do line: screenshots or rendered inspection compared with the previous version; never sign off a visual
  change from the code. Added the check (judgement), the claim, covers rule-inspect-rendered-interface.
- Widened applies_when and situations to visual only changes (copy, icons, themes) and rendered reports (checker):
  eight situations added. Summary now names the screenshot comparison.
- Not applied: dropping the related link to the merged card (lead's script).

## Trims

### lesson-check-must-be-seen-red
- do[0] cut from the admit paragraph to: run each new check on pre-change or hollow code, keep it only if it fails
  by assertion; in Earned Green awbp admit does this on a standard or critical task.
- Cut (tool-awbp-author-admit already holds them): writing checks under checks/, overwriting same-named files,
  re-freeze and the external anchor. Their 9 claims and the re-freeze sentence of evidence.detail went with them.
- Added the fact the checker said was missing: the pre-submit gate runs each new or changed test file on a copy of
  the pre-change snapshot and fails when a requirement's proof cites a test green there, warning otherwise. 4 new
  claims (awbp/pre_submit_gate.py NEW_TEST_RULE x3, _new_tests_red) plus a sentence in evidence.detail naming
  awbp/tests/test_gate_new_tests_red.py.
- Partly applied: the checker said the lite route part (task --finish, then --force-mode standard) must move to
  tool-awbp-author-admit, which does not hold it. That card is not mine, so the lite route stays here as one short
  parenthesis, now backed by the two awbp.py lite_next claims (copied with their hashes). The lead or that card's
  owner can move it and cut it here.
- Kept the must_fire_on line and the threshold line unchanged.

### lesson-readiness-means-usable-not-found
- Added the mechanical check: a test runs the readiness signal against a found but unusable dependency (a red
  suite) and asserts not ready and a non-zero exit. Nothing cut.

### lesson-verify-refactor-by-differential
- do cut from 5 lines to 4: capture old outputs on inputs that reach the change (guards command named, details in
  tool-oracle-cli-guards); diff after, with the oracle_cli evaluate command and its exits; revert each hunk alone
  and classify the unnoticed ones, with the awbp probe command and the lite note (verdicts in tool-awbp-probe); the
  fifth line (green before and after is a regression guard, not proof) kept as the checker asked.
- Cut: capture program format, "{python}" quoting, guards double run, pin projection, the whole probe paragraph
  (verdicts, 40 hunk cap, init step, protected inputs). 32 claims backing that text removed; 22 kept, including
  those behind the three limits (CANNOT PROBE, INCONCLUSIVE, Python-only parse check, protected test files),
  evaluate's exit, and the lite exit 2 (START-HERE.md step 2). Limits unchanged. Size 23,171 to 12,650.
- Note: tool-oracle-cli-guards and tool-awbp-probe "mostly" held the cut mechanics; the init step behaviour of
  awbp task on an uninitialised repo is on neither, but tool-awbp-init holds it (limits and claims).

### rule-green-covers-only-what-it-exercises
- Cut do[0] (name the test per requirement) and check[0] (each requirement linked to a check): rule-requirement-ledger
  and rule-no-completion-without-proof hold that mapping (checker). Kept the boundary and failure-injection line and
  check, both claims.
- Replaced the situation "which test covers the requirement that duplicates are rejected" (it routed to the cut
  half) with a boundary one.
- For the next review: the kept half is close to rule-map-failure-behaviour-separately (checker note).
