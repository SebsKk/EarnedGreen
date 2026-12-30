---
description: Run the report-only vault hygiene scan and hand the findings to the owner without modifying anything
---

PROMOTED COMMAND CONTENT - lives at `Claude/commands/weekly-hygiene.md` because
`tools/promote-candidate.ps1` forbids writing into the live `.claude/commands/`
directory. To activate it as a real `/weekly-hygiene` slash command, the owner
copies this file manually into `.claude/commands/weekly-hygiene.md` (see
`Claude/commands/README.md`).

Run the zero-provider vault hygiene scan:

```
powershell -ExecutionPolicy Bypass -File tools/vault-hygiene.ps1 --output-dir "research-outputs/hygiene"
```

(Equivalent direct call: `python -B awbp/vault_hygiene.py --output-dir research-outputs/hygiene`; without `--output-dir` or `--write-report` it only prints the summary and writes nothing.)

The scan covers the repo's knowledge surfaces - `Core/`, the Router catalogs
(classic `Router/catalog/modules.json` and adaptive `Router/catalog/adaptive-modules.json`),
`Research/knowledge-base/`, `Research/sources/registry.json`, `workstreams/`, `Models/`
and candidate package docs - and reports four classes of drift:

1. **Cross-reference integrity** - files referenced by manifests, catalogs or markdown
   links that do not exist; tools that exist but no scanned doc mentions.
2. **Staleness** - model catalog `expires_at`, source registry `next_check`, active
   workstreams not updated within 7 days, claims past expiry/recheck.
3. **Contradiction candidates** - cheap targeted heuristics only (conflicting status
   for the same requirement id across ledgers, docs asserting v1 research-workflow
   artifacts where the v2 runbook exists, diverging candidate-package statuses).
   These are CANDIDATES for human review, never verdicts.
4. **Orphans** - knowledge modules in no catalog, findings never linked in the
   claims-rules map, workstream files missing from INDEX.md.

Then run the claims-rules validator so claim expiry flags dependent rules:

```
python awbp/claims_ledger.py --map Research/claims/claims-rules-map.json
```

Then the card step: plan the next knowledge-card round (`Knowledge/AUTHORING.md`, "The maintenance
round"). It writes the work list and the per-slice fixer and re-auditor briefs into its own folder and
changes no card:

```
python -B awbp/awbp.py knowledge round --since <last week's card-round folder, or none the first time> --out research-outputs/hygiene/card-round-<YYYY-MM-DD>
```

Report its summary line (cards with work, slices, broken, drift, coverage, behaviour review, hints) and,
from the `ROUND.md` it writes, the lead-only lines and the issues whose sources changed. Fixing the
cards is a separate round the owner starts with those briefs.

Hard rules for this command:

- **NEVER delete, edit or "fix" anything the scan flags.** The output is a dated JSON +
  Markdown report; remediation is a separate, human-reviewed change (optionally a new
  candidate package proposing the fixes). Review-before-commit always.
- The card step writes only its `--out` folder: never edit a card, `issues.json` or anything under
  `Knowledge/`, and never run `knowledge build`, `knowledge fmt` or `knowledge install-skill` here.
- Do not commit or push. Do not touch Stable (`Core/`, `Router/`, `tools/`,
  `Runtime/stable/`), global pointers or sibling repositories.
- Summarize the headline numbers (broken refs / stale / contradiction candidates /
  orphans) to the owner and list the specific items needing a decision.
- If the scan itself errors, report the failure honestly; do not fabricate a clean pass.
