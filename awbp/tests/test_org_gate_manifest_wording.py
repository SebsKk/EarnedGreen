#!/usr/bin/env python3
"""A PASSing gate says how it accepted a requirement that earned green does not count.

Found by both stranger runs (Windows and WSL, 2026-09-28): a requirement proven by a verified
evidence row (the gate re-ran its test command) passed the gate, while the same result's
coverage_manifest.rendered still listed it under "NOT MECHANICALLY COVERED" and closed with
"EARNED GREEN on: (nothing ...)", with no word on why the gate accepted it. Both read that as
the report contradicting its own verdict. The split is deliberate (earned green counts only
checks admitted into the frozen suite; an evidence row is a proof for the gate, not an
admitted check), so the numbers stay as they are and the text now says it: each such row
names how the gate accepted it, and one line says what earned green counts.

    python -B tests/test_org_gate_manifest_wording.py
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
import coverage_manifest  # noqa: E402

PASS, FAIL = [], []
TASK = "Add a multiply(a, b) function to calc.py that returns the product of a and b."


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def unit() -> None:
    manifest = coverage_manifest.build([{"id": "R1", "statement": "multiply returns the product"},
                                        {"id": "R2", "statement": "add is unchanged"}], [])
    plain = coverage_manifest.render(manifest)
    check("with no gate proofs the report is unchanged: it opens with the gap",
          plain.startswith("NOT MECHANICALLY COVERED") and "the gate accepts" not in plain, plain[:200])
    manifest["proven_by_gate"] = {"R1": "a verified evidence row whose test command the gate re-ran"}
    text = coverage_manifest.render(manifest)
    lines = text.splitlines()
    check("the report still opens with what is not covered by an admitted check",
          lines[0].startswith("NOT MECHANICALLY COVERED"), lines[0])
    at = next((i for i, line in enumerate(lines) if line.strip().startswith("R1")), -1)
    check("the row of a requirement the gate accepted says how, right under it",
          at >= 0 and "the gate accepts it" in lines[at + 1] and "re-ran" in lines[at + 1], text)
    r2 = next((i for i, line in enumerate(lines) if line.strip().startswith("R2")), -1)
    check("a requirement with no gate proof carries no such line",
          r2 >= 0 and "the gate accepts" not in (lines[r2 + 1] if r2 + 1 < len(lines) else ""), text)
    earned = text[text.find("EARNED GREEN on:"):]
    check("EARNED GREEN says what it counts, so '(nothing ...)' does not read as the gate's verdict",
          "admitted" in earned and "evidence row" in earned, earned)


def end_to_end() -> None:
    """The real gate on a real lean pack: PASS on an evidence row, and the rendered text says so."""
    root = Path(tempfile.mkdtemp(prefix="awbp-manifest-wording-"))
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
        subprocess.run(awbp + ["init"], cwd=ws, env=env, capture_output=True, timeout=300)
        subprocess.run(awbp + ["task", TASK, "--force-mode", "standard", "--state-lives-in", "none"],
                       cwd=ws, env=env, capture_output=True, timeout=300)
        ledger = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8"))
        rids = [row["id"] for row in ledger["requirements"]]
        with (ws / "calc.py").open("a", encoding="utf-8") as handle:
            handle.write("\n\ndef multiply(a, b):\n    return a * b\n")
        evidence_path = ws / ".agentic" / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        command = f'"{sys.executable}" -c "from calc import multiply; assert multiply(2, 3) == 6"'
        evidence["requirements"] = [{"requirement_id": rid, "status": "verified",
                                     "evidence": [{"kind": "test", "command": command, "exit_code": 0}]}
                                    for rid in rids]
        evidence_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        gate = ([shutil.which("powershell") or "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 str(ws / ".agentic" / "run-pre-submit.ps1")] if os.name == "nt"
                else ["bash", str(ws / ".agentic" / "run-pre-submit.sh")])
        subprocess.run(gate, cwd=ws, env=env, capture_output=True, timeout=600)
        result = json.loads((ws / ".agentic" / "pre-submit-result.json").read_text(encoding="utf-8"))
        proof = result.get("requirement_proof") or {}
        check("end to end: the gate PASSes on verified evidence rows",
              result.get("verdict") == "PASS" and set(proof.get("by_evidence_row") or []) == set(rids),
              json.dumps({"verdict": result.get("verdict"), "failures": result.get("failures"),
                          "proof": proof})[:600])
        manifest = result.get("coverage_manifest") or {}
        rendered = manifest.get("rendered", "")
        check("end to end: the manifest records how the gate accepted each requirement",
              set((manifest.get("proven_by_gate") or {})) == set(rids), json.dumps(manifest)[:500])
        check("end to end: the rendered text says the gate accepted it and what earned green counts",
              all(rid in rendered for rid in rids) and "the gate accepts it" in rendered
              and "admitted" in rendered[rendered.find("EARNED GREEN on:"):], rendered)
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
