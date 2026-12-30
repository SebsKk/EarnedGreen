# Proposed changes: 2026-09-27-router-reachability

> **Nothing here has been applied.** No file under `Router/`, `Core/`, `Runtime/` or `Models/` was edited. Promotion is the owner's step: `tools/promote-candidate.ps1 -Candidate 2026-09-27-router-reachability -Approve -ApprovedBy <owner>`.

## Why

Defect `issue-modules-unreachable-by-router` (Knowledge/data/issues.json). Six Core modules exist, but one of the two routers can never select them:

| Module | Missing from | Live probes that loaded it |
|---|---|---|
| objective-integrity | classic `Router/catalog/modules.json` | 0/4 |
| reliability-contract | classic | 0/4 |
| verification-loop | classic | 0/3 |
| risk-discovery | classic (and in no catalog at all) | 0/3 |
| workstream-logging | adaptive `Router/catalog/adaptive-modules.json` | 0/4 |
| frontend-runtime | adaptive | 0/4 |

Evidence: `evidence/reproduction-live.json` (real `tools/route.ps1 -NoWrite` and `-Adaptive -NoWrite` runs).

## What changes (3 files)

1. **`Router/catalog/modules.json`**: four new entries. Triggers are phrases, not bare words:
   * objective-integrity: acceptance criteria / requirements, requirement id(s), every requirement, all requirements, requirement ledger, objective ledger, definition of done, refuse / block completion.
   * reliability-contract: retry, retry policy, backoff, timeout, times out, idempotent / idempotency, stale data / cache, ttl, cache invalidation / isolation, tenant isolation, temporary / transient failure(s), failure injection, resume after failure, interrupted run, misleading green, circuit breaker.
   * verification-loop: verification loop, check suite, check-suite, loop feedback, independent check, differential check, iterate to green, symbol sweep, verifier finding, finding-resolutions, pre-submit gate.
   * risk-discovery: risk register, surface inventory, risk discovery, failure mode(s), fail(s) silently, silent failure(s), pre-mortem, known-answer test(s), validate the validator, format / input distribution, fresh deploy.
   * Left out on purpose: requirement, objective, cache, loop, check, postmortem, fallback. Each matches unrelated work.
2. **`Router/catalog/adaptive-modules.json`**: two new entries at `minimum_mode: standard`, built by `promotion/build_adaptive_payload.py` from the live file.
   * workstream-logging: positives workstream(s), progress log, work log; anchors such as decisions, open questions, artifacts, in progress, what shipped, across repos, multi-repo.
   * frontend-runtime: positives frontend, react component, responsive, css, browser, screenshot(s), accessibility, screen reader, keyboard focus, dark mode, visual regression, user interface; anchors such as component, layout, page, form, mobile, keyboard.
   * Both carry the security-boundaries positive phrases as **negative phrases**. Reason: adaptive standard mode has 4 slots and 3 are always on, so one topical slot remains; the first measurement showed frontend-runtime taking it from security-boundaries on an authentication task.
3. **`Runtime/stable/manifest.json`**: release 0.6.9 with `release_0_6_9_delta`. `promote-candidate.ps1` does not require this file, but without it the stable manifest would keep saying 0.6.8 while `Runtime/releases/0.6.9` exists, and doctor, preflight and the knowledge layer read the release from here.

No module text changes. The payload holds no router code. Every existing catalog entry and budget is unchanged (EV-CATALOG-DELTA).

## Reserved security slot (owner decision 2026-09-28, already applied to the router code)

The owner ruled that security-boundaries keeps a reserved slot. This was done in the router code itself, outside this payload: `awbp/adaptive_router.py` and `tools/route.ps1`.

* When a task carries a security signal, security-boundaries is always selected. This holds in every adaptive mode, whether the policy picked it or it was forced, and in the classic router.
* If the budget is full, the lowest-scored module that is not always-on makes room. In lite, where the one slot holds an always-on module, security is added on top.
* With no security signal, nothing changes.
* The signal is each router's own vocabulary, not a new list. Adaptive: the security phrases `analyze()` detects, or the security-boundaries entry passing the normal relevance rule. Classic: security-boundaries scoring above zero (its keywords, its path patterns, or the security/payments/data-loss risk recall).
* Before the slot, with these payload catalogs: adaptive standard mode loaded security on 0 of 8 frontend-heavy tasks with one security phrase (8 of 8 on the live catalogs). The classic router loaded it on 0 of 2 budget-pressure tasks (2 of 2 live). See `evidence/security-slot-reproduction.json`.
* The code before the change is kept in `evidence/pre-slot-reference/` for that reproduction and for the differential check.
* Regression test: `awbp/tests/test_owner_security_slot.py`.

## Measured on the payload (evidence/promotion-evals.json)

* 22/22 positive probes load their module (0/22 on the live catalogs).
* 11/11 controls load none of the six, including near misses (requirements.txt, a for loop over a ledger, a service that must react to events and log them).
* Evals/cases.json, run-evals.ps1 criteria: 12/12 on the payload, baseline 12/12. No module dropped from any case.
* 18 adaptive mode cases: no module dropped; no expectation broken.
* Security keeps its slot on 6/6 mixed tasks on both routers.
* Reserved slot: 10/10 frontend-heavy and budget-pressure tasks load security on both routers and in every adaptive mode. 7/7 frontend tasks with no security signal load it nowhere.
* Differential against the pre-change code: the reserved slot is the only difference.

## Residual from 2026-09-27: closed

The residual was that one frontend-heavy task with a single security phrase lost adaptive standard mode's slot to frontend-runtime. The reserved slot closes it. The negative phrases on the two new adaptive entries stay, although the slot now protects security without them.

## After promotion

* `python awbp/knowledge.py build`, then `check`: the knowledge index records the release number.
* Optional: add the probe set to Evals/cases.json so run-evals.ps1 guards these routes permanently.
