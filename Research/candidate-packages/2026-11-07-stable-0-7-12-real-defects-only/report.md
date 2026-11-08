# Stable 0.7.12 candidate: real defects only, and a message to the right person

Built on 2026-11-07 from branch eg/real-defects-only (8a99e1f), on top of main (ea526e1c, Stable 0.7.11). Not promoted, not committed, not pushed, not yet approved by the owner.

## Why
The CTO asked through the owner on 6 Nov for a direct Slack message when an Earned Green check fails. The owner added two rules: nothing blocks unless the code has a real defect, and the same failure must not repeat. A read of 88 failed runs from the 30 days to 6 Nov found about 4 in 5 had no real defect, and a red bundle unnoticed since 12 Oct. So the gates changed first and the message was built on them.

## What changes
1. One bar: gate-policy.json and gate_policy.py decide per check, rule and path class. Unlisted blocks, missing blocks everything, malformed fails.
2. Secrets, SAST, test integrity, the dependency audit and red on base each judge what the change caused (table in the release notes).
3. Bars from the base, exemptions from the change, listed.
4. A check that could not run: one SETUP line, NOT CHECKED rows, job stays red.
5. The constant proof is removed; a false alarm clears on its line with eg-reason.
6. Notifier: job eg-notify on a red run only, a weekday sweep and one open list issue per repository, the bundle reports the same way.
7. Forged green: job output forged turns the run red through eg-notify.

Details: proposed-changes.md. Release notes: promotion/payload/Runtime/stable/release-notes/0.7.12.md.

## Evidence
- Release evals on an LF clone of main with the payload installed (evidence/release-evals.json, evidence/run_release_evals.py): 3231 passed, 0 failed that this candidate adds, 1 failure clean main has too, 1 skip. Knowledge check in that clone: 256 cards, 0 problems. Per suite: ci_notify 88, gate_policy 71, test_integrity 66, test_integrity_per_test 206, sast_policy 109, sast_provenance 7, ci_base_bar 38, ci_deps_reach 13, red_on_base 69, tests_also_red_on_base 56, secret_gate_policy 129, ci_templates 632, shared_workflow 22, environment_gaps 58, ratchet 67, repo_setup 300, pre_push_hook 37, ci_findings 33, test_select 100, secret_scan 610, service 30, mcp_parity 135, knowledge 164, bundle 34, gate_new_tests_red 35, gate_secret_scan 61, secret_scan_boundaries 46, secret_scan_parser_structures 1, test_command 7, bandit_coverage 7.
- The one failure: test_ci_templates, "semgrep --test passes the Hermes rule annotations". On Semgrep 1.179.0 rule hermes-sql-string-from-caller misses line 217 of hermes-semgrep.py and fires on line 224. It is the same failure, word for word, on clean main (evidence/baseline-clean-main-templates.json, 583 passed, 1 failed). No file in awbp/templates/sast changes here; 0.7.11 never saw it because Semgrep was not installed then. It is a real defect in a rule test and stays open. evidence/merge_rerun_rows.py takes a failure out of the top level count only when a real clean main run printed the same line; it stays listed under failed_same_on_clean_main and maximum_failed stays 0. If the owner refuses this reading, failed is 1 and the promotion stops until the rule test is fixed.
- The skip: test_red_on_base R13, no directory symlink on this machine.
- Three rows rerun alone, first result kept under first_run: test_ci_templates passed 3000 seconds with five workers beside other load; test_red_on_base and test_gate_new_tests_red skipped their pytest cases because run_all's sandbox hides the user site from a suite that builds its own environment. The runner now passes the real user base and those cases ran.
- Baseline failures named in the brief: in this clean LF clone test_repo_setup is 300/0 and test_shared_workflow 22/0, so their 9 and 2 do not occur here, as 0.7.11 found for test_repo_setup. test_retrieval_dense and test_org_machine_agnostic are not in these evals; see the release gate.
- Tree check (evidence/tree-check.json): main plus the payload equals 8a99e1f in all 7498 files apart from the release files (.cmd and .bat compared after their eol=crlf rule).
- Replay of the 88 runs (evidence/replay-result.md, not rerun here): 34 block, 8 red not charged, 9 setup, 37 no block; 13 blocks real, 9 a test the change itself fails, 12 no real defect (13.6 percent); 0 real problems missed other than DEPS advisories already on the base, which clear on purpose. Secret scan, test integrity and SAST ran on real commits; other rows modelled from logs.
- Put-backs and GitHub drills (evidence/put-backs-and-drills.txt, from the log): gate put-backs each turned their check red; 14 notifier mutants, all caught but one that adds an unused field; green run 42393366196, red run 42393523814, forged run 42394084787.

## Honest limits
- 13.6 percent other blocks against a 10 percent bar, kept: 6 real test removals each cleared by one accepted finding (one also has a SAST finding), 4 SAST findings a line reason clears, 1 throwaway CI value cleared by its exact fingerprint, 1 correct install stop. The log and commit message say each clears with an accepted finding or line reason; the replay file shows otherwise for two, so this report says so.
- Forged green: the red lands on eg-notify, so it blocks a merge only where branch protection requires eg / eg-notify too. The Verdict still shares a job with the tests.
- No real Slack message has been sent: drills ran without a token, Slack ids and channel empty. Merge queue, timeout on main, a repeat, a fix reply, a cancelled pull request and a bad token were not drilled.
- The log says a test also red on the base notifies the person who broke it; the code sends it to the channel once. Notes and claims follow the code.
- The rest: rejected-claims.json.

## Release gate
Plain dry run on the LF clone of main with this package: see evidence/promotion-dry-run.json. tools/release-gate.ps1 -Mode promotion on that clone (main plus this package, before the payload is installed) fails 4 checks and passes 14, knowledge-check 256 cards 0 problems and wsl-isolation 17/17 among them. Failing: fixture-discrimination 21/31 (0.7.11 recorded 30/31); security-hooks 226/228; secret-hygiene 146 flagged (4 are this package's payload copies of new test fixtures and the secret scan card, fictional values; 0.7.11 recorded 142, F-172); awbp-tests 126/135 (hook fail closed 5 and platform hooks 2, machine agnostic 1 from the 0.7.11 package report, retrieval dense 10, and 900 second timeouts in test_ci_templates, test_owner_external_anchor, test_review, test_pre_push_hook, test_test_select while other sessions ran tests). So -Approve refuses without the owner's gate skip, as 0.7.7 to 0.7.11 needed.

## Promotion
As in 0.7.10 and 0.7.11 the promotion runs in a fresh LF clone of main (ea526e1c) with this package copied in, because the before hashes are main's. The manifest expresses the five .github files: the forbidden prefix is the .git folder. Afterwards copy Runtime/releases/0.7.12/ and the six release files of proposed-changes.md into the branch, checking each against the promotion record. SHARED_WORKFLOW_SHA moves after merge, not here.

## What the owner runs
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-11-07-stable-0-7-12-real-defects-only -Approve -ApprovedBy "<owner, with date>" -SkipReleaseGate -SkipReleaseGateReason "<the owner's words>"
