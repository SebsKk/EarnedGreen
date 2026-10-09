#!/bin/bash
# Real pip-audit / npm audit runs of the dependency audit step, old and new, on read only clones.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export PATH="$HERE/venv/bin:$PATH"
mkdir -p "$HERE/real" "$HERE/measure"
run_case() {   # name repo head py node
  local name=$1 repo=$2 head=$3 py=$4 node=$5
  local dir="$HERE/real/$name"
  if [ ! -d "$dir" ]; then git clone -q "${REPOS:?set REPOS to the folder holding the product clones}/$repo" "$dir"; fi
  git -C "$dir" checkout -q --detach "$head"
  local base; base=$(git -C "$dir" rev-parse "$head^1")
  for tag in old new; do
    : > "$HERE/measure/audit-$name-$tag.out"
    local start end code
    start=$(date +%s.%N)
    (cd "$dir" && BASE="$base" PY="$py" NODE="$node" WD="." GITHUB_OUTPUT="$HERE/measure/audit-$name-$tag.ghout" \
       bash "$HERE/steps/deps-$tag.sh") > "$HERE/measure/audit-$name-$tag.out" 2>&1; code=$?
    end=$(date +%s.%N)
    echo "$name $tag exit=$code seconds=$(echo "$end - $start" | bc)" | tee -a "$HERE/measure/audit-times.txt"
  done
}
case "${1:-all}" in
  vb) run_case vb-req-change VextrumBackend fa7c28e true false ;;
  vb0) run_case vb-no-change VextrumBackend "$2" true false ;;
  k) run_case kairos-uvlock KairosProposalAgent 45a17d9 true false ;;
  fe) run_case fe-lock-change VextrumFrontend b025309 false true ;;
esac
