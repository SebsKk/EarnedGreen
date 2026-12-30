# Fixer F1 log (keep review 2026-10-03)

Cards changed: 9 (4 receivers, 5 trims). Each has last_review 2026-10-03. Status, superseded_by and related were not touched on any card; the merged-in cards were not edited. Claims moved verbatim with their section hashes; `knowledge ack` run on every changed card (no section changed). `knowledge check`: no broken, drift or warn line names an F1 card; the only lines naming them are "generated file out of date ... run build", which only the lead's build clears.

## Receivers

### deadend-prose-instruction-inert (from deadend-notes-transfer-style-only, finding-house-style-instruction-sufficient)
- Title, summary and applies_when widened to lesson notes, memory files and handoff docs.
- do[0] now covers a repeated mistake and a tool-consumed fact; new do lines: handoff notes for process state only; for surface conventions try a plain instruction and count violations with a script.
- check[0] widened to lessons; new mechanical check: style violations counted before and after.
- limits: limit[0] adds that the notes result gives no sample size; new limit[2] is the style result (52 to 0, one trial per arm; later task 14 to 84, instruction not stated).
- evidence.detail: notes result (style transfers, predicate strength does not; notes rendered by awbp/notes_bank.py; notes bank process memory only via eg_notes_bank; facts_store separate and unmeasured) and the style result. The sentence naming finding-house-style-instruction-sufficient is gone, as the checker asked.
- concerns + context-loss, phases + handoff; 9 situations added (one dropped), now 20; all 12 notes claims and 6 house-style claims moved (the duplicate manifest claim skipped); all covers moved.

### tool-calibration-gate (from finding-external-calibration-gates)
- CodeScaleBench corroboration put into evidence.detail, not a limit (limits full), with its 13 claims, among them the check_admission VACUOUS null floor and regression-guard claims.
- do[0] names an empty answer as a hollow fixture; applies_when adds task verifier and empty answer; 6 situations added; 3 covers moved.
- The second do line (fail on baseline through an assertion) not carried: the checker says definition-vacuity-gate carries it.

### tool-oracle-cli-derive (from finding-valid-variant-kills-format-pinning)
- New do[4]: with no valid variant, treat pins as possibly over-constrained and review each failure on correct-looking work.
- evidence.detail: 40 of 70 is one fixture, the ratio will differ, no guard beyond the warning without a valid variant.
- 5 situations, 6 new claims, 2 covers moved.

### tool-oracle-plan (from tool-oracle-plan-test-discovery)
- do[2] extended (do was already at 5): compare the test count with how it is built, review the near-miss list (five shown, --out for all).
- limit[0] extended (limits at 3): vendored copy with manifest, no .git and an odd folder name still counted; jest extglob loosened.
- applies_when adds a test count that is too low or too high; evidence.detail adds the test discovery history and the 668 cross-check.
- 7 situations, 16 claims, all 9 covers moved. Card is 23,708 of 24,000 characters, so the claim choice was kept tight and four claim texts were shortened.

## Trims

- tool-awbp-evidence: do cut to the subcommand forms plus the never-by-hand rule; refusal wording, exit codes, atomic write and path refusal details dropped; limits keep the passes-on-old-code limit, one write-and-live-task line with the FAIL-verdict warning, and the python3 line. Summary rewritten. 23 claims dropped (63 to 40). Served size about 17,000.
- tool-awbp-task: do cut to the task command, the strategy declaration (with the no-text forms, the exit 2 rule and the eight-word reason), reading agent_prompt_appendix.txt and confirming check-suite.json, and harness-checks.json. Lite and advisory branches, the size restart, one task per working copy (exit 3, idle limit, --archive-anyway) and --force-mode went into one limit line; anchor detail into one sentence of the writes limit. 23 claims dropped (60 to 37).
- tool-pre-submit-gate: do cut to running the gate, reading completion_allowed and failures (states that protected file changed names only the path and points to rule-protect-existing-test-files, per the checker), and rerunning so the PASS postdates the final edit, plus the lite evidence done and task --finish step. Spec, calibration, instrument hygiene and critical approval are one limit; anchor behaviour is one limit. 24 claims dropped (70 to 46).
- lesson-ask-where-state-lives: do[2] and do[3] became one line with both state-lives-in forms and a pointer to tool-awbp-task; the release 0.7.0/0.7.1 wording limit and its evidence sentence dropped; 27 claims dropped (33 to 6).
- deadend-strategy-proposal-picked-losing-arm: do[0] cut to the two strategy declaration forms and a pointer to tool-awbp-task; the init first behaviour dropped rather than pointed at; 17 claims dropped (37 to 20).

## Not applied
- tool-oracle-plan concern broken-instrument (checker): the card already has 3 concerns, the most allowed, and it is a lead card in concerns.json for all three (no-ground-truth, unfamiliar-codebase, evidence-provenance), so dropping one would break a lead list. That is for the lead to decide.
- inventory.json signal for mcp:eg_notes_bank: the receiver now carries the eg_notes_bank claim and notes text, so the next `knowledge review` should pick it up there. inventory.json was not edited.
