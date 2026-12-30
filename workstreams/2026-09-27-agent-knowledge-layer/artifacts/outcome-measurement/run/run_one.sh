#!/usr/bin/env bash
# One agent run of the outcome measurement, in WSL. Makes MODEL CALLS when it runs: only after the owner's
# approval of the stage (A2 for S1), never as a test.
#
#   bash run_one.sh <arm A|B> <fixture id> <run id> <model>
#
# Steps: a fresh workspace from Evals/fixtures/<id>/public as one squashed commit (no history, no remote);
# the prompt (prompt-template.txt; arm B adds its one sentence); the subscription sign in staged into the
# provider folder for this run only; the run inside Evals/isolation/wsl-sandbox.sh with run/network-allowlist.txt,
# capped at EG_MAX_TURNS turns (20) and EG_WALL_SECONDS (900 = 15 minutes); the stream-json log kept outside
# the workspace; the workspace copied to snapshot/ the moment the agent exits. Grading is grade_run.py, on the
# Windows host, in the grader container.
set -euo pipefail
[[ $# -eq 4 ]] || { echo "usage: run_one.sh <A|B> <fixture id> <run id> <model>" >&2; exit 64; }
arm="$1"; fixture="$2"; run_id="$3"; model="$4"
[[ "$arm" == A || "$arm" == B ]] || { echo "arm must be A or B" >&2; exit 64; }
[[ "$fixture" =~ ^[a-z0-9-]+$ && "$run_id" =~ ^[A-Za-z0-9._-]+$ && "$model" =~ ^[A-Za-z0-9._:-]+$ ]] \
  || { echo "unsafe argument" >&2; exit 64; }
[[ "$model" != provider-default ]] || { echo "an explicit model is required" >&2; exit 64; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eg="$(cd "$here/../../../../.." && pwd)"                     # the EarnedGreen checkout
root="${EG_OUTCOME_ROOT:-$HOME/eg-outcome}"
provider="$root/provider"
max_turns="${EG_MAX_TURNS:-20}"
wall="${EG_WALL_SECONDS:-900}"
[[ -x "$provider/bin/claude" && -f "$provider/lib/mcp-arm-b.json" ]] || { echo "run provision.sh first" >&2; exit 69; }
[[ ! -e "$eg/Evals/local/STOP" ]] || { echo "kill switch Evals/local/STOP is present" >&2; exit 75; }
public="$eg/Evals/fixtures/$fixture/public"
[[ -f "$public/task.md" ]] || { echo "no fixture $fixture" >&2; exit 66; }

run="$root/runs/$run_id"
[[ ! -e "$run" ]] || { echo "run $run_id exists" >&2; exit 73; }
ws="$run/workspace"
mkdir -p "$ws"
cp -a "$public/." "$ws/"
git -C "$ws" init -q
git -C "$ws" add -A
git -C "$ws" -c user.name=fixture -c user.email=fixture@invalid -c commit.gpgsign=false commit -qm "snapshot"
mkdir -p "$ws/.agentic"
sentence=""
[[ "$arm" == B ]] && sentence="Before starting and before reporting done, read the Earned Green catalogue, open the cards that fit the task, and apply their checks."
python3 -I - "$here/prompt-template.txt" "$public/task.md" "$sentence" "$ws/.agentic/BENCHMARK_PROMPT.txt" <<'PY'
import sys
template, task, sentence, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
text = open(template, encoding="utf-8").read().replace("{TASK}", open(task, encoding="utf-8").read().strip())
text = text.replace("{ARM_B_SENTENCE}\n", (sentence + "\n") if sentence else "")
open(out, "w", encoding="utf-8").write(text)
PY

signin="$provider/lib/claude-home/$run_id.json"   # one file per run, so parallel runs never remove each other's
cleanup() { rm -f -- "$signin"; }
trap cleanup EXIT
install -m 600 "$HOME/.claude/.credentials.json" "$signin"
started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
set +e
AGENTIC_SANDBOX_ALLOWLIST="$here/network-allowlist.txt" AGENTIC_PROVIDER_SOURCE="$provider" \
AGENTIC_SIGNIN_FILE="$run_id.json" AGENTIC_MODEL="$model" AGENTIC_ARM="$arm" AGENTIC_MAX_TURNS="$max_turns" AGENTIC_EFFORT="${EG_EFFORT:-}" \
  timeout --signal=TERM --kill-after=30 "$wall" \
  bash "$eg/Evals/isolation/wsl-sandbox.sh" "$ws" bash "$provider/lib/claude-run-inner.sh" \
  > "$run/stream.jsonl" 2> "$run/stderr.txt"
code=$?
set -e
finished="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
cleanup
cp -a "$ws" "$run/snapshot"
python3 -I - "$run/meta.json" <<PY
import json, sys
json.dump({"run_id": "$run_id", "arm": "$arm", "fixture": "$fixture", "model": "$model", "max_turns": $max_turns,
           "wall_seconds": $wall, "exit_code": $code, "wall_cap_hit": $code in (124, 137), "started": "$started",
           "finished": "$finished", "bundle_hash": json.load(open("$provider/lib/eg-bundle/earned-green-bundle.json"))["content_hash"],
           "cli_version": "2.1.283"}, open(sys.argv[1], "w"), indent=1)
PY
echo "run $run_id done: exit $code; grade with grade_run.py"
