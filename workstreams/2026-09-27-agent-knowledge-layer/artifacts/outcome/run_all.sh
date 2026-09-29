#!/usr/bin/env bash
# Run a schedule (or a redo list with the same columns) with up to P runs at a time.
# Usage: run_all.sh <set> <schedule file> [parallel, default 6]
set -u
O="$(cd "$(dirname "$0")" && pwd)"
SET="$1"; SCHED="$2"; P="${3:-6}"
cut -f1,2,3 "$SCHED" | xargs -P "$P" -L 1 bash -c 'bash "$0/run_one.sh" "$1" "$2" "$3" "$4"' "$O" "$SET"
echo "done: $(ls "$O/$SET/runs/"*.exit 2>/dev/null | wc -l) exit files"
