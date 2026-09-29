#!/usr/bin/env python3
"""A crashed run's task.claim must not block a working copy forever through a reused process id.

The claim is held only while `awbp task` archives the previous task and writes the new
task.lock, which takes seconds. The batch-2 follow-up judged a claim whose process id is
running as never stale, however old. Windows reuses process ids quickly, so a claim left by
a crashed run could name an unrelated live process and refuse every later `awbp task`.
A claim older than the stale limit is broken even when its id is running, and the refusal
says how to clear a claim by hand.

    python -B tests/test_fix_claim_pid_reuse.py
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

HERE = Path(__file__).resolve().parents[1]
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text(
        "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
        encoding="utf-8")
    (ws / "mod.py").write_text("# a comment with a tpyo\ndef value():\n    return 1\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "project.json").write_text(json.dumps({"test": {}}), encoding="utf-8")
    return ws


def plant_claim(ws: Path, minutes_old: float) -> Path:
    """A claim naming a process that IS running on this host: this test's own process."""
    claim = ws / ".agentic" / "task.claim"
    claim.write_text(json.dumps({"schema_version": 1, "pid": os.getpid(), "host": socket.gethostname(),
                                 "platform": sys.platform, "started_at": "2026-01-01T00:00:00Z",
                                 "token": "planted", "by": "awbp task"}), encoding="utf-8")
    when = time.time() - minutes_old * 60
    os.utime(claim, (when, when))
    return claim


def awbp(ws: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH", "AWBP_TASK_IDLE_HOURS")}
    env["NO_COLOR"] = "1"
    return subprocess.run([sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws), *args],
                          cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=300)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-claim-reuse-"))
    try:
        ws = workspace(root / "old")
        claim = plant_claim(ws, minutes_old=31)
        done = awbp(ws, "task", "Fix a typo in a comment", "--state-lives-in", "none")
        out = done.stdout + done.stderr
        check("an old claim whose process id is running (a reused id) does not refuse the task",
              done.returncode == 0, f"exit {done.returncode}: {out[-500:]}")
        check("... the new task holds its lock", (ws / ".agentic" / "task.lock").is_file())
        check("... the planted claim is gone", not claim.exists())
        check("... and the run says it broke a stale claim", "stale claim" in out.lower(), out[-400:])

        ws = workspace(root / "fresh")
        claim = plant_claim(ws, minutes_old=1)
        done = awbp(ws, "task", "Fix a typo in a comment", "--state-lives-in", "none")
        out = done.stdout + done.stderr
        check("a recent claim whose process is running is still respected (exit 3)", done.returncode == 3,
              f"exit {done.returncode}: {out[-400:]}")
        check("... nothing was written: no task.lock", not (ws / ".agentic" / "task.lock").exists())
        check("... the claim is left in place", claim.is_file())
        check("... the refusal says how to clear a claim by hand when no awbp task is running",
              "delete .agentic/task.claim" in out.replace("\\", "/"), out[-600:])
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
