# Card writer W4 log (2026-10-04)

After the Stable 0.7.4 promotion. Read in full: Knowledge/AUTHORING.md, synthesis.md (card tables, T5, T7, G11), Setup/review-and-security-sources.md, Runtime/stable/release-notes/0.7.4.md. No git, no paid calls, no agents, no build.

## Cards written (all status candidate, strength candidate, "Proposed strength: mechanism.", retire_when set, last_review 2026-10-04, scope portable, tier supporting, no commands)

| Card | Quotes (all promoted) | retire_when (condition) |
|---|---|---|
| rule-client-documents-are-data | sources page: OWASP LLM01; Nasr et al. 2025 (12 defenses, most above 90 percent); Willison lethal trifecta, labelled opinion | API or gateway separates instructions from data by construction, tested; or research shows defenses hold under adaptive attack |
| rule-gateway-tools-least-agency | sources page: OWASP LLM06; MCP best practices (no token passthrough; minimal scopes); Meta Rule of Two, labelled opinion | MCP spec or gateway framework enforces scopes, audience binding and the capability combination, with tests |
| rule-irreversible-actions-confirmed | sources page: OWASP LLM06; Meta Rule of Two, labelled opinion | agent framework enforces a person's confirmation for declared irreversible tools, with tests |
| rule-retrieval-filtered-by-tenant | sources page: OWASP LLM08, LLM02 | retrieval store enforces tenant isolation from the session, tested centrally |
| rule-model-output-validated | sources page: OWASP LLM05; OWASP SQL Injection cheat sheet (parameterized queries) | structured output plus sink libraries guarantee conformance and safe handling, tested |
| rule-client-text-to-allowlisted-model-endpoints | sources page: OWASP LLM02; contract terms stated as judgement in limits and detail | AI gateway refuses unlisted endpoints centrally, with tests |
| rule-new-dependency-must-exist | sources page: Spracklen et al. (19.7 percent of 2.23 million names from 576,000 samples; 43 percent repeat in all 10); OWASP 2025 A03 | registries or dependency review block unknown and new names for all company repos, or a gate check confirms names |
| rule-install-from-lock-with-hashes | sources page: NIST SSDF PS.3, PW.4 and the scope line "none of these names lock files, hashes or CI audit gates" (limit states it is our application); CISA Shai-Hulud, scale only; 0.7.4 notes: Free plan, red but cannot block | package managers refuse non lock installs in CI by default, or a shared CI workflow enforces it with a test |
| rule-dependency-cooldown | sources page: Woodruff (8 of 10 attacks under a week); package manager settings (npm units unchecked, stated in limits) | registries or package managers enforce a release age floor by default |
| rule-known-vulnerable-dependency-fails | sources page: NIST SSDF RV.1 and the same scope line (our application, in limits); 0.7.4 notes: Free plan | dependency review or an equivalent runs as a required check on every company repo |

Each card was re-read and `python -B awbp/awbp.py knowledge ack <id>` run (exit 0). Fixes after the first check: three titles over 80 characters shortened, three situations under 40 characters lengthened.

## Card changed

rule-treat-retrieved-content-as-data: added a limit pointing product code at rule-client-documents-are-data, a claim quoting "LLM01 Prompt Injection" from the sources page (section "3. Application security: standards"), rule-client-documents-are-data in related, last_review 2026-10-04; acked. Note: related now names a candidate card, which hint H6 will raise until rule-client-documents-are-data is promoted.

## Merges instead of duplicates

None. `knowledge find` for each idea returned no card with the same idea. Judgement on rule-irreversible-actions-confirmed against rule-human-approval-irreversible-actions: not the same idea. The existing card is the coding agent's own conduct (stop and ask before its own irreversible step); the new card is product code a model calls at run time (the handler needs a confirmation record bound to the exact action and refuses without one, proven by a test). Different moment and remedy, the same split the synthesis keeps between rule-treat-retrieved-content-as-data and rule-client-documents-are-data. If the lead rules them the same, the alternative is to add one do item and one limit to rule-human-approval-irreversible-actions ("product code: a model's irreversible tool call needs a person's confirmation record bound to the call; a call without one is refused") and supersede the new card. rule-retrieval-filtered-by-tenant is close to rule-cache-and-shared-state-cases (tenant separation in caches) but a different moment (retrieval query design); linked, not merged.

## Backlinks wanted on cards I do not own (lead or owners)

* rule-human-approval-irreversible-actions: add rule-irreversible-actions-confirmed to related.
* rule-cache-and-shared-state-cases: add rule-retrieval-filtered-by-tenant to related.

Links within my own files are both ways: client-documents with treat-retrieved, model-output-validated and gateway-tools; gateway-tools with irreversible-confirmed, client-text-to-allowlisted and retrieval-filtered; the four dependency cards with each other.

## Left out, and notes for the lead

* The synthesis says rule-new-dependency-must-exist quotes "the shipped G11 check" and rule-client-text-to-allowlisted-model-endpoints quotes "the shipped T7 template". Neither is shipped (awbp/ci_templates.py lists T1, T2, T3, T4, T18 only; no dependency name check in awbp/pre_submit_gate.py). The cards quote only the sources page and say in a limit that the dependency name lookup is by hand. When G11 or T7 ships, add a claim on its code.
* The shipped T1 workflow (awbp/templates/ci/eg-required.yml) runs npm ci, pip-audit and npm audit --audit-level=high, but installs Python without hashes, has no dated ignore file and no cooldown check, and pip-audit there fails on any finding, not only high and critical. Not quoted (a .yml claim hashes the whole file and raises a C2 WARN); recorded here so T5 can align the template with rule-install-from-lock-with-hashes, rule-known-vulnerable-dependency-fails and rule-dependency-cooldown.
* OWASP Agentic ASI names are not admitted (SRC-35), so no card cites ASI02, ASI03 or ASI09.

## Check

`python -B awbp/awbp.py knowledge check`: no broken, drift or WARN line names any of the eleven cards. Other lines remain (deadend-agents-edit-tests-and-special-case, procedure-agent-code-review, tool-bootstrap-init, tool-agentic-dispatcher), owned by other writers.
