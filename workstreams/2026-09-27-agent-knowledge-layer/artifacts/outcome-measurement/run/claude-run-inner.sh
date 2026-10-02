#!/usr/bin/env bash
# One agent run INSIDE Evals/isolation/wsl-sandbox.sh (bubblewrap, seccomp, allowlisted egress), started by
# run_one.sh from the provider folder's read-only lib. The workspace is the working directory.
#
# Arm A: no MCP server at all. Arm B: only the hermes-ai-space bridge to the frozen Earned Green bundle.
# Both arms: the same model, caps, prompt (B adds one sentence, written by run_one.sh), no skills, no web tools.
set -euo pipefail
: "${AGENTIC_MODEL:?model is required}"
: "${AGENTIC_ARM:?arm A or B is required}"
: "${AGENTIC_MAX_TURNS:?turn cap is required}"
lib="${AGENTIC_SANDBOX_PROVIDER:?provider folder is required}/lib"
case "$AGENTIC_ARM" in
  A) mcp="$lib/mcp-arm-a.json" ;;
  B) mcp="$lib/mcp-arm-b.json" ;;
  *) echo "unknown arm $AGENTIC_ARM" >&2; exit 64 ;;
esac
# The subscription sign in, staged by run_one.sh for this run only (the private home starts empty).
mkdir -p "$HOME/.claude"
signin="$lib/claude-home/${AGENTIC_SIGNIN_FILE:-none}"
if [[ -n "${AGENTIC_SIGNIN_FILE:-}" && "$AGENTIC_SIGNIN_FILE" =~ ^[A-Za-z0-9._-]+$ && -f "$signin" ]]; then
  cp -- "$signin" "$HOME/.claude/.credentials.json"
  chmod 600 "$HOME/.claude/.credentials.json"
fi
effort=()
[[ -n "${AGENTIC_EFFORT:-}" ]] && effort=(--effort "$AGENTIC_EFFORT")
prompt="$(cat .agentic/BENCHMARK_PROMPT.txt)"
exec env DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 DISABLE_AUTOUPDATER=1 \
  CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  claude -p "$prompt" --model "$AGENTIC_MODEL" "${effort[@]}" --max-turns "$AGENTIC_MAX_TURNS" \
  --output-format stream-json --verbose --no-session-persistence \
  --strict-mcp-config --mcp-config "$mcp" --disable-slash-commands \
  --dangerously-skip-permissions --disallowedTools WebFetch WebSearch
