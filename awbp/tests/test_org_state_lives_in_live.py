#!/usr/bin/env python3
"""`awbp task --state-lives-in "<where>"` answers the state question for the task already here.

Found by both stranger runs (Windows and WSL, 2026-09-28): `awbp task` asks where the task's
user-visible state lives and says "answer this now", but the only way to answer was the
--state-lives-in flag at task START. Given to the live task (no task text), it exited 2 with
"Give the task", unlike --strategy, which declares for the task already here. Both strangers
hand-wrote .agentic/state.json. Now --state-lives-in with no task text records the answer for
the current task (touching only state.json), the question names that command, and it combines
with a --strategy declaration.

    python -B tests/test_org_state_lives_in_live.py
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
sys.dont_write_bytecode = True
PASS, FAIL = [], []
TASK = "Add a multiply(a, b) function to calc.py that returns the product of a and b."
REASON = "a one-function change in a small module, so one careful agent is enough"


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def workspace(root: Path, name: str) -> Path:
    ws = root / name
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


def read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-state-live-"))
    try:
        ws = workspace(root, "live")
        started = awbp(ws, "task", TASK, "--force-mode", "standard")
        out = started.stdout + started.stderr
        check("a task started without --state-lives-in is prepared (exit 0)", started.returncode == 0,
              f"exit {started.returncode}: {out[-400:]}")
        check("... its state question names the command that answers it for this task",
              "task --state-lives-in" in out and "awbp.py" in out, out[-900:])
        lock_before = read(ws / ".agentic" / "task.lock")
        strategy_before = (ws / ".agentic" / "execution-strategy.json").read_bytes()

        answered = awbp(ws, "task", "--state-lives-in", "postgres, shared across the internal team")
        out = answered.stdout + answered.stderr
        check("--state-lives-in with no task text answers for the live task (exit 0)", answered.returncode == 0,
              f"exit {answered.returncode}: {out[-400:]}")
        state = read(ws / ".agentic" / "state.json")
        check("... state.json holds the answer",
              state.get("state_lives_in") == "postgres, shared across the internal team", str(state))
        lock_after = read(ws / ".agentic" / "task.lock")
        check("... the same task stays live (same id, not finished, nothing archived)",
              lock_after.get("task_id") == lock_before.get("task_id") and not lock_after.get("finished_at")
              and not (ws / ".agentic" / "archive").exists(), f"{lock_before} -> {lock_after}")
        check("... and the strategy record is untouched",
              (ws / ".agentic" / "execution-strategy.json").read_bytes() == strategy_before)

        as_json = awbp(ws, "task", "--state-lives-in", "browser-only (demo)", "--json")
        try:
            result = json.loads(as_json.stdout)
        except ValueError:
            result = {}
        check("--json: the verdict is 'recorded' and names state.json",
              as_json.returncode == 0 and result.get("verdict") == "recorded"
              and "state" in (result.get("files") or {}), as_json.stdout[-400:])
        check("... a second answer replaces the first",
              read(ws / ".agentic" / "state.json").get("state_lives_in") == "browser-only (demo)")

        both = awbp(ws, "task", "--state-lives-in", "none", "--strategy", "solo", "--reason", REASON)
        record = read(ws / ".agentic" / "execution-strategy.json")
        check("--state-lives-in with --strategy (no text) records both (exit 0)",
              both.returncode == 0 and read(ws / ".agentic" / "state.json").get("state_lives_in") == "none"
              and record.get("strategy") == "solo" and record.get("declared") is True,
              f"exit {both.returncode}: {(both.stdout + both.stderr)[-400:]}")

        blank = awbp(ws, "task", "--state-lives-in", "   ")
        check("a blank answer is refused (exit 2) and state.json keeps the last answer",
              blank.returncode == 2 and read(ws / ".agentic" / "state.json").get("state_lives_in") == "none",
              f"exit {blank.returncode}: {(blank.stdout + blank.stderr)[-300:]}")

        empty = workspace(root, "empty")
        none_here = awbp(empty, "task", "--state-lives-in", "none")
        check("with no task here it exits 2 and says how to start one",
              none_here.returncode == 2 and "No current task" in none_here.stdout + none_here.stderr
              and not (empty / ".agentic" / "state.json").exists(),
              f"exit {none_here.returncode}: {(none_here.stdout + none_here.stderr)[-300:]}")

        # A task the pre-submit gate finished (a PASS on a non-empty change, written after the last awbp activity)
        # is not live either: answering for it must not revive it (found by the card round 5 re-audit, 2026-09-29:
        # only task --finish was refused, and the answer's activity stamp made the task live again).
        gate = ws / ".agentic" / "pre-submit-result.json"
        gate.write_text(json.dumps({"verdict": "PASS", "completion_allowed": True,
                                    "change": {"empty": False, "substantive_hunks": 1}}), encoding="utf-8")
        future = __import__("time").time() + 5
        os.utime(gate, (future, future))
        lock_gate = read(ws / ".agentic" / "task.lock")
        for extra in ((), ("--strategy", "solo", "--reason", REASON)):
            done = awbp(ws, "task", "--state-lives-in", "after the gate", *extra)
            check(f"a task the gate finished is not answered for (exit 2){' (with --strategy)' if extra else ''}, "
                  "and it stays finished",
                  done.returncode == 2 and read(ws / ".agentic" / "state.json").get("state_lives_in") == "none"
                  and read(ws / ".agentic" / "task.lock") == lock_gate,
                  f"exit {done.returncode}: {(done.stdout + done.stderr)[-300:]}")
        strategy_only = awbp(ws, "task", "--strategy", "solo", "--reason", REASON)
        check("--strategy alone does not declare for a task the gate finished (exit 2), the lock unchanged",
              strategy_only.returncode == 2 and read(ws / ".agentic" / "task.lock") == lock_gate,
              f"exit {strategy_only.returncode}: {(strategy_only.stdout + strategy_only.stderr)[-300:]}")
        gate.unlink()

        finished = awbp(ws, "task", "--finish")
        after_finish = awbp(ws, "task", "--state-lives-in", "somewhere else")
        check("a finished task is not answered for (exit 2), state.json unchanged",
              finished.returncode == 0 and after_finish.returncode == 2
              and read(ws / ".agentic" / "state.json").get("state_lives_in") == "none",
              f"finish {finished.returncode}, answer {after_finish.returncode}: "
              f"{(after_finish.stdout + after_finish.stderr)[-300:]}")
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
