# Proposed Changes - 2026-09-21-023354

> **NOTHING HERE HAS BEEN APPLIED.** Reviewable diff plan for a candidate ending at `awaiting-eval`. No edits to `Runtime/stable/`, `Core/`, bootstraps, global pointers, sibling repos, `Research/sources/registry.json`, `Models/providers.json`, or Git history. Promotion is separate and human-approved, gated on `eval-plan.json`.

## 0. Why this run exists

`tools/model-refresh-plan.ps1` reports `due=true`: the live catalog's `expires_at` (2026-08-06T14:00:00+02:00) passed six weeks ago, and `tools/preflight.ps1 -Mode core` currently emits `[WARN] model-catalog: profiles=8 providers=2 expires=2026-08-06T14:00:00+02:00 recommendation_only=True`. This candidate re-verifies every selector in `Models/providers.json` against current official sources and proposes a fresh replacement.

## 1. Model-catalog refresh - candidate providers patch

`models-providers.patch.json` captures 24 official-doc-verified facts (`claims.json`) plus 2 explicitly rejected inferences (`rejected-claims.json`). **Do not write this into `Models/providers.json` from research** (EV-MODEL re-verifies each fact at promotion). Headline changes since 2026-07-30:

- **Anthropic released Claude Fable 5.1 and Claude Mythos 5.1** (2026-09-01/02). Claude Code's `fable` alias now resolves to **Fable 5.1 by default** (was Fable 5), gated to **Claude Code >= v2.1.257**; Claude apps gateway sessions still get Fable 5. `best` now tracks whatever `fable` resolves to, rather than naming Fable 5 directly. Fable 5.1/Mythos 5.1 are Covered Models requiring 30-day retention (not ZDR-eligible), same restriction as Fable 5/Mythos 5.
- **`opus`, `sonnet`, `haiku`, and `default` alias resolutions are UNCHANGED**, re-confirmed live against `code.claude.com/docs/en/model-config`. **No Opus 6 or Sonnet 6 exists.** The API effort enum (`low|medium|high|xhigh|max`, `high` default) is also unchanged; Fable 5.1/Mythos 5.1 simply joined the existing xhigh/max eligibility lists.
- **OpenAI released GPT-6 Astra** (`gpt-6-astra`, announced 2026-09-03/04): 1.05M context, 128K max output, $10/$50 per MTok, cutoff Apr 30 2026, reasoning effort `low/medium/high/xhigh/max`, requires **Codex CLI >= 0.154.0** for the model picker/Bedrock catalogs. It sits above `gpt-5.6-sol` as the new top-of-lineup model but does not replace it — `gpt-5.6-sol`/`terra`/`luna` remain current. `current-frontier-coding`'s `resolution_note` is updated to record this without hardcoding `gpt-6-astra` as an authoritative id, preserving this catalog's asymmetric Anthropic-named-alias vs. OpenAI-capability-selector design.
- **GPT-5.3-Codex-Spark is now fully deprecated** (was a live Pro-only research preview in July). **GPT-5.5 retires 2026-10-14; GPT-5.4/5.4-mini already retired 2026-08-31.**
- **Codex `config.toml`'s `model_reasoning_effort` enum is UNCHANGED** (`minimal|low|medium|high|xhigh`). A 2026-09-10 changelog note about the Codex CLI *Python SDK* adding `max`/`ultra` reasoning-effort values does **not** extend to this config enum on direct re-fetch of the authoritative config-reference page — rejected as a catalog change (`rejected-claims.json` #1).
- **CLI versions**: Claude Code is now **v2.1.278** (2026-09-19, up from v2.1.220); Codex CLI is now **v0.155.1** (2026-09-18, up from v0.146.0). All existing version gates in the catalog remain valid — none regressed or were superseded by a higher gate.

## 2. Source-registry gap found and patched

`Research/sources/registry.json` had **zero entries for the `platform.claude.com` host**, despite two of the three `official_sources` cited by the live catalog's `anthropic-claude-code` provider entry living there (models overview, effort docs), plus a third page needed this cycle (API and data retention, for the Fable 5.1/Mythos 5.1 Covered-Model check). `source-registry.patch.json` proposes **7 adds** (the three `platform.claude.com` pages, plus `developers.openai.com/api/docs/models`, `learn.chatgpt.com/docs/models`, and `learn.chatgpt.com/docs/config-file/config-reference` — all cited directly by `Models/providers.json` but absent from the registry) and **2 updates** (both registered changelog URLs are stale: `openai-codex-changelog` still points at the pre-redirect `developers.openai.com/codex/changelog`, and `anthropic-claude-code-changelog` points at the GitHub raw `CHANGELOG.md`, which truncated in this session before reaching older entries — the hosted `code.claude.com/docs/en/changelog` worked instead). Zero retires.

## 3. What was rejected, and why

- **`rejected-claims.json` #1**: the inference that Codex's `config.toml` `model_reasoning_effort` enum gained `max`/`ultra` values, based on a Python-SDK-specific changelog line. A direct, targeted re-fetch of the authoritative config-reference page contradicts this — it still lists exactly five values with no `max`/`ultra`. Not carried forward.
- **`rejected-claims.json` #2**: `openai.com/index/gpt-6-astra/`, OpenAI's own first-party announcement blog, returned HTTP 403 in this session and could not be cited directly. This is a source-access failure, not a refutation — the same facts (model id, spec numbers, CLI gate) are independently confirmed via `developers.openai.com/api/docs/models` and `learn.chatgpt.com/docs/changelog` (both tier 1), so nothing about GPT-6 Astra's existence is in doubt, only this specific citation is withheld pending a working fetch at promotion.

## Explicitly not proposed

- No change to `Runtime/stable/`, `Core/`, bootstraps, Router catalog, adaptive tooling, or the live model catalog.
- No provider-backed benchmark spend.
- No commit, push, or remote operation.
