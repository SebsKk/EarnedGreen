#!/bin/sh
# Runs the 0.7.5 battery on the two scratch copies (B4_SCRATCH/cb and B4_SCRATCH/cp), sandboxed by run_verify.py:
# the Evals on both copies at once, then each awbp shard on both copies at once (4 shards by name).
#   B4_SCRATCH=<scratch> sh promotion/run_battery.sh
set -u
here=$(cd "$(dirname "$0")" && pwd)
bat="$B4_SCRATCH/bat"
mkdir -p "$bat"
python -B "$here/run_verify.py" "$B4_SCRATCH/cb" base "$bat" --only evals > "$bat/evals-base.log" 2>&1 &
python -B "$here/run_verify.py" "$B4_SCRATCH/cp" payload "$bat" --only evals > "$bat/evals-payload.log" 2>&1 &
wait
for k in 0 1 2 3; do
    B4_SUITE_BOXES="$B4_SCRATCH/sb$k" python -B "$here/run_verify.py" "$B4_SCRATCH/cb" base "$bat" --only awbp --shard "$k/4" > "$bat/shard-base-$k.log" 2>&1 &
    B4_SUITE_BOXES="$B4_SCRATCH/sp$k" python -B "$here/run_verify.py" "$B4_SCRATCH/cp" payload "$bat" --only awbp --shard "$k/4" > "$bat/shard-payload-$k.log" 2>&1 &
    wait
    echo "shard $k done"
done
echo battery done
