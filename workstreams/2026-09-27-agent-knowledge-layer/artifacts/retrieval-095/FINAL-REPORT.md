# Earned Green guidance: the 0.95 recall push, what it found, and what to build for scale

Written 2026-10-01, at the end of the push pre-registered in `PREREGISTRATION.md` (amendments 1 to 7).
Every number below comes from a blind, graded run logged in the workstream README or from the offline check
named beside it.

## 1. What the cards are

Earned Green holds 214 guidance cards for coding agents. 208 are current; 171 of those are portable (they
apply in any repository) and are what an agent sees; 37 are about Earned Green's own internals. (The counts
below are from before v14 split three cards, at 168 portable cards.) Each card is
one piece of engineering guidance with a fixed shape: when it applies, what to do, how to check it was done,
its limits, and claims that quote their source word for word (with a hash of the quoted section, so a change
to the source shows up as drift). An agent reaches them through the Earned Green MCP server while it plans.

| type | portable cards | what it is | example |
|---|---|---|---|
| rule | 64 | a practice to follow | Map every consumer before changing a symbol, schema or contract |
| lesson | 38 | something learnt the hard way in a real incident | Decide at task start where user visible state lives in production |
| tool | 27 | how to use an Earned Green command or MCP tool (15 have an MCP tool) | Attack your own checks with a divergent implementation |
| finding | 14 | a measured result, positive or null | History derived predicates caught 9 of 9 defective solutions on a narrow change |
| procedure | 10 | a sequence of steps | The awbp harness sequence: init, task, check, probe, gate, finish |
| dead end | 9 | something tried and measured not to work | Agent written checks, even admission gated, bought zero lift |
| definition | 6 | what a term means | Adversary verdicts: checks held, suite defeated, no divergence, inconclusive |

So they are best practices, lessons and measured results, plus manuals for Earned Green's own tools. They
are grouped into 33 concerns (the most used: false completion 39 cards, misjudging checks 35, honest
reporting 22). Each carries an evidence strength: 66 stable rules, 41 mechanisms (what code does), 41
operational lessons, 12 measured results, 8 others.

Size: a card is 4,170 characters at the median and 24,000 at most. The catalogue an agent reads to choose
(id, title, when line and summary of every portable card) is 102,000 characters, about 25,000 tokens.

## 2. The question and the result

The target: an agent, given a real task, opens the cards that state at least 95 percent of the guidance that
task needed (recall), opening at most 2 irrelevant cards per task (precision), on a sealed set opened once.

The result: **not reached. The measured ceiling is about 0.84 recall, and precision fails at that recall.**

| version | what changed | TUNE recall | dev recall |
|---|---|---|---|
| v7 | baseline: concern menu of when lines | 37/62 | 0.839 |
| v8 | when lines rewritten from the symptom | 42/62 | 0.806 |
| v9 | agent names risks first | 46/62 | 0.774 |
| v10 | second when line pass, content fixes | 46/62 | 0.806 |
| v11 | search: situations per card, agent queries, BM25 fusion | 47/62 (45/62 on the v12 basis) | 0.839 |
| **v12** | **agent judges every card in the catalogue** | **52/62 = 0.839** | **0.903** |
| v13 | summaries rewritten moment first, a reason for every yes | 50/62 | 0.774 |
| v14 | split cards that carry two ideas | 3 of 168 qualify (two blind audit rounds, 0.988 agreement), none behind a miss; split and applied, eval not run | |

TUNE counts v7 to v11 exclude task tune-10 and v12 to v13 exclude tune-05 (each discarded once by a failed
grader control); v11 on the v12 basis is 45/62. Run to run variation of the agent's own judgement is about
3 items, as large as most single changes.

Search, measured offline on the v11 agents' own queries (share of needed items whose card was found):

| search | found |
|---|---|
| keyword (BM25), top 30 | 42/63 |
| keyword, top 50 | 50/63 |
| meaning (embeddings), top 30 | 30/63 |
| keyword and meaning fused, top 30 | 38/63 |

Every way of narrowing the catalogue before the agent judges it lost more than judging it whole.

## 3. Why the ceiling is where it is

Of v12's 10 misses: 4 were cards the agent marked maybe but could not open (the two maybe cap); 5 were
cards it saw and judged not relevant; 1 was opened but did not state the item. The 5 judged not relevant
were judged so again in v13 by different agents reading rewritten summaries. In each, the needed guidance is
a detail of a card whose main point is something else: "record the environment version" inside "verify the
final state", "a missing link in a pipeline chain" inside "trace the whole chain".

The cause is not wording and not search. **An agent opens guidance for the risks it anticipates.** A risk it
does not foresee produces no query, no match and no yes, however the card is written or tagged. Every design
we measured, menu, search, whole catalogue, is bounded by that. Opening every maybe reaches 0.90 and breaks
precision; opening less keeps precision and loses recall.

## 4. Is this world class?

What is world class, and rare:
- **Provenance.** Every claim quotes its source verbatim with a section hash; `knowledge check` fails on a
  quote that moved and flags a section that changed. Most organisational guidance has no source at all.
- **Evidence labels, including nulls.** Cards say whether something was measured, and dead ends record what
  did not work. Most guidance only says what to do.
- **Lifecycle and independent audit.** Nothing becomes current without a re-audit by someone who did not
  write it; splits, promotions and supersessions are commands that refuse to lose anything.
- **Measured delivery.** Pre-registered sets, blind graders with planted controls, random baselines. Almost
  no organisation measures whether its agents actually use its guidance. This push did, and found the
  ceiling instead of claiming a number.

Where it falls short:
- **Delivery depends on the agent's foresight.** Best measured recall 0.84, with too many irrelevant cards.
- **It does not scale as it stands.** See section 5.
- **The evaluation set is small** (22 tuning tasks, 12 dev): one task moves recall by about 5 points.
- **Recall of opened cards is a proxy.** What matters is defects prevented in real work, which only one
  campaign measured (silent defect rate, loop 0.0 against 0.25 without it).

## 5. What happens as the number of cards grows

Measured now, at 168 portable cards: the catalogue is 102,000 characters and two of six careful agents in v13
skimmed it (one read every summary cut short, one skipped about 68), and the full reading run opened more
cards than the skimming one. Reading cost grows in step with the number of cards:

| portable cards | catalogue to read | what happens with whole catalogue judging |
|---|---|---|
| 168 (now) | about 102 KB, 25k tokens | works, but agents already start to skim |
| 300 | about 180 KB, 45k tokens | most agents will skim; recall falls toward search levels |
| 500 | about 300 KB, 75k tokens | not readable in one planning step |

The standard answer at scale is two stages: a wide first stage narrows the catalogue to a shortlist, and the
agent judges the shortlist. Our measurements say what that costs: the best first stage found 50 of 63 needed
items in its top 50 (0.79), so a two stage pipeline would land near 0.79 times the agent's judging rate,
below today's 0.84. Narrowing always loses recall, because narrowing also runs on what the agent anticipates.

So growth must be managed on three fronts, not one:
1. **Keep the catalogue dense, not large.** A card earns its place by evidence and use; merge look alikes,
   retire what no task needed, keep reference cards out of the reading catalogue (findable by search only).
   Set a reading budget (for example 120 KB) and treat going over it as a defect.
2. **Progressive disclosure.** The agent reads short lines first and opens bodies on demand, as agent skill
   libraries do. Today's catalogue line (title, when, summary) is about 600 characters; a when only line is
   about 250, which keeps 400 cards near today's reading size. Its effect on recall is unmeasured.
3. **Move the guidance that matters most from recall to enforcement.** A rule that a gate checks does not
   depend on the agent remembering it. Earned Green already does this for its core (the pre submit gate, the
   frozen suite); each card whose check is mechanical is a candidate to become a gate check instead of
   reading material.

## 6. Recommendations

**Phase 1: close the push (due 2026-10-03)**
- Report the ceiling: 0.84 TUNE, 0.90 dev, nulls beaten, 0.95 not reached. CONFIRM stays sealed, unspent.
- Keep v12's step as the product: the agent judges every card, opens yes cards and up to two maybes.
- Keep v13's verified summaries and the three v14 splits (content improvements, independently re-audited;
  the splits are applied, knowledge check 214 cards, 0 problems).
- Done when: README and the knowledge layer card logged, product skill text matches v12, suite green.

**Phase 2: make growth safe (due 2026-10-17)**
- A reading budget in `knowledge check`: warn when the catalogue an agent reads passes a set size.
- Measure the when only catalogue line against today's line on TUNE and dev (one pre-registered run).
- Write the two stage switch (eg_retrieve shortlist, then judging) behind a setting, with the measured cost
  stated, for when the budget is exceeded.
- Done when: the budget check fires in a test, the when only result is logged, the switch is documented.

**Phase 3: from recall to enforcement (due 2026-11-14)**
- List the cards whose check is mechanical; for each, decide gate check, report schema field or stays a card.
- Measure outcomes, not opening: extend the silent defect rate measurement to more task families, so the
  question becomes whether guidance prevents defects.
- Done when: the list is ruled on by the owner and at least the top five are enforced with tests.

## 7. Built along the way (all tested)

- `knowledge split` and `knowledge promote` (awbp/knowledge.py; 83 checks in test_knowledge_split.py, nine
  bugs put back and caught). Documented in Knowledge/AUTHORING.md. The first independent re-audit of the
  three splits failed four of six cards, and two of its findings were defects in the command, now fixed:
  a new card inherited the parent's evidence detail (facts its own claims did not carry), and a split could
  not add the claims a new card's own text needed.
- The v13 caller check and merge (eval_graded.py; test_eval_v13.py) and the summary and split drivers
  (summary_v13.py, split_v14.py; test_split_v14.py).
- 168 summaries rewritten moment first, each verified independently against its card.
- eg_retrieve kept under the answer cap (the card's own title no longer repeated; summaries trimmed last).

## 8. Scaling run v15: the when only catalogue line (amendment 8, 2026-10-02)

Question: can the catalogue an agent reads drop to id and when only (41,513 characters instead of 105,878)
without losing recall? Same step as v12, same batching, fresh blind picker, callers and graders; all six
callers and all four graders read everything in full.

| Run | TUNE recall (same 62 items) | dev recall | Irrelevant opened, TUNE | Irrelevant opened, dev |
|---|---|---|---|---|
| v12 (full line) | 52/62 | 28/31 | 62 of 304 (20 percent) | 59 of 225 (26 percent) |
| v13 | 50/62 | 24/31 | 91 of 331 | 29 of 176 |
| v15 (when only) | 51/62 | 27/31 | 92 of 375 (25 percent) | 94 of 252 (37 percent) |

TUNE-05 was discarded in v12 and v13 (recall control failed) and graded in v15 (3 of 3 found, 54/65 with it);
the table compares the same 62 items. Most irrelevant cards in one task: 11 (v12: 5).

Decision by the rule fixed before the run: recall passes (TUNE 51 at least 50, dev 27 at least 26), but
irrelevant cards rose by 48 percent on TUNE and 59 percent on dev, more than the third allowed. The full
line stays the default. Reading: without the title and summary the agent cannot tell close cards apart, so
it opens more of them; recall holds, precision and reading cost per opened card get worse. The two stage
switch (shortlist, then judging) stays the route for when the catalogue passes its reading budget.
Files: graded/tune-v15, graded/dev-v15 (score.json, bars095.json), choices-*-v15.json.

## 9. Scaling run v16: cards placed outside the catalogue (amendment 9, 2026-10-02)

Owner rulings applied before the run: 26 harness manual cards moved to the harness section (two blind
classifiers, 26 of 26 agreed), two basics delivered whole on page 1 (rule-verify-final-state,
rule-no-completion-without-proof). No card was placed gate: two independent code auditors found all 20
candidates only partly enforced (catalogue-placement/gate-audit-A.json, -B.json). The catalogue an agent reads
went from 105,878 to 89,991 characters (143 task cards plus the basics). Fresh blind picker, six callers and
four graders, all of whom read everything in full.

| Run | TUNE recall (v12's 62 items) | dev recall | Irrelevant cards chosen, TUNE | Irrelevant cards chosen, dev |
|---|---|---|---|---|
| v12 | 52/62 | 28/31 | 62 (52 plus 10 basics cards it opened) | 59 (49 plus 10) |
| v16 | 49/62 (52/65 with tune-05) | 26/31 | 68 (plus the basics, always given) | 64 (plus the basics) |

Against the rule fixed before the run: dev passes (26, at least 26), irrelevant chosen cards (correction
written after v17: the first version of this line compared v16 without basics with v12 with them; like for like,
both without the basics, TUNE 52 to 68 and dev 49 to 64, each up 31 percent, still inside the third allowed), but TUNE recall is 49, one item under the bar of 50. The rule's
remedy is to return to the catalogue each card that alone states a missed item: there is none. Every new miss,
five on TUNE and five on dev, is stated by a card still in the catalogue (by its covers), which the caller
marked no or maybe (seven) or opened while the grader judged the item not stated (two on dev). v16 also found
two items v12 missed (tune-10 model resolution, tune-14 environment version). So the miss is run-to-run caller
variation on unplaced cards (v12 52, v13 50, v15 51, v16 49 on the same items), not something the placements
removed; but the bar was not met and this run does not show the smaller catalogue keeps recall at 50.
The graders judged the two basics irrelevant in 41 of 44 TUNE slots and 23 of 24 dev slots: they apply to every
task, but the graders do not count them as task guidance.
Files: graded/tune-v16, graded/dev-v16, choices-*-v16.json, catalogue-placement/.

## 10. Isolation runs v17a and v17b (amendment 10, 2026-10-02)

Two arms at the same time, fresh blind callers and graders, one shared picker. Arm A: harness out, the two basics
back in the catalogue as ordinary lines. Arm B: v16 unchanged, a replicate. All callers and graders read in full.

| Run | Setup | TUNE (v12's 62 items) | dev | Cards chosen, TUNE |
|---|---|---|---|---|
| v12 | full catalogue | 52 | 28 | 314 |
| v13 | summaries plus reasons | 50 | 24 | 349 |
| v15 | when only lines | 51 | 27 | 377 |
| v16 | harness out, basics block | 49 | 26 | 277 |
| v17b | v16 again | 51 | 26 | 274 |
| v17a | harness out, basics as cards | 46 | 24 | 255 |

Decision by amendment 10: (a) arm A failed (46), so the harness card that alone covers a missed item returns:
definition-eg-check-kinds (tune-18 definition-check-kind-differential; v12 missed that item too). 25 harness cards
stay out. (b) Arm B passes (51, 26) and v16 plus v17b pooled (100/124 = 0.81) is above arm A (46/62 = 0.74), so the
basics block stays. Arm A also missed tune-14's environment-version item, which a basics card covers: as an
ordinary line the caller did not open it, while the block delivers it to every agent.

What the runs show about noise: the same setup scored 49 and 51 on TUNE (and chose 277 and 274 cards). Graders vary
too: dev irrelevant counts for comparable lists ranged from 17 to 64. Since v16 every run chose fewer cards (277,
274, 255 against 314 to 377 before), arm A included, which had no basics block; the one text all three share and v12
lacked is the caller sentence on enforced cards ("open an enforced card only when its title fits one of your risks"),
present although no card is enforced. The product's catalogue instructions carried the same kind of sentence, so they
now name basics and enforced only when there are any (section 11). A one or two item difference between single runs is inside this spread; only the pooled comparison and the
per item attribution (which card covers each miss) carry the decisions above.

Final configuration: 144 task cards in the catalogue, 25 in the harness section, two basics on page 1, no gate
placement; 90,641 characters read per task (was 105,878).

## 11. Final configuration confirmed: v18 (amendment 11, 2026-10-02)

The product as now served: 144 task cards, 25 in the harness section, two basics on page 1, and instructions that
name basics and enforced cards only when there are any. Fresh blind picker, six callers and four graders, all
reading in full.

| Run | TUNE (v12's 62 items) | dev | Irrelevant chosen, without basics (TUNE / dev) | Cards chosen, TUNE |
|---|---|---|---|---|
| v12 (before any of this) | 52 | 28 | 52 / 49 | 314 |
| v18 (final) | **53** | 26 | 38 / 21 | 292 |

By the rule fixed before the run: confirmed (TUNE 53, at least 50; dev 26, at least 26; irrelevant cards fell).
Every miss is on a current catalogue card the caller marked no or maybe, none on a moved card. Callers chose more
cards again (292 against 274 to 277 while the empty enforced sentence was in the text). Pooled over every run of
this configuration: TUNE 49, 51, 53 (153/186 = 0.82, v12 0.84), dev 26, 26, 26 (78/93 = 0.84, v12 0.90 from one
run). So the smaller catalogue keeps recall within run to run variation, with fewer irrelevant cards and 15
percent less to read. One caller wrote that it marked two general completion cards maybe because "the basics
already cover them": the basics can crowd out near neighbours; no measured item was lost to it in v18.

Shipped with it: two pre-submit gate checks (secret scan of the change, the run records and subagent workspaces,
with every gate output redacted; new tests must fail on the old code), both reviewed independently (10 findings,
all fixed, each proved by putting the bug back). Full suite: 5,303 checks passed, 0 failed (the only red row is
three new test files not yet tracked by git).
