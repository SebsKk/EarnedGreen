# Router reachability: candidate report

Candidate `2026-09-27-router-reachability`, release 0.6.9, status **awaiting-approval**. Nothing under Router, Core, Runtime or Models was edited.

## Finding

Six Core modules could not be loaded by one of the two routers. The classic catalog lacked objective-integrity, reliability-contract, verification-loop and risk-discovery. The adaptive catalog lacked workstream-logging and frontend-runtime. risk-discovery.md was in no catalog. On the live catalogs, 0 of 22 realistic tasks that need these modules loaded them.

## Change

Catalog entries only: four in `Router/catalog/modules.json`, two in `Router/catalog/adaptive-modules.json`, plus the 0.6.9 delta in `Runtime/stable/manifest.json`. Triggers are phrases. The two adaptive entries yield to security through negative phrases, because adaptive standard mode has one free topical slot.

## Owner decision 2026-09-28: reserved security slot

The new catalogs could cost security-boundaries its place. Measured on the pre-change code with the payload catalogs, adaptive standard mode gave its one topical slot to frontend-runtime on 8 of 8 frontend-heavy tasks with one security phrase (live catalogs: security kept on 8 of 8). The classic router dropped security on 2 of 2 tasks with many competing topics (live: kept on 2 of 2).

The owner ruled that security keeps a reserved slot. The rule now lives in the router code (`awbp/adaptive_router.py`, `tools/route.ps1`), not in this payload. When a task carries a security signal, security-boundaries is always selected, in every mode and in the classic router. When the budget is full, the lowest-scored module that is not always-on makes room. With no security signal nothing changes. The signal is each router's own vocabulary and risk detection; no new word list was added.

## Evidence (20 of 20 blocking checks pass)

| Check | Result |
|---|---|
| Defect reproduced on live catalogs | 0/22 loaded |
| Positive probes on payload | 22/22 (4, 4, 3, 3, 4, 4) |
| Controls, both routers | 11/11 clean |
| Evals/cases.json, run-evals criteria | 12/12 (baseline 12/12) |
| Modules dropped from any suite case | none |
| Adaptive mode cases, modules dropped | none (18 cases) |
| Security keeps its slot, mixed tasks | 6/6 |
| Security slot loss reproduced on the old code | adaptive 0/8, classic 0/2 |
| Reserved slot: security loads on both routers, every mode | 10/10 |
| Frontend tasks with no security signal that load security | 0/7 |
| Differences from the old code other than the slot | 0 of 764 routing decisions |
| Catalog and manifest deltas | additions only |
| In-process adaptive harness vs route.ps1 -Adaptive | identical on 42/42 |

## Residual

None open. The 2026-09-27 residual (a frontend-heavy task losing security in adaptive standard mode) is closed by the reserved slot.

## Files

evidence/reproduction-live.json, evidence/security-slot-reproduction.json, evidence/pre-slot-reference/, evidence/payload-routing-evals.json, evidence/promotion-evals.json, evidence/promote-dry-run.txt, promotion/router_evals.py, promotion/build_adaptive_payload.py, promotion/build_manifest.py, and the three payload files under promotion/payload/. Regression test: awbp/tests/test_owner_security_slot.py.