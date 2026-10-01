# v11: situations for each card

Each current portable card gets a `situations` field: a list of 10 to 20 short strings. A search engine
matches an agent's task text, its named risks and an imagined failure report against these strings, so
each one must read like something an agent would actually write about its task BEFORE the card's failure
happens. This is document expansion (Re-Invoke, Toolshed, HyPE, doc2query in SOTA-RESEARCH.md).

How to write them:

- Read the whole card first. Every situation must be one the card's own guidance really addresses. Do not
  widen the card; a narrow card gets narrow situations (fewer is fine, at least 6).
- Spread across domains: the same failure in a web app, a data pipeline, a CLI tool, a model or prompt
  evaluation, a migration, a report, infrastructure, a mobile app, an ML benchmark, documentation. Use the
  vocabulary engineers in each domain would use.
- Mix forms:
  - task phrasings ("add a retry to the upload client");
  - risks an agent names ("the old rows might not match the new format");
  - failure reports written after the fact ("the job reported success but wrote zero rows").
- Concrete nouns and verbs. No Earned Green tool names unless the card is about that tool. No card ids, no
  rule wording copied from the card, no generic filler ("be careful", "best practice").
- One line each, 40 to 160 characters, plain words, no dashes used as punctuation.
- Do NOT write situations from any evaluation task. You must not open anything under
  workstreams/2026-09-27-agent-knowledge-layer/artifacts/sealed/ or graded/, or any retrieval-095
  diagnosis, choices, tasks-only or eval file. Situations come from the card and your own knowledge of how
  this failure shows up in real work.

Add the field right after `applies_when`, change nothing else in the card.
