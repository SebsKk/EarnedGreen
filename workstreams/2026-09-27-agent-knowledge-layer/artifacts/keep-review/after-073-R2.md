# After Stable 0.7.3: R2 card fixer log (2026-10-03)

Scope: the 46 cards listed under R2 in after-073-slices.json. No other card was edited.

## What was re-read

`knowledge check` reported 157 claims across all 46 R2 cards as "source section changed".
They sit in 12 changed source sections: AGENTS.md (bootstrap block), Core/knowledge-modules/verification-loop.md,
Core/policies/change-impact.md, Core/runtime.md (Stable Runtime Core and Startup), Runtime/stable/manifest.json
(promoted_by), START-HERE.md steps 5 and 6, Setup/earned-green.md (Vacuity gate, Using it), Setup/quickstart.md
(Guidance pointers) and tools/init.ps1 (Set-ManagedBlock).

All 157 claims were re-read against the section as it is now. Every quote is still present and every claim text is
still true there; no claim text needed a change. The card prose (summary, do, check, limits, evidence) of the R2
cards was also scanned for the things 0.7.3 changed: Context Pack for every task, routed modules
(database-migration, frontend-runtime, reliability-contract), awbp author, verification_loop.py step and exit 2,
the lite verification run and completion claim, and the shortened Core rules 2, 4, 5 and 8.

## Cards whose text changed (last_review set to 2026-10-03)

1. definition-awbp-no-model-calls, do[0]: it named `awbp.py author` among the commands whose briefs you budget
   subagents for. Setup/earned-green.md > Using it now takes author off the command list and calls it deprecated.
   The line now names only adversary and support. (A first wording that said "awbp author is deprecated" in
   prose failed the check's runnable-command rule, so the mention was dropped.)
2. procedure-awbp-harness-workflow, evidence.detail: "Adding checks with author and admit is optional" now reads
   "Adding checks with admit is optional (author is deprecated)", matching START-HERE.md step 5 and
   Setup/earned-green.md.

## Acked

Every R2 card with drift was acked with `python -B awbp/awbp.py knowledge ack <id>` (46 cards). After that,
`knowledge check` shows no drift or broken line naming any R2 card. The 85 remaining problems belong to other
cards (R1 and others) or to coverage.

## Seen, not changed

- tool-bootstrap-init: tools/init.ps1 now also has -InstallHooks (opt in, default off), which writes
  .claude/settings.json and copies Claude/hooks/. The card does not mention it. Nothing on the card is false, so it
  was left alone; a later card round could add it.
- rule-instruction-precedence still ranks "the task's context pack" sixth. The precedence policy still says so, and
  a pack still exists when one is built on request, so it stays true.
- Generated card pages (Knowledge/cards/*.md) were not rebuilt: build was out of scope for this fixer.
