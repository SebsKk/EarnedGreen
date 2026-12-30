# Earned Green

## What it is

Earned Green is our guidance for agentic coding work: the lessons learned from past agent failures, the rules
they led to, and what we measured. About 170 cards, each one rule, lesson, measured finding, dead end,
procedure or tool. Every card says when it applies, what to do, how to check it was done and its
limits, and quotes its source word for word. A card becomes current only after someone who did not write it has
audited it.

An agent reads the whole catalogue while it plans, one line per card, marks each card yes, maybe or no for its
task, and opens the cards that apply. It then answers each opened card's checklist in its plan.

## When to use it

- Before building anything non trivial: a migration, a data job, a pipeline change, a new check, a release.
- When an agent is about to call work done, to see what it has not yet proved.
- When the tests pass but you are not sure the change actually works: passing tests prove only what they
  exercise.
- When choosing how to verify a change, so the checks come from evidence and not from habit.

It is guidance. It never overrides the repository's own rules or the person's instructions.

## How to use it

1. Connect your agent to the Agent Hub once; Earned Green's tools come with that connection.
2. Ask your agent to check the plan with Earned Green, or let it do so before a non trivial change.
3. The agent writes three to six ways the task could go wrong, reads every page of `earned_green__catalogue`,
   marks every card, opens every yes card and at most two maybes with `earned_green__get_cards`, and answers
   their checklists in its plan.
4. To run Earned Green's harness (checks the agent did not write, and a probe of whether the green is earned),
   clone the EarnedGreen repository: the harness runs on your own machine, in your repository.

## Limits

- Recall is measured, not perfect: blind agents opened cards stating about 84 percent of the guidance a task
  needed on our tuning tasks and 90 percent on a second set, and some irrelevant cards too.
- The catalogue grows with the cards; agents are told to read every page, and skimming loses guidance.
- Cards quote Earned Green's own sources; a measured finding holds only in the scope it states.
- The hosted service serves guidance only. Nothing here reads or changes your repository.
