"""(Copied unchanged from the 0.7.4 package for 0.7.5.) Re-run one awbp suite on a scratch copy, sandboxed, N times; print one JSON row per run.

    python -B promotion/rerun_suite.py <copy-root> <suite file name> <key> [times]

Used to tell a flaky suite from a payload difference when EV-AWBP-SUITES sees a suite differ.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sandbox import REPO, env_for  # noqa: E402

root, suite, key = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3]
times = int(sys.argv[4]) if len(sys.argv) > 4 else 1
if root == REPO or REPO in root.parents:
    raise SystemExit("a scratch copy, never the live repository")
for i in range(times):
    p = subprocess.run([sys.executable, "-B", str(root / "awbp" / "tests" / suite)], cwd=root, env=env_for(f"{key}{i}"),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                       stdin=subprocess.DEVNULL)
    m = re.findall(r"(\d+)\s+passed,\s+(\d+)\s+failed", p.stdout)
    fails = [ln.strip()[:200] for ln in p.stdout.splitlines() if ln.strip().startswith("FAIL")]
    print(json.dumps({"copy": root.name, "suite": suite, "run": i + 1, "exit": p.returncode,
                      "summary": m[-1] if m else None, "fails": fails}))
