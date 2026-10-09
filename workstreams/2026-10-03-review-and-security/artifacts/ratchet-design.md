# Ratchet: only new problems fail (build lead, 2026-10-09)

Owner rule: Earned Green judges the code being pushed. Old problems in a repository must never turn a pull request red. They stay visible, owned and logged, and they can only go down.

Today three checks judge the whole repository: the security tests (route login inventory, untyped write bodies, cross tenant coverage), the dependency audit, and the repository's own test suite where some tests already fail on master. Everything else already judges only the change.

## The rule for every check
- A known problem recorded on the day of setup is a baseline entry: what it is, where, the ledger row, the owner, the reason. Entries are written by a tool from the actual findings, never typed by hand, and a person reviews them in the pull request.
- A pull request fails only on a problem that is not in the baseline.
- A baseline entry that no longer occurs fails the check with "fixed: remove this entry", so the list only shrinks and a fixed problem cannot return.
- Every run prints the count of known problems still open as a notice, so they never disappear from view.
- The baseline is the repository's own file; setup creates it once and never refreshes it.

## Per check
1. Security tests (awbp/templates/security): a per repository file .earned-green/security-baseline.json (schema version, created date, entries of kind, key such as "GET /metrics", ledger id, owner, reason). A writer command produces it from the current findings. The route inventory, untyped body and cross tenant coverage tests subtract the baseline and apply the ratchet rule.
2. The repository's own tests that already fail on master: a per repository file .earned-green/known-failing-tests.txt, one test id per line with ledger id, owner and reason, consumed by a small pytest plugin shipped with Earned Green that marks each listed test as an expected failure in strict mode: still failing is expected; passing fails with "fixed: remove it"; a listed id that no longer exists fails. For Node test commands the same file lists command names and the workflow's loop applies the same rule.
3. Dependency audit (Stable file eg-required.yml, so it ships in the next Stable candidate): audit the base and the head; fail only on an advisory (package and advisory id) present in the head and absent in the base; print the count of existing advisories as a notice. A package the change adds or upgrades into a known vulnerability fails.
4. Also in that Stable candidate, to cut cost: Semgrep scans only files the change touches (the gate already judges only added lines), and red on base reports NOT CHECKED when it could not run the new tests on the base (F-142).

## What does not change
Secrets, the scanners' added line rule, test integrity, red on base, client identifiers and package names already judge only the change. Hooks never block developers (D6). No hand written list judges open content: baselines are produced from findings and only shrink.
