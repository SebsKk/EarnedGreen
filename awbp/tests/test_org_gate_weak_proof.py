#!/usr/bin/env python3
"""The gate says so when a requirement's proof proves little.

Found by the card round 4b re-audit (2026-09-28): the stricter gate (owner decision: a ledger
requirement with no proof fails) accepts two proofs that can prove nothing: a check the agent
APPENDED to the suite that names the requirement (the gate re-runs it, but nothing ever
showed it fails without the change; `awbp admit`'s vacuity gate does that, an appended check
skips it), and a `verified` evidence row whose items have no kind the gate re-runs (only
test and migration are re-executed). The verdict is unchanged (policy is the owner's), but
the gate now names each weak proof in `requirement_proof.weak` and in a warning with the
remedy, so an agent or a reviewer cannot mistake it for a checked one.

    python -B tests/test_org_gate_weak_proof.py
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
import pre_submit_gate  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def unit() -> None:
    ledger = {"requirements": [{"id": "R-APPENDED", "statement": "a"}, {"id": "R-ADMITTED", "statement": "b"},
                               {"id": "R-ROW-REVIEW", "statement": "c"}, {"id": "R-ROW-TEST", "statement": "d"}]}
    suite = {"checks": [
        {"id": "mine", "kind": "acceptance", "requirement_ref": "R-APPENDED", "command": ["x"]},
        {"id": "admitted-1", "kind": "acceptance", "authored_by": "harness", "requirement_ref": "R-ADMITTED",
         "command": ["y"]}],
        "refreezes": [{"added": ["admitted-1"]}]}
    coverage = {"verified": [{"id": "R-APPENDED", "checks": [{"check": "mine", "provenance": "authored"}]},
                             {"id": "R-ADMITTED", "checks": [{"check": "admitted-1", "provenance": "authored"}]}]}
    evidence = {"requirements": [
        {"requirement_id": "R-ROW-REVIEW", "status": "verified", "evidence": [{"kind": "review", "note": "looked"}]},
        {"requirement_id": "R-ROW-TEST", "status": "verified",
         "evidence": [{"kind": "test", "command": "python -c pass", "exit_code": 0}]}]}
    try:
        failures, section = pre_submit_gate._requirement_proof(ledger, evidence, coverage, Path(tempfile.gettempdir()),
                                                               {}, False, True, suite)
    except TypeError as error:
        check("the requirement proof takes the check suite so it can judge who authored a proving check", False,
              repr(error))
        return
    weak = {row["id"]: row for row in (section or {}).get("weak", [])}
    check("no requirement fails (the verdict is unchanged)", not failures, str(failures))
    check("a proof by an appended check is marked weak", "R-APPENDED" in weak, str(weak))
    check("... with the reason (never shown to fail without the change) and the admit remedy",
          "R-APPENDED" in weak and "admit" in weak["R-APPENDED"]["why"], str(weak.get("R-APPENDED")))
    check("a proof by an admitted check is not weak", "R-ADMITTED" not in weak, str(weak))
    check("a verified row with nothing the gate re-runs is marked weak", "R-ROW-REVIEW" in weak, str(weak))
    check("a verified row with a test command is not weak", "R-ROW-TEST" not in weak, str(weak))


def end_to_end() -> None:
    """The real gate on a real lean pack: the weak proof reaches the result as a warning."""
    root = Path(tempfile.mkdtemp(prefix="awbp-weak-proof-"))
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
        awbp = [sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws)]
        subprocess.run(awbp + ["init"], cwd=ws, env=env, capture_output=True, timeout=300)
        subprocess.run(awbp + ["task", "Add a multiply(a, b) function to calc.py that returns the product",
                               "--force-mode", "standard", "--state-lives-in", "none"],
                       cwd=ws, env=env, capture_output=True, timeout=300)
        ledger = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8"))
        rid = ledger["requirements"][0]["id"]
        with (ws / "calc.py").open("a", encoding="utf-8") as handle:
            handle.write("\n\ndef multiply(a, b):\n    return a * b\n")
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = json.loads(suite_path.read_text(encoding="utf-8"))
        suite["checks"].append({"id": "noop", "kind": "acceptance", "requirement_ref": rid,
                                "command": ["python3", "-c", "pass"]})
        suite_path.write_text(json.dumps(suite, indent=2), encoding="utf-8")
        gate = ([shutil.which("powershell") or "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 str(ws / ".agentic" / "run-pre-submit.ps1")] if os.name == "nt"
                else ["bash", str(ws / ".agentic" / "run-pre-submit.sh")])
        subprocess.run(gate, cwd=ws, env=env, capture_output=True, timeout=600)
        result = json.loads((ws / ".agentic" / "pre-submit-result.json").read_text(encoding="utf-8"))
        warnings = [w for w in result.get("warnings", []) if w.get("id") == "requirement-proof-weak"]
        check("end to end: the gate's result warns requirement-proof-weak for a no-op appended check",
              bool(warnings) and rid in json.dumps(warnings), json.dumps(result.get("warnings", []))[:400])
        check("end to end: the requirement still counts as proven (verdict policy unchanged)",
              rid in (result.get("requirement_proof") or {}).get("by_check", []),
              json.dumps(result.get("requirement_proof"))[:300])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    unit()
    end_to_end()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
