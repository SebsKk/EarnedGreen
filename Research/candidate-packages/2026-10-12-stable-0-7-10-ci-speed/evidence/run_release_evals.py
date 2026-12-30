#!/usr/bin/env python3
"""Release evals for the Stable 0.7.10 candidate (2026-10-12-stable-0-7-10-ci-speed).

Run on a scratch LF clone of Earned Green with this package's payload installed, never on the working tree:

    python -B run_release_evals.py <copy root> <output json>

It runs the suites the payload changes or depends on, end to end, and counts their checks:
  awbp/tests/test_ci_templates.py    the whole suite, every workflow step run as GitHub runs it (bash -eo pipefail),
                                     including the new area S1 to S7 (dependency caches, the docs only fast path and
                                     its Verdict rows, test selection, the tests step with the selection plugin under
                                     real pytest, the logs and the inline results step)
  awbp/tests/test_ci_findings.py     annotations, the per step cap, SARIF per scanner, the selection plugin under real
                                     pytest with the known failing tests plugin
  awbp/tests/test_test_select.py     the selector (built on eg/test-select, merged here)
  awbp/tests/test_shared_workflow.py the shared workflow is the template byte for byte, one job eg-required, read only,
                                     the four new inputs on by default
  awbp/tests/test_mcp_parity.py      every capability (ci_findings, test_select) is exposed or excluded
The report has passed and failed at the top, as tools/promote-candidate.ps1 reads them. No network, no paid call.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

SUITES = ("awbp/tests/test_ci_templates.py", "awbp/tests/test_ci_findings.py", "awbp/tests/test_test_select.py",
          "awbp/tests/test_shared_workflow.py", "awbp/tests/test_mcp_parity.py")
CASE = re.compile(r"^(\s*FAIL|SKIP):?\s")


def run_suite(root: Path, rel: str) -> dict:
    started = time.time()
    done = subprocess.run([sys.executable, "-B", rel], cwd=root, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", stdin=subprocess.DEVNULL, timeout=3600)
    found = re.findall(r"(\d+) passed, (\d+) failed", done.stdout)
    passed, failed = (int(found[-1][0]), int(found[-1][1])) if found else (0, 1)
    lines = [line.strip() for line in done.stdout.splitlines() if CASE.match(line)]
    return {"suite": rel, "exit": done.returncode, "passed": passed,
            "failed": failed if done.returncode == 0 or failed else max(failed, 1),
            "seconds": round(time.time() - started, 1), "fail_and_skip_lines": lines}


def main() -> int:
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    rows = [run_suite(root, rel) for rel in SUITES]
    report = {
        "schema_version": 1,
        "candidate": "2026-10-12-stable-0-7-10-ci-speed",
        "release": "0.7.10",
        "scope": "the suites the payload changes or depends on, run on a scratch LF clone with the payload installed",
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
