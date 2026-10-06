# AI security and code review at Hermes: blueprint

Draft, 6 October 2026. Sebastian, Chief AI Officer. We finish this after the rollout to the product repositories.

## 1. Why we do this

We are a few developers. Agents now write most of our code. Our clients send us insurance, legal and government data. One leaked key or one client seeing another client's data can cost us that client.

So a person reading every line cannot be our guard. Machines must check what agents write, before it is pushed and before it is merged. This blueprint says what we run today, how we know it works, what it found in our code, and what we do next quarter.

## 2. What exists today

### The checks

All checks ship from Earned Green. A repository gets them in one setup step.

| Check | What it stops | Where it runs | Blocks or warns |
|---|---|---|---|
| Secret scan (`awbp/secret_scan.py`) | keys, passwords and tokens in a change; personal data such as PESEL numbers, IBANs, Italian tax codes and emails at client domains | pre push hook, agent hooks, CI (next to gitleaks) | blocks; a person can still push with a logged reason |
| Test integrity (`awbp/test_integrity.py`) | deleted tests, new skips, `.only`, fewer asserts, a falling test count | pre push hook and CI | fails on those; ordinary test edits only warn; a `test-change-approved` label lets a real test fix through |
| Red on base (`awbp/red_on_base.py`) | a bug fix with no test that fails on the old code | on request and in CI | reports red |
| Client identifier check (`awbp/client_identifiers.py`) | a listed client name, slug or id in production code; code that branches on a listed client; UUID literals | pre push hook (from Stable 0.7.5), CI, agent gate | warns in hooks and CI; the agent gate fails on a listed client; a repository may choose to block |
| Dependency name check (`awbp/dependency_names.py`) | a new package that does not exist on PyPI or npm; brand new packages; lookalike names; a private name anyone could register | pre push hook (from Stable 0.7.5), CI, agent gate | a missing package fails the gate; the rest warns |
| Review command (`awbp/review.py`) | code merged with no record of which diff was reviewed; high findings left open | locally; the CI step is off by default | warns only |
| Route login test (`test_route_auth_inventory.py`) | an endpoint with no login check that is missing from the public list; untyped request bodies | the repository's own tests, in CI | fails the tests |
| Cross tenant test (`test_cross_tenant.py`) | tenant B reading or changing tenant A's object; a forged tenant id; a new id route with no test case | the repository's own tests, in CI | fails the tests |
| Semgrep and Bandit rules (`hermes-semgrep.yml`, `bandit.yml`) | SQL built from caller values, `eval` and `exec`, unsafe loading, logged request bodies, TLS checks turned off | CI, only on lines the change adds | blocks on Semgrep errors and on high Bandit findings; SQL that reaches a log or a message only warns |
| Migration check (`migration_check.py`) | a migration that drops a table or column, narrows a type or adds NOT NULL with no default | CI | blocks, unless the migration states its plan in an `eg-allow` line |
| Agent hooks (Claude Code) | a secret in the change, a force push, deleting the default branch, editing existing tests during an agent task | inside Claude Code | hard stop only for those; borderline commands ask the person; the Stop hook nudges once |

CI also runs a dependency audit (`pip-audit` and `npm audit`). All CI checks sit in one reusable workflow, `eg-required.yml`, with one final verdict.

For the AI platform we also wrote 41 gateway tests: tool registry, MCP tokens, scopes, spend limits, cross person access and a canary that checks provider keys never reach a log or a response. They sit on branch `eg/gateway-tests` and wait for CI.

We are on the GitHub Free plan. On private repositories nothing on GitHub can stop a merge. CI turns red but cannot block. Until that changes, the hooks on each machine and in the agent are the real guard, and red CI is a signal we respect.

### How a repository is set up

One Python planner, `awbp/repo_setup.py`, decides every file: the agent pointer block, hooks, settings, the pre push hook, the CI workflow and the security test templates fitted to the repository.

Two doors use the same planner:

| Door | Who uses it | What happens |
|---|---|---|
| `eg_repo_setup` in the AI Space | any agent, from any machine | the tool returns the plan (files, content, hashes, conflicts); the agent writes it locally; the server never writes into a repository |
| `tools/init.ps1` | a person or agent with an Earned Green clone | writes the same plan directly |

Setup never overwrites a file someone changed. It refreshes a file only while it still matches the hash it wrote. Hooks are on by default.

Per repository status: to fill after rollout.

### How rules reach agents

Rules live as cards in Earned Green. The AI Space serves them to every agent. Release 0.7.4 added 31 cards on review and security, and the AI Space now serves 207 current cards.

Each card quotes a source we checked and says when to retire it. That condition is never a date. Examples: a model shown to do the work unaided, newer research, or a tool that now enforces the rule.

Agents send their plan to the AI Space before coding. They get back the cards that apply and answer each one in the plan.

## 3. How we keep it honest

### Research checked at the source

A separate reader opened every source again. Of 139 numbers, 129 matched, 7 were corrected and 3 could not be found. Only checked facts went onto our sources page, which lists 72 sources. Vendor numbers carry the word vendor. Opinions carry the word opinion. The plan went through five reviews before we built anything.

### Every check proven by putting its bug back

For each check we plant the bug it exists for and watch it fire. A few counts:

| What | Bugs put back | Caught |
|---|---|---|
| Repository setup | 17 | 17 |
| CI and test templates (route, tenant, SAST gate, migration) | 12 checker faults | 12 |
| Client identifier and dependency name checks | 44 changes to the code | 44 |
| AI gateway tests | 10 | 10 |
| Secret scan, latest round | 30 | 30 |
| SQL rules, latest round | 18 | 18 |

The outside review showed our first counting scripts were too kind. They counted a scanner crash as a caught bug. Now each run freezes one copy of the code, needs a green start, credits a catch only when the named test turns red, and includes a broken scanner run that must fail the whole measurement.

### Measured on our own history

We ran the checks on old commits from six repositories. We wrote the method and the pass mark before we looked at any result. Section 4 has the numbers.

### Outside review by GPT

A model from another family reviews our work, so no model grades its own. Research says judges favour their own output (`SRC-09`) and models from different labs still share many errors (`SRC-10`). So GPT must attack with evidence: a command, a planted example, a result.

The channel is a folder, `reviews/gpt/`, with a written protocol. We write a request. GPT writes findings. We answer each one as applied, with the test that proves it, or rejected, with a reason. GPT then reruns the named tests and closes or reopens each finding. Neither side edits the other's files. GPT may never print a secret, edit code or make a paid call.

### Owner rules

| Rule | Date |
|---|---|
| Hooks never lock a developer out. A person can always push and the skip is logged. Agents get a hard stop only for clear harm. Hooks that break let the work through, except the secret scan. | 4 October 2026 |
| No check gets weaker on its own. Only I can relax a blocking check. | 4 October 2026 |
| AI review never blocks and stays out of CI for now. A missing review record is a warning. | 4 October 2026 |
| No hand written lists judging open content. A check finds things by shape, parsing or data flow. A list is fine only when its set is closed, such as SQL keywords or a driver's API. | 5 October 2026 |
| Webhook URLs are not treated as secrets. Webhook findings are ignored and not counted as open. | 6 October 2026 |
| No paid model calls without a budget I approved. | standing rule |

## 4. What the numbers say

### History measurement, 5 October 2026

We read 3,439 commits across VextrumBackend, HermesAirflow, HermesPortal, VextrumFrontend, VextrumDataFlow and ArtificialIntelligence. We kept 69 defects we could trace to the commit that caused them.

| Result | Number |
|---|---|
| Defects of the kinds the checks target (secrets, injection, weakened tests) | 14 |
| Caught at the commit that caused them | 6, all secrets in HermesAirflow |
| Committed secrets caught | 6 of 13 |
| Injection, login, dependency or logic defects caught | 0 |
| All defects caught | 6 of 69 (8.7 percent) |
| Defects that were plain logic and data bugs | 50 of 69 |
| Fix commits that carried any test | 3 of 63 |

The last two lines matter most. Most of our bugs are wrong SQL, wrong columns and crashes on empty input. No scanner sees those. A test that fails on the old code would, and our fixes almost never carry one.

### False alarms on clean changes

We also ran the checks on 60 random changes with no known defect. Google lets a check block only when fewer than 10 percent of its warnings are wrong (`SRC-06`). We use the same line.

| Check | First run | Latest run |
|---|---|---|
| Secret scan | 3 of 60 (5.0 percent) | 3 of 60 (5.0 percent) |
| Our Semgrep rules | 7 of 60 (11.7 percent), so the SQL rule went to warning | 3 of 60 (5 percent); SQL rules 2 of 60 |
| Bandit | 0 of 60 | not rerun |
| Test integrity | 0 of 60 | not rerun |

After we widened the secret patterns, all 13 historical secrets are caught. We wrote those patterns after seeing the misses, so this shows the gaps are closed. It is no fresh catch rate.

### Running the checks on real code

On 30 days of 21 repositories, the client identifier and dependency checks found 4 defects in our own checks that our green test suites had missed. The dependency check read 132 new packages: none missing, one private name still free on PyPI.

The first CI run, on the AI platform backend, took about 2 minutes. It found `/metrics` open to the internet, with traffic and error counts per route and no client data. We closed it the same day. The gateway tests found a status route that always failed with a server error.

### What GPT found

| Request | Findings | High | Outcome |
|---|---|---|---|
| `RQ-001`: client identifier, dependency name and review checks | 13 | 5 | all accepted; second check closed 11; 2 open |
| `RQ-002`: widened secret scan and SQL rules | 7 | 4 | all accepted; fixes applied; waiting for GPT's second check |

GPT disagreed with every verdict we asked about. In plain words, it showed:

* a string that only looked like an allow marker switched off a real finding;
* a tenant comparison split over two lines went unseen;
* a package lookup that failed was reported as checked;
* review calibration gave credit for an unrelated style comment;
* placeholder words hid real webhook credentials;
* brackets or two joined strings hid a credential from the secret scan;
* a capitalised name was enough to make tainted SQL look safe;
* a log message containing SQL words blocked a push;
* a global email exemption overrode a listed client domain.

What we changed: the checks now parse the code. They no longer scan it line by line. Client identity comes only from the repository's client inventory. Package lookalikes use a measured snapshot of the 10,000 most used PyPI and npm packages. A check that could not run says NOT CHECKED and never PASS. The scoring scripts were rebuilt as described in section 3.

### What we do not claim

* One reader triaged the defects and judged the false alarms.
* Generic fix commits were sampled at 14 percent.
* We claim no gain in correctness or security from any of this yet.
* Nobody has run a review through `awbp/review.py` on a real change. The four review lenses are not calibrated with a real reviewer.
* The public Semgrep packs, gitleaks and the migration check were not measured on history. Nothing covered JavaScript or HTML.

Live false alarm rates and red to green counts from the product repositories: to fill after rollout.

## 5. What we found in our code

The findings ledger holds 95 findings. 67 are open, 22 are closed and 6 webhook findings are ignored by the owner rule. No secret value appears here or in the ledger.

### Karol (platform and credentials)

| Severity | Repository | Finding |
|---|---|---|
| high | HermesAirflow | Old commits hold a production database password, AWS keys, OpenAI keys, a Zyte key, an FTP password and an email service token. They were removed later but stay in history. Each must be rotated. (`F-017` to `F-020`) |
| high | HermesAirflow | A database URL with a password to a production database host sits in current code. (`F-023`) |
| high | HermesAirflow | A messaging API token is written into current code. (`F-024`) |
| high | HermesPortal | A data route compares an API key from the URL with a key written into the code, so the key travels in URLs. (`F-025`) |
| high | HermesPortal | An API key is sent from page HTML, so anyone loading the page can read it. (`F-077`) |
| high | VextrumBackend | The token signing secret falls back to a value written in the code. If the setting is missing anywhere, anyone with the code can sign tokens. Shared with the Vextrum backend team. (`F-092`) |
| medium | GitHub organisation | Two factor sign in is not required. (`F-008`) |
| medium | HermesAirflow | Likely API keys in several spiders, still to verify. (`F-026`, `F-078`) |
| medium | HermesPortal | SQL built with f strings and a hand written escaper. (`F-027`) |
| medium | ArtificialIntelligence | Login has no rate limit in code. Shared with AI. (`F-003`) |
| unknown | ArtificialIntelligence | Two deploy env files are tracked. Confirm they hold no secrets. (`F-005`) |
| unknown | VextrumBackend | 18 of 409 routes have no login dependency. Some are public by design; each needs a reason or a fix. (`F-007`) |
| low | HermesPortal, HermesAirflow | A raw title in a download header; a public search key. (`F-028`, `F-029`) |

### Product teams

| Severity | Team | Finding |
|---|---|---|
| medium | Portal | SQL built from hand escaped values across several route files, 80 places. These warn until Portal declares its query helper to the rule. (`F-079`) |
| low | Portal | UUIDs written into routes and a migration; a personal machine path in a script. (`F-043`) |
| low | Airflow | About 90 pipelines are named by client. Accept, exclude or rename. (`F-039`) |
| low | Vextrum | An export file name defaults to one client's name. (`F-040`) |
| low | Airflow with AI | A training script writes a universe id into code. (`F-044`) |
| info | Vextrum | Demo SQL and frontend catalog entries name clients. (`F-041`, `F-042`) |

### AI (Earned Green and the AI platform)

| Severity | Finding |
|---|---|
| high | Four `RQ-002` defects in our own secret scan and SQL rules. Fixes are applied and wait for GPT's second check. (`F-083`, `F-084`, `F-086`, `F-089`) |
| high | Review calibration needs a regression suite GPT is allowed to read. We wrote one; it waits for GPT's second check. (`F-070`) |
| medium | The installed pre push hook lacks the client and dependency checks until Stable 0.7.5. (`F-072`) |
| medium | The secret name rule matched words inside longer names, with 240 false findings on our own tree. A fix is applied with `RQ-002`. (`F-082`, `F-085`) |
| medium | SQL in a log message blocked as SQL; the scoring script counted crashes. Fixes are applied. (`F-087`, `F-088`) |
| medium | AI platform master went red on a fictional test password. It needs an allowlist entry that records where the value came from. (`F-090`) |
| medium | `hermes-ai-meter` is not registered on PyPI. Whoever registers the name gets installed wherever pip reads KairosProposalAgent. (`F-037`) |
| medium | No SAST rules of our own for JavaScript or HTML. The one injection bug in history was an XSS in HTML. (`F-032`) |
| low | AI platform: large request bodies read before the size check; health check fails hard; no log redaction filter; an approval can grant more scope than asked; search text in URLs. (`F-002`, `F-004`, `F-013`, `F-014`, `F-016`) |
| low | Evaluations: a test broke because its price date passed; any operator can pause or start anyone's schedule. (`F-006`, `F-015`) |

The rest are low and info items on Earned Green itself: card wording, a Semgrep timeout on 16 large files, a list of fake domains that is wrong in three places, and coverage limits the gate should show.

Findings from the rolled out repositories: to fill after rollout.

## 6. Decisions and open questions

**Decided 6 October 2026: the client list comes from the Portal.**
The client identifier check needs to know who our clients are. Nobody keeps a list by hand. The master list is the Portal's `ops.clients`, the client directory the workflow board, initiatives, daily view and financial management already use. Organisations from `webpage.organizations`, `vextrum.clients` and the Vextrum database's `vextrum_v0.organizations` are added so a client that only exists as a login is still covered. Short forms that code uses, like `todini` in a DAG name, are generated from the names. The AI Space backend reads these tables and serves the list with the time it was read. A new client is covered the moment someone adds it in the Portal. If the list cannot be read, the check says so and does not pass.

**Decided 6 October 2026: public routes are marked in code.**
A route that is meant to be open carries a marker with its reason, next to the route. The login test reads the markers from the app. A route with no login check and no marker fails. The reason is reviewed in the same pull request as the route.

**Decided 6 October 2026: webhook URLs are not treated as secrets.**
The secret scan ignores Slack and Discord webhook URLs. Anyone who has one can post into that channel and read nothing.

**Question 3. GitHub Team.**
My decision so far is no, until I raise it with the team. Team costs 4 USD per user per month for the first 12 months; the later price is not shown (`SRC-70`). It lets each repository require checks and a reviewer before a merge. Without it, red CI cannot block anything. Actions minutes: 2,000 a month on Free and 3,000 on Team for private repositories.

Smaller decisions also wait on me: the scope an approval may grant (`F-014`), shared schedules in Evaluations (`F-015`) and how the allowlist entry for `F-090` reaches master.

## 7. Next quarter

All due dates are proposed.

**Phase 1. Hardening round and Stable 0.7.5.** Due 16 October 2026. Status: in progress.
* GPT closes `RQ-001` and `RQ-002` on its second check.
* Commit the open work; I approve Stable 0.7.5.
* The pre push hook that setup installs carries the client and dependency checks.
* Done when: both requests read closed, 0.7.5 is promoted, and the AI platform master is green.

**Phase 2. Credential rotation.** Due 23 October 2026. Status: to do. Owner: Karol.
* Rotate every credential in the high findings, starting with those still in current code.
* Move them to environment settings.
* Require two factor sign in for the organisation.
* Done when: each high credential finding is marked rotated in the ledger.

**Phase 3. Rollout, first wave.** Due 6 November 2026. Status: to do.
* VextrumBackend, HermesAirflow and HermesPortal, one at a time, through the setup planner.
* Every route gets a login check or a reason.
* Production is never touched.
* Done when: each repository runs `eg-required` green or red for a named finding.

**Phase 4. Rollout, second wave.** Due 20 November 2026. Status: to do.
* VextrumFrontend, VextrumDataFlow and KairosProposalAgent.
* Then the other active repositories, by 11 December 2026.
* Done when: every active repository has the checks, and sections 2, 4 and 5 are filled.

**Phase 5. Fixed list warning check.** Due 13 November 2026. Status: to do.
* A check that warns when a change adds a literal word list used to match outside text.
* Tests with varied inputs that catch the effect of such a list.
* Done when: the bug put back fires and the check warns on the known Kairos case.

**Phase 6. Mutation testing on changed lines.** Due 4 December 2026. Status: to do.
* Mutate only the lines a change touches and show the survivors.
* Warning first.
* One timing check per repository before we switch it on.
* Done when: it runs in CI on two product repositories within the agreed minutes.

**Phase 7. Hidden acceptance tests.** Due 11 December 2026. Status: to do.
* A separate agent writes acceptance tests from the task text, before the code exists.
* The tests vary their inputs, so code that fits one example fails.
* The implementing agent cannot read them. High risk work only.
* Done when: three real tasks ran this way and the tests caught at least one planted defect.

**Phase 8. Pysa data flow pilot on VextrumBackend.** Due 18 December 2026. Status: to do.
* Run Pysa on VextrumBackend with a decision rule written first.
* Keep it only if it measures well against our history and false alarm line.
* Done when: a written keep or drop decision with the numbers.

**Phase 9. GitHub Team decision.** Due 13 November 2026. Status: to do.
* I raise it with the team, with the cost and what it gives.
* Done when: a yes or no is written in the plan.

**Phase 10. Performance checks.** Due 18 December 2026 for the design. Status: to do.
* Decide which slow paths deserve a check and how to measure them.
* Done when: a design with a decision rule is written.

## 8. Sources

All 72 sources sit on the Earned Green sources page, `Setup/review-and-security-sources.md`, each with the quote we checked. The six this blueprint leans on most:

* `SRC-03` SWR Bench: one AI review finds about a quarter of real problems. [arxiv.org/abs/2509.01494](https://arxiv.org/abs/2509.01494)
* `SRC-14` ImpossibleBench: stuck agents edit tests. [arxiv.org/abs/2510.20270](https://arxiv.org/abs/2510.20270)
* `SRC-56` Scanners at review time miss most vulnerabilities. [arxiv.org/abs/2407.12241](https://arxiv.org/abs/2407.12241)
* `SRC-31` MITRE CWE Top 25, 2025: missing authorization ranks fourth. [cwe.mitre.org](https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html)
* `SRC-52` Package hallucination: models invent package names. [arxiv.org/html/2406.10279](https://arxiv.org/html/2406.10279)
* `SRC-70` GitHub pricing. [github.com/pricing](https://github.com/pricing)

---

## Notes to the lead (outside the blueprint)

Conflicts between sources (latest used):

1. Semgrep false alarms: the history measurement says 11.7 percent and demotes the SQL rule to warning. The later fix round says 3 of 60 (5 percent), so errors stay. The blueprint uses the later figure and shows both.
2. Secret false alarms: the fix round says 3 to 1 changes; the `RQ-002` secret round says 3 of 60 (5.0 percent). The blueprint uses 5.0 percent.
3. CI run time: the prep note estimated 7 to 9 minutes; the research note says 2 to 4; the change log says about 2 minutes for the first run. The blueprint says about 2 minutes.
4. Semgrep rule count: the plan and templates log say 14 rules ship. The working tree file holds 16 rules after the `RQ-002` round, uncommitted. The blueprint gives no count.
5. The research note lists the client identifier check and the review command as still open. Both are built now. The blueprint follows the later builds.
6. `Setup/review-and-security-sources.md` still carries the old draft header. The plan says it was promoted in 0.7.4; Stable 0.7.5 fixes the header.
7. The plan's top line still reads "owner go to commit and push" for 0.7.4. The change log is newer, so I used the change log.
8. The change log puts performance checks and GitHub Team in "next quarter". I dated them in Q4 as the brief asked. Check whether the owner meant Q1 2027.

Claims I could not verify:

1. The brief mentions the `RQ-002` second check. `reviews/gpt/findings/RQ-002.md` ends with "findings posted" and has no second check section. There is no `responses/RQ-002.md` yet. The blueprint says the fixes wait for GPT's second check.
2. The unsealed regression suite for `F-070` exists per the SQL fixer (25 passed), but GPT has not rerun it. The ledger still shows the finding reopened.
3. The secret scan fix status: `F-030`, `F-031`, `F-033` and `F-034` read "fixed (uncommitted)". I counted them as closed, which gives 22 closed. Counting uncommitted fixes as open would change the totals.
4. I did not read the 0.7.4 pre push hook. The claim that only the secret scan stops a push comes from the 0.7.5 candidate report.
5. The client inventory options in Question 1 are my framing. The sources only say ownership is open and the inventory records its source, export date and maximum age.
6. Bandit and test integrity were not rerun on the clean sample after the fix rounds; the table says so.

Sections waiting for rollout: section 2 per repository status, section 4 live false alarm and red to green counts, section 5 findings from rolled out repositories, and the phase 3 and 4 dates.
