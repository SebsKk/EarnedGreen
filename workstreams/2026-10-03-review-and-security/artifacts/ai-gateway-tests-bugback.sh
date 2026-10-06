#!/usr/bin/env bash
# Put each bug back in the worktree copy, run the test meant to catch it, restore the file. Never the main clone.
W="${W:?set W to the ai-tests worktree path}"
PY="${PY:?set PY to the backend .venv python}"
cd "$W/backend" || exit 1

run() {  # name file python-mutation pytest-target
  local name="$1" file="$2" mutation="$3" target="$4"
  "$PY" - "$W/$file" "$mutation" <<'EOF'
import sys
path, mutation = sys.argv[1], sys.argv[2]
old, new = mutation.split("|||")
text = open(path, encoding="utf-8").read()
assert text.count(old) == 1, f"mutation anchor not unique in {path}: {old!r}"
open(path, "w", encoding="utf-8", newline="\n").write(text.replace(old, new))
EOF
  result=$("$PY" -m pytest -q -p no:cacheprovider --tb=line $target 2>&1 | grep -E "^[0-9]+ (passed|failed)|[0-9]+ failed|AssertionError|Failed:" | tail -n 3)
  git -C "$W" checkout -- "$file"
  git -C "$W" diff --quiet -- "$file" && restored=restored || restored="NOT RESTORED"
  echo "== $name ($restored)"; echo "$result"
}

run "log line carries the provider key" backend/app/space/search.py \
  '_logger.warning("dense search unavailable: %s", exc)|||_logger.warning("dense search unavailable: %s %s", exc, __import__("os").environ.get("OPENAI_API_KEY"))' \
  "tests/security/test_gateway_t7.py::test_provider_keys_never_reach_a_response_or_a_log"

run "Space token passed through to the engine" backend/app/routes/mcp.py \
  '"expires_at": int(connection["expires_at"].astimezone(timezone.utc).timestamp() * 1000)}}, "bearer": None}|||"expires_at": int(connection["expires_at"].astimezone(timezone.utc).timestamp() * 1000)}}, "bearer": token}' \
  "tests/security/test_gateway_t7.py::test_a_space_connection_token_never_travels_on_to_the_engine"

run "unlisted tool name forwarded to the service" backend/app/space/mcp_gateway.py \
  'if name not in {t["name"] for t in await service.tools()}:|||if False:' \
  "tests/security/test_gateway_t7.py::test_only_registered_prefixed_tools_are_offered_and_callable"

run "engine forgets the workspace check" capabilities/evaluations/src/agent/service.mjs \
  "ensure(s.workspace_id === grant.workspace_id, 'Suite not found in this workspace.', 404);|||" \
  "tests/security/test_cross_person_wider.py::test_an_agent_bound_to_one_workspace_never_reaches_another"

run "operator may end anyone's script token" capabilities/evaluations/src/security/agent-access.mjs \
  "ensure(grant && (owner.role === 'admin' || grant.user_id === owner.id), 'Connection not found.', 404);|||ensure(grant, 'Connection not found.', 404);" \
  "tests/security/test_cross_person_wider.py::test_b_cannot_see_or_end_a_script_token"

run "scope check skipped" capabilities/evaluations/src/agent/service.mjs \
  "    this.access.require(grant, tool.scope);
|||" \
  "tests/security/test_gateway_t7.py::test_a_connection_scope_limits_which_tools_it_can_call"

run "suggestion allowance keyed on nothing" backend/app/routes/space.py \
  'workspace.suggester.suggest, body.q, result["hits"], str(user["id"]))|||workspace.suggester.suggest, body.q, result["hits"], "everyone")' \
  "tests/security/test_cross_person_wider.py::test_the_daily_suggestion_allowance_is_per_person_and_cannot_be_charged_to_someone_else"

run "budget check skipped" backend/app/space/budget.py \
  'if self.committed(db, month) + worst_usd > self.ceiling:|||if False:' \
  "tests/security/test_gateway_t7.py::test_the_space_budget_holds_at_the_routes"

run "expired access tokens accepted" backend/app/connections.py \
  'WHERE a.digest = $1 AND a.expires_at > now() AND c.revoked_at IS NULL|||WHERE a.digest = $1 AND c.revoked_at IS NULL' \
  "tests/security/test_gateway_t7.py::test_expired_tokens_and_ended_connections_are_refused"

run "idempotency keys shared across connections" capabilities/evaluations/src/agent/service.mjs \
  "const prior = this.store.get('SELECT * FROM agent_commands WHERE token_id=? AND request_key=?', grant.id, data.request_key);|||const prior = this.store.get('SELECT * FROM agent_commands WHERE request_key=?', data.request_key);" \
  "tests/security/test_cross_person_wider.py::test_an_idempotency_key_belongs_to_one_connection"

git -C "$W" status --short -- backend/app capabilities/evaluations/src
