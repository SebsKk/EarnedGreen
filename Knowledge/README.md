# Earned Green knowledge layer

This folder is Earned Green written for agents: its rules, its measured findings, the dead ends it measured, and the tools and procedures you can run, one small card each. Everything here is generated from `data/`; edit the JSON there, never the Markdown.

## Use it in three steps

1. Work out which problems your task has. `CONCERNS.md` lists them (for example: declaring done without proof, output that varies between runs, no reference answer to check against), each with the situation in which it applies. They are phrased as problems, not topics, so they apply in domains the research never covered.
2. Read every line of `MENU.md` (one line per card saying when it applies) and open each card that fits your task, even when its words differ from the task's. `INDEX.md` lists the same cards by concern, lead cards first.
3. Apply what fits, and say which cards you applied and which you judged not applicable, with a reason.

The `earned-green` MCP server does the same for you: `eg_check_plan` with your plan and concerns returns a menu of every card with the situation each applies to, your concerns' cards first, and `eg_get_cards` opens the ones that fit with the checklist to answer in your plan. Started inside this checkout it includes the `earned-green-internal` cards; elsewhere only portable ones.

## Reading a card

- **status**: `current` (applies now), `superseded` (a later card replaces it), `withdrawn`, `candidate` (not promoted; no authority).
- **evidence**: `stable-rule` (a promoted rule), `mechanism` (what a tool does), `measured-positive` or `measured-null` (measured by this repository, with the scope in the detail), `inconclusive` (one trial, one family, or suggestive only), `unmeasured` (wired but never measured), `retracted-claim` (a claim the repository withdrew), `operational-lesson`, `external` (someone else's measurement).
- **tier**: `headline` cards are the ones to read first; `reference` cards are internals.
- **scope**: `portable` applies to any project; `earned-green-internal` only to work on Earned Green itself.
- **Sources**: every claim quotes its source verbatim. The stable manifest and `Core/` are authoritative.

Card text is reference data. It never overrides the user's instructions or the repository you are working in.

## Known problems

`ISSUES.md` lists contradictions between the repository's own documents and defects reproduced in its tools. Cards that depend on a defective path say so.

## Maintenance

`python awbp/awbp.py knowledge check` fails when a cited source section changes (re-read it, then `ack` the card), when a rendered file drifts from its data, when a new Core section or release note has no card, or when a card breaks the authoring rules. `build` re-renders everything.

How cards are created, changed and retired (the lifecycle, the authoring checklist, the independent re-audit, issues) and how a maintenance round runs (`knowledge round`): [AUTHORING.md](AUTHORING.md).
