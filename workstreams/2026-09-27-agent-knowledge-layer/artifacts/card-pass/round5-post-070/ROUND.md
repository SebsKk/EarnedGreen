# Card round round5-post-070

Written by `knowledge round` at 2026-09-29T13:36:12+0200 for C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen (release 0.7.0). The work list is
`C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070/worklist.json`; `Knowledge/AUTHORING.md` describes the round. Behaviour review covers: changes since git ba61178 (ba611786bd40) plus the working tree.

knowledge check: 208 cards, 116 problems (35 broken, 80 drift, 1 coverage; WARN lines: 0).

## Slices

| slice | cards | coverage items | weight | fixer brief | re-auditor brief |
|---|---|---|---|---|---|
| S1-rule | 19 | 0 | 65 | `S1-rule-fixer.md` | `S1-rule-reauditor.md` |
| S2-rule | 14 | 0 | 65 | `S2-rule-fixer.md` | `S2-rule-reauditor.md` |
| S3-rule-finding-dead-end-procedure | 20 | 0 | 67 | `S3-rule-finding-dead-end-procedure-fixer.md` | `S3-rule-finding-dead-end-procedure-reauditor.md` |
| S4-procedure-lesson-tool | 22 | 1 | 69 | `S4-procedure-lesson-tool-fixer.md` | `S4-procedure-lesson-tool-reauditor.md` |
| S5-tool-definition | 21 | 0 | 63 | `S5-tool-definition-fixer.md` | `S5-tool-definition-reauditor.md` |

## Lead only (no fixer touches these)

(none)

## Issues whose sources changed

- issue-instrument-defect-count: changed Runtime/stable/manifest.json; cited by no card
- issue-regime-labels-for-positive-families: changed Runtime/stable/manifest.json; cited by no card
- issue-stale-tools-adaptive-paths: changed Runtime/stable/manifest.json; cited by no card
- issue-startup-steps-differ: changed AGENTS.md, Core/runtime.md, Claude/BOOTSTRAP.md, Codex/BOOTSTRAP.md; cited by procedure-earned-green-startup
- issue-medi-ny-baseline-strength: changed Runtime/stable/manifest.json; cited by no card
- issue-replication-history: changed Runtime/stable/manifest.json; cited by no card
- issue-readme-release-stale: changed Runtime/stable/manifest.json; cited by no card
- issue-verdict-vocabulary: changed Core/runtime.md, Core/knowledge-modules/verification-evidence.md, Core/knowledge-modules/objective-integrity.md; cited by no card
- issue-objective-ledger-scope: changed Core/runtime.md, AGENTS.md, Core/knowledge-modules/objective-integrity.md; cited by no card
- issue-workstream-design-references: changed Core/policies/workstream-logging.md; cited by no card
- issue-candidate-files-referenced-by-stable: changed Runtime/stable/manifest.json, Runtime/adaptive-modes.json; cited by no card
- issue-provenance-ladder-wording: changed Runtime/stable/manifest.json; cited by no card
- issue-loop-floor-trial-counts: changed Runtime/stable/manifest.json; cited by no card
- issue-silent-defect-rate-definition: changed Runtime/stable/manifest.json; cited by no card
- issue-envelope-number-attribution: changed Runtime/stable/manifest.json; cited by no card
- D-check-kinds-count: changed Core/knowledge-modules/verification-loop.md, Runtime/stable/manifest.json; cited by no card
- D-mcp-tool-rename: changed Runtime/stable/manifest.json; cited by no card
- A-loop-module-lacks-retraction-scope: changed Runtime/stable/manifest.json, Core/knowledge-modules/verification-loop.md, Core/knowledge-modules/loop-control.md; cited by no card
- A-weakening-undefined: changed Core/runtime.md, Core/knowledge-modules/verification-loop.md; cited by rule-never-weaken-checks, rule-unexpected-output-diff-is-regression
- issue-strategy-benchmark-not-in-manifest: changed Runtime/stable/manifest.json; cited by no card

## Steps

1. One fresh agent per slice with its fixer brief. Slices share no card, so they run in parallel.
2. When a slice's fixer log exists, a different fresh agent re-audits the slice with its re-auditor brief.
3. Cards a re-audit fails go back to a fixer (those cards only), then to a new re-auditor. Repeat until
   every card passes, or the lead rules on a recorded disagreement from the quotes.
4. The lead handles the lines and issues above, coverage exclusions, concerns' lead lists, proposals
   from the logs, and sets re-audited new cards from candidate to current.
5. Then `knowledge check` (no broken, no drift), `knowledge build`, `knowledge install-skill`,
   `knowledge check --installed-skills`, and `awbp/tests/run_all.py --only knowledge`.
6. Log the round in the workstream. The next round takes `--since C:/Users/kaczm/Desktop/GithubRepos/EarnedGreen/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round5-post-070`.
