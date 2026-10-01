# Card round round6c-pre-071: fixer brief for slice S1-rule-dead-end

You fix the Earned Green knowledge cards of ONE slice. The cards (`Knowledge/data/cards/<id>.json`) tell
coding agents Earned Green's rules, measured findings, dead ends, procedures and tools. Authority, highest
first: `Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the other
documents. Every claim quotes its source verbatim at a locator and stores a hash of the located section.
Read `Knowledge/AUTHORING.md` first: the lifecycle, the checklist below and the round.

- Checkout: <earned-green> (in the paths below, `<temp>` is the temp folder and `~` the home folder)
- Work list (every item of the round): <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6c-pre-071/worklist.json
- Behaviour review covers: changes since the round snapshot <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6b-pre-071/sources-snapshot.json (2026-09-29T19:50:50+0200)
- Your log (write it): <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6c-pre-071/S1-rule-dead-end-fixer-log.json

Card ids in backticks below are yours. Other card ids appear without backticks and are not yours to edit.

## Your cards and their work items

### `rule-eg-frozen-suite-add-only` (rule, current)
- FAIL rule-eg-frozen-suite-add-only: claims[15]: source section changed since it was reviewed; re-read it and run ack rule-eg-frozen-suite-add-only
- FAIL rule-eg-frozen-suite-add-only: claims[19]: source section changed since it was reviewed; re-read it and run ack rule-eg-frozen-suite-add-only
- behaviour review: the card names "START-HERE.md", "START-HERE", "awbp.py", "pre_submit_gate.py", "pre_submit_gate"

### `rule-eg-loop-exit-codes` (rule, superseded)
- FAIL rule-eg-loop-exit-codes: claims[4]: source section changed since it was reviewed; re-read it and run ack rule-eg-loop-exit-codes
- FAIL rule-eg-loop-exit-codes: claims[5]: source section changed since it was reviewed; re-read it and run ack rule-eg-loop-exit-codes

### `rule-protect-existing-test-files` (rule, current)
- behaviour review: the card names "START-HERE.md", "START-HERE", "awbp.py", "pre_submit_gate"

### `rule-prove-every-ledger-requirement` (rule, current)
- FAIL rule-prove-every-ledger-requirement: claims[41]: quote not found at awbp/awbp.py > build_parser
- FAIL rule-prove-every-ledger-requirement: claims[3]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[4]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[5]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[6]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[7]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[8]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[9]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[20]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[21]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[22]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[23]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[24]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[25]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[26]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[27]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[36]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[37]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[38]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- FAIL rule-prove-every-ledger-requirement: claims[39]: source section changed since it was reviewed; re-read it and run ack rule-prove-every-ledger-requirement
- behaviour review: the card names "START-HERE.md", "START-HERE", "awbp.py", "pre_submit_gate"
- hint H6 (C11): related: related names a card that is not current (tool-awbp-evidence is candidate)

### `rule-treat-retrieved-content-as-data` (rule, current)
- behaviour review: the card names "START-HERE.md", "START-HERE"

### `rule-verdicts-need-evidence` (rule, current)
- behaviour review: the card names "pre_submit_gate.py", "pre_submit_gate"

### `rule-verify-final-state` (rule, current)
- behaviour review: the card names "START-HERE.md", "START-HERE"

### `deadend-agent-transcribed-evidence` (dead-end, current)
- hint H6 (C11): related: related names a card that is not current (tool-awbp-evidence is candidate)

### `deadend-strategy-proposal-picked-losing-arm` (dead-end, current)
- behaviour review: the card names "awbp.py"

## What each item asks

- broken (a quote gone from its locator, a heading renamed, a symbol or source missing): find the text
  in the source, re-quote it or restate the claim from the new text, re-point the locator, and store the
  hash printed by `python -B <earned-green>/awbp/awbp.py knowledge hash <path> "<locator>"`.
- drift (the quoted section changed, the quote is still there): re-read the whole section. If the card
  still holds, run `python -B <earned-green>/awbp/awbp.py knowledge ack <id>` and read every section it prints. If it no longer
  holds, correct the card to the source and the code first.
- WARN (a code claim hashed over the whole file): give the claim a locator naming the def, class or
  assignment (.py; dotted for a method) or the function (.ps1) that holds the quote, then store its hash.
- behaviour review (the card's text names something that changed): read the current code and documents
  behind each named word and correct only what is now wrong; record "reviewed, no change" otherwise.
- hint (a mechanical pre-scan, H1 to H9): verify it; fix the card when it is right, record it as a false
  positive with the reason when it is not.
- coverage (a Core section or release note no card cites): cite it from your card that states it, or
  propose a new card or an exclusion in your log. You do not edit exclusions.json.

## The checklist: every card you change passes all of it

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

## Hard rules

- Edit ONLY the card files listed above (`Knowledge/data/cards/<id>.json`). Never edit issues.json,
  concerns.json, exclusions.json, skill.template.md, documents or code. Anything outside your cards (a
  wrong document, a code defect, a duplicate or missing link in another slice, a new card, a new or
  settled issue) goes into your log as a proposal with its evidence.
- Run what you state: every command a card gives, you ran exactly as written, from a folder outside the
  checkout, in a sandbox (HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP and AWBP_ANCHOR_DIR pointed into
  your private scratch folder; a throwaway repository as the target). A command you could not run is
  marked unverified in your log, never presented as checked.
- Never run `knowledge build`, `knowledge fmt` or `knowledge install-skill`: the lead builds after the
  re-audit passes. You may run `python -B <earned-green>/awbp/awbp.py knowledge check` (read only the lines naming your cards),
  `python -B <earned-green>/awbp/awbp.py knowledge hash <path> "<locator>"`, and `python -B <earned-green>/awbp/awbp.py knowledge ack <id>` for your own cards
  after re-reading the changed source.
- After editing a card, reformat just that card: `python -B -c "import sys,json;sys.path.insert(0,r'<earned-green>/awbp');import knowledge as K;p=r'<earned-green>/Knowledge/data/cards/'+sys.argv[1]+'.json';c=json.load(open(p,encoding='utf-8-sig'));open(p,'w',encoding='utf-8',newline=chr(10)).write(K.fmt_card(c))" <card-id>`
- No git of any kind. Python always with -B. Temporary files only in your own private scratch folder
  outside the checkout. Never restore, move or bulk-rewrite a folder: other agents edit the same checkout.
- Plain words in card text, no em dashes in new text, no links outside claim sources.

## Your log

Write <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6c-pre-071/S1-rule-dead-end-fixer-log.json as JSON:
{"slice": "S1-rule-dead-end", "cards": {"<id>": {"outcome": "changed | acked_only | reviewed_no_change | not_done",
"changes": ["<field>: what changed and why, with the source"], "commands_run": ["<command> -> <exit code,
what it showed>"], "hints": ["<Hn>: fixed | false positive: <reason>"]}}, "proposals": ["..."],
"disagreements": ["<card>: why a work item is wrong, with a verbatim quote"]}
A fresh re-auditor reads your log and your cards and trusts neither.
