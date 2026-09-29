#!/usr/bin/env python3
"""`awbp task --task-file <a file outside the workspace>` must prepare the task.

Found by the P2 differential (2026-09-28): prepare_context's protected-inputs step
called relative_to(workspace) on the task file and raised ValueError for a file
outside the workspace, so the task was marked finished with "Preparation failed".
A task written in a notes folder or a ticket export is the normal case, not an edge.
Now the text of an outside file is copied into .agentic/task.md, which is the task
file the pack protects, and prepare_context never crashes on an outside path.

    python -B tests/test_org_task_file_outside.py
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
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
PASS, FAIL = [], []
TASK = "Add a multiply(a, b) function to calc.py that returns the product of a and b."


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "tests").mkdir(parents=True)
    (ws / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (ws / "tests" / "test_calc.py").write_text(
        "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "project.json").write_text(json.dumps({"test": {}}), encoding="utf-8")
    return ws


def awbp(ws: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH", "AWBP_TASK_IDLE_HOURS")}
    env["NO_COLOR"] = "1"
    return subprocess.run([sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws), *args],
                          cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=300)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-task-file-outside-"))
    try:
        ws = workspace(root)
        outside = root / "notes" / "ticket 42.md"
        outside.parent.mkdir()
        outside.write_text(TASK + "\n", encoding="utf-8")
        done = awbp(ws, "task", "--task-file", str(outside), "--force-mode", "standard", "--state-lives-in", "none")
        out = done.stdout + done.stderr
        check("a task file outside the workspace prepares the task (exit 0)", done.returncode == 0,
              f"exit {done.returncode}: {out[-500:]}")
        check("... with no traceback", "Traceback" not in out, out[-400:])
        task_md = ws / ".agentic" / "task.md"
        check("... its text is in .agentic/task.md",
              task_md.is_file() and TASK in task_md.read_text(encoding="utf-8"))
        check("... the output says the text was copied into the workspace", "task.md" in out and "outside" in out,
              out[-400:])
        baseline = ws / ".agentic" / "baseline.json"
        protected = [row["path"] for row in json.loads(baseline.read_text(encoding="utf-8"))["protected_files"]] \
            if baseline.is_file() else []
        check("... the protected task file is .agentic/task.md, inside the workspace", ".agentic/task.md" in protected,
              str(protected))
        lock = json.loads((ws / ".agentic" / "task.lock").read_text(encoding="utf-8")) \
            if (ws / ".agentic" / "task.lock").is_file() else {}
        check("... and the task is live, not marked finished by a failed preparation", not lock.get("finished_at"),
              str(lock))
        check("the outside file itself is untouched", outside.read_text(encoding="utf-8") == TASK + "\n")

        # prepare_context used directly with an outside path must not crash either
        import prepare_context  # noqa: E402
        out_dir = root / "pack"
        out_dir.mkdir()
        try:
            prepare_context._write_protected_inputs(out_dir, outside, ws)
            rows = json.loads((out_dir / "baseline.json").read_text(encoding="utf-8"))["protected_files"]
            check("prepare_context skips an outside task path instead of raising",
                  all(not row["path"].startswith("..") for row in rows), str(rows))
        except ValueError as error:
            check("prepare_context skips an outside task path instead of raising", False, repr(error))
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
