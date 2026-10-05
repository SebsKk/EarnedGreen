# Fix cards W4 W1 (2026-10-04)

Input: reaudit-cards-W4W1.json. Edited one card file at a time in Knowledge/data/cards (JSON written back in the same format, LF). Not touched: tool-secret-scan, tool-repo-setup, tool-bootstrap-init, tool-eg-ci-workflow. No build, no promote, no git, no paid calls, no agents. Statuses kept. Every edited card was re-read and acked with `python -B awbp/awbp.py knowledge ack <id>` (all exit 0). The last `knowledge check` shows 1 broken and 14 drift lines, all on tool-repo-setup and tool-bootstrap-init (the pending code change); none names a card edited here.

## Medium

rule-model-output-validated
- Narrowed to its own idea: schema validation of model output, and a permission check on tool arguments the model chose. Title, summary, applies_when, situations (sink only situations dropped), do, check and retire_when rewritten.
- do[2] now points at rule-sql-from-bound-parameters, rule-crossed-data-never-executed, rule-html-output-escaped and rule-file-paths-from-ids instead of restating them.
- Dropped the OWASP SQL cheat sheet claim (it belongs to rule-sql-from-bound-parameters, which already quotes it). Detail now says LLM05 names the risk and the design is our application.
- Two mechanical checks: rejection of extra field, wrong type and missing field; refusal of a well formed id the caller may not act on.
- Linked both ways: the four sink cards got rule-model-output-validated in related (nothing else changed on them).

rule-known-vulnerable-dependency-fails
- Title, summary and do[1] now set the threshold per tool: npm audit --audit-level=high fails on high and critical only; pip-audit has no severity option, exits 1 on every known vulnerability and its JSON has no severity field, so fail on every finding or add a severity lookup step; osv-scanner documents no severity threshold, same treatment.
- do[2] names how each tool takes an ignore (pip-audit --ignore-vuln <id>; osv-scanner config id with ignoreUntil and reason).
- New limit: the per tool facts come from each tool's own documentation read 2026-10-04 (pip-audit on PyPI and GitHub, osv-scanner usage and configuration pages), not the sources page; no claim quotes them; pip-audit and osv-scanner are not installed here (pip-audit --help not run), so confirm with the installed tool.

## Low

- "(standard)" to "(checked)" for SRC-34 and SRC-29 claims, and the matching evidence detail labels: rule-client-documents-are-data, rule-client-text-to-allowlisted-model-endpoints, rule-gateway-tools-least-agency, rule-irreversible-actions-confirmed, rule-new-dependency-must-exist (A03), rule-retrieval-filtered-by-tenant (claims 0 and 1), rule-model-output-validated. Labels on SRC-42 (NIST SSDF), SRC-37 and SRC-41 stay "standard", as the page marks them.
- rule-treat-retrieved-content-as-data claims[7]: trimmed to what the quote says, labelled checked.
- rule-dependency-cooldown: do[0] and claims[1] say pnpm minimumReleaseAge is in minutes (10080 for seven days in do).
- tool-agentic-dispatcher: summary, limits[0] and claims[5] text use promote-candidate and rollback-release (the claim's quote stays verbatim from mcp_exclusions.json, which still says promote, rollback). While acking, excluded/43 changed under me twice (another agent); claims[7] is re-quoted to the current text and a new claims[8] carries the repository half (hooks, pre-push hook, CI and security templates through repo_setup.py), which also closes the "true but partial" note.
- tool-test-integrity claims[2]: text narrowed to what the quote carries (an ordinary edit warns). The awbp task half sits on two comment lines and a quote must be one line; claims[10] already carries it from the 0.7.4 notes.
- rule-merge-gate-is-server-side claims[1]: quote extended to include "a CI check can show red but cannot block". claims[4]: quote now the whole SRC-66 sentence holding both the Team and Enterprise half and the organization half; text restated to match.

## Backlinks (related lists only)

rule-human-approval-irreversible-actions + rule-irreversible-actions-confirmed; rule-cache-and-shared-state-cases + rule-retrieval-filtered-by-tenant, rule-authorization-on-every-endpoint; rule-treat-retrieved-content-as-data + rule-crossed-data-never-executed; lesson-run-artifacts-can-leak-credentials + rule-no-client-data-in-logs; lesson-independent-audit-finds-defects and finding-council-beat-reviewer-not-solo + procedure-agent-code-review; rule-protect-existing-test-files, rule-never-weaken-checks, lesson-attack-the-suite-with-a-witness + deadend-agents-edit-tests-and-special-case; lesson-check-must-be-seen-red, definition-vacuity-gate + rule-bug-fix-carries-red-on-parent-test; definition-necessity-probe + finding-mutation-beats-coverage; rule-classify-open-or-closed-world + rule-no-client-identifiers-in-code; rule-never-expose-secrets + rule-fixtures-are-synthetic, tool-secret-scan; tool-mcp-server + tool-repo-setup.

Most of these are current cards now naming candidates (hint H6 at build time) until the candidates are promoted together.

## Left

- rule-client-documents-are-data claims[1] "(preprint, checked)" (low, not in this brief).
- Other lows in the JSON not in this brief: gateway and tenant links to rule-authorization-on-every-endpoint, install-from-lock template gap and npm ci fact, known-vulnerable template gap limit, tool-red-on-base runner limit, tool-pre-submit-gate list, rule-never-weaken-checks label, lesson-check-must-be-seen-red do[3] and claims[38], rule-enforce-hard-boundaries-mechanically, tool-test-integrity check[0], tool-secret-scan (handled later).
- tool-agentic-dispatcher claims[5]: the quote in mcp_exclusions.json excluded/42 still says promote, rollback; the lead may correct the source text.
- mcp_exclusions.json excluded/43 was being edited while I worked; if it changes again, tool-agentic-dispatcher claims[7] and [8] need a re-quote.
