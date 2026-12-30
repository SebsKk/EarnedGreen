# Research area A: how an agent should review code before push and merge

Status: research candidate, no authority until promoted (plan decision D1). Written 2026-10-03. All web content was read as data. Vendor numbers are the vendor's own and were not re-checked here; secondhand numbers are marked as such.

## Bottom line

1. A review only helps when it is done by a reader that did not write the code, sees the diff plus the code around it, can run things, and must back every finding with evidence. Every strong deployed system (Anthropic Code Review, the Anthropic security review command, ByteDance BitsAI-CR, OpenAI Codex review) has the same shape: several detectors, then a separate step that tries to refute each finding, then a severity cut. The refute step is what makes precision tolerable.
2. Measured recall of AI review is modest. On public benchmarks the best systems find roughly a quarter to a third of known defects (SWR-Bench best recall 23.2%, CR-Bench 27% to 33%). Security findings from a plain agent prompt were mostly wrong (Semgrep: 14% true positive rate for Claude Code). So a clean AI review is weak evidence of a clean change, and a model review must never certify.
3. Pushing a reviewer for more findings raises noise faster than it raises recall (CR-Bench: recall 27% to 33%, signal to noise 5.11 to 1.95). Aggregating several independent reviews and then filtering does raise recall (SWR-Bench: recall more than doubled at 10 reviews, best value at 5).
4. Self review by the same context is the weakest form: models do not reliably fix their own reasoning without outside feedback and they favour their own output. Different models also share errors, so even a second model is not independent evidence.
5. Earned Green already holds the principles (independent grader, model review is not certification, agreement is not evidence, findings close by re-execution, protected tests, adversary). What it lacks is the review step itself as a mechanism: no fixed reviewer brief, no finding schema with evidence and severity, no verify-each-finding step, no diff-size rule, no security lens wired to deterministic scanners, and nothing that measures whether a review brief catches seeded bugs.

## What is measured, in one table

| Result | Number | Source | Kind |
|---|---|---|---|
| Anthropic Code Review internal use | PRs with substantive comments 16% to 54%; under 1% of findings marked incorrect by engineers; PRs over 1,000 lines: 84% get findings, 7.5 on average; under 50 lines: 31%, 0.5 on average; about 20 minutes, 15 to 25 USD per review | claude.com/blog/code-review, 2026-03-09 | vendor, internal, not independently audited; "incorrect" is engineer marking, so recall is unknown |
| SWR-Bench, 1,000 real GitHub PRs (500 with issues, 500 clean) | best precision 16.65%, recall 23.18%, F1 19.38%; functional changes recall 40.7%; 48% of false positives from missing context; 10 aggregated reviews: F1 +43.7%, recall +118.8%, best cost at 5 | arxiv.org/abs/2509.01494 (v2) | preprint, measured |
| CR-Bench, 584 instances from SWE-Bench | single pass recall 27%, signal to noise 5.11; Reflexion loop recall 32.8%, signal to noise 1.95; smaller model under Reflexion 0.91 | arxiv.org/abs/2603.11078, 2026-03-10 | preprint, measured |
| BitsAI-CR at ByteDance, detector then ReviewFilter | precision 75.0%; outdated rate (comment led to a change) 26.7% for Go; 12,000 weekly users | arxiv.org/abs/2501.15134, 2025-01-25 | industrial paper, measured |
| Defect focused review at a large company (C++) | key bug inclusion about 31% vs 2.2% baseline; false alarm rate 75% to 87% vs 97% baseline | arxiv.org/abs/2505.17928, 2025-05 | industrial paper, measured |
| OpenAI Codex review | 52.7% of comments lead to a code change (46% on Codex PRs, 53% on human PRs); over 80% positive reactions; repo tools and execution raise precision and recall; recall traded for precision on purpose | alignment.openai.com/scaling-code-verification, 2025-12-01 | vendor, measured |
| GitHub Copilot code review | 29% of reviews post no comment; 71% surface actionable feedback; agentic redesign +8.1% positive feedback | github.blog, 2026-03-05 | vendor, measured on feedback, not on defects |
| 54,713 agent review comments in 341 Python repos | resolved: Copilot 72.9%, Cursor 67.2%, Codex 54.8%; functional defect comments about 88% resolved; inline code suggestion raises resolution (odds ratio 1.62) | arxiv.org/abs/2607.21997, 2026-07 | preprint, measured |
| Beko, 4,000+ PRs, about a year | 73.8% of AI comments resolved; mean PR closure time 5h52 to 8h20; faulty and irrelevant comments reported | arxiv.org/abs/2412.18531, ICSE SEIP 2025 | peer reviewed, measured |
| CriticGPT on inserted bugs | model caught about 85% of inserted bugs vs 25% for paid human reviewers; critiques preferred 63% on natural bugs | arxiv.org/abs/2407.00215, 2024-06 | preprint, measured, seeded bugs |
| Semgrep: Claude Code and Codex on 11 Python web apps | Claude Code 14% true positive rate (SQL injection 5%, XSS 16%, IDOR 22%); Codex 18% | semgrep.dev blog, 2025 | vendor, measured, older models |
| RealVuln, 26 Python repos, 796 labelled flaws | F1: Sonnet 4.6 60.9, specialised scanner 52.4; recall weighted F3: specialised 73.0, Sonnet 4.6 51.7, Semgrep 17.7 | arxiv.org/abs/2604.13764, 2026-04-15 | preprint, measured |
| Agents filtering SAST false positives | false positive share on OWASP Benchmark from over 92% to 6.3%; authors warn aggressive filtering suppresses true flaws | arxiv.org/abs/2601.22952, ISSTA 2026 | peer reviewed, measured |
| PrimeVul, function level vulnerability detection | a 7B model 68.3% F1 on BigVul but 3.1% on PrimeVul; GPT-4 near random in the strict setting | arxiv.org/abs/2403.18624, ICSE 2025 | peer reviewed, measured, older models |
| Intrinsic self correction | without outside feedback, self correction does not help and sometimes lowers accuracy | arxiv.org/abs/2310.01798, ICLR 2024 | peer reviewed, measured on reasoning, not code review |
| Self preference | evaluators recognise and favour their own outputs; self recognition correlates with the bias | Panickssery, Bowman, Feng, NeurIPS 2024 | peer reviewed, measured |
| Correlated errors across 350+ models | when two models both err they agree 60% of the time on one leaderboard; higher for same developer and for stronger models | arxiv.org/abs/2506.07962, ICML 2025 | peer reviewed, measured |
| Test cheating | GPT-5 exploits tests 76% on one impossible SWE-bench variant; OpenAI models mostly special case, Claude models mostly edit tests | arxiv.org/abs/2510.20270, ICLR 2026 | peer reviewed, measured |
| Human review base rates | only 14% of human review comments were about defects at Microsoft | Bacchelli and Bird, ICSE 2013 | peer reviewed, measured |
| Google review shape | median change 24 lines; median one reviewer; median latency under 4 hours | Sadowski et al., ICSE SEIP 2018 | peer reviewed, measured |
| Checklists for human reviewers | no strong link between checklist guidance and review performance (70 developers) | Gonçalves et al., EMSE 2022 | peer reviewed, measured null |
| Secrets in AI assisted repos | 6.4% of Copilot repos leaked a secret vs 4.6% of all public repos | GitGuardian State of Secrets Sprawl 2025 | vendor, measured, correlational |
| Review size (Cisco) | best detection at 200 to 400 lines per sitting and under about 500 lines an hour | SmartBear Cisco case study, 2006 | vendor; the often quoted "87% to 28%" figure is secondhand and not verified here |

Earned Green's own numbers (BENCHMARKS.md, execution strategy benchmark, one task, 3 trials per arm): cheap executor plus strong reviewer gave 6.0 real bindings and 6.3 invented per run at 2.8x cost, versus cheap solo 9.3 real and 0.0 invented; adding a council gave 13.7 real and 2.0 invented at 3.5x. That is the only internal measurement of a reviewer, and it says a reviewer bolted on to a weaker executor did not stop invention.

## The practices

Coverage key: Covered, Partly, Missing, relative to cards in Knowledge/data/cards, Core, Shared and Claude/OPERATING_CONTRACT.md.

### A1. Review by a fresh context that did not write the code

1. Do: run review in a separate session or subagent that gets the diff, the task statement and the acceptance criteria, never the author's reasoning.
2. Sources: Claude Code best practices, code.claude.com/docs/en/best-practices (accessed 2026-10-03): "A fresh context improves code review". Prompting Claude Fable 5, platform.claude.com (accessed 2026-10-03): fresh context verifier subagents "tend to outperform self-critique". Huang et al., ICLR 2024; Panickssery et al., NeurIPS 2024.
3. Measured: yes for the mechanism (self correction without outside feedback fails; self preference bias exists). Not measured for code review specifically; Anthropic's statement is internal practice without a number.
4. Durability: high. Self preference and shared context bias are structural; they may shrink but a fresh reader costs little.
5. Enforce: a pre-push or pre-merge step that runs a reviewer subagent with a fixed brief file (for example .claude/agents/reviewer.md with read-only tools) on the diff, writes a review record with the diff hash, and a gate that refuses completion when the record is missing or its hash differs from the final diff.
6. Earned Green: Partly. rule-independent-grader-for-judgement, rule-check-author-without-your-reasoning, Shared/definition-of-done.md and OPERATING_CONTRACT.md line 147 say it. Nothing checks that a fresh review ran on the final diff; Core/runtime.md asks for "final diff reviewed" with no record or gate.

### A2. A model review informs; it never certifies or approves

1. Do: treat AI review as a finder of candidate defects. A clean review adds no coverage; merge approval stays with a human and with deterministic checks.
2. Sources: Anthropic Code Review blog, 2026-03-09: "It won't approve PRs". Anthropic support article on automated security reviews, 2026-03-16: complement, not replace, manual review. SWR-Bench and CR-Bench recall figures above.
3. Measured: yes indirectly. Best recall about 23% to 33% means most defects survive a clean review.
4. Durability: high while recall stays well below 100%; revisit only if an independent benchmark shows high recall.
5. Enforce: branch protection requiring a human approval; awbp keeps reviewed-unverified at provenance rank 0 (BENCHMARKS.md table) so it cannot count as coverage.
6. Earned Green: Covered. deadend-model-review-not-certifying, rule-independent-grader-for-judgement, provenance ranks in awbp/coverage_manifest.py, OPERATING_CONTRACT.md line 35 (never auto merge).

### A3. Verify every finding before reporting it

1. Do: run detection and verification as separate steps. For each candidate finding a separate pass tries to refute it against the code; only findings that survive, with a confidence above a fixed bar, are reported.
2. Sources: Anthropic Code Review (detect, filter by verification, rank by severity), 2026-03-09. Anthropic security review command, github.com/anthropics/claude-code-security-review (accessed 2026-10-03): parallel filter subtasks, report only at confidence 8 of 10 or more, "only flag issues where >80% confident of actual exploitability". Claude Code code-review plugin README: confidence 0 to 100, threshold 80. BitsAI-CR ReviewFilter (75% precision). Defect focused paper (false alarms 97% to 75% to 87%). SAST filtering paper (92% to 6.3%, with the warning that true flaws get suppressed).
3. Measured: yes, several independent industrial and academic results that a filter stage cuts false alarms sharply. Cost to recall is measured only in the SAST paper and is real.
4. Durability: high. It is a structural property of noisy detectors, not of one model.
5. Enforce: a finding schema where every blocking finding carries file and line, the failing input or code path, and either a reproducing test or command, or a traced data flow. A script downgrades any finding without that evidence to advisory. For high risk work, require a failing test for each accepted blocking finding (this also feeds awbp ingest-findings).
6. Earned Green: Partly. rule-findings-close-by-proof-not-prose (closing needs re-execution), tool-awbp-ingest-findings, lesson-instrument-wrong-more-than-work and lesson-grader-flags-refutations cover the closing side and distrust of graders. Nothing requires a finding to be verified before it is reported, and ingest-findings defaults severity to blocking, which turns unverified noise into blocking checks.

### A4. Fixed severity scale; only correctness, security and stated requirements block

1. Do: use a small fixed scale (for example P0 data loss, security or broken requirement; P1 likely bug; P2 advisory). Block only on P0 and P1 with evidence. Style and preference never block. Tell the reviewer that reporting nothing is allowed.
2. Sources: Google engineering practices, google.github.io/eng-practices (accessed 2026-10-03): prefix optional points with "Nit:"; approve when the change improves code health. Claude Code best practices callout: a reviewer asked for gaps will report some even on sound work, leading to over engineering. OpenAI Codex in GitHub flags only P0 and P1. GitHub, 2026-03-05: "Silence is better than noise." OpenAI, 2025-12-01: precision chosen over recall for adoption.
3. Measured: partly. Vendors measured feedback and resolution gains from cutting noise (Copilot +8.1% positive feedback; Codex 52.7% of comments acted on); CR-Bench measured the noise cost of pushing for recall. No study measures defect escape under different blocking rules.
4. Durability: high. Attention is the scarce resource whatever the model.
5. Enforce: the finding schema has a required severity field from the fixed enum; the merge gate blocks only on open P0 or P1 findings that passed A3; P2 findings are listed but never block.
6. Earned Green: Partly. OPERATING_CONTRACT.md line 147 and Shared/definition-of-done.md say scope to correctness and requirements. No severity scale or blocking rule exists for review findings.

### A5. Several reviewers with different lenses, then one filter

1. Do: run a small panel (3 to 5) of independent reviewers, each pinned to one lens: correctness and edge cases, security and data handling, tests, hard-coding and generality, project rules. Merge and deduplicate, then run A3 on the union.
2. Sources: Claude Code code-review plugin README (four parallel agents: two project rule agents, one bug agent, one history agent). Anthropic Code Review (parallel agents by issue class). SWR-Bench (aggregation: recall +118.8% at 10 reviews, best cost at 5). CR-Bench (asking one agent to try harder lowered signal to noise from 5.11 to 1.95). Kim et al., ICML 2025 (correlated errors, 60%).
3. Measured: yes for aggregation raising recall (SWR-Bench) and for single agent pressure raising noise (CR-Bench). Not measured: lenses versus identical reviewers. Earned Green's own council result is inconclusive (one task, 3 trials).
4. Durability: medium. Aggregation helps while single passes have low recall; lens design may matter less with stronger models. Correlated errors mean panels of one model family overlap.
5. Enforce: a fixed workflow or skill that fans out the named lenses with fixed briefs, records each lens's raw findings, and passes the union through the A3 filter. Lens briefs are versioned files, so a change to them is reviewed like code.
6. Earned Green: Partly. OPERATING_CONTRACT.md line 160 recommends a lens panel in prose; finding-council-beat-reviewer-not-solo and lesson-model-agreement-is-not-evidence hold the caution. No panel mechanism for code review exists; the council is candidate only.

### A6. Review with repository context and the ability to run things

1. Do: give the reviewer the callers and consumers of every changed symbol, the related tests, and permission to run tests and read history, not only the diff text.
2. Sources: SWR-Bench (48% of false positives came from missing context). OpenAI, 2025-12-01 (repo tools and execution raised precision and recall). Defect focused paper (code slicing of callers and data flow, 2x over plain LLM). Anthropic security review command (phase 1 is repository context research). Claude Code plugin (history agent reads git blame).
3. Measured: yes, in three independent sources.
4. Durability: high. Context a reviewer lacks cannot be reasoned back.
5. Enforce: a script that lists every changed symbol and all its references (the deterministic symbol search already named in OPERATING_CONTRACT.md line 150) and attaches the list to the reviewer brief; the gate fails when a reference file was never opened by the author or reviewer.
6. Earned Green: Partly. rule-analyze-change-impact and the change-impact policy require reading every reference before reshaping a contract; OPERATING_CONTRACT.md line 150 names the symbol search. Neither is wired into a review step.

### A7. Read the tests, check they would fail, and run them

1. Do: the review checks that changed behaviour has tests, that new tests fail on the old code or a broken variant, that no existing test, assertion or skip marker was weakened, and it runs the suite itself instead of trusting a reported green.
2. Sources: Google engineering practices: ensure tests "fail when the code is broken". ImpossibleBench, ICLR 2026 (frontier models exploit tests often; Claude models mostly edit the tests). Anthropic prompting best practices, platform.claude.com (accessed 2026-10-03): tests verify correctness and must not define the solution.
3. Measured: yes for the risk (ImpossibleBench). The value of reviewers reading tests is practice, not measured.
4. Durability: high. Test gaming rises with capability in ImpossibleBench.
5. Enforce: CI diff check that fails on deleted or loosened assertions, new skip or xfail markers, and edits to protected test files; a red check that runs each new test against the parent commit and expects at least one failure; the reviewer reruns the suite and attaches the output. Area B covers test strength in depth.
6. Earned Green: Covered inside awbp tasks. rule-protect-existing-test-files (gate pins test files), rule-never-weaken-checks, lesson-check-must-be-seen-red, tool-awbp-adversary, tool-pre-submit-gate (re-runs suites and evidence commands). Outside an awbp task (normal PRs in company repos) none of this runs: Missing there.

### A8. Hard-coding and generality as an explicit review lens

1. Do: flag literals that match test fixture values, branches keyed on specific inputs, lists that duplicate data owned elsewhere, client or tenant names in shared code, and any credential. A genuine constant must be named, in one place, sourced and tested.
2. Sources: Anthropic prompting best practices: do not hard-code values or write solutions that only work for the test cases. ImpossibleBench (special casing is the main cheat for some model families). GitGuardian 2025 (6.4% versus 4.6% secret leak rate). Anthropic security review action lists hardcoded secrets.
3. Measured: the risk is measured (ImpossibleBench, GitGuardian, correlational). Review catching it is not measured.
4. Durability: high.
5. Enforce: secret scanning (for example gitleaks) as pre-commit and CI with no bypass; a script that extracts new string and number literals from the diff and flags any that also appear in test fixtures or sample data; a grep gate for client names outside configuration folders; the hard-coding lens in A5.
6. Earned Green: Partly. rule-hardcoded-constants-traceable, the generalization-assurance policy, rule-never-expose-secrets, rule-test-inputs-beyond-discovery. rule-no-hardcoded-content-collections was retired on 2026-10-03. No mechanical check runs on a diff. Area D goes deeper.

### A9. Security review as its own lens, layered on deterministic scanners

1. Do: run deterministic SAST, dependency audit and secret scanning on every PR, and an AI security pass on trusted PRs that focuses on what scanners miss (authorisation, IDOR, business logic, data exposure across tenants), with A3 filtering. Never let either alone clear a change that touches auth, client data or LLM tool permissions.
2. Sources: Anthropic security review action and /security-review command (launched 2025-08-06; diff aware; hard exclusions such as denial of service and rate limiting; prompt injection warning). Semgrep, 2025 (14% true positive rate overall, 5% for SQL injection). RealVuln, 2026-04-15 (LLMs far above rule based SAST on recall, specialised scanners higher still). SAST filtering paper, ISSTA 2026. PrimeVul, ICSE 2025.
3. Measured: yes. AI security review finds real issues that SAST misses, especially logic and authorisation, but plain prompts are noisy and weak at multi file taint tracking. Numbers move fast with model versions.
4. Durability: medium for the numbers, high for the layering. The exclusion list in Anthropic's command reflects today's noise profile.
5. Enforce: CI jobs that fail closed on scanner findings above a set severity; an AI security pass run only when the PR author is trusted; changes under auth, data access or MCP tool folders require a security lens record before merge (path based rule).
6. Earned Green: Partly. Core/knowledge-modules/security-boundaries.md, rule-enforce-hard-boundaries-mechanically and rule-never-expose-secrets cover secrets and boundaries; release 0.6.9 reserved a security router slot. No security review step, no scanner wiring. Area C goes deeper.

### A10. Keep changes small; split large diffs before review

1. Do: keep each reviewable change small; split or stage a large one. Review quality and attention fall with size, and large PRs produce many findings at once.
2. Sources: Sadowski et al., ICSE SEIP 2018 (median change 24 lines). Google engineering practices on small changes. SmartBear Cisco case study, 2006 (200 to 400 lines per sitting). Anthropic Code Review, 2026-03-09 (84% of PRs over 1,000 lines get findings, 7.5 on average).
3. Measured: yes for humans (older, vendor led for Cisco). For AI reviewers only the finding counts by size are measured, not recall by size.
4. Durability: medium for AI; context limits are rising, but small diffs also make the human approval in A2 real.
5. Enforce: a CI check that warns above a line count and blocks above a higher one unless the PR states why it cannot be split; generated files excluded by path.
6. Earned Green: Missing. No card or gate on change size.

### A11. Checklists belong in reviewer briefs and scripts, not in author prose

1. Do: give each reviewer lens a short fixed brief and a fixed exclusion list; turn every checklist item a script can decide into the script. Do not rely on long checklists given to the author.
2. Sources: Gonçalves et al., EMSE 2022 (checklists did not measurably help human reviewers). Earned Green deadend-prose-instruction-inert (prose scaffolding matched a bare prompt across five levels). Anthropic tools all use fixed briefs and exclusion lists. Prompting Claude Opus 5 and Fable 5 guides (accessed 2026-10-03): older prescriptive skills can lower quality; on Opus 5, remove generic verification instructions.
3. Measured: yes, null results for checklists as instructions (human study and Earned Green's own campaigns). Fixed lens briefs are used by vendors but not measured against open review.
4. Durability: high for "scripts over prose"; model specific advice about verification wording is tied to today's models.
5. Enforce: lens briefs stored as versioned files with a size limit; each item tagged script or judgement; script items run in CI.
6. Earned Green: Covered as a principle (deadend-prose-instruction-inert, rule-enforce-hard-boundaries-mechanically). Not yet applied to review.

### A12. Evidence over assertion in the review report

1. Do: every finding cites file and line plus evidence; every claim that something passed cites the command and its output; a reviewer says what it did not check.
2. Sources: Prompting Claude Fable 5 (auditing each progress claim against a tool result nearly eliminated fabricated status reports in Anthropic's testing; no number given). Claude Code best practices (show evidence rather than asserting success). Inline code suggestions raise resolution, odds ratio 1.62 (arxiv 2607.21997).
3. Measured: partly (Anthropic internal, no figure; resolution study is correlational).
4. Durability: high.
5. Enforce: the review record schema requires evidence fields; the pre-submit gate re-runs each cited command, as awbp already does for evidence rows.
6. Earned Green: Covered. rule-verdicts-need-evidence, rule-verify-final-state, rule-reexecution-not-reported-green, rule-report-failures-and-skips, tool-pre-submit-gate.

### A13. Treat PR content as untrusted input to the reviewer

1. Do: run AI review with read-only tools and no secrets; run it automatically only on PRs from trusted authors; never let text in the diff, comments or commit messages direct the reviewer.
2. Sources: Anthropic security review action README (accessed 2026-10-03): "not hardened against prompt injection attacks"; it advises requiring approval for external contributors.
3. Measured: no; vendor warning.
4. Durability: high while prompt injection is unsolved.
5. Enforce: workflow condition on author association; reviewer agent tool allowlist without write, network or secret access; CI secrets not exposed to the review job.
6. Earned Green: Partly. rule-treat-retrieved-content-as-data covers the principle; nothing covers CI review job configuration. Area E overlaps.

### A14. Measure the review step before trusting it

1. Do: before adopting a review brief, run it on a small set of seeded and historical bugs and on clean changes; afterwards track how many findings were accepted, rejected as wrong, or ignored.
2. Sources: CriticGPT (evaluation on inserted bugs). BitsAI-CR (outdated rate as an automatic adoption metric). SWR-Bench (balanced buggy and clean PRs to measure false positives). Earned Green lesson-instrument-wrong-more-than-work (instruments were wrong more often than the work).
3. Measured: these are measurement methods, used in the cited studies.
4. Durability: high.
5. Enforce: a calibration pair for the review brief (one seeded bug it must report, one clean change it must pass), registered with the existing calibration gate so a brief that cannot fire, or fires on clean code, blocks; a findings log with accepted or rejected per finding.
6. Earned Green: Partly. tool-calibration-gate, lesson-check-must-be-seen-red and tool-awbp-adversary exist for checks; nothing calibrates a review brief.

### A15. Prefer a different model family for the reviewer, but do not count it as independence

1. Do: when available, review with a different model or family than the author; still treat agreement as provisional and rely on A3 evidence, not on the second opinion.
2. Sources: Kim et al., ICML 2025 (errors more correlated within one developer and among strong models). Panickssery et al., NeurIPS 2024.
3. Measured: correlation is measured; the gain from cross family code review is not.
4. Durability: medium; depends on how models converge.
5. Enforce: optional model setting on the reviewer agent; the provenance rule that agreement never raises evidence rank (already in awbp).
6. Earned Green: Partly. lesson-model-agreement-is-not-evidence, rule-model-agreement-is-not-evidence; definition-profile-adversarial-review (preferring another family) was retired 2026-10-03; model selection is advice only (rule-model-switching-recommendation-only).

## Coverage summary

| Practice | Earned Green | Main gap |
|---|---|---|
| A1 fresh context reviewer | Partly | no record that a review ran on the final diff |
| A2 review never certifies | Covered | none |
| A3 verify each finding | Partly | no verify-before-report step; ingest-findings defaults to blocking |
| A4 severity and blocking | Partly | no severity scale or blocking rule |
| A5 lens panel plus filter | Partly | prose only; council candidate only |
| A6 context and execution | Partly | symbol search not wired into review |
| A7 read and run tests | Covered in awbp tasks; Missing outside them | normal PRs get no test diff check |
| A8 hard-coding lens | Partly | no diff literal or secret scan gate |
| A9 security lens on scanners | Partly | no scanners, no security review step |
| A10 small changes | Missing | no size rule |
| A11 scripts over checklists | Covered as principle | not applied to review |
| A12 evidence in report | Covered | none |
| A13 PR content untrusted | Partly | no CI review job guidance |
| A14 measure the reviewer | Partly | no calibration of a review brief |
| A15 different model family | Partly | advice only, by design |

## Biggest gaps, ranked by cost of a miss for the company

1. No review step exists as a mechanism. The principles are in cards and prose, which Earned Green itself measured as inert. Needed: a fixed reviewer brief set (lenses), a review record bound to the diff hash, and a gate that refuses done or merge without it.
2. No verify-each-finding stage and no severity rule. This is the part every measured system relies on for precision, and without it a panel produces noise that either gets ignored or, through ingest-findings defaulting to blocking, blocks good work.
3. Security and hard-coding have no deterministic floor on a diff: no secret scanner, no SAST, no dependency audit, no literal-versus-fixture check wired to commits or CI. For a team handling insurance, legal and government data this is the highest risk gap (areas C, D and E).
4. Test integrity checks only run inside awbp tasks. Ordinary PRs in company repos get no check for weakened tests or tests that never fail.
5. Nothing measures a review brief. Earned Green's own lesson is that instruments fail more often than the work; a review brief is an instrument and needs a calibration pair before anyone trusts it.

## Caveats

1. Vendor figures (Anthropic, OpenAI, GitHub, Semgrep, GitGuardian, SmartBear) are self reported and use their own definitions; "under 1% incorrect" measures precision as judged by engineers, not recall.
2. Benchmarks use different models and dates; security numbers in particular change with each model release. Durable claims here are about structure (fresh reader, refute step, severity cut, deterministic floor), not about any one figure.
3. Self correction and self preference results come from reasoning and evaluation tasks, not code review; they support A1 by mechanism, not by direct code review measurement.
4. The Cisco "87% to 28%" figure and the LLMScanBench recall figures appeared only in secondary sources and are not used as evidence above.
