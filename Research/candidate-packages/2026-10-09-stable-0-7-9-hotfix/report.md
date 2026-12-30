# Stable 0.7.9 hotfix candidate

Ready for the owner to approve. Built on 2026-10-09 from main (Stable 0.7.8). Nothing is promoted. Only the fixes below; nothing else changes.

## What changes

1. **Red on base under bash -e (F-176).** GitHub runs a bash step as bash -eo pipefail, so the red on base step ended at the piped command with red_on_base.py's exit 3, before the lines that record NOT CHECKED, and the Verdict said REDBASE failure (FabrikamPortal PR 18, run 37949884890). set +e now wraps the pipeline, PIPESTATUS[0] is read, set -e comes back. Client identifiers and dependency names had the same pattern and lost their summary line on a failure; fixed the same way. Every other step was read: none reads an exit code from a pipeline under -e.
2. **Setup manifest hashes (F-177).** In .earned-green/setup-manifest.json of exactly the setup manifest schema, the 64 hex values under files are digest metadata (a warning) even when the path holds auth, in a full scan and in a diff. Everything else in the file is judged as before.
3. **Shared workflow.** .github/workflows/eg-required.yml is in the payload with the template's bytes, so both change in the promotion commit and test_shared_workflow passes before and after. The promotion commit is the new shared workflow commit; SHARED_WORKFLOW_SHA moves to it in a follow up commit.
4. **Stale pull request base (F-178).** For a pull request the base is the checked out merge commit's first parent when HEAD is the merge of the pull request's head, not pull_request.base.sha, which stays at the commit the pull request was opened against (57 of master's commits were judged on InitechProposalAgent #1, run 37950642907). Every diff based step reads it.
5. **New caller workflow (F-179).** In installed environment mode, the pull request that adds eg-ci.yml has no comparable base, so the dependency audit reports only (FabrikamAirflow #316, run 37950518768: 39 old advisories failed it).
6. **User home paths (F-180, owner priority).** The secret scan finds /home/<name>/, /Users/<name>/, /mnt/<drive>/Users/<name>/, C:\Users\<name>\ and C:/Users/<name>/ by shape. CI (EG_HOME_PATHS: block) and the pre-submit gate block in code and config files and warn in other files; the pre-push hook passes no setting, so it only warns (D6). Placeholders, example names, shared and service homes, URLs and longer paths are not a finding. Only a fingerprint is shown.

Promotion writes 8 files. promotion/manifest.json lists them with hashes; proposed-changes.md says what each does.

## Not done: the secret hygiene gate (F-172)

The release gate's secret-hygiene check (Evals/tools/check-secret-hygiene.ps1) still fails, so this promotion still needs the owner's gate skip. Counted on main today: 625 rows in 140 files, and only 39 are 64 hex hashes. The rest are 206 values in the card pass sources snapshots, long values in agent run transcripts (stream.jsonl and the outcome runs), and the scanner's own planted test fakes (awbp/tests/test_secret_scan.py and two copies of it). The PowerShell sweep is regex only, with no digest or file hash entry, so fix 2 does not reach it. A clean fix needs a reviewed entry per value or a file hash entry type in the sweep (a Stable tool change with its own tests). That is more than this hotfix. Ledger row F-172 has the breakdown.

## Evidence

- Release evals, LF scratch clone of main with the payload installed: 1151 passed, 0 failed, 3 skips (no semgrep or bandit here). evidence/release-evals.json, run_release_evals.py.
- Every workflow step now runs in the tests as GitHub runs it (bash --noprofile --norc -eo pipefail). With that change alone the 0.7.8 template failed the red on base checks for exit 3, 1 and 2: the defect reproduced before the fix.
- New checks: E0 and E1 (exit codes 0, 1, 3 and 2 through to the Verdict for red on base, client identifiers and dependency names); B0 to B4 (a pull request whose base.sha is stale while the target branch moved on with a planted key: the old base blocked on it, the new base judges only the pull request's change and still blocks on its own key); N1 (eg-ci.yml new in the change: report only); M0 to M5 (the manifest written by repo_setup.manifest_content, whole file and git diff, a provider key in the note still blocking, no exemption for any other shape, path or version); H1 to H6 (home paths with made up names in every shape, docs and config, the CLI with the hook's setting and CI's, the gate).
- Bug backs on a copy: 19 fixes taken out one at a time, each turned named checks red. evidence/bug-backs.json, bug_backs.py.
- run_all on the same clone with the payload, run alone: 132 rows, 124 pass, 7 skip with a reason, 1 fail: the card check (63 problems: cards that quote the changed files, the new release notes not yet covered, generated files), the refresh every release needs after promotion. 7622 suite checks, 0 failed. evidence/run-all-with-payload.json.
- Promotion dry run on an LF scratch clone: evidence/promotion-dry-run.json.

## Risks

- The new base needs the merge commit actions/checkout gives a pull_request event (fetch-depth 0 is already set). pull_request_target and other checkouts keep pull_request.base.sha.
- On the pull request that adds eg-ci.yml the installed environment audit judges nothing; it lists what it found.
- Home paths are caught in five shapes only. A real user whose name is on the placeholder list (alice, runner, ubuntu) is not flagged. Paths already in the repositories are not cleaned; CI judges added lines only.
- A caller pinned to an older Earned Green ref ignores EG_HOME_PATHS and has neither new secret scan rule.
- The before hashes are the committed LF bytes. If git rewrites line endings in a target first, promotion refuses with "Target changed".

## What the owner runs

From the repository root:

```
powershell -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-10-09-stable-0-7-9-hotfix -Approve -ApprovedBy Sebastian -SkipReleaseGate -SkipReleaseGateReason "secret-hygiene sweep: F-172, the same files fail with and without this release"
```

## After promotion

1. Commit the promotion. Its sha is the new shared workflow commit.
2. Set ci_templates.SHARED_WORKFLOW_SHA to that sha in a follow up commit and run awbp/tests/test_shared_workflow.py.
3. Refresh the cards that quote the changed files (tool-secret-scan, tool-eg-ci-workflow and the others the card check names), cover the 0.7.9 release notes and build, until the card check shows 0 problems.
4. Move the pin in FabrikamPortal, FabrikamAirflow, InitechProposalAgent and the other callers. FabrikamPortal can drop its setup manifest allowlist entry.
