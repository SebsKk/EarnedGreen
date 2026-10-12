# Handoff: AI security and review stream

Current on 2026-10-10. The stream is closed. Read this file, then the newest entries of PLAN.md, then findings-ledger.md. Paths are from the Earned Green repository root. Older handoff texts are in artifacts/ARCHIVE.md.

## What the stream is

The owner (Sebastian, Chief AI Officer) wants agents at Hermes to write code that is correct, really tested, secure and general. Every practice must have a source, be enforced by a check and stay current. Earned Green holds the rules (cards served through the AI Space) and the checks (hooks, the pre submit gate, one CI workflow, test templates and one setup planner).

The stream ends when the checks are hardened and reviewed, rolled out to the product repositories, and the org blueprint is finished.

## Owner rules

1. Hooks never block a developer for good. A person can always push, and the skip is logged. Agents get a hard stop only for clear harm. Hooks fail open on their own errors, except the secret scan.
2. No hand written list judges open content. Use a list only for a truly closed set, such as a vendor format or our own schema values. Otherwise use parsing, data flow or measured data.
3. Never copy a fact another system owns: prices, model makers, limits, endpoints, time zones, currencies, standard codes. Each value is ours (under change control), read from its owner (or a dated cache that is refused when stale), or computed.
4. The secret scan always ignores chat webhook URLs (Slack, Discord, Teams, Google Chat). They are not findings.
5. Client names come from the Portal's ops.clients plus the three organisation tables, served by the AI Space. No repository keeps its own client list.
6. A public route is declared by a public_route marker next to the route in code. There is no separate list.
7. Commits and pushes inside this stream have standing owner permission (since 2026-10-07). Stable promotion stays the owner's step: never pass -Approve to promote-candidate.ps1. No paid model, API or search calls without an approved budget. Never print, copy or test a secret value. Never read .env files or anything under a user's .claude folder. Experiments that change files run only on copies outside every repository.
8. Non AI security issues (credentials, infrastructure, GitHub organisation settings) belong to Karol. Record them in the ledger, tell the owner in one line and stop there. Product authorization policy belongs to the CTO.
9. Writing for the owner: plain words, no dashes in prose, no AI phrasing, short sentences that read in about 3 seconds. HTML and docs must pass VextrumFrontend/scripts/doc-check.mjs.
10. The AI comparison study is parked (2026-10-08). Both halted runs stay as records in artifacts/ARCHIVE.md. Do not start a third run. Measure with real rollout results (catches, misses, false alarms) and the existing history replay.

## How we work

- Test first. Reproduce the defect as a failing test, fix it, then add varied cases.
- Prove each check by putting its bug back on a frozen copy. The baseline must be green and each mutation must turn a named assertion red.
- No model grades its own work. Claude builds now. GPT reviews through reviews/gpt/ (PROTOCOL.md). When GPT builds, a Claude session reviews through reviews/claude/.
- Cards quote only promoted files or shipped code. Check every claim before knowledge ack. After knowledge build, knowledge check must show 0 problems.
- After any change to Earned Green or the AI platform, run python -B awbp/tests/run_all.py (about 15 minutes, Git Bash first on PATH, stdin from /dev/null).
- Log as you go. Findings are new rows in findings-ledger.md; never rewrite or reorder it. Steps go into the PLAN.md change log. Artifacts: one readable report per topic, no raw machine output.

## Current state (2026-10-10): stream closed

- Stable 0.7.9 is live (cac87e6). It is the shared CI workflow every product repository calls: Hermes-Intelligence/EarnedGreen/.github/workflows/eg-required.yml@cac87e6. Only new problems fail (the ratchet). New id routes without a tenant case warn (owner ruling 2026-10-09).
- Every rollout pull request is merged and deployed:

| Repository | Pull request | Deploy |
|---|---|---|
| VextrumDataFlow | #4 | container, success |
| VextrumFrontend | #105 | FTP, success |
| VextrumBackend | #6 | success |
| ArtificialIntelligence | #9 into #8, then #8 | success; /health 200 |
| HermesPortal | #18 (1057dcc4) | Lambda, success |
| HermesAirflow | #316 (56bf6c05) | host push via SSH, success |
| KairosProposalAgent | #1 (d2d464f2) | no deploy; eg passes; own CI shows the same 18 failures as master, none new |

- Home folder paths removed from 8 product repositories (F-180, F-182). New ones are caught by the 0.7.9 secret scan: they block code and config in CI and the gate, and warn in pre-push and docs. KairosProposalAgent and BattleVerseDemo protected files are with their own agents.
- After promotion: SHARED_WORKFLOW_SHA moved to cac87e6, cards refreshed (252 cards, 0 problems), run_all 7,674 checks, 0 failed (97e9ec0).
- 2026-10-10: the last four repositories moved from 0.7.8 to 0.7.9 (VextrumDataFlow #6, VextrumFrontend #108, VextrumBackend #9, ArtificialIntelligence #12); all merged, deploys succeeded, eg on master passed. Every product repository now calls cac87e6.
- GPT RQ-003 closed: G-003-01 and G-003-02 applied (reviews/gpt/responses/RQ-003.md) and closed by GPT's re-check.
- GitHub plan: Karol moved the organisation to Team. Owner ruling 2026-10-10: do not turn on branch rules.
- The blueprint (final, 10 October) is a Word document outside every repository: GithubRepos/workstreams/ai-security-review/ai-security-review-blueprint.docx.

## Follow ups (not blocking, ledger F-183)

1. Red on base reads HermesPortal as a node test repository, so its new Python tests are NOT CHECKED on the base (warning only).
2. The gate's overflow line calls home paths "personal data values in test data".
3. Done 2026-10-10 (ffcaade): tool-secret-scan and tool-eg-ci-workflow split into six cards and the re-audit fixes applied; three fresh re-audits later rule-no-machine-paths-in-repository is current (617557a; 256 cards, 0 problems, one accepted warning: a shell template can only be hashed whole). test_dependency_names made clock independent (c6964ec). Open: a hash row that blocks only under --diff or --staged has no --allow route (--allow rescans the whole file and sees only a warning).
4. Earlier items: F-172 gate secret hygiene false alarms, F-173 whole file known failures, F-174 black formatted templates, F-175 test commands derived automatically.
5. The 0.7.9 release notes say only added lines are judged for home paths; the pre submit gate reads each changed file whole. Change the gate to added lines in the next small release (cards already describe the real behaviour).
6. Test integrity counts asserts, so a template upgrade that swaps an assert for the ratchet call fails once on the master push (ArtificialIntelligence run 37958350579 after #8). Teach it to accept the ratchet call.
7. Not ours, tell the owners: KairosProposalAgent master CI is red (18 tests), so its deploy_release.py refuses tags (Kairos build lead). HermesAirflow's own import check judges whole changed files, which failed the #322 merge until #316 deployed. Stray branch eg/rollout in VextrumBackend can be deleted.

## Waiting on Karol (tell the owner, do not pursue)

- Credentials and high findings in the ledger (F-017 to F-025, F-077, F-092, F-026, F-078), organisation two factor sign in (F-008).

## Where things are

- Plan, decisions and change log: PLAN.md. Findings: findings-ledger.md.
- Outside review: reviews/gpt/ and reviews/claude/.
- Candidate 0.7.7: Research/candidate-packages/2026-10-07-scanner-coverage-boundaries. Promoted 0.7.6 package: Research/candidate-packages/2026-10-06-f103-hook-events.
- Reports, one per topic, in artifacts/:
  - Rollout: rollout-progress-20261007.md
  - 0.7.6 promotion: promotion-status-076-20261007.md
  - Scanner: scanner-generic-correction-20261007.md, scanner-expanded-candidate-20261008.md, scanner-signal-adjudication-20261007.md, scanner-native-remaining-measurement-20261007.md
  - Inventory: inventory-guard-integration-20261007.md, inventory-aggregation-integration-20261007.md, inventory-permission-controls-20261007.md, inventory-framed-database-controls-20261007.md
  - Mechanism comparison: p0-mechanism-comparison-20261007.md
  - Owner decisions: public-ui-copy-policy-20261006.md, continuation-scope-20261007.md, email-suffix-audit-20261006.md
  - Research and milestones: research-evidence-assessment-20261006.md, implementation-and-measurement-plan-20261006.md, synthesis.md, research/
  - History replay method: history-measurement.md
  - SQL rule generator: sql-rule-generator/
- Removed files and how to restore them: artifacts/ARCHIVE.md.
- Blueprint: blueprint/. Deliverables: deliverables/.

## Update 2026-10-13

- Stable 0.7.10 is live (47c578b, promoted 2026-10-12 with an owner approved gate skip; review RQ-0710 agree after recheck). It adds the docs only fast path, inline annotations with the eg-sarif artifact, dependency caches and opt in test selection. All 7 product repositories call eg-required.yml at 47c578b. Cards refreshed (70807b7): 256 cards, 0 problems; run_all 7,929 passed, 0 failed.
- The meter guide in every repository's AGENTS.md now has the newest release rule and laptop recording through the AI Space (HermesAIMeter v0.9.19.1).
- Open from F-183 unchanged; the 0.7.9 lines above are history.
