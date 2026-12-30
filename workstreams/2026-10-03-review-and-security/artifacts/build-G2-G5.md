# Build log: G2 test integrity and G5 red on base

Plan step P4 of PLAN.md, items G2 and G5 of artifacts/synthesis.md. Builder: one Claude Code agent, 2026-10-04. No git writes in Earned Green, no paid calls, no agents. Status: built and tested, not committed (the owner does git).

## What was built

### G2: awbp/test_integrity.py

`python -B awbp/test_integrity.py --base <ref> [--repo <path>] [--head <ref> | --working-tree] [--no-merge-base] [--labels a,b] [--config <file>] [--json]`, and `--pre-push` reading git's pre-push lines from stdin.

* Compares the head (HEAD, a ref, or the working tree with untracked files) with the merge base of --base and the head, which is what a pull request adds; --no-merge-base compares with --base itself.
* Reads git and files only. It runs no test and no repository code and writes nothing. Git runs with the hardening flags and environment of awbp/safe_git.py (no fsmonitor, hooks, pager, external diff, system or global config); blobs are read with cat-file, which runs no filter. A test proves the repository's own core.fsmonitor does not run, with a control that plain git does run it.
* Rules and default severity: test-file-deleted (fail; also a rename to a name no runner collects), test-file-edited (fail; lines removed or changed, adding lines only is not an edit), test-support-edited (warn; conftest, helpers, fixtures), new-skip-marker, new-xfail-marker, new-only-marker, new-todo-marker (fail; pytest, unittest, jest, vitest, mocha, node:test), assertions-removed (fail), test-count-dropped (fail; static count), mock-only-assertions (warn), test-without-assertion (warn).
* Markers and assertions are counted per file before and after with comments and the inside of strings blanked (tokenize for Python, a small scanner for JS and TS), so moved code does not fire and a marker in a string or comment is not counted.
* Test files: harness_checks.TEST_FILE (the gate's own rule), JS or TS files under `__tests__`, and the config's test_globs. Other languages (Go, Java and so on) get the file level rules and are listed under not_analysed.
* Config: --config or <repo>/.agentic/test-integrity.json; each rule fail, warn or off; test_globs, ignore_globs, approval_labels. Unknown keys, rules or values are exit 2.
* Approval: a label in approval_labels (default test-change-approved) passed with --labels turns fail findings into warnings that name the label, except new-only-marker, which is never approvable.
* Exit codes: 0 PASS, 1 FAIL, 2 could not check (hooks and CI must treat 2 as failure). JSON with --json, human lines otherwise.

### G5: awbp/red_on_base.py

`python -B awbp/red_on_base.py --base <ref> [--repo <path>] [--head <ref> | --working-tree] [--no-merge-base] [--require-red] [--labels ...] [--title ...] [--commits] [--fail-on-green] [--timeout 60] [--max-files 10] [--json]`

* Takes the test files the head adds or modifies, checks the base commit out into a temp folder through a private index file (GIT_INDEX_FILE), copies the head's test files and test support into it, and runs each test file there.
* The per file command and the outcome rules are the gate's own, imported from awbp/pre_submit_gate.py (`_test_command`, `_old_code_outcome`, `RED`, `GREEN`, `NOT_RUN`, `NEW_TEST_TIMEOUT`, `NEW_TEST_MAX_FILES`) with check_admission.classify_failure. pre_submit_gate.py was not edited. A test proves one implementation: patching the gate's function changes red_on_base's outcome.
* Bug fix mode: --require-red, a bug label (bug, bugfix, bug-fix, fix, regression, defect, type: bug, kind/bug), a fix title ("fix:", "fix(scope):", "hotfix", "Fix ..."), or with --commits a fix commit subject. A bug fix needs at least one test red on the base; none, or no test change at all, is FAIL. Otherwise green is a warning, or a failure with --fail-on-green. Could not run is never red.
* Runner: <head>/.agentic/project.json when present, else project_detect.detect; a package.json test script with jest, vitest or mocha runs the file through `npx --no-install <runner>`, with node_modules linked in for that run (symlink, else a Windows junction) and unlinked before the temp folder goes.
* Exit codes: 0 PASS, 1 FAIL, 2 could not check.

Design choice: a private index plus checkout-index instead of `git worktree add`. It gives the same tree of the base commit, but never touches the repository's worktree list, index or refs, so a crash leaves nothing in .git. A test checks worktree list, refs, status, the index hash and the .git entries before and after.

### MCP exposure decision

awbp/mcp_exclusions.json: py:red_on_base excluded as runs-code; py:test_integrity excluded under a new category hook-or-ci ("built to run from a git hook or a CI job on a checkout of a caller-named repository; writes nothing and runs no repository code; exposing it as a tool waits on a decision about confining that path"). Exposing test_integrity read-only would need mcp_server.py and mcp_worker.py changes and a path confinement decision; left for the owner.

## Files (all new except the exclusions file)

* awbp/test_integrity.py
* awbp/red_on_base.py
* awbp/tests/test_test_integrity.py (I1 to I19)
* awbp/tests/test_red_on_base.py (R1 to R15)
* awbp/mcp_exclusions.json (two entries and one category added)
* workstreams/2026-10-03-review-and-security/artifacts/build-G2-G5-bugback.py (bug-back runner, on copies of awbp only)
* this log

## Tests and bug-backs

Results, 2026-10-04:

* awbp/tests/test_test_integrity.py: 61 passed, 0 failed (PASS under run_all too).
* awbp/tests/test_red_on_base.py: 49 passed, 0 failed, run directly. Under run_all it is a SKIP row with every check passing: R7 (pytest) skips there because run_all's private APPDATA hides pytest's dependencies (the same reason test_gate_new_tests_red.py skips N17), and R13's symlink branch skips because this machine gives no symlink rights. R7 runs and passes outside that sandbox.
* Bug-backs (build-G2-G5-bugback.py, each mutation on a fresh copy of awbp/ in a temp folder): 22 caught, 0 missed, 1 not testable here. G2: B1 edits unseen, B2 .only uncounted, B3 markers in strings counted, B4 removed assertions unreported, B5 count drop unreported, B6 merge base ignored, B7 git hardening removed (the fsmonitor canary ran), B8 focus marker approvable, B9 untracked files missed, B10 any instead of all for mock only, B11 rename out of convention unseen, B12 pre-push zero sha. G5: C1 bug fix passes on green, C2 could not run counted red, C3 head tests not placed, C4 repository index used (git status changed), C5 junction never removed, C6 any title with "fix" (fixtures), C7 --head ignored, C8 cap ignored, C9 frozen copy of the gate's rule, C11 vitest in watch mode. C10 (symlink unlink deleting the target) is not testable on this machine, see above.
* First run_all exposed one problem of mine: inserting two entries in the middle of mcp_exclusions.json shifted the array indexes that nine card claims quote (excluded/42 to excluded/52), so knowledge check failed. Fixed by appending the entries at the end; those nine claims pass again.
* run_all overall still exits 1, from work in progress by the other builders (secret_scan.py not in the pack or in mcp_exclusions.json, ci_templates not in mcp_exclusions.json, test_ci_templates.py, card claims on pre_submit_gate.py sections that changed) and from the tracked files row (new files not yet in git). test_mcp_parity.py: 134 passed, 1 failed, and the failure names only py:ci_templates and py:secret_scan.

## Left, and decisions for the owner

* Gate integration: the pre-submit gate does not call test_integrity yet. That is a change in awbp/pre_submit_gate.py, which another builder owns. Suggested: a `test_integrity` section in validate() calling test_integrity.check(workspace, <baseline commit>) when the workspace is a git repository.
* red_on_base imports private names from pre_submit_gate.py (`_test_command`, `_old_code_outcome`). Suggested for the gate's owner: keep them, or give them public names; R14 fails loudly if they disappear.
* Not built from the G2 practice line (not in this brief): a widened tolerance (pytest.approx rel or abs, assertAlmostEqual places or delta, toBeCloseTo digits) and a lowered coverage threshold (fail_under, jest coverageThreshold). Both fit test_integrity as new rules.
* Static count limits: parametrize cases and test.each rows are not expanded; a count from the real collector (pytest --collect-only) would run repository code and was left out on purpose.
* jest, vitest and mocha runs are covered by command choice only (R15); no jest or vitest is installed here, so a real run on those runners is unproven.
* The symlink branch of the node_modules unlink cannot run on this machine (no symlink rights); the junction branch is tested.
* Wiring: the T1 CI workflow template and the G4 hooks should call these two commands; neither is wired yet.
* run_all's tracked files row fails until the owner adds the new files to git.
