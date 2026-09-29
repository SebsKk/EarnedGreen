#!/usr/bin/env bash
# One plan-writing run (see PREREGISTRATION.md). Usage: run_one.sh <set> <run id> <arm> <task>
set -u
O="$(cd "$(dirname "$0")" && pwd)"
SET="$1"; RID="$2"; ARM="$3"; TASK="$4"
CWD="$HOME/eg-outcome/$SET/$RID"
rm -rf "$CWD"; mkdir -p "$CWD"; cd "$CWD" || exit 1
PROMPT="$(cat "$O/$SET/prompts/$TASK.$ARM.txt")"
if [ "$ARM" = "control" ]; then
  ARGS=(--tools "" --disable-slash-commands --strict-mcp-config --mcp-config "$O/mcp-control.json")
else
  ARGS=(--tools "Skill,ToolSearch" --strict-mcp-config --mcp-config "$O/mcp-treatment.json"
        --allowedTools "mcp__earned-green,Skill,ToolSearch")
fi
LOG="$O/$SET/runs/$RID"
timeout 900 "$HOME/.local/bin/claude" -p "$PROMPT" --model sonnet "${ARGS[@]}" \
  --output-format stream-json --verbose --no-session-persistence > "$LOG.jsonl" 2> "$LOG.err"
echo $? > "$LOG.exit"
