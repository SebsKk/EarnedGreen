# Keep review 2026-10-03: drafter brief

You decide, for each item in the work list, whether Earned Green still needs it with claude-opus-5-5. Read only: write
only `verdicts.json` in this folder. No paid calls, no other agents.

Work list: 287 items in `inventory.json` (`work`, in order: items with a signal first). Carried from the last
review, unchanged: 0.

For each item give one verdict:
- keep: it guards a failure the current model or tools still make, or states an org fact a model cannot infer.
- change: needed, but too long, too prescriptive, in the wrong place (a hook or the gate would enforce it), or
  wrong for the current model.
- retire: still true but no longer needed, or measured as no help on its own scope. A card becomes `retired`;
  code and Stable items are removed through a candidate.
- check: nothing in the repository decides it. Name the smallest check that would.

Evidence, cheapest first; stop at the first that decides:
1. What the repository already measured: the item's `evidence` lines (BENCHMARKS.md, CAPABILITIES.md, release
   notes) and `named_by` cards. A measured null decides only on the item's own scope. Never re-run a measurement.
2. Common sense and outside sources: does the current model do this right by default? Anthropic's guidance says
   to revisit instructions and skills at each model change and drop what the model now does unaided.
3. A small check, only for check items: one real task with the item and once without, in a subscription
   session, the decision rule written first, at most 3 runs in the whole review. A tie retires prose and keeps
   enforcement.

Fixed rules: an item marked `protected` (safety, security, cost, spend or verification) is kept unless
something else enforces the same thing; say what. Before retire, search the repository for what calls or
depends on the item and name what would break. Items used by another repository or the hosted service are
retired only with a regression test of that path.

Write `verdicts.json` as a JSON list of {"id", "verdict", "reason", "evidence": ["path:line", ...],
"dependents": ["path:line", ...], "action"}, one entry per work item.
