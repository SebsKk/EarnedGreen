# Implementation and measured outcomes plan

Date: 2026-10-06. Owner request: complete the controls, integration, scanner verification and product rollout, and establish how well the assembled workflow performs.

## Requirement ledger

| ID | Requirement | Acceptance evidence | Current state |
|---|---|---|---|
| M1 | F103 inventory warning events | Public installed hook controls fail before the correction and pass after it. Missing, invalid, stale and partial coverage each log a warning. Complete coverage does not log a false warning. Secret blocking stays intact. Separate verifier checks the candidate. | F103 and F104 candidate: 37 public controls pass. Original hook: nine named failures. Final package independently reviewed. Owner installed 0.7.6 with its approved full gate exception. Installed hook controls pass 37. Publication complete at a3b43dc7. Deployed product checks pending. |
| M2 | AI platform inventory and route markers | Login and staff connection access work. External, revoked and expired access remain denied. Source failures stay explicit. Public routes carry local reasons. Public tests and separate review pass. CI token provisioning remains with its owner. | 15 offline access controls and 14 independent novel controls pass. Six generic marker controls pass. Exact SQL passes 13 independent PostgreSQL cases and Python authenticate passes 26 controls. Real asyncpg and PostgreSQL with the frozen candidate guard now match 35 registered ASGI cases, four mutation observations and two boundary controls. Binary relay transport and minimal schema adaptations are recorded. Full app, five real route imports, actual inventory aggregation and deployed integration remain unverified. |
| M3 | Real scanner behaviour and performance | Installed scanner versions match the recorded configuration. Public positive and negative controls have the expected named results. Large file runs report duration, timeout and incomplete coverage per file. | Pinned Semgrep passes 16 public rule tests. Bandit correction has five real controls and scoped independent verification. Largest product scan exceeds bounds. Performance remains unverified. |
| M4 | Product rollout | Each repository has a setup plan, conflict review, deployment consequence, installed configuration and first permitted CI result. Catches, false alarms and skips are recorded with independent adjudication. | Six conflict free setup plans prepared. Local deployment triggers reviewed. VextrumBackend sparse preparation branch has 19 files and 14 passing offline tests. Readiness is intentionally incomplete. Full app controls, actual deployment behaviour and first CI results pending. |
| M5 | Reliable AI writing and review outcomes | Frozen comparison of existing and proposed workflows on the same permitted cases, followed by product observations. Record correctness, confirmed security defects, review catches and misses, false alarms, time, cost and incomplete checks. Independent adjudication is required. | Required. Design and evidence are separate from rollout completion. |

## Measurement sequence

1. Freeze baseline and candidate hashes, task scope, cases, adjudication, model versions, prompts, tool access, budgets and repetition protocol before each comparison. Public or newly invented development controls come first. Neither builder nor reviewer reads forbidden sets.
2. For each small comparison, declare its target and a meaningful improvement threshold before execution. All existing secret and regression controls must remain passing. No critical defect in the selected controls may be silently missed. Incomplete execution is unverified. Record any accepted tradeoff before drawing the result.
3. Independently adjudicate all selected outputs, including unflagged items, to establish the denominator for misses. Retain reproducible evidence and report unresolved cases separately. Count catches only when a separate adjudicator confirms the defect. Count false alarms and misses explicitly. Vendor response rates and test counts cannot replace these outcome measures. Small samples support only their named scopes.
4. Observe installed product checks on actual changes. Record the observation window, change count, language and risk coverage. An absence of reported incidents is insufficient proof of reliability. Compare equivalent changes and review conditions where possible.
5. Compare against current alternatives using the research assessment and matching task conditions. A claim of leadership requires an actual comparative result. Publish scoped conclusions and remaining gaps before changing promoted claims.

No paid call or broad campaign is authorized by this plan. Any required paid comparison needs a concrete design, meter coverage and an owner budget. Production credential work belongs to Karol. Standing owner authorization covers scoped commits and pushes. Stable promotion remains the owner step. See artifacts/continuation-scope-20261007.md.

## Verification and next action

Use the owner's requested separate GPT 6.1 sol medium verifier while Claude is unavailable. Record its exact inspected scope and hashes. This is same family verification. Each correction needs a failing public control, a passing candidate and a bug put back control on a frozen temporary copy.

Next: publish the installed M1 and F107 promotion package after separate commit and push permission; continue M2 integration and M3 performance diagnosis. M4 records product evidence; M5 remains required until its measured outcomes and limits are reported. Source research is documented in artifacts/research-evidence-assessment-20261006.md.


Publication and preparation checkpoint: artifacts/rollout-progress-20261007.md. No claim of full product security or SOTA follows.


Current checkpoint on 2026-10-07: M1 is published. The first M4 backend preparation branch is pushed but not merged or deployed. M2 full inventory integration and M3 large product performance remain open. M5 has a partial control comparison with 84 observations and all observations independently adjudicated; principal model review is unexecuted. Next: close permitted control registration gaps, complete approved inventory integration and bounded scanner performance work. Product authorization policy belongs to the CTO. Routine scoped publication does not need another owner approval.

Inventory integration checkpoint on 2026-10-07: real asyncpg and PostgreSQL with the frozen candidate guard matched 35 registered ASGI cases, four mutation observations and two pretransport boundary controls. Attempt 04 completed cleanup. Earlier setup failures and the pool shutdown timeout remain preserved. The binary proxy and generic idle timeout are explicit adaptations. Full app and route imports, actual inventory aggregation, deployed schema and CI, native transport, TLS and concurrency remain UNVERIFIED. See artifacts/inventory-guard-integration-20261007.md. M2 remains open. Continue permitted route and inventory aggregation verification, then M3 large product scanner performance. No product policy redesign or owner decision is required for this scope.
