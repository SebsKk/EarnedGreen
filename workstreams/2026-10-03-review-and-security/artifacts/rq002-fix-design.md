# RQ-002 fix design and the two reopened RQ-001 items (build lead, 2026-10-06)

GPT's RQ-002 (reviews/gpt/findings/RQ-002.md) rejected the secret scan, the placeholder and personal data defaults, the SQL rules and the cards, with 7 findings (4 High). Its RQ-001 re-check closed 11 of 13 and reopened G-001-10 (verification gap) and G-001-12 (installed hook). Every finding is accepted. Binding design, following the owner rule that no list judges open content and that a list is used only for a really closed set:

## Secret scan (G-002-01, 02, 03, 07; also F-082 and the AI platform master false alarm)

- Spelling never proves a credential harmless (G-002-01). Provider shaped matches (webhooks, vendor keys) never take the placeholder filter. A value in a password position (database URL, password assignment) is not exempted by its phrase shape. Fictional fixture credentials are exempted only by explicit provenance: an allowlist entry with path, fingerprint and reason. To keep that cheap and honest, ship `secret_scan.py --allow <finding> --reason "<why>"` (or equivalent) that writes the entry for a finding the scan just reported, never in bulk. The AI platform's `DB_PASSWORD: 'fictional'` test value is the first real case: it stays a finding until such an entry is added.
- Parse, do not regex the value (G-002-02). For supported formats (Python via ast: assignments, keyword arguments, dict literals, parenthesised and concatenated string constants; JSON; YAML with unquoted scalars; .env; JavaScript and TypeScript through the tokenizer already in client_identifiers.py), reconstruct statically known strings and inspect credential contexts. Unsupported forms are reported as coverage limits, not silently passed. Name words are a signal combined with the value check, not a complete classification: a high entropy, credential shaped value under any name in an assignment is a candidate (bearer, sig, and names outside the vocabulary).
- Names by token boundaries (G-002-03, F-082): split identifiers into tokens (separators and camel case); a secret word must be a whole token or a compound ending in it (apikey, secretkey); authored and monkey do not match. No exception word list.
- Configured client domains win (G-002-07): an explicitly configured client domain blocks for every local part and every subdomain or private suffix declared; universal exemptions are limited to standards reserved names (RFC 2606 and 6761 domains) and exact published fixture values; ordinary local parts (noreply, git) and private suffixes are never universal exemptions.

## SQL rules (G-002-04, 05)

- No sanitizer from spelling (G-002-04): remove the uppercase mapping and uppercase argument sanitizers. A value counts as sanitized only when it provably comes from fixed trusted values (for example a lookup whose result is checked against or taken from a literal collection in the same function); anything else keeps its taint. Where proof is not possible in Semgrep, keep the finding (ERROR stays for route data reaching a query) rather than add an unsound sanitizer.
- Query use, not keywords alone (G-002-05): ERROR only when the SQL shaped tainted string reaches a database API of a supported driver (asyncpg, psycopg, sqlite3, SQLAlchemy text and execute, and their cursor and connection methods: a vendor defined API set, stated as the supported drivers). A SQL shaped tainted string whose sink is not a known driver API (logs, messages, repository helpers like read_multiple_records) is a WARNING, so helpers stay visible without blocking logs. Add log and display controls.
- State the limits in the cards: joined fragments and cross file helpers are outside the rules.

## Measurement (G-002-06)

Both bug back runners adopt the RQ-001 mechanism: one frozen snapshot, a green completed baseline, a named regression assertion that must turn red per mutation, infrastructure errors and unrelated reds reported apart, and an infrastructure failure control (scanner exits 127 with empty output) that must fail the measurement.

## Reopened RQ-001 items

- G-001-10: GPT may not read sealed evaluation sets, so ship an unsealed, independently invented regression suite for the behaviour scorer (its own public pairs, separate from the sealed calibration pairs) that proves location never scores, a command must fail on planted and pass on clean, and the three negative kinds score zero. The sealed pairs stay sealed for calibrating reviewers.
- G-001-12: closes when Stable 0.7.5 (Research/candidate-packages/2026-10-05-stable-0-7-5) is approved and promoted; its test_pre_push_hook.py runs the hook repo_setup installs.
