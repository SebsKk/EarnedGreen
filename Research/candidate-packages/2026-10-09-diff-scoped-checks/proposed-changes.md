# Proposed changes for Stable 0.7.8

Promotion installs the 6 files listed in promotion/manifest.json. Each one is checked against its hash before anything is written.

## CI workflow (awbp/templates/ci/eg-required.yml)

- Dependency audit: fails only on an advisory the head has and the base has not (package plus advisory id or alias). Counts the advisories already in the base in a notice and lists them. Python reads tracked requirements*.txt (pip-audit follows -r and -c into any file), else a tracked uv.lock (uv export --locked, so a lock behind pyproject.toml fails; the lock is audited without installing), else the installed environment. Node reads package-lock.json; a new high or critical advisory fails, a new lower one warns. Requirements, uv.lock and Node audit the base on every run with a base: no list of file names decides it (review R-078-01). The installed environment cannot be rebuilt for the base: a head advisory whose package the change names on an added line of an install input (eg-ci.yml and the files the install command names, followed through -r, -c, -e, file: and quoted paths) fails; any other is NOT CHECKED when an input changed or the command names no file; with no input changed it counts as already in the base and the inputs are named in the log (R-078-03). No base: report only. A base it cannot audit: NOT CHECKED.
- SAST: Semgrep gets only the files the change adds, copies, modifies or renames. Without a base it scans the whole tree, as before. Nothing to scan: no Semgrep run and an empty report. The gate is unchanged.
- Red on base: exit 3 from red_on_base.py is NOT CHECKED. The step passes and records it.
- Verdict: a check marked not checked shows as NOT CHECKED with a warning. It neither passes nor fails the run. A failed step stays a failure.

## Red on base (awbp/red_on_base.py)

- New verdict NOT CHECKED, exit 3, when the change has test files to run and none of them could run on the base copy (F-142). A bug fix in that state still fails, as before. One red or green file decides as before.

## Tests

- awbp/tests/test_ci_templates.py: a new area runs the changed steps as the workflow runs them, with stand ins for pip-audit, uv, npm and Semgrep (D0 to D15, the review cases A1, A1b, A1c, A4, A2 to A2e and U1, S1 to S3, RB, V0 to V4) and a CRLF eg-ci.yml (R-078-06). The monorepo audit check now reads the JSON report.
- awbp/tests/test_red_on_base.py: R17 for NOT CHECKED.

## Release files

- Runtime/stable/manifest.json names release 0.7.8. Runtime/stable/release-notes/0.7.8.md is new.
