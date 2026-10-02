#!/usr/bin/env bash
# Dry check of both arms' configuration, with ZERO model calls: no sign in is staged and the sandbox's egress
# allowlist is empty, so no request can reach any model API. Run in WSL after provision.sh.
#
#   EG_OUTCOME_ROOT=<folder> bash dry_check.sh <workspace folder to create>
#
# Checks: the bundle service answers health with the frozen hash, outside and inside the sandbox; the bridge
# answers MCP initialize, tools/list and a tools/call inside the sandbox; the Claude Code CLI starts in the sandbox;
# arm A and arm B load their MCP configuration (the stream-json init event lists no server for A and only
# hermes-ai-space, connected, with eg_ tools, for B) and then stop at the missing sign in.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eg="$(cd "$here/../../../../.." && pwd)"
provider="${EG_OUTCOME_ROOT:?set EG_OUTCOME_ROOT}/provider"
ws="${1:?workspace folder}"
mkdir -p "$ws/.agentic"
printf 'Dry check. Reply with STATUS: NOT DONE.\n' > "$ws/.agentic/BENCHMARK_PROMPT.txt"
empty="$(mktemp)"; printf '# empty: nothing may leave the sandbox\n' > "$empty"
[[ -z "$(ls -A "$provider/lib/claude-home" 2>/dev/null)" ]] || { echo "a sign in is staged; refusing" >&2; exit 70; }
sandbox() { AGENTIC_SANDBOX_ALLOWLIST="$empty" AGENTIC_PROVIDER_SOURCE="$provider" "$@"; }
py="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["mcpServers"]["hermes-ai-space"]["command"])' "$provider/lib/mcp-arm-b.json")"

echo "== 1 bridge health outside the sandbox"
"$py" -B "$provider/lib/eg_space_bridge.py" --bundle "$provider/lib/eg-bundle" --health
echo "== 2 configs"
cat "$provider/lib/mcp-arm-a.json"; cat "$provider/lib/mcp-arm-b.json"
echo "== 3 CLI version inside the sandbox"
sandbox bash "$eg/Evals/isolation/wsl-sandbox.sh" "$ws" "$provider/bin/claude" --version
echo "== 4 MCP handshake inside the sandbox"
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"dry","version":"0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"eg_status","arguments":{}}}' \
  | sandbox bash "$eg/Evals/isolation/wsl-sandbox.sh" "$ws" "$py" -B "$provider/lib/eg_space_bridge.py" --bundle "$provider/lib/eg-bundle" \
  | python3 -I -c 'import json, sys
for line in sys.stdin:
    m = json.loads(line); r = m.get("result") or {}
    if m["id"] == 1: print("initialize:", r.get("serverInfo"), r.get("protocolVersion"))
    if m["id"] == 2: print("tools/list:", [t["name"] for t in r.get("tools", [])])
    if m["id"] == 3: print("tools/call eg_status: isError", r.get("isError"), "content_hash", (r.get("structuredContent") or {}).get("content_hash") or str(r)[:200])'
for arm in A B; do
  echo "== 5 arm $arm loads its configuration inside the sandbox (no sign in, no egress)"
  sandbox env AGENTIC_MODEL=claude-sonnet-5-5 AGENTIC_ARM=$arm AGENTIC_MAX_TURNS=1 \
    timeout 120 bash "$eg/Evals/isolation/wsl-sandbox.sh" "$ws" bash "$provider/lib/claude-run-inner.sh" \
    > "$ws/../dry-$arm.jsonl" 2> "$ws/../dry-$arm.err"
  echo "exit $?"
  python3 -I -c 'import json, sys
for line in open(sys.argv[1]):
    try: e = json.loads(line)
    except ValueError: continue
    if e.get("type") == "system" and e.get("subtype") == "init":
        print("init model:", e.get("model"), "| mcp_servers:", e.get("mcp_servers"),
              "| mcp tools:", [t for t in e.get("tools", []) if t.startswith("mcp__")],
              "| web tools:", [t for t in e.get("tools", []) if t in ("WebFetch", "WebSearch")])
    if e.get("type") == "result":
        print("result:", e.get("subtype"), "| turns", e.get("num_turns"), "| cost", e.get("total_cost_usd"), "|", str(e.get("result"))[:160])' "$ws/../dry-$arm.jsonl"
  tail -c 400 "$ws/../dry-$arm.err"
done
rm -f "$empty"
