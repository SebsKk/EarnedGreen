# Loop Control

Before starting an autonomous loop, create a loop manifest containing:

- objective and immutable non-goals,
- measurable completion check,
- progress signal,
- maximum turns, time and cost where available,
- repeated-failure and no-progress limits,
- kill switch,
- allowed actions and isolation boundary,
- escalation conditions,
- checkpoint and evidence paths.

The generator does not grade its own subjective work for high-risk tasks. Use deterministic graders first and an independent fresh-context evaluator where judgment is required. Stop on completion, budget, no progress, repeated failure, required new authority or unsafe uncertainty.

These controls bound cost, risk and authority; they are not a correctness claim. Release 0.6.0 retracted the correctness-lift claims for verification loops on in-context tasks. The measured exception is release 0.6.2's forcing loop over a frozen suite of diff-derived predicates, on its two measured-hard families (`Core/knowledge-modules/verification-loop.md`).
