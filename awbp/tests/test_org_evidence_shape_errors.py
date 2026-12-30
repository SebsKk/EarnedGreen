#!/usr/bin/env python3
"""A hand-written .agentic/evidence.json with a mistake in it gets a message, not a traceback.

Found 2026-09-28, checking the Linux stranger's worry that hand-authored evidence rows could go
wrong silently: the four likely mistakes (a trailing comma, a requirement's "evidence" written
as a string, consumer_inspections written as bare paths, the whole file a list) each made
`awbp check` and the pre-submit gate die with a Python traceback, and the gate wrote no
pre-submit-result.json. It failed closed, but an agent had nothing to act on. Now one shape
check (harness_checks.evidence_shape_problems) names what is wrong and the right shape; the
gate FAILs with the failure id evidence-json and writes its result, and check turns RED on the
symbol sweep with the same message.

    python -B tests/test_org_evidence_shape_errors.py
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
import harness_checks  # noqa: E402
import pre_submit_gate  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def unit() -> None:
    shape = getattr(harness_checks, "evidence_shape_problems", None)
    check("harness_checks has one evidence shape check", callable(shape))
    if not callable(shape):
        return
    check("a well-formed file has no problem",
          shape({"capabilities": ["harness-evidence"], "consumer_inspections": [{"path": "a.py", "note": "ok"}],
                 "requirements": [{"requirement_id": "R1", "status": "verified",
                                   "evidence": [{"kind": "test", "command": "x", "exit_code": 0}]}],
                 "completion_claim": {}, "verification_runs": []}) == [])
    cases = {
        "a list at the top": ([{"x": 1}], "one JSON object"),
        "bare paths in consumer_inspections": ({"consumer_inspections": ["tests/test_calc.py"]},
                                               'consumer_inspections[0]'),
        "evidence as a string": ({"requirements": [{"requirement_id": "R1", "status": "verified",
                                                    "evidence": "python -c pass"}]}, "requirements[0].evidence"),
        "a string evidence item": ({"requirements": [{"requirement_id": "R1", "status": "verified",
                                                      "evidence": ["python -c pass"]}]}, "requirements[0].evidence[0]"),
        "a requirement row that is a string": ({"requirements": ["R1 verified"]}, "requirements[0]"),
        "capabilities as a string": ({"capabilities": "harness-evidence"}, "capabilities"),
        "completion_claim as a list": ({"completion_claim": []}, "completion_claim"),
    }
    for label, (evidence, where) in cases.items():
        problems = shape(evidence)
        check(f"{label}: named, with where it is", bool(problems) and any(where in p for p in problems), str(problems))
    inspections = shape({"consumer_inspections": ["tests/test_calc.py"]})
    check("the consumer_inspections message shows the right shape",
          any('"path"' in p and '"note"' in p for p in inspections), str(inspections))
    try:
        result = pre_submit_gate.validate({"requirements": []}, [{"x": 1}], Path(tempfile.gettempdir()))
    except (AttributeError, TypeError) as error:
        result = {"raised": repr(error)}
    check("validate on a malformed file FAILs with evidence-json instead of raising",
          result.get("verdict") == "FAIL" and any(f.get("id") == "evidence-json" for f in result.get("failures", [])),
          json.dumps(result)[:300])


def end_to_end() -> None:
    root = Path(tempfile.mkdtemp(prefix="awbp-evidence-shape-"))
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
        env["NO_COLOR"] = "1"
        awbp = [sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws)]

        def run(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(awbp + list(args), cwd=ws, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=300)

        run("init")
        run("task", "Rename add to plus in calc.py", "--force-mode", "standard", "--state-lives-in", "none")
        (ws / "calc.py").write_text("def plus(a, b):\n    return a + b\n", encoding="utf-8")
        evidence_path = ws / ".agentic" / "evidence.json"
        good = json.loads(evidence_path.read_text(encoding="utf-8"))
        rid = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8"))["requirements"][0]["id"]
        gate = ([shutil.which("powershell") or "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 str(ws / ".agentic" / "run-pre-submit.ps1")] if os.name == "nt"
                else ["bash", str(ws / ".agentic" / "run-pre-submit.sh")])
        cases = {
            "trailing comma": (json.dumps(good)[:-1] + ", }", "not valid JSON"),
            "evidence as a string": (json.dumps({**good, "requirements": [
                {"requirement_id": rid, "status": "verified", "evidence": "python -c pass"}]}), "requirements[0].evidence"),
            "bare paths in consumer_inspections": (json.dumps({**good, "consumer_inspections": ["tests/test_calc.py"]}),
                                                   "consumer_inspections[0]"),
            "a list at the top": (json.dumps([good]), "one JSON object"),
        }
        result_path = ws / ".agentic" / "pre-submit-result.json"
        for label, (text, words) in cases.items():
            evidence_path.write_text(text, encoding="utf-8")
            done = run("check")
            out = done.stdout + done.stderr
            check(f"check, {label}: RED (exit 1) with no traceback, naming what is wrong",
                  done.returncode == 1 and "Traceback" not in out and "evidence.json" in out and words in out,
                  f"exit {done.returncode}: {out[-500:]}")
            if result_path.exists():
                result_path.unlink()
            gated = subprocess.run(gate, cwd=ws, env=env, capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=600)
            gout = gated.stdout + gated.stderr
            result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {}
            failure = next((f for f in result.get("failures", []) if f.get("id") == "evidence-json"), {})
            check(f"gate, {label}: FAIL written to pre-submit-result.json, no traceback, the reason names it",
                  gated.returncode != 0 and "Traceback" not in gout and result.get("verdict") == "FAIL"
                  and words in failure.get("reason", ""), f"exit {gated.returncode}: {gout[-500:]}")
        evidence_path.write_text(json.dumps(good), encoding="utf-8")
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
