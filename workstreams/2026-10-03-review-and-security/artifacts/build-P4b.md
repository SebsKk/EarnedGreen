# P4b build log: repository setup as one capability (D5)

Date: 2026-10-04. No git, no paid calls, no agents, no edits to live Stable files or to other repositories. Every proof ran on scratch copies under the session scratchpad (p4b/), deleted afterwards; the reports are kept in artifacts/p4b/.

## What was built

| File | What |
|---|---|
| `awbp/repo_setup.py` (new) | The one setup planner. `describe(target)` reads a repository into a description (relevant files with content or sha256, the git hooks folder found without running git). `plan(description, sources)` is pure: the pointer block (same text and rules as init: the @AGENTS.md import rule, line ending kept, 0-byte file, BOM dropped, sibling or absolute or repository relative reference), `.claude/settings.json` from `Claude/templates/settings.json` with the installed note, every `Claude/hooks/` file, the pre-push hook (LF, path written in, a foreign hook kept), and the CI and security templates from `ci_templates.catalogue()` fitted to the stack. `apply(plan, target)` writes create and update rows only, each only while the file still is as planned; a conflict is never written; a refused plan writes nothing. Sources are layered folders (`--source drafts --source .`), first wins per file. CLI: `--target`, `--plan-json`, `--apply`, `--no-hooks`, `--no-ci`, `--install-hooks`, `--tests-dir`, `--describe-json`, `--global`, `--home`, `--earned-green-path`, `--source`. |
| `awbp/ci_templates.py` | Two small helpers so its logic is not copied: `dest_path(item, tests_dir)` and `tests_dir_problem(tests_dir)`; its own `plan()` and CLI use them (behaviour unchanged, test_ci_templates 226 passed). |
| `awbp/mcp_server.py` | New knowledge tool `eg_repo_setup` (in process, read only): input the description plus options and `page`; output the plan with content paged to fit the 36,000 character cap (pages sized from the file list's own size; a file larger than a page is split into parts). Output schema, `KNOWLEDGE_COVERS` `py:repo_setup` (parity), no shrink steps (a part is never cut). Hosted eg_status `tools.why` now names the setup planner. Module docstring lists the tool. |
| `awbp/eg_service.py` | `HOSTED_TOOLS += ("eg_repo_setup",)` and the docstring. |
| `awbp/knowledge.py` | `BUNDLE_SETUP`: the bundle now carries every file of `Claude/hooks`, `Claude/templates` and `awbp/templates` (hashed and verified like the rest), so the hosted tool plans from the bundle. |
| `awbp/tests/test_repo_setup.py` (new) | 102 checks: pointer block rules, hooks and settings conflict, pre-push cases, worktree and core.hooksPath detection, CI fitting and conflicts, description problems, apply (race, changed file, refused plan), CLI and tool give the same plan on three fixtures (plan_hash, rows, notes, joined content), every tool page fits the cap, the tool served from a real bundle plans exactly as the checkout. |
| `awbp/tests/test_service.py` | Health now counts `len(HOSTED_TOOLS)` (11, was a literal 10); a real HTTP call to `eg_repo_setup`, and the bundle still verifies after it. |
| `workstreams/.../stable-drafts/tools/init.ps1` | Replaced: a thin wrapper over `repo_setup.py` (see below). The hooks builder's draft it replaced is kept at `artifacts/p4b/init-hooks-builder-draft.ps1` (no other copy existed; written from the exact text read before replacing it, and its diff against the live init has the same hunks as before). |
| `artifacts/agent-hub-handoff.md` | Hand-off for the Agent Hub session. |
| `artifacts/p4b/` | `make_copy.py`, `compare_init.py`, `parity_proof.py`, `hosted_regression.py`, `bugbacks.py` and their JSON reports. |

Decision: a fourth action, `update`. The brief named create, same and conflict. Keeping init's behaviour needs a refresh of Earned Green's own content in an existing file (the managed pointer block, an Earned Green hook file in `Claude/hooks/`, a pre-push hook with the Earned Green marker), which is neither a create nor a conflict. `apply` writes create and update, never a conflict, and an update only while the file still has the hash the plan saw. Owner may prefer to make update opt in; it is one flag.

Decision: CI templates are now part of init by default (`-NoCI` opts out), fitted to the stack: the workflows always, Semgrep and Bandit when Python, the FastAPI route and tenant tests when FastAPI is named in a Python manifest, the migration check when Alembic shows. With no stack shown, only the workflows, and the plan says what was left out and how to include it.

Decision: with no Earned Green clone named (an Agent Hub user without a clone), the pointer block assumes the usual layout (`../EarnedGreen/...`, skipped silently where absent) and no pre-push hook is planned (it runs the clone's scanners by path).

## init.ps1 Stable draft

Keeps `-TargetRepo`, `-Global`, `-InstallHooks`, `-NoHooks` (hooks on by default, `-InstallHooks -NoHooks` refused, the hand merge rule), `-WhatIf` and the help text the tests read; adds `-NoCI` and `-PlanJson`. It finds Python with `tools/_python.ps1` (new requirement for init: Python 3.11+), passes its own checkout path and the resolved target, adds `--apply` unless `-WhatIf` or `-PlanJson`, and exits non zero when the planner refuses (exit 1) or fails.

Behaviour kept, on a copy with the drafts laid over it (`compare_init.py`): the old draft and the new init ran on 22 fixtures (empty folder, empty clone, 0-byte files, CLAUDE.md importing AGENTS.md, LF and CRLF files, a mention only, a stale block, a BOM, own settings by default and with -InstallHooks and -NoHooks, -NoHooks, -InstallHooks clean, foreign and old Earned Green pre-push hooks, core.hooksPath, a worktree, a stale hook file, a real sibling layout, -WhatIf, -NoHooks -InstallHooks, -Global): 22 of 22 gave the same files byte for byte and the same success or failure (the new one with -NoCI). `Evals/test-security-hooks.ps1` (the drafts' 225 cases, including every init case) on the same copy: 225 passed, 0 failed, 0 skipped.

Small differences, all stricter: an existing settings file is compared byte for byte (init's `-ne` ignored case and a BOM); a non UTF-8 AGENTS.md or CLAUDE.md is a conflict asking for its content instead of being rewritten garbled.

## Same plan from init and the MCP tool (`parity_proof.py`)

On a copy with the drafts, three fixtures: init `-PlanJson`, the stdio server (`awbp.py mcp`, every page) and the hosted service (a bundle built from the copy, `POST /tools/eg_repo_setup`, every page) with the description `repo_setup.py --describe-json` prints:

| Fixture | plan_hash | Counts | Result |
|---|---|---|---|
| empty | f5bdb97ba563 | 14 create | same rows, notes, content; init applied, every file as planned |
| CLAUDE.md importing AGENTS.md | 25c21cc913e1 | 13 create, 1 update | same; CLAUDE.md untouched |
| different settings.json | 1f138d34aecb | 13 create, 1 conflict | same; the settings file not overwritten |

The service was stopped and checked gone by PID (tasklist). The bundle in the copy had to be built with the live init at `tools/init.ps1` for the build: see "Left" item 1.

## Bugs put back (on a copy, `bugbacks.py`): 17 of 17 caught

Settings conflict overwritten; @AGENTS.md rule dropped; line ending not kept; apply over a file that appeared; apply over a changed file; foreign pre-push overwritten; --no-ci ignored; --no-hooks ignored; --install-hooks refusal ignored; edited CI template overwritten; FastAPI templates without FastAPI; the tool drops a content part; page budget ignoring the file list (pages overflow the cap); the tool not hosted; the bundle without awbp/templates; the tool covering nothing (parity); a mismatched sha256 accepted. The restored copy was green again (test_repo_setup 102, test_service 30, test_mcp_parity 135).

## Hosted regression (`hosted_regression.py`)

The knowledge layer's `hosted_baseline.py` (not edited) ran with `--compare baseline-answers.json` against two bundles served locally from one snapshot: after (as is) and control (the four P4b code files as before P4b, repo_setup.py removed, the card re-acked in that copy). The baseline script stops on a listed tool it does not call; the wrapper catches exactly that for eg_repo_setup and then makes the new tool's calls, so every earlier call is unchanged. Both services stopped and gone by PID.

* P4b (after against control): `GET /tools` (the new entry and the content hash; the first ten entries identical), `GET /health` (11 tools, content hash), eg_status (`tools.listed` 11 and the why line), and 8 new answers `repo_setup/...`.
* Earlier changes (control against baseline): 56 answers plus the earlier fields of health, status and tools: release 0.7.3 (knowledge_release, server version), the keep review's card changes (card counts and statuses, catalogue and list paging, menus, search and retrieve rankings, edited card text, the `retired` status enum), the new eg_retrieve and eg_search descriptions, and the concern list.
* Unexplained: none (checked field by field by the script).

## Knowledge check

The new tool changed `mcp_server.py` sections that card tool-mcp-server quotes (TOOLS, k_status): 6 drift lines. Re-read each section (every quote still there and still true) and ran `knowledge ack tool-mcp-server`: 216 cards, 0 problems. No build, no install-skill.

## Test totals

`python -B awbp/tests/run_all.py` at the end: 121 rows, 113 PASS, 4 SKIP (tools not installed here: semgrep and bandit, and three suites that SKIP on this machine as before), 3 FAIL, 1 CRASH; 5,977 suite checks passed, 3 failed. Knowledge check row: 216 cards, 0 problems.

* test_org_machine_agnostic (2 checks): my compare-init.json report named this machine's home folder. Fixed (`p4b/portable_reports.py` rewrote the reports with ~ and <user>); rerun: 25 passed, 0 failed.
* test_org_readme_mcp_example (1 check): README.md says the server lists 27 tools outside the checkout; it now lists 28. Fixing README (and the CAPABILITIES.md row: 36, 10 knowledge, 27) breaks card quotes: tool-mcp-server claims 21 and 22 quote "27 tools" and "all 36" in README.md, tool-claims-ledger and tool-eg-doctor quote that CAPABILITIES section, and 9 more claims drift. A re-quote needs `knowledge build`, which was out of scope, so README and CAPABILITIES were put back exactly and this one check stays red until the card round in Left 2.
* tracked files: 22 files not tracked by git, among them repo_setup.py and test_repo_setup.py, and earlier work (ci_templates.py, secret_scan.py, test_integrity.py, red_on_base.py and more). Clears when committed.
* test_knowledge_split CRASH: not from P4b. knowledge.py's split now requires retire_when on new candidate cards and the suite's fixture has none; the same crash happens on the control copy without any P4b change.

Targeted suites after the last change: test_repo_setup 102/0, test_mcp_parity 135/0, test_mcp_v2 801/0, test_mcp_server 139/0, test_bundle 34/0, test_service 30/0, test_ci_templates 226/0 (SKIP for semgrep and bandit).

## Left, for others

1. Promoting the init draft breaks 8 claims: cards tool-bootstrap-init (7) and tool-agentic-dispatcher (1) quote `Set-ManagedBlock` and `Read-TextOrEmpty` in tools/init.ps1, which the wrapper no longer has. They must be re-quoted to `awbp/repo_setup.py` (`merge_block`, `pointer_refs`, `describe`, `apply`) and the cards rebuilt in the same candidate. Measured on the copy: `knowledge check` showed exactly those 8 broken lines.
2. A card and doc round with a build: README.md (27 tools outside the checkout, 36 in all: now 28 and 37, and eg_repo_setup in the knowledge list), CAPABILITIES.md row mcp_server (36, 10 knowledge, 27), and card tool-mcp-server (claims 21 and 22 quote those README numbers; its text says the hosted service serves "ten tools in all" and "only those ten", the evidence says 27 and 36, the do and check lines name ten hosted tools), plus tool-claims-ledger and tool-eg-doctor whose CAPABILITIES quotes move with the row. Until then test_org_readme_mcp_example has one red check.
3. The tracked files row of run_all will name the new untracked files until they are committed (repo_setup.py, test_repo_setup.py).
4. The Agent Hub side: request body size and any count of ten (hand-off note).
5. Owner questions: keep `update` as an automatic action or make it opt in; CI templates on by default in init (now yes, -NoCI to opt out).
