# Capability audit

Every capability in this repository, what it has been measured at, and **when it
switches itself on**.

The last column is the one that matters. A capability that only activates when a
human types its name is not part of the environment; it is a script that ships
with the environment.

---

## The finding this audit exists to state

**The half of the measured win that builds the oracle is the half nothing calls.**

The two positive families, 88.7 against 33.3 and 71.3 against 43.0 (release notes
0.6.2), came from a loop forcing predicates that `oracle_cli derive`
mined from the repository's own history. The forcing half runs by itself:
`awbp check` and the pre-submit gate re-run the frozen suite on every standard or
critical task (section A, rows 2 and 3, where the gate also carries the one envelope
measurement). The
predicate half does not: `oracle_plan` prints runnable `commit_miner` and
`oracle_cli derive` commands in its advice and stops, and nothing runs them.
Meanwhile the mode ladder, measured at
exactly zero, runs automatically on every single task.

The environment automates its null and one half of its win, and leaves the other
half to whoever reads the advice.

---

## Legend

**Measured** — was it run in a controlled comparison with a held-out oracle?
**Result** — positive, zero, or the honest label when neither applies.
**Activates** — what makes it run without anyone typing its name.

---

## A. Measured positive

| capability | measured | result | activates today | benchmark worth running |
|---|---|---|---|---|
| **`oracle_cli derive`** — turn a real prior repair into predicates | yes, 2 families | **+55.4** and **+28.3** points | **NEVER automatically** | no. Wire it instead. |
| **`verification_loop` + `harness_checks`** — run the checks, hand failures back, iterate | yes, same 2 families | the forcing half of the win | `awbp check`, and the gate | no |
| **`pre_submit_gate`** — fail-closed completion gate that re-runs the evidence | yes, one campaign | `silent_defect_rate` **0.00 vs 0.25** on medi-ny: the standard-loop arm (the lean verification loop release 0.4.0 promoted) 0.0 on 3 of 3 trials, bare vanilla 0.25 on 3 of 3, vanilla plus the loop 0.125, 0.0, 0.0 (the 0.125 trial was invalidated by the protected-files tripwire: status `graded-invalid-protected-violation` in `Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/loop-campaign-medi-ny-v4-lean.json`). Runs of 2026-07-16, before `oracle_cli` existed. The manifest files it under regression protection: it is evidence for that regime (a frozen suite re-executed against the agent's claim of done), not a measurement of today's `oracle_cli guards` | end of every task | no, by owner ruling (keep review, 2026-10-03: what is measured is not re-tested; the gate stays as a verification control); the envelope number rests on ONE campaign (medi-ny) and was not differentiated on vextrum-era-v3-gen4 (0.0 both arms) |

## A2. One trial per arm: exploratory, not a verdict

| capability | measured | result | activates today | benchmark worth running |
|---|---|---|---|---|
| **`host_rules`** — extract house conventions mechanically | 1 task, 1 axis, 1 trial per arm (manifest 0.6.4, 0.6.5) | the only mechanically measurable difference between two arms; promoted in 0.6.5 without a verdict | discovery only, in advice text | **YES** — one axis on one task is thin for a rank-3 claim |

## B. Measured at zero

| capability | measured | result | activates today | benchmark worth running |
|---|---|---|---|---|
| **`check_authoring` + `check_admission`** — agent writes its own checks; the vacuity gate admits a new-behaviour check only if it fails on the pre-change code through an assertion, and a regression guard only if it passes there | yes, 9 runs | **ZERO.** All nine scored 92, all failed the same dimension, `silent_defect_rate` 0.125 in every arm | `awbp author` / `admit`, opt-in | no. The cause is diagnosed: a clean-context author writes weaker observables than the held-out oracle. |
| **`notes_bank`** — prose lessons for models | yes | **ZERO.** Transfers style, not predicate strength | promoted as PROCESS memory only (manifest 0.6.0); read through `eg_notes_bank` | no |
| **mode ladder** (`adaptive_router` tiers) | yes | **ZERO** for correctness | **every task, automatically** | no |
| **`spec_synthesis`** — task description into predicates | yes, idea-tracker | **SATURATED.** Two builds scored near-identically while a human found four defects by eye | inside `prepare_context` | no |

## C. Wired, unmeasured

The `execution_strategy` row below carries two measurements of the strategies themselves. What is
unmeasured there is the declaration mechanism: no declared strategy has been correlated with an
outcome yet.

| capability | measured | result | activates today | benchmark worth running |
|---|---|---|---|---|
| **`execution_strategy`** — solo / reviewed / council / full | two measurements: one task, one trial per arm (release notes 0.6.4), and the execution-strategy benchmark, 4 arms × 3 trials on one design task (BENCHMARKS.md) | no winner: `reviewed` gave best format at **52% cost** and lost 3 of 4 figures; in the benchmark the proposal picked `reviewed`, the arm that won nothing | `awbp task` shows a proposal as advice, with its caveat and the irreversible floor (`council` and `full` never proposed), and records the strategy as undeclared until the agent runs `awbp task --strategy <solo\|reviewed\|council\|full> --reason "..."`; nothing is applied silently | **YES, highest priority.** The second half, a correctness family with a rank-4 oracle, is pre-registered and unrun. |
| **`resolve_capability_profile`** — profile to a model recommendation | no | — | inside `prepare_context` and `execution_strategy`; `eg_resolve_model`. Advice only: automatic switching stays off until a comparison shows it helps (`Models/README.md`); Claude slots name a family alias (haiku, sonnet, opus, fable); a provider version only while `Models/providers.json` is unexpired | as part of the above |
| **`commit_miner`** — rank the history's replay-worthy fixes | no controlled comparison; self-validated by surfacing the commit a fixture was hand-built from (the stable manifest notes, release 0.6.0) | not credited with the two wins: release notes 0.6.2 name `oracle_cli derive` | **NEVER automatically**; `oracle_plan`'s advice prints its runnable command when the history holds fix commits | no. Wire it with `oracle_cli derive` instead. |
| **`calibration_gate`** — refuse to grade until good and hollow separate | no A/B | earned by 5 instrument defects in one day | blocking, inside the gate | no. A refusal cannot lift a score; it can only stop a false one. |
| **`coverage_manifest`** — uncovered-first report, independence score | no A/B | reporting change, no correctness claim made | every gate run | no, same reason |
| **`necessity_probe`** — revert each hunk, demand a check notices | no | — | `awbp probe`, a step in every standard or critical task's Next list; the gate warns when the probe never ran, is stale, or found uncovered hunks, and does not fail for it | **YES, cheap.** Does it change what ships, or only what gets reported? |
| **`check_adversary`** — can a different implementation pass all the checks? | no | — | `awbp adversary`, opt-in | maybe, after the strategy benchmark |
| **`fact_ledger`** — every number carries the query that produced it | no A/B | promoted in 0.6.5; built after a client document carried four numbers no query had produced | named in advice text only | **YES** — pair it with a task whose output asserts numbers |
| **`instrument_hygiene`** — predicates must prove they can fire | no | built after a dead predicate had passed for its whole life | inside the gate: `pre_submit_gate` selftests frozen checks that carry both a `must_fire_on` (or `red_on`) example and a `pattern`, and fails on a dead one; `eg_predicate_selftest` | no |
| **`facts_store`** — facts consumed by tools; a separate store, owner-approved 2026-07-22, built because prose notes measured zero. It does not replace `notes_bank`, which stays promoted as PROCESS memory only | longitudinal metric built into the write path (rediscovery counter); not named in the Stable manifest | new | writer: the snapshot cap (`harness_checks.snapshot_baseline`); consumer: `awbp task` auto-applies; `awbp facts` | the store measures itself — every rediscovery is a session that paid twice |

## D. Never enabled

| capability | measured | result | activates today | benchmark worth running |
|---|---|---|---|---|
| **support council** — strong executor + reviewer + independent panel | the `council` strategy (a strong executor with a support council) has **never been run**; a cheap executor + reviewer + council arm, the shape `execution_strategy.py` calls `full`, ran once, in the execution-strategy benchmark (BENCHMARKS.md, 3 trials); the support council stays candidate-only, `council_enabled` false (manifest 0.6.3, 0.6.4) | external evidence: 17.2x error amplification, ~7x tokens; the `full` arm beat the reviewer arm and neither solo arm on that arm's strongest axis, at 3.5x solo cost | only an explicit `--strategy council` or `--strategy full`, after which `awbp support` writes the council briefs; never proposed automatically | **YES**, but only inside the strategy benchmark, and only on the task class where it could plausibly pay: high-ambiguity design work |

## E. Infrastructure, not a correctness mechanism

| capability | activates today | note |
|---|---|---|
| `project_detect` | `awbp init` | stack detection; now reports when your suite mutates your tree |
| task lifecycle (`awbp task`) | every `awbp task`; `awbp task --finish` | one task per working copy: `.agentic/task.lock`; a finished task (the pre-submit gate passed for it on a change that is not empty with no awbp activity after, or `--finish` ran) or an abandoned one (no awbp activity for `AWBP_TASK_IDLE_HOURS`, default 4) is archived into `.agentic/archive/`, keeping `project.json` and `facts.jsonl`; a LIVE task is never touched and a second concurrent agent is told to use a git worktree; `--archive-anyway` only after the user confirms the live task is theirs |
| `objective_compiler` | `prepare_context` | requirement ledger |
| `oracle_plan` | start of every task | the routing question |
| `mcp_server` | `python -B awbp/awbp.py mcp` | 36 read-only `eg_` tools (10 knowledge, 26 capability), both MCP eras, repository tools confined to allowed roots; started outside this checkout it lists 27 and keeps the 9 that read this checkout callable by name (`AWBP_MCP_ALL_TOOLS=1` lists all 36); `eg_status` gives the runnable harness command as `cli`; `eg_check_plan` answers with a menu of every card and `eg_get_cards` opens the ones that fit |
| `demo` | `python -B awbp/awbp.py demo` | the shop window |
| `claims_ledger` | `eg_claims_ledger`, on request (listed only inside this checkout) | research traceability |
| `process_metrics` | `eg_process_metrics`, on request | campaign instrumentation |
| `fixture_admission` | **nothing calls it** | benchmark fixture validity |
| `api_catalog` | `eg_api_catalog`, on request | FastAPI endpoint catalogue read from the mount table the service executes |
| `vault_hygiene` | `tools/vault-hygiene.ps1`; `eg_vault_hygiene`, on request (listed only inside this checkout) | knowledge-surface scan |

---

## What has to change, in order

**1. Wire the win.** `oracle_plan` reports `diff-derived` as available, prints the
runnable `commit_miner` and `oracle_cli derive` commands, and stops. It should
offer to build the instrument: mine the history, derive the predicates, admit
them red-on-before, freeze them into the suite. This
is not a new mechanism and needs no benchmark. It is the measured recipe, unrun.

**2. Make the strategy a declaration, never a silent default.** Done (owner
decision #42). `awbp task` shows a proposal from the task text and the oracle
plan as advice, with its caveat and the irreversible floor (irreversible or
outward-facing work, or risk high or critical, is never below `reviewed`), and
records the strategy as undeclared until the agent runs
`awbp task --strategy <solo|reviewed|council|full> --reason "..."`. Nothing is
applied silently, and `awbp support` refuses an undeclared strategy. The
declaration and its reason are kept so the choice can later be correlated with
the outcome. Correlation needs the benchmark in step 3.

**3. Benchmark the strategies.** The one open question with real money attached:
when does a cheap executor plus a strong reviewer beat a uniformly expensive one?
Two measurements exist: one task with one trial per arm (release notes
0.6.4), and the first half of the execution-strategy benchmark,
4 arms × 3 trials on one design task, where the proposal picked the arm that won
nothing (BENCHMARKS.md). The second half, a correctness family with a rank-4
oracle, is pre-registered and unrun.

**4. Wire `instrument_hygiene` into the gate.** Done for checks that carry both a
`must_fire_on` (or `red_on`) example and a `pattern`: `pre_submit_gate` selftests
them and fails on a predicate that cannot go red. A check missing either is
skipped without a message. Only when no frozen check carries both does the gate
report it, as `no-examples` in its `instrument_hygiene` field, and it does not
fail. It was built after a predicate had reported PASS for its entire life.

**5. Retire or re-home the dead weight.** `notes_bank` is not dead weight and is
not retired: it stays promoted as PROCESS memory only (manifest 0.6.0), and its
only caller is the MCP tool `eg_notes_bank`.
`claims_ledger`, `process_metrics` and `fixture_admission` are
research infrastructure sitting in the tool directory. They should be labelled as
such or moved.
