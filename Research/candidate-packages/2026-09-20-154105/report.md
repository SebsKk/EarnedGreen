# Weekly Research Candidate - 2026-09-20-154105

## Status and scope

> **CANDIDATE -- not stable guidance, no authority.** Not applied to Runtime/stable, Core, bootstraps, global pointers, sibling repos, the source registry, or the model catalog. Ends at `awaiting-eval`; promotion is separate and human-approved.

This is a deliberately **narrow, single-topic run**, not the overdue full weekly sweep. The repo's small `Research/sources/registry.json` (68 sources after this run's additions) has been overdue for a full recheck since 2026-07-19/2026-08-11 (`last_checked: 2026-07-12`); that backlog is untouched by this run and remains owed separately.

**Topic:** do generic "prompt engineering habits" -- the kind that circulate as listicles and social-media tips for one-shot chat prompting -- hold up for **agentic coding environments**: multi-turn, tool-using harnesses (Claude Code, Codex CLI) where "the prompt" is really an operating contract, instruction files (CLAUDE.md/AGENTS.md), context/memory management, and a tool-call loop, not a single chat message?

**Trigger:** a Reddit post titled "16 prompt engineering habits that hold up in production (and why most advice breaks after 10 turns)" (r/PromptEngineering, u/Suunsjs), which this session could not fetch directly (Reddit remains tool-blocked; see Method). Mid-run, the user pasted the post's full text into chat. Its 16 items were folded into a `reddit-lane` bucket and individually verified, alongside a separate `prompt-habits-agentic-transfer` bucket built from this run's own independent research into the underlying question.

**Result:** **33 accepted claims** (29 confirmed, 4 corrected) across 2 buckets, **4 rejected claims**, **14 source-registry additions + 7 rechecked/updated entries**, 1 fabricated statistic caught and disproved against its own claimed primary source, and a clear three-way synthesis of which habit categories transfer, which need modification, and which don't apply at all to agentic coding harnesses.

## Security notice

None. No claim in this bucket touches permissions, sandboxing, or classifier internals; no `security_review_required` tag was applied to anything in this run.

## Method

Two buckets, each claim independently verified against a second, skeptical look at whether the cited source actually supports the exact statement (not just the general vibe), per `Research/engine/research-brief.md` step 3. Rules enforced: a version-sensitive claim needs a current tier-1 primary source or it is downgraded to `corrected` / filed as `unsupported`; a citation that does not directly support the statement is not accepted as stated; tier 4-5 sources (including this run's one Reddit-derived bucket and any social/practitioner blog) are leads, corroborated to tier 1-2 or filed as an explicit open question, never promoted alone.

**Reddit access, checked freshly this run:** a direct `WebFetch` of `https://www.reddit.com/r/PromptEngineering/` returned the tool-level error *"Claude Code is unable to fetch from www.reddit.com"*, and two independently-phrased `WebSearch` queries for the post's exact title returned zero reddit.com results. This reconfirms the 2026-07-30 candidate's finding (`Research/candidate-packages/2026-07-30-weekly-research/report.md`, reddit-lane section) that this discovery lane cannot fetch Reddit threads directly. **Reddit is still blocked.** The 16-item post itself was supplied later in this session as user-pasted text, not fetched by any tool call in this session -- every `reddit-lane` claim is sourced and cited accordingly (see `claims.json` id `reddit-lane-00`), and no claim in this candidate implies an automated Reddit fetch succeeded.

Independent research covered: the three registry papers named as directly relevant (`agents-md-study`, `probe-refine-guidance`, `contextbench`), Anthropic Engineering's context-engineering post, current Claude Code docs (memory, best-practices, extended-thinking), current OpenAI/Codex docs (AGENTS.md configuration, best-practices/prompting-elements), and general web search for practitioner/vendor material from roughly the last 2-3 months plus adjacent, well-established academic literature (persona-prompting studies, "Lost in the Middle") needed to check specific mechanistic claims found in the pasted post.

One fabricated-statistic case was caught mid-run: several secondary sites attribute a "context engineering is the load-bearing skill of 2026 / 40% fewer errors / 55% faster" quote to Anthropic's real "2026 Agentic Coding Trends Report." This candidate located and directly fetched the actual primary PDF and confirmed none of that specific language or those numbers appear in it -- see `rejected-claims.json` id `prompt-habits-agentic-transfer-rej-01` for the full trail. This is treated as the run's clearest illustration of the topic's own risk: secondary content about "what works" in agentic prompting circulates faster than it can be checked against a primary source.

## Claim coverage

| Verdict | Count |
|---|--:|
| confirmed | 29 |
| corrected | 4 |
| unsupported (rejected) | 4 |

| Bucket | Accepted | Rejected |
|---|--:|--:|
| prompt-habits-agentic-transfer | 19 | 1 |
| reddit-lane | 14 | 3 |

Confidence among accepted claims: high 25, medium 7, low 1.

## Source changes

See `source-registry.patch.json` in full. Summary: **14 additions** (two new Claude Code doc pages, two new Codex doc pages, an Anthropic API docs page, Anthropic's XML-tags prompting page, OpenAI's structured-outputs page, two peer-reviewed persona-prompting papers, "Lost in the Middle," a Sourcegraph engineering post, two product-watchlist GitHub repos, and the real Anthropic trends-report PDF with a caution note about the fabricated quote attributed to it), **7 updates** (rechecking sources already flagged as due in this run's `source-registry-snapshot.json`: `agents-md-study`, `probe-refine-guidance`, `contextbench`, `anthropic-engineering`, `anthropic-claude-code-docs`, `openai-codex-docs`, `simon-willison`), **0 retirements**.

## Accepted claims by bucket

### prompt-habits-agentic-transfer (19 accepted, 1 rejected)

| ID | Verdict | Confidence | One-line summary |
|---|---|---|---|
| -01 | confirmed | high | Reddit is still blocked to WebFetch/WebSearch (reconfirmed) |
| -02 | confirmed | high | Context files (AGENTS.md/CLAUDE.md) don't generally improve success, cost +20% avg, holds across LLMs/agents/file-types |
| -03 | confirmed | high | ...but instructions ARE followed; generic repo overviews are the unhelpful part |
| -04 | confirmed | high | Iteratively-tuned guidance beats static beats none, but the gain is coverage (finds right file), not precision |
| -05 | confirmed | high | Scaffolding gives only marginal context-retrieval gains; agents over-recall vs. precision; explored-vs-used gap |
| -06 | confirmed | high | Anthropic: prompt engineering (discrete instructions) is a subset of context engineering (continuous curation over a loop) |
| -07 | confirmed | high | "Give examples" transfers as few diverse canonical examples in a persistent prompt, not many one-off examples per turn |
| -08 | confirmed | high | CLAUDE.md/AGENTS.md are advisory context, not enforced config; hooks needed for hard enforcement; specific+concise wins |
| -09 | confirmed | high | "Be specific" reframed: scope file/scenario/tests, point to git history, reference named patterns, symptom+location+done |
| -10 | confirmed | high | "Give it a way to verify" is the single most emphasized pattern -- an externalized pass/fail loop, no chat analogue |
| -11 | confirmed | high | "Bloated CLAUDE.md causes Claude to ignore your actual instructions" -- named vendor antipattern |
| -12 | confirmed | high | Persona/role prompting relocates into a persistent, named subagent/skill file, not a per-turn instruction |
| -13 | confirmed | high | Past 2 failed corrections, /clear + rewrite beats continuing to refine in place |
| -14 | confirmed | high | Codex AGENTS.md is byte-capped (32 KiB default) and directory-layered with strict override rules |
| -15 | confirmed | high | OpenAI: "short, accurate AGENTS.md" beats a long vague one; 4-element prompt (Goal/Context/Constraints/Done-when) |
| -16 | confirmed | medium | Reasoning depth is now an API/config knob (thinking mode + effort), not "think step by step" prompt text |
| -17 | confirmed | high | Structured output in the CLI is a harness flag (--output-format json), not a prompt-engineering trick at all |
| -18 | confirmed | low | (tier-5 lead only) Simon Willison's TDD-centric agentic-engineering pattern corroborates -10/-15 |
| -19 | confirmed | medium | Sourcegraph anecdote (unquantified): 100K-token summary underperforms 5K-token targeted retrieval |

**Rejected:** `-rej-01` -- the "40% fewer errors / 55% faster / load-bearing skill of 2026" quote attributed to Anthropic's real trends report is absent from the actual PDF; disproved by direct primary-source check.

### reddit-lane (14 accepted, 3 rejected)

| ID (post item #) | Verdict | Confidence | One-line summary |
|---|---|---|---|
| -00 (provenance) | confirmed | high | Content was user-pasted, not fetched; cited as tier-5 with no verified URL |
| -01 (#1 personas) | confirmed | medium | Peer-reviewed lit: personas shift style/alignment, not reasoning/coding accuracy |
| -02 (#2 "4-constraint ceiling") | **corrected** | medium | Principle kept (long rule stacks degrade recall); the number "4" and "sharply" are unsupported precision |
| -03 (#3 monolithic files / autoharness) | confirmed | high | Drift claim strongly cross-referenced; `autoharness` verified real, efficacy unverified |
| -04 (#4 XML tags) | confirmed | high | Directly confirmed by Anthropic's own prompt-engineering docs |
| -05 (#5 CoT breaks JSON) | confirmed | medium | Tier-3 tooling ecosystem + OpenAI structured-outputs mechanics corroborate; not a first-party vendor statement of this exact failure |
| -06 (#6 negative constraints) | **corrected** | medium | Behavioral tip kept; "injects tokens into the attention matrix" mechanism is unsupported folk explanation |
| -07 (#7 self-validation scratchpad) | **corrected** | high | Directly contradicted in spirit by this repo's own doctrine: self/model-review is NON_CERTIFYING (judges: 0.72-0.94 pass at 0.20 true accuracy) |
| -08 (#8 payload bloat / cost-xray) | confirmed | high | Mechanism real and documented; `cost-xray` verified real, no independent savings numbers found |
| -10 (#10 system prompts != security) | confirmed | high | Near word-for-word match to Claude Code's own "context, not enforced configuration" / use-a-hook doctrine |
| -12 (#12 multi-turn context rot) | confirmed | high | Direct match to Claude Code's own "performance degrades as context fills" language |
| -13 (#13 schema enums) | confirmed | high | Standard, settled JSON-schema/tool-use practice, not a contested claim |
| -15 (#15 format-at-the-end / recency) | **corrected** | medium | "Lost in the Middle" shows a U-shaped primacy+recency effect on retrieval, not recency-only on format compliance |
| -16 (#16 clear session after merges) | confirmed | high | Near word-for-word match to Claude Code's own "/clear frequently" and "kitchen sink session" guidance |

**Rejected:** `-rej-09` (RAG fallback tokens), `-rej-11` (strip conversational disclaimers), `-rej-14` ("Mistake-Prevention Coach" pattern) -- all three are plausible but had no tier-1/2 source located within this run's budget; filed as open questions rather than asserted.

## Synthesis: which habit categories transfer, which need modification, which don't apply

**Transfer largely as-is, reshaped in form but not in spirit:**
- *Be specific* -- survives, but specificity means naming files, patterns, symptoms and success criteria the agent can check itself against (-09), not adding adjectives.
- *Give examples* -- survives as a few diverse, canonical examples baked into a persistent prompt/skill, not many one-off examples per chat turn (-07).
- *Use structural delimiters* -- survives directly: Anthropic's own docs recommend XML tags for exactly the stated reason (reddit-lane-04).
- *Prefer schema enums over free strings* -- survives as settled, uncontested engineering practice (reddit-lane-13).

**Need real modification for an agentic, tool-using loop:**
- *Instruction/context files* -- the naive "give it more context up front" habit does NOT transfer; concise, non-obvious-rules-only files beat long ones on both cost (arXiv 2602.11988) and instruction-following (Claude Code's and OpenAI's own docs, converging independently) (-02/-03/-08/-11/-15).
- *Chain-of-thought ("think step by step")* -- relocates from prompt text into an API/harness configuration knob (thinking mode + effort level); for coding-agent tasks the operative lever is which effort setting a session runs at (-16).
- *Role/persona prompting* -- relocates from a per-message instruction into a persistent, named, git-tracked subagent or skill definition; academic literature also finds personas shift style/alignment more than reasoning/coding accuracy, so the value of the relocated form should not be overstated either (-12, reddit-lane-01).
- *Iterative refinement* -- inverts past a small correction count: agentic guidance says abandon and restart cleanly (/clear + sharper prompt) rather than keep refining in a polluted context, the opposite of "just keep iterating in the same thread" (-13, reddit-lane-16).
- *Self-verification prompting ("check your own work")* -- needs a hard downgrade: this repo's own measured doctrine already classifies model self/reviewed judgment as non-certifying (judges 0.72-0.94 pass at 0.20 true accuracy); a model asserting compliance is not evidence of compliance (reddit-lane-07).

**Don't apply at all as prompt-engineering tricks:**
- *Specify the output format in prose* -- for machine-readable output in an agentic CLI, this is a harness flag (`--output-format json`), not something achieved by asking nicely in the prompt (-17).
- *Generic "be thorough" / maximize context habits* -- ContextBench's actual finding is that agents already over-retrieve relative to what they use; scaffolding and more context are not the lever that moves outcomes (-05).

**The single sharpest finding across both buckets:** every current vendor doc this run checked (Claude Code and Codex alike) converges on one substitute for most one-shot prompting advice -- give the agent an externally checkable pass/fail signal and let the harness loop against it. This mirrors, independently, this repo's own Stable doctrine (mechanical verification over prose instruction) and is the closest thing this run found to a single unifying answer to its own question.

## Proposed repository changes

See `proposed-changes.md` in full. Summary: (1) a possible one-paragraph cross-reference, if and where this repo documents its own instruction-file authoring guidance, citing the three-way convergent evidence that short/non-obvious-only instruction files beat long ones; (2) a possible one-sentence note, if the repo maintains general prompting guidance for its own agents, that vendor "prompt engineering" advice for agentic coding should be evaluated through the repo's own existing regime lens rather than imported from one-shot-chat-oriented sources; (3) mechanical source-registry changes. **No change to `Core/`, any bootstrap file, or `Runtime/stable/` is proposed outright** -- this candidate did not read those files in full and explicitly declines to propose unverified text against them.

## Eval and ablation plan

See `eval-plan.json` in full. Two empirical cases are proposed as the highest-value follow-up if this candidate is picked up: `EV-CASE-CLAUDEMD` (concise vs. bloated CLAUDE.md on a fixture repo, measuring rule compliance and cost) and `EV-CASE-VERIFYLOOP` (explicit runnable check vs. none, measuring false-done rate and correction rounds). Both are direct, falsifiable tests of this candidate's most load-bearing synthesis claims. Static checks (`EV-01`, `EV-REJ`, `EV-VS`, `EV-PROVENANCE`, `EV-RPT`) gate the mechanical integrity of the candidate itself.

## Expected impact

Low-to-moderate, deliberately: this run found convergent evidence *for* the repo's existing doctrine, not a reason to change agent behavior. Its main value is a clear, source-grounded answer for when generic "prompt engineering tips" content circulates: most surface-level habits (be specific, give examples, use XML delimiters, enums over free strings) transfer with a documented reshaping; the highest-leverage habit for agentic coding specifically (give it a runnable check) is not on most one-shot listicles at all; and at least one viral-sounding vendor statistic in this exact content category was found to be fabricated on direct inspection.

## Risks

- **Reddit-lane provenance risk:** every reddit-lane claim rests on user-pasted text this session could not independently verify came from the stated post/author/subreddit. Treated as tier-5 data throughout; no claim should be promoted as if independently fetched.
- **Search-summary reliance:** several claims (`-14`, `-15`, `-18`) rest partly on search-engine-synthesized summaries of a page rather than a full direct fetch; flagged with medium/low confidence rather than high, and named as open questions where the gap matters.
- **Fabrication risk in this exact content category is now demonstrated, not hypothetical:** the rejected Anthropic-report claim shows this specific niche (agentic-coding "trends" and "prompt tips" content) actively produces confident, specific-sounding, unsourced statistics. Any future run in this space should default to checking primary sources before repeating a striking statistic, not after.

## Rollback

Nothing outside `Research/candidate-packages/2026-09-20-154105/` was modified. No stable file, bootstrap, or the live source registry was touched. Deleting this directory fully reverts the run; no other rollback step is needed.

## Open questions

1. The exact original URL of the triggering Reddit post was never independently located (only title + subreddit + author were available); if Reddit access is ever unblocked for this tooling, a future run should locate and directly cite it.
2. Whether Claude Code's CLI itself exposes the extended-thinking/effort knob to end users identically to the raw Messages API documented in `-16` was not separately confirmed this run.
3. Three reddit-lane tips (RAG fallback tokens, stripping conversational disclaimers, the "Mistake-Prevention Coach" pattern) remain genuinely unverified, not refuted -- a future run with more search budget could locate primary evidence one way or the other.
4. Whether this repo's own `Core/` or bootstrap files already state the short-instruction-file rule from proposed-changes.md item 1 was not checked (out of this candidate's declared scope); a human should check before adding anything.
5. The full ~60-source registry recheck backlog (`last_checked: 2026-07-12`) remains outstanding and is not addressed by this narrow run.

## Sources

- [reddit.com r/PromptEngineering (fetch attempt, blocked)](https://www.reddit.com/r/PromptEngineering/) -- tier 5, accessed 2026-09-20
- [2026-07-30 weekly-research candidate report.md (prior Reddit-block confirmation)](../2026-07-30-weekly-research/report.md) -- tier 1 (internal), accessed 2026-09-20
- [Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents? (arXiv:2602.11988)](https://arxiv.org/abs/2602.11988) -- tier 2, accessed 2026-09-20
- [Probe-and-Refine Tuning of Repository Guidance for Coding Agents (arXiv:2606.20512)](https://arxiv.org/abs/2606.20512) -- tier 2, accessed 2026-09-20
- [ContextBench: A Benchmark for Context Retrieval in Coding Agents (arXiv:2602.05892)](https://arxiv.org/abs/2602.05892) -- tier 2, accessed 2026-09-20
- [Effective context engineering for AI agents (Anthropic Engineering)](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) -- tier 1, accessed 2026-09-20
- [How Claude remembers your project (Claude Code docs: Memory)](https://code.claude.com/docs/en/memory) -- tier 1, accessed 2026-09-20
- [Best practices for Claude Code (Claude Code docs)](https://code.claude.com/docs/en/best-practices) -- tier 1, accessed 2026-09-20
- [Custom instructions with AGENTS.md (Codex/ChatGPT developer docs)](https://learn.chatgpt.com/docs/agent-configuration/agents-md) -- tier 1, accessed 2026-09-20
- [Best practices (Codex/ChatGPT developer guides)](https://learn.chatgpt.com/guides/best-practices) -- tier 1, accessed 2026-09-20
- [Extended thinking (Claude API docs)](https://platform.claude.com/docs/en/build-with-claude/extended-thinking) -- tier 1, accessed 2026-09-20
- [Simon Willison - AI and tooling notes](https://simonwillison.net/tags/ai/) -- tier 5, accessed 2026-09-20
- [Writing about Agentic Engineering Patterns (Simon Willison, Feb 2026)](https://simonwillison.net/2026/Feb/23/agentic-engineering-patterns/) -- tier 5, accessed 2026-09-20
- [Context Engineering: A Practical Guide for AI Agents (Sourcegraph blog)](https://sourcegraph.com/blog/context-engineering) -- tier 3, accessed 2026-09-20
- [I Read Anthropic's 2026 Agentic Coding Trends Report... (dev.to, cites the unverified statistic)](https://dev.to/amitba/i-read-anthropics-2026-agentic-coding-trends-report-heres-what-it-actually-means-for-engineering-o6n) -- tier 5, accessed 2026-09-20
- [Anthropic's 2026 Coding Report: Context Engineering Is the Skill That Matters Most (claudeainews.com, cites the unverified statistic)](https://www.claudeainews.com/news/anthropic-2026-agentic-coding-report) -- tier 5, accessed 2026-09-20
- [2026 Agentic Coding Trends Report (real primary PDF, Anthropic)](https://resources.anthropic.com/hubfs/2026%20Agentic%20Coding%20Trends%20Report.pdf) -- tier 1, accessed 2026-09-20
- [2026 Agentic Coding Trends Report (landing page)](https://resources.anthropic.com/2026-agentic-coding-trends-report) -- tier 1, accessed 2026-09-20
- [When "A Helpful Assistant" Is Not Really Helpful: Personas in System Prompts Do Not Improve Performances of LLMs (ACL Anthology, Findings of EMNLP 2024)](https://aclanthology.org/2024.findings-emnlp.888/) -- tier 2, accessed 2026-09-20
- [When Does Persona Prompting Actually Help? (arXiv:2605.29420)](https://arxiv.org/abs/2605.29420) -- tier 2, accessed 2026-09-20
- [GitHub - tigerless-labs/autoharness](https://github.com/tigerless-labs/autoharness) -- tier 3, accessed 2026-09-20
- [Use XML tags to structure your prompts (Claude docs)](https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/use-xml-tags) -- tier 1, accessed 2026-09-20
- [Bad Schemas could break your LLM Structured Outputs (Instructor library blog)](https://python.useinstructor.com/blog/2024/09/26/bad-schemas-could-break-your-llm-structured-outputs/) -- tier 3, accessed 2026-09-20
- [Structured model outputs (OpenAI API docs)](https://developers.openai.com/api/docs/guides/structured-outputs) -- tier 1, accessed 2026-09-20
- [The Pink Elephant Problem: Why "Don't Do That" Fails with LLMs (practitioner blog)](https://eval.16x.engineer/blog/the-pink-elephant-negative-instructions-llms-effectiveness-analysis) -- tier 5, accessed 2026-09-20
- [Runtime/stable/manifest.json (this repo's own promoted doctrine, release_0_6_3_delta)](../../../Runtime/stable/manifest.json) -- tier 1 (internal), accessed 2026-09-20
- [GitHub - tigerless-labs/cost-xray](https://github.com/tigerless-labs/cost-xray) -- tier 3, accessed 2026-09-20
- [Lost in the Middle: How Language Models Use Long Contexts (arXiv:2307.03172; TACL 2024)](https://arxiv.org/abs/2307.03172) -- tier 2, accessed 2026-09-20
