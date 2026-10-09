# Stable 0.7.8 candidate

Ready for the owner to approve. Built on 2026-10-09. Nothing is promoted.

## What changes

This is the Stable part of the ratchet (ratchet-design.md items 3 and 4). CI judges the change, not the whole repository.

**Dependency audit.** It audits the head and the base, and fails only on an advisory the head has and the base has not. An advisory is a package plus its id or one of its aliases. A package the change adds or upgrades into a known vulnerability fails. Advisories already in the base show as a notice with their count and a list. The base is audited only when the change touches a dependency file. Otherwise the base result is the head result, so most runs audit once. Python reads tracked requirements files, else a tracked uv.lock (exported with uv, audited without installing), else the installed environment. Node reads package-lock.json. A new high or critical advisory fails and a new lower one warns, as the old high threshold did. No base on a first push: report only. A base it cannot audit: NOT CHECKED.

**Semgrep.** It scans only the files the change adds, copies, modifies or renames. Without a base it scans the whole tree. With nothing to scan it writes an empty report and the gate runs as usual. The gate itself is unchanged.

**Red on base (F-142).** When the change has test files to run and none of them could run on the base copy, red_on_base.py says NOT CHECKED and exits 3. Before, it said PASS. A bug fix in that state still fails. One file that ran decides as before.

**Verdict.** A check that could not decide shows as NOT CHECKED with a warning. It does not pass and it does not fail the run. A failed step stays a failure.

Promotion writes 6 files. promotion/manifest.json lists them with hashes. proposed-changes.md says what each one does. red_on_base.py was never a Stable file. It is in the payload because the new workflow and the new exit 3 must land together: the 0.7.7 workflow would read exit 3 as a failure.

## Measurements

| What | Before (0.7.7) | After (0.7.8) |
|---|---|---|
| Semgrep on HermesAirflow, whole tree, 3517 files | 25.3 minutes | only without a base |
| Semgrep on five recent Airflow pull requests, 1 to 3 files each | 25.3 minutes each | 35 to 37 seconds each |
| Findings in the touched files, five pull requests | 3 | the same 3 |

Semgrep 1.179.0 in a throwaway WSL venv, the workflow's flags, 2 jobs like a GitHub runner, on a read only clone at 21ba3db2. The after time is mostly loading the rule packs. Both runs read the same files and the findings match line for line. The venv and the clone are deleted. See evidence/semgrep-airflow-measurement.json.

Dependency audit on real history, with real pip-audit 2.10.1 and npm audit. See evidence/real-audit-runs.json.

| Change | 0.7.7 step | 0.7.8 step |
|---|---|---|
| VextrumBackend fa7c28e adds openpyxl | fails on 8 old advisories (16 rows) | passes, 8 already in the base listed |
| VextrumBackend e8b5b2d, docs only | fails on the same 8 | passes, audits once |
| KairosProposalAgent 45a17d9 changes uv.lock | audits the runner's environment, not the lock | audits the exported lock: 0 advisories, the one unpinned private package named |
| VextrumFrontend b025309 changes package-lock.json | fails on old high advisories | passes, 6 old listed, 3 new low or moderate dompurify advisories warned |

## Evidence

- Release evals: 486 of 486 checks pass (test_ci_templates 425, test_red_on_base 61) on a copy of main with the payload installed. 4 skips with a reason: no semgrep or bandit here, no directory symlink. See evidence/release-evals.json and run_release_evals.py.
- The new tests run the workflow steps themselves, with stand ins for pip-audit, uv, npm and Semgrep that answer from a fixture of advisories per version: D0 to D15, S1 to S3, red on base exit codes, Verdict V0 to V4, and R17.
- Bug backs on a copy: 11 fixes taken out one at a time, and each turned named checks red. See evidence/bug-backs.json.
- Full run_all with the payload installed: 7291 checks, 0 failed. 122 rows pass and 7 skip with a reason. Two rows are not green:
  - The card check shows 33 problems, because cards quote files this release changes: 24 drifted claims in 8 cards, 5 sections of the new release notes, 4 generated files. That is the card refresh every release needs after promotion.
  - test_review timed out at 900 seconds inside run_all under load. Alone, on a copy with the payload, it passed 235 of 235.
- Promotion dry run on a scratch copy: exit 3, ready for approval, 6 of 6 hashes match. See evidence/promotion-dry-run.json.

## Risks

- The before hashes are of the files in the owner's working tree today (CRLF). If git rewrites line endings in a target first, promotion refuses with "Target changed".
- A project audited in its installed environment (HermesAirflow today) is NOT CHECKED when its dependency files or eg-ci.yml change. The base environment cannot be rebuilt in the job.
- When the change touches a dependency file the audit runs twice. pip-audit resolves requirements in a temporary environment, so that run is slower (53 seconds against 39 on VextrumBackend). No Actions cache was added; pip-audit's own cache is shared by the two runs.
- A uv.lock line without a version pin (a git or path package) is not audited. It is named in the log.
- Semgrep still cannot see a new finding in an unchanged file caused by a change elsewhere. The gate could not block that before either.
- The 0.7.7 workflow with the 0.7.8 red_on_base.py would read NOT CHECKED as a failure. Move the pin and rerun setup together.
- Checked by the builder only, with no outside review. Not run on GitHub (Actions billing is stopped).

## What the owner runs

From the repository root:

```
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-09-diff-scoped-checks -Approve -ApprovedBy Sebastian
```

The release gate runs at -Approve. It was not run in the dry run.

## After promotion

1. Refresh the cards: re-read and ack the 24 drifted claims in tool-eg-ci-workflow, tool-red-on-base, lesson-check-must-be-seen-red, rule-bug-fix-carries-red-on-parent-test, tool-secret-scan, rule-eg-model-mapping-changes-gated, rule-sql-from-bound-parameters and tool-promote-and-rollback. Cover the five sections of the 0.7.8 release notes and build. The card check must then show 0 problems.
2. Run tools/init.ps1 again in each product repository and move the Earned Green pin.
3. Record F-142 as fixed in the ledger.
