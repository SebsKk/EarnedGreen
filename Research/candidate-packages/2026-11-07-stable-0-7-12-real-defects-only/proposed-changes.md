# Proposed changes for Stable 0.7.12

Promotion installs the 82 files listed in promotion/manifest.json. Each one is checked against its hash before anything is written. 76 files are the diff b8d9959..8a99e1f of branch eg/real-defects-only, byte for byte from git (LF): 61 changed and 15 new, no deletion and no rename. Their before hashes are main's (ea526e1c, Stable 0.7.11, the same tree as b8d9959), null for the new files. The 6 others are the release files in the last section. evidence/tree-check.json proves that main plus the payload equals 8a99e1f apart from those release files.

The manifest format expresses the .github files: the forbidden prefix is .git as a folder, so .github/ passes, and the dry run hash checks all five.

## The bar

- awbp/templates/ci/gate_policy.py (new), gate-policy.json (new): decide(policy, check, rule, path). Unlisted blocks, missing blocks everything, malformed fails. Accepted findings in .earned-green/accepted-findings.json, NEVER_ACCEPT. Copied to .earned-green/ci by setup (awbp/ci_templates.py T3).
- awbp/templates/ci/sast_gate.py: asks the policy once per rule that made a finding high. The constant proof is removed. nosem and a comment on the line above count as suppressions; a named suppression clears only its own blocking rule. A timeout or out of memory on a touched file is SETUP.
- awbp/secret_scan.py: rows go through the policy; test paths report for name rules, provider formats block everywhere. A hex digest keyed by a file path is not a secret.
- awbp/test_integrity.py: per file judgement, shapes for classes and parametrize, new-test-skipped, test-emptied blocking while assertions-removed warns, suite-narrowed, config-unreadable. Config read at the compared commit. Known limits are listed in rejected-claims.json.
- awbp/templates/ci/eg_known_failures.py, awbp/red_on_base.py, awbp/pre_submit_gate.py: the runner is chosen per file, a placeholder test no longer passes a bug fix, a file that could not run is NOT CHECKED.
- awbp/templates/security/eg_route_inventory.py, awbp/templates/config/security-baseline.json: a baseline entry whose problem has gone is a notice.

## The workflow

- awbp/templates/ci/eg-required.yml and .github/workflows/eg-required.yml (the same bytes): SETUP line and NOT CHECKED rows, base bar step, dependency audit by version and reach, also red on the base label, findings for the notice, job outputs checks, tests-label, findings and forged, new job eg-notify, optional secret EG_SLACK_BOT_TOKEN.
- awbp/templates/ci/eg-ci.yml: issues: write on the calling job, the secret passed by name.
- awbp/templates/ci/eg-sweep.yml (new), .github/workflows/eg-sweep-shared.yml (new), .github/workflows/eg-sweep.yml (new): the weekday sweep, per repository, planned by setup only with the shared workflow (awbp/ci_templates.py, awbp/repo_setup.py).
- .github/workflows/earned-green-bundle.yml: a failed bundle reports KNOWLEDGE or BUNDLE through the same notifier.

## The notifier

- awbp/ci_notify.py (new): notify and sweep, standard library only, no AI call. awbp/ci_findings.py gives it the findings. awbp/mcp_exclusions.json lists it as CI only.
- .github/eg-people.json (new): shadow SebsKk, owners, five people, Slack ids empty until the owner pastes them.

## Tests

New: test_ci_base_bar, test_ci_deps_reach, test_ci_notify, test_gate_policy, test_sast_policy, test_secret_gate_policy, test_test_integrity_per_test, test_tests_also_red_on_base. Changed: test_ci_templates, test_ratchet, test_red_on_base, test_repo_setup, test_sast_provenance, test_secret_scan, test_shared_workflow, test_test_integrity.

## Knowledge

23 cards in Knowledge/data/cards, their 13 rendered pages and Knowledge/index.json follow the rework (commit 8a99e1f). The log records every claim whose source changed re-read and knowledge check at 0 problems on the branch.

## Release files, not in the branch

- Runtime/stable/manifest.json: release 0.7.12, release notes entry, release_0_7_12 (what changes, not claimed).
- Runtime/stable/release-notes/0.7.12.md: for repository owners, plain words.
- Knowledge/data/cards/tool-eg-ci-steps.json, Knowledge/cards/tool-eg-ci-steps.md: 13 claims citing the five sections of the notes, added by evidence/add_release_claims.py. knowledge check fails on a release note no card cites, and a failed knowledge check stops the bundle. These two files are already in the diff, so here they replace the branch's copy.
- Knowledge/data/cards/rule-eg-model-mapping-changes-gated.json, tool-promote-and-rollback.json: one claim each quotes the manifest's promoted_by, whose section holds the release number. The text is unchanged and still true, only the hash moves.
- Knowledge/INDEX.md, MENU.md, index.json: the release number, by knowledge build.

## Not part of this release

SHARED_WORKFLOW_SHA in awbp/ci_templates.py stays at 47c578be. It moves after merge, because it must name a merged commit.
