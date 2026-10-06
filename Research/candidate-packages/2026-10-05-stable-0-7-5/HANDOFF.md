# Handoff: release 0.7.5 candidate

## What changes (10 Stable files, through the payload)

The review and security plan's follow up batch (PLAN.md change log 2026-10-04 and 2026-10-05, "next Stable
release"). Seven drafts written for this package in `promotion/drafts/` (each the live file plus the smallest edit
its item needs), the secret hygiene script from `workstreams/2026-10-03-review-and-security/stable-drafts/` byte for
byte, the notes (`promotion/notes-0.7.5.md`) and the manifest (`promotion/build_payload.py`). Full list:
proposed-changes.md. One non-Stable file for the lead: `awbp/tests/test_pre_push_hook.py`
(`promotion/nonstable-edits.json`, a create entry).

## Status

See report.md for the run's numbers. No live Stable file or card was edited, no git write, no paid call.

## Before approving (owner or lead)

1. Commit the working tree. The payload relies on files that are untracked or modified today: `awbp/client_identifiers.py`,
   `awbp/dependency_names.py`, `awbp/popular-packages.json` (the pre-push hook runs them), `awbp/review.py` and
   `awbp/review-lenses/` (Core and the contract now name them), the `awbp/repo_setup.py` options `--project-dir`
   and `--shared-hooks` (init passes them), and `awbp/secret-patterns.json` / `awbp/secret_scan.py` (the secret
   hygiene twin). The release gate runs during -Approve and needs a committed tree anyway.
2. If any target or the stable manifest changes before approval, the hashes refuse: rerun
   `promotion/build_payload.py`, `promotion/build_manifest.py` and the evals.

## Approve (owner only)

    powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-05-stable-0-7-5 -Approve -ApprovedBy "<owner>"

## After promotion (lead, in this order)

1. Apply `promotion/nonstable-edits.json`: create `awbp/tests/test_pre_push_hook.py` with the entry's content (LF;
   sha256 in the entry). It fails on 0.7.4 and passes on 0.7.5 (EV-PRE-PUSH-HOOK).
2. Re-quote rule-enforce-hard-boundaries-mechanically claim 1 (it quoted "Hooks must fail closed ...", which
   item 4 removes) to the new D6 line, and rewrite that card's summary and do[1], which state the old rule; re-audit.
3. Re-read and ack the 18 section changed claims in 13 cards (`python -B awbp/awbp.py knowledge ack <card>`), listed
   with claim numbers in evidence/knowledge-check-diff.json:
   - Core/knowledge-modules/security-boundaries.md: rule-enforce-hard-boundaries-mechanically 0 and 2,
     rule-human-approval-irreversible-actions 1, rule-never-expose-secrets 0, rule-treat-retrieved-content-as-data 2,
     rule-contain-mistakes 1.
   - Core/runtime.md: procedure-earned-green-startup 12 and 13, rule-completion-checklist 0 and 1,
     rule-requirement-ledger 5, 6 and 7, rule-verify-final-state 5, tool-agentic-dispatcher 10, tool-objective-check 0.
   - Runtime/stable/manifest.json (promoted_by, text unchanged apart from the release): rule-eg-model-mapping-changes-gated 3,
     tool-promote-and-rollback 15.
4. Cover `Runtime/stable/release-notes/0.7.5.md` with a card or an exclusion with a reason; rebuild
   (`python -B awbp/knowledge.py build`, then `install-skill`); `awbp knowledge check` should be clean.
5. Wording outside Stable that the hook change makes stale (not flagged by the knowledge check): the
   awbp/client_identifiers.py docstring and the card rule-no-client-identifiers-in-code say a registry set to block
   stops a push in pre-push (the hook now always runs it with --mode warn; CI and the gate still honour block); the
   card tool-secret-scan says the pre-push hook runs the secret scan and test integrity (now also G3 and G11);
   rule-enforce-hard-boundaries-mechanically do[4] describes the hook the same way.
6. Repositories set up before this release get the new hook by running `tools/init.ps1` again (refreshed while it
   still hashes to its setup manifest record).

## Open points (not acted on)

- The secret hygiene eval still exits 1 on this tree: its remaining findings are the pattern list's own
  (secret-name-assignment on `fix_authored_at` timestamps in 10 Evals fixtures and on digests in a knowledge layer
  snapshot), reported identically by secret_scan.py. The fix belongs to awbp/secret-patterns.json (RQ-002 pending).
- The promoted secret hygiene script keeps its "# DRAFT for ..." comment (as the 0.7.4 script did); a one line
  follow up.
- test_org_machine_agnostic fails on the live tree for a file outside this package (findings-G6 G6-11); recorded in
  EV-NO-MACHINE-PATHS.

## How the evals were run (to repeat them)

From this package folder, with B4_SCRATCH set to a short folder under the system temp directory (outside the repository):

    python -B promotion/build_payload.py
    python -B promotion/build_manifest.py
    python -B promotion/take_copies.py <scratch>
    python -B promotion/apply_payload.py <scratch>/cp
    python -B promotion/apply_nonstable.py <scratch>/cp
    sh promotion/run_battery.sh                       (Evals and the 4 awbp shards on both copies)
    python -B promotion/init_parity.py <scratch>/cp <scratch>/ip --out <scratch>/bat/init-parity.json
    python -B promotion/secret_hygiene.py <scratch>/cb <scratch>/cp <scratch>/bat
    python -B promotion/hook_mutations.py <scratch>/cb <scratch>/cp <scratch>/bat   (after the battery: it mutates cp)
    python -B promotion/rerun_suite.py <copy> <suite> <key> <times>   (for a differing suite; rows to evidence/suite-reruns.jsonl)
    python -B promotion/release_evals.py --base <scratch>/cb --payload <scratch>/cp --battery <scratch>/bat
    python -B promotion/build_manifest.py
    python -B promotion/write_metadata.py
