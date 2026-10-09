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

## Current state (2026-10-09 morning)

- Stable 0.7.6 is live. Stable 0.7.7 is ready for the owner's approval (commit 4154726): the scanner coverage work, the gate printing coverage as a note (F-150), every SAST finding listed (F-139b), hooks that let calls through without PowerShell except the secret guard (F-140), and the Kairos comment wording (F-145). Dry run: ready for approval, 22 of 22 hashes match; run_all with the payload 7,417 checks, 0 failed (card refresh pending). The release gate cannot pass before promotion (one red is F-150 itself, two fail the same with and without the payload), so the command in the package report.md records an owner approved gate skip. The owner promotes; nobody else passes -Approve. Package trimmed from 611 to 166 files (archive index in artifacts/ARCHIVE.md).
- Every product repository now has an Earned Green pull request. None is merged. Two fresh independent reviews checked them (reviews/claude-fresh/RQ-003.md and RQ-003-recheck.md): 7 of 8 agree. GPT's review of the same set is requested as reviews/gpt/requests/RQ-003-rollout-pull-requests.md.

| Repository | Pull request | Merge deploys | Review verdict |
|---|---|---|---|
| ArtificialIntelligence | #8 gateway and cross person tests | yes | agree |
| ArtificialIntelligence | #9 client list endpoint and route markers (stacked on #8) | yes | agree; how agents read the client list is an owner decision |
| VextrumBackend | #6 | yes | agree; CTO go ahead needed |
| HermesPortal | #18 | yes (Lambda) | agree |
| VextrumFrontend | #105 | yes (FTP) | agree |
| VextrumDataFlow | #4 | yes (container) | agree |
| HermesAirflow | #316 | yes, plus one paid AI review call from its existing workflow | agree |
| KairosProposalAgent | #1 | no | disagree until the owner decides the protected test conflict |

- What CI shows: the product tests now run in CI everywhere (HermesAirflow about 2,200 tests, none before). Reds are true findings (unauthenticated routes, untyped bodies, SQL built from strings, dependency vulnerabilities) or the missing ORG_GITHUB_READ_TOKEN secret in six repositories.
- GitHub Actions stopped starting jobs on 2026-10-09 for the organisation: "recent account payments have failed or your spending limit needs to be increased". The latest commits on VextrumBackend #6, HermesAirflow #316 and KairosProposalAgent #1 have no CI result yet. Do not trigger more runs until billing is fixed.
- Earned Green fixes pushed tonight: the CI template passes only two named secrets (F-119); setup recognises Node projects and gives them scanner rules (F-138, F-139a). Open Earned Green items are in the ledger from F-140 onward; those touching Stable files go into 0.7.7 or the next candidate.
- The repository was cleaned (118 files, about 60,000 lines out of the tree; artifacts/ARCHIVE.md). The AI comparison study is parked.
- The blueprint is a Word document outside every repository: GithubRepos/workstreams/ai-security-review/ai-security-review-blueprint.docx, with its .md source beside it.

## Waiting on the owner

1. Fix GitHub Actions billing: October used 2,003 of the 2,000 free minutes (net charge 0.00; KairosProposalAgent's own CI used 1,291). Add a payment method with a small spending limit, or wait for the reset on 1 November.
2. Approve the reworked Stable 0.7.7 and run its promotion command (in the package report.md).
3. Decide KairosProposalAgent #1: allow a short list of secret names in its protected test, or keep Earned Green CI out of that repository.
4. Decide how agents read the client list: a machine token, or an explicit inventory scope on connections.
5. Go ahead for merges that deploy (all but Kairos), with the CTO for VextrumBackend and the product owners for Portal, Frontend, DataFlow and Airflow. Merge AI platform #8 before #9.
7. Whether "next quarter" means Q4 2026 or Q1 2027; small ledger decisions F-014, F-015, F-009.

## Waiting on Karol (tell the owner, do not pursue)

- ORG_GITHUB_READ_TOKEN in VextrumBackend, HermesPortal, VextrumFrontend, VextrumDataFlow, HermesAirflow and KairosProposalAgent; later a machine token for the client list.
- Credentials and high findings in the ledger (F-017 to F-025, F-077, F-092, F-026, F-078), organisation two factor sign in (F-008).

## Order of work

1. When billing works: re-run CI on the three pull requests with no result; triage every result into the ledger.
2. Answer GPT's RQ-003 findings when they arrive; keep pull requests updated until the owner merges.
3. After 0.7.7 is promoted: refresh the 18 cards it names, close F-112, F-114, F-115, F-116, F-139b, F-140, F-145 and F-150, rerun setup in each product repository and move the Earned Green pin. Before promotion, do not let git rewrite awbp/tests/test_secret_scan.py (it shows as modified only through line endings and is a payload target).
4. Open Earned Green items: the cross tenant template's nested id shape and several tenant contexts (F-141), red on base reporting NOT CHECKED (F-142), template wording on tokens (F-143, F-155), the client id check's sign in fallback (F-155).
5. Finish the blueprint with live numbers after merges and send it for review.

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
