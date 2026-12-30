# Keep review 2026-10-03: checker brief

You did not write the verdicts. Read only: write only `check.json` in this folder. No paid calls, no other agents.

Read `verdicts.json`. For every verdict that is not keep, and every keep on an item with a signal in
`inventory.json`: open each cited file and line, confirm the evidence says what the reason claims, search the
repository for dependents the drafter missed, and confirm no protected item is retired without a replacement.

Write `check.json` as a JSON list of {"id", "verdict" (yours: keep, change, retire or check), "agrees" (true or
false), "reason", "evidence"}, one entry per verdict you checked. The lead applies only verdicts you agree
with; a disagreement goes to the owner.
