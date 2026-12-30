#!/usr/bin/env python3
"""The pre-submit gate says what changed, what the probe made of it, and what is unproven.

Org-readiness O3 item 2 (contract C3 in the org-readiness PLAN; audit-agent-access.json
finding "the completion command ... returned verdict PASS, completion_allowed true,
failures and warnings empty on an EMPTY change, with its only requirement listed
unverified and probe saying NOTHING TO PROBE"):

  * .agentic/pre-submit-result.json carries `change` {empty, substantive_hunks, ...},
    counted as the necessity probe counts it, and an empty change is a named
    warning, never a silent PASS;
  * it carries `necessity` {verdict: EARNED | NOT EARNED | NOTHING TO PROBE |
    missing | stale}; NOT EARNED, missing and stale are warnings that say what to do;
  * Core objective-integrity ("Completion is blocked when an applicable requirement
    is pending"): under harness-generated evidence a requirement no admitted check
    covers and no evidence row proves FAILS the gate, naming the ways to prove it;
  * a pack without a baseline snapshot (lite) reports why the change is unmeasured
    instead of a `change` it cannot know.

Every gate here is the task pack's own copy, run the way run-pre-submit runs it.

    python -B awbp/tests/test_org_harness_gate_change.py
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
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

import necessity_probe  # noqa: E402
import prepare_context  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:500] if detail != '' else ''}")


PRICING = "def name():\n    return 'p'\n"
BASE_TEST = ("import sys, pathlib, unittest\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
             "import pricing\n\n\nclass Base(unittest.TestCase):\n    def test_name(self):\n"
             "        self.assertEqual(pricing.name(), 'p')\n")
# A NEW test file: the pack protects the repository's existing test files
# (baseline.json), so a covering test goes beside them, not into them.
COVERING_TEST = BASE_TEST.replace("class Base", "class Discount").replace(
    "def test_name(self):\n        self.assertEqual(pricing.name(), 'p')",
    "def test_discount(self):\n        self.assertEqual(pricing.discount(100), 90)")
DISCOUNT = "\n\ndef discount(x):\n    return x * 9 // 10\n"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def pack(root: Path, name: str, mode: str = "standard") -> Path:
    ws = root / name
    (ws / "tests").mkdir(parents=True)
    (ws / "pricing.py").write_text(PRICING, encoding="utf-8")
    (ws / "tests" / "test_base.py").write_text(BASE_TEST, encoding="utf-8")
    task = ws / ".agentic" / "task.md"
    task.parent.mkdir(parents=True)
    task.write_text("Add discount(x) to pricing.py returning 90 percent of x.", encoding="utf-8")
    prepare_context.prepare(task, ws, ws / ".agentic", [], forced_mode=mode)
    return ws


def implement(ws: Path, covered: bool = True) -> None:
    (ws / "pricing.py").write_text(PRICING + DISCOUNT, encoding="utf-8")
    if covered:
        (ws / "tests" / "test_discount.py").write_text(COVERING_TEST, encoding="utf-8")


def probe(ws: Path) -> dict:
    report = necessity_probe.probe(load(ws / ".agentic" / "check-suite.json"), ws / ".agentic" / "baseline-workspace", ws)
    dump(ws / ".agentic" / "necessity-report.json", report)
    return report


def gate(ws: Path, reexecute: bool = False) -> dict:
    """The pack's own gate, as run-pre-submit runs it (plus --no-reexecute for speed)."""
    command = [sys.executable, "-B", str(ws / ".agentic" / "pre_submit_gate.py"),
               "--ledger", ".agentic/objective-ledger.json", "--evidence", ".agentic/evidence.json",
               "--workspace", ".", "--baseline", ".agentic/baseline.json"]
    if not reexecute:
        command.append("--no-reexecute")
    completed = subprocess.run(command, cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, timeout=600)
    try:
        return json.loads(completed.stdout)
    except ValueError:
        return {"unparsed": completed.stdout[-400:] + completed.stderr[-400:]}


def ids(rows: list | None) -> list[str]:
    return [row.get("id") for row in rows or []]


def reason(rows: list | None, wanted: str) -> str:
    return " | ".join(row.get("reason", "") for row in rows or [] if row.get("id") == wanted)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-org-gate-"))
    try:
        # G1. Nothing changed: never a silent PASS.
        ws = pack(root, "g1-empty")
        result = gate(ws)
        change = result.get("change") or {}
        check("G1: the result carries change.empty true on an untouched workspace",
              change.get("empty") is True and change.get("substantive_hunks") == 0, change or result)
        check("G1: an empty change is a warning that says nothing was changed",
              "NOTHING WAS CHANGED" in reason(result.get("warnings"), "change-empty"), result.get("warnings"))
        check("G1: and not a silent PASS", not (result.get("verdict") == "PASS" and not result.get("warnings")),
              {"verdict": result.get("verdict"), "warnings": ids(result.get("warnings"))})

        # G2. A covered change, probed: EARNED, counted as the probe counts it.
        ws = pack(root, "g2-earned")
        implement(ws)
        report = probe(ws)
        result = gate(ws, reexecute=True)
        change, necessity = result.get("change") or {}, result.get("necessity") or {}
        check("G2: change.empty false and substantive_hunks equals the probe's count",
              change.get("empty") is False and change.get("substantive_hunks") == report.get("hunks_substantive") == 1,
              {"change": change, "probe": report.get("hunks_substantive")})
        check("G2: the probe's test hunk is counted as a check addition by the gate too",
              change.get("check_addition_hunks") == len(report.get("check_addition_hunks") or []) >= 1, change)
        check("G2: necessity verdict EARNED with no necessity warning",
              necessity.get("verdict") == "EARNED" and "necessity" not in ids(result.get("warnings")),
              {"necessity": necessity, "warnings": result.get("warnings")})

        # G3. Edited after the probe: the report is stale.
        (ws / "pricing.py").write_text(PRICING + DISCOUNT + "\n\ndef extra():\n    return 1\n", encoding="utf-8")
        result = gate(ws)
        check("G3: a report older than the change is stale, and the warning says probe again",
              (result.get("necessity") or {}).get("verdict") == "stale"
              and "stale" in reason(result.get("warnings"), "necessity")
              and "probe" in reason(result.get("warnings"), "necessity"),
              {"necessity": result.get("necessity"), "warnings": result.get("warnings")})

        # G4. Never probed: missing, with the command to run.
        ws = pack(root, "g4-missing")
        implement(ws)
        result = gate(ws)
        check("G4: no report is necessity missing, and the warning names the probe",
              (result.get("necessity") or {}).get("verdict") == "missing"
              and "probe" in reason(result.get("warnings"), "necessity"),
              {"necessity": result.get("necessity"), "warnings": result.get("warnings")})

        # G5. Untested code: NOT EARNED names the hunk.
        ws = pack(root, "g5-not-earned")
        implement(ws, covered=False)
        report = probe(ws)
        uncovered = [row["hunk_id"] for row in report.get("uncovered_hunks") or []]
        result = gate(ws)
        text = reason(result.get("warnings"), "necessity")
        check("G5: NOT EARNED is a warning naming the uncovered hunk",
              (result.get("necessity") or {}).get("verdict") == "NOT EARNED" and bool(uncovered)
              and uncovered[0] in text and "NOT EARNED" in text,
              {"uncovered": uncovered, "warning": text})

        # G6. Core objective-integrity under harness-generated evidence.
        ws = pack(root, "g6-core")
        implement(ws)
        ledger = load(ws / ".agentic" / "objective-ledger.json")
        rid = ledger["requirements"][0]["id"]
        result = gate(ws)
        text = reason(result.get("failures"), rid)
        check("G6: a requirement nothing proves fails the gate, by its id",
              result.get("verdict") == "FAIL" and rid in ids(result.get("failures")), ids(result.get("failures")))
        check("G6: the failure names the ways to prove it",
              "requirement_ref" in text and "--not-applicable" in text and "verified" in text
              and "evidence requirement" in text, text)
        check("G6: requirement_proof lists it as unproven",
              rid in ((result.get("requirement_proof") or {}).get("unproven") or []), result.get("requirement_proof"))
        evidence = load(ws / ".agentic" / "evidence.json")
        dump(ws / ".agentic" / "evidence.json",
             dict(evidence, requirements=[{"requirement_id": rid, "status": "not_applicable", "reason": ""}]))
        result = gate(ws)
        check("G6: not_applicable without a reason still fails",
              "not_applicable without reason" in reason(result.get("failures"), rid), result.get("failures"))
        dump(ws / ".agentic" / "evidence.json",
             dict(evidence, requirements=[{"requirement_id": rid, "status": "not_applicable",
                                           "reason": "the owner dropped it"}]))
        result = gate(ws)
        check("G6: not_applicable with a reason proves it",
              rid not in ids(result.get("failures"))
              and rid in ((result.get("requirement_proof") or {}).get("by_evidence_row") or []),
              {"failures": result.get("failures"), "proof": result.get("requirement_proof")})
        dump(ws / ".agentic" / "evidence.json", evidence)
        suite = load(ws / ".agentic" / "check-suite.json")
        suite["checks"].append({"id": "discount-is-ninety", "kind": "acceptance", "authored_by": "agent",
                                "command": ["python3", "-c", "import pricing; assert pricing.discount(100) == 90"],
                                "requirement_ref": rid})
        dump(ws / ".agentic" / "check-suite.json", suite)
        result = gate(ws, reexecute=True)
        check("G6: a check naming it in requirement_ref proves it, and the gate re-ran that check",
              rid not in ids(result.get("failures"))
              and rid in ((result.get("requirement_proof") or {}).get("by_check") or [])
              and any(row.get("id") == "discount-is-ninety" and row.get("verdict") == "PASS"
                      for row in (result.get("harness_evidence") or {}).get("checks", [])),
              {"failures": result.get("failures"), "proof": result.get("requirement_proof")})
        check("G6: proven, changed and otherwise clean, the gate passes",
              result.get("verdict") == "PASS" and (result.get("change") or {}).get("empty") is False,
              {"verdict": result.get("verdict"), "failures": result.get("failures")})
        suite["checks"][-1]["provenance"] = "reviewed-unverified"
        dump(ws / ".agentic" / "check-suite.json", suite)
        result = gate(ws)
        check("G6: a model's review never proves a requirement", rid in ids(result.get("failures")),
              result.get("requirement_proof"))

        # G7. No baseline snapshot (lite): say so; do not invent a change.
        ws = pack(root, "g7-lite", mode="lite")
        result = gate(ws)
        check("G7: a lite pack has no `change` and says why",
              "change" not in result and "baseline snapshot" in str(result.get("change_unmeasured")),
              {k: result.get(k) for k in ("change", "change_unmeasured")})
        check("G7: and necessity is marked not applicable, without a warning",
              (result.get("necessity") or {}).get("applicable") is False
              and "necessity" not in ids(result.get("warnings")), result.get("necessity"))

        # G8. The gate keeps no python3 rule of its own, so the lite pack must carry
        # harness_checks.py for `python3 ...` evidence to re-run on a host without
        # python3 (Windows). Recorded as Linux evidence usually is.
        evidence = load(ws / ".agentic" / "evidence.json")
        evidence["verification_runs"] = [{"command": ["python3", "-c", "print('ok')"], "exit_code": 0}]
        dump(ws / ".agentic" / "evidence.json", evidence)
        result = gate(ws, reexecute=True)
        runs = [row for row in result.get("failures") or [] if row.get("id") == "verification-runs"]
        check("G8: a lite pack's gate re-runs recorded python3 evidence (harness_checks.py is in every pack)",
              not runs and "gate-tooling" not in ids(result.get("warnings")),
              {"runs": runs, "warnings": result.get("warnings")})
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
