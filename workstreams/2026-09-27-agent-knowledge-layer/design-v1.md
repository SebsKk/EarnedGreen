# Design: agent knowledge layer and MCP server v2

Status: draft for independent review (phase 1). Inputs: `artifacts/inventory-G1..G4.json` (670 items, every quote verified), `artifacts/research-brief.md` (spot-checked), `Knowledge/data/concerns.json` (28 concerns; every one of the 131 proposed tags maps to exactly one).

## 1. The target moment (acceptance)
Mid-plan in Claude Code or Codex, the owner says "check this with Earned Green" (or runs the `earned-green` skill). The agent sends the task and current plan to the MCP server and gets back, in under ~2,000 tokens, the cards that apply: rules and measured findings with how to apply and check each, the dead ends to avoid, and the plan's concerns that no card covers. The agent revises the plan and reports which cards it applied, which it rejected and why. If the server is unavailable, the agent reads `Knowledge/INDEX.md` and gets the same content.

## 2. Layout (new; nothing existing moves)
```
Knowledge/
  README.md            hand-written: what this is, how to use it in 3 steps (read by agents first)
  INDEX.md             generated: concern table, then one line per card grouped by concern
  CONCERNS.md          generated from data/concerns.json
  ISSUES.md            generated from data/issues.json: known contradictions and stale spots in the sources
  cards/<id>.md        generated: one readable card per data/cards/<id>.json
  index.json           generated: all card metadata, the vocabulary, source fingerprints, build info
  data/
    cards/<id>.json    SOURCE OF TRUTH for each card (authored, validated)
    concerns.json      controlled vocabulary (authored)
    issues.json        source inconsistencies for the owner (authored)
    exclusions.json    inventory items deliberately not carded, with a reason (authored)
```
Rationale: authored data is JSON (stdlib-parseable, strictly validated); everything an agent reads is generated Markdown, so rendering is uniform and cannot drift from the data.

## 3. Card schema (`data/cards/<id>.json`)
| Field | Rule |
|---|---|
| `id` | kebab-case, type prefix (`rule-`, `finding-`, `deadend-`, `lesson-`, `procedure-`, `tool-`, `definition-`); equals file name |
| `type` | rule, finding, dead-end, lesson, procedure, tool, definition |
| `title` | 80 characters or fewer, plain |
| `summary` | one sentence an agent can act on, 300 characters or fewer, self-contained (no "0.0 vs 0.25" without saying which is which) |
| `status` | `stable` (promoted rule or mechanism), `measured` (finding/lesson with evidence), `retracted` (claim the repo withdrew), `candidate` (referenced by Stable but self-declared candidate, e.g. `Runtime/adaptive-modes.json`) |
| `evidence` | `{strength, detail}`; strength: stable-rule, measured-positive, measured-null, retracted, mechanism, operational-lesson, external; detail keeps numbers, n, family, release and every hedge |
| `applies_when` | one line |
| `concerns` | 1-4 ids from `concerns.json` |
| `phases` | subset of orient, plan, implement, verify, report, handoff, configure, research |
| `do` | 1-5 bullets: what to do (for findings/dead ends: how to use or avoid it) |
| `check` | 0-3 bullets: how to verify it was applied, mechanical where possible |
| `limits` | 0-3 bullets: scope and hedges |
| `claims` | 1+ `{text, source:{path, locator, quote}}`; each quote verbatim in its source |
| `related`, `superseded_by` | ids that must resolve |
| `covers` | inventory item ids this card covers (coverage accounting) |
| `tool` | tool cards only: `{mcp_tool, cli, read_only, platform}` |

Evidence strengths (revised after the fidelity audit): `stable-rule`, `mechanism`, `measured-positive` (a stated comparison with n and replication status), `measured-null`, `inconclusive` (single trial, untestable, or "suggestive, not a verdict"), `retracted`, `operational-lesson`, `external`.

Authoring rules (from the independent fidelity audit, `artifacts/fidelity-audit.json`: on a 90-item sample, 84 faithful, 68 self-contained, 77 correctly labelled, 10 narrowed/contradicted/retracted by later text):
1. Self-contained: name both arms of every comparison, name benchmark families by their manifest name (e.g. `vextrum-era-v3-gen4`), never "family 2", "that day", "the decisive claim".
2. Retraction pass: check every card against the manifest `notes` (0.6.0 honest map) and every later delta; claims from 0.4.0/0.5.0-era guides are current only if nothing later narrows or retracts them.
3. Calibrated labels: n=1, untestable or "suggestive" results are `inconclusive`; candidate-only material is `candidate`, never `stable`.
4. Conflicts are never resolved silently: the card follows the authoritative source and the disagreement goes to `issues.json`.
5. Each authored batch passes an independent audit (faithful, self-contained, label, superseded) before it is accepted.

Authoritative source order when sources disagree: `Runtime/stable/manifest.json` and `Core/` over `Setup/` and root guides. Disagreements go to `issues.json`, never silently resolved.

Granularity: one card is one piece of guidance an agent applies as a unit. Atomic inventory items that belong together (e.g. the sub-obligations of "verify final state") become claims of one card. Expected 150-250 cards.

## 4. Build and checks (`python -m awbp knowledge build|check`, stdlib only)
`build` renders every generated file from `data/` and records, per source file, its SHA-256. `check` fails (exit 1) on:
1. schema violations, unknown fields, id/file-name mismatch, duplicate ids;
2. any claim quote not found verbatim in its source (same matching as the phase-0 gate), or a missing source file;
3. unknown concern or phase, unresolved `related`/`superseded_by`;
4. generated files that differ from a fresh render (hand-edits or a skipped build);
5. U+FFFD or other mojibake in authored text; summary/title length limits.
It warns (exit 0, listed) when a source file's hash changed since the build while its quotes still match: those cards need a human or agent re-read. The coverage accounting (every inventory item in exactly one `covers` or in `exclusions.json`) is a phase-2 gate run from the workstream, not a permanent check, because the inventory is a one-time artifact.

## 5. Retrieval (deterministic, explainable)
The calling agent does the semantic step: it reads the 28-concern list (short) and picks the concerns its task has. The server ranks cards by:
- 3 points per explicitly requested concern the card carries;
- 2 points per concern whose `signals` appear in the task/plan text;
- 1 point per distinct content word shared with the card's title, summary and applies_when (stop-words removed), capped at 3;
- +1 if a requested phase matches.
Ties break by status (stable, measured, then others) then id. Results always name the reasons ("matched concern nondeterministic-output via 'monte carlo'"). Dead ends are returned in their own list so they are never crowded out. Retracted cards are returned only with `include_retracted`.

## 6. MCP server v2 (`awbp/mcp_server.py`)
Protocol: answers the legacy `initialize` handshake (versions 2024-11-05, 2025-03-26, 2025-06-18, 2025-11-25: echo when supported, otherwise reply with the newest) because both clients use it for stdio today; also implements 2026-07-28 (`server/discover`, per-request `_meta` version, `resultType`, error -32022 with the supported list). Every tool: `readOnlyHint: true`, `destructiveHint: false`, `openWorldHint: false`, an `outputSchema`, `structuredContent` plus the same JSON as text. Server version read from the stable manifest at start-up, never hard-coded. Content read live from disk on every call.

Tools:
| Tool | Purpose |
|---|---|
| `status` | release, card count, index build time, freshness result |
| `list_concerns` | the 28 concerns with problem statement and signals |
| `find_guidance(task, concerns?, phase?, limit=8, detail=concise)` | ranked cards + dead ends + reasons |
| `check_plan(plan, task?, concerns?)` | the applicable cards, and for each whether the plan text shows its `check` being addressed (heuristic, labelled as such); concerns detected in the plan that no card covers |
| `get_card(id, detail=full)` | one card |
| `list_cards(type?, concern?, status?)` | ids and titles |
| existing and audited read-only capabilities | per `artifacts/exposure-audit.json`, each wrapped so only its provably read-only mode is reachable |

Robustness and security (fixes for reproduced defects): a malformed line or JSON-RPC batch returns an error instead of crashing; errors carry a short actionable message, never a traceback or absolute server path; every path argument is resolved and must stay inside its target root (no `..`, absolute escapes or symlink escapes); outputs are capped well under Claude Code's 10k-token warning.

Resources: `earnedgreen://index`, `earnedgreen://concerns`, `earnedgreen://card/{id}`.

Launch: `python <repo>/awbp/awbp.py mcp` (works from any directory, verified in phase 0). Registration at user scope: Claude Code (`claude mcp add --scope user --transport stdio earned-green -- python <repo>\awbp\awbp.py mcp`) and Codex (`[mcp_servers.earned-green]` in the config it actually uses, Windows and/or WSL, with a Linux path under WSL).

## 7. The entry point: an `earned-green` skill
One `SKILL.md` installed to `~/.claude/skills/earned-green/` and `~/.agents/skills/earned-green/` (plus the WSL home if Codex runs there). It tells the agent: summarise the task and current plan; call `list_concerns` and pick the ones that apply; call `check_plan`; open cards with `get_card` only when needed; revise the plan; report applied, rejected (with reason) and uncovered items. Fallback when the server is absent: read `Knowledge/README.md` then `INDEX.md`.

## 8. Verification plan
- Unit and conformance tests (stdlib, run directly like the existing suites): card schema and check rules (each proven red on a planted defect), ranking determinism, every MCP method in both protocol eras, malformed input, path escape attempts, error redaction, output caps, annotations present on every tool, parity test (every capability in the exposure audit is either exposed with a test or listed as excluded).
- Real-client smoke: the registered server is listed and a tool call succeeds from a real Claude Code session and a real Codex session.
- Phase 4 fresh-agent test (targets written before running): 16 tasks (8 inside the research's domains, 8 outside, including a simulation task). For each, the cards that must be surfaced are listed in advance. Pass: at least 80% of must-surface cards appear in the top 8 for every task class, with no retracted card presented as current; and fresh agents planning with the skill apply at least 70% of them versus a no-consult baseline. Misses are fixed and re-run under a new version of the test, never by editing the old one.

## 9. Worked example: a simulation task (no simulation research exists)
Task: "Our Monte Carlo traffic simulation gives different congestion numbers between runs; fix the drift before the model review." The agent picks `nondeterministic-output`, `no-ground-truth`, `regression-risk`, `false-completion`. Expected cards (from the inventory): run a capture twice and treat instability as a finding before trusting any check (`oracle_cli guards`); pin the current envelope before changing code so regressions are visible; a calibration gate (known-good and known-hollow outputs must separate before any grading); diff-derived predicates when a past fix exists in git history; dead ends: agent-authored checks measured zero lift, model self-review is not certifying; rule: verify final state and record what ran and what it proved. None of these mention simulations; all apply.
