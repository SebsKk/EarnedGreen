#!/usr/bin/env python3
"""A lite-routed task must SAY it wrote no check suite, and the override must be reachable.

issue-awbp-lite-task-no-suite: a task routed to lite gets no baseline snapshot
and no check suite (lite has no verification-loop capability), yet `awbp task`
reported success and `awbp check` / `awbp probe` then told the user to "Run awbp
task", which they just had. prepare_context has --force-mode, but `awbp task`
never passes it, so a user could not get a suite for a task the router judged
trivial.

    python -B tests/test_fix_lite_task_no_suite.py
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
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text(
        "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
        encoding="utf-8")
    (ws / "mod.py").write_text("# a comment with a tpyo\ndef value():\n    return 1\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    # awbp task only needs project.json to exist; writing it keeps init's
    # test-running detection out of this test.
    (ws / ".agentic" / "project.json").write_text(json.dumps({"test": {}}), encoding="utf-8")
    return ws


def env_without(*names: str, **extra: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in names and k != "PYTHONPATH"}
    env.update(extra)
    env["NO_COLOR"] = "1"
    return env


def run(command: list[str], ws: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=ws, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=300)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-lite-"))
    try:
        # 1. Routed lite with no override: no suite, and prepare says so plainly.
        ws = workspace(root / "lite")
        task = ws / ".agentic" / "task.md"
        task.write_text(LITE_TASK, encoding="utf-8")
        completed = run([sys.executable, "-B", str(HERE / "prepare_context.py"),
                         "--task-file", str(task), "--workspace", str(ws)], ws,
                        env_without("AWBP_FORCE_MODE"))
        decision = json.loads((ws / ".agentic" / "mode-decision.json").read_text(encoding="utf-8"))
        check("the typo task routes lite (precondition)", decision["mode"] == "lite", decision["mode"])
        check("lite writes no check-suite.json (precondition)", not (ws / ".agentic" / "check-suite.json").exists())
        out = completed.stdout + completed.stderr
        check("prepare says plainly that there is NO check suite",
              "NO CHECK SUITE" in out.upper(), out[-400:])
        check("prepare names the way to get one (AWBP_FORCE_MODE)", "AWBP_FORCE_MODE" in out, out[-400:])

        # 2. The override is reachable through `awbp task` itself.
        ws = workspace(root / "forced")
        completed = run([sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws), "task", LITE_TASK,
                         "--state-lives-in", "none"], ws,
                        env_without("AWBP_FORCE_MODE", AWBP_FORCE_MODE="standard"))
        decision_path = ws / ".agentic" / "mode-decision.json"
        mode = json.loads(decision_path.read_text(encoding="utf-8"))["mode"] if decision_path.exists() else None
        check("AWBP_FORCE_MODE=standard reaches awbp task: mode is standard", mode == "standard",
              f"mode={mode} exit={completed.returncode} {completed.stderr[-300:]}")
        check("... and the forced task has a frozen check suite", (ws / ".agentic" / "check-suite.json").is_file())
        check("... and a baseline snapshot", (ws / ".agentic" / "baseline-workspace").is_dir())

        # 3. A bad override value is refused, not silently ignored.
        ws = workspace(root / "bad")
        task = ws / ".agentic" / "task.md"
        task.write_text(LITE_TASK, encoding="utf-8")
        completed = run([sys.executable, "-B", str(HERE / "prepare_context.py"),
                         "--task-file", str(task), "--workspace", str(ws)], ws,
                        env_without("AWBP_FORCE_MODE", AWBP_FORCE_MODE="turbo"))
        check("an unknown AWBP_FORCE_MODE is refused", completed.returncode != 0,
              f"exit {completed.returncode}")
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
