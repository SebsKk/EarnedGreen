# Proposed changes: 2026-10-02-stable-0-7-2 (release 0.7.2)

> **Nothing here has been applied.** No live Stable file was edited. Promotion is the owner's step:
> `tools/promote-candidate.ps1 -Candidate 2026-10-02-stable-0-7-2 -Approve -ApprovedBy <owner>`.

One wording correction and one sourced practice (owner approved on 2026-10-02). No code change, no new Stable mechanism, no correctness lift claimed.

## Files (6)

| Target | Change |
|---|---|
| `START-HERE.md` | Step 2, the list of when a task stops being live: the gate PASS bullet now says the gate must have measured the change as not empty, and that with no snapshot (every lite task, or a snapshot skipped over its size cap) the PASS never ends the task; `task --finish` does. Nothing else changes. |
| `Runtime/stable/release-notes/0.7.2.md` (new) | (1) corrects 0.7.1 item (3) the same way, naming the code and tests; (2) records the START-HERE fix and names the non-Stable texts. NOT CLAIMED; VERIFIED; AFTER PROMOTION. ASCII. |
| `Core/knowledge-modules/session-handoff.md` | Gains the section Living step plan: what Anthropic's engineering post "Effective harnesses for long-running agents" (26 Nov 2025) recommends for work across many sessions, and, kept apart, what one observed multi week run added and where it drifted. Every quote under 15 words, rechecked against the live page; the post reports no measured result. Nothing else changes. |
| `Core/policies/workstream-logging.md` | One bullet: each decision with an id, who made it and when, and what would reopen it; a reversed or rejected idea stays with its reason. Nothing else changes. |
| `Research/sources/registry.json` | The post's existing entry (claude-v1-anthropic-com-engineering-effective-harnesses-for-long-running-agents) is updated in place: checked on 2026-10-02, three topics and a note naming the section it backs. No new entry. Every other line unchanged. |
| `Runtime/stable/manifest.json` | release 0.7.2, promoted_at and promoted_by; `release_notes` gains 0.7.2 first. Every other key unchanged. |

`Runtime/stable/release-notes/0.7.1.md` is history and is not rewritten.

## Not in this release

`Runtime/adaptive-modes.json` (PLAN.md line 126): already corrected by 0.7.1. The live file is the
0.7.1 payload byte for byte; both continuity conditions read `multi-session AND mode rank >= standard`,
and `awbp/adaptive_router.py` `route` adds the two capabilities only when `MODE_RANK[mode] >= 1`
(standard or critical). See rejected-claims.json.

## Non-Stable edits for the lead

Exact old and new text in `promotion/nonstable-edits.json` (checked by EV-NONSTABLE-PROPOSALS):
the `awbp/awbp.py` `_answer_for_live_task` docstring and the `README.md` paragraph on one task per
working copy.

## How the payload is built

`promotion/build_payload.py` (refuses unless the live manifest re-serialises to its own bytes, the
live release is 0.7.1 and its release_notes map starts with 0.7.1; the START-HERE anchor must match
exactly once); `promotion/build_manifest.py` (before hash null for the new notes file).
