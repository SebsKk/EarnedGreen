# Stable 0.7.4: candidate report

Candidate 2026-10-04-stable-0-7-4, release 0.7.4, status **awaiting-approval**. No live Stable file was edited. Promotion is the owner's step: `tools/promote-candidate.ps1 -Candidate 2026-10-04-stable-0-7-4 -Approve -ApprovedBy <owner>`.

## What it does

The review and security plan's Stable batch, with its candidates A and B in one release. It ships the checked sources page that the planned review and security cards will quote, records owner decisions D5 and D6, rebuilds the safety hooks so they never permanently block a developer, makes repository setup one planner behind init and the Agent Hub tool, and moves the secret hygiene eval onto the one pattern list. Nothing was measured and no correctness gain is claimed.

| Item | Change | Payload files |
|---|---|---|
| 1 to 4 Sources and facts | The sources page (72 checked entries); the GitHub Free plan probe; owner decisions O1 to O9; the FabrikamAirflow model gate incident. Items 1, 2 and 4 of the notes are the drafted text word for word | Setup/review-and-security-sources.md, the notes |
| 5 Owner decisions D5 and D6 | D5: repository setup is one capability, reachable from the Agent Hub as well as the clone, one planner behind init and the hosted tool. D6: hooks never permanently block developers; a hard deny only for clear harm; borderline actions ask; one Stop nudge; fail open except the secret scan; every block, ask and skip counted | the notes |
| 6 Command hook | Refuses only a force push to or deletion of the default branch; asks about rm -rf, git reset --hard, other force pushes, a direct push to the default branch, --no-verify, curl piped to a shell, drop table and similar; allows the rest | Claude/hooks/block-dangerous-command.ps1, eg-hook-lib.ps1, the two .cmd entry points |
| 7 Test freeze | Existing tests are frozen only while an awbp task is live; NotebookEdit path fixed; still fails closed for secrets | Claude/hooks/protect-files.ps1 |
| 8 Stop hook | One nudge when changed code fails a fast check the repository lists; the second attempt always goes through; silent when nothing is configured | stop-checks.ps1, stop-checks.cmd, both settings files, the hook settings example |
| 9 Pre-push hook | A secret stops the push (fails closed); a test integrity finding warns; EG_SKIP_CHECKS skips with a logged reason | Claude/templates/pre-push |
| 10 Init | A thin wrapper over awbp/repo_setup.py; hooks on by default (-NoHooks); a different settings file never overwritten; CI templates by default (-NoCI); -PlanJson | tools/init.ps1 |
| 11 Local counts | Every deny, ask, nudge and skip is one line in a local log for the keep review | the hooks |
| 12 Secret hygiene eval | Reads awbp/secret-patterns.json with the entropy rule and an allowlist; masked fingerprints only; 17 allowlist entries for this checkout, each with a reason | Evals/tools/check-secret-hygiene.ps1, Evals/tools/secret-allowlist.json |
| 13 Security hooks eval | 225 cases, every case D6 asked for included | Evals/test-security-hooks.ps1 |
| 14 Contract | Line 85 and the Stop paragraph describe the shipped hooks | Claude/OPERATING_CONTRACT.md |
| Release fields | release 0.7.4; release_notes gains 0.7.4 | Runtime/stable/manifest.json |

Outside Stable, for the lead after promotion: two awbp hook tests and one .gitattributes line, exact text in promotion/nonstable-edits.json.

Choices made at the candidate step:

1. The notes are the drafted notes of candidate A widened to the whole batch: a new headline and opening, item 3's last sentence changed because O4 now ships here and O7 needed no Stable change, items 5 to 14 added, NOT CLAIMED extended, VERIFIED filled from this run, AFTER PROMOTION widened. Items 1, 2 and 4 and the rulings of item 3 stay word for word (checked).
2. .gitattributes is not a Stable path (CONTRIBUTING.md) and no release has promoted it, so its line is a non-Stable edit.
3. .claude/settings.json was drafted, so it ships in the payload (promotion forbids only .claude/commands).
4. Five drafts are LF where the live file is CRLF. They ship byte for byte as drafted; .gitattributes marks those types text, so committed bytes do not change.

## Evidence (13 of 13 blocking checks pass)

Two scratch copies of the whole repository, without .git and the sealed and graded sets, taken at the same moment; the payload and the non-Stable edits applied to one. Every child process ran with a private home, temp and app data folder under a short temp path. Zero provider calls.

| Check | Result |
|---|---|
| EV-PAYLOAD-FILES | 19 files, exactly the targets, drafts byte for byte; over 6,079 files the copies differ in exactly the 19 targets and the 3 non-Stable files |
| EV-MANIFEST-SHAPE | only the release fields and release_notes change; 13 older notes files byte identical |
| EV-NONSTABLE-EDITS | 5 edits rebuild the two test drafts byte for byte and add the .gitattributes line |
| EV-NOTES-TEXT | one ASCII paragraph, no dash as punctuation, items 1 to 14 each with what changed and why, D5 and D6 stated, VERIFIED count equals the run |
| EV-CONTRACT-AND-SETTINGS | contract differs only in lines 85, 87 and 93; template and repository settings carry the same hooks; PreToolUse unchanged; one Stop entry |
| EV-KNOWLEDGE | base copy clean; 11 new lines on the payload copy, all expected: 8 init claims to re-quote, 2 claims to re-read and ack, the new notes uncovered |
| EV-AWBP-SUITES | 119 suites on each copy; every difference explained (below) |
| EV-EVALS | run-evals 13/13, model routing 10/10, runtime controls 5/5, security hooks 225/225 (base 133/133), portability 42/42 on both copies |
| EV-SECURITY-HOOKS-D6 | the D6 cases pass; 25 probes written for this candidate: 7 denies (only default branch force pushes and deletions), 11 asks, 7 allows, all 18 denies and asks logged |
| EV-DOCTOR | passed on both copies, same status apart from the knowledge layer; reads release 0.7.4 |
| EV-INIT-PARITY | init, repo_setup.py and the eg_repo_setup tool give the same plan on 5 fixtures in 8 variants; init applied writes exactly the plan |
| EV-SECRET-HYGIENE | exit 0 on the payload copy with the allowlist; exactly the 17 entries without it |
| EV-NO-MACHINE-PATHS | no machine path in the package; test_org_machine_agnostic 25 of 25 on the live repository |

Security hooks eval: 13 base case ids are renamed by design, each passing under its new id with the same command or setup. The 9 refusals of rm -rf, git reset --hard, git clean and Remove-Item now ask, a plain push to main now asks, and init installs hooks by default. The two force push cases on main stay refusals under new names.

The shipped 0.7.3 command hook answered 14 of the 25 probes differently. For example it allowed deleting main and allowed curl piped to bash, and it refused git reset --hard outright.

Suite differences, each explained:

1. test_bundle, test_service and test_repo_setup skip on the payload copy only, because its knowledge check lists the expected after promotion lines and no bundle can be built. They run again once the 8 claims are re-quoted.
2. test_org_mcp_knowledge_drift fails one check on the payload copy only, and that check lists exactly the expected broken init claims. It clears with the same re-quote.
3. test_org_platform_wslpath failed one WSL isolation check on the base copy in the battery. The same check failed once in a re-run of the payload copy, and both copies passed their other re-runs. Flaky, not the payload (the base copy does not hold it).
4. test_org_machine_agnostic is red on both copies with the same counts: a copy has no .git, so ignored local files are scanned. The live repository passes it.

One finding on the non-Stable edits: the unedited test_org_platform_hooks and test_org_platform_hook_failclosed fail on the payload copy (1 and 4 checks), because their block example is git reset --hard, which the new hook asks about. So those edits must land with the promotion.

The hosted service path was not rerun: a bundle is refused while the knowledge check has problems. P4b proved the hosted tool plans as the stdio tool; the stdio tool runs the same handler and was compared here.

The notes file on the payload copy was replaced once after the suite battery, when the VERIFIED sentence got this run's numbers; the knowledge check and doctor were run again on it, and no suite reads the real notes text.

## Dry run

powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-04-stable-0-7-4 (no -Approve), run on the live repository after the final evals: exit 3, a preview with approved false. All 19 targets validated: every payload hash matches the promotion manifest, every before hash matches the live file, and the 8 new files do not exist yet. The stable manifest hash matches, and the eval gate passes (13 passed, 0 failed, minimum 13). The release gate was not run: it runs at -Approve or with -CheckReleaseGate, and it needs a committed tree. git status was the same before and after the dry run. The preview is saved as evidence/dry-run-preview.json.

## After promotion

1. Apply promotion/nonstable-edits.json (two hook tests and the .gitattributes line).
2. Re-quote the 8 claims that quote functions tools/init.ps1 no longer has (tool-bootstrap-init 7, tool-agentic-dispatcher 1) to awbp/repo_setup.py, and re-read and ack rule-eg-model-mapping-changes-gated and tool-promote-and-rollback.
3. Cover the 0.7.4 notes with a card or an exclusion, and cover the sources page as Knowledge/AUTHORING.md asks (the knowledge check does not list Setup pages today).
4. Rebuild the knowledge index, then write the cards of the synthesis tables.
5. Commit the awbp files the payload depends on before approving (listed in proposed-changes.md).
