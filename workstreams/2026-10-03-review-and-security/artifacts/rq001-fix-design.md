# RQ-001 fix design (build lead, 2026-10-05)

GPT's RQ-001 review (reviews/gpt/findings/RQ-001.md) rejected G3, G11, G6, G15 and the wiring. Every finding is accepted; this file fixes the design choices the builders must follow, so the fixes do not reintroduce closed lists judging open content (owner rule, 2026-10-05: a list is acceptable only where the set is really closed, and the first question is whether a list is the right mechanism at all).

## G3 client identifier check

- Parse, do not scan lines (G-001-02, G-001-01, G-001-07). Python through the standard library ast (expressions with source spans; a finding counts when its span overlaps added lines). JavaScript and TypeScript through a real tokenizer or parser if one is available without new heavy dependencies; otherwise the language is reported as unsupported for structural checks (a named warning, never a silent skip). Allow markers count only inside a real comment token of that language, with a reason.
- Drop the variable name vocabulary (G-001-03). CLIENT_WORDS and ID_SUFFIXES go. Identity comes from data, not names: a comparison, membership test, mapping key or switch case whose literal operand is a value in the repository's client inventory is a client branch, whatever the variable is called. Comparisons against literals not in the inventory are not judged by the check; the generality review lens covers unknown flows by judgement.
- The client inventory is the repository's declared set of our clients (ids, slugs, names, domains, tenant ids). That set is closed and ours, so a list is the right mechanism here, but it must be authoritative and fresh: the registry records its source (for example an export command from the database that owns clients) and its export date; an empty or stale inventory is reported as such on every run (a visible state, never a silent pass of the listed detector).
- UUID literals: no inference of fiction from digit diversity. Warn on UUID literals in production code; exempt only declared fixtures or explicit values with reasons.
- Validate every registry field; a wrong type is a named config warning, not an exception.

## G11 dependency name check

- Unchecked is never PASS (G-001-04, G-001-05): every error, cap, unparseable manifest and unsupported dependency surface becomes NOT CHECKED in text, JSON, gate and CI.
- Check effective resolution, not only new names (G-001-06): a dependency whose source changes into public registry resolution, or whose alias target changes, is looked up.
- Parse index URLs and compare hostnames exactly (no substring tests).
- Lookalikes from measured data, not a hand list (G-001-03): a dated snapshot of the most downloaded packages from a reproducible public source (PyPI: the monthly top packages dataset built from PyPI download statistics; npm: a dated snapshot from the registry's popularity data), stored with its source URL, retrieval date and size, plus the repository's own existing dependency names (a typo of a package you already use is the most likely mistake). The snapshot's age is reported; past a stated age the outcome says the corpus is stale. A refresh script ships beside it.

## G6 review record and G15 calibration

- check validates the whole stored record against the full schema; malformed records give review-record-unreadable, never an exception, exit 0 (G-001-08).
- rebind no longer makes a record current (G-001-09): the record keeps the reviewed hash; check compares it with the current diff and warns review-covers-older-diff with the files changed since, until a fresh review covers them. rebind only notes why the change moved.
- Calibration is judged by behaviour, not location (G-001-10): each planted case carries a hidden failing test; a planted finding counts only when its reproduce command fails on the planted case and the same command passes on the clean case. Location alone never scores. An unrelated nearby finding is a shipped negative case.

## Wiring and evidence

- CI compatibility (G-001-11): a capability missing from an older pinned Earned Green checkout is reported as unavailable in that release (notice, unchecked), not a failure; a missing checkout for a capability the caller opted into still fails.
- Pre-push (G-001-12): the hook that setup installs is a Stable file; G3 and G11 enter it through a Stable candidate with owner approval, and a test runs the hook that repo_setup itself installs.
- Bug backs (G-001-13): one frozen snapshot, its baseline must pass, each mutation must turn a named assertion red; setup or execution errors are reported separately and never counted as catches. Explicit Git Bash and LF bytes on Windows.
