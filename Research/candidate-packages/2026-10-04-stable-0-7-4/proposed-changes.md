# Proposed changes: 2026-10-04-stable-0-7-4 (release 0.7.4)

> **Nothing here has been applied.** No live Stable file was edited. Promotion is the owner's step:
> `tools/promote-candidate.ps1 -Candidate 2026-10-04-stable-0-7-4 -Approve -ApprovedBy <owner>`.

The review and security plan's Stable batch, candidates A and B in one release: the checked sources page
and notes for the cards that follow, owner decisions D5 and D6, the safety hooks rebuilt under D6,
repository setup through one planner, and the secret hygiene eval on the one pattern list. No new
measurement, no correctness claim. Every Stable file is the draft in
`workstreams/2026-10-03-review-and-security/stable-drafts/` byte for byte, except the manifest (built by
`promotion/build_payload.py`), the notes (the drafted notes widened to the batch, `promotion/make_notes.py`)
and the allowlist (`promotion/secret-allowlist.json`).

## Files (19)

| Target | Change |
|---|---|
| `Setup/review-and-security-sources.md` (new) | 72 checked outside facts the planned cards will quote |
| `Runtime/stable/release-notes/0.7.4.md` (new) | Items (1) to (14), NOT CLAIMED, VERIFIED, AFTER PROMOTION |
| `Runtime/stable/manifest.json` | release 0.7.4, promoted_at, promoted_by; release_notes gains 0.7.4 first |
| `Claude/hooks/block-dangerous-command.ps1` | Deny only a force push to or deletion of the default branch; ask about borderline commands; allow the rest; fail open on its own errors |
| `Claude/hooks/eg-hook-lib.ps1` (new) | Shared helpers: project dir, hook settings, awbp task state, git queries, local event log |
| `Claude/hooks/protect-files.ps1` | Existing tests frozen only during a live awbp task; NotebookEdit path fix |
| `Claude/hooks/stop-checks.ps1`, `stop-checks.cmd` (new) | The Stop hook: one nudge on fast checks when code changed |
| `Claude/hooks/protect-files.cmd`, `block-dangerous-command.cmd` | Set `EG_HOOK_VIA=cmd` (an ask becomes a refusal with a reason there) |
| `Claude/templates/settings.json`, `.claude/settings.json` | Stop entry (timeout 60); notes updated; PreToolUse unchanged |
| `Claude/templates/pre-push` (new) | Git pre-push hook: secret scan stops, test integrity warns, `EG_SKIP_CHECKS` logged skip |
| `Claude/templates/earned-green-hooks.json` (new) | Example of the per repository hook settings |
| `tools/init.ps1` | Thin wrapper over `awbp/repo_setup.py`; hooks on by default, `-NoHooks`, `-NoCI`, `-PlanJson` |
| `Claude/OPERATING_CONTRACT.md` | Line 85 and the Stop paragraph describe the shipped hooks |
| `Evals/test-security-hooks.ps1` | 225 cases, the D6 cases included |
| `Evals/tools/check-secret-hygiene.ps1` | Reads `awbp/secret-patterns.json`; entropy rule; allowlist; masked fingerprints |
| `Evals/tools/secret-allowlist.json` (new) | The 17 findings on this checkout, each with its reason |

Five drafts are LF where the live file is CRLF (`.claude/settings.json`, the two rewritten `.ps1` hooks,
`Claude/templates/settings.json`, `Evals/tools/check-secret-hygiene.ps1`). They ship as drafted:
`.gitattributes` marks `*.ps1` and `*.json` text, so the committed bytes do not depend on it.

## Non-Stable edits for the lead (after promotion, same batch)

Exact old and new text in `promotion/nonstable-edits.json` (5 edits, checked by EV-NONSTABLE-EDITS):
`awbp/tests/test_org_platform_hooks.py` and `awbp/tests/test_org_platform_hook_failclosed.py` (their block
example moves from `git reset --hard`, now an ask, to a force push of the default branch; unedited they
fail on the new hooks, 1 and 4 checks), and one `.gitattributes` line keeping `Claude/templates/pre-push`
LF. `.gitattributes` is not a Stable path, so it is not in the payload.

## Depends on files outside Stable

The payload calls code that lives outside Stable and is untracked or modified in the working tree today:
`awbp/repo_setup.py` (init), `awbp/secret_scan.py`, `awbp/secret-patterns.json` and `awbp/test_integrity.py`
(pre-push hook, secret hygiene eval), `awbp/ci_templates.py` and `awbp/templates/` (init's CI templates), and
the P4b edits to `awbp/mcp_server.py`, `awbp/eg_service.py` and `awbp/knowledge.py`. They must be committed
before `-Approve` (the release gate needs a committed tree anyway).

## Not in this release

See rejected-claims.json: the `.gitattributes` line (non-Stable edit), the hosted regression rerun (needs
a clean knowledge check), the evidence page pointer (owner's choice), the bypassPermissions wording
(unverified).
