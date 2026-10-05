# fix-W1: the three defects from the cards-W1 findings

Date: 2026-10-04. Source: cards-W1.md "Findings for the lead", items 1, 3, 4 and 5. No git, no paid calls, no agents.

## What was fixed

### 1. eg-required stayed red without T3 or T18 (finding 1)

awbp/templates/ci/eg-required.yml
- SAST step: when none of the T3 files (.earned-green/ci/hermes-semgrep.yml, bandit.yml, sast_gate.py) exist, it prints a notice and exits 0. When only some exist it fails (a broken install). When all exist it runs as before, and a failing scanner or gate fails the step.
- Migration check step: when .earned-green/ci/migration_check.py (T18) is absent it prints a notice and exits 0, unless the migrations-paths input is set (then it fails: the caller asked for it). When present it runs as before.
- Verdict: unchanged rule (only success passes). A step that skipped with a notice exits 0, so its outcome is success and it passes; a step that ran and failed is failure and fails the job. A comment in the Verdict step says so.
- Header comment and the earned-green-repository input description updated.

### 2. Hook files refreshed even when edited (finding 4)

awbp/repo_setup.py
- New setup manifest: .earned-green/setup-manifest.json (MANIFEST_PATH), group "manifest", planned last. Content: schema_version 1, earned_green_release (from the first source's Runtime/stable/manifest.json, so the hosted bundle's release stub gives the same value), a note, and files: path to sha256 for every file the plan writes or finds already as planned (pointer files excepted, their block is merged into the person's text). Records of files not planned in this run, and of conflicts, are kept.
- New _owned(): a Claude/hooks/ file or the pre-push hook that differs from the template is an update only when its current sha256 equals the recorded one; otherwise a conflict with a reason (edited since recorded, or no record) and a hand merge note. A file with no record that differs is a conflict.
- _pre_push(): a hook without Earned Green's marker is still a conflict, unless its sha256 matches a record. A hook described by sha256 only is an update when it matches a record.
- manifest_records(): a manifest described by sha256 only, or unreadable, is a conflict (never overwritten) and no record is trusted.
- apply(): writes the manifest last; a file skipped in a race keeps its earlier record (or none), so a later run still sees it as edited.
- describe() reads the manifest with content; checked_paths lists it; INSTRUCTIONS tell an MCP agent to write the manifest last and only when every other file was written.
- The pointer block keeps its managed rule. .claude/settings.json and the CI templates keep their rule (a different file is a conflict); their sha256 is recorded but not used to refresh (open question below).
- _entry docstring now says only the pointer block and the manifest pass managed=True (this makes the stale card claim tool-bootstrap-init claims[19] show as drift).

awbp/mcp_server.py: eg_repo_setup output schema group enum gains "manifest"; its description says update means a hook file nobody edited since the setup manifest recorded it, that the manifest is written last, and that the manifest is described with its content.

tools/init.ps1: help text paragraph on the setup manifest and the refresh rule. Behaviour unchanged (it delegates to repo_setup.py), so init, the CLI and eg_repo_setup give the same plan; test_repo_setup checks CLI and tool parity on a new case (after setup, one hook edited) and the bundle parity (see Tests).

### 3. CI did not read awbp/secret-patterns.json (finding 3)

awbp/templates/ci/eg-required.yml: new step "Secret scan with Earned Green's shared list (awbp/secret-patterns.json)", id egsecrets, after the Earned Green checkout, with the same condition as test integrity: no .eg/awbp/secret_scan.py and no earned-green-repository: notice, exit 0; configured but not checked out: error; no base commit: notice, exit 0; else python -B .eg/awbp/secret_scan.py --diff "$EG_BASE". gitleaks is kept as the first scanner. The Verdict reads steps.egsecrets.outcome.

### Exclusion excluded/43

awbp/mcp_exclusions.json excluded/43 (ps1:tools/init.ps1) reason updated in place (position unchanged): init installs or refreshes the pointer block, and in a repository also writes by default, through repo_setup.py, the hooks, pre-push hook, CI templates and setup manifest; eg_repo_setup is the read-only plan. Note: while I edited it, another agent re-quoted tool-agentic-dispatcher claims[7] and [8] twice to follow my wording. I settled on the wording it now quotes and did not edit that card; the knowledge check passes for it.

## Files changed

- awbp/templates/ci/eg-required.yml
- awbp/repo_setup.py
- awbp/mcp_server.py
- awbp/mcp_exclusions.json
- tools/init.ps1 (help text only)
- awbp/tests/test_repo_setup.py
- awbp/tests/test_ci_templates.py
- workstreams/2026-10-03-review-and-security/artifacts/fix-W1-bugback.py (new)
- this log (new)

## Tests

- awbp/tests/test_repo_setup.py: 135 passed, 0 failed here (bundle case SKIP: the checkout's knowledge check has the expected card drift). On a scratch copy with the cards acked and the knowledge built: 137 passed including "served from the bundle, the tool plans exactly as the checkout"; test_service.py 30 passed there.
  New: test_setup_manifest (release recorded, records exclude pointer files, manifest last, no manifest when nothing to record, none inside Earned Green, edited hook is a conflict, unedited hook refreshes and is re-recorded, conflict keeps old record, sha256-only and unreadable manifest are conflicts, real folder: apply, plan again all same, newer release refreshes an unedited hook, edited hook kept, race keeps the old record); pre-push cases (no record, matching record, edited since record, sha256-only with record); CLI and tool parity case "after-setup-one-hook-edited". Two old checks that asserted the bug (edited marker pre-push and differing hook file refresh) now assert conflict.
- awbp/tests/test_ci_templates.py: 246 passed, 0 failed (semgrep and bandit SKIP as before). New _optional_steps: repo without Python or Alembic gets SAST and migration skipped with notices; partial T3 fails; T3 present runs (python shim proves it ran) and a failure fails; T18 present runs and its failure fails; migrations-paths without T18 fails; the verdict passes when a step skipped with a notice; egsecrets is after egcheckout, has no if, runs secret_scan.py --diff; without checkout skips, configured but missing fails, with a real copy of secret_scan.py and secret-patterns.json in .eg a clean diff passes and a planted fake AWS key id fails without printing the value; no base skips. Verdict key list gains EGSECRETS.
- YAML parses (PyYAML 6.0.3); every run block passes bash -n (also checked inside the suite).
- python -B awbp/tests/run_all.py: 122 rows, 113 PASS, 7 SKIP, 2 FAIL; suite checks 6080 passed, 0 failed. The two FAIL rows: "awbp knowledge check" (only the expected tool-repo-setup and tool-bootstrap-init drift and one broken quote, listed below) and "tracked files" (awbp/tests/test_test_command.py not tracked by git; not from this change).

## Bug-backs (fix-W1-bugback.py, each on a copy of awbp with Claude/, Knowledge/ and the Runtime manifest)

All 6 caught:
1. F2 old managed rule put back in _owned: 9 failing checks in test_repo_setup.
2. F2 race record revert removed from apply: 1 failing check.
3. F1 SAST guards removed (the 0.7.4 step; PIP_NO_INDEX=1 so pip fails offline instead of installing): 2 failing checks.
4. F1 migration guard removed: 2 failing checks.
5. F3 egsecrets step, its verdict env line and loop name removed (the 0.7.4 template): 5 failing checks.
6. F3 checkout guard removed from egsecrets: 2 failing checks.

## Card sentences that become wrong (not edited; for the re-audit)

tool-repo-setup
- limits[0]: "Update means Earned Green's own content refreshed: the managed pointer block, every file in Claude/hooks/ (even one edited in the repository) and a pre-push hook carrying Earned Green's marker line." Now: a hook file or marker pre-push hook is an update only while it hashes to its record in .earned-green/setup-manifest.json; edited or unrecorded is a conflict.
- claims[6]: "Every file of Claude/hooks/ is planned as managed, with mode 755 for .sh files." Wrong, and its quote is gone (knowledge check: broken).
- claims[5]: "A managed file that differs is an update, not a conflict." The quote still exists but hook files are no longer managed; drift flagged.
- summary and applies_when list the planned groups without the setup manifest (incomplete, not wrong).
- situation "refresh the Earned Green hooks in a repository that was set up last month": in a repository set up before the manifest, differing hook files now come out as conflicts.
- Drift only (quotes still present and true, re-read and ack): claims[3], [4], [7], [8], [9], [11], [12], [13], [14].

tool-bootstrap-init
- limits[0]: "It refreshes Earned Green's own content (the managed block, every file in Claude/hooks/ even when edited there, and a pre-push hook it wrote)". Wrong, same rule as above. The same sentence's list of what init writes now misses .earned-green/setup-manifest.json.
- claims[19]: "A managed file that differs, such as an edited Earned Green hook file, is an update." Wrong; drift flagged.
- summary: lists what init writes without the setup manifest (incomplete).
- Drift only: claims[18], [20], [21].

tool-eg-ci-workflow
- limits[0]: "The SAST and migration steps call .earned-green/ci files that init and repo_setup write only for a Python repository (Semgrep config, sast_gate.py) or one with Alembic (migration_check.py), so read from the template, a repository without them gets those steps failing and eg-required red;" Wrong: they now skip with a notice and pass.
- limits[2]: "The secret step runs gitleaks, pinned by version and sha256, not awbp/secret_scan.py;" Wrong: gitleaks plus Earned Green's secret_scan.py --diff when .eg is checked out.
- do[1]: "for test integrity and red on base earned-green-repository, earned-green-ref (a commit SHA) and the secret EG_READ_TOKEN; without them those two steps are skipped with a notice." Now three steps (the Earned Green secret scan too).
- applies_when and situations list the checks; the Earned Green secret scan could be named.
- No claim of this card quotes the changed code, so the knowledge check shows nothing for it.

## Open questions

- Should .claude/settings.json and the CI templates also be refreshed when they still hash to their record? The owner rule reads that way; this change records their sha256 but keeps their old rule (a differing file is a conflict), because the brief scoped the rule to hooks and the pre-push hook. Consequence: a repository that already has the 0.7.4 eg-required.yml unedited gets this fix only by hand (conflict), until that rule is extended.
- Repositories set up before this change have no manifest: their hook files that differ from the current template become conflicts once (by the brief's rule). Moving them aside and running init again restores Earned Green's copies and records them.

## Left

- Re-audit and ack tool-repo-setup, tool-bootstrap-init and tool-eg-ci-workflow (another step).
- Release notes for the next release should say: setup manifest and refresh rule, SAST and migration skips, Earned Green secret scan in CI.
