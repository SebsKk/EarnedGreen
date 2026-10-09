#!/bin/bash
# Semgrep before/after on a read only HermesAirflow clone (21ba3db2). Same flags as eg-required's SAST step,
# --jobs 2 to match a 2 core GitHub runner. Before: the whole tree. After: only the files each recent pull
# request touched (merge commit M: M^1..M, added/copied/modified/renamed, existing files).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SG="$HERE/venv/bin/semgrep"
RULES="$HERE/hermes-semgrep.yml"
OUT="$HERE/measure"
mkdir -p "$OUT"
cd "$HERE/airflow"
export SEMGREP_SEND_METRICS=off
configs="--config $RULES"
for p in p/python p/owasp-top-ten p/secrets p/typescript p/react; do configs="$configs --config $p"; done
mode="${1:-all}"

if [ "$mode" = all ] || [ "$mode" = before ]; then
  start=$(date +%s.%N)
  $SG scan $configs --metrics off --timeout 30 --jobs 2 --exclude .earned-green --exclude .eg --json --output "$OUT/full.json" --quiet; code=$?
  end=$(date +%s.%N)
  echo "before full exit=$code seconds=$(echo "$end - $start" | bc)" | tee -a "$OUT/times.txt"
fi

if [ "$mode" = all ] || [ "$mode" = after ]; then
  for m in 21ba3db2 e79e04e7 7c350a62 cfe1de5a 3e28ca50; do
    mapfile -d '' files < <(git diff --name-only -z --diff-filter=ACMRT "$m^1" "$m")
    targets=()
    for f in "${files[@]}"; do
      case "$f" in .earned-green/*|.eg/*) continue ;; esac
      [ -f "$f" ] && targets+=("$f")
    done
    git diff --name-only --diff-filter=ACMRT "$m^1" "$m" > "$OUT/changed-$m.txt"
    start=$(date +%s.%N)
    if [ "${#targets[@]}" -gt 0 ]; then
      $SG scan $configs --metrics off --timeout 30 --jobs 2 --exclude .earned-green --exclude .eg --json --output "$OUT/pr-$m.json" --quiet -- "${targets[@]}"; code=$?
    else
      code=skip
    fi
    end=$(date +%s.%N)
    echo "after pr=$m files=${#targets[@]} exit=$code seconds=$(echo "$end - $start" | bc)" | tee -a "$OUT/times.txt"
  done
fi
