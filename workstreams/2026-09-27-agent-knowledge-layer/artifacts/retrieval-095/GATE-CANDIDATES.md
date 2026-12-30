# Gate candidates: which card checks can become gates

Input: gate-candidates.json, 70 practice cards with their mechanical checks and how often agents opened them in graded runs.
Full result with a reason per card: gate-classification.json in this folder.

Code read: awbp/pre_submit_gate.py, awbp/harness_checks.py, awbp/verification_loop.py, awbp/awbp.py, START-HERE.md. For cards about paid benchmark runs I also read the benchmark gates in Evals/tools (run-benchmark-stage.ps1, fixture-admission.ps1, check-secret-hygiene.ps1).

## Classes

| Class | Meaning | Cards |
|---|---|---:|
| A | Already enforced by the gate or the harness | 20 |
| B | Could be a new gate on any repository, with no task knowledge | 14 |
| C | Depends on the task's content, so it stays guidance | 24 |
| D | Checkable only if the final report has a fixed shape | 12 |

## A. Already enforced (20)

The gate and harness already cover the completion side well: re-running checks, requirement proof, protected files, frozen suites, findings, consumer sweeps.

* deadend-agent-authored-checks: _coverage records each check's provenance.
* deadend-agent-transcribed-evidence: _verification_loop re-runs the suite and writes harness_evidence.
* deadend-single-reference-oracle-wide-rework: _coverage names unverified dimensions.
* finding-forcing-loop-hard-families: verify_suite_integrity, verify_external_anchor, _verify_check_files pin a declared derived suite. Derive itself never runs automatically.
* finding-silent-defect-rate-medi-ny: gate re-run plus _requirement_proof plus stale checks in task_verdicts.
* lesson-admit-fixture-before-paid-runs: Assert-FixtureAdmission (benchmark runner).
* lesson-attack-the-suite-with-a-witness: cmd_adversary writes adversary-report.json. The adversary stays optional.
* rule-analyze-change-impact: _check_symbol_sweep. Python def and class only.
* rule-canary-call-before-paid-comparison: canary gate in run-benchmark-stage.ps1.
* rule-completion-checklist and rule-keep-state-resumable: _continuity. It checks that a next action exists, not that there is exactly one.
* rule-empty-check-suite-is-not-evidence: verify_suite_integrity, _lean_runs_missing, _verification_runs.
* rule-findings-close-by-proof-not-prose: _check_finding.
* rule-no-completion-without-proof, rule-prove-every-ledger-requirement, rule-requirement-ledger, rule-verdicts-need-evidence: _requirement_proof, _requirement_row, _ledger_structure, _ambiguities.
* rule-protect-existing-test-files: _protected_files, _protected_anchor, _anchored_profile.
* rule-reexecution-not-reported-green: run_suite and _verify_command_entry at gate time.
* rule-verify-final-state: harness_evidence lists each check and verdict.

Where an A card also asks the agent's prose report to say something (name weak proofs, name carried warnings), that part is not checked.

## B. New gates that work on any repository (14)

* Secret scan (rule-never-expose-secrets, lesson-run-artifacts-can-leak-credentials). Scan changed files and .agentic for credential names and token patterns. Reuse the patterns in check-secret-hygiene.ps1. Risk of false alarms: medium, from fake keys in tests. Needs an allowlist.
* New tests must fail on the old code (lesson-check-must-be-seen-red, lesson-independent-audit-finds-defects). Run each added test file, and each finding's resolution command, inside the baseline snapshot and require a failure by assertion. Today only admitted checks get this; a new repository test file, the path START-HERE.md recommends, never does. Risk: medium, because import errors and regression guards need their own class.
* Production build for frontend changes (rule-frontend-real-browser-flow). When the change touches frontend sources, run the build script. Risk: medium (env vars, slow builds). Driving the flow stays guidance.
* Valid variant warning (finding-diff-derived-predicates-narrow, finding-valid-variant-kills-format-pinning). Read valid_variant_refs from each derived check's pins file and copy the warning into the gate result. Risk: very low.
* Full fingerprint around harness runs (lesson-running-a-suite-is-not-a-read). Hash every file, ignored ones included, before and after init, check and gate runs. Risk: medium from build outputs, which should be notes.
* Evidence files hashed when recorded (lesson-evidence-write-once). Store sha256 at awbp evidence time; the gate compares. Risk: low.
* Strategy declared before work (rule-no-default-execution-strategy). Warn when undeclared or declared after the first edit. A warning only, per owner decision 42.
* Permission rule lint (rule-claude-code-permission-rules-use-edit-read). Flag Write, NotebookEdit, Glob or MultiEdit path rules in .claude settings. Risk: very low.
* Benchmark runner only, not any repository: refuse a main stage when the bare canary is at the ceiling (lesson-easy-tasks-cannot-show-lift), when no fresh passing preflight record exists (rule-preflight-environment-before-paid-runs), or when an arm workspace holds a grader or expected output file by hash (lesson-keep-checks-hidden-from-compared-arms).

## C. Task-specific, stays guidance (24)

These need the task's own inputs, parsers, numbers or domain: empty results, I/O failures, parsers, open or closed value sets, ambiguous values, resumable jobs, integration paths, whole-chain tests, unseen inputs, regex near misses, caps, under-counting, capability triggers, endpoint resolution, conventions, style counts, envelope guards, refactor differentials, calibration pairs.

Note: several of the most opened cards are here (lesson-empty-result-is-not-a-pass 39, lesson-instrument-wrong-more-than-work 29, rule-validate-the-validator-first 26, rule-validate-integrated-path 26, rule-make-io-failures-loud 25, lesson-trace-the-whole-chain 23). The harness already has the machinery to enforce some of them once the agent declares the task-specific part: _calibration for a registered good and hollow pair, _check_differential for a declared differential, _check_derived for declared guards. So the gap is declaring that part, not missing gate code.

## D. Needs a standard report (12)

* lesson-lead-the-report-with-the-gap: first field unverified, compared with coverage_manifest and requirement_proof weak.
* lesson-numbers-need-their-query and lesson-state-a-numbers-scope: numbers tied to fact_ledger ids, each total with source_layer and filters.
* lesson-passing-your-own-target-is-not-evidence: visible_to_worker per check.
* lesson-model-agreement-is-not-evidence: decisions with provenance, agreed_by and satisfied_by.
* lesson-dollar-figures-are-estimates: basis per cost figure.
* rule-report-failures-and-skips: failed and skipped counts, compared with the runner output.
* rule-bound-automation: a loop manifest with stop_condition and max_turns.
* rule-keep-a-workstream-log: next action and files touched per repository as fixed sections.
* rule-single-writer-for-result-artifacts: rows_written in the run record.
* lesson-single-trial-not-verdict and finding-loop-floor-at-bare-canary: trials per arm with scores, min beside mean, a variance band fixed before the runs.

## What to build first

Ranked by how often agents needed the card and how bad the failure is, against the cost.

1. Secret scan of the change and .agentic (B, opened 9). Worst failure in the set, low cost, one scanner for two cards.
2. New tests must fail on the old code (B, opened 19). Closes the main hole in the green: a test that cannot fail. Medium cost, uses the existing baseline snapshot.
3. Report leads with the gap (D, opened 24). Low cost once a report file exists, because the gate already knows the unverified list.
4. Production build for frontend changes (B, opened 20). Medium cost; start as a warning.
5. Numbers tied to their query and scope (D, opened 37 together). High demand, but needs the report standard first and a careful number scanner.
6. Valid variant warning for derived pins (B, opened 6). Almost free.
7. Full fingerprint around harness runs (B, opened 3). Protects the user's repository.
8. Evidence files hashed when recorded (B, opened 2). Small change in existing code.
9. Benchmark runner refusals: canary at ceiling, no fresh preflight, graders visible to arms (B, opened 23 together). Cheap, but benchmark scope only.
10. Trials per arm with min and a fixed band in campaign summaries (D, opened 18).
11. Failure and skip counts matched to the runner (D, opened 3). Parsing cost per framework.
12. Permission rule lint and strategy timing warning (B, opened 0). Trivial, low demand.

A report standard (one .agentic/report.json with unverified, numbers, totals, checks and tests fields) would unlock most of the D class at once, so items 3, 5, 10 and 11 share one piece of groundwork.
