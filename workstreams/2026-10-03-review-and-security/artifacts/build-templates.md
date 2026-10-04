# Build log: templates T1, T2, T3, T4, T18 (plan step P4)

Written 2026-10-04 by the templates builder. Source of the work: synthesis.md group 2 (T1, T2, T3, T4, T18) and PLAN.md owner decisions O1 (no GitHub Team: the CI check shows red but cannot block a merge), O2 (free scanners), O3 (no AI review in CI), O8 (small Actions budget). Nothing committed; no git writes; no paid calls; no other repository edited.

## Status

Done: all five templates, the install command, fixtures, one test suite with bug-backs, checker mutants, a read only dry run of T2 on the two real FastAPI apps.
Not done here: running Semgrep and Bandit themselves (not installed on this machine, and installing is a download the owner did not approve), running the workflow on GitHub, cards (they wait for Stable candidate A, synthesis step zero).

## Files (all new unless marked)

| File | What |
|---|---|
| awbp/ci_templates.py | the command: `python -B awbp/ci_templates.py --target <repo> [--list] [--what-if] [--only T1,T3] [--tests-dir tests/security]`; never overwrites, reports kept or same |
| awbp/templates/ci/eg-required.yml | T1 reusable workflow, one job eg-required |
| awbp/templates/ci/eg-ci.yml | T1 caller: pull_request, push to main or master, merge_group, manual; concurrency per ref |
| awbp/templates/ci/sast_gate.py | T3 gate: blocks only on new high Semgrep or Bandit findings, and on a bare nosec or nosemgrep |
| awbp/templates/ci/migration_check.py | T18 Alembic checker (ast, never imports the migration) |
| awbp/templates/sast/hermes-semgrep.yml | T3 Hermes rules, 14 rules, each with a CWE |
| awbp/templates/sast/hermes-semgrep.py | Semgrep test target (`ruleid:` and `ok:` annotations); not installed into repositories |
| awbp/templates/sast/bandit.yml | T3 Bandit config |
| awbp/templates/security/test_route_auth_inventory.py | T2 pytest |
| awbp/templates/security/test_cross_tenant.py | T4 pytest |
| awbp/templates/security/eg_route_inventory.py | route walker shared by T2 and T4 |
| awbp/templates/security/eg_security_config.py | the repository's own facts and fixtures (written once, then edited there) |
| awbp/tests/test_ci_templates.py | the suite |
| awbp/tests/fixtures/ci_templates/ | fastapi_fixed, fastapi_broken, alembic_fixed, alembic_broken |
| awbp/mcp_exclusions.json (edited, one entry) | py:ci_templates listed as writes-files, so test_mcp_parity accepts the new module |
| artifacts/build-templates/checker-mutants.py | puts 12 bugs into the checkers on copies and confirms the suite goes red |
| artifacts/build-templates/outward-inventory.py | read only T2 dry run on a real app (stubs packages that are not installed) |

What the command writes into a target: .github/workflows/eg-required.yml and eg-ci.yml; .earned-green/ci/hermes-semgrep.yml, bandit.yml, sast_gate.py, migration_check.py; tests/security/test_route_auth_inventory.py, test_cross_tenant.py, eg_route_inventory.py, eg_security_config.py.

## Decisions

* One job, not one job per check. Every check is a step with continue-on-error, and a final Verdict step (if: always()) fails the job unless every check step ended in success; failure, cancelled, skipped or missing all fail. One runner start keeps minutes low (O8) and gives one status to require once O1 changes.
* Concurrency lives in the caller only: a caller and the reusable workflow sharing one group can cancel each other. Pull requests cancel older runs; pushes to the default branch do not.
* Test integrity and red on base: the other builder's awbp/test_integrity.py and awbp/red_on_base.py import other awbp modules (harness_checks, safe_git, pre_submit_gate, check_admission, project_detect), so a lone copy cannot run. The workflow checks out Earned Green into .eg (after the scans, so tests and scanners never see it) when the caller sets earned-green-repository and the secret EG_READ_TOKEN; otherwise both steps print a notice and pass. If the repository is configured but the checkout failed, the steps fail. Commands used, from those files' own usage lines: `python -B .eg/awbp/test_integrity.py --base "$EG_BASE" --labels "$EG_LABELS"` and `python -B .eg/awbp/red_on_base.py --base "$EG_BASE" --labels "$EG_LABELS" --title "$EG_TITLE"`; both are inputs, so they can follow later changes.
* gitleaks runs as the pinned binary (8.30.1, sha256 from the release asset digest), not gitleaks-action, which needs a paid licence for organisation accounts. Semgrep 1.179.0, Bandit 1.9.4 and pip-audit 2.10.1 are pinned by version. actions/checkout v7.0.1, setup-python v7.0.0, setup-node v7.0.0 are pinned to commit SHAs read from GitHub on 2026-10-04.
* Inputs and event fields reach scripts only through env; the suite checks that no `${{ }}` appears inside a run block.
* "New" for T3 means the finding sits on a line the change added (git diff --unified=0 against the base). One mechanism for both scanners. Semgrep's own --baseline-commit was not used because it doubles the scan time.
* T18 escape hatch: a line `# eg-allow: <kind> -- <plan of 20 characters or more>` in the migration turns that kind of BLOCK into ACK, so the expand and contract plan is in the diff. A shorter plan is itself a BLOCK.
* T2 matches the auth dependency anywhere in the dependency tree, by name, qualified name, module.name or factory name, because VextrumBackend's require_role and feature_gate are factories returning closures and the AI backend's require_internal depends on get_current_user. Mounted apps (VextrumBackend client_apps) are walked. FastAPI 0.13x and later keep included routers as lazy _IncludedRouter entries; the walker expands them (found while testing, FastAPI 0.141.1).
* T4 needs every authenticated route with an id path parameter to have a case or a NOT_TENANT_SCOPED line with a reason, so a new id route without a case fails. Each case also checks that the owner is not refused, so a case that 404s everyone cannot pass.
* Switches that relax a check (RAW_REQUEST_ON_WRITE_FAILS, UNCOVERED_ID_ROUTES_FAIL) default to failing and say "owner ruling" (O6).

## Tests

`python -B awbp/tests/test_ci_templates.py`: 226 passed, 0 failed, with two SKIP lines (Semgrep and Bandit not installed). Through the runner, `python -B awbp/tests/run_all.py --only test_ci_templates`: row SKIP, 226 passed, 0 failed (SKIP only for the two scanner lines).

Fixtures: fastapi_broken has three planted faults (GET /admin/export with no auth, POST /notes/import with a dict body, GET /notes/{note_id} with no owner check); alembic_broken has one destructive migration (drop_column of legacy_flag). The suite runs every template on the fixed copy (pass) and the broken copy (fail, naming the fault).

Bug-backs, each on a fresh copy of the fixed version, each caught and named:
* T2 and T4 (9): router auth removed; auth removed inside a mounted app; untyped body; raw Request on a write route; public route renamed so the list goes stale; tenant leak on read; tenant leak on write; forged tenant id in the body honoured; new id route with no cross tenant case. A bug-back counts only when pytest reports failed tests (an import crash does not count; that rule was added after the runner's sandbox showed a crash passing the exit code check).
* T18 (20): drop_table; drop_column in a batch; string narrowed; type change without existing_type; integer narrowed; text to varchar; NOT NULL column added without default; SET NOT NULL without default; empty downgrade; downgrade raises; no downgrade; raw SQL DROP COLUMN; DELETE without WHERE; a drop inside a helper that upgrade calls; acknowledged with a plan (passes, ACK); acknowledged without a real plan (blocks); index without concurrently (warns only); varchar to text (passes); DELETE with WHERE (passes); runtime SQL (warns only). Git mode: only migrations added since the base are checked; an edited old migration warns.
* T3 gate (on a real git diff, scanner output in the documented JSON shape): new high Semgrep finding blocks; new high Bandit finding blocks; new medium or low confidence high only reported; high on an untouched line only reported; no base commit reports and never blocks; missing scanner output fails; a bare nosec blocks; a nosec with eg-reason passes.
* T1: the Verdict script executed in bash passes when all succeed and fails for failure, cancelled, skipped and missing; the base and stack script executed in a temp repository for a pull request, a first push (all zeros) and an unknown base; every run block passes bash -n.
* Installer: what-if writes nothing; install writes the 10 files byte identical; rerun keeps an edited file; --only and --tests-dir; bad target, Earned Green itself, a tests dir outside the target and unknown ids exit 2.

Checker mutants (artifacts/build-templates/checker-mutants.py), each put into a copy of the checker, each made the suite go red: T2 auth match always true; T2 untyped check off; T2 mounts not walked; T4 accepts 200; T4 coverage off; T18 drop_column ignored; T18 narrowing judged wider; T18 downgrade unchecked; T3 gate blocks untouched lines; T3 gate ignores suppressions; T1 verdict passes a skipped step; installer overwrites. 12 of 12 caught.

Full runner, for the record (2026-10-04, shared tree with other builders): 10 FAIL rows, none from these files after the mcp_exclusions entry. They come from the in-progress awbp/secret_scan.py (not beside the gate in task packs, missing from mcp_exclusions, bytecode written), knowledge check acks after pre_submit_gate changes, and untracked new files (the tracked files row fails until the owner commits; it lists these fixtures too).

## Read only dry run on the real apps

Imported each app in a separate process with bytecode off; nothing written in either repository (git status in both showed no changes afterwards).
* VextrumBackend (FastAPI pinned 0.115.6 there, run with 0.141.1 here): 409 routes walked including the mounted client apps; 18 with no auth dependency: register, login, password recovery, health, /metrics, /v0/make-error, /v0/demo-shells and /v0/demo-shells/{slug}, /clients/acme/v0/ping, the Kairos auth and health routes, /clients/kairos-proposals/v0/tester. 13 bodies typed as a bare dict (workspace config, home config and layout, design manifest, exposure resources, skill library).
* AI backend: 41 routes, 15 with no auth dependency (login, OAuth discovery and token routes, /v0/mcp and the machine routes that check tokens inline, health, /metrics); 9 write routes taking the raw Request (evaluations proxy, OAuth register and token, MCP).
These are inventory facts, not verdicts: inline checks are invisible to the walker. Adoption means one reasoned line per route or a fix.

## What each template cannot catch

* T1: nothing blocks a merge until O1 changes; a repository can remove or edit the caller; detection picks pytest, mypy, ruff, npm scripts only when configured, and a repository without them gets a notice, not a failure; the workflow has not run on GitHub yet.
* T2: auth in middleware or inline in the endpoint body (shows as missing; list it with the reason); a dependency named like the auth dependency that checks nothing; wrong roles; untyped fields nested inside a Pydantic model; routes added at request time.
* T3: rule matching is unverified here (Semgrep not installed); a new finding on an unchanged line caused by a change elsewhere; classes no rule covers (missing authorization above all, hence T2 and T4); first pushes with no base report only. The SSRF rule skips URLs that start with a literal scheme and host, so a caller controlled path on a fixed host is not flagged.
* T4: leaks through list or search endpoints without an id in the path; partial leaks inside a 200; cases written wrongly; a tenant boundary the token does not carry. It needs the repository's own two tenant fixtures before it can run at all (an untouched config fails loudly).
* T18: dynamic operations (getattr, helpers imported from other modules); SQL built at runtime (warned); table size and lock time; code still reading a dropped or renamed column; drift between models and the database (alembic check needs a database); whether downgrade really reverses upgrade; data loss inside UPDATE; plain .sql migrations. squawk and alembic check were not researched, so this is our own small checker.

## Left and open questions

* Run `semgrep --test` in awbp/templates/sast and load bandit.yml with Bandit once the owner allows installing them (a free pip install); fix any rule the annotations show wrong.
* First real run on GitHub in one product repository, to measure minutes against O8.
* Earned Green is private: the workflow needs a read only token secret (EG_READ_TOKEN) and the earned-green-repository input for the G2 and G5 steps; who issues that token is an owner question.
* If test_integrity.py or red_on_base.py change their command line, update the two input defaults in eg-required.yml.
* Cards for T1 to T18 wait for Stable candidate A (synthesis step zero).
* git add of the new files is the owner's (tracked files row).
