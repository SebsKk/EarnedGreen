# Handoff: release 0.7.2 candidate

## What changes (3 Stable files, through the payload)

- START-HERE.md step 2: the gate PASS bullet now says the gate must have measured the change as not
  empty; with no snapshot (every lite task, or a snapshot skipped over its size cap) the PASS never
  ends the task, task --finish does.
- Runtime/stable/release-notes/0.7.2.md (new): corrects 0.7.1 item (3); records the START-HERE fix.
- Runtime/stable/manifest.json: release 0.7.2; release_notes gains 0.7.2.

Not included: Runtime/adaptive-modes.json is already correct since 0.7.1 (rejected-claims.json).

## Non-Stable edits for the lead

Exact old and new text in promotion/nonstable-edits.json: the awbp/awbp.py _answer_for_live_task
docstring and the README.md paragraph on one task per working copy.

## Status (2026-10-02, lead)

- Scope grew by owner approval: items (3) to (5), the Living step plan section, the decision record bullet and the
  registry entry update (the step plan addition was blocked for the builder by the safety classifier; the owner
  then confirmed the lead adds it directly).
- 14 of 14 blocking checks pass (evidence/promotion-evals.json); report.md and report.pdf written by the lead.
- Dry run on the live repository: exit 3, preview, every hash valid.
- The release gate runs during -Approve and needs a committed tree: commit first, then approve.

## Approve (owner only)

    powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-02-stable-0-7-2 -Approve -ApprovedBy "<owner>"

## Dry runs

- Live repository, no flags: refused, "Candidate is incomplete: report.md, report.pdf".
- Scratch copy with placeholder report files: exit 3 (preview), all three hashes valid.
- With -CheckReleaseGate: not reached (the same refusal comes first).

## After promotion

Re-read and ack 20 claims in 10 cards (evidence/knowledge-check-diff.json); cover the 0.7.2 notes;
knowledge build; apply the non-Stable edits.
