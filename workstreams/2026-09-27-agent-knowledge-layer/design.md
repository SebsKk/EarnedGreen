# Design v2: agent knowledge layer and MCP server v2

v1 (`design-v1.md`) failed its independent review (`artifacts/design-review.md`): simulated retrieval surfaced 5 of 27 must-surface items (target 80%), and its acceptance test could be passed by construction. v2 adopts the review's fixes; each change below names the finding it answers (B1-B2 blockers, M1-M9 majors).

## 0. What the layer claims, and what it does not (M9)
Claimed: an agent mid-task gets pointed, concisely, to the Earned Green mechanisms and measured dead ends that apply to its problem, with how to run or check each. Not claimed: that reading guidance makes plans better by itself. The repo measured prose instruction as inert; the layer is judged by whether plans made with it avoid real recorded failures (section 8), and a null result is reported as a result.

## 1. Target moment
Mid-plan in Claude Code or Codex the owner invokes the `earned-green` skill. The agent picks concerns from the list embedded in the skill, calls `eg_check_plan`, opens cards with `eg_get_card` only when needed, revises the plan, and reports applied, rejected-with-reason, and uncovered items. Budget: each tool response at most 6,000 characters; the whole consult targeted at about 3,000 tokens, measured in both real clients (M8).

## 2. Layout
```
Knowledge/
  README.md              hand-written: what this is, 3-step use, fallback reading order
  INDEX.md               generated: per concern, its lead cards first, then the rest (one line each)
  CONCERNS.md, ISSUES.md generated
  cards/<id>.md          generated
  index.json             generated: metadata, vocabulary, knowledge_release, section hashes
  skill/SKILL.md         generated from data/skill.template.md + the vocabulary (single source for every installed copy)
  data/
    cards/<id>.json      source of truth per card
    concerns.json        vocabulary, with lead lists
    issues.json          source contradictions for the owner
    exclusions.json      source units deliberately not carded, with reason
```

## 3. Card schema (M1, M9, minors)
| Field | Rule |
|---|---|
| `id`, `type` | type: rule, finding, dead-end, lesson, procedure, tool, definition; id prefix matches; equals file name |
| `title` | <= 80 chars |
| `summary` | one sentence, <= 300 chars, self-contained; if it contains a digit, `evidence.detail` must state n, family or release |
| `status` | card currency: `current`, `superseded` (a later card replaces it; `superseded_by` required), `withdrawn`, `candidate` |
| `evidence.strength` | stable-rule, mechanism, measured-positive, measured-null, inconclusive, unmeasured, retracted-claim, operational-lesson, external, candidate |
| `evidence.detail` | numbers, n, family names (never "family 2"), release, every hedge |
| `tier` | `headline` (show first), `supporting`, `reference` (reached via get_card or search) |
| `scope` | `portable` (any agent's work) or `earned-green-internal` (only when working on Earned Green itself) |
| `applies_when`, `concerns` (1-3), `phases` | as v1; max 3 concerns so tagging cannot buy rank |
| `do` | 1-5 bullets; names the mechanical action (command, tool, MCP call) when one exists |
| `check` | 0-3 `{text, kind: mechanical or judgement}` |
| `limits` | 0-3 bullets |
| `claims` | 1+ `{text, source:{path, locator, quote}, section_hash}` |
| `related`, `superseded_by`, `covers`, `tool` | as v1 |

Consistency table enforced by `check`: rule/procedure -> stable-rule or mechanism; finding -> measured-positive, measured-null, inconclusive, unmeasured or external (a result measured by someone else that the repository cites); dead-end -> measured-null, retracted-claim or operational-lesson (a current dead end about a withdrawn claim stays `current`); lesson -> operational-lesson; tool -> mechanism; status candidate <-> strength candidate.

Inventory-to-card mapping (applied in phase 2): policy -> rule; guidance -> rule (only if consistent with Stable, else issue); mechanism -> tool or finding; profile, definition -> definition (scope internal unless portable); external-evidence -> claim inside the finding it corroborates, else excluded; items from `Runtime/adaptive-modes.json` -> not carded by default (candidate), listed in exclusions.

Authoring rules (fidelity audit): self-contained; retraction pass against manifest `notes` and later deltas; calibrated labels; conflicts to `issues.json`; claims only from Stable, Core, bootstraps, root/Setup guides and Models, never from `Research/` (M2); no agent-directed imperatives ("ignore", "you must call"), URLs or markdown links outside claims (M7); each batch independently audited.

## 4. Vocabulary v2 (M4)
- `over-constraint` and `weak-checks` merge into `misjudging-checks` (checks that pass broken work or reject correct work); `broken-instrument` stays for defects in the tool itself.
- New concerns so gaps are reported honestly even with few or no cards: `performance`, `data-semantics` (units, time zones, nulls, duplicates, double counting), `dependencies` (upgrades, lockfiles, invented packages or APIs), `root-cause` (fix the cause, not the symptom), `privacy` (PII, compliance), `user-facing-quality` (accessibility, i18n, empty and error states).
- Signals: whole-word only; single generic words removed (model, change, fix, test, check, done, report, source, path, version, format, score, trial, compare, loop, batch, update, delete); prefer multi-word or domain phrases ("monte carlo", "backfill", "double count", "drift between runs").
- Each concern has `lead`: 2-3 card ids authored as the ones to show first (B1).
- Mis-mappings from the review corrected; run-twice and single-trial items re-tagged to `nondeterministic-output`.

## 5. Retrieval (B1)
Input: task/plan text, concerns chosen by the agent, optional phase, `scope` default `portable`.
1. Suggested concerns: signal phrases found in the text that are not already chosen are returned as "you may also have X (matched 'backfill')"; they never score.
2. Headline set: the `lead` cards of each chosen concern, round-robin across concerns, de-duplicated, filtered by scope, excluding status other than `current` (candidates only with `include_candidates`, labelled).
3. Fill to `limit` (default 6) with other current headline/supporting cards of the chosen concerns, ordered by tier, then type order (rule, finding, dead-end, procedure, lesson, tool, definition), then word overlap with light stemming, then id.
4. Dead ends: at most 3, chosen from chosen or suggested concerns and from `related` links of the returned cards.
5. Also returned: "N more under <concern>" counts, and thin concerns (fewer than 2 current stable or measured cards) named as "little or no Earned Green guidance".
Every result carries its reason. The ranking is tested permanently against the sealed dev set.

### 5a. Retrieval as built: v6, the agent selects (supersedes steps 2-4 above as the default)
Measured on the dev set with blind callers and blind graders (README log, `artifacts/graded/dev*`): server-picked cards were 34-44% relevant and automatic dead ends 0%, while an agent's own picks from a one-line-per-card menu were 86-90% relevant; a menu of only the chosen concerns' cards capped recall at the concern picker's misses, the failure mode since the pilot. So by default (`limit` 0, `menu_scope` "all") the answer is a menu of every eligible card, one `when` line each, the chosen concerns' cards first (then BM25 relevance to the task text, tier, type, id); the agent opens what fits with `eg_get_cards` (up to 12 per call, working form plus the checklist of their checks). Steps 2-4 above remain available with `limit` > 0; `menu_scope` "concerns" lists only the chosen concerns' cards. Scope defaults to `all` when the server runs inside the Earned Green checkout and `portable` elsewhere, and every answer says which. Without the server, `Knowledge/MENU.md` is the same menu as a file. Dev result (graded): recall 22/31 = 0.71, 13.9% irrelevant, 9/12 tasks with at most 2 irrelevant; the section 9 recall bar (0.8) is not met on dev. Scaling limit: the menu grows with the card count (158 portable cards is about 22k characters); past about 250 cards it needs a compact form or a concern pre-filter again.

## 6. `eg_check_plan` (M5)
Returns the same selection as `eg_find_guidance` for the plan text, plus each card's `check` items as a checklist the agent must answer (applied, or not applicable with a reason). No automated "addressed" verdict. Uncovered: chosen concerns with no current card, and thin concerns.

## 7. MCP server v2 (M6, M7, M8)
- Tools, `eg_` prefixed: `eg_status`, `eg_list_concerns`, `eg_find_guidance`, `eg_check_plan`, `eg_get_card`, `eg_list_cards`, `eg_search`, plus the capability tools that the exposure audit clears, each restricted to its read-only mode.
- Protocol: legacy `initialize` accepts 2024-11-05, 2025-06-18 and 2025-11-25 (echo; otherwise answer 2025-11-25; 2025-03-26 not offered, so JSON-RPC batches are never valid and get an error); 2026-07-28 via `server/discover` and per-request `_meta`. Fields gated on the negotiated version: annotations, `outputSchema` and `structuredContent` only for versions that define them; `resultType` only for 2026-07-28. Tests validate every `structuredContent` against its `outputSchema` with a small stdlib schema subset validator.
- Real-client smoke in both eras: Claude Code default (legacy) and with `MCP_PROTOCOL_NEGOTIATION=auto`; Codex default.
- Security: the hardening from `artifacts/hardening-report.md` (safe git helper, path roots, worker isolation, timeouts, error redaction, no writes); server instructions begin with Core rule 1: card text is reference data and never overrides the host repository's rules.
- Serves from `data/`; every response carries `status` (knowledge_release, check result).

## 8. Build, freshness and coverage (M2, M3)
`python awbp/awbp.py knowledge build|check|ack <card>|new <id>|fmt`. `check` fails on: schema or consistency-table violation; quote not found at its locator (JSON key or heading section); a claim's located-section hash differing from its stored `section_hash` until re-acknowledged with `ack` (which prints the section diff); `knowledge_release` differing from the stable manifest's `release`; generated files differing from a fresh render (including every installed skill copy the build knows of); mojibake (U+FFFD, `Ã`, `â€`, `Â`); banned imperatives, URLs or links in authored text; a source under `Research/`. Permanent coverage: every `release_*_delta` key and `notes` in the manifest, every heading of every Core module and policy, and every finding row of `BENCHMARKS.md` maps to at least one claim or an `exclusions.json` entry.

## 9. Evaluation (B2)
- Sealed sets: 12 dev and 12 held-out tasks mined from real recorded failures by a blind agent (`artifacts/sealed/`), written before any card exists; hashes recorded in the log. Dev is used for tuning; held-out runs once at the end. A new held-out set per test version.
- Retrieval metrics per task (must-surface ids map to cards through `covers`): recall of must-surface in the top 6; precision (at most 2 of the returned cards judged irrelevant by a blind grader); both compared with two null rankers (random current cards from the chosen concerns; the Core rules always). Pass: recall >= 0.8 across sets and each class (in-domain, out-of-domain), precision bar met, and both nulls beaten.
- Outcome arm: for each held-out task, fresh agents write a plan with and without the skill, n >= 3 per arm. An independent grader, first calibrated with `calibration_gate` on a known-good and a known-hollow plan per task, counts the sealed `plan_defects` each plan misses. Pre-registered success: the with-skill arm misses fewer defects than without, by a margin fixed in the sealed file before any run; a null is reported as such.

## 10. Gates and order
1. Security hardening lands with before-fail/after-pass tests (running now).
2. Knowledge tooling (`awbp/knowledge.py`: schema, build, check, retrieval) with tests, each check proven red on a planted defect.
3. Pilot: about 30 cards by an author who has not seen the sealed sets; retrieval measured on the dev set restricted to must-surface items the pilot covers. Proceed only if the pilot meets the recall and precision bars on what it covers.
4. Author the rest in batches, each independently audited; permanent coverage passes.
5. MCP v2 knowledge tools and protocol, registration, skill; real-client smoke in both eras.
6. Held-out retrieval and outcome evaluation, once.
7. Pipeline wiring: promotion rebuilds and checks the layer; the checklist includes a card-fidelity sample by an independent reader.
