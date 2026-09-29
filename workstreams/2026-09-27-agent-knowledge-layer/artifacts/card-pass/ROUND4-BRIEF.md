# Card round 4: re-sync the knowledge cards to the 2026-09-28 state

Earned Green's cards (`Knowledge/data/cards/*.json`) tell coding agents the rules, measured findings, dead ends
and tool usage. Authority: `Runtime/stable/manifest.json` (release 0.6.9, live), then `Core/`, then the code for
what code does, then the documents. Every claim quotes its source verbatim at a locator, with a section hash.

## What changed since round 3 (read the logs for detail; all in `artifacts/owner-decisions/`)

- Documents: W4 (`W4-doc-remainders.json`), W5 (`W5-doc-final.json`), O7 (`O7-docs.json`, including the new
  CONTRIBUTING.md), and the lead's BENCHMARKS family-1 fix: family 1 is the edition PDF renderer rework
  (`vextrum-era-v3-gen4`), heading now "Family 1 — edition PDF renderer rework (JS)"; family 3's heading is
  "Family 3 — analytics era rework on an existing API surface (Python)". Both headings are UNCOVERED until a card
  cites them: the owners of `finding-forcing-loop-hard-families` and `finding-loop-floor-at-bare-canary` re-point
  their claims to the new headings.
- Code, batch 2 and follow-ups (`B1-strategy-and-archive.json`, `B2-model-advice.json`, `F5-batch2-followups.json`):
  the strategy proposal is advice and the strategy stays `undeclared` until `awbp task --strategy X --reason ...`;
  one task per working copy (`.agentic/task.lock`, archive of a finished or abandoned task, a live task refused
  with exit 3 and the `git worktree add` command, `--finish`, `--archive-anyway`, an exclusive `task.claim`);
  model selection is advice (automation_allowed false by default; Claude slots name family aliases).
- Org-readiness round (`org-readiness/PLAN.md`; `O1-cli.json` ... `O6-tests.json`, `P1-platform.json`,
  `P2-cli.json`, `P3-tests.json`):
  - every printed next step is a runnable command (eg_paths.cli_command; never a bare `awbp`), one ordered Next
    list after `awbp task`; `--json` on task/check/probe/status; ONE exit-code table for every subcommand
    (0 ok, 1 red, 2 usage or missing prerequisite, 3 refused, 4 integrity, 5 stopped); `awbp --version`;
  - the probe counts hunks in test files as check additions, so a covering repo test reaches EARNED; EARNED and
    NOT EARNED print counts and hunk ids; NOTHING TO PROBE fires when no hunk is substantive;
  - OWNER DECISION: the pre-submit gate FAILS while a ledger requirement has no proof (a check naming it via
    `requirement_ref`, or an evidence.json requirements row verified with a command the gate re-runs, or
    not_applicable with a reason); an empty change is warned and does not finish the task; the probe verdict is
    surfaced as a warning;
  - `knowledge check` separates BROKEN data from DRIFT; code-file claims should locate a def/class/assignment
    (.py) or a function (.ps1) and hash only that node (whole-file claims get a WARN: convert them);
  - MCP: eg_status returns `cli` and `cli_powershell` and the roots; 25 tools outside the checkout
    (AWBP_MCP_ALL_TOOLS=1 lists 34); eg_repo_status shows task, strategy, check, probe and gate state;
  - routing vocabularies live in `awbp/risk-signals.json` (one `security` list for both routers); `awbp/eg_paths.py`;
    `awbp/modules/` copies and `awbp/findings-index.json` removed; routing decisions unchanged;
  - hooks run through a portable launcher and FAIL CLOSED; PowerShell and Python found by `tools/_python.ps1`;
    setup's WSL and Codex are optional; evals and the release gate write to the temp folder, not `Evals/reports`;
    `awbp/tests/run_all.py` runs every suite; doctor checks pointers only for installed platforms.
- Owner rulings still binding: the adversary step is optional, highly recommended for complex or high-risk tasks;
  self-authored checks measured zero correctness lift and are optional; the manifest wins over documents.
- The 0.7.0 candidate (`Research/candidate-packages/2026-09-28-stable-0-7-0`) is NOT promoted: cards cite the live
  0.6.9 Stable files, never the candidate payload.

## Your work list

`artifacts/card-pass/round4-problems.json`: "owner" (card id -> slice), "problems" (knowledge check lines per card),
"behaviour_review" (cards whose own text names something that changed, with the matched keywords).
- FAIL, quote gone or heading renamed: find the corrected text, re-quote it or restate the claim from the new text,
  re-point the locator, recompute the hash.
- FAIL, source section changed (drift): re-read the section; if the claim still holds, ack; if not, correct the
  card to the source and the code.
- WARN, whole-file hash on a code file: give the claim a locator naming the def, class, assignment or function it
  quotes, recompute, check it validates.
- behaviour_review: verify the card's text against the changes above AND the code; change only what is now wrong.

## Hard rules

Edit ONLY the card files of your slice in `Knowledge/data/cards/`. Never edit issues.json, concerns.json, documents,
code. Never run `knowledge build`, `knowledge fmt` or `install-skill`. You may run from the repository root:
`python -B awbp/awbp.py knowledge check` (read only the lines naming your cards), `knowledge hash <path>
"<locator>"`, and `knowledge ack <id>` only for your cards after re-reading the changed source. After editing a
card, reformat just that card:
`python -B -c "import sys,json;sys.path.insert(0,'awbp');import knowledge as K;p='Knowledge/data/cards/<id>.json';c=json.load(open(p,encoding='utf-8'));open(p,'w',encoding='utf-8',newline='\n').write(K.fmt_card(c))"`.
Always python -B. No git. Never restore or bulk-rewrite folders. Temporary files only in your own private scratch
folder. Plain words in card text, no em dashes in new text.
