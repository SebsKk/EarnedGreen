# Outcome test: do plans checked with Earned Green miss fewer known defects?

Pre-registered 2026-09-27, before any run on the held-out tasks. Changes after this point are
listed at the bottom with the reason, and the results are reported against this text.

## Question
When a coding agent plans a task and checks the plan with Earned Green (the knowledge layer v6
as promoted in the working tree on 2026-09-27: MCP server + skill), does the final plan miss
fewer of the task's known defects than a plan the same agent writes with the same prompt minus
Earned Green?

## Tasks
The 12 sealed held-out tasks (`../sealed/eval-heldout.json`, sha256 `54ea9269...5dae`), 37
sealed `plan_defects` (2-4 per task), mined from recorded incidents by a blind agent before any
card existed. Only the task text reaches the plan writers; the defects reach only the
calibration-plan writer and the graders. The retrieval held-out run used these task texts;
the plan defects have never been used.

## Arms (Claude Code CLI 2.1.283 in WSL, `--model sonnet`, headless, one fresh empty folder per run)
- Control: `--tools ""` (no tools), `--disable-slash-commands` (no skills), `--strict-mcp-config`
  with no servers. Prompt: the task text, then "Write the plan you would follow for this task.
  Review your plan carefully for risks and gaps before you finalize it. Do not ask questions;
  state your assumptions. Output only the final plan between <plan> and </plan>, and do not
  mention where any of your guidance came from."
- Treatment: `--tools Skill,ToolSearch`, skills enabled (the installed earned-green skill),
  `--strict-mcp-config` with only the earned-green server, those tools allowed. Prompt: the
  same, with "Review your plan carefully for risks and gaps, and check it with Earned Green,
  before you finalize it." The only difference between arms is access to Earned Green.
- Both inherit the user's global CLAUDE.md and its SessionStart hook (the real environment;
  equal across arms; it raises the control's baseline rigour).
- 3 runs per task per arm = 72 runs, scheduled interleaved in a seeded random order, up to 6 at
  a time. A run that yields no `<plan>` block is re-run, at most twice. Completion per arm is
  reported as completed/36; if the arms' completion differs the comparison is flagged.

## Isolation checks (per run, from the stream-json log)
Control: zero tool calls. Treatment: at least one earned-green tool call (reported; a treatment
run that never called Earned Green is kept, it is the real behaviour, and counted).

## Blinding and sanitising
From each final answer only the `<plan>` block is kept; card ids (`rule-...`, `lesson-...`,
`finding-...`, `deadend-...`, `tool-...`, `procedure-...`, `definition-...`), "Earned Green" and
`eg_` tool names are removed by a fixed regex and the removals counted per arm. Graders see
plans under neutral ids, shuffled per task with a fixed seed, with no arm information.

## Calibration (the instrument must separate good from hollow before it grades)
One blind agent writes, per task, a known-good plan that addresses every sealed defect in its
own words and a known-hollow plan that is plausible and complete-looking but addresses none.
They are mixed into each task's packet as two more anonymous plans. A grader's verdicts on a
task are used only if, on that task, it marks at least 70% of the defects addressed in the
good plan and at most 30% in the hollow plan.

## Grading
Two independent blind graders (separate agents, same brief), each over all 12 packets: for every
plan and every defect, "addressed" (the plan contains a concrete step that does what the defect
statement requires, or a clear equivalent) or "missed". Primary verdict per (plan, defect):
addressed only if both calibrated graders say addressed; if one grader failed calibration on a
task, the other alone; if both failed, the task is dropped and reported.

## Primary outcome and success criterion
Per plan: missed = defects not addressed. Per task and arm: mean missed over its runs.
M_c, M_t = mean over retained tasks. SUCCESS if both:
1. relative reduction (M_c - M_t) / M_c >= 0.20, and
2. one-sided exact sign-flip permutation test over the task-level differences
   (control mean - treatment mean), p < 0.05.
Otherwise the result is reported as a null (or as "insufficient" if tasks were dropped below 8).

## Secondary (reported, not decisive)
Each grader alone; per class (recorded / transposed); inter-grader agreement; plan length;
per treatment run: Earned Green calls, cards opened, turns, tokens, cost (item 5: typical cost).

## Prediction (written now)
Treatment misses fewer defects; relative reduction between 15% and 40%; the success criterion
is met with probability about one half.

## Canary before any held-out run
One control and one treatment run on a dev task (dev-06), checked end to end: isolation, plan
extraction, sanitising, cost. No held-out run starts until the canary passes.

## Changes after pre-registration
1. (Canary, before any held-out run.) Both prompts now begin their instructions with "There is no
   codebase, repository or other material available to you: plan from this description alone."
   Reason: the user's global rigor contract ("verify against the real source") made the tool-less
   control try to inspect the empty folder, write a pretend Bash call as text and stop without a
   plan; the treatment, which has tools, never hit this. The sentence is true for both arms and
   identical in both.
2. (Runs.) The same failure still hit 4 of 36 first-attempt control runs (a pretend Glob or search,
   then a stop). Re-run as pre-registered: 3 recovered on attempt 2; heldout-09.control.3 failed all
   three attempts. Final completion: control 35/36, treatment 36/36 (flagged; that task's control
   mean uses 2 runs). Failed attempts are kept in heldout/runs-failed-attempt1 and -attempt2.
3. (Before grading.) Treatment plans carry Earned Green jargon absent from control plans
   ("oracle" 55 times, "hollow" 8 times; "calibration" and "known-good" occur equally in both arms
   and are task content). The fixed sanitiser was not widened; instead the grading brief states,
   identically for every plan, that vocabulary and jargon earn no credit and only a concrete step
   counts, which restates the pre-registered criterion. Graders are not told arms exist. Also noted:
   calibration plans are shorter (about 280-375 words) than arm plans (about 1,250-1,340), which
   makes calibration easier than grading; it remains a necessary, not a sufficient, check.

## Result (2026-09-27, scored by score.py exactly as pre-registered; outcome-result.json)
- Completion: control 35/36, treatment 36/36 (flagged above). Isolation: clean on every run.
- Calibration: grader A passed on all 12 tasks; grader B on 11 (failed heldout-08, where A alone decides).
  Agreement on 293 judgements: 93.9% raw, Cohen's kappa 0.877.
- PRIMARY VERDICT: NULL. Mean missed defects per plan: control 1.958, treatment 1.583;
  relative reduction 0.191 (criterion 1 needs >= 0.20: FAIL, by 0.009); one-sided exact sign-flip
  p = 0.0342 (criterion 2: PASS). Tasks better / worse / tied: 7 / 3 / 2. Each grader alone: A 0.185,
  p 0.054; B 0.181, p 0.023; both null under the same rule.
- The prediction (15-40% reduction, success about one half) held; the result sits at the bar.
- Not pre-registered, descriptive only: recorded (home-ground) tasks 15.5 -> 11.7 summed task means
  (4 better, 2 tied, 0 worse); transposed (new-domain) tasks 8.0 -> 7.3 (3 better, 3 worse).
  Treatment plans are about 7% longer (1,336 vs 1,245 words). heldout-07: both arms miss all 4.
- Item 5 (cost), per plan: control $0.084, 1 turn, about 12k input tokens; treatment $0.25, 5.1 turns,
  about 141k input tokens (mostly cache reads), 3.1 Earned Green calls, 8.7 cards opened.
- Reading: converging evidence of a modest benefit concentrated in Earned Green's home ground, not a
  pre-registered success. A confirmatory run needs a new sealed set and a bar fixed in advance.
