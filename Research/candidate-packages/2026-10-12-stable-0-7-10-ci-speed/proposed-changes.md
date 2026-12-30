# Proposed changes for Stable 0.7.10

Promotion installs the 12 files listed in promotion/manifest.json. Each one is checked against its hash before anything is written. After review RQ-0710 the product repositories' trials ran again on the same bytes from branch commit 9fbcad4.

## CI workflow (awbp/templates/ci/eg-required.yml and .github/workflows/eg-required.yml, byte identical)

- Four inputs, booleans, true by default: dependency-cache, docs-only-fast-path, test-selection, inline-results. The caller template sets none of them, so a caller changes only its pin.
- Context step: docs_only and docs_reason outputs. Docs only when the event is not a push, there is a base, the change has at least one file, and every changed file is *.md, *.markdown, *.rst, under docs/ (at the root or the project folder) or an image (png, jpg, jpeg, gif, svg, webp, ico, bmp), any case.
- Install, tests, type check, lint, dependency audit, SAST and migration check carry if: steps.ctx.outputs.docs_only != 'true'. The Verdict turns a skipped outcome of exactly those seven into SKIPPED with docs_reason when docs_only is true, and that passes; any other skipped, failed or missing outcome still fails. Same 13 rows, same rules for NOT CHECKED (red on base and the dependency audit only).
- Restore dependency caches (actions/cache/restore, pinned) before the install: ~/.cache/pip, ~/.cache/eg-pip-audit, ~/.cache/uv, ~/.cache/yarn, ~/.npm, ~/.local/share/pnpm/store, key eg-deps-<os>-py<version>-node<version>-<hash of requirement, constraint, pyproject, setup, uv, poetry, Pipfile, npm, yarn and pnpm lock files and .github/workflows/*.yml>, restore-keys the same prefix. Save dependency caches (actions/cache/save, same commit) after the migration check, if: always() and only after a restore that missed the exact key. The dependency audit's pip-audit cache sits under ~/.cache on GitHub so it is saved too.
- The Earned Green checkout moves up, before the install, and the new Test selection step moves it to the runner temp folder at once; Earned Green back in .eg (if: always()) returns it after the last scanner, so tests and scanners still never see it.
- Test selection (continue-on-error, not a check): on pull_request and pull_request_target with a base and the input on, runs python -B <temp>/eg/awbp/test_select.py --base --root <project folder> --out --event. Exit 3 or ALL: every test. NONE: mode none. A list: each path looked up under the project folder, then the root, written absolute to <temp>/eg-selected-tests.txt (mode files). A failure, an empty answer or no file found: every test. The reason goes to the log and the job summary. A docs only change records mode none.
- Tests: mode none skips with a notice and a note; mode files copies awbp/eg_test_selection.py into the Python's site-packages and sets EG_TEST_SELECTION=1, EG_TEST_SELECTION_FILE and PYTEST_ADDOPTS="-p eg_test_selection" for the test command; the note goes to the Verdict (N_TESTS).
- Gitleaks writes a redacted JSON report next to its verbose output. SAST, the Earned Green secret scan and test integrity tee their output to a log (set +e around the pipeline, exit code from PIPESTATUS, as in 0.7.9); client identifiers and dependency names write their existing tee file into the same findings folder.
- Inline results (annotations and SARIF), if: always() && inputs.inline-results, continue-on-error, no id: runs .eg/awbp/ci_findings.py, or a notice when the checkout has no such file. Upload SARIF (actions/upload-artifact, pinned): the eg-sarif artifact, 14 days, nothing when there is no file. No upload-sarif and no security-events permission.
- The header comment says what 0.7.10 adds and why the workflow stays one job.

## New: awbp/ci_findings.py

Reads gitleaks.json, semgrep.json, bandit.json, the SAST gate's log and the logs of the Earned Green secret scan, test integrity, client identifiers and dependency names. Every finding with a file goes into one SARIF 2.1.0 file per scanner. With --annotate, findings with a file and a line are printed as ::error (blocking) or ::warning, sorted errors first, at most 10 per level (GitHub's per step limit), the rest listed in the log. Semgrep and Bandit are annotated only on lines git diff -U0 says the change adds; the SAST gate's own BLOCK lines and the two tools that annotate themselves are not repeated. Properties and messages are escaped. Exit 0.

## New: awbp/eg_test_selection.py

A pytest plugin: with EG_TEST_SELECTION_FILE set, deselects every collected test whose file is not listed (trylast, after the known failing tests plugin has read every collected test), prints how many ran, and turns exit 5 into 0 when the selection left no test in that run. Without the variable it does nothing.

## From eg/test-select (82521d7), merged

- awbp/test_select.py and awbp/tests/test_test_select.py: the selector and its tests.
- Its change to awbp/templates/ci/eg_known_failures.py and the card line for it are dropped after review RQ-0710
  (R-0710-07): the plugin stays main's.
- awbp/mcp_exclusions.json: py:test_select as a CI capability; this branch adds py:ci_findings the same way.

## Tests

- awbp/tests/test_ci_templates.py: new area test_speed, S1 to S7 (see eval-plan.json); the action pin check allows a sub path (actions/cache/restore); the check steps exclude depcache and select; E0 lists the six steps that read PIPESTATUS; the run's RUNNER_TEMP is inside its sandbox.
- awbp/tests/test_ci_findings.py: new.
- awbp/tests/test_shared_workflow.py: one job eg-required, read only, the four inputs on by default, the two optional secrets.

## Release files

- Runtime/stable/manifest.json names release 0.7.10 with what_changes and not_claimed. Runtime/stable/release-notes/0.7.10.md is new.

## After review RQ-0710 (all ten findings)

- Context step: no docs decision and no file list any more. The selection step makes the one decision: it asks
  awbp/test_select.py on pull requests and the merge queue; NONE is docs only (R-0710-01, 03). The selector lists both
  paths of a rename (it always did), counts as documentation only doc and image files at the top of the folder and
  doc, .txt and image files under a top level docs/, answers ALL for an empty change, and gives NONE for a docs only
  change in a Node project too.
- GITHUB_OUTPUT of the selection step holds mode, docs_only, count and a fixed file path; reasons go to a file, the job
  summary and the log between ::stop-commands:: markers (R-0710-02, 08). The Verdict's SKIPPED note is a fixed text.
- A test file outside the working directory gives every test; the plugin no longer turns exit 5 into a pass, and the
  tests step reruns every test when the selected run fails or runs no test (R-0710-04).
- The early checkout (.eg-select) is copied (selector and plugin only) to the runner temp folder and removed before the
  install; the scans get the 0.7.9 checkout into .eg after the scanners (R-0710-05).
- ci_findings reads "path: line N: ..." as well as "path:N: ..." and escapes file names past the cap (R-0710-06, 08).
- awbp/templates/ci/eg_known_failures.py and its card are main's again, so they are no longer in the payload; under
  selection the listed ids are judged against the whole collection (R-0710-07).

## Test selection opt in (owner decision after the trial)

- test-selection defaults to false. With it off the tests step runs 0.7.9's lines unchanged (no plugin, no
  EG_TEST_SELECTION, no rerun); the selection step still asks the selector, for the docs only decision only, on pull
  requests and the merge queue. Tests: the default, the tests step ending with 0.7.9's lines read from main, a run
  with selection off that sees no EG_TEST_SELECTION and no plugin and runs once; bug backs W3 (default back to true)
  and W4 (the rerun logic on every run).
