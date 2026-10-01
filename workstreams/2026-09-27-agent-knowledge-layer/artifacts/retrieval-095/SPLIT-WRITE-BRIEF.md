# Writing a split: one card per idea

Two independent auditors found that each card in your batch carries more than one idea: part of its
guidance is for a moment its title, summary and `when` line do not name, so an agent in that moment would
not open it. Your job is to write, for each card, the spec that `knowledge split` applies. The command moves
the card's own items by index and refuses anything that would lose one, so your work is to decide where each
item goes and to write the new title, summary and `when` line of each resulting card.

Each entry in your batch has the full `card` (with its `situations`) and the auditors' `decisions`, each
naming the ideas and which items belong to each. Where the auditors differ, choose the split that gives every
moment an agent would recognise its own card, without cutting one idea into its steps.

## The spec (one per card)

```json
{"parent": "<card id>", "cards": [
  {"id": "<card id>", "title": "...", "summary": "...", "applies_when": "...",
   "do": [0, 2], "check": [0], "limits": [], "claims": [0, 1], "situations": [0, 1, 2, 3, 4, 5]},
  {"id": "<new id>", "type": "<type>", "title": "...", "summary": "...", "applies_when": "...",
   "tier": "headline" | "supporting" | "reference", "concerns": ["<1 to 3 concern ids>"],
   "phases": ["<phases>"], "do": [1], "check": [1], "limits": [], "claims": [0],
   "situations": [6, 7, 8, 9, {"text": "..."}, {"text": "..."}]}
]}
```

- **The first card is the parent**, keeping its id, narrowed to the idea its title already names. Give its
  lists too (the indices it keeps), and rewrite its title, summary and `when` line so they no longer promise
  what moved out.
- **Every do, check, limits, claims and situations index** of the parent goes to at least one card. An item
  both ideas need may go to both. A do, check or limits item whose one sentence holds two ideas may be split
  as `{"from": <index>, "text": "<the part for this card>"}`: the text may only re-use what that item says,
  and a command in it stays exactly as written. Claims move by index only, never re-written: give a card
  the claims that support its own text.
- **New ids**: kebab-case, starting with the type's prefix (rule-, finding-, deadend-, lesson-, procedure-,
  tool-, definition-), not in `catalogue.json`, naming the idea.
- **Type and strength.** A new card proposes the parent's evidence strength, and its type must accept it:
  rule and procedure take stable-rule or mechanism; finding takes measured-positive, measured-null,
  inconclusive, unmeasured or external; dead-end takes measured-null, retracted-claim, operational-lesson or
  external; lesson takes operational-lesson; tool takes mechanism (and needs a tool block: `"tool": true`
  for the parent's, or, when the new card's command differs, its own block with the parent's fields, whose
  `cli` the card's own do items state word for word); definition takes stable-rule, mechanism or operational-lesson. A card with a measured
  strength (measured-positive, measured-null) keeps a claim from Runtime/stable/manifest.json or
  Runtime/stable/release-notes/.
- **Text.** Title at most 80 characters, naming the idea. Summary per SUMMARY-BRIEF.md: the moment first,
  then the point, at most 300 characters, no fact the card's own items do not state. `when` line: the
  moment, plainly, at most 230 characters. No dashes as punctuation, no links, nothing addressed to the
  reader. A digit only where the card's own items have it.
- **Concerns** from Knowledge/data/concerns.json (1 to 3 ids); **phases** from: orient, plan, implement,
  verify, report, handoff, configure, research.
- **Situations**: give each card the parent's situations that describe its own moment (by index). Each
  card needs 6 to 20; add new ones as `{"text": "..."}` (40 to 160 characters, one line, a moment just
  before this card's failure, in varied domains, no new fact) only to reach 6 or to cover the new card's
  moment.

- **Evidence and claims.** Every new card gives `"evidence_detail"`: the evidence for its own idea only,
  in one or two sentences, every fact of it carried by a claim on that card (the parent's detail is never
  copied). The parent may give one too, to drop what moved out. When a card's text states a fact no moved
  claim supports, add a claim `{"text": "...", "source": {"path": "...", "locator": "...", "quote": "..."}}`
  quoting the source word for word at its locator (the def or function for code, the heading for a
  document, the key path for JSON; never Research/, workstreams/, Evals/runs/, Shared/ or Knowledge/).

Do not write `covers` or `related`: the lead and the command handle them.
