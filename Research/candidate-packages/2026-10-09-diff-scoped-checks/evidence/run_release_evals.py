#!/usr/bin/env python3
"""Release evals for the Stable 0.7.8 candidate (2026-10-09-diff-scoped-checks).

Run on a scratch copy of Earned Green with this package's payload installed, never on the working tree:

    python -B run_release_evals.py <copy root> <output json>

It runs the two suites the payload changes, end to end, and counts their checks:
  awbp/tests/test_ci_templates.py  the whole suite, including the diff-scoped area: the dependency audit (D0 to D15),
                                   Semgrep's targets (S1 to S3), red on base exit 3 (RB) and the Verdict (V0 to V4)
  awbp/tests/test_red_on_base.py   the whole suite, including R17 (NOT CHECKED, exit 3)
The report has passed and failed at the top, as tools/promote-candidate.ps1 reads them. No network, no paid call:
pip-audit, uv, npm and Semgrep are stand ins inside the suites.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

SUITES = ("awbp/tests/test_ci_templates.py", "awbp/tests/test_red_on_base.py")
CASE = re.compile(r"^(FAIL|SKIP):?\s")


def run_suite(root: Path, rel: str) -> dict:
    started = time.time()
    done = subprocess.run([sys.executable, "-B", rel], cwd=root, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", stdin=subprocess.DEVNULL, timeout=3600)
    found = re.findall(r"(\d+) passed, (\d+) failed", done.stdout)
    passed, failed = (int(found[-1][0]), int(found[-1][1])) if found else (0, 1)
    lines = [line for line in done.stdout.splitlines() if CASE.match(line)]
    return {"suite": rel, "exit": done.returncode, "passed": passed, "failed": failed if done.returncode == 0 or failed
            else max(failed, 1), "seconds": round(time.time() - started, 1), "fail_and_skip_lines": lines}


def main() -> int:
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    rows = [run_suite(root, rel) for rel in SUITES]
    report = {
        "schema_version": 1,
        "candidate": "2026-10-09-diff-scoped-checks",
        "release": "0.7.8",
        "scope": "the two suites the payload changes, run on a scratch copy with the payload installed",
        "passed": sum(r["passed"] for r in rows),
        "failed": sum(r["failed"] for r in rows),
        "skipped": sum(1 for r in rows for line in r["fail_and_skip_lines"] if line.startswith("SKIP")),
        "suites": rows,
        "provider_calls": 0,
        "run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("passed", "failed", "skipped")}))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
