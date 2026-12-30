# Card writer W2 log (2026-10-04)

Scope: the W2 card list from the lead's brief after the Stable 0.7.4 promotion. I edited only the ten card files named below under Knowledge/data/cards/. No other card, no build, no install-skill, no promote, no git, no paid calls, no agents.

Inputs read in full: Knowledge/AUTHORING.md, artifacts/synthesis.md (card tables and the items G3, G5, G6, G17, B5, B6, T9, T16, T17 they cite), Setup/review-and-security-sources.md, Runtime/stable/release-notes/0.7.4.md. Code read for claims: awbp/red_on_base.py, awbp/test_integrity.py, awbp/secret_scan.py, awbp/secret-patterns.json, awbp/pre_submit_gate.py (_secret_scan), Core/policies/generalization-assurance.md.

## Duplicate search (C11)

`python -B awbp/awbp.py knowledge find` on each idea, plus a grep of all cards for ImpossibleBench, special casing, mutation and the related ids. No card carries the same idea, so nothing was merged:

- procedure-agent-code-review: nearest are rule-independent-grader-for-judgement and lesson-check-author-without-your-reasoning (who grades, who writes checks), not the review method.
- deadend-agents-edit-tests-and-special-case: rule-protect-existing-test-files is the harness rule inside an awbp task; lesson-attack-the-suite-with-a-witness is one internal run. Neither states the measured failure. Linked, not merged.
- rule-bug-fix-carries-red-on-parent-test: lesson-check-must-be-seen-red and definition-vacuity-gate are about any new check seen red; this card is the bug fix moment and the standalone command. Linked.
- finding-mutation-beats-coverage: definition-necessity-probe explains hunk revert versus mutation for awbp probe; this card is the outside evidence on coverage versus mutation. Linked.
- rule-no-client-identifiers-in-code: rule-hardcoded-constants-traceable covers true constants; the client fact is a separate moment (now linked both ways).
- rule-fixtures-are-synthetic: rule-never-expose-secrets covers credentials only. Linked.

## New cards (status candidate, evidence.strength candidate, retire_when set)

| Card | Proposed strength | Quotes |
|---|---|---|
| procedure-agent-code-review | stable-rule | sources page section 1 (SRC-01, 03, 04, 05, 08, 09, 10, 11, 12, 13); release 0.7.4 O3 and O5 |
| deadend-agents-edit-tests-and-special-case | external | sources page section 2 (SRC-14, 15, 16, 17, 18); awbp/test_integrity.py RULES; release 0.7.4 (frozen test changed through the shell) |
| rule-bug-fix-carries-red-on-parent-test | mechanism | SRC-12, 19, 20, 21; awbp/red_on_base.py bug_fix_reason and _verdict |
| finding-mutation-beats-coverage | external | SRC-22 (the "a coupling effect for 73% of real faults" line, as the S3 re-audit asked), 23, 24, 25 |
| rule-no-client-identifiers-in-code | stable-rule | SRC-44 Twelve-Factor, SRC-16 hard-coding definition, Core generalization-assurance Suspicious patterns, awbp/secret_scan.py find_personal_data, awbp/secret-patterns.json personal_data/client_registry/rule |
| rule-fixtures-are-synthetic | mechanism | awbp/secret-patterns.json personal_data/about, awbp/pre_submit_gate.py _secret_scan, awbp/secret_scan.py main, release 0.7.4 pre-push item, SRC-31 CWE-200 rank 20 |

Notes on sources:
- The synthesis row for deadend-agents-edit-tests-and-special-case also listed the Sonnet 4.5 card section 6 and Opus 5.5 card 6.2.1 and 6.2.2. Those rows are on the sources page's Not admitted list, so the card quotes only the Claude 4 card and says so in evidence.detail.
- procedure-agent-code-review: the claude-code-security-review confidence threshold is not admitted (Not admitted item 3), so the card quotes only the README's prompt injection line. No shipped review command, gate warning or record check exists yet (G6 unbuilt); the card says so in evidence.detail and limits.
- rule-no-client-identifiers-in-code: the "shipped G3 check" in the synthesis row does not exist. The card quotes the shipped client registry warning in secret_scan.py instead and states that the blocking check is unbuilt.
- rule-bug-fix-carries-red-on-parent-test: the Earned Green diff derived oracles 9 of 9 figure was not found in BENCHMARKS.md or the release notes in that form, so the card does not cite it.

## Changed cards (last_review 2026-10-04, re-read and acked)

- deadend-model-review-not-certifying: absorbed the review precision and recall facts: single pass recall 23.18 (SWR-Bench) and 27.01 percent (CR-Bench), Reflexion loop 32.76 percent with signal to noise 5.11 to 1.95, aggregation +118.83 percent, functional change recall 40.72 percent, best filtered precision 75 percent against Google's under 10 percent effective false positive bar (Tricorder), Claude Code Review always neutral, Beko closure time, and the FabrikamAirflow 5 fails and 1 pass on one commit (release 0.7.4). 10 new claims, summary and detail updated, one do item (review stays advisory, a finding blocks only as a failing test), limit 2 replaced (the secondhand judge figures it repeated are still in detail and claims), two situations, related procedure-agent-code-review, retire_when added. Still one idea: a model approval is not a gate.
- rule-hardcoded-constants-traceable: a first do item separates per client or per deploy values (configuration) from true constants; claims SRC-44 Twelve-Factor and SRC-65 ruff PLR2004 (labelled opinion, as the S1 rule requires); limit says no lint template ships; related rule-no-client-identifiers-in-code.
- rule-test-inputs-beyond-discovery: do item 4 names the T9 categories (parsers, serializers, money, dates, data transforms) and Hypothesis or fast-check; claims SRC-26 (50 times as many mutants) and SRC-27 (PBT-Bench recall 42.1 to 83.4 percent); limit; related finding-mutation-beats-coverage.
- rule-independent-evaluation-fixtures: new do item offers the held out pattern to host repositories (T16). The synthesis asked for the Sonnet 4.5 card's fuzzed copies quote; that row is not admitted, so the card quotes the Claude 4 card's held out tests detector (SRC-16) and SpecBench (SRC-28) instead. Limit: where a held out suite lives is open, no template ships. Related deadend-agents-edit-tests-and-special-case.

## Commands run as written (C4)

Sandbox: HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP, TMP and AWBP_ANCHOR_DIR in a private scratch folder; throwaway git repositories outside the checkout.

| Card | Command | Result |
|---|---|---|
| deadend-agents-edit-tests-and-special-case | `python -B <earned-green>/awbp/test_integrity.py --base main` on a branch that removed assertions and a test | exit 1: FAIL assertions-removed, FAIL test-count-dropped, WARN test-file-edited, WARN test-without-assertion |
| rule-bug-fix-carries-red-on-parent-test | `python -B <earned-green>/awbp/red_on_base.py --base HEAD~2 --require-red` on a fix with a reproducing unittest file | exit 0: red on old code by assertion; with `--labels bug --title "fix: add sums"` also exit 0 |
| rule-no-client-identifiers-in-code, rule-fixtures-are-synthetic | `python -B <earned-green>/awbp/secret_scan.py --diff main --only personal-data` with .agentic/client-registry.json, a fixture holding a real domain email, and a branch on the client name | exit 1: BLOCK email in fixtures/users.json; WARN client-name in pricing.py and in the registry file itself |

Observed while running, recorded in the red on parent card's limits: with no pytest project detected, red_on_base runs a Python test file as `python3 <file>`; a unittest file without `unittest.main()` then runs no test, exits 0 and reads as "green on old code". A pytest project in the sandbox could not run because the sandboxed APPDATA hid the user site packages (pygments missing), a sandbox artefact. For the lead: the unittest case may deserve an issue (a file that runs zero tests counts as green rather than could not run); I did not open one. Superseded 2026-10-04 (fix-cards-W2W3.md): pre_submit_gate._test_command now runs such a file under unittest or pytest, never as a plain script, so no issue is needed and the card's limit was restated.

## knowledge check

`python -B awbp/awbp.py knowledge check`: no broken or drift line names any of my ten cards. Remaining lines (8 broken, 2 drift) are tool-bootstrap-init, tool-agentic-dispatcher, rule-eg-model-mapping-changes-gated and tool-promote-and-rollback, outside my list. The coverage line for Runtime/stable/release-notes/0.7.4.md is gone: procedure-agent-code-review, deadend-agents-edit-tests-and-special-case, rule-fixtures-are-synthetic and deadend-model-review-not-certifying now cite it.

## Backlinks wanted on other cards (not edited by me)

- lesson-independent-audit-finds-defects: add procedure-agent-code-review to related.
- finding-council-beat-reviewer-not-solo: add procedure-agent-code-review.
- rule-protect-existing-test-files, rule-never-weaken-checks, lesson-attack-the-suite-with-a-witness: add deadend-agents-edit-tests-and-special-case.
- lesson-check-must-be-seen-red, definition-vacuity-gate: add rule-bug-fix-carries-red-on-parent-test.
- definition-necessity-probe, lesson-check-must-be-seen-red: add finding-mutation-beats-coverage.
- rule-classify-open-or-closed-world: add rule-no-client-identifiers-in-code.
- rule-never-expose-secrets: add rule-fixtures-are-synthetic.

## Left

- Independent re-audit of all ten cards, then `knowledge promote` on the six candidates (lead).
- The backlinks above (owners of those cards).
- The G3 blocking check and the G6 review command are unbuilt; when they ship, rule-no-client-identifiers-in-code and procedure-agent-code-review need their claims moved to that code (both retire_when conditions name it).
