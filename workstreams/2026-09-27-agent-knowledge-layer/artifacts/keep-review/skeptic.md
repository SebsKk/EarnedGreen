**Skeptic review of Proposal A (minimal) and Proposal B (evidence)**

Repo root: . Paths below are relative to it. WS stands for workstreams/2026-09-27-agent-knowledge-layer/artifacts.

**1. Corrections that apply to both proposals**

1. **Retiring route.ps1 also removes a security control the owner ruled on.** Release 0.6.9 added a reserved security slot (owner decision 2026-09-28). awbp/adaptive_router.py and tools/route.ps1 always load security-boundaries when a task carries a security signal (Runtime/stable/release-notes/0.6.9.md). A retires route.ps1 from startup. B retires the startup chain and the mode ladder routing. Neither says how security-boundaries will reach agents after that. Fix: before route.ps1 leaves the default path, move security-boundaries somewhere it is always delivered, such as basics, a hook, or Core rule 7.

2. **security-boundaries must be kept, not checked.** Core/knowledge-modules/security-boundaries.md requires human approval for credential changes, production actions, deletion and outward messages. It also holds permission rule pitfalls checked against the docs on 2026-09-26, for example that a Write deny rule is accepted and then ignored. A model cannot infer that. A checks it with a question about allowlists that does not fit this module. B sends it to "Check (read), keep what a gate enforces, retire the rest", which would drop the parts no gate enforces. Fix: KEEP on the "org knowledge plus safety" grounds.

3. **loop-control is a cost and automation control.** It requires maximum turns, time and cost, a kill switch and failure limits (Core/knowledge-modules/loop-control.md). Both proposals list it for a check. Fix: keep it, or fold it into Core rule 9, which both proposals keep. Never retire it.

4. **verification-evidence is not generic scaffolding.** It sets out verdict meanings that tools/objective-check.ps1 and awbp/pre_submit_gate.py enforce: not_applicable needs a reason, and PASS needs evidence (Core/knowledge-modules/verification-evidence.md). A retires it and B stops routing it, both citing Setup/adaptive-modes.md line 23. That line is about "instructions, impact-map forms and adversarial-threat-model templates" and correctness. It is not about this module. Fix: keep it beside verification-loop. database-migration also covers data loss and rollback, so fold it into a card instead of dropping it outright.

5. **notes_bank is officially not retired.** CAPABILITIES.md step 5: "notes_bank is not dead weight and is not retired: it stays promoted as PROCESS memory only (manifest 0.6.0)". BENCHMARKS.md Null 3 says the same. Both proposals mark it RETIRE. The null covers correctness only. Fix: CHANGE it (take it off the advice path, keep process memory), or bring an owner ruling that reverses 0.6.0.

6. **eg_check_plan and eg_find_guidance do not use the menu that measured badly.** By default find_guidance lists "every eligible card, one `when` line each, the chosen concerns' cards first" (awbp/knowledge.py lines 1516 to 1526), and check_plan calls it (line 1661). That is close to the whole catalogue (v12, 52/62), not the v7 concern menu (37/62, WS/retrieval-095/FINAL-REPORT.md section 2). Only eg_search and eg_retrieve (BM25 and fused search) and menu_scope "concerns" have measured lower recall. Retiring eg_check_plan is also a code change in two places: HOSTED_TOOLS in awbp/eg_service.py line 36, and the server's own instructions, which tell agents to call eg_check_plan (awbp/mcp_server.py line 179). The hosted copy is now run from the AI platform repo, so this is a change in another repo too.

7. **The model refresh trigger does not detect a new flagship.** tools/model-refresh-plan.ps1 is 13 lines long. It only computes `due` from the catalogue's expires_at date. New models are written as prose into refresh_provenance by a manual re-verification (Models/providers.json). So "already detectable" is overstated. Worse, that script's required_checks already include "run outcome A/B before promotion". That is a campaign step built into the trigger both proposals ride on. Fix: change that line as part of the proposal. This is a small code change.

8. **The weekly hygiene trigger is not live.** Claude/commands/weekly-hygiene.md says it becomes a slash command only when the owner copies it into .claude/commands by hand. Today .claude/commands holds only weekly-research.md, and no research-outputs/hygiene folder exists. Also, vault_hygiene does not scan cards. A card staleness line would need code in awbp/knowledge.py or awbp/vault_hygiene.py, not just a line in a runbook.

9. **Promotion cannot remove files, and every candidate carries full paperwork.** tools/promote-candidate.ps1 only copies files over (lines 153 and 156). It requires 9 package files, including report.pdf, and at least one required_evals entry with minimum_passed of 1 or more (lines 20 to 33 and 50). "Removals go through the same candidate promotion" therefore means edits that shrink or de-route text, not file deletion. Either batch all Stable removals into one candidate, or accept the per-candidate overhead.

10. **Core rules 3 and 6 are tied to enforcement.** Both proposals shrink them as restated defaults. Rule 3 underpins the Completion section and the per-task requirement ledger that objective-check.ps1 and the gate enforce (Core/runtime.md, Completion). Rule 6 is the source of the basics card rule-verify-final-state.json, which both proposals keep. Shrink their wording if you like, but keep their meaning.

11. **The outcome run is weaker evidence than either proposal uses it as.** WS/outcome-measurement/RESULT.md records that 12 of 30 runs had no pytest because of a provisioning defect ("it weakens exactly the mechanism Earned Green relies on"). The independent cross-check found two of the three kept tasks were instrument faults, and the run used Sonnet 5.5, not Opus. A uses it with no caveat. B mentions the instrument faults but not the missing pytest. The skill CHANGE is still sensible on cost (0.74 vs 0.24 USD), but cost should be the stated reason.

12. **Items neither first pass covers:** host_rules (CAPABILITIES.md section A2, promoted 0.6.5 on one trial), resolve_capability_profile and eg_resolve_model, handoff-check, release-gate.ps1, rollback-release.ps1, vault_hygiene, claims_ledger, fixture_admission (which nothing calls, section E), and Core Startup step 5, the preflight benchmark mode. release-gate, rollback and the benchmark preflight are verification and spend controls, so they belong under KEEP explicitly.

**2. Corrections to Proposal A**

13. **The optional review field needs a code change.** The card schema rejects any unknown field (awbp/knowledge.py line 514, CARD_FIELDS line 99). So A does need code, which contradicts "one policy page, one optional card field and one line in two runbooks".

14. **"Question 9" already exists.** The checklist runs C1 to C13 (Knowledge/AUTHORING.md lines 129 to 140). The new item would be C14.

15. **Widening "withdrawn" muddies its meaning.** It means "no longer true, and nothing replaces it" (Knowledge/AUTHORING.md line 34). B's separate `retired` status keeps the history honest. withdrawn has been used 0 times across the 215 cards.

16. **The CHECK question does not fit two of the four modules.** It bundles security-boundaries and loop-control under an allowlist question. See items 2 and 3.

17. **The cost of drafting is understated.** Card verdicts in a knowledge round mean a fresh fixer and a fresh re-auditor per slice, up to 12 slices (Knowledge/AUTHORING.md, "The maintenance round"). That is not "one subscription session". The 77 rule card batch is a full round.

18. **Two citations are off.**
    - WS/outcome-measurement/LEAN-DESIGN.md line 27 is the cost estimate. It is not an owner ruling against campaigns.
    - PLAN.md line 202 does not say the claim coverage round had "no outcome tie". It records about 1,250 findings and a stopping rule. "11 fixers" matches the 11 audit batches (WS/claim-coverage/audit-B1 to B11).

19. **Two keep reasons need fixing.** facts_store was "built because prose notes measured zero", not after an incident (CAPABILITIES.md section C). The pre-submit gate KEEP leaves out the fixture leak caveat (BENCHMARKS.md line 146).

20. **Confirmed true in A:**
    - 83 of 94 active sources are overdue (Research/sources/registry.json).
    - 76 of the 77 rule cards are stable-rule strength.
    - The hooks are not installed by init.ps1 (Claude/templates/settings.json _status).
    - The +55.4 and +28.3 wins (CAPABILITIES.md section A).
    - The 4 to 10.7x cost (Setup/adaptive-modes.md line 23).
    - Paperwork scoring 88 (lines 70 to 72).

**3. Corrections to Proposal B**

21. **H9 is already taken.** H9 exists ("do or check names a file under Evals/local/", awbp/knowledge.py line 2277). The new hint would be H10.

22. **The installed skill is 94 lines, not 144.** Both ~/.claude/skills/earned-green/SKILL.md and Knowledge/skill/SKILL.md are 94 lines.

23. **Making knowledge check fail on a missing retire_when, with four new fields, turns into a campaign.** All 215 cards would need retire_when and measured_on filled in, and each changed card needs an independent re-audit before it is built (Knowledge/AUTHORING.md, "Independent re-audit"). Fix: require the fields on new or changed cards only, and never backfill.

24. **The reviews.json ledger duplicates records that already exist.** Release notes already record Stable changes (Runtime/stable/release-notes/, indexed in manifest.json release_notes), and promotion-record.json records approved_by. Drop the ledger, or keep it to card verdicts only.

25. **The model era rule overrides an open item in the repo.** "A positive result on an instrument is not re-tested" goes against CAPABILITIES.md section A, which marks the gate's single campaign number "benchmark worth running: YES". That is acceptable under the owner's no-campaign rule, but say it openly and keep the gate on rung 3, which B already does.

26. **The 4 to 10.7x evidence is misapplied.** Rung 1, "measured null on the item's own scope", is applied to the four generic knowledge modules. That null measured different prompt forms (Setup/adaptive-modes.md line 23), so it is not their own scope. They belong on rung 5.

27. **Smaller fixes.**
    - "39 of 215 cards internal" is correct, but its source is the card scope field (39 earned-green-internal, 176 portable), not MENU.md.
    - finding-regression-guards-envelope.json itself says 11/11 "shows the pins did not fire on them, not a detection". Quote that wording.

28. **Confirmed true in B:**
    - Recall figures 42/63, 30/63, 38/63, 37/62 and 52/62 (FINAL-REPORT section 2).
    - The "risks it anticipates" finding (section 3, line 75).
    - Phase 3 due 2026-11-14 (line 145).
    - Pooled 0.81 vs 0.74 (line 228).
    - 12 of 16 not silent, and 0.74 vs 0.24 USD at 17.2 vs 7.6 turns (RESULT.md).
    - STATUSES on line 72 with no retired status.
    - The 0.6.6 init fix (tool-awbp-init.json).
    - Zero gate placed cards.
    - Ten hosted tools (awbp/eg_service.py line 36).

**4. Process checks**

- **Hidden campaigns.**
  - A's CHECK (one task pair, at most 3 a round) is bounded, but one pair is noisy: RESULT.md found instrument faults in 2 of 3 tasks.
  - B's ladder tries reading and usage before any run, which is cheaper and safer.
  - Both hook into the model refresh, which already demands an outcome A/B (item 7).
  - B's backfill (item 23) is the largest hidden campaign.
- **Duplication.** Both reuse the knowledge round, candidate promotion and release notes. B's reviews.json duplicates existing records. A's added Core page plus procedure card is acceptable.
- **Code changes.** Both need code.
  - A: the card schema field, the staleness listing and the refresh plan line.
  - B: the status, four fields, H10, a check rule, refresh plan, promotion template and ledger.
  - Both: the hosted MCP tool list and server instructions if eg_search and eg_retrieve go (item 6).

**5. Verdict**

Use Proposal B as the base. Its evidence ladder, its `retired` status, its caveats section and its "read or look at usage before running" order are sounder, and it carries the RESULT.md and fixture leak caveats where A does not. Make it lighter in five ways:

- Drop reviews.json.
- Require the new fields on new or changed cards only, with no backfill.
- Rename the hint to H10.
- Fix the skill line count.
- Take A's single quarterly fallback in place of the weekly hygiene trigger until that command is actually installed.

Whichever base is chosen, apply items 1 to 6 and 10 before any first pass is promoted. Those are the safety, security, cost and verification controls that both proposals currently retire or put up for checking.