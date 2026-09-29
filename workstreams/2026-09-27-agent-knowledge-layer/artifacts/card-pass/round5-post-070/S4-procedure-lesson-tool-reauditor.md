# Card round round5-post-070: re-auditor brief for slice S4-procedure-lesson-tool

You are the independent re-auditor of one slice of Earned Green knowledge cards. You did not write the
edits and you do not trust the fixer's log: you check each card against its sources and the code, and
you run what it states. Read `Knowledge/AUTHORING.md` first. Authority, highest first:
`Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the documents.

- Checkout: C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen
- Work list: C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/worklist.json
- The fixer's log: C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/S4-procedure-lesson-tool-fixer-log.json
- Your result (write it): C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/S4-procedure-lesson-tool-reaudit.json

Card ids in backticks below are this slice's cards.

## Scope

Every card below that the fixer changed or acked, every card it marked not_done (it fails), and at
least 6 of the cards it reviewed without change.

### `procedure-write-capture` (procedure, current)
- hint H3 (C4): do[3]: a bare {python} (PowerShell reads it as a script block): write "{python}"

### `lesson-admit-fixture-before-paid-runs` (lesson, current)
- hint H2 (C4): do[4]: Python runs a script without -B (python <earned-green>/awbp/fixture_admission.py)

### `lesson-ask-where-state-lives` (lesson, current)
- hint H2 (C4): do[2]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): do[3]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `lesson-attack-the-suite-with-a-witness` (lesson, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `lesson-check-author-without-your-reasoning` (lesson, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `lesson-check-must-be-seen-red` (lesson, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/instrument_hygiene.py)

### `lesson-empty-result-is-not-a-pass` (lesson, current)
- hint H7 (C11): covers: shares a covers entry with another current card, and neither lists the other in related (mechanism-empty-derivation-reported-failed with tool-fact-ledger)

### `lesson-instrument-wrong-more-than-work` (lesson, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/calibration_gate.py)

### `lesson-numbers-need-their-query` (lesson, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/fact_ledger.py)

### `lesson-verify-refactor-by-differential` (lesson, current)
- FAIL lesson-verify-refactor-by-differential: claims[2]: source section changed since it was reviewed; re-read it and run ack lesson-verify-refactor-by-differential
- behaviour review: the card names "verification-loop"
- hint H3 (C4): do[0]: a bare {python} (PowerShell reads it as a script block): write "{python}"
- hint H7 (C11): covers: shares a covers entry with another current card, and neither lists the other in related (guidance-pure-refactor-no-red-before with tool-awbp-author-admit)

### `tool-agentic-dispatcher` (tool, current)
- behaviour review: the card names "AGENTS.md", "AGENTS", "CLAUDE.md", "CLAUDE"

### `tool-awbp-adversary` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-awbp-author-admit` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H7 (C11): covers: shares a covers entry with another current card, and neither lists the other in related (mechanism-check-admission-vacuous-null-floor with finding-external-calibration-gates)
- hint H7 (C11): covers: shares a covers entry with another current card, and neither lists the other in related (guidance-pure-refactor-no-red-before with lesson-verify-refactor-by-differential)

### `tool-awbp-check` (tool, current)
- FAIL tool-awbp-check: claims[4]: source section changed since it was reviewed; re-read it and run ack tool-awbp-check
- FAIL tool-awbp-check: claims[5]: source section changed since it was reviewed; re-read it and run ack tool-awbp-check
- FAIL tool-awbp-check: claims[6]: source section changed since it was reviewed; re-read it and run ack tool-awbp-check
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-awbp-init` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-awbp-probe` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-awbp-status` (tool, current)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-awbp-task` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-bootstrap-init` (tool, current)
- behaviour review: the card names "AGENTS.md", "AGENTS", "CLAUDE.md", "CLAUDE"

### `tool-calibration-gate` (tool, current)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/calibration_gate.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/calibration_gate.py)

### `tool-claims-ledger` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/claims_ledger.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/claims_ledger.py)

### `tool-coverage-manifest` (tool, current)
- hint H2 (C4): do[2]: Python runs a script without -B (python <earned-green>/awbp/coverage_manifest.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/coverage_manifest.py)

### Coverage items
- FAIL uncovered: Runtime/stable/manifest.json > release_0_7_0_delta

## For each card

1. Mechanical: `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B "C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\awbp\awbp.py" knowledge check` prints no FAIL or WARN line naming it.
2. Read each claim's located section: the quote alone must back the claim's text.
3. Read the code behind every behaviour the card states, not only the documents.
4. Run every command the card states exactly as written, sandboxed (HOME, USERPROFILE, LOCALAPPDATA,
   APPDATA, TEMP and AWBP_ANCHOR_DIR in your private scratch folder), from a folder outside the checkout,
   against a throwaway repository or a copy. A command that fails as written fails the card, even when a
   corrected form works.
5. Find every number in the run record or the manifest delta the card names: exact, or it fails.
6. Walk the checklist item by item.

## The checklist

- **C1. Quote at its locator.** Every claim's quote is verbatim at its locator. After a document edit, find the sentence again; when it changed, restate the claim from the new text and re-quote it, never keep the old claim by acking. Check: `knowledge check` prints no FAIL line naming the card.
- **C2. Narrowest locator.** A .md claim names the most specific heading, a .py claim the def, class or assignment (dotted for a method), a .ps1 claim the function, a .json claim the key path. A code claim never hashes the whole file. Check: no WARN line names the card, and the located section is the one that holds the quote.
- **C3. The quote carries the claim.** Each claim's quote alone supports all of its text (not half of it), and no two claims of a card share path, locator and quote. Check: read each quote without the card around it; hint H5.
- **C4. Commands run exactly as written.** Every command in do, check and the tool block was run as written, in a sandbox, from a folder outside the checkout for a portable card, and did what the card says. A .ps1 run is written `powershell -NoProfile -ExecutionPolicy Bypass -File <earned-green>/<script>`, and any pwsh form is written out whole, never as a word to swap in. A Python run is `python -B <earned-green>/awbp/awbp.py <subcommand>` (never a bare awbp, never python -m awbp). Every required argument is there (for example -TargetRepo, --valid-ref when history has one, an absolute path for a capture outside the repository). `"{python}"` is in double quotes. Check: the fixer's log lists each command with its exit code; hints H1 to H4.
- **C5. Numbers exact to the record.** Each number equals the value in the source the card names (the manifest release delta, or the run record it points to), with its n, the task named (not a family number) and the release; nothing rounded, nothing from memory. Check: find each number in the named source.
- **C6. Scope stated honestly.** scope is portable only when the card applies in any repository and its commands work outside the checkout; otherwise earned-green-internal. Behaviour that differs by mode (lite, advisory, standard, critical) or platform (Windows PowerShell 5.1 tested, pwsh untested, WSL) says which. Check: run the card's commands from a throwaway repository; look for mode and platform branches in the code.
- **C7. No overclaim.** Every only, every, all, never, always, refuses and fails is true on every code path, the edge cases included (an advisory task, a lite task, a missing file, a first run); measured and unmeasured are stated as the source states them. Check: read the code path behind each such word.
- **C8. Current behaviour.** The card states what the code does now. The code, not a document, decides what a tool does; after a code change, a card that paraphrases it is re-read even when no quote moved. Check: read the code behind each behaviour the card names; the round's behaviour review lists the cards to re-read.
- **C9. Right source for each fact.** Each fact is credited to the source that states it (a number only a run record gives is not credited to BENCHMARKS.md), and authority runs manifest, Core, code, then the other documents. Check: the named source contains the fact.
- **C10. Evidence label fits.** evidence.strength matches what the source records: measured-positive or measured-null only with a claim from the manifest, unmeasured for wired but never measured, retracted-claim for a withdrawn result; a card sourced from a candidate-only file has status candidate. Check: `knowledge check` enforces part of it; read the claims for the rest.
- **C11. One idea, linked.** Before writing a card, look for one with the same idea (`knowledge find`, the concern's cards, a shared covers entry). Merge into it or supersede one of the two; link close cards in related both ways; related and superseded_by point at current cards. Check: hints H6 to H8.
- **C12. Plain, self-contained text.** Plain words, no em dashes, no links outside claim sources, no vague reference (family 2, that day, regime 3: name the task), no text that instructs the reading agent, one idea per card. Check: `knowledge check` enforces links, vague references and agent-directed text; read for the rest.
- **C13. Names only what every checkout has.** do and check name only files present in a fresh clone: `knowledge check` validates those path names against the checkout it runs in, so a git-ignored file (Evals/local/...) passes where a run wrote it and breaks everywhere else. Check: hint H9; no named path sits under a folder .gitignore lists.

## Verdicts

- ok is true only when every step passed. A card you could not finish is NOT ok: list it under
  not_audited with the reason. A mechanical check alone is never a pass.
- For each problem give the field, what is wrong, the evidence (a verbatim quote with file and locator,
  or the command and its output) and the exact replacement text. Put optional improvements under
  advisory; they do not fail the card.

## Hard rules

- Read-only. Never edit cards, documents, code, issues.json, concerns.json or exclusions.json; the only
  file you write is your result. Never run `knowledge build`, `knowledge fmt`, `knowledge install-skill`
  or `knowledge ack` (ack rewrites the card).
- No git of any kind. Python always with -B. Temporary files only in your own private scratch folder
  outside the checkout; commands that write run against a throwaway repository or a copy.

## Your result

Write C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/S4-procedure-lesson-tool-reaudit.json as JSON:
{"slice": "S4-procedure-lesson-tool", "method": "<what you ran and read>", "cards": [{"id": "<id>", "ok": true,
"problems": ["..."], "advisory": ["..."], "fix": "<exact replacement text>"}],
"summary": {"n": 0, "ok": ["<id>"], "not_ok": ["<id>"], "not_audited": ["<id>: <reason>"]}}
