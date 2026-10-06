# Findings from the G6 review command build

Local ids; merged into findings-ledger.md by the lead.

| Id | Date | Repo | Finding | Found by | Sev | Owner | Status |
|---|---|---|---|---|---|---|---|
| G6-1 | 2026-10-05 | EarnedGreen | Core/runtime.md asks for a "final diff reviewed" with no record; OPERATING_CONTRACT describes the lens panel in prose (synthesis Stable changes 3 and 4) | building G6 | low | AI (next Stable) | open |
| G6-2 | 2026-10-05 | EarnedGreen | procedure-agent-code-review's retire_when would retire it once a review command enforces the method; review.py only warns (O5), so a keep review could retire it wrongly | card update | low | AI | open: reword at re-audit |
| G6-3 | 2026-10-05 | EarnedGreen | nothing can tell a real review from a findings file written without one | design | info | owner (O5) | open by design |
| G6-4 | 2026-10-05 | EarnedGreen | the gate now warns review-record-missing on every git task with a change: a new standing warning under D6; count firings in the keep review | gate wiring | low | AI | open |
| G6-5 | 2026-10-05 | EarnedGreen | the CI review step is off by default (records local, merge commit hashes differ) | CI wiring | info | AI | open: team decision |
| G6-6 | 2026-10-05 | EarnedGreen | the 4 lenses are uncalibrated; no reviewer was run (no paid calls) | G15 | low | AI | open: one subscription run per lens |
| G6-7 | 2026-10-05 | EarnedGreen | the diff hash leaves out .agentic/, so tracked config there is outside the reviewed diff | hash design | low | AI | accepted, in card limits |
| G6-8 | 2026-10-05 | EarnedGreen | no hosted MCP tool for review (would read the user's repository) | eg_service rules | info | AI | decided |
| G6-9 | 2026-10-05 | EarnedGreen | 3 current cards changed, 6 acked, 1 new candidate; re-audit, build and install-skill pending | card update | low | AI | open |
| G6-10 | 2026-10-05 | EarnedGreen | run_all tracked-files row red until the new modules are committed | run_all | info | owner (commit) | open |
| G6-11 | 2026-10-05 | EarnedGreen | artifacts/history-measurement.md line 36 contains this machine's home folder and user name (fails test_org_machine_agnostic) | run_all | low | AI | open |
