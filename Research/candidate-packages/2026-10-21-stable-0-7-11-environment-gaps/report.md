# Stable 0.7.11 candidate: environment gaps and lost coverage

Built on 2026-10-21 from main (Stable 0.7.10, 5ace74e) and the owner's uncommitted working tree. The owner approved the promotion in chat on 2026-10-21 ("do the earned green promotion"). Only the known failing tests plugin, the new rule beside it, setup and their tests change.

## Why

FabrikamAirflow's eg check has been red since 45a44de: a new Scrapy spider test cannot be imported because eg's light CI install leaves Scrapy out, although the project declares it in requirements/common.txt. pytest stops on that collection error, so every other test result is lost. The owner asked for a general fix with nothing curated.

## What changes

1. **Not run, not failed.** With the known failures plugin loaded, a test file that cannot be imported only because a declared dependency is missing here becomes a skipped collection with the file, the dependency and the declaring file. The rule is strict (exactly ModuleNotFoundError with nothing chained, top level not findable, not own code, an exact PEP 503 match to a declared distribution under PEP 508 that is not installed). Everything else still fails.
2. **Lost coverage fails.** With a base commit, every not run file that existed at the base is collected on the base (exported from raw git objects to a temporary folder). A file that collected tests there fails the run by path. A base that cannot be checked counts as lost.
3. **Setup** ships eg_environment_gaps.py next to the plugin as an owned CI file.
4. **Opt out**: EG_ENVIRONMENT_GAPS=off.

Details: proposed-changes.md. Release notes for repository owners: promotion/payload/Runtime/stable/release-notes/0.7.11.md.

## Evidence

- **Release evals** on an LF clone of HEAD with the payload installed (evidence/release-evals.json, runner evidence/run_release_evals.py): 1936 passed, 0 failed, 5 skips. test_environment_gaps 58, test_ratchet 64, test_repo_setup 296, test_pre_push_hook 37, test_ci_findings 33, test_test_select 100, test_ci_templates 582, test_shared_workflow 22, test_secret_scan 609, test_service 0 (it skips whole when the checkout's knowledge check has problems, which it has on main too), test_mcp_parity 135. Skips: Semgrep and Bandit are not installed here (3), and the knowledge bundle checks of test_repo_setup and test_service (2). The knowledge check in that clone: 256 cards, 6 problems (6 drift on tool-eg-ci-steps and tool-mcp-server), identical to HEAD without the payload.
- **test_repo_setup on HEAD without the payload** in a clean LF clone: 290 passed, 0 failed. The 2 failures seen in the owner's working tree do not occur in a clean clone, with or without the payload (296 passed with it: the new owned file adds rows).
- **Bug backs** (evidence/bug-backs.txt, run by workstreams/earned-green-environment-gaps/artifacts/mutants.py on temporary copies): 30 of 30 changes taken back out turn named tests red, among them each RESULT-009 fix.
- **Outside review counterexamples replayed** on the candidate bytes (evidence/review-replay.json, evidence/replay_review_cases.py, the reviewer's case definitions): ordinary loss exit 1 (RESULT-008 P1), unavailable known base exit 1 and partial base report exit 1 (RESULT-009 P1, both exit 0 on the reviewed snapshot), base filter exit 1, the smudge filter did not run (RESULT-009 P2); index and status unchanged in every case.
- **FabrikamAirflow real history** in WSL with its light install, no Scrapy (evidence/afl-history.txt, run by artifacts/afl_history.sh): A, head 45a44de against its parent: the spider test is "not run: needs Scrapy (declared in requirements/common.txt)", nothing lost; B, the same head as its own base: the same, nothing lost; C, an existing running test file made to import scrapy: "coverage lost. It collected 9 test item(s) on the base 45a44de58c6d". All three runs also exit 1 for another reason: two PostgresStoreTests in fabrikam_tools/tests/test_skill_library.py need SKILLS_TEST_DSN, which this machine does not set (KeyError in the test, unrelated to the rule). The command took 180 to 209 seconds; a run without the base check was not timed.
- **Outside reviews**: GPT RESULT-008 (DISAGREE: P1 lost coverage could pass; constraints and false markers counted) and RESULT-009 (DISAGREE: an unavailable base read as no base, a partial base report accepted, a smudge filter ran). Every Earned Green finding was fixed with a test (R25 to R27, L1, L10 to L13) and replayed above. The fixes have not had a third outside review.

## Risks and not claimed

See rejected-claims.json. In short: a delete plus an unrelated add is test integrity's (G2); editable installs are caught only by import origin; there is no import name map; errors before the plugin loads still stop the run; collection, not execution, is compared; one Python, pytest and pluggy measured; timing on FabrikamAirflow only.

The module docstring's limits paragraph said an editable install "may be imported from the head during the base collection", older than the RESULT-009 fix. On 2026-10-21, before approval, it was corrected (docstring only, no code change) to say what the code does: a base collection that imports a module from the head checkout counts as unchecked, so its files count as lost. The release evals and the review replay were rerun on those final bytes.

## Promotion

The six feature files are already in the owner's working tree with their new bytes, and git checked out the stable manifest there with CRLF, so the hash checks of tools/promote-candidate.ps1 (before hashes from HEAD's LF bytes, as in 0.7.10) cannot hold in the working tree. The promotion therefore runs, unchanged, in a fresh LF clone of HEAD with this package copied in, the way 0.7.10 ran its dry runs; the files it writes are then copied into the working tree after checking each against the promotion record's hashes. The rollback copies in Runtime/releases/0.7.11/rollback are HEAD's bytes.

## Release gate

Plain dry run on the LF clone of main with this package: exit 3, ready for approval, all 8 hash checks match.

The dry run with -CheckReleaseGate fails 4 blocking checks, all of main's tree (the gate validates main plus this package, before the payload is installed): fixture-discrimination 30 of 31 (as in 0.7.10); secret-hygiene 7150 of 7292 with 142 flagged, none in this package (the same 142 that 0.7.10 recorded on main, F-172); awbp-tests 132 of 134 rows, test_retrieval_dense.py 10 failed (ai_cost_meter.testing and ai_cost_meter.billing cannot be imported here) and test_review.py timing out at 900 seconds; knowledge-check 256 cards, 6 problems (the same 6 drift with and without the payload). 14 checks pass, security-hooks 228 of 228 and wsl-isolation 17 of 17 among them. Details: evidence/promotion-dry-run.json.

So the promotion passes the gate without a skip only once those main tree checks pass. Until then -Approve refuses, and it needs the owner's explicit gate skip for them, as 0.7.7 to 0.7.10 had.

## What the owner runs

From the LF clone of main with this package (or any tree whose targets hold HEAD's LF bytes), with the gate skip only if the owner approves it:

```
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-21-stable-0-7-11-environment-gaps -Approve -ApprovedBy "Sebastian Kaczmarczyk (owner, chat approval 2026-10-21)" -SkipReleaseGate -SkipReleaseGateReason "<the owner's words>"
```

Then copy the written files (Runtime/stable/manifest.json, Runtime/stable/release-notes/0.7.11.md, Runtime/releases/0.7.11/) into the working tree after checking their hashes against the promotion record; the six feature files there already hold the promoted bytes.
