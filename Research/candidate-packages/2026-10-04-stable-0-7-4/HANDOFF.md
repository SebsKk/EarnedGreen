# Handoff: release 0.7.4 candidate

## What changes (19 Stable files, through the payload)

The review and security plan's Stable batch (candidates A and B merged, PLAN.md change log 2026-10-04): every draft in `workstreams/2026-10-03-review-and-security/stable-drafts/` byte for byte (CANDIDATE-A.md, HOOKS.md; the init wrapper from artifacts/build-P4b.md; the secret hygiene script from artifacts/build-G1-G17.md), plus three files this package writes: the manifest (`promotion/build_payload.py`, release 0.7.4, release_notes gains 0.7.4), the notes (`promotion/make_notes.py`: the drafted notes widened to the batch, with D5, D6 and the VERIFIED sentence from this run) and `Evals/tools/secret-allowlist.json` (`promotion/secret-allowlist.json`, the 17 findings, each with a reason). Full list: proposed-changes.md.

## Status (2026-10-04, builder)

- 13 of 13 blocking checks pass (evidence/promotion-evals.json); promotion/manifest.json is awaiting-approval with minimum_passed 13.
- Dry run on the live repository: exit 3, see "Dry run" below.
- No live Stable file or card was edited, no git write, no paid call, no agent.

## Before approving (owner or lead)

1. Commit the working tree. The payload calls files outside Stable that are untracked or modified today, and a clone needs them: `awbp/repo_setup.py` (init), `awbp/secret_scan.py`, `awbp/secret-patterns.json`, `awbp/test_integrity.py` (pre-push hook and secret hygiene eval), `awbp/ci_templates.py` and `awbp/templates/` (init's CI templates), and the P4b edits to `awbp/mcp_server.py`, `awbp/eg_service.py`, `awbp/knowledge.py`. The release gate runs during -Approve and needs a committed tree anyway.
2. If any target or the stable manifest changes before approval, the hashes refuse: rerun `promotion/make_notes.py`, `promotion/build_payload.py`, `promotion/build_manifest.py` and the evals.

## Approve (owner only)

    powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-04-stable-0-7-4 -Approve -ApprovedBy "<owner>"

## After promotion (lead, in this order)

1. Apply the non-Stable edits: the 5 exact old/new pairs in `promotion/nonstable-edits.json`, in order: two each to `awbp/tests/test_org_platform_hooks.py` and `awbp/tests/test_org_platform_hook_failclosed.py` (their block example moves from `git reset --hard`, now an ask, to `git push --force origin main master`, a deny; the result equals the drafts byte for byte), and one to `.gitattributes` (adds `Claude/templates/pre-push text eol=lf`). The two tests fail on the new Stable without them (1 and 4 checks on the payload copy).
2. Re-quote the 8 card claims that quote functions the new `tools/init.ps1` no longer has (the init wrapper; artifacts/build-P4b.md, Left 1), to `awbp/repo_setup.py` (`merge_block`, `pointer_refs`, `describe`, `plan`, `apply`), then re-audit them:
   - tool-bootstrap-init claims 2, 3, 6, 10, 11, 12 (locator `Set-ManagedBlock`: line ending kept, parent folder created, ShouldProcess, prefix and suffix around the block, UTF-8 without BOM) and claim 4 (locator `Read-TextOrEmpty`: a missing and an empty file are both empty text). That is 7 claims.
   - tool-agentic-dispatcher claim 8 (locator `Set-ManagedBlock`, the ShouldProcess line). That is 1 claim.
   The card texts that describe init's own PowerShell functions need rewriting in a card round, since init now plans through the Python planner.
3. Re-read and ack the 2 section-changed claims (`python -B awbp/awbp.py knowledge ack <card>`): rule-eg-model-mapping-changes-gated claim 3 and tool-promote-and-rollback claim 15 (both quote the manifest's promoted_by, whose text is unchanged apart from the release number).
4. Cover `Runtime/stable/release-notes/0.7.4.md` with a card or an exclusion with a reason. Cover `Setup/review-and-security-sources.md` too, as Knowledge/AUTHORING.md and CANDIDATE-A.md ask; the knowledge check does not list Setup pages as coverage units today, so it will not flag it.
5. Rebuild: `python -B awbp/knowledge.py build`, then `python -B awbp/knowledge.py install-skill`. Then `awbp knowledge check` should be clean, and test_bundle, test_service, test_repo_setup (bundle cases) and test_org_mcp_knowledge_drift return to PASS. Rerun P4b's hosted regression then (it needs a clean knowledge check to build a bundle; not rerun here).
6. Write the cards of the synthesis tables (CANDIDATE-A.md lists which card quotes which entry), through candidates, an independent re-audit and then current.
7. Repositories set up before this release get the new hooks by running `tools/init.ps1` again; this checkout's own `.claude/settings.json` is in the payload.

## Open points for the owner (carried from the drafts, not acted on)

- HOOKS.md Left 2: whether a PreToolUse deny holds in bypassPermissions mode (two reads of the hooks reference disagreed); Left 4: asks become refusals under the PowerShell hook shell; Left 5: a missing launcher still blocks every hook; Left 6: a frozen test can still be changed through the shell (the gate catches it); Left 10: should a person's `--no-verify` push be visible, and should `drop table` and `rm -rf` stay asks inside scratch or build folders.
- build-P4b.md Left 5: keep `update` as an automatic setup action or make it opt in; CI templates on by default in init (now yes, `-NoCI` opts out).
- CANDIDATE-A.md points for the lead (O1 cost line says per repository rulesets on Team; PS.3 and PW.4 do not name locks and hashes; two cards lose their Sonnet 4.5 and Opus 5.5 quotes until a re-audit).
- Whether `Setup/evidence-and-external-corroboration.md` section 6 points to the new page (owner's choice).

## Dry run (2026-10-04, after the final eval run)

    powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-04-stable-0-7-4

Exit 3, a preview, approved false: all 19 targets validated (payload hashes match the manifest, every before hash matches the live file, the 8 new files do not exist yet), stable manifest hash matches, the eval gate (13 passed, 0 failed, minimum 13) passes. The release gate was not run (it runs at -Approve or with -CheckReleaseGate). The preview is saved as evidence/dry-run-preview.json. git status was the same before and after the dry run.

## How the evals were run (to repeat them)

From this package folder, with B4_SCRATCH set to a short folder under the system temp directory (outside the repository):

    python -B promotion/make_notes.py
    python -B promotion/build_payload.py
    python -B promotion/build_manifest.py
    python -B promotion/take_copies.py <scratch>
    python -B promotion/apply_payload.py <scratch>/cp
    python -B promotion/apply_nonstable.py <scratch>/cp
    python -B promotion/run_verify.py <scratch>/cb base <scratch>/bat --only evals      (and cp payload)
    python -B promotion/run_verify.py <scratch>/cb base <scratch>/bat --only awbp --shard K/4   (K 0 to 3, both copies)
    python -B promotion/rerun_suite.py <copy> <suite> <key> <times>   (for a differing suite; rows to evidence/suite-reruns.jsonl)
    python -B promotion/init_parity.py <scratch>/cp <scratch>/ip --out <scratch>/bat/init-parity.json
    python -B promotion/secret_hygiene.py <scratch>/cb <scratch>/cp <scratch>/bat
    python -B promotion/release_evals.py --base <scratch>/cb --payload <scratch>/cp --battery <scratch>/bat
    python -B promotion/build_manifest.py

The scratch folder of this run was deleted at the end by its exact path.
