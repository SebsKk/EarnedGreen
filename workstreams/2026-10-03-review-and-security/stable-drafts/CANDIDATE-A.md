# Stable candidate A: what it adds and which card quotes what

Draft, 2026-10-04 (PLAN.md step P3; synthesis step zero S1 to S3). Nothing here is promoted. SRC numbers are entries of stable-drafts/Setup/review-and-security-sources.md; RN items are the numbered items of stable-drafts/Runtime/stable/release-notes/0.7.4.md.

## Files the candidate adds or changes

1. Adds Setup/review-and-security-sources.md (draft: stable-drafts/Setup/review-and-security-sources.md).
2. Adds Runtime/stable/release-notes/0.7.4.md (draft: stable-drafts/Runtime/stable/release-notes/0.7.4.md).
3. Changes Runtime/stable/manifest.json, release fields only (0.7.3 to 0.7.4 and the release notes pointer). Not drafted here.
4. Knowledge coverage for the two new files: a card or an exclusion with a reason each, as Knowledge/AUTHORING.md requires. Chosen after promotion; not drafted here.
5. Optional, owner's choice: a pointer in Setup/evidence-and-external-corroboration.md section 6 to the new page for the ImpossibleBench and Claude 4 card numbers (synthesis S1). Not drafted here.

Evidence kept outside the payload: artifacts/source-check.md, section S3 re-audit (24 rows added 2026-10-04).

## New cards

| Card | Quotes |
|---|---|
| procedure-agent-code-review | SRC-12, SRC-01, SRC-13, SRC-03, SRC-04, SRC-05, SRC-08, SRC-09, SRC-10, SRC-11, RN 3 (O5), RN 4; the shipped review command and gate warning. The README confidence threshold is not admitted |
| deadend-agents-edit-tests-and-special-case | SRC-14, SRC-16, SRC-15, SRC-17, SRC-18. The Sonnet 4.5 and Opus 5.5 card rows are not admitted, so the card holds Claude 4 card numbers only until a later re-audit admits them |
| rule-bug-fix-carries-red-on-parent-test | SRC-12 (failing test line, paraphrase), SRC-19, SRC-20, SRC-21; Earned Green's diff derived oracles 9 of 9 from BENCHMARKS.md or the release notes that record it |
| rule-no-client-identifiers-in-code | SRC-44, SRC-16 (special-casing definition); the shipped G3 check; the detector is unmeasured, our design |
| rule-authorization-on-every-endpoint | SRC-36, SRC-31 (CWE-862 4, CWE-863 17, CWE-284 19, CWE-639 24), SRC-29, SRC-30, SRC-33 |
| rule-sql-from-bound-parameters | SRC-37, SRC-31 (CWE-89 2), SRC-46, SRC-50 (vendor) |
| rule-crossed-data-never-executed | SRC-31 (CWE-78 9, CWE-94 10, CWE-502 15), SRC-38, SRC-48 |
| rule-html-output-escaped | SRC-31 (CWE-79 1), SRC-50 (vendor, XSS 86 percent), SRC-45 |
| rule-server-fetch-through-one-helper | SRC-31 (CWE-918 22), SRC-39, SRC-29, SRC-41 (scope: written for MCP clients fetching OAuth URLs; applying it to every fetch is our reading) |
| rule-file-paths-from-ids | SRC-31 (CWE-22 6, CWE-434 12) |
| rule-fixtures-are-synthetic | SRC-31 (CWE-200 20), SRC-40; the shipped G17 check |
| rule-no-client-data-in-logs | SRC-40, SRC-32 (CWE-532, not in the Top 25), SRC-31 (CWE-200 20), SRC-29 (A09), SRC-34 (LLM02) |
| rule-client-documents-are-data | SRC-34 (LLM01), SRC-51, SRC-63 (opinion) |
| rule-gateway-tools-least-agency | SRC-34 (LLM06), SRC-64 (opinion), SRC-41 (token passthrough, scope minimization). ASI names not admitted |
| rule-irreversible-actions-confirmed | SRC-34 (LLM06), SRC-64 (opinion). ASI09 not admitted |
| rule-retrieval-filtered-by-tenant | SRC-34 (LLM08, LLM02) |
| rule-model-output-validated | SRC-34 (LLM05) |
| rule-client-text-to-allowlisted-model-endpoints | SRC-34 (LLM02); the shipped T7 template; contract terms as judgement |
| rule-new-dependency-must-exist | SRC-52, SRC-29 (A03); the shipped G11 check |
| rule-install-from-lock-with-hashes | SRC-42 (PS.3, PW.4; the lock and hash mechanism stated as our application), SRC-53 (scale only) |
| rule-dependency-cooldown | SRC-54, SRC-55; the 7 days is judgement |
| rule-known-vulnerable-dependency-fails | SRC-42 (RV.1) |
| finding-scanners-catch-a-minority | SRC-56, SRC-57, SRC-58, SRC-59, SRC-60 |
| finding-correct-is-not-secure | SRC-49, SRC-46, SRC-47, SRC-50 (vendor) |
| finding-mutation-beats-coverage | SRC-22 (quote the 73 percent line; the synthesis's planned "17% not coupled" quote is not the source-check quote), SRC-23, SRC-24, SRC-25 |
| rule-merge-gate-is-server-side | SRC-66 (rulesets per repository on Team, organization rulesets on Enterprise), SRC-68, SRC-70, RN 2, RN 3 (O1) |
| tool-eg-ci-workflow | SRC-67, SRC-72 (minutes, O8 in RN 3); the shipped T1 template |

## Changes to existing cards

| Card | Quotes |
|---|---|
| deadend-model-review-not-certifying | SRC-03, SRC-04, SRC-05, SRC-06, SRC-02, SRC-07, RN 4 |
| rule-protect-existing-test-files | SRC-14; the shipped G2 command |
| rule-never-weaken-checks | SRC-14, SRC-15 |
| rule-never-expose-secrets | SRC-61, SRC-62 (vendor), SRC-59; the shipped G1 list |
| rule-enforce-hard-boundaries-mechanically | SRC-67, SRC-69, SRC-66, RN 2, RN 3 (O1, O4) |
| rule-hardcoded-constants-traceable | SRC-44, SRC-65 (opinion) |
| rule-test-inputs-beyond-discovery | SRC-26, SRC-27 |
| rule-independent-evaluation-fixtures | SRC-28; SRC-16 (held out tests hidden from the model) in place of the Sonnet 4.5 fuzzed tests quote, which is not admitted |
| rule-treat-retrieved-content-as-data | SRC-34 (LLM01) |
| tool-awbp-ingest-findings, tool-pre-submit-gate, lesson-check-must-be-seen-red, tool-calibration-gate, rule-migration-compatibility-plan | shipped code and Core only; no entry on this page |

## Points for the lead, not acted on

1. Synthesis O1 and research E P1 say one organization ruleset on Team; GitHub states organization rulesets for Enterprise (SRC-66). The O1 cost line and the team slides should say per repository rulesets on Team.
2. Synthesis card row rule-install-from-lock-with-hashes cites PS.3 and PW.4 as if they named locks and hashes; they do not (SRC-42).
3. deadend-agents-edit-tests-and-special-case and rule-independent-evaluation-fixtures lose their Sonnet 4.5 and Opus 5.5 quotes until those cards are opened by a route the owner approves.
