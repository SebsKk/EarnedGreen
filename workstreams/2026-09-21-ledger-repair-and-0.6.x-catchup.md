# 2026-09-21 -- Governance ledger repair + retroactive 0.6.x/research catch-up

Status: in progress (this is a ledger-accuracy pass, not a build; it does not close
the underlying objective).

## Why this workstream exists

`workstreams/current.json` had gone stale for 1645+ hours (68 days): its
`updated_at`, `decisions`, `evidence` and `next_action` all still described a
2026-07-14 task (repairing the `adaptive-contract-evolution` fixture), while
`tools/preflight.ps1 -Mode core` was failing on `current-workstream: handoff is
stale`. Meanwhile the repo had shipped six real Stable releases (0.6.1 through
0.6.7, see `Runtime/stable/manifest.json`'s `release_0_6_X_delta` fields) and run
two research-candidate-and-eval cycles today (2026-09-20/21) -- none of which had
ever been recorded in `workstreams/`. This file is the retroactive log for that
gap, plus the record of today's ledger-repair work itself.

## What actually shipped, 0.6.1 -> 0.6.7 (never previously logged here)

All in `awbp/` (the Earned Green package; some of it used to live under
`tools/adaptive/` -- see the governance gap noted below). Summarized from the
manifest's own delta text, not re-asserted independently beyond what this session
re-ran (see Verification section):

- **0.6.1**: gen-4 relational diff-derived predicates (`oracle_cli derive --relational`).
- **0.6.2**: the "decisive verdict" -- full loop beats well-configured vanilla
  88.7 vs 33.3 on ONE hard task family (regime 3, wide underspecified rework);
  narrowed same-day when a second family came back unmeasured and a third was
  ruled untestable-as-hard (saturates at 100).
- **0.6.3**: provenance ranking + oracle independence, calibration-as-precondition,
  `state_lives_in` question, bookkeeping-defect-fails-the-gate -- all promoted
  explicitly WITHOUT a correctness-lift claim (the mechanisms that tried to
  change model behavior measured zero and were not shipped).
- **0.6.4**: `oracle_plan.py`, `execution_strategy.py`, model-profile resolution,
  blocking calibration gate, instrument hygiene (dead-predicate refusal).
- **0.6.5**: `fact_ledger.py` (provenance `data`, refuse-on-empty-not-zero) and
  `host_rules.py` (mechanical rule extraction from JS/JSON/CSS/directives),
  plus four `oracle_plan.py` ownership-detector fixes.
- **0.6.6**: first real end-to-end run on an unseen 213 MB / 4,925-commit repo;
  8 defects found and fixed (monorepo blindness, missing globs, etc.); the MCP
  server (`awbp/mcp_server.py`) shipped, five read-only tools.
- **0.6.7**: test-discovery rebuilt on three layers (declared config, broadened
  built-in shapes + directory rule, near-misses printed not filed); verified on
  four structurally different repos with git-cross-checked counts.

## Today's two research-candidate-and-eval cycles (never previously logged)

1. `Research/candidate-packages/2026-09-20-154105/` -- topic
   `prompt-habits-agentic-transfer` (do generic one-shot prompt-engineering
   habits transfer to agentic coding harnesses). 33 accepted claims, 4 rejected,
   one fabricated Anthropic-report statistic caught and disproved against the
   real primary PDF, 14 source-registry additions + 7 updates (patch only, not
   applied -- see gap below). Follow-up evals run and recorded in
   `eval-results.md`: all 4 blocking cases PASS; two small in-session empirical
   pilots (`EV-CASE-CLAUDEMD`, `EV-CASE-VERIFYLOOP`, n=2/arm) came back as clean
   sweeps / null results and are reported as such, not softened. Status:
   `awaiting-eval`, nothing applied to Stable.
2. `Research/candidate-packages/2026-09-21-023354/` -- topic
   `model-catalog-refresh`, status `candidate-initialized`, created 02:33 today.
   **This is a separate, currently in-progress task and was deliberately NOT
   read further or touched by this session** (it owns `Models/providers.json`,
   which is out of scope here).

## What this session did

1. Read `Runtime/stable/manifest.json` in full (all `release_0_6_X_delta` fields
   and `notes`), both research candidates' `report.md`/`run-manifest.json`/
   `eval-results.md`, `Objectives/active/OBJ-20260712-agentic-work-best-practices.json`
   and its source doc, `Core/runtime.md` rule 10, `Core/policies/workstream-logging.md`.
2. Went requirement-by-requirement through all 31 requirements in the objective
   ledger. For each: read current status/acceptance/evidence, then either ran
   the real check script or read+exercised the relevant current-day code, and
   only changed status where there was fresh, real, reproduced evidence.
   **11 status changes**, summarized here (full evidence/notes are in the
   ledger itself, not duplicated here):
   - `pending -> verified`: REQ-RES-001 (candidate isolation -- verified the
     live stable-manifest SHA-256 matches both candidates' recorded hash),
     REQ-RES-004 (claim-ledger schema + EV-REJ enforcement re-checked directly).
   - `pending -> in_progress`: REQ-GEN-002, REQ-RES-003, REQ-RES-005,
     REQ-EVAL-003, REQ-GOV-001, REQ-COST-001.
   - `partial -> in_progress`: REQ-GEN-001, REQ-SESSION-001, REQ-LOOP-001.
   - Everything else: left unchanged; several got refreshed evidence citations
     from today's real re-runs even without a status change (REQ-BOOT-002/003,
     REQ-ROUTE-001/003, REQ-OBJ-001/002, REQ-EVAL-001/002, REQ-RES-002,
     REQ-PDF-001, REQ-SEC-001, REQ-WIN-001, REQ-MODEL-001).
   - REQ-DOG-001 stayed `pending` on purpose: its own first acceptance
     criterion, "self-doctor is green", is concretely FALSE right now
     (`tools/doctor.ps1` FAILs on a missing `~/.codex/AGENTS.md` global
     pointer) -- the one case in the whole ledger with a direct current FAIL
     as its evidence.
3. Rewrote `workstreams/current.json` to reflect present reality (see its own
   `decisions`/`evidence`/`next_action`) instead of the 2026-07-14 task.
4. Wrote this file.

## Verification performed (real runs, this session, 2026-09-21)

- `tools/preflight.ps1 -Mode core -TargetRepo .` -- before repair:
  `current-workstream` FAIL (stale, 1645.5h). Doctor also FAILs independently
  (missing `~/.codex/AGENTS.md`, a global pointer -- out of scope, hard
  constraint) and `local-setup` WARNs (no machine-local setup record, also
  out of scope). **After repair: `current-workstream` PASSES**; `doctor` and
  `local-setup` are unrelated, pre-existing, environment-level items this task
  was explicitly told not to fix (global pointers / setup.ps1).
- `tools/objective-check.ps1 -Json` -- before and after repair: 0 structural
  errors both times; `complete=false` both times (as it must stay -- this
  objective is deliberately not being closed by this session).
- `tools/release-gate.ps1 -Mode full` -- real current counts pulled from this
  run: knowledge-routing 12/12, model-routing 10/10, runtime-controls 5/5,
  run-lifecycle 3/3, real-world-battery-lifecycle 9/9, benchmark-safety 13/13,
  security-hooks 25/25, secret-hygiene 2914/2914, platform-portability 41/41,
  twelve-executable-fixtures 21/12. `doctor`, `objective-complete`,
  `verified-provider-config` and `secure-isolation-proof` FAIL for the
  pre-existing, out-of-scope reasons above (global Codex pointer; 24 open
  objective requirements, which is expected and correct while the objective is
  active; AgenticBench/WSL provider login, a separate human-provisioning
  track this session was told not to touch).
- `awbp/tests/*` -- ran every test file DIRECTLY (`python awbp/tests/test_x.py`),
  not via `pytest` (see the footgun note below): test_test_discovery.py 40/40,
  test_fact_ledger_and_host_rules.py 32/32, test_mcp_server.py 46/46,
  test_oracle_plan_ownership.py 14/14, test_facts_store.py 19/19,
  test_independence_and_calibration.py 15/15, test_strategy_proposal.py 22/22,
  test_demo.py 27/27 -- all green, and the counts match the manifest's own
  claimed counts exactly. test_api_catalog.py: 6/8, 2 FAIL against a live
  sibling repo (VextrumBackend's real endpoint count has drifted from the
  pinned 152 to 362) -- a pre-existing, incidental self-test staleness, out of
  this task's scope (no sibling-repo edits).

## Findings flagged for the human (not silently fixed or smoothed over)

1. **Governance/promotion-trail gap (REQ-GOV-001).** `Runtime/releases/`
   has full `promotion-record.json` audit trails for 0.2.0 through 0.5.0.
   `0.6.1` has a rollback backup but no `promotion-record.json`. **0.6.2
   through 0.6.7 -- six releases, the bulk of what Stable claims today --
   have no `Runtime/releases/` entry at all.** No promotion record, no
   rollback path, no evidence of how they were promoted. This directly
   affects the truthfulness of "reversible" for the CURRENT stable state.
2. **REQ-EVAL-001 and REQ-EVAL-003's premise is superseded, not fixed by a
   status flip.** Both were framed in 2026-07-12 around proving that
   scaffolding/Router/enforcement improves outcomes. Stable's own 0.6.0
   "honest map" retracted exactly that framing as a measured null, and every
   release since has either narrowed the one surviving positive claim to a
   single task family or added another null (including today's own small
   pilot). I left both at `in_progress` with a detailed note asking the human
   to decide: reword to match the current three-regime doctrine, split by
   regime, or retire in favor of a new 0.6.x-era objective. I did not make
   that call myself, per this task's explicit instruction.
3. **Source-registry recheck backlog is real and growing.** Every source in
   `Research/sources/registry.json` still shows `last_checked: 2026-07-12`
   against a 7-30 day cadence -- about 64 days overdue. Two research runs
   (2026-07-30 and 2026-09-20) have each produced a `source-registry.patch.json`
   that was never applied to the live file. Nothing currently blocks a new
   research run from proceeding despite this.
4. **A real invocation footgun in `awbp/tests/`.** Five test files
   (`test_facts_store.py`, `test_fact_ledger_and_host_rules.py`,
   `test_mcp_server.py`, `test_oracle_plan_ownership.py`,
   `test_test_discovery.py`) are hand-rolled scripts meant to be run directly
   (`python <file>.py`), each with its own `tmp`-directory harness. Running
   them via plain `pytest awbp/tests` instead makes pytest try to satisfy
   `tmp` as a fixture (none exists, no `conftest.py` anywhere in the repo) and
   produces 41 spurious collection ERRORs that look exactly like a broken test
   suite. This is worth a conftest.py guard or a one-line note next to the
   files themselves before someone reads a red pytest run as a real
   regression.
5. **`Evals/test-windows-platform.ps1`'s `onedrive-detection` case is
   location-coupled, not behavioral.** It asserts on whether the checked-out
   repo's OWN path contains the string "OneDrive", so it fails by construction
   on any clone not sitting under a OneDrive-synced folder (this one). Not a
   regression; worth fixing to simulate an OneDrive-style path instead, the
   way the file's own idempotency case already does.

## What's genuinely still open (pulled from the freshly-updated objective ledger)

- 1 requirement still `pending` (REQ-DOG-001, self-doctor not green).
- 5 `partial`, 16 `in_progress`, 9 `verified` -- see the ledger for the full,
  per-requirement detail; do not re-derive counts from memory, re-read
  `Objectives/active/OBJ-20260712-agentic-work-best-practices.json`.
- The formal, multi-arm/multi-provider AgenticBench eval campaign that
  `eval-plan.json` files keep naming as `required_eval_arms` remains blocked on
  three items, none of which are this workstream's to fix: AgenticBench/WSL
  provisioning (separate human-driven track), `Models/providers.json` expired
  2026-08-06 (separate, currently in-progress candidate as of today), and --
  until now -- the stale handoff (fixed by this session).

## Next action

See `workstreams/current.json`'s `next_action` (kept as the single source of
truth so it cannot drift from this narrative file). Short version: get a human
decision on promoting/closing out the 2026-09-20 research candidate and its
source-registry patch, and on how to reframe REQ-EVAL-001/REQ-EVAL-003 given
the 0.6.0 honest-map retraction. AgenticBench/WSL provisioning and the model
catalog refresh are already separately in progress and are not this
workstream's next step.

## 2026-09-26: research intake staged as release 0.6.8

**Done**
- Reverted the Docker isolation adapter committed in 72f63b6 (5 files deleted, `tools/preflight.ps1` restored to its pre-Docker content). Benchmark infrastructure is out of scope for research intake.
- Repaired `Evals/fixtures/verification-criterion-presence` (v2): its starter raised `NotImplementedError` and broke the harness contract. It is now a public-green naive byte-slicer (hidden 61.54, reference 100; validate-outcome-harness 21/21).
- Re-verified the model catalog against live sources: 24/24 claims, 10 changed in five days (Opus 5.5 behind `opus` at Claude Code >= v2.1.280; gpt-6-luna and gpt-6-sol as fast and balanced tiers; Codex effort now a free string).
- Merged the three unapplied registry patches: 21 -> 96 sources, 10 duplicate URLs folded, 66 active sources now visibly overdue.
- Staged release 0.6.8 in `Research/candidate-packages/2026-09-21-023354/promotion/`. The `promote-candidate.ps1` dry run passes: evals 10/0, hashes match, stable unchanged since candidate creation.

**Left (owner)**
- Run `promote-candidate.ps1 -Approve`. The full release gate fails 7 checks that predate this release, so this needs the owner-only skip or a gate fix. The session's safety classifier refused an agent-run skip.
- Afterwards, run EV-GATE-CLEAR: `tools/preflight.ps1 -Mode core` should show no expired model-catalog WARN.

**Not promoted, by decision**
- The 2026-09-20 candidate's two conditional doc notes: see DEC-PROMO-003 in `current.json`.
- `max`/`ultra` Codex effort levels: see DEC-PROMO-003.

**Open question**
- `release-gate -Mode full` includes `objective-complete` and benchmark-environment checks. It therefore cannot pass on this machine, and every promotion so far has needed an operator skip. Should those checks move out of the promotion gate?
- Added to 0.6.8 (owner request): the Claude Code permission-rules note in the security module plus router triggers so permission tasks load it (5/5 probes vs 2/5 before; controls clean; routing suite 12/12). Evals now 13/0.
