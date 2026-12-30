#!/bin/bash
# Real pip-audit 2.10.1 and uv 0.12.22 runs of the fixed (review R-078) dependency audit step on read only scratch
# clones. Free public advisory sources (PyPI, OSV), no paid call. Run from Git Bash or Linux:
#   REPOS=<folder with the product clones> PIP_AUDIT_BIN=<folder holding pip-audit> \
#     bash real-audit-r078.sh <scratch folder> <eg-required.yml>
set -uo pipefail
SCRATCH=$1
WF=$2
mkdir -p "$SCRATCH"
python -B - "$WF" "$SCRATCH/deps.sh" <<'EOF'
import sys, yaml
steps = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))["jobs"]["eg-required"]["steps"]
run = next(s for s in steps if s.get("id") == "deps")["run"]
# pip-audit is already on PATH; the step's own "python -m pip install pip-audit" line is dropped.
run = "\n".join(l for l in run.splitlines() if "pip install \"pip-audit" not in l)
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(run)
EOF
export PATH="${PIP_AUDIT_BIN:?}:$PATH"
run_case() {   # name repo head cmd
  local name=$1 repo=$2 head=$3
  local dir="$SCRATCH/$name"
  [ -d "$dir" ] || git -c core.longpaths=true clone -q --no-checkout "${REPOS:?}/$repo" "$dir"
  git -C "$dir" -c core.longpaths=true checkout -q --detach "$head"
  local base; base=$(git -C "$dir" rev-parse "$head^1")
  local start end code
  start=$(date +%s)
  (cd "$dir" && BASE="$base" PY=true NODE=false WD="." CMD="" CALLER="" GITHUB_OUTPUT="$SCRATCH/$name.ghout" \
     bash "$SCRATCH/deps.sh") > "$SCRATCH/$name.out" 2>&1; code=$?
  end=$(date +%s)
  echo "$name exit=$code seconds=$((end - start))"
}
run_case vb-no-change GlobexBackend e8b5b2d
run_case vb-req-change GlobexBackend fa7c28e
run_case initech-uvlock InitechProposalAgent 45a17d9
