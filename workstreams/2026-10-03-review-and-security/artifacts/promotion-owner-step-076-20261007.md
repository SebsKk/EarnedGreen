# Owner promotion step and rollout prerequisites

Date: 2026-10-07. The owner approved 0.7.6 promotion and its full release gate exception in this chat. Approval is recorded in the candidate evidence. Execution is pending. Stable remains 0.7.5 until the owner command completes.

## Owner command

HANDOFF.md owner rule 7 says: "Never pass -Approve to promote-candidate.ps1; Stable promotion is the owner's step."

Run this once in PowerShell. It validates the five reviewed payload hashes, saves rollback files, installs the payloads and records the exception. The agent will then check the promotion record and installed hashes, apply the prepared public test updates and recheck changed card citations.

```powershell
& 'C:\Users\kaczm\Desktop\GithubRepos\EarnedGreen\tools\promote-candidate.ps1' -Candidate '2026-10-06-f103-hook-events' -Approve -ApprovedBy 'Owner approval in chat on 2026-10-07' -SkipReleaseGate -SkipReleaseGateReason 'Owner approved the full release gate skip for 0.7.6 in chat on 2026-10-07. Forbidden evaluation coverage and full current regression remain unverified. Scoped public controls and independent same family verification are recorded in the candidate report.'
```

This command neither commits nor pushes. Permission for those actions is separate for each occasion. Full release coverage stays unverified.

## Airflow and other products

No scanner installation on the Airflow SSH server is needed for the proposed Earned Green CI checks. The reusable workflow runs on a GitHub Actions Ubuntu runner. It installs the pinned Semgrep and Bandit versions inside that job. This is verified from the candidate workflow declaration, not a completed CI run.

Local agent hooks are installed on a machine where an agent edits and pushes the repository. They are separate from the product server. Do not install hooks on an operational server just to enable CI.

Karol owns the private repository read credential and the CI inventory credential. Missing inventory access must remain explicitly NOT CHECKED. Do not substitute a personal login token or invent a client list. Existing deploy runtime requirements, including the AI meter, are separate from these scanner checks. Their server state was not inspected.

Merging Airflow changes to master can run its existing deployment workflow. Prepare the rollout as a reviewed branch and establish the deployment consequences before merge. No SSH session, server install, workflow dispatch or deployment has been performed.

## Continued preparation

Six candidate rollout plans have no conflicts. Planned workflow and Python gate hashes match the five reviewed 0.7.6 payloads. Read rollout-candidate-076-plans-20261007.json. These are plans, not installed product changes.

Continue platform integration and native Linux performance verification. Then publish an approved Earned Green commit, pin the product workflow to that exact commit, install one product at a time and inspect its first permitted CI result. Record catches, misses, false alarms and incomplete checks. M5 remains open.


### Owner executed 0.7.6 promotion on 2026-10-07

Stable is now 0.7.6. Five installed payloads and four rollback files match the record. Installed public controls passed 37 hook, seven Bandit coverage and 84 SAST assertions, with zero failures. Three Windows scanner availability skips remain. The separate GPT verifier checked the payloads and three guidance edits. Knowledge build and check passed with 251 cards and zero problems.

F103, F104 and F107 are installed within their tested scopes. Six refreshed product plans have no conflicts. Product installation and deployed CI are pending. F105 native Linux product performance, M2 real database integration and M5 measured workflow outcomes remain open. The approved full gate exception stays recorded. No git write or deployment ran.

Next: obtain separate permission for the concrete promotion commit package, then publish and start VextrumBackend rollout. Evidence: artifacts/promotion-status-076-20261007.md.
