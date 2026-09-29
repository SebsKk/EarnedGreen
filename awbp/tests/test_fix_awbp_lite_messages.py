#!/usr/bin/env python3
"""`awbp task` on a lite route: say there is no suite, offer --force-mode, and make
`awbp check` / `awbp probe` explain why instead of "Run awbp task".

The rest of issue-awbp-lite-task-no-suite (prepare_context's own notice and
AWBP_FORCE_MODE) is covered by test_fix_lite_task_no_suite.py.

    python -B tests/test_fix_awbp_lite_messages.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# awbp task writes a freeze anchor outside the workspace; tests keep it in a private temp folder,
# never the real home (AWBP_ANCHOR_DIR is inherited by every subprocess).
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

HERE = Path(__file__).resolve().parents[1]
PASS, FAIL = [], []
LITE_TASK = "Fix a typo in a comment"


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


def awbp(ws: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH")}
    env["NO_COLOR"] = "1"
    return subprocess.run([sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws), *args],
                          cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=300)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-lite-msg-"))
    try:
        ws = workspace(root / "lite")
        done = awbp(ws, "task", LITE_TASK, "--state-lives-in", "none")
        out = done.stdout + done.stderr
        check("precondition: the typo task routed lite and froze no suite",
              not (ws / ".agentic" / "check-suite.json").exists(), out[-300:])
        check("awbp task does not end with the suite workflow ('Next: awbp author') when there is no suite",
              "awbp author" not in out.split("Prepared")[-1], out[-400:])
        check("awbp task's summary says there is no check suite", "no check suite" in out.lower(), out[-400:])
        check("awbp task names the flag to get one (--force-mode standard)", "--force-mode standard" in out, out[-400:])
        for command in ("check", "probe"):
            done = awbp(ws, command)
            text = done.stdout + done.stderr
            check(f"awbp {command} after a lite task explains the lite route and --force-mode",
                  "lite" in text.lower() and "--force-mode" in text, text[-300:])

        ws = workspace(root / "forced")
        done = awbp(ws, "task", LITE_TASK, "--state-lives-in", "none", "--force-mode", "standard")
        mode = json.loads((ws / ".agentic" / "mode-decision.json").read_text(encoding="utf-8"))["mode"] \
            if (ws / ".agentic" / "mode-decision.json").exists() else None
        check("awbp task --force-mode standard routes standard and freezes a suite",
              mode == "standard" and (ws / ".agentic" / "check-suite.json").is_file(),
              f"mode={mode} exit={done.returncode} {(done.stdout + done.stderr)[-300:]}")

        ws = workspace(root / "bad")
        done = awbp(ws, "task", LITE_TASK, "--force-mode", "turbo")
        check("an unknown --force-mode is refused by the argument parser", done.returncode == 2,
              f"exit {done.returncode}")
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
