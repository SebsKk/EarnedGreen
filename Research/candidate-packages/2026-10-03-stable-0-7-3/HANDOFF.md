# Handoff: release 0.7.3 candidate

## What changes (21 Stable files, through the payload)

The keep review batch drafted in
`workstreams/2026-09-27-agent-knowledge-layer/artifacts/keep-review/stable-drafts/` (DRAFTS.md), byte
for byte, plus the manifest built by `promotion/build_payload.py` (release 0.7.3, release_notes gains
0.7.3). Added at the candidate step: `Setup/quickstart.md` line 43 (Context Pack on request only), and
`Setup/earned-green.md` moved from the companion list into the payload (Setup/ is Stable). The release
notes draft gained the quickstart and earned-green sentences, a VERIFIED sentence and the test edits in
AFTER PROMOTION. Full list: proposed-changes.md.

## Status (2026-10-03, builder)

- 12 of 12 blocking checks pass (evidence/promotion-evals.json); promotion/manifest.json is
  awaiting-approval with minimum_passed 12.
- Dry run on the live repository: see "Dry run" below.
- The release gate runs during -Approve and needs a committed tree: commit first, then approve.
- If any target or the stable manifest changes before approval, the hashes refuse: rebuild with
  build_payload.py and build_manifest.py and rerun the evals.

## Approve (owner only)

    powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-03-stable-0-7-3 -Approve -ApprovedBy "<owner>"

## After promotion (lead, in this order)

1. Apply the non-Stable test edits: the 8 exact old/new pairs in `promotion/nonstable-edits.json`, in
   order, to `awbp/tests/test_owner_router_signals.py`, `awbp/tests/test_owner_security_slot.py` and
   `awbp/tests/test_org_evidence_command.py` (each old text occurs once at the point it applies; the
   result equals the drafts byte for byte). The first two fail on the new Stable without them (5 and 12
   checks on the payload copy).
2. Re-quote, then re-audit, the 25 claims whose quote is no longer at its source
   (`evidence/knowledge-check-diff.json`, broken_quotes_to_requote): definition-vacuity-gate [2],
   lesson-check-author-without-your-reasoning [9], lesson-check-must-be-seen-red [17, 18, 19],
   procedure-earned-green-startup [6], rule-analyze-change-impact [0], rule-classify-open-or-closed-world
   [0], rule-eg-loop-exit-codes [0, 1], rule-hardcoded-constants-traceable [1], rule-keep-a-workstream-log
   [0], rule-keep-state-resumable [0, 3], rule-load-only-routed-context [0, 2], rule-orient-proportionally
   [0], rule-persist-signal-not-transcripts [0], rule-prove-every-ledger-requirement [25],
   rule-test-inputs-beyond-discovery [0], tool-awbp-check [6, 7, 8], tool-route-context-pack [0],
   tool-agentic-dispatcher [1] (the quickstart line 43).
3. Re-read and ack the 217 section-changed claims in 56 cards (`python -B awbp/awbp.py knowledge ack
   <card>`; the cards are listed in section_changed_cards).
4. In a card round, rewrite the three protected cards whose claim itself changes:
   rule-load-only-routed-context, tool-route-context-pack, procedure-earned-green-startup.
5. Write a card covering `Core/knowledge-modules/keep-review.md` (its 7 sections are uncovered; the keep
   review procedure card waits for this page), and cover `Runtime/stable/release-notes/0.7.3.md` with a
   card or an exclusion.
6. Rebuild: `python -B awbp/knowledge.py build`, then `python -B awbp/knowledge.py install-skill`.
7. Then `awbp knowledge check` should be clean again and test_bundle and test_service return to PASS.
8. The owner copies `Claude/commands/keep-review.md` into `.claude/commands/` to use it as
   /keep-review (promotion never writes there). Repositories with the old pointer block rerun
   `tools/init.ps1`; the user's global pointer files are the user's to refresh.

## Dry run (2026-10-03, after the final eval run)

    powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-03-stable-0-7-3

Exit 3, a preview, approved false: all 21 targets validated (payload hashes match the manifest, every
before hash matches the live file, the 3 new files do not exist yet), stable manifest hash matches, the
eval gate (12 passed, 0 failed, minimum 12) passes. The release gate was not run (it runs at -Approve or
with -CheckReleaseGate). The preview is saved as evidence/dry-run-preview.json. git status was the same
before and after the dry run.
