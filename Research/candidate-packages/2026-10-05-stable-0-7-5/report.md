# Stable 0.7.5: candidate report

Candidate 2026-10-05-stable-0-7-5, release 0.7.5, status awaiting-approval. No live Stable file was edited. Promotion is the owner's step: tools/promote-candidate.ps1 -Candidate 2026-10-05-stable-0-7-5 -Approve -ApprovedBy <owner>.

## What it does

The pre-push hook that setup installs now runs the client identifier (G3) and dependency name (G11) checks, warn only under owner rule D6, closing GPT finding G-001-12. Init gains -ProjectDir and -SharedHooks and the setup manifest help. The sources page header, the Core hook line (now D6), Core Completion and the contract's review panel line (now awbp/review.py) are corrected, and the secret hygiene eval reads value_check (F-080). Nothing was measured; no correctness gain is claimed.

| Item | Payload files |
|---|---|
| 1 Pre-push G3 (--mode warn) and G11, findings and errors warn, push goes on; only the secret scan stops | Claude/templates/pre-push, Evals/test-security-hooks.ps1 |
| 2 Init options and setup manifest help | tools/init.ps1 |
| 3 Sources header | Setup/review-and-security-sources.md |
| 4 Core hook line to D6 | Core/knowledge-modules/security-boundaries.md |
| 5 Secret hygiene reads value_check | Evals/tools/check-secret-hygiene.ps1 |
| 6 Review command in Core and the contract | Core/runtime.md, Claude/OPERATING_CONTRACT.md |
| 7 Release fields and notes | Runtime/stable/manifest.json, Runtime/stable/release-notes/0.7.5.md |

Outside Stable: create awbp/tests/test_pre_push_hook.py (promotion/nonstable-edits.json).

## Evidence (13 of 13 blocking checks pass; evidence/promotion-evals.json)

EV-PAYLOAD-FILES, EV-MANIFEST-SHAPE, EV-NONSTABLE-EDITS, EV-NOTES-TEXT, EV-TEXT-EDITS, EV-KNOWLEDGE (1 broken claim expected, 18 section-changed claims in 13 cards), EV-AWBP-SUITES (base 122/123, payload 123/124, new suite 14/14), EV-EVALS (security hooks 228/228, base 225/225), EV-DOCTOR, EV-PRE-PUSH-HOOK (14/14 on 0.7.5, fails on 0.7.4, 5 of 5 mutants caught), EV-INIT-PARITY (7 fixtures, 12 variants), EV-SECRET-HYGIENE (240 = secret_scan.py's 240; 0.7.4 script 448), EV-NO-MACHINE-PATHS. Zero provider calls.

## Before approval

The payload depends on uncommitted work (client_identifiers.py, dependency_names.py, popular-packages.json, review.py, review-lenses/, the repo_setup.py options, the secret pattern changes), so that work is committed first, after the outside review (RQ-001, RQ-002) closes.

## After promotion

Re-quote rule-enforce-hard-boundaries-mechanically claim 1 and rewrite its summary and do[1] to D6; re-read and ack 18 claims in 13 cards (evidence/knowledge-check-diff.json); give the new notes a card or an exclusion; correct the pre-push wording in rule-no-client-identifiers-in-code, the client_identifiers.py docstring, tool-secret-scan and rule-enforce-hard-boundaries-mechanically do[4].

## Not claimed

Any correctness, security or quality lift; that G3 or G11 catch everything; that the secret hygiene eval is clean on this tree; that anyone has run a review through awbp/review.py on a real change.
