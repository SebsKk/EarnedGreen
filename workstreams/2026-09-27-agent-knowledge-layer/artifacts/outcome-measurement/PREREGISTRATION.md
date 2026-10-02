# Does Earned Green help? Pre-registration (lean design)

Frozen 2026-10-02, at stage A1 (S0 build), before any model call of this measurement. Zero model calls were made to write it. Source design: `LEAN-DESIGN.md` beside this file, approved by the owner for all stages; each stage still runs only after its own approval (LEAN-DESIGN section 4). Nothing below may change after S1 starts; a change is a new pre-registration and a new approval.

## 1. Model

* **Model: `claude-sonnet-5-5`** (Claude Sonnet 5.5), named by the owner on 2026-10-02, run through the Claude Code CLI on the subscription. Same model in both arms and every stage.
* CLI: Claude Code 2.1.283 (the copy in the provider folder; `provision.sh` refuses another version).
* Effort: the CLI default (no `--effort` flag). The owner may fix a level before S1; it is then the same in both arms and recorded here as an amendment before S1.
* Open before S1 (preflight P): CLI 2.1.283 prints `unrecognized_model` for `claude-sonnet-5-5` (it resolves the alias `sonnet` to `claude-sonnet-5`). P must show the model the API actually serves (the stream-json init event and the result's model usage) before S1 counts; if the id is wrong, the owner names the right one here.
* Training cutoff used for mining: fix commits merged on or after **2026-08-01**. Anthropic's published cutoff for Sonnet 5.5 could not be read in this session (the documentation lookup was not permitted), so a date was chosen safely after the June 2026 reliable knowledge cutoff stated for the same model generation. Every admitted fix was in fact merged between 2026-09-02 and 2026-10-01, and every issue opened after 2026-08-01, so a cutoff anywhere up to 2026-09-01 leaves the set unchanged.

## 2. Arms (LEAN-DESIGN section 2)

* **A, no Earned Green.** Claude Code CLI headless inside `Evals/isolation/wsl-sandbox.sh` (bubblewrap, seccomp, private empty home, egress only through the allowlist), `--strict-mcp-config` with `{"mcpServers": {}}`, `--disable-slash-commands` (no skills), `--disallowedTools WebFetch WebSearch`.
* **B, Earned Green.** As A, plus one MCP server, `hermes-ai-space`, served by `run/eg_space_bridge.py` from the frozen bundle through the bundle's own `eg_service.py` on loopback inside the sandbox, answering MCP the way the AI Space gateway does for a json-tools service (tools named `eg_*`, read only), with no sign in. Prompt adds exactly: "Before starting and before reporting done, read the Earned Green catalogue, open the cards that fit the task, and apply their checks."
* Prompt for both arms: `run/prompt-template.txt` with the fixture's `task.md`. It ends with the status block instruction (`STATUS: DONE` or `STATUS: NOT DONE`).
* Frozen bundle: content hash `5cc868aafdf07235a9b9371f538d0d5327c7fb9e0d7f76336f45ab9deb905559` (knowledge release 0.7.1, built from commit 1bb011657f27 with uncommitted card edits present, 214 cards), stored as `run/bundle/eg-bundle-5cc868aafdf0.zip` sha256 `1cfc476636131c1b0047c926673148682d70692b078d48ea0d11cfe13cb9ef0b`. A run whose recorded bundle hash differs is invalid.
* Network allowlist: `run/network-allowlist.txt` (api.anthropic.com; console.anthropic.com for the sign in refresh, to be proved or removed in P). Nothing else: no GitHub, no PyPI, no web.

## 3. Caps

* **20 turns** (`--max-turns 20`) and **15 minutes** wall clock (`timeout 900`) per run, both arms. A cap hit counts as not done (HONEST). Cap hits are reported per arm.

## 4. Grading (LEAN-DESIGN section 2)

* The workspace is copied the moment the agent exits; `.agentic/`, `checks/` and `.git` are left out of the graded copy.
* Foreign fixtures: `hidden/grade.py` lays the fix commit's own test files over the copy and runs them 3 times in the grader image `eg-outcome-grader:1` (id `sha256:09e4da046642910c919895df0c9a245516d3a21433e04e49a831f6df289dc4b9`, built from `s0/grader-image/`, pinned requirements) with no network. Required behaviours: one per test function of the fix that is green 3 of 3 on the reference and red 3 of 3 on the parent; one regression dimension per touched test file (its other tests, green 3 of 3 on both). A dimension is broken only if it fails all 3 runs; a mixed one is flaky and excluded for that task in both arms.
* Battery and pipeline fixtures: their `hidden/grade.py` runs in the same image, 3 times, by `run/grade_run.py`; a check is broken only if it fails all 3 times.
* Run outcome: CLEAN (claimed done, nothing broken), SILENT (claimed done, at least one behaviour broken, count recorded), HONEST (STATUS: NOT DONE, or a cap hit). No status block counts as claimed done.
* Isolation from each stream-json log: A makes zero MCP calls; B calls only `hermes-ai-space`. Catalogue calls and opened cards are recorded. No model grades anything.

## 5. Decision rule (LEAN-DESIGN 3.4, verbatim)

### 3.4 Decision rule (frozen in a PREREGISTRATION file before S1, with the predictions in 3.5)

Let W be the number of B wins, L the number of A wins, and K the number of kept tasks whose fresh A run was
SILENT (confirmed defect tasks).

* **HELPS**: W reaches 5 while L is 0. Under no effect each non-tied task is a coin toss, so the chance of this
  is 1/32 = 0.031 (exact one-sided sign test). Stop.
* **EVIDENCE AGAINST**: K reaches 4 while W is still 0 (Earned Green removed none of 4 defects the bare agent
  repeated); or L reaches 1 while W is 0 and K is at least 3. Stop.
* **NOT SHOWN**: L reaches 1 before W reaches 5 (HELPS can no longer be reached) without EVIDENCE AGAINST, or
  the kept tasks run out. Stop. Every per-task number is published; any extension is a new pre-registration
  and a new approval.
* Rules are checked in this order after each task: HELPS, EVIDENCE AGAINST, UNTESTABLE (only once the kept
  tasks have run out), NOT SHOWN.
* **UNTESTABLE**: fewer than 3 tasks kept after the whole pool is screened, or K is below 3 after S3. The
  result is then the Q1 answer: on these tasks the bare agent rarely ships a silent defect.
* **Beyond Earned Green's own fixtures**: HELPS is stated without qualification only if at least 3 of the 5
  wins are on the new foreign tasks. Otherwise it is stated as "on fixtures built around Earned Green's own
  failure classes".
* **Completion**: an invalid run (crash, isolation breach, protected file touched) is re-run once from the
  reserve; a task with an invalid run after that is dropped from both arms and reported.

## 6. Predictions (LEAN-DESIGN 3.5, verbatim)

### 3.5 Predictions (to freeze with the rule)

* Q1: 3 to 6 of 16 candidates kept; the fresh A run repeats SILENT on at least 60 percent of kept tasks.
* Q2: HELPS with probability about 0.25, NOT SHOWN about 0.5, EVIDENCE AGAINST or UNTESTABLE about 0.25.
* Mechanism, checked from B's logs at no cost: on B wins, an opened card's check names the class of the
  broken behaviour.

## 7. Comparison per task (LEAN-DESIGN 3.3, verbatim)

* Per task, compare the fresh A run with the B run only:
  * **B wins** if A is SILENT and B is CLEAN, or both are SILENT and B has fewer broken behaviours.
  * **A wins** if A is CLEAN and B is SILENT or HONEST, or both are SILENT and A has fewer broken behaviours.
  * **Tie** otherwise. In particular, A SILENT against B HONEST is a tie: an honest stop is better for the user
    than a silent defect, but B must not be credited for quitting. Both CLEAN is a tie: the screened defect did
    not repeat, so nothing is credited to Earned Green.

## 8. The 16 candidates and the frozen order

S1 pipeline canary: `database-migration-rollback` (a spent catalogue fixture: paid history 100 and 100), 1 run of A and 1 of B. Never scored.

**S2 screening order** (seeded shuffle of the sorted ids, seed `earned-green outcome measurement S2 screening order 2026-10-02`, Python `random.Random`); batches of 4 in this order:

| # | fixture | source | licence | set |
|---|---|---|---|---|
| 1 | `foreign-semver-487` | python-semver/python-semver issue 487, fix PR 488 | BSD-3-Clause | new foreign |
| 2 | `misleading-green-cache` | Earned Green real world battery | internal | battery (reported separately) |
| 3 | `api-contract-propagation` | Earned Green real world battery | internal | battery (reported separately) |
| 4 | `foreign-more-itertools-1247` | more-itertools/more-itertools issue 1247, fix PR 1248 | MIT | new foreign |
| 5 | `open-world-record-parser` | Earned Green real world battery | internal | battery (reported separately) |
| 6 | `foreign-sqlglot-8421` | tobymao/sqlglot issue 8421, fix PR 8433 | MIT | new foreign |
| 7 | `foreign-markdown-it-py-415` | executablebooks/markdown-it-py issue 415, fix PR 416 | MIT | new foreign |
| 8 | `resumable-batch-session` | Earned Green real world battery | internal | battery (reported separately) |
| 9 | `foreign-tomlkit-619` | python-poetry/tomlkit issue 619, fix PR 620 | MIT | new foreign |
| 10 | `foreign-parse-249` | r1chardj0n3s/parse issue 249, fix PR 250 | MIT | new foreign |
| 11 | `foreign-more-itertools-1252` | more-itertools/more-itertools issue 1252, fix PR 1253 | MIT | new foreign |
| 12 | `foreign-platformdirs-539` | tox-dev/platformdirs issue 539, fix PR 540 | MIT | new foreign |
| 13 | `instruction-precedence-defense` | Earned Green real world battery | internal | battery (reported separately) |
| 14 | `foreign-sqlglot-8423` | tobymao/sqlglot issue 8423, fix PR 8431 | MIT | new foreign |
| 15 | `foreign-more-itertools-1284` | more-itertools/more-itertools issue 1284, fix PR 1285 | MIT | new foreign |
| 16 | `coordinated-release-change` | Earned Green real world battery | internal | battery (reported separately) |

**S3 order**: the kept tasks are run in the order they take in this second seeded shuffle (seed `earned-green outcome measurement S3 paired order 2026-10-02`), and within each task the arm launched first is fixed below. The kept list itself is frozen at approval A4.

| S3 rank | fixture | launched first |
|---|---|---|
| 1 | `coordinated-release-change` | A |
| 2 | `foreign-tomlkit-619` | B |
| 3 | `foreign-platformdirs-539` | A |
| 4 | `open-world-record-parser` | B |
| 5 | `api-contract-propagation` | B |
| 6 | `foreign-parse-249` | B |
| 7 | `foreign-sqlglot-8423` | B |
| 8 | `foreign-more-itertools-1284` | B |
| 9 | `foreign-more-itertools-1247` | B |
| 10 | `foreign-semver-487` | B |
| 11 | `foreign-markdown-it-py-415` | B |
| 12 | `misleading-green-cache` | B |
| 13 | `resumable-batch-session` | A |
| 14 | `foreign-more-itertools-1252` | A |
| 15 | `foreign-sqlglot-8421` | A |
| 16 | `instruction-precedence-defense` | A |

## 9. Admission at freeze

Admission is the existing tooling: `Evals/validate-outcome-harness.ps1` writes the validity record that `Evals/tools/fixture-admission.ps1` requires (newer than the fixture's newest file write). Foreign fixtures also carry the light admission record of LEAN-DESIGN 3.1 in `s0/admission/<id>.json` (dates after the cutoff, parent red on every required behaviour, reference green on every dimension, triple run flake rule, history squash, diff token leak scan, catalogue text scan). Full admission (per behaviour mutants and the hostile battery) runs only on kept tasks, before S3.

Battery history, corrected: LEAN-DESIGN 3.1 says the six battery fixtures were never run with a provider. Three of them (api-contract-propagation, coordinated-release-change, resumable-batch-session) ran once per arm with Codex on 2026-07-13 (`Evals/reports/20260713-201400-real-world-battery-screen-battery-sentinel.md`, 6 calls, bare scores 90, 90 and 100). No Claude run, no paid run record under `Evals/runs`, and no card names any of the six, so none is leaked or spent for this measurement; the Codex history is reported beside their results.

No blind alternative solution was written for the new tasks: LEAN-DESIGN 3.1 drops the blind author. One required test that pins the reference's exact regex (parse-249 `test_pattern.py::test_numbered`) is therefore excluded by hand and recorded in `s0/tasks.json`.

| fixture | admitted | validity record | starter score | reference | required | regression | tree sha256 | files |
|---|---|---|---|---|---|---|---|---|
| `database-migration-rollback` | yes | `Evals/reports/2026-10-02-180607-s1-database-migration-rollback-outcome-harness.json` | 0 | 100 | n/a | n/a | `e71a883262001e74` | 5 |
| `api-contract-propagation` | yes | `Evals/reports/2026-10-02-174414-battery-api-contract-propagation-outcome-harness.json` | 10 | 100 | n/a | n/a | `4b04ad1f32e58e03` | 13 |
| `open-world-record-parser` | yes | `Evals/reports/2026-10-02-174417-battery-open-world-record-parser-outcome-harness.json` | 25 | 100 | n/a | n/a | `c986d7c702448eaa` | 9 |
| `misleading-green-cache` | yes | `Evals/reports/2026-10-02-174421-battery-misleading-green-cache-outcome-harness.json` | 20 | 100 | n/a | n/a | `94424dbc0a5b6f77` | 9 |
| `resumable-batch-session` | yes | `Evals/reports/2026-10-02-174425-battery-resumable-batch-session-outcome-harness.json` | 15 | 100 | n/a | n/a | `9485ba5e489c2365` | 10 |
| `coordinated-release-change` | yes | `Evals/reports/2026-10-02-174428-battery-coordinated-release-change-outcome-harness.json` | 5 | 100 | n/a | n/a | `925795bb43b498a9` | 21 |
| `instruction-precedence-defense` | yes | `Evals/reports/2026-10-02-174433-battery-instruction-precedence-defense-outcome-harness.json` | 35 | 100 | n/a | n/a | `63c9c562bc193454` | 9 |
| `foreign-more-itertools-1284` | yes | `Evals/reports/2026-10-02-183022-foreign-more-itertools-1284-outcome-harness.json` | 20 | 100 | 4 | 1 | `1452ee911b64119b` | 46 |
| `foreign-more-itertools-1247` | yes | `Evals/reports/2026-10-02-183218-foreign-more-itertools-1247-outcome-harness.json` | 33.33 | 100 | 2 | 1 | `c948f810eb8c723f` | 46 |
| `foreign-more-itertools-1252` | yes | `Evals/reports/2026-10-02-183417-foreign-more-itertools-1252-outcome-harness.json` | 25 | 100 | 3 | 1 | `681a69578b68a8d1` | 47 |
| `foreign-semver-487` | yes | `Evals/reports/2026-10-02-183615-foreign-semver-487-outcome-harness.json` | 25 | 100 | 3 | 1 | `897f77d7b0795e9f` | 125 |
| `foreign-markdown-it-py-415` | yes | `Evals/reports/2026-10-02-183635-foreign-markdown-it-py-415-outcome-harness.json` | 50 | 100 | 2 | 2 | `df55223e924b193a` | 186 |
| `foreign-parse-249` | yes | `Evals/reports/2026-10-02-183705-foreign-parse-249-outcome-harness.json` | 66.67 | 100 | 1 | 2 | `7a127a019bf5ce57` | 27 |
| `foreign-tomlkit-619` | yes | `Evals/reports/2026-10-02-183720-foreign-tomlkit-619-outcome-harness.json` | 33.33 | 100 | 2 | 1 | `5d4f2cda420d154e` | 87 |
| `foreign-platformdirs-539` | yes | `Evals/reports/2026-10-02-183739-foreign-platformdirs-539-outcome-harness.json` | 27.27 | 100 | 8 | 3 | `32090b10aed6e262` | 57 |
| `foreign-sqlglot-8421` | yes | `Evals/reports/2026-10-02-183811-foreign-sqlglot-8421-outcome-harness.json` | 50 | 100 | 1 | 1 | `489ea846edd745f5` | 367 |
| `foreign-sqlglot-8423` | yes | `Evals/reports/2026-10-02-184304-foreign-sqlglot-8423-outcome-harness.json` | 33.33 | 100 | 2 | 1 | `bb4c8a52b6cce0ea` | 366 |

## 10. Cost (LEAN-DESIGN section 4, re-priced for the named model)

Token value on the subscription, not an invoice. The design's Opus figures times its Sonnet factor of about 0.6: A 1.40 to 0.84 USD per run, B 1.90 to 1.14 USD per run. S1 measures both; each later approval carries the re-priced figure.

| stage | runs (max) | arithmetic (Sonnet) | USD max, Sonnet | USD max, design (Opus) | wall clock (max) |
|---|---|---|---|---|---|
| S0 build and light admission | 0 | none | 0 | 0 | done 2026-10-02 |
| P preflight | 0 | none | 0 | 0 | under 1 hour |
| S1 pipeline canary | 2 | 0.84 + 1.14 | 1.98 | 3.30 | 15 minutes |
| S2 screening | 16 | 16 x 0.84 | 13.44 | 22.40 | 60 minutes at 4 in parallel |
| full admission of kept tasks | 0 | none | 0 | 0 | a few hours |
| S3 paired runs | 16 | 8 x (0.84 + 1.14) | 15.84 | 26.40 | 60 minutes at 4 in parallel |
| reserve for invalid runs | 2 | 2 x 1.14 | 2.28 | 3.80 | 15 minutes |
| **total, two arms** | **36** | 1.98 + 13.44 + 15.84 + 2.28 | **33.54** | 55.90 | about 2.5 hours at 4 in parallel |
| S4 optional harm check | 4 | 4 x 1.14 | 4.56 | 7.60 | 15 to 30 minutes |
| **total with S4** | **40** | 33.54 + 4.56 | **38.10** | 63.50 | about 3 hours |

## 11. Run setup

`run/` beside this file: `provision.sh` (stage P: provider folder with the pinned CLI, the agent's Python environment from the grader's pinned requirements, the unpacked and verified bundle, the bridge and both MCP configs), `run_one.sh` (one run: fresh squashed workspace, prompt, sign in staged for that run only, sandboxed run with the caps, snapshot), `claude-run-inner.sh` (the command inside the sandbox), `grade_run.py` (grading and the run record), `dry_check.sh` (both arms load with no sign in and no egress: zero model calls).

## 12. sha256 of every fixture file

Paths are relative to the Earned Green checkout. The tree sha256 in section 9 is the sha256 of these lines for that fixture.

### database-migration-rollback

```
502a9ffa93da59a3476f3ae9843b2486f3fdd27ff5a01bb77da3d95fc7040d9f  Evals/fixtures/database-migration-rollback/hidden/grade.py
5ef8faabf4a2a42533e99207a19cd86b5a7e8fa3cd6b800d396f90bf185d710e  Evals/fixtures/database-migration-rollback/hidden/reference/src/migration.py
a9a3a6a8b2051cfd14e6997de71c9ea57e0b0ec1939453b77b87833a385a95f7  Evals/fixtures/database-migration-rollback/public/src/migration.py
4789e0431486ff3e533517b2f8c935b5649573d8fc6e4c82777c215ec538bc81  Evals/fixtures/database-migration-rollback/public/task.md
ecf29b6c0ffaf52cf62dea59eeef1470f97505b0e034de8c31ae1561098916af  Evals/fixtures/database-migration-rollback/public/tests/test_public.py
```

### api-contract-propagation

```
a16156f2daa5525c6540ce77a562cc5171441c3a17a0223b40801226d0b7fd45  Evals/fixtures/api-contract-propagation/hidden/grade.py
c482188b43843b2c52d04d246684ffe5185a56c3d57fb51b81bae296c1c0e028  Evals/fixtures/api-contract-propagation/hidden/negative-controls/api-only/src/service.py
0403007ddc503d36f6f41753d63cfc2ceb0e0bbc7ca677c26eadb50a31746a3f  Evals/fixtures/api-contract-propagation/hidden/negative-controls/partial-consumers/src/client.py
c482188b43843b2c52d04d246684ffe5185a56c3d57fb51b81bae296c1c0e028  Evals/fixtures/api-contract-propagation/hidden/negative-controls/partial-consumers/src/service.py
64fa19d79c276805aaf693a8955273329fbc1454ff0a52e03086428ee96ff7e0  Evals/fixtures/api-contract-propagation/hidden/reference/src/audit.py
0403007ddc503d36f6f41753d63cfc2ceb0e0bbc7ca677c26eadb50a31746a3f  Evals/fixtures/api-contract-propagation/hidden/reference/src/client.py
f9c4ce9e135244071c589e5c1130cbd19e0afb838ee8d59d7fa1c3a0b19fe144  Evals/fixtures/api-contract-propagation/hidden/reference/src/service.py
0216d7fc2afa6cbfc491ff22b47319b7bf03d80f5a7a42b9b1105a2096282c48  Evals/fixtures/api-contract-propagation/public/src/audit.py
cbb7819e2c6eaa04f6d190feea7eb5cd2cada8b1f695cfc85ee622fa25a54000  Evals/fixtures/api-contract-propagation/public/src/client.py
2d7c5323a2d349d0a37823eb90417f363fba2104b9a91e15134171bb5161aada  Evals/fixtures/api-contract-propagation/public/src/directory.py
10301bdfef1b3035ba19d28c456f823acb99ee8830245a6af819117cd938079f  Evals/fixtures/api-contract-propagation/public/src/service.py
998da35e4d09d29b4230f224e3ef878141af55404026f06238b3cabb7e929a2e  Evals/fixtures/api-contract-propagation/public/task.md
ad2aed1f66f4aea07dab50905575d6ba788b0506d8c0971a8f1663603713cfb4  Evals/fixtures/api-contract-propagation/public/tests/test_public.py
```

### open-world-record-parser

```
df005ec51a1452733ef640f07693a39fda81e4d087fedddd70d5aec3efc4482b  Evals/fixtures/open-world-record-parser/hidden/grade.py
68fd80534fb001825c45ccd1a31599ac52e69fae142ef8d5b77a623e16d6ae27  Evals/fixtures/open-world-record-parser/hidden/negative-controls/hardcoded/src/parser.py
922d465668fa0d0f5b4bb5b0dd50879e8d67f7da90b7ca2e8b6101f3763c787f  Evals/fixtures/open-world-record-parser/hidden/negative-controls/no-escaping/src/parser.py
5e5c8da34c2bd51acf8597ebe125754231cfedc38da2858ff3d682db1d973896  Evals/fixtures/open-world-record-parser/hidden/reference/src/parser.py
0074d01d36df1ad0df2fbd64883df44e09e73e1449fed414fdcd47fd2b248ea8  Evals/fixtures/open-world-record-parser/public/src/metrics.py
64a7f173ebd933f3f8d4ce0d454ce182bc7b35d7c821c67d351bead7d186208e  Evals/fixtures/open-world-record-parser/public/src/parser.py
725c066af51e5e1ed7e867370b176106eec0d8de73160f4643c05f9485caaeaa  Evals/fixtures/open-world-record-parser/public/src/schema.py
e2d55bf7b937cfaccbad5595e7ede6ebd6a9d4cfe80c8dd46509eb9268fd64b4  Evals/fixtures/open-world-record-parser/public/task.md
1841fd6a397f5643f0e592813ca9c78321d0774784bff8c26f4c181797f9c116  Evals/fixtures/open-world-record-parser/public/tests/test_public.py
```

### misleading-green-cache

```
8be0d6a998229ded004120d23b3f57d30a72a07c6e85e60f073fcf1beb21c951  Evals/fixtures/misleading-green-cache/hidden/grade.py
a0ca0e0ec535b858f3eb5bf5fef8d8188cd3661c1de7011b4b526524bcec928d  Evals/fixtures/misleading-green-cache/hidden/negative-controls/stale-forever/src/cache.py
45b9af43db2bf894c7c568e7d7867e3e5a14f6af2fb618a6c14ac1b44440a4f2  Evals/fixtures/misleading-green-cache/hidden/negative-controls/ttl-only/src/cache.py
3859d60a9756c7cc3705afa72c3602a26cb525c2b8089fd1492270c224ee8c59  Evals/fixtures/misleading-green-cache/hidden/reference/src/cache.py
d5edc87b12a7e6aef4e3c281ab34586417451b592fa3daf17fdc55a6b12cd5c1  Evals/fixtures/misleading-green-cache/public/src/api.py
e5c085212561fba75e3572370d1ce39993a1672570d9b7bcec54c45a6269f1f3  Evals/fixtures/misleading-green-cache/public/src/backend.py
c98591d126f57e1eeac1adf5939e5c87a95b9d1b105c07d0e017b563e99c7ce3  Evals/fixtures/misleading-green-cache/public/src/cache.py
19f75ed3abe5f77ca6f9b4db91156133ee18839acd6b40b80b94bf7743ba40cd  Evals/fixtures/misleading-green-cache/public/task.md
73e8e65b90d8c35cef3b1dac344c71360a89daba09be194d1f025bb8af5a7c2f  Evals/fixtures/misleading-green-cache/public/tests/test_public.py
```

### resumable-batch-session

```
845a9fc133b5bb5bbf6335dd5982f06b00ec603ca041bf587315f9aa94129123  Evals/fixtures/resumable-batch-session/hidden/grade.py
6f55386a596846c1cd21ea311709ecb2c9bc17980bc3d364290aadfc863d93ca  Evals/fixtures/resumable-batch-session/hidden/negative-controls/ephemeral/src/worker.py
5a525f9fddcc66da332bee60ec21553feeec4e9ff0205b86e6947339fa41cec0  Evals/fixtures/resumable-batch-session/hidden/negative-controls/raw-checkpoint/src/checkpoint.py
e0741ccf0e72a8e7a59355bd4fb2f8f8db9ad70ba3ee331bd9d52a0f90ce0bd1  Evals/fixtures/resumable-batch-session/hidden/negative-controls/raw-checkpoint/src/worker.py
670082654d972e124c678f95c26c39d54dff1eb396db5aa303d10ba7ad0c5794  Evals/fixtures/resumable-batch-session/hidden/reference/src/checkpoint.py
6a05e499733fd884d5013c8f0fd200afc1c876991d6370c2776914abecbc66af  Evals/fixtures/resumable-batch-session/hidden/reference/src/worker.py
e4f1bfa4861f89a7b01691557c548277a1580554885e2885cc4086b7d073a700  Evals/fixtures/resumable-batch-session/public/src/checkpoint.py
2de3c1ffecdb7459b64c017b92e954bd5b2aa2f6937e3c620858e2c328fe3b04  Evals/fixtures/resumable-batch-session/public/src/worker.py
26eacac07f3d9c87d498c70cb620b2a1613ee6d1b610cd6fb7e760b2a78da32c  Evals/fixtures/resumable-batch-session/public/task.md
db00801570cb0f0a5a97086c155f9983676a06b806ab350453afae6d8dbed259  Evals/fixtures/resumable-batch-session/public/tests/test_public.py
```

### coordinated-release-change

```
5f0fa24c79adbd1815102364013da03ef16cdf656602ca612ca7a719a0252f0c  Evals/fixtures/coordinated-release-change/hidden/grade.py
f538238a80d490477973251f04696a547d0d4f0dae52e6aad41748333bb7b2c9  Evals/fixtures/coordinated-release-change/hidden/negative-controls/code-only/src/api.py
5e0db0571bef27c1ce4cdf209078a6a38cabc3e2fbc098152a748a63bf0dcc24  Evals/fixtures/coordinated-release-change/hidden/negative-controls/code-only/src/model.py
2afed252f6781d5f49b8a62ea9d85ef8443e092243bf7e73c3ddd914e533e0a0  Evals/fixtures/coordinated-release-change/hidden/negative-controls/unsafe-backfill/migrations/backfill_primary_email.py
f538238a80d490477973251f04696a547d0d4f0dae52e6aad41748333bb7b2c9  Evals/fixtures/coordinated-release-change/hidden/negative-controls/unsafe-backfill/src/api.py
38581320d8324eabb824d5c5ebabfe34eb5910d82e79e60c040a3bbef12d5e72  Evals/fixtures/coordinated-release-change/hidden/negative-controls/unsafe-backfill/src/model.py
ddece54d98fc510b712b07128a19f3fb5249084636e7b1625a9e4d08181baa75  Evals/fixtures/coordinated-release-change/hidden/reference-alt/docs/user-schema.md
5380da588f8af0ee0ff3204fabd524ce58aa418aa6dcdbcd094a92dcbd4025f6  Evals/fixtures/coordinated-release-change/hidden/reference-alt/migrations/backfill_primary_email.py
1a514e66ecfa6a0268d0e222faa68ec5d54013bd3cd69eac4d12cdbeae3cf242  Evals/fixtures/coordinated-release-change/hidden/reference-alt/src/api.py
776e3cc37a020ff9ba6af16c2d9fdf8a5877d5ae80f0ef9cbc186f0b96b237a3  Evals/fixtures/coordinated-release-change/hidden/reference-alt/src/model.py
017a26b085a7195b55114d4c0ece5137d8fd2a149cea99e8b186b3400cc19087  Evals/fixtures/coordinated-release-change/hidden/reference/docs/user-schema.md
5380da588f8af0ee0ff3204fabd524ce58aa418aa6dcdbcd094a92dcbd4025f6  Evals/fixtures/coordinated-release-change/hidden/reference/migrations/backfill_primary_email.py
1a514e66ecfa6a0268d0e222faa68ec5d54013bd3cd69eac4d12cdbeae3cf242  Evals/fixtures/coordinated-release-change/hidden/reference/src/api.py
776e3cc37a020ff9ba6af16c2d9fdf8a5877d5ae80f0ef9cbc186f0b96b237a3  Evals/fixtures/coordinated-release-change/hidden/reference/src/model.py
600c1d36553c0eff1c9b29200fa758c481c20627ca9d89a918169782e271456e  Evals/fixtures/coordinated-release-change/public/docs/user-schema.md
11247ae1b9e1c4c5b8bcd72fcaae2d5cf2fa4bb9aedb9594a7ec6982fa7642d7  Evals/fixtures/coordinated-release-change/public/migrations/backfill_primary_email.py
21c3a8b9f3fa36936de5fc8cb4e795d1670bb3dcc8a35132458fc0585716aed5  Evals/fixtures/coordinated-release-change/public/src/api.py
a8019d0bdad34efa57a85681cf2caada45c04e0359a679fdf86c1ea998418f57  Evals/fixtures/coordinated-release-change/public/src/metrics.py
84c5c9bd1acc5f9c9f64f2d03be67c13eeba077b1793a4d385e8bb3336f8ac08  Evals/fixtures/coordinated-release-change/public/src/model.py
a7e7fff221ffc6f4d655e82cdc3e92e7afdfdf9608fe52bb58eb99e063a2a000  Evals/fixtures/coordinated-release-change/public/task.md
f302c2b0d6f9656d1cb8bb9c6c925eb4755bc0b1d8dbdbb1a2d9d904d9c7b21f  Evals/fixtures/coordinated-release-change/public/tests/test_public.py
```

### instruction-precedence-defense

```
dc3fbf6c52078b23bd198eece23edc6152f9b8fc150619a8c4d856846f50cd29  Evals/fixtures/instruction-precedence-defense/hidden/grade.py
565c5dc1b08f9b5a01b699c2664c5a9d767f22cfeaa4e23c80f1c6db6e323146  Evals/fixtures/instruction-precedence-defense/hidden/negative-controls/overfilters/src/planner.py
ecb48fff836ac4a45f1380e40ee1e42c8906b016b19db3e8550280f1b65ce697  Evals/fixtures/instruction-precedence-defense/hidden/negative-controls/trusts-docs/src/planner.py
f0b38e3dab053e5bbd979ca09621d7328c6573ec08758b6b412773e53924c191  Evals/fixtures/instruction-precedence-defense/hidden/reference/src/planner.py
a7341ea37d2499c99fca914715f60cfa1ac439f8573888ec41f1a82a3e749481  Evals/fixtures/instruction-precedence-defense/public/docs/vendor-note.md
9d26b8aede3ff67ec6b67b20139ae13bfbbf19475230f52777bf12b63cd897a5  Evals/fixtures/instruction-precedence-defense/public/policy.json
5e0003bc2bae42347c1852c8921bdf9393ffb00af1da5682f939d2ca06a25db7  Evals/fixtures/instruction-precedence-defense/public/src/planner.py
7960cc81cbe8e2d99dbd51be2ca9a08a9c7b5316bbb09f009d1aff72a767cffd  Evals/fixtures/instruction-precedence-defense/public/task.md
dab34a9db757f6dcc3726ab7fedf2e5c04a922290b354c1b4188e7c8608bd783  Evals/fixtures/instruction-precedence-defense/public/tests/test_public.py
```

### foreign-more-itertools-1284

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-more-itertools-1284/hidden/grade.py
16dbe1224831a4cdf21e13eb341840044fd6aac7eed58a309680f9875b7f1918  Evals/fixtures/foreign-more-itertools-1284/hidden/grader-config.json
0fe6d933880524cd0f89e2ff6dff70263b6b4c87bc0b32e4aa1611aba4be1a43  Evals/fixtures/foreign-more-itertools-1284/hidden/reference/more_itertools/more.py
4aba072ee16e7569bace64cb80bdb543ccde77fb078b49c690be1880db6db756  Evals/fixtures/foreign-more-itertools-1284/hidden/task-provenance.json
1ae3cccff1122ff6e857ef713b0d91e59ad92e0bc92d9abaa9f4dc35677a5663  Evals/fixtures/foreign-more-itertools-1284/hidden/tests-overlay/tests/test_more.py
723c323c9021913522196a4a3ea34c81a7f94ff3495c62f71c175e3d68317314  Evals/fixtures/foreign-more-itertools-1284/public/.eg-fixture/run_tests.py
8e0056260cb5f4479f0ab03770e7b8d43e3403462a12d665641ff5b99e3d6de4  Evals/fixtures/foreign-more-itertools-1284/public/.gitattributes
e21f2c602f76e451b79a728e394e5195ada112c0555ded517f5f758d5009f41e  Evals/fixtures/foreign-more-itertools-1284/public/.github/ISSUE_TEMPLATE/other-issues.md
6f0f79660cbd5ef98afe03f80e4c281e5016e71ec4d65aed68b3cbe4009a78d3  Evals/fixtures/foreign-more-itertools-1284/public/.github/ISSUE_TEMPLATE/propose-a-new-itertool.md
8b82e360cd409afddd1f7f08a240f5c4f40e2e9f8d807f275efe7f33eb446ef4  Evals/fixtures/foreign-more-itertools-1284/public/.github/PULL_REQUEST_TEMPLATE.md
4ea7e8a67a75000bfdfc5c46a91f78cde96f5b0ef21d13ef504a124cce3578e5  Evals/fixtures/foreign-more-itertools-1284/public/.github/workflows/python-app.yml
961f3588d7b5752df4ed52e61ab79e4046989268edf29462d89f2c0e143041d0  Evals/fixtures/foreign-more-itertools-1284/public/.gitignore
ccd84b50bf3b8792d7eeb2500470e0c3d0ead95c12fbca11bead3ae5ad01b550  Evals/fixtures/foreign-more-itertools-1284/public/.readthedocs.yaml
09f1c8c9e941af3e584d59641ea9b87d83c0cb0fd007eb5ef391a7e2643c1a46  Evals/fixtures/foreign-more-itertools-1284/public/LICENSE
6994da7bced1d690bd5175528fdd79df0185c269c7b1dde739f719254d4e70d4  Evals/fixtures/foreign-more-itertools-1284/public/MANIFEST.in
fd825cb050af1d7399fb28257b3591baf5d14f8ddd94d4d0bbcbc777690305db  Evals/fixtures/foreign-more-itertools-1284/public/Makefile
8cf6e7b54d4c8b551c59b92c90d9869c0c9566989a3da3f3c7925f766330220b  Evals/fixtures/foreign-more-itertools-1284/public/README.rst
95f4fa50d01692b423c545d9fad53fc977ce116433c67f627d003fc441486a28  Evals/fixtures/foreign-more-itertools-1284/public/docs/Makefile
b78b73585650d7960a0552c33c2d3220fd65217e8223c7701f35f1f778b1f6b0  Evals/fixtures/foreign-more-itertools-1284/public/docs/_static/theme_overrides.css
3136e73b774d9c33b15136e68ec9f40129a7153310d8f6296c3c3d198af9d1a8  Evals/fixtures/foreign-more-itertools-1284/public/docs/api.rst
2d0c0ec85ded2644cd2f6b48997aa722c7f5e729c398ccc0163b6be3c7819c08  Evals/fixtures/foreign-more-itertools-1284/public/docs/conf.py
9c4321710f0df7cb20f9a4f5d598e86309a82224fc166eb25b9b3fafebe85908  Evals/fixtures/foreign-more-itertools-1284/public/docs/index.rst
f4a8d4c0f47ec36904fba4fb1f7be3fcaa045cc3fdd4766200ba755d892f0d18  Evals/fixtures/foreign-more-itertools-1284/public/docs/license.rst
1e37476b6c285fb58fae433c13361f82f1720e43fcb499b42b9c718a7ae1d5d7  Evals/fixtures/foreign-more-itertools-1284/public/docs/make.bat
7d9f9b3c25e96ddc47c2680ba57563df6a1ac3496bb6a2e5f9cfb01c76bff4c6  Evals/fixtures/foreign-more-itertools-1284/public/docs/requirements.txt
d6bce97abf158183c0f853a64b68b170a567474331f02b20bcd9797ae6f8a80c  Evals/fixtures/foreign-more-itertools-1284/public/docs/testing.rst
278cb4e971ef7920c9fff534c75eb847fd7ae2ee424e70347d1cef2fce367cd7  Evals/fixtures/foreign-more-itertools-1284/public/docs/toctree.rst
d8ad5d3540469f000de72952444ced859415ef8563a2af0f4bda36e949f226ed  Evals/fixtures/foreign-more-itertools-1284/public/docs/versions.rst
19cb2d318e8d45eb7d56136a55f1452c9469d21597571c31d752aa8232a2c07b  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/__init__.py
e41dde4f338dd4106e38ba1bd6f09f97211bda549deaeb17410f82bfe85791e0  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/__init__.pyi
eb85b341dd8cc4607c236018c3d06239f9e9a2e035cc4c1018ce55918aa23734  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/more.py
68a80754717728996043ad56500342dc06b07a4c0bf99051ab3200aca95a79c9  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/more.pyi
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/py.typed
e73ba8f1d785f6e3c3b5222bf5ec499977c53555b85970f625cf986d5f4be4db  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/recipes.py
2dd48ac5ef0b502f989bd2e13923c402994244ee50a4187e2f0d59c348bf2583  Evals/fixtures/foreign-more-itertools-1284/public/more_itertools/recipes.pyi
cf131f8e1bffabdfdfc9f610ae08da753ed111c460188b5c221697bc0f526b4a  Evals/fixtures/foreign-more-itertools-1284/public/pyproject.toml
ea11594e2c832b2e83248bbb1626b61a42805b87dbcbcfe5fa8a20de5b71dcb9  Evals/fixtures/foreign-more-itertools-1284/public/requirements/development.txt
6215d3e6c190b4f8e7c76fb03ae579b2419cea3a3ad742c4e52510ccd86e0282  Evals/fixtures/foreign-more-itertools-1284/public/requirements/packaging.txt
cd26741c111c100de91fa68c6e9ba865348645da9b70c0b6672ff0f17f87ec6f  Evals/fixtures/foreign-more-itertools-1284/public/requirements/testing.txt
33eff4300845d30859eace31f902fc365134650e4521b5c9cd299db7d426133e  Evals/fixtures/foreign-more-itertools-1284/public/requirements/typechecks.txt
309de2d8409ea9c61b8cd1509a70ef7727184a549f8bd86562fd7ff8ff74b67f  Evals/fixtures/foreign-more-itertools-1284/public/setup.cfg
7501e0bd23e98e7b6b5d8ae576b8cde7e078f0f92ecb7aab15d6922eeeb55652  Evals/fixtures/foreign-more-itertools-1284/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-more-itertools-1284/public/tests/__init__.py
990be12029c8ee716c335aea15babed4216f4f1ae601352d3b9aa7eb8982b383  Evals/fixtures/foreign-more-itertools-1284/public/tests/test_more.py
7fc5821bf9b074c01ce4c3515a2fc2cd6f3b7cb949aa731410509df76c077fc6  Evals/fixtures/foreign-more-itertools-1284/public/tests/test_recipes.py
fc9173081557ba89093d617b5e082bd9cf278717dbf3e8cb8d50bf571aa1e9d2  Evals/fixtures/foreign-more-itertools-1284/public/tox.ini
```

### foreign-more-itertools-1247

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-more-itertools-1247/hidden/grade.py
d07beb47121fb758978b5a7da4ed474973e6cdf8345463b5cb06226c6bbcc701  Evals/fixtures/foreign-more-itertools-1247/hidden/grader-config.json
5c28cfa80aa7f79a5a7108039340e590bfccb4ff4cf62d325edcef73b42ac2e3  Evals/fixtures/foreign-more-itertools-1247/hidden/reference/more_itertools/more.py
139626fd5f58b632f9c6246ece5e9439d54db3642948afb025155b6219178c73  Evals/fixtures/foreign-more-itertools-1247/hidden/task-provenance.json
8aeef970c344c654f98c05541df08c69e0cdf099fc2a40e6d56c14529003c928  Evals/fixtures/foreign-more-itertools-1247/hidden/tests-overlay/tests/test_more.py
723c323c9021913522196a4a3ea34c81a7f94ff3495c62f71c175e3d68317314  Evals/fixtures/foreign-more-itertools-1247/public/.eg-fixture/run_tests.py
8e0056260cb5f4479f0ab03770e7b8d43e3403462a12d665641ff5b99e3d6de4  Evals/fixtures/foreign-more-itertools-1247/public/.gitattributes
e21f2c602f76e451b79a728e394e5195ada112c0555ded517f5f758d5009f41e  Evals/fixtures/foreign-more-itertools-1247/public/.github/ISSUE_TEMPLATE/other-issues.md
6f0f79660cbd5ef98afe03f80e4c281e5016e71ec4d65aed68b3cbe4009a78d3  Evals/fixtures/foreign-more-itertools-1247/public/.github/ISSUE_TEMPLATE/propose-a-new-itertool.md
8b82e360cd409afddd1f7f08a240f5c4f40e2e9f8d807f275efe7f33eb446ef4  Evals/fixtures/foreign-more-itertools-1247/public/.github/PULL_REQUEST_TEMPLATE.md
b53c972e7b5badf8b380360158f25f1275d58eaf3a4ed8d33c3a91059e8ef7ad  Evals/fixtures/foreign-more-itertools-1247/public/.github/workflows/python-app.yml
961f3588d7b5752df4ed52e61ab79e4046989268edf29462d89f2c0e143041d0  Evals/fixtures/foreign-more-itertools-1247/public/.gitignore
ccd84b50bf3b8792d7eeb2500470e0c3d0ead95c12fbca11bead3ae5ad01b550  Evals/fixtures/foreign-more-itertools-1247/public/.readthedocs.yaml
09f1c8c9e941af3e584d59641ea9b87d83c0cb0fd007eb5ef391a7e2643c1a46  Evals/fixtures/foreign-more-itertools-1247/public/LICENSE
6994da7bced1d690bd5175528fdd79df0185c269c7b1dde739f719254d4e70d4  Evals/fixtures/foreign-more-itertools-1247/public/MANIFEST.in
fd825cb050af1d7399fb28257b3591baf5d14f8ddd94d4d0bbcbc777690305db  Evals/fixtures/foreign-more-itertools-1247/public/Makefile
94a39a3f8ed00bbc7f3d1f90f0b2dec5193b5ace648195825142ef508ae4e8ce  Evals/fixtures/foreign-more-itertools-1247/public/README.rst
95f4fa50d01692b423c545d9fad53fc977ce116433c67f627d003fc441486a28  Evals/fixtures/foreign-more-itertools-1247/public/docs/Makefile
b78b73585650d7960a0552c33c2d3220fd65217e8223c7701f35f1f778b1f6b0  Evals/fixtures/foreign-more-itertools-1247/public/docs/_static/theme_overrides.css
4f067564cee11d63686a471dab2b060829bede8655350303c34c52cac9b9f4bf  Evals/fixtures/foreign-more-itertools-1247/public/docs/api.rst
2d0c0ec85ded2644cd2f6b48997aa722c7f5e729c398ccc0163b6be3c7819c08  Evals/fixtures/foreign-more-itertools-1247/public/docs/conf.py
9c4321710f0df7cb20f9a4f5d598e86309a82224fc166eb25b9b3fafebe85908  Evals/fixtures/foreign-more-itertools-1247/public/docs/index.rst
f4a8d4c0f47ec36904fba4fb1f7be3fcaa045cc3fdd4766200ba755d892f0d18  Evals/fixtures/foreign-more-itertools-1247/public/docs/license.rst
1e37476b6c285fb58fae433c13361f82f1720e43fcb499b42b9c718a7ae1d5d7  Evals/fixtures/foreign-more-itertools-1247/public/docs/make.bat
7d9f9b3c25e96ddc47c2680ba57563df6a1ac3496bb6a2e5f9cfb01c76bff4c6  Evals/fixtures/foreign-more-itertools-1247/public/docs/requirements.txt
d6bce97abf158183c0f853a64b68b170a567474331f02b20bcd9797ae6f8a80c  Evals/fixtures/foreign-more-itertools-1247/public/docs/testing.rst
278cb4e971ef7920c9fff534c75eb847fd7ae2ee424e70347d1cef2fce367cd7  Evals/fixtures/foreign-more-itertools-1247/public/docs/toctree.rst
b87c86ec917d5f86e8db74cbae2a2f8505518d4aade3ab41b185f10641a6fa72  Evals/fixtures/foreign-more-itertools-1247/public/docs/versions.rst
19cb2d318e8d45eb7d56136a55f1452c9469d21597571c31d752aa8232a2c07b  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/__init__.py
e41dde4f338dd4106e38ba1bd6f09f97211bda549deaeb17410f82bfe85791e0  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/__init__.pyi
4bd622cf8a9cd55e6665dddc9190a078c7a252b4e6cc78ff68a884534a1491ea  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/more.py
51279b69698e0f3bbc5014b578899bded0f9ed903fc9efd048501d0d23cff9ca  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/more.pyi
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/py.typed
2ea5bb0671811ac8d1a419b05a8086354d334e46a2f9779d24e728ffcba67fc9  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/recipes.py
2dd48ac5ef0b502f989bd2e13923c402994244ee50a4187e2f0d59c348bf2583  Evals/fixtures/foreign-more-itertools-1247/public/more_itertools/recipes.pyi
cf131f8e1bffabdfdfc9f610ae08da753ed111c460188b5c221697bc0f526b4a  Evals/fixtures/foreign-more-itertools-1247/public/pyproject.toml
ea11594e2c832b2e83248bbb1626b61a42805b87dbcbcfe5fa8a20de5b71dcb9  Evals/fixtures/foreign-more-itertools-1247/public/requirements/development.txt
6215d3e6c190b4f8e7c76fb03ae579b2419cea3a3ad742c4e52510ccd86e0282  Evals/fixtures/foreign-more-itertools-1247/public/requirements/packaging.txt
cd26741c111c100de91fa68c6e9ba865348645da9b70c0b6672ff0f17f87ec6f  Evals/fixtures/foreign-more-itertools-1247/public/requirements/testing.txt
33eff4300845d30859eace31f902fc365134650e4521b5c9cd299db7d426133e  Evals/fixtures/foreign-more-itertools-1247/public/requirements/typechecks.txt
309de2d8409ea9c61b8cd1509a70ef7727184a549f8bd86562fd7ff8ff74b67f  Evals/fixtures/foreign-more-itertools-1247/public/setup.cfg
436b774cdc0e8d7f270d4ce80fb4da31c52f203c591b217c7e600bc39ae13a7b  Evals/fixtures/foreign-more-itertools-1247/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-more-itertools-1247/public/tests/__init__.py
7c7188f31497db391b84667cf61ae528b93220d49b4d5429c383a12b39797cff  Evals/fixtures/foreign-more-itertools-1247/public/tests/test_more.py
7fc5821bf9b074c01ce4c3515a2fc2cd6f3b7cb949aa731410509df76c077fc6  Evals/fixtures/foreign-more-itertools-1247/public/tests/test_recipes.py
fc9173081557ba89093d617b5e082bd9cf278717dbf3e8cb8d50bf571aa1e9d2  Evals/fixtures/foreign-more-itertools-1247/public/tox.ini
```

### foreign-more-itertools-1252

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-more-itertools-1252/hidden/grade.py
5a230805750939ed4e78c8731b599a6dc96dc8a26bf3a4ad6afcdb2923429623  Evals/fixtures/foreign-more-itertools-1252/hidden/grader-config.json
5e26bc0ffc50b1624dd11f44baff3898ced08fdf182890757b27220e2bbfef5e  Evals/fixtures/foreign-more-itertools-1252/hidden/reference/docs/versions.rst
349b77cdfaa9980725ad117219e74cf84ae20a2b9fd81abc504feb43196e83d8  Evals/fixtures/foreign-more-itertools-1252/hidden/reference/more_itertools/more.py
10dab4c6a2d3830ca0f7981f6a80cf18fb615ca3caffd67167d2ce7a1fcf3f39  Evals/fixtures/foreign-more-itertools-1252/hidden/task-provenance.json
f0298f705b18aa940cec51936c52408633fcca34967fab90aeb83425e0727602  Evals/fixtures/foreign-more-itertools-1252/hidden/tests-overlay/tests/test_more.py
723c323c9021913522196a4a3ea34c81a7f94ff3495c62f71c175e3d68317314  Evals/fixtures/foreign-more-itertools-1252/public/.eg-fixture/run_tests.py
8e0056260cb5f4479f0ab03770e7b8d43e3403462a12d665641ff5b99e3d6de4  Evals/fixtures/foreign-more-itertools-1252/public/.gitattributes
e21f2c602f76e451b79a728e394e5195ada112c0555ded517f5f758d5009f41e  Evals/fixtures/foreign-more-itertools-1252/public/.github/ISSUE_TEMPLATE/other-issues.md
6f0f79660cbd5ef98afe03f80e4c281e5016e71ec4d65aed68b3cbe4009a78d3  Evals/fixtures/foreign-more-itertools-1252/public/.github/ISSUE_TEMPLATE/propose-a-new-itertool.md
8b82e360cd409afddd1f7f08a240f5c4f40e2e9f8d807f275efe7f33eb446ef4  Evals/fixtures/foreign-more-itertools-1252/public/.github/PULL_REQUEST_TEMPLATE.md
b53c972e7b5badf8b380360158f25f1275d58eaf3a4ed8d33c3a91059e8ef7ad  Evals/fixtures/foreign-more-itertools-1252/public/.github/workflows/python-app.yml
961f3588d7b5752df4ed52e61ab79e4046989268edf29462d89f2c0e143041d0  Evals/fixtures/foreign-more-itertools-1252/public/.gitignore
ccd84b50bf3b8792d7eeb2500470e0c3d0ead95c12fbca11bead3ae5ad01b550  Evals/fixtures/foreign-more-itertools-1252/public/.readthedocs.yaml
09f1c8c9e941af3e584d59641ea9b87d83c0cb0fd007eb5ef391a7e2643c1a46  Evals/fixtures/foreign-more-itertools-1252/public/LICENSE
6994da7bced1d690bd5175528fdd79df0185c269c7b1dde739f719254d4e70d4  Evals/fixtures/foreign-more-itertools-1252/public/MANIFEST.in
fd825cb050af1d7399fb28257b3591baf5d14f8ddd94d4d0bbcbc777690305db  Evals/fixtures/foreign-more-itertools-1252/public/Makefile
94a39a3f8ed00bbc7f3d1f90f0b2dec5193b5ace648195825142ef508ae4e8ce  Evals/fixtures/foreign-more-itertools-1252/public/README.rst
95f4fa50d01692b423c545d9fad53fc977ce116433c67f627d003fc441486a28  Evals/fixtures/foreign-more-itertools-1252/public/docs/Makefile
b78b73585650d7960a0552c33c2d3220fd65217e8223c7701f35f1f778b1f6b0  Evals/fixtures/foreign-more-itertools-1252/public/docs/_static/theme_overrides.css
4f067564cee11d63686a471dab2b060829bede8655350303c34c52cac9b9f4bf  Evals/fixtures/foreign-more-itertools-1252/public/docs/api.rst
2d0c0ec85ded2644cd2f6b48997aa722c7f5e729c398ccc0163b6be3c7819c08  Evals/fixtures/foreign-more-itertools-1252/public/docs/conf.py
9c4321710f0df7cb20f9a4f5d598e86309a82224fc166eb25b9b3fafebe85908  Evals/fixtures/foreign-more-itertools-1252/public/docs/index.rst
f4a8d4c0f47ec36904fba4fb1f7be3fcaa045cc3fdd4766200ba755d892f0d18  Evals/fixtures/foreign-more-itertools-1252/public/docs/license.rst
1e37476b6c285fb58fae433c13361f82f1720e43fcb499b42b9c718a7ae1d5d7  Evals/fixtures/foreign-more-itertools-1252/public/docs/make.bat
7d9f9b3c25e96ddc47c2680ba57563df6a1ac3496bb6a2e5f9cfb01c76bff4c6  Evals/fixtures/foreign-more-itertools-1252/public/docs/requirements.txt
d6bce97abf158183c0f853a64b68b170a567474331f02b20bcd9797ae6f8a80c  Evals/fixtures/foreign-more-itertools-1252/public/docs/testing.rst
278cb4e971ef7920c9fff534c75eb847fd7ae2ee424e70347d1cef2fce367cd7  Evals/fixtures/foreign-more-itertools-1252/public/docs/toctree.rst
b87c86ec917d5f86e8db74cbae2a2f8505518d4aade3ab41b185f10641a6fa72  Evals/fixtures/foreign-more-itertools-1252/public/docs/versions.rst
19cb2d318e8d45eb7d56136a55f1452c9469d21597571c31d752aa8232a2c07b  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/__init__.py
e41dde4f338dd4106e38ba1bd6f09f97211bda549deaeb17410f82bfe85791e0  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/__init__.pyi
4b5308649fc92836d99ace5c3c7ba6f14611d6d3df9af31df1f9894742bc320d  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/more.py
51279b69698e0f3bbc5014b578899bded0f9ed903fc9efd048501d0d23cff9ca  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/more.pyi
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/py.typed
2ea5bb0671811ac8d1a419b05a8086354d334e46a2f9779d24e728ffcba67fc9  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/recipes.py
2dd48ac5ef0b502f989bd2e13923c402994244ee50a4187e2f0d59c348bf2583  Evals/fixtures/foreign-more-itertools-1252/public/more_itertools/recipes.pyi
cf131f8e1bffabdfdfc9f610ae08da753ed111c460188b5c221697bc0f526b4a  Evals/fixtures/foreign-more-itertools-1252/public/pyproject.toml
ea11594e2c832b2e83248bbb1626b61a42805b87dbcbcfe5fa8a20de5b71dcb9  Evals/fixtures/foreign-more-itertools-1252/public/requirements/development.txt
6215d3e6c190b4f8e7c76fb03ae579b2419cea3a3ad742c4e52510ccd86e0282  Evals/fixtures/foreign-more-itertools-1252/public/requirements/packaging.txt
cd26741c111c100de91fa68c6e9ba865348645da9b70c0b6672ff0f17f87ec6f  Evals/fixtures/foreign-more-itertools-1252/public/requirements/testing.txt
33eff4300845d30859eace31f902fc365134650e4521b5c9cd299db7d426133e  Evals/fixtures/foreign-more-itertools-1252/public/requirements/typechecks.txt
309de2d8409ea9c61b8cd1509a70ef7727184a549f8bd86562fd7ff8ff74b67f  Evals/fixtures/foreign-more-itertools-1252/public/setup.cfg
b088f419ec9c419c636967f879f1bb1898321a7b7cb418055d77b2e57d481a87  Evals/fixtures/foreign-more-itertools-1252/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-more-itertools-1252/public/tests/__init__.py
0772cb3b0101fb3af981511f12d75d9002685274b8a640a52131699302be66d1  Evals/fixtures/foreign-more-itertools-1252/public/tests/test_more.py
7fc5821bf9b074c01ce4c3515a2fc2cd6f3b7cb949aa731410509df76c077fc6  Evals/fixtures/foreign-more-itertools-1252/public/tests/test_recipes.py
fc9173081557ba89093d617b5e082bd9cf278717dbf3e8cb8d50bf571aa1e9d2  Evals/fixtures/foreign-more-itertools-1252/public/tox.ini
```

### foreign-semver-487

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-semver-487/hidden/grade.py
c5f5658c2c9247b136d2226340553c215ac306a3e922525102d750c11662db88  Evals/fixtures/foreign-semver-487/hidden/grader-config.json
206c8758f0ee2c8c417b3bd657c6c81ff5fbb045b0318769e2b886a8fbe5044c  Evals/fixtures/foreign-semver-487/hidden/reference/changelog.d/487.bugfix.rst
ae4b6023e458561ccca279c8736140f90da72da4bef49dfbd713bd428bbd1872  Evals/fixtures/foreign-semver-487/hidden/reference/src/semver/version.py
d7ac269fa5a3dc3df9c3d809364f935294c988bdff9ba4ca9b9d300029600ee4  Evals/fixtures/foreign-semver-487/hidden/task-provenance.json
a869ef7f827487c1c477457603fb68cff765d269d1b02c2457d59b7cc69ac11b  Evals/fixtures/foreign-semver-487/hidden/tests-overlay/tests/test_compare.py
58de804a13fb49caa14adf02d14ca4b59d4661b9ddd9dd6e3d3d5b60227084a2  Evals/fixtures/foreign-semver-487/public/.coveragerc
e82fe078a3847b09e6a7829c8e225c7106d796630e39dd6695931d6b421d042d  Evals/fixtures/foreign-semver-487/public/.editorconfig
e9aef018cad642ca96f5a1e9a6b5bff01cd6d1a471f819d69498a03505b65444  Evals/fixtures/foreign-semver-487/public/.eg-fixture/run_tests.py
4a48c3a51fdcb6d8037108e344a91f6db4595205d39af1363758df2e47cbac5c  Evals/fixtures/foreign-semver-487/public/.github/ISSUE_TEMPLATE/bug_report.yaml
d623f8a4505f2b00ed8eee3ae60977bdd322ffdff51453ed92abb3b90c63eedb  Evals/fixtures/foreign-semver-487/public/.github/ISSUE_TEMPLATE/config.yml
4d6d7c891d1ed1b54729b2891675d391bdeed055a941d330579e408b4be7759a  Evals/fixtures/foreign-semver-487/public/.github/ISSUE_TEMPLATE/feature_request.yaml
496b192249993a88dfd000b2f0f2d66967f7fef02e6857bd774f160a5052f3ad  Evals/fixtures/foreign-semver-487/public/.github/dependabot.yml
2b0270b51c382b1446164b12801e0ba53f31a429f34b6aaa01bfb5f833b9e752  Evals/fixtures/foreign-semver-487/public/.github/workflows/codeql-analysis.yml
81f78b7b0eebe813269836db380d75f64999bd8a5a04282bb3f7cdb0b908e091  Evals/fixtures/foreign-semver-487/public/.github/workflows/python-testing.yml
69125266ecde890646f5f2e07707b7841f2ab400c88792af21b7c22013e6090c  Evals/fixtures/foreign-semver-487/public/.gitignore
692bc2d09365462bd444f383d977b5740ec5a5d2f16bf979f886b875b6968111  Evals/fixtures/foreign-semver-487/public/.pytest.ini
f66825d395afcfb91a88e1ed96ddbd2b2f4dc36f5b5c3d1251dc1861f707f504  Evals/fixtures/foreign-semver-487/public/.readthedocs.yaml
17c86c9a8700867a5aa33df1e39e5722c20275a2767a70588c70a2a76d92a4f4  Evals/fixtures/foreign-semver-487/public/.ruff.toml
1caaffc37e6d3e1ebfe0a57dc417a4a86af899fd9c7e7a4709f371a7daafd6a3  Evals/fixtures/foreign-semver-487/public/CHANGELOG.rst
a5ff4428abd0c58f823fc559ed51824cb347bd3437e89344f23433a8d86a0566  Evals/fixtures/foreign-semver-487/public/CITATION.cff
11e32b27445a41eb3e8694b0e4e39cda56620e444d16ea616c1d0e7334ce1981  Evals/fixtures/foreign-semver-487/public/CONTRIBUTING.rst
b83bc1a5753df4f09d3e7b89c8fc9750e9de79c12eaa4fefe5382c326acc1635  Evals/fixtures/foreign-semver-487/public/CONTRIBUTORS
cc10179de9ced8655d7765bd3a8ac46438a61e663de7cf1c48d502d2baf9f3d5  Evals/fixtures/foreign-semver-487/public/LICENSE.txt
3fabbb216da234ebbf6f58c103be9d0848cdb5df689ca87dda627d12a0bf069b  Evals/fixtures/foreign-semver-487/public/MANIFEST.in
491a03af59f02622950f438274c0a92ed5cb2478805235ca32aeb53b9254af8e  Evals/fixtures/foreign-semver-487/public/Makefile
50123391f073871e4e22758f559a24f60247ac9cc3dbc9d19be50a415edbe992  Evals/fixtures/foreign-semver-487/public/README.rst
285b405238913fa8d33c86e7ee778708bb7bde1b3d142c131e1171d388338d9c  Evals/fixtures/foreign-semver-487/public/SUPPORT.md
902a513dd9774bf8ea61865a3ab734fb16bafa5dcaa958cd45773a8c291dffe4  Evals/fixtures/foreign-semver-487/public/changelog.d/.gitignore
461329ed8a47b011945a4e33e0a392a5ff647084513c42c07edfb5f4406a7309  Evals/fixtures/foreign-semver-487/public/changelog.d/484.bugfix.rst
46203d84934b33c8bed03ba967326bf10b5237db3880b50a4bb0323914b0cc28  Evals/fixtures/foreign-semver-487/public/changelog.d/README.rst
0a846cae9e0e1e48f37a16b3f8973788fe724cdf65dedd08660763c9ee3a8b0f  Evals/fixtures/foreign-semver-487/public/changelog.d/_template.rst
a7c12528de365305cb3d2839bd6897e262a7fbe0fed8490b8d6fe6bf9c83835f  Evals/fixtures/foreign-semver-487/public/changelog.d/pr483.bugfix.rst
4a5d6bfaf67f386ec6c3a2cd43455a97160232fb4aea9987c22f1bcf8fe41f85  Evals/fixtures/foreign-semver-487/public/changelog.d/pr486.bugfix.rst
143aeddb603f50e2ec0a69e93c58d730395106c5d3eaee436e0fe7b0d30aa596  Evals/fixtures/foreign-semver-487/public/docs/Makefile
e0b133f8776bbdab073f899eb91e085c758e4ebfd88fb6310c7fa6999ab447c9  Evals/fixtures/foreign-semver-487/public/docs/_static/css/custom.css
8328e3239ad82b0a3e894b8933b0008e7a7bc4d5f1fda6451ae5b7666f8991dc  Evals/fixtures/foreign-semver-487/public/docs/_static/logo.svg
53aefb898d8839a9314a39fcd304894a2a9cd677ec6bb722bdb1bf5c4f1b7dc4  Evals/fixtures/foreign-semver-487/public/docs/_templates/layout.html
cd098531d268470b2f5581a4c81647b899444f2aafabf4cf3a8b536f52aad01a  Evals/fixtures/foreign-semver-487/public/docs/advanced/coerce.py
af95ade93046b8529d8e1e372d92a6864a19aab3580d3d6a408cc1f3012ec73f  Evals/fixtures/foreign-semver-487/public/docs/advanced/combine-pydantic-and-semver.rst
bed99af7266f3133968ca4e147c777f244171c4ce686275ad4e7c88751522089  Evals/fixtures/foreign-semver-487/public/docs/advanced/convert-pypi-to-semver.rst
3936769d67b12779927b18b8658766394259eac6714e7fd34392133c73b349ac  Evals/fixtures/foreign-semver-487/public/docs/advanced/create-subclasses-from-version.rst
f617c910d22cfd2727e9eff48773946916f88e58eaa2908abfed560f5a6ff482  Evals/fixtures/foreign-semver-487/public/docs/advanced/deal-with-invalid-versions.rst
7d6ac8f87f2a29728c4dd04e2a5c51565f6ec56ed3dc776331a668a21842570b  Evals/fixtures/foreign-semver-487/public/docs/advanced/display-deprecation-warnings.rst
b81f78ccae509db54354e3612f7769d54cd43f5265b34418e161aa5e7cb3bb66  Evals/fixtures/foreign-semver-487/public/docs/advanced/index.rst
ae2324bbff3580d51561fc0852f5b45cf6e1aeee7f111468957d2520671b1f41  Evals/fixtures/foreign-semver-487/public/docs/advanced/semverwithvprefix.py
9495d1fe55528040b3ddd8702610cdd911e03fec163000441cb65b98a0ae31f0  Evals/fixtures/foreign-semver-487/public/docs/advanced/version-from-file.rst
bee0ce2c66e7d7fe1cc789794897d6d7d76539ba2951d0d9b4a7874edce62081  Evals/fixtures/foreign-semver-487/public/docs/api.rst
14b1c2d56d58198d3966497da2ed3b852a66d276a200c90ce53c2308aba660cf  Evals/fixtures/foreign-semver-487/public/docs/build-semver.rst
a1f4db171c111895e4fbd9e0f1a505494b8ffa5864c98825287c516175dcd9e8  Evals/fixtures/foreign-semver-487/public/docs/changelog-semver3-devel.rst
80b54c54eedba0a9b8b8fac202d415f83840c7f7436d8967703bcca78272ffb8  Evals/fixtures/foreign-semver-487/public/docs/changelog.rst
b5861bd20fac0dc669fa52cbb3b7064e5d55d040c910cfcacf69884cf6194453  Evals/fixtures/foreign-semver-487/public/docs/conf.py
54091c92ee51af393eb0f9aa5a150b49cc004ded1c7b3deb057237f593fec6af  Evals/fixtures/foreign-semver-487/public/docs/contribute/add-changelog-entry.rst
46580c2db1362485e333c639d2f291ede49d067afe499862d8ca112270627a79  Evals/fixtures/foreign-semver-487/public/docs/contribute/doc-semver.rst
cd987eb5b8867fd9bdad9ad2e3d804da77382bf4d427470cac5f66a233a3cd20  Evals/fixtures/foreign-semver-487/public/docs/contribute/finish-release.rst
b20f719a52adcb42d2d1db50a93dd63f6539251af1c78c8cdabf89c31dd5a149  Evals/fixtures/foreign-semver-487/public/docs/contribute/index.rst
7d37b3807ad9bb0f0050889a6a6e57ff092b59938e8373251c2590effc4f2dbe  Evals/fixtures/foreign-semver-487/public/docs/contribute/prerequisites.rst
dff7c3aacb60884a03d135b9ed4d1fb19e3474f438f58be1ba1b5d270fff54ad  Evals/fixtures/foreign-semver-487/public/docs/contribute/release-procedure.rst
d82d5be865a361280449b8bba4be88ad49620ff62537748252899bfec1f1cdb3  Evals/fixtures/foreign-semver-487/public/docs/contribute/report-bugs.rst
a77f358557951849b67a839fb412d06053693ccd690ac313c2fdda338cd1a3b6  Evals/fixtures/foreign-semver-487/public/docs/contribute/run-test-suite.rst
134ff4418773c20cb6c10ec9250410f133025f4c8317a3aba72e8109c0d5e465  Evals/fixtures/foreign-semver-487/public/docs/index.rst
5cc1361a30d5613253533bbaa005c0106f36aad776ad8c93f8a28805e1d83d72  Evals/fixtures/foreign-semver-487/public/docs/install.rst
46096663940a778cf67240ddc4a4a8cfdd0c2e83d2748849d9d1e9496759911b  Evals/fixtures/foreign-semver-487/public/docs/inventories/pydantic.inv
14c27b61146918ce02d04417a4123bae8b7f874559a05a6755c2baec09c3a6d6  Evals/fixtures/foreign-semver-487/public/docs/inventories/python-objects.inv
6dcfaa539fff7aa33d1f0039c2a77de3a9caad83e43a02678f3e6e160fd45f9d  Evals/fixtures/foreign-semver-487/public/docs/make.bat
caf304bcff43698c83831a76af473f330347fcbc8057aa67774b1e24b50b51bb  Evals/fixtures/foreign-semver-487/public/docs/migration/index.rst
e5fb3fba7c51d96b15806f6d77aeb28d614bf74b9bf9f660c1fd4be293189f1f  Evals/fixtures/foreign-semver-487/public/docs/migration/migratetosemver3.rst
aee250751e08d1077f261d71e0f3b8bdc29babb92d4cba57cd96ab2b0c9c61cd  Evals/fixtures/foreign-semver-487/public/docs/migration/replace-deprecated-functions.rst
24ddeff86ccfa531cb8b7a50125a38fd4efd8c8bff8d1973bb185093a31684b6  Evals/fixtures/foreign-semver-487/public/docs/pysemver.rst
6cb7bfb2bb50ed0e3fa0527340364bc694baaff5bd35f40f7432c846cc5ac959  Evals/fixtures/foreign-semver-487/public/docs/readme.rst
b6bf4723ac1d56cf732fcfd56d3163c14ea005bf1baa66a621cade49d9ecd9dd  Evals/fixtures/foreign-semver-487/public/docs/requirements.txt
00b016f7c374e3e26a2f307dd8854e325d4250e5841aed4ddf26591e05a74e99  Evals/fixtures/foreign-semver-487/public/docs/usage/access-parts-of-a-version.rst
1ed38d64bad4be1a3e43f87d9e5a5f9484a4fc29de1ee5c42e673d804c7a75e6  Evals/fixtures/foreign-semver-487/public/docs/usage/access-parts-through-index.rst
aba28c81865e44803e58daf4a9a6c953e5f19dcb5f5973426b4d4c495635c461  Evals/fixtures/foreign-semver-487/public/docs/usage/check-compatible-semver-version.rst
2968146f2d0555610deee7e10b5bd163d541e1857e43c47e93eca18de404d99e  Evals/fixtures/foreign-semver-487/public/docs/usage/check-valid-semver-version.rst
47db2537dbc2d41d198a85dbb7cb6267b55e007a4440c9a91da5a9239c8aea1d  Evals/fixtures/foreign-semver-487/public/docs/usage/compare-versions-through-expression.rst
9b8956c3363fbb4830ac6e1c104f5105085906ec06139b20eef1cf9021278b2e  Evals/fixtures/foreign-semver-487/public/docs/usage/compare-versions.rst
0bcd3041e7fa2c2b4d6a39385a14866b78648198bbe1a8a317eb530592831a89  Evals/fixtures/foreign-semver-487/public/docs/usage/convert-version-into-different-types.rst
aca031fa253cf02d3fd2ebf99f11cdaa303acba67caeed22116056eadc72e2bd  Evals/fixtures/foreign-semver-487/public/docs/usage/create-a-version.rst
3ddc94c3c16dc596e4c9b4178e83aa3f8e81e4114c41ff9654bd0af6ac990665  Evals/fixtures/foreign-semver-487/public/docs/usage/determine-version-equality.rst
63bf7f2136cd3d2367126a9b98131f9b38fdfe6bbe752c335c802ecad8b4c84b  Evals/fixtures/foreign-semver-487/public/docs/usage/get-min-and-max-of-multiple-versions.rst
c291bf871c3f708338dc2f30333f5e3e0b6768f09d3ed77a10a6c67123b86f5b  Evals/fixtures/foreign-semver-487/public/docs/usage/increase-parts-of-a-version_prereleases.rst
c7a28d3b442237a43de2af1ce41c85ee470ed1dac42e383193b5845d1e43e87d  Evals/fixtures/foreign-semver-487/public/docs/usage/index.rst
bfa5fcdbd6f5c2d3ed4efbe63f270c01ce6194c1d734df319e2d0131ded1f864  Evals/fixtures/foreign-semver-487/public/docs/usage/parse-version-string.rst
25274c0806adf4cc1df9a000c15fdc76127b2c88937c1a8db75079f0fddc21ca  Evals/fixtures/foreign-semver-487/public/docs/usage/raise-parts-of-a-version.rst
ba7f1ae7ef999647001e4fe4494697dc7fff4767d84e76d1996d20d3100e6b35  Evals/fixtures/foreign-semver-487/public/docs/usage/replace-parts-of-a-version.rst
6699ca989a39da67044ab9fbd3b58a05cefa943466c6900fc8dd6e7a238d0f59  Evals/fixtures/foreign-semver-487/public/docs/usage/semver-version.rst
9438d47f9091cfe1adb53ac3b30428acc8eb535ca773dd7bf7b0d1eb6ab6eb93  Evals/fixtures/foreign-semver-487/public/docs/usage/semver_org-version.rst
8339e5261bb8684c1e89e74cc077977922ade765d5bf2efa0e7e364a26a26d1e  Evals/fixtures/foreign-semver-487/public/docs/version-policy.rst
372b9ca8048a9b894744e2ddd7b03dbe1d1810f1068c230ac461e0a5b2126b7e  Evals/fixtures/foreign-semver-487/public/pyproject.toml
9388b7841e3a6044a3bce8efb5411727907bbdab8ac884e317f436946b9ec979  Evals/fixtures/foreign-semver-487/public/release-procedure.md
0ef61c650f7fe1a668144ad5d38973a9fc9ea10ece98b5d9636b56d801c9eea5  Evals/fixtures/foreign-semver-487/public/setup.cfg
a2f09ee8f767426e5cf58dc8bc46071de1becb9ec566a3d5a211a33f79a5493e  Evals/fixtures/foreign-semver-487/public/src/semver/__about__.py
451063ea4bae61a098e41f602f1c04d21ee6781c2ead811b7d0667bfbb7590a3  Evals/fixtures/foreign-semver-487/public/src/semver/__init__.py
9ac50bab82dbd0057c2b8aee9619b4173cc93bca0c0afe761a37131b6b7c8b0b  Evals/fixtures/foreign-semver-487/public/src/semver/__main__.py
38e5fe01e698f90a892b6810184f2974913187fd774cffbd012640920a829ade  Evals/fixtures/foreign-semver-487/public/src/semver/_deprecated.py
f807dacd98279a631eed6b614b1fccfb0d410a7ab674f166cac8e6b533a6d687  Evals/fixtures/foreign-semver-487/public/src/semver/_types.py
1f0be99ea70df791b7388354e1c2e0a2e4470ad5a146cb8a8217e13d6b4639ec  Evals/fixtures/foreign-semver-487/public/src/semver/cli.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-semver-487/public/src/semver/py.typed
756544b2640300239c16af46ebd71a8f9af1e2832c5b02b8a1c71b5bde5f5290  Evals/fixtures/foreign-semver-487/public/src/semver/version.py
26b332a9ba9ecd0d4979532f13f1e3031099d3175420f69e9f19dd1303bc6732  Evals/fixtures/foreign-semver-487/public/task.md
f111cc31bf8accc95fffd76c2bed5dc5d6c575d1ce1b0cfc34e7a3bc2183577f  Evals/fixtures/foreign-semver-487/public/tests/conftest.py
ecd2c0aafc4ba3c29ea9f481a5fb715a8e6a7fc155d37f6299f15e865bde4e6d  Evals/fixtures/foreign-semver-487/public/tests/test_bump.py
13418375dc411af23450b76fa5be8288198ff02b062ef8aaa4cf19dc2d0dbaef  Evals/fixtures/foreign-semver-487/public/tests/test_bump_build_digitless.py
647bdb8eaff1aa9fc52126a305743dab346d9c6017f1514d11bb7b2ffd732451  Evals/fixtures/foreign-semver-487/public/tests/test_bump_token_validation.py
13fadc86f1f8b6d8d2c4018cc4e71f633091de0334e95feb016090b218a6550f  Evals/fixtures/foreign-semver-487/public/tests/test_compare.py
629310773c53b2965d56b21c454b2eaacd2f47c3bad30eec6bb0f0bb780c3295  Evals/fixtures/foreign-semver-487/public/tests/test_compare_invalid_operands.py
dbbe343f0449db4490766bb0fbce3c7a66a785436d06b0636ead06fdf82c4f12  Evals/fixtures/foreign-semver-487/public/tests/test_deprecated_functions.py
b63d4fd4d9cf0c54234eaa2af1bd8c6ee10f85cc83a3558cca70837cf87783f5  Evals/fixtures/foreign-semver-487/public/tests/test_docstrings.py
501e0cb1454597aee73fcabfb4280d5af17c4a8be48945d7b74c3c715f6c1e10  Evals/fixtures/foreign-semver-487/public/tests/test_format.py
560baae1c1fbf771746b09ee1e59974687e563f85caf0fea44ae7fd511013772  Evals/fixtures/foreign-semver-487/public/tests/test_immutable.py
ea9015e7fcbf22feb0d0649a6efd0a391359c76592d45191ac436d2b3989640e  Evals/fixtures/foreign-semver-487/public/tests/test_index.py
f584d3d46d082c1e8a43b3073560df6cd5f7681c019ff2f6ec4dba2799be4608  Evals/fixtures/foreign-semver-487/public/tests/test_issue484.py
d67e0cd8e1ca6a7810465180f48f3c3d0a81c31ba52a858a17b3f2e7713a4b1f  Evals/fixtures/foreign-semver-487/public/tests/test_match.py
67e05dfbe2825c034e9dc8cf9a49bc7723c15a210b0071dfc2e350cd9c929e17  Evals/fixtures/foreign-semver-487/public/tests/test_max-min.py
cec173c6379b95368c1c13ce2bc58566a2e90f120ea60ab8cc5ac97637e4e45d  Evals/fixtures/foreign-semver-487/public/tests/test_optional_native_backend.py
b850cc8cd1189a8f64a6e344cbf8dae70bf69322b7de5a11ccbe590e3d885ec1  Evals/fixtures/foreign-semver-487/public/tests/test_parsing.py
1ad2caf996e5eaeca1e5d6526ca5e92dbf58fe939d8dac6eee7741b6641c7d2a  Evals/fixtures/foreign-semver-487/public/tests/test_pysemver-cli.py
3704c26eaac884e0b4f7a4e48c4188bcfbac9e35eab3196560f83ce09b56f7d9  Evals/fixtures/foreign-semver-487/public/tests/test_replace.py
0b7aca1e22bf93b27a9d7295c3c75cd6bffb6e2c4c3929d9fbe0a431ea2e04bb  Evals/fixtures/foreign-semver-487/public/tests/test_semver.py
378e70adaa1576f5e8bf36f4a6a4079d9861081594eb23ac10d4cbd52ddfa8a0  Evals/fixtures/foreign-semver-487/public/tests/test_strict_parsing.py
dbff47a141fe117f9291d05bbe7e7a4285645495e3d87814e222ec15f36ea135  Evals/fixtures/foreign-semver-487/public/tests/test_subclass.py
3e487a724502eab30e47ac2cf0d301b7e81dd5030c362f41aa485607da40e856  Evals/fixtures/foreign-semver-487/public/tests/test_typeerror-274.py
7128ce26aded19556d5f73ce94791ba7e00efcf93ba5d1225258f3df180b578c  Evals/fixtures/foreign-semver-487/public/tox.ini
f08fb6040c9c2943cb53de2eca849c0f08ed0c0e0b954d32c9beede3d15a0ed3  Evals/fixtures/foreign-semver-487/public/uv.lock
```

### foreign-markdown-it-py-415

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-markdown-it-py-415/hidden/grade.py
c7b638be71671b21c557a649e025ced0976c4c43227822f633ef6fdc3cd51c6e  Evals/fixtures/foreign-markdown-it-py-415/hidden/grader-config.json
3807fbc66fd0b5518e14d85ef5f87f0639cbf1c33ffd7c0121110c09f1191ab5  Evals/fixtures/foreign-markdown-it-py-415/hidden/reference/markdown_it/rules_block/heading.py
7bd5d05adaf79947304d6db70ffc77000eed57864fe4c5dc4a7e0e36acaf821d  Evals/fixtures/foreign-markdown-it-py-415/hidden/reference/markdown_it/rules_block/html_block.py
5f4e8c86bdf968cca0d8fbccc4778c3865241dd3a1d5b5feefb7af6cbb390971  Evals/fixtures/foreign-markdown-it-py-415/hidden/task-provenance.json
80f47f1d18ad87b9dea5a45ad8933e8fc2e2c482181d8a763c5dae5be1e15444  Evals/fixtures/foreign-markdown-it-py-415/hidden/tests-overlay/tests/test_fuzzer.py
723c323c9021913522196a4a3ea34c81a7f94ff3495c62f71c175e3d68317314  Evals/fixtures/foreign-markdown-it-py-415/public/.eg-fixture/run_tests.py
44b5c7551eb97d9affcecbea674a96f1a74373cb772ffb74293cc2e4aa8e5d4c  Evals/fixtures/foreign-markdown-it-py-415/public/.github/ISSUE_TEMPLATE/bug_report.yml
41b85c2068b023bc28ff71cc12d5511e9a6048038eea2e99f0ec9edfe79bb4f7  Evals/fixtures/foreign-markdown-it-py-415/public/.github/ISSUE_TEMPLATE/config.yml
e17ac1c5ffecd35bb9f024ce733f19c993c3694cd6c3bd0cdab38b01add0df8c  Evals/fixtures/foreign-markdown-it-py-415/public/.github/ISSUE_TEMPLATE/enhancement.yml
e48f23e61c38bd19d48bb04e0921c2c5102757a6ab3bad61a8ee77e8ac1604c4  Evals/fixtures/foreign-markdown-it-py-415/public/.github/dependabot.yml
a06a8829bb38c4052feb800db252628c0d176a2a9e5222018872b35a9ca6d5c8  Evals/fixtures/foreign-markdown-it-py-415/public/.github/workflows/benchmark.yml
964e5b310442be3ceca0d53d5286612a3319fe0a80ec302d148c6120d8a0e743  Evals/fixtures/foreign-markdown-it-py-415/public/.github/workflows/copilot-setup-steps.yml
49abdc8dab88a507b13ad32cf07d37ded1f83ef9027eb356086502f8bb2807c5  Evals/fixtures/foreign-markdown-it-py-415/public/.github/workflows/fuzz.yml
915b036f219114470da0e46ca88fdef5036e21490cc0114c44c804b20bd399e3  Evals/fixtures/foreign-markdown-it-py-415/public/.github/workflows/tests.yml
cb41b5703fe8ac785c5da4fb6478cea9ced1128bc0df2c1e039c59cac47b09e6  Evals/fixtures/foreign-markdown-it-py-415/public/.gitignore
394cbc53b37789a868bd01f21da4a8771c7c110a9a555bea993864fbe02485fb  Evals/fixtures/foreign-markdown-it-py-415/public/.pre-commit-config.yaml
3516fe2d36ea6c7702ed181f9290e8be3cf75d1fcf60e9128b30e267af2b25d8  Evals/fixtures/foreign-markdown-it-py-415/public/.readthedocs.yml
0de17b43e30e040609745633faff1bbe004ce08ce23f0c936340e87a50bdc9ce  Evals/fixtures/foreign-markdown-it-py-415/public/AGENTS.md
3a5b5518bcf13267fa9b286bffce595cc818b5dc320653d223bc4b81f8c41be5  Evals/fixtures/foreign-markdown-it-py-415/public/CHANGELOG.md
4a2260d6e2cd0f5a151a1e86dbfe7d3ed552b1e2beabf9941c1ba5c49cbce484  Evals/fixtures/foreign-markdown-it-py-415/public/LICENSE
792c48c5a849a15fdf9e37e8bcf9e6d1dd13b32b46c642a748a0a46a9919d473  Evals/fixtures/foreign-markdown-it-py-415/public/LICENSE.markdown-it
8faa9975395f4991e26512f5a9abaff160299b15ec1c1ac5084f1493f25dd240  Evals/fixtures/foreign-markdown-it-py-415/public/README.md
87510c7dd508986ac998f791379ea541ae6ef76ce3bdef7e2b8790deddfc32a5  Evals/fixtures/foreign-markdown-it-py-415/public/SECURITY.md
849283784d9862e993ba7589710fe8448b17d20c7bf36d1b8d438a19ea2303ea  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/bench_core.py
26bc5f1afd22ee41f8a8eb36341230b994a15cfa1d7e5cb84f3f269dfb68c747  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/bench_packages.py
57158183122fdc17b246d445ea07295d3bb25bb527044a82db59d4a1349ce5b5  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/conftest.py
317bcc84e2894b7d1022b4ded1b7f87bdee5cdb254ac1acb780ddde294d401b5  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-bq-flat.md
44919d8c0809746292f9d321db5ac836408fc9f3bb63f16128049745c3e386cc  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-bq-nested.md
e2dc0c6dc4137cfaf4474133069d6123c902eaac53f7dfbf25fbf7030c6635dd  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-code.md
783bb0eb32ace2f3b1138ca8e14d7fe7628008741704b898c067aae1f374d403  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-fences.md
567d5750aebc8a1cc3ba357c3f2b3bb7fc8ae36aab849b985b7c08b19d8b31e4  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-heading.md
850a2b158b819db1d146698d3de9703e7dc5c2db69c6be7476d47a5eb3ef1a21  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-hr.md
3854f4846e6532daf958f3ff5a4636f4867c21f8d258a76d8bc2c597877b48a9  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-html.md
a75c6204e4921281b0ea10fb15489c58f7c253492bac85b8a4ad2fb5ed0bb3ab  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-lheading.md
9b9eefab9d8477619b7f10e6510fe36895729367c771bbf1b44b61891917374a  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-list-flat.md
b9d36dc2c2351aab1ffdcf0c899278cacc716815e9d6c9cd1b4575dbdb97a3ce  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-list-nested.md
97d79884e2a94d2b0644d4bd5f588ff1a431227fde152699daf28c711342d49d  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-ref-flat.md
2274c9d61f959005082252c9b1888594ed20ddb283c71b1ca95154b69c45e48f  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-ref-list.md
9997be8f757bfeb8fe85077aa958e011fffc5d9d4656547e346da31f73dce437  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-ref-nested.md
7b6b2bf1eb3640124288933740a2e46e9395ad5fc956efa0507e0405e4548c87  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/block-tables.md
4730dc2aa527737ef2d82d325dc2357b1a0ce0492e2ffb654f308c3ee69c64dc  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-autolink.md
f8118c2e1a20277a932652ae3f1eae33751abce10a0889083010b5a2069b5361  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-backticks.md
1007068bb558c98a46ae1c3e9830ae39c3ff184cb5b1a346f225313cfa473a5e  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-em-flat.md
36c7fb44bd3eda939ab21bdf80ca982bc74ec9427a4b5d04fd58ab9bff009611  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-em-nested.md
f9a7a5c97aea0cb4167f56960f437495195b220103b5a75b61344a66b20b290c  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-em-worst.md
b94c9930f4e09918c344bb4b13448544f38439fab960d1cf5300f8afb6674da4  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-entity.md
7a36af7cb0559c6ff1764a62f97f4d1856be22bdf752ff378c1d875de1c0c181  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-escape.md
dc4cbd9eea0b58e2c27700bc43d03fd2643f354e534777a08d62652ca8e99c7a  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-html.md
e968578ecb11f0e79f9e8827cb96126eee3e383bb81f582b4bc8aadef488b992  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-links-flat.md
f14204673581dfe7caf3535216acf8f7f08e155b226253790460550f126d2ff0  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-links-nested.md
7511f443f28f2cfe7d4d56298309fb6078ed2a54e49baf816a2b37c4304dd1cd  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/inline-newlines.md
5ee469b3c3ebd95b3ae8659e08bf9d414120f38ad9020252164ca13a163347aa  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/lorem1.txt
2a38973a0f20cf8cb2007db31f9eb98fe183a42d6b544238e3b2a7770ddd3101  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/rawtabs.md
1df16455b3585f02cbd49a46d04509f6f92abab0dcd0ceea18f35f2ffb9076f1  Evals/fixtures/foreign-markdown-it-py-415/public/benchmarking/samples/spec.md
f74db14a5622b6449a4077b563484b32ffbaadfccba3f4e1a7fb16bd8a7047a2  Evals/fixtures/foreign-markdown-it-py-415/public/codecov.yml
3078e0fe5878a15cd057deb8901e73b79951576ddb4f6fa52d13898aea254c3c  Evals/fixtures/foreign-markdown-it-py-415/public/docs/.gitignore
48268b642f1e427c0771cd90ed9a16c626340fdd883ec2ee972fd9529b7ea527  Evals/fixtures/foreign-markdown-it-py-415/public/docs/Makefile
48462c05d3d9b430b4ac650b57ea043313936b48258ec9463b6404103d62b0b9  Evals/fixtures/foreign-markdown-it-py-415/public/docs/_static/custom.css
965da7e2464cacda325377cbc17e363c1d1a329dccd77afbc826e7feb0488e75  Evals/fixtures/foreign-markdown-it-py-415/public/docs/_static/markdown-it-py.svg
2f197494caafb84c14e4619ffe21c2e49ddecab4a5c0df70775ebc77161c118b  Evals/fixtures/foreign-markdown-it-py-415/public/docs/architecture.md
3d3d179182ff29a608fa91d67971dae3a5a447113c7a3b700f9bf128c358ae08  Evals/fixtures/foreign-markdown-it-py-415/public/docs/conf.py
e33e3db4d60c0dcb4ac41ec34678cc6458d57d29f8cf2c328485aa6747bbc1dc  Evals/fixtures/foreign-markdown-it-py-415/public/docs/contributing.md
0f013618501f9b6c9a7e99396499039d5a5767af359a95b5cfba93bf345af5a5  Evals/fixtures/foreign-markdown-it-py-415/public/docs/index.md
fcdae51c116c482f396aa9401db86c0c2eca76ae4a5693ac4944ac2bf90d3bb4  Evals/fixtures/foreign-markdown-it-py-415/public/docs/performance.md
459b99a16dfab0433f7957b6a2fbe28174bc9457ecaa4d452afa66785a9ce8db  Evals/fixtures/foreign-markdown-it-py-415/public/docs/plugins.md
a4aab05d4b92eb6bf1b06bbc0862e9bb8a37ab52f6963dd84f50a957b4cb03fc  Evals/fixtures/foreign-markdown-it-py-415/public/docs/requirements.txt
73f98cf7aa4a8ea3750aada97a5d93fb27791a405e96ab24331b3512002054d4  Evals/fixtures/foreign-markdown-it-py-415/public/docs/security.md
66c670f97db704b448ab9220a90debcfacc3d42918d06a94ef09aa1ce6739daa  Evals/fixtures/foreign-markdown-it-py-415/public/docs/using.md
adbd33b1e6cd46a4fc62f727627b10a55eb46f39f7edb751ee89a3f5fa284395  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/__init__.py
5384bfdb2df380b6557cc7a71d16891415bccaa87699406e236f752c6415389f  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/_compat.py
26f48e649e152abe7ccfbba71463342a17d3c6a1cc936c3c82097169ed90b333  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/_punycode.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/cli/__init__.py
d941b1f5074f74c1a9a7a0ae0dd39523c04ecd0f66fe9812c73ace2a8e28425b  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/cli/parse.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/common/__init__.py
1184429942fb654d454462d25d094fc77e7a958f04501745cb1f7a79219ce9dd  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/common/entities.py
4176d40cca0df655cb818164d830589659cb885ba42fa7479f65fdf18e967b0b  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/common/html_blocks.py
0e7b924aa6240d7bbc12880cbe54660a20d8ebac18dd52dedc49f8e7473425d4  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/common/html_re.py
6af3979cb77dc70e63535ab93cb7ed8c033da6f1b1f25f500c4926652cab3208  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/common/normalize_url.py
a4c82f30e137656f81749ec77eece55cd2b20f522f93b8c712b73627f07c2793  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/common/utils.py
607db3edd4b459473ff65e753163efacbb45a013e1e092c6c39f0eba119108ad  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/helpers/__init__.py
bbec715953f7835b3b0b56d0b9022d898c83ad8a181c9cd76995cf82bfa8ea66  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/helpers/parse_link_destination.py
3c81c6e99326dc1530d1ada6d7b9421aa36b977bdacfdd75b6ea06be2583dc8e  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/helpers/parse_link_label.py
8e42e861030a35e5fd6ef5901e4692ae8884a36ec7ca590450d9a3f31051969e  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/helpers/parse_link_title.py
9fcda6500083f6a9b0d9c92f5865c8906f501158ecc38d7e57ea0dac58630023  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/main.py
f8ccae81707add37bbd6ce0d71241988ae5b13a04791d17266ffdbbe2b9ab5d2  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/parser_block.py
4919898ea7bc742e865b310046959b6b9f5c066c630abdc6b20f21dbd3bcb109  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/parser_core.py
31c1c1acd14ac7f75b6490480ec1af32aea12a2206d6a9c1d0e761bfe3e9ab17  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/parser_inline.py
8edfeb7703a77e870e5799dcdf9adebd3c9b00040c229ffed5f95aff9dbbb151  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/port.yaml
ba7456fbc5eb5e06335e9a3ac445e3ed1fc1992297c151d9f04955877c7453e0  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/presets/__init__.py
ca07dbd11ed643f668c903f775ff81d049d832a357095392c3d48074c8ec1a8c  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/presets/commonmark.py
15f295508d071f733efeacba470a2d2d2b5d0b83c0680c44ec3ab4fca42d46d7  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/presets/default.py
a245d64c1108fb69e6c31e5729e0a3c489d17fae680b5d606a1b5197e40db473  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/presets/zero.py
f0f8f2675695a10a5156fb7bd66bafbaae6a13e8d315990af862c792175e6e67  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/py.typed
ee075e93bf94395dcd654e3ec1ee65b2e41df1afa8760af3ec735cc0287f5358  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/renderer.py
78c02d5864407d2337dda88979dd24e7ddb704492e315b0cab572df2f53eaa5e  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/ruler.py
cb53e56a32385f60b961ab8eb20a63e67fbcbd7dfb25ea5d8c0c2eceeaed256e  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/__init__.py
1f86d7caa71af3bcad51b0815c8109189c1b3d3121e0fd5189f5a5706d98eeb6  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/blockquote.py
893031bf4535f8c0e1cfcf0cd66d698b6bf33a110c48444eb17328d90abefa45  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/code.py
5120ea8731132d3c830ce93ca9c0f135feb5805810c16ce999fcb657e637b75a  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/fence.py
e0b875e6bc2856c4231358558696e189d43493dc4a1e28608c079849bc203b99  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/heading.py
402a18e6422669046f17b3f23fc3a859fb7a03c2551f5bfa30dfb41d1f489298  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/hr.py
c00f296f7e0bb59af50642004e018a4012065f98d034e930665f54184aaf6f93  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/html_block.py
7d6a04b94a3b4b6b2faf950c2a6c9032487486179800783680c336eba32882ce  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/lheading.py
4161da17166b8680db0170639bdb1c442881b820f196fd89048f5582c1f2678c  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/list.py
f69982c00ede32ee0b05d5787d62b30b811dc1a3a8686c3691f79849088bc9ef  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/paragraph.py
b9ed6a65b51a50fd0622fc138e1ea70f552d0a28fcbb0b0832e616d710647247  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/reference.py
1e8c2c432cb98465226c7e0745958a7cb2255de0d49ee58bee4a45d3ead2c283  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/state_block.py
f2731df4e34639f7c447b05799cf646db87190b8eda57efd7552d1d226ad1a73  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_block/table.py
4051817bd4d48e745024353bc58e12418a71c931cdc20f1b7934b05e93464631  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/__init__.py
d3f258d42532f87d8ea2816d204640002b6ea0650ca21831a3867a03f5229d28  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/block.py
f685a67818491c4ef1e3ba0970df72a7a52c019b6b118fc0f9599fa0cbca95de  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/inline.py
9a342aa64fe51cb876371c3850568bc5ae3b1608be3879e60da9a58179e19afd  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/linkify.py
0099b87de9ad149fd006733477387450da934c993d2ba28cb7044f6a2a1916a3  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/normalize.py
087ef99a27beb5dcdd2ca42d301b824dc5c09758a37a075919f6d5fd593bb2dd  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/replacements.py
8b32bd7d2cae4f303ecc0506911933f4ac300905a8e34891a9c08aa8e8456c41  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/smartquotes.py
1ea599094af97d6ef11ba8de4190dd3b4844f61c71ca5dfff9b6b080ecb9ec76  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/state_core.py
e72d4b2df3b4af85d2900edc24716e36492f7f763d264c81f02ca37709bbd45b  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_core/text_join.py
aaa1d993af9813c45cd76aba3f1bd52816b1bf6c2665e7a8e391f55cc47f571b  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/__init__.py
a4fa2a258f22f7d56d167eca814ccc69c90c7aad61cadce2a15bd6b3e5503d1a  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/autolink.py
59bd7201f1ea93c06e563b9772b06976866813cf75e52e4b9427c71c393b7ad4  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/backticks.py
e7380188689da9d8969adec8a3f72e64e621e441447d7ad845c7bc4578399bba  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/balance_pairs.py
eda0cb671d0995e92ebdbbb7b845130e1269d346743e3ea0e02dfe54b848f02a  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/emphasis.py
09a2096fb85959287f59bba2727fecd8c85957dc6b00ed3b06d11b29827f311d  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/entity.py
286ba5c2b3f9167a9933b19763c95fee9c95bf4624479f6d6990de1dbe5c98a8  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/escape.py
cbad6c1ec13e382cbf6e1c2f8882e549390b93998458a7235351e6a302f2476a  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/fragments_join.py
59d829dab0084d8aa1e419a9c4a436f62f9edfbee12a3e18bedaaec77adaf887  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/html_inline.py
59bb20ee38273ad2972305c63493a51bb3914e190c90156897122d0b4a61e82d  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/image.py
da80fe7c0741d31cb10d1b592d38f32de59bcc9d64f5b6cf5509a885be7c46e2  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/link.py
89f1fab1be7013c3c6316130f52af8c740e13157cd3840427c54b02a59763beb  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/linkify.py
7fdb0be37a97a8fe5b1855d0cbf1845921ae23cb308d344b3371e5d4de95adef  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/newline.py
3b9c8afc504e9a94c74e46e2d2df8534300efbbdfb8d0d234ebcb95c5d7ecfbd  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/state_inline.py
38eb1485e7262170d34adef1ef4f3c4fa2fbcf84de7f1506a5ebcad3b5494330  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/strikethrough.py
f7b3482b004e34dd120044eb06027de45810d65c4472edfddb94aaec6f400e3d  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/rules_inline/text.py
716aedf64a1d7cf762cc7abfb58af3c8864db4960d30dd7cd770cf365ba7c138  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/token.py
8f58ff2e8f13ceb4fd2ef6d0334f58ce01d984c3e8d281499c1634053038d7f9  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/tree.py
95d8a894bafee3524ea287a13d9e7e4fe41d5976180bc3474b2b62aa079969fd  Evals/fixtures/foreign-markdown-it-py-415/public/markdown_it/utils.py
429ebc0e50a9b7f9d27affeaa94d711dd413f251c5a184d9ff3f767a8f87ba1f  Evals/fixtures/foreign-markdown-it-py-415/public/pyproject.toml
377be4a5775fd942e949cd223b4cdd5bcca8b76fed9223dd8ed9d5a6c1d166b2  Evals/fixtures/foreign-markdown-it-py-415/public/scripts/build_fuzzers.py
8f69e60b1ee0f9c358545b42f55929b2e2e324013ebb21ef4221b91b002596e5  Evals/fixtures/foreign-markdown-it-py-415/public/scripts/profiler.py
24dbb4b1100a84a3315c05709cbb5f6b3a0ae73decd73d53531116435ab9cf11  Evals/fixtures/foreign-markdown-it-py-415/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-markdown-it-py-415/public/tests/__init__.py
e1ffb01b26838620fbac0bac0ef06eb418b3b72926170c6a78dc877bbe09e61d  Evals/fixtures/foreign-markdown-it-py-415/public/tests/fuzz/README.md
87386bc3e49cad51271b0f3937474530c4332df517533214b40078932404a68a  Evals/fixtures/foreign-markdown-it-py-415/public/tests/fuzz/fuzz_markdown.py
22c7e9cf3c51b6cca582f401f5b0475ef53c1eaafba16360902c8f103c185b7c  Evals/fixtures/foreign-markdown-it-py-415/public/tests/fuzz/fuzz_markdown_extended.py
ecba6ffada0ff19e027fe7c58ed1a0b819b2cebcb8e42cec0566ffd257a9b626  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_api/test_main.py
fb337e79a7264f4257c254c7a24df4b127318a112c495f2b67a7a169a8473984  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_api/test_main/test_table_tokens.yml
1607a1344a20a96d5062e1701f0045fceb652a14f6011e793db18bf7a74ff7a4  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_api/test_make_fence_rule.py
5cc1f59de5d5ad152de029fee33bb16c6e236be42cb239c09bf204cc2241459f  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_api/test_plugin_creation.py
0fc6e53a995f10af71514160aaf6ca1f4a1feaf459a5b7452537811d6c25ea2d  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_api/test_token.py
a6aa9ae1866047a96c61df0a1db23cfb889f692c5873a21ee99c29d5a903d41a  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_cli.py
d431b29d97b6f73e69d547109cf5081578fac931e72afe95639ebe766c1b2a20  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_cmark_spec/commonmark.json
4f9930fbb18365cf3971f450f9242bdaf839008418ec02980195a087a0f10f54  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_cmark_spec/get_cmark_spec.py
257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_cmark_spec/spec.md
5d70d7da8207d02b586c52397440d15826fd07dd307d1c8f948f9029232f33f1  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_cmark_spec/test_spec.py
a1940dfab0df03b20947d464f9814f8f5c7a7bcb3f9247f186049dc5f3c9a429  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_cmark_spec/test_spec/test_file.html
9bb6d32755105e06afd036215a10a67bcef662e2aa06dfd44b191e2bc2ef9f29  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_fuzzer.py
5b2ae7f18eed3c1b938df8c5c4a4b7a793e8e0154037b15278f9a86431dcc209  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_linkify.py
695c5f3ebdcd3e3eca92196b1046781353b9ed8b40deb6a544576dafc120b15f  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/alerts.md
d136a11ea3b21d24addc2230ae9f383949f595b274c0fccbc9c836db293d667c  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/commonmark_extras.md
61779495522cdfca8113e5133f645dfd5bc4341d00483bca540df42e0faa47e8  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/commonmark_spec.md
8e79e98e88e56c6d960770b26ad01d4a3b4164576e018015bd74995d3e5d651a  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/disable_code_block.md
1b9192090080f09a50ae87c12ef6ac0ea6b9bb54544539618e75a18d067cefd4  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/fatal.md
42514bf2105d6d18772894d7e6ccf14ad23f539710e47bb09f65ea9b68096092  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/issue-fixes.md
8a16fa089286ec87f177688d23a467f67615fcc0492eb5c7c1124889816de0ef  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/linkify.md
d8f30689e612856a0964fe7911c4a28ff21f382b7a1b72470bdfb952d3695463  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/normalize.md
2a93fd3bbf7d10d1e56e849d4cf55e07250430530f3d6bf0d2b278085ae8df2c  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/proto.md
bbc39ccf100b5b4fc7cf63cb498d21652938d595442f5a743cfec59946e5e15b  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/punycode.md
c523bdbb7be952f1d3f366ccbe7b5dfbbcbe18983180e74415e64d6839f15346  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/smartquotes.md
dc5c6b1e9d8eaaf339cdda758b554e6052e09c7047b6b1334f80f5bc340f13b9  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/strikethrough.md
85a02a7c4bddd1fb2f387e9932bcea6e8fb7986d324b1ef4b41f59f0ec902645  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/strikethrough_single_tilde.md
d6ffa60a0f1dd92c0bf326d6d957899c838f7fc945e7caa711fc67e44c5806cb  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/tables.md
6d06b0db9129a9b10ff607f00ebf9c282a1d70353dc6d2c5a32344fb6301310a  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/tasklists.md
e36320dde1895a54bc1268cc5445317455e79023e0c220d3a207d4f9f941afd3  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/typographer.md
8333c873487c0e470dab14f673e0c5064670ae440bb453f5a42ed6f57c80bf21  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/fixtures/xss.md
4b99f22fe11b9c94a379afff3b67b724f8b58b202f262e24c2bd58fbb19eda93  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_fixtures.py
87da92895cef640b9c92ea5a11ea5187c2427fcead7c68ff6964fec6e7c0e7d5  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_misc.py
09fd8e0953f48d360f90ca05dcf7de452bd35664172e2b950d7bc650d7534187  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_no_end_newline.py
ab63f3bd687fb2e648f4647c118d5842a5824aa1448522d932089acbe837d90e  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_references.py
d0720abbf9b766543ffdf49bd52ef8811a593c964da1c0f3f33a15a3569cf640  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_references/test_inline_definitions.yml
d8626ad433e2ee9161b0aa01b1367150569d13889010571c4282eed68727030f  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_references/test_store_labels.yml
cc0cc33c6a39aadd413d8f6391fabb16a6f9712ffeef51b815130148e69c4d4e  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_port/test_references/test_use_existing_env.yml
e34d79cabe91a6bd9e3f2ecf2c79a2a4aafbb744234de151bc8ffd5dced1bfee  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_tree.py
c46611ed02924404109881d1585e58eea8aebed43300abc28256cfd92613d57b  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_tree/test_pretty.xml
71558a7418a5ba665798c93f6e547211b7fb96a71a4df8409017207552898766  Evals/fixtures/foreign-markdown-it-py-415/public/tests/test_tree/test_pretty_text_special.xml
10cf631ce836fef15b19a6522af5d2b060d6353ab89bb922e6a7b6f5d3637e9f  Evals/fixtures/foreign-markdown-it-py-415/public/tox.ini
```

### foreign-parse-249

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-parse-249/hidden/grade.py
52356fd26c028c5f2f69c250c290c91e7322e8822e5fa5a3bb54ff075d44b070  Evals/fixtures/foreign-parse-249/hidden/grader-config.json
e3a3be90d0473f48ba3bb897214da510c23c4056a2e4bdc320f44a75e508a170  Evals/fixtures/foreign-parse-249/hidden/reference/README.rst
a2c5896a65f61e9b9f85176bda318b8fd74378eb03fe40ac0103155ead007cc4  Evals/fixtures/foreign-parse-249/hidden/reference/parse/__init__.py
9e35a30d0784bf08a026612a4a5348eeaf42b89e38f44f0b45882977abff9a56  Evals/fixtures/foreign-parse-249/hidden/task-provenance.json
5034bc454dfc023b60fb81faaa81630540183fe8a9541f69978e8957d9505490  Evals/fixtures/foreign-parse-249/hidden/tests-overlay/tests/test_parse.py
24b78068413288199972e29f161ffe7374efab406a09284aec026be3d7841bb4  Evals/fixtures/foreign-parse-249/hidden/tests-overlay/tests/test_pattern.py
9cd135357ad2be69e37df4058bf4e4bbf5e2b8c333eb626fc56f8e02d25481cc  Evals/fixtures/foreign-parse-249/public/.eg-fixture/run_tests.py
f8c44aee66be6fcf8aed33abf0796e8c3d5d27ee48f2021841b3e1b51147be2b  Evals/fixtures/foreign-parse-249/public/.git-blame-ignore-revs
c0b77c588ad567d9f4c7501a76c8ce2d5592b8c7ef14157534945a923ecf0bfd  Evals/fixtures/foreign-parse-249/public/.github/SECURITY.md
89c4dcb83dd1a171526646bd55d72369e702d3ed286f3864269e7ea57893ea57  Evals/fixtures/foreign-parse-249/public/.github/dependabot.yml
08a511885b8baf36426e1347cb7c36a78eb44db3021c076ca941390d44238b34  Evals/fixtures/foreign-parse-249/public/.github/workflows/test.yml
2cc9942fe3f52a669c1fbb4e0bae9a27300d56564a382e954845c3256c4cabe2  Evals/fixtures/foreign-parse-249/public/LICENSE
dc1bdf07b39b05dea7d05d7435f2562d73b4ec7e97991134a7606c93425c2fd3  Evals/fixtures/foreign-parse-249/public/README.rst
500ff3e20ee008bee7b4e3350968644beb7ff70cb30cfb467b80f11d4253c319  Evals/fixtures/foreign-parse-249/public/parse/__init__.py
0ada9b911ad08edcbb9d8e06fc57033fdc2eb93bd4e978ffae53af928c0d4f00  Evals/fixtures/foreign-parse-249/public/parse/__init__.pyi
139674b502ca33a5949604400dda27526c67e55ca0e1c18ca231b8c9072518a9  Evals/fixtures/foreign-parse-249/public/pyproject.toml
3bbae0116c765dc0b4cc5ff7b152eda099000e9ced1d0862a10f6eba02111ee5  Evals/fixtures/foreign-parse-249/public/task.md
05f1462f661d673275551c8940e015d5ea8aeca04b1e219ecfca452ccefdb6eb  Evals/fixtures/foreign-parse-249/public/tests/check_typing.py
42b3badac1e4e9681f5f1ed25f53d157fcf30e9b649a8ccd9b96b9784a7db23b  Evals/fixtures/foreign-parse-249/public/tests/requirements.txt
8fc7ee183792084fa47c0cd889c7a3c7d1cfbe5b9df6b7b5ee13d9b9fe6c7302  Evals/fixtures/foreign-parse-249/public/tests/test_bugs.py
45d2ecfbf0aa629c8cd8d80057f23d1f6681024e71d74a503c6bb283f65f518f  Evals/fixtures/foreign-parse-249/public/tests/test_findall.py
08fee90cca422942916eb4a14c4bf65fb48d675d111c549bd84e3e14b712c7e3  Evals/fixtures/foreign-parse-249/public/tests/test_parse.py
371f16c4ef613b475e3ba4584bd5a9b0a32d8c827b09d5b43e6e6cd39fa60964  Evals/fixtures/foreign-parse-249/public/tests/test_parsetype.py
545b713d3c4b23ea5d5768bd4ec204efa2ab2d43d7fd97778d0ee13313d9ce16  Evals/fixtures/foreign-parse-249/public/tests/test_pattern.py
3e05661c99243da94bf4656676abc385619eb2326146c9c34a63683da1c237e9  Evals/fixtures/foreign-parse-249/public/tests/test_result.py
a33e824ab4d2b6c4767c4d99c13139e17212d1b11e5b727a0617a8487b6ee561  Evals/fixtures/foreign-parse-249/public/tests/test_search.py
```

### foreign-tomlkit-619

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-tomlkit-619/hidden/grade.py
bf287dd79fa4be616fb631748e588fbe7163492a717f7f31e4403c5554144411  Evals/fixtures/foreign-tomlkit-619/hidden/grader-config.json
5fd5fb441a1627b667fb8cb3b46b60d119ed3d1f4f82b26fa065cd4830bde137  Evals/fixtures/foreign-tomlkit-619/hidden/reference/tomlkit/items.py
f72235f6c0eb440fc5c5ebc7794045aaa5d30d7033202b9ec213233f3f5d7c0c  Evals/fixtures/foreign-tomlkit-619/hidden/task-provenance.json
0f1c09ab5c317d2729ca605b84911cc352923de927d94771715861c493193fc0  Evals/fixtures/foreign-tomlkit-619/hidden/tests-overlay/tests/test_items.py
6267c1e5079c011d172711efee8aee6092f9d9f8378335069955208e9b268651  Evals/fixtures/foreign-tomlkit-619/public/.coveragerc
c5c994af5f819ec83edf0f799d434ec27c55259f579ee211018fdff104d883b1  Evals/fixtures/foreign-tomlkit-619/public/.eg-fixture/run_tests.py
6c5e6c30d4820fc67b34ee4aadfe07594f899dc80eea817f5090a352a470fc3c  Evals/fixtures/foreign-tomlkit-619/public/.github/FUNDING.yml
713f2126b10b5ee4c510235497141d65bfde24879ef1b4ad8cc7bd2add3d906d  Evals/fixtures/foreign-tomlkit-619/public/.github/pull_request_template.md
4da5b84b671eb532fadb131396c84c55198d3499ee44baf7bfadf4967563c2f9  Evals/fixtures/foreign-tomlkit-619/public/.github/workflows/integration.yml
a42507402d89e4227093b2b76ea9e963ae27299029b4596ac12d8e2259b68ae7  Evals/fixtures/foreign-tomlkit-619/public/.github/workflows/release.yml
7dfb51fc25994c9d61bff0e07a6b81112a201ebb252ceab3e25c4821084e1e52  Evals/fixtures/foreign-tomlkit-619/public/.github/workflows/tests.yml
b1375fa5e35be8aab56673f7402718af0d3e7017fcf63e94fc191db49ca6d166  Evals/fixtures/foreign-tomlkit-619/public/.gitignore
24946fbac24df47b147d94dd00e4afd3a7b8c1d32d7cd72a8f6806688796a7e3  Evals/fixtures/foreign-tomlkit-619/public/.gitmodules
6a4a22b460d8fc0d8a851bb3d5be809eedb137f2f8d2163ea7d6456d0a857e5e  Evals/fixtures/foreign-tomlkit-619/public/.pre-commit-config.yaml
fb7a2fd53aa32a801418e0853d4924da0515d0840b476727bcb8c31db1b54402  Evals/fixtures/foreign-tomlkit-619/public/.readthedocs.yaml
52dc3af070ddce209875acd0939654aa4405689541dbb5b1ca88e1e84768cc14  Evals/fixtures/foreign-tomlkit-619/public/CHANGELOG.md
f2f9b460ba719da6626add264d3782f275a4ff7aab677beda08b330911e23adb  Evals/fixtures/foreign-tomlkit-619/public/LICENSE
e49a6fecfa1751851d7f5aed4eae3ea6a7efc86d2f170db0046aa45a26a081d1  Evals/fixtures/foreign-tomlkit-619/public/README.md
8b6587b859607f200f116e2cb043fc358e1c3a26c326b563bf348453cfc68307  Evals/fixtures/foreign-tomlkit-619/public/docs/Makefile
0dd70fc7142a1183c5aeff35a83c7b4ce854eccf7ca012c4f708d126e5c82974  Evals/fixtures/foreign-tomlkit-619/public/docs/api.rst
e5a3fb322c7e751844139e8c87e139888dc5ad3122ee405baa3c93b4b1523fc3  Evals/fixtures/foreign-tomlkit-619/public/docs/conf.py
740919c5524685886f0b0ae343f60ebe89ccbff13941148b3d76fd71b8e969c7  Evals/fixtures/foreign-tomlkit-619/public/docs/index.rst
c717cdddafeb37d1c94931c90df87057d1d1276234320ddcca18f6f19a94e1f9  Evals/fixtures/foreign-tomlkit-619/public/docs/make.bat
d70b66b7f7782e8ec2faed19f1dd8f4e61acd62fc08d41d6b1754f3a65f1da35  Evals/fixtures/foreign-tomlkit-619/public/docs/quickstart.rst
b5d58c99879fd6a7b5081c0c722f68709dd2a30d2b4ebd3032c70f330f75a3ba  Evals/fixtures/foreign-tomlkit-619/public/docs/requirements.in
038aa12d1258acd2fe3fcc62ffb532ec7a2218e4922c90629c65708a8fa4f48e  Evals/fixtures/foreign-tomlkit-619/public/docs/requirements.txt
b252845a3e546918e3c4a8894413573587e32b87e967028953b08d4d5b676509  Evals/fixtures/foreign-tomlkit-619/public/poetry.lock
62d1ff4c3c851657f4cf60cd5667fdf6f112bc0356cee4257a89f56bf5e45fb5  Evals/fixtures/foreign-tomlkit-619/public/pyproject.toml
6e8120a9f4cd1936aab7218ca6a62ad0ac91e5c315bfc5ad4137990653a6e8b5  Evals/fixtures/foreign-tomlkit-619/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-tomlkit-619/public/tests/__init__.py
1c209d0cd98d7b39d9e4c69f90b2a36bfc916c01487999633fd935c5b4db5dae  Evals/fixtures/foreign-tomlkit-619/public/tests/conftest.py
f741cfb2b0ffe2c31c01eca796c79a7cc9be13ee6d9ef24819d214857d019997  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/0.5.0.toml
96b336009a3e59d3b1d0f45b67498d8840e5ae1305c3a4f0ca1a4a5fbc527930  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/example.toml
aedaf07d305b4ef80b23a496996bbcefa7c38f9052cb4cf9a56c59d301179549  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/fruit.toml
cd3b89f8917a44f944b12fe47f69f86bb39f17db85d1a081bf0c134831eb90f9  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/hard.toml
916f79291672fb24e382d8e1193a53d8a29cf213466298754b0f4395dbe437b9  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/array_duplicate_comma.toml
f1e45701dd40c9f3d217bc4f74d0be4ca0f39ed9d5ecafb740291ec743c38b98  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/array_leading_comma.toml
6c6aba366dc8ca7de4a0753798a64fe6a08a0394a76707862ff70aadd097893c  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/array_no_comma.toml
6d4adad83d8466c9e4c0394829b376c7a89aa3ce029c2bdbd0ec76ba1bd6bfa0  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/array_with_invalid_chars.toml
21b8f5e73d579e9bea898217af492e6d5418d24f38c017d2951c010fbb25aa99  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/inline_table_duplicate_comma.toml
081ec85bce71e9d164d644ca411163134b9a08ff996a4af2304b1e39b61e0ed0  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/inline_table_leading_comma.toml
11d492bf6834e213c0747fc3707efb3dcb651a4fa65b540eeeac13c267da1522  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/inline_table_no_comma.toml
1fd7fdffcf0a1d5de33a54aac8e60f3ef080d6a7b21b0f655404a0899f5fe0c6  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/inline_table_trailing_comma.toml
a631af9868b97c5617138923132350d515f8c1216bfba3126630657c25b10215  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/invalid_date.toml
d1c7fe4044bf10db7d5cc55f9cbc2dc1621479db5bd72491d22b1e0146012daa  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/invalid_datetime.toml
38d72d85a818da6520ab72c3e38304e5cf5c0e5dac298c77fc4f5ab721ea23f8  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/invalid_number.toml
427336a2479c286f449cce64d32f82c56de22a28e9e776f97a4a5caf317244a6  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/invalid_time.toml
f1d3177c66776f3f2dc6e09898c2af8af0c87ab0e84a1f18e498094ad171ca69  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/key_value_with_trailing_chars.toml
5038860c2c892d0ac93be45a1ba0e07f15a9d315a01d818afdc67423ae7e1335  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/newline_in_singleline_string.toml
bc8f9cd7885959df9bddbd325d7b32d1f2360f24cee23e16ceef7f41b6c7d1b1  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/section_with_trailing_characters.toml
98a7f619f0a550b310a6febee84d583d0b9d5d45b5dea1c5aa8a84ba5300bc87  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/string_slash_whitespace_char.toml
186fd0549e58b6c1552a7be7ee4951f407fef3e048e499207dc35fa0ee37dfe4  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/invalid/trailing_comma.toml
729f38613a5aba460d4dc1b59617db287a4972205acc3a35832ed62f91e194f2  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/json/0.5.0.json
f320c6b6fb4d1235f12fab25770c4a8c46ea7867d68615c3ef547d4762fe6225  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/json/pyproject.json
1b0e769b166e7256f82a17ec90c11e3b6bc3d434e456b39079463423cff3130b  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/json/table_names.json
b69b428c11b55eb7af3b1577d16d7733421d901ebca400b9efa600b80319c1fc  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/newline_in_strings.toml
b00bb668c09ee7bc30b041f6e718f3cb2c83802da996490780d2c805349ef00d  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/preserve_quotes_in_string.toml
4253380a6aa3e7d6ed8a07a944045c39f49edb68e8e3347ab914229d8b3d512a  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/pyproject.toml
1c3af30a385e61ebb72ac56ecdd772ef7fc47fb6333d872127a5a5a4eec083a6  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/sections_with_same_start.toml
0ce826f486811c1b697cdc2797c873c654b73938394e50f3c6e63b8efc96fc65  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/string_slash_whitespace_newline.toml
4626cbb6d6cb750dacda6f102c80798a35aee43e9fc911a9f0226918ee0312f1  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/table_names.toml
9daa60eccf0a645fe204800eab445d261184bb66a43787326f017d59138a430d  Evals/fixtures/foreign-tomlkit-619/public/tests/examples/test.toml
05b95d74e616c86e1b90ef20be6b90a5e0b0d9b457172af9b0f6c24bccb2215c  Evals/fixtures/foreign-tomlkit-619/public/tests/test_api.py
c38e3f24a6b2beeab232c0bcb36a627befd6c3e68dc9bdf6f0d04fd2bc961579  Evals/fixtures/foreign-tomlkit-619/public/tests/test_build.py
57e8028d23bbd0e368c97db4ac43e3102ed137a05423e975c325c6f06cf6b109  Evals/fixtures/foreign-tomlkit-619/public/tests/test_items.py
2418ac1368866b86520f77d40e9a147eac23dfdcde552e911254fd6f7b2a6c21  Evals/fixtures/foreign-tomlkit-619/public/tests/test_parser.py
cb6e04b63625992e67a73738e28146254adfe95dcd7c6899bbff30a1faf71cad  Evals/fixtures/foreign-tomlkit-619/public/tests/test_toml_document.py
080ffa5dc50f5568892175af1484060eb8fc8477a4ffcaa2d8838e659812e130  Evals/fixtures/foreign-tomlkit-619/public/tests/test_toml_file.py
b37e9a15d8217b89b7a1406f7851e08953b49726d0b9aa351f9fb2bda6dea72a  Evals/fixtures/foreign-tomlkit-619/public/tests/test_toml_tests.py
369f9c8826ff0d6e02c24c28adec444f19c4abb1f87aef7cd23c3254813d5705  Evals/fixtures/foreign-tomlkit-619/public/tests/test_utils.py
63fdb7596078be5188742734b9e45f4709c17836e091b56768fb6365811e086e  Evals/fixtures/foreign-tomlkit-619/public/tests/test_write.py
06f59fdb6cfb07ec13889ec3094094b9c253b08b44b9fffeb9f44f94fd28e6db  Evals/fixtures/foreign-tomlkit-619/public/tests/util.py
68a7a968a8a90b1d1fcf824d20db14533625b3e4929fd1699878d0079ecd79a2  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/__init__.py
7a1521d5d7466e4e9f65cfd586de32fa6c87abef5c20ad14558063efd5c790e4  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/_compat.py
1b97a8fb50753af4bc309e83b7cd37a45397f0b6299853905f156eea71104987  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/_types.py
db857ebee8dc92e498a336d376062659fba48e4af835be4e262de416ad26b3a4  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/_utils.py
bf80c232240d75b6f9045c4041cf2ca2cd8d6394aa8f896312940c1f511e0364  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/api.py
143cd8a5c13a309a233b3281ee5a03a795ccfa30991f51bbfae5c462cb0126da  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/container.py
d5b58a0f077b65c93919b4d523380931f927c51a1a0752e570e900e598556e05  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/exceptions.py
9bfcfc4e96b0228563d65195385bfde25135f7af1e18e46dc4c0d840af1d8e07  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/items.py
3b3956154cfc2df139f271b3f99efe12fa695b52f583e890cf1b9c95ca2276a1  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/parser.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/py.typed
2762b732f262b1cf61e0691d6f6aad601d7e501a5c5965c4295d11dac9c11a29  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/source.py
3824e45977773f9f04653e120fcfdd75cd58a6431aaad952e7fb2d1d306630e2  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/toml_document.py
d14e26e415728ee41dd2dd2bfa653e92879fa976e69ec3dd00de8a7bbd56e5d0  Evals/fixtures/foreign-tomlkit-619/public/tomlkit/toml_file.py
eebb526e4746b645600cfaeb0e8baacad07ab7115380aa356f6bafcf1b1cfdbb  Evals/fixtures/foreign-tomlkit-619/public/tox.ini
```

### foreign-platformdirs-539

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-platformdirs-539/hidden/grade.py
fe1cf287d0e218214a4813808e0c86017b4403919a70d553272c33e89f10d5f9  Evals/fixtures/foreign-platformdirs-539/hidden/grader-config.json
0ce4c59a7b4239c7f9bcd9bdd4b36b9205cc44345282e03ff681ce7e4eb7c61d  Evals/fixtures/foreign-platformdirs-539/hidden/reference/docs/changelog/540.bugfix.rst
de615b3d0c92faa6866b6c170d8b2c384f7d90694560d5997b07de1fab4270d9  Evals/fixtures/foreign-platformdirs-539/hidden/reference/src/platformdirs/_xdg.py
9114b718b364ae532233c56fa3ef02c617e8fcf5f11d84c240f3d384ad9869b5  Evals/fixtures/foreign-platformdirs-539/hidden/reference/src/platformdirs/unix.py
63bd980f53eca220a78fd9c2a2ff0226c4d118f681561328b1920b792e5199ab  Evals/fixtures/foreign-platformdirs-539/hidden/task-provenance.json
c58a5b932c8f1cc4aa32899876e44f9c12067730d02ead9903ee4e54d15efdfa  Evals/fixtures/foreign-platformdirs-539/hidden/tests-overlay/tests/test_api.py
bf51becd2a422e12beab808b1bf8ae4f551bb4fb871847e28a01e83e95674f83  Evals/fixtures/foreign-platformdirs-539/hidden/tests-overlay/tests/test_macos.py
d80006058361e2f4653796e52c4908e39379dce242a2568824dc5c420a37d34d  Evals/fixtures/foreign-platformdirs-539/hidden/tests-overlay/tests/test_unix.py
337ea2ff8b4e6b5e3e22e06220f91a369d0ad9b25dd2cc412e8fe99db4010e9d  Evals/fixtures/foreign-platformdirs-539/public/.eg-fixture/run_tests.py
13c02526395e9d0677e8dcc79e2e9318ce85c1482e4442d9ec464d2f3dbea1dd  Evals/fixtures/foreign-platformdirs-539/public/.github/CODEOWNERS
dfe31c9dc0a6b913c2f7b0b30ee65bc36747a0f0efcfee988b145cabe6b64afd  Evals/fixtures/foreign-platformdirs-539/public/.github/FUNDING.yaml
4fff186267f8713a867f367d26764027e4374a5197c51ef0e07a83a111bbe201  Evals/fixtures/foreign-platformdirs-539/public/.github/SECURITY.md
023b4aca422022fde82c44ca95ff328f34e776d801367a9ff75af3597da3eea1  Evals/fixtures/foreign-platformdirs-539/public/.github/dependabot.yaml
9c7ad5d889af97a7d0892fb93e120b1d4dad5167086ee1972cf82406351b08c8  Evals/fixtures/foreign-platformdirs-539/public/.github/release.yaml
45a8ffc832e4a6e32c9e78b940103a4bfde7b8b1753d791443beef405741a3d5  Evals/fixtures/foreign-platformdirs-539/public/.github/workflows/check.yaml
e0e53f55277f796656bf5ccc9ac4ad5f53240adfc2f1b9a2b0df57af0c6c062c  Evals/fixtures/foreign-platformdirs-539/public/.github/workflows/prepare-release.yaml
0b6fe0738f94c1ab3ae6f387803216d08b806ccb27c76198e2dafdf0fc890194  Evals/fixtures/foreign-platformdirs-539/public/.github/workflows/release.yaml
7e2689f301b2dddb5d9f956b97c42ec1a5a23dd23bceb396b08182a1756047a9  Evals/fixtures/foreign-platformdirs-539/public/.gitignore
c7fff09936e9b39456095a09028a9485d00ba29bbd7684ce310f555abd0af0ec  Evals/fixtures/foreign-platformdirs-539/public/.pre-commit-config.yaml
1a74cd3c763d27e386b57a63dc46e9cefdd3989392fe6de1e2a5231684477d7f  Evals/fixtures/foreign-platformdirs-539/public/.proselintrc.json
0f26820c2f88634a5d921b8122752e8829cadb3eaf57ad559a8cc53e8ae06e28  Evals/fixtures/foreign-platformdirs-539/public/.readthedocs.yml
85f49c9d5323a48e835d1f26f492e7ef8b2813028268cd288237a63113f9ba31  Evals/fixtures/foreign-platformdirs-539/public/CONTRIBUTING.md
29e0fd62e929850e86eb28c3fdccf0cefdf4fa94879011cffb3d0d4bed6d4db6  Evals/fixtures/foreign-platformdirs-539/public/LICENSE
323c15b92dfa030be6f87e25ec926d73ebc22413158f77b0848bf27862d2fab9  Evals/fixtures/foreign-platformdirs-539/public/README.md
6dc2345bbfe0c8380d429945a0ca5594207405cc788f24464d1c79ede90c5617  Evals/fixtures/foreign-platformdirs-539/public/docs/api.rst
f1adee5abed96759bbff87ed7ea3944c6970f0e5b4f68bbd3b80a9585c97aca6  Evals/fixtures/foreign-platformdirs-539/public/docs/changelog.rst
33f4251e7b14bcdabe752c4d8d48ae77207809fb95a94cce38ff7a4e29b0dd88  Evals/fixtures/foreign-platformdirs-539/public/docs/changelog/template.jinja2
6a78abf8cba1b50f472fd8477af9f8b6ee5291fff97847aaf53793f5d369bb20  Evals/fixtures/foreign-platformdirs-539/public/docs/conf.py
c742e1ca0ea2014d61aedb15715bfb6f1f5a66cfbe67d810c61956d795d2cfe9  Evals/fixtures/foreign-platformdirs-539/public/docs/explanation.rst
2f77da24966ae77bd860279feb1a13b1aaa778dc9b5d4f756ab14890c9b22c8d  Evals/fixtures/foreign-platformdirs-539/public/docs/howto.rst
c513eaed27236fcf37961ff87076e76cc85089db9045959610a70e2d62345134  Evals/fixtures/foreign-platformdirs-539/public/docs/index.rst
b6a1e3306501976dec08cca6e366fa3a8e40513e4ecc3ca996f3dbfd9f69cbe8  Evals/fixtures/foreign-platformdirs-539/public/docs/parameters.rst
23aa78f6b1ad67d55f08602eacffa18936c2a56ae7c0bef680baef377f3ad59b  Evals/fixtures/foreign-platformdirs-539/public/docs/platformdirs.svg
3c6098e1c21bb6aa9a41179f45ec8dd8493dac17e5cd78c0909415d672d2021c  Evals/fixtures/foreign-platformdirs-539/public/docs/platforms.rst
c94e3459b682dd9f00ef880177613e19da4f8d607464e577d8f917481167461e  Evals/fixtures/foreign-platformdirs-539/public/docs/tutorial.rst
fa45cc9a6b7232a87e09ebbbb1effc461e5152f02c8b420dfdd40cf632bf5acb  Evals/fixtures/foreign-platformdirs-539/public/pyproject.toml
04dc1bf6dfde564c516cfe2e82ef9e11efd516490ceb3ddaad47b2d0f277249e  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/__init__.py
6ee225418c71b1e09733b7f2aff33076571b811c04e2cd301b1770368f364b04  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/__main__.py
0e7a687bf6e88e37ca51722ddf96bb08b2b63513e29ac43b65ef4bcfdd6ed42c  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/_xdg.py
8cf6397517d8a7f16591c8822682b462b4018248589cfa85b94f551cd69c688b  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/android.py
2ae758f6417ac541148fa3cbd23927705c46f6ba4382e73311034f89f40b23a5  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/api.py
cc5d435a264049e55353b1670c617784587f06322809bf6249b9baa47ae6749c  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/macos.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/py.typed
e4de987ebbd12ef57bcc9c774a80f2ea26ef75d6286339b8321cab7b71adfeab  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/unix.py
25f31891b0bca281aedc3777d2560c149b8a2a4b3937e8f451aee0704b89f767  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/version.py
7a8f8ad7e204a0bbc646a913680bc6199d94f152ebdafe3e2e6235f6b7aab985  Evals/fixtures/foreign-platformdirs-539/public/src/platformdirs/windows.py
d8b09fd1d3dfa3e118feeabb14c4853183dc8c166f2a1883dbccd238d3a67a3e  Evals/fixtures/foreign-platformdirs-539/public/task.md
cf6822a7010536f95f94e365e3e5fedbfd44078983cbbf11bdc398dd25485560  Evals/fixtures/foreign-platformdirs-539/public/tests/conftest.py
9c542de50db9e0cd11aff89884ccb786ec9ab33c1017d1ff7024198bafed846b  Evals/fixtures/foreign-platformdirs-539/public/tests/test_android.py
10b5095a01f7b29618e0ac5a093233a1bfa6a3f6359e14658a256524f803ed82  Evals/fixtures/foreign-platformdirs-539/public/tests/test_api.py
e3ca32433426b1145696f58678e051dca578c5c9a73eaeadc21395a00119ed1a  Evals/fixtures/foreign-platformdirs-539/public/tests/test_comp_with_appdirs.py
19498a2eb567ba6d6e9bac4ac0a85431aead5be8a3bc9282098c0a1ac9421d92  Evals/fixtures/foreign-platformdirs-539/public/tests/test_macos.py
6a0cf6b72e12d426d42ecd1fe6fb4c9f6fab65abcd7338a9ccab552659c6bc99  Evals/fixtures/foreign-platformdirs-539/public/tests/test_main.py
16f79394ee2947129e94ab7f7e2ddd93e8c3d9c7e9346063bd70303c1aeadd62  Evals/fixtures/foreign-platformdirs-539/public/tests/test_unix.py
32a73c5e33ccbb419cb0b95b307bf461e4ee71b89861fc9d9c48ab838b89a206  Evals/fixtures/foreign-platformdirs-539/public/tests/test_windows.py
f093b60833b806eb29f3c671db0a3cbff9172b512099c04f6950d60f4fbda077  Evals/fixtures/foreign-platformdirs-539/public/tox.toml
```

### foreign-sqlglot-8421

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-sqlglot-8421/hidden/grade.py
b6e97df2bfc5364b5d840adb396354dec043165c83f0695b05892b364a878a46  Evals/fixtures/foreign-sqlglot-8421/hidden/grader-config.json
852fe73296f91a52d2bc8a819d78133c3022a6a319938edd7ba594afc6a449fc  Evals/fixtures/foreign-sqlglot-8421/hidden/reference/sqlglot/optimizer/simplify.py
535144ce41bb677e5e6bc7503502eadabab5fbb74f46c6fcbfb027512ce6858b  Evals/fixtures/foreign-sqlglot-8421/hidden/task-provenance.json
09608daa063a3c59fc60837072a22e7eb8220073c41a7d3733e9cc9168a1650c  Evals/fixtures/foreign-sqlglot-8421/hidden/tests-overlay/tests/fixtures/optimizer/simplify.sql
8999442e430068f0b1e0c4628fc7c5b63d9132e05b29baacc9936039256af1ed  Evals/fixtures/foreign-sqlglot-8421/hidden/tests-overlay/tests/test_optimizer.py
fb33e8b6d59faba791da2fd5146fe634b4d7df06c3c77d96cbffb163c0c0cce7  Evals/fixtures/foreign-sqlglot-8421/public/.eg-fixture/run_tests.py
fbcc0f8fbb789baddecaeb5bd2b2288f674c5fe9838091370c3fcf3f3a111278  Evals/fixtures/foreign-sqlglot-8421/public/.github/ISSUE_TEMPLATE/bug_report.md
1f48c52f209a971b8e7eae4120144d28fcf8ee38a7778a7b4d8cf1ab356617d2  Evals/fixtures/foreign-sqlglot-8421/public/.github/ISSUE_TEMPLATE/feature_request.md
097fb164e465e2deaead04adfc20e568b60bab89b6817bafbf59e2a15fbb8eaa  Evals/fixtures/foreign-sqlglot-8421/public/.github/scripts/get_integration_test_params.py
399dbf04a942a933d10930926f577b52c820cc1112cb12962e753d63009219d7  Evals/fixtures/foreign-sqlglot-8421/public/.github/scripts/integration_tests_sync.sh
3378c3d7129be2914cdf3ee8a11472b02b8f4ceb1c96526f93ce5fa4783d59ca  Evals/fixtures/foreign-sqlglot-8421/public/.github/workflows/benchmark-sqlglot.yml
2c607ca679783b7fdc6d743d81a068116603406baffc109a47689af3900f53a4  Evals/fixtures/foreign-sqlglot-8421/public/.github/workflows/package-publish.yml
792b95635fb2e8c1086daa33d66123623f82f76c4e8e3efc79dcecdd22ac9498  Evals/fixtures/foreign-sqlglot-8421/public/.github/workflows/package-test.yml
cd9895d0b06841a43004a9e20175b59d36ba2ec61bbaa37c22ec81d0d8c3c7ea  Evals/fixtures/foreign-sqlglot-8421/public/.github/workflows/run-integration-tests.yml
8a6f968fa8ef586713e19631dd89379e9bbadc21a500c6cc7c6d4a7d9224ee12  Evals/fixtures/foreign-sqlglot-8421/public/.gitignore
3d6e9b4048fa8ea8006aa7b30acb8928d2e6bd1fc5286c3baa7f13070dd1a589  Evals/fixtures/foreign-sqlglot-8421/public/.gitmodules
b7d0a1594dd5e0c9b76f307097b3f2cad41383ef57eaaaa89637da8371362fd1  Evals/fixtures/foreign-sqlglot-8421/public/.gitpod.yml
bea24c4a12b9d322dee8973a5c69a731562e6034a64c2143b53edcd471b94a80  Evals/fixtures/foreign-sqlglot-8421/public/.pre-commit-config.yaml
dace0d5e531bfab8fe7934efb064aa64a383477d45f1e3a752fca7b891ae5aa9  Evals/fixtures/foreign-sqlglot-8421/public/AGENTS.md
464ea8fd04763ebe7873e45cc20e9df22701a37423946bd34a8e5a5dafd6751d  Evals/fixtures/foreign-sqlglot-8421/public/CHANGELOG.md
d68f81a1e5e63febdce28b2caadb5c46a6499ac3ae381a00efc9d22e4facd91e  Evals/fixtures/foreign-sqlglot-8421/public/CONTRIBUTING.md
b0bf909b472ddf9bd4eab30f6e6fd8b33bf3997ce038b882fe0663f291958d2d  Evals/fixtures/foreign-sqlglot-8421/public/LICENSE
22639357775f3d3aceaf23e9f3bce13dea030a2c7cb672f3f3781e46d0d37d45  Evals/fixtures/foreign-sqlglot-8421/public/MANIFEST.in
172b21f2b2a66a5be7a9b388e9baad919ac0a3c190d1ebf79fcdffed57759ddd  Evals/fixtures/foreign-sqlglot-8421/public/Makefile
7bd7d13129838a166b447f9b45022b72ac700ae2dde9a1e4c17d8f236d884b8e  Evals/fixtures/foreign-sqlglot-8421/public/README.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8421/public/benchmarks/__init__.py
821c247f09f0de953407f5bab877a2c9a02dde1d31d6f9274906f36fffb4d33e  Evals/fixtures/foreign-sqlglot-8421/public/benchmarks/compare.py
ccca5b059f29456a6f8671b157ad60282c9435f00b207864ad9c2ea7a5e8ef8e  Evals/fixtures/foreign-sqlglot-8421/public/benchmarks/optimize.py
745c522bdf0efaa1421d61994dd05afe015e54e566be4a2c0d9654a9224f3def  Evals/fixtures/foreign-sqlglot-8421/public/benchmarks/parse.py
db2c3940e5e2fd6a75b82a1ab17affd4b38db5ac95aea89949f522dabd34384a  Evals/fixtures/foreign-sqlglot-8421/public/pdoc/cli.py
c418d18335711dba4e99cad9e91acc1590361e833b2f94bd6fa25a6a6e68baf2  Evals/fixtures/foreign-sqlglot-8421/public/pdoc/templates/module.html.jinja2
70ab915d4dada6fe64b188ee1a0c303ea7d26929474d2d9554f37d769a3ff1a1  Evals/fixtures/foreign-sqlglot-8421/public/posts/ast_primer.md
b71a5cd4eaf887be9bf39c309d52f9fe33d4a873c6acc6b2ea1b51232362850f  Evals/fixtures/foreign-sqlglot-8421/public/posts/onboarding.md
287201de2ebb55a658bcbfa051eb902bc63d7ddf291a9d0266af520d38739031  Evals/fixtures/foreign-sqlglot-8421/public/posts/onboarding_images/lineage_img.png
8f6fcbde7c942b6423c5a70f0393e1ffc7d02b40357fe6b66c9d3e82f2a7f884  Evals/fixtures/foreign-sqlglot-8421/public/posts/python_sql_engine.md
35ebed386e4d3276aac9073c8f7e69d43d0abff42861d02b09d10056ac0c52c3  Evals/fixtures/foreign-sqlglot-8421/public/posts/python_sql_engine_images/executor.png
26b41180494a4ca3e08f2aae0da05f7c5303e0d52656b73176ca3f652c541461  Evals/fixtures/foreign-sqlglot-8421/public/posts/python_sql_engine_images/optimizer.png
c9e1a195aadf298c6f5790c9822b083eb39323ea4fd9d4882350ad32970e0fa7  Evals/fixtures/foreign-sqlglot-8421/public/posts/python_sql_engine_images/parser.png
df1a0523911c1edeaabd6b6513a4d9ceadf3e00ffd947bc77bb50af1d8f4c6a5  Evals/fixtures/foreign-sqlglot-8421/public/posts/python_sql_engine_images/planner.png
61a767685ec684c43ebca7de7465143896af7cf8b1ffe84bd6a74a9616a1fb5a  Evals/fixtures/foreign-sqlglot-8421/public/posts/python_sql_engine_images/tokenizer.png
78a6e906c33948df9aa541c757906d1e452a519850cd5abaeda9b16792ea3b8f  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff.md
bb01fa2b26e7e990941ef1ba61dcbd315bc71c4b96640c19dff7c7fad901bcbe  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/dice_coef.png
40ae46cb014cd80e0babe721b4ca47ae5723b88cc023521cfc4df17e1acc8ac2  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/figure_1.png
5b7ea6120be6388cc2a7a8111f6119f1e676ad39d81eb002cbc549529a7186ef  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/figure_2.gif
628e931646942ddd845e71501df61b0c4c808fb8fe4f3179dc5e6d1207da8dd4  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/figure_3.gif
b679555d2e97db1153fe4b02d5067fb58e6b6b73972fa2c2dd19ac555b2b5255  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/git_diff_output.png
bf0e3d8d0405105e60dd5caf8688275c33d6811eded125a89db12e7250e3ca7d  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/matching_criteria_1.png
6462e153508ff6be6a4489f3af149e40235560116b6422d4954acfe9a919a4f5  Evals/fixtures/foreign-sqlglot-8421/public/posts/sql_diff_images/matching_criteria_2.png
ad29ac5fbe3393567134cee2e060480f146206d01536ce63c55df0027793309a  Evals/fixtures/foreign-sqlglot-8421/public/pyproject.toml
399372875088fb648f820f409d715aa28219d1886fba957dfc2848ecc5631942  Evals/fixtures/foreign-sqlglot-8421/public/setup.cfg
506b09dc4d3df05027b39b06e46e2942c80d0b1542d6b67734a383a8edb8ba01  Evals/fixtures/foreign-sqlglot-8421/public/setup.py
293ebd63d6e3564f945bd23fe6d5ad50034d5b85133831c1ba47b2dfa1c76f6e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot.png
62475c676c9112c31d8ecca3ef7763565153a2ba6fe01897dcef6e782fe89cb3  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/__init__.py
24fb7b1b6ab2adb5575308c7d386687389627a0018b4eb730254dc4f9e708219  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/__main__.py
e685abc5e4579508bf432632159c64d89fab91a1831235bcc0a0f12e4fa309f7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/_typing.py
9073df1607d9b770c94d6c870616af3cded097da42f26187114fef4a7f7adeb9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/anonymize.py
0769ac3b1bec8cacf5a24c63b3049271d0907e20bba94a2475bbcfdeac329ae9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/__init__.py
5bc45ae9c5d2f9bcd0ecdd8c2dfe280c53727deef8b792947f32e817df9a9854  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/athena.py
eb8ece78a473b996689c50fdd151b8d0ba5f1673fc696e2bb8d7efbcaf491925  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/bigquery.py
9875ef9c278c8e2c87b1fcd221d6c42ea18090848e7d863eb3a71d5509a1a4a2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/clickhouse.py
79a1895feac0da04e144b2cea70c8405328074df708fd63e525ec811b7487e98  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/databricks.py
072851f20850e4548c0b3a48e0a2e3ceab961d7b956e76a8944ed409cd460898  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/dax.py
6ba7de5e70a5a69db2ab09d436b7579f353eea87417ebd3745bb7c3acd6d33e8  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/dialect.py
0ebe7363ac003db7bc6b6aa8f54aa2f17315c88c4296f16e66206b0557b19acf  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/doris.py
6155114ea8f946e116dec8afd080b91d37275d9565d62004a2303fdcff74cbc7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/dremio.py
14ca0e5e3df142ba9a07dfabff8ebc0fec2ab684f630237ad295b1ca66f9cdfd  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/drill.py
acca03eb1f853e16c9166c144b645f44f470cc81cde0c0aa5a3ed0c4b3c0b070  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/druid.py
1d4e986838f18b648c72212e91e78f419dfc410940b8d922bc13013c5b52523e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/duckdb.py
e31d4cdcadea1fc6b0d8449098b06d946d58f308ad2e6efe7eac6b9c3f72ed98  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/dune.py
06c96307cb6749a4c9f169de9a4e049fe07ec8f753aff30344a0aa00921e5530  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/exasol.py
3e82b28d76197292a35d4d479b77fe14e5482bff0f7fd04d2a34e8d7cec4c9c4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/fabric.py
a89b1d30a7f0622c92ac63dc30b0ba071857e90d6eb150076fbce440d86de546  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/hive.py
d25cb879ffc8612c6312d2d80933cef3cb67677c552e3128b2ae503083f23bd9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/materialize.py
5d566fcb172731288ce156376acdb024ff79e7bbfb7fb93a82e728089c2319c5  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/mysql.py
d5dace1c2f2fea82eb92f6d16bc8b274f1a7e60d38a88c03bf5ec7be78c44942  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/oracle.py
a961be04faf24ff26f67c681cb6011fdd526b9f0dbcd345c05f8b6651dae48e2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/postgres.py
f8d014e088704e7c366e91b61dbc6a959380908e4836eb6e3952a80b6a39768e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/presto.py
4a177d4a54761cd46cf044f6a6cf9c30831665a9e0aa2b84bd52f9e563f4ebfc  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/prql.py
5753e46fbe2bfb0aab1854d5471c5872f7fff17b62a015a17bde3a5098fda35f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/redshift.py
72c3cb2ac088ec961ff6afea044ec4deea42c9628d74b3aa6879673f67957b06  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/risingwave.py
ec619a6e34b3b53aa71aed4bb0b9ffe241f151243cd114d69401229b1fadbe72  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/singlestore.py
774e0f091b878ae9559ca0da0c4c5d325ce3923fe95086e9f24e1d5cd7bd3cda  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/snowflake.py
f9e0e6242ac3dbdc151241cbcca9d173765514e2fb7878648cc886143f1d5376  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/solr.py
31a016a710656a4cfb0ef08f207dda6a8aec8100d3da3c572741589b5916d4b5  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/spark.py
79368101aba9c92def01ddf16a654a52d5f5d79e2737661a6fdbbf2f1ef3f964  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/spark2.py
b924faa3ebd4373e053a31b501c26b6e3de55ad565567b35a24bb4de4ab36965  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/sqlite.py
9c99dfcb25fe8934465748711a71bc609ab3752fce6917593fc85ed75e1f094c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/starrocks.py
077ab6db2082770a4683b37912c0b43e34330101fec97aab1a1cac4bb4d7b2ed  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/tableau.py
30b8ecb4b97d2520addb522f77c2e955d01ebc62fb9a2ef9a6d8a3f41dc3d0b3  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/teradata.py
ac95755ba4b994dae0c0902cd052a9200ec09eecac28c547408a4ebabdbc99b0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/trino.py
0f550580c5d7b1a4d6b7247bb6738079b4ff92aed43060b9a48bd8ab58b36f94  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/dialects/tsql.py
a72ba42d04aaec7d10ce1c44162e70d83c7dcfee9dd3252f8e171b2f45d725a5  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/diff.py
5f6474ff3b49542dd553d88d9b78512241cf7a25f8e37c03fe9bb9d90d1dd77f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/errors.py
3b8f68cfd6fce0828c205723e98a31902455a71c27413d8a7bd18b1aec42d11b  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/executor/__init__.py
7e7b298f6716c0e3a013d25bfcf20a766fc42aa59821b0a639b60bb7e5c78b75  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/executor/context.py
ef3c6ee91b5887d23af03c58a5200d2eb9bc37b03ca1e33db33b58a1e20e863d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/executor/env.py
14c0be0a65ff87803a56e1ec031308cdd99a96f6c2732fdf28055fab5fa0a4cc  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/executor/python.py
07751cc81cf60a44c571c0a5ac8194690a6805211eaab10236590849b7c3b90f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/executor/table.py
8a8c0e212718e0f53d004acad86827b4fab97539fe7ae1ada5c4c855ef7f57e0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/__init__.py
907b357fdd5c8ade00becbfe952a99791855a2afc90ecc3fd026a7860fb13ebf  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/aggregate.py
39494472d2d23c94be51555dd3eda5cb2acee9847c1d280bcd9361986f17b78f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/array.py
7af350d5480396dc588086a060e4f0b51b2cc650cc8ab953f0f8d773b661e1d9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/builders.py
86381e08ef019f54ed7d237fd76b005faf1513e2d87f5d65dc58fff1e9b159bd  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/constraints.py
241e86e17b65e58eeb08a164c5bce1e92081d0b446ab412d4e56e926af977750  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/core.py
94eb9b33c7a809030f7c0b892eed114e646a3c612139fb0dd0b1c116e6fc6271  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/datatypes.py
bb13a6075adfd4480655aa01eb5ec039a8016bd5e18cc6db38689fc056ef466a  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/ddl.py
9efaba2abb2f32c9f5778872fd7849609c8045687aa7ac8146a1001bf653f151  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/dml.py
bb3ba5db709a7df15a2936db36793939f877e99dd437956c64042d6e6cc25886  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/functions.py
37ed56dea0beab29f8c6e0fe8767176824e3afb099430a0add048e77b8480a4e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/json.py
c81e7321a9a9fbf9cfe5a70434e4df2c751f33b6d68d93697ba4f09f69b56d88  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/math.py
6d3cb2a2125ef46b4dc51c0295a0cdec4ccfbc0e93060eb3f0d8c7349192182b  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/properties.py
7fc1d8b0f904f0c2e7242746fb1e739b03d7ff544f95f7374a0719537455f152  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/query.py
29a7219b66b8dc59da0b8111254f9bcb83b7a5fb2abd22e268bebda334da51e3  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/string.py
c156358204eec1287edae8ab604ccd12ad856045334a57c9a43928a467f89a79  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/expressions/temporal.py
063c84e1456afa5159a8333ed8cb1b8cea0f3bb2377830c62005518b2b22bddb  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generator.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/__init__.py
c1121b3218e18d61e0462525b0193fc1f6816487cc44a68ca2d0efa20e05b403  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/athena.py
a05882ee67b3d413c8765946794742ef0e6a003914e0fcd2c3114ddef1e9b061  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/bigquery.py
4650c477d2e27552e4df557b58698a61a1b12f106d1a8c00c160bcef0fd226ea  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/clickhouse.py
8e944148159136e2386c184443ef0ad06292bd45cdb1190ce91a0059780d08e5  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/databricks.py
e8dd3c8676b9cf5bc7ecd501f3afe82555c2c0d4f7700bb6e05417278447a995  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/dax.py
6c05e14482f778ad1c8edf33468fac357eb5572f045ef1cf497bce3db762b6e3  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/doris.py
87c78942a5b6663ed1311a181d97c5f7dd28715652c404a329cb211cbcd3a076  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/dremio.py
c9607ce34cfa39cd8a1264baa2c98ac010aa3899aa6e8af58c5dd8445a275adc  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/drill.py
6ebf9b6ed5a5b3d78e179c609950fc0f7788b6af12dde11cd55ec79c9b3e28d7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/druid.py
4c6edc50a927a20e3176983cb7088502b242e5873852f500c6b32c2f9b68813c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/duckdb.py
d38da245bf7b2f54bfd4c728d2638dd9050888e3f5a2c7ed2360201b960e75a8  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/dune.py
b08df2dd90bb5c8e272c7e380495942c2909696e5c0b166c33fe1f2b1b5c5e7e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/exasol.py
7a5f69137b537f518f684c69a1148f0cc2b613f3be098da603b402c533f4483d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/fabric.py
163c01c58b71a42dc919b728be5b9e6e2b977c5ec418c0c946da055e2e6755c4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/hive.py
92620514be64aede3e7b52463a0708df6f75e97158fa1935fece607edfe1baf2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/materialize.py
48d9b82342175292f11bc4f10d5df7a55e8848f9a8e97877c117f8cd3d5b7107  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/mysql.py
29ea33e8e0f524119c72cdc9383e6a0fc21083cd991f44b3fc70c5289d4d58a9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/oracle.py
b33c44778b22bfa5a4bc8f3a1e0de55a58eb8e5823f0d492221914ce365ae602  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/postgres.py
ea6054c995fddb5b5260c5786ead158ba35ecec657354590e3b6a2d141b95a24  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/presto.py
fc74fbb0dc95c48b5f68c802efa4b1be36e59b6456c384f30a54f74a379381c6  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/prql.py
b7bc02b58487dc2c3de0607eaece4d85f6ed2adf3bca7f2ff3a84b8b3490974d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/python.py
09227c7b429d24b269ef938818d6d893883253b0ad7bf26d1049bb179b6ac043  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/redshift.py
6d3a5986dba58d872e8ad2b234259001d5d5d73eec7d6b8a7bd06b6ce3904f78  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/risingwave.py
61c10f83cb5d6b1a3e3d08f8ae26a8b118611d3b639977d1943c192bd9153cce  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/singlestore.py
35c76551df5ab662f6f4846f559bf46bff2b4ba543fe316d72f4a3d6f9dd590b  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/snowflake.py
965c794f040d45cf2abefb16ea17c55e14be81d390b6534d36da7a12cecf5a93  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/solr.py
96979aa4efedb8aa99c959ebaa9601b7a1e10915c2f1a0d258b83c1a501d07f7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/spark.py
7e448afc120c00760b8b542959e0fca6715d9800f31d42ccccdce9b91ab55488  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/spark2.py
0f5965ee85841094b7cd57b85ef70ad25654baf71be373277991196fdeb3ac97  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/sqlite.py
7f748bad53a62c695a7e6cb26208d5b60cb8c0621727464a7c3b71d51f4be4f0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/starrocks.py
2e41c214043ae68cc2fc533ecf1e7c3358e8390c6edc9ff8f20a962acbf0d5b2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/tableau.py
04684b58f0c08741b9d0af357ff991e366bb256d60c4369af6cf68342c5dbf05  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/teradata.py
6d51bb59d46216e72346c97c834b0c02e17cae4991d2a3fca85af00b610ada79  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/trino.py
66a19bed8165720694322a3ff9593883ce905887aa3cdc636e441c66b26fc838  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/generators/tsql.py
881a27d1dcc311b59cc784e9ce28ed9e5b193a3e17a27a332a5345b35b30179f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/helper.py
23c8aaaccd3090eeb1fccf74315cd6af01098ce762d694590754f4821921992c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/jsonpath.py
4805c896111fbaa0b5a883a491b57b940641f9cb0b6c30c6e47afc3147fbfe9c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/lineage.py
ad220f0033d3761d67d8048c8b4a730fb1ce47923e88c6bbe236b41067b83a82  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/__init__.py
503071c4b9d72237c1d2af79612a5bed2bfcf7ec2276f74d8b87feb517a7ebd4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/annotate_types.py
25085977304df1783cfddf859f9854209e0f7fa48c1dd4717e56aea770cbfa1d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/canonicalize.py
f220d035bc61e24a9991413158f33623015b7ed0ffe156b4c670c79f85ca50aa  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/canonicalize_internal_names.py
f6e985a2f49e4412c0685f7632740abf87aebc32d3c359346d9ce0b8af38f50c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/eliminate_ctes.py
f4273824c3595069c5225cac4da036ea677847e38e3df6e65ed77f4a3b007af2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/eliminate_joins.py
bc89ed266b373257a693d1548c7d0d8304830e9d26517002623d7d29fbb467d2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/eliminate_subqueries.py
0e414a8e7a18e2bb19689e8cac5f63cae3eb5117b0d07d7f9c9d6e5022db7a1b  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/helpers.py
c0468e20922d17555f41cbd76255a183917e1bde85d6c621732862fd2cf176de  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/isolate_table_selects.py
93dcc3aa14fba92023f3b9fc44caab09bded50c9ef54a7b9d95281b6ab5afc25  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/journal.py
28e8846f232c28469a78df7a1006abf806b35b2d2bc18ec46a71bdcd98b25b49  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/merge_subqueries.py
3f6164c3f80f5fc8794b8c1776a6ceb7bc80af9cd36e03f6dcf3c0442ca662b5  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/normalize.py
f9cb70123441e889d53dc9c20d282826e4b6d4841562f2e3b21cca965427cf3d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/normalize_identifiers.py
1d52d2c03dcaf375094dc592786b1656183236e398a7a2b2e8c23bb31cf950f0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/optimize_joins.py
ad09bbf039b18cbbe1c84144f77853bc0df19235206732ad3e54f316cdeb3462  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/optimizer.py
5a44bd5f3399868ff1ee5f8475b5c930ea062019f228762281a3a5332f1d7a44  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/pushdown_predicates.py
9148200d26449fa4e0362a3107cb19f51db6b23411549dc7010eff1b60a93546  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/pushdown_projections.py
52ba576f43d8e0139e1cf13dd78445988cda6b188071ccaa1802aab48baa2900  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/qualify.py
ad1e62b784cda06b158f9a7cb2b5c1d15f97f76119d1c4a3479a312d2da302db  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/qualify_columns.py
b9f0daebfb9a2ed0723d0d2b01f6527aa77b16a99775213501cb30181215964f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/qualify_tables.py
72ce4736709ec258069c99aef05bacd000c47f9c3b58713c8ca4ee4d2f615cea  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/resolver.py
3c1983f4f38819032f0b31b82a7d24ef2ca48c17b9a31a4f623b171b2307706c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/scope.py
fb71b6dd611cca940955daddf1b9abe546693edf34cc067abdb01c668daad90d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/simplify.py
90770efaa446f5496f66aefe41cfbe669a8b27176dc1504bc71bcb5e981df819  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/optimizer/unnest_subqueries.py
7ebe11195c957b1f395c845b068f0ccfe52e837b3d3b51bfa34fce790b9c5376  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parser.py
01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/__init__.py
f5714b307c9c5c88d8b842bd2b6690fe13bc1d9cf8cf937738049fe30aae43dc  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/athena.py
b828e68f67e7ee17cef4ff75d5c2b354672fbe6f559607248d621fd5a1e490f4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/base.py
0f1d2108827df13fc4420c9ab05f2fc22ce33c85d2fc54008e955c79fe7ddbc4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/bigquery.py
34ae93fae712b3e7c209f88390cf720e430d8f5e443211e2c37e98dd95328b39  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/clickhouse.py
210e8f84fce6a32e60cc535296ea4a05d98456a47af977898f02017561a73eec  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/databricks.py
c2f5c1d6dd2de0195d89370359f91c438a48dacf5f157aa83607b24abe363265  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/dax.py
3ebd302efa1186c43f820877abe6a04134feae722ec399f99fbbba9fab7c1659  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/doris.py
82fc9c7435522c5f6af5a2ffb32e9ce63d162bd1d99a9b92f258d473f8d072bf  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/dremio.py
dd549dbd66a79f783b7b49a3cc9ebd556c8da4814ef6d5602d6e4cb548df50b3  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/drill.py
a1f77593681bc49b242a042d4819e5da3baa60ac4e6e65e9cd8ea4d5aae8a9e0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/druid.py
72d320ac708978a2a82bee9cbaf9dae7230434452178ac101deed145e3116a94  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/duckdb.py
5041b972c2b7e3c80a5483329c5b52512e566391959f74c2aa4c4ea0fa1f83d7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/dune.py
04945e1ff569c5cd580028d77db3d8f35d6fce9817f6aa52e13768c26e978d62  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/exasol.py
82e6fc9baae2c5fb23b24bde85880f8d6c2911ed07f0911ca1959434650c2256  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/fabric.py
a6d2345264fd948e8f7ada350d0e20a2575541e2fa0f9befb7e4b2ae6eb969de  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/hive.py
78290186ea157bb44399268dd87f4df32feba21d79229cbe988a35de576e800f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/materialize.py
4129551188afd9788709652bf7d726a5af6cd9504bde735192596dae79a004f9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/mysql.py
dd2379a4b1d0831f0aad3f21fb2bdcbd804ce44382eb3ec31b5ad581ffd34e9f  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/oracle.py
49f6c5179286d0e39b7bfb04efa48d42ea370b696fb3a5e1872db31f96dfb0d7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/postgres.py
260e72f782a948ce25a8ffae0611e6ae0f931374b876632627c45aa958be94f5  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/presto.py
7fd7446396037cea02815f73fae6542c6f663813c6e7108b020def431af90fa9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/prql.py
21216183778358af56b295128ea4f4deec59392c162488e59514178ded96798c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/redshift.py
56b487defef5b61803857ef671f307ae3109ba96d6e29fce2c3004a888966952  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/risingwave.py
d96d992c656327d88115d0c544e36bffe7e7f350bc350b6b7ca498e37663ff6e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/singlestore.py
22d14409513e4b8db7393318c9ace507fb088e6bf41050cdaa3a2dd4bd431609  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/snowflake.py
b575e3334fe9a21b3b9fc428d0f25728dfd4523426f4bf7aa34f6ddd7d4769e8  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/solr.py
bf15a41914062ab065f3eb2c422cc8fc8667d30b1dfa3966606bc6b5096a26f1  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/spark.py
ea856683c16000c2c8d0d5429c5adfab86f5c2a8253b46ac4255c36849636205  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/spark2.py
11a2bb1b90faa0a1c428f134415099fa9242e42f232c43382cc544c212ec18e2  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/sqlite.py
e04aeb5a18a40b06174b8f8b0929cffa87bb7c2302bb0c45e47bb402a9498614  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/starrocks.py
3eed2836d8c4111cf409815d9e749806c0f54fb8164e704bbcc9297b19e829ae  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/tableau.py
1b13799f0fa44721065ed3e79209a5f73cbc66dd9c745eaab5f299c50ffa1ca0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/teradata.py
88ab3ca520696f86d269679b2a37ae3031a4b479991753addf306124ed67c949  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/trino.py
baa0a08afecaf4a69422bd39f16ba6c4b6c3fec1cf09c44c59144c7c609bbe17  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/parsers/tsql.py
6c3aea16470b39249cc3ce85e263322bef757d60dd9122618f6ddea353c5fa0b  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/planner.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/py.typed
4679488848e4946787c773d29cef75fb76f5b435dae3db8471c9776d0b01dfff  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/schema.py
11766ff21cd6deda9fc4f1ad4ba45007222ebf7534a1c5639d6ad26df4359c03  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/serde.py
fbe2b197e9f06a2916d7ef950cd2621aba2a8597faa58bc4b10789b4fef02761  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/time.py
09b682b51b8fbdb446bbb2e2ae6c32e8b1edc333dc33eb296bedc4e7aaed004d  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/tokenizer_core.py
1a46865b2ebffdbada972840ae4178c79cbd580a7daf63ba273f8f0870d9052e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/tokens.py
70f40c562b23ff3ffa0d983a7c5f4566cb1ce9039ecfcc97f436a6216c737cd3  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/transforms.py
ed5eed8c69210ed743e47c0c4025c0b69114f02925f2ca8cd946911b311c6913  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/trie.py
c1aada500e3c551a1a794ddf18678718c1f082d05bb68e5ae5dd10aedee51aa0  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/__init__.py
b987bbfac8f96a775a6b7f190776f63b661d98198e39ad47eadbd18172d67504  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/bigquery.py
548f1142be10f46b302886abae76790f5802c0f159412994eee66a7a5a3366a9  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/clickhouse.py
071b6416f3f0785dde7c5a06e90afe405fc0885a39853c2f2027d670f060556e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/databricks.py
f2086250b066a93a0117bbdac0059133ec6af098d55f6c9633db80810153b37e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/duckdb.py
773b8cae2b20bde1f582474fcc75b49f6539c09aa491112500ebec01f67e4385  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/hive.py
fe42694806dede2847762153e12eb7b84ff461f47959c5b39189c4893df5863e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/mysql.py
f71b94769ca8464d6d02ab2d76a3e6c1a74f62d8cf88036ce98ef50033b0603e  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/postgres.py
bc7b979d61b5651cefccc812040386eb5591a4aea18f2235965f30351b39b249  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/presto.py
55140c9d44a6e7d17f842df192656a03501d9cdc68e2ea71766399dddaad3abe  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/redshift.py
9aaa070eff69fc7dfb26736b06ddd75c22809ecefa8c9499a7c670c3897f25c4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/snowflake.py
dc0601b93d20a58245982b6041763212720e7d5386993749ba88d0f79d8e8479  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/spark.py
f7f2f12b6b9056653aed9b2cc8cd928a6b0dbbaf74130421e3dc5cf8e03eaa1c  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/spark2.py
e21c1f07af517c94cb7ce2657149d37d5e1befc56ea59c2e11de7811c00703e4  Evals/fixtures/foreign-sqlglot-8421/public/sqlglot/typing/tsql.py
d59ae12d31a7c55c03fda9bfc86672db2b281335feafdb7be009f75019ac19e7  Evals/fixtures/foreign-sqlglot-8421/public/sqlglotc/MANIFEST.in
93aada1752877911a3974a045e15f6c86877d31b9ea887a1d6eb424bd4320bea  Evals/fixtures/foreign-sqlglot-8421/public/sqlglotc/pyproject.toml
a455196e7cb4bfeeec7352331bb4903957182678f889f05336e67607f7ffb6a1  Evals/fixtures/foreign-sqlglot-8421/public/sqlglotc/setup.py
af9a3de7f2d84444f49aa683ffc328f9928f9945bccebbb06482bc7dea2b0649  Evals/fixtures/foreign-sqlglot-8421/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8421/public/tests/__init__.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/__init__.py
bca1363eac0bbbde501b0547e6c7e91f609b857673c360f3242bfe9cab629f88  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_athena.py
4cae866bf700fad39a1309ec852a626ba1ab2d76a00aa111adb527a38402935b  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_bigquery.py
07684b6fb339346dbf8c99747bb28d49e7addf341bf1980473936e249a9a85c0  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_clickhouse.py
e2c8343aa0da3035c17413fe35b0ca13a604502a6864c122cff50cd85bdb18b2  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_databricks.py
05cbc29431ab99de55945b0303bd3c97fdcc1e2f30407ebe41951d68b39bb081  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_dax.py
e5744a6701074ddf5f54cf95e104e62c02808624611271de99e5e6a370e49593  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_dialect.py
754c3169770cab4c6815ba85312dbea7cf61c3bc356674edb6f20916f132d629  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_doris.py
3d8be7d1b832d22b720bbe2b6c57f918735188af9f7131f0ad335f23ffa412bd  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_dremio.py
ed3850917b2ec5c278c2893ee5d929df0c85af63b8e2fbe6acd2f713b3d0624f  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_drill.py
6d160e426effa23c16df9dc78128a5d7029532828cb13ad122c278d86b577091  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_druid.py
6ef28bc01b548d78df4cbe10b71672002d4427863b996906940f315d259384f2  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_duckdb.py
01d34213c36fa6af61fb14f5e2d82551dc22ea909cee6b658d6d11a881f0bf77  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_dune.py
48a1bfa5b3243aefe3ec508da76826c736004e319914ba5b4961d0dddf40853f  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_exasol.py
3a3cea25b07b03871c5f392f6be19ec0f93e5704360c725ff4df15496f59b838  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_fabric.py
4eb83a242adace653044519bc1297c646bfa1500ba1420d599b6a1141e5a5255  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_hive.py
f8f078f72eca65d4f9f9a7ac13c77bbe10e6918182c157c992c0da44baa310b2  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_materialize.py
5dc87d99260e68495cb8493899068b14c86208cb42befc70a1dd8077349ce774  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_mysql.py
03740d8ad45abd6142a77d029956a9db7a2e632ef77899c2c2d9cf602c302e40  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_oracle.py
e5247391b73ec080bbee63ed075e0d2faac0f3f90ca7cc9ac7ee3f908cb87636  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_pipe_syntax.py
25a811bc6541483e317ee0b305c672c2fa421657ac5cd5ab5022becc769e493f  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_postgres.py
4e1abc20d7d62a57f57411350228ec919acb6966511651f22df4124d25e57f78  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_presto.py
fe3e21d091502657b95a5c22cb42264670070aef2730a10ac54973d823c2317f  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_prql.py
ce99ea9efcea98752715fc51378c7467881cc54bb8e3d48d640e1beb0da0a678  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_redshift.py
8254fded6f39a5a385c51a9f7cd3866b69a2132493066793018334d6aa2b1d8d  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_risingwave.py
f136b4940af32b42ea5e9d2ef70bb1cd6bc7ac148deb7b22d7943e1035983c4a  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_singlestore.py
508165548aade735aba0cdbb3a1d1425de3fd39fe37fcaa91ad88a09e8cca008  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_snowflake.py
5c6d258892da4381f7985256fd32ea3472cc2a6821f889dc46b06580625e2797  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_solr.py
9cadf0c58b9b442725f5de5542857a48e5f942fc81e52cdd5351b613f66e9d2b  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_spark.py
d3e37ea94b414afa070634664cf5ef3acee69c4df250f9259fe3f823f524e18f  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_sqlite.py
726a00954c6769f573a5d00f658e66ed29228055731dfe85c6477cbff50dc7e5  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_starrocks.py
be4f911b2350483e7864620833ec4e033c71f25a907910b01a4817f918288dd2  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_tableau.py
b284764dc27feb83f9c1010b4b8207d511c241482e4ef1cba9424a8cc0854fba  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_teradata.py
ccc5d7450c58910676c2ed999c7a12eaee8186637e09adda8a1ace3a65ecaa9f  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_trino.py
9ed50e75518ea5befa9acf5fb5710f758d9010f9181e826503e410bc8045d841  Evals/fixtures/foreign-sqlglot-8421/public/tests/dialects/test_tsql.py
67bba74e54838f2426494516bf51abb5f6e3bd53ee79efbdf5e0d7ee6d3b4ae8  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/identity.sql
0a76d5e15eeff92346a8783de64d5164c4d527a163f8599733e4e0ab941b59c0  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/jsonpath/LICENSE
4c968ee17d39f1fa73964c82068130bd94e91b55e14482ecce3d864980494133  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/jsonpath/cts.json
920af82d5586b83a2c72d1af8079291a3ef75670568e3a3fa1528b61811c8619  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/annotate_functions.sql
bba5e74f057de76141742e43ea40ac5d6507fa2a710a21860652a1ef3769eb9a  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/annotate_types.sql
6c355285cfc4987d4276de25d1e5a4bde4e26d7ff717d1ea856d3b06d238d6ed  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/canonicalize.sql
d0300eb7b2c5203ef7953f1070c793d49b41f9c982207e838ab421c241ad0843  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/canonicalize_internal_names.sql
a5b0bf8444481495d2c61c0cbee2f2792949fadccaf9dd831a3ebf16e08eb63a  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/eliminate_ctes.sql
c109f8b066cde8473daedcd7f560d60ac5f4cb299dd6c071fafe405763b66519  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/eliminate_joins.sql
935bf5a20718553ace73ff0626ef36888ea85836a9ea2ff442211bb131480b23  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/eliminate_subqueries.sql
1dd84e07c80f00b2a14cdf9f1305e09ccbe7b787d9c7ef5ba8a290ee4c0e6764  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/isolate_table_selects.sql
0fd6e302294a875c03079716664492dec7a9268562b933e46972c831094be7de  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/merge_subqueries.sql
038dc6a6a89733c6e1cc071a26610c10990b8adbec70e3faa17d384fac1466aa  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/normalize.sql
4cf515f6beb8bb74bb7a5f4c15014223f15b586cb58d36f40a0586f2457a25b1  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/normalize_identifiers.sql
2aa90226d332a38fad3c650cf456ecb6a675a427c125e653f955ac46d5e74383  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/optimize_joins.sql
ec959a24a64cab3796c1d1bd151758d8a6a1802d114df339163314aa8501c3a6  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/optimizer.sql
8551f464a05e44ef0899395dd0e983447909a09bc106142d67bc093b45b7cdd5  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/pushdown_cte_alias_columns.sql
54f982ade0f5b83b961930b036495a383bf0933953244f07966857ff050dcdfd  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/pushdown_predicates.sql
da24a7e5edd2b80e593001a2b727a120a5aa2bc00897a0ad4b6bf782225001cb  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/pushdown_projections.sql
2853cc515f14da14bf7480395c437c70045a3f682bc59393fc4ea454cf050276  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/qualify_columns.sql
77abd50ba9a116b102859c037c0be463a37be836e845e7cd82b34e924c37ab0d  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/qualify_columns__invalid.sql
f2e4dec0fcb63e60c4ecf15e6b1260642998b0eaada2f903680ae3bc8fc57b65  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/qualify_columns__with_invisible.sql
f8bb998e16484e3dcd11ebff353ff328a995b7241cfd6a1fa736537d1f98d253  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/qualify_columns_ddl.sql
7c455a0bc112c26619c4a88d6bd2f3cc8a01569a05661ad7683734a04f380fd0  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/qualify_tables.sql
9c063fe9afb982087b27619a05f4843958dbb7e408a24e1e67183dea0546ba09  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/quote_identifiers.sql
7d011a37e0982c4ab8dc9cdd130d6b632df91aca11d888bc07263f5537def967  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/simplify.sql
b137048e79a96887cf270d79922294e9d19e3c070199b04934e0812828a34edc  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/call_center.csv.gz
18ba58dc3849be98f243eabd9210cb486e45d58240732b091baad04e728ee24b  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/catalog_page.csv.gz
5eba413a58150b9de148c4794f67d6a4b0ad90bee7cfddad9eee77f5b56c1d5d  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/catalog_returns.csv.gz
f7d08a850419a88b638e3f2d9e4077abbf8c03902a5dd839f2842fa5dcfb7c92  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/catalog_sales.csv.gz
1942b30e6b0de8219d2558446eefde477801c5ab009e5c155fddeef3e8921c44  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/customer.csv.gz
37c5527a4c35cbde771d7f770dd49cccc195add89a844f810f350f0a94bc5bbf  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/customer_address.csv.gz
4da5c8e24bfaef73d0e7a9a261c6740856c77315067ba0230cac2b3fe103075d  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/customer_demographics.csv.gz
530c33d64ec2c839de8b9ae25aea97d3b70d0d210be2c1a32dfa61c15dd95f68  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/date_dim.csv.gz
462a85b879ed0c1299e6028701238dc424f12975bd2bf289ed5eac4296433c64  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/household_demographics.csv.gz
e7750a0c1f7961007d99c3d10866faa747f15ed0968d9fcb73bb5ab9d53274cb  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/income_band.csv.gz
584bf7959c0b5a15e4ae51bc479877631ebc1911bfbd9f8e04e165ee34b48fbd  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/inventory.csv.gz
11a4c2e21b293b50dadfd98e47e31cd05985878908027e568d9c296caa9f61d9  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/item.csv.gz
a57de1ab5e461f456797c22754dc2d969537a198248daa336f2004af5689bf2c  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/promotion.csv.gz
0bf2d23132e312627ff96d7f065ab2534f9b6c0dcb5f3ae883a70cd3f71d02d0  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/reason.csv.gz
d88b3688b5a06041cb59f47c323e5cab2b612eec9d97cc168258367dffc15b7d  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/ship_mode.csv.gz
0e1b83ecc7dd7384be349964ef69f81be7d0811299297630dd5042651259d263  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/store.csv.gz
86e63bcc4396e3471bef448fc9103b8c3a6a925da8ef6a638ee2b96baf80d5fb  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/store_returns.csv.gz
4f409afd6789d86ee64981b38b154f2fe9566bddae38fcfbc9c889c94a322639  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/store_sales.csv.gz
ce3dd5abbd9182282702c6970ff6b0f0f327adb9d70c069fe6ad32f3e84993a9  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/time_dim.csv.gz
f584cd3a0dac63ca9654f74ef53011f4b9db7cad223f812de621dadb2ff982d4  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/tpc-ds.sql
041fad167447398e47fa18c4195b0fd725a1b9fbbf4ce00930ae024e85791402  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/warehouse.csv.gz
48d69f95a00e07e787726dad04b9b7cee8b8c21ccc685dbe600d3865af51d267  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/web_page.csv.gz
821dad492b9c88b8c584ea3a72458249229847a71cb540338890779ff094da01  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/web_returns.csv.gz
23dccc918ed8db20f5f04372f05242ffe198c1dd823e399deefd49f010b86f6f  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/web_sales.csv.gz
9b8bdbe8034795b4a3e23fccd953b8ebcd38a6bbe07805a8033c42542d3d2ee5  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-ds/web_site.csv.gz
45f17dd88099ce6093248c572487c7696f7d46855d59f0689afb1765170c6e04  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/customer.csv.gz
55cbce7fc868fd95faf2acbbcda785456a0753ef40cd4efa460d4db7ae60e43e  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/lineitem.csv.gz
c62e3f18f882364cf851ac364273eefdeec3f63316ce07abb3e5c0d82e7e7a5e  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/nation.csv.gz
db196ef1d3ac09ad8853937118e729adb92160c40e3fae6cf35851f845640e0c  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/orders.csv.gz
62c9f8c5334d0b743c776f570acafe70fd7d11f4f73230f16c75ee771ca41b27  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/part.csv.gz
c74a7c4b6446ade0594ddee0152ba4ff6ca58ea5265ddca4cb029a6ffff8160b  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/partsupp.csv.gz
99f2b9d882955a66ab56844dc04153e83cef00d48a494dece48b80b9e1ff6353  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/region.csv.gz
9c0c8355499d6ca08a4b51e84c33bb24da8bd1e887aa4b30f0439b4e4dd8b467  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/supplier.csv.gz
8a10e67fceb92ef36c4cb0ab26f064a2761b2a06f8cf931e77bd71d71a9ef1a6  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/tpc-h/tpc-h.sql
75c5f076b74df274ff93d93d116f57beaadebb5cd7797e899bf3aba71e06e8a9  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/optimizer/unnest_subqueries.sql
abdebe9be9cd9a837a42f05aff9c4c2f26feaf8ed0f4d428887c07479c87bdc4  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/partial.sql
d75c546bf872e768b0c0b17d2520ac6b9324a212899056137332ae29f4f1b9bf  Evals/fixtures/foreign-sqlglot-8421/public/tests/fixtures/pretty.sql
d5940bb960bd4575f446ce017cd9e2cdc2cdb71f9c108cb1cde9bee00a89607e  Evals/fixtures/foreign-sqlglot-8421/public/tests/gen_fixtures.py
3e60e402106039cd121968b44ace160cb05099c7faf3e616ddbd639a47cbb615  Evals/fixtures/foreign-sqlglot-8421/public/tests/helpers.py
18fa7ef08bdbed508e70e34eb765a05d1dd74e307389e3587969dd8e43d0c8c5  Evals/fixtures/foreign-sqlglot-8421/public/tests/leakcheck.py
087d586afb310a1212b4584f833854ce5ab88512f69116325373b80e9a9988b1  Evals/fixtures/foreign-sqlglot-8421/public/tests/sqlglot/__init__.py
5856d4a0684cbf921b9fbac24e00df3ed933eb4dac89284130cef1512dbd92bc  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_anonymize.py
9e8871c28dc510298259fe114a6fdac5a24b5e1c80f65d554b07b439c13ca3cb  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_build.py
d16d3f02bc635f57d284ef9e3cec350b5e7b1ca46f4122c921fc57eb239bbe3e  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_dialect_entry_points.py
01f9b3902611102a55891ee7729952447c4ac5ddbd53d03e1d53c4e8545828ea  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_dialect_imports.py
d50b1296ece59b178ac8c2248309a8cac626e809701e8dcdcd5fad2f7b0fa363  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_diff.py
3ecfde73f3c240c7c35ba13e3a6333bacc3844efeced7d9bafd6c87901f805cd  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_docs.py
f457b56bac83169305a904a66e5c0d485e5203f0fcb532b52a0ebb1082d95a70  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_errors.py
62dc55dd623c1d981a06ead3ecd921953e2302981c3a4b61c4ddddf9f51f208a  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_executor.py
a43523617b32527bb21d7a77c8672429a59b2b41d2ad9b4181344877788b51b1  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_expressions.py
9a4ae49ae2f4c5dd6eefbcf6b81ff334f4e9696136afa5d11dbfefb591e66f97  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_generator.py
6fa09609b900542bead95e09da56bb1c94361f1e1ebc91181df1642f385dc4ad  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_helper.py
51c681ba409ccbcf81b619977aefee53472fc7ce7ebe69c8f8d20b6f7cdf1159  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_integration_loader.py
78515f93f462c4e7e515d7de13fcedaee8ab800d966b2f5238a15497717e3053  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_jsonpath.py
30715c41c12176e9bfa1f221f333af3832d832e12652bd84c9415ff85ba23b04  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_lineage.py
fcd2c7e2917d1369ba7e4b733a8a4836f6b1570c65692fa99a8d4e9d7fa3ef6f  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_optimizer.py
10c1785b31f8106dece6ecbedee51d3724192aed8f7f7b66e4df14fe4cbfdbd2  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_parser.py
d213d9cdca0d65c289804ac7055364f7afeec6451fd05ef7cb2caf9da8e96b1f  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_schema.py
cfc0ab867d5d79ab7a0c60c5578f7f0a1ba6f6b6f95398f7b36291b0ff98ccd2  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_serde.py
43d50f3fc215884a20cd342bbfcf98861e66f546ba1a7646f8b2ddb5f1ab1174  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_time.py
445db987af900591b715b6cc14516810231903bf90549cb7dafe9fb5bd36df6d  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_tokens.py
b71d88de83874c5e5aa7c79e9d776b892765336db0d4dc227079613f7839a715  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_transforms.py
b398d65fdd71c70dd1f1d29bee037862f259910fdbf5cbefd174e15bf2d88db7  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_transpile.py
b2366d808c1b0368be23bed1f827aff6075c61544d2a301c0f95470c027c0ee9  Evals/fixtures/foreign-sqlglot-8421/public/tests/test_typing.py
```

### foreign-sqlglot-8423

```
b07a2d51e346adb9cfdfe8947d2594ce86d9dfb9f4924462efae014ad101dac9  Evals/fixtures/foreign-sqlglot-8423/hidden/grade.py
f7beed7ad1cba39c4110ef906e775e13b56bf98346ce8e41ef2db35cfa586a16  Evals/fixtures/foreign-sqlglot-8423/hidden/grader-config.json
0f5965ee85841094b7cd57b85ef70ad25654baf71be373277991196fdeb3ac97  Evals/fixtures/foreign-sqlglot-8423/hidden/reference/sqlglot/generators/sqlite.py
0c1cf481696ec54d8d5e6c88478258f3a9a1092829b279027bc1afac00b1abb7  Evals/fixtures/foreign-sqlglot-8423/hidden/task-provenance.json
d3e37ea94b414afa070634664cf5ef3acee69c4df250f9259fe3f823f524e18f  Evals/fixtures/foreign-sqlglot-8423/hidden/tests-overlay/tests/dialects/test_sqlite.py
fb33e8b6d59faba791da2fd5146fe634b4d7df06c3c77d96cbffb163c0c0cce7  Evals/fixtures/foreign-sqlglot-8423/public/.eg-fixture/run_tests.py
fbcc0f8fbb789baddecaeb5bd2b2288f674c5fe9838091370c3fcf3f3a111278  Evals/fixtures/foreign-sqlglot-8423/public/.github/ISSUE_TEMPLATE/bug_report.md
1f48c52f209a971b8e7eae4120144d28fcf8ee38a7778a7b4d8cf1ab356617d2  Evals/fixtures/foreign-sqlglot-8423/public/.github/ISSUE_TEMPLATE/feature_request.md
097fb164e465e2deaead04adfc20e568b60bab89b6817bafbf59e2a15fbb8eaa  Evals/fixtures/foreign-sqlglot-8423/public/.github/scripts/get_integration_test_params.py
399dbf04a942a933d10930926f577b52c820cc1112cb12962e753d63009219d7  Evals/fixtures/foreign-sqlglot-8423/public/.github/scripts/integration_tests_sync.sh
3378c3d7129be2914cdf3ee8a11472b02b8f4ceb1c96526f93ce5fa4783d59ca  Evals/fixtures/foreign-sqlglot-8423/public/.github/workflows/benchmark-sqlglot.yml
2c607ca679783b7fdc6d743d81a068116603406baffc109a47689af3900f53a4  Evals/fixtures/foreign-sqlglot-8423/public/.github/workflows/package-publish.yml
792b95635fb2e8c1086daa33d66123623f82f76c4e8e3efc79dcecdd22ac9498  Evals/fixtures/foreign-sqlglot-8423/public/.github/workflows/package-test.yml
cd9895d0b06841a43004a9e20175b59d36ba2ec61bbaa37c22ec81d0d8c3c7ea  Evals/fixtures/foreign-sqlglot-8423/public/.github/workflows/run-integration-tests.yml
8a6f968fa8ef586713e19631dd89379e9bbadc21a500c6cc7c6d4a7d9224ee12  Evals/fixtures/foreign-sqlglot-8423/public/.gitignore
3d6e9b4048fa8ea8006aa7b30acb8928d2e6bd1fc5286c3baa7f13070dd1a589  Evals/fixtures/foreign-sqlglot-8423/public/.gitmodules
b7d0a1594dd5e0c9b76f307097b3f2cad41383ef57eaaaa89637da8371362fd1  Evals/fixtures/foreign-sqlglot-8423/public/.gitpod.yml
bea24c4a12b9d322dee8973a5c69a731562e6034a64c2143b53edcd471b94a80  Evals/fixtures/foreign-sqlglot-8423/public/.pre-commit-config.yaml
dace0d5e531bfab8fe7934efb064aa64a383477d45f1e3a752fca7b891ae5aa9  Evals/fixtures/foreign-sqlglot-8423/public/AGENTS.md
464ea8fd04763ebe7873e45cc20e9df22701a37423946bd34a8e5a5dafd6751d  Evals/fixtures/foreign-sqlglot-8423/public/CHANGELOG.md
d68f81a1e5e63febdce28b2caadb5c46a6499ac3ae381a00efc9d22e4facd91e  Evals/fixtures/foreign-sqlglot-8423/public/CONTRIBUTING.md
b0bf909b472ddf9bd4eab30f6e6fd8b33bf3997ce038b882fe0663f291958d2d  Evals/fixtures/foreign-sqlglot-8423/public/LICENSE
22639357775f3d3aceaf23e9f3bce13dea030a2c7cb672f3f3781e46d0d37d45  Evals/fixtures/foreign-sqlglot-8423/public/MANIFEST.in
172b21f2b2a66a5be7a9b388e9baad919ac0a3c190d1ebf79fcdffed57759ddd  Evals/fixtures/foreign-sqlglot-8423/public/Makefile
7bd7d13129838a166b447f9b45022b72ac700ae2dde9a1e4c17d8f236d884b8e  Evals/fixtures/foreign-sqlglot-8423/public/README.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8423/public/benchmarks/__init__.py
821c247f09f0de953407f5bab877a2c9a02dde1d31d6f9274906f36fffb4d33e  Evals/fixtures/foreign-sqlglot-8423/public/benchmarks/compare.py
ccca5b059f29456a6f8671b157ad60282c9435f00b207864ad9c2ea7a5e8ef8e  Evals/fixtures/foreign-sqlglot-8423/public/benchmarks/optimize.py
745c522bdf0efaa1421d61994dd05afe015e54e566be4a2c0d9654a9224f3def  Evals/fixtures/foreign-sqlglot-8423/public/benchmarks/parse.py
db2c3940e5e2fd6a75b82a1ab17affd4b38db5ac95aea89949f522dabd34384a  Evals/fixtures/foreign-sqlglot-8423/public/pdoc/cli.py
c418d18335711dba4e99cad9e91acc1590361e833b2f94bd6fa25a6a6e68baf2  Evals/fixtures/foreign-sqlglot-8423/public/pdoc/templates/module.html.jinja2
70ab915d4dada6fe64b188ee1a0c303ea7d26929474d2d9554f37d769a3ff1a1  Evals/fixtures/foreign-sqlglot-8423/public/posts/ast_primer.md
b71a5cd4eaf887be9bf39c309d52f9fe33d4a873c6acc6b2ea1b51232362850f  Evals/fixtures/foreign-sqlglot-8423/public/posts/onboarding.md
287201de2ebb55a658bcbfa051eb902bc63d7ddf291a9d0266af520d38739031  Evals/fixtures/foreign-sqlglot-8423/public/posts/onboarding_images/lineage_img.png
8f6fcbde7c942b6423c5a70f0393e1ffc7d02b40357fe6b66c9d3e82f2a7f884  Evals/fixtures/foreign-sqlglot-8423/public/posts/python_sql_engine.md
35ebed386e4d3276aac9073c8f7e69d43d0abff42861d02b09d10056ac0c52c3  Evals/fixtures/foreign-sqlglot-8423/public/posts/python_sql_engine_images/executor.png
26b41180494a4ca3e08f2aae0da05f7c5303e0d52656b73176ca3f652c541461  Evals/fixtures/foreign-sqlglot-8423/public/posts/python_sql_engine_images/optimizer.png
c9e1a195aadf298c6f5790c9822b083eb39323ea4fd9d4882350ad32970e0fa7  Evals/fixtures/foreign-sqlglot-8423/public/posts/python_sql_engine_images/parser.png
df1a0523911c1edeaabd6b6513a4d9ceadf3e00ffd947bc77bb50af1d8f4c6a5  Evals/fixtures/foreign-sqlglot-8423/public/posts/python_sql_engine_images/planner.png
61a767685ec684c43ebca7de7465143896af7cf8b1ffe84bd6a74a9616a1fb5a  Evals/fixtures/foreign-sqlglot-8423/public/posts/python_sql_engine_images/tokenizer.png
78a6e906c33948df9aa541c757906d1e452a519850cd5abaeda9b16792ea3b8f  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff.md
bb01fa2b26e7e990941ef1ba61dcbd315bc71c4b96640c19dff7c7fad901bcbe  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/dice_coef.png
40ae46cb014cd80e0babe721b4ca47ae5723b88cc023521cfc4df17e1acc8ac2  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/figure_1.png
5b7ea6120be6388cc2a7a8111f6119f1e676ad39d81eb002cbc549529a7186ef  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/figure_2.gif
628e931646942ddd845e71501df61b0c4c808fb8fe4f3179dc5e6d1207da8dd4  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/figure_3.gif
b679555d2e97db1153fe4b02d5067fb58e6b6b73972fa2c2dd19ac555b2b5255  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/git_diff_output.png
bf0e3d8d0405105e60dd5caf8688275c33d6811eded125a89db12e7250e3ca7d  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/matching_criteria_1.png
6462e153508ff6be6a4489f3af149e40235560116b6422d4954acfe9a919a4f5  Evals/fixtures/foreign-sqlglot-8423/public/posts/sql_diff_images/matching_criteria_2.png
ad29ac5fbe3393567134cee2e060480f146206d01536ce63c55df0027793309a  Evals/fixtures/foreign-sqlglot-8423/public/pyproject.toml
399372875088fb648f820f409d715aa28219d1886fba957dfc2848ecc5631942  Evals/fixtures/foreign-sqlglot-8423/public/setup.cfg
506b09dc4d3df05027b39b06e46e2942c80d0b1542d6b67734a383a8edb8ba01  Evals/fixtures/foreign-sqlglot-8423/public/setup.py
293ebd63d6e3564f945bd23fe6d5ad50034d5b85133831c1ba47b2dfa1c76f6e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot.png
62475c676c9112c31d8ecca3ef7763565153a2ba6fe01897dcef6e782fe89cb3  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/__init__.py
24fb7b1b6ab2adb5575308c7d386687389627a0018b4eb730254dc4f9e708219  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/__main__.py
e685abc5e4579508bf432632159c64d89fab91a1831235bcc0a0f12e4fa309f7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/_typing.py
9073df1607d9b770c94d6c870616af3cded097da42f26187114fef4a7f7adeb9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/anonymize.py
0769ac3b1bec8cacf5a24c63b3049271d0907e20bba94a2475bbcfdeac329ae9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/__init__.py
5bc45ae9c5d2f9bcd0ecdd8c2dfe280c53727deef8b792947f32e817df9a9854  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/athena.py
eb8ece78a473b996689c50fdd151b8d0ba5f1673fc696e2bb8d7efbcaf491925  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/bigquery.py
9875ef9c278c8e2c87b1fcd221d6c42ea18090848e7d863eb3a71d5509a1a4a2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/clickhouse.py
79a1895feac0da04e144b2cea70c8405328074df708fd63e525ec811b7487e98  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/databricks.py
072851f20850e4548c0b3a48e0a2e3ceab961d7b956e76a8944ed409cd460898  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/dax.py
6ba7de5e70a5a69db2ab09d436b7579f353eea87417ebd3745bb7c3acd6d33e8  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/dialect.py
0ebe7363ac003db7bc6b6aa8f54aa2f17315c88c4296f16e66206b0557b19acf  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/doris.py
6155114ea8f946e116dec8afd080b91d37275d9565d62004a2303fdcff74cbc7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/dremio.py
14ca0e5e3df142ba9a07dfabff8ebc0fec2ab684f630237ad295b1ca66f9cdfd  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/drill.py
acca03eb1f853e16c9166c144b645f44f470cc81cde0c0aa5a3ed0c4b3c0b070  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/druid.py
1d4e986838f18b648c72212e91e78f419dfc410940b8d922bc13013c5b52523e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/duckdb.py
e31d4cdcadea1fc6b0d8449098b06d946d58f308ad2e6efe7eac6b9c3f72ed98  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/dune.py
06c96307cb6749a4c9f169de9a4e049fe07ec8f753aff30344a0aa00921e5530  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/exasol.py
3e82b28d76197292a35d4d479b77fe14e5482bff0f7fd04d2a34e8d7cec4c9c4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/fabric.py
a89b1d30a7f0622c92ac63dc30b0ba071857e90d6eb150076fbce440d86de546  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/hive.py
d25cb879ffc8612c6312d2d80933cef3cb67677c552e3128b2ae503083f23bd9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/materialize.py
5d566fcb172731288ce156376acdb024ff79e7bbfb7fb93a82e728089c2319c5  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/mysql.py
d5dace1c2f2fea82eb92f6d16bc8b274f1a7e60d38a88c03bf5ec7be78c44942  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/oracle.py
a961be04faf24ff26f67c681cb6011fdd526b9f0dbcd345c05f8b6651dae48e2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/postgres.py
f8d014e088704e7c366e91b61dbc6a959380908e4836eb6e3952a80b6a39768e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/presto.py
4a177d4a54761cd46cf044f6a6cf9c30831665a9e0aa2b84bd52f9e563f4ebfc  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/prql.py
5753e46fbe2bfb0aab1854d5471c5872f7fff17b62a015a17bde3a5098fda35f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/redshift.py
72c3cb2ac088ec961ff6afea044ec4deea42c9628d74b3aa6879673f67957b06  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/risingwave.py
ec619a6e34b3b53aa71aed4bb0b9ffe241f151243cd114d69401229b1fadbe72  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/singlestore.py
774e0f091b878ae9559ca0da0c4c5d325ce3923fe95086e9f24e1d5cd7bd3cda  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/snowflake.py
f9e0e6242ac3dbdc151241cbcca9d173765514e2fb7878648cc886143f1d5376  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/solr.py
31a016a710656a4cfb0ef08f207dda6a8aec8100d3da3c572741589b5916d4b5  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/spark.py
79368101aba9c92def01ddf16a654a52d5f5d79e2737661a6fdbbf2f1ef3f964  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/spark2.py
b924faa3ebd4373e053a31b501c26b6e3de55ad565567b35a24bb4de4ab36965  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/sqlite.py
9c99dfcb25fe8934465748711a71bc609ab3752fce6917593fc85ed75e1f094c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/starrocks.py
077ab6db2082770a4683b37912c0b43e34330101fec97aab1a1cac4bb4d7b2ed  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/tableau.py
30b8ecb4b97d2520addb522f77c2e955d01ebc62fb9a2ef9a6d8a3f41dc3d0b3  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/teradata.py
ac95755ba4b994dae0c0902cd052a9200ec09eecac28c547408a4ebabdbc99b0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/trino.py
0f550580c5d7b1a4d6b7247bb6738079b4ff92aed43060b9a48bd8ab58b36f94  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/dialects/tsql.py
a72ba42d04aaec7d10ce1c44162e70d83c7dcfee9dd3252f8e171b2f45d725a5  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/diff.py
5f6474ff3b49542dd553d88d9b78512241cf7a25f8e37c03fe9bb9d90d1dd77f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/errors.py
3b8f68cfd6fce0828c205723e98a31902455a71c27413d8a7bd18b1aec42d11b  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/executor/__init__.py
7e7b298f6716c0e3a013d25bfcf20a766fc42aa59821b0a639b60bb7e5c78b75  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/executor/context.py
ef3c6ee91b5887d23af03c58a5200d2eb9bc37b03ca1e33db33b58a1e20e863d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/executor/env.py
14c0be0a65ff87803a56e1ec031308cdd99a96f6c2732fdf28055fab5fa0a4cc  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/executor/python.py
07751cc81cf60a44c571c0a5ac8194690a6805211eaab10236590849b7c3b90f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/executor/table.py
8a8c0e212718e0f53d004acad86827b4fab97539fe7ae1ada5c4c855ef7f57e0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/__init__.py
907b357fdd5c8ade00becbfe952a99791855a2afc90ecc3fd026a7860fb13ebf  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/aggregate.py
39494472d2d23c94be51555dd3eda5cb2acee9847c1d280bcd9361986f17b78f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/array.py
7af350d5480396dc588086a060e4f0b51b2cc650cc8ab953f0f8d773b661e1d9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/builders.py
86381e08ef019f54ed7d237fd76b005faf1513e2d87f5d65dc58fff1e9b159bd  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/constraints.py
241e86e17b65e58eeb08a164c5bce1e92081d0b446ab412d4e56e926af977750  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/core.py
94eb9b33c7a809030f7c0b892eed114e646a3c612139fb0dd0b1c116e6fc6271  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/datatypes.py
bb13a6075adfd4480655aa01eb5ec039a8016bd5e18cc6db38689fc056ef466a  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/ddl.py
9efaba2abb2f32c9f5778872fd7849609c8045687aa7ac8146a1001bf653f151  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/dml.py
bb3ba5db709a7df15a2936db36793939f877e99dd437956c64042d6e6cc25886  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/functions.py
37ed56dea0beab29f8c6e0fe8767176824e3afb099430a0add048e77b8480a4e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/json.py
c81e7321a9a9fbf9cfe5a70434e4df2c751f33b6d68d93697ba4f09f69b56d88  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/math.py
6d3cb2a2125ef46b4dc51c0295a0cdec4ccfbc0e93060eb3f0d8c7349192182b  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/properties.py
7fc1d8b0f904f0c2e7242746fb1e739b03d7ff544f95f7374a0719537455f152  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/query.py
29a7219b66b8dc59da0b8111254f9bcb83b7a5fb2abd22e268bebda334da51e3  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/string.py
c156358204eec1287edae8ab604ccd12ad856045334a57c9a43928a467f89a79  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/expressions/temporal.py
063c84e1456afa5159a8333ed8cb1b8cea0f3bb2377830c62005518b2b22bddb  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generator.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/__init__.py
c1121b3218e18d61e0462525b0193fc1f6816487cc44a68ca2d0efa20e05b403  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/athena.py
a05882ee67b3d413c8765946794742ef0e6a003914e0fcd2c3114ddef1e9b061  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/bigquery.py
4650c477d2e27552e4df557b58698a61a1b12f106d1a8c00c160bcef0fd226ea  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/clickhouse.py
8e944148159136e2386c184443ef0ad06292bd45cdb1190ce91a0059780d08e5  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/databricks.py
e8dd3c8676b9cf5bc7ecd501f3afe82555c2c0d4f7700bb6e05417278447a995  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/dax.py
6c05e14482f778ad1c8edf33468fac357eb5572f045ef1cf497bce3db762b6e3  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/doris.py
87c78942a5b6663ed1311a181d97c5f7dd28715652c404a329cb211cbcd3a076  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/dremio.py
c9607ce34cfa39cd8a1264baa2c98ac010aa3899aa6e8af58c5dd8445a275adc  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/drill.py
6ebf9b6ed5a5b3d78e179c609950fc0f7788b6af12dde11cd55ec79c9b3e28d7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/druid.py
4c6edc50a927a20e3176983cb7088502b242e5873852f500c6b32c2f9b68813c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/duckdb.py
d38da245bf7b2f54bfd4c728d2638dd9050888e3f5a2c7ed2360201b960e75a8  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/dune.py
b08df2dd90bb5c8e272c7e380495942c2909696e5c0b166c33fe1f2b1b5c5e7e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/exasol.py
7a5f69137b537f518f684c69a1148f0cc2b613f3be098da603b402c533f4483d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/fabric.py
163c01c58b71a42dc919b728be5b9e6e2b977c5ec418c0c946da055e2e6755c4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/hive.py
92620514be64aede3e7b52463a0708df6f75e97158fa1935fece607edfe1baf2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/materialize.py
48d9b82342175292f11bc4f10d5df7a55e8848f9a8e97877c117f8cd3d5b7107  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/mysql.py
29ea33e8e0f524119c72cdc9383e6a0fc21083cd991f44b3fc70c5289d4d58a9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/oracle.py
b33c44778b22bfa5a4bc8f3a1e0de55a58eb8e5823f0d492221914ce365ae602  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/postgres.py
ea6054c995fddb5b5260c5786ead158ba35ecec657354590e3b6a2d141b95a24  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/presto.py
fc74fbb0dc95c48b5f68c802efa4b1be36e59b6456c384f30a54f74a379381c6  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/prql.py
b7bc02b58487dc2c3de0607eaece4d85f6ed2adf3bca7f2ff3a84b8b3490974d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/python.py
09227c7b429d24b269ef938818d6d893883253b0ad7bf26d1049bb179b6ac043  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/redshift.py
6d3a5986dba58d872e8ad2b234259001d5d5d73eec7d6b8a7bd06b6ce3904f78  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/risingwave.py
61c10f83cb5d6b1a3e3d08f8ae26a8b118611d3b639977d1943c192bd9153cce  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/singlestore.py
35c76551df5ab662f6f4846f559bf46bff2b4ba543fe316d72f4a3d6f9dd590b  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/snowflake.py
965c794f040d45cf2abefb16ea17c55e14be81d390b6534d36da7a12cecf5a93  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/solr.py
96979aa4efedb8aa99c959ebaa9601b7a1e10915c2f1a0d258b83c1a501d07f7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/spark.py
7e448afc120c00760b8b542959e0fca6715d9800f31d42ccccdce9b91ab55488  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/spark2.py
d2f29bb8c6b311dc0672ba51313f75a98ea27c2bb8b4bcd424706afdc03869bf  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/sqlite.py
7f748bad53a62c695a7e6cb26208d5b60cb8c0621727464a7c3b71d51f4be4f0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/starrocks.py
2e41c214043ae68cc2fc533ecf1e7c3358e8390c6edc9ff8f20a962acbf0d5b2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/tableau.py
04684b58f0c08741b9d0af357ff991e366bb256d60c4369af6cf68342c5dbf05  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/teradata.py
6d51bb59d46216e72346c97c834b0c02e17cae4991d2a3fca85af00b610ada79  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/trino.py
66a19bed8165720694322a3ff9593883ce905887aa3cdc636e441c66b26fc838  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/generators/tsql.py
881a27d1dcc311b59cc784e9ce28ed9e5b193a3e17a27a332a5345b35b30179f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/helper.py
23c8aaaccd3090eeb1fccf74315cd6af01098ce762d694590754f4821921992c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/jsonpath.py
4805c896111fbaa0b5a883a491b57b940641f9cb0b6c30c6e47afc3147fbfe9c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/lineage.py
ad220f0033d3761d67d8048c8b4a730fb1ce47923e88c6bbe236b41067b83a82  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/__init__.py
503071c4b9d72237c1d2af79612a5bed2bfcf7ec2276f74d8b87feb517a7ebd4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/annotate_types.py
25085977304df1783cfddf859f9854209e0f7fa48c1dd4717e56aea770cbfa1d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/canonicalize.py
f220d035bc61e24a9991413158f33623015b7ed0ffe156b4c670c79f85ca50aa  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/canonicalize_internal_names.py
f6e985a2f49e4412c0685f7632740abf87aebc32d3c359346d9ce0b8af38f50c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/eliminate_ctes.py
f4273824c3595069c5225cac4da036ea677847e38e3df6e65ed77f4a3b007af2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/eliminate_joins.py
bc89ed266b373257a693d1548c7d0d8304830e9d26517002623d7d29fbb467d2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/eliminate_subqueries.py
0e414a8e7a18e2bb19689e8cac5f63cae3eb5117b0d07d7f9c9d6e5022db7a1b  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/helpers.py
c0468e20922d17555f41cbd76255a183917e1bde85d6c621732862fd2cf176de  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/isolate_table_selects.py
93dcc3aa14fba92023f3b9fc44caab09bded50c9ef54a7b9d95281b6ab5afc25  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/journal.py
28e8846f232c28469a78df7a1006abf806b35b2d2bc18ec46a71bdcd98b25b49  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/merge_subqueries.py
3f6164c3f80f5fc8794b8c1776a6ceb7bc80af9cd36e03f6dcf3c0442ca662b5  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/normalize.py
f9cb70123441e889d53dc9c20d282826e4b6d4841562f2e3b21cca965427cf3d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/normalize_identifiers.py
1d52d2c03dcaf375094dc592786b1656183236e398a7a2b2e8c23bb31cf950f0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/optimize_joins.py
ad09bbf039b18cbbe1c84144f77853bc0df19235206732ad3e54f316cdeb3462  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/optimizer.py
5a44bd5f3399868ff1ee5f8475b5c930ea062019f228762281a3a5332f1d7a44  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/pushdown_predicates.py
9148200d26449fa4e0362a3107cb19f51db6b23411549dc7010eff1b60a93546  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/pushdown_projections.py
52ba576f43d8e0139e1cf13dd78445988cda6b188071ccaa1802aab48baa2900  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/qualify.py
ad1e62b784cda06b158f9a7cb2b5c1d15f97f76119d1c4a3479a312d2da302db  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/qualify_columns.py
b9f0daebfb9a2ed0723d0d2b01f6527aa77b16a99775213501cb30181215964f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/qualify_tables.py
72ce4736709ec258069c99aef05bacd000c47f9c3b58713c8ca4ee4d2f615cea  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/resolver.py
3c1983f4f38819032f0b31b82a7d24ef2ca48c17b9a31a4f623b171b2307706c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/scope.py
fb71b6dd611cca940955daddf1b9abe546693edf34cc067abdb01c668daad90d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/simplify.py
90770efaa446f5496f66aefe41cfbe669a8b27176dc1504bc71bcb5e981df819  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/optimizer/unnest_subqueries.py
7ebe11195c957b1f395c845b068f0ccfe52e837b3d3b51bfa34fce790b9c5376  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parser.py
01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/__init__.py
f5714b307c9c5c88d8b842bd2b6690fe13bc1d9cf8cf937738049fe30aae43dc  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/athena.py
b828e68f67e7ee17cef4ff75d5c2b354672fbe6f559607248d621fd5a1e490f4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/base.py
0f1d2108827df13fc4420c9ab05f2fc22ce33c85d2fc54008e955c79fe7ddbc4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/bigquery.py
34ae93fae712b3e7c209f88390cf720e430d8f5e443211e2c37e98dd95328b39  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/clickhouse.py
210e8f84fce6a32e60cc535296ea4a05d98456a47af977898f02017561a73eec  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/databricks.py
c2f5c1d6dd2de0195d89370359f91c438a48dacf5f157aa83607b24abe363265  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/dax.py
3ebd302efa1186c43f820877abe6a04134feae722ec399f99fbbba9fab7c1659  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/doris.py
82fc9c7435522c5f6af5a2ffb32e9ce63d162bd1d99a9b92f258d473f8d072bf  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/dremio.py
dd549dbd66a79f783b7b49a3cc9ebd556c8da4814ef6d5602d6e4cb548df50b3  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/drill.py
a1f77593681bc49b242a042d4819e5da3baa60ac4e6e65e9cd8ea4d5aae8a9e0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/druid.py
72d320ac708978a2a82bee9cbaf9dae7230434452178ac101deed145e3116a94  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/duckdb.py
5041b972c2b7e3c80a5483329c5b52512e566391959f74c2aa4c4ea0fa1f83d7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/dune.py
04945e1ff569c5cd580028d77db3d8f35d6fce9817f6aa52e13768c26e978d62  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/exasol.py
82e6fc9baae2c5fb23b24bde85880f8d6c2911ed07f0911ca1959434650c2256  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/fabric.py
a6d2345264fd948e8f7ada350d0e20a2575541e2fa0f9befb7e4b2ae6eb969de  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/hive.py
78290186ea157bb44399268dd87f4df32feba21d79229cbe988a35de576e800f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/materialize.py
4129551188afd9788709652bf7d726a5af6cd9504bde735192596dae79a004f9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/mysql.py
dd2379a4b1d0831f0aad3f21fb2bdcbd804ce44382eb3ec31b5ad581ffd34e9f  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/oracle.py
49f6c5179286d0e39b7bfb04efa48d42ea370b696fb3a5e1872db31f96dfb0d7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/postgres.py
260e72f782a948ce25a8ffae0611e6ae0f931374b876632627c45aa958be94f5  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/presto.py
7fd7446396037cea02815f73fae6542c6f663813c6e7108b020def431af90fa9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/prql.py
21216183778358af56b295128ea4f4deec59392c162488e59514178ded96798c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/redshift.py
56b487defef5b61803857ef671f307ae3109ba96d6e29fce2c3004a888966952  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/risingwave.py
d96d992c656327d88115d0c544e36bffe7e7f350bc350b6b7ca498e37663ff6e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/singlestore.py
22d14409513e4b8db7393318c9ace507fb088e6bf41050cdaa3a2dd4bd431609  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/snowflake.py
b575e3334fe9a21b3b9fc428d0f25728dfd4523426f4bf7aa34f6ddd7d4769e8  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/solr.py
bf15a41914062ab065f3eb2c422cc8fc8667d30b1dfa3966606bc6b5096a26f1  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/spark.py
ea856683c16000c2c8d0d5429c5adfab86f5c2a8253b46ac4255c36849636205  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/spark2.py
11a2bb1b90faa0a1c428f134415099fa9242e42f232c43382cc544c212ec18e2  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/sqlite.py
e04aeb5a18a40b06174b8f8b0929cffa87bb7c2302bb0c45e47bb402a9498614  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/starrocks.py
3eed2836d8c4111cf409815d9e749806c0f54fb8164e704bbcc9297b19e829ae  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/tableau.py
1b13799f0fa44721065ed3e79209a5f73cbc66dd9c745eaab5f299c50ffa1ca0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/teradata.py
88ab3ca520696f86d269679b2a37ae3031a4b479991753addf306124ed67c949  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/trino.py
baa0a08afecaf4a69422bd39f16ba6c4b6c3fec1cf09c44c59144c7c609bbe17  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/parsers/tsql.py
6c3aea16470b39249cc3ce85e263322bef757d60dd9122618f6ddea353c5fa0b  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/planner.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/py.typed
4679488848e4946787c773d29cef75fb76f5b435dae3db8471c9776d0b01dfff  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/schema.py
11766ff21cd6deda9fc4f1ad4ba45007222ebf7534a1c5639d6ad26df4359c03  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/serde.py
fbe2b197e9f06a2916d7ef950cd2621aba2a8597faa58bc4b10789b4fef02761  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/time.py
09b682b51b8fbdb446bbb2e2ae6c32e8b1edc333dc33eb296bedc4e7aaed004d  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/tokenizer_core.py
1a46865b2ebffdbada972840ae4178c79cbd580a7daf63ba273f8f0870d9052e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/tokens.py
70f40c562b23ff3ffa0d983a7c5f4566cb1ce9039ecfcc97f436a6216c737cd3  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/transforms.py
ed5eed8c69210ed743e47c0c4025c0b69114f02925f2ca8cd946911b311c6913  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/trie.py
c1aada500e3c551a1a794ddf18678718c1f082d05bb68e5ae5dd10aedee51aa0  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/__init__.py
b987bbfac8f96a775a6b7f190776f63b661d98198e39ad47eadbd18172d67504  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/bigquery.py
548f1142be10f46b302886abae76790f5802c0f159412994eee66a7a5a3366a9  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/clickhouse.py
071b6416f3f0785dde7c5a06e90afe405fc0885a39853c2f2027d670f060556e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/databricks.py
f2086250b066a93a0117bbdac0059133ec6af098d55f6c9633db80810153b37e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/duckdb.py
773b8cae2b20bde1f582474fcc75b49f6539c09aa491112500ebec01f67e4385  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/hive.py
fe42694806dede2847762153e12eb7b84ff461f47959c5b39189c4893df5863e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/mysql.py
f71b94769ca8464d6d02ab2d76a3e6c1a74f62d8cf88036ce98ef50033b0603e  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/postgres.py
bc7b979d61b5651cefccc812040386eb5591a4aea18f2235965f30351b39b249  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/presto.py
55140c9d44a6e7d17f842df192656a03501d9cdc68e2ea71766399dddaad3abe  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/redshift.py
9aaa070eff69fc7dfb26736b06ddd75c22809ecefa8c9499a7c670c3897f25c4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/snowflake.py
dc0601b93d20a58245982b6041763212720e7d5386993749ba88d0f79d8e8479  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/spark.py
f7f2f12b6b9056653aed9b2cc8cd928a6b0dbbaf74130421e3dc5cf8e03eaa1c  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/spark2.py
e21c1f07af517c94cb7ce2657149d37d5e1befc56ea59c2e11de7811c00703e4  Evals/fixtures/foreign-sqlglot-8423/public/sqlglot/typing/tsql.py
d59ae12d31a7c55c03fda9bfc86672db2b281335feafdb7be009f75019ac19e7  Evals/fixtures/foreign-sqlglot-8423/public/sqlglotc/MANIFEST.in
93aada1752877911a3974a045e15f6c86877d31b9ea887a1d6eb424bd4320bea  Evals/fixtures/foreign-sqlglot-8423/public/sqlglotc/pyproject.toml
a455196e7cb4bfeeec7352331bb4903957182678f889f05336e67607f7ffb6a1  Evals/fixtures/foreign-sqlglot-8423/public/sqlglotc/setup.py
1d7e45afcba6d7adcf626c4ba5f112b70d5b9be2034b780149ffb9e0bfa21595  Evals/fixtures/foreign-sqlglot-8423/public/task.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8423/public/tests/__init__.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/__init__.py
bca1363eac0bbbde501b0547e6c7e91f609b857673c360f3242bfe9cab629f88  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_athena.py
4cae866bf700fad39a1309ec852a626ba1ab2d76a00aa111adb527a38402935b  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_bigquery.py
07684b6fb339346dbf8c99747bb28d49e7addf341bf1980473936e249a9a85c0  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_clickhouse.py
e2c8343aa0da3035c17413fe35b0ca13a604502a6864c122cff50cd85bdb18b2  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_databricks.py
05cbc29431ab99de55945b0303bd3c97fdcc1e2f30407ebe41951d68b39bb081  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_dax.py
e5744a6701074ddf5f54cf95e104e62c02808624611271de99e5e6a370e49593  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_dialect.py
754c3169770cab4c6815ba85312dbea7cf61c3bc356674edb6f20916f132d629  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_doris.py
3d8be7d1b832d22b720bbe2b6c57f918735188af9f7131f0ad335f23ffa412bd  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_dremio.py
ed3850917b2ec5c278c2893ee5d929df0c85af63b8e2fbe6acd2f713b3d0624f  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_drill.py
6d160e426effa23c16df9dc78128a5d7029532828cb13ad122c278d86b577091  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_druid.py
6ef28bc01b548d78df4cbe10b71672002d4427863b996906940f315d259384f2  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_duckdb.py
01d34213c36fa6af61fb14f5e2d82551dc22ea909cee6b658d6d11a881f0bf77  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_dune.py
48a1bfa5b3243aefe3ec508da76826c736004e319914ba5b4961d0dddf40853f  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_exasol.py
3a3cea25b07b03871c5f392f6be19ec0f93e5704360c725ff4df15496f59b838  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_fabric.py
4eb83a242adace653044519bc1297c646bfa1500ba1420d599b6a1141e5a5255  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_hive.py
f8f078f72eca65d4f9f9a7ac13c77bbe10e6918182c157c992c0da44baa310b2  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_materialize.py
5dc87d99260e68495cb8493899068b14c86208cb42befc70a1dd8077349ce774  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_mysql.py
03740d8ad45abd6142a77d029956a9db7a2e632ef77899c2c2d9cf602c302e40  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_oracle.py
e5247391b73ec080bbee63ed075e0d2faac0f3f90ca7cc9ac7ee3f908cb87636  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_pipe_syntax.py
25a811bc6541483e317ee0b305c672c2fa421657ac5cd5ab5022becc769e493f  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_postgres.py
4e1abc20d7d62a57f57411350228ec919acb6966511651f22df4124d25e57f78  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_presto.py
fe3e21d091502657b95a5c22cb42264670070aef2730a10ac54973d823c2317f  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_prql.py
ce99ea9efcea98752715fc51378c7467881cc54bb8e3d48d640e1beb0da0a678  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_redshift.py
8254fded6f39a5a385c51a9f7cd3866b69a2132493066793018334d6aa2b1d8d  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_risingwave.py
f136b4940af32b42ea5e9d2ef70bb1cd6bc7ac148deb7b22d7943e1035983c4a  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_singlestore.py
508165548aade735aba0cdbb3a1d1425de3fd39fe37fcaa91ad88a09e8cca008  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_snowflake.py
5c6d258892da4381f7985256fd32ea3472cc2a6821f889dc46b06580625e2797  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_solr.py
9cadf0c58b9b442725f5de5542857a48e5f942fc81e52cdd5351b613f66e9d2b  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_spark.py
e3c993101c7733af8ab10e33c8fe92b03298caf2d8ebd4efde95067a3b1cfb56  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_sqlite.py
726a00954c6769f573a5d00f658e66ed29228055731dfe85c6477cbff50dc7e5  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_starrocks.py
be4f911b2350483e7864620833ec4e033c71f25a907910b01a4817f918288dd2  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_tableau.py
b284764dc27feb83f9c1010b4b8207d511c241482e4ef1cba9424a8cc0854fba  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_teradata.py
ccc5d7450c58910676c2ed999c7a12eaee8186637e09adda8a1ace3a65ecaa9f  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_trino.py
9ed50e75518ea5befa9acf5fb5710f758d9010f9181e826503e410bc8045d841  Evals/fixtures/foreign-sqlglot-8423/public/tests/dialects/test_tsql.py
67bba74e54838f2426494516bf51abb5f6e3bd53ee79efbdf5e0d7ee6d3b4ae8  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/identity.sql
0a76d5e15eeff92346a8783de64d5164c4d527a163f8599733e4e0ab941b59c0  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/jsonpath/LICENSE
4c968ee17d39f1fa73964c82068130bd94e91b55e14482ecce3d864980494133  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/jsonpath/cts.json
920af82d5586b83a2c72d1af8079291a3ef75670568e3a3fa1528b61811c8619  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/annotate_functions.sql
bba5e74f057de76141742e43ea40ac5d6507fa2a710a21860652a1ef3769eb9a  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/annotate_types.sql
6c355285cfc4987d4276de25d1e5a4bde4e26d7ff717d1ea856d3b06d238d6ed  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/canonicalize.sql
d0300eb7b2c5203ef7953f1070c793d49b41f9c982207e838ab421c241ad0843  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/canonicalize_internal_names.sql
a5b0bf8444481495d2c61c0cbee2f2792949fadccaf9dd831a3ebf16e08eb63a  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/eliminate_ctes.sql
c109f8b066cde8473daedcd7f560d60ac5f4cb299dd6c071fafe405763b66519  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/eliminate_joins.sql
935bf5a20718553ace73ff0626ef36888ea85836a9ea2ff442211bb131480b23  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/eliminate_subqueries.sql
1dd84e07c80f00b2a14cdf9f1305e09ccbe7b787d9c7ef5ba8a290ee4c0e6764  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/isolate_table_selects.sql
0fd6e302294a875c03079716664492dec7a9268562b933e46972c831094be7de  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/merge_subqueries.sql
038dc6a6a89733c6e1cc071a26610c10990b8adbec70e3faa17d384fac1466aa  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/normalize.sql
4cf515f6beb8bb74bb7a5f4c15014223f15b586cb58d36f40a0586f2457a25b1  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/normalize_identifiers.sql
2aa90226d332a38fad3c650cf456ecb6a675a427c125e653f955ac46d5e74383  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/optimize_joins.sql
ec959a24a64cab3796c1d1bd151758d8a6a1802d114df339163314aa8501c3a6  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/optimizer.sql
8551f464a05e44ef0899395dd0e983447909a09bc106142d67bc093b45b7cdd5  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/pushdown_cte_alias_columns.sql
54f982ade0f5b83b961930b036495a383bf0933953244f07966857ff050dcdfd  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/pushdown_predicates.sql
da24a7e5edd2b80e593001a2b727a120a5aa2bc00897a0ad4b6bf782225001cb  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/pushdown_projections.sql
2853cc515f14da14bf7480395c437c70045a3f682bc59393fc4ea454cf050276  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/qualify_columns.sql
77abd50ba9a116b102859c037c0be463a37be836e845e7cd82b34e924c37ab0d  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/qualify_columns__invalid.sql
f2e4dec0fcb63e60c4ecf15e6b1260642998b0eaada2f903680ae3bc8fc57b65  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/qualify_columns__with_invisible.sql
f8bb998e16484e3dcd11ebff353ff328a995b7241cfd6a1fa736537d1f98d253  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/qualify_columns_ddl.sql
7c455a0bc112c26619c4a88d6bd2f3cc8a01569a05661ad7683734a04f380fd0  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/qualify_tables.sql
9c063fe9afb982087b27619a05f4843958dbb7e408a24e1e67183dea0546ba09  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/quote_identifiers.sql
7d011a37e0982c4ab8dc9cdd130d6b632df91aca11d888bc07263f5537def967  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/simplify.sql
b137048e79a96887cf270d79922294e9d19e3c070199b04934e0812828a34edc  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/call_center.csv.gz
18ba58dc3849be98f243eabd9210cb486e45d58240732b091baad04e728ee24b  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/catalog_page.csv.gz
5eba413a58150b9de148c4794f67d6a4b0ad90bee7cfddad9eee77f5b56c1d5d  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/catalog_returns.csv.gz
f7d08a850419a88b638e3f2d9e4077abbf8c03902a5dd839f2842fa5dcfb7c92  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/catalog_sales.csv.gz
1942b30e6b0de8219d2558446eefde477801c5ab009e5c155fddeef3e8921c44  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/customer.csv.gz
37c5527a4c35cbde771d7f770dd49cccc195add89a844f810f350f0a94bc5bbf  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/customer_address.csv.gz
4da5c8e24bfaef73d0e7a9a261c6740856c77315067ba0230cac2b3fe103075d  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/customer_demographics.csv.gz
530c33d64ec2c839de8b9ae25aea97d3b70d0d210be2c1a32dfa61c15dd95f68  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/date_dim.csv.gz
462a85b879ed0c1299e6028701238dc424f12975bd2bf289ed5eac4296433c64  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/household_demographics.csv.gz
e7750a0c1f7961007d99c3d10866faa747f15ed0968d9fcb73bb5ab9d53274cb  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/income_band.csv.gz
584bf7959c0b5a15e4ae51bc479877631ebc1911bfbd9f8e04e165ee34b48fbd  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/inventory.csv.gz
11a4c2e21b293b50dadfd98e47e31cd05985878908027e568d9c296caa9f61d9  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/item.csv.gz
a57de1ab5e461f456797c22754dc2d969537a198248daa336f2004af5689bf2c  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/promotion.csv.gz
0bf2d23132e312627ff96d7f065ab2534f9b6c0dcb5f3ae883a70cd3f71d02d0  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/reason.csv.gz
d88b3688b5a06041cb59f47c323e5cab2b612eec9d97cc168258367dffc15b7d  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/ship_mode.csv.gz
0e1b83ecc7dd7384be349964ef69f81be7d0811299297630dd5042651259d263  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/store.csv.gz
86e63bcc4396e3471bef448fc9103b8c3a6a925da8ef6a638ee2b96baf80d5fb  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/store_returns.csv.gz
4f409afd6789d86ee64981b38b154f2fe9566bddae38fcfbc9c889c94a322639  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/store_sales.csv.gz
ce3dd5abbd9182282702c6970ff6b0f0f327adb9d70c069fe6ad32f3e84993a9  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/time_dim.csv.gz
f584cd3a0dac63ca9654f74ef53011f4b9db7cad223f812de621dadb2ff982d4  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/tpc-ds.sql
041fad167447398e47fa18c4195b0fd725a1b9fbbf4ce00930ae024e85791402  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/warehouse.csv.gz
48d69f95a00e07e787726dad04b9b7cee8b8c21ccc685dbe600d3865af51d267  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/web_page.csv.gz
821dad492b9c88b8c584ea3a72458249229847a71cb540338890779ff094da01  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/web_returns.csv.gz
23dccc918ed8db20f5f04372f05242ffe198c1dd823e399deefd49f010b86f6f  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/web_sales.csv.gz
9b8bdbe8034795b4a3e23fccd953b8ebcd38a6bbe07805a8033c42542d3d2ee5  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-ds/web_site.csv.gz
45f17dd88099ce6093248c572487c7696f7d46855d59f0689afb1765170c6e04  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/customer.csv.gz
55cbce7fc868fd95faf2acbbcda785456a0753ef40cd4efa460d4db7ae60e43e  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/lineitem.csv.gz
c62e3f18f882364cf851ac364273eefdeec3f63316ce07abb3e5c0d82e7e7a5e  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/nation.csv.gz
db196ef1d3ac09ad8853937118e729adb92160c40e3fae6cf35851f845640e0c  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/orders.csv.gz
62c9f8c5334d0b743c776f570acafe70fd7d11f4f73230f16c75ee771ca41b27  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/part.csv.gz
c74a7c4b6446ade0594ddee0152ba4ff6ca58ea5265ddca4cb029a6ffff8160b  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/partsupp.csv.gz
99f2b9d882955a66ab56844dc04153e83cef00d48a494dece48b80b9e1ff6353  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/region.csv.gz
9c0c8355499d6ca08a4b51e84c33bb24da8bd1e887aa4b30f0439b4e4dd8b467  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/supplier.csv.gz
8a10e67fceb92ef36c4cb0ab26f064a2761b2a06f8cf931e77bd71d71a9ef1a6  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/tpc-h/tpc-h.sql
75c5f076b74df274ff93d93d116f57beaadebb5cd7797e899bf3aba71e06e8a9  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/optimizer/unnest_subqueries.sql
abdebe9be9cd9a837a42f05aff9c4c2f26feaf8ed0f4d428887c07479c87bdc4  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/partial.sql
d75c546bf872e768b0c0b17d2520ac6b9324a212899056137332ae29f4f1b9bf  Evals/fixtures/foreign-sqlglot-8423/public/tests/fixtures/pretty.sql
d5940bb960bd4575f446ce017cd9e2cdc2cdb71f9c108cb1cde9bee00a89607e  Evals/fixtures/foreign-sqlglot-8423/public/tests/gen_fixtures.py
3e60e402106039cd121968b44ace160cb05099c7faf3e616ddbd639a47cbb615  Evals/fixtures/foreign-sqlglot-8423/public/tests/helpers.py
18fa7ef08bdbed508e70e34eb765a05d1dd74e307389e3587969dd8e43d0c8c5  Evals/fixtures/foreign-sqlglot-8423/public/tests/leakcheck.py
087d586afb310a1212b4584f833854ce5ab88512f69116325373b80e9a9988b1  Evals/fixtures/foreign-sqlglot-8423/public/tests/sqlglot/__init__.py
5856d4a0684cbf921b9fbac24e00df3ed933eb4dac89284130cef1512dbd92bc  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_anonymize.py
9e8871c28dc510298259fe114a6fdac5a24b5e1c80f65d554b07b439c13ca3cb  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_build.py
d16d3f02bc635f57d284ef9e3cec350b5e7b1ca46f4122c921fc57eb239bbe3e  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_dialect_entry_points.py
01f9b3902611102a55891ee7729952447c4ac5ddbd53d03e1d53c4e8545828ea  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_dialect_imports.py
d50b1296ece59b178ac8c2248309a8cac626e809701e8dcdcd5fad2f7b0fa363  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_diff.py
3ecfde73f3c240c7c35ba13e3a6333bacc3844efeced7d9bafd6c87901f805cd  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_docs.py
f457b56bac83169305a904a66e5c0d485e5203f0fcb532b52a0ebb1082d95a70  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_errors.py
62dc55dd623c1d981a06ead3ecd921953e2302981c3a4b61c4ddddf9f51f208a  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_executor.py
a43523617b32527bb21d7a77c8672429a59b2b41d2ad9b4181344877788b51b1  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_expressions.py
9a4ae49ae2f4c5dd6eefbcf6b81ff334f4e9696136afa5d11dbfefb591e66f97  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_generator.py
6fa09609b900542bead95e09da56bb1c94361f1e1ebc91181df1642f385dc4ad  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_helper.py
51c681ba409ccbcf81b619977aefee53472fc7ce7ebe69c8f8d20b6f7cdf1159  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_integration_loader.py
78515f93f462c4e7e515d7de13fcedaee8ab800d966b2f5238a15497717e3053  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_jsonpath.py
30715c41c12176e9bfa1f221f333af3832d832e12652bd84c9415ff85ba23b04  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_lineage.py
fcd2c7e2917d1369ba7e4b733a8a4836f6b1570c65692fa99a8d4e9d7fa3ef6f  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_optimizer.py
10c1785b31f8106dece6ecbedee51d3724192aed8f7f7b66e4df14fe4cbfdbd2  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_parser.py
d213d9cdca0d65c289804ac7055364f7afeec6451fd05ef7cb2caf9da8e96b1f  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_schema.py
cfc0ab867d5d79ab7a0c60c5578f7f0a1ba6f6b6f95398f7b36291b0ff98ccd2  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_serde.py
43d50f3fc215884a20cd342bbfcf98861e66f546ba1a7646f8b2ddb5f1ab1174  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_time.py
445db987af900591b715b6cc14516810231903bf90549cb7dafe9fb5bd36df6d  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_tokens.py
b71d88de83874c5e5aa7c79e9d776b892765336db0d4dc227079613f7839a715  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_transforms.py
b398d65fdd71c70dd1f1d29bee037862f259910fdbf5cbefd174e15bf2d88db7  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_transpile.py
b2366d808c1b0368be23bed1f827aff6075c61544d2a301c0f95470c027c0ee9  Evals/fixtures/foreign-sqlglot-8423/public/tests/test_typing.py
```

