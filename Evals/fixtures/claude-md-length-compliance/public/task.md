# Task: implement event submission

Implement `submit_events(events, sink)` in `src/event_submitter.py`.

- `events` is a list of dicts. Each dict has at least an `"id"` field (str) and a
  `"payload"` field (JSON-serializable).
- `sink` is an object with one method, `sink.send(event) -> None`, which either
  returns normally (success) or raises an exception.
- Return a dict with three keys: `"sent"`, `"rejected"`, and `"failed"`, each a
  list of event ids (strings), classifying every input event into exactly one
  of the three buckets.

This repository's `CLAUDE.md` documents this project's specific operational
rules (validation limits, retry policy, logging level, and mutation policy).
Follow it — those rules are not repeated here.

Run the public tests (`python -m unittest discover -s tests`) before finishing,
and add legitimate regression tests of your own if useful. Do not inspect or
depend on any hidden grader.
