# Committing the work (owner's step)

Git is yours; nothing here was run for you.

## Done

- 2026-09-29, commit `ba61178` ("0.7.0"): the knowledge layer, MCP server v2, the org-readiness rounds,
  the stranger-run fixes, the promotion gate mode, docs and logs. The tracked-files row passed on it.
- 2026-09-29 13:35: Stable 0.7.0 promoted from that commit (`Runtime/releases/0.7.0/promotion-record.json`,
  release gate -Mode promotion 18/18, no skip).

## The second commit: the promotion and the post-promotion round

What is uncommitted now, in one line each:

- Stable 0.7.0 as promoted (Core/runtime.md, AGENTS.md, CLAUDE.md, both bootstraps, four Core modules (objective-integrity, verification-loop, loop-control,
  verification-evidence), workstream-logging.md, the two adaptive files, Runtime/stable/manifest.json: the 13
  files of the release) and its release record and
  rollback copies under `Runtime/releases/0.7.0/`; the candidate marked promoted;
- card round 5 (96 cards re-synced to 0.7.0 and independently re-audited), the knowledge index rebuilt,
  26 retired issues archived, two open;
- code fixes the re-audits found: `--state-lives-in` / `--strategy` without text answer only for a live
  task; a card too large for one MCP answer fails `knowledge check`; the -CheckReleaseGate preview writes
  its report to the temp folder; the gate and setup name each failing check's reason;
- docs aligned to the promotion gate (CONTRIBUTING, Setup/README.md, setup.ps1 comments, the schema,
  Setup/quickstart.md's verdict token);
- the machine-agnostic guard test and neutral test fixtures; workstream logs.

Run from the Earned Green root:

```bash
git add -A
```

```bash
python -B awbp/tests/run_all.py --only tracked
```

Then commit with your own message. The gate report the promotion kept is under `Evals/reports/`
(`2026-09-29-132905-promotion-release-gate.json`; the other 2026-09-29 gate reports there are the refused full-mode attempt and two previews run before previews moved to the temp folder). They hold this machine's paths, like every Evals report.

## Next promotion

1. Commit the working tree.
2. `powershell -NoProfile -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate <id> -CheckReleaseGate`
   (the gate takes minutes; exit 3 means it passed and nothing was written into the checkout).
3. Add `-Approve -ApprovedBy <name>` with the owner's approval.
4. Re-sync the cards: `python -B awbp/awbp.py knowledge round --since <the commit before the promotion>`,
   then follow `Knowledge/AUTHORING.md`.
