# Earned Green — benchmarks

The campaigns behind this repository's current claims, including the ones that measured
nothing. The first campaigns, 2026-07-14 to 07-16 (prompt scaffolding, and the phases that built
the loop on the parser rework), are reported in full in
[`Setup/benchmarking/verification-loop-results.md`](Setup/benchmarking/verification-loop-results.md).

Three of the ideas here were popular, plausible, and worth building. All three
measured **zero**. They are listed at the same size as the wins, because a
repository that only publishes its wins is not measuring, it is advertising.

---

## How to read this

**Pre-registration.** Predictions and arm definitions were written to a file
*before* any spend. Where a prediction
failed, the failure is recorded next to the prediction rather than removed.
For the ETL and era probes and for families 1 to 3 the files sit beside their
observed results in `Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/`:
`etl-campaign-predictions.json`, `era-campaign-predictions.json`,
`decisive-campaign-predictions.json` (family 1), `dataflow-replication-predictions.json`,
`dataflow2-replication-predictions.json` and `dataflow3-verdict-predictions.json`
(family 2), and `portal-family3-predictions.json` (family 3). This page does not yet
link the files for the other campaigns.

**Provenance.** Every result carries the rank of the oracle that produced it. The
ranking is measured, not assumed:

| rank | source | what it means |
|---:|---|---|
| 4 | `diff-derived`, `data`, `repo-tests` | predicates from a real prior repair, a live datastore, or a suite written before the task existed |
| 3 | `host`, `relation`, `acceptance`, `finding` | rules extracted mechanically from the codebase being worked in |
| 2 | `spec` | the task description turned into predicates |
| 1 | `authored`, `council` | the agent's own checks, or a panel of models |
| 0 | `reviewed-unverified` | a model said it looked right |

The independence floor sits at 3, deliberately **above** `spec`.

**Two axes, not one.** `score` is how much of the asked-for work is correct.
`silent_defect_rate` is the share of required behaviours that are broken *at the
moment the agent reports done*. The second is the one this project is about, and
it is the one that saturates last.

> **What the dollar figures are.** These runs execute the **Claude Code CLI inside a
> dedicated WSL distro on a subscription**, not metered API calls. The adapter's own
> default cost basis is the string `not-reported-by-subscription-cli`, and every run
> record carries `"provider-reported-usd; subscription charge may differ"`. The
> amounts below are the CLI's **token-value estimate**, useful for comparing arms
> against each other and useless as an invoice. The real budget is subscription
> quota and wall-clock time.

**Task families are described, not named.** The work ran on private production
repositories. Enough detail is given to judge the difficulty; nothing identifies
the systems.

---

## Results

| # | task family | regime | oracle rank | arms × trials | headline |
|---|---|---|---:|---|---|
| — | legacy document-parser rework, Python ingest service | repair | 4 | 3 × 3 | **first envelope measurement**: `silent_defect_rate` 0.00 vs 0.25 |
| | ETL runner robustness ticket, single file, Python | repair | 4 | 4 × 1 (canary + probe) | **NULL, saturated**: every arm 100 on the first attempt, including a loop carrying perfect predicates |
| | the family-1 task on its first instrument (exact projections), JS | wide rework | 4 | 4 × 1 (canary + probe) | **NULL as graded**: every arm flat at 14, the before-state score; exact projections graded real work as zero |
| 1 | edition PDF renderer rework (charts, citations, block order), JS | wide rework | 4 | 2 × 3 | **88.7 vs 33.3** |
| 2 | era rework on a second, fully disjoint repository | rework | 4 | 27 calls, 3 instrument generations | **untestable as hard**: every arm flat at 43 on the first instrument; a bare canary scored 100 on the valid one |
| 3 | analytics era rework on an existing API surface, Python service | wide rework | 4 | 2 × 3 | **71.3 vs 43.0** |
| — | citation rendering in a report builder, JS | extend | 4 | 3 × 3 | **NULL** — all 9 runs scored 92 |
| 4 | internal board app, built from nothing | from scratch | 2 | 2 × 1 | **saturated** — instrument could not separate |
| — | client-facing document, built from nothing | from scratch | 4 | 3 × 1 | brand conformance only; claims axis tied |
| — | design system + data-bound spec, judgement regime | from scratch | 4 (bindings) / 1 (beauty) | 4 × 3 + canary | **the proposed strategy won nothing**; honesty-depth trade lives between models, not strategies |

`#` is the family number used in [`Runtime/stable/manifest.json`](Runtime/stable/manifest.json).
Campaigns the manifest does not number carry none. The two NULL rows after the parser rework are
the two further families the dated loop report gives for the 0.6.0 retraction (its status block),
each run as a canary and a one-trial probe (2026-07-19).

---

## The wins

### Family 1 — edition PDF renderer rework (JS)

An agent must rework a report renderer that runs but falls short of the repository's
conventions: charts dumped as text, citation runs that grow unbounded, leaked list
markers, blocks out of their declared order (fixture `vextrum-era-v3-gen4`; the
reference is the repository's own later code). The task is wide and underspecified.
The instrument was a frozen suite of **30 relational predicates**
derived from the repository's own history. Relational means partial credit that
still separates: the kinds of change the reference gained must be a subset of the
solution's, and each kind's count must move the same way as the reference's.
Before any run the instrument was admitted: 17 on the code before the change, 100
on the reference, 100 on a valid alternative.

| arm | per-trial | mean |
|---|---|---:|
| well-configured baseline | 50 / 33 / 17 | **33.3** |
| oracle loop | 100 / 83 / 83 | **88.7** |

Note the baseline is **well-configured**, not bare. It had the same model, the
same repository, the same task text and a competent prompt. The gap is not
prompt quality.

**What this does not show.** Both arms scored `silent_defect_rate` 0.00 here.
The envelope advantage measured on the parser rework did **not** replicate on this family,
and the pre-registered prediction P-D4 was falsified in exactly the half it was
written for. It is recorded as falsified.

### Family 3 — analytics era rework on an existing API surface (Python)

Same recipe on a different family, run to test whether family 1 was a fluke.

| arm | per-trial | mean |
|---|---|---:|
| well-configured baseline | 29 / 71 / 29 | **43.0** |
| oracle loop | 71 / 86 / 57 | **71.3** |

The sharpest regularity across both: the loop's **floor** equals the level a bare
canary reaches, while unforced arms fall below it. The loop is not
raising a ceiling; it is refusing to let the work stop early.

### The parser rework — the envelope measurement

The one campaign where `silent_defect_rate` separated the arms.

| arm | `silent_defect_rate` at "done" |
|---|---:|
| bare baseline | **0.25** |
| harness | **0.00** |

The baseline reported the task complete on every trial with **2 of 8 required
behaviours broken**. Neither broken behaviour was visible in the diff.

What "harness" means here, from the run record
(`Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json`):
the standard-loop arm, the lean verification loop that release 0.4.0 promoted, 0.0 on 3 of 3
trials, against bare vanilla at 0.25 on 3 of 3. A third arm, vanilla plus the loop, scored 0.125,
0.0 and 0.0. Its 0.125 trial was invalidated by the protected-files tripwire: the agent changed a
file it was told not to touch (status `graded-invalid-protected-violation` in
`evidence/loop-campaign-medi-ny-v4-lean.json` of the same package). The runs date from 2026-07-16,
before `oracle_cli` existed. The number is evidence
for the regime (a frozen suite re-executed against the agent's claim of done), not a measurement
of today's `oracle_cli guards` command, and it stands on this one campaign.

**Caveat, unrepaired and stated in full.** The fixture's sample builder leaks the
shape of the intended fix. The 100/100/100 headline from this family's score axis
is therefore **not** published as clean, and the correctness-lift framing derived
from it was **retracted** in release 0.6.0 after the null replicated on two
further families. What survives from this campaign is the envelope number above,
which does not depend on the leak.

---

## The nulls

These are the results the project is most confident about, because each one
contradicts something we had already built.

### Null 1 — self-authored checks buy nothing

**The idea.** Have the agent write its own checks in a clean context, then admit
only the ones that provably fail on the pre-change code. Ceremony that survives
an admission gate should be worth something.

**The measurement.** The citation-rendering family. Three arms — bare, well-configured, full loop with
authored-and-admitted checks — three trials each.

**The result.** All nine runs scored **exactly 92**. All nine failed **exactly
the same dimension**. `silent_defect_rate` was **0.125 for every arm**. There is
no separation of any kind to interpret.

**The diagnosed cause, which is the useful part.** The loop machinery worked: it
caught real failures and forced fixes on the dimensions it covered. But on the
hardest dimension, the clean-context author wrote a check grounded in a *weaker
observable than the oracle's* — layout geometry where the oracle read emitted
text. The suite went green on iteration one, so no iteration budget could ever
have forced the fix: **more loops cannot find a defect the suite cannot see.**

Self-authored checks have a measured ceiling, and it is set by the author's
imagination, not by the loop.

### Null 2 — the mode ladder

**The idea.** Route each task to a tier of ceremony proportional to its risk:
light for reversible work, heavy for irreversible.

**The result.** Zero correctness lift across every family it was measured on. The
ladder is retained only as a scoping guardrail. It is not a correctness mechanism
and the manifest says so.

### Null 3 — notes as code

**The idea.** Carry executable lessons forward between tasks so the agent stops
repeating known mistakes.

**The result.** Measured transfer of **style but not predicate strength**. The
author read the note, applied its form, and still wrote a predicate weaker than
the rule the note encoded. The notes bank stays promoted as process memory
only, and its own earned-persistence retirement rule has fired live.

**What the three nulls have in common.** Every one of them tried to change what
the model *does*. Every mechanism that has survived measurement instead changes
**what gets reported and when we refuse to grade**.

---

## From-scratch regime

When there is no prior version, there is no diff to derive from, and the whole
recipe above loses its footing.

### Family 4 — internal board app

Two arms, spec-derived instrument (rank 2). Both builds scored near-identically.
Minutes later a human found **four defects by eye** that the instrument had not
seen. This is what rank-2 saturation looks like, and it is why `spec` sits below
the independence floor.

The response was not a better spec instrument. It was `red-on-hollow`, which is
still candidate-only and not promoted: in the
from-scratch regime a deliberately hollow fixture replaces the absent baseline as
the admission surface.

### Client-facing document, three arms

| | A: baseline | B: environment | C: reviewed, cheap executor + strong reviewer |
|---|---|---|---|
| model | frontier | frontier | mid-tier executor |
| wall clock | 21.9 min | 22.7 min | **17.9 min** |
| output tokens | 81,615 | 72,092 | **54,608** |
| cost | $11.07 | $10.18 | **$5.79** |
| house-style violations | 0 | 0 | 0 |
| claims axis *(hidden from all arms)* | all pass | all pass | all pass |
| brand conformance | wrong palette, tagline missing | **correct** | **correct** |

**What it shows.** Exactly one thing, and it is the smallest of the three that
looked promising: **brand conformance**. Arm A had the brand book in the
repository and did not mine it. Arms B and C were handed rules extracted
mechanically from that same file and used them. The answer was in the repo; the
arm that got it mechanically used it. That is rank-3 `host` provenance earning
its place.

**What it does not show.**

- *B's craft pass is partly tautological.* B held the craft checker and was told
  to iterate against it. Passing it is the mechanism working, not independent
  evidence of better craft. It is not counted as a win.
- *The claims axis tied.* Pre-registered prediction P-2 said the environment
  would win there by ≥15 points. It did not. The task saturates on claims, as
  the difficulty canary had already warned.
- *The house-style instruction needed no loop.* Zero violations in every arm,
  down from 52 in the canary. Telling the model was sufficient for this surface
  convention. That is a different axis from correctness, where prose instruction
  measured inert.
- *Cost is n=1.* Arm C delivered the best-formatted document at **52% of arm A's
  cost** and lost three of four checkable figures. One task, one trial per arm.
  That is a reason to build the cost router, not a reason to trust it.

### The execution-strategy benchmark (first half)

The first controlled comparison of working methods rather than harnesses: the
same judgement-heavy design task (a visualization vocabulary plus a
machine-checkable data-binding spec) run as four arms, three trials each, on a
ladder sharing one cheap base — solo-frontier, solo-cheap, cheap+reviewer,
cheap+reviewer+council. Support roles ran as in-session subagents; the council's
first flight ever is confirmed in provider telemetry (three models in one run).

| arm | real bindings (mean) | invented (silent) | style violations | relative cost |
|---|---:|---:|---:|---:|
| frontier solo | **18.7** | 4.3 (2.3) | **14** | 1.0x |
| cheap solo | 9.3 | **0.0 (0.0)** | 84 | 1.0x |
| cheap + reviewer | 6.0 | 6.3 (3.3) | 71 | 2.8x |
| cheap + reviewer + council | 13.7 | 2.0 (0.7) | 74 | 3.5x |

Four of five pre-registered predictions were graded; **three were falsified**,
one confirmed for the wrong mechanism, and the one that mattered most —
"the environment's automatic strategy proposal picks the winning arm" — was
falsified outright: the proposal picked the reviewer arm, which won nothing and
contained the campaign's single worst artifact (zero real bindings, seventeen
invented endpoints, nine of them absent from its own gap report).

**The finding worth the quota: the honesty-depth trade lives between MODELS,
not between strategies.** The frontier model wires twice as many real endpoints
and writes cleaner prose, but fabricates a handful, mostly silently. The cheap
model never fabricated once across three trials — and wired half as much. A
stronger reviewer did not reliably stop a cheaper executor from inventing; the
full council stack consistently beat the reviewer alone and produced the best
single artifact of the campaign, at 3.5x solo cost, without beating either solo
arm on that arm's strongest axis.

During grading, instrument defect #30 was caught before the verdict: the binding
checker counted real endpoints carrying query strings as invented URLs, which
would have tripled one arm's fabrication count. The corrected instrument was
recalibrated before regrading. The second half (a correctness family with a
rank-4 oracle) remains pre-registered and unrun.

---

## The meta-result

Across the whole programme, in every campaign, on every family:

> **The instrument is wrong more often than the work is.**

The 2026-07-21 session alone produced **thirteen defects in instruments and none
in the work they were grading.** The dangerous ones were not the crashes. They
were the ones that produced entirely plausible numbers:

- A predicate whose word boundaries had been written into the source as literal
  backspace bytes. It matched a character no document contains, reported PASS for
  its entire life, and made every document it touched look checked.
- A test-runner path that ran the project's public suite alongside each check, so
  a check's verdict depended on a suite it had nothing to do with. This one is
  older than that session: it was found on 2026-07-17
  (`Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/step7-point1-authoring-wired.json`).
- A figure that understated a real archive by twenty-seven years, because a date
  filter nobody wrote down discarded 947 rows. Its only source is the
  `awbp/fact_ledger.py` docstring (the 2026-07-21 client deliverable), which does
  not say whether the query belonged to the instrument or to the work; the
  manifest does not itemise it.
- Two successive layout predicates that came back green on a build with a
  visible clipping defect.
- A fingerprint file overwritten by a background job eight minutes **after** the
  comparison had been made with it.

This is why the highest-value mechanism in this repository is not the loop and
not the router. It is `calibration_gate`: **refusing to grade until the
instrument has proved it can tell known-good from known-hollow.**

### External corroboration — CodeScaleBench (2026-07-30)

Sourcegraph's [CodeScaleBench](https://github.com/sourcegraph/CodeScaleBench)
reached the same principle independently: every task verifier must clear
deterministic calibration gates before release — an empty answer must score at
the floor, the canonical answer must score high. That is `fixture_admission` +
`calibration_gate` arrived at by another team, which is worth recording.

Two honest corrections, because the convergence is narrower than a first read
suggests. Their *implemented* release gate is **two** checks (empty `== 0`,
gold `> 0`), not the three-gate "Null/Golden/Adversarial triad" a secondary
summary reported; the adversarial keyword-dump gate is not implemented in the
repo. And their gate is the same layer as our **internal** `fixture_admission`
(validating a benchmark oracle), not the dev-facing `check_admission`. The one
asymmetry — CodeScaleBench enforces an *absolute* null floor, we only assert
"below reference" — applies solely to scored oracles. The dev-facing path uses
**binary** checks, where `check_admission`'s red-before-green-after rule (a
check that passes on the pre-change baseline is rejected as `VACUOUS`) already
**is** the null floor. So the dev path is structurally immune and needs no
change: convergent validation, not a to-do.

---

## What is measured, what is wired, what is neither

| mechanism | status |
|---|---|
| diff-derived predicates + forcing loop | **measured positive**, two families |
| refusal to grade without calibration | measured by construction; earned by 5 instrument defects in one day |
| uncovered-first reporting | reporting change; no correctness claim made |
| mechanical extraction of host rules | promoted; one task, one axis, one trial per arm |
| data-provenance fact ledger | promoted in 0.6.5; no A/B |
| cost router (profile → model) | **wired, n=1, unmeasured**; its model choices are advice, automatic switching off by default |
| execution-strategy declaration | recorded; **no outcome correlation yet** |
| support council | candidate only; never shipped enabled. The `council` strategy (a strong executor with a support council) has never been run; the cheap executor + reviewer + council arm, the shape `awbp/execution_strategy.py` calls `full`, ran once, in the execution-strategy benchmark above (3 trials) |
| mode ladder | **measured zero**; retained as scoping only |
| self-authored check admission | **measured zero** correctness lift |
| notes as code | **measured zero**; notes bank promoted as process memory only |

Nothing in the "measured zero" rows was deleted. They are kept, labelled, so the
next person does not spend two months rediscovering them.

---

## Release history

| release | what changed |
|---|---|
| 0.4.0 | lean verification loop (schema 4.1), promoted after the parser-rework campaign whose runs later gave the first envelope measurement |
| 0.5.0 | earned green: vacuity gate, necessity probe, adversary with a divergence witness; one-file onboarding |
| 0.6.0 | correctness-lift framing **retracted** after the null replicated twice; three-regime map, which files `silent_defect_rate` 0.0 vs 0.25 under regression protection |
| 0.6.1 | relational predicates (`oracle_cli derive --relational`) |
| 0.6.2 | verdict promoted; second-family attempt untestable as hard; recipe replicated on a third family |
| 0.6.3 | provenance rank, oracle independence, uncovered-first report, calibration gate |
| 0.6.4 | oracle asked **before** mode; execution strategy declared; model resolution wired |
| 0.6.5 | fact ledger, host-rule extractor, ownership rule under test |
| 0.6.6 | end-to-end on a repository the tool had never seen; read-only MCP server |
| 0.6.7 | test discovery rebuilt: declared patterns, broadened shapes, near misses printed |
| 0.6.8 | data release: source registry, re-verified model catalog, permission-rules note; no change to the core rules |
| 0.6.9 | router reachability fix: six Core modules one router could never select are now reachable; reserved security slot; no module text changes |

Full per-release detail, including what each one refused to claim, is in
[`Runtime/stable/manifest.json`](Runtime/stable/manifest.json).

---

## Reproducing any of this

Run records live in `Evals/runs/<run-id>/`, each with the prompt, the provider
execution record (model actually used, tokens, cost, isolation), and a
`workspace-fingerprint.json` listing every file the run produced with its sha256.

The bulky workspace trees were pruned on 2026-07-21 after eight of them were
found to contain copied production credentials inside a cloud-synced folder. The
fingerprints remain, so any claim about a removed file is still checkable against
its hash.

```
python Evals/tools/prune_runs.py        # the pruning tool, dry-run by default
```
