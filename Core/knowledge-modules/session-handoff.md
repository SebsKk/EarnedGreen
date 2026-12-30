# Session Handoff

Persist only high-signal state:

- objective and active requirement IDs,
- completed changes,
- decisions and rejected approaches,
- evidence and failed checks,
- blockers and unresolved risks,
- exactly one next action.

Do not store private chain-of-thought. Raw transcripts are diagnostic artifacts, not primary project memory. Use event-driven checkpoints at meaningful state changes rather than logging every tool call into the repository.

For substantive feature, process or product work, this high-signal state lives in a durable per-feature **workstream** kept current as the work happens — see `Core/policies/workstream-logging.md`. Session-handoff is *what* to persist; the workstream is the durable record it lives in.

## Living step plan

Checked against "Effective harnesses for long-running agents" (Anthropic Engineering, Justin Young, 26 Nov 2025, https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) on 2026-10-02. The post reports no measured result; the second list comes from one observed multi week initiative, not from a measurement.

Apply when one piece of work runs across many sessions or agents.

What the source recommends:

- The first session sets up the working environment: a script that starts it, a progress log of what agents have done, and a first commit.
- The work is a list of required items, each with its steps and a field saying whether it passes. Agents change only that field ("edit this file only by changing the status of a passes field"), and never weaken a check to make an item pass ("It is unacceptable to remove or edit tests").
- Every session starts the same way: check where it is, "Read the git logs and progress files to get up to speed", then pick the highest priority item not yet done.
- One item at a time (the post: "work on only one feature at a time"); verify it end to end before marking it done, and end each session with the work in a clean state, fit to merge.

What one observed run added, with the drift it showed:

- One plan file holds a Now line naming the single current step. Read it first in every session and update it whenever the step changes; in that run it drifted to point at a step already done.
- Statuses come from a small fixed set, and done needs evidence from a run made after the change, never a report that something passed.
- Work that arrives outside the plan becomes a step, or a change log row naming who approved it, before it is done; in that run two days of work sat outside any step.
- The plan is read by every session, so it never holds anything some sessions must not see, such as an expected answer or a sealed result.
