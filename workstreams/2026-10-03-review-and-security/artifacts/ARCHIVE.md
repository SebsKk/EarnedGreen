# Archive of removed files

On 2026-10-08 the owner asked for this stream to be cleaned up. The files below were removed from the tree. Git keeps every one of them. Paths in the table are under `workstreams/2026-10-03-review-and-security/artifacts/`.

To restore one file, run this from the repository root with the hash from the table. The hash is the last commit that holds the file.

```
git show <hash>:workstreams/2026-10-03-review-and-security/artifacts/<file> > workstreams/2026-10-03-review-and-security/artifacts/<file>
```

## Old handoff

The long handoff that grew from 2026-10-06 to 2026-10-08 was replaced by a short one. The old text is in commit `866a200`:

```
git show 866a200:workstreams/2026-10-03-review-and-security/HANDOFF.md
```

The Claude return note and its state file of 2026-10-08 are in the table below.

## AI comparison study: parked

The owner parked the study on 2026-10-08. Two runs started. Both halted with no outputs.

| Run | What happened | Outputs |
| --- | --- | --- |
| First run, 120 second stages | Halted by its own time limit before any code was written. | 0 files written, 0 checks run, 0 accepted outputs |
| Second run, 600 second stages, campaign `51576e6168074626b47936117fa225b6` | Halted by the owner for the handover to Claude. One task message arrived and was never passed on. Whether the provider side also stopped was not verified. | 0 files written, 0 checks run, 0 accepted outputs |

Neither run may resume. No third run will start. The study files lived in a temporary folder outside the repository. The proposal and the handover state file are in the table below. Measurement now comes from real rollout results (catches, misses and false alarms) and the existing history replay.

## Removed files

118 files, 59,730 lines.

| File | Last commit | Lines | What it was |
| --- | --- | --- | --- |
| `backend-branch-verification-20261007.json` | `f448ab1` | 143 | Verification record, VextrumBackend branch preparation. |
| `backend-entrypoint-controls-20261007.json` | `f448ab1` | 174 | Control run results, VextrumBackend branch preparation. |
| `backend-fixture-controls-20261007.json` | `f448ab1` | 143 | Control run results, VextrumBackend branch preparation. |
| `backend-publication-package-20261007.json` | `f448ab1` | 137 | Package file list, VextrumBackend branch preparation. |
| `backend-publication-package-20261007.md` | `f448ab1` | 37 | File list for the VextrumBackend branch publication. Summarised in rollout-progress-20261007.md. |
| `backend-readiness-20261007.json` | `f448ab1` | 66 | Readiness check, VextrumBackend branch preparation. |
| `claude-return-handoff-20261008.md` | `866a200` | 33 | Handover note to Claude on 2026-10-08. Replaced by the new HANDOFF.md. |
| `claude-return-state-20261008.json` | `866a200` | 81 | Study and scanner state at the 2026-10-08 handover, with campaign ids. The study is parked. |
| `codex-builder-followup-20261006.md` | `ec5d51c` | 79 | Builder checkpoint of 2026-10-06. Superseded by later checkpoints. |
| `codex-guidance-audit-20261006.json` | `ec5d51c` | 1166 | Machine list of 153 guidance classifications from 2026-10-06. |
| `commit-package-20261006.md` | `ec5d51c` | 49 | File list for the 2026-10-06 repair commit. The commit is in history. |
| `implementation-checkpoint-20261007.md` | `a3b43dc` | 38 | Checkpoint of 2026-10-07. Superseded. |
| `implementation-independent-review-20261007.json` | `c997951` | 23 | Outside verifier review of the 2026-10-07 checkpoint. |
| `inventory-aggregation-attempts-20261007.json` | `6d32734` | 75 | Log of every attempt, failed ones included, client inventory collector test. |
| `inventory-aggregation-cleanup-20261007.json` | `6d32734` | 8 | Proof temporary databases and files were removed, client inventory collector test. |
| `inventory-aggregation-environment-20261007.json` | `6d32734` | 31 | Test machine setup, client inventory collector test. |
| `inventory-aggregation-independent-review-20261007.json` | `6d32734` | 247 | Outside verifier review of the results, client inventory collector test. |
| `inventory-aggregation-oracle-20261007.json` | `6d32734` | 477 | Expected answers fixed before the run, client inventory collector test. |
| `inventory-aggregation-preexecution-review-20261007.json` | `6d32734` | 74 | Review of the run plan before the run, client inventory collector test. |
| `inventory-aggregation-registration-20261007.json` | `6d32734` | 619 | Planned run written down before it ran, client inventory collector test. |
| `inventory-aggregation-relay-cleanup-20261007.json` | `6d32734` | 48 | Proof the relay helpers were removed, client inventory collector test. |
| `inventory-aggregation-results-20261007.json` | `6d32734` | 430 | Raw results of the run, client inventory collector test. |
| `inventory-database-timeout-controls-20261007.md` | `781b6a8` | 33 | First real database timeout attempt, which did not finish. Closed by inventory-framed-database-controls-20261007.md. |
| `inventory-database-timeout-failures-20261007.json` | `781b6a8` | 598 | Failures of the first attempt, first real database timeout test. |
| `inventory-database-timeout-registration-20261007.json` | `781b6a8` | 792 | Planned run written down before it ran, first real database timeout test. |
| `inventory-database-timeout-transport-registration-20261007.json` | `781b6a8` | 159 | Planned run written down before it ran, first real database timeout test. |
| `inventory-database-timeout-transport-results-20261007.json` | `781b6a8` | 772 | Raw results of the run, first real database timeout test. |
| `inventory-framed-adapter-results-20261007.json` | `9f42e3c` | 4612 | Raw results of the run, framed transport and database test. |
| `inventory-framed-database-results-20261007.json` | `4b92924` | 3612 | Raw results of the run, framed transport and database test. |
| `inventory-framed-proxy-results-20261007.json` | `9f42e3c` | 1548 | Raw results of the run, framed transport and database test. |
| `inventory-framed-transport-controls-20261007.md` | `9f42e3c` | 29 | Transport only checks before the real database retry. Summarised in inventory-framed-database-controls-20261007.md. |
| `inventory-integration-attempts-20261007.json` | `68b719f` | 81 | Log of every attempt, failed ones included, inventory guard test with a real database. |
| `inventory-integration-cleanup-20261007.json` | `68b719f` | 8 | Proof temporary databases and files were removed, inventory guard test with a real database. |
| `inventory-integration-environment-20261007.json` | `68b719f` | 31 | Test machine setup, inventory guard test with a real database. |
| `inventory-integration-independent-review-20261007.json` | `68b719f` | 564 | Outside verifier review of the results, inventory guard test with a real database. |
| `inventory-integration-preexecution-review-20261007.json` | `68b719f` | 23 | Review of the run plan before the run, inventory guard test with a real database. |
| `inventory-integration-registration-20261007.json` | `68b719f` | 353 | Planned run written down before it ran, inventory guard test with a real database. |
| `inventory-integration-relay-cleanup-20261007.json` | `68b719f` | 41 | Proof the relay helpers were removed, inventory guard test with a real database. |
| `inventory-integration-results-20261007.json` | `68b719f` | 534 | Raw results of the run, inventory guard test with a real database. |
| `inventory-integration-source-provenance-20261007.json` | `68b719f` | 57 | Where each tested source came from, inventory guard test with a real database. |
| `inventory-permission-cleanup-20261007.json` | `8e495ad` | 8 | Proof temporary databases and files were removed, database permission test. |
| `inventory-permission-environment-20261007.json` | `8e495ad` | 31 | Test machine setup, database permission test. |
| `inventory-permission-independent-review-20261007.json` | `8e495ad` | 88 | Outside verifier review of the results, database permission test. |
| `inventory-permission-oracle-20261007.json` | `8e495ad` | 245 | Expected answers fixed before the run, database permission test. |
| `inventory-permission-preexecution-review-20261007.json` | `8e495ad` | 55 | Review of the run plan before the run, database permission test. |
| `inventory-permission-proxy-cleanup-20261007.json` | `8e495ad` | 62 | Proof the proxy helpers were removed, database permission test. |
| `inventory-permission-registration-20261007.json` | `8e495ad` | 284 | Planned run written down before it ran, database permission test. |
| `inventory-permission-rejected-review-20261007.json` | `8e495ad` | 30 | First review that was rejected, kept for the record, database permission test. |
| `inventory-permission-resource-intent-20261007.json` | `8e495ad` | 6 | Planned resources for the run, database permission test. |
| `inventory-permission-results-20261007.json` | `8e495ad` | 150 | Raw results of the run, database permission test. |
| `inventory-postgres-cleanup-20261007.json` | `f448ab1` | 28 | Proof temporary databases and files were removed, PostgreSQL test. |
| `inventory-postgres-controls-20261007.json` | `f448ab1` | 167 | Control run results, PostgreSQL test. |
| `inventory-python-controls-20261007.json` | `f448ab1` | 113 | Control run results, Python sign in test. |
| `inventory-raw-perl-transport-results-20261007.json` | `9f42e3c` | 1255 | Raw results of the run, raw transport test, which failed. |
| `inventory-timeout-controls-20261007.md` | `75e0d13` | 27 | Timeout checks with invented adapters. Summarised in inventory-framed-database-controls-20261007.md. |
| `inventory-timeout-independent-review-20261007.json` | `75e0d13` | 73 | Outside verifier review of the results, timeout test with invented adapters. |
| `inventory-timeout-preexecution-review-20261007.json` | `75e0d13` | 23 | Review of the run plan before the run, timeout test with invented adapters. |
| `inventory-timeout-registration-20261007.json` | `75e0d13` | 27 | Planned run written down before it ran, timeout test with invented adapters. |
| `inventory-timeout-rejected-review-20261007.json` | `75e0d13` | 38 | First review that was rejected, kept for the record, timeout test with invented adapters. |
| `inventory-timeout-results-20261007.json` | `75e0d13` | 118 | Raw results of the run, timeout test with invented adapters. |
| `inventory-timeout-supervisor-20261007.json` | `75e0d13` | 9 | Run supervisor log, timeout test with invented adapters. |
| `inventory-tracked-cli-results-20261007.json` | `4b92924` | 316 | Raw results of the run, tracked command line test. |
| `p0-independent-adjudication-20261007.json` | `a1f3fa8` | 1058 | Verifier verdicts, P0 mechanism comparison. |
| `p0-mechanism-observations-20261007.json` | `a1f3fa8` | 1742 | Raw observations, P0 mechanism comparison. |
| `p0-mechanism-registration-20261007.json` | `a1f3fa8` | 797 | Planned run written down before it ran, P0 mechanism comparison. |
| `p0-mechanism-summary-20261007.json` | `a1f3fa8` | 276 | Summary numbers, P0 mechanism comparison. |
| `promotion-commit-package-076-20261007.md` | `a3b43dc` | 49 | File list for the 0.7.6 promotion commit. The commit is in history. |
| `promotion-commit-package-20261006.md` | `7503370` | 63 | File list for the 0.7.5 promotion commit. The commit is in history. |
| `promotion-independent-076-20261007.json` | `a3b43dc` | 83 | Outside verifier review of the 0.7.6 payloads. |
| `promotion-owner-step-076-20261007.md` | `a3b43dc` | 40 | Owner step before the 0.7.6 promotion. Done, see promotion-status-076-20261007.md. |
| `promotion-status-076-20261007.json` | `a3b43dc` | 99 | Status record, Stable 0.7.6 promotion. |
| `promotion-status-20261006.md` | `c997951` | 31 | Status of the 0.7.5 promotion. Superseded by 0.7.6. |
| `publication-receipt-076-20261007.json` | `f448ab1` | 97 | Receipt for publishing 0.7.6. The commit is in history. |
| `rollout-076-readiness-review-20261007.json` | `a3b43dc` | 19 | Readiness review, product rollout. |
| `rollout-candidate-076-plans-20261007.json` | `a3b43dc` | 751 | Setup plans per product repository, product rollout. |
| `rollout-deployment-conditions-20261007.json` | `c997951` | 404 | Deployment conditions per repository, product rollout. |
| `rollout-installed-076-plans-20261007.json` | `a3b43dc` | 751 | Setup plans per product repository, product rollout. |
| `rollout-publication-receipts-20261007.json` | `a1f3fa8` | 27 | Publication receipts, product rollout. |
| `rollout-setup-plans-20261007.json` | `c997951` | 782 | Setup plans per product repository, product rollout. |
| `scanner-bandit-gate-evidence.json` | `c997951` | 69 | Machine evidence, Bandit gate check. |
| `scanner-bandit-parse-failure-before.json` | `c997951` | 12 | Failure seen before the fix, Bandit gate check. |
| `scanner-boundary-controls-20261007.json` | `6b68aab` | 7724 | Control run results, scanner boundary checks. |
| `scanner-checkpoint-evidence-index-20261007.json` | `6b68aab` | 95 | Evidence index, scanner checkpoint. |
| `scanner-control-registrations-20261007.json` | `6b68aab` | 3497 | Planned runs written down before they ran, scanner control runs. |
| `scanner-coverage-control-registration-20261007.json` | `75e0d13` | 37 | Planned run written down before it ran, scanner coverage diagnosis. |
| `scanner-coverage-control-results-20261007.json` | `75e0d13` | 54 | Raw results of the run, scanner coverage diagnosis. |
| `scanner-coverage-diagnosis-20261007.md` | `75e0d13` | 15 | Diagnosis of four excluded files. Summarised in scanner-generic-correction-20261007.md. |
| `scanner-coverage-diagnostic-20261007.json` | `75e0d13` | 154 | Diagnostic results, scanner coverage diagnosis. |
| `scanner-coverage-independent-design-20261007.json` | `75e0d13` | 113 | Verifier design notes, scanner coverage diagnosis. |
| `scanner-fictional-mount-comparison.json` | `c997951` | 24 | Comparison results, scanner speed and coverage measurement. |
| `scanner-final-scoped-verification-20261007.json` | `6b68aab` | 4371 | Verification record, final scoped scanner check. |
| `scanner-generic-controls-20261007.json` | `6b68aab` | 7215 | Control run results, generic scanner correction. |
| `scanner-generic-correction-20261007.patch` | `6b68aab` | 56 | Patch of the temporary scanner correction. The 0.7.7 package holds the payload. |
| `scanner-native-product-independent-review-20261007.json` | `6e662e5` | 149 | Outside verifier review of the results, native scan of the largest Portal file. |
| `scanner-native-product-measurement-20261007.md` | `6e662e5` | 21 | Scan timing of the largest Portal file. Summarised in scanner-native-remaining-measurement-20261007.md. |
| `scanner-native-product-preexecution-review-20261007.json` | `6e662e5` | 30 | Review of the run plan before the run, native scan of the largest Portal file. |
| `scanner-native-product-private-artifact-cleanup-20261007.json` | `6e662e5` | 19 | Proof private temporary files were removed, native scan of the largest Portal file. |
| `scanner-native-product-registration-20261007.json` | `6e662e5` | 64 | Planned run written down before it ran, native scan of the largest Portal file. |
| `scanner-native-product-results-20261007.json` | `6e662e5` | 106 | Raw results of the run, native scan of the largest Portal file. |
| `scanner-native-product-rule-provenance-20261007.json` | `6e662e5` | 15 | Where each rule came from, native scan of the largest Portal file. |
| `scanner-native-product-source-screen-20261007.json` | `6e662e5` | 27 | Screen of which files were safe to scan, native scan of the largest Portal file. |
| `scanner-native-remaining-case-evidence-20261007.json` | `35db868` | 2313 | Per case evidence, native scan of eight Airflow files. |
| `scanner-native-remaining-independent-review-20261007.json` | `35db868` | 529 | Outside verifier review of the results, native scan of eight Airflow files. |
| `scanner-native-remaining-preexecution-review-20261007.json` | `35db868` | 48 | Review of the run plan before the run, native scan of eight Airflow files. |
| `scanner-native-remaining-registration-20261007.json` | `35db868` | 159 | Planned run written down before it ran, native scan of eight Airflow files. |
| `scanner-native-remaining-results-20261007.json` | `35db868` | 1003 | Raw results of the run, native scan of eight Airflow files. |
| `scanner-native-remaining-source-screen-20261007.json` | `35db868` | 198 | Screen of which files were safe to scan, native scan of eight Airflow files. |
| `scanner-no-git-ignore-profile.json` | `c997951` | 7 | Speed profile, scanner speed and coverage measurement. |
| `scanner-performance-selection.json` | `c997951` | 79 | Choice of files to measure, scanner speed and coverage measurement. |
| `scanner-process-profile.json` | `c997951` | 152 | Speed profile, scanner speed and coverage measurement. |
| `scanner-real-sql-helper-evidence.json` | `c997951` | 19 | Machine evidence, scanner speed and coverage measurement. |
| `scanner-signal-adjudication-20261007.json` | `64a0b2d` | 2977 | Verifier verdicts, scanner signal review. |
| `scanner-simple-rule-performance.json` | `c997951` | 16 | Speed measurement, scanner speed and coverage measurement. |
| `scanner-sql-performance-isolated-largest.json` | `c997951` | 9 | Measurement of the largest file, scanner speed and coverage measurement. |
| `scanner-sql-rule-profile.json` | `c997951` | 22 | Speed profile, scanner speed and coverage measurement. |
| `scanner-tiny-rule-performance.json` | `c997951` | 10 | Speed measurement, scanner speed and coverage measurement. |
| `suffix-registry-audit-20261006.json` | `ec5d51c` | 36 | Raw data of the email suffix check. Summarised in email-suffix-audit-20261006.md. |
| `workflow-outcome-study-proposal-20261007.md` | `c997951` | 39 | Proposal for the AI comparison study. Parked by the owner on 2026-10-08. |

## Stable 0.7.7 candidate package: history moved out

On 2026-10-09 the 0.7.7 candidate package was cut from 611 files to the files promotion and its evals need. The paths below are under `Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/`. Promotion, the release evals and the tests read none of them. The hash is the last commit that changed the path, so it still holds it.

To restore one path, run this from the repository root. Some files sit deep in folders, so turn on long paths first.

```
git -c core.longpaths=true checkout <hash> -- Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/<path>
```

| Path | Files | Last commit | What it was |
| --- | --- | --- | --- |
| `evidence/preceding-pending-package/` | 257 | `eb99b54` | Full copy of the earlier pending package, kept inside the new one. Nested copies of older evidence. |
| `evidence/preceding-pending-package-provenance.json` | 1 | `eb99b54` | Hash list for that copy. |
| `report-draft.md` | 1 | `eb99b54` | Byte for byte the same as the old report.md. |
| `INTEGRATION-DRAFT.md` | 1 | `eb99b54` | Draft note from before the package was finished. |
| `release-notes-draft.md` | 1 | `eb99b54` | Draft release notes. Replaced by the release notes in the payload. |
| `artifact-index.json` | 1 | `eb99b54` | Hash index of the old 611 file layout. |
| `evidence/receipts/` | 84 | `54561e0` | Run receipts of earlier steps. |
| `evidence/historical-runners/` | 10 | `54561e0` | Earlier run scripts tied to one machine. Replaced by evidence/maintained/run_digest_controls.py. |
| `evidence/public-history/` | 21 | `54561e0` | Earlier parser runs and mutation runs. |
| `evidence/original-candidate-before-expansion/` | 37 | `54561e0` | The candidate as it stood before it was expanded. |
| `evidence/preceding-digest05-publication02/` and `03/` | 4 | `eb99b54` | Earlier publication screens. Replaced by evidence/current-publication/. |
| `evidence/publication/` and `evidence/publication-checks/` | 14 | `eb99b54`, `54561e0` | Earlier publication screens and their checks. |
| `evidence/pdf-review/` and the six `evidence/pdf-*.json` files | 21 | `54561e0`, `eb99b54`, `9420ada` | Reviews of the old report PDF. The report and its PDF were rewritten on 2026-10-09. |
| `evidence/candidate-metadata-before/` | 7 | `54561e0` | Package metadata before the expansion. |
| `evidence/portable-evals.json`, `evidence/portable-evals-before-final-package.json` and four `*-historical-before-final-package.json` files | 6 | `9420ada` | Earlier eval reports and reviews. Replaced by the two eval reports promotion reads. |
| `evidence/promotion-preview.json` | 1 | `9420ada` | Old promotion preview. Replaced by the dry run of 2026-10-09. |
