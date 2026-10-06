# Proposed changes: 2026-10-05-stable-0-7-5 (release 0.7.5)

> **Nothing here has been applied.** No live Stable file was edited. Promotion is the owner's step:
> `tools/promote-candidate.ps1 -Candidate 2026-10-05-stable-0-7-5 -Approve -ApprovedBy <owner>`.

The follow up batch of the review and security plan (PLAN.md change log, 2026-10-04 and 2026-10-05, "next Stable
release"): the G3 and G11 checks in the pre-push hook, warn only (closing GPT RQ-001 G-001-12), two init options and
the setup manifest help, three text corrections, and the secret hygiene twin that reads value_check. No new
measurement, no correctness claim. Seven drafts were written for this package (`promotion/drafts/`, each from the live
file with the smallest edit its item needs); the secret hygiene script is the workstream draft byte for byte.

## Files (10)

| Target | Change |
|---|---|
| `Claude/templates/pre-push` | v2: after the secret scan and test integrity, runs `awbp/client_identifiers.py --mode warn` and `awbp/dependency_names.py` on each pushed range; findings, NOT CHECKED and errors are printed and logged, the push goes on; only the secret scan stops a push |
| `Evals/test-security-hooks.ps1` | Marker v2; stand ins for the two new scripts; 3 new cases (client identifiers warn, dependency names warn, a check error fails open) |
| `tools/init.ps1` | `-ProjectDir` and `-SharedHooks` pass through to `--project-dir` and `--shared-hooks`; refused with `-Global` (and `-SharedHooks` with `-NoHooks`); help: the setup manifest paragraph, two sentences it made wrong corrected, the shared hooks folder, the project folder |
| `Setup/review-and-security-sources.md` | Line 3: "Draft for Stable candidate A ... Not promoted" becomes "Promoted in release 0.7.4" |
| `Core/knowledge-modules/security-boundaries.md` | Line 7: "Hooks must fail closed" becomes owner rule D6 (fail open on their own errors except where a hook guards secrets) |
| `Evals/tools/check-secret-hygiene.ps1` | The workstream draft: applies value_check (length, classes, entropy, ignore_value) like secret_scan.py (F-080) |
| `Core/runtime.md` | Completion line keeps its sentence and adds the review command (brief, record bound to the diff hash, check warns only, O5) |
| `Claude/OPERATING_CONTRACT.md` | The review panel line points at the review command and its four shipped lenses |
| `Runtime/stable/release-notes/0.7.5.md` (new) | Items (1) to (7), NOT CLAIMED, VERIFIED, AFTER PROMOTION |
| `Runtime/stable/manifest.json` | release 0.7.5, promoted_at, promoted_by; release_notes gains 0.7.5 first |

## Outside Stable (for the lead, after promotion)

`promotion/nonstable-edits.json`: create `awbp/tests/test_pre_push_hook.py`, the test G-001-12 asks for (the hook
repo_setup installs, run by git on real pushes; fails on 0.7.4, passes on 0.7.5).
