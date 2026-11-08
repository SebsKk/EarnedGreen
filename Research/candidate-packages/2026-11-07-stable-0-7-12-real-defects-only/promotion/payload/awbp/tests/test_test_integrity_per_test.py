#!/usr/bin/env python3
"""awbp/test_integrity.py: the per test rules, on real throwaway git repositories.

Which test a skip or expected failure marker covers, moved and renamed tests, a marker on a test the base did not have
(new-test-skipped), emptied tests and delegated assertions (test-emptied), a deleted test whose code is gone too,
accepted findings, the config read at the base, tests lost from a kept file, tests turned off by shape, and a narrowed
suite (suite-narrowed). Every case follows the shape of a real finding from the review of 88 failed runs, with fictional
names. The dodges are here on purpose: this check exists because agents weaken tests.

Sandboxed as test_test_integrity.py is, whose helpers it uses.

    python -B awbp/tests/test_test_integrity_per_test.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_test_integrity as base  # noqa: E402

check, sandbox, make_repo, cli, rules, sh = (base.check, base.sandbox, base.make_repo, base.cli, base.rules, base.sh)
PY_BASE, JS_BASE = base.PY_BASE, base.JS_BASE

ONE = ("from calc import add\n\n\ndef test_one():\n    total = add(1, 1)\n    assert total == 2\n\n\n"
       "def test_two():\n    assert add(2, 2) == 4\n")
BASE = {"calc.py": "def add(a, b):\n    return a + b\n", "tests/test_calc.py": ONE}
CLASSY = ("import pytest\nfrom calc import add\n\n\nclass TestAdd:\n    def test_one(self):\n        assert add(1, 1) == 2\n\n"
          "    def test_two(self):\n        assert add(2, 2) == 4\n\n\ndef test_outside():\n    assert add(0, 0) == 0\n")
SKIP_ONE = ONE.replace("def test_one():", "@pytest.mark.skip(reason='later')\ndef test_one():")


def imported(text: str) -> str:
    return "import pytest\n" + text


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-test-integrity-per-test-"))
    sandbox(root)
    import test_integrity as ti
    groups = (run_marker_scope, run_identity, run_javascript, run_emptied, run_code_gone, run_accepted, run_bar, run_lost,
              run_shapes, run_suite)
    try:
        # Each group has its own repositories; a git start is slow on Windows, so they run side by side.
        with ThreadPoolExecutor(len(groups)) as pool:
            for done in [pool.submit(group, root, ti) for group in groups]:
                done.result()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in base.FAIL:
        print(f"FAIL: {line}")
    print(f"{len(base.PASS)} passed, {len(base.FAIL)} failed")
    return 1 if base.FAIL else 0


def verdict(root: Path, ti, name: str, files_base: dict, files_head: dict) -> dict:
    return ti.check(make_repo(root, name, files_base, files_head), "main")


def run_marker_scope(root: Path, ti) -> None:
    # A1. On one existing test: a decorator, a call in the body, a conditional call (the real xfail shape).
    shapes = {
        "decorator": SKIP_ONE,
        "body call": ONE.replace("    total = add(1, 1)\n", "    pytest.skip('later')\n    total = add(1, 1)\n"),
        "condition": ONE.replace("    total = add(1, 1)\n", "    if WAIT:\n        pytest.skip('later')\n    total = add(1, 1)\n"),
        "importorskip in the body": ONE.replace("    total = add(1, 1)\n", "    pytest.importorskip('meter')\n    total = add(1, 1)\n"),
    }
    for index, (label, text) in enumerate(shapes.items()):
        report = verdict(root, ti, f"a1-{index}", BASE, {"tests/test_calc.py": imported(text)})
        check(f"A1: {label} on an existing test fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "a1x", BASE, {"tests/test_calc.py": imported(ONE.replace(
        "    total = add(1, 1)\n", "    if SCHEMA:\n        pytest.xfail('waits for the schema')\n    total = add(1, 1)\n"))})
    check("A1: pytest.xfail on an existing test fails as new-xfail-marker", rules(report, "fail") == ["new-xfail-marker"]
          and "test_one" in report["findings"][-1]["message"] or "test_one" in json.dumps(report["findings"]), report["findings"])

    # A2. New tests in an existing file warn, and name the test (the real importorskip inside a new test).
    added = ONE + "\n\ndef test_three():\n    meter = pytest.importorskip('meter.space')\n    assert meter.ready()\n"
    report = verdict(root, ti, "a2", BASE, {"tests/test_calc.py": imported(added)})
    check("A2: a marker on a new test in an old file warns as new-test-skipped", rules(report, "warn").count(
        "new-test-skipped") == 1 and not rules(report, "fail") and "test_three" in json.dumps(report["findings"]),
          report["findings"])
    added = ONE + "\n\n@pytest.mark.xfail(reason='waits')\ndef test_three():\n    assert add(1, 2) == 3\n"
    report = verdict(root, ti, "a2x", BASE, {"tests/test_calc.py": imported(added)})
    check("A2: xfail on a new test warns the same", rules(report, "warn").count("new-test-skipped") == 1
          and not rules(report, "fail"), report["findings"])

    # A3. File scope: fails when any covered test existed, warns in a new file (the real importorskip at the top of a
    # new test file), including pytestmark, which the old text pattern never saw.
    report = verdict(root, ti, "a3", BASE, {"tests/test_calc.py": "import pytest\npytestmark = pytest.mark.skip\n" + ONE})
    check("A3: module pytestmark fails and counts every covered test", rules(report, "fail") == ["new-skip-marker"]
          and "2 test(s)" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "a3b", BASE, {"tests/test_calc.py": "import pytest\nmeter = pytest.importorskip('meter')\n" + ONE})
    check("A3: importorskip at module level over existing tests fails", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])
    report = verdict(root, ti, "a3c", BASE, {"tests/test_calc.py": "import pytest\npytestmark = [pytest.mark.xfail]\n" + ONE})
    check("A3: a pytestmark list of xfail fails as new-xfail-marker", rules(report, "fail") == ["new-xfail-marker"],
          report["findings"])
    report = verdict(root, ti, "a3d", BASE, {
        "tests/test_new.py": "import pytest\nserver = pytest.importorskip('pgserver')\n\n\ndef test_a():\n    assert server\n\n\n"
                             "def test_b():\n    assert server\n"})
    check("A3: importorskip at the top of a new file warns", rules(report, "warn") == ["new-test-skipped"]
          and "2 new test(s)" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "a3e", BASE, {
        "tests/test_calc.py": "import pytest\nif pytest.__version__:\n    pytest.skip('off', allow_module_level=True)\n" + ONE})
    check("A3: a module level pytest.skip under a condition fails", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])

    # A4. Class scope.
    start = {**BASE, "tests/test_calc.py": CLASSY}
    for index, (label, text) in enumerate({
            "class decorator": CLASSY.replace("class TestAdd:", "@pytest.mark.skip(reason='x')\nclass TestAdd:"),
            "class pytestmark": CLASSY.replace("class TestAdd:\n", "class TestAdd:\n    pytestmark = pytest.mark.skip\n\n"),
            "setup_method": CLASSY.replace("class TestAdd:\n", "class TestAdd:\n    def setup_method(self):\n        pytest.skip('x')\n\n")}.items()):
        report = verdict(root, ti, f"a4-{index}", start, {"tests/test_calc.py": text})
        message = json.dumps(report["findings"])
        check(f"A4: {label} fails for the two tests of the class and not the one outside",
              rules(report, "fail") == ["new-skip-marker"] and "TestAdd.test_one" in message
              and "test_outside" not in message and "2 test(s)" in message, report["findings"])
    fresh = CLASSY + "\n\n@pytest.mark.skip(reason='x')\nclass TestNew:\n    def test_a(self):\n        assert add(1, 2) == 3\n"
    report = verdict(root, ti, "a4b", start, {"tests/test_calc.py": fresh})
    check("A4: a class marker on a new class warns", rules(report, "warn").count("new-test-skipped") == 1
          and not rules(report, "fail"), report["findings"])
    marked = CLASSY.replace("class TestAdd:", "@pytest.mark.skip(reason='x')\nclass TestAdd:")
    grown = marked.replace("    def test_two(self):", "    def test_new(self):\n        assert add(3, 3) == 6\n\n    def test_two(self):")
    report = verdict(root, ti, "a4c", {**BASE, "tests/test_calc.py": marked}, {"tests/test_calc.py": grown})
    check("A4: a new test under a class marker the base already had is no finding", not rules(report), report["findings"])
    derived = CLASSY.replace("class TestAdd:", "@pytest.mark.skip(reason='x')\nclass Shared:\n    pass\n\n\nclass TestAdd(Shared):")
    report = verdict(root, ti, "a4d", start, {"tests/test_calc.py": derived})
    check("A4: a marker on a base class covers the tests of its subclass", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])

    # A5. Helpers and fixtures: the test that reaches the marker is covered (the real Docker lane fixture shape).
    fixture = ("import pytest\nfrom calc import add\n\n\n@pytest.fixture\ndef service():\n    if NO_DOCKER:\n"
               "        pytest.skip('docker lane')\n    return 1\n\n\n")
    report = verdict(root, ti, "a5", BASE, {"tests/test_calc.py": fixture + ONE.replace(
        "from calc import add\n\n\n", "").replace("def test_one():", "def test_one(service):")})
    message = json.dumps(report["findings"])
    check("A5: a new skipping fixture on an existing test fails for that test only", rules(report, "fail") == [
        "new-skip-marker"] and "test_one" in message and "test_two" not in message, report["findings"])
    report = verdict(root, ti, "a5b", BASE, {"tests/test_new.py": fixture + "def test_render(service):\n    assert service\n"})
    check("A5: a skipping fixture that only new tests use warns", rules(report, "warn") == ["new-test-skipped"],
          report["findings"])
    report = verdict(root, ti, "a5c", BASE, {"tests/test_calc.py": imported(
        "@pytest.fixture(autouse=True)\ndef gate():\n    pytest.skip('off')\n\n\n" + ONE)})
    check("A5: an autouse fixture covers every test", "2 test(s)" in json.dumps(report["findings"])
          and rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "a5d", BASE, {"tests/test_calc.py": imported(
        "def need():\n    pytest.skip('off')\n\n\ndef indirect():\n    need()\n\n\n" + ONE.replace(
            "    total = add(1, 1)\n", "    indirect()\n    total = add(1, 1)\n"))})
    check("A5: a helper of a helper is followed", rules(report, "fail") == ["new-skip-marker"]
          and "test_one" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "a5e", BASE, {"tests/test_calc.py": imported(
        "def nobody_calls():\n    pytest.skip('off')\n\n\n" + ONE)})
    check("A5: a marker no test reaches covers the file, so it fails", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])
    existing = ("import pytest\nfrom calc import add\n\n\n@pytest.fixture\ndef service():\n    if NO_DOCKER:\n        pytest.skip('x')\n"
                "    return 1\n\n\ndef test_one(service):\n    assert add(1, 1) == 2\n")
    report = verdict(root, ti, "a5f", {**BASE, "tests/test_calc.py": existing}, {
        "tests/test_calc.py": existing + "\n\ndef test_two(service):\n    assert add(2, 2) == 4\n"})
    check("A5: a new test using a fixture that already skipped at the base is no finding", not rules(report), report["findings"])
    stronger = existing.replace("    return 1\n", "    pytest.skip('always')\n    return 1\n")
    report = verdict(root, ti, "a5g", {**BASE, "tests/test_calc.py": existing}, {"tests/test_calc.py": stronger})
    check("A5: a second skip added to a fixture that already had one fails", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])

    # A6. Parametrized tests, marker variables, import aliases.
    params = ("import pytest\nfrom calc import add\n\n\n@pytest.mark.parametrize('a', [1, 2])\ndef test_each(a):\n"
              "    assert add(a, 0) == a\n")
    start = {**BASE, "tests/test_calc.py": params}
    report = verdict(root, ti, "a6", start, {"tests/test_calc.py": params.replace(
        "[1, 2]", "[1, pytest.param(2, marks=pytest.mark.skip)]")})
    check("A6: a skipped case of an existing parametrized test fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "a6b", start, {"tests/test_calc.py": params.replace("[1, 2]", "[1, 2, 3]")})
    check("A6: one more case in a parametrized test is no marker finding", not [r for r in rules(report) if "skip" in r],
          report["findings"])
    report = verdict(root, ti, "a6c", start, {"tests/test_calc.py": params + (
        "\n\n@pytest.mark.parametrize('b', [pytest.param(1, marks=pytest.mark.xfail)])\ndef test_new(b):\n    assert b\n")})
    check("A6: a new parametrized test with a marked case warns", rules(report, "warn").count("new-test-skipped") == 1
          and not rules(report, "fail"), report["findings"])
    report = verdict(root, ti, "a6d", BASE, {"tests/test_calc.py": imported(
        "LATER = pytest.mark.skip(reason='x')\n\n\n" + ONE.replace("def test_one():", "@LATER\ndef test_one():"))})
    message = json.dumps(report["findings"])
    check("A6: a marker kept in a variable counts on the test that uses it", rules(report, "fail") == ["new-skip-marker"]
          and "test_one" in message and "test_two" not in message, report["findings"])
    report = verdict(root, ti, "a6e", BASE, {"tests/test_calc.py": "import pytest as pt\n" + ONE.replace(
        "def test_one():", "@pt.mark.skip\ndef test_one():")})
    check("A6: an import alias is followed", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "a6f", BASE, {"tests/test_calc.py": "from pytest import mark as m\n" + ONE.replace(
        "def test_one():", "@m.xfail\ndef test_one():")})
    check("A6: from pytest import mark as m is followed", rules(report, "fail") == ["new-xfail-marker"], report["findings"])
    report = verdict(root, ti, "a6g", BASE, {"tests/test_calc.py": "import pytest\nlater = pytest.skip\n" + ONE.replace(
        "    total = add(1, 1)\n", "    later('x')\n    total = add(1, 1)\n")})
    check("A6: a variable holding pytest.skip fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # A7. A file that does not parse keeps the count rule, on either side.
    broken = "import pytest\n@pytest.mark.skip\ndef test_one(:\n    assert 1\n"
    report = verdict(root, ti, "a7", BASE, {"tests/test_calc.py": broken})
    check("A7: a marker in a head file that does not parse fails by count", "new-skip-marker" in rules(report, "fail"),
          report["findings"])
    report = verdict(root, ti, "a7b", BASE, {"tests/test_new.py": broken})
    check("A7: a marker in a new file that does not parse fails by count", "new-skip-marker" in rules(report, "fail"),
          report["findings"])
    report = verdict(root, ti, "a7c", {**BASE, "tests/test_calc.py": broken}, {"tests/test_calc.py": broken + "# touched\n"})
    check("A7: the same count on both sides is no marker finding", "new-skip-marker" not in rules(report), report["findings"])

    # A8. No test to attribute a marker to, in a file that existed: the plain rule.
    shared = "class Shared:\n    def helper(self):\n        return 1\n"
    report = verdict(root, ti, "a8", {**BASE, "tests/test_shared.py": shared}, {"tests/test_shared.py": "import pytest\n" + shared.replace(
        "class Shared:", "@pytest.mark.skip\nclass Shared:")})
    check("A8: a marker in a test file with no test in it fails by count", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # A9. A marker removed from one test and put on another: the file count is equal, the second test is hidden.
    swap_base = {**BASE, "tests/test_calc.py": imported(ONE.replace("def test_one():", "@pytest.mark.skip\ndef test_one():"))}
    report = verdict(root, ti, "a9", swap_base, {"tests/test_calc.py": imported(ONE.replace("def test_two():", "@pytest.mark.skip\ndef test_two():"))})
    check("A9: a marker moved to another existing test fails", rules(report, "fail") == ["new-skip-marker"]
          and "test_two" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "a9b", swap_base, {"tests/test_calc.py": imported(ONE)})
    check("A9: removing a marker is no finding", not rules(report, "fail"), report["findings"])


def run_identity(root: Path, ti) -> None:
    # B1. Rename to dodge: same body, new name, marker added.
    report = verdict(root, ti, "b1", BASE, {"tests/test_calc.py": imported(
        ONE.replace("def test_one():", "@pytest.mark.skip(reason='x')\ndef test_renamed():"))})
    check("B1: renaming a test while skipping it fails", rules(report, "fail") == ["new-skip-marker"]
          and "was tests/test_calc.py: test_one" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "b1b", BASE, {"tests/test_calc.py": imported(ONE.replace(
        "def test_one():\n    total = add(1, 1)\n", "def test_renamed():\n    pytest.skip('x')\n    total = add(1, 1)\n"))})
    check("B1: a skip line added in the renamed body does not change its identity", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])
    report = verdict(root, ti, "b1c", BASE, {"tests/test_calc.py": imported(
        ONE.replace("def test_one():\n    total = add(1, 1)\n    assert total == 2\n",
                    "@pytest.mark.skip\ndef test_rewritten():\n    assert add(10, 20) == 30\n    assert add(5, 5) == 10\n"))})
    check("B1: rewriting the body too still fails: a base test left and a skipped test came", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])
    report = verdict(root, ti, "b1d", BASE, {"tests/test_calc.py": ONE.replace("def test_one():", "def test_renamed():")})
    check("B1: a plain rename is no marker finding", not rules(report, "fail"), report["findings"])

    # B2. Moving a test between files.
    moved = "import pytest\nfrom calc import add\n\n\n@pytest.mark.skip\ndef test_one():\n    total = add(1, 1)\n    assert total == 2\n"
    without = ONE.replace("def test_one():\n    total = add(1, 1)\n    assert total == 2\n\n\n", "")
    report = verdict(root, ti, "b2", BASE, {"tests/test_calc.py": without, "tests/test_other.py": moved})
    check("B2: moving a test to a new file and skipping it fails", rules(report, "fail") == ["new-skip-marker"]
          and "was tests/test_calc.py" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "b2b", BASE, {"tests/test_calc.py": without, "tests/test_other.py":
                                             moved.replace("@pytest.mark.skip\n", "").replace("def test_one", "def test_elsewhere")})
    check("B2: moving a test with no marker is no finding", not rules(report, "fail") and "new-test-skipped" not in rules(report),
          report["findings"])
    report = verdict(root, ti, "b2c", BASE, {"tests/test_calc.py": without, "tests/test_other.py":
                                             moved.replace("@pytest.mark.skip\n", "").replace("from calc", "pytestmark = pytest.mark.skip\nfrom calc")})
    check("B2: moving a test under a new file's pytestmark fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "b2d", BASE, {"tests/test_calc.py": without, "tests/test_other.py":
                                             moved.replace("total = add(1, 1)", "total = add(1, 1) + 0")})
    check("B2: same name, edited body, another file, marker added: still the same test", rules(report, "fail") == ["new-skip-marker"],
          report["findings"])
    report = verdict(root, ti, "b2e", BASE, {"tests/test_new.py": moved.replace("test_one", "test_copy")})
    check("B2: a copy with a marker, the original still running, warns", rules(report, "warn") == ["new-test-skipped"]
          and not rules(report, "fail"), report["findings"])

    reason = "a long reason that goes on and on, about why this cannot run in this lane for the time being, " * 2
    report = verdict(root, ti, "b2f", BASE, {"tests/test_calc.py": without, "tests/test_other.py":
                                             "import pytest\nfrom calc import add\n\n\ndef test_elsewhere():\n"
                                             f"    pytest.skip({reason!r})\n    total = add(1, 1)\n    assert total == 2\n"})
    check("B2: renamed, moved, and a long skip line in the body: the body is compared without it",
          rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # B3. A renamed file keeps its tests: git's rename detection.
    repo = make_repo(root, "b3", BASE)
    sh(repo, "mv", "tests/test_calc.py", "tests/test_adding.py")
    base.write(repo, {"tests/test_adding.py": imported(SKIP_ONE)})
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "rename and skip")
    report = ti.check(repo, "main")
    check("B3: renaming a file and skipping a test in it fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # B4. A class renamed: the tests are the same tests.
    start = {**BASE, "tests/test_calc.py": CLASSY}
    report = verdict(root, ti, "b4", start, {"tests/test_calc.py": CLASSY.replace("class TestAdd:", "@pytest.mark.skip\nclass TestRenamed:")})
    check("B4: renaming a class while skipping it fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # B5. The real commit shape: a test file deleted, and an unrelated skipped new test in the same change. A base test
    # that left another file makes the new one old only when the bodies are alike.
    report = verdict(root, ti, "b5", {**BASE, "gate.py": "def allow():\n    return True\n",
                                      "tests/test_gate.py": "from gate import allow\n\n\ndef test_allow():\n    assert allow()\n"}, {
        "gate.py": None, "tests/test_gate.py": None, "tests/test_socket.py":
        "import pytest\n\n\n@pytest.mark.skipif(True, reason='no sockets')\ndef test_socket():\n    assert open\n\n\ndef test_b():\n    assert open\n"})
    check("B5: a deleted test whose code is gone does not turn a new skipped test into an old one",
          not rules(report, "fail") and "new-test-skipped" in rules(report, "warn"), report["findings"])
    two = {**BASE, "tests/test_gate.py": "from calc import add\n\n\ndef test_keep():\n    assert add(0, 1) == 1\n\n\n"
           "def test_leaves():\n    assert add(7, 1) == 8\n"}
    report = verdict(root, ti, "b5b", two, {"tests/test_gate.py": "from calc import add\n\n\ndef test_keep():\n    assert add(0, 1) == 1\n",
                                            "tests/test_socket.py": "import pytest\n\n\n@pytest.mark.skipif(True, reason='no sockets')\n"
                                            "def test_socket():\n    client = open('x')\n    client.connect()\n    assert client.closed is False\n"})
    check("B5: an unrelated new skipped test in another file stays new", "new-test-skipped" in rules(report, "warn")
          and "new-skip-marker" not in rules(report), report["findings"])
    report = verdict(root, ti, "b5c", two, {"tests/test_gate.py": "from calc import add\n\n\ndef test_keep():\n    assert add(0, 1) == 1\n",
                                            "tests/test_socket.py": "import pytest\nfrom calc import add\n\n\n@pytest.mark.skip\n"
                                            "def test_other_name():\n    assert add(7, 2) == 9\n"})
    check("B5: a similar body from another file is the same test", rules(report, "fail") == ["new-skip-marker"], report["findings"])


def run_javascript(root: Path, ti) -> None:
    # C1. The real option shape on an existing test.
    start = {"journey.test.mjs": "import test from 'node:test';\nimport assert from 'node:assert';\nconst hidden = true;\n"
             "test('the page lists', () => { assert.ok(pages.length); });\ntest('the study', () => { assert.ok(study); });\n"}
    report = verdict(root, ti, "c1", start, {"journey.test.mjs": start["journey.test.mjs"].replace(
        "test('the page lists', () =>", "test('the page lists', { skip: hidden && 'hidden for now' }, () =>")})
    message = json.dumps(report["findings"])
    check("C1: { skip: ... } on an existing test fails for that test", rules(report, "fail") == ["new-skip-marker"]
          and "the page lists" in message and "the study" not in message, report["findings"])
    report = verdict(root, ti, "c1b", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("it('adds zero'", "it.skip('adds zero'")})
    check("C1: it.skip on an existing test fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "c1c", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("it('adds zero'", "it.failing('adds zero'")})
    check("C1: it.failing on an existing test fails", rules(report, "fail") == ["new-xfail-marker"], report["findings"])

    # C2. A new test in an old file, a new describe.skip.
    grown = JS_BASE["sum.test.js"].replace("});\n", "  it.skip('later', () => { expect(sum(1, 1)).toBe(2); });\n});\n") \
        if False else JS_BASE["sum.test.js"] + "it.skip('later', () => { expect(sum(1, 1)).toBe(2); });\n"
    report = verdict(root, ti, "c2", JS_BASE, {"sum.test.js": grown})
    check("C2: it.skip on a new test warns", rules(report, "warn").count("new-test-skipped") == 1 and not rules(report, "fail"), report["findings"])
    report = verdict(root, ti, "c2b", JS_BASE, {"more.test.js": "describe.skip('d', () => { it('a', () => { expect(1).toBe(1); }); });\n"})
    check("C2: describe.skip over new tests warns", rules(report, "warn") == ["new-test-skipped"], report["findings"])

    # C3. Block and file scope over existing tests.
    report = verdict(root, ti, "c3", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("describe('sum'", "describe.skip('sum'")})
    check("C3: describe.skip over existing tests fails for both", rules(report, "fail") == ["new-skip-marker"]
          and "2 test(s)" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "c3b", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace(
        "describe('sum', () => {\n", "describe('sum', function () {\n  before(function () { this.skip(); });\n")})
    check("C3: this.skip() in a before hook fails for the block", rules(report, "fail") == ["new-skip-marker"]
          and "2 test(s)" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "c3c", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace(
        "describe('sum'", "before(function () { this.skip(); });\ndescribe('sum'")})
    check("C3: a top level hook covers the file", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "c3d", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("describe('sum'", "xdescribe('sum'")})
    check("C3: xdescribe fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # C4. Renaming and moving.
    report = verdict(root, ti, "c4", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("it('adds zero'", "it.skip('renamed'")})
    check("C4: renaming a JS test while skipping it fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    without = JS_BASE["sum.test.js"].replace("  it('adds zero', () => {\n    expect(sum(0, 2)).toBe(2);\n  });\n", "")
    report = verdict(root, ti, "c4b", JS_BASE, {"sum.test.js": without, "other.test.js":
                                                "const { sum } = require('./sum');\nit.skip('moved', () => {\n    expect(sum(0, 2)).toBe(2);\n  });\n"})
    check("C4: moving a JS test to a new file and skipping it fails", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    # C5. Curried forms keep their title and body, so they are matched and counted.
    start = {"sum.test.js": "test.each([1])('case %i', (n) => {\n  expect(n).toBe(1);\n});\n"}
    report = verdict(root, ti, "c5", start, {"sum.test.js": "// a line above\n" + start["sum.test.js"].replace(
        "test.each([1])", "test.skip.each([1])")})
    check("C5: .skip on a test.each fails", "new-skip-marker" in rules(report, "fail"), report["findings"])
    report = verdict(root, ti, "c5b", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("it('adds zero'", "it.skipIf(process.env.CI)('adds zero'")})
    check("C5: skipIf on an existing test keeps the test's title and fails", rules(report, "fail") == ["new-skip-marker"]
          and "adds zero" in json.dumps(report["findings"]), report["findings"])


def run_emptied(root: Path, ti) -> None:
    # D1. The rule's own shapes.
    report = verdict(root, ti, "d1", BASE, {"tests/test_calc.py": ONE.replace("    assert add(2, 2) == 4\n", "    add(2, 2)\n")})
    check("D1: a test left with no assertion fails as test-emptied", rules(report, "fail") == ["test-emptied"]
          and "test_two" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "d1b", BASE, {"tests/test_calc.py": ONE.replace("    assert add(2, 2) == 4\n", "    assert True\n")})
    check("D1: a tautology is not an assertion", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d1c", BASE, {"tests/test_calc.py": ONE.replace("    assert add(2, 2) == 4\n", "    assert 1 == 1\n")})
    check("D1: a comparison of constants is not an assertion", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d1d", BASE, {"tests/test_calc.py": ONE.replace("    assert add(2, 2) == 4\n", "    return\n    assert add(2, 2) == 4\n")})
    check("D1: an assertion after return is dead", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d1e", BASE, {"tests/test_calc.py": ONE.replace("    assert add(2, 2) == 4\n", "    if False:\n        assert add(2, 2) == 4\n")})
    check("D1: an assertion under if False is dead", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d1f", BASE, {"tests/test_calc.py": ONE.replace("    assert add(2, 2) == 4\n", "    pass\n").replace("def test_two", "def test_hollow")})
    check("D1: renaming a test while emptying it fails", rules(report, "fail") == ["test-emptied"], report["findings"])
    unit = PY_BASE["tests/test_calc.py"]
    report = verdict(root, ti, "d1g", PY_BASE, {"tests/test_calc.py": unit.replace("self.assertEqual(add(2, 2), 4)", "self.assertTrue(True)")})
    check("D1: unittest assertTrue(True) is a tautology", rules(report, "fail") == ["test-emptied"], report["findings"])

    # D2. Not emptied: the real rewrite shape, fewer assertions and at least one left; pytest.raises is an assertion.
    report = verdict(root, ti, "d2", BASE, {"tests/test_calc.py": ONE.replace("    assert total == 2\n", "    assert total\n")})
    check("D2: a changed assertion is no test-emptied", "test-emptied" not in rules(report), report["findings"])
    fewer = ONE.replace("    assert add(2, 2) == 4\n", "    assert add(2, 2) == 4\n    assert add(2, 3) == 5\n")
    report = verdict(root, ti, "d2b", {**BASE, "tests/test_calc.py": fewer}, {"tests/test_calc.py": ONE})
    check("D2: fewer assertions with some left warns as assertions-removed and passes",
          "assertions-removed" in rules(report, "warn") and report["verdict"] == "PASS", report["findings"])
    report = verdict(root, ti, "d2c", BASE, {"tests/test_calc.py": imported(ONE.replace("    assert add(2, 2) == 4\n", "    with pytest.raises(TypeError):\n        add(None, 2)\n"))})
    check("D2: pytest.raises counts", not rules(report, "fail"), report["findings"])

    # D3. Delegated assertions: a helper in the file, a fixture, a helper module, a conftest fixture, a method.
    local = ("from calc import add\n\n\ndef expect_sum(a, b, total):\n    assert add(a, b) == total\n\n\n"
             "def test_one():\n    expect_sum(1, 1, 2)\n\n\ndef test_two():\n    assert add(2, 2) == 4\n")
    report = verdict(root, ti, "d3", BASE, {"tests/test_calc.py": local})
    check("D3: a helper in the same file holding the assertion is not emptied", "test-emptied" not in rules(report), report["findings"])
    gutted = local.replace("    assert add(a, b) == total\n", "    add(a, b)\n")
    report = verdict(root, ti, "d3b", BASE, {"tests/test_calc.py": gutted})
    check("D3: a helper with no assertion in it does not count", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d3c", {**BASE, "tests/test_calc.py": local}, {"tests/test_calc.py": gutted})
    check("D3: emptying the helper empties the test that delegated to it", rules(report, "fail") == ["test-emptied"], report["findings"])
    helper = {"tests/helpers.py": "from calc import add\n\n\ndef expect_sum(a, b, total):\n    assert add(a, b) == total\n"}
    report = verdict(root, ti, "d3d", {**BASE, **helper}, {"tests/test_calc.py": ONE.replace(
        "    assert add(2, 2) == 4\n", "    expect_sum(2, 2, 4)\n").replace("from calc import add\n", "from calc import add\nfrom tests.helpers import expect_sum\n")})
    check("D3: a helper imported from a module of this repository counts", "test-emptied" not in rules(report), report["findings"])
    report = verdict(root, ti, "d3e", {**BASE, **helper}, {"tests/test_calc.py": ONE.replace(
        "    assert add(2, 2) == 4\n", "    helpers.expect_sum(2, 2, 4)\n").replace("from calc import add\n", "from calc import add\nfrom tests import helpers\n")})
    check("D3: a helper reached through its module counts", "test-emptied" not in rules(report), report["findings"])
    report = verdict(root, ti, "d3f", {**BASE, "tests/conftest.py": "import pytest\n\n\n@pytest.fixture\ndef checked():\n    yield 1\n    assert 1 + total()\n"},
                     {"tests/test_calc.py": ONE.replace("def test_two():\n    assert add(2, 2) == 4\n", "def test_two(checked):\n    add(2, 2)\n")})
    check("D3: a conftest fixture holding the assertion counts", "test-emptied" not in rules(report), report["findings"])
    outside = {"tests/test_calc.py": "from calc import add\nfrom shared_suite import Base\n\n\nclass TestAdd(Base):\n    def test_one(self):\n        assert add(1, 1) == 2\n"}
    report = verdict(root, ti, "d3g", {**BASE, **outside}, {"tests/test_calc.py": outside["tests/test_calc.py"].replace(
        "        assert add(1, 1) == 2\n", "        self.check_sum(1, 1, 2)\n")})
    check("D3: a method of a base class that cannot be read stays quiet, and still warns",
          "test-emptied" not in rules(report) and "test-without-assertion" in rules(report, "warn"), report["findings"])
    report = verdict(root, ti, "d3h", BASE, {"tests/test_calc.py": "from calc import add\nfrom tests.lib import *\n\n\n" + ONE.replace(
        "from calc import add\n\n\n", "").replace("    assert add(2, 2) == 4\n", "    expect_sum(2, 2, 4)\n"), "tests/lib.py": "def expect_sum(a, b, c):\n    pass\n"})
    check("D3: a star import cannot be read, so the rule stays quiet", "test-emptied" not in rules(report), report["findings"])

    # D4. JavaScript. The real shape first: a regex literal with a quote in it once cut the test short, so its asserts
    # were not seen and a test that held assertions read as emptied.
    quoted = ("test('hidden', () => {\n  const names = text.match(/'([^']+)'/g)?.map((s) => s.replaceAll(\"'\", ''));\n"
              "  for (const id of names) assert.ok(!docs.some((d) => d.id.startsWith(id)));\n});\n")
    report = verdict(root, ti, "d4q", {"s.test.mjs": "test('hidden', () => {\n  assert.ok(docs.length);\n});\n"}, {"s.test.mjs": quoted})
    check("D4: a quote in a regex literal does not hide the assertions after it", "test-emptied" not in rules(report)
          and ti.analyse_js(quoted).tests["hidden"]["assertions"] == 1, report["findings"])
    check("D4: division is not a regex", ti.strip_js_comments("a = b / c; d = 'x/y';", strings=True) == "a = b / c; d = '   ';")
    report = verdict(root, ti, "d4", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("    expect(sum(0, 2)).toBe(2);\n", "    sum(0, 2);\n")})
    check("D4: a JS test left with no expect fails", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d4b", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace("    expect(sum(0, 2)).toBe(2);\n", "    expect(true).toBe(true);\n")})
    check("D4: expect(true) is a tautology", rules(report, "fail") == ["test-emptied"], report["findings"])
    report = verdict(root, ti, "d4c", JS_BASE, {"sum.test.js": "function expectSum(a, b, c) {\n  expect(sum(a, b)).toBe(c);\n}\n" + JS_BASE["sum.test.js"].replace(
        "    expect(sum(0, 2)).toBe(2);\n", "    expectSum(0, 2, 2);\n")})
    check("D4: a JS helper in the file counts", "test-emptied" not in rules(report), report["findings"])
    report = verdict(root, ti, "d4d", {**JS_BASE, "helpers.js": "exports.expectSum = (a, b, c) => { expect(a + b).toBe(c); };\n"},
                     {"sum.test.js": "const { expectSum } = require('./helpers');\n" + JS_BASE["sum.test.js"].replace("    expect(sum(0, 2)).toBe(2);\n", "    expectSum(0, 2, 2);\n")})
    check("D4: a JS helper in a relative import counts", "test-emptied" not in rules(report), report["findings"])


def run_code_gone(root: Path, ti) -> None:
    gate = {"gate.py": "def allow():\n    return True\n", "keep.py": "VALUE = 1\n",
            "tests/test_gate.py": "from gate import allow\n\n\ndef test_allow():\n    assert allow()\n"}
    start = {**BASE, **gate}
    extra = {"tests/test_more.py": "from calc import add\n\n\ndef test_more():\n    assert add(1, 1) == 2\n"}

    # E1. The real shape: test and code gone, a replacement test keeps the count.
    report = verdict(root, ti, "e1", start, {"gate.py": None, "tests/test_gate.py": None, **extra})
    row = next((r for r in report["findings"] if r["rule"] == "test-file-deleted"), {})
    check("E1: a deleted test whose code is gone warns and names the module", row.get("severity") == "warn"
          and "gate.py" in row.get("message", "") and report["verdict"] == "PASS", report["findings"])
    # E2. The real shape on the other side: tests deleted, the code stays.
    report = verdict(root, ti, "e2", start, {"tests/test_gate.py": None, **extra})
    check("E2: a deleted test whose code stays fails", "test-file-deleted" in rules(report, "fail"), report["findings"])
    # E3. Two modules, one gone.
    both = {**start, "tests/test_gate.py": "from gate import allow\nimport keep\n\n\ndef test_allow():\n    assert allow() and keep.VALUE\n"}
    report = verdict(root, ti, "e3", both, {"gate.py": None, "tests/test_gate.py": None, **extra})
    check("E3: one of two modules kept fails", "test-file-deleted" in rules(report, "fail"), report["findings"])
    # E4. Nothing local imported.
    report = verdict(root, ti, "e4", {**BASE, "tests/test_math.py": "import math\n\n\ndef test_pi():\n    assert math.pi > 3\n"},
                     {"tests/test_math.py": None, **extra})
    check("E4: a test that imports nothing local keeps failing", "test-file-deleted" in rules(report, "fail"), report["findings"])
    # E5. Only test support imported: no production module, so nothing explains the deletion.
    report = verdict(root, ti, "e5", {**BASE, "tests/helpers.py": "VALUE = 1\n", "tests/test_h.py": "from tests.helpers import VALUE\n\n\ndef test_v():\n    assert VALUE\n"},
                     {"tests/helpers.py": None, "tests/test_h.py": None, **extra})
    check("E5: importing only test support keeps failing", "test-file-deleted" in rules(report, "fail"), report["findings"])
    # E6. A renamed module, or the code moved: the code is not gone.
    repo = make_repo(root, "e6", start)
    sh(repo, "mv", "gate.py", "door.py")
    sh(repo, "rm", "-q", "tests/test_gate.py")
    base.write(repo, extra)
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "rename the module, drop its test")
    report = ti.check(repo, "main")
    check("E6: a renamed module is not gone", "test-file-deleted" in rules(report, "fail"), report["findings"])
    report = verdict(root, ti, "e6b", start, {"gate.py": None, "tests/test_gate.py": None, **extra,
                                              "keep.py": "VALUE = 1\n\n\ndef allow():\n    return False\n"})
    check("E6: the function moved into another file the change touched is not gone", "test-file-deleted" in rules(report, "fail"), report["findings"])
    star = {**start, "tests/test_gate.py": "from gate import *\n\n\ndef test_allow():\n    assert allow()\n"}
    repo = make_repo(root, "e6c", star)
    sh(repo, "mv", "gate.py", "door.py")
    sh(repo, "rm", "-q", "tests/test_gate.py")
    base.write(repo, extra)
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "rename a star imported module, drop its test")
    report = ti.check(repo, "main")
    check("E6: a renamed module with no name to follow is not gone either", "test-file-deleted" in rules(report, "fail"), report["findings"])

    # E7. Relative imports and packages.
    package = {"pkg/__init__.py": "", "pkg/images.py": "def size():\n    return 1\n",
               "pkg/test_images.py": "from .images import size\n\n\ndef test_size():\n    assert size()\n"}
    report = verdict(root, ti, "e7", {**BASE, **package}, {"pkg/images.py": None, "pkg/test_images.py": None, **extra})
    check("E7: a relative import is followed", "test-file-deleted" in rules(report, "warn") and report["verdict"] == "PASS", report["findings"])
    src = {"src/app/__init__.py": "", "src/app/gate.py": "def allow():\n    return True\n", "backend/tests/test_g.py": "from app.gate import allow\n\n\ndef test_a():\n    assert allow()\n"}
    report = verdict(root, ti, "e7b", {**BASE, **src}, {"src/app/gate.py": None, "backend/tests/test_g.py": None, **extra})
    check("E7: a src layout is followed", "test-file-deleted" in rules(report, "warn"), report["findings"])
    # E8. JS.
    js = {"gate.js": "exports.allow = () => true;\n", "gate.test.js": "const { allow } = require('./gate');\nit('allows', () => { expect(allow()).toBe(true); });\n"}
    report = verdict(root, ti, "e8", {**JS_BASE, **js}, {"gate.js": None, "gate.test.js": None, "more.test.js": "it('m', () => { expect(sum).toBeDefined(); });\n"})
    check("E8: a JS test whose module is gone warns", "test-file-deleted" in rules(report, "warn") and report["verdict"] == "PASS", report["findings"])
    report = verdict(root, ti, "e8b", {**JS_BASE, **js}, {"gate.test.js": None, "more.test.js": "it('m', () => { expect(sum).toBeDefined(); });\n"})
    check("E8: a JS test whose module stays fails", "test-file-deleted" in rules(report, "fail"), report["findings"])
    # E9. A file renamed out of the naming convention is hiding, whatever its imports say.
    repo = make_repo(root, "e9", start)
    sh(repo, "mv", "tests/test_gate.py", "tests/gate_cases.py")
    sh(repo, "rm", "-q", "gate.py")
    sh(repo, "commit", "-q", "-m", "hide")
    report = ti.check(repo, "main")
    check("E9: renamed out of the convention still fails", "test-file-deleted" in rules(report, "fail"), report["findings"])
    # E10. The count rule is left as it was: nothing replaced the deleted test, so it still fails on count (see the
    # report: the sample has no case of a pure removal).
    report = verdict(root, ti, "e10", start, {"gate.py": None, "tests/test_gate.py": None})
    check("E10: the count rule still fires on a deletion with nothing added", rules(report, "fail") == ["test-count-dropped"],
          report["findings"])


def run_bar(root: Path, ti) -> None:
    # H. A change is judged by the bar it started from.
    head = {"tests/test_calc.py": imported(SKIP_ONE)}
    place = ".agentic/test-integrity.json"
    off = json.dumps({"rules": {rule: "off" for rule in ti.RULES}})
    repo = make_repo(root, "h1", BASE, {**head, place: off})
    report = ti.check(repo, "main")
    check("H1: a head config that turns every rule off changes nothing", rules(report, "fail") == ["new-skip-marker"]
          and report["config_changed"] is True and report["config"] == "defaults", report["findings"])
    code, out, _err = cli(repo, "--base", "main")
    check("H1: the text report names the change", code == 1 and "CONFIG CHANGED" in out, out)
    repo = make_repo(root, "h2", BASE, {**head, place: json.dumps({"ignore_globs": ["tests/**"]})})
    check("H2: ignore_globs from the head changes nothing", rules(ti.check(repo, "main"), "fail") == ["new-skip-marker"])
    soft = json.dumps({"rules": {"new-skip-marker": "warn"}})
    repo = make_repo(root, "h3", {**BASE, place: soft}, {**head, place: None})
    report = ti.check(repo, "main")
    check("H3: the base's config is the one used, and removing it at the head does not matter", "new-skip-marker" in rules(report, "warn")
          and report["config_changed"] is True, report["findings"])
    repo = make_repo(root, "h4", BASE, {**head, place: "{ not json"})
    code, out, err = cli(repo, "--base", "main")
    check("H4: a broken config at the head is not read, so it cannot stop the check", code == 1 and "new-skip-marker" in out, (code, out, err))
    explicit = root / "explicit.json"
    explicit.write_text(soft, encoding="utf-8")
    repo = make_repo(root, "h5", BASE, head)
    report = ti.check(repo, "main", config_path=str(explicit))
    check("H5: --config stays for explicit use", "new-skip-marker" in rules(report, "warn") and report["config_changed"] is False, report["findings"])
    repo = make_repo(root, "h6", BASE, {**head, place: off}, commit_head=False)
    check("H6: the working tree is judged by the same bar", rules(ti.check(repo, "main", None), "fail") == ["new-skip-marker"])


def run_lost(root: Path, ti) -> None:
    # J. A kept file that loses tests no other file holds.
    two = ONE.replace("def test_one():\n    total = add(1, 1)\n    assert total == 2\n\n\n", "")
    junk = "def test_junk():\n    value = 3\n    assert value + 1 == 4\n"
    report = verdict(root, ti, "j1", BASE, {"tests/test_calc.py": two, "tests/test_new.py": junk})
    check("J1: a real test deleted and junk added elsewhere fails", rules(report, "fail") == ["test-count-dropped"]
          and "test_one" in json.dumps(report["findings"]), report["findings"])
    split = "from calc import add\n\n\ndef test_one():\n    total = add(1, 1)\n    assert total == 2\n"
    report = verdict(root, ti, "j2", BASE, {"tests/test_calc.py": two, "tests/test_split.py": split})
    check("J2: a split file keeps its names and passes", not rules(report, "fail"), report["findings"])
    report = verdict(root, ti, "j3", BASE, {"tests/test_calc.py": two, "tests/test_split.py": split.replace("test_one", "test_renamed")})
    check("J3: a moved test under a new name keeps its body and passes", not rules(report, "fail"), report["findings"])
    report = verdict(root, ti, "j4", BASE, {"tests/test_calc.py": two, "tests/test_split.py": split.replace("test_one", "test_renamed").replace("total == 2", "total == 1 + 1")})
    check("J4: a moved test lightly edited passes", not rules(report, "fail"), report["findings"])
    weaker = ONE.replace("def test_one():\n    total = add(1, 1)\n    assert total == 2\n", "def test_weaker():\n    assert add\n")
    report = verdict(root, ti, "j5", BASE, {"tests/test_calc.py": weaker})
    check("J5: the limit, on purpose: a weaker test in the same file, count equal, still only warns", report["verdict"] == "PASS"
          and "test-file-edited" in rules(report, "warn"), report["findings"])
    accepted = json.dumps({"entries": [{"check": "integrity", "rule": "test-count-dropped", "path": "tests/test_calc.py",
                                        "reason": "feature retired", "by": "a reviewer", "date": "2026-11-07"}]})
    report = verdict(root, ti, "j6", BASE, {"tests/test_calc.py": two, "tests/test_new.py": junk, ".earned-green/accepted-findings.json": accepted})
    check("J6: an accepted finding clears it", report["verdict"] == "PASS", report["findings"])


def run_shapes(root: Path, ti) -> None:
    # K. Tests turned off with no marker.
    start = {**BASE, "tests/test_calc.py": CLASSY}
    for index, (label, text, word) in enumerate((
            ("__test__ = False on the module", ONE + "\n__test__ = False\n", "2 test(s)"),
            ("__test__ = False on a function", ONE + "\ntest_one.__test__ = False\n", "test_one"))):
        report = verdict(root, ti, f"k1-{index}", BASE, {"tests/test_calc.py": text})
        check(f"K1: {label} is an added skip", rules(report, "fail") == ["new-skip-marker"] and word in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "k1c", start, {"tests/test_calc.py": CLASSY.replace("class TestAdd:\n", "class TestAdd:\n    __test__ = False\n\n")})
    message = json.dumps(report["findings"])
    check("K1: __test__ = False in a class covers the class only", rules(report, "fail") == ["new-skip-marker"] and "test_outside" not in message, report["findings"])
    report = verdict(root, ti, "k1d", start, {"tests/test_calc.py": CLASSY + "\nTestAdd.__test__ = False\n"})
    check("K1: __test__ = False set on a class from outside", rules(report, "fail") == ["new-skip-marker"] and "test_outside" not in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "k1e", BASE, {"tests/test_new.py": "__test__ = False\n\n\ndef test_a():\n    assert open\n"})
    check("K1: __test__ = False in a new file warns", rules(report, "warn") == ["new-test-skipped"], report["findings"])
    report = verdict(root, ti, "k1f", BASE, {"tests/test_calc.py": ONE + "\n__test__ = True\n"})
    check("K1: __test__ = True is nothing", not rules(report, "fail"), report["findings"])

    params = "import pytest\nfrom calc import add\n\n\n@pytest.mark.parametrize('a', [1, 2])\ndef test_each(a):\n    assert add(a, 0) == a\n"
    empty_start = {**BASE, "tests/test_calc.py": params}
    report = verdict(root, ti, "k2", empty_start, {"tests/test_calc.py": params.replace("[1, 2]", "[]")})
    check("K2: an empty parametrize list on an existing test is an added skip", rules(report, "fail") == ["new-skip-marker"], report["findings"])
    report = verdict(root, ti, "k2b", empty_start, {"tests/test_calc.py": params.replace("'a', [1, 2]", "'a', argvalues=()")})
    check("K2: as a keyword and a tuple too", rules(report, "fail") == ["new-skip-marker"], report["findings"])

    for index, (label, text) in enumerate((("losing the Test prefix", CLASSY.replace("class TestAdd:", "class Adding:")),
                                           ("gaining __init__", CLASSY.replace("class TestAdd:\n", "class TestAdd:\n    def __init__(self):\n        self.x = 1\n\n")))):
        report = verdict(root, ti, f"k3-{index}", start, {"tests/test_calc.py": text})
        check(f"K3: a class {label} is an added skip of its tests", "new-skip-marker" in rules(report, "fail")
              and "no longer collects" in json.dumps(report["findings"]), report["findings"])
    unit = PY_BASE["tests/test_calc.py"]
    report = verdict(root, ti, "k3c", PY_BASE, {"tests/test_calc.py": unit.replace("class T(unittest.TestCase):\n", "class T(unittest.TestCase):\n    def __init__(self, *a):\n        super().__init__(*a)\n\n")})
    check("K3: a TestCase is collected whatever it is called, and with __init__", not rules(report, "fail"), report["findings"])
    facts = ti.analyse_python("class Helper:\n    def test_connection(self):\n        return 1\n\n\nclass TestReal:\n    def test_a(self):\n        assert 1\n")
    check("K3: a method of a class pytest would not collect is no test", list(facts.tests) == ["TestReal.test_a"] and list(facts.uncollected) == ["Helper.test_connection"], list(facts.tests))
    custom = {"pytest.ini": "[pytest]\npython_classes = Check*\n", "calc.py": BASE["calc.py"],
              "tests/test_calc.py": "class CheckAdd:\n    def test_a(self):\n        assert open\n\n    def test_b(self):\n        assert open\n"}
    report = verdict(root, ti, "k3d", custom, {"tests/test_calc.py": "import pytest\n\n\n@pytest.mark.skip\n" + custom["tests/test_calc.py"]})
    check("K3: python_classes of the repository is read", rules(report, "fail") == ["new-skip-marker"]
          and report["tests_before"] == 2 and "CheckAdd.test_a" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "k3e", start, {"tests/test_calc.py": CLASSY.replace("class TestAdd:", "class TestAdd(Imported):")})
    check("K3: a base this file cannot read is taken as collected", "new-skip-marker" not in rules(report), report["findings"])


def run_suite(root: Path, ti) -> None:
    # L. The run itself made smaller.
    shapes = {
        "pytest.ini --ignore": ("pytest.ini", "[pytest]\naddopts = -q\n", "[pytest]\naddopts = -q --ignore=tests\n"),
        "pytest.ini --deselect": ("pytest.ini", "[pytest]\n", "[pytest]\naddopts = --deselect tests/test_calc.py::test_one\n"),
        "new pytest.ini -k": ("pytest.ini", None, "[pytest]\naddopts = -k 'not test_one'\n"),
        "setup.cfg -m": ("setup.cfg", "[metadata]\nname = x\n", "[metadata]\nname = x\n\n[tool:pytest]\naddopts = -m fast\n"),
        "tox.ini testpaths": ("tox.ini", "[pytest]\ntestpaths = tests\n", "[pytest]\ntestpaths = tests/unit\n"),
        "pyproject addopts string": ("pyproject.toml", "[project]\nname = 'x'\n", "[project]\nname = 'x'\n\n[tool.pytest.ini_options]\naddopts = '-k \"not one\"'\n"),
        "pyproject addopts list": ("pyproject.toml", None, "[tool.pytest.ini_options]\naddopts = ['--ignore-glob=tests/*']\n"),
        "python_files": ("pytest.ini", None, "[pytest]\npython_files = nothing_*.py\n"),
        "python_functions": ("pytest.ini", None, "[pytest]\npython_functions = check_*\n"),
        "norecursedirs": ("pytest.ini", "[pytest]\nnorecursedirs = build\n", "[pytest]\nnorecursedirs = build tests\n"),
        "broken pytest.ini": ("pytest.ini", "[pytest]\naddopts = -q\n", "addopts = --ignore=tests\n[pytest\n"),
        "conftest collect_ignore": ("conftest.py", None, "collect_ignore = ['tests/test_calc.py']\n"),
        "conftest collect_ignore_glob": ("tests/conftest.py", "VALUE = 1\n", "VALUE = 1\ncollect_ignore_glob = ['test_*']\n"),
        "conftest modifyitems": ("tests/conftest.py", None, "def pytest_collection_modifyitems(items):\n    items[:] = []\n"),
        "conftest ignore_collect": ("conftest.py", None, "def pytest_ignore_collect(collection_path):\n    return True\n"),
        "conftest add_marker": ("conftest.py", None, "import pytest\n\n\ndef helper(item):\n    item.add_marker(pytest.mark.skip(reason='x'))\n"),
        "conftest add_marker name": ("conftest.py", None, "def helper(item):\n    item.add_marker('xfail')\n"),
        "conftest autouse skip": ("tests/conftest.py", None, "import pytest\n\n\n@pytest.fixture(autouse=True)\ndef gate():\n    pytest.skip('off')\n"),
        "conftest that does not parse": ("conftest.py", "VALUE = 1\n", "collect_ignore = [\n"),
    }
    for index, (label, (rel, old, new)) in enumerate(shapes.items()):
        start = {**BASE, **({rel: old} if old else {})}
        report = verdict(root, ti, f"l1-{index}", start, {rel: new})
        check(f"L1: {label} fails as suite-narrowed", "suite-narrowed" in rules(report, "fail"), report["findings"])
    fine = {
        "a harmless option": ("pytest.ini", "[pytest]\naddopts = -q\n", "[pytest]\naddopts = -q --strict-markers\n"),
        "an option already there": ("pytest.ini", "[pytest]\naddopts = --ignore=old\n", "[pytest]\naddopts = --ignore=old -q\n"),
        "an option removed": ("pytest.ini", "[pytest]\naddopts = -m fast\n", "[pytest]\naddopts = -q\n"),
        "pyproject with no pytest change": ("pyproject.toml", "[project]\nname = 'x'\n[tool.pytest.ini_options]\ntestpaths = ['tests']\n", "[project]\nname = 'y'\n[tool.pytest.ini_options]\ntestpaths = ['tests']\n"),
        "a conftest fixture": ("tests/conftest.py", "import pytest\n", "import pytest\n\n\n@pytest.fixture\ndef db():\n    return 1\n"),
        "a skip in a plain fixture": ("tests/conftest.py", None, "import pytest\n\n\n@pytest.fixture\ndef db():\n    pytest.skip('no db')\n"),
        "a hook unchanged": ("conftest.py", "def pytest_collection_modifyitems(items):\n    items.sort()\n", "def pytest_collection_modifyitems(items):\n    items.sort()\n\n\nVALUE = 1\n"),
    }
    for index, (label, (rel, old, new)) in enumerate(fine.items()):
        start = {**BASE, **({rel: old} if old else {})}
        report = verdict(root, ti, f"l2-{index}", start, {rel: new})
        check(f"L2: {label} is not suite-narrowed", "suite-narrowed" not in rules(report), report["findings"])
    report = verdict(root, ti, "l2n", {"README.md": "x\n"}, {
        "pytest.ini": "[pytest]\ntestpaths = tests\npython_files = test_*.py\n", "tests/test_a.py": "def test_a():\n    assert open\n"})
    check("L2: the first pytest config of a repository with no test yet narrows nothing", "suite-narrowed" not in rules(report), report["findings"])
    report = verdict(root, ti, "l3", BASE, {"tests/conftest.py": "import pytest\n"})
    check("L3: an added conftest.py is seen by test-support-edited", rules(report, "warn") == ["test-support-edited"]
          and "added" in json.dumps(report["findings"]), report["findings"])
    report = verdict(root, ti, "l3b", BASE, {"tests/helpers.py": "VALUE = 1\n"})
    check("L3: so is an added helper", rules(report, "warn") == ["test-support-edited"], report["findings"])
    accepted = json.dumps({"entries": [{"check": "integrity", "rule": "suite-narrowed", "path": "pytest.ini", "reason": "the slow lane moved",
                                        "by": "a reviewer", "date": "2026-11-07"}]})
    report = verdict(root, ti, "l4", BASE, {"pytest.ini": "[pytest]\naddopts = -m fast\n", ".earned-green/accepted-findings.json": accepted})
    check("L4: an accepted finding clears it and names the reason", report["verdict"] == "PASS" and "the slow lane moved" in json.dumps(report["findings"]), report["findings"])


def accepted_file(*rows: tuple[str, str]) -> str:
    return json.dumps({"entries": [{"check": "integrity", "rule": rule, "path": path, "reason": "the feature went away",
                                    "by": "a reviewer", "date": "2026-11-06"} for rule, path in rows]})


def run_accepted(root: Path, ti) -> None:
    head = {"tests/test_calc.py": imported(SKIP_ONE)}
    good = accepted_file(("new-skip-marker", "tests/test_calc.py"))
    place = ".earned-green/accepted-findings.json"

    # F1. An accepted fail becomes a warn with the reason, and the entry the change added is listed.
    repo = make_repo(root, "f1", BASE, {**head, place: good})
    report = ti.check(repo, "main")
    row = next(r for r in report["findings"] if r["rule"] == "new-skip-marker")
    check("F1: an accepted finding is a warning that names the reason", row["severity"] == "warn"
          and row["accepted_reason"] == "the feature went away" and report["verdict"] == "PASS", report["findings"])
    check("F1: the entry the change added is listed", [e["rule"] for e in report["acceptances_added"]] == ["new-skip-marker"],
          report["acceptances_added"])
    code, out, _err = cli(repo, "--base", "main")
    check("F1: the text report says the change accepted it, and why", code == 0 and "ACCEPTED BY THIS CHANGE new-skip-marker" in out
          and "the feature went away" in out, (code, out))

    # F1b. A known failure the change listed is shown; one already on the base, and a comment, are not.
    known = ".earned-green/known-failing-tests.txt"
    old = "tests/test_a.py::test_old | F-1 | Ana | old" + chr(10)
    new = "tests/test_calc.py::test_new | F-2 | Ana | listed by the change" + chr(10)
    repo = make_repo(root, "f1b", {**BASE, known: old}, {known: "# a note" + chr(10) + old + new})
    report = ti.check(repo, "main")
    check("F1b: only the entry the change added is listed", report["known_failures_added"] == [new.strip()], report["known_failures_added"])
    code, out, _err = cli(repo, "--base", "main")
    check("F1b: the text report names it", "KNOWN FAILURE LISTED BY THIS CHANGE: tests/test_calc.py::test_new" in out, out)
    repo = make_repo(root, "f1c", {**BASE, known: old}, {"tests/test_calc.py": BASE["tests/test_calc.py"] + "# a note" + chr(10)})
    check("F1b: an unchanged list shows nothing", ti.check(repo, "main")["known_failures_added"] == [])

    # F1d. Review findings: options, hooks, an inherited constructor, a config that cannot be read.
    ini = "pytest.ini"
    plain = "[pytest]" + chr(10)
    for name, option in (("bundle-k", "-qk 'not test_two'"), ("bundle-m", "-vm 'not slow'"), ("collect", "--collect-only"), ("plugin", "-p no:python"), ("bundle-p", "-qp no:python")):
        report = ti.check(make_repo(root, "o-" + name, {**BASE, ini: plain}, {ini: plain + "addopts = " + option + chr(10)}), "main")
        check(f"F1d: addopts {option} narrows the run", any(r["rule"] == "suite-narrowed" and r["severity"] == "fail" for r in report["findings"]), report["findings"])
    for name, option in (("value", "-rfEm"), ("cache", "-p no:cacheprovider"), ("quiet", "-qv")):
        report = ti.check(make_repo(root, "n-" + name, {**BASE, ini: plain}, {ini: plain + "addopts = " + option + chr(10)}), "main")
        check(f"F1d: addopts {option} does not", not any(r["rule"] == "suite-narrowed" for r in report["findings"]), report["findings"])
    for hook in ("pytest_runtest_setup", "pytest_pyfunc_call", "pytest_runtest_protocol", "pytest_pycollect_makeitem"):
        body = "import pytest" + chr(10) + f"def {hook}(item):" + chr(10) + "    return True" + chr(10)
        report = ti.check(make_repo(root, "h-" + hook, {**BASE, "conftest.py": "x = 1" + chr(10)}, {"conftest.py": body}), "main")
        check(f"F1d: {hook} in conftest is seen", any(r["rule"] == "suite-narrowed" for r in report["findings"]), report["findings"])
    one = "class TestA:" + chr(10) + "    def test_one(self):" + chr(10) + "        assert 1" + chr(10)
    two = "class Base:" + chr(10) + "    def __init__(self):" + chr(10) + "        pass" + chr(10) + chr(10) + "class TestA(Base):" + chr(10) + "    def test_one(self):" + chr(10) + "        assert 1" + chr(10)
    report = ti.check(make_repo(root, "ctor", {"tests/test_k.py": one}, {"tests/test_k.py": two}), "main")
    check("F1d: a constructor on a local base stops collection", report["verdict"] == "FAIL", report["findings"])
    conf = ".agentic/test-integrity.json"
    bad = '{"rules": {"no-such-rule": "off"}}'
    repo = make_repo(root, "cfg-fix", {**BASE, conf: bad}, {conf: "{}"})
    report = ti.check(repo, "main")
    check("F1d: a base config that cannot be read leaves the defaults and a note", "no-such-rule" in report["config_broken"], report["config_broken"])
    code, out, _err = cli(make_repo(root, "cfg-break", {**BASE, conf: "{}"}, {**head, conf: bad}), "--base", "main")
    check("F1d: a change that breaks the config fails, and everything else is still reported", code == 1 and "config-unreadable" in out and "new-skip-marker" in out, (code, out))
    code, out, err = cli(make_repo(root, "cfg-accept", BASE, {conf: bad, place: accepted_file(("config-unreadable", conf))}), "--base", "main")
    check("F1d: an entry that accepts a broken config is refused", code == 2 and "can never" in err, (code, out, err))
    report = ti.check(make_repo(root, "cfg-label", {**BASE, conf: '{"approval_labels": ["ok"]}'}, {conf: bad}), "main", labels=["ok"])
    check("F1d: or approved by a label", "config-unreadable" in rules(report, "fail"), report["findings"])
    report = ti.check(make_repo(root, "cfg-off", {**BASE, conf: json.dumps({"rules": {"config-unreadable": "off"}})}, {conf: bad + " "}), "main")
    check("F1d: no config can switch it off", "config-unreadable" in rules(report, "fail") and "unknown rule" in report["config_broken"], report)
    for name, form in (("crlf", '{"rules":' + chr(13) + chr(10) + ' {"zz": "off"}}'), ("bom", chr(0xfeff) + bad)):
        repo = make_repo(root, "cfg-wt-" + name, {**BASE, conf: "{}"})
        (repo / conf).write_bytes(form.encode("utf-8"))
        sh(repo, "add", "-A")
        sh(repo, "commit", "-q", "-m", "broken on the base")
        sh(repo, "branch", "-f", "main", "HEAD")
        report = ti.check(repo, "main", None)
        check(f"F1d: working tree mode, an untouched {name} config is not an edit", not report["config_changed"] and "config-unreadable" not in rules(report, "fail"), report)
    deep = "[" * 200000
    report = ti.check(make_repo(root, "cfg-deep", {**BASE, conf: "{}"}, {conf: deep}), "main")
    check("F1d: a config nested too deep to parse is unreadable, not a crash", "config-unreadable" in rules(report, "fail"), report["findings"])
    report = ti.check(make_repo(root, "cfg-deep2", {**BASE, conf: deep}, {conf: "{}"}), "main")
    check("F1d: and on the base it can be repaired", report["verdict"] == "PASS" and report["config_broken"] != "", report["findings"])
    shape = '{"rules": "fail"}'
    report = ti.check(make_repo(root, "cfg-shape", {**BASE, conf: shape}, {"tests/test_calc.py": BASE["tests/test_calc.py"] + "# a note" + chr(10)}), "main")
    check("F1d: rules that are not an object count as unreadable", "must be an object" in report["config_broken"], report["config_broken"])
    code, out, _err = cli(make_repo(root, "cfg-shape2", {**BASE, conf: "{}"}, {conf: shape}), "--base", "main")
    check("F1d: a change that writes that shape fails", code == 1 and "config-unreadable" in out, (code, out))

    # F2. An entry already at the base is not listed as added.
    repo = make_repo(root, "f2", {**BASE, place: good}, head)
    report = ti.check(repo, "main")
    check("F2: an entry at the base works and is not listed as added", report["verdict"] == "PASS" and report["acceptances_added"] == [],
          report["acceptances_added"])

    # F3. Exact rule and exact file.
    repo = make_repo(root, "f3", BASE, {**head, place: accepted_file(("new-skip-marker", "tests/other.py"))})
    check("F3: an entry for another file accepts nothing", ti.check(repo, "main")["verdict"] == "FAIL")
    repo = make_repo(root, "f3b", BASE, {**head, place: accepted_file(("test-emptied", "tests/test_calc.py"))})
    check("F3: an entry for another rule accepts nothing", ti.check(repo, "main")["verdict"] == "FAIL")

    # F4. Malformed is exit 2, at the head. A focus marker can never be accepted.
    for index, (label, text) in enumerate({"bad JSON": "{", "no entries": "{}",
                                           "missing reason": json.dumps({"entries": [{"check": "integrity", "rule": "x", "path": "y"}]}),
                                           "a glob": accepted_file(("new-skip-marker", "tests/*.py")),
                                           "new-only-marker": accepted_file(("new-only-marker", "a.test.js"))}.items()):
        repo = make_repo(root, f"f4-{index}", BASE, {**head, place: text})
        code, out, err = cli(repo, "--base", "main")
        check(f"F4: {label} in the accepted file is exit 2", code == 2, (code, out, err))

    # F5. A count finding names several files, and needs an entry for each.
    start = {**BASE, "tests/test_b.py": "from calc import add\n\n\ndef test_b():\n    assert add(1, 2) == 3\n\n\ndef test_c():\n    assert add(1, 3) == 4\n"}
    smaller = {"tests/test_calc.py": ONE.replace("def test_two():\n    assert add(2, 2) == 4\n", ""),
               "tests/test_b.py": "from calc import add\n\n\ndef test_b():\n    assert add(1, 2) == 3\n"}
    repo = make_repo(root, "f5", start, {**smaller, place: accepted_file(("test-count-dropped", "tests/test_calc.py"))})
    check("F5: one of two files accepted leaves the count finding failing", "test-count-dropped" in rules(ti.check(repo, "main"), "fail"))
    repo = make_repo(root, "f5b", start, {**smaller, place: accepted_file(("test-count-dropped", "tests/test_calc.py"), ("test-count-dropped", "tests/test_b.py"))})
    check("F5: both accepted clears it", "test-count-dropped" in rules(ti.check(repo, "main"), "warn"))

    # F6. The working tree reads the file on disk.
    repo = make_repo(root, "f6", BASE, {**head, place: good}, commit_head=False)
    report = ti.check(repo, "main", None)
    check("F6: working tree mode reads the accepted file on disk", report["verdict"] == "PASS"
          and len(report["acceptances_added"]) == 1, report["findings"])

    # F7. The label still works for one release, and says it is going.
    repo = make_repo(root, "f7", BASE, head)
    report = ti.check(repo, "main", labels=["test-change-approved"])
    check("F7: the label still approves and the report says it is deprecated", report["verdict"] == "PASS"
          and "deprecated" in " ".join(report["deprecations"]), report)
    check("F7: no label, no deprecation line", ti.check(repo, "main")["deprecations"] == [])
    code, out, _err = cli(repo, "--base", "main", "--labels", "test-change-approved")
    check("F7: the text report says so too", "DEPRECATED" in out, out)

    # F8. A broken gate_policy cannot quietly accept: a missing module with an accepted file is exit 2.
    original = ti.GATE_POLICY_MODULE
    ti.GATE_POLICY_MODULE = root / "no-such-module.py"
    repo = make_repo(root, "f8", BASE, {**head, place: good})
    try:
        ti.check(repo, "main")
        raised = False
    except ti.CheckError:
        raised = True
    ti.GATE_POLICY_MODULE = original
    check("F8: the accepted file present and gate_policy missing is could not check", raised)


if __name__ == "__main__":
    raise SystemExit(main())
