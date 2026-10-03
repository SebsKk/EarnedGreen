#!/usr/bin/env python3
"""admit keeps a red-before check only when it fails by an assertion on the old code.

unittest prints "FAILED (errors=1)" when a test method raises (an ImportError inside the test body, for one). The
word FAILED made classify_failure read that as an assertion, so a check that was red only because the new symbol did
not exist yet was admitted, and it would go green as soon as the symbol merely existed. Found by the keep review's
re-audit (2026-10-03). The runner's own summary now decides first: errors and no failures is an error.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check_admission as C  # noqa: E402

PASS, FAIL, SKIPPED = [], [], []


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def test_classify():
    expect(C.classify_failure("ERROR: test_x\nImportError: cannot import name 'subtract'\nRan 1 test\n\nFAILED (errors=1)")
           == "error", "A1 unittest errors only is an error")
    expect(C.classify_failure("FAIL: test_x\nAssertionError: 1 != 2\nRan 1 test\n\nFAILED (failures=1)") == "assertion",
           "A2 unittest failures is an assertion")
    expect(C.classify_failure("FAILED (failures=1, errors=1)") == "assertion", "A3 a failure among errors is an assertion")
    expect(C.classify_failure("E   ImportError: x\n===== 1 error in 0.1s =====") == "error", "A4 pytest errors only is an error")
    expect(C.classify_failure("E   assert 1 == 2\nFAILED t.py::test_x\n===== 1 failed in 0.1s =====") == "assertion",
           "A5 pytest failed is an assertion")
    expect(not C.errors_only("no summary at all"), "A6 no runner summary is not errors only")
    # Real pytest -q output (pytest 9.1, recorded 2026-10-03): an error raised inside a test body is counted as
    # "1 failed", so only the "path:line: Type" line tells it apart from an assertion.
    q_import = ("    def test_imp():\n>       from calc import subtract\nE       ImportError: cannot import name 'subtract' "
                "from 'calc' (calc.py)\n\ntest_imp.py:2: ImportError\n=========================== short test summary "
                "info ===========================\nFAILED test_imp.py::test_imp - ImportError: cannot import name 'subtract' "
                "fro...\n1 failed in 0.17s\n")
    q_attr = (">       assert calc.subtract(3,1)==2\nE       AttributeError: module 'calc' has no attribute 'subtract'\n\n"
              "test_attr.py:3: AttributeError\nFAILED test_attr.py::test_attr - AttributeError: module 'calc' has no "
              "attribu...\n1 failed in 0.16s\n")
    q_assert = (">       assert add(3,1)==5\nE       assert 4 == 5\nE        +  where 4 = add(3, 1)\n\ntest_as.py:3: "
                "AssertionError\nFAILED test_as.py::test_as - assert 4 == 5\n1 failed in 0.16s\n")
    expect(C.classify_failure(q_import) == "error", "P1 pytest -q: an ImportError in the test body is an error")
    expect(C.classify_failure(q_attr) == "error", "P2 pytest -q: a missing attribute inside an assert is an error")
    expect(C.classify_failure(q_assert) == "assertion", "P3 pytest -q: an assertion failure is an assertion")
    expect(C.classify_failure(q_import + q_assert) == "assertion", "P4 an assertion among errors is an assertion")
    expect(C.errors_only("ERROR test_x.py - ImportError: x\n1 error in 0.10s\n"), "P5 pytest -q collection error count")
    expect(C.raised_types(q_import) == ["ImportError", "ImportError"], "P6 the type is read from summary and location")
    # --tb=no (and short, line, native) print no "path:line: Type" line; the summary line still names the type.
    tb_no = ("FF                                                                       [100%]\n=========================== "
             "short test summary info ===========================\nFAILED test_imp.py::test_imp - ImportError: cannot "
             "import name 'subtract' fro...\nFAILED test_r.py::test_r - Failed: DID NOT RAISE ValueError\n2 failed in 0.02s\n")
    expect(C.classify_failure(tb_no.replace("FAILED test_r.py::test_r - Failed: DID NOT RAISE ValueError\n", ""))
           == "error", "P7 --tb=no: an ImportError named only in the summary is an error")
    expect(C.classify_failure("FAILED test_r.py::test_r - Failed: DID NOT RAISE ValueError\n1 failed in 0.02s\n")
           == "assertion", "P8 pytest.raises that did not raise (type Failed) is an assertion")
    node_type = ("not ok 1 - assert FAILED name\n  ---\n  failureType: 'testCodeFailure'\n  error: \"Cannot read "
                 "properties of null (reading 'x')\"\n  code: 'ERR_TEST_FAILURE'\n  name: 'TypeError'\n  ...\n")
    node_assert = ("not ok 1 - real\n  ---\n  failureType: 'testCodeFailure'\n  error: |-\n    Expected values to be "
                   "strictly equal:\n  code: 'ERR_ASSERTION'\n  name: 'AssertionError'\n  ...\n")
    expect(C.classify_failure(node_type) == "error", "P9 node: a TypeError is an error even if the test name says assert")
    expect(C.classify_failure(node_assert) == "assertion", "P10 node: an assertion is an assertion")
    spaced = ("=========================== short test summary info ===========================\nFAILED "
              "test_s.py::test_s[three minus one] - ImportError: cannot import name 'subtract'\n1 failed in 0.02s\n")
    expect(C.classify_failure(spaced) == "error", "P11 a parametrize id with spaces still names the type")
    doc_err = ("FAIL: f (dt)\nDoctest: dt.f\nAssertionError: Failed doctest test for dt.f\nFailed example:\n    from calc "
               "import subtract\nException raised:\n    Traceback (most recent call last):\n    ImportError: cannot import "
               "name 'subtract'\n\nRan 1 test\n\nFAILED (failures=1)\n")
    doc_got = ("FAIL: g (dt)\nDoctest: dt.g\nAssertionError: Failed doctest test for dt.g\nFailed example:\n    1 + 1\n"
               "Expected:\n    3\nGot:\n    2\n\nRan 1 test\n\nFAILED (failures=1)\n")
    expect(C.classify_failure(doc_err) == "error", "P12 a doctest example that raised is an error")
    expect(C.classify_failure(doc_got) == "assertion", "P13 a doctest wrong answer is an assertion")


def _baseline(test_body: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix="admit-err-"))
    (root / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (root / "test_new.py").write_text("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_subtract(self):\n"
                                      + test_body + "\n\nif __name__ == '__main__':\n    unittest.main()\n", encoding="utf-8")
    return root


def _admit(root: Path) -> dict:
    check = {"id": "subtract", "kind": "acceptance", "expectation": C.RED_BEFORE, "requirement_ref": "R1",
             "command": [sys.executable, "-B", "-m", "unittest", "test_new"]}
    return C.admit([check], root)["checks"][0]


def test_admit_end_to_end():
    root = _baseline("        from calc import subtract\n        self.assertEqual(subtract(3, 1), 2)")
    try:
        row = _admit(root)
        expect(row["verdict"] == "suspicious-red" and row["baseline_failure_kind"] == "error",
               f"E1 an ImportError inside the test body is not admitted ({row['verdict']}, {row['baseline_failure_kind']})")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root = _baseline("        from calc import add\n        self.assertEqual(add(3, 1), 5)")
    try:
        row = _admit(root)
        expect(row["verdict"] == "admitted", f"E2 an assertion red is admitted ({row['verdict']})")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_admit_pytest_live():
    """The same two baselines through admit with a pytest check, when pytest runs under this interpreter."""
    try:
        import pytest  # noqa: F401
    except Exception:
        SKIPPED.append("pytest is not importable here, so the live pytest admit cases did not run (P1 to P10 still "
                       "cover recorded output)")
        return
    for body, want, label in (("    from calc import subtract\n    assert subtract(3, 1) == 2", "suspicious-red",
                               "L1 pytest live: an ImportError in the body is not admitted"),
                              ("    from calc import add\n    assert add(3, 1) == 5", "admitted",
                               "L2 pytest live: an assertion red is admitted")):
        root = Path(tempfile.mkdtemp(prefix="admit-pyt-"))
        try:
            (root / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            (root / "test_new.py").write_text("def test_subtract():\n" + body + "\n", encoding="utf-8")
            check = {"id": "subtract", "kind": "acceptance", "expectation": C.RED_BEFORE, "requirement_ref": "R1",
                     "command": [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_new.py"]}
            row = C.admit([check], root)["checks"][0]
            expect(row["verdict"] == want, f"{label} ({row['verdict']}, {row['baseline_failure_kind']})")
        finally:
            shutil.rmtree(root, ignore_errors=True)


def main():
    for t in (test_classify, test_admit_end_to_end, test_admit_pytest_live):
        try:
            t()
        except Exception as exc:
            FAIL.append(f"{t.__name__} crashed: {type(exc).__name__}: {exc}")
    for f in FAIL:
        print(f"FAIL {f}")
    for s in SKIPPED:
        print(f"SKIP: {s}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
