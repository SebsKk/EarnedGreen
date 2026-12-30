"""Probe: does a lite task's pre-submit gate PASS finish the task? Run end to end on a scratch copy.

    python -B promotion/probe_lite_pass.py <code-root> <key>

<code-root> is a scratch copy of the repository (never the live one). Every child process runs in the
sandbox of sandbox.env_for(key) (B4_SCRATCH). Steps, in a fresh scratch workspace:

  1. awbp task "Fix a typo in README.md" (routed by the policy, expected lite);
  2. fix the typo (a real, non empty change);
  3. record the lite evidence with the evidence command (every requirement verified by a command, every
     ambiguity resolved, one verification run, the completion claim);
  4. run the pre-submit gate (.agentic/run-pre-submit.ps1): expected PASS, with change_unmeasured and no change;
  5. awbp status, and a second awbp task in the same folder: the task is still LIVE (exit 3) and status
     says the PASS does not finish it;
  6. awbp task --finish: exit 0, and task.lock then carries finished_at.

Prints one JSON object; judge() lists the facts that do not hold ([] when all hold).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sandbox import REPO, env_for, scratch  # noqa: E402

TASK = "Fix a typo in README.md"


def workspace(root: Path) -> Path:
    ws = root / "lite"
    if ws.exists():
        shutil.rmtree(ws)
    (ws / "tests").mkdir(parents=True)
    (ws / "README.md").write_text("# Calc\n\nA small calcualtor.\n", encoding="utf-8")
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
    root = scratch() / "ws" / key
    root.mkdir(parents=True, exist_ok=True)
    ws = workspace(root)
    steps: list[dict] = []

    def run(name: str, cmd: list[str]) -> subprocess.CompletedProcess:
        p = subprocess.run(cmd, cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=600, stdin=subprocess.DEVNULL)
        steps.append({"step": name, "exit": p.returncode, "tail": (p.stdout + p.stderr)[-500:]})
        return p

    def awbp(name: str, *args: str) -> subprocess.CompletedProcess:
        return run(name, [sys.executable, "-B", str(code / "awbp" / "awbp.py"), "--workspace", str(ws), *args])

    def lock() -> dict:
        try:
            return json.loads((ws / ".agentic" / "task.lock").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    out: dict = {"code_root": str(code), "steps": steps}
    started = awbp("task", "task", TASK)
    if started.returncode != 0:
        out["error"] = "task start failed"
        return out
    try:
        decision = json.loads((ws / ".agentic" / "mode-decision.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        decision = {}
    out["mode"] = decision.get("mode") or lock().get("mode")
    out["baseline_record"] = (ws / ".agentic" / "baseline-record.json").exists()
    (ws / "README.md").write_text("# Calc\n\nA small calculator.\n", encoding="utf-8")
    try:
        ledger = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ledger = {}
    verify = "python3 -m unittest discover -s tests"
    for req in ledger.get("requirements", []):
        awbp(f"evidence requirement {req.get('id')}", "evidence", "requirement", str(req.get("id")), "--command", verify)
        for kind in req.get("evidence_required") or []:
            if kind not in ("test", "command", "verification"):
                awbp(f"evidence requirement {req.get('id')} {kind}", "evidence", "requirement", str(req.get("id")),
                     "--kind", str(kind), "--path", "README.md")
    for amb in ledger.get("ambiguities", []):
        if isinstance(amb, dict) and amb.get("id"):
            awbp(f"evidence ambiguity {amb['id']}", "evidence", "ambiguity", str(amb["id"]),
                 "--resolution", "fix the one misspelt word only", "--authority", "the task text")
    awbp("evidence run", "evidence", "run", "--command", verify)
    awbp("evidence done", "evidence", "done", "--summary", "fixed the typo in README.md")
    time.sleep(1.5)       # the gate's PASS must be written after the last awbp activity (stamped to the second)
    gate = run("gate", ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(ws / ".agentic" / "run-pre-submit.ps1")])
    try:
        result = json.loads((ws / ".agentic" / "pre-submit-result.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        result = {}
    out["gate"] = {"exit": gate.returncode, "verdict": result.get("verdict"),
                   "completion_allowed": result.get("completion_allowed"),
                   "has_change": "change" in result, "change_unmeasured": result.get("change_unmeasured"),
                   "failures": [f.get("id") for f in result.get("failures", []) if isinstance(f, dict)]}
    lock_after_gate = lock()
    status = awbp("status", "status")
    out["status_says"] = [w for w in ("live", "does not finish", "not measured") if w in status.stdout + status.stderr]
    second = awbp("second task", "task", "Add a multiply function to calc.py")
    out["second_task_exit"] = second.returncode
    out["finished_at_after_gate"] = lock_after_gate.get("finished_at")
    finish = awbp("task --finish", "task", "--finish")
    out["finish_exit"] = finish.returncode
    out["finished_at_after_finish"] = lock().get("finished_at")
    shutil.rmtree(root, ignore_errors=True)
    return out


def judge(r: dict) -> list[str]:
    if "error" in r:
        return [f"probe failed: {r['error']}: {r['steps'][-1:]}" ]
    problems = []
    if r.get("mode") != "lite":
        problems.append(f"the task routed {r.get('mode')}, not lite")
    if r.get("baseline_record"):
        problems.append("a lite task got a baseline snapshot record")
    g = r.get("gate", {})
    if g.get("exit") != 0 or g.get("verdict") != "PASS":
        problems.append(f"the gate did not PASS: {g}")
    if g.get("has_change") or not g.get("change_unmeasured"):
        problems.append(f"the gate result does not carry change_unmeasured instead of change: {g}")
    if r.get("finished_at_after_gate"):
        problems.append("task.lock says finished after the gate PASS")
    if "live" not in r.get("status_says", []) or "does not finish" not in r.get("status_says", []):
        problems.append(f"awbp status does not say the task is live and the PASS does not finish it: {r.get('status_says')}")
    if r.get("second_task_exit") != 3:
        problems.append(f"a second awbp task exited {r.get('second_task_exit')}, expected 3 (the task is live)")
    if r.get("finish_exit") != 0 or not r.get("finished_at_after_finish"):
        problems.append(f"task --finish exit {r.get('finish_exit')}, finished_at {r.get('finished_at_after_finish')}")
    return problems


if __name__ == "__main__":
    res = probe(Path(sys.argv[1]), sys.argv[2])
    res["problems"] = judge(res)
    print(json.dumps(res, indent=1))
