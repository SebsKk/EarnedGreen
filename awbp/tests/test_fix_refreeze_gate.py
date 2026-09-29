#!/usr/bin/env python3
"""The pre-submit gate must survive a LEGITIMATE re-freeze and refuse a hand-edit.

issue-awbp-refreeze-breaks-gate: `awbp task` records the check suite's freeze
digest in .agentic/enforcement.json. `awbp admit` (check_authoring.merge) and
`verification_loop.py ingest-findings` both add harness checks and recompute
the digest, but nothing told the gate, so the gate answered "suite freeze digest
does not match the enforcement record" forever after either one. In critical
mode that made every task with verifier findings impossible to complete.

The fix must not simply trust whatever digest the suite now carries: a suite
edited by hand (budgets raised, an original check weakened, an admitted check
removed or rewritten) and re-digested must still fail.

    python -B tests/test_fix_refreeze_gate.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import check_authoring      # noqa: E402
import harness_checks       # noqa: E402
import prepare_context      # noqa: E402

# awbp task writes a freeze anchor outside the workspace; tests keep it in a private temp folder,
# never the real home (AWBP_ANCHOR_DIR is inherited by every subprocess).
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

PASS, FAIL = [], []
MISMATCH = "suite freeze digest does not match the enforcement record"


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text(
        "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
        encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    task = ws / ".agentic" / "task.md"
    task.parent.mkdir(parents=True)
    task.write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
    prepare_context.prepare(task, ws, ws / ".agentic", [], forced_mode="standard")
    return ws


def gate_integrity(ws: Path) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    completed = subprocess.run(
        [sys.executable, "-B", str(ws / ".agentic" / "pre_submit_gate.py"),
         "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
         "--evidence", str(ws / ".agentic" / "evidence.json"),
         "--workspace", str(ws), "--no-reexecute"],
        cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return [f"gate produced no JSON: {completed.stderr[-300:]}"]
    return [row["reason"] for row in result["failures"] if row["id"] == "check-suite-integrity"]


def admission_result() -> dict:
    return {
        "checks": [{"id": "value-is-two", "kind": "acceptance", "script": "checks/test_value.py",
                    "requirement_ref": "REQ-1", "expectation": "red-before-green-after"}],
        "files": {"checks/test_value.py": "import mod\nassert mod.value() == 2\n"},
    }


DETECTED = {"test": {"command": ["python3", "-m", "unittest"], "runner": "unittest"}}


def admit(ws: Path) -> None:
    """What `awbp admit` does once a check is admitted: merge, materialize, dump."""
    suite_path = ws / ".agentic" / "check-suite.json"
    result = admission_result()
    merged = check_authoring.merge(load(suite_path), result, DETECTED)
    check_authoring.materialize(result, ws)
    dump(suite_path, merged)


def ingest(ws: Path, root: Path) -> int:
    findings = root / "findings.json"
    dump(findings, {"findings": [{"id": "F1", "claim": "an edge case is unhandled"}]})
    return subprocess.run(
        [sys.executable, "-B", str(ws / ".agentic" / "verification_loop.py"), "ingest-findings",
         "--suite", str(ws / ".agentic" / "check-suite.json"), "--findings", str(findings)],
        cwd=ws, capture_output=True, text=True).returncode


def rehash(suite: dict) -> dict:
    suite["harness_freeze_sha256"] = harness_checks.harness_freeze_sha256(suite)
    return suite


def forge(suite: dict) -> dict:
    """Also point the last re-freeze record at the new digest, as a tamperer would."""
    if suite.get("refreezes"):
        suite["refreezes"][-1]["to"] = suite["harness_freeze_sha256"]
    return suite


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-refreeze-"))
    try:
        ws = workspace(root / "fresh")
        check("fresh suite: gate reports no freeze mismatch", gate_integrity(ws) == [], str(gate_integrity(ws)))

        ws = workspace(root / "admit")
        admit(ws)
        problems = gate_integrity(ws)
        check("after awbp admit: gate accepts the harness re-freeze", problems == [], str(problems))

        ws = workspace(root / "ingest")
        code = ingest(ws, root / "ingest")
        check("ingest-findings ran", code == 0, f"exit {code}")
        problems = gate_integrity(ws)
        check("after ingest-findings: gate accepts the harness re-freeze", problems == [], str(problems))

        ws = workspace(root / "both")
        admit(ws)
        ingest(ws, root / "both")
        problems = gate_integrity(ws)
        check("after admit then ingest: gate accepts the chained re-freezes", problems == [], str(problems))

        # --- hand-edits that re-digest the suite must still fail ----------------
        ws = workspace(root / "budget")
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["config"]["max_iterations"] = 99
        dump(suite_path, rehash(suite))
        check("hand-edited budget, re-digested: gate refuses",
              any(MISMATCH in p for p in gate_integrity(ws)))

        ws = workspace(root / "budget-after-admit")
        admit(ws)
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["config"]["max_iterations"] = 99
        dump(suite_path, forge(rehash(suite)))
        check("hand-edited budget after admit, record forged: gate refuses",
              any(MISMATCH in p for p in gate_integrity(ws)))

        ws = workspace(root / "weaken-original")
        admit(ws)
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        for row in suite["checks"]:
            if row["id"] == "public-tests":
                row["command"] = ["python3", "-c", "pass"]
        dump(suite_path, forge(rehash(suite)))
        check("weakened an originally frozen check after admit: gate refuses",
              any(MISMATCH in p for p in gate_integrity(ws)))

        ws = workspace(root / "drop-admitted")
        admit(ws)
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["checks"] = [row for row in suite["checks"] if row["id"] != "value-is-two"]
        dump(suite_path, rehash(suite))
        check("removed an admitted check and re-digested: gate refuses",
              any(MISMATCH in p for p in gate_integrity(ws)))

        ws = workspace(root / "weaken-admitted")
        admit(ws)
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        for row in suite["checks"]:
            if row["id"] == "value-is-two":
                row["command"] = ["python3", "-c", "pass"]
        dump(suite_path, rehash(suite))
        check("rewrote an admitted check and re-digested: gate refuses",
              any(MISMATCH in p for p in gate_integrity(ws)))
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
