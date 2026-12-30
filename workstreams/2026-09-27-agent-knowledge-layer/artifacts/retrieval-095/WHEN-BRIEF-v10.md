# Lever v10: a second, targeted pass on applies_when lines

Context: v8 rewrote every line from the symptom an agent sees, and it helped. Measured on a tuning set,
lines that converted added a symptom the agent can feel while planning, for example "could pass as
success", "may only run when someone calls it by hand", "make the work and decide if it is good". Lines
that only added nouns, or kept the original incident's framing, did not convert.

This pass changes a line ONLY when one of the patterns below applies. A line that already leads with a
felt symptom, covers its card's full scope and says what it adds over its closest neighbour stays as it is.

1. Leads with nouns, not a symptom: rewrite so the first clause is what the agent notices or fears while
   planning; nouns come after, as examples.
2. Covers changes but not additions: a card about effects on dependants must also fire when something is
   added (a flag, a field, a column, an endpoint, an option), not only renamed, removed or reshaped.
3. Names the code unit instead of who uses the output: say whose real use is at stake (a user, a report,
   a downstream job), not only "function, endpoint, query".
4. Misses the gap between "exists in code or docs" and "shows in the real output or real run".
5. Names input or output nouns where the real risk is that errors are silent: say "errors could be
   swallowed, shown as empty or as unavailable", not "file, API, database".
6. Misses restoring, copying or replaying older state over newer state, where the card covers it.
7. Keeps the original incident's scope on a lesson that is general.
8. States the fix instead of the trigger the agent sees while planning.
9. Two cards look alike on the menu: each line must say what that card adds that its closest neighbour
   does not, in a few plain words.

Rules from the first pass still hold:
- the line must stay true of the card's own text, and narrow cards stay narrow;
- one line, at most 230 characters;
- plain words, no dashes used as punctuation.

Change ONLY applies_when.
