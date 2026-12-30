# Proposed Changes -- candidate 2026-09-20-154105

> Candidate only. Nothing here is applied. No edit to `Runtime/stable/`, `Core/`, `Claude/BOOTSTRAP.md`, `Codex/BOOTSTRAP.md`, global pointers, or the live source registry has been made by this run.

## Summary

This run's scope was narrow and single-topic: do generic, listicle-style "prompt engineering habits" transfer to multi-turn, tool-using agentic coding harnesses (Claude Code / Codex), or do they need modification or drop out entirely? It is **not** the overdue full ~60-source registry refresh (last full check 2026-07-12); that backlog is untouched and still owed.

The evidence supports two kinds of change, both modest:

## 1. A documentation cross-reference worth adding (low confidence this is *necessary*, but cheap and directly grounded)

**Where:** `Setup/` or wherever this repo documents CLAUDE.md/AGENTS.md authoring guidance for its own maintainers (not located as a dedicated file in this run's search of the repo root -- if one does not exist, this is a "nothing to change" finding, not a gap this run should invent a fix for).

**What:** If/when this repo writes or updates guidance about instruction files (CLAUDE.md, AGENTS.md, skills), it should state the specific, now doubly-grounded rule found this run:
- A short, non-obvious-rules-only instruction file measurably outperforms a long one on cost (agents-md-study, arXiv 2602.11988: >20% average cost increase with no general success improvement) **and** is independently named by both Claude Code's own docs ("Bloated CLAUDE.md files cause Claude to ignore your actual instructions!") and OpenAI's own Codex docs ("A short, accurate AGENTS.md is more useful than a long file full of vague rules") as an instruction-following failure mode, not merely a cost one.
- This is convergent evidence from three independent measurement methods (an academic benchmark, and two competing vendors' own product guidance) on the same rule, which is worth stating plainly if this repo ever writes its own instruction-file style guide.

**Why not stronger:** This repo's own `Core/` and `Claude/BOOTSTRAP.md` were not read in depth by this candidate (out of scope: "load task-specific detail through the Router; do not load the long operating contract by default" per `CLAUDE.md`), so this candidate cannot confirm whether such guidance already exists or already says this. **Proposed action: a human check whether `Core/` or the platform bootstraps already state this rule; if not, add one paragraph citing the three sources above. Do not apply without that check** -- this candidate did not do it.

## 2. A verification-loop framing worth considering for the Router/Core's own prompting guidance, if any exists

**What this run found:** Every major classic "prompt engineering habit" this run checked against current Claude Code / Codex vendor docs (`prompt-habits-agentic-transfer-09` through `-17`) was reframed by the vendors themselves around one idea -- give the agent an externally checkable pass/fail signal (tests, build, screenshot diff, or the `Done when` prompt element) and let it iterate against that signal in a loop -- rather than around wording tricks for a single message. This is the same idea this repo's own Stable manifest (`Runtime/stable/manifest.json`, notes field) already promotes as its three earned regimes (regression protection via before/after diffing, diff-derived predicates, and named-unverified honesty for wide reworks). The two are independently arrived at (one from vendor product docs, one from this repo's own multi-month measurement programme) and agree.

**Proposed action, if the repo maintains any general-purpose prompting/instruction-writing guidance for its own agents (not confirmed to exist by this narrow run): add one sentence noting that vendor-level "prompt engineering" advice for agentic coding should be evaluated against the same regime-based lens the repo already uses, rather than imported wholesale from one-shot-chat-oriented sources (listicles, social media, generic prompting guides). This candidate does not propose specific wording for `Core/` or any bootstrap file, because it did not read those files in full this run and does not want to propose text it cannot verify sits correctly alongside the existing content.**

## 3. Source registry changes (mechanical, see `source-registry.patch.json`)

- 14 new sources added (add-only): two new Claude Code doc pages, two new Codex doc pages, an Anthropic API docs page, an Anthropic XML-tags prompting page, an OpenAI structured-outputs page, two peer-reviewed persona-prompting papers, the "Lost in the Middle" paper, a Sourcegraph engineering blog post, two product-watchlist GitHub repos (`autoharness`, `cost-xray`), and the real (as opposed to fabricated-quote) Anthropic 2026 Agentic Coding Trends Report PDF.
- 7 existing due sources rechecked and updated (`agents-md-study`, `probe-refine-guidance`, `contextbench`, `anthropic-engineering`, `anthropic-claude-code-docs`, `openai-codex-docs`, `simon-willison`) with fresh `last_checked`/`next_check` dates and notes on what was actually reverified.
- Zero retirements.

## 4. What this run explicitly does NOT propose

- **No change to the model catalog.** This run did not touch `Models/providers.json` and found nothing model-catalog-relevant beyond the Claude extended-thinking/adaptive-thinking migration mechanics already noted as a source update, which is documentation, not a catalog fact.
- **No claim that any repo guidance is currently wrong.** This run did not find a contradiction between the repo's existing Stable doctrine and anything discovered -- if anything, the findings corroborate the existing doctrine's emphasis on mechanical verification over prose instruction. No corrective edit to `Runtime/stable/manifest.json` is proposed.
- **No resolution of the Reddit-post open question.** The specific post that triggered this run was supplied by the user as pasted text mid-run (see `report.md` Method section and `claims.json` id `reddit-lane-00`); this candidate folded its 16 items into individually-verified claims, but the fact that this session cannot independently fetch Reddit remains an open, unresolved tooling limitation, not something this candidate can fix.

## Rollback

Nothing outside `Research/candidate-packages/2026-09-20-154105/` was modified by this run. No rollback is needed; the candidate simply is not picked up until a human promotes it via `tools/promote-candidate.ps1` (not run by this candidate).
