#!/usr/bin/env python3
"""A test-only change: `awbp probe` says so, in the same words as its report.

Found by a card round 4f helper (2026-09-28): after a change that only added a repo test, the
necessity report correctly said the hunks are test material counted as check additions, but
`awbp probe`'s own line claimed they held "only blank lines, comment lines ... or import lines",
which sends an agent looking for a problem it does not have.

    python -B tests/test_org_probe_test_only_message.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))
HERE = Path(__file__).resolve().parents[1]
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-probe-test-only-"))
    try:
        ws = root / "ws"
        (ws / "tests").mkdir(parents=True)
        (ws / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (ws / "tests" / "test_calc.py").write_text(
            "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n"
            "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false"]
        subprocess.run(git + ["init", "-q"], cwd=ws, check=True)
        subprocess.run(git + ["add", "-A"], cwd=ws, check=True)
        subprocess.run(git + ["commit", "-q", "-m", "init"], cwd=ws, check=True)
        env = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH")}
        env["NO_COLOR"] = "1"
        awbp = [sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws)]
        subprocess.run(awbp + ["init"], cwd=ws, env=env, capture_output=True, timeout=300)
        subprocess.run(awbp + ["task", "Cover add with one more test", "--force-mode", "standard",
                               "--state-lives-in", "none"], cwd=ws, env=env, capture_output=True, timeout=300)
        (ws / "tests" / "test_more.py").write_text(
            "import unittest\nfrom calc import add\n\nclass M(unittest.TestCase):\n"
            "    def test_zero(self):\n        self.assertEqual(add(0, 0), 0)\n", encoding="utf-8")
        done = subprocess.run(awbp + ["probe"], cwd=ws, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
        out = done.stdout + done.stderr
        report = json.loads((ws / ".agentic" / "necessity-report.json").read_text(encoding="utf-8"))
        check("precondition: the report says NOTHING TO PROBE with test hunks as check additions",
              report.get("nothing_to_probe") and report.get("check_addition_hunks"), json.dumps(report)[:300])
        check("awbp probe does not claim the hunks are only blank, comment or import lines",
              "only blank lines, comment lines" not in out, out[-500:])
        check("awbp probe says the hunks are in test files, counted as check additions",
              "test files" in out and "check additions" in out, out[-500:])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
