# After 0.7.3: card fixer R1 log (2026-10-03)

Scope: only the 18 cards under "R1" in after-073-slices.json. No other card touched, no build, fmt,
install-skill, promote or git. Zero paid calls. Edits made with small Python scripts that load one card,
change named fields and write it back through awbp/knowledge.py fmt_card; each card then acked with
`python -B awbp/awbp.py knowledge ack <id>` after its changed sections were re-read (diffs against
Runtime/releases/0.7.3/rollback/).

## Result

`knowledge check`: no broken or drift line names any R1 card. Left: 25 generated lines (run build, the
lead's step) and 2 WARN lines on tool-agentic-dispatcher claims 12 and 13 (whole-file hash of
tools/init.ps1; the quotes are top-level script code, so no function locator exists; warnings, not
drift).

All 18 cards have last_review 2026-10-03.

## Re-quoted claims (25)

- definition-vacuity-gate [2]: new Setup/earned-green.md line; added claims [3], [4] for the ImportError
  sentence and the hasattr briefing (the Do text already said this, now sourced).
- lesson-check-author-without-your-reasoning [9]: now quotes the zero-lift sentence of step 5; added [10]
  for "freeze an extra check (opt in): write the check as a test that fails on the old code". Evidence
  detail no longer says step 5 offers the author command.
- lesson-check-must-be-seen-red [17, 18, 19]: re-quoted to the new step 5 (opt in, test that fails on the
  old code, assertion rule, zero lift). Evidence detail updated the same way.
- procedure-earned-green-startup [6]: now step 4 (two modules for every task); see rewrites.
- rule-analyze-change-impact [0]: new rule 5 title and integrated path sentence; claim [2] text and the
  evidence detail now say the record list lives in the change-impact policy.
- rule-classify-open-or-closed-world [0], rule-hardcoded-constants-traceable [1],
  rule-test-inputs-beyond-discovery [0]: new one-sentence rule 4.
- rule-eg-loop-exit-codes [0, 1] (superseded): re-quoted to the new verification-loop page, which now
  names awbp check exits 0, 1, 5, 4; evidence detail says so.
- rule-keep-a-workstream-log [0], rule-keep-state-resumable [0, 3], rule-persist-signal-not-transcripts
  [0] (superseded): new one-sentence rule 8 (checkpoint record, no hidden reasoning, workstream log the
  repository sets).
- rule-load-only-routed-context [0, 2]: see rewrites.
- rule-orient-proportionally [0] (retired): new rule 2; added a 0.7.3 notes claim; summary, Do and
  evidence detail no longer mention the architecture or ritual wording that rule 2 dropped.
- rule-prove-every-ledger-requirement [25]: now quotes "evidence done still works as a check before the
  gate" (the gate no longer demands a completion claim for lite).
- tool-agentic-dispatcher [1]: quickstart line 43 (Context Pack on request only); Do now runs route only
  when a Context Pack is asked for.
- tool-awbp-check [6, 7, 8]: new page (awbp check, exits 0, 1, 5); added a claim for exit 4; evidence
  detail notes the 0.7.3 change.
- tool-route-context-pack [0]: see rewrites.

## Protected rewrites (ids kept)

- rule-load-only-routed-context: title "Earned Green: two modules for every task, others when the task
  fits". Do: security-boundaries and verification-evidence for every task; another module when the task
  fits (Router/catalog/modules.json); route.ps1 Context Pack only on request; then the repository's own
  way; contracts, Shared/ and research stay unread. Limits: unprompted module reading not measured (0.7.3
  NOT CLAIMED); three modules no longer routed. The release 0.6.9 reachability claims were dropped (they
  described routing of modules 0.7.3 removed) and replaced by 0.7.3 notes claims.
- tool-route-context-pack: summary, applies_when, first Do and check now say the pack is built on request
  (or by awbp task); the security limit now says security-boundaries is always on, budgets grew by one,
  and the reserved slot acts only for a catalog that does not mark it always on. 7 claims from the 0.7.3
  notes added; evidence detail updated.
- procedure-earned-green-startup: title ends "modules" in place of "router"; summary and a new Do item
  state the new step 4; two step 4 claims and one 0.7.3 notes claim added.

## Drift acked

All drift claims on the 18 cards were acked after reading the changed sections: Core/runtime.md
(preamble, rules 2, 4, 5, 8, Startup step 4), START-HERE.md steps 5 and 6, Setup/earned-green.md vacuity
gate, Setup/quickstart.md pointers, verification-loop.md, tools/init.ps1, awbp/tests/test_owner_router_signals.py.

## Not done

Nothing in scope left. Build and install-skill remain the lead's (HANDOFF step 6).
