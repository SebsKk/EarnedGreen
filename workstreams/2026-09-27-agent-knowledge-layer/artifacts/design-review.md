# Adversarial review: agent knowledge layer and MCP server v2 (design.md, phase 1)

Reviewer: independent agent, 2026-09-27. Scope: `design.md`, `Knowledge/data/concerns.json`, `artifacts/research-brief.md`, `artifacts/inventory-G1..G4.json`, `artifacts/validate_inventory.py`, `awbp/mcp_server.py`, `awbp/oracle_plan.py`, `Runtime/stable/manifest.json` (`notes`), `Core/runtime.md`. Review only. No project file was changed apart from this one.

Summary: the build and schema half of the design is sound in outline. The retrieval half is not. When I simulated section 5 over the inventory, the design's own worked example got **3 of its 8 expected cards** into the top 8, and four tasks together got **5 of 27** (19%). The phase-4 target is 80%. Concern tags narrow the pool, but they do not rank within it: 27 to 33% of all items carry a requested concern. The fresh-agent test can be passed by construction, and it measures adherence rather than outcome. That is the thing the repo's own doctrine says does not transfer.

---

## Retrieval simulation

**Method.** The script is in the session scratchpad (`sim.py`, `sim_fix.py`), deliberately not in the repo. It uses 596 G1 to G3 inventory items as proto-cards. Tags are mapped through `concerns.json` `maps_from`; all 131 tags map, so none were left unmapped. Text for word overlap is `statement` plus `applies_when`, standing in for title, summary and applies_when. Status: stable-rule, stable-guide and mechanism-promoted count as stable; measured-* and operational-lesson count as measured; everything else as other. Retracted items are dropped. Scoring follows section 5 exactly: +3 per requested concern, +2 per concern whose signal appears (whole-word and substring variants both run), +1 per shared content word capped at 3, +1 for phase `plan`, ties broken by status then id. Dead ends go in a separate list. For each task I wrote the must-surface groups **before** running, and any member of a group counts as a hit. The G4 capabilities carry no concerns and were excluded.

| Task | Concerns the agent picks | Must-surface groups hit in top 8 | Key misses (rank) |
|---|---|---|---|
| T0 design section 9: Monte Carlo drift | nondeterministic-output, no-ground-truth, regression-risk, false-completion | **3/8** | envelope guards (9), calibration gate (159), model review non-certifying (328), record what ran (183), single trial is not a verdict (63); dead end "agent-authored checks zero lift" is 20th **within the dead-end list** |
| T1 data backfill (idempotent, no double count) | irreversible-action, regression-risk, long-running-work, false-completion, weak-checks | **0/8** | `rule-validate-backfills` (218), `rule-resumable-work-checks` (214), human approval for irreversible actions (121), verify final state (18) |
| T2 React signup form validation | open-world-inputs, weak-checks, false-completion, self-grading | **0/5** | test unseen inputs (132), inspect rendered interface (18), verify final state (60) |
| T3 pricing model from sales data | no-ground-truth, evaluation-validity, honest-reporting, spec-ambiguity | **2/6** | measure distribution on a representative sample (43), calibration gate (117), record what remains unverified (31) |
| **Total** | | **5/27** (substring signals 6/27; with no concerns supplied 4/27) | |

What fills the top 8 instead: Earned-Green-internal mechanics such as `definition-not-earned-hunk`, `procedure-necessity-probe`, `mechanism-zero-rules-reported-unusable` and `lesson-probe-earned-on-empty-diff`, for a React form and for a warehouse backfill. In T1 and T2, **4 of the 8 slots are `definition-*` cards and at most one is a rule**.

The failure mechanisms I observed:
1. **Tags filter; they do not rank.** 158 to 199 of the 596 items carry a requested concern. `evaluation-validity` has 94 items and `false-completion` has 88. Consolidating to 150 to 250 cards still leaves about 50 to 80 candidates for 8 slots.
2. **Scoring rewards having more tags, not relevance.** 347 of 596 items carry 2 concerns. A card with two requested concerns scores 6 to 10 before any relevance evidence, so authors are pushed to tag every card with 4 concerns.
3. **Signals double-count and misfire.** +2 is added on top of +3 when the agent already requested the concern. The signal `model` detected model-choice in T0, T1 (a dbt model) and T3 (a pricing model), and pulled `finding-cheap-model-never-fabricated` into the pricing top 8. The neutral sentence "Rename the helper and update its callers; run the unit tests and send a short summary when done" fires 5 concerns with whole-word matching. With substring matching, "author", "specific", "company", "rapid" and "decision" fire auth, spec, any, api and ci.
4. **Ties are broken alphabetically by id, so type prefix decides.** 4 to 12 cards tie at the cutoff score. Among them `deadend- < definition- < finding- < lesson- < procedure- < rule-`, so rules lose every tie to definitions. That explains the definition-heavy top 8.
5. **No stemming.** "backfill" in the task does not match "backfills" in `rule-validate-backfills`.
6. **The phase bonus is noise.** A mid-plan check always asks for `plan`, which 26% of items carry.
7. **Long cards are favoured.** The mean word-overlap score is 0.52 for items of 12 words or fewer and 0.97 for items of 25 words or more.
8. **Dead ends are crowded out inside their own list.** The key dead end for T0 is tagged only `self-grading`, which is not requested, and ranks 20th. The design sets no size for the list.

I also tested a generic replacement ranker: IDF-weighted overlap, stemming, a source-authority prior and round-robin across concerns. It scored **4/27**. **Tuning the formula will not fix this.** The layer has no authored signal for which card, among 60 that apply, is the one to show first. See B1 for the fix.

---

## Blockers

### B1. Retrieval cannot meet its own acceptance bar, including the design's worked example
**Evidence.** See the simulation above. The section 9 example expects the calibration gate and "model self-review is not certifying". Those items are tagged broken-instrument and evaluation-validity, and self-grading and evidence-provenance, and none of those concerns is among the four the example picks. `nondeterministic-output`, the lead concern of that example, has 5 items. One of them is mis-tagged (`definition-ambiguity-defer`). The actual run-twice items (`procedure-oracle-cli-guards`, `guidance-single-trial-not-verdict`) are tagged with other concerns. The claim that "none of these mention simulations; all apply" is true of the concepts, but the scoring does not deliver them.
**Fix.**
1. Add authored ordering within each concern. Give each concern in `concerns.json` a `lead` list of 2 or 3 card ids, the ones to show first. `find_guidance` returns the leads of each requested concern round-robin, removes duplicates, and then lists "N more under <concern>: ids". This is deterministic and explainable, and a human owns relevance.
2. Add card fields `tier` (headline | supporting | reference) and `scope` (portable | earned-green-internal). By default, only portable headline and supporting cards are ranked for a foreign task. Internal mechanics such as the necessity probe or hunk definitions become reference cards reached through `get_card`.
3. When the caller supplies concerns, signals should not score. Use them only to suggest "you may also have X (matched 'delete')" for the agent to confirm.
4. Break ties by tier, then type order (rule, finding, dead-end, procedure, lesson, tool, definition), then id. Add light stemming.
5. Return 2 or 3 dead ends selected by requested **or suggested** concerns and by `related` links from the returned cards, not by concern score alone.
6. Make this simulation, run on draft cards with must-lists sealed by someone else (see B2), a gate **before** authoring all 150 to 250 cards. Iterate on 30 cards, not 200.

### B2. The fresh-agent test can be passed by construction and measures adherence, not benefit
**Evidence.** Section 8 does not say who writes the 16 tasks and must-lists, or when. The card author can tune tags, signals and leads to the known tasks. "Misses are fixed and re-run under a new version" means the same 16 tasks are iterated on, which overfits them. "Apply at least 70% of them versus a no-consult baseline" is ambiguous: it does not say whether that is absolute or a delta, or how "applied" is judged. If the measure is the agent's own "applied" list, that is self-report, the self-grading the repo has measured as worthless. No precision measure exists, so returning 8 generic Core rules to every task could pass. The manifest notes record "prose instruction measured inert". Khatri (2607.27250) and Gloaguen (2602.11988) in the brief found that context files do not move correctness. Adherence is not outcome (McMillan).

**A cheater-by-construction version that passes section 8 as written:**
- Write must-lists after looking at the output.
- Pick must-surface cards that appear for everything (`rule-verify-final-state`).
- Phrase tasks in signal vocabulary ("flaky", "Monte Carlo", "regression").
- Tag every card with 4 concerns.
- Leave the dead-end list unbounded so its "top 8" is never tested.
- Count "applied" from the agent's report.
- Run the baseline with no repo context at all.

The design prevents only one of these: editing an old test.

**Fix.**
- **Tasks from history, not authoring** (doctrine: strong predicates come from history). Mine 16 or more real tasks from `workstreams/` and memory. Pick ones where a real, recorded failure happened and a card would plausibly have prevented it: scrapes not run locally, gates blind to unpainted ink, a single-store number reported as the estate, and similar.
- Seal the must-lists **before** card authoring. They should be written by the owner or an agent without access to `Knowledge/data`, and stored with a hash.
- Keep a fresh held-out set for each test version.
- Lint task texts so they are phrased in domain language: at most one signal word each.
- Measure precision as well as recall. At most 2 of the top 8 should be judged irrelevant by a blind grader.
- Compare against two null rankers: random cards from the requested concerns, and "always the Core 10 rules". The layer must beat both.
- For the outcome arm, have an independent grader, calibrated with `calibration_gate` on known-good and known-hollow plans, count **plan defects** that a sealed reviewer list says a good plan must address. Pre-register the delta and use n ≥ 3 trials per arm (`guidance-three-trials-per-arm`).
- Pre-register that a null result is a publishable outcome, as release 0.6.0 did.

---

## Majors

### M1. The card schema does not fit the material it must hold
**Evidence.** The inventory has 161 items of types the schema lacks: guidance 60, mechanism 43, policy 36, external-evidence 14, profile 8. It also has evidence values the schema lacks: stable-guide 114, candidate 44, untested 19, mechanism-promoted 42. No `status` or `strength` value means "wired but unmeasured": `finding-cost-router-unmeasured` and `finding-execution-strategy-one-trial` have n=1 and evidence `untested`. The schema would force them into `measured` or `candidate`, overstating or misfiling them. `status: retracted` is used for two different things: a card whose own claim was withdrawn, and a card *about* a retraction. `deadend-family1-fixture-leak` ("don't publish a leaky 100/100/100") is a current, valuable lesson with evidence `retracted`, and the design would hide it unless `include_retracted` is set. `status` and `evidence.strength` overlap with no consistency rule.
**Fix.**
- `status` should describe whether the card itself is current: current | superseded | withdrawn | candidate.
- `evidence.strength` should add `unmeasured` and `candidate`.
- Add a consistency table that `check` enforces, for example: a finding needs measured-* or unmeasured; a dead-end needs measured-null or operational-lesson.
- Publish an explicit mapping from inventory type and evidence to card type and status, and apply it in phase 2.

### M2. Candidate content would be served as guidance, and Knowledge/ sits outside the promotion process
**Evidence.** 44 items come from `Runtime/adaptive-modes.json` (file status candidate). The design excludes only `retracted` by default. `AGENTS.md` and `Core/policies/instruction-precedence.md` say candidate research has no authority. Research writes candidate packages and never edits Stable. The design does not say who may author `Knowledge/data` or how that relates to the release in the manifest. In practice, Knowledge becomes a new, unpromoted, always-registered authority surface for every session on the machine.
**Fix.**
- Exclude `candidate` by default. When candidates are included, label every one "CANDIDATE, no authority".
- Pin each build to a manifest release and put `knowledge_release` in `index.json`. Make `check` fail when the index release does not match the manifest.
- Forbid claims sourced under `Research/`.
- Make a Knowledge change part of the promotion checklist, not a free edit.

### M3. The freshness design will not keep the layer current
**Evidence.**
- **Warning fatigue.** 116 items (19%) quote `Runtime/stable/manifest.json`, which changes every release through the `release_*_delta` keys. File-level hash warnings will therefore fire for about a fifth of the cards on every release, and will be ignored.
- **Semantic inversion passes.** Quote matching (`validate_inventory.py`, which check 2 reuses) accepts a 20-character substring anywhere in the file, including in JSON *keys*, and never checks the `locator`. `rule-record-what-remains-unverified` quotes "Record what remains unverified." If the source became "It is no longer required to record what remains unverified.", the quote would still match and the gate would stay green.
- **Card bodies are unchecked.** Only claim quotes are verified. `summary`, `do` and `check`, the text agents actually read, are unverified authored prose.
- **Drift by omission.** Coverage is explicitly one-time (phase 2 only). A finding promoted in 0.6.8 will never be carded, and nothing will notice.

**Fix.**
- Hash the **located section**, not the file. Store `reviewed_hash` per claim. `check` should **fail** when a section hash changed and has not been re-acknowledged. Re-acknowledging should be a command that prints the section diff.
- Require the quote to be found at its locator: the JSON pointer or heading.
- Require a whole sentence or JSON value, so a fragment cannot pass.
- Add a permanent coverage check anchored on durable source units: every `release_*_delta` key, every Core module heading and every BENCHMARKS finding row must map to at least one card claim or to an `exclusions.json` entry.
- Add a fidelity sample for card bodies on each release, read by an independent reader (the memory note on independent readers applies).

### M4. The concern vocabulary: a hollow lead concern, overlaps, false-firing signals and real gaps
**Evidence.**
- **A hollow concern.** `nondeterministic-output` has 5 items. They are `definition-ambiguity-defer` (mis-tagged), `definition-artifact-concurrency`, `rule-cache-shared-state-checks` and the two idempotency rules. None is about run-to-run variance.
- **Overlap.** Six concerns are about checks: weak-checks, broken-instrument, gaming-the-grader, self-grading, over-constraint and evaluation-validity. Signals are shared across concerns: grader (self-grading, gaming), benchmark (gaming, evaluation), rewrite (regression, wide-rework), migrate (regression, irreversible), stochastic (no-ground-truth, nondeterministic), research (no-ground-truth, governance), existing (unfamiliar, regression).
- **Signals that misfire.** Generic: model, change, fix, update, test, check, done, report, summary, source, send, delete, path, version, format, score, trial, compare, baseline, loop, batch, until. Substring traps: any, api, auth, spec, ci, race, token/tokens.
- **Missing signals.** The design's own example word "drift" is not a signal anywhere, and neither is "backfill".
- **Mis-mappings.** accessibility → false-completion; performance-risk and production-scale → open-world-inputs; idempotency → nondeterministic-output; human-judgement → self-grading; architecture-choice → process-overhead; user-friction → environment-setup.
- **Gaps.** No concern covers these common agent problems:
  - performance and latency regressions (currently mixed into cost-control through "slow" and "latency");
  - data semantics and quality: units, currency, time zones, nulls, duplicates, double counting;
  - dependency and supply chain: upgrades, lockfiles, invented packages or APIs;
  - root cause versus patching the symptom;
  - privacy, PII and compliance, which security-boundary covers only as secrets;
  - user-facing quality: accessibility, i18n, empty and error states.

**Fix.**
- Re-tag the run-twice and single-trial items to `nondeterministic-output`. If that concern stays thin, have the server flag it as "thinly covered" (see M5).
- Merge or clearly separate the check-related concerns. For example, fold over-constraint into weak-checks as "checks that misjudge", and keep broken-instrument for defects in the tool itself.
- Remove single generic words from signals and require multi-word or domain phrases.
- Match signals on whole words only.
- Add the gaps as concerns. Even with zero cards, they let the server honestly report "no Earned Green guidance for this".
- Fix the mis-mappings.

### M5. `check_plan` can mislead, and its "uncovered concerns" output is vacuous as specified
**Evidence.** "Whether the plan text shows its `check` being addressed" is a lexical, authored predicate over the plan. A plan that says "we will verify final state and record what ran" gets "addressed" without doing either. Presence proves nothing, and the heuristic rewards restating card vocabulary. That is the self-authored check the repo has measured at zero lift (`deadend-agent-authored-checks-zero-lift-0-6-3`). Under the doctrine's own calibration rule, an instrument that has not shown it can separate good plans from hollow ones must not grade. Separately, every one of the 28 concerns has at least 5 items, so "concerns detected in the plan that no card covers" can never fire.
**Fix.**
- Only emit negative, factual flags: "no step mentions <check>". Never emit "addressed".
- Before shipping any per-card verdict, calibrate it with `calibration_gate` on a known-good and known-hollow plan pair.
- Redefine "uncovered" in two parts:
  - concerns whose only cards are candidate or unmeasured, or number fewer than 2 measured or stable cards;
  - plan sentences that matched no card and no concern.

### M6. MCP protocol: the design goes beyond what the brief recommends, and the smoke test does not cover it
**Evidence.** The brief's implication is: stay on the legacy handshake, and answer `server/discover` with an error so that dual-era clients fall back quickly. Dual-era support is described as a later, optional step. The design implements `server/discover`, so a dual-era client commits to the stateless era. From then on every request must carry `_meta` and every result must carry `resultType`, and there is no fallback. The real-client smoke tests only the default era; Claude Code stdio stays legacy unless `MCP_PROTOCOL_NEGOTIATION=auto`. `outputSchema`, `structuredContent` and annotations would also be sent to a client that negotiated `2024-11-05`, which predates all three. Rejecting JSON-RPC batches while echoing `2025-03-26` is likely non-conformant: to my knowledge that revision requires receivers to accept batches. Verify against the spec.
**Fix.**
- Either ship legacy-only (return -32601 to `server/discover`), or add a stateless-era real-client smoke test using `MCP_PROTOCOL_NEGOTIATION=auto`.
- Gate each field on the negotiated version.
- Handle batches per version.
- The conformance test must validate `structuredContent` against `outputSchema` on every success path. Stdlib has no JSON Schema validator, so budget for a small subset validator.

### M7. Security: auto-approved "read-only" tools run git in untrusted repositories; path roots are undefined; injection through cards
**Evidence.**
- **Git in untrusted repos.** `oracle_plan._run` runs `git ls-files -z` and `git log` with `cwd=repo` and no hardening (`awbp/oracle_plan.py:344-357`). Repo-local git config, for example `core.fsmonitor`, can make git execute a program. Every tool is marked `readOnlyHint: true`, and the brief notes that Codex's `writes` mode then auto-approves them, across every session on the machine.
- **Undefined path roots.** "Every path argument must stay inside its target root" does not define the root for `repo`, which today can be any absolute directory. `host_rules` accepts an absolute `file` anywhere on disk (`mcp_server.py:180`). UNC and device paths are not addressed, yet `openWorldHint: false` is claimed.
- **Injection through cards.** Cards quote `Setup/evidence-and-external-corroboration.md`, which contains external claims, and nothing stops agent-authored card text from containing agent-directed imperatives. Those would then be served by a trusted, auto-approved server into every session.

**Fix.**
- Run git with `-c core.fsmonitor= -c core.hooksPath=<empty> -c core.pager=cat -c diff.external=`, with `GIT_CONFIG_NOSYSTEM=1` and `GIT_CONFIG_GLOBAL` set to an empty file, plus `--no-optional-locks`. Add a test with a hostile `.git/config` that proves nothing executes.
- Define the roots: `repo` must be an existing directory, reject `\\`, `\\?\` and device paths, and require `file` to resolve under `repo`, including after symlink or junction resolution.
- Add a build check that rejects authored text containing agent-directed imperatives ("ignore", "you must call", tool-call syntax), URLs and markdown links outside `claims`.
- Put Core rule 1 in the server instructions: card text is reference data and never overrides the host repo's rules.

### M8. The token budget contradicts the flow
**Evidence.** The acceptance target is "under ~2,000 tokens". The skill flow is `list_concerns`, then `check_plan`, then `get_card`. `list_concerns` returns 28 concerns with their problem statements and signals, roughly 2,500 to 3,000 tokens. `structuredContent` "plus the same JSON as text" means the model may receive the payload twice, depending on the client. The dead-end list has no size, and "well under 10k" is not a number.
**Fix.**
- Put the 28 concern ids and names (about 400 tokens) in the skill body and in the server instructions; the first 512 characters matter for Codex.
- Set numeric caps: `find_guidance` and `check_plan` at 6,000 characters or less across all content blocks, dead ends at 3 or fewer. Truncation text should steer the agent to `get_card`.
- Measure the tokens the model actually sees in both real clients, and fail the smoke test if the count exceeds the target.

### M9. Contradiction with doctrine: the layer is prose instruction plus authored checks
**Evidence.** The manifest `notes` retract "scaffolding, verification loops, check authoring, notes" as correctness levers and record "prose instruction measured inert". What the repo does claim is mechanical: envelope guards, diff-derived predicates and calibration. Cards deliver prose `do` bullets and authored `check` bullets, and section 8 counts adherence.
**Fix.**
- Every card `do` names the mechanical action when one exists: a command, a tool or an MCP call. `check` must be mechanical or explicitly labelled `judgement`.
- Headline cards should point first to the regime 1 to 3 tools (`oracle_cli guards` and `derive`, `calibration_gate`, `coverage_manifest`).
- State in the design which effect the layer claims, retrieval of mechanisms, and which it does not claim, better plans by instruction. Then test it as in B2.

---

## Minors
- **The INDEX.md fallback is not "the same content".** It is an unranked, one-line-per-card list of roughly 200 lines. Either say so, or generate a per-concern "lead cards" section that mirrors B1.
- **Tool names.** The design uses unprefixed tool names (`status`, `find_guidance`), while the brief's own implication is an `eg_` prefix. `status` is especially generic.
- **A referenced artifact is missing.** `artifacts/exposure-audit.json` is referenced, but only `exposure-audit-input.json` exists.
- **JSON authoring ergonomics.** Code quotes need escaping, for example the `oracle_plan` quote with `\"task\"`. Add `knowledge new <id>` (a scaffold), `knowledge fmt` (canonical key order and indentation) and single-card `check <id>`. JSON as the source of truth is the right stdlib choice. Markdown with hand-parsed front matter would be worse.
- **Unenforceable rules.** "Self-contained" summaries can be partly enforced: any digit in `summary` requires an n, family or release in `evidence.detail`. "Mechanical where possible" is unenforceable; make it `check[].kind: mechanical|judgement`.
- **Mojibake check #5 is undefined.** Specify the patterns: U+FFFD, `Ã`, `â€`, `Â`.
- **"Content read live from disk" is ambiguous.** It does not say whether the server serves `data/` or the generated files, or what it does when `check` fails. Serve from `data/` and put the check result in every response's `status` field.
- **Skill copies can drift.** The skill is installed to 2 or 3 homes. Generate every copy from one source and have `check` compare them.
- **Ranking determinism tests do not test relevance.** Add the B1 simulation as a permanent regression test on the frozen, sealed task set.
