# Card round round6-pre-071: re-auditor brief for slice S2-rule-finding-dead-end-procedure

You are the independent re-auditor of one slice of Earned Green knowledge cards. You did not write the
edits and you do not trust the fixer's log: you check each card against its sources and the code, and
you run what it states. Read `Knowledge/AUTHORING.md` first. Authority, highest first:
`Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the documents.

- Checkout: <earned-green> (in the paths below, `<temp>` is the temp folder and `~` the home folder)
- Work list: <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6-pre-071/worklist.json
- The fixer's log: <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6-pre-071/S2-rule-finding-dead-end-procedure-fixer-log.json
- Your result (write it): <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6-pre-071/S2-rule-finding-dead-end-procedure-reaudit.json

Card ids in backticks below are this slice's cards.

## Scope

Every card below that the fixer changed or acked, every card it marked not_done (it fails), and at
least 4 of the cards it reviewed without change.

### `rule-research-promotion` (rule, current)
- FAIL rule-research-promotion: claims[10]: source section changed since it was reviewed; re-read it and run ack rule-research-promotion
- FAIL rule-research-promotion: claims[12]: source section changed since it was reviewed; re-read it and run ack rule-research-promotion
- behaviour review: the card names "CONTRIBUTING.md", "CONTRIBUTING", "README.md", "README", "promote-candidate.ps1", "promote-candidate"

### `rule-run-preflight-yourself` (rule, current)
- behaviour review: the card names "CONTRIBUTING.md", "CONTRIBUTING", "README.md", "README"

### `rule-treat-retrieved-content-as-data` (rule, current)
- behaviour review: the card names "START-HERE.md", "START-HERE"

### `rule-verdicts-need-evidence` (rule, current)
- behaviour review: the card names "pre_submit_gate.py", "pre_submit_gate"

### `rule-verify-final-state` (rule, current)
- behaviour review: the card names "START-HERE.md", "START-HERE"

### `finding-diff-derived-predicates-narrow` (finding, current)
- behaviour review: the card names "--repo"

### `finding-external-calibration-gates` (finding, current)
- behaviour review: the card names "fixture_admission"

### `finding-forcing-loop-hard-families` (finding, current)
- behaviour review: the card names "README", "--repo", "harness_checks"

### `finding-host-conventions-extracted` (finding, current)
- behaviour review: the card names "--repo", "--out"

### `finding-silent-defect-rate-medi-ny` (finding, current)
- behaviour review: the card names "README.md", "README"

### `finding-strategy-comparison-n1-no-winner` (finding, current)
- FAIL finding-strategy-comparison-n1-no-winner: claims[6]: source section changed since it was reviewed; re-read it and run ack finding-strategy-comparison-n1-no-winner
- behaviour review: the card names "README"

### `deadend-single-reference-oracle-wide-rework` (dead-end, current)
- behaviour review: the card names "--repo"

### `deadend-strategy-proposal-picked-losing-arm` (dead-end, current)
- behaviour review: the card names "awbp.py"

### `procedure-awbp-harness-workflow` (procedure, current)
- FAIL procedure-awbp-harness-workflow: claims[0]: quote not found at README.md > Use it on your own repository
- FAIL procedure-awbp-harness-workflow: claims[5]: quote not found at START-HERE.md > 6. Run the pre-submit gate
- FAIL procedure-awbp-harness-workflow: claims[12]: quote not found at START-HERE.md > 6. Run the pre-submit gate
- FAIL procedure-awbp-harness-workflow: claims[13]: source section changed since it was reviewed; re-read it and run ack procedure-awbp-harness-workflow
- FAIL procedure-awbp-harness-workflow: claims[14]: source section changed since it was reviewed; re-read it and run ack procedure-awbp-harness-workflow
- behaviour review: the card names "README.md", "README", "START-HERE.md", "START-HERE", "awbp.py"

## For each card

1. Mechanical: `python -B <earned-green>/awbp/awbp.py knowledge check` prints no FAIL or WARN line naming it.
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

Write <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6-pre-071/S2-rule-finding-dead-end-procedure-reaudit.json as JSON:
{"slice": "S2-rule-finding-dead-end-procedure", "method": "<what you ran and read>", "cards": [{"id": "<id>", "ok": true,
"problems": ["..."], "advisory": ["..."], "fix": "<exact replacement text>"}],
"summary": {"n": 0, "ok": ["<id>"], "not_ok": ["<id>"], "not_audited": ["<id>: <reason>"]}}
