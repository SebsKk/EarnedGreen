# First live Earned Green CI run: AI platform backend (prepared, not pushed)

Date: 2026-10-05. Target: Hermes-Intelligence/ArtificialIntelligence, local branch `eg/ci-first-run` from origin/master `d60fe65`, in a separate git worktree (scratchpad `ai-ci-worktree`). Nothing committed, pushed or opened as a pull request; no secrets added; no GitHub settings touched. The main working tree of ArtificialIntelligence was not edited.

## Files the branch would add

All new, untracked in the worktree:

| Path | Origin | Edited for this repo |
|---|---|---|
| `.github/workflows/eg-required.yml` | T1 template (reusable workflow) | no |
| `.github/workflows/eg-ci.yml` | T1 template (caller) | yes: inputs below |
| `.earned-green/ci/hermes-semgrep.yml`, `bandit.yml`, `sast_gate.py` | T3 | no |
| `.earned-green/setup-manifest.json` | setup (release 0.7.4, sha256 per file) | no |
| `backend/tests/security/test_route_auth_inventory.py` | T2 | no |
| `backend/tests/security/test_cross_tenant.py` | T4 | no |
| `backend/tests/security/eg_route_inventory.py` | T2/T4 shared | no |
| `backend/tests/security/eg_security_config.py` | T2/T4 config | yes: auth names, public list, raw body list, T4 case |
| `backend/tests/security/conftest.py` | new, written here | `eg_tenant_context` for T4 on `tests/portal_fixture.py` |

Not on the branch: the `AGENTS.md` pointer block (setup wrote it; reverted, because it holds absolute paths of one machine and CI does not need it), `.claude/settings.json` (conflict, kept), the Claude hooks and the pre-push hook (left out, see setup).

## Setup run

1. `repo_setup.py --target <worktree> --plan-json` (CLI as shipped): create 4, update 1, conflict 1.
   * update `AGENTS.md` (pointer block); create `pre-push` hook, `eg-required.yml`, `eg-ci.yml`, `setup-manifest.json`.
   * conflict `.claude/settings.json`: exists and differs, no manifest record. Hand merge needed; never overwritten.
   * Notes: stack detected `python=false, fastapi=false` (it reads only root manifests; the root has `package.json`, the backend lives in `backend/`), so T2, T3, T4 and T18 were not planned.
   * The pre-push hook target was the main clone's shared `.git/hooks/pre-push`, which every worktree of the repo (including the other session's) uses.
2. Applied with the same functions in process (`artifacts/ci-first-run-setup-driver.py`): the description's `stack` set to python and fastapi (no Alembic in the repo), tests folder `backend/tests/security`, no hooks. Result: create 10, update 1 (`AGENTS.md`, reverted after), conflict 0, skipped 0.

## Workflow settings (`.github/workflows/eg-ci.yml`)

* Triggers (template): pull_request, push to main/master, merge_group, workflow_dispatch; no path filters.
* `secrets: ORG_GITHUB_READ_TOKEN: ${{ secrets.ORG_GITHUB_READ_TOKEN }}` (only that secret, instead of the template's `secrets: inherit`).
* `python-version: "3.11"`, `node-version: "22"` (capabilities/evaluations requires Node >= 22.16; the portal tests start its offline engine).
* `earned-green-repository: "Hermes-Intelligence/EarnedGreen"`, `earned-green-ref: "08fa3605895a2e3a7cd2fbf1274d1f7ba3446be3"` (origin/main on 2026-10-05).
* `install-command`: `pip install -r backend/requirements.txt pytest==9.1.1`, `npm ci --ignore-scripts --prefix capabilities/evaluations`, start the runner image's preinstalled PostgreSQL, wait for `pg_isready`, set a random per run password (masked, exported as `PGPASSWORD` through `$GITHUB_ENV`). Joined with `&&` because the callee runs it with `bash -c` without `set -e`.
* `test-command`: `cd backend && TEST_POSTGRES_DSN=postgresql://postgres@localhost:5432/postgres python -m pytest -q -rs tests` (asyncpg takes the password from `PGPASSWORD` when the DSN has none; checked in asyncpg's connect_utils, not executed with a real password locally).
* `timeout-minutes: 25`. No `migrations-paths` (no Alembic).

How backend tests run today (evaluations-checks.yml): from `backend/`, `python -m pytest tests -q -rs`, with a Postgres 16 service container and `TEST_POSTGRES_DSN`. The Postgres tests (test_access_store, test_connections, test_portal_integration) also need Node and the Evaluations engine packages. The reusable workflow's job cannot receive a service container from the caller, so the runner's own PostgreSQL is used instead. Nothing is left out: the CI command runs the whole backend suite.

## Route authorization test (T2)

App: `app.main:app`. Auth dependencies: `get_current_user` and `require_internal` (`backend/app/auth.py`). 41 routes after the framework docs routes; 26 carry a dependency, 15 do not.

Public list (each reason read from the code):

| Route | Reason |
|---|---|
| POST /v0/auth/login | issues the token; checks email and password |
| GET /health | load balancer probe; returns status and two database booleans only |
| GET /.well-known/oauth-protected-resource | RFC 9728 metadata; static public document |
| GET /.well-known/oauth-protected-resource/v0/mcp | RFC 9728 metadata; static public document |
| GET /.well-known/oauth-protected-resource/v0/evaluations/machine/mcp | RFC 9728 metadata for the older MCP address |
| GET /.well-known/oauth-authorization-server | RFC 8414 server metadata |
| POST /oauth/register | RFC 7591 registration of a public client; grants no access by itself |
| GET /oauth/authorize | validates client and redirect, then sends the person to the consent page, which requires require_internal |
| POST /oauth/token | exchanges a PKCE bound single use code or a refresh token; that value is the credential |
| GET, POST, DELETE /v0/mcp | `caller()` (routes/mcp.py) requires a Space connection or an Evaluations machine token first; GET and DELETE then answer 405 |
| GET, POST /v0/evaluations/machine/{path:path} | `machine_principal()` checks the machine token and the owner's live role first |

Raw body list (write routes taking the raw Request, with the bound): the four `/v0/evaluations/api/{path}` write methods and machine POST (`read_body`: MAX_BODY cap, JSON only, proxied to the engine), `/oauth/register` (16 KiB, JSON object), `/oauth/token` (form encoded per RFC 6749, 16 KiB), `/v0/mcp` POST (1 MB, JSON-RPC), `/v0/mcp` DELETE (body never read).

Not public: `GET /metrics`. It has no check in `main.py`; the service binds 172.17.0.1 behind a reverse proxy whose configuration is not in the repo, so nothing in the repo shows it is private. T2 therefore fails on this one route.

## Cross tenant test (T4): applies, as cross person

One organization uses the backend (staff only), but agent connections belong to one person (`connections.revoke` checks `user_id` unless the caller is a Space admin). Configured:
* Case `agent connection`: A (fixture Space admin) creates a connection through the real sign in (register, authorize, approve); B (colleague, not admin) must get 403 or 404 on `POST /v0/space/connections/{connection_id}/revoke`; then A's own revoke must succeed.
* Fixture `eg_tenant_context` (`backend/tests/security/conftest.py`) on `tests/portal_fixture.py`: real FastAPI routers, a throwaway Postgres (TEST_POSTGRES_DSN, or pgserver locally) and the offline Evaluations engine (Node 22 plus `npm ci` in capabilities/evaluations). Restores the process environment afterwards. Reads sign in addresses from the fixture database.
* Not tenant scoped, with reasons: the tool and connector catalog routes (shared registry), the admin only role change `PUT /v0/space/access/people/{user_id}`, and the three `connect/requests/{request_id}` routes (no owner until answered; the id is a 43 character single use secret delivered in the URL fragment).
* Forge check skips: no create in this API accepts a tenant id in the body.
* Proven to fire: removing the ownership check in `connections.revoke` (on the worktree, restored after) made T4 fail with "cross tenant leak on agent connection".

## Findings

AI platform (for the repo's reviewer):
1. `GET /metrics` is unauthenticated in code. Either show the proxy blocks it (and then list it public with that reason) or put a check on it. This is the one red test in the branch.
2. `/v0/mcp` POST, `/oauth/register` and `/oauth/token` read the whole body (`await request.body()`) before the size check; `read_body` in evaluations streams and stops at the cap. Unless the proxy caps bodies, a large body is held in memory first.
3. `/v0/auth/login` has no rate limit in code (it may exist at the proxy; not in the repo).
4. `/health` raises a 500 when a database is down instead of reporting false (minor).
5. `backend/deploy/ai-space.env` and `evaluations.env` are tracked files. Not read here; confirm they hold no secrets (outside AI scope, flagged only).

Earned Green (for its maintainers):
6. Setup reads only root manifests and its CLI has no stack override, so a monorepo gets no T2, T3, T4. Needs a `--stack`/subfolder option.
7. On a worktree target, setup plans the pre-push hook into the main clone's shared hooks folder, affecting every worktree.
8. The `AGENTS.md` pointer block carries one machine's absolute paths; unsuitable for a shared repo.
9. `eg-required.yml` decides the stack from the root only. Here `python=false`, so pip-audit (backend/requirements.txt) and Bandit are skipped with a notice and pass; there is no root package-lock, so npm audit is skipped too. The dependency audit therefore checks nothing in this repo. Red on base detects the runner as npm and cannot run the backend's Python tests ("could not run", never red), so a bug fix PR here would fail red on base. Needs a working directory or Python root input (or `.agentic/project.json`).
10. The T4 template contains a `pytest.skip`, so Earned Green's own test integrity reports `new-skip-marker` FAIL on the install PR. The PR needs the label `test-change-approved` (checked locally: PASS with the label). The push run on master after the merge carries no labels and will fail test integrity once.
11. `eg-required.yml` was copied from Earned Green's local templates, which include an uncommitted rename of the secret from `EG_READ_TOKEN` to `ORG_GITHUB_READ_TOKEN`. The pinned ref is used only for `awbp/secret_scan.py`, `test_integrity.py`, `red_on_base.py` and `secret-patterns.json`, which are identical at that ref; the template change should still be committed in Earned Green so the copy matches a released source.
12. Earned Green's secret scan blocked two values in the first draft (a Postgres URL password in eg-ci.yml and a fixture email in conftest.py). Both removed; the scan now passes on all added files.

## Local results (worktree, backend/.venv Python 3.11.9, pgserver for Postgres, Node 22.16 with the main clone's capabilities/evaluations/node_modules linked read only and unlinked after)

* Security tests (`tests/security`): 8 passed, 1 failed (`/metrics`), 1 skipped (forge).
* Full CI test command (`python -m pytest -q -rs tests` from backend): 153 passed, 1 failed (`/metrics`), 1 skipped; 260 s on Windows. The 144 existing tests all pass alongside the new ones.
* Test integrity against origin/master: FAIL (new-skip-marker); PASS with `--labels test-change-approved`; one warning (`test_id_pattern_compiles` has no assertion).
* Red on base: PASS, both new files "could not run" (runner detected as npm).
* Earned Green secret scan on the 11 added files: PASS.
* YAML: all 7 workflows parse; every `with:` key in eg-ci.yml is a declared input of eg-required.yml.
* Not run locally: gitleaks, Semgrep, Bandit, pip-audit (not installed; no installs made), the runner PostgreSQL commands, `PGPASSWORD` with a real password.

## Expected first CI run

Red, by design of this prep: TESTS fails on `/metrics` (finding 1), INTEGRITY fails unless the PR carries `test-change-approved` (finding 10). Everything else should pass or skip with a notice (DEPS and Bandit skip, finding 9; migrations skip, no T18).

## CI minutes per run (estimate)

One ubuntu job: checkout and setup about 0.5 min; pip install of the backend about 0.5 min; npm ci for capabilities/evaluations about 0.5 min; Postgres start under 0.2 min; tests 3 to 4 min (portal tests start the Node engine per test; 4.3 min locally on Windows); gitleaks under 0.2 min; Semgrep install and scan of the whole repo with 5 registry packs 1.5 to 2.5 min; Earned Green checkout, secret scan, test integrity, red on base under 0.5 min. About 7 to 9 minutes per run. Every PR update runs it once and every merge to master once more, on top of evaluations-checks.yml, which already runs the same backend suite (about 15 minutes cap) on backend PRs.

## What a reviewer of the AI platform repo should know

* The branch adds CI and tests only; no application code changes.
* Decide `/metrics` (finding 1) before or in this PR; T2 stays red until then, and that is the intended signal.
* Apply the label `test-change-approved` to the PR; expect one red integrity run on the master push after merge.
* `ORG_GITHUB_READ_TOKEN` must be able to read Hermes-Intelligence/EarnedGreen (private); otherwise the three Earned Green steps fail with "configured but was not checked out". Dependabot and fork PRs do not receive repo secrets, so those steps fail there.
* The Postgres for tests is the runner image's own, started per job with a random password; no service container and no shared database.
* On GitHub Free the check shows red but cannot block a merge; once a ruleset is available, require "eg / eg-required".
* The backend suite now runs in two workflows (evaluations-checks.yml and eg-ci.yml); dropping the duplicate run from evaluations-checks.yml later would save minutes.
