# Handoff: AI security and review stream

Current on 2026-10-08. Read this file, then the newest entries of PLAN.md, then findings-ledger.md. Paths are from the Earned Green repository root. Older handoff texts are in artifacts/ARCHIVE.md.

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

## Current state

- Stable 0.7.6 is live. It holds the hook event logging fix (F103, F104) and the scanner parse coverage fix (F107).
- Candidate 0.7.7 waits for the owner. Package: Research/candidate-packages/2026-10-07-scanner-coverage-boundaries. It carries the scanner coverage boundaries, the password fallback fix (F114, F115) and the SQL rule precision fix (F116). Its report.md is the place to start. Do not change the package.
- Outside reviews RQ-001 and RQ-002 are closed. RQ-003 for the 0.7.7 candidate is prepared at reviews/claude/requests/RQ-003-expanded-scanner-077.md.
- VextrumBackend: branch codex/earned-green-076 is pushed with the Earned Green setup. It is not merged.
- AI platform and HermesPortal: pull requests with the setup are being opened today (2026-10-08).
- The other product repositories lack the ORG_GITHUB_READ_TOKEN secret that CI needs. Karol owns that secret.
- Scanner limits still open: three product files left out (13 parser limits), eight SQL warnings unverified, speed measured on few large files.
- Inventory and route markers (M2): the guard, the collector, permissions and the database timeout are tested on real databases. The full app, deployed access and CI are still open.

## Waiting on the owner

1. Approve and run the 0.7.7 promotion, and decide on any full release gate skip.
2. Merge the VextrumBackend branch and the AI platform and HermesPortal pull requests when they are ready. Tell the owner first if a merge deploys.
3. Whether the blueprint's "next quarter" means Q4 2026 or Q1 2027.
4. Small decisions in the ledger: approval scope (F-014), shared Evaluations schedules (F-015), GitHub Team (F-009).

## Waiting on Karol (tell the owner, do not pursue)

- ORG_GITHUB_READ_TOKEN for every product repository that gets the CI workflow.
- High ledger findings: committed credentials at HEAD and in history (F-017 to F-025), the Portal API key in client side HTML (F-077), the VextrumBackend JWT signing secret fallback (F-092), likely Airflow keys (F-026, F-078), VextrumBackend routes without an auth dependency (F-007), organisation two factor sign in (F-008).

## Order of work

1. Finish the AI platform and HermesPortal pull requests. Watch their first CI runs and triage every result into the ledger as a catch, a miss or a false alarm.
2. After the owner promotes 0.7.7, refresh the cards it names and move the Earned Green pin in each product workflow.
3. Roll out one repository at a time: VextrumBackend, HermesAirflow, HermesPortal, VextrumFrontend, VextrumDataFlow, KairosProposalAgent, then the rest. Per repository: setup on a branch, check whether a merge deploys, public_route markers, first CI run, triage, ledger rows. Repositories without the token wait for Karol.
4. Measure the checks with the rollout results and the history replay (artifacts/history-measurement.md). Report exact numbers and say what is not measured.
5. Close the open scanner limits with tests first and a GPT review.
6. Fill the blueprint's open sections from the rollout, send it for review and give the owner the final version as a published page.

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
