# RQ-002: audit the widened secret scan and the new SQL taint rules

Kind: review with verdicts. Requested 2026-10-05 by the build lead.

## Why this matters

The history measurement (artifacts/history-measurement.md) found that across six company repositories the only real defects our checks would have caught were committed credentials, and the secret scan missed 7 of 13. It also found the Earned Green Semgrep SQL rule raised false alarms on 6 of 60 clean changes. A fix round changed both. The secret scan runs before every push and in CI on every repository, and blocks; the SQL rule blocks in CI on lines a change adds. A miss here ships a live credential or an injectable query into code that holds client data; a false alarm teaches developers to skip the check.

Read first: `artifacts/fix-history-gaps.md` (what changed and the measurements), `artifacts/history-measurement.md` sections on secrets and Semgrep, `findings-ledger.md` rows F-017 to F-034 and F-074 to F-081, PLAN.md decision D6 and the owner rule on closed lists (no hand written list judging open content; first ask whether a list is the right mechanism, then whether its set is really closed).

## Scope

| Item | Files |
|---|---|
| Secret scan | `awbp/secret-patterns.json`, `awbp/secret_scan.py`, `awbp/tests/test_secret_scan.py`, bug backs `artifacts/fix-history-gaps-bugback.py` |
| Placeholder shape and personal data defaults | the same files; `email_block` and placeholder rules |
| SQL taint rules | `awbp/templates/sast/eg-semgrep.yml`, test targets `awbp/templates/sast/eg-semgrep.py`, bug backs `artifacts/fix-history-gaps-semgrep-bugback.py` |
| Cards | `Knowledge/data/cards/tool-secret-scan.json`, `rule-sql-from-bound-parameters.json`, `rule-fixtures-are-synthetic.json` |

## What to attack

1. Secrets that should be caught: build fictional credentials at run time in a copy outside every repository (never commit or print real ones) in many realistic forms: vendor keys in different files and languages, webhook URLs, secret-named assignments in Python, JavaScript, YAML, JSON, .env, shell, notebooks; getenv defaults; values split across lines or concatenated; names that hold a secret without one of the secret words. Report what is missed and whether the mechanism (vendor formats plus one secret-name rule with a value check) is the right general approach or needs another (for example verification against the provider, which we must not do with real values, or entropy with context).
2. False alarms: run the scan over current trees and recent ordinary changes of company repositories (read only, temporary clones) and count wrong blocks. The value check and the placeholder shape are heuristics; find ordinary strings they wrongly block and real secrets the placeholder shape now hides (the build notes a passphrase of that shape is no longer flagged).
3. SQL rules: Semgrep is not installed on Windows; a throwaway WSL or temporary virtual environment with semgrep==1.179.0 outside every repository is acceptable for this review (delete it after). Run `semgrep --test` in a copy of awbp/templates/sast, then the rules over the Python of the company repositories. Attack: injectable queries the taint rules miss (helpers across files, class attributes, query builders, string joins, f-strings assembled in pieces), and safe queries they flag. Is shape plus taint the right general mechanism here, and where does it need cross file data flow?
4. D6 and safety: can either change block a developer for something they cannot fix, or let CI pass silently when a step did not run?
5. Lists: inventory every list these rules use and say for each whether the set is closed, what breaks when an item is missing, and the general mechanism that should replace it.
6. Bug backs: do they put the bug back on a frozen copy, require a passing baseline and turn a named assertion red?

## What a verdict means

One line per item: `Verdict secrets: agree`, `Verdict placeholders-and-personal-data: agree`, `Verdict sql-rules: agree`, `Verdict cards: agree`, or `disagree`. Agree means ready to run on every product repository as configured, with no High finding open. Add the `Reviewer:` line. Write paths relative to a repository root or as <temp>/...
