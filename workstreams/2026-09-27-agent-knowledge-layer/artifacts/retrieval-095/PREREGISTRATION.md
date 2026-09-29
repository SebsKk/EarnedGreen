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

## Stop rule

If three lever versions in a row fail to raise TUNE recall, or TUNE reaches its ceiling below 0.95, the push
stops and the owner gets the measured ceiling and the reason, not a lowered bar.
