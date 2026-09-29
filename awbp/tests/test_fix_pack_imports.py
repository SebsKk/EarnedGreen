#!/usr/bin/env python3
"""The .agentic task-pack copies must be able to import what they import.

issue-awbp-derived-check-fails-in-pack: prepare_context copied pre_submit_gate,
coverage_manifest, harness_checks and verification_loop into .agentic, but not
the modules those copies import lazily from their own folder. So, inside a real
task pack:
  * a derived check failed closed with "No module named 'diff_oracle'";
  * any calibration.json made the gate FAIL with "No module named 'calibration_gate'";
  * instrument hygiene reported "unavailable" and a dead predicate passed.

Everything here runs the COPIES in .agentic, as `awbp check` and the gate do,
with PYTHONPATH cleared so nothing resolves from awbp/ by accident.

    python -B tests/test_fix_pack_imports.py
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

import prepare_context      # noqa: E402

# awbp task writes a freeze anchor outside the workspace; tests keep it in a private temp folder,
# never the real home (AWBP_ANCHOR_DIR is inherited by every subprocess).
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

PASS, FAIL = [], []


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


def clean_env() -> dict:
    return {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}


def gate(ws: Path) -> dict:
    completed = subprocess.run(
        [sys.executable, "-B", str(ws / ".agentic" / "pre_submit_gate.py"),
         "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
         "--evidence", str(ws / ".agentic" / "evidence.json"),
         "--workspace", str(ws), "--no-reexecute"],
        cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace", env=clean_env())
    return json.loads(completed.stdout)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-pack-"))
    try:
        ws = workspace(root / "a")
        agentic = ws / ".agentic"

        # 1. calibration.json with a clearly separating good/hollow pair.
        dump(agentic / "calibration.json", {"good": 0.95, "hollow": 0.05})
        result = gate(ws)
        reasons = [row["reason"] for row in result["failures"]]
        check("gate with calibration.json: no 'No module named' failure",
              not any("No module named" in r for r in reasons), str(reasons))
        check("gate with calibration.json: calibration was actually evaluated",
              "unavailable" not in (result.get("calibration") or {}), str(result.get("calibration")))
        (agentic / "calibration.json").unlink()

        # 2. instrument hygiene runs in the pack, and a dead predicate is caught.
        suite_path = agentic / "check-suite.json"
        suite = load(suite_path)
        suite["checks"].append({"id": "dead-predicate", "kind": "property", "authored_by": "agent",
                                "command": ["python3", "-c", "pass"],
                                "pattern": r"\bNEVER_PRESENT_TOKEN_XYZ\b",
                                "must_fire_on": "this text contains the word banana"})
        dump(suite_path, suite)
        result = gate(ws)
        hygiene = result.get("instrument_hygiene") or {}
        check("instrument_hygiene is available in the pack",
              "unavailable" not in hygiene, str(hygiene))
        check("a dead predicate in the pack fails the gate",
              any(row["id"] == "instrument-hygiene" for row in result["failures"]),
              str([row["id"] for row in result["failures"]]))
        suite["checks"] = [row for row in suite["checks"] if row["id"] != "dead-predicate"]

        # 3. A derived check runs through the pack's own verification loop.
        pins = root / "pins.json"
        dump(pins, {
            "capture_command": ["{python}", "-c", "import json; print(json.dumps({'i1': ['ok:1']}))"],
            "predicates": [{"id": "p1", "input_id": "i1", "relation": "kinds-superset", "expected": ["ok"]}],
        })
        suite["checks"].append({"id": "derived-ok", "kind": "derived", "authored_by": "agent",
                                "layer": "diff", "pins": str(pins)})
        dump(suite_path, suite)
        subprocess.run([sys.executable, "-B", str(agentic / "verification_loop.py"), "step",
                        "--suite", str(suite_path), "--workspace", str(ws)],
                       cwd=ws, capture_output=True, text=True, env=clean_env())
        report = load(agentic / "loop-report.json")
        row = next((r for r in report["checks"] if r["id"] == "derived-ok"), {})
        check("derived check in the pack: verdict PASS", row.get("verdict") == "PASS", str(row.get("failures")))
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
