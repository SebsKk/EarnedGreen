# AI platform backend: wider T4 and T7 gateway tests (with the T6 log canary)

Date: 2026-10-05. Repo: Hermes-Intelligence/ArtificialIntelligence, backend. Branch `eg/gateway-tests` from origin/master 41a997c, in a separate worktree (`<scratchpad>\ai-tests-worktree`); the main working tree was not touched. Tests only: no application code changed, nothing committed or pushed.

Sources read: synthesis.md T4, T6 and T7; Setup/review-and-security-sources.md SRC-41 (MCP: an MCP server must not accept tokens not issued for it; scopes start minimal).

## Files added (all untracked, in backend/tests/security/)

* `eg_gateway_helpers.py`: shared helpers, not a test module. `no_paid_network` fixture (refuses every DNS lookup and socket connect that is not this computer, so a provider call fails instead of spending), `ForwardRecorder` (records what the backend sends to the Evaluations engine: target, principal, bearer), `sign_in` (the real OAuth sign in: register, authorize, approve as a person, exchange the code), MCP call helpers, `two_workspaces` (two seeded workspaces, each with a suite and a finished benchmark).
* `test_cross_person_wider.py`: 15 tests, T4 wider.
* `test_gateway_t7.py`: 26 tests (with parameters), T7 and the T6 canary.

Both test files use the existing fixture `eg_tenant_context` (conftest.py on tests/portal_fixture.py: real FastAPI routers, a throwaway Postgres, the offline Evaluations engine). The Earned Green template files (test_cross_tenant.py, eg_security_config.py) are unchanged: the Evaluations objects sit behind the catch all proxy routes (`/v0/evaluations/api/{path}`), which the template's coverage check would read as "no such route", so their cases live in the new file.

People: A is the fixture's Space admin (Evaluations admin). B is a colleague who is given the Evaluations operator role first, so B could act on shared objects and every refusal is about ownership or workspace, not a missing role. Workspaces: W1 and W2 of the four the engine fixture seeds.

## T4 wider: objects covered

| Object (store) | Read, change or delete by id | What the tests check | Test |
|---|---|---|---|
| Agent connection (ai_space.connections) | revoke by id; list | B's list never shows A's connection; B cannot list everyone's (403); an owner id forged in the approval body is ignored (the connection stays A's, B cannot end it); B's agent token reaches no connection route (401) and the MCP endpoint has no connection tool. The revoke case itself stays in test_cross_tenant.py | test_connection_list_shows_only_your_own, test_forged_owner_in_the_approval_body_is_ignored, test_b_cannot_end_a_connection_through_the_mcp_endpoint_or_with_a_connection_token |
| Sign in request (ai_space.oauth_requests) | describe, approve, deny by request id | once A answered, B gets 404 on all three and no connection of B's appears | test_an_answered_sign_in_request_cannot_be_reused_by_someone_else |
| Evaluations script token (engine agent_tokens, kind token) | list, revoke by id | B (operator) does not see A's token and cannot end it (404); A's token still works after B's attempt; A ends it and it stops; issuing is an admin right (B 403) | test_b_cannot_see_or_end_a_script_token, test_issuing_a_script_token_is_an_admin_right |
| Schedule token (engine schedule_tokens) | rotate by schedule id; automation route by schedule id | B cannot rotate (and so read) A's schedule token (403); the schedule's own token is accepted on /v0/evaluations/machine/automation/{id}; A's script token and another schedule's token get 401 there | test_a_schedule_token_belongs_to_its_schedule_and_its_creator |
| Idempotency record (engine agent_commands) | keyed by connection and request key | B reusing A's request key neither gets A's saved result back nor is blocked by it, in both directions | test_an_idempotency_key_belongs_to_one_connection |
| Workspace scoped objects for agents: suites, benchmarks (experiments), outputs (observations), prompt versions, architecture studies | by id through MCP tools | an agent bound to W1, through a Space connection (/v0/mcp) and through a script token (/v0/evaluations/machine/mcp), with run scope: 15 calls on W2 objects all refused for their workspace (a refusal for bad arguments fails the test, so no case passes vacuously): get_benchmark, get_outputs, preflight_benchmark, compare_benchmarks, get_cases (with and without checks), create_benchmark on a W2 suite, create_benchmark bound to a W2 prompt, create_suite as a new version of a W2 suite, register_prompt as a new version of a W2 prompt, start_benchmark and stop_benchmark on a W2 draft, create_architecture_study on a W2 suite, get_architecture_study, get_architecture_outputs; the four list tools name no W2 object; W2's draft, suites and benchmarks are unchanged afterwards. The same agent reads its own workspace first | test_an_agent_bound_to_one_workspace_never_reaches_another[space connection], [script token] |
| Same objects through the machine agent routes | /v0/evaluations/machine/agent/{tool} | a W1 script token gets 404 on get_benchmark, get_outputs, get_cases(include_checks) for W2 | test_the_machine_agent_routes_keep_the_workspace_too |
| Connection's Evaluations workspace | approval body | a workspace that does not exist is refused (400) | test_a_connection_cannot_be_bound_to_a_workspace_that_does_not_exist |
| Shared Evaluations objects in the browser (workspaces, suites, benchmarks, prompts, schedules, model connections, adoption decisions) | by id through /v0/evaluations/api | shared by the whole organisation on purpose (product-routes.mjs), so checked by role: a viewer gets 403 on start, cancel, adopt, new suite, new benchmark, new prompt, schedule pause, model connection; the draft stays a draft | test_a_viewer_cannot_change_shared_evaluations_objects |
| The caller's principal | headers, query and body | forged X-Evaluations-Envelope and Signature headers, X-Forwarded-User, role=admin in the query and the body: a viewer stays a viewer and cannot create a workspace | test_a_role_or_identity_in_the_request_does_not_raise_the_callers_role |
| Daily suggestion allowance (in memory, per person) | keyed by the caller's id | A's use counts against A only; a user_id sent in the body is ignored; B is still served | test_the_daily_suggestion_allowance_is_per_person_and_cannot_be_charged_to_someone_else |

Already covered by earlier tests, not repeated: role changes are admin only and only public fields of people are returned (test_portal_integration.py test_people_and_access_space_roles); a member sees and ends only their own connections, an admin everyone's (test_space_connections_belong_to_the_person_and_roles_decide_evaluations); revoke cross person (security/test_cross_tenant.py).

## T4 wider: objects left out, with the reason

| Object | Why left out |
|---|---|
| Assisted drafts (engine draft_requests, one per person) | creating one needs a live provider call (allowLive is false in the fixture and no budget is approved); get and cancel are scoped by user_id in SQL (drafting/service.mjs) and the engine's own test covers another person getting "not found" (capabilities/evaluations/test/assisted-drafting.test.mjs line 38) |
| Space connection mirror rows (engine agent_tokens, kind space) | written only from the backend's signed statement; ids are 18 random bytes made by the server; the engine refuses an id owned by another person (409, agent-access.mjs delegated). No route takes this id from a client |
| Engine OAuth tables (oauth_clients, oauth_requests, oauth_access, oauth_refresh) | not reachable: agent sign in moved to the backend and no gateway root forwards to them (evaluation_gateway.py ROOTS) |
| Schedule enable and pause | shared between operators by the engine's design (role check only); recorded as finding AIG-4 for a decision, not tested as a person boundary |
| Observation reviews | reviewer or admin role on shared benchmarks; no owner |
| Evaluations audit log, users list, budgets snapshot, model catalog | organisation wide by design (users list admin only) |
| AI Space budget ledger rows (SQLite, user_id column) | no route reads a row by id; /v0/space/budget returns month totals only |
| AI Meter spend, tool cost, registry, catalog, connectors, documents | company wide and shared registry (listed in eg_security_config.py NOT_TENANT_SCOPED) |
| Space roles (ai_space.grants) | admin only, covered by the existing people and access test |
| Engine script token expiry | the shortest lifetime is one hour and the gateway gives no way to age it; the engine's own test drives its clock (capabilities/evaluations/test/mcp.test.mjs around line 124). Space token expiry is covered here |

## T7: tests added (test_gateway_t7.py)

No token passthrough (SRC-41):
* test_the_network_guard_fires_before_a_provider_is_reached: the guard every test here runs under refuses api.openai.com and records it.
* test_the_mcp_endpoint_refuses_credentials_not_issued_for_it: on /v0/mcp, tools/list and initialize, each with the person's Portal session token, the connection's refresh token, the authorization code, the client id, a schedule token and an invented token: all 401 with the sign in challenge. A Space connection token is refused (401) on the Evaluations script routes, the legacy MCP address, the automation route, the Evaluations browser API, the Space catalog and the connections list.
* test_a_token_asked_for_another_server_is_never_issued: resource naming another server is refused at authorize (invalid_target, no request) and at the token endpoint.
* test_a_space_connection_token_never_travels_on_to_the_engine: every forwarded engine call for a Space connection carries no bearer and neither token in body or principal; the principal names the connection's workspace. Contrast: a script token (the engine's own credential for /api/mcp) is the one bearer the engine sees.

Expired and revoked:
* test_expired_tokens_and_ended_connections_are_refused: an access token past its hour gets 401 invalid_token; renewal works while the connection lives; once the connection expires both the live access token and a renewal are refused.
* test_revoked_tokens_are_refused_on_every_address: an ended connection and a revoked script token get 401 on /v0/mcp, the legacy MCP address and the machine agent route; the refresh token is dead.

Scope and roles:
* test_a_connection_scope_limits_which_tools_it_can_call[read, write, run]: a read connection runs get_benchmark and is refused create_suite and stop_benchmark with "requires write/run"; write runs create_suite only; run runs all three.
* test_a_script_token_scope_is_enforced_on_the_machine_routes: a read script token gets 403 on create_suite.
* test_every_tool_call_is_checked_against_the_callers_current_roles: B's run connection; B's Evaluations role removed: no Evaluations tool listed, a call answers Unknown tool and the engine is not called at all; B inactive in the Portal: 401 or 403.
* test_approval_cannot_give_more_than_the_persons_role: a reviewer cannot approve run access (403); an unknown scope is refused at authorize.

Tool registry:
* test_only_registered_prefixed_tools_are_offered_and_callable: of a json-tools service listing, only names with its prefix are offered; read only annotations are forced even when the service claims destructive; names it did not list (no prefix, an Evaluations name, unlisted prefix names, path tricks) answer Unknown tool and never reach the service; resources/read, prompts/get, sampling/createMessage and tools/delete answer method not found with no engine call.
* test_a_service_that_is_not_on_this_computer_is_never_called[7 addresses]: https, a private address, localhost by name, user info, no port, ftp, empty: no tools, no request.
* test_the_real_registry_declares_only_gateway_kinds_it_can_serve.

Model endpoints:
* test_evaluations_and_the_space_run_with_paid_calls_off_here: engine live_enabled false and no provider credentials; Space embeddings off and suggestions wired to the offline stand in, not the paid model.
* test_the_status_route_answers: red on purpose, finding AIG-1.
* test_a_live_benchmark_cannot_start_and_its_spend_limit_cannot_pass_the_cap: a benchmark on a real catalog model: preflight not ready ("disabled"), start refused through MCP and the browser (409), still a draft, budgets unchanged; a spend limit above the platform cap (10,000,000,001 micro USD) refused in the browser (400) and through MCP.
* test_the_space_budget_holds_at_the_routes: the real OpenAIModels path with a used up budget wired into the routes: /suggest answers capped, /search?full=true answers lexical with hits, extra body fields (budget off, ceiling, max_tokens) change nothing, and the provider function is never called, zero ledger calls.
* test_provider_keys_never_reach_a_response_or_a_log (T6 canary): a fake key shaped value (built at run time) set as every provider key; the in memory provider receives it (checked) and answers with the key echoed, as providers do on a bad key; a second key shaped value is sent in by a caller (suggest, search, login password, agent name, connection name, MCP argument). Neither appears in any server log record or stdout/stderr, and the provider key in no response (14 routes plus login, register and MCP). The provider failure is logged (checked), so the log capture is live.

## Proof the tests fire (bug back on the worktree copy, each file restored by git checkout after its run)

10 of 10 caught (script: artifacts/ai-gateway-tests-bugback.sh):

| Bug put back | Caught by |
|---|---|
| search.py logs the provider key with the dense search warning | the T6 canary |
| routes/mcp.py passes the Space token on as the engine bearer | the passthrough test |
| mcp_gateway.py forwards a tool name the service did not list | the registry test |
| engine agent/service.mjs drops the suite workspace check | both cross workspace cases |
| engine agent-access.mjs lets an operator end anyone's script token | the script token test |
| engine skips the tool scope check | the scope test (read and write cases) |
| routes/space.py counts every suggestion under one key | the allowance test |
| budget.py skips the ceiling check | the route budget test |
| connections.py accepts expired access tokens | the expiry test |
| engine keys idempotency records by request key only | the idempotency test |

## Results (local, Windows)

Setup as for the CI prep: the main clone's backend/.venv (Python 3.11.9), Postgres from pgserver, Node 22.16 with the main clone's capabilities/evaluations/node_modules linked read only into the worktree as a junction and removed after (target checked intact). No network call to any provider; the suite runs under the guard.

* Whole backend suite (`python -m pytest -q -rs tests` from backend/): 199 collected, 198 passed, 1 failed: test_the_status_route_answers (AIG-1, red on purpose). 706 s. The 158 existing tests all pass alongside the 41 new ones. Two tests edited after that run (a fixture email and a forged header built at run time, to pass the secret scan) were rerun: 2 passed.
* Earned Green secret scan on the three files: PASS (0 blocking).
* Earned Green test integrity against origin/master (working tree): PASS, no finding.

## Real defects and findings

Full table: artifacts/findings-ai-gateway.md.
* AIG-1 (defect): GET /v0/space/status always fails with 500: routes/space.py status() returns `spend.coverage()` without await. The test stays red until it is fixed.
* AIG-2: no redaction filter on the root logger or trace exporter (T6 practice). The canary passes because no current line logs a key; the bug back shows one added line would leak it.
* AIG-3: an approval can grant more than the agent asked for (asked scope read, granted run; checked). Against SRC-41 minimal scopes; owner decision.
* AIG-4: any Evaluations operator can enable or pause anyone's schedule; B re-enabled A's paused schedule (checked), and it then runs under A's identity. Shared model by design; owner decision.
* AIG-5: the search query travels in the URL, so whatever a person types lands in proxy and server access logs.

Not defects of the app, noted for the reader: the fixture strips the engine's environment, so the engine's own key redaction (credentials.mjs redact) cannot be exercised through the gateway; it only redacts configured key values, not key shaped strings.

## Next

* Owner: decide AIG-3 and AIG-4; AI platform: fix AIG-1 (one word) and consider a root logger redaction filter (AIG-2).
* Commit and pull request wait for the owner. Test integrity passes without a label (no skips, no edited tests).
* The full local run took 706 s; the CI prep notes record 260 s for the 155 tests then. Most new tests start the offline engine once each, which is where the time goes; worth watching in CI minutes.
