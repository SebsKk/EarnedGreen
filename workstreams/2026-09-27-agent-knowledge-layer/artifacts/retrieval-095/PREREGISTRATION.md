# Retrieval push to 0.95 recall: pre-registration

Written 2026-09-28, before any task of the new sets exists. Owner direction: "we need 0.95 recall and
not with happy testing but actual true verification". Everything below is fixed before the sets are
sealed; any later change is logged here as a numbered amendment with its reason, before the run it
affects.

## Why a new design is needed

Heldout2 (v7) measured graded recall 21/36 = 0.583. Of the 15 misses, 11 were on the agent's menu and not
opened, 2 were stated only by internal cards, 1 by no card, 1 was opened but judged not stated. The content
reaches about 0.89 of what is needed. The bottleneck is the agent choosing from a menu of about 160 `when`
lines on an unfamiliar task.

## Sets

- 66 new tasks written by three blind authors from recorded incidents not used before
  (`sealed/used-incidents-v2.json`, 36 used). Author A reads the agent memory notes, author B the owner's
  workstream logs, author C Earned Green's own run records. Each writes about half recorded (restated home-ground)
  and half transposed (a real failure moved into a domain Earned Green never studied) tasks.
- An independent reviewer removes duplicate incidents across the three pools and checks the gold labels
  (must_surface items directly address the recorded failure). It edits nothing: it lists drops.
- A seeded script (seed recorded here before it runs: 20260928) splits the surviving tasks, stratified by
  grounding, into TUNE (one third) and CONFIRM (two thirds, at least 36 tasks). Both files are hashed into this
  document before any agent sees either.
- If fewer than 54 unique tasks survive, CONFIRM keeps 36 and TUNE gets the rest; if fewer than 48, the
  push stops and this is reported.

## Use rules

- dev, heldout and heldout2 are spent as tests and may be read freely for diagnosis.
- TUNE may be run as often as needed, and its misses may be read and diagnosed. It is a tuning set, not a test.
  Every run uses a fresh blind picker, caller and graders.
- CONFIRM is opened once, for the final run, with the instrument below unchanged. No one reads its tasks,
  labels or results before that run. Its result is reported whatever it is.

## Instrument (unchanged from heldout2 unless an amendment says otherwise)

Blind concern picker, blind caller that reads only the packets file (task text plus the real server
instructions and menu), recall grader and precision grader with planted controls and the same discard
rules, private scratch folders. Nulls at the layer's length: random from the chosen concerns, Core-always,
and 2,000 random draws for the covers-based recall.

## Bars on CONFIRM (all must pass)

1. Graded recall >= 0.95 overall.
2. Graded recall >= 0.90 in each class (recorded, transposed).
3. At most 2 irrelevant opened cards in every task (the precision guard that stops "open everything" from
   passing bar 1; unchanged from the first design).
4. Both nulls beaten on graded recall, and covers-based recall above the 95th percentile of 2,000 random draws.

Reported with every result: the Wilson 95% interval of recall. With about 100 items, an observed 0.95 has a
lower bound near 0.89; the claim will be "0.95 observed on an untouched set", never "true recall is at
least 0.95".

## Go rule before CONFIRM

A version goes to CONFIRM only when a fresh run on TUNE passes bars 1 to 4 and dev shows no regression
against v7 (dev recall not below 0.839). Otherwise iterate or stop.

## Levers allowed (content and the retrieval step, never the instrument)

- `when` lines rewritten from the symptom an agent sees before it fails, not the prescription.
- A risk-first step in the server instructions: the agent names what could go wrong in its plan before it
  opens cards.
- Card content gaps found on TUNE.
Each lever version is logged with what changed and its TUNE and dev numbers.

## Pools as sealed (recorded before the reviewer runs)

- `sealed/pool-A.json` (memory notes): 26 tasks, 13 recorded / 13 transposed, 75 must_surface, 2 empty;
  sha256 `440ae3400833cc7e31a24b63eaa7eb6d39c9354ad1a44319fcb26baad24a2703`.
- `sealed/pool-B.json` (owner workstreams): 26 tasks, 13 / 13, 75 must_surface, 1 empty;
  sha256 `8434e8bf40ae448d454c611ced760609f530547ccb8d5fb9bb2874ba66059744`.
- `sealed/pool-C.json` (Earned Green run records): 14 tasks, 7 / 7, 39 must_surface, 1 empty;
  sha256 `00b26459259d7450e42d0267012b82c6c6a258e735e739b995236433b2ffde1c`.

## Amendments

1. (2026-09-28, before the reviewer runs and before any retrieval run.) The reviewer may also propose gold-label
   corrections: remove a must_surface item that does not directly address the recorded failure (or move it to
   acceptable), or add an inventory item that directly addresses it, each with a one-line reason. It stays
   blind to Knowledge/ and the cards, so a correction cannot favour the layer. Corrections and drops are applied
   by script into new files; the pools stay unchanged; the script's log lists every change.

## Sets as built (2026-09-28, before any agent sees either)

Blind review (`sealed/review-pools.json`, sha256 `b755fac2a85147c95246141dd4f5a763b821649980ebf8e4557a3975718a7730`):
0 duplicate incidents, 0 drops, 3 must_surface items moved to acceptable, 2 task texts rid of Earned Green
vocabulary. `make_sets.py` (seed 20260928, stratified pool x grounding; log `make-sets-log.json`):

- TUNE `sealed/eval-tune.json`: 22 tasks (11 recorded, 11 transposed), 65 must_surface, 1 empty;
  sha256 `465b4e9b15b151996c9cd7a1254bf5c40df103a9792ddeea6f4d4e9815615f1b`.
- CONFIRM `sealed/eval-confirm.json`: 44 tasks (22 recorded, 22 transposed), 121 must_surface, 3 empty;
  sha256 `0b3abd642031219b193bd4e72aa3b81356073653077a8eb1e245f00ae469e54c`.

Bar 1 on CONFIRM therefore means at most 6 of 121 items missed (115/121 = 0.950, Wilson 95% lower bound
about 0.90). Only the lead's scripts touch `eval-confirm.json` before the final run: they read hashes and counts,
never contents.

2. (2026-09-28, before any TUNE or CONFIRM run.) Instrument made concrete. Caller packets come from the real
   path (`eval_graded.py caller7`): the MCP server's INSTRUCTIONS and the installed skill's steps verbatim, and
   per task exactly what `eg_check_plan` returns at scope portable, the task text standing in for the draft plan.
   So a lever in the server text, the skill or the menu reaches the caller unchanged (heldout2 used a simulated
   menu). Bars are computed by `retrieval-095/bars095.py`, validated on the spent heldout2-v7 run: it reproduces
   bars.py's recall (21/36; recorded 12/20, transposed 9/16), irrelevant counts, covers and discards exactly.
   The v7 baseline on TUNE runs after the post-batch-2 card re-sync, on a build with `knowledge check` at 0.

3. (2026-10-01, after tune-v7 and tune-v8, before any later TUNE run and before CONFIRM.) The recall
   grader's unrelated control is the fixed off-topic text (the one the precision control already uses)
   instead of a random current card outside the chosen concerns. In tune-v7 and tune-v8 that random card
   (definition-profile-deep-implementation) stated a tune-10 must item about model resolution, so a correct
   grader failed the control and tune-10 was discarded twice. The restating control and the discard rule
   are unchanged. tune-v7 and tune-v8 stand as scored (tune-10 discarded in both).

4. (2026-10-01, after tune-v10, before any v11 run.) Owner decision: redesign the retrieval step to the
   state of the art (retrieval-095/SOTA-RESEARCH.md, verified in SOTA-RESEARCH-verification.json), one lever
   under "the retrieval step". v11: every current portable card carries 10 to 20 situations (moments before its
   failure, in several domains), written blind to every eval set and filtered by an independent check; a new
   eg_retrieve tool takes the agent's queries (the task, one per named risk, one imagined failure report),
   runs BM25 over every card's situations and text per query, fuses the rankings with reciprocal rank fusion
   (k = 60) and returns the top 30; the agent marks every returned card yes, maybe or no and opens yes and
   maybe. The caller becomes two-turn (queries, then judgement over what the server returned); the server step
   between the turns is run by script, deterministic. Misses are reported as not retrieved or retrieved but
   judged no. Graders, controls, bars, sets and the go rule are unchanged; CONFIRM is still opened once.

5. (2026-10-01, after v11 and the P2 offline check, before any v12 run.) v12 changes the retrieval step once
   more: no retrieval cut. The caller sees every current portable card (id, title, applies_when and summary),
   writes down three to six ways the task could go wrong first, then marks EVERY card yes, maybe or no and
   opens every yes plus at most two maybes. Reason: the offline check measured every retrieval variant here
   at a recall ceiling near 0.76 to 0.79 of covered items (BM25 top 30 42/63, top 50 50/63; embeddings alone
   30/63; hybrid 38/63), while v11's per-card judging lost no retrieved item. v12 is the third version under
   the stop rule (v10 no gain, v11 one item). Graders, controls, bars, sets and the go rule are unchanged;
   CONFIRM is still opened once.

6. (2026-10-01, after v12, before any v13 work.) Owner decision: v13 changes two things together, both named
   before the run. (a) Content: every current portable card's summary is rewritten to open with the moment
   before the failure (what an agent notices while planning or before calling work done, in general words),
   then what the card adds over its closest neighbour, keeping the card's point. Writers are blind to every
   eval set, every graded run and every diagnosis file (they read only the cards and retrieval-095/SUMMARY-BRIEF.md);
   an independent verifier checks each summary against its own card (no claim the card does not support, no
   fact of the old summary lost unless the card's do, check or limits state it, the brief's form) and failures
   are rewritten and re-verified. `knowledge check` stays at 0 problems. Because the summary is also part of the
   text the graders read, fidelity is the verifier's first test. (b) Selection: the v12 caller step, with one
   added rule: every yes names one of the task's written risks and, in one line, what the card would change in
   the work for that risk; a card with no such reason is maybe or no. Opening stays every yes plus at most two
   maybes, the caller batching stays as in v12 (same tasks per caller), graders, controls, bars, sets and the go
   rule are unchanged; CONFIRM is still opened once. Misses are reported as judged no, maybe not opened, or
   opened but not stated.

7. (2026-10-01, after v13, before any v14 work.) Owner decision: v14 changes one thing, the unit of
   guidance. Every current portable card that carries more than one idea (Knowledge/AUTHORING.md, "Splitting
   a card that carries several ideas") is split into one card per idea with the new `knowledge split`
   command, which moves the parent's items by index and refuses any loss. Which cards split is decided by
   two independent auditors per card (split only when both say so; a third breaks a disagreement), all blind
   to every eval set, graded run and diagnosis file, and to `covers`; writers of the new cards are blind the
   same way; `covers` are shared out afterwards by a separate agent that sees only the cards and the
   inventory statements; every resulting card passes an independent re-audit before `knowledge promote`.
   The split is applied to every multi-idea card, not only those behind a TUNE miss. Caller step, batching,
   graders, controls, bars, sets and the go rule are as in v13 (the caller and grader briefs also require
   reading every card in full). CONFIRM is still opened once. This is the last lever: if v14 does not raise
   TUNE recall over v12's 52/62, the push stops and the measured ceiling is reported.

8. (2026-10-02, after the push closed, before any v15 work; a scaling measurement, not a lever toward 0.95.)
   Question: can the catalogue an agent reads be cut to about a third without losing recall? v15 is v12's step
   exactly (CALLER9_DO, every card marked, every yes plus at most two maybes opened) with one change: each
   catalogue line carries only the card's id and its `when` line, no title and no summary (about 40 percent of
   today's 105,878 characters). Callers and graders are told to read everything in full and are asked
   afterwards whether they did; a caller that did not is re-run, as in v13. Batching, graders, controls, sets
   and bars are unchanged; compared with v12 (TUNE 52/62, dev 28/31) and v13 (50/62, 24/31) on the same items.
   Decision rule, fixed now: the shorter line ships as the default only if TUNE recall is at least 50/62 and
   dev at least 26/31 (within run-to-run variation of the best measured) and irrelevant cards do not rise by
   more than a third; otherwise the full line stays. CONFIRM stays sealed.

9. (2026-10-02, after v15, before any v16 run; a scaling measurement, not a lever toward 0.95.) Owner ruling:
   cards leave the task catalogue by placement (Knowledge/AUTHORING.md, "Where a card reaches an agent"): 26
   harness manual cards (two blind classifiers, 26 of 26 agreed), two basics (rule-verify-final-state,
   rule-no-completion-without-proof, delivered whole on page 1) and the cards the pre-submit gate fully enforces
   (two independent code auditors, both "full"; before the run both found all 20 candidates only partly
   enforced or not at all, catalogue-placement/gate-audit-A.json and -B.json, so no card is placed gate and
   `enforced` is empty in this run). v16 is v12's step on the catalogue as now served (eval_graded.py
   caller12): the task catalogue lines with title and summary, plus `basics` and `enforced` as page 1 carries them;
   the caller may open an enforced card. The graded list per task is the caller's opened cards, its enforced
   opens and every basics card (delivered to every agent). Batching as in v12, fresh blind picker, callers and
   graders; all read in full, asked afterwards, re-run if not. Decision rule, fixed now: the placements stand if
   TUNE recall is at least 50/62 and dev at least 26/31 on v12's items, and irrelevant cards the caller chose
   (basics left out, reported separately) do not rise by more than a third over v12 (TUNE 62, dev 59). Otherwise
   each missed item stated only by a placed card returns that card to the catalogue, and the result is reported.
   CONFIRM stays sealed.

10. (2026-10-02, after v16, before any v17 run.) v16 missed the TUNE bar by one item (49/62) and its callers
   opened the fewest cards of any run (TUNE 277 chosen against v12's 314). Two arms run at the same time, each
   with fresh blind callers and graders, one shared fresh blind picker, v12's batching:
   arm A (v17a, eval_graded.py caller13): harness manual out, the two basics back in the catalogue as ordinary
   lines (no basics block); arm B (v17b, caller12): v16's setup unchanged, a replicate.
   Decision, fixed now, on v12's items with the same bars (TUNE at least 50/62, dev at least 26/31, irrelevant
   chosen cards up by at most a third over v12, basics counted as chosen in arm A as v12 counted them):
   (a) the harness move stands if arm A passes; if arm A fails, every miss stated only by a harness card returns
   that card. (b) The basics block stays only if arm B passes and arm B's TUNE recall, pooled with v16
   ((49 + B) / 124), is no more than one item per run below arm A's (A/62); otherwise the basics go back into
   the catalogue as ordinary cards. Both results are reported whatever they are. CONFIRM stays sealed.

11. (2026-10-02, after v17, before any v18 run.) Every run since v16 chose fewer cards (277, 274, 255 against
   314 to 377), arm A included; the shared new text was a caller sentence on enforced cards although none exist.
   The product now names basics and enforced only when they are present (knowledge.placed_sentences). v18 is the
   final configuration exactly as served (eval_graded.py caller14: 144 catalogue cards, the basics block, no
   enforced sentence), fresh blind picker, callers and graders, v12's batching, all reading in full. Rule, fixed
   now: the configuration is confirmed if TUNE is at least 50/62 and dev at least 26/31 on v12's items and
   irrelevant chosen cards without the basics are at most a third over v12's (TUNE 52, dev 49). Reported with the
   pooled result of every run of this configuration (v16, v17b, v18). If it fails, the result is reported and the
   owner decides; no further lever is tried under this pre-registration. CONFIRM stays sealed.

## Stop rule

If three lever versions in a row fail to raise TUNE recall, or TUNE reaches its ceiling below 0.95, the push
stops and the owner gets the measured ceiling and the reason, not a lowered bar.
