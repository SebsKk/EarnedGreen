"""Test selection for the eg-required workflow: a pytest plugin that runs only the tests in the selected files.

The workflow copies this file next to pytest (the Python's site-packages) and loads it with PYTEST_ADDOPTS="-p
eg_test_selection", so a repository's own test command needs no edit. EG_TEST_SELECTION_FILE names a file with one
absolute test file path per line (what awbp/test_select.py chose for the change). Collection is unchanged; after
it, every test whose file is not listed is deselected (pytest reports them as deselected). When that leaves no test
in one pytest run, the run passes (exit 0 instead of 5): the selection, not the run, decided nothing applies here.
Without EG_TEST_SELECTION_FILE the plugin does nothing. Standard library and pytest only.
"""
from __future__ import annotations

import os
from pathlib import Path

ENV = "EG_TEST_SELECTION_FILE"
_KEY = "_eg_test_selection"


def _selected() -> set[str] | None:
    name = os.environ.get(ENV, "").strip()
    if not name:
        return None
    try:
        lines = Path(name).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    return {os.path.normcase(os.path.realpath(line.strip())) for line in lines if line.strip()}


def pytest_configure(config):
    setattr(config, _KEY, {"selected": _selected(), "kept": 0, "dropped": 0})


def pytest_collection_modifyitems(session, config, items):
    state = getattr(config, _KEY, None)
    if not state or state["selected"] is None:
        return
    keep, drop = [], []
    for item in items:
        where = os.path.normcase(os.path.realpath(str(getattr(item, "path", None) or item.fspath)))
        (keep if where in state["selected"] else drop).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
    state["kept"], state["dropped"] = len(keep), len(drop)


def pytest_sessionfinish(session, exitstatus):
    state = getattr(session.config, _KEY, None)
    if state and state["selected"] is not None and state["dropped"] and not state["kept"] and int(exitstatus) == 5:
        session.exitstatus = 0


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    state = getattr(config, _KEY, None)
    if state and state["selected"] is not None:
        terminalreporter.write_line(f"eg test selection: {state['kept']} test(s) run from the selected files, "
                                    f"{state['dropped']} deselected")


try:
    import pytest
except ImportError:                      # imported outside pytest (tests of this file): no hook markers needed
    pytest = None
if pytest is not None:
    # trylast: after every other plugin (the known failing plugin reads every collected test first).
    pytest_collection_modifyitems = pytest.hookimpl(trylast=True)(pytest_collection_modifyitems)
