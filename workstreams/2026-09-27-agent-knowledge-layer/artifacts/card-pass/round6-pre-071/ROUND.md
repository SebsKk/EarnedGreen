# Card round round6-pre-071

Written by `knowledge round` at 2026-09-29T19:20:23+0200 for <earned-green> (release 0.7.0). The work list is
`<earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6-pre-071/worklist.json`; `Knowledge/AUTHORING.md` describes the round. Behaviour review covers: changes since git 1c799ac (1c799aca67f5) plus the working tree.

knowledge check: 208 cards, 44 problems (9 broken, 35 drift; WARN lines: 0).

## Slices

| slice | cards | coverage items | weight | fixer brief | re-auditor brief |
|---|---|---|---|---|---|
| S1-rule | 9 | 0 | 34 | `S1-rule-fixer.md` | `S1-rule-reauditor.md` |
| S2-rule-finding-dead-end-procedure | 14 | 0 | 36 | `S2-rule-finding-dead-end-procedure-fixer.md` | `S2-rule-finding-dead-end-procedure-reauditor.md` |
| S3-procedure-lesson | 14 | 0 | 37 | `S3-procedure-lesson-fixer.md` | `S3-procedure-lesson-reauditor.md` |
| S4-lesson-tool | 16 | 0 | 36 | `S4-lesson-tool-fixer.md` | `S4-lesson-tool-reauditor.md` |
| S5-tool | 15 | 0 | 33 | `S5-tool-fixer.md` | `S5-tool-reauditor.md` |
| S6-tool-definition | 17 | 0 | 37 | `S6-tool-definition-fixer.md` | `S6-tool-definition-reauditor.md` |

## Lead only (no fixer touches these)

(none)

## Issues whose sources changed

- issue-state-lives-in-wording-0-7-0: changed awbp/awbp.py; cited by lesson-ask-where-state-lives, tool-awbp-task
- issue-setup-gate-platform-tools-intermittent: changed tools/release-gate.ps1; cited by procedure-clone-to-ready-setup

## Steps

1. One fresh agent per slice with its fixer brief. Slices share no card, so they run in parallel.
2. When a slice's fixer log exists, a different fresh agent re-audits the slice with its re-auditor brief.
3. Cards a re-audit fails go back to a fixer (those cards only), then to a new re-auditor. Repeat until
   every card passes, or the lead rules on a recorded disagreement from the quotes.
4. The lead handles the lines and issues above, coverage exclusions, concerns' lead lists, proposals
   from the logs, and sets re-audited new cards from candidate to current.
5. Then `knowledge check` (no broken, no drift), `knowledge build`, `knowledge install-skill`,
   `knowledge check --installed-skills`, and `awbp/tests/run_all.py --only knowledge`.
6. Log the round in the workstream. The next round takes `--since <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6-pre-071`.
