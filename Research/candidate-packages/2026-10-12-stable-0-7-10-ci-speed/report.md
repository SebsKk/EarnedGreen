# Stable 0.7.10 candidate: CI speed and clarity

Ready for the owner to approve. Built on 2026-10-12 from main (Stable 0.7.9, d652036) on branch eg/ci-speed. Nothing is promoted. Only the shared CI workflow and what it needs change.

## What changes

All in the shared workflow eg-required.yml; a caller moves its pin and nothing else. Each new behaviour is on by default with an input to turn it off.

1. **Docs only fast path** (docs-only-fast-path). A pull request or merge queue change touching only *.md, *.markdown, *.rst, docs/** or images skips the install, tests, type check, lint, dependency audit, SAST and migration check. The Verdict shows them as SKIPPED with the reason and passes. Gitleaks, the Earned Green secret scan (home paths included), client identifiers, dependency names, test integrity and red on base still run. A push runs everything.
2. **Test selection** (test-selection). On a pull request, awbp/test_select.py (built on eg/test-select, 82521d7, merged) picks the test files; a pytest plugin loaded through PYTEST_ADDOPTS deselects the rest, with EG_TEST_SELECTION=1 set; NONE skips the tests; a missing or failing selector, a push and the merge queue run every test. The reason is in the log and the job summary.
3. **Inline results** (inline-results). Annotations for findings with a file and a line (gitleaks, Earned Green secret scan, test integrity, Semgrep and Bandit on added lines), at most 10 errors and 10 warnings per step (GitHub's limit), the rest in the log; client identifiers, dependency names and the SAST gate's blocking lines already annotate themselves and are not repeated. One SARIF file per scanner in the workflow artifact eg-sarif. Code scanning upload is not used: gh api repos/Hermes-Intelligence/VextrumBackend/code-scanning/analyses answers 403 "Code Security must be enabled for this repository" (private repositories need GitHub Advanced Security), so upload-sarif is not called.
4. **Dependency caches** (dependency-cache). actions/cache restore before the install and save after the scanners (always), for pip, the audit's pip cache, npm, yarn, pnpm and uv, keyed on the lock and requirement files and the workflows. A miss installs as before.
5. **Parallel jobs: not adopted.** Measured from the warm trial runs' step times (evidence/trial/split-estimate.txt), a tests job and a scanners job side by side plus a verdict job would save 5 to 40 seconds a run and add 1 or 2 billed minutes a run (each job is billed rounded up to a whole minute):

| repository | one job: wall, billed | split: wall, billed | saved |
|---|---|---|---|
| VextrumBackend | 99 s, 2 min | 72 s, 3 min | 27 s |
| HermesPortal | 105 s, 2 min | 90 s, 4 min | 15 s |
| HermesAirflow | 216 s, 4 min | 176 s, 6 min | 40 s |
| ArtificialIntelligence | 405 s, 7 min | 378 s, 9 min | 27 s |
| VextrumDataFlow | 66 s, 1 min | 61 s, 3 min | 5 s |
| VextrumFrontend | 217 s, 4 min | 209 s, 6 min | 8 s |
| KairosProposalAgent | 86 s, 2 min | 66 s, 3 min | 20 s |

So the workflow stays one job named eg-required, the check callers see stays "eg / eg-required", with the same 13 Verdict rows and pass rules (NOT CHECKED stays a warning, only for red on base and the dependency audit). Read only token, the one passed secret and the timeout are kept. Every new action is pinned to a full commit sha with its version in a comment.

Promotion writes 15 files; promotion/manifest.json lists them with hashes and proposed-changes.md says what each does.

## Trials on the seven product repositories

Per repository, in temporary clones: a draft pull request "Trial: Earned Green 0.7.10 CI speed (do not merge)" that only moves the pin (first to e6fdb71, then to 228ddd2 with test selection), rerun once for a warm cache; a stacked draft pull request into that branch with a docs only commit, then a small code change in one module (a low Bandit finding, B110, on an added line, so an annotation shows), the same again warm, and the same with test selection; and a draft control pull request with the same two files on the 0.7.9 pin. No pull request is merged or closed; no default branch was pushed. Wall is run start to end; billed is each job rounded up to a whole minute (the timing API reports 0 billable for this organisation, so minutes are counted from the jobs).

| repo | 0.7.9, same change | 0.7.10 cold | 0.7.10 warm | 0.7.10 with selection | docs only | tests selected | verdict |
|---|---|---|---|---|---|---|---|
| VextrumBackend | [97 s, 2 min](https://github.com/Hermes-Intelligence/VextrumBackend/actions/runs/38181914840) | [80 s, 2 min](https://github.com/Hermes-Intelligence/VextrumBackend/actions/runs/38179689281) | [90 s, 2 min](https://github.com/Hermes-Intelligence/VextrumBackend/actions/runs/38180173733) | [91 s, 2 min](https://github.com/Hermes-Intelligence/VextrumBackend/actions/runs/38181171071) | [19 s, 1 min](https://github.com/Hermes-Intelligence/VextrumBackend/actions/runs/38178801716) | 10 of 27 files; 81 of 196 tests | same 13 rows |
| HermesPortal | [112 s, 2 min](https://github.com/Hermes-Intelligence/HermesPortal/actions/runs/38181925038) | [111 s, 2 min](https://github.com/Hermes-Intelligence/HermesPortal/actions/runs/38179701730) | [77 s, 2 min](https://github.com/Hermes-Intelligence/HermesPortal/actions/runs/38180186733) | [103 s, 2 min](https://github.com/Hermes-Intelligence/HermesPortal/actions/runs/38181186282) | [34 s, 1 min](https://github.com/Hermes-Intelligence/HermesPortal/actions/runs/38178811266) | ALL: no test under the project folder src imports the changed module (the tests live outside src) | same 13 rows |
| HermesAirflow | [220 s, 4 min](https://github.com/Hermes-Intelligence/HermesAirflow/actions/runs/38181935266) | [226 s, 4 min](https://github.com/Hermes-Intelligence/HermesAirflow/actions/runs/38179722747) | [209 s, 4 min](https://github.com/Hermes-Intelligence/HermesAirflow/actions/runs/38180238060) | [177 s, 3 min](https://github.com/Hermes-Intelligence/HermesAirflow/actions/runs/38181197629) | [23 s, 1 min](https://github.com/Hermes-Intelligence/HermesAirflow/actions/runs/38178834851) | 8 of 172 files; 83 of 3653 tests | same 13 rows |
| ArtificialIntelligence | [404 s, 7 min](https://github.com/Hermes-Intelligence/ArtificialIntelligence/actions/runs/38181948738) | [410 s, 7 min](https://github.com/Hermes-Intelligence/ArtificialIntelligence/actions/runs/38179728782) | [404 s, 7 min](https://github.com/Hermes-Intelligence/ArtificialIntelligence/actions/runs/38180279357) | [407 s, 7 min](https://github.com/Hermes-Intelligence/ArtificialIntelligence/actions/runs/38181209476) | [22 s, 1 min](https://github.com/Hermes-Intelligence/ArtificialIntelligence/actions/runs/38178856210) | 15 of 20 files; 220 of 241 tests | same 13 rows |
| VextrumDataFlow | [56 s, 1 min](https://github.com/Hermes-Intelligence/VextrumDataFlow/actions/runs/38181958602) | [69 s, 2 min](https://github.com/Hermes-Intelligence/VextrumDataFlow/actions/runs/38179736092) | [61 s, 1 min](https://github.com/Hermes-Intelligence/VextrumDataFlow/actions/runs/38179966430) | [60 s, 1 min](https://github.com/Hermes-Intelligence/VextrumDataFlow/actions/runs/38181218422) | [18 s, 1 min](https://github.com/Hermes-Intelligence/VextrumDataFlow/actions/runs/38178790569) | 3 of 4 files; 46 of 48 tests | same 13 rows |
| VextrumFrontend | [179 s, 3 min](https://github.com/Hermes-Intelligence/VextrumFrontend/actions/runs/38181969598) | [218 s, 4 min](https://github.com/Hermes-Intelligence/VextrumFrontend/actions/runs/38179743059) | [221 s, 4 min](https://github.com/Hermes-Intelligence/VextrumFrontend/actions/runs/38180247150) | [219 s, 4 min](https://github.com/Hermes-Intelligence/VextrumFrontend/actions/runs/38181229152) | [25 s, 1 min](https://github.com/Hermes-Intelligence/VextrumFrontend/actions/runs/38178869209) | ALL: a Node project | same 13 rows |
| KairosProposalAgent | [102 s, 2 min](https://github.com/Hermes-Intelligence/KairosProposalAgent/actions/runs/38181984301) | [89 s, 2 min](https://github.com/Hermes-Intelligence/KairosProposalAgent/actions/runs/38179749903) | [95 s, 2 min](https://github.com/Hermes-Intelligence/KairosProposalAgent/actions/runs/38180196585) | [96 s, 2 min](https://github.com/Hermes-Intelligence/KairosProposalAgent/actions/runs/38181239677) | [18 s, 1 min](https://github.com/Hermes-Intelligence/KairosProposalAgent/actions/runs/38178882527) | ALL: every test file selected (its tests do not run in eg) | same 13 rows |

The last 0.7.9 runs before the trial (evidence/trial/facts/baseline-079.json): VextrumBackend 78 to 113 s, HermesPortal 120 to 128 s, HermesAirflow 216 to 298 s, ArtificialIntelligence 411 to 425 s, VextrumDataFlow 52 to 56 s, VextrumFrontend 182 to 211 s, KairosProposalAgent 78 to 120 s; billed 1 to 8 minutes. Run to run noise on the same workflow is 10 to 40 seconds (VextrumFrontend's tests and lint steps alone moved by 25 seconds between runs), so differences inside that band are not a result.

What the numbers say:

- **Docs only** is the big win: 18 to 34 seconds and 1 billed minute on every repository, against 56 to 404 seconds and 1 to 7 minutes.
- **Test selection** pays where the test run, not the collection, is the cost: HermesAirflow's tests step went from 88 to 43 seconds (3 billed minutes instead of 4). VextrumBackend ran 81 of 196 tests in the same 16 seconds; ArtificialIntelligence's change reached 15 of 20 test files, so its 330 second suite barely moved. HermesPortal (tests outside the project folder src), VextrumFrontend (Node) and KairosProposalAgent got ALL, as the selector is built to say when unsure.
- **The dependency cache** is about neutral: restore 2 to 13 seconds, installs 0 to 12 seconds shorter. Kept because a miss is today's behaviour and it costs about what it saves.
- **Verdicts**: on the same change every one of the 13 rows equals the 0.7.9 control on all seven repositories (HermesAirflow's dependency audit is NOT CHECKED in both, because its install command names no file). No check went from failing to passing.
- **Annotations**: the check run annotations API shows the inline warning on the changed line in six repositories (VextrumBackend app/synthesis/context.py:229, HermesPortal src/hermes_intelligence/services/ai_meter_canary.py:61, HermesAirflow hermes_intelligence/hermes_tools/processing/change_detection.py:173, ArtificialIntelligence backend/app/space/budget.py:284, VextrumDataFlow pipeline/geo/normalize.py:111, KairosProposalAgent src/kairos_agent/adapter/reservation.py:263). VextrumFrontend has no Python project folder, so Bandit does not run there; its existing lint annotations still show. The eg-sarif artifact is on every run (for example 4613 bytes on VextrumBackend run 38180173733).

## Evidence

- Release evals on an LF scratch clone with the payload installed: evidence/release-evals.json (test_ci_templates 562, test_ci_findings 28, test_test_select 91, test_shared_workflow 22, test_mcp_parity 135; 838 passed, 0 failed; 3 skips: Semgrep and Bandit are not installed here).
- Bug backs on that copy: 25 changes taken back out one at a time (docs only D1 to D6, cache C1 to C3, selection S1 to S7, inline results I1 to I7, shared copy W1 and W2); every one turned named checks red. evidence/bug-backs.json, bug_backs.py. The selector's own 33 bug backs are its author's (eg/test-select).
- run_all with the payload installed: evidence/run-all-with-payload.json (134 rows: 3 FAIL, 1 TIMEOUT, 7 SKIP, 123 PASS; suite checks 7611 passed, 7 failed; wall 903.0s; the 7 failed checks are the two hook suites that fail on main too, the knowledge check's 12 problems are the post promotion card refresh, and test_review times out on main too).
- Promotion dry run: evidence/promotion-dry-run.json (plain dry run exit 3, ready for approval).
- Trials: evidence/trial (the scripts that read the runs through gh, every run's facts, the selector's answer per repository, the split estimate).

## Risks

- Test selection trusts imports. A test that reaches the change some other way is not selected, and an old failure outside the selection does not show on that pull request; the push to the default branch runs every test.
- A repository whose tests run pytest from its own environment (a virtual environment, uv run) cannot import the selection plugin and pytest stops with an error on a pull request with a selection; it sets test-selection: false. None of the seven does this today.
- The selector answers ALL on most real changes that touch configuration, SQL, .github, .earned-green or assets (its author: 21 of 25 recent merge ranges), so the selection win is mainly on pure Python changes.
- Annotations stop at 10 errors and 10 warnings per step; the rest are only in the log and the SARIF artifact.
- The cache key includes the workflow files, so every pin move starts a new cache (it falls back to the newest one through restore-keys).
- The trials pinned 228ddd2; the payload differs from it only in the mcp_exclusions.json entry for ci_findings and in two test files that now skip when pytest cannot start (run_all's sandbox), none of which CI reads.
- The before hashes are the committed LF bytes. If git rewrites line endings in a target first, promotion refuses with "Target changed".

## Release gate

The dry run with -CheckReleaseGate (a fresh LF clone of eg/ci-speed at 20359cb, Git Bash first on PATH) fails 3 checks, and main fails the same ones without this candidate (the gate validates the tree before the payload is installed, and this branch's tree is main plus the candidate package): secret-hygiene 7076 of 7218 with 142 flagged, the same 142 as main (6973 of 7115; F-172, Earned Green's own evidence and run files, unchanged since 0.7.7; one flag this package's test fixture added was removed, so the package adds none); fixture-discrimination 30 of 31 (foreign-platformdirs-539, on main too); awbp-tests 130 of 131 rows, test_review.py timing out at 900 seconds (on main too). A run of main from a shell where bash was not Git Bash also failed security-hooks and the two hook suites; with Git Bash first on PATH they pass. So this promotion passes the gate without a skip only once those three main tree checks pass; until then it needs the owner's gate skip for them, as 0.7.7 to 0.7.9 did for secret-hygiene.

## What the owner runs

From the repository root, once the release gate passes on the tree (see above):

```
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-12-stable-0-7-10-ci-speed -Approve -ApprovedBy Sebastian
```

## After promotion

1. Commit the promotion. Its sha is the new shared workflow commit.
2. Set ci_templates.SHARED_WORKFLOW_SHA to that sha in a follow up commit and run awbp/tests/test_shared_workflow.py.
3. Refresh the cards: ack the claims that quote the changed files (tool-red-on-base, tool-promote-and-rollback, rule-eg-model-mapping-changes-gated), cover the 0.7.10 release notes, build, until the knowledge check shows 0 problems.
4. Move the pin (uses: and earned-green-ref) in the seven product repositories. Close the trial and control draft pull requests and delete their branches (eg/ci-speed-trial, eg/ci-speed-trial-steps, eg/ci-speed-trial-control) when they are no longer needed.
