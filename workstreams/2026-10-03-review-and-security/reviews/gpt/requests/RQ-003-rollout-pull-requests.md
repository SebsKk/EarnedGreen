# RQ-003: review the rollout pull requests before the owner merges any

Kind: review with verdicts. Requested 2026-10-09 by the build lead.

## Why this matters

Earned Green is now being installed into the product repositories. Each pull request below adds CI, security tests, behaviour neutral route markers and configuration. Several of these repositories deploy on every merge to master, so a mistake here can reach production or leak a deploy secret. A check that is red for a reason a developer cannot fix will be ignored. Attack both.

Read first: HANDOFF.md and PLAN.md (owner rules), findings-ledger.md (rows from F-117 onward came from this rollout), artifacts/rollout-progress-20261007.md.

## Scope (read with gh; do not push, comment or merge)

| Repository | Pull request | Deploys on merge |
|---|---|---|
| ArtificialIntelligence | #8 gateway and cross person tests | yes (backend deploy) |
| ArtificialIntelligence | #9 client inventory endpoint and public route markers (stacked on #8) | yes |
| VextrumBackend | #6 Earned Green CI, route markers, cross tenant tests | yes (SSH deploy) |
| HermesPortal | #18 Earned Green CI, route markers, query helper rule, Webflow exemption | yes (Lambda deploy when src changes) |
| VextrumDataFlow | #4 Earned Green CI | yes (container deploy) |
| VextrumFrontend, HermesAirflow, KairosProposalAgent | draft pull requests opened later today (find them with gh pr list --head eg/setup) | see each body |

## What to attack

1. Production safety: does any pull request change runtime behaviour (route markers must be no op dependencies; compare the OpenAPI output or route table before and after if you can run the app offline); can anything in it run against a live service or database in CI; does any workflow pass more secrets than it needs (no `secrets: inherit`)?
2. Honest CI: is every failing check a true finding or a stated missing credential (ORG_GITHUB_READ_TOKEN is not set in most repositories; Karol owns it), never a fake failure or a silent pass? Are tests that cannot run in CI listed, not hidden?
3. Route markers: is each public_route reason justified by the route's code? Are routes that should need login marked public?
4. Cross tenant tests (VextrumBackend, AI platform): do they really fail when isolation breaks (try a planted leak on a copy outside every repository)? Is the stated coverage accurate?
5. Allowlist entries: each must name a fictional value or vendor file with a true reason; the Webflow entries must pin the exact file content.
6. Anything copied from another system or judged by a hand written list (owner rules).

## What a verdict means

One line per pull request: `Verdict <repo>#<n>: agree` or `disagree`. Agree means safe for the owner to merge as far as Earned Green is concerned (product findings it reports stay open for their owners). Add the `Reviewer:` line. Paths relative to a repository root or <temp>/...
