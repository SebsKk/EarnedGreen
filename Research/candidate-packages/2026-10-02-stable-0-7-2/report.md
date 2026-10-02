# Stable 0.7.2: candidate report

Candidate 2026-10-02-stable-0-7-2, release 0.7.2, status **awaiting-approval**. No live Stable file was edited; promotion is the owner's step: `tools/promote-candidate.ps1 -Candidate 2026-10-02-stable-0-7-2 -Approve -ApprovedBy <owner>`.

## What it does

One wording correction and one sourced practice, both approved by the owner on 2026-10-02. No code change, no new Stable mechanism, no correctness lift claimed.

| Item | Change | Payload file |
|---|---|---|
| 1 Gate PASS wording | Release 0.7.1 item (3) said a gate PASS finishes a task. The code counts a PASS only on a change the gate measured as not empty, so a lite task (no snapshot) is never finished by its PASS; `task --finish` ends it. The 0.7.2 notes correct this; 0.7.1.md is history and stays. | Runtime/stable/release-notes/0.7.2.md (new) |
| 2 START-HERE step 2 | The same correction in the file a new agent reads first. | START-HERE.md |
| 3 Living step plan | A new section in the session handoff module for work that spans many sessions or agents. It states what Anthropic's engineering post on long-running agents (26 Nov 2025, title and link in the notes) recommends, and, kept apart, what one observed multi week run added and where it drifted. Every quote under 15 words, rechecked against the live page. The post reports no measured result. | Core/knowledge-modules/session-handoff.md |
| 4 Decision records | Each decision with an id, who made it and when, and what would reopen it; a rejected idea stays with its reason. | Core/policies/workstream-logging.md |
| 5 Source registry | The post was already registered; its entry is updated in place (checked date, topics, a note). No duplicate. | Research/sources/registry.json |
| Release fields | release 0.7.2; release_notes gains 0.7.2. | Runtime/stable/manifest.json |

Outside Stable, for the lead after promotion: the `awbp/awbp.py` `_answer_for_live_task` docstring and the README paragraph on one task per working copy (exact text in promotion/nonstable-edits.json).

## Evidence (14 of 14 blocking checks pass)

Two scratch copies of the whole repository without .git and the sealed and graded sets, taken at the same moment; the payload applied to one. Every child process sandboxed. Zero provider calls.

| Check | Result |
|---|---|
| EV-PAYLOAD-FILES | 6 files, exactly the targets; the only new file is the 0.7.2 notes; line endings as the live files; applied byte for byte |
| EV-MANIFEST-SHAPE | only the release fields and release_notes change; the 11 older notes files byte identical |
| EV-START-HERE-WORDING | one block changes; the new text passes a check of what the code does, the old text fails it |
| EV-NOTES-CORRECTION | item (1) passes the same check and names the code and both tests; 0.7.1 item (3) fails it |
| EV-NONSTABLE-PROPOSALS | the two lead edits: old text found once and fails, new text passes |
| EV-CODE-FACTS | every code fact the correction relies on holds on the payload copy |
| EV-NAMED-TESTS | test_org_cli_finish 21 of 21, test_org_harness_gate_change 20 of 20 |
| EV-LITE-PROBE | a real lite task: gate PASS, task stays live, a second task refused, `task --finish` ends it |
| EV-NOTES-TEXT | ASCII, one paragraph, no dash as punctuation, items (1) to (5) each with what changed and why, NOT CLAIMED |
| EV-STEP-PLAN | the module gains only the new section; four quotes, each under 15 words and present; the policy gains one bullet; the registry changes one line; both router catalogs still name the module |
| EV-KNOWLEDGE | only expected lines: 38 claims in 14 cards to re-read and ack, the new notes and section to cover, the index to rebuild |
| EV-AWBP-SUITES | 109 of 111 suites green on both copies, every other suite identical; two suites skip on the payload copy only until the after-promotion acks |
| EV-EVALS | run-evals 12/12, model routing 10/10, runtime controls 5/5, security hooks 120/120, platform portability 42/42 on both copies |
| EV-DOCTOR | same status on both copies; stable manifest reads release 0.7.2 |

Red on both copies, not from this release: test_org_machine_agnostic (git-ignored local files such as the session context pack are scanned in a copy without .git; the live repository passes 25 of 25) and test_org_platform_hook_failclosed (a hook path inside the copies; the live repository passes).

## After promotion

1. Re-read and ack the 38 claims in 14 cards (evidence/knowledge-check-diff.json).
2. Write the card for the Living step plan section from that section and the notes, through an independent re-audit.
3. Cover the 0.7.2 notes, rebuild the knowledge index, apply the two non-Stable edits.
