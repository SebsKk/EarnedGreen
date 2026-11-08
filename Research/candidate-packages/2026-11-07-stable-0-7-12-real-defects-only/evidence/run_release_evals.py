#!/usr/bin/env python3
"""Release evals for the Stable 0.7.12 candidate (2026-11-07-stable-0-7-12-real-defects-only).

Run on a scratch LF clone of main (Stable 0.7.11) with this package's payload installed, never on a working tree:

    python -B run_release_evals.py <copy root> <output json> [suite ...]

It runs the suites the payload changes or depends on, end to end, and counts their checks. Each suite runs through
awbp/tests/run_all.py's run_command, so home, app data, temp and anchors point at a fresh folder for that suite alone.

The gates and the notifier
  test_ci_notify                 the notifier and the sweep: people, collapse, messages, open list, forged, retries
  test_gate_policy               gate_policy.py and gate-policy.json: unlisted blocks, malformed fails, accepted findings
  test_test_integrity            the integrity check
  test_test_integrity_per_test   removed tests per file, parametrize and class shapes, suite-narrowed, config-unreadable
  test_sast_policy               sast_gate.py against the policy, suppressions, timeouts
  test_sast_provenance           merging findings across scanners
  test_ci_base_bar               bars read at the base, each attack also run without the bar as a control
  test_ci_deps_reach             the dependency audit: only a package the change adds or moves
  test_red_on_base               runner per file, NOT CHECKED, placeholder tests
  test_tests_also_red_on_base    the label on tests also red on the base
  test_secret_gate_policy        the secret checks against the policy, the gitleaks config read at the base
  test_ci_templates              every CI template step run as GitHub runs it
  test_shared_workflow           the shared workflow is the template byte for byte
The suites 0.7.11 ran, still relevant: test_environment_gaps, test_ratchet, test_repo_setup, test_pre_push_hook,
test_ci_findings, test_test_select, test_secret_scan, test_service, test_mcp_parity.
Also here because they read changed modules or the release files: test_knowledge, test_bundle, test_gate_new_tests_red,
test_gate_secret_scan, test_secret_scan_boundaries, test_secret_scan_parser_structures, test_test_command,
test_bandit_coverage.

Left out, as in 0.7.10 and 0.7.11: test_review, which runs past run_all's 900 second limit on main without this change.
The knowledge check is recorded beside the suites. The report has passed and failed at the top, as
tools/promote-candidate.ps1 reads them. Counts are as measured: nothing is taken out and no failure is dropped.
No network beyond what the suites themselves use, no paid call.
"""
from __future__ import annotations

import json
import os
import re
import site
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NAMES = ("ci_notify", "gate_policy", "test_integrity", "test_integrity_per_test", "sast_policy", "sast_provenance",
         "ci_base_bar", "ci_deps_reach", "red_on_base", "tests_also_red_on_base", "secret_gate_policy", "ci_templates",
         "shared_workflow", "environment_gaps", "ratchet", "repo_setup", "pre_push_hook", "ci_findings", "test_select",
         "secret_scan", "service", "mcp_parity", "knowledge", "bundle", "gate_new_tests_red", "gate_secret_scan",
         "secret_scan_boundaries", "secret_scan_parser_structures", "test_command", "bandit_coverage")
SUITES = tuple(f"awbp/tests/test_{name}.py" for name in NAMES)
CASE = re.compile(r"^(\s*FAIL|SKIP):?\s")
TIMEOUT = int(os.environ.get("EG_EVAL_TIMEOUT", "3000"))
WORKERS = 5


def main() -> int:
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    sys.path.insert(0, str(root / "awbp" / "tests"))
    import run_all

    # The sandbox moves APPDATA, and a suite that builds its own allowlisted environment drops the PYTHONPATH that
    # run_all adds for the user site, so its pytest cases would skip. The real user base keeps them running.
    base_env = dict(os.environ, PYTHONUSERBASE=site.getuserbase())

    def run_suite(rel: str) -> dict:
        run = run_all.run_command(Path(rel).name, [sys.executable, "-B", str(root / rel)], TIMEOUT, root,
                                  base_env=base_env)
        row = run_all.judge(Path(rel).name, run)
        lines = [line.strip() for line in run["output"].splitlines() if CASE.match(line)]
        passed, failed = row["passed"] or 0, row["failed"] or 0
        if row["status"] in ("CRASH", "TIMEOUT", "NO-SUMMARY") or (run["exit_code"] != 0 and not failed):
            failed = max(failed, 1)
        return {"suite": rel, "status": row["status"], "exit": run["exit_code"], "passed": passed, "failed": failed,
                "seconds": run["seconds"], "reason": row["reason"], "fail_and_skip_lines": lines}

    wanted = tuple(sys.argv[3:]) or SUITES
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        rows = list(pool.map(run_suite, wanted))
    knowledge = run_all.knowledge_row(1800)
    report = {
        "schema_version": 1,
        "candidate": "2026-11-07-stable-0-7-12-real-defects-only",
        "release": "0.7.12",
        "scope": "the suites the payload changes or depends on, run on a scratch LF clone of main with the payload installed",
        "passed": sum(r["passed"] for r in rows),
        "failed": sum(r["failed"] for r in rows),
        "skipped": sum(1 for r in rows for line in r["fail_and_skip_lines"] if line.startswith("SKIP")),
        "suites": rows,
        "knowledge_check": {k: knowledge.get(k) for k in ("status", "passed", "failed", "exit_code", "reason")},
        "provider_calls": 0,
        "run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("passed", "failed", "skipped")}))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
