# Lever v8: applies_when lines from the symptom an agent sees

Owner goal: an agent reading a menu of about 166 one-line `applies_when` entries at plan time must open
every card whose guidance fits its task. Measured on a tuning set, most misses were cards whose line did
not match how a task describes its situation. The guidance itself was there.

Patterns that made a fitting card be skipped (from the diagnosis; no task text is given to you on purpose):

1. Wrong vocabulary: the line names one kind of system (an API, a database, a cache, a scheduled job, a
   pipeline) while a task meets the same failure on a different surface.
2. Buried under a tool or the original incident: the line names an Earned Green tool, a benchmark family or
   the incident it came from, instead of the situation any engineer would recognise.
3. Prescription framing: the line says what to do ("when you must verify X") or uses one verb ("changing")
   that does not match how tasks phrase it ("adding a flag", "adding a field", "removing a path").
4. Fires only after results exist: the line describes reading results, while the agent reads the menu at
   plan time, before anything has run.
5. Gated on a word tasks rarely use ("high-risk", "critical") when the card applies more widely.

How to write each line:

- Start from the situation the agent can see in its task before it starts: the kind of work and the
  signal that this failure is possible. Plain words.
- Name the failure pattern itself, then two to four example surfaces from different domains, so the line
  matches tasks outside the card's original setting.
- When the card's advice matters while planning work whose results will be judged later, say that
  ("planning a comparison, a migration check or a report whose numbers ...").
- Name a tool only when the card is about using that tool, and then after the situation it serves.
- Never widen the line beyond what the card's own text supports: the line must stay true of the card.
  If the card is narrow, keep the line narrow and say so.
- One line, at most 230 characters. Plain words; no dashes used as punctuation; no AI phrasing.

What you change: ONLY the `applies_when` field of your own cards. Nothing else in the card.
