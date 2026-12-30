# Implementer B: keep review verdicts for the skill and the MCP tools

Date: 2026-10-03. Source of the decisions: `noncard-decisions.json` (the checker wins where it differs) and
`check-K4.json` (dependents). No git write, no paid call, no agent spawned.

## What changed, per item

1. **skill:earned-green (change).** `Knowledge/data/skill.template.md` rewritten as a short, on request skill.
   The description says to use it only when the user asks. It keeps: why it is on request (the outcome
   measurement of 2026-10-02: about three times the cost of a bare run, 0.74 against 0.24 USD, no outcome
   changed), that card text is reference data, the tool order (`eg_catalogue`, then `eg_check_plan` only on an
   older install, then `eg_get_cards`, with the `omitted` rule), what `eg_retrieve` and `eg_search` are, the
   harness steps, and the set up lines. Cut: the concern list (`{{CONCERNS}}`; `eg_list_concerns` serves it),
   the MENU.md fallback, the step that said `awbp task` proposes a strategy, and the longer prose.
   `Knowledge/skill/SKILL.md` was not edited and not rebuilt (it shows as a generated line until a build).
2. **mcp:eg_retrieve (change).** `awbp/mcp_server.py`: title "Look up catalogue cards by words"; the
   description says it is a word lookup over current catalogue cards and the shortlist when the catalogue is
   over its reading budget, and that picking cards for a task is done by reading `eg_catalogue`. The yes,
   maybe or no instruction moved out of it. Server instructions: "eg_retrieve is only a word lookup (the
   shortlist when the catalogue is over budget)". The docstring line follows. Behaviour unchanged.
3. **mcp:eg_search (keep).** Description now says it is the only word lookup that also reaches candidate,
   harness and basics cards. Nothing else.
4. **mcp:eg_route_task (retire, conditional).** `awbp/mcp_capabilities.py`: title "Route a task (adaptive,
   deprecated)", description starts "Deprecated:" with the reason (mode tier measured zero, BENCHMARKS.md
   Null 2). Handler unchanged, it keeps working. `eg_route_classic` no longer says "use eg_route_task"; it
   says the adaptive router is deprecated.
5. **mcp:eg_execution_strategy (change).** Mode `propose` dropped from the schema, the description and the
   handler, with its propose only arguments (`oracle_verdict`, `available_sources`). `task` stays, read only
   for the floor. `awbp/execution_strategy.py`: new `floor_check(task, risk)` holds the irreversible-work floor;
   `propose()` uses it (same answer as before); `declare(..., task="")` now records `floor`, `below_floor`
   and, below the floor, a `floor_warning`. It warns and never refuses, because the agent's choice stands
   (owner decision #42) and existing callers declare solo at risk critical (test_fix_batch2_followups [11]).
   `propose()` itself stays: `awbp.py` still calls it (cmd_task path), which is the other implementer's file.
6. **mcp:eg_notes_bank (change).** Title "Process memory notes for a role"; the description says it is
   process memory, not lessons to paste into a brief, and why (measured zero, CAPABILITIES.md).

## Files changed

- `awbp/mcp_server.py`, `awbp/mcp_capabilities.py`, `awbp/execution_strategy.py`
- `Knowledge/data/skill.template.md`
- Tests: `awbp/tests/test_mcp_capabilities.py` (the eg_execution_strategy case now declares; new
  `test_execution_strategy_floor_and_no_propose`), `awbp/tests/test_mcp_v2.py` (new
  `test_keep_review_descriptions`), `awbp/tests/test_knowledge.py` (new `test_real_skill_is_short_and_on_request`;
  the fixture tests near lines 189 and 416 use their own templates and needed no change), new
  `awbp/tests/test_execution_strategy_floor.py`.
- Cards (each acked after re-reading, `last_review` 2026-10-03, no status changed):
  tool-execution-strategy (propose claim replaced, `do` says list or declare and the floor warning, 4 claims
  added), deadend-strategy-proposal-picked-losing-arm (limit says the MCP tool no longer offers the proposal,
  1 claim added), tool-mcp-server (`do` says how eg_retrieve, eg_search and eg_route_task stand, 5 claims
  added), tool-route-context-pack (eg_route_task deprecated, 2 claims added). Ack only, because their quoted
  section moved (the SPECS list or `propose()`), quotes unchanged: finding-council-beat-reviewer-not-solo,
  lesson-capability-must-run-unprompted, procedure-model-decision-order, tool-awbp-demo, tool-awbp-status,
  tool-eg-doctor, tool-handoff-check, tool-instrument-hygiene, tool-model-route, tool-objective-check,
  tool-read-only-fingerprint, and three that also drifted on CAPABILITIES.md (re-read: only the pre_submit_gate
  row and the tool counts changed there, their quotes hold): procedure-requirement-ledger,
  rule-capability-must-self-activate, tool-oracle-plan.

## Tests

Affected suites, all green: test_execution_strategy_floor 14, test_knowledge 164, test_strategy_proposal 22,
test_fix_batch2_followups 163, test_org_mcp_harness_access 39, test_org_mcp_registry 38,
test_mcp_capabilities 286, test_mcp_v2 787, test_mcp_server 137, test_mcp_security 44, and the strategy and
MCP org suites.

`run_all.py`: 115 rows, 108 PASS, 4 SKIP, 3 FAIL; suite checks 5381 passed, 1 failed. None of the three is from
this change: `awbp knowledge check` (0 broken; 6 drift lines all on CAPABILITIES.md, cards
finding-forcing-loop-hard-families, lesson-admit-fixture-before-paid-runs, tool-api-catalog,
tool-fixture-admission, tool-process-metrics; 41 generated lines), `tracked files` (new untracked files:
awbp/keep_review.py, awbp/tests/test_keep_review.py and this change's test_execution_strategy_floor.py; the
owner adds them), and test_mcp_parity (`py:knowledge review`, a new subcommand in knowledge.py, is neither
exposed nor in mcp_exclusions.json, which the other implementer owns). test_bundle and test_service skip
because the checkout's knowledge check is not clean.

## Bug-backs (each on a copy of the repo in scratch, never in the tree; each went red)

skill description back to a default step; "proposes a strategy" back; eg_get_cards named before eg_catalogue;
old eg_retrieve description; old instructions line; old eg_search description; eg_route_task title without
"deprecated"; "use eg_route_task" back in eg_route_classic; old eg_notes_bank title; `propose` back in the
eg_execution_strategy enum; declare with the floor disabled (red in both the unit and the MCP suite); the
handler not passing `task` to declare. The copy had no workstreams folder, so eg_handoff_check failed there
in every run; that is the copy, not a mutant.

## Hosted comparison

Method: two bundles built in scratch from one snapshot of the tree: "after" (as is) and "control" (the same,
with the three changed code files at HEAD). The repo's knowledge check is not clean while the other
implementer works, so the build recorded an empty check report (scratch only). Each bundle was served by
`eg_service.py` as a child process on a free loopback port, `hosted_baseline.py --compare baseline-answers.json`
was run, and the service was stopped and checked gone by PID (tasklist).

Result: 55 of 61 answers differ from the baseline (54 when `content_hash` is ignored; health differs only in
it). Field by field:

- **This change (after against control): one answer, `/tools`.** eg_retrieve's title and description, and
  eg_search's description. Nothing else: no tool answer changed.
- **Card changes of this review (control against baseline): 54 answers.** Cards retired or superseded
  (status: current 201 to 175, superseded 14 to 27, retired 13 new), so the default catalogue has 122 cards
  instead of 137, scope all has 4 pages instead of 5 (one fewer call, 10 catalogue calls instead of 11), the
  harness section 23 instead of 25, list_cards ends at offset 209, and menus, search and retrieve rankings
  move with the card set; edited card text (for example rule-frontend-real-browser-flow,
  lesson-check-must-be-seen-red, the second basics card); the `retired` value added to eg_list_cards' status
  enum (knowledge.STATUSES, the review's new status).
- One artifact of the method: `status.check.warnings` is 0 instead of 2 because the build recorded an empty
  check report; the real check still has the same 2 warnings (tool-agentic-dispatcher).
- Every field that differs from the baseline is in one of those two sets (checked by script); no unexplained
  difference, so no regression.

## Not done, for others

- README.md:232, Knowledge/AUTHORING.md:42 and :223 (eg_search dependents) are not my files; they still read
  correctly after a keep.
- The installed skill copies in the user's skill folders are not refreshed (install-skill was not to be run).
- `awbp.py` still calls `execution_strategy.propose()` and derives `below_floor` from the proposal; it could use
  the `below_floor` that `declare()` now records. The other implementer's file.
- The 6 CAPABILITIES.md drift lines above need a re-read and ack by whoever changed CAPABILITIES.md.
