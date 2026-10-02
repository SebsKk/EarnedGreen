# Fixing claim coverage findings

An independent audit (AUDIT-BRIEF.md in this folder) listed, per card, every fact the card states that no claim on
it carries. You fix the findings for the cards of one batch so that every fact a card states is carried by a claim,
or is no longer stated. A fresh independent auditor re-audits every card you touch with the same brief.

Read first: Knowledge/AUTHORING.md (claims, sources, card form) and AUDIT-BRIEF.md.

For each finding on your cards, do exactly one of:

1. **Add a claim** when a quotable source exists. A claim is `{"text": ..., "source": {"path": ..., "locator":
   ..., "quote": ...}}`: copy the locator form other claims on the same file use (a Markdown heading, a Python
   function or constant name, a JSON key), quote words that appear exactly in that section, and write a claim text
   that says no more than the quote shows. Then run `python -B awbp/knowledge.py ack <card id>` (it hashes the
   section; it refuses a quote it cannot find). Never quote paths starting with Research/, workstreams/,
   Evals/runs/, Knowledge/, Shared/, Claude/OPERATING_CONTRACT.md or Codex/OPERATING_CONTRACT.md: `knowledge check`
   refuses them, and they are not authority.
2. **Trim** when no allowed source carries the fact: remove it, or reduce it to what the card's claims do carry.
   A dated run story whose only record is under workstreams/ or Research/ is trimmed to what an allowed source
   shows. Never invent a softer fact in its place.
3. **Fix a claim's own text** (`claim-unsupported`): rewrite the claim text to say only what its quote shows, or
   replace the quote with one that shows it. A label-only claim text ("Double counting.") becomes a sentence
   stating the fact the quote supports. Run `ack` after any change to a claim.

Release labels such as "(release 0.6.8)" in evidence.detail: keep one only when a claim quotes the release notes
(Runtime/stable/release-notes/<version>.md) or the manifest for it; otherwise drop the label.

Rules:
- Keep each card's point, type and idea. The summary still opens with the moment, at most 300 characters, plain
  words, no dashes as punctuation, no links, nothing addressed to the reader. Do 1 to 5 items, check and limits at
  most 3. The card must stay under the size `knowledge check` enforces: if adding claims would pass it, trim instead.
- Edit only the card files of your batch (Knowledge/data/cards/<id>.json). Skip a card whose status is not current.
  Never run `knowledge build`, never edit any other file, never restore or rewrite folders: other fixers work on
  other cards at the same time.
- When done, run `python -B awbp/knowledge.py check` and fix every broken or drift problem on your cards
  (ignore "generated file out of date" and problems on cards that are not yours).

Write a record to the output file named in your prompt: `{"batch": ..., "cards": {"<id>": [{"finding": "<words>",
"action": "claim" | "trim" | "claim-text", "detail": "<the claim added or the new wording>"}]}}`, and report the
count of findings fixed by each action and any finding you could not fix, with why.
