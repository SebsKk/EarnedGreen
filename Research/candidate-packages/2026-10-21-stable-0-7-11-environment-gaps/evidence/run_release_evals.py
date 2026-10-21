#!/usr/bin/env python3
"""Release evals for the Stable 0.7.11 candidate (2026-10-21-stable-0-7-11-environment-gaps).

Run on a scratch LF clone of Earned Green with this package's payload installed, never on the working tree:

    python -B run_release_evals.py <copy root> <output json>

It runs the suites the payload changes or depends on, end to end, and counts their checks:
  awbp/tests/test_environment_gaps.py the rule (R), the plugin under real pytest (P), lost coverage against a real
                                      git base (L), the review fixes of RESULT-008 and RESULT-009 among them
  awbp/tests/test_ratchet.py          the known failures plugin and the ratchet files setup writes, the rule shipped
                                      next to the plugin as a CI file setup owns
  awbp/tests/test_repo_setup.py       setup's plan and apply with the new owned file
  awbp/tests/test_pre_push_hook.py    the hook repo_setup.py installs, run by git on a real push
  awbp/tests/test_ci_findings.py      the selection plugin under real pytest with the known failing tests plugin
  awbp/tests/test_test_select.py      the selector, which reads the plugin's folder
  awbp/tests/test_ci_templates.py     every CI template step run as GitHub runs it, the known failures loop among them
  awbp/tests/test_shared_workflow.py  the shared workflow is the template byte for byte
  awbp/tests/test_secret_scan.py      the secret scan over setup's files
  awbp/tests/test_service.py          eg_repo_setup over HTTP
  awbp/tests/test_mcp_parity.py       every capability is exposed or excluded
Left out, as in 0.7.10: awbp/tests/test_review.py, which runs past run_all's 900 second limit on main without this
change (it names repo_setup.py only in a list of file names). The knowledge check is recorded beside the suites.
The report has passed and failed at the top, as tools/promote-candidate.ps1 reads them. No network, no paid call.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SUITES = ("awbp/tests/test_environment_gaps.py", "awbp/tests/test_ratchet.py", "awbp/tests/test_repo_setup.py",
          "awbp/tests/test_pre_push_hook.py", "awbp/tests/test_ci_findings.py", "awbp/tests/test_test_select.py",
          "awbp/tests/test_ci_templates.py", "awbp/tests/test_shared_workflow.py", "awbp/tests/test_secret_scan.py",
          "awbp/tests/test_service.py", "awbp/tests/test_mcp_parity.py")
CASE = re.compile(r"^(\s*FAIL|SKIP):?\s")


def run_suite(root: Path, rel: str) -> dict:
    started = time.time()
    try:
        done = subprocess.run([sys.executable, "-B", rel], cwd=root, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, timeout=3600)
        stdout, code = done.stdout, done.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, code = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""), -1
    found = re.findall(r"(\d+) passed, (\d+) failed", stdout)
    passed, failed = (int(found[-1][0]), int(found[-1][1])) if found else (0, 1)
    lines = [line.strip() for line in stdout.splitlines() if CASE.match(line)]
    return {"suite": rel, "exit": code, "passed": passed,
            "failed": failed if code == 0 or failed else max(failed, 1),
            "seconds": round(time.time() - started, 1), "fail_and_skip_lines": lines}


def knowledge(root: Path) -> dict:
    done = subprocess.run([sys.executable, "-B", "awbp/awbp.py", "knowledge", "check"], cwd=root, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=1800)
    tail = [line for line in done.stdout.splitlines() if line.strip()][-2:]
    return {"exit": done.returncode, "summary": tail,
            "problems": [line for line in done.stdout.splitlines() if line.startswith(("FAIL", "WARN"))]}


def main() -> int:
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda rel: run_suite(root, rel), SUITES))
    report = {
        "schema_version": 1,
        "candidate": "2026-10-21-stable-0-7-11-environment-gaps",
        "release": "0.7.11",
        "scope": "the suites the payload changes or depends on, run on a scratch LF clone with the payload installed",
        "passed": sum(r["passed"] for r in rows),
        "failed": sum(r["failed"] for r in rows),
        "skipped": sum(1 for r in rows for line in r["fail_and_skip_lines"] if line.startswith("SKIP")),
        "suites": rows,
        "knowledge_check": knowledge(root),
        "provider_calls": 0,
        "run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("passed", "failed", "skipped")}))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
