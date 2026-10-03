# Fixer F3 log (keep review 2026-10-03)

All nine cards: last_review set to 2026-10-03, `knowledge ack` run, status, superseded_by and related untouched.
`knowledge check` after the edits: no broken or drift line names any F3 card; the only lines naming them are
"generated file out of date" for their rendered .md, which clears at the lead's build.

## Receivers

### rule-migration-compatibility-plan (takes rule-migration-production-scale)
- Moved: one do line (run time and lock duration at production scale, constraints hold on real rows, indexes for
  new access paths, profile nulls, duplicates and value ranges instead of trusting fixtures), one check (locks and
  run time from production-scale data, constraints checked on real rows), both claims with their quotes, both
  covers entries, the verify phase, 12 of its 13 situations.
- Widened: title, summary and applies_when now name constraints and the fixture versus real scale moment.
- Situations: 20 (the cap). Dropped four near duplicates: "split the address column", "text to integer column
  type" (the varchar to enum one stays), "Alembic merge of two tables", and the merged card's "backfill the new
  status column" (the receiver's "backfill a new non null column" stays).
- Concerns: the limit is 3. Kept irreversible-action and change-impact, added performance (only 3 cards carry it;
  the merged card was one). Could not also add data-semantics, which the checker asked for: it would be a fourth
  concern. data-semantics has 11 other cards; the real-data situations still route here through retrieval.

### rule-verify-final-state (basics; takes rule-no-ceremonial-checks)
- Moved: one short do line ("Pick each check from the risk and the surface this change touches: a check that could
  not fail if this change were wrong proves nothing."), one check ("Every check listed as evidence could have
  failed if this change were wrong."), its claim, its covers entry, the plan phase, 5 of its situations (17 total).
- applies_when names "a check that could not fail"; evidence.detail credits the verification-evidence module.
- Concerns stay at 3 (false-completion already shared; process-overhead not added).

### rule-requirement-ledger (takes rule-verdicts-need-evidence)
- Moved: one do line (PASS, FAIL, BLOCKED or NOT_APPLICABLE per row and per reported check or review item;
  not_applicable in a ledger file; PASS with evidence, NOT_APPLICABLE with a reason, BLOCKED with what blocks it),
  its check, its limit (reason enforced only in the two ledgers the tools read), all 8 claims, all 5 covers, its
  evidence.detail facts (rule 10 spelling, objective-check, gate and evidence requirement enforcement), concern
  honest-reporting, report phase, 9 of its 10 situations (dropped "write the status of each requirement for the
  review" as a near duplicate; 20 total).
- Title, summary and applies_when widened to the verdict and reporting moment.
- Its related list still names rule-verdicts-need-evidence (hint H6 after the flip): left for the lead's script.

## Trims

### rule-protect-existing-test-files
- do cut from 5 long lines to 4: read-only rule with baseline.json and a short which-files clause (full detail
  stays in limits[0]), plus "report a wrong-looking test to the user"; new tests in a new file, with the public-tests
  case and evidence run for the rest; alias or ask; restore exactly on "protected file changed: <path>" (the gate
  prints only the path), snapshot rewrites and git rm --cached, evidence.json mode or capabilities, and the duty to
  report carried-change, protected-files-carried and protected-files-dropped warnings (the two facts the checker
  said must stay).
- Cut: the author/admit freeze walkthrough and lite exit codes (carried by rule-prove-every-ledger-requirement and
  tool-awbp-evidence). Claims, limits and check unchanged.

### rule-prove-every-ledger-requirement
- do rewritten to the summary fact plus one line per proof route: check with requirement_ref (author, admit, or
  appended and weak), verified row (evidence requirement --command, other kinds, pointer to tool-awbp-evidence),
  not applicable with a reason (plus lite needs a row each and task --finish), and the gate line.
- Cut: the command walkthroughs for kinds, ambiguity, evidence run and evidence done, which the gate prints and
  tool-awbp-evidence carries. Claims, limits and checks unchanged.

### rule-research-promotion
- do[1] replaced by: promote only with the owner's approval through tools/promote-candidate.ps1 after the release
  gate passes; tool-promote-and-rollback has the commands and flags. Cut the preview, exit 3, approve and
  skip-gate detail.

### rule-run-preflight-yourself
- do cut to three: run core preflight (command unchanged) and continue without redoing setup when it passes;
  report setup_required with its next_action; ask before -GlobalPointers or -InstallCodex (consent line kept
  verbatim). Dropped the setup.ps1 row detail outright, as the checker preferred, not moved.

### rule-unexpected-output-diff-is-regression
- do[2] replaced by "For an uncovered difference the task truly requires, follow rule-never-weaken-checks."

### procedure-earned-green-startup
- do shrunk to a pointer to Core/runtime.md > Startup plus the one fact (core preflight runs doctor and the
  objective check, so neither is run again), keeping the full powershell and pwsh preflight invocation the checker
  asked to keep. Summary shortened to match; the PowerShell limit now names preflight.ps1 only.

## Notes for the lead
- The trimmed protect-existing-test-files and prove-every-ledger-requirement cards keep all their claims, so their
  size is still about 22,500 characters; claims that backed the cut do text could be pruned in a later pass.
- No new commands were introduced; every command left in do is one the card already stated.
