# Keep review: final recommendation

Base: Proposal B, with A's quarterly fallback. Every correction the skeptic backed with evidence is applied. Paths are relative to the EarnedGreen repo.

## 1. The process

1. **Triggers.**
   * A new flagship model, recorded by hand in Models/providers.json refresh_provenance. Nothing detects it automatically today. Change tools/model-refresh-plan.ps1 so its output says "open a keep review", and remove its "run outcome A/B before promotion" check. That check is a campaign step.
   * A quarterly date. This is the fallback until weekly-hygiene is actually installed in .claude/commands (Claude/commands/weekly-hygiene.md).
   * The same defect seen twice in real work (awbp/facts_store.py, Knowledge/data/issues.json).
   * Every Stable candidate lists what it makes redundant.
2. **Owner.**
   * The Chief AI Officer rules on Stable items through tools/promote-candidate.ps1 -Approve.
   * The EG lead drafts in one subscription session.
   * One fresh session checks every Retire and Check verdict against the cited files.
   * Card verdicts go through the normal knowledge round, with a fixer and a re-auditor per slice (Knowledge/AUTHORING.md, "The maintenance round"). A full card batch is a full round, not one session.
3. **Verdicts.** Keep, Change, Retire, Check. Retire uses a new `retired` status, meaning "true but no longer needed". `withdrawn` keeps its meaning of "no longer true" (Knowledge/AUTHORING.md line 34; awbp/knowledge.py line 72).
4. **Evidence bar.** Use B's ladder. Rung 1 (measured null) applies only when the null was measured on the item's own scope. Safety, cost, spend and verification controls stay on rung 3 whatever the model. Org facts a model cannot infer are kept, but kept short.
5. **Checks.** Use the cheapest check that could change the verdict. First read the files, then look at usage, then run one task with the item and once without, in a subscription session, with the decision rule written down first. At most 3 runs per review. A single pair is noisy (RESULT.md found instrument faults in 2 of 3 kept tasks), so a tie retires prose and keeps enforcement. Measured nulls are not tested again. Reviving a retired item requires a check.
6. **Record.**
   * Stable changes go in the release notes (Runtime/stable/release-notes/) and promotion-record.json.
   * Cards get the optional fields measured_on, retire_when and last_review. They are required on new or changed cards only, with no backfill.
   * No reviews.json ledger.
   * The review table is appended to the workstream log.
7. **Where it lives in Earned Green.**
   * One short Core page and one procedure card, promoted through a candidate (Core/knowledge-modules/research-candidate.md).
   * Checklist item C14, "still needed on the current model?" (AUTHORING.md lines 129 to 140).
   * Round hint H10 (H9 is already taken, awbp/knowledge.py line 2277).
8. **Cost.**
   * No API spend.
   * Stable removals go in one batched candidate. Each candidate needs 9 package files and an eval (tools/promote-candidate.ps1 lines 20 to 33 and 50).
   * Promotion only copies files (lines 153 and 156). So a "removal" means shrinking or unrouting text, not deleting files.

## 2. First pass

| # | Item | Verdict | Reason and evidence |
|---|---|---|---|
| 1 | Safety hooks and deny rules | Keep, change | Enforcement that is tested (Evals/test-security-hooks.ps1). Have tools/init.ps1 install them in other repos; today they protect only the EG checkout (Claude/templates/settings.json _status) |
| 2 | security-boundaries module | Keep, change | Approval rules plus permission pitfalls a model cannot infer (Core/knowledge-modules/security-boundaries.md). Move it to always-on delivery before route.ps1 leaves (Runtime/stable/release-notes/0.6.9.md) |
| 3 | route.ps1 and the startup chain | Retire from the default path, after row 2 | The routing measured zero (BENCHMARKS.md Null 2). Keep doctor, preflight and the Startup step 5 benchmark preflight as on-demand tools (Core/runtime.md) |
| 4 | loop-control module | Keep, or fold into Core rule 9 | Cost and automation limits plus a kill switch (Core/knowledge-modules/loop-control.md) |
| 5 | verification-evidence module | Keep | Defines the verdicts that objective-check.ps1 and the gate enforce (Core/knowledge-modules/verification-evidence.md) |
| 6 | earned-green skill | Change to on request, short pointer | Reason is cost: 0.74 vs 0.24 USD, 17.2 vs 7.6 turns. The outcome evidence is weak (12 of 30 runs had no pytest, Sonnet only) (WS/outcome-measurement/RESULT.md). The skill is 94 lines (Knowledge/skill/SKILL.md) |
| 7 | Pre-submit gate | Keep (rung 3) | Enforcement. Its 0.00 vs 0.25 comes from one campaign with a fixture leak (BENCHMARKS.md line 146) |
| 8 | oracle_cli derive, commit_miner, oracle_plan | Keep, change | +55.4 and +28.3 (CAPABILITIES.md section A). oracle_plan should run derive, not just print it (CAPABILITIES.md section E) |
| 9 | awbp check, awbp task | Keep, change | Freeze and frozen re-run are the forcing half of the wins. Drop routing and the strategy proposal from task's default path (CAPABILITIES.md section A) |
| 10 | Mode ladder | Change | Retire automatic routing (Knowledge/data/cards/deadend-mode-ladder-zero-lift.json). Keep the critical tier's human gate as an explicit flag |
| 11 | Execution strategy proposal and declaration | Retire | Recorded mispick (CAPABILITIES.md section C) |
| 12 | awbp author / admit | Retire | 9 runs, zero lift (BENCHMARKS.md Null 1) |
| 13 | notes_bank | Change | Take it off the advice path and keep it as process memory, as manifest 0.6.0 rules (CAPABILITIES.md step 5; BENCHMARKS.md Null 3) |
| 14 | eg_search, eg_retrieve, concerns menu_scope | Retire after one release | Lower recall than the whole catalogue (WS/retrieval-095/FINAL-REPORT.md section 2). Keep eg_check_plan and eg_find_guidance, which by default list the whole catalogue (awbp/knowledge.py lines 1516 to 1526) |
| 15 | eg_route_task, eg_route_classic, eg_execution_strategy, and cards for retired tools | Retire | They follow what they wrap (awbp/mcp_capabilities.py; Knowledge/data/cards/tool-*). eg_notes_bank follows row 13 |
| 16 | Core rules and policies | Change | Keep rules 1, 7, 9 and 10, plus the precedence and workstream logging policies. Shrink rules 2, 4, 5 and 8. Shorten rules 3 and 6 but keep their meaning, because they feed the ledger and a basics card (Core/runtime.md; rule-verify-final-state.json). change-impact becomes one line pointing to the symbol sweep |
| 17 | Global bootstrap pointers | Change | Cut to a few lines on org conventions and where EG lives (Claude/BOOTSTRAP.md; deadend-prose-instruction-inert.json) |
| 18 | Operating contracts | Retire (archive) | Already reference only and not read (Core/runtime.md Startup step 1) |
| 19 | frontend-runtime, reliability-contract, database-migration | Change (rung 5, not rung 1) | Stop routing the first two as restated defaults. Fold database-migration's data loss and rollback points into a card (the null in Setup/adaptive-modes.md line 23 measured other prompt forms) |
| 20 | Evidence rows, spec_synthesis, objective_compiler | Change | Keep approval and verifier records and the ledger as a scope guard. Drop agent paperwork and predicate generation (Setup/adaptive-modes.md lines 70 to 72; CAPABILITIES.md section B) |
| 21 | Rule cards (77) and lesson cards (41) | Change, by card, in the next round | 76 of the 77 rule cards are unmeasured stable-rule strength (Knowledge/data/cards). Keep org and incident cards. Send cards a gate could enforce to gate placement, which has zero cards placed so far (catalogue-placement/gate-audit-A.json, gate-audit-B.json) |
| 22 | Calibration, instrument hygiene, coverage manifest, release-gate.ps1, rollback-release.ps1, fact_ledger, facts_store, task finish, probe (warning only) | Keep | Instrument, spend and collision controls (BENCHMARKS.md meta-result; CAPABILITIES.md sections C and E). facts_store was built because prose notes measured zero |
| 23 | awbp adversary | Check (usage) | Unmeasured and opt in (CAPABILITIES.md section C). Retire it if it was never used outside evals |
| 24 | Source registry next_check | Change | 83 of 94 active sources are overdue (Research/sources/registry.json). Give the expiry teeth or drop it |
| 25 | host_rules, fixture_admission, claims_ledger, vault_hygiene, resolve_capability_profile / eg_resolve_model, handoff-check | Check (read) | Not covered by either proposal. host_rules was promoted on one trial and nothing calls fixture_admission (CAPABILITIES.md sections A2 and E) |

## 3. What needs a code or Stable change versus only a doc or card change

**Code:**
* awbp/knowledge.py: the `retired` status; the optional fields added to CARD_FIELDS (line 99), since the schema rejects unknown fields at line 514; hint H10; a check rule for new or changed cards only; and the card staleness listing (vault_hygiene does not scan cards).
* tools/model-refresh-plan.ps1: the review line, and removal of the outcome A/B check.
* tools/init.ps1: install the safety hooks.
* awbp/adaptive_router.py and tools/route.ps1: re-home the security slot.
* oracle_plan: run derive.
* awbp task: new default path.
* The pre-submit gate: drop findings that police retired paperwork.
* awbp/eg_service.py HOSTED_TOOLS (line 36), awbp/mcp_server.py instructions (line 179), awbp/mcp_capabilities.py, and the hosted copy in the AI platform repo.

**Stable, in one batched candidate:**
* Core/runtime.md rules and Startup.
* Policies and module routing.
* Bootstraps and the manifest.
* The new Core review page.

**Doc or card only:**
* Knowledge/AUTHORING.md: C14, the ladder, and the meaning of `retired`.
* The procedure card.
* The skill text (Knowledge/skill/SKILL.md and the installed copy).
* The weekly-hygiene quarterly note.
* The pointer in CAPABILITIES.md step 5.
* Card verdicts through the knowledge round.
* Archiving the operating contracts.
* The source registry decision.
* The workstream log.

## 4. Open questions for the owner

1. Where should security-boundaries always load once route.ps1 leaves the default path: basics placement, a hook, or folded into Core rule 7?
2. Do you accept that nothing gets re-tested? This openly overrides CAPABILITIES.md section A, which says a benchmark of the gate is worth running, and the outcome A/B line in the refresh plan.
3. Should all Stable removals ship as one batched candidate now, or wait for the next scheduled release? This includes retiring eg_search and eg_retrieve in the AI platform repo.