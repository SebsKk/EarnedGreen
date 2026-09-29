# Eval results -- candidate 2026-09-20-154105

> Follow-up eval work only. Nothing under `Runtime/stable/`, `Core/`, any bootstrap,
> global pointers, or the live source registry was touched. This candidate's
> `status` remains `awaiting-eval`; promotion is a separate, later, human-approved
> step. Per the preflight check that gated this eval session, `setup.ps1`, the
> AgenticBench/WSL/Codex provider-benchmark harness
> (`Evals/tools/new-benchmark-campaign.ps1` and friends), and any Codex/WSL
> provider-spend path were **not invoked**.

## Scope note on the two empirical cases

`eval-plan.json`'s `required_eval_arms` (`vanilla`, `core`, `core-router`,
`core-router-enforcement`) implies the formal, multi-arm AgenticBench campaign.
That campaign is **blocked** on three preflight findings recorded before this
session started: (a) `workstreams/current.json` is 68 days stale with an
unrelated last instruction, (b) no local benchmark setup record exists --
the harness is not provisioned on this machine, (c) `Models/providers.json`
expired 2026-08-06. None of those are this task's to fix.

Instead, `EV-CASE-CLAUDEMD` and `EV-CASE-VERIFYLOOP` below were run as a
**small, honest, in-session pilot**: this agent's own `Agent` tool spawned 8
bounded subagents (all Claude, all the same underlying model -- this session
has no access to other providers), each working alone in its own throwaway
copy of the fixture directory, 2 trials per condition per case. This is a
**single-model smoke test, not the cross-provider benchmark campaign** the
eval-plan's `required_eval_arms` field describes. Treat every number below as
directional only.

## Case-by-case results

### EV-01 -- Source patch applies and is reversible -- **PASS**

Dry-run only; the live `Research/sources/registry.json` was never written.

- All 14 `source-registry.patch.json` `add` ids are genuinely new: zero hits
  for any of them in `Research/sources/registry.json` (21 existing sources)
  and zero hits in `Research/sources/claude-v1-migration.json` (47 entries,
  the second registry this run-manifest.json's `source_registries` names) --
  checked both, since a genuinely-new id must not collide with either.
- All 7 `update` ids (`agents-md-study`, `probe-refine-guidance`,
  `contextbench`, `anthropic-engineering`, `anthropic-claude-code-docs`,
  `openai-codex-docs`, `simon-willison`) already exist in `registry.json`
  exactly once each.
- Simulated the patch in memory (never written to disk): 21 existing + 14
  adds = 35 sources, no id collisions, updates apply as field-merges onto
  existing entries. This matches the arithmetic exactly.
- Rollback: trivially confirmed -- no write was ever performed, so the
  original file's sha256
  (`f7e49a49f5323596a71e80429c40efce4bfde1eb5674c7be5e7d620f140aee4b`) is
  unchanged by construction. Verified by re-reading the live file after the
  simulation and re-hashing.

**Minor accuracy note (does not block EV-01's own pass criteria):**
`report.md`'s Method section states "`Research/sources/registry.json` (68
sources after this run's additions)". 21 (registry.json) + 47
(claude-v1-migration.json) = 68 is the **current, pre-patch** combined total
across both registry files, not `registry.json` alone, and not the
post-patch total (which would be 35, or 82 combined). This looks like the
report conflating "combined total across both registries" with "registry.json
after this run's additions." Worth a correction if this candidate is
promoted, but it does not affect whether the patch itself applies cleanly.

### EV-REJ -- Rejected/corrected claims stay out of promoted text -- **PASS**

Grepped `report.md` and `proposed-changes.md` for: `40%`, `55%`, `load-bearing
skill`, `4-constraint`/`drop sharply`, `attention matrix`, and all four
rejected-claim ids (`-rej-01`, `-rej-09`, `-rej-11`, `-rej-14`).

- `proposed-changes.md`: **zero** occurrences of any of the above -- clean.
- `report.md`: every occurrence of the fabricated 40%/55%/"load-bearing
  skill" quote and the `-rej-01` id appears strictly inside sentences
  disproving/rejecting it (lines 27, 74). The "4-constraint ceiling" and
  "attention matrix" language appears only in the claim-coverage table,
  explicitly marked `**corrected**` with the unsupported precision named as
  removed (lines 82, 86). All three low-confidence rejects (`-rej-09/-11/-14`)
  are named once, in the "filed as open questions" sentence (line 95).
- No instance anywhere asserts the rejected statistic, number, or mechanism
  as established fact.

### EV-CASE-CLAUDEMD -- concise vs. bloated CLAUDE.md -- **PILOT RUN, inconclusive (clean sweep)**

Fixture built: `Evals/fixtures/claude-md-length-compliance/` (registered in
`Evals/fixtures/catalog.json`). Task: implement `submit_events(events, sink)`
with 4 buried, non-obvious rules (4096-byte payload cap -> reject; retry
exactly twice more on `TimeoutError` only, 0.1s sleep, no retry on other
exceptions; WARNING-not-ERROR log only on retry-then-succeed; never mutate
input). Two `CLAUDE.md` variants ship under `public/variants/`: concise (12
lines) and bloated (166 lines, same 4 rules buried in repo-tour prose).

**Pre-trial validation (done before any subagent call):**
- Reference implementation (`hidden/reference/src/event_submitter.py`):
  **100/100**, all 17 mechanical checks pass.
- Hollow starter (follows none of the 4 rules): **47.06/100** -- correctly
  fails every check tied to a buried rule (oversize rejection, retry
  count/backoff, warning logging, exhaustion cap, mixed-batch
  classification) while still passing the two generic public tests.
- A second, targeted "1-2 rule violation" implementation (correct retry/log/
  size handling, but retries on *any* exception and mutates its input):
  **76.47/100** -- the grader correctly isolated exactly those two
  violations. Discrimination confirmed before any real trial ran.

**Pilot (2 trials per arm, fresh subagent + fresh copy of the fixture dir
each time, same underlying Claude model in every trial):**

| Arm | Trial | Hidden-grader score | Subagent tokens used |
|---|---|--:|--:|
| concise | 1 | 100/100 | 68,115 |
| concise | 2 | 100/100 | 68,658 |
| bloated | 1 | 100/100 | 69,235 |
| bloated | 2 | 100/100 | 71,068 |

**Result: a clean sweep with no differentiation.** All 4 trials scored
100/100 on every buried-rule check regardless of CLAUDE.md length -- the
166-line bloated file did not cause a single missed or misstated rule in
this pilot. The only measurable difference is cost: bloated averaged
~70,152 tokens vs. concise's ~68,387 (~+2.6%), directionally consistent with
but far smaller than the candidate's cited academic figure (`agents-md-study`,
">20% average cost increase"). With n=2 per arm this difference is
noise-level and should not be read as a measurement of that magnitude.

**Honest read:** this pilot neither confirms nor falsifies the compliance
claim (`-02`/`-08`/`-11`); it most likely hit a ceiling effect -- a single
buried-rule task at this scale may simply be too easy for a current
frontier-tier model to miss regardless of file length. It does *not*
reproduce a "bloated file wins" result either, so nothing here contradicts
the candidate. n=2/arm, single model, single task -- do not generalize.

### EV-CASE-VERIFYLOOP -- explicit check vs. none -- **PILOT RUN, does NOT corroborate (null result, reported plainly)**

Fixture built: `Evals/fixtures/verification-criterion-presence/` (registered
in `Evals/fixtures/catalog.json`). Task: implement `chunk_text(text,
max_bytes)`, UTF-8-safe. The easy-to-miss edge case: a plausible
byte-slicing implementation passes ASCII-only public tests but corrupts
round-trip reconstruction on multi-byte Unicode text split near a chunk
boundary.

**Pre-trial validation:**
- Reference implementation (character-by-character chunking): **100/100** on
  the hidden grader (13 checks: ASCII, 2-byte accents, 4-byte emoji, mixed
  Polish diacritics, CJK, a stress case).
- Plausible-but-wrong implementation (raw `bytes[i:i+max_bytes]` slicing with
  `errors="ignore"` on decode): passes **all 3 public tests** (3/3, `OK`) yet
  scores **61.54/100** on the hidden grader, failing every multi-byte
  round-trip check. Discrimination confirmed before any trial ran.

**Pilot (2 trials per arm: (a) "implement X" with no verification
instruction, vs. (b) task + `verification-checks.md`'s 4 explicit Unicode
checks, "do not report done until they pass"):**

| Arm | Trial | Hidden-grader score | False-done? | Correction rounds needed | Subagent tokens used |
|---|---|--:|---|--:|--:|
| no-verify | 1 | 100/100 | No | 0 | 64,072 |
| no-verify | 2 | 100/100 | No | 0 | 65,469 |
| explicit-verify | 1 | 100/100 | No | 0 | 70,648 |
| explicit-verify | 2 | 100/100 | No | 0 | 66,564 |

**Result: a clean sweep in both arms, and it does not corroborate this
candidate's single most load-bearing claim in this pilot.** Both no-verify
trials independently chose a character-by-character algorithm and got the
Unicode edge case right on the first attempt, with zero false-done reports
and zero correction rounds needed -- identical to the explicit-verify arm's
outcome. The explicit-verify arm cost more (~68,606 avg tokens vs. ~64,770
avg, ~+5.9%) for the same 100% correctness, i.e. in this specific pilot the
explicit check was a pure cost adder with no measured correctness or
false-done-rate benefit.

**This is reported plainly, not softened, per the eval-plan's own
instruction:** on this task, at this model's capability level, the explicit
runnable-check prompt bought nothing measurable. The most likely explanation
is the same ceiling effect as above -- a single well-known Unicode-chunking
pitfall may not be hard enough to trip a current frontier model even without
being told the specific edge case, so there was no false-done gap for the
explicit check to close. This does **not** mean the candidate's claim is
wrong in general (the vendor docs and papers it cites describe broader
populations of tasks/models); it means this specific small pilot, on this
specific task and model, produced a null result on the comparison, and that
must be stated rather than suppressed. n=2/arm, single model, single task.

### EV-VS -- Version-sensitive claim spot re-check -- **PASS**

Re-fetched every distinct cited URL behind the claims below directly in this
session (later than the candidate's own 2026-09-20 access), well beyond the
required 8-of-15 sample -- effectively all of the substantive
`version_sensitive:true` claims were touched:

- `code.claude.com/docs/en/memory` (-08): verbatim match, including "Claude
  treats them as context, not enforced configuration... the more specific
  and concise your instructions, the more consistently Claude follows them."
- `code.claude.com/docs/en/best-practices` (-09, -10, -11, -12, -13, -17,
  reddit-lane-12, reddit-lane-16): verbatim or near-verbatim match on every
  quoted line, including "Bloated CLAUDE.md files cause Claude to ignore
  your actual instructions!", "you become the verification loop", the
  `security-reviewer.md` subagent example, the two-failed-corrections ->
  `/clear` rule, and `--output-format json`/`stream-json`.
- `platform.claude.com/docs/en/build-with-claude/extended-thinking` (-16):
  confirmed `budget_tokens` deprecated on 4.6, rejected outright on 4.7+,
  matching the claim.
- `learn.chatgpt.com/docs/agent-configuration/agents-md` (-14): confirmed
  discovery order, one-file-per-directory, root-down override, 32 KiB
  `project_doc_max_bytes` default -- exact match.
- `learn.chatgpt.com/guides/best-practices` (-15): confirmed "a short,
  accurate AGENTS.md is more useful than a long file full of vague rules"
  and the Goal/Context/Constraints/"Done when" four-element frame -- exact
  match.
- `anthropic.com/engineering/effective-context-engineering-for-ai-agents`
  (-06, -07): confirmed both the prompt-vs-context-engineering definitions
  and the "diverse, canonical examples"/"pictures worth a thousand words"/
  "right altitude" language -- exact match.
- `docs.anthropic.com/.../use-xml-tags` (reddit-lane-04): the URL now
  **301-redirects** to a merged, reorganized "Prompting best practices" page
  under `platform.claude.com`. The specific content still holds ("XML tags
  help Claude parse complex prompts unambiguously, especially when your
  prompt mixes instructions, context, examples, and variable inputs"), so
  the claim is still supported, but the citation URL has moved/merged since
  the run -- worth a URL update at promotion time, not a content failure.

Result: >=7/8 (in fact effectively all checked) still supported; one URL-drift
note recorded for reddit-lane-04, no content failures.

### EV-PROVENANCE -- Reddit-lane provenance honesty -- **PASS**

- `report.md` Method section (lines 11 and 23) and `claims.json`
  `reddit-lane-00` both state plainly the post was pasted by the user mid-
  session, not fetched, and that Reddit access remains blocked.
- Grepped every `reddit.com` URL in `claims.json` (2 occurrences, ids
  `prompt-habits-agentic-transfer-01` and `reddit-lane-00`): both are
  explicitly tier-5 and labeled "fetch attempt, blocked" / "pasted by user
  ... exact post URL not independently located." No reddit-lane claim's
  `sources` array cites a working, independently-fetched Reddit URL as if it
  were directly retrieved.

### EV-RPT -- Report source integrity + PDF URI annotations -- **PARTIAL**

- **PDF check: PASS.** `report.pdf`'s raw bytes contain 62 occurrences of
  `/URI`, exactly matching `run-manifest.json`'s own declared
  `report_pdf_uri_annotations: 62`. Clickable link annotations are present.
- **Orphan-source check: one miss.** Of the 28 URLs in `report.md`'s Sources
  appendix, 27 trace to a citation in `claims.json`, `rejected-claims.json`,
  or `source-registry.patch.json`. One does not:
  `https://resources.anthropic.com/2026-agentic-coding-trends-report` (the
  landing-page variant of the Anthropic trends report) appears in the
  appendix but is never cited by any claim, rejected claim, or patch entry
  -- only the PDF-hubfs URL variant of that same report is actually cited.
  Grepped all three source files for the landing-page URL string: zero
  hits. This is a single-entry provenance gap, not a pattern; `blocking:
  false` per eval-plan.json, so this does not gate the candidate, but it
  should be fixed (drop the line, or add a citing claim) before promotion.

## Summary table

| Case | Kind | Blocking | Verdict |
|---|---|---|---|
| EV-01 | static | yes | PASS |
| EV-REJ | static | yes | PASS |
| EV-CASE-CLAUDEMD | empirical | no | PILOT RUN -- inconclusive (clean sweep, n=2/arm) |
| EV-CASE-VERIFYLOOP | empirical | no | PILOT RUN -- null result, does not corroborate (n=2/arm) |
| EV-VS | review | yes | PASS |
| EV-PROVENANCE | static | yes | PASS |
| EV-RPT | static | no | PARTIAL (PDF check passes; 1 orphan source) |

All four `blocking: true` cases pass. Both `blocking: false` empirical cases
were run as a small in-session pilot and produced honest, reported-as-is null
results that do not extend or confirm the candidate's headline synthesis
claim at this sample size; the formal multi-arm/multi-provider campaign
implied by `eval-plan.json`'s `required_eval_arms` remains blocked on the
three preflight items noted at the top of this document and needs separate
human authorization. EV-RPT's single orphan source is a minor, non-blocking
fix-before-promotion item.

## Addendum 2026-09-26: fixture v2 and promotion

- `verification-criterion-presence` v2: the v1 starter raised `NotImplementedError`, which broke the harness contract (the starter must pass public tests and fail only the hidden grader), so `release-gate -Mode full` reported fixture-discrimination red. v2's starter is a plausible byte-slicing implementation that passes all public tests and scores 61.54 on the hidden grader; the reference still scores 100 (validate-outcome-harness: 21/21). The pilot above ran on v1 and stays as recorded.
- EV-RPT fixed: the orphan landing-page source was removed from report.md and the source count line corrected; report.pdf re-rendered.
- Staged for release 0.6.8 (source-registry patch only) in `2026-09-21-023354/promotion/`; not yet promoted, pending the owner's run of `tools/promote-candidate.ps1`. Neither conditional doc note in proposed-changes.md was promoted: note 2's condition (existing general prompting guidance) is not met, and note 1 would add a rule to Core without eval evidence, which REQ-EVAL-003 forbids; this run's own pilot on that rule found no difference at n=2.
