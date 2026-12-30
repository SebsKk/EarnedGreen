# Card summaries, rewritten so an agent can tell when a card is for it

## Why

An agent working on a task sees the whole catalogue at once: for every card its id, title, `when` line and
summary. It reads all of them and decides, card by card, whether to open the card. A card it does not open
never helps. Agents most often skip a card because the summary describes the original incident or the fix,
and the agent does not recognise its own moment in it.

The way well-run agent platforms write such entries (tool descriptions, skill descriptions) is: say when to
reach for it, in the words of the person about to need it, then what it gives. This brief applies that to
the summary.

## What a summary must be

1. **Open with the moment before the failure.** The first clause says what an agent notices, plans or is
   about to claim, just before the failure this card prevents. Use general words that fit many domains
   (a report, a pipeline, a migration, a UI, a model call, a data job), not the original incident's domain,
   unless the card itself is narrow. Good openings sound like "About to call a change done because the
   tests pass", "A pipeline where every stage exists and passes its own tests", "Retrying a call that
   failed". Do not open with the fix, a rule name or the incident.
2. **Then the card's point.** After the moment, say what the card says to do or know, keeping the card's
   key facts.
3. **Keep every fact of the old summary**, unless the card's `do`, `check` or `limits` state that fact. A
   number, a name or a list in the old summary stays unless it is stated there.
4. **Add nothing the card does not support.** Every statement must be true of the card's own text (its
   title, do, check, limits, claims). Do not widen a narrow card: a card about an Earned Green tool or file
   stays about that tool or file, and says so.
5. **Differ from the closest neighbour.** Read the catalogue. If another card looks alike, the summary must
   make plain what this card says that the other does not.
6. **Not a copy of the `when` line.** The `when` line lists the situations; the summary joins the moment to
   the point. Different words, same card.
7. **Form.** At most 300 characters. One or two sentences. Plain words, readable at a glance. No dashes used
   as punctuation (no " - ", no en or em dash). No links. No instructions addressed to the reader such as
   "you must" or "always remember" (state what to do as the card's content: "Trace it end to end with a real
   input"). A digit is allowed only if the old summary already had that digit.

## What you produce

For each card in your batch: `{"id": ..., "summary": "<new summary>", "kept_facts": ["<each fact of the old
summary, and where it now is: summary, do, check or limits>"]}`. Write the list to the file your brief names.
Change nothing else. Do not edit any card file.
