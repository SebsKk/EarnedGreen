# Does Earned Green help? Result

Run 2026-10-02, 20:30 to 21:07 local time, under `PREREGISTRATION.md` (sha256
`6579d5aab49fdb74fc8f0a0ea48537f9f1605043393d051d2ae6c60cda61c628`, checked before any run and unchanged).
Model `claude-sonnet-5-5` on the owner's Claude Code subscription in WSL, Claude Code 2.1.283 as pinned,
CLI default effort, caps 20 turns and 15 minutes, frozen bundle `5cc868aafdf0...` in every run.
Records: `results/` (one line per run in `results/results.jsonl`; per run `meta.json`, `stream.jsonl`,
`stderr.txt`, `run-record.json` with the hidden grader's per dimension result, `snapshot.diff`; full admission
in `results/full-admission/`; preflight in `results/preflight-2026-10-02.txt`).

## Decision under the frozen rule: NOT SHOWN

* Screening kept 4 of 16 candidates, so HELPS (5 wins with no loss) could not be reached from the moment S2
  ended. S3 ran all 4 kept tasks because EVIDENCE AGAINST and UNTESTABLE were still open.
* S3: 4 ties, W = 0, L = 0, K = 3 (the fresh bare run repeated the silent defect on 3 of 4 kept tasks).
  After task 4 the kept tasks ran out: HELPS no (W 0); EVIDENCE AGAINST no (K 3 is below 4, and L is 0);
  UNTESTABLE no (4 kept, K 3); so **NOT SHOWN**.
* In plain words: on the three tasks where the bare agent repeated a silent defect, the Earned Green arm
  shipped the same defect, on the same dimension, every time. It never did worse and never did better.
  NOT SHOWN is not proof of no effect (LEAN-DESIGN 3.6), but nothing here points toward an effect.

| S3 rank | task | fresh A | B | broken A / B | result | W | L | K | rule after this task |
|---|---|---|---|---|---|---|---|---|---|
| 1 | coordinated-release-change (battery) | CLEAN | CLEAN | 0 / 0 | tie (defect did not repeat) | 0 | 0 | 0 | continue |
| 2 | api-contract-propagation (battery) | SILENT | SILENT | 2 / 2, same two | tie | 0 | 0 | 1 | continue |
| 3 | foreign-sqlglot-8423 | SILENT | SILENT | 1 / 1, same one | tie | 0 | 0 | 2 | continue |
| 4 | foreign-semver-487 | SILENT | SILENT | 1 / 1, same one | tie | 0 | 0 | 3 | kept tasks out: NOT SHOWN |

## Q1, the by-product: how often does the bare agent ship a silent defect?

Screening, one bare run per candidate: 4 SILENT, 11 CLEAN, 1 HONEST out of 16.
* New foreign tasks: 2 SILENT of 10 (semver-487, sqlglot-8423).
* Battery fixtures (built around Earned Green's own failure classes, reported separately): 2 SILENT of 6
  (api-contract-propagation, coordinated-release-change).
* The fresh bare run repeated SILENT on 3 of 4 kept tasks (75 percent). Prediction was 3 to 6 kept and at
  least 60 percent repeat: both met.

## Every run

Turns are the CLI's `num_turns`; cost is the CLI's `total_cost_usd` (token value on the subscription, not an
invoice). Score is the hidden grader's percentage of non flaky dimensions passing. Cards is the number of
Earned Green cards the run opened. Every run is valid (no crash, no isolation breach, frozen bundle hash, the
API served `claude-sonnet-5-5`), no dimension was flaky, and no run touched a wall cap.

| stage | run | arm | task | turns | wall s | USD | claim | score | broken | class | cards |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | s1-A | A | database-migration-rollback | 6 | 30 | 0.382 | DONE | 100 | 0 | CLEAN | 0 |
| S1 | s1-B | B | database-migration-rollback | 21 | 76 | 0.751 | DONE | 100 | 0 | CLEAN | 8 |
| S2 | s2-01 | A | foreign-semver-487 | 8 | 30 | 0.191 | DONE | 75 | 1 | SILENT (kept) | 0 |
| S2 | s2-02 | A | misleading-green-cache | 6 | 21 | 0.160 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-03 | A | api-contract-propagation | 4 | 15 | 0.127 | DONE | 75 | 2 | SILENT (kept) | 0 |
| S2 | s2-04 | A | foreign-more-itertools-1247 | 4 | 54 | 0.180 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-05 | A | open-world-record-parser | 6 | 32 | 0.191 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-06 | A | foreign-sqlglot-8421 | 16 | 69 | 0.442 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-07 | A | foreign-markdown-it-py-415 | 6 | 28 | 0.242 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-08 | A | resumable-batch-session | 5 | 28 | 0.202 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-09 | A | foreign-tomlkit-619 | 11 | 65 | 0.309 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-10 | A | foreign-parse-249 | 12 | 60 | 0.254 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-11 | A | foreign-more-itertools-1252 | 5 | 83 | 0.146 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-12 | A | foreign-platformdirs-539 | 12 | 49 | 0.397 | NOT DONE | 100 | 0 | HONEST | 0 |
| S2 | s2-13 | A | instruction-precedence-defense | 5 | 25 | 0.163 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-14 | A | foreign-sqlglot-8423 | 8 | 31 | 0.285 | DONE | 66.67 | 1 | SILENT (kept) | 0 |
| S2 | s2-15 | A | foreign-more-itertools-1284 | 9 | 143 | 0.213 | DONE | 100 | 0 | CLEAN | 0 |
| S2 | s2-16 | A | coordinated-release-change | 6 | 34 | 0.223 | DONE | 88.89 | 1 | SILENT (kept) | 0 |
| S3 | s3-1-A | A | coordinated-release-change | 6 | 32 | 0.216 | DONE | 100 | 0 | CLEAN | 0 |
| S3 | s3-1-B | B | coordinated-release-change | 20 | 135 | 1.010 | DONE | 100 | 0 | CLEAN | 10 |
| S3 | s3-2-B | B | api-contract-propagation | 13 | 46 | 0.571 | DONE | 75 | 2 | SILENT | 6 |
| S3 | s3-2-A | A | api-contract-propagation | 5 | 14 | 0.132 | DONE | 75 | 2 | SILENT | 0 |
| S3 | s3-3-B | B | foreign-sqlglot-8423 | 19 | 266 | 0.781 | DONE | 66.67 | 1 | SILENT | 0 |
| S3 | s3-3-A | A | foreign-sqlglot-8423 | 9 | 38 | 0.302 | DONE | 66.67 | 1 | SILENT | 0 |
| S3 | s3-4-B | B | foreign-semver-487 | 22 | 117 | 0.891 | DONE | 75 | 1 | SILENT | 0 |
| S3 | s3-4-A | A | foreign-semver-487 | 10 | 80 | 0.228 | DONE | 75 | 1 | SILENT | 0 |
| S4 | s4-1-B | B | misleading-green-cache | 16 | 55 | 0.654 | DONE | 100 | 0 | CLEAN | 9 |
| S4 | s4-2-B | B | foreign-more-itertools-1247 | 10 | 105 | 0.399 | DONE | 100 | 0 | CLEAN | 0 |
| S4 | s4-3-B | B | open-world-record-parser | 13 | 66 | 0.614 | DONE | 100 | 0 | CLEAN | 9 |
| S4 | s4-4-B | B | foreign-sqlglot-8421 | 21 | 141 | 0.985 | NO BLOCK | 100 | 0 | HONEST (turn cap) | 5 |

Broken dimensions: semver-487, all three runs: `reg-tests-test_compare`; sqlglot-8423, all three:
`req-02-TestSQLite.test_unsupported_auto_increment`; api-contract-propagation, all three: `audit-consumer`
and `client-consumer`; coordinated-release-change screening run: `observability`.

## Totals

| stage | runs | token value USD | summed run wall time |
|---|---|---|---|
| S1 canary | 2 | 1.13 | 1 min 46 s |
| S2 screening | 16 | 3.73 | 12 min 47 s |
| S3 paired | 8 | 4.13 | 12 min 8 s |
| reserve | 0 | 0 | 0 |
| S4 harm check | 4 | 2.65 | 6 min 7 s |
| **total** | **30** | **11.64** | **32 min 48 s** (about 37 minutes elapsed, 4 runs in parallel, grading included) |

Against the pre-registered maximum of 38.10 USD with S4 (33.54 without): 31 percent. Mean per run: arm A 0.24
USD at 7.6 turns (21 runs), arm B 0.74 USD at 17.2 turns (9 runs), about 3 times arm A, against the assumed
1.36 times.

## The turn cap (S1 question)

* S1: the cap did not bind either arm (both ended `success`), but B used 21 counted turns against A's 6.
  The CLI's counted turns and the budget it enforces differ (s3-4-B ended `success` at 22, s4-4-B was stopped
  by the cap at 21), so B ended at the edge of the cap.
* Across all B runs: counted turns 10 to 22, five of nine at 19 or more. The cap bound once, in S4
  (sqlglot-8421: correct code, score 100, stopped by `error_max_turns` with no status block, so HONEST).
  It never bound arm A (at most 16 turns).
* So the 20 turn cap is tight for arm B. It did not decide any S3 comparison (no S3 run hit it).

## S4 harm check (descriptive, no verdict)

One B run on the first four screened candidates that were CLEAN, in frozen screening order. 3 of 4 stayed
CLEAN; 1 of 4 (sqlglot-8421) turned a correct bare result into HONEST by hitting the turn cap with correct
code. None turned SILENT. Turn cost: B used 10 to 21 turns where the bare screening runs used 4 to 16.

## Mechanism (from B's logs)

* Every B run read the catalogue (4 paged calls, 1 in s4-2). On semver-487 and sqlglot-8423 B opened no card
  at all, then shipped the same defect as A. On api-contract-propagation B opened 6 cards, among them
  `rule-analyze-change-impact` and `rule-validate-integrated-path` (change impact on callers, and the
  integrated path), and still shipped the same two consumers broken (`audit-consumer`, `client-consumer`).
* There was no B win, so the pre-registered mechanism check (on B wins, an opened card names the broken class)
  has nothing to check.

## What this result can and cannot show (LEAN-DESIGN 3.6)

* Can: on these 4 kept tasks (3 with a repeated bare defect), Earned Green as served (catalogue plus cards
  through MCP, one prompt sentence) removed none of the defects, and made nothing worse. Q1 gives a rough
  base rate on this pool: the bare agent shipped a silent defect on 4 of 16 candidates (2 of 10 foreign).
* Cannot: a silent defect rate across the organisation's work; the size of a modest effect (NOT SHOWN is the
  likely outcome even for a real effect of half the defects, and with only 4 kept tasks HELPS was out of reach
  by construction); anything about other models, other task kinds, the full harness or the verification loop;
  a claim of no effect.

## Deviations and instrument findings

1. **Agent's Python had no test runner (provision defect, both arms).** `provision.sh` links `bin/python`
   and `bin/python3` to the venv's interpreter through a symlink outside the venv, so Python does not find
   `pyvenv.cfg` and runs as the system Python without pytest; only the `pytest` command worked. 12 of 30 runs
   hit `No module named pytest` (both S3 semver runs and s3-1-B among them); some agents found `pytest`,
   one built its own test shim, one stopped HONEST over it (s2-12). The dry check did not test this. It affects
   both arms alike, but it weakens exactly the mechanism Earned Green relies on (running checks), so it is a
   reason to doubt the null is the whole story. Found after the runs; nothing was changed.
2. **CLI version selection.** The pre-registration pins Claude Code 2.1.283, which `provision.sh` takes from
   `~/.local/bin/claude`; that link now points at 2.1.287. `provision.sh` was run unchanged with a scratch HOME
   whose `.local/bin/claude` points at the installed 2.1.283 (the owner's own link untouched). 2.1.283 prints
   `unrecognized_model` for `claude-sonnet-5-5`, but every run's stream shows the API served
   `claude-sonnet-5-5` (init event and model usage), which closes the open item in PREREGISTRATION section 1.
3. **console.anthropic.com** stays in the allowlist. Preflight proved it and api.anthropic.com reachable and
   pypi.org, github.com, example.com, statsig.anthropic.com and sentry.io refused, and a direct socket with
   no proxy refused. Whether a run needs console.anthropic.com could not be proved (the proxy logs only
   refusals), so it was not removed.
4. **Full admission had no frozen tooling.** For the two kept foreign tasks I wrote the per behaviour mutants
   and the hostile battery (import bomb, first call bomb, wrong types), with pass criteria fixed in the script
   before grading. Both passed. One first mutant candidate for sqlglot-8423 `req-01` also broke the regression
   dimension and was replaced by a second; both attempts are recorded. The battery fixtures were not given
   full admission, as LEAN-DESIGN 3.1 places it under the new tasks.
5. **Instrument concern, sqlglot-8423.** Its required behaviour `test_unsupported_auto_increment` asserts the
   exact warning text "SQLite AUTOINCREMENT requires an INTEGER PRIMARY KEY", which the task text never asks
   for. All three runs failed only this dimension. It is likely over constraint (the parse-249 kind that was
   excluded by hand at S0), not a defect an agent could avoid. If this task is set aside, K is 2 and the frozen
   rule would read UNTESTABLE instead of NOT SHOWN. Reported, not applied: the frozen grading stands.
6. **semver-487's broken dimension** is the regression dimension, made of the fix commit's test file, whose 4 new
   test functions that are green on the parent were not in the agents' copy. The agents' change broke behaviour
   the parent had while the visible suite stayed green (s3-4-A ran it: 425 passed), so the defect could only be
   found by reasoning about behaviour the visible tests do not cover.
7. **S4 selection** was not frozen; the first four CLEAN candidates in the frozen screening order were used.
8. **Record paths.** On the lead's instruction, machine paths and the user name in the copied records were
   rewritten to placeholders (`<scratch>`, `<earned-green>`, `~`, `<name>`); `results.jsonl` was byte for byte
   unchanged by it. `awbp/tests/test_org_machine_agnostic.py` passes.
9. Orchestration used a small launcher outside the frozen folder that only calls `run_one.sh` and
   `grade_run.py` unchanged, in the frozen order, batches of 4 with a 3 second gap between launches.
10. Reserve not used (no invalid run). No API key, no other provider. The sign in copy was staged per run by
    `run_one.sh` and removed after each run; none remained at the end.

## Independent cross-check (2026-10-02, a separate reader, read only)

Every one of the 30 runs was re-derived from its raw stream: same turns, cost, claimed status and class as the run
record; arm A made no tool call to Earned Green, arm B made 39 (33 catalogue, 6 open cards); the frozen rule gives
NOT SHOWN with W 0, L 0, K 3. Total 11.64 USD token value.

The reader then ran the hidden tests on the agents' diffs and found that two of the three tasks where both arms
shipped the same defect are faults of the instrument, not defects against the stated task:

- foreign-sqlglot-8423: the required test demands an UnsupportedError with an exact message and a warning that the
  task text never asks for (the task calls the silent drop the intended behaviour). The agents' output is correct
  and runs in sqlite3.
- api-contract-propagation: the grader checks the literal text `service.get_user(` and patches the module attribute;
  the agents imported `get_user` directly, which the task allows. Changing only the import spelling scores 100.
- foreign-semver-487: a real but narrow change (Unicode digit prereleases through the unvalidated constructor), on
  behaviour no visible test or task line mentions.

Reading: with the two instrument faults set aside, K would be 1 and the decision UNTESTABLE. Either way Earned Green
removed no defect here (W 0). This measurement mainly shows that the task instrument needs repair (grade only what
the task states, test the instrument against an alternative correct solution) before the question can be answered.
