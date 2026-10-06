# Fix round: history measurement gaps (E1, E2, E4, E5, stale cards), 2026-10-05

Saved by the lead from the fixer's hand-back. Uncommitted; no paid calls; no secret value printed.

## E1 secret scan (awbp/secret-patterns.json, awbp/secret_scan.py)
- Vendor formats: slack-webhook-url, discord-webhook-url, openai-admin-key (sk-admin-, sk-svcacct-).
- One general rule instead of a list of names: secret-name-assignment fires on a quoted literal under any name containing token, secret, password, passwd, pwd, key, credential or auth, when the value passes value_check (at least 16 characters with letters and digits, at least 3.0 bits of entropy per character, not a word segment, dotted name, non ASCII value or a repeated short unit). Covers *_SERVER_TOKEN, bare TOKEN = and H8 without naming them.
- getenv-secret-default: the same words and check (minimum 8 characters) on the literal default of os.getenv, os.environ.get and os.environ.setdefault.
- Gate records: entropy=False also skips value_check rules (the gate's own .agentic records caused 9 false failures).
- Database URL passwords need at least 4 characters (test DSNs with one letter passwords no longer fire).
- The Stable draft check-secret-hygiene.ps1 reads value_check; the promoted Stable copy does not until the next release.

## E4, E5
- Placeholder by shape: two or more words joined by - or _, at most 4 trailing digits (change-me-in-production, your-...-here). A real passphrase of that shape is no longer flagged (stated in the card).
- Emails in test data: default email_block "listed": block only at domains the repository lists (client registry domains, or email_block_domains); everything else warns; "any" restores the old behaviour.

## E2 Semgrep (awbp/templates/sast/hermes-semgrep.yml)
Two taint rules replace the pattern rule. Sink: a SQL shaped string (statement keyword first, or an upper case statement or clause keyword) built with an f-string, %, + or .format, wherever it flows. hermes-sql-built-from-strings (ERROR) when the value comes from a route handler or Request parameter; hermes-sql-built-from-parameter (WARNING) from any other function parameter. Not caller values: int, float, bool, UUID, date, datetime typed parameters; UPPER_CASE constant lookups; number returning built-ins; psycopg2 sql.*; local helpers returning placeholders; tuple targets initialised from literals. Limits: `if x not in ALLOWED: raise` still fires; run time allow lists unseen (todook). semgrep --test 15/15, --validate clean (throwaway WSL venv, deleted).

## Tests and bug backs
test_secret_scan 206/0, test_gate_secret_scan 51/0, test_ci_templates 308/0, test_knowledge 164/0, test_fix_snapshot_secrets 22/0, test_client_identifiers 129/0, test_org_harness_gate_change 20/0, test_org_evidence_command 111/0, test_org_gate_manifest_wording 8/0. Secret bug backs 13/13 (fix-history-gaps-bugback.py); Semgrep bug backs 8/8 (fix-history-gaps-semgrep-bugback.py, needs EG_WSL_SEMGREP). One hollow bug back found and fixed.

## Measured
- History: all 13 committed secrets now caught at their introducing commit (was 6), plus H8.
- Clean sample of 60 changes: secret false alarm changes 3 to 1; SQL rule 6 to 2; Hermes Semgrep overall 3 of 60 (5 percent, under the 10 percent line, so ERROR stays).
- Current trees of six repos: blocking secret findings 167 to 185 (21 new locations, 15 judged real or likely real, 6 noise; 17 placeholder locations dropped); personal data blocks 26 to 1.
- SQL blocking per repo before to after: VextrumBackend 83 to 12, HermesAirflow 72 to 0, HermesPortal 8 to 80 (the S2 shape, spot checks real), VextrumFrontend 4 to 0. 16 HermesAirflow files hit the Semgrep timeout.

## Lists kept and why the set is closed
Secret words (owner's fixed vocabulary for secret names); getenv, environ.get, environ.setdefault (Python API); character classes; SQL keywords (SQL standard); HTTP verbs; Python scalar types and built-ins; psycopg2 sql.* (its API); placeholder syntaxes $n, %s, ? (driver syntax); UPPER_CASE constants (a naming shape). Older lists not changed: known_fakes, allowed_email_domains (RFC reserved), not_top_level_domains, test_data_paths.

## Cards
Updated and re-acked: tool-secret-scan, rule-no-client-identifiers-in-code, rule-new-dependency-must-exist, tool-pre-submit-gate, tool-eg-ci-workflow, tool-repo-setup, procedure-agent-code-review (retire_when no longer fires on review.py existing), rule-fixtures-are-synthetic, rule-sql-from-bound-parameters.

## New findings
Ledger F-074 to F-081 (Slack webhooks at HEAD in three repos, a Portal API key in client side HTML, more likely Airflow keys, Portal SQL from hand escaped values, the Stable PowerShell twin, Semgrep timeouts).
