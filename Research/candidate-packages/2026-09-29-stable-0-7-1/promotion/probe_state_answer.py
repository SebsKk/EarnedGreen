"""Probe what `awbp task --state-lives-in <where>` (no task text) writes, on a scratch workspace.

    python -B promotion/probe_state_answer.py <code-root> <key>

<code-root> is a scratch copy of the repository (never the live one). Every awbp call runs in
the sandbox of sandbox.env_for(key). Each case snapshots every file of the workspace and of the
anchor folder (path -> sha256) before and after the answer and reports the difference:

  live       a task just started; the answer should add .agentic/state.json and change only the
             last_activity field of .agentic/task.lock (exit 0)
  gate       the same task after a pre-submit gate PASS on a non-empty change written after its
             last activity (as the named test writes it): exit 2, nothing changed
  finish     the same task after `awbp task --finish`: exit 2, nothing changed
  abandoned  a second task, answered after AWBP_TASK_IDLE_HOURS (0.0002 h) has passed: exit 2,
             nothing changed

Prints one JSON object. Reads and writes only inside the scratch folder.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sandbox import REPO, env_for, scratch  # noqa: E402

TASK = "Add a multiply(a, b) function to calc.py that returns the product of a and b."


def snapshot(*roots: Path) -> dict:
    out = {}
    for i, root in enumerate(roots):
        for p in sorted(root.rglob("*")):
            if p.is_file():
                out[f"{i}:{p.relative_to(root).as_posix()}"] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def diff(a: dict, b: dict) -> dict:
    return {"added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)),
            "changed": sorted(k for k in set(a) & set(b) if a[k] != b[k])}


def workspace(root: Path, name: str) -> Path:
    ws = root / name
    if ws.exists():
        shutil.rmtree(ws)
    (ws / "tests").mkdir(parents=True)
    (ws / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (ws / "tests" / "test_calc.py").write_text(
        "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "project.json").write_text(json.dumps({"test": {}}), encoding="utf-8")
    return ws


def probe(code: Path, key: str) -> dict:
    code = code.resolve()
    if code == REPO or REPO in code.parents:
        raise SystemExit("probe a scratch copy, never the live repository")
    env = env_for(key)
    anchors = Path(env["AWBP_ANCHOR_DIR"])
    root = scratch() / "ws" / key
    root.mkdir(parents=True, exist_ok=True)

    def awbp(ws: Path, *args: str, extra: dict | None = None) -> subprocess.CompletedProcess:
        e = dict(env)
        if extra:
            e.update(extra)
        return subprocess.run([sys.executable, "-B", str(code / "awbp" / "awbp.py"), "--workspace", str(ws), *args],
                              cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=e, timeout=300)

    def lock(ws: Path) -> dict:
        try:
            return json.loads((ws / ".agentic" / "task.lock").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def answer_case(name: str, ws: Path, text: str, extra: dict | None = None) -> dict:
        before, lock_before = snapshot(ws, anchors), lock(ws)
        run = awbp(ws, "task", "--state-lives-in", text, extra=extra)
        after, lock_after = snapshot(ws, anchors), lock(ws)
        d = diff(before, after)
        lock_keys = sorted(k for k in set(lock_before) | set(lock_after) if lock_before.get(k) != lock_after.get(k))
        state = {}
        try:
            state = json.loads((ws / ".agentic" / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        return {"case": name, "exit": run.returncode, "diff": d, "task_lock_keys_changed": lock_keys,
                "state_lives_in": state.get("state_lives_in"),
                "says_state": [w for w in ("live", "finished", "abandoned") if f" is {w} " in run.stdout + run.stderr],
                "output_tail": (run.stdout + run.stderr)[-300:]}

    cases = []
    ws = workspace(root, "live")
    started = awbp(ws, "task", TASK, "--force-mode", "standard")
    if started.returncode != 0:
        return {"error": f"task start exit {started.returncode}", "tail": (started.stdout + started.stderr)[-600:]}
    time.sleep(1.5)  # last_activity is stamped to the second
    cases.append(answer_case("live", ws, "postgres, shared across the internal team"))

    gate = ws / ".agentic" / "pre-submit-result.json"
    gate.write_text(json.dumps({"verdict": "PASS", "completion_allowed": True,
                                "change": {"empty": False, "substantive_hunks": 1}}), encoding="utf-8")
    future = time.time() + 5
    os.utime(gate, (future, future))
    cases.append(answer_case("gate", ws, "after the gate"))
    gate.unlink()

    finished = awbp(ws, "task", "--finish")
    c = answer_case("finish", ws, "after finish")
    c["finish_exit"] = finished.returncode
    cases.append(c)

    ws2 = workspace(root, "abandoned")
    started2 = awbp(ws2, "task", TASK, "--force-mode", "standard")
    time.sleep(2.0)
    c = answer_case("abandoned", ws2, "after idle", extra={"AWBP_TASK_IDLE_HOURS": "0.0002"})
    c["start_exit"] = started2.returncode
    cases.append(c)
    shutil.rmtree(root, ignore_errors=True)
    return {"code_root": str(code), "cases": cases}


def judge(result: dict) -> list[str]:
    """Problems with the facts of (j) in a probe result; [] when every fact holds."""
    if "cases" not in result:
        return [f"probe failed: {result}"]
    by = {c["case"]: c for c in result["cases"]}
    problems = []
    live = by["live"]
    if live["exit"] != 0:
        problems.append(f"live: exit {live['exit']}, expected 0")
    touched = live["diff"]["added"] + live["diff"]["changed"] + live["diff"]["removed"]
    if sorted(touched) != ["0:.agentic/state.json", "0:.agentic/task.lock"]:
        problems.append(f"live: the answer touched {touched}, expected exactly state.json and task.lock")
    if live["task_lock_keys_changed"] != ["last_activity"]:
        problems.append(f"live: task.lock keys changed {live['task_lock_keys_changed']}, expected ['last_activity']")
    if live["state_lives_in"] != "postgres, shared across the internal team":
        problems.append("live: state.json does not hold the answer")
    for name in ("gate", "finish", "abandoned"):
        c = by[name]
        if c["exit"] != 2:
            problems.append(f"{name}: exit {c['exit']}, expected 2")
        if any(c["diff"].values()):
            problems.append(f"{name}: files changed {c['diff']}")
    if by["finish"].get("finish_exit") != 0:
        problems.append(f"finish: task --finish exit {by['finish'].get('finish_exit')}")
    for name, word in (("gate", "finished"), ("finish", "finished"), ("abandoned", "abandoned")):
        if by[name]["says_state"] != [word]:
            problems.append(f"{name}: the refusal says {by[name]['says_state']}, expected the task is {word}")
    return problems


if __name__ == "__main__":
    r = probe(Path(sys.argv[1]), sys.argv[2])
    r["problems"] = judge(r)
    print(json.dumps(r, indent=1))
