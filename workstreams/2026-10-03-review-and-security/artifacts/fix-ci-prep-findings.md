# Fixes for the five Earned Green defects found preparing the first CI run

Date: 2026-10-05. Source: ci-first-run-prep.md, findings 6 to 10. Nothing committed or pushed. Stable files (Runtime/stable, Core/, tools/) and the ArtificialIntelligence repo untouched; the other uncommitted work in the tree (ORG_GITHUB_READ_TOKEN rename, PLAN.md, deliverables) kept as it was.

## What changed, per defect

1. **Monorepo stack (finding 6).** `awbp/repo_setup.py`: `describe` now reads the Python manifests (pyproject.toml, setup.py, setup.cfg, Pipfile, requirements*.txt, alembic.ini) at the root and in every first level folder (hidden folders, node_modules, venv, dist, build, vendor and similar skipped). `choose_project` picks the project folder: the root when it has a manifest (unchanged behaviour), else the one first level folder that has one, else of several the one naming fastapi, else none with a note. An explicit `--project-dir` (CLI) or `project_dir` (eg_repo_setup input, MCP schema) wins; it must be plain relative segments. The stack is read from that folder and the security tests default to `<project>/tests/security` (`--tests-dir` still wins). The plan carries `project_dir`; `checked_paths` asks for `*/requirements*.txt` and the other first level manifests.
2. **Worktree hooks (finding 7).** The hooks folder is asked of git (`git rev-parse --git-path hooks`, `git config --show-origin --get core.hooksPath`, `git worktree list --porcelain`; fsmonitor and pager off, no prompt, ceiling at the target's parent, toplevel must be the target), so core.hooksPath at any config level and worktrees count; the file reading fallback now also lists the worktrees sharing the git dir. When the folder is shared with other worktrees, no pre-push hook is planned and a `WARNING:` note (stderr in the CLI) names the folder, the other worktrees and the opt in: `--shared-hooks` (eg_repo_setup `shared_hooks`). D6: the rest of the setup goes ahead; nothing is refused.
3. **Portable pointer block (finding 8).** A repository's block no longer holds a machine path: a sibling clone stays `../<name>/`; any other is named as "Runtime/stable/manifest.json in your Earned Green clone (the AI Space tool eg_status gives this machine's Earned Green command)", then "Core/runtime.md in that clone" and "tools/route.ps1 in that clone". The global pointers (`--global`, one machine's own files) keep the path.
4. **Workflow working directory (finding 9).** `awbp/templates/ci/eg-required.yml`: new input `working-directory` (default `.`, so existing callers are unchanged). The context step validates it (inside the repository, an existing folder), detects python and node there, and sets up Node also for a root package.json (`node_any`). Detected install, tests, type check and lint, the dependency audit (pip-audit on that folder's requirements, npm audit on its lock file) and Bandit run there; commands the caller sets still run from the root. Red on base gets `--project-dir` through `EG_PROJECT_DIR` only when the folder is not the root. `awbp/red_on_base.py --project-dir`: a test file inside the folder takes its runner from the folder and runs from it with its path relative to it; files outside run as before. `awbp/ci_templates.py`: `render()` fills `working-directory: "<project>"` into eg-ci.yml (root: byte for byte the template), `--project-dir` on its CLI; repo_setup plans eg-ci.yml through `render` with the chosen project. `eg-ci.yml` template: a commented `working-directory` line with its explanation. Note: a working-directory other than the root needs an earned-green-ref that contains `red_on_base.py --project-dir` (this change); the ref pinned in the AI branch (08fa360) does not.
5. **T4 skip marker (finding 10).** Design chosen: no skip, and no silent pass. `test_forged_tenant_in_body_is_ignored` is parametrized over the forge cases only and removed from the module (`del`) when there are none, so pytest neither runs nor skips it. A new test, `test_forge_cases_or_a_stated_reason`, fails while there is no forge case and `FORGE_NOT_APPLICABLE` (new, in eg_security_config.py, empty by default) gives no reason, and fails when both a case and a reason are set. So the untested case is either red or carries a written reason in the repository's config that the reviewer reads, like NOT_TENANT_SCOPED. Rejected: making test integrity treat setup manifest files as installs (it would let a skip shipped by the template, or one added later to an unedited copy, pass the check that exists to catch it, and the untested forge case would still be hidden); and a passing "not applicable" test without a stated reason (a silent pass).

For the AI platform branch, when it takes the new templates: set `FORGE_NOT_APPLICABLE` in backend/tests/security/eg_security_config.py to the finding already recorded ("no create in this API accepts a tenant id in the body"), set `working-directory: "backend"` in eg-ci.yml, and move earned-green-ref to a commit with these changes. The `test-change-approved` label is then not needed for the install.

## Files changed

* awbp/repo_setup.py, awbp/ci_templates.py, awbp/red_on_base.py, awbp/mcp_server.py (eg_repo_setup schema: project_dir, shared_hooks, git.shared_with, answer project_dir; handler passes them)
* awbp/templates/ci/eg-required.yml, awbp/templates/ci/eg-ci.yml (both also carry the earlier, uncommitted secret rename), awbp/templates/security/test_cross_tenant.py, awbp/templates/security/eg_security_config.py
* Tests: awbp/tests/test_repo_setup.py (test_monorepo, test_worktree_hooks, pointer checks), test_ci_templates.py (installer --project-dir, _monorepo_steps, forge reason), test_red_on_base.py (R16), test_test_integrity.py (I20), test_org_platform_tools.py (its init check expected the absolute path; now expects none)
* Cards (JSON and built Markdown): tool-repo-setup, tool-eg-ci-workflow, tool-red-on-base updated (text, CLI, new claims, one re-quote); tool-mcp-server, tool-bootstrap-init, lesson-check-must-be-seen-red, rule-authorization-on-every-endpoint re-acked (claims still true, sections moved)
* artifacts/fix-ci-prep-bugback.py (new)

## Tests and results

| Check | Before (baseline) | After |
|---|---|---|
| knowledge check | 247 cards, 0 problems | 247 cards, 0 problems |
| run_all | 6,158 checks, 0 failed | 122 rows, 118 PASS, 4 SKIP (the same allowed skips: semgrep and bandit not installed, pytest under the sandbox, CR on Git Bash); 6,239 checks, 0 failed |
| test_repo_setup | 168/0 | 211/0 |
| test_ci_templates | 246/0 | 276/0 |
| test_test_integrity | 62/0 | 64/0 |
| test_red_on_base | (sandboxed) | 53/0 in run_all, 55/0 run directly (R16 added) |
| MCP and hosted: test_mcp_v2, test_mcp_server, test_mcp_parity, test_service | pass | 801/0, 139/0, 135/0, 30/0 |
| test_org_platform_tools | pass | 54/0 (its init check asserted the absolute path in the block, finding 8 itself; now asserts no machine path) |

Bug-backs (artifacts/fix-ci-prep-bugback.py, each on a copy of awbp, the named check must fail): 13 of 13 caught. Defect 1: stack from the root only, describe reading the root only, eg_repo_setup dropping project_dir. Defect 2: shared folder written silently, hooks folder from files only (global core.hooksPath missed). Defect 3: machine path in the block. Defect 4: ctx detection at the root, audit at the root, red on base not told the folder, red_on_base.py running from the root, setup not filling working-directory. Defect 5: the skip marker put back (test integrity I20 fires new-skip-marker), no forge case passing without a reason.

Scratch run on the ArtificialIntelligence layout (scratchpad, git repo with root package.json, capabilities/evaluations/package.json stub, the real backend/requirements.txt copied, stub backend/app; no other real code), set up from a linked worktree as the prep did:
* `repo_setup.py --target <worktree>`: stack python, fastapi (alembic false), project_dir backend; 22 create, 0 conflict; T1, T3 and backend/tests/security T2 and T4 planned (before: T1 only); eg-ci.yml has `working-directory: "backend"`; AGENTS.md block with no machine path; no pre-push hook planned, WARNING naming the shared .git/hooks and the main worktree. Applied; a second plan: 22 same. The shared hooks folder has no pre-push file.
* Test integrity on the install commit against master: PASS with no label (one warning, test_id_pattern_compiles has no assertion, as before). Before: FAIL new-skip-marker.
* Red on base: from the root both new files "could not run" (runner unset); with `--project-dir backend` they run from backend/ (pytest ran them; the stub app gives errors, and test_cross_tenant is red by assertion because the unconfigured config states no forge reason).
* Secret scan on the diff: PASS.

## Left for later

* tools/init.ps1 (Stable) has no -ProjectDir or -SharedHooks; for the next Stable release. init still works: a monorepo is detected automatically and a shared hooks folder gives the warning.
* ci-first-run-setup-driver.py is superseded: `repo_setup.py --target <worktree> --plan-json` now plans the same files without the in process override.
