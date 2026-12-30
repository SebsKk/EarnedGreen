#!/usr/bin/env python3
"""A test the agent adds is a check addition, not code the checks must need.

Org-readiness O3 item 1 (audit-agent-access.json, finding "awbp/necessity_probe.py
+ cmd_probe NOT EARNED text"): following the probe's own advice, "add a check",
by adding a repository test made the new test hunk itself UNCOVERED (reverting a
test breaks no check), so the probe reported NOT EARNED forever. Reproduced here
on a real task pack: src hunk necessary via public-tests, tests/test_discount.py
uncovered.

Now a hunk in test material (a test-file name, a tests/test/spec/__tests__
folder, or the test folder awbp init detected) is a check addition: listed in
the report, never probed, never counted as substantive. Product code hunks are
judged exactly as before.

    python -B awbp/tests/test_org_harness_probe_test_hunks.py
"""
from __future__ import annotations

import json
import os
import shutil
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
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:400] if detail != '' else ''}")


PRICING = "def name():\n    return 'p'\n"
BASE_TEST = ("import sys, pathlib, unittest\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
             "import pricing\n\n\nclass Base(unittest.TestCase):\n    def test_name(self):\n"
             "        self.assertEqual(pricing.name(), 'p')\n")
DISCOUNT_TEST = ("import sys, pathlib, unittest\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
                 "import pricing\n\n\nclass Discount(unittest.TestCase):\n    def test_discount(self):\n"
                 "        self.assertEqual(pricing.discount(100), 90)\n")


def pack(root: Path, name: str) -> Path:
    ws = root / name
    (ws / "tests").mkdir(parents=True)
    (ws / "pricing.py").write_text(PRICING, encoding="utf-8")
    (ws / "tests" / "test_base.py").write_text(BASE_TEST, encoding="utf-8")
    task = ws / ".agentic" / "task.md"
    task.parent.mkdir(parents=True)
    task.write_text("Add discount(x) to pricing.py returning 90 percent of x.", encoding="utf-8")
    prepare_context.prepare(task, ws, ws / ".agentic", [], forced_mode="standard")
    return ws


def run_probe(ws: Path) -> dict:
    suite = json.loads((ws / ".agentic" / "check-suite.json").read_text(encoding="utf-8"))
    return necessity_probe.probe(suite, ws / ".agentic" / "baseline-workspace", ws)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-org-probe-"))
    # The probe's printed remedies follow awbp's convention: --workspace only when the workspace is not the current
    # folder (card round 6, 2026-09-29: they always carried it).
    here_dir, elsewhere = root / "here", root / "elsewhere"
    here_dir.mkdir(); elsewhere.mkdir()
    cwd = os.getcwd()
    try:
        os.chdir(here_dir)
        check("probe remedies: no --workspace when run inside the workspace",
              "--workspace" not in necessity_probe._awbp(here_dir, "probe"), necessity_probe._awbp(here_dir, "probe"))
        check("probe remedies: --workspace when the workspace is elsewhere",
              "--workspace" in necessity_probe._awbp(elsewhere, "probe"))
    finally:
        os.chdir(cwd)
    try:
        # A. The audit's loop: code, plus the repo test that covers it, added to the
        # existing test file. Reverting that test hunk leaves a file that still
        # parses and a suite that still passes, so it used to be UNCOVERED.
        ws = pack(root, "code-and-test")
        (ws / "pricing.py").write_text(PRICING + "\n\ndef discount(x):\n    return x * 9 // 10\n", encoding="utf-8")
        (ws / "tests" / "test_base.py").write_text(
            BASE_TEST + "\n    def test_discount(self):\n        self.assertEqual(pricing.discount(100), 90)\n",
            encoding="utf-8")
        report = run_probe(ws)
        verdicts = {row["hunk_id"]: row["verdict"] for row in report.get("hunks", [])}
        check("A: the change with its own repo test is EARNED", report.get("earned") is True,
              {"verdicts": verdicts, "summary": report.get("summary")})
        check("A: the test hunk is a check addition, not probed",
              any(h.startswith("tests/test_base.py") for h in report.get("check_addition_hunks") or [])
              and not any(h.startswith("tests/") for h in verdicts), report.get("check_addition_hunks"))
        check("A: only the product-code hunk is substantive", report.get("hunks_substantive") == 1,
              report.get("hunks_substantive"))
        check("A: the product-code hunk is still judged, and necessary",
              [v for h, v in verdicts.items() if h.startswith("pricing.py")] == ["necessary"], verdicts)
        check("A: the report says what a check addition is",
              "CHECK ADDITIONS" in str(report.get("check_addition_note")), report.get("check_addition_note"))
        check("A: the report states the verdict in words", str(report.get("summary", "")).startswith("EARNED"),
              report.get("summary"))

        # A2. The same with the test in a new file.
        ws = pack(root, "code-and-new-test-file")
        (ws / "pricing.py").write_text(PRICING + "\n\ndef discount(x):\n    return x * 9 // 10\n", encoding="utf-8")
        (ws / "tests" / "test_discount.py").write_text(DISCOUNT_TEST, encoding="utf-8")
        report = run_probe(ws)
        verdicts = {row["hunk_id"]: row["verdict"] for row in report.get("hunks", [])}
        check("A2: a new test file is a check addition too, and the change is EARNED",
              report.get("earned") is True and report.get("hunks_substantive") == 1
              and all(h.startswith("tests/test_discount.py") for h in report.get("check_addition_hunks") or ["x"]),
              {"verdicts": verdicts, "additions": report.get("check_addition_hunks")})

        # B. Product code no check needs is still NOT EARNED, and named.
        ws = pack(root, "untested-code")
        (ws / "pricing.py").write_text(PRICING + "\n\ndef discount(x):\n    return x * 9 // 10\n"
                                       "\n\ndef surcharge(x):\n    return x + 5\n", encoding="utf-8")
        (ws / "tests" / "test_discount.py").write_text(DISCOUNT_TEST, encoding="utf-8")
        report = run_probe(ws)
        uncovered = [row["hunk_id"] for row in report.get("uncovered_hunks", [])]
        check("B: untested product code stays NOT EARNED", report.get("earned") is False and len(uncovered) == 1,
              {"uncovered": uncovered, "summary": report.get("summary")})
        check("B: the summary names the uncovered hunk and its lines",
              bool(uncovered) and uncovered[0] in str(report.get("summary")) and "lines" in str(report.get("summary")),
              report.get("summary"))
        remedy = str(report.get("remedy"))
        check("B: the remedy says to add a test that fails without the hunk, then probe again",
              "test" in remedy and "probe" in remedy, remedy)
        check("B: the remedy never names the deprecated author (keep review 2026-10-03)",
              " author" not in remedy, remedy)
        check("B: the remedy names admit only as the opt in for a requirement that needs a frozen check",
              "admit" in remedy and "opt in" in remedy and "Only when a requirement needs" in remedy, remedy)

        # C. A change of only tests has nothing a check could need.
        ws = pack(root, "tests-only")
        (ws / "tests" / "test_more.py").write_text(BASE_TEST.replace("class Base", "class More"), encoding="utf-8")
        report = run_probe(ws)
        check("C: a tests-only change is NOTHING TO PROBE, not NOT EARNED",
              report.get("nothing_to_probe") is True and report.get("verdict") == "NOTHING TO PROBE",
              {"verdict": report.get("verdict"), "uncovered": report.get("uncovered_hunks")})
        check("C: and says the change holds only test material", "test material" in str(report.get("reason")),
              report.get("reason"))

        # D. The detected test folder counts even when its name is not a convention.
        ws = pack(root, "detected-dir")
        (ws / "checks_here").mkdir()
        (ws / "checks_here" / "helpers.py").write_text("VALUE = 1\n", encoding="utf-8")
        (ws / ".agentic" / "project.json").write_text(json.dumps({"test_dir": "checks_here"}), encoding="utf-8")
        report = run_probe(ws)
        check("D: a hunk in the test folder awbp init detected is a check addition",
              "checks_here/helpers.py#0" in report.get("check_addition_hunks", []), report.get("check_addition_hunks"))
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
