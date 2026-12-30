# Stable 0.7.7 candidate

Ready for the owner to approve. Reworked on 2026-10-09. Nothing is promoted.

## What changes

**Secret scan.** A file hash under a secret looking name stops blocking when it sits in a plain record of a file and its hash, or a map of file names to hashes. It shows as a warning marked UNVERIFIED (F-112). Passwords, tokens, keys and values built at run time still block. Literal dictionaries and a += of two literal strings are now read. Long passwords are found (F-115). What the scan cannot parse is named (F-114).

**Gate.** The hash warning passes through as secret-digest-metadata. Scan coverage is now a NOTE line, not a WARNING (F-150). It showed on every run because the run's own records have no parser.

**SAST in CI.** Two SQL warning rules stop firing on prose (F-116). Every finding is now listed: below blocking as NOTE lines, at most 50, then a count (F-139b). The SAST notice says Python and Node projects. A comment no longer ends in the word env, which a Initech test read as an environment dump (F-145). The draft comment on line 1 of the rules file is gone.

**Hooks.** With no PowerShell, hooks now let the call through and show a notice once (F-140, owner rule D6). The exception is protect-files, which guards secret files. It still blocks Edit and Write and says why. Before, every Edit, Write, Bash and Stop was blocked.

**Release files.** The Stable manifest names 0.7.7 in plain words. New release notes.

Promotion writes 22 files. promotion/manifest.json lists them with hashes. proposed-changes.md says what each one does.

## Evidence

- Release evals. 74 of 74 public cases pass on the final payload (rerun today, same result and hashes as before). 26 of 26 controls pass on invented data with the final gate. The only difference from the earlier run is the gate hash.
- Bug backs on a copy. Each fix was taken out again and its test turned red: F-150 (4 checks), F-139b (4 checks), the notice and F-145 (2 checks), F-140 launcher (5 checks, and 2 cases of the hook eval), F-140 marker (2 checks), the old scanner under the updated test (1 check). See evidence/bug-backs-20261009.json.
- With the payload installed: test_secret_scan 566 of 566, test_gate_secret_scan 61 of 61, test_ci_templates 387 of 387, test_org_platform_hooks 58 of 58, test_owner_external_anchor 156 of 156 (154 and 2 failed before), security hooks eval 228 of 228.
- Full run_all with the payload installed: 129 suites pass or skip with a reason, 7417 checks, 0 failed. One red row: the card check shows 18 problems, because cards quote files this release changes. That is the card refresh every release needs after promotion. While the card check is red, three suites skip their bundle part. See evidence/run-all-with-payload-20261009.json.
- Promotion dry run on a scratch copy: exit 3, ready for approval, all 22 hashes match. See evidence/promotion-dry-run-20261009.json.
- Release gate in a dry run on a scratch copy: 15 of 18 checks pass. See evidence/release-gate-dry-run-20261009.json. The three reds:
  - test_owner_external_anchor: the F-150 failure this release fixes. The gate runs before the payload is installed, so it stays red until promotion.
  - secret-hygiene: 141 of 6995 cases, the same before and after the payload. Hash values in evidence and workstream files, mostly a knowledge layer workstream.
  - fixture-discrimination: one fixture, foreign-platformdirs-539, fails on this machine. Not touched by this release.
  - A fourth red, a machine path in the 0.7.6 package evidence, was fixed today.

## Risks

- The hashes are of the files as they sit in the owner's working tree. If git rewrites line endings in a target first, promotion refuses with "Target changed". awbp/tests/test_secret_scan.py shows as modified in git with no content change. Do not restore it before promoting.
- A hash warning never proves a value is safe. Three product files stay outside the parser (13 limits). Eight SQL warnings are unverified.
- Without PowerShell, protect-files still blocks every Edit and Write. Bash and Stop go through.
- The notice uses the hook systemMessage field. Claude Code shows it. Codex was not tested with it.
- run-hook.cmd, the Windows launcher, is unchanged. It runs only when PowerShell itself is the hook shell.
- The rerun of the 26 controls and the bug backs were checked by the builder only, with no outside review.

## Package size

Before: 611 files, 14 MB. Now: 166 files, 5 MB. History moved out with git rm. The list, and how to restore each path, is in workstreams/2026-10-03-review-and-security/artifacts/ARCHIVE.md.

## What the owner runs

The release gate cannot pass before promotion, because one of its reds is the bug this release fixes. So promote with a recorded skip, as for 0.7.5 and 0.7.6. From the repository root:

```
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-07-scanner-coverage-boundaries -Approve -ApprovedBy Sebastian -SkipReleaseGate -SkipReleaseGateReason "Owner approved the release gate skip for 0.7.7. Gate dry run 15 of 18: test_owner_external_anchor is F-150, fixed by this release; secret-hygiene 141 cases and fixture-discrimination foreign-platformdirs-539 fail the same with and without the payload. run_all with the payload: 7417 checks, 0 failed; card refresh pending."
```

The PDF cuts this line; copy it from report.md. Without the skip the command is the same minus the last two options. It will refuse on the three reds above.

## After promotion

1. Refresh the 18 card problems: ack the 12 drifted claims after re-reading them, fix the tool-secret-scan quote of find_secrets, cover the five sections of the 0.7.7 release notes. Then run_all must show the card check at 0 problems.
2. Run tools/init.ps1 again in each product repository and move the Earned Green pin.
3. Close F-112, F-114, F-115, F-116, F-139b, F-140, F-145 and F-150 in the ledger.
