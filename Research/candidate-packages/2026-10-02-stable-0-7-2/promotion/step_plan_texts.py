"""Texts the owner approved for release 0.7.2 on 2026-10-02 (chat: "yes go ahead with the 3 changes", then "both
yes" to the lead adding them): the living step plan practice, sourced from Anthropic's engineering post and one
observed multi week run (workstreams/2026-09-27-agent-knowledge-layer/artifacts/plan-flow/PROPOSAL.md and
SOURCE-RESEARCH.md); every quote below was rechecked word for word against the live page on 2026-10-02.

Kept apart from build_payload.py so the release evals can check each text on its own.
"""

SOURCE_TITLE = "Effective harnesses for long-running agents"
SOURCE_URL = "https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents"
SOURCE_ID = "claude-v1-anthropic-com-engineering-effective-harnesses-for-long-running-agents"

# Each quote is under 15 words and appears verbatim on the page (rechecked 2026-10-02).
QUOTES = [
    "edit this file only by changing the status of a passes field",
    "It is unacceptable to remove or edit tests",
    "work on only one feature at a time",
    "Read the git logs and progress files to get up to speed",
]

HANDOFF_SECTION = f"""
## Living step plan

Checked against "{SOURCE_TITLE}" (Anthropic Engineering, Justin Young, 26 Nov 2025, {SOURCE_URL}) on 2026-10-02. The post reports no measured result; the second list comes from one observed multi week initiative, not from a measurement.

Apply when one piece of work runs across many sessions or agents.

What the source recommends:

- The first session sets up the working environment: a script that starts it, a progress log of what agents have done, and a first commit.
- The work is a list of required items, each with its steps and a field saying whether it passes. Agents change only that field ("{QUOTES[0]}"), and never weaken a check to make an item pass ("{QUOTES[1]}").
- Every session starts the same way: check where it is, "{QUOTES[3]}", then pick the highest priority item not yet done.
- One item at a time (the post: "{QUOTES[2]}"); verify it end to end before marking it done, and end each session with the work in a clean state, fit to merge.

What one observed run added, with the drift it showed:

- One plan file holds a Now line naming the single current step. Read it first in every session and update it whenever the step changes; in that run it drifted to point at a step already done.
- Statuses come from a small fixed set, and done needs evidence from a run made after the change, never a report that something passed.
- Work that arrives outside the plan becomes a step, or a change log row naming who approved it, before it is done; in that run two days of work sat outside any step.
- The plan is read by every session, so it never holds anything some sessions must not see, such as an expected answer or a sealed result.
"""

WORKSTREAM_OLD = "- a log of what is done, what is in progress, what is left; decisions made and why; open questions;\n"
WORKSTREAM_NEW = ("- a log of what is done, what is in progress, what is left; decisions made and why; open questions;\n"
                  "- each decision with an id, who made it and when, and what would reopen it; a reversed or rejected "
                  "idea stays in the record with its reason, never deleted;\n")

REGISTRY_NOTE_ADD = (" [2026-10-02] Re-read for release 0.7.2: source of the Living step plan section in "
                     "Core/knowledge-modules/session-handoff.md (initializer session, feature list changed only "
                     "through its passes field, tests never removed or edited, the same start of every session, one "
                     "feature at a time, clean state). Qualitative: it reports no measured result. Quotes rechecked "
                     "word for word.")
REGISTRY_TOPICS_ADD = ["long-running", "planning", "handoff"]


def registry_entry(old: dict) -> dict:
    """The existing entry with last_checked, next_check, topics and notes updated; id, url and the rest kept."""
    new = dict(old)
    new["topics"] = list(old.get("topics", [])) + [t for t in REGISTRY_TOPICS_ADD if t not in old.get("topics", [])]
    new["last_checked"] = "2026-10-02"
    new["next_check"] = "2026-10-09"
    new["notes"] = old.get("notes", "") + REGISTRY_NOTE_ADD
    return new
