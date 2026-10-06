# Handoff: AI security and review stream

For the agent that carries this stream next (GPT, taking over from Claude on 2026-10-06). Read this file, then PLAN.md (decisions and the change log, newest first), then findings-ledger.md. Paths are relative to the Earned Green repository root unless they start with a repository name.

## What the stream is

The owner (Sebastian, Chief AI Officer) wants agents at Hermes to write code that is correct, really tested, secure and general, with every practice sourced, enforced by checks and kept current. Earned Green holds the rules (cards served through the AI Space) and the checks (hooks, the pre submit gate, one CI workflow, test templates, one setup planner). The end of the stream: the checks hardened and reviewed, rolled out to the product repositories, and the org blueprint finished. Mutation testing, hidden acceptance tests, the fixed list warning check, a data flow pilot and performance checks are the next quarter's phases in the blueprint.

## Owner rules you must follow

1. Hooks never permanently block a developer (D6). A person can always push, with the skip logged. Agents get a hard stop only for clear harm. Hooks fail open on their own errors, except the secret scan.
2. No hand written list judges open content. First ask whether a list is the right mechanism at all; use one only for a really closed set (a vendor defined format, a checksum format, our own schema values). Use parsing, data flow, grounded extraction or measured data instead.
3. Never hand copy a fact another system owns (prices, model makers, limits, endpoints, time zones, currencies, standard codes). Each value is ours (under change control), owned elsewhere (read from its source, or a cache with source, read time and validity, refused when stale) or derived (computed).
4. Webhook URLs (Slack, Discord, Teams, Google Chat) are always ignored by the secret scan and are not findings (2026-10-06).
5. Client names come from the Portal's ops.clients (master) plus the three organisation tables, served by the AI Space; no repository keeps a hand list (2026-10-06).
6. Public routes are declared by a public_route marker next to the route in code; no separate list (2026-10-06).
7. Commit and push only with the owner's explicit permission for that occasion. Never pass -Approve to promote-candidate.ps1; Stable promotion is the owner's step. No paid model, API or search calls without an owner approved budget. Never print, copy or test a secret value. Never read .env files or anything under a user's .claude folder. Experiments that change files run only on copies outside every repository (the owner commits from working trees at any time).
8. Non AI security issues (credentials, infrastructure, GitHub organisation settings) belong to Karol: record them in the ledger and tell the owner in one line; do not pursue them.
9. Writing for the owner: plain words, no dashes of any kind in prose, no AI phrasing ("not X but Y", "X, not Y", filler, rhetorical questions), every sentence readable in about 3 seconds. HTML and docs must pass `node VextrumFrontend/scripts/doc-check.mjs <absolute path>` (Manrope and JetBrains Mono, brand palette, no em dash, no personal names as placeholders).

## How we work

- Test first: reproduce the defect or the reviewer's counterexample as a failing test, then fix, then add varied cases (other formats, names, languages). Never fix only the example.
- Every check is proven by putting its bug back on a frozen copy: the baseline must be green and complete, each mutation must turn a named assertion red, infrastructure errors and unrelated reds are reported apart and never counted.
- Measure on real code, read only: our own history (artifacts/history-measurement.md method) and the current trees of the product repositories, counting catches and false alarms. Report exact numbers and say what is not measured.
- No model grades its own work. An outside reviewer from a different model family checks finished work through the folder channel `reviews/gpt/` (PROTOCOL.md). While GPT is the builder, ask the owner for a fresh Claude session (or another family) to act as the reviewer, using the same protocol with roles swapped; do not review your own builds.
- Cards: claims quote only promoted files or shipped code; check every claim against the code before `knowledge ack`; then `knowledge build`; `knowledge check` must show 0 problems. Insert list entries (for example in awbp/mcp_exclusions.json) at the end, because claims quote by index.
- Full regression after any change that touches Earned Green or the AI platform: `python -B awbp/tests/run_all.py` (about 15 minutes); target only the tracked files row red while new files are uncommitted. On Windows run test_review.py and test_ci_templates.py with Git Bash first on PATH and stdin from /dev/null.
- Log as you go: every finding into findings-ledger.md (one row, never rewritten, status updated with a date); every meaningful step into PLAN.md's change log; artifacts into artifacts/.

## State on 2026-10-06

### Earned Green (uncommitted working tree; last pushed commit 7b8ebcd plus d17dfcc)
Built and green (run_all 7,043 checks passed, 0 failed; knowledge check 250 cards, 0 problems), not committed:
- G3 client identifier check (awbp/client_identifiers.py): parses code, identity from the client inventory only.
- G11 dependency name check (awbp/dependency_names.py): measured popularity snapshot (awbp/popular-packages.json, refresh_popular_packages.py), NOT CHECKED never shown as PASS.
- G6 review command and G15 calibration (awbp/review.py, awbp/review-lenses/, sealed pairs, test_review_behaviour.py as the public regression suite).
- Secret scan rewrite (awbp/secret_scan.py, secret-patterns.json): parsed values, token boundary names, placeholder by syntax only, client domains win, --allow and --allow-file (third party files pinned by content hash), webhooks ignored.
- SQL taint rules (awbp/templates/sast/hermes-semgrep.yml): ERROR only at supported driver APIs, WARNING elsewhere, no spelling based sanitizers; repository query helpers via awbp/sql_helper_rule.py.
- Honest bug back runners in artifacts/.
- Generality review lens version 3 (lists and copied facts).
Running at handoff: the Earned Green side of the client inventory and route markers plus a rule card (see PLAN.md for the brief and its outcome).

### Outside review (reviews/gpt/)
- RQ-001: 11 of 13 closed. G-001-10 answered with test_review_behaviour.py, waiting for re-check. G-001-12 stays open until Stable 0.7.5 is promoted.
- RQ-002: all 7 findings answered (responses/RQ-002.md), waiting for re-check.
- The next request should cover the client inventory source, the route markers and the new rule card once built.

### Stable 0.7.5 candidate
Research/candidate-packages/2026-10-05-stable-0-7-5: 13 of 13 release evals pass, report.md and report.pdf written, dry run exit 3 on a scratch copy. Waits for: RQ-001 and RQ-002 closed, the uncommitted work committed, then the owner's approval. After promotion: re-quote one claim and ack 18 claims in 13 cards (evidence/knowledge-check-diff.json), correct the pre push wording in the cards named in report.md.

### AI platform (ArtificialIntelligence)
- Merged: PR 5 (Earned Green CI and security tests, /metrics guard). On master the eg check is red only on a fictional test value (capabilities/evaluations/test/price-feed.test.mjs:34); the fix is one allowlist entry made with `secret_scan.py --allow` (entry text in artifacts/rq002-responses-secrets.md); the owner has not yet chosen direct push or pull request.
- Branch eg/gateway-tests (scratch worktree ai-tests-worktree, not pushed): 41 gateway and cross person tests, the /v0/space/status await fix.
- Branch eg/client-inventory-route-markers (scratch worktree ai-inventory-worktree, not pushed): GET /v0/space/clients and public_route markers; backend suite 177 passed.
- The pinned Earned Green ref in .github/workflows/eg-ci.yml must move to the commit that carries the new checks once Earned Green is pushed.

### Blueprint
blueprint/blueprint-draft.md: owner voice, doc-check pass; sections marked "to fill after rollout" wait for the rollout. Open owner question: whether "next quarter" items mean Q4 2026 or Q1 2027.

### Client inventory and route markers: follow ups (2026-10-06)
The Earned Green side is built (client_identifiers fetches /v0/space/clients with EG_AI_SPACE_TOKEN or the saved AI Space sign in, caches 24 hours outside the repository, reports NOT CHECKED or INCOMPLETE, never fails on them; templates and repo_setup use public_route markers; new candidate card rule-no-hand-lists-no-copied-facts). Still to do on the AI platform branch eg/client-inventory-route-markers:
1. /v0/space/clients accepts only the login JWT (require_internal); AI Space agent connection tokens get 401. Accept staff owned Space connection tokens on this route, or add a tool, so agents can read the list.
2. CI needs a machine token for EG_AI_SPACE_TOKEN (like the Evaluations machine tokens); a person's login token as a repository secret is poor.
3. The endpoint serves names only. The secret scan's configured client domain rule (G-002-07) needs client domains: serve them if the tables hold them, then make secret_scan read them from the inventory.
4. Commit the branch's security files with LF line endings, or setup reports them as edited.
Cards needing the independent re-audit: tool-repo-setup, rule-authorization-on-every-endpoint, rule-no-client-identifiers-in-code, tool-pre-submit-gate, and the new candidates.

### Semgrep speed on large files (open, 2026-10-06)
The G-002-04 fix made hermes-semgrep.yml 6,411 lines (generated by artifacts/sql-rule-generator/). On the 13 heaviest product files, timeouts went from 3 to 20 and SQL findings from 8 to 1 at the default 5 second timeout. CI now uses --timeout 30 and the gate reports unfinished files as UNVERIFIED. Measure the heaviest files at 30 seconds; if they still time out, find a lighter sound design (for example fewer binding checks per rule) and put it through the reviewer.

### First thing to verify (2026-10-06, after commit a668398)
The earned-green-bundle run for a668398 succeeded. The last full run_all overlapped the commit: test_org_platform_tools had 1 failure that passes alone (54 passed, 0 failed) and test_review hit the 900 second limit under load. Rerun run_all on the committed tree with nothing else running and record the result; if test_review needs more than 900 seconds on its own, make its calibration tests faster or give run_all a longer limit for it.

## Waiting on the owner
1. Permission to commit and push Earned Green (large uncommitted tree).
2. Approval of Stable 0.7.5 (after GPT closes its reviews).
3. How the AI platform allowlist entry for the fictional test value reaches master (direct push or pull request).
4. Q4 2026 or Q1 2027 for the next quarter phases in the blueprint.
5. Small decisions recorded in the ledger: approval scope (F-014), shared Evaluations schedules (F-015), GitHub Team (F-009).

## Waiting on Karol (tell the owner, do not pursue)
High findings in the ledger: committed credentials at HEAD and in history (F-017 to F-025), the Portal API key in client side HTML (F-077), the VextrumBackend JWT signing secret fallback (F-092), likely Airflow keys (F-026, F-078), VextrumBackend routes without an auth dependency (F-007), organisation two factor sign in (F-008). Webhook rows are ignored by owner rule.

## Order of work from here
1. When GPT's re-checks land, answer every finding (test first) until RQ-001 and RQ-002 close.
2. Get the owner's permission, commit and push Earned Green; then the owner approves Stable 0.7.5; promote is the owner's command; then fix the cards it names.
3. Push the two AI platform branches as pull requests after the reviewer agrees; move the Earned Green pin.
4. Roll out, one repository at a time: VextrumBackend, HermesAirflow, HermesPortal (declare read_multiple_records as a query helper), VextrumFrontend, VextrumDataFlow, KairosProposalAgent, then the rest. Per repository: setup on a branch, check whether a merge deploys (tell the owner before they merge), public_route markers, first CI run, triage, ledger rows.
5. Fill the blueprint's open sections from the rollout, send it to the reviewer, give the owner the final version as a published page.

## Where things are
- Plan and decisions: PLAN.md. Findings: findings-ledger.md. Designs: artifacts/rq001-fix-design.md, artifacts/rq002-fix-design.md. Measurements: artifacts/history-measurement.md, artifacts/fix-history-gaps.md. Build logs: artifacts/build-*.md, artifacts/*-responses-*.md. Research: artifacts/research/, artifacts/synthesis.md, Setup/review-and-security-sources.md. Deliverables: deliverables/ (team deck, research note). Blueprint: blueprint/.
