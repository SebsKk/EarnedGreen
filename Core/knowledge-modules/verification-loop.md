# Verification Loop

Your work is verified by an independent check suite (`.agentic/check-suite.json`), not by your own claims. The suite is frozen: harness-authored checks and the loop budgets carry a digest, and weakening, removing or reconfiguring them fails the gate. You may add checks; you may never subtract.

Scope of the claim. The loop makes the gate's evidence independent of your claims; it is not by itself a measured source of correctness. Release 0.6.0 retracted every claim that verification loops, check authoring or admission gates improve correctness of new behaviour for frontier models on in-context tasks (measured null on two independent task families). The measured exception is release 0.6.2: this loop forcing a frozen suite of diff-derived relational predicates beat well-configured vanilla on two measured-hard families, 88.7 vs 33.3 on vextrum-era-v3-gen4 and 71.3 vs 43.0 on portal-insights-era-v1. Anywhere else, report what the loop checked and refused, and claim no correctness lift.

The loop: implement, then run the check from the repository (the runnable form is `python -B <earned-green>/awbp/awbp.py check`):

```
awbp check
```

Exit 0 means every independent check passes: run `awbp probe`, then the pre-submit gate. Exit 1 means failures remain: read `.agentic/loop-feedback.json`, fix the listed failures at their cause, and run the check again. Exit 5 means the loop stopped (iteration budget or no progress): stop mutating, checkpoint, and escalate to the owner with the remaining structured failures; do not try to exit the loop by editing checks. Exit 4 means the frozen checks were modified: restore them.

Check kinds you will meet:

- **acceptance** — a command that must exit 0 (frozen spec acceptance tests, public tests).
- **differential** — the same command runs on the pre-change baseline and on your workspace; every output difference must be covered by the declared expected changes. An unexpected diff is a silent regression: restore the behavior or, if the change is genuinely required by the task, say so to the owner — never widen the expectations yourself. An update the owner approves, with the new expected output taken from an independent source, is not weakening (`Core/runtime.md` rule 10).
- **symbol-sweep** — every file referencing a symbol you touched must be either changed by you or recorded in `.agentic/evidence.json` under `consumer_inspections` as `{"path": ..., "note": <what you verified>}` after you actually read it. An empty note does not count.
- **property** — an invariant over real data samples. If it fails, the requirement it encodes is real even if the task text never mentioned it: data is part of the spec.
- **finding** — an independent-verifier finding. It stays failing until `.agentic/finding-resolutions.json` names a command that proves the fix (re-executed by the harness) or records an explicit owner waiver. Prose never resolves a finding.
- **e2e** — the harness starts the app (`start`), waits for its `ready_url`, runs the `command` that drives it, and always tears it down; the command must run without a model.
- **derived** — mechanically derived predicates, such as the self-describing pins `oracle_cli` writes (they carry their own capture command), sha-pinned through the check's `files` list, with zero authoring calls.

The gate re-runs this entire suite itself at completion. A green loop report you wrote is not evidence; only the re-execution is.
