# Proposed changes for Stable 0.7.9

Promotion installs the 9 files listed in promotion/manifest.json. Each one is checked against its hash before anything is written.

## CI workflow (awbp/templates/ci/eg-required.yml)

- Base commit (InitechProposalAgent #1 run 37950642907, FabrikamAirflow #316 run 37950518768): for pull_request and pull_request_target, when HEAD is a merge commit whose second parent is github.event.pull_request.head.sha (the merge ref actions/checkout checks out), the base is HEAD^1, the target branch as merged; otherwise pull_request.base.sha as before. The checkout already fetches full history. Every diff based step reads steps.ctx.outputs.base, so all of them move together: gitleaks, the Earned Green secret scan, the dependency audit, Semgrep's file list, the migration check, test integrity, red on base, client identifiers and dependency names.
- Dependency audit, installed environment: when the caller workflow is in the head and not in the base, there is no comparable base. The audit reports only, as on a first push: a notice listing the head's advisories, no NOT CHECKED status, never a failure (FabrikamAirflow #316: 39 old advisories in lxml, pypdf and urllib3 failed the pull request that added eg-ci.yml).
- Red on base, client identifiers and dependency names: set +e right before the command piped into tee, read PIPESTATUS[0], set -e right after. GitHub runs a bash step as bash --noprofile --norc -eo pipefail, so before this a non zero exit ended the step at the pipeline. For red on base that turned exit 3 (NOT CHECKED) into a failure, because the lines that record status=not-checked never ran (FabrikamPortal PR 18, run 37949884890). For the other two the failure stood but the summary line never reached the Verdict.
- Every other step was read for the same pattern. Install, tests, type check, lint and test integrity run the command bare, so its exit code is the step's on purpose. SAST reads Semgrep's and Bandit's codes with || code=$?, which -e allows. The dependency audit and the Verdict read no exit code from a pipeline. No other step changes.

## Shared workflow (.github/workflows/eg-required.yml)

- The same bytes as the template. It is in the payload so the template and the shared copy change in one commit: awbp/tests/test_shared_workflow.py requires byte identity before and after promotion, and the release gate runs it.

## Secret scan (awbp/secret_scan.py)

- A JSON file at .earned-green/setup-manifest.json with exactly the setup manifest's schema (keys schema_version, earned_green_release, note and files; schema_version 1; release and note strings; files a non empty mapping of relative file paths to 64 hex strings) has each files value classified as digest metadata, UNVERIFIED, with its coverage note. It is a warning in the CLI and the gate, never a block. Unlike the 0.7.7 digest exemption, a protected word in the path key (auth, token, key) does not disqualify it: the key is a file path.
- User home paths (owner priority, about 200 tracked files in 8 product repositories): new personal data kind user-home-path, found by shape on the scanned lines: /home/<name>/, /Users/<name>/, /mnt/<drive>/Users/<name>/, C:\Users\<name>\ (single or doubled backslashes) and C:/Users/<name>/. Not a finding: a name holding <, $, %, { or the like (<user>, $USER, %USERNAME%, {user}), ~ and $HOME (no folder shape), example names (user, username, alice, bob, jdoe, ...), shared and service homes (Public, Shared, Default, runner, ubuntu, ...), and a path inside a URL or a longer path. --home-paths block (or EG_HOME_PATHS=block) makes it block in code and config files (the parsed formats, other source suffixes, Makefile and the like) and warn in any other file; the default, warn, only warns, which is what the pre-push hook gets (it passes neither, D6). Only a fingerprint of the matched prefix is shown. The CI secret scan step sets EG_HOME_PATHS: block; a pinned older Earned Green ignores the variable.
- In a diff, a row on an added line that is identical to the same line of the new file is matched to the value by line and column. Only these setup manifest values use this; every other digest metadata shape keeps the 0.7.7 diff rule.
- Anything else in that file is judged as before. Any other shape, path or schema version gets nothing new.

## Pre-submit gate (awbp/pre_submit_gate.py)

- Runs the home path rule on the changed files in block mode: a home path in a code or config file fails as home-path-in-change with its own message (the name is not shown); in other files it warns with the other personal data shapes. A secret_scan.py without the rule adds nothing.

## Tests

- awbp/tests/test_ci_templates.py: every step script now runs as GitHub runs it (bash --noprofile --norc -eo pipefail). New area: E0 checks set +e sits right before every pipeline whose PIPESTATUS a step reads; E1 runs red on base, client identifiers and dependency names with a stand in command exiting 0, 1, 3 and 2, and feeds the step's outcome, status and note into the Verdict.
- awbp/tests/test_secret_scan.py: test_home_paths, H1 to H6, with made up names: every shape in a code file blocks under block and the name never shows; docs and logs warn, config files block, the default only warns; placeholders, example names, shared homes, URLs and longer paths are not a finding; the CLI on a git diff with no setting (the hook), with --home-paths block and with EG_HOME_PATHS=block, judging only added lines; the hook passes no setting and CI sets block; the gate fails a code file and warns on a doc. And test_setup_manifest, M0 to M5, with the manifest written by repo_setup.manifest_content: the false block reproduced, a whole file scan, the CLI on a git diff of an edited and of a new manifest, a provider key in the note still blocking, and no exemption for an extra key, schema version 2, a non digest value, nested files, another path or another format.

## Release files

- Runtime/stable/manifest.json names release 0.7.9. Runtime/stable/release-notes/0.7.9.md is new.
