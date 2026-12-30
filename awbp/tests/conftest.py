"""pytest adapter: each awbp/tests/test_*.py is ONE pytest item that runs the file as a
script, exactly as run_all.py does (this interpreter, -B, a fresh sandbox for HOME/
USERPROFILE, TEMP/TMP and AWBP_ANCHOR_DIR, the same verdict rules).

Why: the suites are scripts with a home-grown check() that records failures and a main()
that prints "N passed, M failed". Collected as modules, their test_* functions never
assert, so pytest passed a failing suite, and functions taking tmp/repo parameters errored
as missing fixtures. Now `python -B -m pytest awbp/tests` agrees with
`python -B awbp/tests/run_all.py` suite by suite: PASS -> passed, SKIP -> skipped,
anything else (FAIL, CRASH, NO-SUMMARY, TIMEOUT) -> failed. run_all.py's two extra rows
(knowledge check, tracked files) are run by run_all.py only.

Timeout per suite: $EG_RUN_ALL_TIMEOUT seconds (default 900).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import run_all  # noqa: E402


class SuiteNotPassing(Exception):
    def __init__(self, row: dict):
        super().__init__(row["status"])
        self.row = row


def pytest_pycollect_makemodule(module_path, parent):
    """Replace pytest's module import with one script item for every suite in this folder."""
    path = Path(module_path)
    if path.parent == _HERE and path.name.startswith("test_") and path.suffix == ".py":
        return SuiteScript.from_parent(parent, path=path)
    return None


class SuiteScript(pytest.File):
    def collect(self):
        yield SuiteItem.from_parent(self, name=self.path.name)


class SuiteItem(pytest.Item):
    def runtest(self):
        row = run_all.run_suite(self.path, timeout=run_all.timeout_from_env())
        self.user_properties.append(("run_all_status", row["status"]))
        if row["status"] == "SKIP":
            pytest.skip(f"{self.path.name}: {row['reason']}")
        if row["status"] != "PASS":
            raise SuiteNotPassing(row)

    def repr_failure(self, excinfo, style=None):
        if isinstance(excinfo.value, SuiteNotPassing):
            return run_all.describe(excinfo.value.row)
        return super().repr_failure(excinfo, style=style)

    def reportinfo(self):
        return self.path, None, f"{self.path.name} (run as a script, judged like run_all.py)"
