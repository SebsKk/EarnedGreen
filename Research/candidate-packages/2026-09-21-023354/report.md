# Model Catalog Refresh -- 2026-09-21

Candidate run `2026-09-21-023354`. Status: **awaiting-eval**. This is not stable guidance; nothing in this candidate has been applied to `Models/providers.json` or any other repository path outside this candidate directory.

## Scope

Re-verify every selector already present in the live `Models/providers.json` (Anthropic Claude Code: `haiku`/`sonnet`/`opus`/`fable` aliases; OpenAI Codex: `current-fast`/`current-balanced`/`current-frontier-coding`/`current-frontier-creative` capability selectors) against current official sources, six weeks after the live catalog expired (`expires_at: 2026-08-06T14:00:00+02:00`). Triggered by `tools/model-refresh-plan.ps1` reporting `due=true` and `tools/preflight.ps1 -Mode core` emitting `[WARN] model-catalog: profiles=8 providers=2 expires=2026-08-06T14:00:00+02:00 recommendation_only=True`.

## Method

1. Read `tools/model-refresh-plan.ps1` (13 lines) and ran it to get the exact `due`/`official_sources`/`required_checks` output, reproduced verbatim in `model-refresh-plan.json`.
2. Read `Research/engine/research-brief.md` (the candidate-only runbook) and used the 2026-07-30 candidate package (`Research/candidate-packages/2026-07-30-weekly-research/`) as the structural and rigor template for `claims.json`, `rejected-claims.json`, `models-providers.patch.json`, and this report.
3. Initialized this candidate with `Research/engine/new-candidate.ps1 -Topics @("model-catalog-refresh")`, which seeded `run-manifest.json`, `source-registry-snapshot.json`, and empty stubs for the rest.
4. For every alias/selector, fetched the live official docs directly (not from memory or the July snapshot) and cross-checked ambiguous or high-impact facts with a second, independently-worded fetch or an independent tier-2/3 source before accepting.
5. Logged one claim-ledger entry per atomic fact in `claims.json`, each carrying its own verdict/confidence/reason (the same single-pass ledger schema the 2026-07-30 candidate used, where the claim author's re-fetch doubles as the recorded verification evidence). Two claims that could not be directly supported by a primary source were moved to `rejected-claims.json` instead of being carried forward unlabeled.
6. Diffed the resulting facts against the live `Models/providers.json` and wrote the full proposed replacement into `models-providers.patch.json` (`candidate_only: true`, not applied).
7. Found and patched a real gap in `Research/sources/registry.json`: it had zero entries for `platform.claude.com`, despite two of the three `anthropic-claude-code` `official_sources` living there. `source-registry.patch.json` proposes 7 adds and 2 URL fixes.

## Claim coverage

- 26 atomic claims examined this cycle, all in bucket `model-catalog-refresh`.
- **24 accepted** (`claims.json`), all verdict `confirmed`; 22 of the 24 are `version_sensitive`.
- **2 rejected** (`rejected-claims.json`): one inference not supported by its own cited source on direct re-check, one citation blocked by an HTTP 403 (the underlying fact is independently confirmed elsewhere, only that specific citation is withheld).
- Every version-sensitive claim carries at least one tier-1 (official docs/changelog) source; three high-impact claims (GPT-6 Astra's existence, its exact reasoning-effort list, and the Fable-alias change) were each checked with two separate fetches before being marked `confirmed`.

## What actually changed since 2026-07-30

**Anthropic:**

- **Claude Fable 5.1 and Claude Mythos 5.1 shipped** (announced 2026-09-02, system card dated 2026-09-01). Claude Code's `fable` alias now resolves to **Fable 5.1 by default**, gated to **Claude Code >= v2.1.257** (was Fable 5, gated to v2.1.170). Inside Claude apps gateway sessions, `fable`/`best` still resolve to Fable 5. Overridable via `ANTHROPIC_DEFAULT_FABLE_MODEL`.
- The `best` alias's definition was generalized: it now tracks whatever `fable` currently resolves to (rather than naming Fable 5 directly), so it inherits Fable's own version drift going forward.
- Fable 5.1 and Mythos 5.1 are designated **Covered Models** requiring 30-day data retention; neither is ZDR-eligible, same restriction that already applied to Fable 5/Mythos 5.
- `claude-opus-5`, `claude-sonnet-5`, `claude-haiku-4-5`, and the `default` model per account type are **all unchanged**, re-confirmed against the live `code.claude.com/docs/en/model-config` page field-for-field. **No "Opus 6" or "Sonnet 6" exists as of today** -- the newest Claude models are Fable 5.1/Mythos 5.1, with Fable 5, Mythos 5, Opus 4.8/4.7/4.6/4.5, and Sonnet 4.6/4.5 all now explicitly listed as legacy (still available, not current).
- The API `effort` parameter enum is unchanged: `low|medium|high|xhigh|max`, `high` default, `adaptive` still explicitly not a valid effort value. Fable 5.1/Mythos 5.1 simply joined the existing `xhigh`/`max` eligibility lists. A new beta (`mid-conversation-output-config-2026-07-01`) lets Fable 5.1, Mythos 5.1, and Opus 5 change effort mid-conversation without invalidating the prompt cache.
- Claude Code CLI is now **v2.1.278** (2026-09-19), up from the v2.1.220 pin the July candidate recorded. All of the catalog's existing version gates (v2.1.154/.170/.197/.203/.207/.219) remain valid -- v2.1.257 is the only new one, for Fable 5.1.

**OpenAI/Codex:**

- **OpenAI released GPT-6 Astra** (`gpt-6-astra`), announced 2026-09-03/04: 1.05M context window, 128K max output tokens, $10/input MTok and $50/output MTok, knowledge cutoff Apr 30 2026, reasoning effort levels `low, medium, high, xhigh, max` (notably no `none`/`minimal`, no `ultra` -- unlike some GPT-5.6-family listings). It requires **Codex CLI >= 0.154.0** (2026-09-09) to appear in the model picker and Amazon Bedrock catalogs. It sits above `gpt-5.6-sol` as the new top-of-lineup model but does **not** replace it: `gpt-5.6-sol`/`terra`/`luna` remain listed as current on the official API models page.
- `current-frontier-coding`'s `resolution_note` is updated to record GPT-6 Astra as the current best-guess frontier backing model, without hardcoding `gpt-6-astra` as an authoritative id -- preserving the catalog's deliberate asymmetry (Anthropic aliases are directly named because Anthropic documents them as stable; OpenAI model ids stay non-authoritative behind capability selectors).
- **GPT-5.3-Codex-Spark is now fully deprecated** (2026-09-14) -- in July it was still a live, Pro-only research preview.
- **GPT-5.5 retires 2026-10-14**; **GPT-5.4 and GPT-5.4-mini already retired 2026-08-31** (new information; neither model was in the July catalog's tracked lineup, and neither is named by any current selector).
- `gpt-5.2` and `gpt-5.3-codex` remain deprecated under ChatGPT sign-in (unchanged).
- Codex CLI is now **v0.155.1** (2026-09-18), up from v0.146.0. Intervening notable releases: v0.154.0 (GPT-6-Astra availability), v0.155.0 (experimental `/voice` conversations).
- Codex `config.toml`'s `model_reasoning_effort` enum is **unchanged**: `minimal | low | medium | high | xhigh`. `model_verbosity` (`low|medium|high`) and `plan_mode_reasoning_effort` (`none|minimal|low|medium|high|xhigh`) are also unchanged.
- `current-fast` (gpt-5.6-luna), `current-balanced` (gpt-5.6-terra), and `current-frontier-creative` (still aliased to `current-frontier-coding`, still `distinctness: unverified`) are all re-confirmed unchanged.

## Claims rejected, and why

1. **Config.toml did not gain `max`/`ultra` reasoning-effort values.** A 2026-09-10 Codex CLI changelog line reads "Add max and ultra reasoning-effort values," but it is attributed to the Codex CLI *Python SDK*, a separate surface from the CLI's own `config.toml`. A direct, targeted re-fetch of `learn.chatgpt.com/docs/config-file/config-reference` (the source this catalog cites for that exact enum) still shows only five values with no `max`/`ultra`. Per this repo's research brief, a version-sensitive claim needs a source that *directly* supports the statement; here the one source that would directly support it contradicts it. Rejected rather than silently carried forward.
2. **`openai.com/index/gpt-6-astra/` could not be cited directly.** The fetch returned HTTP 403 in this session. This is a source-access failure, not a refutation of GPT-6 Astra's existence -- the model's id, specs, and CLI gate are independently confirmed via `developers.openai.com/api/docs/models` and `learn.chatgpt.com/docs/changelog` (both tier 1). Only the specific citation to the blocked URL is withheld; re-attempt at promotion.

## Source-registry findings

`Research/sources/registry.json` had **zero entries** under the `platform.claude.com` host, despite two of the three `official_sources` the live catalog cites for `anthropic-claude-code` (models overview, effort docs) living there, plus a third page (`manage-claude/api-and-data-retention`) needed this cycle. `source-registry.patch.json` proposes:

- **7 adds**: `platform.claude.com/docs/en/about-claude/models/overview`, `platform.claude.com/docs/en/build-with-claude/effort`, `code.claude.com/docs/en/model-config`, `platform.claude.com/docs/en/manage-claude/api-and-data-retention`, `developers.openai.com/api/docs/models`, `learn.chatgpt.com/docs/models`, `learn.chatgpt.com/docs/config-file/config-reference`.
- **2 updates**: `openai-codex-changelog`'s URL still points at the pre-redirect `developers.openai.com/codex/changelog` (308-redirects to `learn.chatgpt.com/docs/changelog`, first found by the July candidate, re-confirmed live this cycle); `anthropic-claude-code-changelog`'s URL points at the GitHub raw `CHANGELOG.md`, which this session's WebFetch truncated before reaching older entries -- the hosted `code.claude.com/docs/en/changelog` page worked directly and is proposed as the new primary URL.
- **0 retires.**

## Eval / ablation plan

See `eval-plan.json`. Six cases, five blocking: `EV-MODEL` (re-verify every claim against its official source again at promotion, since these are live pages that can drift between 2026-09-21 and promotion), `EV-GATE-CLEAR` (confirm `tools/preflight.ps1 -Mode core`'s model-catalog WARN clears after promotion), `EV-REJ` (neither rejected inference reaches the promoted catalog), `EV-SRC` (the source-registry patch applies and both stale URLs resolve directly), and `EV-VS` (sample re-verification of 8 of the 22 version-sensitive claims). `EV-RPT` (source/PDF integrity) is non-blocking.

## Expected impact and risks

Impact: clears a six-week-stale model catalog and its `preflight` WARN; surfaces one real definitional change (`fable`'s new default target and CLI gate) that would silently mis-describe availability if left un-refreshed; documents a brand-new frontier model on the OpenAI side without violating this catalog's non-authoritative-OpenAI-id policy; and closes a real gap in the source registry that made two of the catalog's own three Anthropic official_sources untracked.

Risks: (1) both `code.claude.com/docs/en/model-config` and `learn.chatgpt.com/docs/models` are live, continuously-updated pages -- by the time this candidate is promoted, facts may have moved again, which is exactly why `EV-MODEL` mandates a full re-check rather than a straight copy. (2) The `gpt-5.4`/`gpt-5.4-mini` retirement dates (claim -19) were captured in a single broad-scope fetch with medium confidence rather than a targeted double-check; treat as provisional until re-verified. (3) `openai.com/index/gpt-6-astra/` remains unreachable from this environment; if it stays blocked at promotion, keep citing the tier-1 API-docs and changelog sources instead rather than skipping the fact.

## Rollback

No live files were touched. If any part of this candidate were mistakenly copied into `Models/providers.json` or `Research/sources/registry.json`, restore each from the prior git-tracked version (or, absent version control commits at hand, from the 2026-07-30 candidate's own `models-providers.patch.json` for the catalog, since it was itself sourced from the last live catalog state before this run).

## Promotion (a separate, later, human-approved step)

Promotion is **not** part of this run. To promote:

1. Re-verify every claim in `claims.json` against its cited official source again (they may have drifted since 2026-09-21) -- `EV-MODEL`.
2. If all checks hold, copy the `proposed_catalog` object from `models-providers.patch.json` verbatim over `Models/providers.json` (replacing its full contents), setting `generated_at` to the actual promotion timestamp and `expires_at` to 7 days later per `refresh_days: 7`.
3. Apply `source-registry.patch.json`'s adds/updates to `Research/sources/registry.json`.
4. Run `powershell -ExecutionPolicy Bypass -File tools/preflight.ps1 -Mode core` and confirm the `model-catalog` check no longer WARNs on an expired catalog (`EV-GATE-CLEAR`).
5. Record the promotion (who, when, which claims were re-verified vs. amended) in the workstream / changelog per this repo's own doctrine of PASS/FAIL/BLOCKED evidence.

No git commit or push was performed as part of this candidate.

## Sources

- [Claude Code model configuration](https://code.claude.com/docs/en/model-config) -- tier 1, accessed 2026-09-21
- [Claude models overview](https://platform.claude.com/docs/en/about-claude/models/overview) -- tier 1, accessed 2026-09-21
- [Claude effort parameter](https://platform.claude.com/docs/en/build-with-claude/effort) -- tier 1, accessed 2026-09-21
- [API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) -- tier 1, accessed 2026-09-21
- [Claude Code changelog](https://code.claude.com/docs/en/changelog) -- tier 1, accessed 2026-09-21
- [Introducing Claude Fable 5.1 and Claude Mythos 5.1](https://www.anthropic.com/claude-fable-and-mythos-5-1) -- tier 1, accessed 2026-09-21
- [Anthropic's Claude Fable 5.1 and Mythos 5.1 arrive with a 75% cost reduction for Fable cache reads](https://venturebeat.com/technology/anthropics-claude-fable-5-1-and-mythos-5-1-arrive-with-a-75-cost-reduction-for-fable-cache-reads) -- tier 3, accessed 2026-09-21
- [OpenAI API models](https://developers.openai.com/api/docs/models) -- tier 1, accessed 2026-09-21
- [Codex/ChatGPT models](https://learn.chatgpt.com/docs/models) -- tier 1, accessed 2026-09-21
- [Codex/ChatGPT changelog](https://learn.chatgpt.com/docs/changelog) -- tier 1, accessed 2026-09-21
- [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference) -- tier 1, accessed 2026-09-21
- [GPT-6 Astra announcement thread (OpenAI staff-run community forum)](https://community.openai.com/t/introducing-gpt-6-astra-the-most-intelligent-and-aligned-model-in-the-world/1394703) -- tier 3, accessed 2026-09-21
- [OpenAI announces rollout of GPT-6 Astra model (CNBC)](https://www.cnbc.com/2026/09/03/open-ai-astra-gpt-6-cyber.html) -- tier 3, accessed 2026-09-21
- [OpenAI unveils GPT-6 Astra amid rising scrutiny and safety concerns (Al Jazeera)](https://www.aljazeera.com/economy/2026/9/4/openai-unveils-gpt-6-astra-amid-rising-scrutiny-and-safety) -- tier 3, accessed 2026-09-21
- [GPT-6 Astra: A new generation of intelligence (OpenAI) -- BLOCKED (HTTP 403) this session, cited for provenance only, not used as evidence](https://openai.com/index/gpt-6-astra/) -- tier 1, access attempted 2026-09-21

### Repository sources (candidate-only runbook and templates)

- `tools/model-refresh-plan.ps1` -- run directly, output reproduced in `model-refresh-plan.json`
- `tools/preflight.ps1` -- run directly (`-Mode core`) to confirm the live WARN
- `Research/engine/research-brief.md` -- candidate-only runbook followed for this run
- `Research/engine/new-candidate.ps1` -- run directly to initialize this candidate
- `Research/candidate-packages/2026-07-30-weekly-research/` -- structural and rigor template
- `Models/providers.json` -- live catalog diffed against
- `Research/sources/registry.json` -- durable source registry diffed against
