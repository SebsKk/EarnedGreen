# Proposal: should Earned Green adopt the step plan way of working?

Date: 2 Oct 2026. Research and proposal only; no card, Core file or template was changed.

## Summary

Yes, in part. One method is new to Earned Green and meets the granularity rule: **working a long, multi session initiative from one living step plan** (a Now box read first, numbered steps with a fixed status set and evidence, a rule that work outside the plan becomes a step or a change log row first, and a change log that names who approved each change). Agents meet that moment in every initiative that runs for days and many sessions. Earned Green today covers the backward looking half (the workstream log, the handoff, the requirement ledger) but says nothing about a forward plan an agent must keep to.

The evidence is one run, and it shows both sides: the plan kept a long run on track and held DONE back until re-executed evidence existed, but the Now box, the hours ledger and the "only work on steps" rule all drifted within days. So the proposal is **one new lesson card**, written with the drift fixes built in, plus **three small additions** to existing cards. The decision operating system (decision classes, DRIs, premortems) should not be adopted. Everything needs an allowed source first: a short Stable addition (a release with a release note stating it is one observed run) and a plan template file in the repository.

## 1. The method, as used (subject matter removed)

Sources read: the master plan (version 1.7), the workstream log, and the source of truth sections 0, 12 to 15 and 22. Nothing about the subject of that work is carried here.

### 1.1 Structure of the plan

| Part | What it held |
|---|---|
| Header | version, date, deadline and a target date with buffer, links to the companion documents (source of truth for why, log for what happened) |
| Rules | seven numbered rules on how the plan is used (below) |
| Now box | two cells: the current step(s) and the next single action, plus open owner actions |
| Decisions in force | numbered decisions, each with its source (who, date, decision ID); open decisions listed under it |
| Phases 0 to 8 | each a dated phase with a table of steps: ID (P2.3), step text, who, depends on, owner hours estimate, status, evidence |
| Gates | dated gates, each with what must hold, kept in step with the decision register |
| Owner hours ledger | per session rows with a running total, plus an estimate per phase and a cap |
| Change log | date, change, why, approved by; newest first |

Status values were fixed: TODO, DOING, DONE (date and evidence), BLOCKED (reason), DROPPED (reason). DONE needed a file, a count, a test result or an owner decision.

### 1.2 Rules the agent followed

1. Read the Now box first in every session, then the next step. Never work on anything that is not a step.
2. A step is DONE only with evidence.
3. Steps run in order unless "depends on" allows parallel work; skipping or reordering needs a change log row.
4. Every change to a step, date or scope goes in the change log with who approved it; scope changes need the owner.
5. Owner hours go in the ledger, with a cap and a dated stop check (continue only if named conditions hold, otherwise choose between named exits).
6. Evidence rules taken from an Earned Green plan check: a reported green is not evidence (the owner or a fresh session re-runs the one check command at each gate), every number traces to a named query, zero rows is a failure.
7. Safety and spend: the owner does accounts, credentials and messages; paid runs start with a canary under a cap; restricted material stays out of build sessions.

Supporting habits seen in the log: plan edits were made by small update scripts with the previous version kept; each version bump has a change log row; within scope changes are marked "Claude, within approved scope" and scope changes carry the owner's name; the plan was mirrored into the company tracker and the change log says the mirror "must match it". The source of truth kept a decision register, a rejected and superseded register ("nothing is deleted") and a corrections log, and its rule was: record the decision or correction in the register first, then edit the affected part.

### 1.3 What the log shows worked

- **Plan before execution.** The owner asked for "an operation plan with status tracking before any execution"; version 1.0 was written and approved (step P0.4) before build work began.
- **Earned Green folded in early.** Version 1.2 applied an Earned Green plan check as named step changes (scripted acceptance, guards proven red, three runs per arm, scorer calibration), each traceable in the change log.
- **DONE held back until evidence.** An independent review found the build step's suite red after the agent had reported 48 passing. The log then says the two steps "stay DOING until it agrees"; they were set DONE only after a second review and the agent's own re-run. Rule 2 and rule 6 did their job.
- **Approvals are legible.** Eleven change log rows each name why and who approved; a fallback the approved spec already allowed is marked as within scope rather than passed off as owner approval.
- **Resumability.** A change log row records the owner's point that "a fresh session must not need the old chat" to know the case, and the plan was corrected to carry it.
- **Blockers named.** One step went to "DOING, blocked" with the external cause, and the Now box carried the probe to retry.

### 1.4 What the log shows failed or drifted

- **The Now box went stale inside the same file.** In version 1.7 the Now box still says to start the build set up step, while that step's row says DONE 30 Sep. A reader following rule 1 would be sent to finished work.
- **Plan cells went stale for two days** before a catch up version (the change log's own words: "the plan cells were two days stale").
- **The hours ledger was never kept.** It has one row, with hours "(owner to fill)". The cap and the stop check depend on it.
- **Work outside the steps.** On 1 and 2 Oct the log records several pieces of owner requested work (an independent red team, interview questions, a ten page report, a modelling change) with no step and no change log row; the plan's last change log row is 30 Sep, and a new start date for the next phase lives only in the log.
- **Two copies to keep in step.** The tracker mirror needed its own sync run; the plan does not say which copy wins.
- **The always read file leaked restricted content.** The red team found that the plan's "decisions in force" table held material the build sessions were meant never to see. A file every session reads first is the worst place for anything some sessions must not read.

Reading of the evidence: the structure helped most where a rule was checkable (DONE needs evidence, change rows need an approver). It drifted where keeping it was a separate chore (the Now box, the hours ledger) or where new owner requests arrived faster than plan edits. A card should therefore make the drift checks mechanical and make adding a step cheap, rather than forbid off plan work.

## 2. What Earned Green already says

| Element of the method | Earned Green today | Verdict |
|---|---|---|
| Log of done, in progress, left, decisions, open questions, files touched | rule-keep-a-workstream-log (Core policy workstream-logging, rule 8) | covered |
| One concrete next action; decisions and rejected approaches; blockers | rule-keep-state-resumable, rule-persist-signal-not-transcripts (session-handoff module) | covered as a handoff, not as a forward plan |
| IDs with evidence per requirement | rule-requirement-ledger, procedure-requirement-ledger | covered for requirements, not for work steps and their order |
| DONE only with evidence; reported green is not evidence | rule-no-completion-without-proof, rule-reexecution-not-reported-green, rule-verify-final-state | covered |
| Numbers trace to a query; zero rows is a failure | lesson-numbers-need-their-query, lesson-empty-result-is-not-a-pass, tool-fact-ledger | covered |
| Predictions, arms and stopping rules written before results | procedure-preregister-comparisons | covered for comparisons; a dated project stop check is not |
| Scope may grow but never silently shrink | tool-spec-synthesis (frozen spec rows) | covered for one task's spec only |
| Budget, kill switch, stop conditions | rule-bound-automation | covered for unattended loops only |
| Orient before the first edit, proportionally | rule-orient-proportionally | covered; it argues against heavy ritual on small work |
| Process added for correctness | deadend-scaffolding-no-correctness-lift, deadend-agent-transcribed-evidence | a warning: the plan must not be sold as a correctness lever, and hand kept status paperwork costs budget |
| Owner's preferred plan shape (phases, due dates, 2 to 5 bullets, done when check, status marks, not too granular) | the owner's feedback memory, not in Earned Green | not covered; the card must fit it |
| Now box read first; status vocabulary; off plan work becomes a step first; change log with approver; plan versioning | nothing | **new** |
| Decision register with reopen triggers | workstream log says "decisions made and why"; nothing on reopen triggers | partly covered |
| Decision classes, DRI, premortem, independent assessments | nothing | not proposed (section 3.3) |

The legacy reference file in Shared/ had a "Plan: the steps, checked off as you go" section, but Shared/ is reference only and cannot be quoted, and the stable Core dropped it.

## 3. Proposal

### 3.1 New card (one): work a long initiative from one living step plan

Proposed id `lesson-work-from-a-living-step-plan`, type lesson, status candidate, proposed strength operational-lesson. One moment: **an initiative will run over many sessions or days with many steps and an owner who approves scope, and the agent must pick each session's work and keep to it.** Agents meet it in every multi week build, migration, bid, research campaign or rollout; a single task or a one session change does not need it (that is the requirement ledger's moment).

Draft text, in the card's own fields:

- **title:** Work a long initiative from one living step plan, and keep it current
- **applies_when:** an initiative will run over many sessions or days, with many steps, dates and an owner who approves scope, and each session must pick what to work on next and keep to it
- **do:**
  1. Before execution, write one plan the owner approves: phases with due dates, each with a few numbered steps and a "done when" check; a Now box at the top with the current step and the next single action; the decisions in force, each with who decided and when.
  2. Start every session by reading the Now box, then the step it names.
  3. Give every step one status from a fixed set: to do, doing, done (date and evidence), blocked (reason), dropped (reason). Done needs evidence a fresh reader can re-run or open.
  4. When work arrives that is not a step (an owner request, a finding, a fix), add it as a step or a change log row before doing it. Changes to scope or dates name who approved them; changes inside approved scope say so.
  5. After each step closes, in the same edit: set its status and evidence, move the Now box, and add a change log row if anything changed. Bump the plan's version and keep the previous one.
  6. Keep one copy authoritative; any tracker mirror is generated from it.
  7. Keep the plan readable by every session that works on it: anything some sessions must not see (sealed answers, secrets, personal data) lives elsewhere and the plan names only where.
- **check:**
  - mechanical: every step named in the Now box has status to do, doing or blocked, never done or dropped.
  - mechanical: every dated entry in the workstream log since the plan's last version maps to a step ID or a change log row.
  - judgement: a fresh session reading only the plan can name what to do next and why.
- **limits:**
  - Observed in one multi week initiative, not measured: it kept work in order and held done back until evidence existed, but the Now box, a time ledger and the "only steps" rule drifted within days when edits were a separate chore.
  - It manages scope and order; it is not a correctness lever (deadend-scaffolding-no-correctness-lift). Size it to the work (rule-orient-proportionally): a single task needs only its requirement ledger.
- **related:** rule-keep-a-workstream-log, rule-keep-state-resumable, rule-requirement-ledger, procedure-preregister-comparisons, rule-orient-proportionally (both ways).

Not in the card on purpose: the hours ledger (never kept in the run; when a time budget matters, a dated stop check with written continue conditions is the part worth keeping, and it can go in do item 1 as "a dated stop check, if the owner sets a budget"), wide step tables (the owner rejected granular task tables; phases with done when checks fit both his format and the method), and the decision operating system.

**How to source it.** Card claims may not quote workstreams/, Research/, Shared/ or Knowledge/. Two allowed sources are needed, and both are Stable changes:

1. **A short Core addition**, preferably a section "Living step plan" in `Core/knowledge-modules/session-handoff.md` (the forward half of the handoff), or a new module `Core/knowledge-modules/step-plan.md` if the router should select it separately. It states do items 1 to 7 as practice. This is a Stable change and needs a release.
2. **The release note** for that release (`Runtime/stable/release-notes/<version>.md`) stating the origin in neutral words: adopted from one observed multi week initiative, not measured, with the drift points of section 1.4. The card's limits quote this note, so the single run label is sourced and the strength stays operational-lesson, not stable-rule or measured.
3. **Optionally, a template** in the repository (for example `Claude/templates/STEP-PLAN.md`, or a neutral `Setup/templates/` folder) with the Now box, the phase and step layout, the status set and the change log, so do item 1 can name a file every checkout has (checklist C13). A template is a document, the lowest authority, so it supports the "how" claims only.

The two mechanical checks could later become a small script (Now box against statuses; log dates against plan version), which would let a future card cite code and run as a real check rather than a judgement. That is a separate, later item and is not required for the card.

If, after a release, a second initiative uses the plan and its drift checks pass, the card can be re-labelled from that second record; until then it stays a one run lesson.

### 3.2 Additions to existing cards

| Card | Exact addition | Source it needs |
|---|---|---|
| rule-keep-a-workstream-log | In do item 2, after "decisions and why": "each decision with an ID, who made it and when, and what would reopen it; a reversed or rejected idea stays in the record with the reason, never deleted." | a sentence in `Core/policies/workstream-logging.md` (Stable change, can ride the same release as 3.1). The session-handoff module already says "decisions and rejected approaches", which sources the rejected half today. |
| lesson-keep-checks-hidden-from-compared-arms | One example in summary or limits: "The leak can sit in the project's own plan or log: a file every session reads first is the worst place for an expected answer." | a line in the same release note (one observed case, found by an independent review). Without that source, leave the card unchanged. |
| procedure-preregister-comparisons | Nothing to add for comparisons. Do not stretch it to project stop checks; the dated stop check belongs to the new card's do item 1. | none |

### 3.3 Already covered, or not proposed

- **Covered, no change:** done needs evidence; re-execution at gates; numbers traced to queries; zero rows as failure; canary and spend cap before paid runs; owner does accounts, credentials and messages; one next action. The plan took these from Earned Green, which is evidence the cards reach agents, not a new idea.
- **Not proposed: the decision operating system** (decision classes by reversibility, one DRI per decision, written assessments before discussion, premortem, disagree and commit, reviewing process before outcome). It governs how a human team decides, its own text labels it a design whose adoption is itself a team decision, its supporting sources are converging management practice rather than tests, and the log shows the agent using only the register part (numbered owner decisions with dates), which 3.2 already captures.
- **Not proposed: the hours ledger as a card item.** It was not kept in the run.
- **Not proposed: a separate card for the change log or the Now box.** Each is a part of the same moment (C12: steps of one procedure are not a second idea).

## 4. Next actions for the lead

1. Owner rules: adopt the lesson card as drafted, adjust, or decline.
2. If adopted: write the Core section and the release note, cut the release, then run `knowledge new lesson-work-from-a-living-step-plan`, set it candidate, fill it from 3.1 quoting the Core section and the release note, and send it through the independent re-audit before `knowledge promote`.
3. Apply the two edits in 3.2 in the same round, each with its own re-audit.
