# Card round round5-post-070: fixer brief for slice S5-tool-definition

You fix the Earned Green knowledge cards of ONE slice. The cards (`Knowledge/data/cards/<id>.json`) tell
coding agents Earned Green's rules, measured findings, dead ends, procedures and tools. Authority, highest
first: `Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the other
documents. Every claim quotes its source verbatim at a locator and stores a hash of the located section.
Read `Knowledge/AUTHORING.md` first: the lifecycle, the checklist below and the round.

- Checkout: C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen
- Work list (every item of the round): C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/worklist.json
- Behaviour review covers: changes since git ba61178 (ba611786bd40) plus the working tree
- Your log (write it): C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/S5-tool-definition-fixer-log.json

Card ids in backticks below are yours. Other card ids appear without backticks and are not yours to edit.

## Your cards and their work items

### `tool-eg-doctor` (tool, current)
- FAIL tool-eg-doctor: claims[0]: quote not found at Claude/BOOTSTRAP.md > Claude Stable Bootstrap
- behaviour review: the card names "AGENTS.md", "AGENTS", "BOOTSTRAP.md", "BOOTSTRAP"

### `tool-eg-preflight` (tool, current)
- FAIL tool-eg-preflight: claims[0]: quote not found at Claude/BOOTSTRAP.md > Claude Stable Bootstrap
- FAIL tool-eg-preflight: claims[1]: quote not found at Claude/BOOTSTRAP.md > Claude Stable Bootstrap
- behaviour review: the card names "AGENTS.md", "AGENTS", "CLAUDE.md", "CLAUDE", "BOOTSTRAP.md", "BOOTSTRAP"

### `tool-fact-ledger` (tool, current)
- hint H2 (C4): do[3]: Python runs a script without -B (python <earned-green>/awbp/fact_ledger.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/fact_ledger.py)
- hint H7 (C11): covers: shares a covers entry with another current card, and neither lists the other in related (mechanism-empty-derivation-reported-failed with lesson-empty-result-is-not-a-pass)

### `tool-fixture-admission` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/fixture_admission.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/fixture_admission.py)

### `tool-host-rules` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/host_rules.py)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/host_rules.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/host_rules.py)

### `tool-model-route` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/resolve_capability_profile.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/resolve_capability_profile.py)

### `tool-notes-bank` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/notes_bank.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/notes_bank.py)

### `tool-objective-check` (tool, current)
- FAIL tool-objective-check: claims[0]: quote not found at AGENTS.md > Agentic Work - Stable Entry Point
- behaviour review: the card names "AGENTS.md", "AGENTS"

### `tool-oracle-cli-derive` (tool, current)
- hint H3 (C4): do[0]: a bare {python} (PowerShell reads it as a script block): write "{python}"
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/oracle_cli.py)

### `tool-oracle-cli-guards` (tool, current)
- hint H3 (C4): do[0]: a bare {python} (PowerShell reads it as a script block): write "{python}"
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/oracle_cli.py)

### `tool-oracle-plan` (tool, current)
- hint H2 (C4): do[1]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `tool-pre-submit-gate` (tool, current)
- behaviour review: the card names "objective-integrity"

### `tool-process-metrics` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/process_metrics.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/process_metrics.py)

### `tool-promote-and-rollback` (tool, current)
- hint H4 (C4): do[0]: a script named by a checkout-relative path runs only from the Earned Green root: write <earned-green>/..., or say to run it from the checkout root (-File tools/promote-candidate.ps1)
- hint H4 (C4): do[1]: a script named by a checkout-relative path runs only from the Earned Green root: write <earned-green>/..., or say to run it from the checkout root (-File tools/rollback-release.ps1)

### `tool-release-gate` (tool, current)
- hint H4 (C4): do[0]: a script named by a checkout-relative path runs only from the Earned Green root: write <earned-green>/..., or say to run it from the checkout root (-File tools/release-gate.ps1)

### `tool-route-context-pack` (tool, current)
- FAIL tool-route-context-pack: claims[0]: quote not found at AGENTS.md > Agentic Work - Stable Entry Point
- behaviour review: the card names "AGENTS.md", "AGENTS", "objective-integrity", "verification-loop", "workstream-logging"

### `tool-spec-synthesis` (tool, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/spec_synthesis.py)
- hint H2 (C4): do[2]: Python runs a script without -B (python <earned-green>/awbp/spec_synthesis.py)
- hint H2 (C4): tool.cli: Python runs a script without -B (python <earned-green>/awbp/spec_synthesis.py)

### `definition-awbp-no-model-calls` (definition, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `definition-eg-check-kinds` (definition, current)
- FAIL definition-eg-check-kinds: claims[0]: source section changed since it was reviewed; re-read it and run ack definition-eg-check-kinds
- FAIL definition-eg-check-kinds: claims[1]: source section changed since it was reviewed; re-read it and run ack definition-eg-check-kinds
- FAIL definition-eg-check-kinds: claims[2]: source section changed since it was reviewed; re-read it and run ack definition-eg-check-kinds
- behaviour review: the card names "verification-loop"

### `definition-necessity-probe` (definition, current)
- hint H2 (C4): do[0]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

### `definition-vacuity-gate` (definition, current)
- hint H2 (C4): do[2]: Python runs a script without -B (python <earned-green>/awbp/awbp.py)

## What each item asks

- broken (a quote gone from its locator, a heading renamed, a symbol or source missing): find the text
  in the source, re-quote it or restate the claim from the new text, re-point the locator, and store the
  hash printed by `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B "C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\awbp\awbp.py" knowledge hash <path> "<locator>"`.
- drift (the quoted section changed, the quote is still there): re-read the whole section. If the card
  still holds, run `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B "C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\awbp\awbp.py" knowledge ack <id>` and read every section it prints. If it no longer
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
  re-audit passes. You may run `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B "C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\awbp\awbp.py" knowledge check` (read only the lines naming your cards),
  `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B "C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\awbp\awbp.py" knowledge hash <path> "<locator>"`, and `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B "C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\awbp\awbp.py" knowledge ack <id>` for your own cards
  after re-reading the changed source.
- After editing a card, reformat just that card: `C:/Users/kaczm/AppData/Local/Programs/Python/Python311/python.exe -B -c "import sys,json;sys.path.insert(0,r'C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/awbp');import knowledge as K;p=r'C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/Knowledge/data/cards/'+sys.argv[1]+'.json';c=json.load(open(p,encoding='utf-8-sig'));open(p,'w',encoding='utf-8',newline=chr(10)).write(K.fmt_card(c))" <card-id>`
- No git of any kind. Python always with -B. Temporary files only in your own private scratch folder
  outside the checkout. Never restore, move or bulk-rewrite a folder: other agents edit the same checkout.
- Plain words in card text, no em dashes in new text, no links outside claim sources.

## Your log

Write C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/S5-tool-definition-fixer-log.json as JSON:
{"slice": "S5-tool-definition", "cards": {"<id>": {"outcome": "changed | acked_only | reviewed_no_change | not_done",
"changes": ["<field>: what changed and why, with the source"], "commands_run": ["<command> -> <exit code,
what it showed>"], "hints": ["<Hn>: fixed | false positive: <reason>"]}}, "proposals": ["..."],
"disagreements": ["<card>: why a work item is wrong, with a verbatim quote"]}
A fresh re-auditor reads your log and your cards and trusts neither.
