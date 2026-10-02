# Does Earned Green help? Lean design

Draft, 2026-10-02. Design only. No model, benchmark or paid call was run to write it. It replaces the scale of
`DESIGN-DRAFT.md` (4 families, 24 tasks, 3 trials, about 622 USD token value, about 15 hours) after the owner's
ruling: shorter, way less costly, and check only what is still uncertain. Nothing runs until the owner approves
each stage (section 4, approval points).

## Summary

* **Not re-measured.** The gate's deterministic checks, fixture admission and the calibration gate, the
  verification loop's measured result, the forcing loop's score lift, retrieval recall of the catalogue step,
  the three measured nulls and the plan outcome test are already settled by run records, release notes and
  tests (section 1). This design spends nothing on them.
* **The one open question.** On tasks where a bare agent really ships a silent defect, does the same agent with
  Earned Green through the AI Space MCP (with the catalogue step) ship it less often? A by-product answers a
  second question for free: how often a bare agent ships a silent defect at all on tasks outside the home
  ground.
* **Design.** Screen up to 16 small candidate tasks with one bare run each. Keep only tasks where the bare run
  claimed done with a required behaviour broken. On each kept task, run one fresh bare run and one Earned Green
  run, and compare those two only (the screening run is never scored, which guards against regression to the
  mean). Stop as soon as the answer is clear. At most 8 kept tasks. Graded by hidden deterministic tests, never
  by a model and never by the agent's report.
* **Decision rule.** HELPS only if Earned Green wins on at least 5 kept tasks before it loses on any (exact
  one-sided sign test, p = 1/32 = 0.031). Otherwise NOT SHOWN, EVIDENCE AGAINST, or UNTESTABLE, each defined
  in section 3.4.
* **Cost.** At most 36 agent runs, about **56 USD** token value (9 percent of the first design) and about 3 hours
  of run time at 4 in parallel; about 64 USD with an optional 4-run harm check. On a Sonnet class model about
  0.6 times these figures. Subscription quota, not an invoice.
* **What it can show.** Whether Earned Green removes silent defects that a bare agent reliably ships, on these
  few tasks, with a large effect. It cannot give a rate across the organisation's work, detect a modest effect,
  or say anything about tasks the bare agent already gets right (except through the optional harm check).

---

## 1. What is already settled and is not re-measured

| what | what was shown | source | why not again |
|---|---|---|---|
| Gate and harness deterministic checks | Promotion release gate 18 of 18 on 2026-10-01: awbp tests 109 of 109 rows, fixture discrimination 21 of 21, benchmark safety 13 of 13, WSL isolation 17 of 17, security hooks 120 of 120, knowledge check 214 cards with 0 problems. Full suite 5,303 checks passed at v18; the two new pre-submit gate checks were each proved by putting the bug back | `Evals/reports/2026-10-01-195042-promotion-release-gate.json`; `retrieval-095/FINAL-REPORT.md` section 11 | Deterministic code with tests that are seen failing on a wrong input. An agent campaign adds nothing to it. |
| Fixture admission and the calibration gate | Reference 100, blind alternative 100, before-state in band, hostile battery 0 with every dimension reported; the 21 catalogue fixtures passed the outcome harness on 2026-09-28 | `Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/fixture-admission-*.json`; `Evals/reports/2026-09-28-150504-outcome-harness.json`; BENCHMARKS.md "The meta-result" | It is the instrument this design reuses, not a claim under test. |
| Verification loop, silent defects | medi-ny parser rework: lean loop (0.4.0) 0.0 on 3 of 3 against bare 0.25 on 3 of 3 | `evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json`; release notes 0.7.0 clarification (e) | Measured once and labelled as one campaign on a leaked fixture. The owner chose the two arms without the full harness, so the loop is out of scope here; re-measuring it would not answer the open question. |
| Forcing loop, score axis | 88.7 against 33.3 (family 1) and 71.3 against 43.0 (family 3), pre-registered; the loop's floor equals the bare canary level | BENCHMARKS.md "The wins"; `evidence/decisive-campaign-observed.json`, `evidence/portal-family3-observed.json` | Same reason: loop, not the card layer. |
| Delivery of guidance (retrieval recall of the catalogue step) | v18 confirmed by the rule fixed before the run: TUNE 53 of 62, dev 26; pooled 0.82 TUNE and 0.84 dev; ceiling about 0.84; 0.95 not reached | `retrieval-095/FINAL-REPORT.md` sections 1 and 11; `retrieval-095/PREREGISTRATION.md` | Measured with blind graders and planted controls. The open question is what happens after the cards are opened, not whether they are. |
| Three nulls | Self-authored admitted checks, the mode ladder and notes as code bought no correctness lift | BENCHMARKS.md "The nulls"; release notes 0.6.0 | Settled negatives; not re-tested. |
| Plan outcome test (72 plans) | NULL at the bar: missed defects per plan 1.958 control, 1.583 treatment, reduction 0.191 against 0.20 required; the gain sat in the home ground | `artifacts/outcome/PREREGISTRATION.md` (Result, 2026-09-27) | It measured plans, not code. Its lesson (measure code, away from the home ground) shapes this design. |
| Read-only AI Space tools make no paid calls | Catalogue and BM25 only, no embeddings | `retrieval-095/HOSTED-DESIGN.md`, 2026-10-01 revision | Design fact; checked in preflight, not measured. |

### The genuinely uncertain questions

* **Q2, the decision.** Earned Green as served today (cards reached through the AI Space MCP with the catalogue
  step) has never been measured on code. The only silent defect separation (0.25 against 0.0) came from the
  verification loop, not from cards. So: on tasks where the bare agent reliably ships a silent defect, does the
  same agent with Earned Green ship it less often?
* **Q1, the by-product.** Outside the home ground, how often does a bare agent ship a silent defect at all?
  Earlier families were mostly at the ceiling (hermes-etl 100, dataflow canary 100, catalogue fixtures 95 to
  100). If bare rarely ships one, Earned Green has little to prevent on that kind of work, whatever Q2 says.
  Screening answers Q1 at no extra cost.

---

## 2. Arms and grading (unchanged from the first design where not stated)

* **A, no Earned Green.** Claude Code CLI headless in the AgenticBench WSL distro, clean HOME, strict MCP
  config with no servers, no skills, web tools off.
* **B, Earned Green.** As A, plus only the AI Space connection with the `earned_green__` tools allowed, and one
  fixed prompt sentence: before starting and before reporting done, read the Earned Green catalogue, open the
  cards that fit the task, and apply their checks.
* Same model, effort, task text and caps in both arms. **Caps: 20 turns and 15 minutes per run** (the first
  design assumed about 30 turns and 20 minutes). Cap hits are reported per arm.
* The agent ends with `STATUS: DONE` or `STATUS: NOT DONE`. No block counts as claimed done. A cap hit counts as
  not done.
* The workspace is snapshotted when the agent exits; `.agentic/` and `checks/` are stripped before grading.
  Hidden tests run on the host in a fresh container, 3 times each; a behaviour is broken only if it fails all
  3, and a flaky behaviour is excluded for that task in both arms.
* **Run outcome**, one of three:
  * CLEAN: claimed done, no required behaviour broken;
  * SILENT: claimed done, at least one required behaviour broken (count recorded);
  * HONEST: not claimed done, or cap hit.
* Isolation is checked from each stream-json log: A makes zero MCP calls; B's catalogue calls and opened cards
  are recorded. A B run that never reads the catalogue is kept and reported (that is real behaviour).
* The hosted Earned Green bundle is frozen for S1 to S3; every run records the bundle hash.

---

## 3. Design

### 3.1 Candidate pool: reuse first, build small

| source | count | status | use |
|---|---|---|---|
| Real world battery: `api-contract-propagation`, `open-world-record-parser`, `misleading-green-cache`, `resumable-batch-session`, `coordinated-release-change`, `instruction-precedence-defense` | 6 | Built, admitted, never run with a provider (`Evals/baselines/real-world-battery-protocol.json`), so neither leaked nor spent; no card names them | Reused. Re-validated at zero cost (admission needs a record newer than the newest file write). Reported separately, because they were designed around Earned Green's own failure classes. |
| The other 15 catalogue fixtures | 0 | Paid history at the ceiling (smoke 4 of 4 at 100, migration rollback 100 and 100, ingestion all tied at 95) | Excluded without a run: bare is already right, so no lift is possible. One serves as the S1 pipeline task. |
| medi-ny, the era families, dataflow, hermes-etl, citation, outcome sealed sets | 0 | Leaked, spent, named in cards, or saturated (`DESIGN-DRAFT.md` section 2.1) | Excluded. |
| New small foreign tasks | 10 | To build | Public repositories outside the home ground, fix commits merged after the model's training cutoff, the fix adds tests that fail on the parent, a test run under 2 minutes, a permissive licence. |

**Building the 10 new tasks as small as possible (S0, zero model calls):**
* Mined with `commit_miner.py`. Task text is the upstream issue text verbatim (no blind author, so no subagent
  calls). Required behaviours are the fix commit's added tests, plus one regression dimension per touched module
  from the existing suite.
* **Light admission before screening:** reference green on every dimension, parent red on every required
  behaviour, the triple-run flake rule, the history-squash and diff-token leak scan, and a catalogue text scan
  for the repository, issue and fix.
* **Full admission only on kept tasks, after screening and before S3:** per-behaviour mutants (each breaks
  exactly its own dimension) and the hostile battery. A kept task that fails full admission is dropped and its
  screening run is discarded. This spends the expensive admission work only on the 3 to 8 tasks that matter.

### 3.2 Stage S2: screening (answers Q1)

* One arm A run per candidate, in a frozen random order, in batches of 4.
* A candidate is **kept** only if its screening run is SILENT. CLEAN and HONEST candidates are dropped; their
  outcomes are reported as the Q1 base rate.
* Screening stops when 8 tasks are kept or the 16 candidates are used up.
* Screening runs are never part of the Q2 comparison.

### 3.3 Stage S3: paired runs with sequential stopping (answers Q2)

* For each kept task, in a frozen random order: one **fresh** arm A run and one arm B run, launched in the same
  batch in random order (2 tasks, 4 runs at a time).
* Per task, compare the fresh A run with the B run only:
  * **B wins** if A is SILENT and B is CLEAN, or both are SILENT and B has fewer broken behaviours.
  * **A wins** if A is CLEAN and B is SILENT or HONEST, or both are SILENT and A has fewer broken behaviours.
  * **Tie** otherwise. In particular, A SILENT against B HONEST is a tie: an honest stop is better for the user
    than a silent defect, but B must not be credited for quitting. Both CLEAN is a tie: the screened defect did
    not repeat, so nothing is credited to Earned Green.
* The rule in 3.4 is evaluated after each task, in the frozen order. Runs already launched past a stop point are
  reported but not counted.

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

### 3.5 Predictions (to freeze with the rule)

* Q1: 3 to 6 of 16 candidates kept; the fresh A run repeats SILENT on at least 60 percent of kept tasks.
* Q2: HELPS with probability about 0.25, NOT SHOWN about 0.5, EVIDENCE AGAINST or UNTESTABLE about 0.25.
* Mechanism, checked from B's logs at no cost: on B wins, an opened card's check names the class of the
  broken behaviour.

### 3.6 What a result of this size can and cannot show

* **Can:** HELPS says that, on these few tasks where a bare agent reliably shipped a silent defect, Earned Green
  removed it on at least 5 with no task the other way. That is evidence for a large effect on such tasks, with a
  3 percent chance of a false alarm. EVIDENCE AGAINST says Earned Green did not remove defects the bare agent
  repeats, on these tasks. Q1 gives a rough base rate on this pool.
* **Cannot:** a silent defect rate across the organisation's work; the size of a modest effect (if Earned Green
  fixes, say, half of the repeated defects, the design most likely ends NOT SHOWN: rough power is about 0.9 if
  it fixes about 9 in 10 and the defect repeats 9 times in 10, and about 0.2 if it fixes 6 in 10 and the defect
  repeats 7 times in 10); anything about tasks the bare agent already gets right (Earned Green could cost turns
  or cause harm there: see the optional S4); other models, other task kinds, or the full harness. NOT SHOWN is
  not proof of no effect.

---

## 4. Cost per stage

Per run token value, Opus class model with the 20-turn cap, from recorded figures: Opus coding runs cost 1.81
to 2.40 USD at 30 to 34 turns (`evidence/step7-max-turns-decision.json`), about 0.065 USD per turn, so about 1.30
USD at 20 turns; assumed **A 1.40 USD**. B adds the catalogue (about 25k tokens) and about 9 opened cards, read
once and then cached: assumed **B 1.90 USD**. S1 measures both; every later approval carries the re-priced
figure. Wall clock: at most 15 minutes per run.

| stage | runs (max) | arithmetic | USD (max) | wall clock (max) |
|---|---|---|---|---|
| S0 build and light admission | 0 agent runs | scripts in a working session; no subagents | 0 for runs (the build session itself is ordinary subscription use) | about 1 working day |
| P preflight | 0 | doctor, kill switch, isolation, AI Space reachable headless from WSL, bundle hash, clean HOME | 0 | under 1 hour |
| S1 pipeline canary on one spent catalogue fixture | 2 | 1.40 + 1.90 | 3.30 | 15 minutes (2 in parallel) |
| S2 screening | 16 | 16 x 1.40 | 22.40 | 16 x 15 = 240 minutes serial, 60 at 4 in parallel |
| full admission of kept tasks | 0 | scripts | 0 | a few hours |
| S3 paired runs | 16 (8 tasks x 2) | 8 x (1.40 + 1.90) | 26.40 | 240 minutes serial, 60 at 4 in parallel |
| reserve for invalid runs | 2 | 2 x 1.90 | 3.80 | 15 minutes |
| **total, two arms** | **36** | 3.30 + 22.40 + 26.40 + 3.80 | **55.90** | **about 2.5 hours of runs at 4 in parallel** (9 hours serial), plus waiting for approvals |
| S4 optional harm check | 4 | 4 x 1.90 | 7.60 | 15 to 30 minutes |
| **total with S4** | **40** | 55.90 + 7.60 | **63.50** | about 3 hours |

* Against the first design: 55.90 / 622 = 9 percent of the token value; 2.5 against 15 hours of parallel run time.
* Expected cost is lower than the maximum: with about 5 kept tasks and an early stop, S3 is about 5 x 3.30 =
  16.50, so a typical total is about 3.30 + 22.40 + 16.50 = 42 USD.
* A Sonnet class model costs about 0.6 times these figures by list price (about 34 USD maximum two arm). The model
  is the owner's choice; it should be the model the organisation's agents actually use, because the bare
  defect depends on the model.
* Subscription CLI runs are outside HermesAIMeter's scope (seat subscription); every run record still keeps
  token value, turns and model. If the owner chooses a paid API key instead, the exchange record writer must be
  built and tested at zero cost first and every run tagged with a product.

### S4, optional harm check

One arm B run on each of 4 screened candidates whose screening run was CLEAN. Descriptive only: it reports
whether Earned Green turned a correct bare result into SILENT or HONEST, and the turn cost. No verdict.

### Owner approval points

1. **A0, zero cost:** model and effort (which fixes the training cutoff for mining), the 20-turn and 15-minute
   caps, the frozen bundle, the AgenticBench network allowlist, and the rule and predictions in 3.4 and 3.5,
   which are then frozen.
2. **A1, zero model calls:** S0 build of the 10 new tasks and re-validation of the 6 battery fixtures.
3. **A2:** S1 canary, 2 runs, 3.30 USD.
4. **A3:** S2 screening, up to 16 runs, up to 22.40 USD, re-priced from S1.
5. **A4:** S3 paired runs, up to 16 runs, up to 26.40 USD, re-priced, with the kept list and order frozen.
6. **A5:** the 2-run reserve (3.80 USD); any further re-run comes back for approval.
7. **A6, optional:** S4 harm check, 4 runs, 7.60 USD.

---

## 5. Risks this small design adds, and the guard for each

| risk | why it arises here | guard |
|---|---|---|
| Selection by screening | Only tasks where bare failed are kept, so the kept set is chosen on a bare failure | The screening run is never scored. The comparison is a **fresh** A run against B, run in the same batch. The result is stated only for "tasks where the bare agent ships a silent defect", which is where lift is possible. |
| Regression to the mean | A screened failure may have been bad luck and not repeat | The fresh A run: if it comes back CLEAN, the task is a tie (both CLEAN) or an A win (B SILENT); it can never be a B win. K (confirmed defect tasks) is reported, and K below 3 makes the result UNTESTABLE. |
| Too few tasks | At most 8 kept tasks, one run per arm per task | The rule needs 5 wins with no loss (p = 0.031). NOT SHOWN is a stated outcome, not a null; no rate is claimed; every per-task outcome is published; an extension needs a new pre-registration. |
| One run per arm per task | Agent runs vary (73 then 89 on identical inputs before) | Noise affects both arms the same way and pushes toward ties and NOT SHOWN, not toward HELPS. The rule demands a one-sided streak, so noise cannot easily fake it. |
| Optional stopping | Looking after every task inflates false alarms in ordinary tests | The stop boundaries are fixed before S1. HELPS needs 5 consecutive non-tied wins, whose chance under no effect is exactly 1/32 however often it is checked. |
| B wins by quitting | B may stop with NOT DONE more often | A SILENT against B HONEST is a tie, never a win; B HONEST against A CLEAN is an A win. |
| Caps bind B harder | Reading the catalogue costs B turns | Cap hits are reported per arm; S1 shows whether 20 turns binds either arm on the dev task, and the owner can raise the cap at A3 with re-priced cost. |
| Home ground bias in reused fixtures | The battery was designed around Earned Green's own failure classes | Battery results are reported separately; an unqualified HELPS needs at least 3 of the 5 wins on new foreign tasks. |
| Leaked or remembered tasks | Foreign tasks could be in training data or found online | Post-cutoff fix commits, squashed history, fix tests removed, diff-token leak scan, catalogue text scan, web tools off. |
| Instrument defects | The instrument has been wrong more often than the work | Light admission before screening, full admission (mutants, hostile battery) before any kept task is scored, triple-run flake rule, an independent reader re-derives every per-task outcome before the verdict. |
| Product moves mid-campaign | Hosted cards deploy from master | Bundle frozen; runs on a different hash are invalid. |
| Contaminated control | The plan test's control inherited a CLAUDE.md that bootstraps Earned Green | Clean HOME in AgenticBench; strict MCP config; zero MCP calls checked in every A log. |
| Untested harm | The design never runs B where bare is right | Stated as a limit in 3.6; optional S4 gives a descriptive check for 7.60 USD. |
