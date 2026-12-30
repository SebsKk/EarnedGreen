# Stable 0.7.8 candidate

Ready for the owner to approve. Built on 2026-10-09 and fixed the same day after the independent review RQ-078 (workstreams/2026-10-03-review-and-security/reviews/claude-fresh/RQ-078.md), whose recheck is still to come. Nothing is promoted.

## What changes

This is the Stable part of the ratchet (ratchet-design.md items 3 and 4). CI judges the change, not the whole repository.

**Dependency audit.** It fails only on an advisory the head has and the base has not. An advisory is a package plus its id or one of its aliases. Advisories already in the base show as a notice with their count and a list. A new high or critical advisory fails and a new lower one warns, as the old high threshold did. No base on a first push: report only. A base it cannot audit: NOT CHECKED.

- Python with requirements files: pip-audit -r on each tracked requirements*.txt of the project folder. pip-audit follows -r and -c into any file, inside the folder or not (checked with the real tool).
- Python with a tracked uv.lock: uv export --locked, then pip-audit without installing. A lock that does not match pyproject.toml fails the step with uv's reason. The lock is audited, not the environment. The base is exported as its lock recorded it (--frozen).
- Node: npm audit on package-lock.json.
- In these three the base is audited on every run with a base. The reviewed candidate audited the base only when a changed path matched a fixed list of file names, and otherwise reused the head's result, so a package added through an included file passed as "already in the base" (R-078-01). No list of names decides it now.
- Python in the installed environment (no requirements files and no uv.lock): the base environment cannot be rebuilt, so the change decides. The install's inputs are the caller workflow (eg-ci.yml, where the install command lives) and the files the install command names; for the default command pyproject.toml, setup.py and setup.cfg. They are followed through -r, -c, -e, file: and quoted paths, at the head and the base. An advisory whose package the change names on an added line of an input fails, with the line in the log. Any other advisory is NOT CHECKED when an input changed, or when the install command names no file in the repository. When no input changed it counts as already in the base, and the log names the inputs it followed (R-078-03).

**Semgrep.** It scans only the files the change adds, copies, modifies or renames. Without a base it scans the whole tree. With nothing to scan it writes an empty report and the gate runs as usual. The gate itself is unchanged.

**Red on base (F-142).** When the change has test files to run and none of them could run on the base copy, red_on_base.py says NOT CHECKED and exits 3. Before, it said PASS. A bug fix in that state still fails. One file that ran decides as before.

**Verdict.** A check that could not decide shows as NOT CHECKED with a warning. It does not pass and it does not fail the run. A failed step stays a failure.

Promotion writes 6 files. promotion/manifest.json lists them with hashes. proposed-changes.md says what each one does. red_on_base.py was never a Stable file. It is in the payload because the new workflow and the new exit 3 must land together: the 0.7.7 workflow would read exit 3 as a failure.

## Measurements

| What | Before (0.7.7) | After (0.7.8) |
|---|---|---|
| Semgrep on FabrikamAirflow, whole tree, 3517 files | 25.3 minutes | only without a base |
| Semgrep on five recent Airflow pull requests, 1 to 3 files each | 25.3 minutes each | 35 to 37 seconds each |
| Findings in the touched files, five pull requests | 3 | the same 3 |

Semgrep 1.179.0 in a throwaway WSL venv, the workflow's flags, 2 jobs like a GitHub runner, on a read only clone at 21ba3db2. The after time is mostly loading the rule packs. Both runs read the same files and the findings match line for line. The venv and the clone are deleted. See evidence/semgrep-airflow-measurement.json.

Dependency audit on real history, with real pip-audit 2.10.1 and npm audit. See evidence/real-audit-runs.json for the reviewed step and evidence/real-audit-r078.json for the fixed step (GlobexBackend fa7c28e and e8b5b2d and InitechProposalAgent 45a17d9 again, Windows Git Bash: same results; the Initech lock passes --locked).

| Change | 0.7.7 step | 0.7.8 step |
|---|---|---|
| GlobexBackend fa7c28e adds openpyxl | fails on 8 old advisories (16 rows) | passes, 8 already in the base listed |
| GlobexBackend e8b5b2d, docs only | fails on the same 8 | passes, base audited too (88 seconds, fixed step) |
| InitechProposalAgent 45a17d9 changes uv.lock | audits the runner's environment, not the lock | audits the exported lock: 0 advisories, the one unpinned private package named |
| GlobexFrontend b025309 changes package-lock.json | fails on old high advisories | passes, 6 old listed, 3 new low or moderate dompurify advisories warned |

## Evidence

- The review's cases were written as tests first and failed on the reviewed candidate: A1 (-r common.txt), A1b (dev-requirements.txt), A1c (requirements/common.txt), A4 (-r ../shared/reqs.txt outside working-directory), A2 to A2e (installed environment: setup.py, a -r chain from the install command, eg-ci.yml, a changed input that names no advisory, a command that names no file), U1 (a dependency added to pyproject.toml without relocking) and a CRLF eg-ci.yml (R-078-06). All pass after the fixes.
- Release evals: 501 of 501 checks pass (test_ci_templates 440, test_red_on_base 61) on an LF scratch clone of main with the payload installed. 4 skips with a reason: no semgrep or bandit here, no directory symlink. See evidence/release-evals.json and run_release_evals.py.
- The new tests run the workflow steps themselves, with stand ins for pip-audit, uv, npm and Semgrep that answer from a fixture of advisories per version, as the real tools do (evidence/real-tool-checks.json: pip-audit follows nested -r; uv export --frozen exports a stale lock silently and --locked refuses it): D0 to D15, A1, A1b, A1c, A4, A2 to A2e, U1, S1 to S3, red on base exit codes, Verdict V0 to V4, and R17.
- Bug backs on a copy: 18 fixes taken out one at a time (the 11 before, B2, B3 and B11 rewritten for the fixed code, and B12 to B18 new: the eg-ci.yml input, the -r following, --locked, the uv export failure check, a command that names no file, a changed input with unnamed advisories, the requirements alternative), and each turned named checks red. See evidence/bug-backs.json.
- Outside the payload, in a separate commit (R-078-06, ledger F-168): awbp/ci_templates.py fills in a CRLF eg-ci.yml and keeps its line ends, and treats files that differ only in line ends as the same; awbp/repo_setup.py compares existing files and setup records with CRLF read as LF, still accepting records of the exact bytes written before. Their tests (test_ci_templates crlf area, test_repo_setup test_crlf_checkout) failed first; 4 bug backs on a copy each turned them red (evidence/bug-backs-r06.json).
- Full run_all on an LF scratch clone of main (0e1a68e) with the payload installed: 7550 checks, 0 failed. 123 rows pass and 7 skip with a reason. One row is not green: the card check shows 33 problems, because cards quote files this release changes: 24 drifted claims in 8 cards, 5 sections of the new release notes, 4 generated files. That is the card refresh every release needs after promotion. (The 25 claims that the separate setup commit moved were re-read and acked in 0e1a68e; main alone shows 0 problems.)
- Promotion dry run on an LF scratch clone (git -c core.autocrlf=false -c core.eol=lf): exit 3, ready for approval, 6 of 6 hashes match. See evidence/promotion-dry-run.json.

## Risks

- The before hashes are of the committed LF bytes (the owner's working tree has the same bytes today). If git rewrites line endings in a target first, promotion refuses with "Target changed".
- Requirements mode audits the requirement files and what they include, not what the install command adds beyond them (for example pytest named in the command).
- Installed environment (FabrikamAirflow today): a package that only comes in as a dependency of a named one is NOT CHECKED, not failed. A file the install reads without naming it (a Makefile behind make, poetry.lock behind poetry install) is not followed, so a change there counts as no input changed. A package named on an added line fails even when the base had the same advisory.
- The audit now runs twice on every run with a base, not only when a dependency file changed. pip-audit resolves requirements in a temporary environment, so a run is slower (53 seconds against 39 on GlobexBackend in WSL; 69 to 88 seconds on this laptop). No Actions cache was added; pip-audit's own cache is shared by the two runs.
- A uv project whose lock is behind its pyproject.toml now fails until it relocks. A uv.lock line without a version pin (a git or path package) is not audited. It is named in the log.
- Semgrep still cannot see a new finding in an unchanged file caused by a change elsewhere. The gate could not block that before either.
- The 0.7.7 workflow with the 0.7.8 red_on_base.py would read NOT CHECKED as a failure. Move the pin and rerun setup together.
- Reviewed once (RQ-078, disagree) and fixed; the recheck is still to come. Not run on GitHub (Actions billing is stopped).

## What the owner runs

From the repository root:

```
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-09-diff-scoped-checks -Approve -ApprovedBy Sebastian
```

The release gate runs at -Approve. It was not run in the dry run.

## After promotion

1. Refresh the cards: re-read and ack the 24 drifted claims in tool-eg-ci-workflow (rewrite its dependency audit claims to the new boundaries), tool-red-on-base, lesson-check-must-be-seen-red, rule-bug-fix-carries-red-on-parent-test, tool-secret-scan, rule-eg-model-mapping-changes-gated, rule-sql-from-bound-parameters and tool-promote-and-rollback. Cover the five sections of the 0.7.8 release notes and build. The card check must then show 0 problems.
2. Run tools/init.ps1 again in each product repository and move the Earned Green pin. A uv project whose lock is behind pyproject.toml relocks first.
3. Record F-142 as fixed in the ledger, and F-168 with the separate commit that fixes it.
