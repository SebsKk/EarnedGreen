# Keep Review

The keep review asks of every card, skill, Core page, MCP tool, harness command, hook and command that Earned Green puts in front of agents whether the current model still needs it. Only what is still useful stays.

## When

- A new flagship model arrives.
- Once a quarter otherwise.
- The same failure shows twice in real work.

## Plan

From the Earned Green checkout, with the model the review judges for and the last review's folder (`none` the first time):

```
python -B awbp/awbp.py knowledge review --model <model id> --since <last review folder or none> --out <workstream folder>/keep-review-<YYYY-MM-DD>
```

It lists every item with its evidence and signals, writes `inventory.json`, `REVIEW.md`, `DRAFTER-BRIEF.md` and `CHECKER-BRIEF.md`, and changes nothing else. `Claude/commands/keep-review.md` runs the same steps as a command.

## Verdicts

- One session follows `DRAFTER-BRIEF.md` and gives each item a verdict: keep, change, retire or check.
- A fresh session that did not draft follows `CHECKER-BRIEF.md` and checks every verdict against the files.
- Only verdicts the checker agrees with are applied. Where the two differ, the safer verdict holds and the owner rules.

## Evidence, cheapest first

1. What the repository already measured on the item's own scope. It is never run again.
2. Common sense and outside sources: does the current model do this unaided?
3. Only for a check verdict, a small check: one real task with the item and once without, the decision rule written first, at most 3 runs in the whole review. A tie retires prose but keeps enforcement.

## Fixed rules

- Safety, security, cost, spend and verification controls stay unless something else enforces the same thing.
- Before a retire, name every dependent: code, tests, evals, cards and other repositories.
- A change to anything another repository or the hosted service uses ships only with a regression run of that path before and after, showing no loss.

## Applying verdicts

- A card changes or becomes `retired` through the normal card round and its independent re-audit.
- Code, Core pages and the skill change through one Stable candidate per review, with every removal in that one batch, and the owner approves its promotion.
- The review folder stays with its workstream; the next review takes `--since` it.
