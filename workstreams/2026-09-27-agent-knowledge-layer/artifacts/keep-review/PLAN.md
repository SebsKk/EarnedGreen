# Keep review: step plan

Now: done. Only the owner's commit and push of the after promotion changes remains.

Owner rulings, 2026-10-03:
- D1. Review, retire, keep or change becomes a common process the owner can launch on the repo, so only useful cards, skills and practices stay.
- D2. No re-testing of what is already measured. This overrides the CAPABILITIES.md line that the gate is worth benchmarking.
- D3. All Stable removals ship as one batched candidate now.
- D4. Security rules: hooks keep enforcing what a hook can enforce; the approval rules a hook cannot enforce load in every task (basics placement or the core rules). Read from "yes to all".
- D5. Where a change touches another repo (the AI platform), test fully and show no regression, or better.

Statuses: todo, doing, done (with the run that proves it), blocked (with who unblocks).

| Step | What | Done when | Status |
|---|---|---|---|
| S1 | `knowledge review`: inventory of every card, skill, Core module, MCP tool, harness command and hook, with its evidence and last review; writes a drafter brief and a checker brief to its own folder, changes nothing | tests green, bug put back caught, run on the repo | done: awbp/keep_review.py, `knowledge review`; test_keep_review 35/0, 6 of 6 bugs put back caught on copies; run on the repo: 271 items |
| S2 | Card fields: status `retired` (true but no longer needed), optional `last_review`, `measured_on`, `retire_when`; checklist C14 and hint H10 in AUTHORING.md and knowledge.py | knowledge check 0, test_knowledge green | done: check 215/0, test_knowledge suites 238/0 |
| S3 | Command content Claude/commands/keep-review.md and a procedure card | card re-audited independently | done: Claude/commands/keep-review.md promoted in 0.7.3; card procedure-keep-review written, re-audited (PASS, lows applied), current |
| S4 | First review pass: the 25 rows checked by a fresh reader against the files | verified verdict list in this folder | done: first-pass-verified.json, 41 entries, 34 held, 7 changed (11b, 12b, 12c, 14b, 15b, 15c, 20c), with apply conditions for S6 |
| S5 | Hosted baseline: every hosted tool's answers and the AI platform's own checks recorded before any change | baseline files in this folder | done: hosted-baseline/ (61 answers, repeat run identical; AI platform checks 7 of 7 pass; searcheval --full not run, paid) |
| S4b | First keep review of every item (review-2026-10-03): 6 drafters, 4 checkers | card-decisions.json, noncard-decisions.json | done: 287 items; cards 156 keep, 16 change, 13 supersede, 13 retire (2 low value checks kept); non-card 69 keep, 15 change, 1 retire (eg_route_task), 1 deprecate (awbp author); every checker disagreement was on the safe side and applied |
| S6 | Apply the verified verdicts in EarnedGreen (code, cards, docs) | run_all green, knowledge check 0 | done: cards (201 to 175 current), awbp author deprecated, admit opt in, lite evidence demands dropped, MCP descriptions, propose removed with a floor warning in declare, skill shortened, CAPABILITIES counts and the gate benchmark ruling; re-audits fixed every high and medium; a pre-existing admit defect (errors read as assertions, unittest and pytest) fixed with test_admit_error_red (16/16, 4 bugs put back caught); check 215/0; run_all 5,423 checks 0 failed, only the tracked files row (owner git add) |
| S7 | Stable candidate 0.7.3, one batch (Core page, rules, startup, bootstrap, CAPABILITIES line, security delivery) | blocking evals pass, owner approves | done: owner commit f5a8789 pushed with one time permission; owner approved; promoted 2026-10-03, release gate passed, Stable 0.7.3; after promotion steps done (test edits, 25 re-quotes, 157 claims re-read, 3 protected cards rewritten, re-audits to no open medium) |
| S8 | Hosted after: same answers or a stated better one, AI platform checks no worse; live check after the owner pushes | comparison file, no unexplained difference | done: live service serves the pushed bundle (catalogue hash 1cc9c170f67580c5, 4 pages, 122 portable, 175 current) and the new descriptions; AI platform checks after 7 of 7, same as before; 0.7.3 reaches the service with the next push |

Change log (work outside the plan):
- 2026-10-03: the S4 checker found PROTECTED_NAMES missed spend, release and verification controls; added them and tools/*.ps1 scripts as review items (test I5b). CAPABILITIES.md:96 says 34 MCP tools, code has 36: fix in S7.
- 2026-10-03: the S7 drafter added tools/preflight.ps1, Claude/templates/settings.json, Evals/test-security-hooks.ps1 (13 cases), START-HERE.md and Setup/earned-green.md to the batch, and raised module budgets by one so lite keeps verification-evidence with security-boundaries always on.
