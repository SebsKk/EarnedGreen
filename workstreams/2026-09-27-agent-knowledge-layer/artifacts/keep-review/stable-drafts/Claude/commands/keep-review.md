---
description: Run the keep review, so only cards, skills and practices the current model still needs stay in Earned Green
---

PROMOTED COMMAND CONTENT, kept at `Claude/commands/keep-review.md` because `tools/promote-candidate.ps1`
does not write into `.claude/commands/`. To use it as `/keep-review`, the owner copies this file into
`.claude/commands/keep-review.md` (see `Claude/commands/README.md`).

Run it when a new flagship model arrives, once a quarter otherwise, or when the same failure shows twice in
real work. The process is in `Core/knowledge-modules/keep-review.md` (the Stable page) and `Knowledge/AUTHORING.md`,
"Keep review" (the card side).

1. Plan. From the Earned Green checkout root, with the model the review judges for and the last review's
   folder (or `none` the first time):

   ```
   python -B awbp/awbp.py knowledge review --model <model id> --since <last review folder or none> --out <workstream folder>/keep-review-<YYYY-MM-DD>
   ```

   Report its summary line and the first rows of `REVIEW.md` (items with a signal come first).
2. Draft. One session follows `DRAFTER-BRIEF.md` in that folder and writes `verdicts.json`.
3. Check. A fresh session that did not draft follows `CHECKER-BRIEF.md` and writes `check.json`.
4. Report to the owner: per verdict kind, how many items and which; every disagreement between drafter and
   checker; every item another repository or the hosted service uses, with the regression test it needs.

Hard rules for this command:

- The review changes nothing: no card, Core file, code or skill is edited here. Applying verdicts is a
  separate change: cards through a card round and its re-audit, code, Core and the skill through one Stable
  candidate the owner approves.
- No measurement campaign. What the repository already measured is never re-run; a small check is at most 3
  runs in the whole review, its decision rule written first.
- Safety, security, cost, spend and verification controls stay unless something else enforces the same thing.
- Do not commit or push.
