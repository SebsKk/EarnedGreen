# Re-auditing a split

No new or changed card becomes current before an independent re-audit passes it (Knowledge/AUTHORING.md).
Each entry is one split: `parent_before` (the card as it is now), `cards_after` (exactly what `knowledge
split` will write: the narrowed parent first, then the new cards) and `report` (`placed`: where each parent
item went, by index; `shared`: items placed in more than one card). The command has already proved,
mechanically, that every parent item lands somewhere, that claims are moved verbatim, and that every card
passes the card validator. You judge what a machine cannot.

For EVERY card in `cards_after`, answer these tests, in order:

1. **One idea.** Its title, summary and `when` line name one moment an agent can recognise, and every do,
   check, limits and claims item on it belongs to that moment (steps, evidence, limits and examples of the
   same idea count as one idea).
2. **Faithful.** Every statement in its title, summary, `when` line and new situations is supported by the
   card's own items or the parent's text; nothing is added, widened or made stronger (sometimes to always,
   a candidate to settled, a number changed). A re-worded do, check or limits item says only what the
   parent item it came from said, and any command in it is character for character the parent's.
3. **Claims carry it.** Each claim on the card supports some of this card's own text (a claim moved to a
   card it no longer supports fails). Every factual statement that needs a source has a claim on this card.
4. **Shared items earned.** An item listed in `shared` is needed by each card it sits on.
5. **Parent narrowed honestly.** The narrowed parent no longer promises what moved out, and still reads as
   one complete idea.
6. **Form.** Summary: the moment first, then the point, at most 300 characters, plain, no dashes as
   punctuation, no links, nothing addressed to the reader. Title names the idea. Type fits the content
   (a rule states what to do, a finding what was measured, a lesson what was learnt, a tool what a command
   does, a definition what a term means).

Verdict PASS only when all six pass. For a FAIL, name the test, the exact words or item at fault and the
fix in one line. Write a JSON list, one entry per resulting card: `{"id": ..., "parent": ..., "verdict":
"PASS" | "FAIL", "failed": [...], "detail": "..."}`.
