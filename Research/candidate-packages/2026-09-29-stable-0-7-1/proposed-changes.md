# Proposed changes: 2026-09-29-stable-0-7-1 (release 0.7.1)

> **Nothing here has been applied.** No live Stable file was edited. Promotion is the owner's step:
> `tools/promote-candidate.ps1 -Candidate 2026-09-29-stable-0-7-1 -Approve -ApprovedBy <owner>`.

Owner decisions of 2026-09-29, all three in this one release. Clarifications and one relocation; no
new Stable mechanism; no correctness lift claimed.

## Files (13)

| Target | Change | Decision |
|---|---|---|
| `Runtime/stable/manifest.json` | release 0.7.1, promoted_at/by; the ten `release_X_Y_Z_delta` keys replaced by one `release_notes` map (version to file, newest first, 0.7.1 included) at the first delta's place. Every other key byte-identical, `notes` included. 64,146 to 4,506 bytes. | 1 |
| `Runtime/stable/release-notes/<version>.md` (0.6.1 to 0.7.0, 10 new files) | `# Release <version>`, a blank line, the old delta string as one paragraph, byte for byte; CRLF. | 1 |
| `Runtime/stable/release-notes/0.7.1.md` (new) | This release's notes: (1) the relocation, (2) one definition of durable checkpoints, (3) clarification (j) of 0.7.0 item (9.12); NOT CLAIMED; VERIFIED; AFTER PROMOTION. ASCII. | 1, 2, 3 |
| `Runtime/adaptive-modes.json` | Five strings: the continuity and clarity axis descriptions, the durable-checkpoints and session-handoff-state conditions (`multi-session AND mode rank >= standard`, as spec-synthesis's), the session-boundary action. They now say what the code does: standard or critical only; lite gets neither and Core rule 8 governs resumable state in every task. | 2 |

Unchanged on purpose: `Router/catalog/adaptive-modules.json` (its session-handoff module already has
minimum_mode standard) and Core (rule 8 already applies to every task). No awbp code change for (2).

## Code support (not Stable, already in the working tree)

`awbp/knowledge.py` `coverage_units` reads the release notes from the `release_notes` map when present
(each notes file is a unit under its `Release <version>` heading; a named file that is missing is
reported), and from the old manifest keys otherwise. Test first: `awbp/tests/test_knowledge.py`
`test_coverage_reads_release_notes` (both layouts; 3 checks red before the change, 99 of 99 after).

## After promotion (the lead)

- Re-point 228 card claims in 94 cards from `Runtime/stable/manifest.json > release_X_Y_Z_delta` to
  `Runtime/stable/release-notes/<version>.md > Release <version>`, and ack.
- 9 of those cards have a measured evidence strength and cite no other manifest key: the rule in
  `awbp/knowledge.py` that such a card cites `Runtime/stable/manifest.json` must first accept the notes
  files, or they fail check after re-pointing.
- Cover the 11 notes files with cards or exclusions; `knowledge build`.

## How the payload is built

`promotion/build_payload.py` (refuses unless the live manifest re-serialises to its own bytes, the live
release is 0.7.0 and the delta keys are exactly 0.7.0 to 0.6.1; each adaptive-modes anchor must match
once and the result must parse); `promotion/build_manifest.py` (before hash null for the new files).
