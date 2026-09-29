# Card authoring brief (shared by every authoring batch)

You are writing cards for the Earned Green knowledge layer. Coding agents on any project will retrieve these cards mid-task and act on them, so a wrong card propagates. Faithfulness beats volume.

## Hard rules
- BLIND: never open `workstreams/2026-09-27-agent-knowledge-layer/artifacts/sealed/`, `design-review.md` or `design-v1.md`.
- Never back up and restore, copy over, or bulk-rewrite the cards folder or any card you do not own; edit your own files one at a time and keep undo copies of only your files in your scratchpad. (A fixer once restored the whole folder mid-run; it lost nothing only by luck of timing.)
- Write only card files whose id prefix your batch owns, under `Knowledge/data/cards/`. Record issues and exclusions in your batch files (below), never in `Knowledge/data/issues.json`, `exclusions.json` or `concerns.json`. Do NOT run `python awbp/knowledge.py build` (the orchestrator builds once all batches finish). No git commands.
- Validate with `python awbp/knowledge.py check --no-coverage`; fix every problem on YOUR cards (other batches' in-progress cards may show problems; leave them).

## Read first
- `workstreams/2026-09-27-agent-knowledge-layer/design.md` section 3 (schema, consistency table, inventory-to-card mapping, authoring rules) and section 4 (vocabulary).
- `Knowledge/data/concerns.json`: 33 concerns with `problem`, `when` and `related`. Tag each card with the 1-3 concerns whose `when` describes the situation of a person who NEEDS this card.
- `awbp/knowledge.py` `validate_card` (everything `check` enforces) and `awbp/tests/test_knowledge.py` (a valid example fixture).
- The inventories `artifacts/inventory-G1..G4.json`, and three audits whose errors you must not repeat: `artifacts/fidelity-audit.json`, `artifacts/pilot-card-audit.json` (per-card `problems` and `fix` for the 33 pilot cards), and the patterns below.
- `Runtime/stable/manifest.json` `notes` and every `release_*_delta`: the AUTHORITATIVE record of what was measured, narrowed or retracted.

## Errors the audits found (do not repeat)
1. Stale claims copied from guides that a later release overturned (e.g. `Setup/oracle-guide.md` "not a correctness multiplier" versus the 0.6.2 measured positive for derived predicates with a forcing loop). Every measured claim must be checked against the manifest's later deltas; the card states the CURRENT position and its scope.
2. Scope overstated (calling `portal-insights-era-v1` a "wide rework"; attributing one task's ~2.5x cost to both). Keep every hedge: n, trials per arm, "one family", "suggestive, not a verdict", "did not reliably".
3. Results credited to tools that were not what was measured. Say what was measured and what today's tool is.
4. Dropped conditions (e.g. calibration blocks completion only when a task registers a known-good/known-hollow pair).
5. Numbered families (mean different things in the manifest and BENCHMARKS.md): name them (`vextrum-era-v3-gen4`, `portal-insights-era-v1`, `vextrum-dataflow-era-v1`, medi-ny...). "that day", "the decisive claim", "regime 3" are rejected by `check`.
6. `covers` listing items the card never states. List an inventory id ONLY if the card's summary/do/check/limits actually state that item's content. Retrieval is evaluated by a blind grader reading your card text, so padding `covers` gains nothing and is an audit failure.
7. Scores without scale (calibration bands are 0 to 1; benchmark scores are 0 to 100).
8. Commands that do not run: write `python <earned-green>/awbp/awbp.py task "<text>"` or `python <earned-green>/awbp/oracle_cli.py derive ...` (`<earned-green>` = the path of the Earned Green clone); never bare `awbp ...` or `python -m awbp ...`. Every script path you name must exist (`check` verifies).
9. Checks so strict they forbid legitimate work (e.g. updating expected outputs when behaviour intentionally changed).

## Card rules
- ONE idea per card. If an inventory item holds a separate lesson (e.g. a detector lesson inside a tool description), it gets its own card.
- `summary`: one self-contained sentence an agent can act on; `do`: the mechanical action when one exists; `check`: `{text, kind}`; `limits`: scope and hedges.
- `evidence.strength` measured-positive / measured-null / inconclusive / retracted-claim needs at least one claim quoting `Runtime/stable/manifest.json` (`check` enforces). n=1, one trial per arm, untestable or "suggestive" is `inconclusive`; wired but never measured is `unmeasured`.
- Claims: verbatim quote (20-400 chars, one line) at the MOST SPECIFIC locator; `section_hash` from `python awbp/knowledge.py hash <path> "<locator>"`.
- `tier`: `headline` only for the few cards an agent with that problem should see first; most cards are `supporting`; internals are `reference`. `scope`: `earned-green-internal` for cards only useful when working on Earned Green itself.
- Where sources disagree, follow the manifest and record the disagreement as an issue.

## Your batch outputs
- Cards in `Knowledge/data/cards/`.
- `workstreams/2026-09-27-agent-knowledge-layer/artifacts/batch-<X>-issues.json`: `{"issues":[{"id","title","detail","sources":[paths]}]}`.
- `workstreams/2026-09-27-agent-knowledge-layer/artifacts/batch-<X>-exclusions.json`: `{"exclusions":[{"path","locator","reason"}]}` for coverage units (manifest keys, Core headings, BENCHMARKS headings) in your area that carry no card-worthy guidance, and `{"inventory_id","reason"}` entries for inventory items you deliberately do not card (stale, wrong, duplicate, candidate).
- `workstreams/2026-09-27-agent-knowledge-layer/artifacts/batch-<X>-accounting.json`: every inventory id in your scope mapped to exactly one of: a card id, or "excluded" (with the reason in exclusions).
