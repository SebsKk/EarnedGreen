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

### Committed tree verification by Codex (2026-10-06)

The first verification ran before any builder source changes, on commit 1a1fc564bab5fef7ca5a36bdb39803698643547a. No competing regression or mutation process was running at its start. Python 3.11.9 ran with bytecode disabled and Git Bash first on PATH.

Command: `python -B awbp/tests/run_all.py --json <temp>/eg-takeover-verification-20261006/run-all-committed.json`.

Result: exit 1, 685.81 seconds, 126 rows. There were 116 PASS, 5 FAIL and 5 SKIP rows. Suite assertions: 7,214 passed and 21 failed. There were no crashes or timeouts. The tracked files row passed. Knowledge check passed with 251 cards and 0 problems.

`test_review.py` passed 235 checks in 685.20 seconds, within the 900 second limit. Its timeout remains unchanged.

The failed suites were `test_org_platform_tools.py` (47 passed, 7 failed), `test_org_machine_agnostic.py` (24 passed, 2 failed), `test_org_promotion_gate.py` (22 passed, 8 failed), `test_mcp_capabilities.py` (285 passed, 1 failed) and `test_org_platform_reports.py` (20 passed, 3 failed). Several failures report that PowerShell cannot find Get-FileHash. The MCP failure is eg_doctor. The cause remains under investigation.

Skipped coverage: Semgrep and Bandit matching, pytest cases because pygments is missing, the directory symlink branch, Stable secret hygiene value_check parity and the real CRLF execution check. These remain unverified on this host.

Evidence: `<temp>/eg-takeover-verification-20261006/run-all-committed.json`. This baseline is red. It does not approve rollout or Stable promotion.

### Verification completed with compatible PowerShell modules (2026-10-06)

The first run's failures came from the inherited module path. A temporary probe reproduced Get-FileHash being unavailable in Windows PowerShell 5.1 when the bundled PowerShell 7 modules preceded its own modules. The same probe found Get-FileHash after using only the Windows PowerShell module paths.

The platform tools suite also failed alone in the original environment: 47 passed and 7 failed. Contention was not its cause.

The second full run used this process setting: `PSModulePath=C:/Program Files/WindowsPowerShell/Modules;C:/Windows/System32/WindowsPowerShell/v1.0/Modules`. No machine setting or repository source was changed. It used the same committed source and Python 3.11.9 with bytecode disabled.

Result: exit 0, 660.08 seconds, 126 rows. There were 121 PASS and 5 SKIP rows, 7,255 suite checks passed and 0 failed. No crashes or timeouts. All five suites that failed in the first run passed. The tracked files and knowledge rows passed. `test_review.py` passed all 235 checks in 659.22 seconds, so its timeout remains unchanged.

Evidence: `<temp>/eg-takeover-verification-20261006/run-all-compatible-powershell.json`, `platform-tools-alone.json`, `ps-environment-probe.py` and `ps-compatible-probe.py`. The skipped coverage listed above remains unverified. The requested first verification is complete. Independent review and owner approval still govern rollout and Stable promotion.

### Builder changes by Codex (2026-10-06)

G-002-08 and G-002-02 fixes are applied and uncommitted. The Semgrep gate rejects malformed reports and global errors; the workflow forwards scanner exit codes. Python named assignments are scanned. JavaScript conditional branches and Python augmented assignments are declared unverified where the parser does not reconstruct them.

Full regression: 7,274 passed, 0 failed. Setup rerun after citation refresh: 257 passed, 0 failed, no skips. Knowledge check: 251 cards, 0 problems. The original optional tool, pytest, symlink, Stable parity and CRLF limits remain. Twelve citation hashes in three card data files were refreshed after checking that each quoted assertion still holds.

Evidence and reviewer brief: artifacts/codex-builder-followup-20261006.md. No own review finding is closed. G-002-09 needs the owner decision requested in chat: explicit provenance exemptions for verified public UI copy, or a blocking rule that requires proven credential use. That earlier family requirement is superseded for this checkpoint by the owner request for GPT 6.1 sol medium while Claude is unavailable. No commit, push or Stable promotion ran.

### Latest builder checkpoint and authorized reviewer

Next action: resolve the owner policy for G00209 before changing public UI copy classification.

The owner requested GPT 6.1 sol medium verification. Same family independent controls passed for G00208, G00202, F097, F098, F095 and the three bounded F094 corrections. This is scoped evidence, not cross family certification. Formal review files were not closed by the builder.

Current public scanner suite: 554 passed and 0 failed, with Stable parity skipped. Current public gate suite: 58 passed and 0 failed. Current CI suite: 373 passed and 0 failed, with real Semgrep and Bandit matching skipped. Knowledge: 251 cards and 0 problems. Test integrity passed with five custom-check warnings. The previous full regression is historical and does not verify the final current tree.

F095 now reports coverage_limits and a reviewer warning. F097 selects one exact fingerprint. F098 exposes only the root reasoned allowlist for future version control; the actual allowlist is still uncommitted. F094 removes py, md and zip from the suffix exemption list but the remainder remains unverified. Public UI copy policy is unchanged.

Evidence, source hashes, before failures and coverage gaps are in artifacts/codex-builder-followup-20261006.md. The 153 catalogue classifications and 71 checklist dispositions are in artifacts/codex-guidance-audit-20261006.json. No commit, push, rollout or Stable promotion ran. Reviewer monitor remains paused.

### Public UI copy decision resolved

The owner approved option 1: exact path and fingerprint exemptions with evidence in a reason for verified public copy. No credential detection rule was weakened. No production exemption was created. The previous owner policy blocker is resolved. Next action: complete the formal RQ002 recheck against this decision and current repair evidence. Policy and controls: artifacts/public-ui-copy-policy-20261006.md.

### Formal review completed for the latest repairs

Next action: obtain direct owner confirmation of the recorded webhook exception for G00201. The question is pending in chat.

The authorized GPT 6.1 sol medium verifier closed G00202, G00208 and G00209 within their inspected scopes, with processed response hash 099c51e8aac1cfe375504d88743c7cb344e5001e97e536ccf73714428b874b62. RQ002 stays reopened for G00201 authorization evidence. Independent copied scanner suite: 557 passed and 0 failed; PowerShell excluded on that copy. Builder current public scanner suite: 564 passed and 0 failed, with Stable parity skipped. These counts are distinct. No new production exemption, commit, push or Stable promotion ran. Policy and evidence: artifacts/public-ui-copy-policy-20261006.md and reviews/gpt/findings/RQ-002.md.

### Webhook confirmation received

The owner directly confirmed in chat that provider hosted chat webhook URLs should continue to be ignored under the existing rule. The response records this confirmation for G00201. The prior owner question is resolved; verifier closure is pending. Next action: audit remaining F094 suffix exemptions against authoritative public registry data. Existing tokens, lookalike hosts and bare values remain outside the webhook exception.


### Final repair checkpoint on 2026-10-06

RQ002 is closed within its recorded scopes. The separate GPT 6.1 sol medium verifier recorded final response SHA256 1c2ac8dfa2b1e76ad2d6f0d32ab85383504d7426c2d2136c6f117e84b5546216. Webhook controls passed 59 checks. The current suffix source snapshot passed 12 public and 34 independent controls. This is same family scoped evidence.

Current public suites: scanner 568 passed, gate 58 passed, setup 257 passed, CI 373 passed; zero failures in each. The CI source is unchanged since its recorded run. Stable consumer parity and real Semgrep and Bandit matching remain skipped. Knowledge check: 251 cards, zero problems. Test integrity passes with six custom check helper warnings. The earlier full regression is historical; the whole current tree and forbidden evaluation coverage remain unverified.

F094 removed four delegated suffixes. All 19 remaining exemptions have zero collisions with IANA version 2026100600, containing 1,437 entries. Unknown suffixes warn. Future namespace changes and non DNS email conventions remain unverified. Evidence: artifacts/email-suffix-audit-20261006.md and artifacts/suffix-registry-audit-20261006.json.

The next action is owner permission to commit the exact package described in artifacts/commit-package-20261006.md. RQ001 still awaits owner Stable 0.7.5 approval. Push, promotion, product rollout and actual fresh clone CI remain pending. The stopped reviewer automation remains paused.


### Local Stable promotion checkpoint on 2026-10-06

Stable 0.7.5 is promoted locally under the owner's explicit approval. The owner also explicitly approved skipping the full release gate. Runtime/releases/0.7.5/promotion-record.json records that exception and the ten promoted hashes, with rollback files. The earlier repair commit ec5d51c was pushed by the owner. Promotion and its card refresh are not committed or published yet.


Evidence and next actions: artifacts/promotion-status-20261006.md. Public installed hook suite: 14 passed, zero failed. Knowledge: 251 cards, zero problems. RQ001 final hook recheck pending.


Final promotion review: RQ001 and RQ002 original finding scopes are closed. F103 inventory warning logging remains open separately. The next action is owner permission to commit and publish the exact promotion package. No commit or push followed the local promotion. Full release gate was explicitly skipped by owner approval. Evidence: artifacts/promotion-status-20261006.md.

### Published Stable checkpoint on 2026-10-06

The latest owner approval authorized committing and pushing the exact 51 file promotion package. Commit 7503370516eccfc7fa2972d345efbb818d4cdd5e is now published to main at github.com/Hermes-Intelligence/EarnedGreen. The remote hash was verified. This supersedes the earlier waiting statements about publishing that package. Stable 0.7.5 retains the owner's full release gate skip and its coverage gaps.

The research exists: five topic reports, five synthesis reviews and 139 audit rows. A fresh bounded primary source assessment explains what it supports and what needs our own measured evidence. Read artifacts/research-evidence-assessment-20261006.md. The separate verifier checked its counts, source distinctions and decision rule. One low attribution issue was corrected.

Next action: fix F103 with a public regression and separate review. Continue AI platform inventory access and route markers, real scanner checks and product rollout. No new decision is needed to begin these authorized steps. Any new commit or push requires permission for that occasion. Full current regression and forbidden evaluation coverage remain unverified. The outside reviewer heartbeat remains paused.

### Latest checkpoint 2026-10-07

Read artifacts/implementation-checkpoint-20261007.md and the M1 to M5 plan before acting on older state above. Stable remains 0.7.5. F103 and F104 candidate controls pass with named original hook failures. Platform access and generic markers have scoped separate verification. Real public scanner checks pass, but F107 parse coverage needs its candidate installed and large product file completion remains unverified. Generator reproduction is restored without changing runtime rules. Six product setup plans are prepared. No new git write or promotion permission is inferred. Reviewer monitor remains paused.

### Candidate and performance checkpoint on 2026-10-07

The combined 0.7.6 package is ready for owner review. Read its report.md and artifacts/implementation-checkpoint-20261007.md. Five payloads passed independent hash review. Full gate, product integration, performance and matched AI outcomes remain unverified. Stable remains 0.7.5. Scanner process samples suggest WSL filesystem waiting, without proving the cause. Local workflow deployment conditions are recorded in artifacts/rollout-deployment-conditions-20261007.json. Next: finish the bounded filesystem comparison and continue platform integration. Any 0.7.6 promotion and gate exception need new owner approval.

### Owner approval received for 0.7.6 on 2026-10-07

The owner explicitly approved promotion and a new full release gate skip in chat. Evidence: Research/candidate-packages/2026-10-06-f103-hook-events/evidence/owner-approval-20261007.json. The owner execution rule remains: the agent never passes -Approve. Stable is still 0.7.5 while that command is pending. Read artifacts/promotion-owner-step-076-20261007.md. Six plans now use a full explicit public candidate snapshot and verify the actual workflow and Python gate hashes. No Airflow SSH installation is needed for those CI checks. No commit, push, deployment or promotion execution ran. Next: verify the owner promotion record when available, then apply staged public tests and recheck card citations.


### Owner executed 0.7.6 promotion on 2026-10-07

Stable is now 0.7.6. Five installed payloads and four rollback files match the record. Installed public controls passed 37 hook, seven Bandit coverage and 84 SAST assertions, with zero failures. Three Windows scanner availability skips remain. The separate GPT verifier checked the payloads and three guidance edits. Knowledge build and check passed with 251 cards and zero problems.

F103, F104 and F107 are installed within their tested scopes. Six refreshed product plans have no conflicts. Product installation and deployed CI are pending. F105 native Linux product performance, M2 real database integration and M5 measured workflow outcomes remain open. The approved full gate exception stays recorded. No git write or deployment ran.

Next: obtain separate permission for the concrete promotion commit package, then publish and start VextrumBackend rollout. Evidence: artifacts/promotion-status-076-20261007.md.


### Published 0.7.6 and first rollout preparation on 2026-10-07

Commit a3b43dc7d9a13cf7369ea0feaba643755506099b published the owner approved 34 file package. Remote main matched and the tree was clean. VextrumBackend now has a prepared sparse branch with four test entry point corrections, 14 passing offline controls and an explicit incomplete CI status. Independent fixture and entry point controls passed within scope. Exact package has 19 files, zero blocking scan findings and zero meter findings, with three scan coverage limits. No backend commit, push or deployment ran.

Exact inventory SQL passed 13 independent PostgreSQL cases. Python authenticate controls passed 26. Asyncpg, full staff guard integration and deployed schema remain unverified. Both temporary databases were removed; an initially overlooked builder anonymous volume was removed after review. M3 product performance and M5 measured workflow outcomes remain open. Full regression and forbidden sets remain unverified.

Next: owner review of artifacts/backend-publication-package-20261007.md before separate commit and push approval. Then complete isolated product authorization and tenant evidence. Do not merge master. Scope and receipts: artifacts/rollout-progress-20261007.md. Karol owns CI credentials.


### Continuing authority and corrected scope on 2026-10-07

The owner approved and published both reviewed packages: backend 128f341a69b9fa27c65f0485ff49c773d9cdf251, Earned Green f448ab147e5a2a087894109bb858a93d2b163cbb. Both remote branches matched. No backend master merge or deployment ran.

Standing owner authorization now covers future commits and pushes within this workstream. It supersedes the earlier per occasion permission rule. Stable promotion, production deployment, credential work and paid calls keep their existing boundaries. Do not ask again for routine scoped publication.

The owner clarified that product authorization policy belongs to the CTO. The builder detour into workspace permission design is excluded. Organisation membership access was confirmed. Other policy observations are recorded for the CTO without a vulnerability claim or behaviour change. Focus stays on AI coding and review mechanisms, honest coverage and measured outcomes.

Next: freeze public P0 controls before a bounded mechanism comparison. P0 does not complete M5. Evidence: artifacts/continuation-scope-20261007.md and artifacts/rollout-publication-receipts-20261007.json.


### Partial measured mechanism checkpoint on 2026-10-07

The bounded public P0 comparison completed 84 observations with zero execution failures. A separate GPT 6.1 sol medium verifier adjudicated all 84 and matched the registered hashes and schedule. Candidate conditions passed in scope; baseline reproduced known F103, F107 and separate logger defects. The first incomplete adapter run is preserved and separately explained. Principal model review remains unselected. P0 advancement and M5 completion remain false. No deployed CI, full regression, forbidden coverage, unseen reliability or SOTA conclusion follows.

Next: finish approved inventory guard integration, diagnose large product scanner performance and register the permitted semantic review executor. Product authorization policy stays with the CTO. Evidence: artifacts/p0-mechanism-comparison-20261007.md. Standing scoped commit and push authorization remains in force.

Inventory integration checkpoint on 2026-10-07: real asyncpg and PostgreSQL with the frozen candidate guard matched 35 registered ASGI cases, four mutation observations and two pretransport boundary controls. Attempt 04 completed cleanup. Earlier setup failures and the pool shutdown timeout remain preserved. The binary proxy and generic idle timeout are explicit adaptations. Full app and route imports, actual inventory aggregation, deployed schema and CI, native transport, TLS and concurrency remain UNVERIFIED. See artifacts/inventory-guard-integration-20261007.md. M2 remains open. Continue permitted route and inventory aggregation verification, then M3 large product scanner performance. No product policy redesign or owner decision is required for this scope.

Inventory aggregation checkpoint on 2026-10-07: the exact frozen collector matched 13 registered observations across two real disposable PostgreSQL databases, two separate mutation controls and two boundary controls. Source provenance, normalization, partial failure reporting and log confidentiality conformed. Attempt 01 fixture failure remains preserved; attempt 02 completed with zero cleanup errors after one fixture SQL text cast. Independent review covers every result. Evidence: artifacts/inventory-aggregation-integration-20261007.md. Actual source timeout, full app and route imports, provider behavior, deployed schema and CI, native transport, TLS and concurrency remain UNVERIFIED. M2 stays open. Continue permitted route integration and M3 large product performance. No product policy decision is required.

Native filesystem scanner checkpoint on 2026-10-07: the largest selected HermesPortal Python file completed one parser control and three four rule SQL scans on Ubuntu WSL native storage. Parser 2.402 seconds; SQL 56.563, 56.751 and 56.485 seconds. Every target was explicitly scanned with zero errors and skips. Four rule objects equal the current template. Each SQL run emitted 14 unadjudicated signals. Source and owned group absence were independently checked. Fixed order, warm cache, other selected files, other rules and languages, production CI and finding correctness remain unverified. M3 and M5 stay open. Evidence: artifacts/scanner-native-product-measurement-20261007.md. Next: screen and register the remaining selected large files, measure them within bounds and independently adjudicate findings before calling them catches or false alarms.

Additional native scanner checkpoint on 2026-10-07: eight screened HermesAirflow files completed 16 further observations, one parser and one four rule SQL scan each. Every target was explicitly scanned with zero errors and skips. SQL durations ranged from 3.547 to 21.789 seconds. Two signals remain unadjudicated; zero signal cases are not security passes. Independent packet, result and narrow cleanup verification passed. Combined native coverage is nine of thirteen selected files. Four screening coverage gaps remain excluded and unverified. Other rules, languages, deployed CI, finding correctness and M5 remain open. Evidence: artifacts/scanner-native-remaining-measurement-20261007.md. Continue permitted screening diagnosis and outcome adjudication without changing CTO owned product policy.


Timeout and coverage diagnosis checkpoint on 2026-10-07: seven unchanged collector observations conform with invented pool adapters and real asyncio deadlines. One source times out at 10.000 seconds, other sources remain, recovery succeeds, caller cancellation propagates and the removed timeout mutation hits the named red at 14.000 seconds. Independent review corrected cleanup, binding and oracle gaps before execution and adjudicated all results. This does not verify real PostgreSQL cancellation or complete app behaviour. Six invented scanner controls reproduce four remaining screening limits; two are augmented assignments and two are literal dictionaries. Four product files remain excluded, so native coverage stays nine of thirteen. No scanner relaxation, product change or policy redesign occurred. Evidence: artifacts/inventory-timeout-controls-20261007.md and artifacts/scanner-coverage-diagnosis-20261007.md. Next: generic dictionary candidate controls, real permission and cancellation integration, then independently adjudicated scanner outcomes. M2, M3, M4 and M5 remain open.


Database permission checkpoint on 2026-10-07: three real PostgreSQL observations conform on the unchanged collector using a restricted Hermes reader role. One revoked table is reported exactly while three readable sources remain; regranting the same relation restores all results. The wrong permission reason mutation produces only its named failure and two boundary controls deny before transport. Independent review adjudicated all results and confirmed exact container and network absence. A stale oracle was corrected before execution without suppressing expected client fields. Deployed roles, actual database timeout and cancellation, complete app imports and provider boundaries remain unverified. Evidence: artifacts/inventory-permission-controls-20261007.md. Next: register a bounded real database timeout control with an explicit relay adaptation; continue generic scanner controls and outcome adjudication. M2, M3, M4 and M5 remain open; no product policy or Stable change occurred.


Database timeout checkpoint on 2026-10-07: attempt 01 failed on missing fixture schema keys. Attempt 02 passed the healthy inventory case but the slow source hit the outer request deadline at 13.016 seconds; no ten second response was observed. Query absence at 13.016 and 13.079 seconds supports absence after caller cancellation only. Recovery and mutation did not execute. Observer and pool manager normal close both timed out; forced termination remains failed cleanup recovery. Exact owned resources were removed and the verifier confirmed container and network absence. Seven invented Python relay observations and one named early closure mutation conform within their separate transport scope. All six application source hashes and original bounds are unchanged. Evidence: artifacts/inventory-database-timeout-controls-20261007.md. M2 remains open. Next: independently register an isolated cached transport prerequisite and generic controls before any replacement run. M3, M4 and M5 remain open. No owner decision or product policy change is required for permitted local preparation.


Framed transport checkpoint on 2026-10-07: raw Perl transport failed PR02 after one conforming control. A separate bounded framed protocol completed 43 adapter observations. The exact database proxy then completed four positive journeys and one named shutdown mutation, with normal EOF and CLI exit zero before teardown. Independent same family result review accepted both scoped fixtures and confirmed exact helper absence. These are transport controls only. Earlier real database timeout and cancellation remain incomplete. A replacement runner is under review with unchanged application hashes and database oracle. Full regression, slow drain beyond 25 seconds, production and principal AI writing outcomes remain unverified. Evidence: artifacts/inventory-framed-transport-controls-20261007.md. M2, M3, M4 and M5 remain open. No owner decision is needed for permitted local continuation.


Framed database checkpoint on 2026-10-07: one reviewed isolated retry completed three ordinary inventory cases, one named timeout mutation and two boundary controls. The slow source returned at 10.329 seconds; exact query absence was observed twice before its twenty second natural completion. Same relation recovery succeeded. Observer and pools closed normally; all eight proxy sessions completed without forced termination. Independent same family review adjudicated the result and separately confirmed exact helper, database and network absence. The scoped real database timeout gap is closed. Full app, real routes, deployed access, provider boundaries and whole M2 remain open. Earlier failed attempts remain recorded. Evidence: artifacts/inventory-framed-database-controls-20261007.md. Return to M3 generic scanner controls and outcome adjudication, then M5 principal AI writing and review measurements. M3, M4, M5 and forbidden full coverage remain unverified. No production or CTO policy change occurred.


Generic scanner checkpoint on 2026-10-07: a temporary coverage correction passed 33 registered controls, and removed mapping and size warnings produced three and one named reds. The independent 26 exposed a complete INI password omission. A second correction passed the original 33 and expanded 46, retaining general value limits and existing exclusions. Removing complete password fallback produced six detection reds with coverage intact. Baseline omissions and exact lexical extra row amendments remain recorded. Independent final adjudication is complete. Scoped publication gates remain separate. Stable remains 0.7.6. Evidence: artifacts/scanner-generic-correction-20261007.md. Whole M3, product integration, forbidden full coverage and M5 remain open.


### Portable scanner candidate checkpoint on 2026-10-07

Candidate 2026-10-07-scanner-coverage-boundaries proposes release 0.7.7. Stable remains 0.7.6. The final public module preserves 46 frozen fixtures and requires no new dependencies or developer commands. Baseline has 13 passes and 33 expected failures. Candidate has 46 passes. Removing complete password fallback produces six expected failures; removing mapping warnings produces five; removing size warnings produces 28. All five final arms have zero infrastructure errors. These are 230 repeated observations across 46 fixtures, not 230 unique defects.

Independent GPT 6.1 sol medium adjudicated saved source, process and output bindings. It did not rerun these final arms. Prior collector failures and previous test representations remain historical. Final evidence references now distinguish current and historical versions. The promotion preview verified four payload files and returned exit 3 without approval or installation. Full release gate was not run. Candidate only checks passed with zero blocking findings, warnings or problems and three coverage limits; the candidate meter census found zero findings. The broader publication scan covers 40 text files and records seven coverage limits with zero blocking findings, warnings or problems.

The two page report text passed the document check with one length warning. The configured direct PDF extractors are unavailable; PyMuPDF extracted the actual PDF text for the derived text check. Root visual inspection of the earlier identical PDF is separate evidence. Independent PDF visual review remains unverified.

F114 and F115 have temporary verified repairs and a reviewable release candidate. They are not installed. Whole M3, product rollout, full forbidden coverage and M5 remain open. No production or CTO policy change occurred. Next: finish exact publication review, publish this candidate, then obtain owner promotion approval and any new full release gate exception. Continue product signal adjudication and the matched AI writing and review study in parallel with that owner step. Evidence: Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/report.md and evidence/portable-evals.json.


### Expanded scanner candidate on 2026-10-08

The expanded 0.7.7 candidate is prepared for repository publication only. Stable remains 0.7.6. Seven runtime payloads remain uninstalled. The promoter preview on an exact temporary candidate root returned exit 3 and validated all seven target before and after hashes. No approval or full release gate ran.

Parser05 has separately observed 46 methods/46 cases and one method/28 subtests, totaling 47 methods/74 cases. Four mutants produced exact frozen failures. Two new actual gate consumers cover current nested propagation and unknown mapping coverage. Earlier 178 API and four consumers remain evidence for an earlier scanner.

SQL08 has exact canonical input and six generator helper sources. Only two WARNING regexes differ among 16 rules. Newly frozen eight controls conform under both 07 and 08. Driver ERROR and declared SQL uncertainties remain. Exact original source reobservation no longer reports registered F116 line 2934. Four other warning ranges remain UNVERIFIED.

Coverage is ten of thirteen selected files. Three exclusions retain thirteen parser limits. Four Portal signals remain UNVERIFIED. The 71.682754 second original SQL08 scan used Windows storage through WSL. No broad performance, SOTA or overall M3/M5 claim follows.

The published package retains failed historical receipts, complete earlier candidate evidence and path normalization bindings. Original temporary hashes are distinct from published snapshot hashes. Historical identity receipts are not fabricated fresh observations. Maintained regression commands use repository relative sources and explicit local runtimes.

Current verification is fresh same family source and result review requested by the owner. A future different family request is prepared at reviews/claude/requests/RQ-003-expanded-scanner-077.md. Claude is unavailable. No new different family approval blocker is invented. Owner promotion and any fresh forbidden full release gate exception remain pending.

Evidence: Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/report.md, artifact-index.json and evidence/publication/README.md. The read only preview is retained in evidence/promotion-compatibility.

Both the current stable scanner and parser05 blocked 26 digest metadata assignments in a separate publication screening of the same 225 prior public inputs. Every selected value was independently bound to retained public artifact bytes as a SHA256 digest. These are measured digest false alarms; this evidence does not establish that real credentials are impossible. No raw scanner values were printed or saved, and no allowlist or scanner rule changed. The secret gate remains red. Machine-path and company meter checks conformed on that packet. Later document and evidence additions do not constitute a fresh whole-publication scan. A generic precision change is under separate investigation and is outside frozen 0.7.7.

## Generic digest scanner candidate checkpoint on 2026-10-08

Owner keeps release 0.7.7 pending; stable remains 0.7.6. The reviewed temporary successor proposes eight uninstalled payloads, including generic digest metadata classification and typed gate dispatch. Fifteen independently frozen generic controls conform against exact predecessor04 and candidate05; protected credential cases remain BLOCK. Eleven dispatch predicates conform. A maintained portable comparator reproduced these26 controls and separately preserved27 historical observations, including three NOT_COVERED cases and their false aggregate.

Current candidate05 passed the combined74 public parser cases in47 methods. Two actual gate and check consumer arms retain the credential neighbour's BLOCK result; the derivative additionally preserves metadata WARNING and UNVERIFIED coverage. Frozen64/256-entry scale controls preserve exact identities and reduce classifier fingerprint calls to64/256. These controls do not prove broad performance or security clearance.

One candidate05 scan of the exact earlier225 public inputs produced zero BLOCK and26 WARN, all UNVERIFIED, with security false. Original location-only annotations do not establish per-value attribution. This observation is distinct from earlier stable/parser05 red screening and does not cover the expanded publication tree. Three selected product exclusions retain13 limits; eight SQL warnings remain UNVERIFIED. No full forbidden release gate ran, no runtime installation occurred and no study transport enters this scanner package or the frozen stable0.7.6 AI arm proposal.

Evidence: Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/report.md, artifact-index.json, evidence/portable-evals-expanded.json, evidence/portable-evals-digest26.json and evidence/publication/README-digest05.md. Final publication compatibility and fresh publication checks require their own exact receipts; owner approval and any fresh full release gate exception remain absent.
The fresh expanded 592 public input check remained red: three BLOCK, 91 WARN and 416 coverage notes, with security false. Machine-path and company meter checks passed. All three protected provider-format BLOCKs bind the independently invented D18 adverse fixture and remain BLOCK; no rule or allowlist changed. Six new wording violations were corrected while historical text and warnings were preserved. The prior 225 zero-BLOCK screening does not cover this expanded publication or grant security clearance.

The first actual 120-second study stage launched one fresh agent context and produced zero accepted outputs, writes or checkers. Root interrupted the running context; backend cancellation and request count remain unverified. The authoritative root halt overrides the stale collector halt flag. The original native study protocol remains unexecuted. No retry occurred, and a prospective 600-second stage allowance decision remains pending. Stable remains 0.7.6 and owner keeps 0.7.7 pending.

## Return to Claude on 2026-10-08

Owner requested Claude as builder and GPT as verifier. Read artifacts/claude-return-handoff-20261008.md before continuing. Scanner evidence was committed and pushed as eb99b5425af67f49081e0e3d9608ead5e36b84b6. Stable remains 0.7.6 and 0.7.7 promotion remains pending.

The owner directed continuation after the proposed equal 600 second study stages. New timing sources passed independent source review and three metadata only controls passed. The new campaign was initialized, then its first running agent was interrupted for this handover. One task_spec message was received without dispatch. Generated writes, checkers and accepted study outputs remain zero. This owner interruption is separate from the original 120 second timeout. Both authoritative halts remain retained. No halted campaign may resume or renew its deadline.

Canonical preparation remains outside every repository at <temp>/eg-m5-task-executor-20261007. The artifact names the exact recipe and next admission step. Scanner general coverage, actual comparison, broader reliability, alternatives, rollout and developer journey evidence remain open. No production change or stable promotion occurred.
