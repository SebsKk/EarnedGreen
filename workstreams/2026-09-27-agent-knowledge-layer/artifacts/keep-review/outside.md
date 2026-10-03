# Outside guidance on pruning agent scaffolding as models improve

Read on 2026-10-03. One source (OpenAI) blocked direct fetching, so it comes from a secondary summary and is marked that way. I could not identify the Reddit thread itself. Its claim is used only as the user described it.

## Anthropic sources

**1. Building effective agents** (Anthropic engineering, 2024-12-19)
https://www.anthropic.com/engineering/building-effective-agents
- **What it says:** Start with the simplest solution, often a direct API call. Add multi-step or agentic complexity only when it clearly improves results. Measure and iterate. Understand any framework you use.
- **Quote:** "Success in the LLM space isn't about building the most sophisticated system."
- **Measurement:** None. It names SWE-bench and computer use as examples but gives no numbers.

**2. Effective harnesses for long-running agents** (Anthropic engineering, 2025-11-26)
https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- **What it says:** Describes an initializer agent and a coding agent that make progress across many context windows. Stresses end-to-end testing through browser automation, done the way a human user would test, not only unit tests. Calls its approach "one possible set of solutions" with open questions. It does not say these pieces will become unnecessary.
- **Measurement:** None. Testing is said to have improved bug detection, but no numbers are given.

**3. Harness design for long-running application development** (Prithvi Rajasekaran, Anthropic Labs, 2026-03-24)
https://www.anthropic.com/engineering/harness-design-long-running-apps
- **What it says:** This is the most direct Anthropic statement on pruning. Each harness part encodes an assumption about what the model cannot do, and those assumptions go stale.
  - With Opus 4.6 the author removed the sprint construct and the context resets.
  - A first attempt to cut the harness radically could not match the original's performance. It was also hard to tell which parts were doing real work. So he switched to removing one part at a time and checking the effect.
  - The evaluator stayed but moved to a single pass at the end. It is worth its cost only when a task is beyond what the model does reliably on its own.
  - Closing point: the useful set of harness designs does not shrink as models improve, it moves. Higher ceilings bring new failure modes that need new scaffolding.
- **Quote:** "Every component in a harness encodes an assumption about what the model can't do."
- **Measurement:** Run costs only, not a controlled comparison.

| Run | Time | Cost |
| --- | --- | --- |
| Original harness | 6 h | $200 |
| Pruned harness, different app | 3 h 50 min | $124.70 |
| Solo baseline | 20 min | $9 |

**4. Effective context engineering for AI agents** (Anthropic engineering, 2025-09-29)
https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- **What it says:** Aim for the smallest set of high-signal tokens. Avoid bloated toolsets. Smarter models need less prescriptive engineering. Agent design will move toward letting capable models act with less human curation.
- **Quote:** "smarter models require less prescriptive engineering"
- **Measurement:** None.

**5. Prompting best practices** (Claude Platform docs, undated living page)
https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices
- **What it says:** Opus 4.5 and 4.6 follow the system prompt more closely than earlier models. Prompts written to stop tools or skills from being underused may now cause overuse.
  - The fix is to tone down aggressive wording. Replace "CRITICAL: You MUST use this tool" with "Use this tool when...".
  - The migration section says to tone down anti-laziness prompting that older models needed.
- **Quote:** "The fix is to dial back any aggressive language."
- **Measurement:** None.

**6. Prompting Claude Fable 5** (Claude Platform docs, undated)
https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5
- **What it says:** This is the clearest official instruction to revisit skills when the model changes.
  - Big capability jumps are a reason to check again which instructions, tools and guardrails are still needed.
  - Skills written for earlier models are often too prescriptive and can lower output quality. Review them and consider removing older instructions if the model does better by default.
  - It also says to make self-verification explicit. Separate verifier subagents with a fresh context tend to beat self-critique.
- **Quote:** "Skills developed for prior models are often too prescriptive"
- **Measurement:** Qualitative only. In Anthropic's testing, an instruction to check progress claims against tool results "nearly eliminated" made-up status reports. No numbers.

**7. Skill authoring best practices** (Claude Platform docs, undated)
https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices
- **What it says:** Assume Claude is already very smart and add only what it does not know. Keep SKILL.md under 500 lines. Test with every model you plan to use, because a skill's value depends on the model underneath.
  - Build evaluations first. Run the model with no skill, record the specific failures, build three scenarios, measure a baseline, then write the minimum instructions needed to pass.
  - Watch for bundled content Claude never opens, because it may be unnecessary.
- **Quote:** "Create evaluations BEFORE writing extensive documentation."
- **Measurement:** None. It notes there is no built-in way to run skill evaluations.

**8. Equipping agents for the real world with Agent Skills** (Anthropic engineering, 2025-10-16)
https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- **What it says:** Begin by running the agent on representative tasks and finding gaps, rather than writing skills in advance. Iterate. Install skills only from trusted sources and audit less trusted ones, including their scripts and any network calls.
- **Quote:** "Start with evaluation"
- **Measurement:** None.

**9. Best practices for Claude Code** (code.claude.com docs, undated)
https://code.claude.com/docs/en/best-practices
- **What it says:**
  - Keep CLAUDE.md short. For each line, ask whether removing it would cause mistakes, and cut it if not.
  - Prune regularly and test changes by watching whether behavior actually shifts. If Claude already does something right without an instruction, delete it or turn it into a hook.
  - Use hooks for things that must happen every time, because instructions are advisory.
  - Put knowledge that is needed only sometimes into skills, not CLAUDE.md.
  - Strongest emphasis: give Claude a check it can run (tests, a build, a screenshot), or add an adversarial review subagent.
- **Quote:** "Ruthlessly prune."
- **Measurement:** None.

**10. Skills in Claude Code** (code.claude.com docs, undated)
https://code.claude.com/docs/en/skills
- **What it says:**
  - The list of skill names and descriptions has a budget of 1% of the context window. When it overflows, descriptions are dropped.
  - Skills can live at personal or project level.
  - `/skill-doctor` shows each skill's context cost, how often it is used, and which skills were never used, to find candidates for removal.
  - The skill-creator plugin runs comparisons with and without a skill, plus token and time overhead.
- **Quote:** "Keep SKILL.md under 500 lines."
- **Measurement:** None reported. The page points to tooling for measuring.

## OpenAI and independent sources

**11. OpenAI, Harness engineering: leveraging Codex in an agent-first world** (Ryan Lopopolo, 2026-02-11)
https://openai.com/index/harness-engineering/ (returned HTTP 403; the summary comes from https://businessdatasolutions.github.io/ai-wiki/sources/2026-02-11-lopopolo-codex-harness-engineering)
- **What it says:** One large AGENTS.md failed for four reasons: it crowded out the task, everything was marked important, rules went stale, and it was hard to check mechanically.
  - They switched to a top-level file of about 100 lines that acts as a table of contents pointing into a docs folder.
  - A "doc-gardening" agent opens pull requests to fix stale docs.
  - Rules are enforced by custom linters rather than prose.
- **Quote, via the secondary summary:** "a graveyard of stale rules"
- **Measurement:** Anecdotal, not controlled. About 1M lines and 1,500 PRs with 3 to 7 engineers. Before automating cleanup, the team spent 20% of each week cleaning up generated code.

**12. Gloaguen et al., Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?** (ETH Zurich and others, arXiv, 2026-02-12)
https://arxiv.org/abs/2602.11988
- **What it says:** Context files did not generally improve task success and raised inference cost by over 20% on average. This held across models, agents, and both LLM-written and developer-written files.
  - Agents follow the instructions well, but repository overviews do not help.
  - Context files are useful for non-standard practices. Any change meant to improve performance should be evaluated rigorously first.
- **Quote:** "context files are useful for specifying non-standard coding practices"
- **Measurement:** Yes, controlled. This is the strongest evidence against adding more always-loaded context.

**13. SkillsBench** (arXiv, v1 2026-02-13, v4 2026-06-14)
https://arxiv.org/abs/2602.12670 and https://arxiv.org/abs/2602.12670v1
- **What it says:** Uses paired tests with and without skills, scored by deterministic verifiers.
  - Curated skills help on average. v4: 33.9% to 50.5% pass rate (+16.6 pp) across 18 configurations. v1: +16.2 pp.
  - The effect varies widely. In v1 it ranged from +4.5 pp in software engineering to +51.9 pp in healthcare, and 16 of 84 tasks got worse.
  - Focused skills with 2 to 3 modules beat large exhaustive bundles.
  - v1 found that skills the model wrote for itself gave no benefit on average. The v4 abstract does not repeat that test.
- **Quote, v1:** "Self-generated Skills provide no benefit on average"
- **Measurement:** Yes, controlled. Software engineering, closest to this user's work, showed the smallest gain.

## How the sources compare with the Reddit claim

| Reddit point | Verdict | Evidence |
| --- | --- | --- |
| Delete old skills | Partly agrees on the goal, disagrees on the method | Anthropic says review skills and harness parts written for older models and remove what no longer helps (sources 3, 5, 6, 9). But source 3 reports that a radical cut failed and that removing one part at a time with a check worked. Source 6 makes removal depend on default performance being better. None says delete everything and start over. |
| Re-add only for things that consistently go wrong | Agrees | Run without the skill, record specific failures, write the minimum to fix them (sources 7, 8). Keep a CLAUDE.md line only if removing it causes mistakes (9). Context files earn their place for non-standard practices (12). |
| Keep testing, security and verification skills | Agrees on verification, mixed on the form, little support for security | Verification is the most consistent theme (sources 2, 3, 6, 9). But Anthropic often puts it in runnable checks, Stop hooks, `/goal` and fresh-context verifier subagents, not skills (9). Source 3 keeps the evaluator only when the task is beyond the model's reliable solo range. On security, Anthropic says to audit untrusted skills (8). I found no source saying to keep security skills as a category. |
| Write skills per project | Mostly agrees, with a caveat | Project skills and checked-in CLAUDE.md are the documented pattern (9, 10). Context files help most for project-specific, non-standard practices (12). Caveat: in SkillsBench v1, skills the model wrote for itself gave no benefit (13). So project skills should come from observed failures and human curation, not auto-generation. |
| Use as few as possible | Agrees on leanness, disagrees with "none" | Leanness is supported by the 1% budget and `/skill-doctor` (10), focused skills beating bundles (13), extra context costing 20%+ with no gain (12), and OpenAI's ~100-line map (11). But curated skills raised pass rates by about 16 pp on average (13). Source 3 says new capability brings new scaffolding needs. The consensus is "as few as earn their place by measurement", not a minimal count for its own sake. |

**Measurement summary:** Only the two arXiv papers (12, 13) report controlled measurements. Anthropic's harness post (3) reports run costs and times but no controlled comparison. OpenAI (11) gives production anecdotes. All the other Anthropic guidance is practice advice without numbers.