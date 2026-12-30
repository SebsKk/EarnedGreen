# Contributing to Earned Green

For people and agents who maintain this repository. To use the harness on another repository,
read [`START-HERE.md`](START-HERE.md) (agents) or the [README](README.md) (people) instead.

Commands below run from the root of this checkout. Write `python3` where that is the name of
Python 3.11 or newer.

---

## The owner's rules

- **Git is the owner's step.** Contributors and agents stop at the working tree and report the
  files they changed. They do not stage, commit, push or rewrite history.
- **Never weaken a check to reach green.** Do not weaken tests, hide failed checks or mark
  incomplete work done (`Core/runtime.md`, rule 10). A frozen check is never edited to pass; add
  a check instead.
- **Stable changes only through a candidate package and `tools/promote-candidate.ps1`**, with the
  owner's approval (see "Changing Stable" below). Research writes candidate packages only and
  never edits Stable directly (`AGENTS.md`).
- **Every fix comes with a check seen failing.** Run the new check on the code before the fix
  (red), after it (green), and once more with the fix reverted in a scratch copy, to show it
  bites. The owner logs under `workstreams/` record these three runs for each fix.
- **Run Python with `-B`**, and keep temporary files out of the checkout.
- **Records and logs name no machine.** Workstream logs, reports under `Evals/reports/`, candidate
  packages and release records write paths in portable forms: inside the checkout repo-relative
  (or `<earned-green>/...`), the temp folder `<temp>/...`, the home folder `~/...`, never the user
  name. The tools that write them do this (`ConvertTo-EGPortableText` in `tools/_python.ps1`), and
  `awbp/tests/test_org_machine_agnostic.py` fails on any tracked file that names this machine or
  any user's home folder.

Stable is `Runtime/`, `Core/`, `Router/`, `Models/`, `Research/sources/`, `AGENTS.md`,
`CLAUDE.md`, `Claude/BOOTSTRAP.md` and `Codex/BOOTSTRAP.md`.

---

## Run everything

The `awbp` command can be installed editable from your clone ([`Setup/install.md`](Setup/install.md));
every suite still prints and checks the runnable-path form (`run_all.py` sets `AWBP_CLI_FORM=path` for each
suite), so an install on your machine never changes a result.

### The Python suites

```bash
python -B awbp/tests/run_all.py
```

It discovers every `awbp/tests/test_*.py`, runs each as `<this interpreter> -B <suite>` in
parallel, and prints one table. Each suite gets fresh `HOME`/`USERPROFILE`, `TEMP`/`TMP`/`TMPDIR`
and `AWBP_ANCHOR_DIR` folders, removed afterwards. The exit code is 0 only when every row is PASS
or SKIP. Options: `--jobs N`, `--json PATH`, `--only PATTERN` (a glob such as `"test_mcp_*"` or a
plain substring), `--timeout SECONDS`, `--no-knowledge`, `--no-tracked`.

In WSL, run it from a clone inside the Linux file system (for example `~/src/earned-green`), not
from `/mnt/c`: every file read there crosses to Windows, and on 2026-09-28 `test_mcp_v2.py` took
656 s through `/mnt/c` against 27 s from a native copy, close to the runner's 900 s per-suite
timeout (and past a server call's own 180 s limit when the machine was also busy).

Run it in a whole clone. Knowledge cards cite files under `Research/` and `workstreams/`, and some
suites read them, so a copy without those folders reports those cards as broken and fails or
crashes those suites; that says nothing about the harness.

On Windows, keep `TEMP` short. With `TEMP` about 100 characters deep, git inside several suites
fails with `Filename too long` and those suites crash. Keep the checkout's path short too (for
example `C:\src\EarnedGreen`) or enable long paths (`LongPathsEnabled`): several suites build
nested fixture folders, and a checkout already deep in the
file system can push them past the 260-character path limit, which shows up as a failing or hanging
suite rather than a clear error.

`npm test` runs the same command with the first of `python3` and `python` that is Python 3.11 or
newer; `npm test -- --only <pattern>` passes options through. With pytest installed,
`python -B -m pytest awbp/tests` reaches the same verdict for every suite (`awbp/tests/conftest.py`
calls the runner's own `run_suite`).

Besides the suites, the runner adds two rows:

- `awbp knowledge check`: fails while any knowledge card is broken or drifted (see "After a doc or
  code edit").
- `tracked files`: fails while a module that `awbp/*.py` or a suite imports, a suite, the runner,
  `conftest.py` or anything under `awbp/tests/fixtures/` is not tracked by git. That row turns
  green only after the owner commits the new files.

Without PowerShell or pytest, a suite that needs them runs the rest and prints a `SKIP:` line with
the reason, and `run_all.py` reports it as SKIP with that reason, not FAIL, when the rest passes.

### The Evals and the release gate (PowerShell)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File Evals/run-evals.ps1 -OutputPath <scratch>/routing.json
powershell -NoProfile -ExecutionPolicy Bypass -File Evals/run-model-routing.ps1 -OutputPath <scratch>/model-routing.json
powershell -NoProfile -ExecutionPolicy Bypass -File tools/release-gate.ps1
```

`run-evals.ps1` checks 12 routing cases and `run-model-routing.ps1` 10 model-routing cases. Without
`-OutputPath` each writes its report to `earned-green-reports/` in the temp folder, so a run never
dirties the checkout; pass `-OutputPath` to keep a report as evidence (promotion does).
`Evals/validate-outcome-harness.ps1` is the one exception: it writes under `Evals/reports/` on purpose,
because fixture admission reads its records there.

`tools/release-gate.ps1 [-Mode infrastructure|promotion|full] [-Require <ids>] [-OutputPath <file>]`
runs every Evals script, the JSON and PowerShell parse checks, `tools/doctor.ps1`, the Python suites
through `run_all.py` and `knowledge check`. It writes nothing into the checkout unless `-OutputPath`
names a file: its own report and each suite's report go to a folder under the temp directory, named
`parts_folder` in the gate report. The three modes:

- `infrastructure` (setup's check that a clone works): the suites run with `--no-tracked`.
- `promotion` (what `tools/promote-candidate.ps1` runs): blocks on everything that proves the
  repository and the release, including the tracked-files row (a release is promoted from a committed
  tree) and doctor's repository rows. It records in `recorded`, with `why_not_blocking`, what only
  describes the operator's machine (doctor's rows tagged `machine`: global pointers, installed
  commands, platform, execution policy, long paths, OneDrive) or the programme (`objective-complete`,
  `twelve-executable-fixtures`, `verified-provider-config`, `secure-isolation-proof`). `-Require`
  (comma-separated ids; a candidate's `release_gate_requires`) makes named recorded checks block for a
  release that depends on them.
- `full`: the programme's completion gate, red until the whole objective is met; every check blocks.
  It is not a release gate: until 2026-09-29 promotion ran it, and every release needed
  `-SkipReleaseGate`.

On macOS and Linux use `pwsh` in place of `powershell`;
these scripts were tested under Windows PowerShell 5.1, and no run under `pwsh` on macOS or Linux
is recorded.

---

## Adding a test

- Name it `awbp/tests/test_<area>_<what>.py`. The runner finds every `test_*.py` in that folder.
- Make it a plain script that prints one line per check and, as its **last line**,
  `N passed, M failed` (one parenthetical may follow, such as `(12 s)`). Exit non-zero when any
  check failed. A suite that exits 0 with no such line, or with zero checks, is reported
  NO-SUMMARY, never PASS. A unittest suite may end with unittest's own `Ran N tests` and `OK`.
- When part of a suite cannot run on a host (no PowerShell, no pytest), run the rest and print one
  line `SKIP: <reason>`. Find PowerShell with `mcp_capabilities.powershell_executable()` rather
  than the literal `powershell`.
- Keep it hermetic. `run_all.py` sandboxes the suite, but a suite also runs alone: any test that
  runs `awbp task` must point `AWBP_ANCHOR_DIR` at a temporary folder (otherwise `awbp task`
  writes its freeze anchor under the real `~/.earned-green/anchors/`), and a test that starts
  PowerShell with a fake home must give that home `AppData/Local` and must not use the checkout as
  the child's working directory (otherwise Windows PowerShell writes
  `Microsoft/Windows/PowerShell/ModuleAnalysisCache` into it).
- Set `sys.dont_write_bytecode = True` in the suite and start children with `-B`.
- Show the new test failing on the code before the fix (see the owner's rules), then run the whole
  runner.

`awbp/tests/test_org_routing_modules.py` is a short example of the shape.

---

## Single sources of truth

Change a list or table in the one place that holds it. The tests named in the right column fail
when a copy drifts. Places are named by symbol, not line number, so they stay true as the code moves.

| what | where it lives | read by, and the tests that guard it |
|---|---|---|
| task-risk phrase lists (security, payments, data loss, mechanical and more) | `awbp/risk-signals.json`, loaded and validated by `eg_paths.risk_vocabularies` in `awbp/eg_paths.py` | `tools/route.ps1`, `adaptive_router.py`, `execution_strategy.py`; `test_org_routing_signals.py` |
| the oracle provenance ladder | `coverage_manifest.PROVENANCE_RANK` in `awbp/coverage_manifest.py`; `VALID_PROVENANCE` is derived from it | `oracle_plan.py`, the gate, the MCP tools; `test_org_harness_single_sources.py`, `test_mcp_parity.py` |
| awbp exit codes | `EXIT_CODES` in `awbp/awbp.py`, printed by `--help`; `LOOP_EXIT_TO_AWBP` there maps `verification_loop.py`'s own codes onto it | `test_org_cli_json.py`, `test_fix_check_exit_codes.py` |
| the modules copied into every task pack | `PACK_MODULES` in `awbp/prepare_context.py`: a short hand list plus `derived_check_modules()`, computed from the derived-check path's imports | `awbp task`, `awbp check` and `probe` (pack-skew warnings); `test_org_cli_pack.py` |
| the checkout root and the runnable command | `eg_paths.find_root`, `cli_command`, `cli_command_powershell` and `join_command` in `awbp/eg_paths.py` | every Next line, `eg_status` `cli`, the skill; `test_org_routing_eg_paths.py` |
| which Python and which PowerShell a `.ps1` starts | `Get-EGPython` (Python 3.11 or newer) and `Get-EGPowerShell` in `tools/_python.ps1` | every script under `tools/`, `Evals/`, `Setup/`; `test_org_platform_tools.py` |
| the MCP tools | knowledge tools in `mcp_server.TOOLS`, capability tools in `mcp_capabilities.SPECS`, one validator `mcp_capabilities.validate_arguments`; what is not exposed, with the reason, in `awbp/mcp_exclusions.json` | `test_mcp_parity.py`, `test_org_mcp_registry.py`, `test_mcp_server.py` |
| modes, risk levels, strategies | `adaptive_router.MODES`, `resolve_capability_profile.RISK_LEVELS`, `execution_strategy.STRATEGY_NAMES` | awbp's `--force-mode`, `--risk`, `--strategy` choices; `test_org_cli_choices.py` |
| knowledge cards | `Knowledge/data/` (cards, concerns, issues, exclusions, `skill.template.md`); everything else under `Knowledge/` is rendered from it | `knowledge check` fails when a rendered file differs from a fresh render |

---

## After a doc or code edit: the knowledge layer

Cards under `Knowledge/data/cards/` quote this repository's docs and code, and store a hash of
each quoted section. Editing a quoted section makes its claims drift; deleting a quoted sentence
breaks them. After an edit:

1. `python -B awbp/awbp.py knowledge check`. It lists broken data first, then drift, coverage and
   generated files, then a `by kind:` line, and ends with `N cards, M problems`. It exits 1 on any
   problem, drift included.
2. **Broken** (a quote no longer at its locator, a missing source or field): fix the card in
   `Knowledge/data/cards/<id>.json`, by correcting the quote or the locator, or restore the
   source.
3. **Drift** (the quoted section changed, the quote is still there): re-read the section. If the
   card still holds, run `python -B awbp/awbp.py knowledge ack <card-id>`. It prints each section
   it re-hashes, and exits 1 when the card or one of its quotes is missing. If the card no longer
   holds, rewrite it first.
4. `python -B awbp/awbp.py knowledge build` renders `Knowledge/*.md`, `index.json` and
   `skill/SKILL.md`. Drift does not block it; broken data does (it prints `not built` and exits 1).
5. `python -B awbp/awbp.py knowledge install-skill` refreshes the installed `earned-green` skill
   for Claude Code and Codex. `knowledge check --installed-skills` reports an installed copy that
   is out of date.

A code claim with an empty locator hashes the whole file, so any edit to that file drifts it;
`knowledge check` prints a WARN for each one. Give such a claim a locator (the name of a def,
class or assignment in a `.py` file, the function in a `.ps1` file) and ack it.

---

## Writing, changing and retiring knowledge cards

[`Knowledge/AUTHORING.md`](Knowledge/AUTHORING.md) is the procedure: the card lifecycle (candidate,
current, superseded, withdrawn; never deleted), what makes a card change, the authoring checklist, the
rule that no card becomes current before an independent re-audit passes it, and how issues are opened,
cited and retired. `python -B awbp/awbp.py knowledge round --since <previous round folder>` writes a
round's work list and a fixer and a re-auditor brief per slice into a folder outside `Knowledge/`.

---

## Changing Stable

1. Put the change in a candidate package under `Research/candidate-packages/<id>/`. It needs
   `run-manifest.json`, `claims.json`, `rejected-claims.json`, `source-registry.patch.json`,
   `proposed-changes.md`, `eval-plan.json`, `report.md`, `report.pdf` and
   `promotion/manifest.json` (`tools/promote-candidate.ps1` refuses a package without them).
2. Commit the working tree: the promotion gate fails on files a clone needs that git does not track.
3. Preview: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate <id> -CheckReleaseGate`
   runs `tools/release-gate.ps1 -Mode promotion` (minutes), prints the plan with the gate's result,
   writes nothing into the checkout and exits 3; a failing gate stops it naming each failing check. Without
   `-CheckReleaseGate` the preview skips the gate.
4. Only with the owner's approval: add `-Approve -ApprovedBy <name>`. That runs the promotion gate
   again, which must pass, then applies the payload and writes a promotion record (with the gate's
   recorded checks) and rollback copies under `Runtime/releases/<release>/`. `-SkipReleaseGate
   -SkipReleaseGateReason <why>` exists for an emergency and is written into the record.
5. After a promotion, rebuild the knowledge index (`knowledge build`), because it records the
   release, and re-sync the cards that cite what changed.
