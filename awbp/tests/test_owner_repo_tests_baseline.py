#!/usr/bin/env python3
"""Repo tests count as an oracle only against a BASELINE (owner decision, 2026-09-28).

issue-awbp-oracle-plan-data-marker, open part: oracle_plan marked `repo-tests`
available, rank 4, whenever test files existed, even when `awbp init` had just
found the suite red. A suite that is red before the agent starts cannot say
whether the agent's work is right, and a verdict of STRONG on it was a green
nobody earned.

The rule these checks pin:

    awbp init records per-test baseline results in .agentic/project.json
    (test.baseline_run.per_test: passing and failing ids, or "per-test results
    unavailable"), wherever the runner's own output names its tests.

    oracle_plan then counts repo-tests only for the tests green at baseline:
      all green                 counted, STRONG allowed
      some red                  counted for the green ones; the red are NAMED,
                                "red at baseline: not an oracle for this task
                                unless fixing them IS the task"
      all red / red + unknown   not counted, never STRONG on repo-tests alone
      never ran                 not available
      no baseline recorded      not counted until awbp init records one

    python -B awbp/tests/test_owner_repo_tests_baseline.py

Three of these checks run a real pytest (all green, some red, pytest with no
tests). When `<this interpreter> -m pytest` cannot run here (not installed, or a
dependency such as pygments missing), they are not run and one "SKIP: <reason>"
line says so; every other check still runs (awbp/tests/run_all.py reports SKIP).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))

import awbp            # noqa: E402
import oracle_plan     # noqa: E402
import project_detect  # noqa: E402

PASS, FAIL = [], []
RED_LINE = "red at baseline: not an oracle for this task unless fixing them IS the task"


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:300] if detail else ''}")


def write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


# ── helpers ───────────────────────────────────────────────────────────────────
def init(repo: Path, verify: bool = True) -> dict:
    return project_detect.init(repo, verify=verify)


def per_test(project: dict) -> dict:
    return ((project.get("test") or {}).get("baseline_run") or {}).get("per_test") or {}


def plan(repo: Path) -> dict:
    oracle_plan._NESTED_CACHE.clear()
    return oracle_plan.plan(repo)


def row_of(result: dict) -> dict:
    return next((r for r in result["sources"] if r["source"] == "repo-tests"), {})


def counted(row: dict) -> bool:
    return bool(row.get("counts_as_oracle", row.get("available")))


def state(row: dict) -> str:
    return str((row.get("baseline") or {}).get("state"))


def cli_init(repo: Path) -> tuple[int, str]:
    completed = subprocess.run(
        [sys.executable, "-B", str(AWBP / "awbp.py"), "--workspace", str(repo), "init"],
        text=True, capture_output=True, encoding="utf-8", errors="replace",
        env={**os.environ, "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=300)
    return completed.returncode, completed.stdout + completed.stderr


def run_task(repo: Path, text: str = "tidy the parser") -> tuple[int, str]:
    """awbp task in-process, with the routing/snapshot step stubbed out: this
    exercises only what awbp task does with the oracle plan."""
    args = awbp.build_parser().parse_args(["--workspace", str(repo), "task", text])
    original = awbp.run_step
    awbp.run_step = lambda script, arguments: 0
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            code = args.handler(awbp.Context(repo), args)
    finally:
        awbp.run_step = original
    return code, buffer.getvalue()


@contextlib.contextmanager
def detected_as(command: list[str], runner: str):
    """Make awbp init detect a given test command (for runners this host lacks)."""
    original = project_detect.detect_test_command
    project_detect.detect_test_command = lambda root: {
        "command": list(command), "runner": runner, "evidence": "set by the test"}
    try:
        yield
    finally:
        project_detect.detect_test_command = original


PYTEST_GREEN = "def test_one():\n    assert 1\n\ndef test_two():\n    assert 2\n"
PYTEST_SOME_RED = PYTEST_GREEN + "\ndef test_bad():\n    assert 1 == 2\n"


def pytest_repo(root: Path, name: str, body: str) -> Path:
    repo = root / name
    write(repo / "pytest.ini", "[pytest]\naddopts = -p no:cacheprovider\n")
    write(repo / "tests" / "test_a.py", body)
    return repo


def pytest_missing() -> str:
    """Why pytest cannot run here, or "" when it can. awbp init runs the detected
    `python3 -m pytest` as THIS interpreter (project_detect.portable_command), so the
    probe is that interpreter running `-m pytest --version` in this environment."""
    try:
        done = subprocess.run([sys.executable, "-B", "-m", "pytest", "--version"], text=True,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=120,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    except (OSError, subprocess.SubprocessError) as error:
        return f"{type(error).__name__}: {error}"
    if done.returncode == 0:
        return ""
    last = next((line.strip() for line in reversed((done.stdout + done.stderr).splitlines()) if line.strip()),
                "no output")
    return f"exit {done.returncode}: {last[:200]}"


# ── 1. all green ──────────────────────────────────────────────────────────────
def test_all_green(root: Path) -> None:
    repo = pytest_repo(root, "all-green", PYTEST_GREEN)
    project = init(repo)
    per = per_test(project)
    check("all green: per-test results are recorded", per.get("available") is True, per)
    check("all green: both passing tests are named",
          {"tests/test_a.py::test_one", "tests/test_a.py::test_two"} <= set(per.get("passing") or []),
          per.get("passing"))
    check("all green: no failing test is named", per.get("failing") == [], per.get("failing"))
    check("all green: the stored test command is unchanged (compatible)",
          project["test"]["command"] == ["python3", "-m", "pytest", "-q"], project["test"]["command"])
    on_disk = json.loads((repo / ".agentic" / "project.json").read_text(encoding="utf-8"))
    check("all green: per-test results are in .agentic/project.json under baseline_run",
          per_test(on_disk).get("passing") == per.get("passing"))
    result = plan(repo)
    row = row_of(result)
    check("all green: repo-tests available and counted", row.get("available") is True and counted(row), row)
    check("all green: baseline state is green", state(row) == "green", row.get("baseline"))
    check("all green: verdict is STRONG", result["verdict"] == "STRONG", result["verdict"])
    check("all green: the old output fields are still there",
          all(k in row for k in ("source", "available", "evidence", "near_misses", "declared_patterns", "how"))
          and all(k in result for k in ("verdict", "strongest_available", "independence_ceiling", "advice",
                                        "sources", "truncated", "walk")))
    check("all green: evidence still starts with the test-file count",
          row.get("evidence", "").split()[0] == "1", row.get("evidence"))


# ── 2. some red: named, and excluded ─────────────────────────────────────────
def test_some_red(root: Path) -> None:
    repo = pytest_repo(root, "some-red", PYTEST_SOME_RED)
    code, output = cli_init(repo)
    check("some red: awbp init still refuses Ready on a red suite", code != 0, f"exit {code}")
    check("some red: awbp init reports per-test counts in one line", "2 green, 1 red" in output,
          output[-600:])
    check("some red: awbp init names the red test", "tests/test_a.py::test_bad" in output, output[-600:])
    check("some red: awbp init says the green ones still count", "still count as an oracle" in output,
          output[-600:])
    project = json.loads((repo / ".agentic" / "project.json").read_text(encoding="utf-8"))
    per = per_test(project)
    check("some red: the failing test is recorded", per.get("failing") == ["tests/test_a.py::test_bad"],
          per.get("failing"))
    check("some red: the passing tests are recorded",
          sorted(per.get("passing") or []) == ["tests/test_a.py::test_one", "tests/test_a.py::test_two"],
          per.get("passing"))
    result = plan(repo)
    row = row_of(result)
    check("some red: repo-tests counted (for the green tests)", row.get("available") is True and counted(row),
          row)
    check("some red: the red test is named separately",
          row.get("red_at_baseline") == ["tests/test_a.py::test_bad"], row.get("red_at_baseline"))
    check("some red: the red test is excluded from the green set",
          "tests/test_a.py::test_bad" not in (row.get("green_at_baseline") or [])
          and len(row.get("green_at_baseline") or []) == 2, row.get("green_at_baseline"))
    check("some red: verdict may be STRONG on the green tests", result["verdict"] == "STRONG",
          result["verdict"])
    rendered = oracle_plan.render(result)
    check("some red: the report says red tests are not an oracle", RED_LINE in rendered, rendered[-700:])
    check("some red: the report names the red test", "tests/test_a.py::test_bad" in rendered)
    code, output = run_task(repo)
    check("some red: awbp task prints the red-at-baseline line", RED_LINE in output, output[-800:])
    check("some red: awbp task names the red test", "tests/test_a.py::test_bad" in output)
    saved = json.loads((repo / ".agentic" / "oracle-plan.json").read_text(encoding="utf-8"))
    check("some red: oracle-plan.json carries the baseline",
          (saved.get("repo_tests_baseline") or {}).get("state") == "partly-red", saved.get("repo_tests_baseline"))


# ── 3. all red ────────────────────────────────────────────────────────────────
def test_all_red(root: Path) -> None:
    repo = root / "all-red"
    write(repo / "tests" / "test_u.py",
          "import unittest\n\nclass T(unittest.TestCase):\n"
          "    def test_bad(self):\n        self.assertEqual(1, 2)\n\n"
          "    def test_err(self):\n        raise RuntimeError('boom')\n")
    project = init(repo)
    per = per_test(project)
    check("all red: per-test results are recorded", per.get("available") is True, per)
    check("all red: no passing test", per.get("passing") == [], per.get("passing"))
    check("all red: both failing tests are named",
          sorted(per.get("failing") or []) == ["test_u.T.test_bad", "test_u.T.test_err"], per.get("failing"))
    result = plan(repo)
    row = row_of(result)
    check("all red: repo-tests is not available", row.get("available") is False, row)
    check("all red: repo-tests is not counted", not counted(row))
    check("all red: baseline state is all-red", state(row) == "all-red", row.get("baseline"))
    check("all red: verdict is not STRONG", result["verdict"] != "STRONG", result["verdict"])
    rendered = oracle_plan.render(result)
    check("all red: the report names the red tests",
          "test_u.T.test_bad" in rendered and RED_LINE in rendered, rendered[-700:])
    code, output = cli_init(repo)
    check("all red: awbp init says none counts", "none counts as an oracle" in output, output[-500:])
    code, output = run_task(repo)
    record = json.loads((repo / ".agentic" / "execution-strategy.json").read_text(encoding="utf-8"))
    signals = " ".join((record.get("proposal") or {}).get("signals") or [])
    check("all red: awbp task does not hand repo-tests to the strategy as a rank-4 oracle",
          "rank-4 oracle" not in signals, signals)


# ── 4. runner missing ─────────────────────────────────────────────────────────
def test_runner_missing(root: Path) -> None:
    repo = root / "runner-missing"
    write(repo / "tests" / "test_a.py", "def test_a():\n    assert 1\n")
    with detected_as(["python3", "-m", "w2a_no_such_runner_q7"], "pytest"):
        project = init(repo)
    run = project["test"].get("baseline_run") or {}
    check("runner missing: recorded as never ran", run.get("ran") is False and run.get("runner_missing") is True,
          run)
    per = per_test(project)
    check("runner missing: per-test results unavailable",
          per.get("available") is False and "per-test results unavailable" in str(per.get("reason")), per)
    result = plan(repo)
    row = row_of(result)
    check("runner missing: repo-tests is not available", row.get("available") is False, row)
    check("runner missing: baseline state is not-run", state(row) == "not-run", row.get("baseline"))
    check("runner missing: evidence says the suite never ran", "never ran" in row.get("evidence", ""),
          row.get("evidence"))
    check("runner missing: verdict is not STRONG", result["verdict"] != "STRONG", result["verdict"])

    # A repo where awbp init found no test command at all has also never run.
    bare = root / "no-command"
    write(bare / "spec" / "api_test.rb", "puts 1\n")
    init(bare)
    row = row_of(plan(bare))
    check("no test command: repo-tests is not available", row.get("available") is False, row)


# ── 5. per-test parsing unavailable ───────────────────────────────────────────
def test_per_test_unavailable(root: Path) -> None:
    red = root / "custom-red"
    write(red / "tests" / "test_a.py", "def test_a():\n    assert 1\n")
    write(red / "run_tests.py", "import sys\nprint('something broke')\nsys.exit(1)\n")
    with detected_as(["python3", "run_tests.py"], "custom"):
        project = init(red)
    per = per_test(project)
    check("unparsed red: per-test results unavailable",
          per.get("available") is False and "per-test results unavailable" in str(per.get("reason")), per)
    result = plan(red)
    row = row_of(result)
    check("unparsed red: repo-tests is not counted", not counted(row), row)
    check("unparsed red: verdict is not STRONG", result["verdict"] != "STRONG", result["verdict"])
    check("unparsed red: evidence says per-test results are unavailable",
          "per-test results unavailable" in row.get("evidence", ""), row.get("evidence"))
    check("unparsed red: baseline state is red-unknown", state(row) == "red-unknown", row.get("baseline"))

    green = root / "custom-green"
    write(green / "tests" / "test_a.py", "def test_a():\n    assert 1\n")
    write(green / "run_tests.py", "print('all fine')\n")
    with detected_as(["python3", "run_tests.py"], "custom"):
        project = init(green)
    check("unparsed green: per-test results unavailable", per_test(project).get("available") is False)
    row = row_of(plan(green))
    check("unparsed green: a green exit still counts (every test passed)", counted(row) and state(row) == "green",
          row.get("baseline"))


def test_pytest_no_tests(root: Path) -> None:
    empty = pytest_repo(root, "pytest-empty", "x = 1\n")
    project = init(empty)
    per = per_test(project)
    check("pytest with no tests: red run naming no test is per-test unavailable",
          per.get("available") is False, per)
    result = plan(empty)
    check("pytest with no tests: verdict is not STRONG", result["verdict"] != "STRONG", result["verdict"])


# ── 6. no baseline recorded ───────────────────────────────────────────────────
def test_no_baseline_recorded(root: Path) -> None:
    repo = pytest_repo(root, "never-initialised", PYTEST_GREEN)
    result = plan(repo)
    row = row_of(result)
    check("no baseline: the row is still reported (test files exist)", row.get("available") is True, row)
    check("no baseline: not counted as an oracle", not counted(row), row)
    check("no baseline: verdict is not STRONG on repo-tests alone", result["verdict"] != "STRONG",
          result["verdict"])
    check("no baseline: evidence says to run awbp init", "awbp init" in row.get("evidence", ""),
          row.get("evidence"))
    init(repo, verify=False)
    row = row_of(plan(repo))
    check("--no-verify: still not counted", not counted(row) and state(row) == "not-recorded",
          row.get("baseline"))
    code, output = run_task(repo)
    record = json.loads((repo / ".agentic" / "execution-strategy.json").read_text(encoding="utf-8"))
    signals = " ".join((record.get("proposal") or {}).get("signals") or [])
    check("--no-verify: awbp task does not hand uncounted repo-tests to the strategy as rank 4",
          "rank-4 oracle" not in signals, signals)
    check("--no-verify: awbp task tells the reader to run awbp init", "awbp init" in output, output[-500:])


# ── 7. the parsers, on each runner's own output ───────────────────────────────
def test_parsers() -> None:
    parse = project_detect.parse_per_test

    def ids(result: dict) -> tuple[list, list]:
        return sorted(result.get("passing") or []), sorted(result.get("failing") or [])

    pytest_out = ("=================================== PASSES ====\n___ test_ok ___\nPASSED fake line\n"
                  "=========================== short test summary info ===========================\n"
                  "PASSED tests/test_a.py::test_ok\nPASSED tests/test_a.py::test_p[1]\n"
                  "SKIPPED [1] tests\\test_a.py:9: no\n"
                  "FAILED tests/test_a.py::test_bad - assert 1 == 2\n"
                  "ERROR tests/test_b.py - ModuleNotFoundError: No module named 'x'\n"
                  "2 failed, 2 passed, 1 skipped in 0.10s\n")
    got = parse(["python3", "-m", "pytest", "-q"], pytest_out, 1)
    check("pytest: summary lines parsed, captured output ignored",
          ids(got) == (["tests/test_a.py::test_ok", "tests/test_a.py::test_p[1]"],
                       ["tests/test_a.py::test_bad", "tests/test_b.py"]), got)

    unittest_old = ("test_a (tests.test_x.T) ... ok\ntest_b (tests.test_x.T) ... FAIL\n\n"
                    "======================================================================\n"
                    "FAIL: test_b (tests.test_x.T)\n------------------------------------------\n")
    got = parse(["python3", "-m", "unittest", "discover", "-s", "tests"], unittest_old, 1)
    check("unittest (pre-3.11 names): ids normalised",
          ids(got) == (["tests.test_x.T.test_a"], ["tests.test_x.T.test_b"]), got)
    unittest_new = ("test_bad (test_u.T.test_bad) ... FAIL\ntest_ok (test_u.T.test_ok)\nDoc line. ... ok\n"
                    "test_sub (test_u.T.test_sub) ... \n  test_sub (test_u.T.test_sub) (i=1) ... FAIL\n\n"
                    "FAIL: test_bad (test_u.T.test_bad)\nFAIL: test_sub (test_u.T.test_sub) (i=1)\n")
    got = parse(["python3", "-m", "unittest", "discover", "-s", "tests", "-v"], unittest_new, 1)
    check("unittest (3.11 names, docstrings, subtests)",
          ids(got) == (["test_u.T.test_ok"], ["test_u.T.test_bad", "test_u.T.test_sub"]), got)

    tap = ("TAP version 13\n# Subtest: adds\nok 1 - adds\n  ---\n  duration_ms: 0.6\n  ...\n"
           "# Subtest: fails\nnot ok 2 - fails\n  ---\n  error: |-\n    ok 9 - not a result\n  ...\n"
           "# Subtest: suite\n    # Subtest: inner ok\n    ok 1 - inner ok\n"
           "    # Subtest: inner bad\n    not ok 2 - inner bad\n    1..2\nnot ok 3 - suite\n"
           "# Subtest: skipped\nok 4 - skipped # SKIP\n1..4\n# tests 5\n# pass 2\n")
    got = parse(["node", "--test", "a.test.js"], tap, 1)
    check("node TAP: nested names, YAML blocks and SKIP handled",
          ids(got) == (["adds", "suite > inner ok"], ["fails", "suite", "suite > inner bad"]), got)
    spec = ("✔ adds (0.79ms)\n✖ fails (0.87ms)\n▶ suite\n  ✔ inner ok (0.1ms)\n"
            "✖ failing tests:\n\ntest at a.test.js:4:1\n✖ fails (0.87ms)\n")
    got = parse(["node", "--test", "a.test.js"], spec, 1)
    check("node spec reporter: marks parsed, summary header ignored",
          ids(got) == (["adds", "inner ok"], ["fails"]), got)
    jest = ("PASS src/a.test.js\nFAIL src/b.test.js (1.2 s)\n  math\n    ✓ adds (2 ms)\n"
            "    ✕ fails (3 ms)\n")
    got = parse(["npm", "test", "--silent"], jest, 1)
    check("npm (jest): file and test marks parsed",
          ids(got) == (["adds", "src/a.test.js"], ["fails", "src/b.test.js"]), got)

    go = ("=== RUN   TestA\n--- PASS: TestA (0.00s)\n=== RUN   TestB\n    b_test.go:5: boom\n"
          "--- FAIL: TestB (0.00s)\n=== RUN   TestC\n--- PASS: TestC (0.00s)\n"
          "    --- PASS: TestC/sub (0.00s)\nFAIL\nFAIL\texample.com/m\t0.002s\n"
          "=== RUN   TestD\n--- PASS: TestD (0.00s)\nPASS\nok  \texample.com/n\t0.001s\n"
          "# example.com/broken\nbroken/x.go:3:1: syntax error\nFAIL\texample.com/broken [build failed]\n"
          "?   \texample.com/empty\t[no test files]\n")
    got = parse(["go", "test", "-v", "./..."], go, 1)
    check("go test: failing tests and a failed build are named",
          ids(got) == (["example.com/m.TestA", "example.com/m.TestC", "example.com/m.TestC/sub",
                        "example.com/n.TestD"], ["example.com/broken", "example.com/m.TestB"]), got)
    cargo = ("running 3 tests\ntest tests::a ... ok\ntest tests::b ... FAILED\ntest tests::c ... ignored\n"
             "\ntest result: FAILED. 1 passed; 1 failed; 1 ignored\n")
    got = parse(["cargo", "test"], cargo, 101)
    check("cargo test: parsed", ids(got) == (["tests::a"], ["tests::b"]), got)

    got = parse(["dotnet", "test"], "Passed!  - Failed: 0, Passed: 3", 0)
    check("a runner with no parser: per-test results unavailable",
          got.get("available") is False and "per-test results unavailable" in str(got.get("reason")), got)
    got = parse(["python3", "-m", "pytest", "-q"], "=== short test summary info ===\nPASSED t.py::a\n", 1)
    check("a red run that names no failing test: unavailable, not 'all green'",
          got.get("available") is False, got)

    check("baseline command: pytest gets -rA",
          project_detect.baseline_command(["python3", "-m", "pytest", "-q"])
          == ["python3", "-m", "pytest", "-q", "-rA"])
    check("baseline command: unittest gets -v",
          project_detect.baseline_command(["python3", "-m", "unittest", "discover", "-s", "tests"])[-1] == "-v")
    check("baseline command: go test gets -v",
          project_detect.baseline_command(["go", "test", "./..."]) == ["go", "test", "-v", "./..."])
    check("baseline command: node --test is unchanged",
          project_detect.baseline_command(["node", "--test", "a.test.js"]) == ["node", "--test", "a.test.js"])


# ── 8. a real node run, where node is installed ───────────────────────────────
def test_real_node(root: Path) -> None:
    if not shutil.which("node"):
        check("node not installed here: real node run skipped", True)
        return
    repo = root / "node-some-red"
    write(repo / "a.test.js",
          "const test = require('node:test');\nconst assert = require('node:assert');\n"
          "test('adds', () => { assert.strictEqual(1 + 1, 2); });\n"
          "test('fails', () => { assert.strictEqual(1, 2); });\n")
    project = init(repo)
    per = per_test(project)
    check("node: per-test results from a real run",
          per.get("passing") == ["adds"] and per.get("failing") == ["fails"], per)
    row = row_of(plan(repo))
    check("node: the red test is named, the green one counts",
          counted(row) and row.get("red_at_baseline") == ["fails"], row.get("baseline"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    # The checks that run a real pytest; without a runnable pytest they would fail on
    # the host (no per-test output at all), not on awbp, so they are skipped and said so.
    needs_pytest = (test_all_green, test_some_red, test_pytest_no_tests)
    missing = pytest_missing()
    if missing:
        print(f"SKIP: pytest cannot run here ({sys.executable} -m pytest --version: {missing}), so the "
              f"{len(needs_pytest)} pytest-backed scenarios (all green, some red, pytest with no tests) were "
              "not run; every other check ran")
    tests = [test for test in (test_all_green, test_some_red, test_all_red, test_runner_missing,
                               test_per_test_unavailable, test_pytest_no_tests, test_no_baseline_recorded,
                               test_parsers, test_real_node)
             if not (missing and test in needs_pytest)]
    with tempfile.TemporaryDirectory(prefix="w2a-baseline-", ignore_cleanup_errors=True) as raw:
        root = Path(raw)
        for test in tests:
            try:
                test(root) if test is not test_parsers else test()
            except Exception as error:     # a missing function is a failure, not a crash
                check(f"{test.__name__} ran to completion", False,
                      f"{type(error).__name__}: {error} | {traceback.format_exc().splitlines()[-3].strip()}")

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
