# Card writer W3: application security cards (2026-10-04)

After the Stable 0.7.4 promotion. Sources quoted: Setup/review-and-security-sources.md (sections 3, 4 and Not admitted), Runtime/stable/release-notes/0.7.4.md, shipped code (awbp/templates/security, awbp/templates/sast/hermes-semgrep.py, awbp/templates/ci/sast_gate.py, awbp/templates/ci/migration_check.py, awbp/ci_templates.py, awbp/secret_scan.py, awbp/safe_paths.py). Nothing quoted from Research/ or workstreams/. No git, no paid calls, no agents. Not built, not installed, not promoted.

## Duplicate search (C11)

`python -B awbp/awbp.py knowledge find "<text>"` for each new card's idea, plus a scan of every card with concern security-boundary or privacy and every candidate. No card with the same idea existed, so nothing was merged.

* Closest: rule-never-expose-secrets (credentials in logs) against rule-no-client-data-in-logs (client and personal data in logs). Kept apart: different data, different check; linked both ways and each names the other's scope.
* rule-treat-retrieved-content-as-data (instructions in data) against rule-crossed-data-never-executed (data reaching code sinks): different idea, linked one way.
* Written by other writers at the same time and close to mine, for the lead to watch: rule-retrieval-filtered-by-tenant, and from the synthesis rule-model-output-validated and rule-fixtures-are-synthetic.

## New cards (status candidate, strength candidate, retire_when set, last_review 2026-10-04)

| Card | Proposed strength | Concerns | Main sources |
|---|---|---|---|
| rule-authorization-on-every-endpoint | stable-rule | security-boundary, privacy | SRC-36, SRC-29 to SRC-31; test_route_auth_inventory.py, test_cross_tenant.py, ci_templates.catalogue |
| rule-sql-from-bound-parameters | stable-rule | security-boundary | SRC-37, SRC-31, SRC-46, SRC-50 (vendor); hermes-semgrep.py sql_cases |
| rule-crossed-data-never-executed | stable-rule | security-boundary | SRC-31, SRC-38, SRC-48; hermes-semgrep.py shell_cases, deserialise |
| rule-html-output-escaped | stable-rule | security-boundary, user-facing-quality | SRC-31, SRC-45, SRC-50 (vendor) |
| rule-server-fetch-through-one-helper | stable-rule | security-boundary | SRC-39, SRC-29, SRC-31, SRC-41 with its scope note; hermes-semgrep.py fetch |
| rule-file-paths-from-ids | stable-rule | security-boundary | SRC-31; safe_paths.resolve_file_within |
| rule-no-client-data-in-logs | stable-rule | privacy, security-boundary, observability | SRC-40, SRC-32, SRC-31, SRC-29, SRC-34; hermes-semgrep.py hook |
| finding-scanners-catch-a-minority | external | misjudging-checks, security-boundary, false-completion | SRC-56 to SRC-60, Not admitted item 16, 0.7.4 NOT CLAIMED; sast_gate.judge |
| finding-correct-is-not-secure | external | false-completion, security-boundary | SRC-49, SRC-46, SRC-47, SRC-50 (vendor), 0.7.4 NOT CLAIMED |

Notes per card:

* rule-authorization-on-every-endpoint: "scanners miss missing authorization" appears only as a limit labelled our judgement, with the reason (no sink to match; 22 percent of vulnerable commits had no rule) and the statement that no source on the page measures it. CWE ids are cited by rank only, since the page gives ranks, not names; the card calls them access control weaknesses through OWASP A01.
* rule-server-fetch-through-one-helper: the MCP lines are stated as written for MCP clients fetching OAuth related URLs, and their use for other server side fetches as our reading, in the detail, a limit and a claim quoting the page's scope note. The EC2 and Lambda metadata remarks of the synthesis were left out (still to check, not on the page).
* rule-crossed-data-never-executed: no Airflow BashOperator example (not admitted, item 10).
* rule-file-paths-from-ids: the page gives only the CWE-22 and CWE-434 ranks; the resolve and contain step is quoted from Earned Green's own awbp/safe_paths.py.
* finding-scanners-catch-a-minority: "scanners never clear authorization" is quoted from the Not admitted list as judgement only.
* The two findings quote the 0.7.4 NOT CLAIMED sentence that the outside numbers are not claimed to hold for the models Hermes uses today.

Related links between my own cards are both ways. One way links to current cards outside my files: rule-cache-and-shared-state-cases, rule-treat-retrieved-content-as-data, lesson-run-artifacts-can-leak-credentials.

## Changed cards (last_review 2026-10-04, retire_when added)

* rule-never-expose-secrets: do 2 now names generic credentials (SRC-61, 58 percent generic, vendor); new do 4, the shared scan before a push (`python -B <earned-green>/awbp/secret_scan.py --diff <base>`) and the pre-push hook init installs; new do 5, rotate a real leaked secret (SRC-62, 64 percent of valid 2022 secrets still active, vendor; the scan's own message). Check now names the scan command. New limit: the hook holds only where init installed it, and --no-verify skips it. Eight new claims (release notes items 9, 10 and 12, SRC-61, SRC-62, secret_scan.main). related gains rule-no-client-data-in-logs. Strength stays stable-rule. Not taken from the synthesis row: "two scanners" (left to finding-scanners-catch-a-minority) and "history scan" (T11 is not built).
* rule-migration-compatibility-plan: a third, mechanical check naming the shipped migration check (`python -B <earned-green>/awbp/templates/ci/migration_check.py --root <repo> --base <ref>`), its block kinds and the `# eg-allow: <kind> -- <plan>` acknowledgement; a limit on what it cannot see (Alembic only, no table size or lock time, no reader of dropped columns, downgrade correctness). Six new claims on migration_check.py (BLOCK_KINDS, ALLOW_RE, main). Strength stays stable-rule.

## Commands run (sandbox: HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP, TMP and AWBP_ANCHOR_DIR in a scratch folder; a throwaway git repository as target)

| Command | Exit | Result |
|---|---|---|
| python -B <eg>/awbp/ci_templates.py --target <repo> --only T2,T4 (run from outside the repository) | 0 | wrote the two tests, eg_route_inventory.py and eg_security_config.py under tests/security |
| python -B <eg>/awbp/secret_scan.py --diff <base> (inside the repository, clean change) | 0 | PASS |
| same, after committing a Postgres URL with a password | 1 | BLOCK database-url-password with a masked fingerprint; message says to rotate a real secret |
| python -B <eg>/awbp/templates/ci/migration_check.py --root <repo> --base <ref> (from outside; migration with drop_column and an empty downgrade) | 1 | two BLOCK lines, the not checked line |
| python -B <eg>/awbp/templates/ci/migration_check.py --files <m2.py> (drop_column with an eg-allow plan and a real downgrade) | 0 | ACK with the plan |
| pytest on the route inventory test against a toy FastAPI app | not run | pytest on this machine fails to import (pygments missing); no card states a pytest command |
| python -B awbp/awbp.py knowledge ack <id> for all 11 cards | 0 | hashes written after re-reading each section |
| python -B awbp/awbp.py knowledge check | 1 | no broken, drift or warn line names any W3 card; the 0.7.4 uncovered line is gone (my claims cover it); the 8 broken and 2 drift lines left belong to tool-agentic-dispatcher, tool-bootstrap-init, rule-eg-model-mapping-changes-gated and tool-promote-and-rollback |

## Backlinks wanted on cards I do not own (lead or their writers)

* rule-cache-and-shared-state-cases: add rule-authorization-on-every-endpoint.
* rule-treat-retrieved-content-as-data: add rule-crossed-data-never-executed.
* lesson-run-artifacts-can-leak-credentials: add rule-no-client-data-in-logs.
* rule-retrieval-filtered-by-tenant (other writer): consider rule-authorization-on-every-endpoint, both ways.
* rule-fixtures-are-synthetic (other writer, if written): rule-no-client-data-in-logs and rule-never-expose-secrets, both ways.
* rule-model-output-validated (other writer, if written): rule-sql-from-bound-parameters, rule-crossed-data-never-executed, rule-html-output-escaped, rule-server-fetch-through-one-helper, rule-file-paths-from-ids.
* rule-enforce-hard-boundaries-mechanically and tool-pre-submit-gate: finding-scanners-catch-a-minority, if their writers list the scanners.
* rule-migration-production-scale: already beside rule-migration-compatibility-plan; no change asked.

## Left for the lead

* Independent re-audit of all 11 cards before promote or build.
* Setup/review-and-security-sources.md still opens with "Draft for Stable candidate A ... Not promoted." although release 0.7.4 promoted it; a stale header the lead may want fixed in a later candidate (it does not move any of my quotes, which sit under sections 3, 4 and Not admitted).
* The Semgrep rules in awbp/templates/sast/hermes-semgrep.yml were written without semgrep installed (their own header says so); my cards quote only the test target file and say "where the repository runs the shipped T3 Semgrep step", never that the rules were seen firing.
* Proposed strength for the seven rules is stable-rule (practice from promoted standards); the lead may prefer mechanism for the template backed ones (authorization, migration side).
