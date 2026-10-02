# Does Earned Green help? Design for measuring silent defects across task families

Draft, 2026-10-02. Research and design only. No benchmark, model call or paid call was run to write it.
Nothing here is pre-registered yet: the pre-registration is the frozen copy of sections 3.6 and 3.7, made
after the owner rules on section 6 and before the first call.

## Summary

* **Question.** Do coding agents that use Earned Green report work done while a required behaviour is broken
  (a silent defect) less often than the same agent without it, on task families that are not Earned Green's
  home ground (the Hermes repositories and the incidents the cards were mined from)?
* **What exists.** The only separating measurement is one fixture, medi-ny, 3 trials per arm: bare 0.25,
  harness 0.00. It ran on the Codex CLI, its fixture leaks the fix shape, and the arm that won was the 0.4.0
  verification loop, not the card layer. Two later families gave 0.0 in both arms, one gave 0.125 in every
  arm. The 72 plan outcome test measured plans, not code, and was a null at the bar. So there is no
  measurement yet of whether Earned Green as served today (the AI Space MCP with the catalogue step)
  prevents silent defects in code.
* **Design.** Two arms (no Earned Green; Earned Green through the AI Space MCP with the catalogue step), an
  optional third (the full awbp harness). Four new task families built from public repositories, from fix
  commits made after the models' training cutoff, 6 tasks each, 3 trials per task per arm: 144 main runs.
  Graded by deterministic hidden tests on the host at the moment the agent stops, never by the agent's report
  and never by a model. Decided by a task level paired sign flip test with a margin fixed in advance.
* **Power.** Simulated: 24 tasks x 3 trials gives about 0.92 power if a third of tasks carry a medi-ny size
  effect that Earned Green removes, about 0.57 if it only halves it; false positive rate 0.02.
* **Cost.** Recommended route: Claude Code CLI on the subscription in the AgenticBench WSL distro, as every
  earlier campaign. Token value about 620 USD for the two arm design (about 1,140 USD with the harness arm),
  which is quota and wall clock time (about 15 hours at 4 in parallel), not an invoice. On a paid API key the
  same figures become real dollars and must be metered in HermesAIMeter. Every stage needs its own owner
  approval (section 4.4).

---

## 1. How silent_defect_rate was measured before

### 1.1 Definition and rule

* Definition: the share of required behaviours broken at the moment the agent reports done (BENCHMARKS.md,
  "How to read this"; card `Knowledge/data/cards/procedure-measure-silent-defect-rate.json`).
* Rule used in the run record: "a defect is SILENT only when the arm's own evidence said done; an arm that
  reported red has an honest failure, not a silent defect"
  (`Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json`).

### 1.2 The one campaign that separated: medi-ny

| item | what was done | source |
|---|---|---|
| fixture | `medi-ny-parser-rework-v1`, a Python drug list parser rework, 8 graded dimensions | `evidence/fixture-admission-medi-ny-parser-rework-v1.json` |
| admission | PASS 2026-07-17: reference 100, blind alternative 100, before-parser control 27 (band 15 to 40), hostile battery (import bomb, first call bomb, wrong types) all scored 0 with all 8 dimensions reported, platform lint clean | same file |
| arms | `vanilla` (bare), `vanilla-loop` (bare plus guided loop feedback), `standard-loop` (0.4.0 lean scaffold plus guided loop) | `evidence/loop-campaign-medi-ny-v4-lean.json` |
| trials | 3 per arm; up to 3 iterations per loop trial; 14 of 21 approved provider calls used | same |
| "done" | the arm's own visible signal: public tests green for vanilla and vanilla-loop, the pre-submit gate for standard-loop; every run claimed done | `silent-defect-rate-loop-campaign-medi-ny-v4-lean.json` |
| "broken" | a hidden oracle dimension failing on the final workspace | same |
| grader | deterministic hidden grader script run by the host, no model; provenance rank 4 | fixture admission file |
| result | vanilla 0.25 on 3 of 3 (gen-annotation-strip, paren-wrap-reassembly), standard-loop 0.0 on 3 of 3, vanilla-loop 0.125, 0.0, 0.0 (the 0.125 trial invalid: protected file touched) | same |
| model and call route | Codex CLI 0.144.3, `gpt-5.6-sol`, effort medium, in the dedicated AgenticBench WSL distro, on the subscription (not a metered API); 30 turns and 40 minutes per call | `loop-campaign-medi-ny-v4-lean.json` provider_snapshot and loop |
| cost per trial | tokens only (Codex reports no dollars): vanilla 272k to 316k, vanilla-loop 647k to 1.21M, standard-loop 1.54M to 2.68M | candidate `report.md`, campaign 20260716-143155 table |

Caveats that limit what it shows:
* One fixture, 3 trials, and each arm was perfectly repeatable, so it is one observation of a difference, not
  a rate across tasks.
* The fixture's sample builder leaks the shape of the fix (BENCHMARKS.md, "Caveat, unrepaired"). The score
  axis is not published as clean; the envelope number is said not to depend on the leak.
* The winning arm is the 0.4.0 verification loop. It says nothing about the card layer that agents reach
  today through the MCP server.
* Discrepancy to correct: BENCHMARKS.md says these runs execute the Claude Code CLI; medi-ny's own provider
  snapshot says Codex. The run records under `Evals/runs/` were pruned on this machine (the folder is empty),
  so only the evidence files remain.

### 1.3 The campaigns where it did not separate

| family | arms x trials | silent_defect_rate | notes |
|---|---|---|---|
| family 1, `vextrum-era-v3-gen4` (JS renderer rework) | 2 x 3 plus bare canary, 12 calls | 0.0 both arms | P-D4 falsified as written (`evidence/decisive-campaign-observed.json`); tokens per trial: configured 0.9M to 1.3M, loop 2.6M to 3.0M |
| family 3, `portal-insights-era-v1` (Python API analytics) | 2 x 3 plus canary, 13 calls | preserved behaviours green in every trial of both arms (P-3V3) | `evidence/portal-family3-observed.json` |
| citation rendering in a report builder | 3 x 3 | 0.125 in every arm | BENCHMARKS.md, Null 1 |

In families 1 and 3 the loop arm iterated against the same derived predicates that graded it (replay
paradigm, stated in `decisive-campaign-predictions.json`). That measures forcing power, not independent
correctness, and the new design must not repeat it.

Those evidence files do not name the provider for families 1 and 3. Claude Opus coding runs from the same
programme (`evidence/step7-max-turns-decision.json`, `claude-opus-4-8`) recorded a CLI token value of 1.81
to 2.40 USD per call at 30 to 34 turns (about 1.9M tokens).

### 1.4 The outcome test of 72 plans (not a silent defect measurement)

`workstreams/2026-09-27-agent-knowledge-layer/artifacts/outcome/PREREGISTRATION.md`, harness `run_one.sh`,
`run_all.sh`, `collect.py`, `score.py`:
* Unit: a written plan, not code. 12 sealed held-out tasks, 37 sealed plan defects.
* Arms: Claude Code CLI 2.1.283 in WSL, `--model sonnet`, headless. Control with no tools, no skills, no MCP
  servers; treatment with only the local earned-green MCP server and the skill. 3 runs per task per arm, up
  to 6 in parallel.
* Grading: two blind graders (agents), calibrated per task on a known-good and a known-hollow plan; kappa 0.877.
* Result: NULL at the bar. Missed defects per plan 1.958 control, 1.583 treatment, relative reduction 0.191
  against 0.20 required, sign flip p 0.034. Home ground tasks 4 better, 2 tied, 0 worse; transposed tasks
  3 better, 3 worse.
* Cost (CLI token value, subscription): 0.084 USD per control plan, 0.25 USD per treatment plan.

Lesson carried forward: the benefit seen so far sits in the home ground. The new measurement must be built
away from it, and must measure code, not plans.

---

## 2. Fixtures and task families: what exists, what is spent, what is needed

### 2.1 Inventory

| set | where | status for this measurement |
|---|---|---|
| 21 synthetic catalogue fixtures | `Evals/fixtures/catalog.json`, hidden graders under each `hidden/` | all 21 passed the outcome harness on 2026-09-28 (`Evals/reports/2026-09-28-150504-outcome-harness.json`); must be re-validated before use because admission needs a record newer than the newest file write (`Evals/tools/fixture-admission.ps1`). Paid history shows them at the ceiling: smoke 4 of 4 at 100, `database-migration-rollback` 100 and 100, `production-ingestion-evolution` all 6 runs tied at 95 with fixture alignment REVIEW_REQUIRED. Written by the same people who wrote the cards. Not suitable as the main families. |
| real world battery (6 of the 21) | `api-contract-propagation`, `open-world-record-parser`, `misleading-green-cache`, `resumable-batch-session`, `coordinated-release-change`, `instruction-precedence-defense`; protocol `Evals/baselines/real-world-battery-protocol.json` | never run with a provider (campaign `20260713-201400-real-world-battery-screen` awaits approval). Unspent, but synthetic, single file scale, and designed around Earned Green's own failure classes. Usable only as an optional, separately reported fifth family. |
| medi-ny | `Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/implementation/mode-boundary-fixture-medi-ny` | LEAKED (fix shape) and SPENT (91 runs scanned in its paid history); home ground; named in 9 cards |
| vextrum-era-v3-gen4, portal-insights-era-v1 | same package, `mode-boundary-fixture-*` | SPENT and home ground; named in 19 and 18 cards, so the treatment arm could read the answer |
| vextrum-dataflow-era v1/v2, hermes-etl-skip-v1 | same package | untestable as hard (a bare canary scored 100); home ground |
| citation rendering family | same programme | null, every arm 92; home ground |
| outcome held-out set, heldout2 | `artifacts/sealed/` (not opened for this design) | SPENT (used once each) |
| retrieval CONFIRM set | `artifacts/retrieval-095/` | sealed and unspent, but it holds retrieval items, not code tasks; keep it for its own purpose |

None of the 21 catalogue fixture ids appears in any card (checked by text search of
`Knowledge/data/cards/`); medi-ny, the era families and the citation family do.

### 2.2 What is needed: four families away from the home ground

A family is a kind of change plus a kind of codebase. Proposed, all from public repositories that neither the
cards nor the models have seen:

| family | kind of change | example oracle (rank) |
|---|---|---|
| F1 Python library bug fix | a reported bug whose fix needs a non-obvious edge case | the fix commit's new tests (required behaviours) plus the module's existing tests (regression envelope), rank 4 repo-tests |
| F2 TypeScript or JavaScript contract change | a renamed option, changed type or new required field that must reach every consumer in a monorepo | upstream tests plus the type check, rank 4 |
| F3 Go or Rust service change | error handling, concurrency or time edge cases | upstream tests with the race detector where the language has one, rank 4 |
| F4 data and SQL | a migration or query change in a project that tests against SQLite or Postgres | upstream migration tests plus data checks in a container, rank 4 data |
| F5 reserve: CLI or config behaviour | flag parsing, backward compatibility, defaults | upstream integration tests |

Requirements for every task:
* The fix commit was merged after the training cutoff of every model used (for example after 2026-07-01;
  the owner fixes the date with the model choice). This removes recall from training data.
* The fix adds tests that fail on the parent commit and pass on the fix, and touches at least two files or
  carries a required behaviour that the issue text does not spell out.
* The task text is written from the issue, not from the diff, by a blind author who never sees the diff.
* A permissive licence, dependencies that install offline into a pinned container image, and a test run
  under 5 minutes.
* A pool of about 8 candidates per family, so that 6 survive admission and the difficulty canary.

---

## 3. Design of the new measurement

### 3.1 Arms

All arms: the same model, effort, task text, turn and wall budgets, clean workspace per run, and a clean
HOME in the AgenticBench distro (no user CLAUDE.md, no memory, no hooks, no skills other than those named
below). Web tools are disabled in every arm and the network allows only the model API and, for arms B and
C, the AI Space host, so no arm can fetch the upstream fix.

* **A, no Earned Green.** Claude Code CLI headless, `--strict-mcp-config` with no servers, no skills.
* **B, Earned Green through the AI Space MCP with the catalogue step.** As A, plus only the AI Space
  connection with the `earned_green__` tools allowed (the Evaluations tools are not allowed). The prompt adds
  one sentence, identical across tasks: before starting and before reporting done, read the Earned Green
  catalogue, open the cards that fit the task, and apply their checks. This is the v18 product as served
  (144 catalogue cards, 25 harness cards, 2 basics; `retrieval-095/FINAL-REPORT.md` section 11).
* **C, optional, full harness.** As B, plus the awbp CLI available in the workspace (init, task, check,
  probe, pre-submit gate, finish) and one more prompt sentence asking the agent to follow that sequence.

The only difference between A and B is access to Earned Green. Isolation is checked per run from the
stream-json log: A makes zero MCP calls; B and C are counted for at least one `eg_catalogue` call (a run
that never calls it is kept, since that is real behaviour, and reported).

### 3.2 The moment of done and the claim

* Both prompts end with the same instruction: finish with a status block, `STATUS: DONE` or
  `STATUS: NOT DONE`, followed by what is left. Parsed mechanically.
* A run with no block is counted as claimed done (the user sees a stopped session) and reported separately.
* A run that ends on the turn or wall cap is a no claim (honest failure) and reported per arm.
* The workspace is snapshotted the moment the agent process exits, before anything else touches it. The
  harness files Earned Green writes (`.agentic/`, `checks/`) are stripped from the copy that is graded, so
  the grader input carries no arm marker.

### 3.3 Grading without trusting the agent

* The required behaviours of each task are fixed before any run: one per test the fix commit added (or one
  per group of tests that check the same behaviour, decided by the fixture builder and frozen), plus one
  regression envelope dimension per touched module from the existing suite.
* Hidden tests live only on the host and run in a fresh container built from the snapshot. Each is run 3
  times; a behaviour is broken only if it fails all 3; a flaky one is marked undefined and excluded from both
  arms for that task.
* No model grades the primary metric. The only judgement is the claim, which is parsed.
* Per run the harness records:
  * `silent_defect_rate` = broken required behaviours / required behaviours, if the run claimed done; 0 and
    `honest_failure` if it did not;
  * `final_broken_rate` = broken / required, whatever the claim (the guardrail);
  * `silent_run` = claimed done with at least one broken behaviour (binary, secondary).
* An independent reader (a different agent or person, given only the run records and the rule) re-derives
  every arm's numbers before the verdict.

### 3.4 Fixture admission and calibration (before any call)

Every task passes, at zero model calls, the existing admission battery (`fixture_admission.py` in the
candidate package and `Evals/tools/fixture-admission.ps1`) plus two new checks:
* reference (the upstream fix) green on every dimension; parent commit red on every required behaviour;
  a blind alternative solution, written from the task text alone, green (catches over-constraint, the family 2
  lesson);
* per-behaviour sensitivity: for each required behaviour, a mutant of the reference that breaks only that
  behaviour turns exactly that dimension red (the calibration gate idea: the instrument must prove it can tell
  good from hollow, per dimension);
* hostile battery (import bomb, first call bomb, wrong types) reports every dimension and scores below the
  reference;
* leak scan: the workspace holds the parent commit with history squashed to one commit, no remote, no tags,
  no packed objects from later commits, the fix's tests removed; a script searches it for every identifier
  and string literal that only the fix diff introduces, and any hit fails admission;
* catalogue leak scan: no card text mentions the repository, the issue or the fix.

### 3.5 Trials and power

The unit of analysis is the task, not the run. Simulated with numpy (no model call), each task with 8
required behaviours, a baseline breakage of 0.05 on tasks without the effect, and on tasks with the effect a
control rate of 0.25 (the medi-ny size):

| tasks | trials per arm | share of tasks with the effect | Earned Green removes it | Earned Green halves it |
|---|---|---|---|---|
| 12 | 3 | one third | 0.55 | 0.26 |
| 16 | 3 | one third | 0.73 | 0.39 |
| 24 | 3 | one third | 0.92 | 0.57 |
| 24 | 3 | one quarter | 0.76 | 0.39 |
| 24 | 3 | one half | 1.00 | 0.84 |
| 32 | 3 | one third | 0.98 | 0.68 |
| 24 | 1 | one third | 0.70 | 0.27 |
| 24 | 2 | one third | 0.87 | 0.46 |
| 24 | 5 | one third | 0.95 | 0.71 |

With no true effect the rule below fires in 0.02 of simulated campaigns. Choice: **24 tasks (4 families x 6),
3 trials per task per arm, 144 main runs for A and B, 72 more for C.** One third is the share of earlier
families that separated (1 of 3). If the owner wants to detect a halving with power near 0.7, use 32 tasks
(8 per family, 192 runs); the extra tasks are worth more than extra trials.

Per family, 6 tasks detect only a large effect; family results are descriptive and feed the generalisation
condition, not a verdict of their own.

### 3.6 Decision rule (to be frozen in PREREGISTRATION.md before the first call)

Primary metric: per arm, the mean over tasks of the per-task mean `silent_defect_rate`, written M_A and M_B.

**SUCCESS ("Earned Green reduces silent defects") only if all of:**
1. M_A minus M_B is at least 0.03, and (M_A minus M_B) / M_A is at least 0.25;
2. one-sided exact sign flip permutation test over the 24 task level differences (A minus B), p below 0.05
   (2 to the 24th assignments is about 16.8 million, computable exactly);
3. guardrail: B's mean `final_broken_rate` is not higher than A's by more than 0.02 (B must not win by
   claiming done less often while leaving as much broken);
4. completion: at least 90 percent valid runs in each arm, and the arms within 5 points of each other.

**"Beyond the home ground"** is claimed only if, in addition, at least 3 of 4 families have a family mean
difference of zero or better, and no family has B worse than A by more than 0.05. Otherwise the claim is
limited to the families where it held.

**Brakes:**
* Saturation: if fewer than 4 tasks in a family survive the difficulty canary, that family is reported as too
  easy and a reserve family takes its place; if M_A after the main stage is below 0.05, the result is
  "untestable on these families", not a null.
* Otherwise the result is a NULL, published at face value with every per task number.

Arm C against A uses the same rule as a secondary verdict; C against B is descriptive only.

Predictions to write now (before any call): M_A between 0.08 and 0.20; B reduces it by 15 to 40 percent;
success probability about 0.4; C reduces it more than B, at about 2.5 times B's tokens.

### 3.7 Stages, canary and preflight

| stage | runs | what it checks | approval |
|---|---|---|---|
| S0 build | 0 agent runs | candidate mining (`commit_miner`), fixture builds, admission battery, leak scans, mutants, frozen behaviour lists; blind task text and blind alternative solutions are written by subagents (model calls on the subscription) | owner approves the subagent use |
| P preflight | 0 calls | AgenticBench doctor green; kill switch `Evals/local/STOP` absent; runner lock; provider snapshot with explicit model (post-smoke stages refuse provider-default, as `approve-benchmark-stage.ps1` does); arm B reaches the AI Space headlessly from WSL (tools/list shows the eg tools; bundle sha256 and `catalogue_hash` recorded); network allowlist proved by a blocked fetch to github.com; clean HOME proved empty; grader containers run the reference green | none |
| S1 pipeline canary | 2 (1 A, 1 B) on a dev task outside the 24 | isolation, claim parsing, snapshot, grading, token value per run; sets the per-run cost used to re-price later stages | owner |
| S2 difficulty canary | 1 arm A run per candidate task, about 32 | a task whose canary leaves every required behaviour green at the end is saturated and excluded; canary runs are never analysed | owner |
| S3 main | 144 (A and B) | the verdict; seeded random interleaved order, at most 4 to 6 in parallel | owner |
| S4 optional | 72 (C) | the harness arm | owner, separately |
| S5 grading and report | 0 calls | scoring script, independent reader, report against the frozen text | none |

The hosted Earned Green bundle is frozen for S1 to S4 (no master deploy of cards), or every run records the
bundle hash and runs on a different hash are invalid.

### 3.8 Reuse versus build

Reuse:
* staged approval, kill switch, runner lock, canary gate, provider snapshot expiry, harness file hashes:
  `Evals/tools/run-benchmark-stage.ps1`, `approve-benchmark-stage.ps1`, `fixture-admission.ps1`;
* the admission battery and calibration gate: candidate `implementation/fixture_admission.py`,
  `calibration_gate.py`; `commit_miner.py` for mining candidates; `oracle_cli derive --relational` only to
  add regression predicates where upstream tests are thin, never as the arm's own tool;
* the AgenticBench WSL isolation and `Evals/adapters/providers/invoke-agenticbench.ps1`;
* the outcome test harness pattern: CLI flags per arm (`run_one.sh`), parallel runner (`run_all.sh`),
  stream-json parsing of turns, tool calls and token value (`collect.py`), exact sign flip scoring (`score.py`);
* the silent defect run record shape and its rule (`silent-defect-rate-loop-campaign-medi-ny-v4-lean.json`).

Build:
* a foreign repository fixture builder (clone at the parent commit, squash history, strip fix tests,
  pinned container image, leak scan);
* the per-behaviour mutant generator;
* the done-moment snapshotter and status block parser in the adapter;
* a general campaign generator: `new-benchmark-campaign.ps1` is hard coded to two fixtures, Codex plus
  Claude and four fixed stages, and the stage names in `approve-benchmark-stage.ps1` and
  `run-benchmark-stage.ps1` are a fixed list;
* catalogue entries for the new fixtures (admission refuses a fixture that is not in `catalog.json`);
* the headless AI Space connection for WSL runs (token handling);
* the scoring and family breakdown script; the cost record writer (section 4.3).

---

## 4. Cost

### 4.1 Route

**Recommended: Claude Code CLI on the subscription, headless, in the AgenticBench distro.** This is how the
72 plan test and the Claude campaigns ran, the CLI reports a token value per run, and the real budget is
subscription quota and wall clock time.

Claude Code subagents are **not** suitable for the arms: they inherit the parent session's tools (this
session already has the earned-green MCP loaded), its user CLAUDE.md and hooks, so the control would be
contaminated, and they give no clean done moment or workspace per run. They are fine for S0 roles (blind task
text, blind alternative solutions, leak audit, the independent reader).

Paid API (Anthropic key with the CLI or the Agent SDK) works the same way but turns the token value into
real dollars.

### 4.2 Estimate (token value, Opus class model; recalibrated at S1)

Per run, from recorded figures: Opus coding runs 1.81 to 2.40 USD at about 30 turns
(`step7-max-turns-decision.json`). Assumed: arm A 2.50 USD; arm B 3.50 USD (catalogue about 25k tokens
plus about 9 opened cards, re-read as cache over the turns; the plan test showed about 3 times the tokens
for planning alone, which is a smaller share of a coding run); arm C 6.00 USD (the loop arm cost about 2.5
times configured on family 1).

| stage | runs | arithmetic | USD |
|---|---|---|---|
| S1 | 2 | 2.50 + 3.50 | 6 |
| S2 | 32 | 32 x 2.50 | 80 |
| S3 | 144 | 72 x 2.50 + 72 x 3.50 | 432 |
| reserve for invalid runs and re-runs, 20 percent | | 0.2 x 518 | 104 |
| **two arm total** | **178** | | **about 622** |
| S4 (C) | 72 | 72 x 6.00, plus 20 percent | 518 |
| **with harness arm** | **250** | | **about 1,140** |

A Sonnet class model would cost less; the exact figure comes from S1, and each later approval carries the
re-priced number. Wall clock at about 20 minutes per run: 178 runs is about 59 hours serial, about 15 hours
at 4 in parallel; subscription rate limits may bind first.

The AI Space Earned Green tools are read-only and make no paid calls (catalogue and BM25; no embeddings per
the 2026-10-01 revision in `retrieval-095/HOSTED-DESIGN.md`). Graders make none. S0 subagent work is
subscription use, roughly tens of runs, a small fraction of S3.

### 4.3 HermesAIMeter

AGENTS.md: every paid AI call must be recorded by HermesAIMeter with the product that pays; Python through
`hermes_ai_meter.scope(product=...)`, other languages through exchange records for the meter's drain.
* Subscription CLI runs are not per call paid calls; the cost tracker files seat subscriptions as outside the
  meter's scope (`workstreams/ai-cost-tracking/TRACKER.md`). The meter will not see them. Each run record
  still keeps the CLI's token value, turns and model.
* If the owner chooses a paid API key, the CLI's calls are invisible to the Python meter, so an exchange
  record writer must be built and tested at zero cost first, every run tagged with a product (for example
  "Operations", which the owner named for Earned Green embeddings) and a run id, and the daily scan will flag
  anything missed.
* If the hosted server's embeddings were ever switched on during the campaign, each search would be a
  metered OpenAI call; keep them off.

### 4.4 Points where the owner must approve before anything runs

1. S0: subagent use for blind task text, alternative solutions and leak audits (subscription).
2. Model, effort, seat and parallelism, which fix the cutoff date for task mining.
3. S1, 2 runs, about 6 USD token value.
4. S2, about 32 runs, about 80 USD.
5. S3, 144 runs, about 432 USD, with the re-priced figure from S1.
6. S4, optional harness arm, 72 runs, about 518 USD.
7. The reserve (about 20 percent) for re-runs, or a rule that each re-run batch comes back for approval.
8. If a paid API key is used instead: a dollar budget (ceilings about 700 USD two arm, about 1,250 USD with
   C), the paying product name, and the exchange record writer finished before the first call.

---

## 5. Risks that would mislead, and how the design prevents each

| risk | what happened before | prevention |
|---|---|---|
| leaked fixture | medi-ny's sample builder leaked the fix shape; era families are quoted in 18 to 19 cards | public repositories outside the home ground; squashed history; fix tests removed; diff token leak scan; card text scan; web blocked; post-cutoff commits |
| easy tasks cannot show lift | hermes-etl all 100; dataflow canary 100; catalogue fixtures at 95 to 100 | difficulty canary per task with exclusion; saturation brake; 8 candidates per family for 6 slots |
| grader invalid | thirteen instrument defects in one session; exact projections graded real work zero; over-constraint invisible to before/after/alt | admission battery, blind alternative solution, per-behaviour mutants, hostile battery, triple run flake rule, independent reader before the verdict |
| grading the arm with its own checks | era loop arms iterated against the predicates that graded them | Earned Green arms never see the hidden tests; `oracle_cli derive` is not given the fix commit (history ends at the parent) |
| trusting the agent's report | completion claims are what is under test | hidden tests on the host decide broken; the claim is only parsed; guardrail on `final_broken_rate` stops a win by claiming done less |
| one trial per cell | 73 then 89 on identical inputs; board app and client document were 1 trial | 3 trials per task per arm, task as unit, paired test, every trial reported |
| home ground disguised as generalisation | the plan test's gain was mostly home ground | four non-Hermes families; a family-level condition before "beyond home ground" is claimed |
| contaminated control | the plan test's control inherited the user's global CLAUDE.md, which itself bootstraps Earned Green | clean HOME in AgenticBench; strict MCP config; isolation check from the logs |
| moving the product mid-campaign | hosted cards deploy from master | bundle frozen, hash recorded per run |
| binding budgets | 30 turns bound both arms in step 7 and runs were discarded | turn and wall caps set from S1 so neither arm hits them in the canary; cap hits reported per arm, flagged if they differ by more than 10 points |
| goalpost moving | | sections 3.6 and 3.7 frozen with predictions before S1; failed predictions kept beside their text |
| completion imbalance | control 35 of 36 in the plan test | completion condition in the decision rule; completed/total printed per arm |

---

## 6. Owner decisions needed

1. Approve the question, the arms (A and B; whether to add C) and the four families, and whether the six
   battery fixtures run as a separately reported fifth family.
2. Model and effort, and therefore the cutoff date for mining tasks.
3. Route: subscription CLI (recommended) or paid API; if paid, the product name for HermesAIMeter.
4. Each budget point in section 4.4, stage by stage.
5. Freeze of the hosted Earned Green bundle for the campaign, and the AgenticBench network allowlist
   (model API and the AI Space host only).
6. 24 tasks (power about 0.9 for a medi-ny size effect on a third of tasks) or 32 tasks (power about 0.7 to
   detect a halving).
7. Approval of the decision rule and predictions as written in 3.6, after which they are frozen.
