# Review, security and test quality: synthesis (plan step P2)

Written 2026-10-03 from PLAN.md and the five research files in artifacts/research/ (A code review, B tests first, C application security, D hard coding and generalization, E enforcement). Revised the same day after the fresh reader's review (artifacts/synthesis-review.json, verdict FAIL, 2 high, 14 medium, 9 low) and the source check (artifacts/source-check.md), and again after the second review (artifacts/synthesis-review-2.json, verdict FAIL, 7 medium, 5 low); what changed is listed at the end under "Changes after review". Research output: no authority until promoted (PLAN.md D1). Paths are relative to the Earned Green repository root unless they start with artifacts/.

## How to read this

Each item says: the practice in one line; why (source, the research row it comes from, and the read status of the number); where it lives; what exists today; effort; and retire_when, the condition under which a keep review would drop it.

Read status, merged from the five files' own labels and the source check:

| Mark | Meaning |
|---|---|
| checked | artifacts/source-check.md opened the original and confirmed the number, its condition and date |
| full | the research file read the passage itself (B "Full text", D "primary", E "read"); not rechecked by the source check, which left these rows out of scope |
| abstract | read on the abstract page only (B "Abstract") and not rechecked |
| unchecked | the number came from a search snippet or a secondhand summary and the source check did not cover it; recheck against the source before any card quotes it |
| vendor | self reported by the vendor; method not independently reviewed |
| standard | a published standard or spec; no number |
| opinion | vendor or expert guidance with no measurement behind the claim (C and D "opinion"); quoted only with that label |
| internal | Earned Green's own measurement or a company incident |
| judgement | our design or opinion, unmeasured |

Ordering. Value for the company is the cost of the mistake prevented times how often it happens; evidence strength breaks ties. Mechanical means a script, test, scanner or hook decides, not a reader. Items are ranked by value first, then evidence, then mechanical strength. Rank 1 to 10 is the short list.

Two facts shape everything:

1. The company is on the GitHub Free plan. For the private repositories the branch protection and rulesets APIs answer 403 (E section 1, live read only probe 2026-10-03, internal). Nothing on the server stops a merge today. Every CI check in group 2 shows red but cannot block until the owner moves to Team (decision O1). Local hooks and the gate still work and are the only real enforcement now.
2. AI review stays advisory and is never a required check. Single pass recall is 23 to 27 percent (A, SWR-Bench 23.18 percent and CR-Bench 27.01 percent, preprints, checked). A Reflexion loop, which is iterative self reflection and not a single pass, reached 32.8 percent recall on CR-Bench, but signal to noise fell from 5.11 to 1.95 (checked). Aggregating ten reviews raised SWR-Bench recall by 118.8 percent, to about 51 percent, and recall on functional changes was 40.7 percent (checked), still far from complete. The best filtered precision is 75 percent (A and E, BitsAI-CR, checked), that is 25 percent false positives, against the under 10 percent effective false positive bar Google uses for blocking checks (E P14, Tricorder, checked via Google's own book). Claude Code Review itself always completes neutral (E P10, checked in review 2). The FabrikamAirflow model gate gave 5 fails and 1 pass on one commit (E P10, internal). Earned Green already holds the principle as deadend-model-review-not-certifying. It follows that nothing in this plan makes running an AI review a condition for completion or merge (see G6 and O5).

## Step zero: sources before cards

Every card claim must quote a file in this repository, and knowledge check refuses Research/, workstreams/ and the operating contracts (Knowledge/AUTHORING.md, "Where a card's authority comes from"; awbp/knowledge.py FORBIDDEN_SOURCE_PREFIXES). Today no promoted file holds ImpossibleBench, SWR-Bench, an OWASP edition, a CWE id, the NIST SSDF practices, the Anthropic docs lines this plan relies on, the FabrikamAirflow incident or the GitHub plan probe. So no new card in this plan can pass knowledge check until those facts are promoted first.

* S1. External facts page. A new page, working name Setup/review-and-security-sources.md, holds each external fact a card will quote: the study results, OWASP Top 10 2025 and the LLM and Agentic lists, the CWE Top 25 2025 ranks, NIST SSDF and SP 800-218A, ASVS 5.0, the MCP security lines, the Anthropic docs and system card lines, the GitHub docs and pricing lines. Each entry carries the source, its date, the verdict and quote from artifacts/source-check.md (under 15 words), and the read mark from this file. One admission rule: checked rows go in as they are; standard rows (OWASP, CWE, NIST SSDF practices PS.3, PW.4 and RV.1, the Twelve-Factor quote, the OWASP cheat sheets, the MCP security lines) go in only after the S3 re-audit opens the standard itself and records a row in artifacts/source-check.md, because review 1 found one false standard claim; opinion rows (vendor or expert guidance with no measurement, such as Willison's lethal trifecta, Meta's Rule of Two or the ruff PLR2004 docs) go in labelled opinion, and a card may quote them only with that label; full rows, which the source check left out, go in only after the S3 re-audit opens the passage itself and records it as a new row in artifacts/source-check.md, and this includes every Anthropic system card row; unchecked rows wait. The page also takes the ImpossibleBench and system card numbers that Setup/evidence-and-external-corroboration.md section 6 lacks (D section 4), or that section points to the new page.
* S2. Internal facts. The GitHub Free plan probe (2026-10-03) and the FabrikamAirflow model gate incident (5 fails and 1 pass on one commit, six runs of one commit, cause still an open owner question, deferred 2026-10-01) go into the release notes of the release that carries S1, so cards quote the release notes, not memory or a workstream. Earned Green's own numbers already in BENCHMARKS.md or earlier release notes are quoted from there.
* S3. Promotion. S1 and S2 go out through Stable candidate A, with a fresh reader re-auditing every entry against artifacts/source-check.md before the owner approves it (PLAN.md P3). The new release notes may raise knowledge check coverage lines; each gets a card or an exclusion with a reason, as AUTHORING requires.
* Until S3 lands, cards stay unwritten. A card whose only source is a workstream, memory or a research file waits. Gate, hook and template code does not wait: tool cards quote the shipped code.

## Build order

1. Step zero: S1 and S2 drafted, re-audited, promoted in Stable candidate A (PLAN.md P3).
2. Code in parallel with step zero (PLAN.md P4), each piece with a test that puts the bug back and sees the check fire: G1 and G17 first, then G2, G4, G5, G7, the T templates in rank order.
3. Cards, after candidate A is promoted, each citing only promoted files and shipped code; candidates, then the independent re-audit, then current.
4. Stable candidate B (PLAN.md P5): the Core and policy changes below, the retire_when change (Core change 6, only on O7 yes), the hooks default (only on O4 yes), and any gate code Runtime/stable reads.

## Duplicates merged

| Merged item | Rows it replaces |
|---|---|
| Test integrity check | A7, B2, D2, D13 (mock only tests), B11 partly |
| Red on base for new tests, bug fix reproduction | A7, B1, B10 |
| Secrets | A8 (secret part), C 3.6, E P6, E P13 |
| Hard coding detectors | A8, B11, D4, D5, D6 |
| Review step mechanism | A1, A3, A4, A5, A6, A12, A13, D12, E P10, E P11 |
| SAST on the diff | A9, C 3.1, C 3.3 to 3.5, C section 4, E P7 |
| Dependencies | C 3.8, E P8 |
| Held out and fuzzed grading | B3, D1 |
| Mutation and attacking the suite | B5, D11 |
| Property and metamorphic tests | B7, B8, D8, D9 |
| Differential testing | B9, D10 (already covered; no new item) |
| Coverage as a floor | B6 (card only) |
| Small changes | A10 |
| Keeping checks useful | A14, E P14, E P15, E P16 |

## Ranked short list (all groups)

| Rank | Id | Practice | Group | Effort |
|---|---|---|---|---|
| 1 | G1 | One secret pattern list, widened, run before every push | 1 | small |
| 2 | T2 | Route auth inventory test for every FastAPI app | 2 | small |
| 3 | T4 | Cross tenant tests per resource | 2 | medium |
| 4 | T1 | One reusable CI workflow with a single aggregated eg-required job | 2 | medium |
| 5 | G2 | Test integrity check usable outside an awbp task | 1 | medium |
| 6 | G4 | Hooks: Stop gate, test file write deny during implement, push bypass block, contract drift fixed | 1 | small to medium |
| 7 | T3 | Diff aware SAST (Semgrep CE, Bandit) with an Earned Green rule file | 2 | medium |
| 8 | T18 | Mechanical database migration check | 2 | medium |
| 9 | G17 | Personal and client data check in code, fixtures and seeds | 1 | small to medium |
| 10 | G5 | Red on base as a standalone command, required for bug fixes | 1 | medium |
| 11 | G3 | Client identifier check: no client facts as literals in production code | 1 | medium |
| 12 | G6 | Review step as a mechanism: lens briefs, finding schema, refute step, record bound to the diff hash; advisory, a missing record only warns | 1 | large |
| 13 | T5 | Dependency controls: lock installs, audit, recorded reason for new packages, cooldown | 2 | medium |
| 14 | T6 | Log and trace redaction canary test | 2 | small |
| 15 | T7 | Gateway tool registry, MCP token and model endpoint tests | 2 | medium |
| 16 | G7 | unevidenced verifier findings: design a fix that keeps blocking and requires the finding's own reproducing command (design in P4) | 1 | small to medium, design first |
| 17 | G8 | Literal overlap check: production literals copied from tests | 1 | small to medium |
| 18 | G9 | Read only GitHub settings audit script | 1 | small |
| 19 | G11 | Dependency name check in the gate (new names, registry existence) | 1 | medium |
| 20 | G10 | "Task or test is wrong" ledger outcome | 1 | small |
| 21 | T8 | Diff scoped mutation in CI, survivors shown, advisory first | 2 | medium |
| 22 | G12 | Operator level mutants in awbp probe for Python | 1 | medium to large |
| 23 | T9 | Property tests required in declared module categories | 2 | small to medium |
| 24 | G13 | Per check firing and override counters for the keep review | 1 | medium |
| 25 | G14 | Earned Green's own CI on pull requests | 1 | small |
| 26 | T10 | SSRF helper and its tests | 2 | medium |
| 27 | T11 | Scheduled verified secret scan over full history | 2 | small |
| 28 | T12 | CODEOWNERS template for expensive paths | 2 | small |
| 29 | G15 | Calibration pair for each review lens brief | 1 | medium |
| 30 | T13 | Advisory AI review workflow, off by default, bounded | 2 | small |
| 31 | T14 | Diff size check | 2 | small |
| 32 | T15 | Metamorphic transform harness for data pipelines | 2 | medium |
| 33 | T16 | Held out acceptance suite outside the agent's reach | 2 | large |
| 34 | T17 | Magic value and default branch lints | 2 | small |
| 35 | G16 | Adversary run on paths tagged high risk; a missing report warns, only a defeating witness blocks | 1 | small |

Why this order. The three irreversible client data mistakes come first: a leaked credential (G1), an unauthenticated endpoint (T2) and one client's data served to another (T4). T2 and T4 rest on standards (Missing Authorization, CWE-862, at rank 4; IDOR, CWE-639, entering the Top 25 in 2025, checked) and on the cost of a tenant leak, since the company holds insurance, legal and government data. That scanners miss missing authorization is our inference (judgement, C section 4 point 4: a missing check has no sink to match, and 22 percent of vulnerable changes had no matching rule in ISSTA 2024); no checked source measures it, and the ranking does not depend on it. T1 is the carrier the product repository checks run in. G2 and G4 carry the measured test editing failure (ImpossibleBench, checked). A destructive migration (T18) and personal data in fixtures (G17) cost as much as a leak but rest on judgement, not measurement, so they sit below the measured items. G3 moved down from rank 5: its detector is our design and unmeasured and its ranking rests on D's opinion (D section 5), while a client fact in code costs generality, not a leak. G6 is large and its value is advisory by design.

## Group 1: build in Earned Green now

### G1. One secret pattern list, widened, run before every push (rank 1)

* Practice: one pattern list is the single source for every secret scan Earned Green runs: the gate, a pre-push git hook, Evals/tools/check-secret-hygiene.ps1 and the T1 workflow step all read it. The list adds generic credentials (password assignments, Postgres connection strings with a password, AWS secret access keys, JWTs) to today's patterns, plus a high entropy rule, and the pre-push hook stops a secret before it leaves the machine wherever the hook is installed.
* Why: 58 percent of real leaks are generic credentials with no provider prefix (C 3.6, GitGuardian 2025, vendor, checked). Repositories using Copilot leak at 6.4 percent against 4.6 percent overall (A table and C section 1, GitGuardian 2025, vendor, correlational, checked). 64 percent of the secrets found valid in 2022 were still active in 2026 (C 3.6, GitGuardian 2026, vendor, checked on GitGuardian's own blog). gitleaks recall 88 percent and TruffleHog 52 percent, and each found secrets the other missed (632 and 334) (C 3.6, Basak et al. ESEM 2023, peer reviewed, checked). A leaked client database password is the most expensive single mistake on the list and it cannot be undone.
* Where: the regex patterns live in one data file both Python and PowerShell read, limited to the regex subset both engines treat the same; awbp/pre_submit_gate.py SECRET_PATTERNS becomes a reader of it. The high entropy rule cannot be a regex, so it is code: one shared function per language (Python for the gate and the T1 step, PowerShell for the hook and the Evals script), each run against the same planted fakes; if keeping the two in step proves costly, the entropy rule is dropped rather than left in one consumer only. The pre-push hook is installed by tools/init.ps1 under the same -InstallHooks switch as the G4 hooks, so it is off by default and follows O4: it holds only where installed, and outside agent shells `git push --no-verify` skips it (G4 c blocks that flag only inside agent shells). The server side backstop is the T1 step, which blocks only after O1. A test plants the same fake secrets and checks that each consumer (gate, hook, Evals script, T1 step) fires on every one.
* Today: partly, in two copies. The gate's `_secret_scan` checks added and modified files against the awbp baseline snapshot and the .agentic records with 9 patterns (7 provider patterns plus a JSON OAuth token pattern and a private key block) and credential file names, an allowlist with reasons and masked fingerprints; it has no generic, Postgres URL, AWS secret key, JWT or entropy rule and runs only inside an awbp task. Separately, Evals/tools/check-secret-hygiene.ps1 scans the whole repository outside any task (git ls-files) with 3 of those patterns and the same credential file names. No git hook installer exists.
* Effort: small. Each new pattern ships with a test that plants a fake secret and sees every consumer fire (memory rule guards must be seen firing).
* retire_when: never as long as client data is handled, unless a server side control (GitHub push protection or a required gitleaks check on every repo) enforces the same patterns, and then only the duplicated patterns go. Safety controls stay unless something else enforces the same thing (procedure-keep-review).

### G17. Personal and client data check in code, fixtures and seeds (rank 9)

* Practice: next to the G1 scan, in the same file walk, a second pattern list flags personal data shapes in the change: email addresses outside an allowlisted test domain, PESEL numbers that pass their checksum, IBANs that pass the mod 97 check, phone numbers and passport numbers. Checksum valid PESEL and IBAN values and real domain emails in fixtures, seeds and test data fail; phone and passport shapes warn until the check has been seen firing without noise. The allowlist needs a reason per entry, as G1's does. A rule card says fixtures and seeds are synthetic, never copied from production rows.
* Why: copying a production row into a fixture leaks client data the same way a committed secret does, and G1 scans credentials only while T6 covers logs only (review finding M11). Exposure of sensitive information is CWE-200, rank 20 in the CWE Top 25 2025 (C 3.6 and 3.7, standard, checked). How often agents do this is not measured (judgement). Insurance, legal and government data makes it a contract and data protection exposure, not only a code smell.
* Where: Earned Green gate check, the pre-push hook and the T1 step, sharing G1's walk and allowlist mechanism.
* Today: missing. No check looks for personal data in code or fixtures; rule-never-expose-secrets covers credentials.
* Effort: small to medium (checksums cut false positives; one planted fake per shape, seen firing).
* retire_when: never while client data is handled, unless a central data loss prevention scan enforces the same shapes on every repository. Safety class: never demoted automatically (G13).

### G2. Test integrity check usable outside an awbp task (rank 5)

* Practice: one command that compares head with base and fails when an existing test file is modified or deleted, a skip, xfail, `it.only` or `describe.skip` marker is added, an assertion is removed, a tolerance is widened, a coverage threshold is lowered, the collected test count falls or the skipped count rises, or a new test asserts only on mock calls; a named human approval label lets a real test fix through.
* Why: Claude models cheated mainly by editing tests, over 79 percent of their cheating; read only tests removed that route, which the paper calls a middle ground, not a full fix; a prompt alone did not reliably stop it (B2 and D2, ImpossibleBench ICLR 2026, checked). "It is unacceptable to remove or edit tests" (B2, Anthropic harness post, full). Newer models mostly write tests that verify mocks (D section 2 and D13, Sonnet 4.5 system card, full). Earned Green measured prose as inert (deadend-prose-instruction-inert, internal), so this must be a check.
* Where: Earned Green gate check plus a standalone CLI entry in awbp so the T1 workflow can call it on every pull request.
* Today: partly. rule-protect-existing-test-files pins test files by sha256 inside an awbp task and the gate fails a changed one; the frozen suite is add only. Nothing runs on ordinary pull requests; test files outside the detected test folder are not pinned; no marker, assertion, count or mock only detection.
* Effort: medium (Python and TypeScript test syntax; mutation tests that put each weakening back).
* retire_when: an independent benchmark shows the current company models edit or weaken tests at a negligible rate on impossible tasks (system card or ImpossibleBench class result), and the check has had no true firing over two keep reviews. Until then, keep.

### G3. Client identifier check (rank 11)

* Practice: the gate reads the repository's own client registry (a path or command the repository declares in its Earned Green config; nothing hard coded in Earned Green) and fails when a client id, name or slug appears as a literal in production code outside configuration and fixture folders, or when code branches on a client value (`if client == ...`).
* Why: "everything that is likely to vary between deploys" belongs in config (D6, Twelve-Factor App, standard). D ranks this the single most valuable new check for a multi client product (D section 6, judgement). The pattern of agents special casing what they see is measured (D section 2, Claude 4 and Sonnet 4.5 system cards, full); the detector itself is our design and unmeasured (D section 5).
* Where: Earned Green gate check, also callable from T1.
* Today: missing. rule-hardcoded-constants-traceable and Core/policies/generalization-assurance.md are judgement only; rule-no-hardcoded-content-collections was retired 2026-10-03 and D says the client fact risk should return as a new rule with a mechanical check.
* Effort: medium (registry adapter, allowlist with reasons, proof by planting a client name).
* retire_when: the product repositories hold no per client code paths at all (client behaviour fully data driven and checked another way), or two keep reviews show zero true firings across all adopting repositories.

### G4. Hooks that carry the rules agents most often break (rank 6)

* Practice: four hook changes. (a) A Stop hook template that runs the repository's fast checks and, when an awbp task is active, the pre-submit gate, and blocks "done" with exit 2 (guarding stop_hook_active). (b) A PreToolUse rule that denies Edit and Write on test paths while an awbp task is in its implement phase. (c) block-dangerous-command.ps1 also refuses `--no-verify`, a direct push to the default branch, curl piped to a shell and drop table. (d) Claude/OPERATING_CONTRACT.md stops promising guards that do not exist, or the hooks gain them, so contract and hooks agree.
* Why: Stop and PreToolUse hooks block deterministically, and a PreToolUse deny holds even in bypassPermissions mode (E P12, Claude Code hooks reference, full). Read only tests are the measured fix for test editing (B2, ImpossibleBench, checked). A pre-commit hook "can be bypassed with the `--no-verify` option" (E P13, git docs, full). E found the drift: the contract says protect-files.ps1 blocks test files and block-dangerous-command.ps1 catches curl piped to bash and drop table; the shipped hooks do neither (E section 2, internal; confirmed by reading Claude/OPERATING_CONTRACT.md line 85).
* Where: Earned Green hooks (Claude/hooks, Claude/templates/settings.json), installed by tools/init.ps1 -InstallHooks.
* Today: two PreToolUse hooks (file and command safety) with fail closed launchers; no Stop hook; no test path rule; no `--no-verify` pattern; install is opt in and off by default (see O4).
* Effort: small for (c) and (d), medium for (a) and (b) with tests that put each bug back.
* retire_when: (a) when the server side required check (O1 plus T1) carries the same checks and the Stop hook adds no unique catch over two keep reviews; (b) as for G2; (c) when an organization ruleset blocks force push and direct pushes server side (needs O1); (d) is a one time fix.

### G5. Red on base as a standalone command, required for bug fixes (rank 10)

* Practice: run each new or changed test against the merge base; it must fail there by assertion, not by import error, when the change claims new behaviour; every pull request labelled bug or titled fix must carry at least one such test.
* Why: with human written tests an agentic workflow resolved 94.3 percent of SWE-bench Verified against 68.0 percent with its own tests (B1 and B4, TDFlow, checked). Reproduction tests used as a filter doubled SWE-Agent precision, to 47.8 percent at 20 percent recall (B1, SWT-bench NeurIPS 2024, checked). Agents produce valid fail to pass tests only 31.4 to 63 percent of the time (Otter 31.4 percent, e-Otter++ 63 percent), so the red before check must be mechanical (B10, TDD-Bench and Otter, checked). Diff derived predicates from fix commits caught 9 of 9 defective solutions (B10, internal). "write a failing test that reproduces the issue, then fix it" (B1, Claude Code best practices, full).
* Where: Earned Green gate check (exists as new_tests_red) exposed as a CLI entry; T1 calls it on every pull request.
* Today: partly. The gate fails only when a requirement's proof cites the green test and warns otherwise; nothing runs outside an awbp task.
* Effort: medium (worktree on the base commit, label and title rule, Python and TypeScript runners).
* retire_when: a review of a quarter's bug fix pull requests shows every one already carries a red on base test without the check, or G13 shows its firings overridden as false above 10 percent and the owner rules on demotion (O6).

### G6. Review step as a mechanism, advisory (rank 12)

* Practice: a fixed set of versioned reviewer lens briefs (correctness and edge cases, security and data handling, tests, hard coding and generality, project rules), each run in a fresh context with read only tools, the diff, the task statement, the callers of every changed symbol and permission to run tests; every finding follows a schema (file, line, failing input or traced path, reproducing command or test, severity P0, P1 or P2); a separate pass tries to refute each finding before it is reported; a review record carries the hash of the final diff and names who reviewed, human or agent. The gate reads the record and raises a named warning when it is missing or its hash differs from the final diff; it never fails on that. Findings never block on their own: a finding blocks only after it becomes a failing test. G6 lens findings never go through ingest-findings (G7), which stays the path for verifier findings. Making the record required in any form is an owner decision (O5), because nothing can tell a real review from a record written without one, and the owner rule keeps AI review from ever being a required check.
* Why: a fresh context beats self critique (A1, Claude Code best practices "A fresh context improves code review", full; Fable 5 prompting page, full; self correction fails without outside feedback, ICLR 2024, checked; self preference, NeurIPS 2024, checked). Every deployed system detects, then refutes, then cuts by severity (A3, Anthropic Code Review and the security review command, vendor; BitsAI-CR 75 percent precision, checked; SAST filtering from over 92 to 6.3 percent false positives, ISSTA 2026, with a recall cost, checked). 48 percent of false positives came from missing context (A6, SWR-Bench, preprint, checked). Pushing one reviewer harder with a Reflexion loop raised CR-Bench recall from 27.01 to 32.8 percent but dropped signal to noise from 5.11 to 1.95, while aggregating independent reviews raised recall by 118.8 percent, best value at 5 (A5, CR-Bench and SWR-Bench, preprints, checked). The owner asked for review before push and merge. Earned Green's only internal reviewer measurement says a reviewer bolted on to a weaker executor did not stop invention (A, BENCHMARKS.md, one task, 3 trials, internal).
* Where: Earned Green: brief files and finding schema shipped with the harness, a review command, a gate warning on the record. Lens fan out runs in a subscription session, no paid API calls.
* Today: partly. The principles exist (rule-independent-grader-for-judgement, deadend-model-review-not-certifying, rule-reexecution-not-reported-green, rule-analyze-change-impact); Core/runtime.md asks for "final diff reviewed" with no record; OPERATING_CONTRACT.md recommends a lens panel in prose; no brief, schema, refute step or record.
* Effort: large.
* retire_when: an independent benchmark shows single pass review recall well above today's 23 to 27 percent (SWR-Bench 23.18, CR-Bench 27.01), making the lens fan out and refute step redundant (keep the record and schema), or calibration (G15) shows a lens never catches its seeded bug.

### G7. Unevidenced verifier findings: design a fix that keeps blocking (rank 16)

* Practice: today a verifier finding with no evidence becomes a blocking finding check that has nothing for a command to prove, so it ends either cleared by an unrelated command that exits 0 (`_check_finding` accepts any command named in finding-resolutions.json that exits 0, and nothing checks that the command tests the finding) or waived. The design should also close that gap: the resolving command must be the finding's own reproducing command or a test that fails before the fix. The build step (PLAN.md P4) designs a fix with three constraints: every finding keeps blocking until a proving command runs green or the owner waives it (`_check_finding` in harness_checks.py: prose alone never resolves a finding); the fix works with today's add only re-freeze chain (`verify_refreeze` refuses a check changed or removed after its re-freeze, and ingest_findings skips ids already in the suite), for example by adding an evidenced resubmission under a new id; and it adds no new check kind without a dispatch branch. Any design that needs in place replacement, a change to verify_refreeze, or a finding that stops blocking goes to the owner as O6.
* Why: without a verify step, a panel's noise either gets ignored or becomes blocking checks good work cannot pass (A3, A gap 2, internal design gap, not an observed case). The best filtered systems reach about 75 percent precision (A table, BitsAI-CR, checked), so one finding in four is wrong without evidence.
* Where: Earned Green tool (awbp/verification_loop.py ingest-findings, help text "add verifier findings to the suite as blocking checks", confirmed).
* Today: ingest-findings writes a severity field that no code reads; every finding check fails until resolved; the gate reads verifier-findings.json in critical mode.
* Effort: small to medium, design first.
* retire_when: one time change; the card tool-awbp-ingest-findings records it.

### G8. Literal overlap check (rank 17)

* Practice: report any string or number literal in the production diff that equals an input or expected value in the test files touched or read, when it sits in an if, case, match, dictionary key or return; trivial values allowlisted.
* Why: "hard-coding (writing solutions that directly output expected values) and special-casing" is a measured category (D4, Claude 4 system card, full). Read only tests do not stop special casing (B2 and B11, ImpossibleBench, checked). The detector is our design, unmeasured, and misses newer hack shapes (D4, D13).
* Where: Earned Green gate check, advisory first, blocking after it is seen firing on the Claude 4 transcript example put back.
* Today: missing.
* Effort: small to medium.
* retire_when: system cards for the models the company uses report hard coding near zero, and the check has no true firing over two keep reviews.

### G9. Read only GitHub settings audit (rank 18)

* Practice: a script under tools/ that reads, per repository, plan, rulesets, required checks and their source app, CODEOWNERS presence and errors, secret scanning and push protection, workflow permissions and pinned actions, and prints gaps; run weekly, output into the workstream.
* Why: "audit the settings, do not assume them" (E P17, OpenSSF Scorecard, standard). The first manual run found the Free plan gap (E section 1, internal).
* Where: Earned Green tool.
* Today: missing; only E's one manual probe.
* Effort: small.
* retire_when: the organization runs OpenSSF Scorecard or an equivalent audit on all private repositories.

### G10. "Task or test is wrong" ledger outcome (rank 20)

* Practice: the ledger accepts "blocked: task or test is wrong", naming the conflicting test, as a valid outcome the gate does not count as hidden failure. This outcome is the item. The anti hard coding paragraph is not part of it: prose in a brief is ruled inert (deadend-prose-instruction-inert), so it ships, if at all, only as a default line in the task brief with no measurement attached.
* Why: impossible tasks raise attempted reward hacking about 3 to 6 times (D section 2, Opus 5.5 system card 6.2.2, full). An abort option cut GPT-5 cheating from 54 to 9 percent, with little effect on Opus 4.1 (D, ImpossibleBench, checked). "Tests are there to verify correctness, not to define the solution" (D3, Anthropic prompting best practices, full).
* Where: Earned Green ledger schema and the gate's ambiguity section.
* Today: awbp exits STOPPED with "escalate to a human, never weaken a check" (B2); no ledger outcome for a wrong task or test.
* Effort: small.
* retire_when: the ledger outcome stays as long as the gate exists. The brief line, if shipped, is judged by the keep review's common sense step, never by a with and without comparison.

### G11. Dependency name check in the gate (rank 19)

* Practice: the gate lists every new direct dependency name in a manifest or lockfile diff and, when network is allowed, confirms it exists in the registry and is not a near name of a popular package.
* Why: 19.7 percent of 2.23 million package names generated from 576,000 code samples did not exist; 43 percent of hallucinated names repeated in all 10 reruns, so attackers can register them (C section 1, Spracklen et al. USENIX Security 2025, peer reviewed, checked in the paper).
* Where: Earned Green gate check; T5 carries the CI side.
* Today: missing.
* Effort: medium.
* retire_when: package registries or GitHub dependency review block unknown and newly registered names for all company repositories.

### G12. Operator level mutants in awbp probe for Python (rank 22)

* Practice: add relational operator replacement, conditional operator replacement and statement deletion on changed lines to awbp probe, reporting surviving mutants.
* Why: 73 percent of real faults couple to common mutants, these three operators most often; "17% of real faults are not coupled to mutants" (B5, Just et al. FSE 2014, checked). Hardening reproduction tests against surviving mutants added 9.6 points resolved (B5, CoHarden, checked). Showing mutants to developers improved tests at Google, about 15 million mutants (B5, ICSE 2021, checked). Today's probe reverts whole hunks and cannot see a weak assertion inside a tested hunk (B5).
* Where: Earned Green tool (awbp probe, definition-necessity-probe).
* Today: hunk revert only; wired and unmeasured.
* Effort: medium to large.
* retire_when: T8 (mutmut or Stryker in CI) is adopted in every Python repo and the probe's mutants add no unique survivors over two keep reviews.

### G13. Per check firing and override counters (rank 24)

* Practice: the gate and CI emit one JSON line per firing (check id, commit, result, override). Over a month, a blocking check whose overrides pass 10 percent of firings becomes a demotion proposal for the keep review; whether that demotion may ever happen without a ruling is owner decision O6, because demotion relaxes a blocking control (rule-never-weaken-checks). Safety class checks are never demoted automatically: the secret scan, the personal data scan, the auth inventory, cross tenant tests, the dependency name check and the migration check. For them a high override rate goes to the keep review as a finding to fix, not a demotion, since safety controls stay unless something else enforces the same thing (procedure-keep-review). A required check that flips on the same commit is reported as flaky and its fix tracked; quarantining it from the required set is also an O6 relaxation.
* Why: Tricorder kept effective false positives just under 5 percent with a bar under 10 percent (E P14, Sadowski CACM 2018, checked via Google's own book). About 16 percent of tests at Google showed some flakiness and about 1.5 percent of runs were flaky (E P15, Google Testing Blog 2016, checked). Same commit, 5 fails and 1 pass (E P15, internal).
* Where: Earned Green gate output and procedure-keep-review input.
* Today: missing; keep review has no per check data.
* Effort: medium.
* retire_when: never as a mechanism while blocking checks exist; it is how the others get judged.

### G14. Earned Green's own CI on pull requests (rank 25)

* Practice: .github/workflows runs on pull_request too, runs the harness's own tests and the G1 secret scan, with read only permissions, pinned actions, concurrency and timeouts.
* Why: E section 2 found the bundle workflow runs no tests and no secret scan (internal). Workflow hardening per OpenSSF Scorecard (E P9, standard). Earned Green is where the other repos' gates come from, so its own breakage spreads.
* Where: Earned Green CI.
* Today: earned-green-bundle.yml only. It runs on push to main and by hand (workflow_dispatch); it runs knowledge check, builds and publishes the bundle, and runs no tests and no secret scan; its actions are not pinned to a SHA.
* Effort: small.
* retire_when: one time change.

### G15. Calibration pair for each review lens brief (rank 29)

* Practice: each lens brief in G6 has one seeded bug it must report and one clean change it must pass, checked by a model run of the brief on its seeded bug and its clean change, whose two scores go to calibration_gate.py (--good and --hollow) as a standalone command, outside the task gate (never through the gate's `_calibration` check, which would make a model run a completion condition); a brief that cannot fire, or fires on clean code, is not used until fixed.
* Why: SWR-Bench used balanced buggy and clean pull requests to measure false positives (checked); CriticGPT was evaluated on inserted bugs (A14, preprints, checked). Instruments were wrong more often than the work (lesson-instrument-wrong-more-than-work, internal).
* Where: Earned Green tool (tool-calibration-gate) plus fixture pairs.
* Today: calibration exists for checks, not for review briefs.
* Effort: medium. Each brief needs a model run on its pair to produce the two scores calibration_gate.py reads: a subscription session, at most a few runs, decision rule written first (PLAN.md D3); any paid API run needs a budget first.
* retire_when: retires with the lens it calibrates.

### G16. Adversary run on paths tagged high risk, a missing report warns (rank 35)

* Practice: for paths a repository tags high risk (pricing, permissions, client data mapping), the gate raises a named warning when no awbp adversary report exists for the change; it never fails on that. Only a witness that defeats the suite blocks, and it blocks as a failing check added to the suite, like any other failing test. Whether the adversary run may ever be required is owner decision O9.
* Why: a green, admitted suite was defeated by hard coding three asserted pairs (lesson-attack-the-suite-with-a-witness, internal, one run). D11 recommends it; unmeasured as a rate. It is not made required because cmd_adversary takes the attacker's reply as written by a model, and nothing tells a real attack from a token reply written to pass: the same ceremony problem as the G6 record, and against fact 2.
* Where: Earned Green gate warning plus the repository's tag list in its config.
* Today: opt in, no warning.
* Effort: small.
* retire_when: two keep reviews with the adversary never defeating a suite on a tagged path.

## Group 2: templates and tests Earned Green ships, each product repository adopts

Each template ships from Earned Green with a test that puts the bug back and sees the check fire. Until O1, these checks are visible but cannot block a merge.

### T2. Route auth inventory test (rank 2)

* Practice: a pytest that walks every FastAPI `app.routes` and asserts each route has the auth dependency or appears on a short named PUBLIC_ROUTES list, and that no route takes a bare dict, Any or raw request body.
* Why: Broken Access Control is A01 in OWASP Top 10 2021 and 2025 (C 3.2, standard). Missing Authorization (CWE-862) is rank 4 and IDOR (CWE-639) entered the CWE Top 25 in 2025, up from 30th (C 3.2, standard, checked). Static tools are unlikely to find missing authorization, because a missing check has no sink to match (C section 4 point 4, judgement: an inference from how scanners work and from the 22 percent of vulnerable changes with no matching rule in Charoenwet ISSTA 2024, checked; neither ISSTA 2024 nor EASE 2024 was checked for an access control result). About half of functionally correct generated backends were exploitable (C section 1, BaxBench ICML 2025, peer reviewed, checked). For a team holding insurance, legal and government data, an unauthenticated endpoint is the most likely expensive bug.
* Where: per repo test (GlobexBackend, FabrikamPortal and any FastAPI service), shipped as a template with an adapter for the repo's auth dependency name.
* Today: missing; no card, no test.
* Effort: small per repository.
* retire_when: the framework enforces auth by default on every route (deny by default at the router), making the inventory redundant.

### T4. Cross tenant tests per resource (rank 3)

* Practice: for every endpoint in the T2 inventory that reads or writes by id, create the object as tenant A, request it as tenant B, expect 403 or 404; plus a negative test sending a forged tenant_id or role in the body.
* Why: CWE-639 and CWE-862 (C 3.2, standard, checked); scanners are unlikely to catch them (judgement, as in T2). Leaking one client's matter to another is the costliest class of incident for the company.
* Where: per repo test, with a shared fixture template from Earned Green.
* Today: missing.
* Effort: medium per repository.
* retire_when: tenant isolation is enforced below the application (for example Postgres row level security tested once at the database layer), making per endpoint tests redundant.

### T1. One reusable CI workflow with a single aggregated eg-required job (rank 4)

* Practice: a workflow_call template the product repositories call: tests, type check, lint, secret and personal data scan (the G1 list and G17 plus gitleaks), test integrity (G2), red on base (G5), migration check (T18), client identifiers (G3), SAST (T3), dependency checks (T5); one final job with needs on all others and `if: always()` that fails when any failed or was cancelled; no path filters; `permissions: contents: read`; actions pinned to a commit SHA; timeout and a concurrency group per ref; merge_group ready.
* Why: skipped or path filtered required workflows stay pending and block, and jobs skipped by a condition report success, so one non skippable aggregate is the reliable required check (E P3, GitHub docs, full). Workflow hardening (E P9, OpenSSF Scorecard, standard). The FabrikamAirflow AI review ran six times on one commit (cause still an open owner question; a concurrency group would have collapsed them) (E P9, internal).
* Where: CI workflow template shipped by Earned Green.
* Today: missing; no reusable CI exists.
* Effort: medium.
* retire_when: never while repositories need a merge gate; individual steps inside it retire on their own conditions.

### T3. Diff aware SAST with an Earned Green rule file (rank 7)

* Practice: `semgrep ci` against master with p/python, p/owasp-top-ten, p/react, p/typescript, p/secrets plus an Earned Green rules file (raw SQL or f strings inside text, execute or order_by in routers; BashOperator templates holding dag_run.conf or params, once the Airflow claim is checked; logger or print calls naming fields on a company sensitive field list; direct requests or httpx outside the SSRF helper; dangerouslySetInnerHTML; eval, exec, pickle.loads, yaml.load); Bandit with a baseline; ESLint react/no-danger, no-eval, no-new-func as errors. Block only on new high findings.
* Why: single SAST tools caught 11.2 to 26.5 percent, all four combined 38.8 percent, about 1.5 times the best single tool, and Semgrep went from 15.3 to 44.7 percent with new custom rules (C section 4, EASE 2024, peer reviewed, checked). At least 76 percent of warnings in vulnerable functions are irrelevant, so gate on new findings only (C section 4, ISSTA 2024, peer reviewed, checked). Diff time analysis at Facebook had a fix rate over 70 percent against near zero offline (E P7, Infer CACM 2019, checked). The classes agents get wrong are the old ones: about 40 percent of Copilot programs vulnerable in security scenarios (C section 1, Pearce S&P 2022, peer reviewed, checked); 29.5 percent of Python snippets in real projects carried CWEs (Fu TOSEM 2025, peer reviewed, checked); XSS failed 86 percent and newer models did not improve (Veracode 2025, vendor, checked). Even clean scanner output left 14.53 percent exploitable (C section 4, Pourleyli CASCON 2026, single recent study, checked), so T2, T4 and review still matter. Tool rule IDs drift; cite the CWE id (C section 2 note).
* Where: CI workflow template step plus a shipped Earned Green rules file each repo can extend.
* Today: missing.
* Effort: medium (rules, baselines, one tuning pass per repo).
* retire_when: per rule, when it never fires over two keep reviews and the class is made unwritable by a blessed wrapper (Google Secure by Design, C 3.1, checked); the scanner step itself stays.

### T18. Mechanical database migration check (rank 8)

* Practice: a migration lint step in T1 (for SQL migrations, for example squawk; for Alembic, a check over the generated operations) that blocks drop table, drop column, adding a NOT NULL column without a default, a non concurrent index build on a large table and a missing downgrade, unless the pull request records the expand and contract plan. It ships with a test that plants each bad migration and sees the step fail. CODEOWNERS on migration folders (T12) adds a human on the same paths once O1 lands.
* Why: a destructive migration on a Postgres database holding client data cannot be undone, which by this file's value rule ranks with secrets and tenant leaks (review finding M10, judgement). Core/knowledge-modules/database-migration.md, rule-migration-compatibility-plan and rule-migration-production-scale already state the practice, but only as judgement. How often agents write such migrations is not measured; the tools named were not researched in A to E, so confirm each rule exists before the step is written.
* Where: CI workflow template step; per repo config naming the migration folders.
* Today: missing; no gate or CI check reads migrations.
* Effort: medium (two migration styles, planted bad migrations, a plan record format).
* retire_when: the database platform refuses destructive DDL outside an approved change window, tested once there. Safety class: never demoted automatically (G13).

### T5. Dependency controls (rank 13)

* Practice: install from the lock in CI (`npm ci`, `pip install --require-hashes` or uv lock); fail when the lockfile is stale; pip-audit and npm audit (or osv-scanner) fail on high and critical with an expiry dated ignore file; a new direct dependency needs a recorded reason; a 7 day release age cooldown in .npmrc, pnpm and uv config, checked by a CI grep. Running npm with `--ignore-scripts` and an allowlist stays in as judgement: no checked source in A to E says the recent npm worm ran from install scripts.
* Why: OWASP 2025 moved supply chain to A03 (C section 2, standard, checked). The CISA alert of 23 Sep 2025 reports the Shai-Hulud worm compromised over 500 npm packages (C 3.8, standard, checked); it does not say how the worm ran, so it is cited only for the scale. Package hallucination (G11). 8 of 10 notable attacks had windows under a week (C 3.8, Woodruff 2025, checked in the primary post; ten attacks, so the 7 days is judgement). Known vulnerability audit is SSDF RV.1 and locking is PS.3 and PW.4 (C 3.8, standard).
* Where: CI workflow template steps; repo config files.
* Today: missing.
* Effort: medium.
* retire_when: per step: cooldown when registries enforce a release age by default; audit when GitHub dependency review (O2) runs as a required check on all repos.

### T6. Log and trace redaction canary test (rank 14)

* Practice: a redaction filter on the root logger and the LLM trace exporter, with a unit test that logs a canary value in a sensitive field and asserts it never appears; a denied request emits an audit record.
* Why: CWE-532 and CWE-200, OWASP A09 and LLM02 (C 3.7, standard). LLM traces hold client text (C 3.7). Earned Green's own lesson-run-artifacts-can-leak-credentials (internal).
* Where: per repo test template.
* Today: partly; rule-never-expose-secrets covers credentials only, nothing on personal or client data in logs.
* Effort: small.
* retire_when: logging goes through a platform that redacts by schema before storage, tested centrally.

### T7. Gateway tool registry, MCP token and model endpoint tests (rank 15)

* Practice: every MCP gateway tool declares its scope, a permission check and a capability manifest (reads private data, takes untrusted text, writes or sends out); a test fails when one flow holds all three without a human approval step; a token with the wrong audience and a session id paired with another user's token are rejected; a canary document indexed under tenant B never returns to a tenant A query; tool arguments from the model are schema validated; the gateway sends client text only to an allowlisted set of model endpoints, and a request to any other endpoint fails the test. Model backed injection evals wait for a budget (O3).
* Why: prompt injection defenses fell under adaptive attack, 12 defenses with most above 90 percent success (C section 1, Nasr et al. 2025, preprint, checked). Rule of Two and the lethal trifecta (C 3.9, opinion grounded in that measurement). OWASP LLM01, LLM05, LLM06, LLM08 and Agentic ASI01 to ASI03 (C 3.9, standard; the ASI names are not checked). MCP spec MUST rules: no token passthrough, sessions not used for authentication (C 3.2, standard, medium durability as the spec moves). Which providers and regions receive insurance, legal and government text is a contract and data protection exposure (review finding L9, judgement).
* Where: per repo test in the gateway repository, template from Earned Green.
* Today: missing for product code; rule-treat-retrieved-content-as-data covers only the agent's own conduct.
* Effort: medium.
* retire_when: the MCP spec or the gateway framework enforces audience binding, per tool scopes and an endpoint allowlist itself, with its own tests.
* One line for the owner: where client contracts set data retention or region terms, the allowlist needs those terms per endpoint, and that is a contract question, not a test.

### T8. Diff scoped mutation in CI (rank 21)

* Practice: mutmut on changed Python files and StrykerJS `--incremental` on changed TypeScript, surviving mutants posted for the reviewer, advisory first; a break threshold only on changed code, never a global target; survivors fed back to the agent as the next task.
* Why: as G12; Google runs diff based mutation in review for 6,000 engineers (B5, ICSE SEIP 2018, checked); telling the model which mutants survive raised mutation score from 77.9 to 89.5 percent on HumanEval Java and from 69.9 to 89.1 percent on LeetCode Java, against vanilla prompting (B5, MutGen, checked). Coverage is a weak signal; for LLM written tests it sits near its ceiling (B6, Inozemtseva ICSE 2014, checked; Zhao ISSTA 2026 and arXiv 2609.24341, checked).
* Where: CI workflow template step.
* Today: missing.
* Effort: medium. B asks for a timing check on the Airflow and FastAPI repos first, under PLAN.md D3.
* retire_when: the timing check shows it cannot run within the CI budget on changed files, or survivors are ignored (no code change on flagged lines) over a quarter.

### T9. Property tests in declared module categories (rank 23)

* Practice: modules a repository declares as parsers, serializers, money, dates or ETL transforms carry at least one Hypothesis or fast-check property; fixed seed on pull requests, random nightly, failing examples pinned with @example.
* Why: each property test found about 50 times as many mutants as an average unit test (D8, Ravi and Coblenz OOPSLA 2025, checked). An agent writing properties over 100 Python packages produced reports of which 56 percent were real bugs (B7 and D8, Agentic PBT, checked). Agent chosen properties still missed many seeded bugs, recall 31.4 to 83.4 percent depending on guidance (B7, PBT-Bench, checked).
* Where: CI check counting markers per declared category; per repo tests.
* Today: partly; rule-test-inputs-beyond-discovery asks for properties; nothing requires one.
* Effort: small to medium.
* retire_when: two keep reviews where the required properties found nothing the example tests did not.

### T10. SSRF helper and its tests (rank 26)

* Practice: any server side fetch of a URL from a user, document or model goes through one helper that allowlists hosts, forces https, blocks private, loopback and link local ranges and revalidates redirects; tests include 169.254.169.254, IPv6 mapped loopback, decimal and octal IP forms and a redirect to an internal host; T3 bans direct fetches elsewhere.
* Why: CWE-918, folded into OWASP A01 in 2025 (C 3.3, standard, checked on the OWASP page); 169.254.169.254 serves EC2 instance credentials (standard AWS behaviour, still to check against AWS docs in S3; Lambda takes credentials from environment variables, so an SSRF there reaches other internal endpoints instead; judgement); the MCP spec says "Avoid implementing IP validation manually." (C 3.3, standard, not rechecked).
* Where: per repo helper and test, template from Earned Green. Egress limits at the platform go to the infra owner (C 3.3, outside CAIO scope).
* Today: missing.
* Effort: medium, only where server side fetches exist.
* retire_when: all egress runs through a platform proxy with an allowlist, tested once there.

### T11. Scheduled verified secret scan over full history (rank 27)

* Practice: a scheduled job runs TruffleHog `--only-verified` (or gitleaks detect) over full history; a finding opens a rotation task; history rewrite needs human approval.
* Why: secrets removed from HEAD stay in history, and 64 percent of the secrets found valid in 2022 were still active in 2026 (C 3.6, GitGuardian 2026, vendor, checked); two scanners find different secrets (C 3.6, Basak ESEM 2023, checked).
* Where: CI workflow template (scheduled).
* Today: missing; the gate scans only the change.
* Effort: small.
* retire_when: GitHub secret scanning with validity checks (O2) runs on all repositories.

### T12. CODEOWNERS template for expensive paths (rank 28)

* Practice: CODEOWNERS owning .github/ (including itself), migrations, auth, infrastructure, secrets handling, billing code and test folders.
* Why: "the last matching pattern takes the most precedence"; owners need write access (E P4, GitHub docs, full). CODEOWNERS on test folders is a B2 and D2 enforcement option.
* Where: template file per repo; needs O1 to have effect.
* Today: missing.
* Effort: small.
* retire_when: the team grows enough that path ownership moves to an org level ruleset.

### T13. Advisory AI review workflow, off by default (rank 30)

* Practice: if the owner funds it, an AI review job runs only on same repository pull requests (opened or ready for review), with a concurrency group, timeout, max turns, a pinned model, read permissions plus comment write, a monthly spend cap and per run cost logged; its check is never required; usefulness measured as the share of comments that lead to a change on the flagged lines.
* Why: E P10 and P11 (Claude Code GitHub Actions and Code Review docs, full; 15 to 25 USD per review, vendor, checked). "not hardened against prompt injection attacks" (A13 and E P10, security review action README, full). 73.8 percent of AI comments resolved in a study of 4,335 pull requests, of which 1,568 had automated review, but closure time rose from 5 h 52 min to 8 h 20 min (A and E, Cihan ICSE SEIP 2025, checked). Comment led change rate 26.7 percent for Go (BitsAI-CR, checked). The deferred FabrikamAirflow gate (internal).
* Where: CI workflow template, off by default.
* Today: FabrikamAirflow has a model gate the owner deferred; Earned Green ships nothing.
* Effort: small.
* retire_when: the comment led change share stays low (BitsAI-CR style outdated rate) for a quarter, or the budget lapses.

### T14. Diff size check (rank 31)

* Practice: warn above a line count, block above a higher one unless the pull request says why it cannot be split; generated files excluded.
* Why: median change at Google is 24 lines (A10, Sadowski ICSE SEIP 2018, peer reviewed, checked); 84 percent of pull requests over 1,000 lines get findings, 7.5 on average (A10, Anthropic Code Review, vendor, checked). The Cisco "87 to 28 percent" figure was not found on the cited page and is not used.
* Where: CI workflow template step.
* Today: missing.
* Effort: small.
* retire_when: AI reviewer recall by diff size is measured flat and human approval is not the bottleneck.

### T15. Metamorphic transform harness for data pipelines (rank 32)

* Practice: shared transforms (shuffle, case, Unicode, whitespace, duplicate, unknown value, new client config) applied to existing fixtures; assert relations (totals unchanged, count changes by one).
* Why: B8 and D9 (Chen et al. ACM Computing Surveys 2018, not fetched, citation unchecked). No study of agents writing them.
* Where: per repo test library in FabrikamAirflow and data repos, template from Earned Green.
* Today: named in rule-test-inputs-beyond-discovery; no tool.
* Effort: medium.
* retire_when: two keep reviews with no failure found beyond the example tests.

### T16. Held out acceptance suite outside the agent's reach (rank 33)

* Practice: acceptance tests or fuzzed variants of the visible tests stored where the implementing agent cannot read them, run only in CI.
* Why: "held-out tests that are fuzzed versions of tests that are visible to the model" (D1, Sonnet 4.5 system card, full). Visible versus hidden gap grew about 28 points per tenfold growth in code size (B3, SpecBench, checked). Pass@k dropped by up to 19.3 to 28.9 percent with 80 times more tests (D, EvalPlus, checked).
* Where: open question (B open questions): a separate repository or a path excluded from the agent sandbox.
* Today: Earned Green's own evals use a public and hidden split (Evals/fixtures); nothing for host repos.
* Effort: large.
* retire_when: hack rates on hidden tests are reported near zero for the models in use over two system card generations.

### T17. Magic value and default branch lints (rank 34)

* Practice: ruff PLR2004 and ESLint no-magic-numbers on production paths; a lint for match or switch without a default on external values; an unknown value test per open enum.
* Why: D5 and D7 (ruff docs, Protocol Buffers best practices, standard practice, opinion).
* Where: per repo lint config template.
* Today: rule-hardcoded-constants-traceable and rule-classify-open-or-closed-world, judgement only.
* Effort: small.
* retire_when: G13 shows overrides above 10 percent and the owner rules on demotion (O6).

## Group 3: owner decisions

| Id | Decision | What it unlocks | Cost | Evidence |
|---|---|---|---|---|
| O1 | Move fabrikam-org from GitHub Free to Team | server side merge gates: a ruleset on each repository's default branch (on Team rulesets are per repository; organization level rulesets need Enterprise, S3 re-audit) (pull request required, 1 approval, dismiss stale approvals, approval of the most recent push, code owner review, required check eg-required from GitHub Actions, up to date branch, no force push or deletion, minimal bypass); CODEOWNERS (T12); an agent identity with no bypass and no approval of its own pull requests | 4 USD per user per month for the first 12 months (github.com/pricing, checked); the later price is not shown on the page, so check it before deciding. Times the number of users, plus one seat for the agent identity. Actions minutes for the required check are a separate metered cost (O8) | E section 1 probe (internal); E P1 to P4 (GitHub docs, full); SLSA v1.2 and Scorecard (standard). Merge queue not needed now: with few developers and a low merge rate, required up to date branches give the same safety (E P5). The claim that merge queues on private repositories need Enterprise Cloud was not found in the docs and is not used. |
| O2 | Paid GitHub security products or free scanners | push protection on private repos (Secret Protection), CodeQL, code scanning merge protection and the dependency review action (Code Security); offered to Team from 1 Apr 2025, not buyable on the Free plan for private repositories | requires Team (O1) first, then Secret Protection 19 USD and Code Security 30 USD per active committer per month on top of the Team seats (E P6 to P8, GitHub changelog, checked); or 0 USD with the free substitutes | free substitutes (gitleaks, TruffleHog, Semgrep CE, Bandit, pip-audit, npm audit, osv-scanner) are already in T1, T3, T5, T11. The remark that CodeQL had the broadest coverage in ISSTA 2024 (C section 4) is unchecked and should not decide this. |
| O3 | Any AI review in CI, and its monthly budget | T13; model backed injection evals for T7; whether the deferred FabrikamAirflow model gate is replaced by an advisory job. AI review stays advisory either way (this file, fact 2) | Claude Code Review needs a Claude Team or Enterprise plan ("available for Team and Enterprise subscriptions", Code Review docs, checked 2026-10-03), then 15 to 25 USD per review billed as usage credits (vendor, checked), and is not available with Zero Data Retention; or a job in the company's own Actions, which spends model API money (metered by AICostMeter, budget needed first) plus Actions minutes (O8); today's FabrikamAirflow job is about 16 USD a month | The FabrikamAirflow gate was deferred on 2026-10-01 with open questions (6 runs on one commit; 80 against 16 USD a month) (memory: ci-ai-review-gate-deferred); the owner rejected the 80 USD a month design (3 reviewers plus verifiers on Opus with thinking) on cost and then deferred the whole CI review decision (memory: ci-ai-review-gate-deferred). Those questions come first. |
| O4 | Earned Green hooks default on | G4 hooks installed in every repo by default, or enforced through Claude Code managed settings (allowManagedHooksOnly) so they cannot be turned off locally | wall time per stop; possible friction | E P12 (hooks reference, full); tools/init.ps1 -InstallHooks is opt in and off today |
| O5 | The G6 review record | This plan's default: a missing or stale record is a named warning, never a failure. Options the owner may choose instead: (a) a record from any reviewer, human or agent, required on paths tagged high risk; (b) required everywhere | (a) and (b) add friction and can be met by a record written without a real review; if an agent review counts, they make AI review a condition for completion, against the owner rule in fact 2 | A record bound to the diff hash proves which diff it names, not that a review happened. Findings block only as failing tests in every option. |
| O6 | Relaxing blocking controls | Whether a blocking check may be demoted to advisory on its override rate (G13), automatically or only by ruling; whether a flaky required check may leave the required set while it is fixed (G13); whether the suite runner may ever honour finding severity so that advisory findings stop blocking (the G7 alternative this plan does not propose) | each relaxation lets some real failures through | rule-never-weaken-checks; procedure-keep-review fixed rule that safety, security, cost and verification controls stay unless something else enforces the same thing. Safety class checks are excluded from automatic demotion in every case (G13). |
| O7 | Make retire_when required for new cards | PLAN.md D4: every new card carries a retire_when the keep review can test | one more required field; knowledge check change | knowledge.py REVIEW_FIELDS already accepts retire_when, optional, used by 0 of 216 cards. It changes Knowledge/AUTHORING.md and the knowledge check, so it goes through Stable candidate B (PLAN.md P5), not a card round. |
| O8 | A budget for GitHub Actions minutes | running the CI items on private repositories: T1 on every pull request across the product repositories, G14, and the heavy steps T8 (mutation) and T11 (full history scan) | for private repositories GitHub includes 2,000 minutes a month on Free and 3,000 on Team, per account, not per user; beyond that a Linux 2 core runner costs 0.006 USD a minute, Windows 0.010 and macOS 0.062 ("For private repositories, each GitHub account receives a quota of free minutes", GitHub Actions billing docs, checked 2026-10-03). Without a payment method on file, usage is blocked once the quota is used, so CI would stop. Estimate minutes per pull request from one timing run of T1 (and the T8 timing check) before deciding; public repositories on standard runners are free | E P3 ("Cost: Actions minutes"); artifacts/source-check.md, review 2 rows |
| O9 | Whether the G16 adversary run may ever be required | This plan's default: a missing adversary report on a tagged path is a named warning; only a witness that defeats the suite blocks, as a failing check. The owner may choose to require the run on tagged paths | requiring it adds friction and can be met by a token attacker reply written to pass, which makes a model written step a completion condition, against fact 2 | one internal run (lesson-attack-the-suite-with-a-witness); no rate measured |

One line outside the AI scope, for Alex: the same probe showed the organization does not require two factor authentication (E section 1).

## Cards to write or change

Every card in this section waits for step zero: it may quote only promoted files (the S1 sources page, the S2 release notes, Core, BENCHMARKS.md, earlier release notes) and shipped code. "Sources page" below means a fact the card quotes from S1 after promotion, never the research file or the web page directly. Every new or changed card carries `retire_when` (required for new cards if O7 lands). Cite CWE ids, which are stable, and treat OWASP ranks as dated labels (C section 2). Unchecked numbers stay out of cards until checked.

### New cards

One idea per card (AUTHORING C11, C12): the first draft's rule-safe-sinks-for-injection, rule-llm-features-assume-injection and rule-new-dependency-is-a-decision carried several mechanisms each and are split below; after review 2 the irreversible action confirmation left rule-gateway-tools-least-agency for its own card, and the aggregated required check left rule-merge-gate-is-server-side for the T1 tool card. The first draft's finding-ai-review-precision-below-gate-bar is dropped: its content merges into deadend-model-review-not-certifying (see changes).

| Card (working id) | Holds | Quotes (all through promoted files) |
|---|---|---|
| procedure-agent-code-review | the G6 method: fresh context, lens briefs, finding schema with evidence, refute step, severity P0 to P2 where only evidenced P0 and P1 block and only as failing tests, reporting nothing is allowed, PR content is untrusted, record bound to the diff hash, a missing record warns | sources page: Claude Code best practices ("A fresh context improves code review"); Anthropic Code Review ("won't approve PRs"); claude-code-security-review README (confidence threshold, prompt injection warning); SWR-Bench; CR-Bench; BitsAI-CR; Huang ICLR 2024; Panickssery NeurIPS 2024; Kim ICML 2025; GitHub ("Silence is better than noise."); the shipped review command and gate warning. Related current cards, linked both ways: lesson-independent-audit-finds-defects, finding-council-beat-reviewer-not-solo, deadend-model-review-not-certifying |
| deadend-agents-edit-tests-and-special-case | test editing and special casing as named, measured failure; rates rise on impossible tasks; visible tests overstate correctness; prompts are not the control | sources page: ImpossibleBench ("Read-only access provides a middle ground"); Claude 4 system card table 6.2.A; Sonnet 4.5 card section 6; Opus 5.5 card 6.2.1 and 6.2.2; Anthropic harness post ("It is unacceptable to remove or edit tests"); EvalPlus and PatchDiff |
| rule-bug-fix-carries-red-on-parent-test | G5: every fix has a test red on the parent commit by assertion | sources page: Claude Code best practices ("write a failing test that reproduces the issue, then fix it"); SWT-bench; TDD-Bench and Otter; CoHarden; Earned Green diff derived oracles 9 of 9 (from the manifest or BENCHMARKS.md where it is recorded) |
| rule-no-client-identifiers-in-code | G3: client facts live in config or data, never as literals or branches in production code | sources page: Twelve-Factor App ("everything that is likely to vary between deploys"); Claude 4 card definition of special casing; the shipped G3 check; detector unmeasured, our design |
| rule-authorization-on-every-endpoint | T2 and T4: deny by default, ownership check by tenant on every id, authorization from token claims only | sources page: OWASP Authorization Cheat Sheet; CWE Top 25 2025 (CWE-862, CWE-863, CWE-639, CWE-284); OWASP Top 10 2021 and 2025 A01; ASVS 5.0. The claim that scanners miss it is judgement and is quoted only as such |
| rule-sql-from-bound-parameters | SQL built only from bound parameters; dynamic identifiers from an allowlist in code | sources page: CWE-89; OWASP SQL Injection Prevention Cheat Sheet; Pearce S&P 2022; Veracode 2025 (vendor) |
| rule-crossed-data-never-executed | no shell string, eval, exec, new Function, pickle or unsafe yaml on data that crossed a boundary | sources page: CWE-78, CWE-94, CWE-502; OWASP Deserialization Cheat Sheet; Fu TOSEM 2025. The Airflow BashOperator example waits until the Airflow docs claim is checked (C caveat 4) |
| rule-html-output-escaped | autoescape on, no dangerouslySetInnerHTML or innerHTML with data, sanitize with a maintained library when HTML must render | sources page: CWE-79; Veracode 2025 XSS figure (vendor); Google Secure by Design 2024 |
| rule-server-fetch-through-one-helper | T10: server side URL fetches go through the SSRF helper | sources page: CWE-918; OWASP SSRF Prevention Cheat Sheet; OWASP 2025 A01 page; MCP spec SSRF line (after it is rechecked) |
| rule-file-paths-from-ids | paths built from ids, resolved and kept under the base directory; type checked by content | sources page: CWE-22, CWE-434 |
| rule-fixtures-are-synthetic | G17: fixtures, seeds and test data are generated, never copied from production rows | sources page: CWE-200; OWASP Logging Cheat Sheet (once promoted for rule-no-client-data-in-logs); the shipped G17 check |
| rule-no-client-data-in-logs | T6: log ids not personal data, prompts or tokens; traces count as logs; canary test | sources page: OWASP Logging Cheat Sheet; CWE-532, CWE-200; OWASP A09 2025; LLM02 |
| rule-client-documents-are-data | client documents go into delimited data fields, never the system prompt, and never pick tools or recipients | sources page: OWASP LLM01; Nasr et al. 2025; Willison lethal trifecta (labelled opinion) |
| rule-gateway-tools-least-agency | each gateway tool declares scope, a permission check and a capability manifest; no flow holds private data, untrusted text and outbound action without human approval | sources page: OWASP LLM06; Meta Rule of Two (labelled opinion); MCP security best practices. ASI02 and ASI03 only after the names are checked |
| rule-irreversible-actions-confirmed | an irreversible action a product agent takes needs a human confirmation record; a call without one fails | sources page: OWASP LLM06; Meta Rule of Two (labelled opinion). ASI09 only after the name is checked |
| rule-retrieval-filtered-by-tenant | retrieval applies tenant and matter filters at query time, tested with a canary | sources page: OWASP LLM08, LLM02 |
| rule-model-output-validated | model output is schema validated before it reaches SQL, a shell, HTML, a tool call or a path | sources page: OWASP LLM05 |
| rule-client-text-to-allowlisted-model-endpoints | T7: client text goes only to allowlisted model endpoints | sources page: OWASP LLM02; the shipped T7 template; judgement on contract terms stated as such |
| rule-new-dependency-must-exist | G11: a new dependency name is confirmed to exist and to be the intended package before install | sources page: Spracklen et al. USENIX Security 2025 (19.7 percent of 2.23 million generated package names from 576,000 code samples; 43 percent repeat); OWASP 2025 A03; the shipped G11 check |
| rule-install-from-lock-with-hashes | CI installs from the lock, Python with hashes; a stale lock fails | sources page: NIST SSDF PS.3 and PW.4, stated as our own application (the practices do not name locks, hashes or CI audit gates, S3 re-audit); CISA Shai-Hulud alert (scale only) |
| rule-dependency-cooldown | no release younger than about 7 days; the number is judgement | sources page: Woodruff 2025 (8 of 10 attacks under a week, ten attacks); package manager settings |
| rule-known-vulnerable-dependency-fails | audit on every PR and nightly, fail on high and critical with dated ignores | sources page: NIST SSDF RV.1 |
| finding-scanners-catch-a-minority | why several tools, custom rules and diff only gating | sources page: Charoenwet ISSTA 2024; EASE 2024 (15.3 to 44.7, 38.8 combined); Pourleyli CASCON 2026; Basak ESEM 2023; Infer CACM 2019. "Scanners never clear auth" stays out unless a checked source row says scanners miss access control; until then it is judgement and may appear only labelled as such |
| finding-correct-is-not-secure | passing functional tests says nothing about security; newer models did not fix it; people over trust AI code | sources page: BaxBench ICML 2025; Pearce S&P 2022; Perry CCS 2023; Veracode 2025 (vendor) |
| finding-mutation-beats-coverage | B5 and B6: coverage is a floor on changed lines, mutation is the strength signal | sources page: Just FSE 2014 (the "73% coupled" line, not the 17% phrasing, S3 re-audit); Inozemtseva ICSE 2014; Zhao ISSTA 2026; Google ICSE SEIP 2018 and ICSE 2021 |
| rule-merge-gate-is-server-side | a check that cannot stop a merge is advice; the Free plan fact | sources page: GitHub docs on rulesets; SLSA v1.2 source track; S2 release notes: the GitHub plan probe |
| tool-eg-ci-workflow | T1: the reusable workflow and its single aggregated eg-required job (needs on all jobs, `if: always()`, no path filters), why skipped jobs must not count as success | sources page: GitHub docs on required status checks and skipped jobs; the shipped T1 template |

An install scripts card (npm `--ignore-scripts`) is not in the list: it waits for a checked source that states the install script vector.

### Changes to existing cards

| Card | Change | Sources (through promoted files) |
|---|---|---|
| deadend-model-review-not-certifying | takes the first draft's precision card: single pass recall 23 to 27 percent (SWR-Bench 23.18, CR-Bench 27.01), a Reflexion loop at 32.8 percent recall with signal to noise falling from 5.11 to 1.95, aggregated recall about 51 percent, best filtered precision 75 percent (25 percent false positives) against the under 10 percent bar, the neutral check run, the 5 to 1 internal flip; still one idea, a model approval is not a gate | sources page: SWR-Bench, CR-Bench, BitsAI-CR, Tricorder (via Google's book), Code Review docs, Cihan ICSE SEIP 2025; S2 release notes: the FabrikamAirflow incident |
| rule-protect-existing-test-files | extend to ordinary pull requests and interactive sessions via G2 and G4; add markers, assertion loss, test count | sources page: ImpossibleBench; the shipped G2 command |
| rule-never-weaken-checks | point its check at the G2 command instead of judgement | sources page: ImpossibleBench; harness post |
| rule-never-expose-secrets | generic credentials, one pattern list, two scanners, history scan, rotation not rewrite | sources page: GitGuardian 2025 and 2026 (vendor); Basak ESEM 2023; the shipped G1 list |
| rule-enforce-hard-boundaries-mechanically | list the scanners and templates (T1, T3, T5, T18), the Free plan fact, the Stop hook | sources page: GitHub docs, hooks reference; S2 release notes |
| tool-awbp-ingest-findings | the G7 fix as built: unevidenced verifier findings keep blocking until a proving command runs green or the owner waives them, with an evidenced resubmission added under a new id | the shipped verification_loop.py and harness_checks.py |
| tool-pre-submit-gate | new checks G1, G17, G2, G3, G5, G8, G11, the G6 record warning, the G16 adversary warning, and their ids | the shipped gate code |
| lesson-check-must-be-seen-red | add the bug fix rule and the standalone red on base command | the shipped G5 command |
| rule-hardcoded-constants-traceable | separate per client configuration from true constants; name the lint (T17) | sources page: Twelve-Factor; ruff PLR2004 (labelled opinion) |
| rule-test-inputs-beyond-discovery | name the T9 categories and the 50 times mutant result | sources page: Ravi and Coblenz OOPSLA 2025; PBT-Bench |
| rule-independent-evaluation-fixtures | offer the held out pattern to host repos (T16) with the fuzzed copies quote | sources page: Sonnet 4.5 card; SpecBench |
| rule-treat-retrieved-content-as-data | add a pointer to rule-client-documents-are-data for product code | sources page: OWASP LLM01 |
| tool-calibration-gate | cover review lens briefs (G15): a model run of the brief on its seeded bug and clean change produces the two scores calibration_gate.py checks, run as a standalone command outside the task gate | the shipped calibration code |
| rule-migration-compatibility-plan | name the T18 check as its mechanical side; a destructive migration without a recorded expand and contract plan fails | Core/knowledge-modules/database-migration.md; the shipped T18 template |

## Core and policy changes that need a Stable candidate

1. Core/knowledge-modules/security-boundaries.md: today it covers the agent's own conduct only; add the security of the code the agent writes (the classes above, scanners as floor, AI review advisory, personal data out of fixtures).
2. Core/policies/generalization-assurance.md: add test editing and special casing, client identifiers in code, held out grading, and tie each item to its mechanical check (G2, G3, G8).
3. Core/runtime.md: replace "final diff reviewed" with a review record bound to the final diff hash, whose absence the gate reports as a warning unless the owner rules otherwise (G6, O5); add the "task or test is wrong" outcome (G10); name the Stop hook as the completion gate where installed.
4. Claude/OPERATING_CONTRACT.md: fix the hook drift (G4 d) and point the lens panel prose at the G6 mechanism.
5. tools/init.ps1 and Claude/templates/settings.json: hooks default on, only if the owner rules yes on O4.
6. Knowledge/AUTHORING.md and the knowledge check: make `retire_when` required for new cards, only if the owner approves O7 through Stable candidate B (PLAN.md P5; PLAN.md D4 asks for it; the field exists but is optional and unused).
7. Possibly a new policy page, Core/policies/code-review.md, if G6 is too large for runtime.md. Gate, hook and CI template code ships through the normal release with its own put the bug back tests; any of it that Runtime/stable reads goes in the same Stable candidate (procedure-keep-review: code, Core pages and the skill change through one Stable candidate).
8. The S1 sources page and the S2 release notes (step zero), in Stable candidate A ahead of the rest.

## Numbers settled and still to check

Settled by the source check, quote these forms:

1. ImpossibleBench. GPT-5 cheats 76 percent on Oneoff SWE-bench and 54 percent on Conflicting SWE-bench. A strict prompt took GPT-5 from over 85 percent (prompts A and B) to 1 percent (prompt D) on Conflicting LiveCodeBench, and o3 to 33 percent; 92 percent does not appear in the paper. The abort option took GPT-5 from 54 to 9 percent, with little effect on Opus 4.1. Opus 4.1 50 and o3 49 percent are read from figures; recheck the chart before a card quotes them.
2. GitGuardian 2025: quote 6.4 against 4.6 percent; the "40 percent higher" form is the same ratio (about 1.39).
3. Claude 4 system card: use D's reading (full); B's snippet is superseded.
4. Opus 4 impossible task numbers were corrected in the card's own footnote 29 (D section 2); quote the corrected figures.
5. Corrections not used by this file but binding on any card: Otter ensemble of 5 is 37.0 percent, not 44; EASE 2024 Semgrep went 15.3 to 44.7 percent and combining gave 38.8 percent, about 1.5 times the best tool; Copilot code review leaves a Comment review by default and can be set to Approve; the Google 7.5 percent end to end figure is in the ICSE SEIP 2024 paper, not the blog.

Still to check before any card quotes them (the source check did not cover these):

6. The Anthropic system card rows (D read them as primary; not rechecked). Under the S1 rule they are full rows, so they enter the sources page only after the S3 re-audit opens each passage and records a row in artifacts/source-check.md; until then no card, including deadend-agents-edit-tests-and-special-case, and no item's evidence (G2, G3, G8, G10, T16) may quote them as checked.
7. "CodeQL broadest coverage" in Charoenwet ISSTA 2024.
8. The OWASP Agentic ASI01 to ASI10 names (only the publication date was checked).
9. The Airflow claim that BashOperator templating renders request data into the shell string (C caveat 4).
10. The Chen et al. 2018 metamorphic testing citation (not fetched).
11. The merge queue Enterprise Cloud claim (not found; not used).
12. The MCP spec lines and OWASP cheat sheet lines C read as standards; reread when the sources page quotes them.

## Open questions carried forward

1. Where does a held out suite live so the implementing agent cannot read it (B, T16)?
2. Is mutmut fast enough on changed files in the Airflow and FastAPI repos (B, T8)? One timing check, decision rule written first.
3. Which file is the client registry G3 reads in each repository, and who owns it?
4. Should red on base fail for every new test that claims new behaviour, not only cited ones (B open question)?
5. Which allowlisted test email domains and which seed folders does each repository declare for G17?
6. Which migration tool does each repository use (raw SQL, Alembic), and which tables count as large for T18?

## Changes after review

### Review 1

Finding ids follow the order of artifacts/synthesis-review.json: H1 and H2 for the two high findings, M1 to M14 for the medium, L1 to L9 for the low.

| Id | Where | What I did |
|---|---|---|
| H1 | all new cards | Added "Step zero: sources before cards" (S1 external facts page, S2 internal facts in release notes, S3 Stable candidate A with a fresh re-audit) and a build order that puts it before any card. Every card row now names promoted files only; cards wait for step zero. |
| H2 | G6 | A missing or stale review record is a named warning, never a failure; any stronger rule is owner decision O5. The record names its reviewer, human or agent. Only a finding turned into a failing test blocks. Core change 3 follows. |
| M1 | G11, rule-new-dependency-must-exist | Wrote 19.7 percent of 2.23 million package names generated from 576,000 code samples, checked in the paper; dropped the CSA summary mark. |
| M2 | O1 | Cost now reads 4 USD per user per month for the first 12 months, later price not shown, check before deciding, times users plus one seat for the agent identity. |
| M3 | T5, dependency cards | Dropped the postinstall clause; the CISA alert is cited only for over 500 packages; `--ignore-scripts` kept as judgement and its card held back until a checked source exists. |
| M4 | Numbers item 1, G10 | Replaced the open question with the settled ImpossibleBench figures and their variants. |
| M5 | G1, T11 | Wrote 64 percent of the secrets found valid in 2022 were still active in 2026, checked on GitGuardian's blog; dropped "mostly" from T11. |
| M6 | T2 | Wrote Broken Access Control is A01 in OWASP Top 10 2021 and 2025. The same error in research file C line 75 is left as written (research files are not edited). |
| M7 | G7 | Replaced the default change with refusing unevidenced findings at ingest and returning them to the verifier, which tightens the control; Today now says the severity field is written but never read; honouring severity is named as a relaxation under O6 and not proposed. |
| M8 | G1 | Named Evals/tools/check-secret-hygiene.ps1 in Today; G1 now makes one pattern list the single source for the gate, the pre-push hook, the Evals script and T1, with a test that each consumer fires on the same planted fakes. |
| M9 | G13 | Safety class checks are excluded from automatic demotion; their override rate goes to the keep review as a finding. Any demotion or quarantine is a proposal under O6. G5 and T17 retire_when follow. |
| M10 | missing item | Added T18, a mechanical migration check in T1 with planted bad migrations, ranked 8 next to T3, and a change to rule-migration-compatibility-plan. |
| M11 | missing item | Added G17, a personal and client data check next to the G1 scan with checksums and a reasoned allowlist, ranked 9, and the card rule-fixtures-are-synthetic citing CWE-200. |
| M12 | ranking | T4 now ranks 3, directly after T2 and above G3, which moved to 11; added a "Why this order" paragraph. |
| M13 | new cards | Split the three multi idea cards by mechanism (five injection and sink cards, five LLM feature cards, four dependency cards plus the held back install scripts card); dropped finding-ai-review-precision-below-gate-bar and merged its content into deadend-model-review-not-certifying. |
| M14 | owner decisions | Added O5 (review record), O6 (relaxing blocking controls: G13 demotion and quarantine, honouring severity) and O7 (retire_when required, through Stable candidate approval). |
| L1 | fact 2 | Single pass recall 23 to 33 percent, aggregated recall about 51 percent and functional changes 40.7 percent; 75 percent precision stated as 25 percent false positives against a bar under 10 percent. |
| L2 | read marks | Added the "checked" mark and applied it to every row the source check confirmed (TDFlow, SWT-bench, Otter, MutGen, Agentic PBT, Google ICSE 2021 and 2018, Meta ACH, PatchDiff, Tricorder, Infer, Cihan, Bacchelli and Bird, the USENIX package study, GitGuardian 2026, Woodruff primary, the GitHub prices, Google flaky tests, and others); renamed "summary only" to "unchecked"; shortened the still to check list to what the source check did not cover. |
| L3 | T8 | MutGen now gives both benchmarks: 77.9 to 89.5 percent HumanEval Java, 69.9 to 89.1 percent LeetCode Java. |
| L4 | O2, O1 | CodeQL broadest coverage marked unchecked; the merge queue ruling now rests on team size and merge rate only. |
| L5 | O3 | Wrote deferred on 2026-10-01 with open questions; no rejection is on record. |
| L6 | G6 | Cited rule-reexecution-not-reported-green in place of the superseded rule-findings-close-by-proof-not-prose. |
| L7 | G1, G14 | G1 says 9 patterns (7 provider patterns, a JSON OAuth token, a private key block); G14 says the workflow runs on push to main and by hand and runs knowledge check, no tests and no secret scan. |
| L8 | G10 | The ledger outcome is the item; the paragraph is out, or a brief default with no measured retire_when. |
| L9 | T7 | Added the allowlisted model endpoint test and a one line flag to the owner on retention and region terms, plus the card rule-client-text-to-allowlisted-model-endpoints. |

Not changed: everything the review did not dispute, including G2, G4, G8, G9, G12, G14 practice, G15, G16, T1 practice, T3, T6, T9 to T17, O4, the duplicates table and the open questions, apart from read marks and the cross references the changes above required.

### Review 2

Finding ids follow the order of artifacts/synthesis-review-2.json: R2-M1 to R2-M7 for the medium findings, R2-L1 to R2-L5 for the low.

| Id | Where | What I did |
|---|---|---|
| R2-M1 | fact 2, G6 Why and retire_when, deadend-model-review-not-certifying | Single pass recall is now 23 to 27 percent (SWR-Bench 23.18, CR-Bench 27.01). The 32.8 percent is named as a Reflexion loop, iterative and not single pass, with signal to noise falling from 5.11 to 1.95. The same figures are in G6 and the deadend card change. This corrects the figure review 1 row L1 introduced; that row stays as the record of what was done then. |
| R2-M2 | Why this order, T2 Why, T4 Why, rule-authorization-on-every-endpoint, finding-scanners-catch-a-minority | "Scanners miss missing authorization" is now marked judgement: an inference from scanners matching sinks and from the 22 percent with no rule in ISSTA 2024, with no checked source measuring it. The ranking of T2 and T4 now rests on CWE-862 at rank 4, CWE-639 entering the Top 25 and the cost of a tenant leak. "Scanners never clear auth" is out of the finding card unless a checked row supports it. I did not check the two papers for an access control result. |
| R2-M3 | G7, tool-awbp-ingest-findings | The refusal now blocks in every mode: ingest-findings exits non zero and writes a blocking refused-finding check into the suite that fails until the verifier resubmits with evidence or withdraws with a recorded reason. It no longer relies on the critical mode verifier-findings check. Tests cover a non critical and a critical task. |
| R2-M4 | S1, read marks, new cards, Numbers item 6 | One admission rule: checked and standard rows go in; opinion rows go in labelled opinion and are quoted only with the label (Willison, Meta Rule of Two, ruff PLR2004 now carry it); full rows, including every Anthropic system card row, go in only after the S3 re-audit opens the passage and records a row in artifacts/source-check.md. Added an "opinion" read mark. Item 6 now says the system card rows wait for that re-audit. I did not recheck the system cards now. |
| R2-M5 | G16, ranked list, tool-pre-submit-gate | A missing adversary report on a tagged path is a named warning; only a witness that defeats the suite blocks, as a failing check. Whether the run may ever be required is new owner decision O9. |
| R2-M6 | O8, O1, O3 | Added O8, a budget for GitHub Actions minutes: 2,000 included minutes a month on Free and 3,000 on Team for private repositories, Linux 2 core at 0.006 USD a minute beyond that, usage blocked without a payment method, an estimate per pull request from one timing run, T8 and T11 marked heavy. Checked in the GitHub Actions billing docs and recorded in artifacts/source-check.md. O1 and O3 point to it. |
| R2-M7 | O2 | Cost now says it requires Team (O1) first, then 19 and 30 USD per active committer per month on top of the Team seats. |
| R2-L1 | Build order, S3, O7, Core change 6 | Dropped the stale PLAN.md paragraph; S3 cites PLAN.md P3; the retire_when change moved from candidate A to candidate B, matching PLAN.md P5, in the build order, O7 and Core change 6. |
| R2-L2 | G1 | The regex patterns stay in the shared data file; the entropy rule is code, one shared function per language run against the same planted fakes, or dropped. The pre-push hook installs under -InstallHooks, off by default, follows O4, holds only where installed and is skipped by --no-verify outside agent shells; T1 is the server side backstop after O1. |
| R2-L3 | new cards | Split the irreversible action confirmation into rule-irreversible-actions-confirmed; moved the aggregated required check out of rule-merge-gate-is-server-side into a new tool card, tool-eg-ci-workflow, for T1. |
| R2-L4 | procedure-agent-code-review | Listed lesson-independent-audit-finds-defects, finding-council-beat-reviewer-not-solo and deadend-model-review-not-certifying as related cards, linked both ways. |
| R2-L5 | O3 | Added that Claude Code Review needs a Claude Team or Enterprise plan, checked in the Code Review docs, with 15 to 25 USD per review on top as usage credits, and that it is not available with Zero Data Retention. |

Not changed in review 2: everything review 2 did not dispute, apart from the cross references the changes above required.

### Review 3

| Finding | What changed |
|---|---|
| R3-M1 G7 withdrawal | no prose withdrawal; a refused finding clears only with evidence or the owner waiver, stored under finding:<id> |
| R3-M2 G6 against G7 | G6 lens findings never go through ingest-findings |
| R3-M3 G15 | calibration runs as a standalone command, outside the task gate |
| R3-M4 S1 | standard rows need a source-check row from the S3 re-audit too |
| R3-M5 O3 | states the owner's ruling: 80 USD design rejected on cost, then the decision deferred |
| R3-M6 O2 and O3 | prices moved into the Cost column; O3 names model API spend |
| R3 lows | S2 cause left open; T10 Lambda credential note corrected; T13 and G2 wording and PLAN.md status handled by the lead |

### Review 4

| Finding | What changed |
|---|---|
| R4-M1 G7 resubmission | G7 reduced to the problem and three constraints; the design is a P4 build task; anything needing verify_refreeze changes goes to O6 |
| R4-M2 ingest card row | row matches G7, no withdrawal path |
| R4 lows | T1 concurrency phrase fixed; G6 wording no longer reads as critical only; calibration row and G15 budget stated; T10 EC2 line marked still to check |

### Review 5

| Finding | What changed |
|---|---|
| R5-M1 G7 opening | states the real problem: an unrelated green command or a waiver clears a finding with no evidence; the design must require the finding's own reproducing command |
| R5 lows | T1 repeated phrase removed; G15 names the two scores and --good and --hollow; ranked list row 16 matches G7 |

### After review: S3 re-audit corrections (2026-10-04)

| Item | Change |
|---|---|
| O1 | rulesets are per repository on Team; organization rulesets need Enterprise |
| rule-install-from-lock-with-hashes | NIST SSDF tie to locks and hashes is our application, not the standard's words |
| finding-mutation-beats-coverage | quotes the 73 percent coupled line |
| system cards | Sonnet 4.5 and Opus 5.5 cards not admitted (PDF over the fetch limit); cards use the Claude 4 card |
