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
