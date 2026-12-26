# Stable 0.7.13 candidate: the December 2026 card refresh

Built on 2026-12-26 from branch card-refresh-2026-12 (01c43e7), on main c93a9d2 (Stable 0.7.12).

## Why
The owner asked for a check of the Earned Green practices against current research: retire what is out of date, add what is missing. Preparing the release showed that a scanner rule had been wrong since 0.7.7.

## What changes
1. Cards: 10 new, 4 made active, 17 merged into another card, 34 updated. 210 current, 207 before.
2. The two caller SQL warning rules match again and are quiet on plain English (evidence/scanner-rule.md).
3. Five test suites that failed on a Windows laptop for reasons in the tests pass; two CI tools are declared.

## Evidence
- Full run on a clean copy with the release installed: 9408 checks passed, 2 failed after five suites were rerun. The two are in test_test_select: git on Windows stops at "Filename too long" in the deep scratch folder, and the suite passes in the ordinary checkout. The first run had 9 failed checks in 3 suites, from how the copy was made; first results and reasons are in evidence/release-evals.json.
- Knowledge check: 267 cards, 0 problems.
- An independent reviewer checked every changed card, and another checked the scanner and test changes. All their medium findings were fixed. The final wording of the scanner rule was tested, not reviewed again.

## Honest limits
- The effect of the refresh on agents was not measured.
- The release gate was not run to a pass. Two of its checks fail for reasons this release does not touch: secret-hygiene lists 149 files with placeholders and old records, and fixture-discrimination needs a Docker image this computer does not have (10 of 31 cases).
- The provider key shaped hits of secret-hygiene were read: all are made-up test values.
- The rest: rejected-claims.json.
