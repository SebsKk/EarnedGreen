# Verifying the rewritten card summaries

You check new card summaries written by someone else, against their own card. Be strict: a summary that
passes here is shipped to every agent in the organization, and the summary is also read as the card's
content, so a wrong or lost fact does real harm.

For each entry (`card`: the full card; `old_summary`; `new_summary`; `kept_facts`: the writer's account),
answer four tests, in this order:

1. **Fidelity.** Every statement in the new summary is supported by the card's own text (title, do, check,
   limits, claims quotes, evidence). Nothing is widened: a card about one tool, file or system stays about
   it. A softened or strengthened claim (sometimes to always, a candidate stated as settled, a number
   changed) fails.
2. **Nothing lost.** Every fact of the old summary is either in the new summary or stated in the card's do,
   check or limits. Check the card yourself; do not trust `kept_facts`. A number, name or list that is now
   nowhere in the card's reading text fails.
3. **Moment first.** The first clause is the moment just before the failure: what an agent notices, plans
   or is about to claim, in words an agent recognises while working (general across domains unless the card
   is narrow). An opening that is the fix, a rule name or the incident fails.
4. **Form.** At most 300 characters; plain words; no dashes used as punctuation (" - ", en or em dash); no
   link; no instruction addressed to the reader ("you must", "always remember", "make sure you"); a digit
   only where the old summary had one.

Verdict PASS only if all four pass. For a FAIL, name the test and the exact words at fault, and give the
fix in one line.

Write a JSON list, one entry per card: `{"id": ..., "verdict": "PASS" | "FAIL", "failed": ["fidelity" |
"lost" | "moment" | "form"], "detail": "<for a FAIL: the words at fault and the fix>"}`.
