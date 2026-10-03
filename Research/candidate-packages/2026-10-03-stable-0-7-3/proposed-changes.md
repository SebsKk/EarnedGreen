# Proposed changes: 2026-10-03-stable-0-7-3 (release 0.7.3)

> **Nothing here has been applied.** No live Stable file was edited. Promotion is the owner's step:
> `tools/promote-candidate.ps1 -Candidate 2026-10-03-stable-0-7-3 -Approve -ApprovedBy <owner>`.

The first keep review, applied to Stable in one batch (owner rulings D1 to D5). Less text in front of
agents, no new measurement, no correctness lift claimed. Every file is the reviewed draft in
`workstreams/2026-09-27-agent-knowledge-layer/artifacts/keep-review/stable-drafts/` byte for byte
(DRAFTS.md lists the verdict each applies), except the manifest, which `promotion/build_payload.py` builds.

## Files (21)

| Target | Change |
|---|---|
| `Core/runtime.md` | Rules 2, 4, 5 and 8 one sentence each; Startup step 4: security-boundaries and verification-evidence apply to every task, read another module when the task fits it, route.ps1 on request |
| `Core/policies/change-impact.md` | Shortened; keeps the completion block and "compatibility, migration and rollback obligations" |
| `Core/knowledge-modules/verification-loop.md` | `awbp check` and its exits in place of `verification_loop.py step` |
| `Core/knowledge-modules/keep-review.md` (new) | The keep review as a Stable page |
| `Router/catalog/modules.json` | security-boundaries always on; three modules removed; keep-review added; max_modules 7 |
| `Router/catalog/adaptive-modules.json` | The same, with budgets lite 2, standard 5, critical 7 |
| `tools/route.ps1` | No database-migration bonus; risk aligned needs security-boundaries to score for its own reason |
| `tools/init.ps1` | Opt in `-InstallHooks`; pointer block says the Context Pack is on request |
| `tools/preflight.ps1` | Ready message: Context Pack on request |
| `tools/model-refresh-plan.ps1` | Required checks add "open a keep review" |
| `Claude/templates/settings.json` | Status note: installed only by `init -InstallHooks` |
| `Claude/commands/keep-review.md` (new) | Command form; names the new page |
| `Evals/cases.json` | Two cases follow the routing change; new case keep-review-new-model |
| `Evals/test-security-hooks.ps1` | Section 2b: 13 init install cases |
| `Evals/tools/new-benchmark-calibration.ps1` | Fixture requires change-impact and security-boundaries |
| `AGENTS.md` | Route sentence on request; the data-not-instructions sentence kept word for word |
| `START-HERE.md` | No `awbp author`; the lite route no longer demands `evidence run` and `evidence done` |
| `Setup/earned-green.md` | `awbp author` off the command list and deprecated; vacuity gate sentence (import the module, assert the name exists, then behaviour) |
| `Setup/quickstart.md` | Line 43: "Build a Context Pack, on request only (not for every task)" |
| `Runtime/stable/release-notes/0.7.3.md` (new) | Items (1) to (10), NOT CLAIMED, VERIFIED, AFTER PROMOTION |
| `Runtime/stable/manifest.json` | release 0.7.3, promoted_at, promoted_by; release_notes gains 0.7.3 first |

`Setup/earned-green.md` was listed in DRAFTS.md as a companion edit outside Stable. It ships in the
payload here because `Setup/` is a Stable folder and `Setup/quickstart.md` ships in the same payload, so
both go through the hash checked promotion. DRAFTS.md records the move.

## Non-Stable edits for the lead (after promotion, same batch)

Exact old and new text in `promotion/nonstable-edits.json` (8 edits, checked by EV-NONSTABLE-EDITS):
`awbp/tests/test_owner_router_signals.py`, `awbp/tests/test_owner_security_slot.py`,
`awbp/tests/test_org_evidence_command.py`.

## Not in this release

See rejected-claims.json: Startup step 1 and the doctor legacy contract check (later batch), the
model mapping A/B check (kept), the user's global pointer files (the user's own).
