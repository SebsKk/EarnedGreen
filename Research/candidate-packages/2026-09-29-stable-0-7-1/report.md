# Stable 0.7.1: candidate report

Candidate 2026-09-29-stable-0-7-1, release 0.7.1, status **awaiting-approval**. No live Stable file was edited; promotion is the owner's step (tools/promote-candidate.ps1 -Candidate 2026-09-29-stable-0-7-1 -Approve -ApprovedBy <owner>). Built by B4 on the owner decisions of 2026-09-29.

## What it does

Clarifications and one relocation; no new Stable mechanism; no correctness lift claimed.

| Decision | Change | Payload file(s) |
|---|---|---|
| 1 Release notes out of the manifest | Each release_X_Y_Z_delta string moves verbatim to its own file; the manifest names them in one release_notes map (0.7.1 included). Every other key byte-identical, notes included. The manifest goes from 64,146 to 4,506 bytes. | Runtime/stable/manifest.json, Runtime/stable/release-notes/<version>.md (11 new) |
| 2 One definition of durable checkpoints | Runtime/adaptive-modes.json now says what the code does: durable-checkpoints and session-handoff-state only in standard or critical (condition "multi-session AND mode rank >= standard", stated as spec-synthesis's is); a lite route gets neither, and Core rule 8 governs resumable state in every task. The clarity axis states spec-synthesis's lite exclusion the same way. No code change; the router catalog and Core already agree. | Runtime/adaptive-modes.json |
| 3 Clarification (j) of 0.7.0 item (9.12) | The no-text --state-lives-in writes only state.json, also refreshes last_activity in task.lock, and answers only for a live task (finished or abandoned: exit 2, unchanged). | Runtime/stable/release-notes/0.7.1.md |

Code support, not Stable: awbp/knowledge.py coverage_units reads the notes from the release_notes map when present, from the old keys otherwise. Test first: awbp/tests/test_knowledge.py test_coverage_reads_release_notes (3 checks red before, 99 of 99 after; test_org_knowledge_round.py 220 of 220).

## Evidence (12 of 12 blocking checks pass)

Two scratch copies of the whole repository without .git and the sealed and graded sets (4,291 files, taken at the same moment); the payload applied to one. Every child process sandboxed (home, TEMP, LOCALAPPDATA, APPDATA, anchor folder in scratch).

| Check | Result |
|---|---|
| EV-PAYLOAD-FILES | 13 files, exactly the targets; before hash null for the 11 new notes files; CRLF, no BOM; none under a forbidden prefix |
| EV-NOTES-VERBATIM | 10 of 10 paragraphs byte-identical to the live delta strings (UTF-8, including the non-ASCII characters of 0.6.1 to 0.6.3) |
| EV-MANIFEST-SHAPE | no delta key; map of 11 versions, each an existing file; only release, promoted_at, promoted_by changed; 4,506 bytes |
| EV-MODES-WORDING | parses; exactly five fields changed; lite exclusion stated in all of them |
| EV-ROUTER-CONTINUITY | multi-session lite: neither; standard and critical: both; forced lite: no spec-synthesis |
| EV-J-FACTS | every fact in the code; test_org_state_lives_in_live.py 15 passed, 0 failed; probe of live, gate PASS, task --finish, abandoned: all hold |
| EV-NOTES-TEXT | ASCII, one paragraph, owner's headline, what and why per item, NOT CLAIMED, no machine path; its numbers equal the run |
| EV-COVERAGE-CODE | old layout: 10 manifest keys; new layout: 11 notes files |
| EV-KNOWLEDGE | runs on both copies; 228 claims in 94 cards to re-point; 11 notes files uncovered |
| EV-AWBP-SUITES | 95 of 102 green on both copies, 4,200 checks passed and 9 failed on both, identical per suite; the 7 red suites are other agents' work in progress (evidence command, installable CLI, gate messages, MCP parity for awbp evidence, bytecode), red on the base copy too |
| EV-EVALS | 12/12, 10/10, 5/5, 120/120, 42/42 on both |
| EV-DOCTOR | same on both except knowledge-layer; payload stable-manifest release=0.7.1 |

Seen failing first (evidence/new-case-mutations.json): 53 of 53 as expected, 13 controls PASS and 40 wrong payloads, notes, code copies or batteries FAIL, at least one for each of the 12 cases. The (j) code mutation (the live-task refusal removed) is caught by the named test and the probe, not only by the static facts.

## After promotion (the lead)

- 228 card claims in 94 cards cite a removed manifest key; re-point them to Runtime/stable/release-notes/<version>.md > Release <version> and ack (evidence/knowledge-repoint.json).
- 9 of those cards record a measured result and cite no other manifest key: the rule in awbp/knowledge.py that such a card cites Runtime/stable/manifest.json must first accept the notes files.
- Cover the 11 notes files; knowledge build.

## Not claimed

Any correctness lift. The abandoned case of (j) is shown by the code and the probe, not by the named test (it strips AWBP_TASK_IDLE_HOURS).
