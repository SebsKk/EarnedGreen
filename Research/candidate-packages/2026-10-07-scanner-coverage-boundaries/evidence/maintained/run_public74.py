"""Run the 47 public test methods (46 boundary cases and 28 parser structure subtests, 74 cases) on a repository copy.

    python -B -X utf8 run_public74.py --root <copy with the 0.7.7 payload installed> --output <fresh file outside it>

Portable successor of evidence/digest05-original-bindings/run_digest_public74_03.py, which pinned one machine's
interpreter. It records the sha256 of the scanner, the pattern file and the three test inputs it ran, every
method and subtest result, and the counts. Invented data only; it never loads sealed sets.
"""
import argparse, hashlib, io, json, runpy, sys, unittest
from pathlib import Path

INPUTS = ("awbp/secret_scan.py", "awbp/secret-patterns.json", "awbp/tests/test_secret_scan_boundaries.py",
          "awbp/tests/test_secret_scan_parser_structures.py", "awbp/tests/secret_scan_parser_structures.json")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    root = a.root.resolve()
    if a.output.exists():
        raise SystemExit("the output file must not exist yet")
    sha = {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in INPUTS}
    events = []

    class Recorder(unittest.TextTestResult):
        def addSuccess(self, test):
            events.append({"id": test.id(), "status": "PASS"}); super().addSuccess(test)

        def addSubTest(self, test, subtest, err):
            events.append({"id": test.id(), "case": subtest.params.get("case"), "subtest": True,
                           "status": "PASS" if err is None else "FAIL"})
            super().addSubTest(test, subtest, err)

        def addFailure(self, test, err):
            events.append({"id": test.id(), "status": "FAIL", "error_type": err[0].__name__}); super().addFailure(test, err)

        def addError(self, test, err):
            events.append({"id": test.id(), "status": "ERROR", "error_type": err[0].__name__}); super().addError(test, err)

    sys.path.insert(0, str(root / "awbp"))
    sys.path.insert(0, str(root / "awbp" / "tests"))
    boundary = runpy.run_path(str(root / "awbp/tests/test_secret_scan_boundaries.py"), run_name="eg_public46")
    structural = runpy.run_path(str(root / "awbp/tests/test_secret_scan_parser_structures.py"), run_name="eg_public28")
    frozen = json.loads((root / "awbp/tests/secret_scan_parser_structures.json").read_text(encoding="utf-8-sig"))
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(boundary["BoundaryTests"]),
                                unittest.defaultTestLoader.loadTestsFromTestCase(structural["ParserStructureTests"])])
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=Recorder).run(suite)
    subtests = [e for e in events if e.get("subtest")]
    boundary_cases = len(boundary["CASES"])
    structural_cases = len(frozen["cases"])
    failed = len(result.failures) + len(result.errors) + sum(1 for e in subtests if e["status"] != "PASS")
    report = {
        "inputs_sha256": sha,
        "methods_run": result.testsRun, "boundary_cases": boundary_cases, "structural_subtests": len(subtests),
        "structural_cases_in_fixture": structural_cases,
        "cases": boundary_cases + len(subtests),
        "passed": boundary_cases + sum(1 for e in subtests if e["status"] == "PASS") if result.wasSuccessful() else 0,
        "failed": failed,
        "skipped": len(result.skipped),
        "complete": result.testsRun == 47 and boundary_cases == 46 and len(subtests) == structural_cases == 28,
        "events": events,
    }
    a.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{report['passed']} passed, {report['failed']} failed ({result.testsRun} methods, {report['cases']} cases)")
    return 0 if report["complete"] and not failed and not result.skipped else 1


if __name__ == "__main__":
    sys.exit(main())
