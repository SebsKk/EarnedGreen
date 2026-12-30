# Card round round6c-pre-071

Written by `knowledge round` at 2026-09-29T20:28:59+0200 for <earned-green> (release 0.7.0). The work list is
`<earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6c-pre-071/worklist.json`; `Knowledge/AUTHORING.md` describes the round. Behaviour review covers: changes since the round snapshot <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6b-pre-071/sources-snapshot.json (2026-09-29T19:50:50+0200).

knowledge check: 209 cards, 77 problems (6 broken, 71 drift; WARN lines: 0).

## Slices

| slice | cards | coverage items | weight | fixer brief | re-auditor brief |
|---|---|---|---|---|---|
| S1-rule-dead-end | 9 | 0 | 42 | `S1-rule-dead-end-fixer.md` | `S1-rule-dead-end-reauditor.md` |
| S2-procedure-lesson-tool | 17 | 0 | 52 | `S2-procedure-lesson-tool-fixer.md` | `S2-procedure-lesson-tool-reauditor.md` |
| S3-tool | 14 | 0 | 44 | `S3-tool-fixer.md` | `S3-tool-reauditor.md` |
| S4-tool-definition | 16 | 0 | 52 | `S4-tool-definition-fixer.md` | `S4-tool-definition-reauditor.md` |

## Lead only (no fixer touches these)

(none)

## Issues whose sources changed

- issue-state-lives-in-wording-0-7-0: changed awbp/awbp.py; cited by lesson-ask-where-state-lives, tool-awbp-task

## Steps

1. One fresh agent per slice with its fixer brief. Slices share no card, so they run in parallel.
2. When a slice's fixer log exists, a different fresh agent re-audits the slice with its re-auditor brief.
3. Cards a re-audit fails go back to a fixer (those cards only), then to a new re-auditor. Repeat until
   every card passes, or the lead rules on a recorded disagreement from the quotes.
4. The lead handles the lines and issues above, coverage exclusions, concerns' lead lists, proposals
   from the logs, and sets re-audited new cards from candidate to current.
5. Then `knowledge check` (no broken, no drift), `knowledge build`, `knowledge install-skill`,
   `knowledge check --installed-skills`, and `awbp/tests/run_all.py --only knowledge`.
6. Log the round in the workstream. The next round takes `--since <earned-green>/workstreams/2026-09-27-agent-knowledge-layer/artifacts/card-pass/round6c-pre-071`.
