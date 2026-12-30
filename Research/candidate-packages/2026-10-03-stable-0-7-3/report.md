# Stable 0.7.3: candidate report

Candidate 2026-10-03-stable-0-7-3, release 0.7.3, status **awaiting-approval**. No live Stable file was edited; promotion is the owner's step: `tools/promote-candidate.ps1 -Candidate 2026-10-03-stable-0-7-3 -Approve -ApprovedBy <owner>`.

## What it does

The first keep review, applied to Stable in one batch (owner rulings D1 to D5). It takes text and routing ceremony away from agents and keeps every safety rule in front of them. No new measurement and no correctness lift claimed.

| Item | Change | Payload files |
|---|---|---|
| 1 Core rules | Rules 2, 4, 5 and 8 one sentence each; rule 5 keeps "Validate the integrated path, not only the edited file." | Core/runtime.md |
| 2 Context Pack on request | Startup step 4: security-boundaries and verification-evidence apply to every task; read another module when the task fits it; route.ps1 builds a pack on request. The same in the pointer blocks, the preflight message and the quickstart. | Core/runtime.md, AGENTS.md, tools/init.ps1, tools/preflight.ps1, Setup/quickstart.md |
| 3 Security always on | security-boundaries always on in both catalogs; each budget one larger so topical slots stay | both catalogs, tools/route.ps1 |
| 4 Three modules unrouted | database-migration, frontend-runtime, reliability-contract leave both catalogs; files stay as reference | both catalogs, Evals/cases.json, Evals/tools/new-benchmark-calibration.ps1, tools/route.ps1 |
| 5 Keep review module | New Stable page, routed as keep-review; new Eval case; command form | Core/knowledge-modules/keep-review.md, Claude/commands/keep-review.md, Evals/cases.json |
| 6 Change impact | Shortened; keeps "compatibility, migration and rollback obligations" | Core/policies/change-impact.md |
| 7 Verification loop | Uses `awbp check` and its exits | Core/knowledge-modules/verification-loop.md |
| 8 Model refresh | Required checks add "open a keep review" | tools/model-refresh-plan.ps1 |
| 9 Hooks install | `init -InstallHooks`, opt in, never overwrites a different settings file | tools/init.ps1, Claude/templates/settings.json, Evals/test-security-hooks.ps1 |
| 10 No awbp author | Extra checks are tests that fail on the old code, admitted opt in; the lite route no longer demands a run and a claim | START-HERE.md, Setup/earned-green.md |
| Release fields | release 0.7.3; release_notes gains 0.7.3 | Runtime/stable/manifest.json, Runtime/stable/release-notes/0.7.3.md |

Outside Stable, for the lead after promotion: three awbp test files, exact text in promotion/nonstable-edits.json.

Two choices made at the candidate step: the quickstart line 43 was added to the drafts on request, and `Setup/earned-green.md` moved from the companion list into the payload, because `Setup/` is a Stable folder and the quickstart ships in the same payload.

## Evidence (12 of 12 blocking checks pass)

Two scratch copies of the whole repository, without .git and the sealed and graded sets, taken at the same moment; the payload and the three test edits applied to one. Every child process ran with a private home, temp and app data folder. Zero provider calls.

| Check | Result |
|---|---|
| EV-PAYLOAD-FILES | 21 files, exactly the targets; every draft byte for byte; over 5,913 files the two copies differ in exactly the 21 targets and the 3 test files |
| EV-MANIFEST-SHAPE | only the release fields and release_notes change; 12 older notes files byte identical |
| EV-NONSTABLE-EDITS | 8 edits rebuild the 3 test drafts byte for byte |
| EV-NOTES-TEXT | one ASCII paragraph, items (1) to (10) each with what changed and why, NOT CLAIMED, AFTER PROMOTION |
| EV-WORDING | the three protected sentences intact; each new text fails the "pack for every task" check and each old text passes it |
| EV-ROUTE-SECURITY | a plain task loads security-boundaries on the payload copy in classic and in adaptive lite, standard and critical; on the base copy in none |
| EV-UNROUTED | one task per module: the base copy selects it, the payload copy selects none of the three, on both paths |
| EV-KNOWLEDGE | 250 new lines, all expected: 25 quotes to re-quote, 217 claims to re-read and ack, 8 uncovered sections |
| EV-AWBP-SUITES | 114 suites on each copy; every difference explained (below) |
| EV-EVALS | run-evals 13/13 (base 12/12), model routing 10/10, runtime controls 5/5, security hooks 133/133 (base 120/120), portability 42/42 |
| EV-DOCTOR | passed on both; stable manifest reads release 0.7.3 |
| EV-NO-MACHINE-PATHS | no machine path in the package; test_org_machine_agnostic 25 of 25 on the live repository |

Suite differences, each explained:

- test_org_machine_agnostic is red on both copies with the same counts: a copy has no .git, so git ignored local files are scanned. The live repository passes it.
- test_org_platform_wslpath failed one WSL isolation check on the base copy in the battery; the same check failed in a re-run of the payload copy, and the base copy passed three re-runs. Flaky, not the payload.
- test_bundle and test_service skip on the payload copy only, because its knowledge check lists the expected after promotion lines. They pass again once the claims are re-quoted and acked.

One finding on the test edits: the unedited test_owner_router_signals and test_owner_security_slot fail on the payload copy (5 and 12 checks), so those two edits must land with the promotion. The unedited test_org_evidence_command still passes, because the new START-HERE still names `evidence run` and `evidence done` in the sentence saying they are not demanded; its edit makes the check say what it means.

## After promotion

1. Apply promotion/nonstable-edits.json.
2. Re-quote the 25 claims whose quote moved, and re-read and ack the 217 section-changed claims (evidence/knowledge-check-diff.json).
3. Rewrite in a card round the three protected cards whose claim changes: rule-load-only-routed-context, tool-route-context-pack, procedure-earned-green-startup.
4. Write a card covering Core/knowledge-modules/keep-review.md and cover the 0.7.3 notes.
5. Rebuild the knowledge index and reinstall the skill.
