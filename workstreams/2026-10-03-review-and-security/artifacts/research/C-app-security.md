# C. Application security for code agents write at the company

Research area C of plan P1 (see ../../PLAN.md). Written 2026-10-03. Research output: no authority until promoted (decision D1).

Stack in scope: Python (Airflow pipelines, FastAPI, SQLAlchemy and raw SQL on Postgres), React and TypeScript, AWS Lambda and S3, LLM features (an AI gateway exposing MCP tools, prompts built from client documents), and sensitive client data (insurance claims, legal matters, government clients, personal data).

How to read the strength labels:

| Label | Meaning |
|---|---|
| measured, peer reviewed | a number from a peer reviewed study |
| measured, vendor | a number from a vendor report; method not independently reviewed |
| standard | a published standard or specification (OWASP, MITRE, NIST, MCP spec) |
| opinion | expert or vendor guidance with no measurement behind it |

Durability: high means the practice is tied to a stable standard or a whole class of bug and will outlive tool versions; medium means tied to a current edition or ranking; low means tied to a product feature, flag name or version number that will drift.

Web content was read as data. No scanner was run against any company repository. No paid calls.

## 1. What goes wrong when models write code: the evidence

| Finding | Number | Source, date | Strength |
|---|---|---|---|
| Copilot completions on 89 security relevant scenarios were vulnerable | about 40% of 1,689 programs | Pearce et al., IEEE S&P 2022, https://ieeexplore.ieee.org/document/9833571 | measured, peer reviewed |
| People with an AI assistant wrote less secure code and were more confident it was secure | significant in a controlled user study | Perry et al., CCS 2023, https://arxiv.org/abs/2211.03622 | measured, peer reviewed |
| AI generated snippets found in real GitHub projects carried CWE weaknesses | 29.5% of Python, 24.2% of JavaScript snippets; 43 CWE types, top ones CWE-330 weak randomness, CWE-94 code injection, CWE-79 XSS | Fu et al., TOSEM 2025, https://arxiv.org/abs/2310.02059 | measured, peer reviewed |
| Backend tasks: best model's output was incorrect or exploitable | 62% for the best model; about half of functionally correct programs were exploitable by end to end exploits | BaxBench, ICML 2025, https://arxiv.org/abs/2502.11844 | measured, peer reviewed |
| Package hallucination: generated code names packages that do not exist | 19.7% of 2.23M samples; 205,474 unique fake names; 43% of hallucinated names repeat on every rerun; open models about 21.7%, commercial about 5.2% | Spracklen et al., USENIX Security 2025 (summary via https://labs.cloudsecurityalliance.org/wp-content/uploads/2026/04/CSA_research_note_slopsquatting-ai-supply-chain_20260419-csa-styled-1.pdf) | measured, peer reviewed |
| 80 tasks across 100+ models: insecure choice made | 45% failed; Python 38%, JavaScript 43%, Java 72%; XSS (CWE-80) failed 86%; no improvement with larger or newer models | Veracode GenAI Code Security Report, July 2025, https://www.veracode.com/blog/genai-code-security-report/ | measured, vendor |
| Repositories using Copilot leak more secrets | 40% higher leak incidence; 58% of leaks are generic credentials (no provider prefix) | GitGuardian State of Secrets Sprawl 2025, March 2025, https://blog.gitguardian.com/the-state-of-secrets-sprawl-2025/ | measured, vendor |
| Secrets in 2025: AI service keys and MCP configs | 29M new secrets on public GitHub (+34%); AI service secrets +81%; 24,008 secrets in MCP config files, 2,117 valid; 32.2% of internal repos hold a hardcoded secret vs 5.6% public; 64% of 2022 secrets still valid | GitGuardian 2026, March 2026, summary at https://thehackernews.com/2026/03/the-state-of-secrets-sprawl-2026-9.html | measured, vendor |
| Prompt injection defenses fail under adaptive attack | 12 published defenses bypassed, most above 90% attack success | Nasr, Carlini et al. (OpenAI, Anthropic, Google DeepMind authors), Oct 2025, https://arxiv.org/abs/2510.09023 | measured, preprint |

What this says for the company, in plain words:

1. The classes agents get wrong are the old ones: injection (SQL, command, code), XSS, missing or wrong authorization, weak randomness and crypto, secrets in code. Nothing exotic. That is good news: these are the classes mechanical tools and safe APIs already target.
2. Model size and recency did not fix it (Veracode, flat over years). So "the newer model is careful" is not a control.
3. People trust AI code more than they should (Perry). A human reviewer glancing at agent code is a weak control on its own.
4. Package hallucination is a new supply chain entry point that exists only because a model writes the import line. It is repeatable, so attackers can register the names in advance.
5. Correct is not secure: half of BaxBench's working backends were exploitable. Functional tests passing says nothing about security.

## 2. The standards map

| Standard | Current edition | What it gives the company | URL |
|---|---|---|---|
| OWASP Top 10 | 2025: A01 Broken Access Control (now includes SSRF), A02 Security Misconfiguration, A03 Software Supply Chain Failures (new), A04 Cryptographic Failures, A05 Injection, A06 Insecure Design, A07 Authentication Failures, A08 Software or Data Integrity Failures, A09 Security Logging and Alerting Failures, A10 Mishandling of Exceptional Conditions (new) | the risk vocabulary for web apps; supply chain moved to third | https://top10.owasp.org/2025 (SSRF merge per https://www.fastly.com/blog/new-2025-owasp-top-10-list-what-changed-what-you-need-to-know) |
| MITRE CWE Top 25 | 2025, released 15 Dec 2025, from 39,080 CVEs | ranked weakness IDs that scanners map to | https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html |
| OWASP Top 10 for LLM Applications | 2025 (March 2025): LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03 Supply Chain, LLM04 Data and Model Poisoning, LLM05 Improper Output Handling, LLM06 Excessive Agency, LLM07 System Prompt Leakage, LLM08 Vector and Embedding Weaknesses, LLM09 Misinformation, LLM10 Unbounded Consumption | risks of the gateway and of prompts built from client documents | https://genai.owasp.org/llm-top-10/ |
| OWASP Top 10 for Agentic Applications | 2026 edition, published 9 Dec 2025: ASI01 Agent Goal Hijack, ASI02 Tool Misuse, ASI03 Identity and Privilege Abuse, ASI04 Agentic Supply Chain, ASI05 Unexpected Code Execution, ASI06 Memory and Context Poisoning, ASI07 Insecure Inter Agent Communication, ASI08 Cascading Failures, ASI09 Human Agent Trust Exploitation, ASI10 Rogue Agents | risks of agents with tools, including our MCP gateway | https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/ (list via https://goteleport.com/blog/owasp-top-10-agentic-applications/) |
| OWASP ASVS | 5.0.0, 30 May 2025, about 350 requirements in 17 chapters | testable requirements; usable as a checklist per endpoint | https://github.com/OWASP/ASVS |
| NIST SSDF | SP 800-218 v1.1 (Feb 2022) final; v1.2 (SP 800-218r1) initial public draft 17 Dec 2025, comments closed 30 Jan 2026 | the practice frame: PW.7 review code, PW.8 test, PS.3 provenance, RV.1 find vulns | https://www.nist.gov/news-events/news/2025/12/secure-software-development-framework-ssdf-version-12-available-public |
| NIST SSDF AI profile | SP 800-218A final, 26 July 2024 | adds AI model and AI system practices to SSDF; aimed at model producers and system builders | https://csrc.nist.gov/pubs/sp/800/218/a/final |
| MCP security best practices | spec page (current links point to 2025-11-25 authorization spec) | MUST rules for MCP servers: no token passthrough, per client consent, session IDs not used for auth, SSRF limits, scope minimization | https://modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices |

Durability note: the classes (injection, access control, SSRF, deserialization) are stable across every edition since 2003. The rankings and numbering change every edition, so cards should cite the CWE ID (stable) and treat the OWASP rank as a dated label.

## 3. Practices, one per row

Format per row: what to do; source; strength; durability; how to enforce mechanically. Tool rule IDs below were taken from the tools' public registries and docs as known on 2026-10-03; confirm each ID when the config is written, since IDs drift (low durability for the ID, high for the class).

### 3.1 Injection (CWE-89 SQL, CWE-78 and CWE-77 command, CWE-94 code, template)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Never build SQL by string formatting; use SQLAlchemy Core or ORM expressions, or `text()` with bound `:params` | CWE-89 rank 2 (2025); OWASP SQL Injection Prevention Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html | standard; measured as a top agent failure (Pearce, Veracode) | high | Semgrep `p/python` plus the SQLAlchemy rules (registry ids `python.sqlalchemy.security.sqlalchemy-execute-raw-query`, `python.sqlalchemy.security.sqlalchemy-sql-injection`); Bandit B608; CodeQL `py/sql-injection`, `js/sql-injection`. Block merge on any new finding. |
| Dynamic identifiers (table, column, sort order) come from a fixed allowlist in code, never from input | same cheat sheet | standard | high | custom Semgrep rule: f-string or `%` or `.format` inside `text(`, `execute(`, `order_by(` fails; unit test feeding `"; drop table` style values to each sort and filter parameter |
| No shell: call `subprocess.run([...])` with a list and `shell=False`; in Airflow never put request or client data into a `BashOperator` command template | CWE-78 rank 9; Airflow templating renders Jinja into the shell string (Airflow docs, not fetched this session; verify) | standard | high | Bandit B602, B605, B607; CodeQL `py/command-line-injection`; custom Semgrep rule flagging `BashOperator(bash_command=` that contains `{{ dag_run.conf` or `params` |
| No `eval`, `exec`, `new Function`, `pickle.loads` on anything that crossed a boundary | CWE-94 rank 10, CWE-502 rank 15 | standard | high | Bandit B307, B102, B301; ESLint `no-eval`, `no-new-func`; Claude Code security guidance plugin flags these per edit (warning only) |
| Templates: Jinja with autoescape on for HTML; never render a template string that came from a user or a document | CWE-1336 family; OWASP A05 | standard | high | Bandit B701 (jinja2 autoescape false); CodeQL `py/jinja2/autoescape-false` |
| React: no `dangerouslySetInnerHTML` or `innerHTML` with data; if HTML must render, sanitize with a maintained library | CWE-79 rank 1; Veracode XSS 86% failure | standard; measured | high | ESLint `react/no-danger` as error; CodeQL `js/xss`, `js/xss-through-dom`; Semgrep `p/react` |
| Prefer safe APIs that make the bug unwritable over review that hopes to spot it | Google, Secure by Design at Google (Kern, March 2024) https://research.google/pubs/secure-by-design-at-google/ ; Safe Coding report Nov 2025 | measured inside Google (reports XSS and SQL injection nearly eliminated), not peer reviewed | high | a ban list in Semgrep or ESLint for the raw sink (raw cursor execute, innerHTML), with one blessed wrapper allowed by path |

### 3.2 Authentication and authorization on every endpoint (CWE-862, CWE-863, CWE-639, CWE-306, CWE-284)

Authorization is the weakness that rose most in 2025: Missing Authorization went to rank 4, and CWE-284 and CWE-639 (IDOR) entered the list. Broken Access Control is OWASP A01 for the fourth edition running. Scanners are weak here because "missing check" has no sink to match.

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Deny by default: every route requires an authenticated principal unless it is on a short, named public list | OWASP Authorization Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html ; ASVS 5.0 access control chapter | standard | high | a route inventory test (pytest): walk `app.routes`, assert each has the auth dependency (router level `dependencies=[Depends(...)]`) or appears in `PUBLIC_ROUTES`; the test fails when a new route is added without either. This is the one control that catches an agent adding an unprotected endpoint. |
| Check object ownership on every read and write by ID (tenant, client, matter, claim); filter queries by the caller's tenant, not only by the ID from the URL | CWE-639 rank 24; OWASP A01 | standard | high | a cross tenant test per resource: create objects as tenant A, request them as tenant B, expect 403 or 404; run in CI for every endpoint in the inventory. Semgrep custom rule: a `session.get(Model, id)` or `select(Model).where(Model.id == ...)` in a router module without a tenant filter is flagged for review |
| Authorization is decided on the server from the token's claims, never from a role or tenant field the client sends | OWASP A01, A07; MCP spec "MUST NOT use sessions for authentication" | standard | high | review checklist item plus a negative test that sends a forged `tenant_id` or `role` in the body |
| MCP gateway: verify every inbound request, accept only tokens issued for this server (no token passthrough), bind session IDs to user ID, request minimal scopes | MCP security best practices (see section 2) | standard (MUST) | medium (spec still moving) | integration tests: a token with the wrong audience is rejected; a valid session ID with another user's token is rejected; tool calls outside the caller's scope fail |

### 3.3 SSRF (CWE-918, now inside OWASP A01)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Any server side fetch of a URL that a user, document or model supplied goes through one helper that allowlists hosts, forces https, blocks private, loopback and link local ranges (169.254.169.254 holds Lambda and EC2 credentials) and revalidates each redirect | OWASP SSRF Prevention Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html ; MCP spec SSRF section, which says "Avoid implementing IP validation manually." | standard | high | CodeQL `py/full-ssrf`, `py/partial-ssrf`, `js/request-forgery`; Semgrep ban on direct `requests.get`/`httpx` in modules that take URLs, allow only the helper; unit tests with `http://169.254.169.254`, `http://[::ffff:127.0.0.1]`, decimal and octal IP forms and a redirect to an internal host |
| Network egress limited at the platform (Lambda in a VPC with an egress proxy, or no internet route) | MCP spec "Use Egress Proxies"; Stripe Smokescreen | opinion backed by standard | high | infrastructure as code check (outside EG scope; flag to infra owner) |

### 3.4 Deserialization and file handling (CWE-502, CWE-434, CWE-22)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Parse untrusted data only with data formats (JSON, `yaml.safe_load`); never `pickle`, `yaml.load` without SafeLoader, or `torch.load` on unpinned weights from outside | CWE-502 rank 15; OWASP Deserialization Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Deserialization_Cheat_Sheet.html | standard | high | Bandit B301, B403, B506; CodeQL `py/unsafe-deserialization` |
| Uploaded and S3 sourced files: build paths from IDs, never from the file name; resolve and check the path stays under the base directory; check type by content | CWE-22 rank 6, CWE-434 rank 12 | standard | high | CodeQL `py/path-injection`; unit test with `../` and absolute path names |

### 3.5 Input validation at boundaries (CWE-20)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Every external input has a typed schema at the edge (Pydantic models on FastAPI routes, zod or similar on the frontend for API responses), with lengths, ranges and enums; reject, do not repair | OWASP Input Validation Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html ; ASVS 5.0 | standard | high | route inventory test also asserts no route takes a bare `dict`, `Any` or `Request.json()` body; mypy or pyright strict on router modules |
| Model output is untrusted input too: validate it against a schema before it reaches SQL, a shell, HTML, a tool call or a file path | OWASP LLM05 Improper Output Handling | standard | high | same schema rule applied to the gateway's tool call arguments; tests that feed malformed and hostile model output into each tool handler |
| Bound resource use: request size, page size, timeouts, rate limits on gateway and LLM calls | CWE-770 rank 25 (new); OWASP LLM10 | standard | high | Bandit B113 (requests without timeout); config test asserting limits exist |

### 3.6 Secrets in code and history (CWE-798, CWE-200)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| No secret in code, config, notebooks, tests or MCP config files; load from AWS Secrets Manager or SSM, Airflow Connections, or environment | OWASP Secrets Management Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html ; GitGuardian 2025 and 2026 numbers above | standard; measured, vendor | high | pre-commit hook with gitleaks (`gitleaks protect --staged` or the gitleaks pre-commit hook) on every developer machine and agent run; the same scan in CI over the PR range; GitHub push protection where licensed (private repos need GitHub Secret Protection, paid) |
| Use two scanners, not one; they find different secrets | Basak et al., ESEM 2023 https://arxiv.org/abs/2307.00714 : gitleaks recall 88% (precision 46%), TruffleHog recall 52%, GitHub secret scanner precision 75%; gitleaks and TruffleHog found 632 and 334 true secrets the other missed | measured, peer reviewed | medium (tool versions change) | gitleaks at commit (fast, high recall); TruffleHog with `--only-verified` in CI and on a schedule over full history (verifies live keys, so it finds what must be rotated today) |
| Scan history once, then on a schedule; a secret removed from HEAD is still in git history and usually still valid (64% of 2022 secrets still valid in 2026) | GitGuardian 2026 | measured, vendor | high | scheduled CI job `trufflehog git file://. --only-verified` or `gitleaks detect` over full history; a finding opens a rotation ticket, not a history rewrite by an agent (rewrite needs human approval) |
| Generic secrets (passwords, connection strings) are the majority (58%); prefix patterns alone miss them | GitGuardian 2025 | measured, vendor | high | enable gitleaks generic and entropy rules; add a custom rule for `postgres(ql)?://user:password@` and `DB_PASSWORD=` with a literal value |

### 3.7 Logging of sensitive data (CWE-532, CWE-200; OWASP A09; LLM02)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Never log tokens, passwords, full request bodies, prompts built from client documents, or personal data fields; log IDs instead | OWASP Logging Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html ; CWE-200 rank 20 | standard | high | CodeQL `py/clear-text-logging-sensitive-data`, `js/clear-text-logging`; custom Semgrep rule on `logger.*(` and `print(` whose arguments name fields on a company sensitive field list (claimant, ssn, pesel, passport, dob, matter text, prompt, authorization); a redaction filter on the root logger with a unit test that logs a canary value and asserts it never appears |
| Log security events (auth failures, permission denials, tool calls by the gateway) so misuse is visible | OWASP A09 2025 | standard | high | test that a denied request emits an audit record |
| LLM traces and evaluation artifacts count as logs; they hold client text | OWASP LLM02 | standard | high | same redaction test on the trace exporter; EG's own lesson-run-artifacts-can-leak-credentials applies |

### 3.8 Dependencies and supply chain (OWASP A03 2025, LLM03, ASI04)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Every new dependency an agent adds is a reviewed decision: confirm the package exists, is the intended one (not a near name), has history and maintainers, and is needed | USENIX Security 2025 hallucination numbers; Veracode | measured, peer reviewed | high | CI job that diffs lockfiles and fails if a new direct dependency appears without a line in a `DEPENDENCIES.md` or PR label; GitHub dependency review action (`actions/dependency-review-action`) with `fail-on-severity: high`, OpenSSF Scorecard output on; private repos need GitHub Advanced Security |
| Pin and lock everything, with hashes for Python; install from the lock in CI | SSDF PS.3 and PW.4; CISA Shai-Hulud alert 23 Sep 2025 https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem | standard | high | `npm ci` (never `npm install` in CI); `uv lock` or `pip-compile --generate-hashes` and `pip install --require-hashes`; CI fails if the lockfile is out of date |
| Cooldown: do not take a release younger than about 7 days | Woodruff, Nov 2025 (via https://simonwillison.net/2025/Nov/21/dependency-cooldowns/): 8 of 10 notable attacks had windows under a week | measured on a small sample, opinion on the number | medium (flags are new) | npm `min-release-age=7` in `.npmrc` (npm 11.10+); pnpm `minimumReleaseAge: 10080` (10.16+); uv `exclude-newer = "7 days"` (0.9.17+); pip `--uploaded-prior-to=P7D` (26.1+); Dependabot cooldown setting |
| Block install scripts by default in CI for npm | CISA Shai-Hulud: the worm ran from `postinstall` | standard (agency advice) | high | `npm ci --ignore-scripts` with an allowlist for packages that need a build step |
| Audit known vulnerabilities on every PR and nightly | SSDF RV.1 | standard | high | `pip-audit -r requirements.txt` (or against the lock), `npm audit --audit-level=high`, or `osv-scanner` for both; fail on high and critical with an expiry dated ignore file |

### 3.9 LLM features and agents (gateway, MCP tools, prompts from client documents)

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Assume prompt injection succeeds; design so it cannot do harm. No single session combines untrusted input, access to sensitive data, and the ability to change state or send data out | Meta, Agents Rule of Two, 31 Oct 2025; Willison, lethal trifecta, 16 June 2025 https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ ; Nasr et al. 2025 (defenses fall above 90%) | opinion grounded in measured defense failure | high | a capability manifest per gateway tool (reads private data? takes untrusted text? writes or sends out?) checked by a test that fails when one agent flow holds all three without a human approval step |
| Client documents are data. Put them in delimited data fields, never concatenate them into the system prompt, and never let text inside them pick tools or recipients | OWASP LLM01; ASI01 Agent Goal Hijack | standard | high | test with planted instruction canaries in a fixture document; assert no tool call and no outbound address derives from document text. A model backed eval costs money: needs an owner approved budget first |
| Least agency: each tool does one narrow thing with the caller's own permissions; no generic "run SQL", "fetch URL" or "run shell" tool | OWASP LLM06 Excessive Agency; ASI02, ASI03 | standard | high | gateway registry test: every tool declares a scope and a permission check; a tool without one fails CI |
| Retrieval respects tenant and matter boundaries at query time, not after | OWASP LLM08 Vector and Embedding Weaknesses; LLM02 | standard | high | cross tenant canary: index a canary document under tenant B; assert no tenant A query returns it; runs without model calls if retrieval is tested directly |
| Irreversible actions taken by product agents need a human confirmation | ASI09; Rule of Two | standard | high | the action handler requires a signed approval record; test that the call fails without it |

### 3.10 Review layers that run on every change

| Practice | Source | Strength | Durability | Enforce |
|---|---|---|---|---|
| Layer the review: deterministic scanners in CI, plus a model security review of the diff, plus a human for auth, data and money paths | Claude Code security guidance plugin docs https://code.claude.com/docs/en/security-guidance ; Claude Code security docs https://code.claude.com/docs/en/security | opinion (Anthropic docs; no published catch rate) | medium | `/security-review` before push, or the `anthropics/claude-code-security-review` GitHub Action on PRs; the security guidance plugin enabled in `.claude/settings.json`. Model reviews cost usage: budget first |
| Do not treat the model review as a gate. The plugin docs say plainly: "None of the layers block writes or commits." The PR action warns it is "not hardened against prompt injection attacks" (https://github.com/anthropics/claude-code-security-review) | Anthropic | opinion (vendor's own limits) | medium | blocking jobs are the scanners and tests above; model findings are advisory and must close by proof (existing EG rule) |
| Write project security rules once, where both humans and the plugin read them: `.claude/claude-security-guidance.md` for reviewer guidance, `.claude/security-patterns.yaml` (or `.json`) for deterministic per edit patterns | same plugin docs | opinion | low (plugin feature) | the per edit patterns are a cheap early warning; the same patterns must also exist as Semgrep rules in CI so they block |

## 4. What the scanners measurably catch

Short answer: each catches a minority, together they catch more, and none catches missing authorization. Numbers:

| Study | Result | Strength |
|---|---|---|
| Charoenwet et al., ISSTA 2024, https://arxiv.org/abs/2407.12241 : 5 SAST tools, 815 vulnerability contributing commits | one tool warned in the vulnerable function for 52% of commits; 22% undetected because no rule exists; "at least 76% of the warnings in vulnerable functions are irrelevant"; CodeQL had the broadest coverage | measured, peer reviewed |
| Semgrep* study, EASE 2024, https://dl.acm.org/doi/10.1145/3661167.3661262 : 4 SAST tools on production code with known vulnerabilities | single tools 11.2% to 26.5%; all four combined 38.8%; Semgrep with new rules written for the missed patterns 44.7% | measured, peer reviewed |
| Repo level comparison, 2024, https://arxiv.org/abs/2407.16235 : 15 SAST tools vs 12 LLMs on Java, C, Python | SAST low detection with low false positives; LLMs higher detection with many false positives | measured, preprint |
| Pourleyli et al., CASCON 2026 (accepted), https://arxiv.org/abs/2609.10762 : 1,355 Python samples incl. LLM generated | of 654 samples clean under a Bandit plus Semgrep gate, 95 files (14.53%) were confirmed exploitable dynamically; weak randomness (CWE-338) and weak password hashing (CWE-916) went undetected by both | measured, peer reviewed (recent, single study) |
| Basak et al., ESEM 2023 (secrets) | gitleaks recall 88%, TruffleHog 52%; tools overlap little | measured, peer reviewed |

What follows:

1. Run more than one tool: CodeQL (deepest data flow, free for public repos, needs GitHub Code Security for private), Semgrep (fast, custom rules, good for company specific bans), Bandit (Python, cheap). Combination roughly doubled recall in EASE 2024.
2. Write custom rules for our own patterns. Adding rules lifted Semgrep from about 27% to 45% (EASE 2024). Company specific rules (raw SQL in routers, BashOperator templating, sensitive fields in logs, direct HTTP fetch outside the SSRF helper) are where the value is.
3. Gate on new findings only (diff aware: CodeQL PR alerts, `semgrep ci` baseline, Bandit `--baseline`), or the noise (76% irrelevant warnings) gets the gate switched off.
4. Static tools do not find missing authorization or IDOR, weak randomness in context, or business logic. Those need the route inventory test, cross tenant tests, and review. This is the measured gap, not a guess.

## 5. What Earned Green holds today

Read: Core/knowledge-modules/security-boundaries.md, the five named rule cards, the other cards tagged security-boundary or privacy, and the secret scan in awbp/pre_submit_gate.py (about lines 1348 to 1560).

Plain summary: Earned Green's security is about the agent's own conduct (do not leak secrets, do not obey injected text, ask before irreversible steps, contain mistakes, enforce boundaries mechanically). It holds almost nothing on the security of the code the agent writes. The only application security words in the cards are the situation string "the reviewer flagged a SQL injection" in rule-findings-close-by-proof-not-prose and rule-reexecution-not-reported-green, which are about closing findings by proof, not about injection.

| Area | Status | Detail |
|---|---|---|
| Secrets in the agent's prompts, logs, notes, reports | covered | rule-never-expose-secrets; lesson-run-artifacts-can-leak-credentials |
| Secrets in the change | partly | pre_submit_gate.py `_secret_scan` checks files the change adds or modifies plus `.agentic` records, with 9 patterns (Anthropic, OpenAI project and classic keys, JSON OAuth tokens, AWS key IDs AKIA and ASIA, GitHub classic and fine grained tokens, Slack, PEM private keys), 3 credential file names, a masked fingerprint and an allowlist with reasons. Gaps: no generic password or connection string pattern (58% of real leaks are generic); no Postgres URL, AWS secret key, Stripe, Google, JWT or high entropy rules; no history scan; runs only inside an EG harness run, not as a pre-commit hook or CI job in company repos |
| Untrusted content treated as data | covered for the agent; missing for product code | rule-treat-retrieved-content-as-data governs what the agent obeys. Nothing tells an agent building the gateway that client documents in prompts are attacker controlled (LLM01, ASI01) |
| Human approval for irreversible actions | covered for the agent; missing for product agents | rule-human-approval-irreversible-actions; no card for confirmation steps in the gateway's own tools (ASI09) |
| Contain mistakes, least privilege | covered for the agent; missing for product | rule-contain-mistakes is about the agent's filesystem and credentials, not IAM roles of Lambdas or tool scopes in the gateway |
| Enforce hard boundaries mechanically | covered as principle | rule-enforce-hard-boundaries-mechanically names sandbox, permissions, CI and hooks, but lists no application security scanner |
| Injection (SQL, command, code, template, XSS) | missing | no card, no gate check |
| Authorization on every endpoint, IDOR, tenant isolation | missing | no card; this is the top risk in both OWASP 2025 and CWE 2025 and the one scanners miss |
| SSRF | missing | |
| Deserialization, path traversal, uploads | missing | |
| Input validation at boundaries, model output as untrusted input | missing | |
| Sensitive data in application logs and LLM traces | partly | the secrets card covers credentials in logs; nothing on personal or client data in logs |
| Dependencies: new packages, hallucinated names, pinning, cooldown, audits | missing | no card, no gate check on lockfile diffs |
| SAST and dependency scanners in CI | missing | no card naming Semgrep, Bandit, CodeQL, pip-audit, npm audit, gitleaks, TruffleHog, dependency review |
| Model security review (`/security-review`, plugin, PR action) and its limits | missing | |
| LLM and agentic app risks (LLM05, LLM06, LLM08, ASI02, ASI03) | missing | |

## 6. Candidate enforcement bundle for company repos

This is input for P2 synthesis, not a decision. Ordered by value per effort; each item is mechanical.

| # | Check | Where | Blocks? | Catches |
|---|---|---|---|---|
| 1 | gitleaks on staged changes | pre-commit (developer and agent) and CI over PR range | yes | secrets before they enter history |
| 2 | Route inventory test: every FastAPI route has auth dependency or is on `PUBLIC_ROUTES`; no untyped bodies | pytest in each backend repo | yes | missing authentication and validation on new endpoints |
| 3 | Cross tenant tests per resource | pytest | yes | IDOR, missing tenant filter (CWE-639, CWE-862) |
| 4 | Semgrep `semgrep ci` with `p/python`, `p/owasp-top-ten`, `p/react`, `p/typescript`, `p/secrets` plus an Earned Green rules file (raw SQL in routers, BashOperator templating, sensitive fields in logs, direct HTTP outside the SSRF helper, `dangerouslySetInnerHTML`) | CI, diff aware | yes on new high findings | injection, XSS, SSRF sinks, logging of personal data |
| 5 | Bandit with a baseline | CI | yes on new high | Python sinks, missing timeouts, unsafe YAML and pickle |
| 6 | CodeQL `security-extended` for Python and JavaScript | CI (GitHub code scanning) | yes on new high, if licensed | data flow injection, SSRF, path injection, clear text logging |
| 7 | Lockfile diff check: new direct dependency needs a recorded reason; dependency review action; `npm ci --ignore-scripts`; hashes for Python | CI | yes | slopsquatting, typosquatting, unreviewed dependencies |
| 8 | Cooldown settings in `.npmrc`, `pnpm-workspace.yaml`, `pyproject.toml` (uv) | repo config, checked by a CI grep | yes if missing | freshly compromised releases |
| 9 | `pip-audit`, `npm audit --audit-level=high` or `osv-scanner` | CI and nightly | yes on high and critical, with dated ignores | known vulnerable versions |
| 10 | TruffleHog `--only-verified` over full history | scheduled | opens a rotation task | live secrets already in history |
| 11 | Log redaction canary test; gateway tool registry test (scope and permission per tool); retrieval cross tenant canary | pytest | yes | personal data in logs, excessive agency, RAG leakage |
| 12 | Model security review (`/security-review` or the PR action) | before push or on PR | no, advisory; findings close by proof | logic and authorization issues scanners miss |

For Earned Green itself, the smallest useful moves: (a) cards for the missing classes, each with the enforcement above in its `check` list and a `retire_when`; (b) extend the gate's secret scan with a generic credential rule and a Postgres URL rule, with the bug put back to prove the gate fires; (c) an optional gate step that runs gitleaks, Semgrep and Bandit when installed in the target repo and reports new findings, failing closed when configured; (d) a lockfile diff check in the gate that flags any new dependency name and checks it exists in the registry (catches hallucinated names before install).

## 7. Caveats and open questions

1. The Veracode and GitGuardian numbers are vendor measurements; use them as direction, not as precise rates. The peer reviewed numbers (Pearce, Perry, Fu, BaxBench, USENIX package hallucination, ISSTA and EASE SAST studies, ESEM secrets) carry the argument.
2. Most studies used models from 2021 to 2025. Veracode found no improvement over time, but no study here measures the exact models the company uses today.
3. The cooldown evidence is ten attacks; the 7 day number is a judgement.
4. Airflow specific claims (templating into BashOperator, secret masking) were not checked against Airflow docs in this session; verify before a card cites them.
5. GitHub CodeQL, push protection and dependency review on private repositories need paid GitHub security products. Does company have GitHub Advanced Security, Secret Protection or Code Security? If not, Semgrep, Bandit, gitleaks, TruffleHog, pip-audit, npm audit and osv-scanner are free substitutes.
6. Model backed reviews and injection evals spend money. Under the owner's rule (no paid calls without a budget), they stay off until a budget is approved.
7. Infrastructure checks (IAM least privilege for Lambda, S3 public access block, egress) belong to the infra owner, not the CAIO scope; listed only where the code an agent writes depends on them.

## 8. Sources

| Source | Date | URL |
|---|---|---|
| OWASP Top 10:2025 | 2025 | https://top10.owasp.org/2025 |
| Fastly summary of OWASP 2025 changes | 2025 | https://www.fastly.com/blog/new-2025-owasp-top-10-list-what-changed-what-you-need-to-know |
| MITRE CWE Top 25, 2025 | 15 Dec 2025 | https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html |
| OWASP Top 10 for LLM Applications 2025 | Mar 2025 | https://genai.owasp.org/llm-top-10/ |
| OWASP Top 10 for Agentic Applications 2026 | 9 Dec 2025 | https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/ |
| Teleport summary of the agentic list | 2026 | https://goteleport.com/blog/owasp-top-10-agentic-applications/ |
| OWASP ASVS 5.0.0 | 30 May 2025 | https://github.com/OWASP/ASVS |
| OWASP Cheat Sheets (SQL injection, authorization, SSRF, deserialization, input validation, secrets, logging) | living documents | https://cheatsheetseries.owasp.org/ |
| NIST SSDF v1.2 draft (SP 800-218r1 ipd) | 17 Dec 2025 | https://www.nist.gov/news-events/news/2025/12/secure-software-development-framework-ssdf-version-12-available-public |
| NIST SP 800-218A (SSDF AI profile) | 26 Jul 2024 | https://csrc.nist.gov/pubs/sp/800/218/a/final |
| MCP security best practices | 2025 | https://modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices |
| Claude Code security | read 2026-10-03 | https://code.claude.com/docs/en/security |
| Claude Code security guidance plugin | read 2026-10-03 | https://code.claude.com/docs/en/security-guidance |
| claude-code-security-review GitHub Action | read 2026-10-03 | https://github.com/anthropics/claude-code-security-review |
| Google, Secure by Design at Google | 4 Mar 2024 | https://research.google/pubs/secure-by-design-at-google/ |
| GitHub dependency review action | read 2026-10-03 | https://github.com/actions/dependency-review-action |
| CISA alert, npm supply chain compromise (Shai-Hulud) | 23 Sep 2025 | https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem |
| Dependency cooldowns (Woodruff, via Willison) | 21 Nov 2025 | https://simonwillison.net/2025/Nov/21/dependency-cooldowns/ |
| pip 26.1 cooldown and lockfile | 20 May 2026 | https://www.infoq.com/news/2026/05/pip-261-dependency-cooldowns/ |
| Package manager minimum release age settings | 2026 | https://nesbitt.io/2026/03/04/package-managers-need-to-cool-down.html |
| Willison, lethal trifecta | 16 Jun 2025 | https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ |
| Meta Agents Rule of Two and The Attacker Moves Second (summary) | 2 Nov 2025 | https://simonwillison.net/2025/Nov/2/new-prompt-injection-papers/ |
| Nasr et al., The Attacker Moves Second | 10 Oct 2025 | https://arxiv.org/abs/2510.09023 |
| Pearce et al., Asleep at the Keyboard, IEEE S&P | May 2022 | https://ieeexplore.ieee.org/document/9833571 |
| Perry et al., Do Users Write More Insecure Code with AI Assistants, CCS | Nov 2023 | https://arxiv.org/abs/2211.03622 |
| Fu et al., Security Weaknesses of Copilot Generated Code in GitHub Projects, TOSEM | 2025 | https://arxiv.org/abs/2310.02059 |
| BaxBench, ICML | Jul 2025 | https://arxiv.org/abs/2502.11844 |
| Package hallucinations, USENIX Security (CSA research note summary) | 2025; note Apr 2026 | https://labs.cloudsecurityalliance.org/wp-content/uploads/2026/04/CSA_research_note_slopsquatting-ai-supply-chain_20260419-csa-styled-1.pdf |
| Veracode 2025 GenAI Code Security Report | Jul 2025 | https://www.veracode.com/blog/genai-code-security-report/ |
| GitGuardian State of Secrets Sprawl 2025 | Mar 2025 | https://blog.gitguardian.com/the-state-of-secrets-sprawl-2025/ |
| GitGuardian State of Secrets Sprawl 2026 (summary) | 30 Mar 2026 | https://thehackernews.com/2026/03/the-state-of-secrets-sprawl-2026-9.html |
| Charoenwet et al., static analysis tools for secure code review, ISSTA | Jul 2024 | https://arxiv.org/abs/2407.12241 |
| Semgrep*, EASE | Jun 2024 | https://dl.acm.org/doi/10.1145/3661167.3661262 |
| SAST vs LLMs for repo level vulnerability detection | Jul 2024 | https://arxiv.org/abs/2407.16235 |
| Pourleyli et al., static pass dynamic fail gap, CASCON (accepted) | Sep 2026 | https://arxiv.org/abs/2609.10762 |
| Basak et al., secret detection tools, ESEM | 2023 | https://arxiv.org/abs/2307.00714 |
