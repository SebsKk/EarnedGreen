#!/usr/bin/env bash
# Builds the provider folder the agent runs use (stage P, before S1). Run in WSL as the user who is signed in
# to Claude Code. Zero model calls. Network only for pip while building the test environment.
#
#   bash provision.sh            # EG_OUTCOME_ROOT defaults to ~/eg-outcome (outside every checkout)
#   EG_SKIP_VENV=1 bash provision.sh   # the dry check: no test environment
#
# Writes $EG_OUTCOME_ROOT/provider/:
#   bin/claude                 a copy of the pinned Claude Code CLI (the sandbox binds only bin and lib)
#   bin/python3, python, pytest  links into lib/venv (the agent's Python: pytest and the fixtures' test
#                              dependencies, the same pinned list as the grader image)
#   lib/eg-bundle/             the frozen Earned Green bundle, unpacked from bundle/*.zip and verified
#   lib/eg_space_bridge.py     arm B's MCP connection to it
#   lib/claude-run-inner.sh    the command run inside the sandbox
#   lib/mcp-arm-a.json         {"mcpServers": {}}
#   lib/mcp-arm-b.json         only hermes-ai-space, the bridge
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${EG_OUTCOME_ROOT:-$HOME/eg-outcome}"
provider="$root/provider"
cli_version="2.1.283"
bundle_zip="$here/bundle/eg-bundle-5cc868aafdf0.zip"
bundle_hash="5cc868aafdf07235a9b9371f538d0d5327c7fb9e0d7f76336f45ab9deb905559"

mkdir -p "$provider/bin" "$provider/lib"
installed="$(readlink -f "$HOME/.local/bin/claude")"
[[ "$("$installed" --version 2>/dev/null)" == "$cli_version (Claude Code)" ]] \
  || { echo "Claude Code $cli_version is required (found: $("$installed" --version 2>&1))" >&2; exit 69; }
install -m 755 "$installed" "$provider/bin/claude"

if [[ "${EG_SKIP_VENV:-0}" != 1 ]]; then
  python3 -m venv "$provider/lib/venv"
  "$provider/lib/venv/bin/pip" install --quiet --disable-pip-version-check \
    -r "$here/../s0/grader-image/requirements.txt"
  ln -sfn ../lib/venv/bin/python "$provider/bin/python3"
  ln -sfn ../lib/venv/bin/python "$provider/bin/python"
  ln -sfn ../lib/venv/bin/pytest "$provider/bin/pytest"
  py="$provider/lib/venv/bin/python"
else
  py="$(command -v python3)"
fi

rm -rf "$provider/lib/eg-bundle"
python3 -I -B -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$bundle_zip" "$provider/lib/eg-bundle"
python3 -B "$provider/lib/eg-bundle/awbp/knowledge.py" bundle --verify "$provider/lib/eg-bundle"
got="$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["content_hash"])' "$provider/lib/eg-bundle/earned-green-bundle.json")"
[[ "$got" == "$bundle_hash" ]] || { echo "bundle hash $got is not the frozen $bundle_hash" >&2; exit 65; }

install -m 644 "$here/eg_space_bridge.py" "$provider/lib/eg_space_bridge.py"
install -m 755 "$here/claude-run-inner.sh" "$provider/lib/claude-run-inner.sh"
printf '{"mcpServers": {}}\n' > "$provider/lib/mcp-arm-a.json"
python3 -I -c 'import json, sys
p, py = sys.argv[1], sys.argv[2]
cfg = {"mcpServers": {"hermes-ai-space": {"command": py, "args": ["-B", p + "/lib/eg_space_bridge.py", "--bundle", p + "/lib/eg-bundle"]}}}
open(p + "/lib/mcp-arm-b.json", "w").write(json.dumps(cfg, indent=1) + "\n")' "$provider" "$py"
mkdir -p "$provider/lib/claude-home"
chmod 700 "$provider/lib/claude-home"
echo "provider ready: $provider (bundle $bundle_hash, Claude Code $cli_version)"
