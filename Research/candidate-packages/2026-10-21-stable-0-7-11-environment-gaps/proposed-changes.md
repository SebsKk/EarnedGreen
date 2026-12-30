# Proposed changes for Stable 0.7.11

Promotion installs the 8 files listed in promotion/manifest.json. Each one is checked against its hash before anything is written. The six feature files are the owner's uncommitted working tree bytes of 2026-10-21 (LF); their before hashes are HEAD's (5ace74e), null for the two new files.

## New: awbp/templates/ci/eg_environment_gaps.py

The rule, standard library only (packaging when pytest brings it). Public: Gap, normalise, declared_distributions, own_names, classify, unresolved_hint, git_root, base_commit, lost_coverage, collected_entry, head_imports.

- classify(exc, ...): a gap only when the exception object is exactly a ModuleNotFoundError naming a module with nothing chained (pytest's CollectError unwrapped once), importlib.util.find_spec of the top level name is None, the name is not own code, and it equals after PEP 503 normalisation a declared distribution that importlib.metadata does not find.
- declared_distributions: requirements*.txt and *.in at the repository and pytest roots, .txt and .in in requirements/ or reqs/ there, -r includes inside the repository (depth 8), pyproject.toml ([project] dependencies and optional-dependencies, [dependency-groups], Poetry), setup.cfg, Pipfile, environment.yml. PEP 508 through packaging: false markers, extras and malformed strings are not declarations; constraints (-c, constraints*.txt) declare nothing. Readers fault isolated; files over 1 MB and folders over 400 entries are not read.
- base_commit: EG_BASE, else the GitHub Actions event (pull request target, push before, merge group base). A base given but unusable returns the reason, never "no base".
- lost_coverage: the base exported from raw git objects (ls-tree, cat-file --batch) into a temporary folder, no checkout, so no filter, hook or index of the repository runs; pytest collects only the not run files there with the head run's options and the plugin under EG_GAPS_REPORT; a file that collected items there is lost; a file missing from the report, an unfinished collection or head imports make the base unchecked, so lost.

## awbp/templates/ci/eg_known_failures.py

- pytest_make_collect_report as a new style wrapper (pluggy 1.1 or later; older pluggy leaves it unregistered): takes the exception from the collector's own collect call and turns a gap into a skipped collection with the reason, so the session error count, the reporter and junit see it skipped.
- pytest_sessionfinish: with gaps, the lost coverage check; lost files set exit 1. Under EG_GAPS_REPORT (the base collection) it writes the collected files and head imports and returns.
- pytest_terminal_summary: the not run notice per file, the not compared notice, one error per lost file, the hint for an unresolved missing module.
- EG_ENVIRONMENT_GAPS=off (0, false, no) turns the rule off; docstring updated.

## awbp/repo_setup.py

ENVIRONMENT_GAPS_PATH (.earned-green/ci/eg_environment_gaps.py) and its template; describe() reads it; _ratchet ships it as an owned CI file next to the plugin, refreshed only while unedited.

## Tests

- awbp/tests/test_environment_gaps.py (new): R1 to R27, P1 to P9, L1 to L13, 58 checks.
- awbp/tests/test_ratchet.py: setup ships the rule next to the plugin as a CI file it owns.

## Knowledge

Knowledge/data/cards/tool-repo-setup.json: the two claims quoting _ratchet re-acked (section hash only).

## Release files

- Runtime/stable/manifest.json: release 0.7.11, release notes entry, release_0_7_11 (what changes, not claimed).
- Runtime/stable/release-notes/0.7.11.md: for repository owners: what changes in CI, how to get it, how to fix what it reports, the opt out, not claimed.
