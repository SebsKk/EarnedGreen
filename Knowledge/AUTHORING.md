# Authoring knowledge cards: create, maintain, retire

For people and agents who write or fix the cards in `Knowledge/data/cards/`. To use the cards, read
[`README.md`](README.md) instead. Commands run from the root of the Earned Green checkout; write `python3`
where that is the name of Python 3.11 or newer.

A card is the source of truth in JSON (`Knowledge/data/cards/<id>.json`); every Markdown file, `index.json`
and `skill/SKILL.md` under `Knowledge/` is rendered from `Knowledge/data/` by `knowledge build`.
`knowledge check` enforces the mechanical rules (fields, quotes, hashes, links, runnable `awbp` forms).
This document covers the rest: the lifecycle, what makes a card change, the authoring checklist, the
independent re-audit, issues, and the maintenance round that ties them together. The checklist and the
hints below also live in `awbp/knowledge.py` (`CARD_CHECKLIST`, `HINT_RULES`), which copies them into the
round's briefs; `awbp/tests/test_org_knowledge_round.py` fails when the ids or titles here drift from it.

---

## Where a card's authority comes from

A card restates what an authoritative source says, and quotes it. Authority, highest first:
`Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the other
documents. `knowledge check` refuses claims quoting `Research/`, `workstreams/`, `Evals/runs/`, `Shared/`,
`Knowledge/` or the two `OPERATING_CONTRACT.md` files. So research never creates a current card by
itself: a measured result gets a card once the manifest records it, a tool once its code ships.

---

## The lifecycle

| status | meaning | served to agents | enters by | leaves by |
|---|---|---|---|---|
| `candidate` | not yet authoritative: a new card waiting for its first re-audit, or a card whose source is candidate-only | no (see below) | `knowledge new`, then status and strength set to `candidate` | the lead sets it `current` after a passing re-audit |
| `current` | applies now | yes | a passing independent re-audit | superseded or withdrawn |
| `superseded` | another card replaces it | no | `superseded_by` names the replacement | never (kept as history) |
| `withdrawn` | no longer true, and nothing replaces it | no | the reason and date in `evidence.detail` | never (kept as history) |
| `retired` | still true, but no longer needed with the current model or tools | no | a keep review verdict: `last_review` and the reason in `evidence.detail` | a later review revives it, with a check |

- **candidate.** The schema ties `status: candidate` to `evidence.strength: candidate`, so a new card
  states the strength it will carry in `evidence.detail` ("Proposed strength: mechanism."). `knowledge
  new <id>` writes an empty card with status `current`: set both fields to `candidate` before filling it.
  A candidate card is left out of `MENU.md`, `INDEX.md` and the `eg_check_plan` and `eg_find_guidance`
  menus (unless a caller asks for `include_candidates`), and no concern may name it as a lead card;
  `eg_search`, `eg_list_cards` and `eg_get_card(s)` still return it, marked candidate. The other use of
  the status: a card whose source is candidate-only (`Runtime/adaptive-modes.json`,
  `Router/catalog/adaptive-modules.json`) stays candidate until that source is promoted.
- **current.** A card becomes current only after an independent re-audit passed it (see below). The
  lead then runs `knowledge promote <card-id> ...`, which sets `status` to `current` and
  `evidence.strength` to the proposed value and removes the "Proposed strength" sentence (all named cards
  or none, each validated first), runs `knowledge check`, and the card goes out with the next build.
- **superseded.** When two cards say the same thing, or a newer card replaces an older one: first move
  anything true and missing into the replacement, then set `status: superseded` and `superseded_by:
  <replacement id>` (a current card), and repoint every other card's `related` and every concern's
  `lead` list at the replacement (the lead edits `concerns.json`).
- **withdrawn.** When a card is no longer true and no card replaces it (a result the manifest retracted
  with no dead-end card to carry it, a tool that was removed): set `status: withdrawn` and write
  "Withdrawn <date>: <reason> (<source>)." in `evidence.detail`.
- **retired.** When a keep review finds a card still true but no longer needed (the current model gets it
  right without the card, or its `retire_when` holds): set `status: retired`, `last_review: <date>` and
  write "Retired <date>: <why no longer needed> (<evidence>)." in `evidence.detail`. Reviving it needs a
  check that the failure came back. Safety, cost and verification cards are not retired this way.
- **Never delete a card.** Other cards, concerns, issues, run records and MCP callers cite card ids. A
  superseded or withdrawn card stays in `Knowledge/data/cards/` and keeps validating, so its claims must
  still resolve: when its source is gone, repoint each claim at where the removal is recorded (a manifest
  release delta) or at the promoted file's rollback copy under `Runtime/releases/<release>/rollback/`.

An edit to a current card is live for MCP callers as soon as the file is saved: the server reads
`Knowledge/data/cards/` on every call, while the Markdown files and the installed skills change only at
`knowledge build` and `knowledge install-skill`. So keep a round short, build only after every changed
card passed its re-audit, and never end a round with a card edited but not re-audited.

---

## What creates, changes or retires a card

| event | what shows it | what to do |
|---|---|---|
| A release is promoted: a new manifest release delta, a new or changed Core section | `knowledge check`: `uncovered:` lines (coverage) and drift on cards citing changed sections | a new card (candidate, re-audit, current), or a claim on an existing card, or an exclusion with a reason (lead); re-sync the drifted cards |
| The manifest retracts or narrows a measured result | drift on the finding's claims | narrow the finding to the new scope, or supersede it with a dead-end card (`retracted-claim`) |
| A research candidate package lands, not promoted | nothing | no card: `Research/` is not a source |
| A document is edited | broken (a quote gone) or drift (its section changed) | re-quote from the new text, or re-read and `ack` |
| Code changes | drift on claims whose symbol changed; the round's behaviour review for cards whose text names a changed symbol, flag or file | correct the card to the code, re-read even when no quote moved (C8) |
| A tool, flag or command is removed | broken (symbol gone) and the behaviour review | rewrite the card, or withdraw it when the tool is gone |
| Two cards turn out to say the same thing | hint H7, or a re-audit note | merge into one and supersede the other |
| One card turns out to carry several ideas | a re-audit note, or an agent in one of its moments not opening it | split it (below) |
| An owner ruling settles a disagreement | the issue it settles | update the cards citing the issue, then retire the issue |
| A tool defect is reproduced | a failing test or a re-audit | the lead opens an issue; cards that depend on the defective path cite it in `limits` |
| A new flagship model, a quarter passes, or the same failure shows twice in real work | the keep review (below) | keep, change, retire or check each item; retire a card that is still true but no longer needed |

---

## The authoring checklist

Every card written or changed passes every item. The items come from the defects the independent
re-audits of card rounds 1 to 4 (2026-09-27 and 2026-09-28) found in cards whose fixers had already
checked them; the final re-audit of the 51 cards changed after their last re-audit found 15 that needed
fixes, most of them commands that did not run exactly as written (workstream
`2026-09-27-agent-knowledge-layer`).

- **C1. Quote at its locator.** Every claim's quote is verbatim at its locator. After a document edit,
  find the sentence again; when it changed, restate the claim from the new text and re-quote it, never
  keep the old claim by acking. Check: `knowledge check` prints no FAIL line naming the card.
- **C2. Narrowest locator.** A .md claim names the most specific heading, a .py claim the def, class or
  assignment (dotted for a method), a .ps1 claim the function, a .json claim the key path. A code claim
  never hashes the whole file. Check: no WARN line names the card, and the located section is the one
  that holds the quote.
- **C3. The quote carries the claim.** Each claim's quote alone supports all of its text (not half of
  it), and no two claims of a card share path, locator and quote. Check: read each quote without the
  card around it; hint H5.
- **C4. Commands run exactly as written.** Every command in do, check and the tool block was run as
  written, in a sandbox, from a folder outside the checkout for a portable card, and did what the card
  says. A .ps1 run is written `powershell -NoProfile -ExecutionPolicy Bypass -File
  <earned-green>/<script>`, and any pwsh form is written out whole, never as a word to swap in. A Python
  run is `python -B <earned-green>/awbp/awbp.py <subcommand>` (never a bare awbp, never python -m awbp).
  Every required argument is there (for example -TargetRepo, --valid-ref when history has one, an
  absolute path for a capture outside the repository). `"{python}"` is in double quotes. Check: the
  fixer's log lists each command with its exit code; hints H1 to H4.
- **C5. Numbers exact to the record.** Each number equals the value in the source the card names (the
  manifest release delta, or the run record it points to), with its n, the task named (not a family
  number) and the release; nothing rounded, nothing from memory. Check: find each number in the named
  source.
- **C6. Scope stated honestly.** scope is portable only when the card applies in any repository and its
  commands work outside the checkout; otherwise earned-green-internal. Behaviour that differs by mode
  (lite, advisory, standard, critical) or platform (Windows PowerShell 5.1 tested, pwsh untested, WSL)
  says which. Check: run the card's commands from a throwaway repository; look for mode and platform
  branches in the code.
- **C7. No overclaim.** Every only, every, all, never, always, refuses and fails is true on every code
  path, the edge cases included (an advisory task, a lite task, a missing file, a first run); measured
  and unmeasured are stated as the source states them. Check: read the code path behind each such word.
- **C8. Current behaviour.** The card states what the code does now. The code, not a document, decides
  what a tool does; after a code change, a card that paraphrases it is re-read even when no quote moved.
  Check: read the code behind each behaviour the card names; the round's behaviour review lists the
  cards to re-read.
- **C9. Right source for each fact.** Each fact is credited to the source that states it (a number only
  a run record gives is not credited to BENCHMARKS.md), and authority runs manifest, Core, code, then the
  other documents. Check: the named source contains the fact.
- **C10. Evidence label fits.** evidence.strength matches what the source records: measured-positive or
  measured-null only with a claim from the manifest, unmeasured for wired but never measured,
  retracted-claim for a withdrawn result; a card sourced from a candidate-only file has status
  candidate. Check: `knowledge check` enforces part of it; read the claims for the rest.
- **C11. One idea, linked.** Before writing a card, look for one with the same idea (`knowledge find`,
  the concern's cards, a shared covers entry). Merge into it or supersede one of the two; link close
  cards in related both ways; related and superseded_by point at current cards. Check: hints H6 to H8.
- **C12. Plain, self-contained text.** Plain words, no em dashes, no links outside claim sources, no
  vague reference (family 2, that day, regime 3: name the task), no text that instructs the reading
  agent, one idea per card. Check: `knowledge check` enforces links, vague references and agent-directed
  text; read for the rest.
- **C13. Names only what every checkout has.** do and check name only files present in a fresh clone:
  `knowledge check` validates those path names against the checkout it runs in, so a git-ignored file
  (Evals/local/...) passes where a run wrote it and breaks everywhere else. Check: hint H9; no named
  path sits under a folder .gitignore lists.
- **C14. Still needed on the current model.** The card names a failure the current model or tools still
  make, or an org fact a model cannot infer; a card the model now gets right without it, or one whose
  `retire_when` holds, is retired (still true, no longer needed), never kept by habit. Safety, cost and
  verification cards stay. Check: hint H10; `measured_on` and `last_review` on a card written or changed
  in this round. Every new card states `retire_when` (owner decision O7, 2026-10-04): a condition a keep
  review can test, never a date, such as a model shown to do the work unaided, newer research or a better
  approach superseding it, or a tool that now enforces it. `knowledge check` refuses a candidate card
  without it, and `promote` keeps it.

### Mechanical hints

`knowledge round` scans every current and candidate card for the patterns below (H1 to H4 in do, check
and the tool block, where commands live) and lists them per card as prompts to verify, never as
verdicts; a hint that is wrong is recorded as a false positive.

| hint | item | raised when |
|---|---|---|
| H1 | C4 | `powershell ... -File` without `-ExecutionPolicy Bypass` (fails under a Restricted policy on stock Windows) |
| H2 | C4 | `python <script>.py` without `-B` |
| H3 | C4 | a bare `{python}` (PowerShell reads it as a script block) |
| H4 | C4 | a script named by a checkout-relative path (`python -B awbp/...`, `-File tools/...`) on a card that never says to run it from the checkout root |
| H5 | C3 | two claims of one card share path, locator and quote |
| H6 | C11 | `related` names a card that is not current |
| H7 | C11 | two current cards share a `covers` entry and neither lists the other in `related` |
| H8 | C11 | a superseded card's `superseded_by` names a card that is not current |
| H9 | C13 | do or check names a file under `Evals/local/` |
| H10 | C14 | `retire_when` names a condition, to check against the current model and tools |

---

## Independent re-audit: nothing becomes current without it

No new card becomes current, and no changed card is built or installed, before an independent re-audit
passes it.

- **Who.** A fresh agent or person that did not write or fix the card, working from the re-auditor
  brief `knowledge round` writes. Read-only: it writes only its result file, never a card (not even
  `knowledge ack`, which rewrites the card), a document, code or `issues.json`.
- **What.** For each card: `knowledge check` shows no line naming it; each claim's located section backs
  the claim's text; the code behind every behaviour the card states was read; every command the card
  states was run exactly as written, in a sandbox (HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP and
  AWBP_ANCHOR_DIR in a private scratch folder; a throwaway repository as the target); every number was
  found in its record; the checklist was walked item by item.
- **Verdict.** A card is ok only when every step passed. A card the auditor could not finish is listed
  as `not_audited`, never ok: a mechanical check alone is not a pass. A command that fails as written
  fails the card, even when a corrected form works.
- **When it fails.** The card goes back to a fixer (only the failing cards), then to a new re-auditor. A
  fixer who disagrees with a finding records why, with a verbatim quote; the lead rules from the quotes.

---

## How big a card is

A card guides a real use case: a moment an agent meets in ordinary work, and what to do or know in it. It is
never a small detail of one technology or domain (which time zone "yesterday" means, decimals for money, one
command's flag): such details are examples inside the card whose moment they belong to. Before writing a card,
ask whether an agent would recognise its moment across many tasks; if only one kind of task would ever need
it, it is an example, not a card. The other bound is the next section: a card never carries two moments.

## Where a card reaches an agent (placement)

A card without a `placement` field is in the task catalogue, the list every agent reads for every task. Three
placements take a card out of it, because reading it there costs every task and buys nothing (owner ruling
2026-10-02):

- `harness`: the harness manual, how to run Earned Green's own commands and what its records mean. Agents read
  it with `eg_catalogue` section `harness` when they run the harness. A card goes here only when two independent
  classifiers, blind to how often agents opened it, both say it helps only someone operating Earned Green.
- `basics`: a rule or lesson that holds in every task, so choosing it from a list is wasted effort. Page 1 of the
  catalogue and every `eg_check_plan` answer carry each basics card's title, what to do and its checks. At most `BASICS_MAX` (4) cards.
- `gate`: the pre-submit gate checks the card's point, named in `enforced_by` (finding ids that must appear in
  the gate's source). Page 1 lists it in one line. Only when the gate enforces the card's whole point; a card
  the gate checks only in part stays in the catalogue.

`knowledge check` refuses an unknown placement, an explicit `catalogue`, a placed internal card, `basics` on
anything but a rule or lesson, `enforced_by` without `gate` (or the reverse), a finding id the gate never emits (a literal `"id": "<id>"` or `_warn("<id>", ...)` in its source),
and more basics than allowed. Placement never changes what a card says: `eg_get_cards` opens any card, and `eg_search` and `eg_list_cards` still find it (search marks its placement); only the catalogue, the `eg_check_plan` menu and `eg_retrieve` leave it out.

## Splitting a card that carries several ideas (C12)

An agent decides whether to open a card from its title, summary and `when` line. Guidance an agent needs
in a moment those three do not name is guidance it will not open, however good. So a card carries one
idea: one moment an agent can recognise, and what to do or know in it.

- **What counts as a second idea.** Part of the card's do, check, limits or claims would help an agent in
  a moment the title, summary and `when` line do not name. Not a second idea: the steps of one procedure,
  the evidence for the idea, the limits of the same idea, or examples of it.
- **How.** Write a spec and run `knowledge split <spec.json> --dry-run`, then without `--dry-run`. The
  parent keeps its id, narrowed to its first idea (cards, concerns and callers cite it); each other idea
  becomes a new card. Every do, check, limit, claim and situation of the parent goes to at least one card,
  by index: a claim moves verbatim with its hash; a do, check or limit item that holds two ideas is split
  as `{"from": <index>, "text": "<the part>"}`; a new card may add situations as `{"text": "..."}`, and a
  claim for its own text as `{"text": "...", "source": {"path", "locator", "quote"}}` (the command hashes the
  located section; the validator proves the quote is there). A new card states its own `evidence_detail`:
  the parent's describes ideas that stay behind, so it is never inherited. The
  parent's `covers` are shared out with none lost. Items placed in two cards are listed in the report as
  `shared`, for the re-auditor to confirm both need them. A new card carries the parent's tool block with
  `"tool": true`, or, when its command differs, its own block with the parent's fields and a `cli` its own
  do items state word for word.

```json
{"parent": "rule-verify-final-state", "cards": [
  {"id": "rule-verify-final-state", "do": [0, 2], "check": [0], "limits": [], "claims": [0, 1],
   "situations": [0, 1, 2, 3, 4, 5], "covers": ["..."]},
  {"id": "rule-record-check-environment", "type": "rule", "title": "...", "summary": "...",
   "applies_when": "...", "tier": "supporting", "concerns": ["false-completion"], "phases": ["verify"],
   "do": [1], "check": [1], "limits": [], "claims": [0], "situations": [6, 7, 8, 9, 10, {"text": "..."}],
   "covers": ["..."]}]}
```

- **What the command guarantees.** It refuses, and writes nothing, when a parent item is placed in no
  card, an index is out of range, a claim is re-written, covers are lost or invented, a new id exists, or
  any resulting card fails the card validator. The parent keeps its status, type, scope and strength; new
  cards take the parent's scope and are candidates proposing the parent's strength; every card is linked
  to the others in `related`.
- **Then.** The narrowed parent and the new cards go through the independent re-audit like any changed or
  new card; the lead runs `knowledge promote` on the new cards that passed, then check, build and
  install-skill.

---

## Issues (`Knowledge/data/issues.json`)

An issue records a disagreement between sources, or a reproduced tool defect, that a card has to live
with. Only the lead edits `issues.json`; fixers and auditors propose in their logs.

- **Open one** when two sources disagree and the cards must follow one of them (the manifest wins over
  documents), or when a reproduced defect changes what a card can say. Fields: `id` (`issue-<kebab-case>`),
  `title` (starting "Contradiction:" or "Defect:"), `detail` (each side and where it is stated, which
  side the cards follow and why, what would settle it) and `sources` (repository paths).
- **Cite it** from every card that depends on the disputed point: the issue id in `limits` or
  `evidence.detail`, with the side the card follows. `ISSUES.md` prints the ids so a reader can follow
  them.
- **Retire it** only when an independent check rules it resolved (the sources now agree, the defect is
  fixed with a test seen failing first, or an owner ruling is recorded and has landed): first correct
  every card that cites it (the round's work list names them under `cited_by`), then remove the entry
  from `issues.json` and archive it, with a `resolution` naming what settled it, the evidence and the
  date, in the round's log under `workstreams/`. An issue that says "owner decision pending" stays open
  until the ruling is recorded.
- The round lists every issue with the cards that cite it, and flags those whose sources changed since
  `--since`, for the lead to re-check.

---

## The maintenance round

```bash
python -B awbp/awbp.py knowledge round [--since none|<git-ref>|<previous round folder>] [--slices N] [--out DIR] [--keywords a,b]
```

Run it after a promotion, after a batch of code or document changes, and weekly (it is the card step of
`Claude/commands/weekly-hygiene.md`). It reads the checkout and writes only into `--out` (default: a new
folder under the temp directory); it refuses an `--out` inside `Knowledge/` or a folder that already
holds a round (exit 2). It prints where each file is:

- `worklist.json`: every `knowledge check` line, grouped by card (`broken`, `drift`, `warn`, with the
  exact lines), the coverage gaps (each assigned to the slice whose cards cite that file most, else the
  lightest), the lead's lines (generated and installed files, `concerns.json`, exclusions), the behaviour
  review and hints per card, every issue with `changed_sources` and `cited_by`, and the slices.
- `ROUND.md`: the lead's summary and steps.
- `S<n>-<types>-fixer.md` and `S<n>-<types>-reauditor.md` per slice: the checklist, the hard rules,
  the slice's cards and their items, and where to write the log and the result.
- `sources-snapshot.json`: the symbols of every source file, which the next round takes as `--since`.

The behaviour review compares the sources with `--since`: a previous round's folder (its snapshot), a
git ref (commits since it plus the working tree, read with read-only git), or `none` (no comparison).
From each changed file it derives the words a card would use: the defs, classes, assignments and
functions that changed (names of at least 4 characters with an inner underscore, dash or capital, so
`cmd_task`, `EXIT_CODES`, `Get-EGPython`), the command-line flags the file gained or lost, and the file's
name when anything outside those symbols changed (always for a document); a new file gives its name, a
deleted one its name and its symbols. These match card text as whole words, case-sensitively;
`--keywords` adds words matched as case-sensitive substrings. Slices follow card type order (rule,
finding, dead-end, procedure, lesson, tool, definition), are contiguous, and are balanced by weight (one
per card, plus one per check line, hint and behaviour review); `--slices 0` makes one per about 15 cards
with work, at most 12.

The round, step by step:

1. The lead runs `knowledge round` with `--since` the previous round's folder (or a git ref, or `none`).
2. One fresh agent per slice works from its fixer brief. Slices share no card, so they run in parallel.
   Fixers edit only their cards, run what they state, never build, never use git, and log every card.
3. A different fresh agent re-audits each slice from its re-auditor brief.
4. Failing cards go back to a fixer and then to a new re-auditor, until every card passes or the lead
   rules on a recorded disagreement.
5. The lead handles what no fixer may touch: the lead-only lines, issues, exclusions, concerns' lead
   lists, the fixers' proposals, and new cards from candidate to current.
6. The lead runs `knowledge check` (no broken, no drift), `knowledge build`, `knowledge install-skill`,
   `knowledge check --installed-skills` and `python -B awbp/tests/run_all.py --only knowledge`, then logs
   the round in the workstream.

## Keep review

Only useful cards, skills and practices stay. The keep review asks of everything Earned Green puts in front
of agents (cards, the skill, Core pages, MCP tools, harness commands, hooks, commands) whether the current
model still needs it. It reuses what the repository already measured and never starts a measurement campaign.

- **When.** A new flagship model; once a quarter otherwise; the same failure seen twice in real work.
- **Plan.** `knowledge review --model <model> --since <previous review folder> --out <new folder>` lists every
  item with its content hash, whether it is protected, the evidence lines in BENCHMARKS.md, CAPABILITIES.md
  and the release notes, the current cards that name it, and signals (a measured-null or retracted card names
  it, a `retire_when` is set, no evidence either way). Items the previous review judged and that did not
  change are carried; a new model, or `--full`, works every item. It writes `inventory.json`, `REVIEW.md` and
  two briefs, and changes nothing else.
- **Verdicts.** One drafting session follows `DRAFTER-BRIEF.md` and writes `verdicts.json` (keep, change,
  retire, check). A fresh session that did not draft follows `CHECKER-BRIEF.md` and writes `check.json`. The
  lead applies only verdicts the checker agrees with; a disagreement goes to the owner.
- **Evidence, cheapest first.** What the repository already measured, on the item's own scope (never re-run);
  then common sense and outside sources (does the current model do it unaided?); only for a check verdict, a
  small check: one real task with the item and once without, decision rule written first, at most 3 runs per
  review, and a tie retires prose but keeps enforcement.
- **Fixed rules.** Safety, security, cost, spend and verification controls stay unless something else enforces
  the same thing. Before a retire, name every dependent. Anything another repository or the hosted service
  uses is changed only with a regression test of that path, before and after.
- **Applying.** A card becomes `retired` (C14) through the normal round and re-audit; code, Core and the skill
  change through a Stable candidate, all removals of one review in one candidate. The review folder is kept
  with the workstream; the next review takes `--since` it.

## Commands

| command | does |
|---|---|
| `python -B awbp/awbp.py knowledge check` | lists broken, drift, coverage and generated problems, then WARN lines; exits 1 on any problem |
| `python -B awbp/awbp.py knowledge hash <path> "<locator>"` | prints the section hash to store in a claim |
| `python -B awbp/awbp.py knowledge ack <card-id>` | re-hashes a card's claims after its sources were re-read, prints each changed section, rewrites the card in canonical form |
| `python -B awbp/awbp.py knowledge new <card-id>` | writes an empty card (set it to candidate before filling it) |
| `python -B awbp/awbp.py knowledge split <spec.json> [--dry-run]` | splits a card carrying several ideas into one card per idea; refuses and writes nothing when anything would be lost |
| `python -B awbp/awbp.py knowledge promote <card-id> ...` | makes re-audited candidates current with their proposed strength (all or none) |
| `python -B awbp/awbp.py knowledge round ...` | writes the round's work list and briefs, outside `Knowledge/` |
| `python -B awbp/awbp.py knowledge review --model <m> --since <folder> --out <folder>` | writes the keep review's inventory and briefs, outside `Knowledge/` |
| `python -B awbp/awbp.py knowledge build` | renders `Knowledge/`; broken data blocks it (the lead's step) |
| `python -B awbp/awbp.py knowledge install-skill` | refreshes the installed skill for Claude Code and Codex (the lead's step) |
