#!/usr/bin/env python3
"""pre_submit_gate._test_command never runs a Python test file as a plain script that tests nothing.

A test file with no `__main__` block run as `python3 <file>` runs zero tests and exits 0, so the gate's new-tests-red
check and red_on_base read it as green on the old code. Found by the card writer for rule-bug-fix-carries-red-on-
parent-test (2026-10-04): a unittest file without unittest.main() in a repository with no detected runner. The file
now runs under unittest when it imports unittest (or the runner is unittest) and under pytest otherwise.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import pre_submit_gate as G  # noqa: E402

PASS, FAIL = [], []


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


class FakeDetect:
    """check_command as project_detect gives it for a repository with no detected runner."""

    @staticmethod
    def check_command(project, rel):
        return ["python3", rel]


def main():
    root = Path(tempfile.mkdtemp(prefix="testcmd-"))
    try:
        cases = {
            "test_ut.py": ("import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
                           ["python3", "-m", "unittest", "test_ut.py"]),
            "test_from.py": ("from unittest import TestCase\n\nclass T(TestCase):\n    def test_a(self):\n        pass\n",
                             ["python3", "-m", "unittest", "test_from.py"]),
            "test_py.py": ("def test_a():\n    assert 1 == 1\n",
                           ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_py.py"]),
            "test_multi.py": ("import sys, pathlib, unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n",
                              ["python3", "-m", "unittest", "test_multi.py"]),
            "test_main.py": ("import unittest\nif __name__ == '__main__':\n    unittest.main()\n", ["python3", "test_main.py"]),
        }
        for name, (text, want) in cases.items():
            (root / name).write_text(text, encoding="utf-8")
            got = G._test_command(FakeDetect, {}, name, root)
            expect(got == want, f"{name}: {got} == {want}")
        got = G._test_command(FakeDetect, {"test": {"runner": "unittest"}}, "test_py.py", root)
        expect(got[:3] == ["python3", "-m", "pytest"],
               f"a plain pytest file runs under pytest even when the repo was detected as unittest ({got})")
        got = G._test_command(FakeDetect, {"test": {"runner": "unittest"}}, "test_ut.py", root)
        expect(got[:3] == ["python3", "-m", "unittest"], f"a unittest file stays unittest ({got})")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for f in FAIL:
        print(f"FAIL {f}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
