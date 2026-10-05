# Card writer W1: log (2026-10-04)

Scope: after the Stable 0.7.4 promotion, fix the init cards, re-read two drifted cards, write six new candidate cards and apply the synthesis changes to seven existing cards. Only the files listed below were edited. No git (one read-only `git ls-files .claude` in the checkout to confirm a path is tracked, C13), no paid calls, no agents, no build.

Read first: Knowledge/AUTHORING.md (whole), artifacts/synthesis.md (card tables, G1 to G7, T1), Runtime/stable/release-notes/0.7.4.md, Setup/review-and-security-sources.md, PLAN.md (what was built), and the code: awbp/repo_setup.py, tools/init.ps1, tools/agentic.ps1, awbp/secret_scan.py, awbp/test_integrity.py, awbp/red_on_base.py, awbp/ci_templates.py, awbp/templates/ci/eg-required.yml and eg-ci.yml, awbp/mcp_server.py k_repo_setup, the secret scan and new_tests_red parts of awbp/pre_submit_gate.py.

## Result

`python -B awbp/awbp.py knowledge check`: no broken, drift or coverage line; only the 49 generated lines (build not run, as briefed). The 0.7.4 coverage line (`uncovered: Runtime/stable/release-notes/0.7.4.md > Release 0.7.4`) is gone: tool-repo-setup and others quote that heading.

## New cards (status candidate, strength candidate, retire_when set, last_review 2026-10-04)

| card | proposed strength | quotes |
|---|---|---|
| tool-repo-setup | mechanism | 0.7.4 notes (D5, hosted tool, 5 fixtures in 8 variants), awbp/repo_setup.py (apply, _entry, plan, TEMPLATE_NEEDS, _pre_push, main), awbp/mcp_server.py k_repo_setup |
| tool-secret-scan | mechanism | awbp/secret_scan.py (PATTERNS_FILE, main, ALLOWLIST, load_allowlist, REPO_CONFIG, find_personal_data, secret_fingerprint), 0.7.4 notes (pre-push items) |
| tool-test-integrity | mechanism | awbp/test_integrity.py (RULES, NEVER_APPROVABLE, DEFAULT_APPROVAL_LABELS, CONFIG_FILE, build_parser, main), 0.7.4 notes, sources page SRC-14 |
| tool-red-on-base | mechanism | awbp/red_on_base.py (_verdict, bug_fix_reason, BUG_LABELS, build_parser, run), pre_submit_gate NEW_TEST_MAX_FILES and NEW_TEST_TIMEOUT, sources page SRC-19, SRC-20 |
| tool-eg-ci-workflow | mechanism | awbp/ci_templates.py (catalogue, plan, main), sources page SRC-67, SRC-72, 0.7.4 notes (probe, O2, O3, CI default) |
| rule-merge-gate-is-server-side | mechanism | 0.7.4 notes (probe, O1, D6), sources page SRC-66, SRC-68 |

No claim quotes Research/ or workstreams/. No yml claim (a yml claim hashes the whole file and raises a WARN), so the workflow's step behaviour on tool-eg-ci-workflow is stated from reading the template and backed by ci_templates.py and the sources page.

## Changed cards (last_review 2026-10-04, acked after re-reading)

- tool-bootstrap-init: claims 2, 3, 4, 6, 10, 11, 12 (Set-ManagedBlock, Read-TextOrEmpty) replaced by quotes of awbp/repo_setup.py (merge_block, _pointer_row, apply, _entry, plan, _pre_push), the 0.7.4 notes item (10) and test_init; title, summary, applies_when, do, check, limits, evidence and the tool cli rewritten to what init does now: hooks and CI templates on by default, -NoHooks, -NoCI, -PlanJson, -InstallHooks, Python 3.11, a different settings file never overwritten, Earned Green's own content refreshed.
- tool-agentic-dispatcher: claim 8 re-pointed to test_init (-WhatIf names both files and writes neither); limits[1] now says init through the dispatcher writes init's defaults (hooks, pre-push hook, CI templates) and that the dispatcher passes only -TargetRepo and -Global; two 0.7.4 claims added.
- tool-pre-submit-gate: do[1] names secret-in-change, personal-data-in-change, secret-scan-unavailable, new-test-green-on-old-code and the warnings personal-data-shape, secret-allowlisted, secret-scan-unmeasured; six claims from _secret_scan and _new_tests_red; related + tool-secret-scan, tool-red-on-base.
- rule-protect-existing-test-files: limits[2] says the rule does not apply outside a task (tool-test-integrity covers pushes and pull requests) and that the protect-files hook refuses existing test edits during a live task; one 0.7.4 claim; related + tool-test-integrity. Size 23,780 of 24,000 characters after a second claim was dropped to fit; the synthesis item "add markers, assertion loss, test count" lives on tool-test-integrity instead, since the card has no room and that is the tool's idea.
- rule-never-weaken-checks: second check, mechanical, test_integrity.py --base exits 0; claims from RULES and SRC-15; related + tool-test-integrity.
- lesson-check-must-be-seen-red: do[3] red_on_base.py outside a harness task with the bug fix rule; three red_on_base claims; related + tool-red-on-base.
- rule-enforce-hard-boundaries-mechanically: do[4] example of the shipped mechanisms (pre-push secret scan and test integrity, eg-required CI, Stop hook) with a pointer to rule-merge-gate-is-server-side; limits[2] owner rule D6 narrows fail closed for Earned Green's own hooks; eight claims; related + rule-merge-gate-is-server-side, tool-secret-scan, tool-eg-ci-workflow.
- rule-eg-model-mapping-changes-gated (claim 3) and tool-promote-and-rollback (claim 15): re-read the manifest's promoted_by (now naming Runtime/releases/0.7.4/promotion-record.json); both claims still true; acked, last_review set.

## Not changed, and why

- tool-awbp-ingest-findings: the synthesis change is "the G7 fix as built"; G7 was not built (PLAN.md change log lists G1, G17, G2, G5, T1 to T4, T18, P4b only). Nothing to quote; no edit.
- tool-calibration-gate: G15 (lens brief calibration) was not built. No edit.

## Merges instead of duplicates

`knowledge find` on each new idea found no card with the same idea. Closest overlap: tool-repo-setup and tool-bootstrap-init describe the same planner from two entry points (init.ps1 from a clone; the Python CLI and eg_repo_setup over MCP). Kept as two cards, linked both ways; the lead may prefer to merge them. rule-never-expose-secrets is the rule; tool-secret-scan is the tool that checks it (separate ideas).

## Commands run (sandbox: HOME, USERPROFILE, TEMP, TMP, LOCALAPPDATA, APPDATA, AWBP_ANCHOR_DIR and GIT_CONFIG_GLOBAL under scratchpad/w1; throwaway repositories made by scratchpad/w1/mkrepo.sh; run from outside the checkout)

| command (as on the cards) | exit | what it did |
|---|---|---|
| init.ps1 -TargetRepo app -WhatIf | 0 | listed 21 create, 1 update; wrote nothing |
| init.ps1 -TargetRepo plain -InstallHooks (different settings.json) | 1 | refused, nothing written |
| init.ps1 -TargetRepo plain (same) | 0 | settings kept as conflict, pointer block, pre-push hook and T1 written |
| init.ps1 again | 0 | every row same apart from the conflict |
| init.ps1 -NoHooks -NoCI | 0 | AGENTS.md and CLAUDE.md only |
| init.ps1 -PlanJson | 0 | JSON plan, nothing written |
| init.ps1 -Global -WhatIf | 0 | planned the two global pointers under the private home |
| agentic.ps1 init -TargetRepo bare3 | 0 | hooks, pre-push hook, CI templates written (init's defaults) |
| agentic.ps1 init ... -NoHooks | 1 | parameter not found (dispatcher has no -NoHooks) |
| repo_setup.py --target app | 0 | same plan as init (plan ef90b42db0ab) |
| repo_setup.py --target plain --apply (edited eg-ci.yml) | 0 | edited CI file kept as conflict |
| repo_setup.py --target bare3 (edited Claude/hooks file and pre-push) | 0 | both planned as update (refreshed even when edited) |
| repo_setup.py --no-hooks --no-ci, --describe-json, --plan-json | 0 | as stated |
| awbp.py mcp, tools/call eg_repo_setup with the --describe-json description | 0 | same plan_hash as the CLI (ef90b42db0ab), 7 content pages |
| secret_scan.py --staged / --files src (planted postgres URL password) | 1 / 1 | BLOCK database-url-password, fingerprint only |
| secret_scan.py --diff main, --files, --diff main --strict, --staged --root app | 0 | clean |
| test_integrity.py --base main (skip marker, assertion removed) | 1 | FAIL new-skip-marker, assertions-removed; WARN test-file-edited |
| test_integrity.py --base main --labels test-change-approved | 0 | fails turned to warnings naming the label |
| test_integrity.py --working-tree --json, --no-merge-base | 1 / 1 | as above |
| test_integrity.py --base nosuchref | 2 | could not check |
| red_on_base.py --base main --require-red; --title "fix: add adds" (from main, --head fix); --labels bug --json; --commits; --working-tree; plain | 0 | new test red on old code; old test green (warning) |
| red_on_base.py --base main --fail-on-green | 1 | the green old test failed the run |
| ci_templates.py --list; --target app --what-if; --target ci1 --only T1; --target ci1 | 0 | as stated; second run kept every file |

## Findings for the lead

1. Defect (tool): awbp/templates/ci/eg-required.yml calls .earned-green/ci/hermes-semgrep.yml, sast_gate.py and migration_check.py unconditionally, but awbp/repo_setup.py (so init and eg_repo_setup) writes T3 only for a Python repository and T18 only with Alembic. A repository set up by init without them gets the SAST and migration steps failing and eg-required red on every pull request (read from the template; not run on GitHub). tool-eg-ci-workflow states it in limits; an issue id can be added there once opened.
2. Contradiction for an issue: Core/knowledge-modules/security-boundaries.md says hooks must fail closed; owner rule D6 (0.7.4 notes) says Earned Green's hooks fail open on their own errors except the secret scan (protect-files also still fails closed). rule-enforce-hard-boundaries-mechanically follows D6 for Earned Green's own hooks and states it in limits.
3. Release notes 0.7.4 item (12) says awbp/secret-patterns.json is "the list the gate, the pre-push hook and CI read", but the CI template runs gitleaks, not that list. Cards follow the code (gitleaks in CI).
4. The brief's "refreshes only Earned Green's own unedited content" does not match the code: a file in Claude/hooks/ and a pre-push hook with Earned Green's marker are refreshed even when edited in the repository (repo_setup._entry managed=True; seen in the sandbox). The cards say so.
5. awbp/mcp_exclusions.json excluded/43 still describes init as installing the bootstrap block only; it now also installs hooks and CI templates by default. Not a card file; worth updating.
6. H6: current cards changed here (tool-bootstrap-init, tool-pre-submit-gate, rule-protect-existing-test-files, rule-never-weaken-checks, lesson-check-must-be-seen-red, rule-enforce-hard-boundaries-mechanically) now list candidate cards in related; they resolve once the candidates are promoted.

## Backlinks wanted on cards I do not own

- rule-never-expose-secrets: related + tool-secret-scan.
- Possibly tool-mcp-server: related + tool-repo-setup (eg_repo_setup is one of its tools).

## Left

- Independent re-audit of the six candidates and the nine changed cards, then promote, build, install-skill (lead).
- Issues for findings 1 and 2 (lead).
- tool-awbp-ingest-findings and tool-calibration-gate wait for G7 and G15 to be built.
