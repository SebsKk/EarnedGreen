#!/bin/bash
# usage: retrial.sh <repo> <module> <eg sha>
# Pin the trial branch to the fixed candidate, then on the stacked branch: a docs only commit, the code change, and a
# rerun of the code change run (warm). Prints one line per run: <repo> <kind> <run id> <head sha>.
set -uo pipefail
repo="$1"; module="$2"; sha="$3"
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/$repo"
R="Hermes-Intelligence/$repo"

wait_run() {   # <branch> <head sha>: print the run id once that run is completed
  local id=""
  for _ in $(seq 1 240); do
    id=$(gh run list -R "$R" --branch "$1" --workflow eg-ci.yml -L 10 --json databaseId,headSha,status \
         -q ".[] | select(.headSha == \"$2\") | select(.status == \"completed\") | .databaseId" | head -n 1)
    [ -n "$id" ] && { echo "$id"; return 0; }
    sleep 20
  done
  echo "timeout"; return 1
}

git checkout -q eg/ci-speed-trial
"$here/pin.sh" . "$sha" >/dev/null
git commit -q -am "Trial: pin Earned Green 0.7.10 CI speed candidate ${sha:0:7} (fixes for review RQ-0710)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -q origin eg/ci-speed-trial 2>&1 | grep -v "^remote:" || true
trial_head=$(git rev-parse HEAD)

git checkout -q -B eg/ci-speed-trial-steps eg/ci-speed-trial
mkdir -p docs
printf '%s\n' "# Earned Green CI trial" "" "A docs only change for the Earned Green 0.7.10 CI speed trial (candidate ${sha:0:7}). Do not merge." > docs/eg-ci-trial.md
git add docs/eg-ci-trial.md
git commit -q -m "Trial: docs only change (candidate ${sha:0:7})

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -q -f origin eg/ci-speed-trial-steps 2>&1 | grep -v "^remote:" || true
docs_head=$(git rev-parse HEAD)
echo "$repo pin $(wait_run eg/ci-speed-trial "$trial_head") ${trial_head:0:7}"
echo "$repo docs $(wait_run eg/ci-speed-trial-steps "$docs_head") ${docs_head:0:7}"

git checkout -q eg/ci-speed-trial-control -- "$module"
git add "$module"
git commit -q -m "Trial: small code change in one module, a low Bandit finding (B110) on an added line (candidate ${sha:0:7})

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -q origin eg/ci-speed-trial-steps 2>&1 | grep -v "^remote:" || true
code_head=$(git rev-parse HEAD)
code_run=$(wait_run eg/ci-speed-trial-steps "$code_head")
echo "$repo code $code_run ${code_head:0:7}"
gh run rerun "$code_run" -R "$R" >/dev/null
sleep 30
for _ in $(seq 1 240); do
  st=$(gh api "repos/$R/actions/runs/$code_run" -q '"\(.run_attempt) \(.status)"')
  [ "$st" = "2 completed" ] && break
  sleep 20
done
echo "$repo warm $code_run ${code_head:0:7} attempt 2"
