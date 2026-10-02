# Source research: the living plan method used in the BattleVerse bid

Date: 2 Oct 2026. Research only. Nothing in Core, Knowledge, Research or the BattleVerse folders was changed. No paid API call. Companion to `PROPOSAL.md` in this folder.

## Summary

- **The source the BattleVerse agent named** is Anthropic's engineering post "Effective harnesses for long-running agents" (Justin Young, 26 Nov 2025), https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents . It is cited, with the Claude Code best practices, memory and hooks pages and two other Anthropic engineering posts, in `workstreams/battleverse-oc1/artifacts/research-2026-09-26/RESEARCH-demo-replay-and-agent-harness.md`, section 3 "Keeping a Claude-driven, multi-session build on track". The plan files themselves do not cite it; the link runs plan file, then log entry of 26 Sep, then that research file.
- **How the plan applied it:** a "Now" box read first every session, a fixed status set where DONE needs evidence, a change log with an approver, and (in the build repo) a JSON requirement ledger with a separate status file, a "read first every session" line, a protected test set, and "update HANDOFF.md before ending any session" enforced by a Stop hook. That is the post's progress file, JSON feature list, start of session routine and clean end state, translated from one coding agent to a multi week initiative.
- **Sourcing path:** a URL can never be a claim source (`source_problem` accepts only repo relative paths, `Research/` is forbidden, and C12 bans links in card text). The working path, already used once in release 0.6.8, is: refresh the registry entry through a candidate's `source-registry.patch.json`, add a short Core section that states the method with a "Checked against <title> (<url>) on <date>" line, promote it with `tools/promote-candidate.ps1 -Approve` under REQ-EVAL-003 as a documented risk reduction, and let the card quote that Core section and the release note.
- **Draft card:** "Run a long agentic task from one living plan file", five do items, check and limits below, each statement tagged A (Anthropic source) or B (the one BattleVerse run).

---

## 1. Where the BattleVerse agent named the method and its source

All paths are relative to the folder that holds the repositories.

### 1.1 The request and the answer (workstream log)

`workstreams/battleverse-oc1/battleverse-oc1.md`, entry of 26 Sep 2026:

- line 186: "he wants a plan format that keeps Claude on track across context resets"
- line 195: "Three research agents' findings are condensed in artifacts/research-2026-09-26/RESEARCH-demo-replay-and-agent-harness.md:"
- line 200: "long-running agent harness evidence"
- line 206: "the plan format (short north star, JSON ledger, protected tests, anti-hard-coding checks, regression guards, handoff, fresh-context reviewer)"
- line 213 (owner follow up, same day): "an operation plan with status tracking before any execution"

### 1.2 The cited source (research file)

`workstreams/battleverse-oc1/artifacts/research-2026-09-26/RESEARCH-demo-replay-and-agent-harness.md`, section "3. Keeping a Claude-driven, multi-session build on track", subsection "Anthropic's own mechanisms" (lines 116 to 136):

- line 117: "**Long-running agent harness** https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents"
- line 118: "An initializer session sets up `init.sh`, a progress file and a git baseline."
- line 119: "A JSON feature list with a `passes` flag. JSON is tampered with less than Markdown, though that is a qualitative observation."
- line 120: "One feature per session."
- line 121: "A start-of-session routine: read the progress file, git log and feature list, then run an end-to-end test before new work."
- line 122: "End-to-end testing the way a user would. Compaction alone was not enough."
- line 123: Harness design for long-running apps, https://www.anthropic.com/engineering/harness-design-long-running-apps (planner, generator, separate skeptical evaluator; per chunk "done" contracts in files; context resets beat compaction)
- line 127: C compiler with parallel Claudes, https://www.anthropic.com/engineering/building-c-compiler (near perfect checker, CI regression gates, progress files)
- line 132: Claude Code best practices https://code.claude.com/docs/en/best-practices , memory https://code.claude.com/docs/en/memory , hooks https://code.claude.com/docs/en/hooks (runnable pass or fail check, short CLAUDE.md, hooks enforce while CLAUDE.md advises, scope the reviewer)

The same file also cites non Anthropic evidence that shaped the plan (ImpossibleBench: read only tests stop test editing; METR; context rot) and the owner's own Earned Green 0.6.7 findings. So the plan format is Anthropic's harness method plus Earned Green's regression guard and independent grader findings, not Anthropic alone.

### 1.3 Session memory

The owner's agent memory folder has no mention of the harness post, a progress file, a feature list or context engineering. `battleverse-oc1-application.md` says only that the bid "runs from OPERATION-PLAN.md" (index line) and that spend is "capped in the harness" (line 22). The source is recorded only in the workstream files above.

### 1.4 How the plan file applied it

`workstreams/battleverse-oc1/OPERATION-PLAN.md` (v1.8, 205 lines) does not cite Anthropic; it records the harness as owner decision 5 (line 38): "The harness: north star, JSON ledger, protected tests, anti-hard-coding checks, regression guards, handoff file, fresh-context reviewer".

Structure: header (version, date, deadline, target date with buffer, links to the why document and the log); "How this plan is used (rules)"; a "Now" box (current step, next single action); decisions in force with their source; phases 0 to 8, each a table of steps (ID, step, who, depends on, hours estimate, status, evidence); gates; an hours ledger; a change log (date, what, why, approved by), newest first.

Rules, quoted:
- line 10: "**Claude reads the \"Now\" box first** in every session, then the next step. Claude never works on anything that is not a step here."
- line 11: "**Status values:** TODO · DOING · DONE (with date and evidence) · BLOCKED (with reason) · DROPPED (with reason). A step is DONE only with evidence: a file, a table count, a test result or an owner decision."
- line 12: "Skipping or reordering a step needs a change-log entry."
- line 13: "any change to a step, date or scope is written in the change log (date, what, why, who approved). Scope changes need the owner's approval."
- rule 6 (Earned Green): a green anyone reports is not evidence; a fresh session or the owner re-runs the one check command.

Update practice: each meaningful change raises the version and adds a change log row (v1.5 to v1.8 between 28 Sep and 2 Oct); scripted updates live in `artifacts/plan-updates/update_<date>.py`.

The build repo carries the code side of the method, `BattleVerseDemo/CLAUDE.md`:
- line 5: "Read first, every session: `HANDOFF.md` (where we are, the next single action), then `ledger/requirements.json` and `ledger/status.json`." (the post's start of session routine and progress file)
- `ledger/requirements.json` is protected; `ledger/status.json` is editable with statuses todo, doing, passing, done, deferred and an evidence string (the post's JSON feature list with `passes`, split so the definitions cannot be edited)
- rule 2: tests and ledger definitions are protected by a hook and deny rules (the post's "do not remove or edit tests", made mechanical)
- line 11: "**Never grade your own work.** A requirement is done only when its acceptance check passes and an independent reviewer (fresh context) agrees"
- line 18: "**Update `HANDOFF.md` before ending any session.** The Stop hook reminds you when checks fail or the file is stale"

What drifted in the one run (from `PROPOSAL.md` section 1.4 in this folder, not re-verified here): the Now box and plan cells went stale for about two days (change log v1.7: "the plan cells were two days stale"), the hours ledger lagged, and new owner requests arrived faster than plan edits. One independent fact found while checking: on 30 Sep the agent set three statuses to passing after the last full run and reported 48 passing while 2 failed (log line 557), which is exactly why "a reported green is not evidence" became a rule.

---

## 2. The Anthropic source

### 2.1 Primary: "Effective harnesses for long-running agents"

- URL: https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- Publisher: Anthropic, Engineering blog. Author: Justin Young. Published 26 Nov 2025. Read 2 Oct 2026.
- Kind of evidence: qualitative engineering report from building web apps with a two prompt harness (an initializer agent, then a coding agent). No measured rates or comparisons.

Short quotes (each under 15 words; read through the fetch tool, so recheck wording before any Core text quotes them):

| Point | Quote |
|---|---|
| Compaction is not enough | "Compaction isn't sufficient" |
| Initializer creates the record | "a claude-progress.txt file that keeps a log of what agents have done" |
| Why JSON for the feature list | "less likely to inappropriately change or overwrite JSON files compared to Markdown" |
| Do not weaken the list | "It is unacceptable to remove or edit tests" |
| One thing at a time | "work on only one feature at a time" |
| Pick the next item | "choose the highest-priority feature that's not yet done" |
| Done needs testing | "Only mark features as 'passing' after careful testing." |
| Start of session | "Read the git logs and progress files" |
| Failure mode 1 | agents "try to do too much at once" (paraphrase around a short quote) |
| Failure mode 2 | later agents "declare the job done" prematurely |
| Its own limit | "this demo is optimized for full-stack web app development" |

Summary in my own words: the first session sets up an environment script, a plain progress log, an initial commit and a long JSON list of end to end features all marked failing. Every later session starts by checking where it is, reading the progress log and recent commits, reading the feature list, starting the environment and running a basic end to end test, then picks the most important unfinished feature and works on it alone. A feature is flipped to passing only after testing it the way a user would. Each session ends with the code in a state fit to merge, a commit with a descriptive message and a progress note. The post names two failure modes it fixes: trying to do everything at once and leaving half done work, and declaring the whole job finished too early. It leaves open whether one general agent or several specialised agents work better, and says the setup was tuned for web apps.

### 2.2 Supporting: "Best practices for Claude Code"

- URL: https://code.claude.com/docs/en/best-practices (Claude Code documentation, Anthropic). Undated page; read 2 Oct 2026.
- Quotes: "Give Claude a check it can run" ; "Unlike CLAUDE.md instructions which are advisory, hooks are deterministic" ; "write a complete spec to SPEC.md" ; "Once the spec is complete, start a fresh session to execute it." ; "A reviewer prompted to find gaps will usually report some".
- Summary: give the agent a pass or fail check and have it show evidence, not claim success; gate the stop with a Stop hook when the run is unattended; keep CLAUDE.md short; write a self contained spec to a file and execute it in a fresh session; use a fresh context reviewer but scope it to correctness.

Both pages are already in the registry (section 3.3). The other two posts the research file cites (harness design for long-running apps; building a C compiler) were not re-read for this note.

---

## 3. How an outside source can back an Earned Green card

### 3.1 What the validator accepts

- `Knowledge/AUTHORING.md`, "Where a card's authority comes from": authority runs `Runtime/stable/manifest.json`, then `Core/`, then code, then other documents; `knowledge check` refuses claims quoting `Research/`, `workstreams/`, `Evals/runs/`, `Shared/`, `Knowledge/` or the two operating contracts.
- `awbp/knowledge.py`, `FORBIDDEN_SOURCE_PREFIXES = ("Research/", "workstreams/", "Evals/runs/", ".git/", "Knowledge/", "Claude/OPERATING_CONTRACT.md", "Codex/OPERATING_CONTRACT.md", "Shared/")`. `source_problem()` also rejects any path that is absolute or contains `..`, so a URL is never a claim source; the quote must sit verbatim at a locator (heading) in a repo file and is hashed per section (C1, C2).
- C12 and `LINK = re.compile(r"(?i)(https?://|\]\()")`: no links in card text outside claim sources. The card cannot carry the Anthropic URL; the Core section can.
- Strengths: `rule` and `procedure` allow `stable-rule` or `mechanism`; `lesson` only `operational-lesson`; `finding` and `dead-end` also allow `external` (one existing card, `finding-external-calibration-gates`, uses it, quoting `BENCHMARKS.md`).

### 3.2 The registry is discovery, not authority

- `Research/sources/registry.json` (schema with `id, title, url, type, tier, status, topics, last_checked, next_check, notes`; 96 sources). `Research/sources/README.md`: research proposes new URLs in a candidate's `source-registry.patch.json` and never edits the stable registry directly; official docs are tier 1.
- The registry lives under `Research/`, so a registry entry alone can never be quoted by a card.
- The 0.7.1 candidate (`Research/candidate-packages/2026-09-29-stable-0-7-1/source-registry.patch.json`) added nothing: `"add": [], "update": [], "retire": []`, note "No external source is cited." Sources were last merged in release 0.6.8 (registry 21 to 96 by applying three candidates' patches via `promotion/build_registry.py`).
- `tools/promote-candidate.ps1` requires `source-registry.patch.json` among the package files and runs the release gate at `-Approve` (with `-ApprovedBy`).

### 3.3 State of the two Anthropic entries today

| id | url | status | last_checked | next_check | problem |
|---|---|---|---|---|---|
| `claude-v1-anthropic-com-engineering-effective-harnesses-for-long-running-agents` | the harness post | active, tier 1 | 2026-07-30 | 2026-08-06 | overdue; placeholder title "Claude v1 discovery: ..."; topic only `claude-v1-discovery`; notes cover a model version question, not the method |
| `anthropic-claude-code-best-practices` | best practices page | active, tier 1 | 2026-09-20 | 2026-09-27 | overdue |

### 3.4 The precedent

Release 0.6.8 added "Claude Code permission rules" to `Core/knowledge-modules/security-boundaries.md` with the line "Checked against [Configure permissions](https://code.claude.com/docs/en/permissions) on 2026-09-26." The release note says it was "Promoted under REQ-EVAL-003 as a documented risk reduction." The card `rule-claude-code-permission-rules-use-edit-read` (strength `stable-rule`) quotes that Core section three times and the release note once. REQ-EVAL-003 (`Objectives/active/OBJ-20260712-agentic-work-best-practices.json`): "No rule, module, hook or harness complexity is promoted unless evals show benefit or a documented risk reduction"; acceptance asks for an impact hypothesis, an A/B result or safety proof, and that regressions block promotion.

### 3.5 The exact path for this card

1. **Candidate package** (`Research/candidate-packages/<date>-<slug>/`) with the files `promote-candidate.ps1` requires. Its `source-registry.patch.json` puts both entries under `update`: real title ("Effective harnesses for long-running agents"), publication date in notes, topics (`long-running`, `handoff`, `planning`, `verification`), new `last_checked` and `next_check`. No `add` is needed.
2. **Proposed Core change** in the same package: a short section, for example "Long-running work: one living plan" in `Core/knowledge-modules/session-handoff.md` (the module that already says what to persist), stating the method in plain sentences and opening with "Checked against Effective harnesses for long-running agents (Anthropic, 26 Nov 2025, <url>) on <date>." Sentences that come only from the BattleVerse run go in a separate, labelled line or stay out of Core and live only in the release note.
3. **Router trigger** in `Router/catalog/modules.json` (for example "plan file", "multi session", "Now box") with a routing probe, as 0.6.8 did for permissions.
4. **Promotion** with `tools/promote-candidate.ps1 -Approve -ApprovedBy <owner>`, under REQ-EVAL-003 as a documented risk reduction (impact hypothesis: fewer premature done claims and less lost state across sessions; safety: no gate is weakened). The release note `Runtime/stable/release-notes/<version>.md` states the source and states that the additions beyond it come from one observed run.
5. **Card**: `knowledge new`, status `candidate`; claims quote the new Core section (locator = its heading) and the release note; strength `stable-rule` for a `procedure` (the 0.6.8 precedent). Run `knowledge check`, a re-audit, then the lead sets it `current`. If the owner prefers it as a `lesson`, the strength must be `operational-lesson` and the Anthropic part becomes context in limits.

Overlap to resolve first: `rule-keep-state-resumable` (current) already covers what a checkpoint holds and "exactly one concrete next action". The new card covers the forward plan, the start ritual, one step at a time and evidence gated done; it should link to that card, not repeat it.

---

## 4. Draft card

Tags: **[A]** stated in the Anthropic harness post (or best practices page, marked A-BP); **[B]** seen only in the one BattleVerse run.

**Title:** Run a long agentic task from one living plan file

**When:** a task that runs across several sessions or context resets, or long enough that the agent will lose its working memory before it finishes.

**Summary:** Keep the whole task in one plan file the agent reads first and updates last: what the goal is, which step is current, every step with a status and its evidence. A new session then picks up from the file instead of from memory, and nothing is called done until a check shows it. [A for the progress record, feature list and session routine; B for the single plan file holding all of it]

**Do:**
1. Before the first step, write the plan file: a short goal, a "Now" line naming the current step and the single next action, and a numbered list of steps, each with a status and an evidence field, all starting as not done. Keep the step list in a structured format such as JSON when tools check it. [A: feature list all failing at start, JSON resists edits; B: the Now line, the evidence field]
2. Start every session the same way: read the Now line, the latest progress note and the recent changes, run a quick check that the existing work still passes, then take the most important step that is not done. [A]
3. Work on one step at a time and finish or block it before starting the next. Work that is not a step becomes a step, or a change log row, before it starts. [A: one feature at a time; B: the change log rule]
4. Use a fixed set of statuses: todo, doing, done, blocked with a reason, dropped with a reason. Mark a step done only after its check passes, and write what showed it: the command, file or count, and the date. Never delete or weaken a step or its test to make it pass; record any change to a step with why and who approved it. [A: only mark passing after careful testing, do not remove or edit tests; B: the five statuses, evidence named, change log with approver]
5. Before ending a session, leave a clean state: work that runs, step statuses current, the Now line moved on, a short progress note, and the work saved where the owner allows. [A: clean state, progress note, commit; B: update the Now line every session]

**Check:**
- A fresh session given only the plan file and the progress note can name the current step and the next action without the old conversation. [A: the purpose of the progress file; B: the test applied]
- Every step marked done names evidence that a rerun turns green now, not only when it was written. [A-BP: show evidence rather than asserting success; B: a reported green is not evidence]
- The Now line points at a step that is not done. [B: the drift seen]

**Limits:**
- The Anthropic method comes from one qualitative engineering report on building web apps; it gives no measured rates, and the post says its setup was tuned for that kind of work. [A]
- The extension to a single plan file for a whole initiative was seen in one multi week run, not measured. In that run the Now line and a time ledger went stale within days when updating them was a separate chore, so a check that reads the file beats a rule to keep it current. [B]
- A plan file keeps work in order; it does not make the work correct. Done still needs a check the agent did not write and, for important steps, a reviewer with fresh context. [A-BP for the reviewer; B]
- Where the owner keeps git to himself, "save" means leave the changes in the working tree and list them, not commit. [owner rule, not a source]

Notes for the author: the card text has no links, no subject words from the bid, and no dashes as punctuation. Before `knowledge new`, re-fetch the post and copy the quotes the Core section will carry, since the quotes above were read through a summarising fetch tool.
