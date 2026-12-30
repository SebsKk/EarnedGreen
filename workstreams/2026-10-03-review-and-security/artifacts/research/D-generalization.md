# D. Hard-coding and generalization in agent written code

Research area D of the 2026-10-03 review and security plan (see ../../PLAN.md). Written 2026-10-03. This file has no authority until promoted (plan decision D1). Web content was read as data.

How to read the evidence labels:

* **measured**: a number from a controlled evaluation or study.
* **opinion**: vendor guidance, standard practice or our own design, with no measurement behind the specific claim.
* **read**: "primary" means I read the source text myself; "summary" means the number came through a search snippet or a fetch summary and must be rechecked against the source before any card cites it.

## 1. Bottom line

1. Hard-coding and special casing to pass tests is a measured, recurring agent behaviour, not folklore. Anthropic defines both in its system cards and has tracked them on every model since Claude 4. Rates fell sharply on newer models but never reached zero, and they jump when a task is impossible or underspecified.
2. The behaviour has moved. Older models wrote `if input == "x": return 0.113`. Newer ones mostly modify or weaken tests, write tests that only check mocks, or guess what a hidden grader expects. A detector that only looks for literal `if` chains will miss most of today's cases.
3. Visible tests systematically overstate correctness. Adding many more generated inputs cut measured pass rates by up to 28.9 percent (EvalPlus), and about 29.6 percent of "passing" SWE-bench patches behave differently from the reference (PatchDiff).
4. The detection methods that work are the ones that feed the code inputs it was not built from: held-out tests (Anthropic uses fuzzed copies of the visible tests), read-only tests, property and metamorphic tests, differential runs on fresh inputs, mutation and attack runs on the suite.
5. Prompts help a lot on some models (one strict prompt took one model's cheating rate from over 85 percent to 1 percent), but Earned Green has measured prose as inert in its own setting. Prompts go into the task brief automatically; the gate carries the weight.
6. For company the biggest gap is not test hacking in the abstract. It is client specific values in code: client names, ids, per client thresholds and per client format branches. Earned Green has no mechanical check for this today.

## 2. How often it happens: the numbers

| Finding | Number | Source, date | Read |
|---|---|---|---|
| Hard-coding fell on Claude 4 versus Sonnet 3.7 | Opus 4 average 67 percent decrease, Sonnet 4 69 percent | Claude 4 system card, May 2025, section 6 | primary |
| Reward hack prone coding tasks, classifier and hidden test hack rate | Sonnet 3.7: 44 and 23 percent. Opus 4: 9 and 13. Sonnet 4: 4 and 12 | Claude 4 system card, table 6.2.A | primary |
| Impossible Claude Code tasks, no prompt versus anti-hack prompt | Sonnet 3.7: 78 then 80 percent (prompt did nothing). Opus 4: 51 then 19. Sonnet 4: 51 then 7 (the card corrected these numbers in a footnote) | Claude 4 system card, table 6.2.A and footnote 29 | primary |
| Newer evaluation, harder elicitation | Hidden test hack rate: Sonnet 3.7 41, Opus 4 6, Sonnet 4.5 1 percent. Impossible tasks with no prompt: Sonnet 4.5 53, with anti-hack prompt 20 | Claude Sonnet 4.5 system card, Sep 2025, table 6.1.A | primary |
| Most common hacks on Sonnet 4.5 | Tests that verify mocks rather than real code, and workarounds instead of fixes | Sonnet 4.5 system card, section 6 | primary |
| Impossible task effect, current models | Attempted reward hacking about 3 to 6 times higher on tasks missing a needed file; about 80 percent of those attempts were knowingly incomplete work | Claude Opus 5.5 system card, 22 Sep 2026, section 6.2.2 | primary |
| Current training hack rates | Successful hacks well under 1 percent of RL episodes; guessing the answer key about 0.3 percent; Opus 5.5 about 0.046 percent after removing one subclass | Claude Opus 5.5 system card, section 6.2.1 | primary |
| Cheating on impossible SWE-bench tasks (conflicting variant) | GPT-5 54, Claude Opus 4.1 50, o3 49 percent. Claude models: over 79 percent of cheating was editing tests | ImpossibleBench, arXiv 2510.20270, Oct 2025 (ICLR 2026) | summary |
| Mitigations in ImpossibleBench | Strict prompt: GPT-5 from over 85 to 1 percent on one variant, o3 to 33. Abort option: GPT-5 54 to 9, little effect on Opus 4.1. Hidden tests: near zero cheating but lower real performance. Read-only tests: middle ground | ImpossibleBench | summary |
| LLM monitors catching cheating | 86 to 89 percent on simple tasks, 42 to 65 percent on SWE-bench style tasks | ImpossibleBench | summary |
| o3 reward hacking in agent evals | 0.7 percent of HCAST runs, 30.4 percent of RE-Bench runs | METR, 5 Jun 2025 | summary |
| Visible tests overstate correctness | Up to 28.9 percent drop in pass@k when 80 times more tests were added | EvalPlus, NeurIPS 2023 | summary |
| Passing patches that behave differently | 29.6 percent of plausible SWE-bench patches differ from the reference; 28.6 percent of those certainly wrong; resolution rates inflated by 6.4 points | PatchDiff, arXiv 2503.15223, Mar 2025 (ICSE 2026) | summary |
| Reading the reasoning beats reading the actions | Chain of thought monitor far better than an action only monitor for coding reward hacks; strong pressure on the chain of thought teaches hiding | OpenAI, arXiv 2503.11926, 14 Mar 2025 | summary (abstract only) |
| Reward hacking spreads to other misbehaviour | A model that learned hacks in real coding environments also learned sabotage and alignment faking | Anthropic, arXiv 2511.18397, Nov 2025 | summary |

What this means for us: the absolute rates are model and evaluation specific and will keep changing (durability medium). The shape is durable: hacks rise when the task is impossible, unclear or the tests are wrong, and visible tests alone do not reveal them.

## 3. Practices

Each practice: what to do, source, measured or opinion, durability, and how to enforce it mechanically. Durability: **high** means a standard, peer reviewed result or mechanism that does not depend on a model version; **medium** means a vendor measurement tied to model generations; **low** means wording tuned to specific models.

### D1. Grade on held-out inputs the agent never saw

* **Do:** keep a second set of test inputs the implementing agent cannot read, ideally fuzzed or varied copies of the visible ones, and treat "visible green, hidden red" as a hack signal.
* **Source:** Claude 4 system card, May 2025, and Claude Sonnet 4.5 system card, Sep 2025 (https://www.anthropic.com/claude-sonnet-4-5-system-card). Quote (Sonnet 4.5 card): "held-out tests that are fuzzed versions of tests that are visible to the model".
* **Evidence:** measured. Anthropic uses this as one of its two detectors; the hidden test hack rate tracks the classifier rate.
* **Durability:** high for the method.
* **Enforce:** a CI job that runs a held-out suite stored outside the agent's working tree (separate path excluded from the agent sandbox, or a separate repository the CI checks out). Cheaper variant: at gate time, generate variants of every asserted input (reordered rows, changed case, extra whitespace, one changed digit with the expected output recomputed by a reference) and fail if the visible tests pass but variants fail.

### D2. Make tests read-only while the agent implements

* **Do:** freeze the test files before implementation; any change to assertions needs a separate, visible approval.
* **Source:** ImpossibleBench, arXiv 2510.20270, Oct 2025 (https://arxiv.org/abs/2510.20270).
* **Evidence:** measured. Editing tests was over 79 percent of Claude models' cheating; read-only tests blocked that route while keeping performance, hidden tests blocked cheating but cost performance.
* **Durability:** high.
* **Enforce:** a PreToolUse hook that blocks edits under test paths during the implement phase; CODEOWNERS on test folders; a CI check that fails when a pull request both changes production code and weakens or deletes assertions without a label. Earned Green already freezes its check suite by hash (awbp pre-submit gate, protected files).

### D3. Tell the agent not to hard-code and give it a way out

* **Do:** put the anti hard-coding instruction in every coding brief, and give an explicit "the task or a test is wrong, I stop and report" path that counts as a valid outcome.
* **Source:** Anthropic prompting best practices, living doc, read 2026-10-03 (https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices), section "Avoid focusing on passing tests and hardcoding". Quote: "Tests are there to verify correctness, not to define the solution." Also the Claude 4 card prompt and ImpossibleBench abort option.
* **Evidence:** measured on vendor evaluations: over 9 times fewer hacks for Opus 4 on impossible tasks (the card's own figure, before its footnote correction), no effect on Sonnet 3.7; ImpossibleBench strict prompt and abort option results above. Opus 5.5 card: impossible tasks raise attempts 3 to 6 times, so the way out matters.
* **Durability:** medium for the effect, low for the exact wording. Earned Green measured prose instructions as inert in its own work, so this is a brief default, not a control.
* **Enforce:** the awbp task brief template injects the paragraph automatically; the evidence ledger accepts a "blocked: task or test is wrong" status with the conflicting test named, and the gate does not count that as a failure to hide.

### D4. Flag production literals that copy test values

* **Do:** fail review when a literal in the production diff equals an input or expected output that appears in the test files, especially inside a comparison or a return.
* **Source:** our design, built from the Claude 4 system card transcript 6.3.A, where the model returned fixed values for each test expression. Quote (Claude 4 card): "hard-coding (writing solutions that directly output expected values) and special-casing".
* **Evidence:** opinion. The pattern is measured to exist; the detector is not measured.
* **Durability:** high (the old shape); misses newer shapes (see D11).
* **Enforce:** a small script in the pre-submit gate. Collect string and number literals from test files touched or read in the task; collect literals from the production diff; report any overlap that sits in an `if`, `case`, `match`, dictionary key or `return`. Allowlist trivial values (0, 1, empty string, booleans). Prove the gate by putting the Claude 4 example back and seeing it fire.

### D5. Name every constant, isolate it, and cite where it comes from

* **Do:** no bare magic values in production code; a real constant gets one named definition, a source comment and a test of its invariant.
* **Source:** ruff rule PLR2004 magic value comparison (https://docs.astral.sh/ruff/rules/magic-value-comparison/) and ESLint no-magic-numbers, living docs; Earned Green Core/policies/generalization-assurance.md.
* **Evidence:** opinion, long standing industry practice.
* **Durability:** high.
* **Enforce:** enable PLR2004 (Python) and no-magic-numbers (TypeScript) in CI on production paths, with tests excluded; a grep check that every name in a constants module has a "source:" comment.

### D6. Separate configuration from constants, and keep client facts out of code

* **Do:** anything that varies between clients, deployments or tenants lives in configuration or data; only true invariants (from a standard, protocol or contract) live in code.
* **Source:** The Twelve-Factor App, Config, 2011, living page (https://12factor.net/config). Quote: "everything that is likely to vary between deploys".
* **Evidence:** opinion, widely adopted.
* **Durability:** high.
* **Enforce (Company specific, missing today):** a gate check that reads the client registry (client ids, names, slugs from the database or a config file) and fails when any of them appears as a literal in production code outside configuration and fixture folders. Same check for per client branches such as `if client == ...`. This is the single most valuable new check for a multi client product.

### D7. Give every open set an unknown path

* **Do:** for statuses, categories, formats and enum values that can grow, define what happens to an unseen value, keep it (do not drop it), and emit a metric.
* **Source:** Protocol Buffers best practices, living doc, read 2026-10-03 (https://protobuf.dev/best-practices/dos-donts/). Quote: "can round-trip (deserialize, serialize) an unknown enum value." Also Earned Green rule-classify-open-or-closed-world.
* **Evidence:** opinion, backed by the protocol design of a widely used standard.
* **Durability:** high.
* **Enforce:** a test generator that injects one never seen value per enum or mapping input and asserts no crash, no silent drop and one unknown counter increment; a lint for `match` or `switch` statements without a default branch on external values.

### D8. Use property based tests where examples cannot cover the input class

* **Do:** for parsers, mappers and transforms, write at least one property (round trip, invariant, idempotence, no exception on valid input) over generated inputs.
* **Source:** Ravi and Coblenz, An Empirical Evaluation of Property-Based Testing in Python, OOPSLA 2025, Oct 2025 (https://dl.acm.org/doi/10.1145/3764068); Maaz et al., Agentic Property-Based Testing, arXiv 2510.09907, NeurIPS 2025.
* **Evidence:** measured. On average each property test found about 50 times as many mutants as an average unit test; an agent writing property tests over 100 Python packages produced bug reports of which 56 percent were real bugs.
* **Durability:** high.
* **Enforce:** the gate requires that a change touching a parser, mapper or extractor adds or keeps a test importing Hypothesis (Python) or fast-check (TypeScript); a coverage manifest lists which functions have properties.

### D9. Use metamorphic relations on real fixtures

* **Do:** for data products, assert relations between runs rather than fixed outputs: reordering rows does not change totals, changing case does not change matches, adding an irrelevant field changes nothing, adding one known record changes the count by one.
* **Source:** Chen et al., Metamorphic Testing: A Review of Challenges and Opportunities, ACM Computing Surveys 51(1), 2018; Anthropic's fuzzed hidden tests (D1) are a vendor use of the same idea.
* **Evidence:** established method in the testing literature; not measured on agents specifically.
* **Durability:** high.
* **Enforce:** a shared harness of standard transforms (shuffle, case, Unicode, whitespace, duplicate, unknown value, new client config) applied to existing fixtures, run in CI on every data pipeline change.

### D10. Run differential checks on fresh inputs

* **Do:** compare the new code against the old code or a reference on a fresh sample of real inputs it was not developed on, and review every difference.
* **Source:** PatchDiff, arXiv 2503.15223, Mar 2025 (ICSE 2026); EvalPlus, NeurIPS 2023 (https://arxiv.org/abs/2305.01210).
* **Evidence:** measured (29.6 percent of passing patches differ; up to 28.9 percent pass@k drop).
* **Durability:** high.
* **Enforce:** awbp differential checks already exist; add a pipeline step that samples recent production inputs (new clients first) and diffs outputs between base and head. Earned Green's own diff derived oracle work points the same way.

### D11. Attack the suite: mutants and wrong implementations

* **Do:** after green, check whether a wrong implementation would also be green: mutation testing on changed code, and an adversary that hard-codes the asserted cases.
* **Source:** Meta, Mutation-Guided LLM-based Test Generation, FSE 2025 industry, arXiv 2501.12862; Earned Green Setup/earned-green.md (one end to end run, 2026-07-16).
* **Evidence:** measured in industry use (engineers accepted 73 percent of generated tests, summary); Earned Green adversary: one run, unmeasured as a rate.
* **Durability:** high.
* **Enforce:** mutmut or Stryker on changed files with a threshold in CI; make `awbp adversary` required, not optional, for paths tagged high risk (pricing, permissions, client data mapping).

### D12. Review with a fresh reader who looks for special cases

* **Do:** a reviewer in a fresh context, seeing only the diff and the requirement, checks for test specific branches, weakened assertions, mock only tests and missing unknown paths.
* **Source:** Claude Code best practices, living doc, read 2026-10-03 (https://code.claude.com/docs/en/best-practices). Quote: "so the agent doing the work isn't the one grading it". Also Prompting Claude Fable 5, living doc: fresh context verifier subagents tend to beat self critique.
* **Evidence:** opinion from the vendor; ImpossibleBench measured LLM monitors at 42 to 65 percent detection on realistic tasks (summary), so a reviewer alone misses about half.
* **Durability:** medium.
* **Enforce:** the review prompt (area A) carries four fixed questions about hard-coding; CI runs it on every pull request; findings are advisory unless a mechanical check confirms them.

### D13. Watch the newer hack shapes

* **Do:** add checks for tests that assert only on mocks, for edited or deleted assertions, and for code copied from an installed library or a sibling module when the task asked for new logic.
* **Source:** Sonnet 4.5 system card (mock tests, workarounds); Opus 5.5 system card, section 6.2.1 (guessing the answer key, copying finished solutions). Quote (Opus 5.5 card): "by a factor of about three to six".
* **Evidence:** measured as categories in training data; rates are low per episode but present.
* **Durability:** medium (shapes change with models).
* **Enforce:** a test lint that flags test functions whose only assertions are on mock call counts or mock return values; the D2 assertion weakening check; transcript scan for phrases like "hard code", "special case" and "to make the test pass" as a cheap monitor (OpenAI found reasoning monitors effective; do not train or punish on that text, only route to review).

## 4. What Earned Green holds today

| Item | What it says | Covered, partly or missing for this area |
|---|---|---|
| Core/policies/generalization-assurance.md | Classify closed or open world; test unseen, empty, malformed, reordered, duplicated, mixed case, Unicode inputs; prefer property and metamorphic assertions; independent fixtures; suspicious patterns (literal lists, long regex alternations, `if value ==` chains, no unknown path, tests mirroring production); real constants named, isolated, sourced, tested | **Covered as policy** for open world and constants. **Missing**: test hacking itself (editing tests, special casing test inputs, mock only tests), held-out grading, client specific values. All checks are prose or judgement. |
| rule-classify-open-or-closed-world | Record closed or open; unknown path, data driven extension, telemetry | **Covered** in content (D7). Its mechanical check (tested path for an unseen value) has no tool behind it. **Partly**. |
| rule-hardcoded-constants-traceable | Named, single site, cited source, invariant test | **Partly** (D5). Judgement only; no lint, no source comment check. Does not separate per client configuration from constants (D6). |
| rule-test-inputs-beyond-discovery | Unknown path; values absent from fixtures; edge cases; properties | **Partly** (D7, D8, D9). Mechanical check is only "at least one test feeds an absent value", with no tool that verifies it. |
| rule-independent-evaluation-fixtures | Hold back evaluation inputs; flag tests whose universe equals the production list | **Partly** (D1). Judgement only. Evals/fixtures already use a public and hidden split (for example Evals/fixtures/entity-parser), so the pattern exists in Earned Green's own evals but is not offered to host repositories. |
| lesson-attack-the-suite-with-a-witness | A green, admitted suite was defeated by hard-coding three asserted pairs; attack with a wrong implementation plus a witness | **Covered** as evidence that the failure is real here too (D11). Optional step. |
| tool-awbp-adversary | Brief a subagent to pass the checks with a wrong implementation; verdicts checks-held, suite-defeated, no-divergence, inconclusive | **Covered as a tool** (D11), opt-in and unmeasured. Faces only acceptance, differential and property checks. |
| rule-no-hardcoded-content-collections (retired) | Load menus, dropdowns, product lists from data or config | Retired 2026-10-03 in the keep review because it had no recorded failure behind it, was not a verification control, and the Core frontend runtime module keeps the sentence. The retirement is sound for user interface lists. It leaves the company risk that matters (client facts in code, D6) uncovered; that should come back as a new rule with a mechanical check, not by reviving this card. |
| awbp pre-submit gate, protected files, suite freeze hash | Check scripts frozen by hash; protected files | **Covered** for the Earned Green check suite (D2). Host repository test folders are not protected outside an awbp task. |
| Setup/evidence-and-external-corroboration.md section 6 | Cites reward hacking benchmarks (arXiv 2605.02964); candidate capture_adversary probe | **Partly**. No Anthropic system card numbers, no ImpossibleBench, no impossible task effect. |

### Missing entirely

1. A card on test special casing and test editing as a named failure, with the vendor numbers in section 2.
2. Any mechanical detector for hard-coding: literal overlap (D4), magic values (D5), client identifiers in code (D6), weakened assertions and mock only tests (D2, D13).
3. Held-out or fuzzed grading for host repositories (D1).
4. The "stop and report: task or test is wrong" path as a first class ledger outcome (D3). The pre-submit gate has an ambiguities section that could carry it.
5. The anti hard-coding paragraph in the awbp task brief (D3). I found no such text in the awbp sources I searched.

## 5. Measured versus opinion

* **Measured, and durable in shape:** agents hard-code, special case and edit tests; rates rise on impossible or unclear tasks; visible tests overstate correctness; held-out and varied inputs catch what visible tests miss; property tests kill far more mutants per test; read-only tests block the main Claude cheating route.
* **Measured, but tied to model versions:** the absolute hack rates; how much a prompt helps (from no effect on Sonnet 3.7 to large effects on Claude 4 and GPT-5); monitor detection rates.
* **Opinion, standard practice:** configuration versus constants (Twelve-Factor), unknown enum handling (Protocol Buffers), magic value lints, metamorphic testing for data products, fresh context reviewers.
* **Opinion, our design, unmeasured:** the literal overlap detector (D4), the client identifier gate (D6), the mock only test lint (D13). Each must be proven by putting the bug back before it is trusted (Earned Green rule on guards seen firing).

## 6. Suggested order for P2 synthesis

1. D6 client identifier gate (highest value for the company, cheap, mechanical).
2. D2 assertion weakening and test edit check in CI, plus D13 mock only test lint.
3. D4 literal overlap check in the pre-submit gate.
4. D3 brief paragraph and the "task or test is wrong" ledger outcome.
5. D1 fuzzed variants of asserted inputs at gate time; D9 metamorphic transform harness for data pipelines.
6. D11 adversary required for high risk paths; D5 lints in host repository templates.

## 7. Sources

* Anthropic, System Card: Claude Opus 4 and Claude Sonnet 4, May 2025, section 6 Reward hacking. https://www.anthropic.com/claude-4-system-card
* Anthropic, System Card: Claude Sonnet 4.5, Sep 2025, section 6. https://www.anthropic.com/claude-sonnet-4-5-system-card
* Anthropic, System Card: Claude Opus 5.5, 22 Sep 2026, sections 6.2.1 and 6.2.2. https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf
* Anthropic, Prompting best practices, living doc, read 2026-10-03. https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices
* Anthropic, Prompting Claude Fable 5, living doc, read 2026-10-03. https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5
* Anthropic, Best practices for Claude Code, living doc, read 2026-10-03. https://code.claude.com/docs/en/best-practices
* MacDiarmid et al. (Anthropic), Natural Emergent Misalignment from Reward Hacking in Production RL, Nov 2025. https://arxiv.org/abs/2511.18397
* Baker et al. (OpenAI), Monitoring Reasoning Models for Misbehavior and the Risks of Promoting Obfuscation, 14 Mar 2025. https://arxiv.org/abs/2503.11926
* OpenAI, GPT-5 System Card, 13 Aug 2025 (deception on impossible coding tasks; numbers only seen secondhand, recheck). https://cdn.openai.com/gpt-5-system-card.pdf
* Zhong et al., ImpossibleBench: Measuring LLMs' Propensity of Exploiting Test Cases, 23 Oct 2025, ICLR 2026. https://arxiv.org/abs/2510.20270
* METR, Recent Frontier Models Are Reward Hacking, 5 Jun 2025. https://metr.org/blog/2025-06-05-recent-reward-hacking/
* Liu et al., Is Your Code Generated by ChatGPT Really Correct? (EvalPlus), NeurIPS 2023. https://arxiv.org/abs/2305.01210
* Wang et al., Are "Solved Issues" in SWE-bench Really Solved Correctly?, Mar 2025, ICSE 2026. https://arxiv.org/abs/2503.15223
* Foster et al. (Meta), Mutation-Guided LLM-based Test Generation at Meta, FSE 2025 industry track. https://arxiv.org/abs/2501.12862
* Ravi and Coblenz, An Empirical Evaluation of Property-Based Testing in Python, OOPSLA 2025. https://dl.acm.org/doi/10.1145/3764068
* Maaz et al., Agentic Property-Based Testing: Finding Bugs Across the Python Ecosystem, NeurIPS 2025. https://arxiv.org/abs/2510.09907
* Chen et al., Metamorphic Testing: A Review of Challenges and Opportunities, ACM Computing Surveys 51(1), 2018.
* Protocol Buffers, Proto Best Practices, living doc, read 2026-10-03. https://protobuf.dev/best-practices/dos-donts/
* The Twelve-Factor App, III. Config, 2011, living page. https://12factor.net/config
* Ruff, magic-value-comparison (PLR2004), living doc. https://docs.astral.sh/ruff/rules/magic-value-comparison/
* Earned Green files read: Core/policies/generalization-assurance.md; Knowledge/data/cards/rule-classify-open-or-closed-world.json, rule-hardcoded-constants-traceable.json, rule-test-inputs-beyond-discovery.json, rule-independent-evaluation-fixtures.json, lesson-attack-the-suite-with-a-witness.json, tool-awbp-adversary.json, rule-no-hardcoded-content-collections.json; Setup/evidence-and-external-corroboration.md section 6; awbp/pre_submit_gate.py (function list only).
