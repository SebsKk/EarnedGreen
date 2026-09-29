#!/usr/bin/env python3
"""Detect a repository's stack so the harness works on a fresh clone.

The verification loop previously hardcoded `tests/` + `python3 -m unittest`,
which meant it only worked on the shape it was built against. This module makes
`awbp init` real: look at what the repo actually is, record it once in
`.agentic/project.json`, and let every later command read that instead of
guessing.

Detection is evidence-based and ordered by specificity. Nothing is invented: if
no test command can be identified, that is reported as a finding rather than
guessed, because a wrong test command would silently become an always-green
acceptance check - the exact failure class this environment exists to prevent.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True   # an entry point (awbp init runs it): no __pycache__ in the checkout, -B or not
if str(Path(__file__).resolve().parent) not in sys.path:     # flat imports, as every awbp module
    sys.path.insert(0, str(Path(__file__).resolve().parent))

# The test folder names and the python3 rule are shared with the necessity probe,
# the pre-submit gate and the check runner: one definition each, in harness_checks.
from harness_checks import TEST_DIR_NAMES as _TEST_DIR_NAMES, portable_command  # noqa: E402

_EXCLUDED_DIRS = {".git", ".agentic", "node_modules", "__pycache__", ".venv", "venv",
                  "dist", "build", ".next", "target", "bin", "obj"}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _npm_test_script(root: Path) -> str | None:
    """Return the package.json test script, unless it is the npm placeholder."""
    raw = _read(root / "package.json")
    if not raw:
        return None
    try:
        scripts = json.loads(raw).get("scripts") or {}
    except json.JSONDecodeError:
        return None
    script = scripts.get("test")
    if not script or "no test specified" in script:
        return None
    return script


def _node_test_files(root: Path) -> list[str]:
    """*.test.js / *.test.mjs the built-in node runner can execute.

    Listed explicitly rather than passing a glob: `node --test <dir>` differs
    across node versions in what it discovers, and a runner that silently finds
    nothing exits 0 -- an always-green suite, which is the failure this whole
    environment exists to prevent.
    """
    found: list[str] = []
    for pattern in ("**/*.test.js", "**/*.test.mjs"):
        for path in sorted(root.glob(pattern)):
            if any(part in _EXCLUDED_DIRS for part in path.relative_to(root).parts):
                continue
            found.append(path.relative_to(root).as_posix())
    return found


def detect_test_command(root: Path) -> dict[str, Any]:
    """Identify how this repository runs its tests, with the evidence for it."""
    if (root / "pytest.ini").is_file() or (root / "tox.ini").is_file():
        return {"command": ["python3", "-m", "pytest", "-q"], "runner": "pytest", "evidence": "pytest.ini/tox.ini"}
    pyproject = _read(root / "pyproject.toml")
    if "[tool.pytest" in pyproject:
        return {"command": ["python3", "-m", "pytest", "-q"], "runner": "pytest", "evidence": "pyproject.toml [tool.pytest]"}
    if "pytest" in _read(root / "setup.cfg"):
        return {"command": ["python3", "-m", "pytest", "-q"], "runner": "pytest", "evidence": "setup.cfg"}
    if _npm_test_script(root):
        return {"command": ["npm", "test", "--silent"], "runner": "npm", "evidence": f"package.json scripts.test = {_npm_test_script(root)!r}"}
    node_tests = _node_test_files(root)
    if node_tests:
        # Node >=18 ships a test runner, so a JS repo with *.test.js files but no
        # configured runner is still runnable with ZERO dependencies. This is not a
        # corner case: plenty of frontends have no test setup at all, and that is
        # exactly where "looks done, isn't" lives.
        return {"command": ["node", "--test", *node_tests], "runner": "node--test",
                "evidence": f"{len(node_tests)} *.test.js file(s) and node's built-in runner"}
    if (root / "go.mod").is_file():
        return {"command": ["go", "test", "./..."], "runner": "go", "evidence": "go.mod"}
    if (root / "Cargo.toml").is_file():
        return {"command": ["cargo", "test"], "runner": "cargo", "evidence": "Cargo.toml"}
    if any(root.glob("*.sln")) or any(root.glob("*.csproj")):
        return {"command": ["dotnet", "test"], "runner": "dotnet", "evidence": "*.sln/*.csproj"}
    for name in _TEST_DIR_NAMES:
        directory = root / name
        if directory.is_dir() and any(directory.rglob("test_*.py")):
            return {"command": ["python3", "-m", "unittest", "discover", "-s", name],
                    "runner": "unittest", "evidence": f"{name}/ contains test_*.py"}
    if pyproject or any(root.glob("*.py")):
        return {"command": None, "runner": "python", "evidence": "python sources but no recognised test configuration",
                "problem": "no test command could be identified"}
    return {"command": None, "runner": None, "evidence": "no recognised stack",
            "problem": "no test command could be identified"}


def detect_test_dir(root: Path) -> str | None:
    for name in _TEST_DIR_NAMES:
        if (root / name).is_dir():
            return name
    return None


def detect_source_globs(root: Path) -> list[str]:
    """Source globs the symbol sweep and the necessity probe operate over."""
    globs: list[str] = []
    for candidate in ("src", "lib", "app", "pkg"):
        if (root / candidate).is_dir():
            globs.append(f"{candidate}/**")
    if not globs:
        suffixes = {path.suffix for path in root.iterdir() if path.is_file()}
        for suffix in (".py", ".ts", ".tsx", ".js", ".go", ".cs", ".rs"):
            if suffix in suffixes:
                globs.append(f"**/*{suffix}")
    return globs or ["**/*"]


def detect(root: Path) -> dict[str, Any]:
    root = Path(root).resolve()
    test = detect_test_command(root)
    return {
        "schema_version": 1,
        "detected_at_root": root.name,
        "test": test,
        "test_dir": detect_test_dir(root),
        "source_globs": detect_source_globs(root),
        "vcs": "git" if (root / ".git").exists() else None,
    }


def test_command(project: dict[str, Any]) -> list[str]:
    """The one place that knows where the test command lives in project.json.

    Every consumer used to reach into the dict itself, and a consumer that
    guesses the key wrong gets `[]` -- which downstream reads as "no runner" or,
    worse, compiles a suite that runs nothing and is green forever. One accessor,
    one truth, and a wrong key becomes an import error rather than a silent zero.
    """
    return list((project.get("test") or {}).get("command") or [])


def test_evidence(project: dict[str, Any]) -> str:
    return str((project.get("test") or {}).get("evidence") or "")


class UnrunnableCheck(RuntimeError):
    """No invocation for this script is known on this stack. Never guessed:
    a wrong invocation runs nothing, exits 0, and is green forever."""


def check_command(project: dict[str, Any], script: str) -> list[str]:
    """How to execute ONE check script by path, on this repository's stack.

    NOT `test_command(project) + [script]`. The detected test command names the
    repo's OWN test files (`node --test tests/public.test.js`), so appending a
    script would run the public suite alongside the check and make the check's
    verdict depend on it -- an admission gate would then be measuring the repo's
    tests rather than the proposed check.

    Keyed on the script's language rather than the repo's test runner, because a
    check is a standalone program: it must run on its own, and the runner is only
    borrowed when it adds something (pytest's assertion rewriting and reporting).
    """
    runner = str((project.get("test") or {}).get("runner") or "")
    suffix = Path(script).suffix.lower()
    if suffix == ".py":
        if runner == "pytest":
            return ["python3", "-m", "pytest", "-q", script]
        if runner in {"unittest", "python"}:
            # A plain script (incl. a unittest file with `unittest.main()`) runs
            # standalone. `python3 -m unittest <path>` does not accept a path.
            return ["python3", script]
        # NOT a default. `python3 some_pytest_file.py` defines a test function and
        # exits 0 without running it -- green forever, the exact failure this
        # module exists to prevent. An unknown runner is a fact to report.
        raise UnrunnableCheck(
            f"cannot execute the Python check {script!r}: the detected runner is {runner or 'unset'!r}, "
            "and guessing one risks a command that runs nothing and exits 0")
    if suffix in {".mjs", ".js", ".cjs"}:
        if re.search(r"\.(test|spec)\.[cm]?js$", script):
            return ["node", "--test", script]
        return ["node", script]
    raise UnrunnableCheck(
        f"no known way to execute a check script named {script!r} on this stack "
        f"(detected runner: {runner or 'none'})")


_MISSING_RUNNER = re.compile(
    r"No module named (?P<mod>\S+)|is not recognized as|command not found|"
    r"cannot find the path|executable file not found", re.I)


def _invoked_module(command: list[str]) -> str:
    """The module a `python -m <module>` command runs, or '' when it runs none."""
    for index, part in enumerate(command[:-1]):
        if part == "-m":
            return command[index + 1]
    return ""


def _names_the_runner(missing: str, command: list[str]) -> bool:
    """Is a 'No module named X' about the RUNNER, rather than the code under test?

    `python -m pytest` without pytest says "No module named pytest": the runner is
    missing. A test file importing a module that is not there says the same words
    with a different name, and that is a red suite, not a missing runner. Calling
    it "the unittest runner is not installed" (unittest is the standard library)
    was the message that sat directly above a false "Ready".
    """
    return bool(missing) and missing.split(".")[0] == _invoked_module(command).split(".")[0]


def verify_test_command(root: Path, command: list[str], timeout: int = 300) -> dict[str, Any]:
    """Run the detected command once so a broken baseline is known NOW.

    A test command that already fails cannot serve as an acceptance check: it
    would be red before the agent starts and stay red, poisoning the loop with a
    failure the agent did not cause.

    Crucially, a MISSING RUNNER is not a red test suite. `python -m pytest` with
    pytest uninstalled exits 1 exactly like a failing test, and reporting that as
    "your tests are red" is precisely the misleading diagnostic this environment
    exists to prevent. The two are separated here.

    `per_test` records which tests passed and which failed, where the runner's
    own output names them (see parse_per_test). It is parsed from the FULL
    output, never from the 1500-character tail that is stored for reading.
    """
    if not command:
        return {"ran": False, "reason": "no command detected",
                "per_test": _unavailable("the suite did not run")}
    # Every `python3` becomes the interpreter awbp runs on, on every platform: the
    # baseline run must not depend on which python3 happens to be first on PATH.
    resolved = portable_command(command, everywhere=True)
    # RUNNING SOMEBODY'S SUITE IS NOT A READ. On a real repository the baseline run
    # triggered a code-generation step that rewrote four tracked files, and the
    # only reason anyone noticed was a `git status` run for an unrelated purpose
    # afterwards. A tool that touches a stranger's working tree and does not say so
    # is not diagnosing the repo, it is editing it.
    before = _tracked_state(root)
    try:
        completed = subprocess.run(resolved, cwd=root, text=True, capture_output=True,
                                   encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as exc:
        return {"ran": False, "runner_missing": True, "reason": f"runner not installed: {exc}",
                "per_test": _unavailable("the suite did not run (runner not installed)")}
    except subprocess.TimeoutExpired:
        return {"ran": False, "reason": f"timed out after {timeout}s",
                "per_test": _unavailable(f"the suite did not finish (timed out after {timeout}s)")}
    touched = sorted(set(_tracked_state(root)) - set(before))
    output = (completed.stdout + "\n" + completed.stderr).strip()
    # A "No module named X" counts only when X is the runner itself; an import
    # failing inside the suite is a red run and is reported as one.
    match = next((found for found in _MISSING_RUNNER.finditer(output)
                  if not found.group("mod") or _names_the_runner(found.group("mod").strip("'\""), command)),
                 None)
    if match and completed.returncode != 0:
        missing = match.groupdict().get("mod") or command[0]
        return {"ran": False, "runner_missing": True, "missing": missing.strip("'\""),
                "reason": f"the test runner is not installed ({missing.strip(chr(39))})",
                "output_tail": output[-1500:],
                "per_test": _unavailable("the suite did not run (runner not installed)")}
    return {
        "ran": True,
        "exit_code": completed.returncode,
        "green": completed.returncode == 0,
        "output_tail": output[-1500:],
        "working_tree_touched": touched,
        "per_test": parse_per_test(command, completed.stdout + "\n" + completed.stderr,
                                   completed.returncode),
    }


# ── per-test baseline results ──────────────────────────────────────────────────
#
# Owner decision 2026-09-28: repo tests count as an oracle ONLY against a
# baseline. A suite that is red before the agent starts cannot say whether the
# agent's work is right, but the tests inside it that were GREEN still can. So the
# baseline run records, per test, which passed and which failed, wherever the
# runner's own output names them. Where it does not, that is written down as
# "per-test results unavailable" and never guessed: a guessed pass list would put
# a red test back into the oracle.
#
# The flags added below only make the runner NAME its tests (pytest -rA lists
# every outcome, unittest -v and go test -v print one line per test). None of them
# changes which tests run or whether they pass. The stored `test.command` is left
# exactly as detected; the command actually run is recorded as `command_run`.

PER_TEST_UNAVAILABLE = "per-test results unavailable"
PER_TEST_MAX_IDS = 10_000          # per list; `truncated` says when a list was cut
PER_TEST_MAX_ID_CHARS = 300


def _unavailable(why: str) -> dict[str, Any]:
    return {"available": False, "reason": f"{PER_TEST_UNAVAILABLE}: {why}"}


def runner_of(command: list[str]) -> str:
    """Which runner a command invokes, read from the command itself."""
    command = list(command or [])
    if not command:
        return ""
    module = _invoked_module(command)
    exe = Path(command[0]).name.lower()
    for suffix in (".exe", ".cmd", ".bat"):
        if exe.endswith(suffix):
            exe = exe[: -len(suffix)]
    if module == "pytest" or exe in {"pytest", "py.test"}:
        return "pytest"
    if module == "unittest":
        return "unittest"
    if exe == "node" and "--test" in command:
        return "node--test"
    if exe in {"npm", "yarn", "pnpm", "npx", "bun"}:
        return "npm"
    if exe in {"go", "cargo", "dotnet"}:
        return exe
    return ""


def baseline_command(command: list[str]) -> list[str]:
    """The detected command, plus only the flags that make its runner name each test."""
    command = list(command or [])
    runner = runner_of(command)
    if runner == "pytest" and not any(re.fullmatch(r"-r\w+", part) for part in command):
        return command + ["-rA"]
    if runner == "unittest" and not {"-v", "--verbose"} & set(command):
        return command + ["-v"]
    if runner == "go" and len(command) > 1 and command[1] == "test" and "-v" not in command:
        return command[:2] + ["-v"] + command[2:]
    return command


_PYTEST_HEADER = re.compile(r"^=+ short test summary info =+\s*$", re.M)
_PYTEST_LINE = re.compile(r"^(PASSED|FAILED|ERROR|XPASS)\s+(.+?)\s*$")


def _parse_pytest(output: str) -> tuple[list[str], list[str], str]:
    """The `short test summary info` block only. Captured output printed above it
    can contain anything, including a line that reads `PASSED ...`."""
    headers = list(_PYTEST_HEADER.finditer(output))
    if not headers:
        return [], [], "pytest -rA summary"
    passing, failing = [], []
    for line in output[headers[-1].end():].splitlines():
        match = _PYTEST_LINE.match(line)
        if not match:
            continue
        outcome, rest = match.groups()
        test_id = rest.split(" - ", 1)[0].strip()
        (passing if outcome in {"PASSED", "XPASS"} else failing).append(test_id)
    return passing, failing, "pytest -rA summary"


_UT_BLOCK = re.compile(r"^(?:FAIL|ERROR|UNEXPECTED SUCCESS): (\w+) \(([\w.]+)\)", re.M)
_UT_VERBOSE = re.compile(
    r"^(\w+) \(([\w.]+)\)(?:\n[^\n]*?)? \.\.\. "
    r"(ok|FAIL|ERROR|skipped|expected failure|unexpected success)\b", re.M)


def _ut_id(name: str, where: str) -> str:
    # Python 3.11+ prints `test_a (pkg.mod.Class.test_a)`, earlier versions
    # `test_a (pkg.mod.Class)`. Both become `pkg.mod.Class.test_a`.
    return where if where.endswith("." + name) else f"{where}.{name}"


def _parse_unittest(output: str) -> tuple[list[str], list[str], str]:
    passing, failing = [], []
    for name, where, status in _UT_VERBOSE.findall(output):
        if status == "ok":
            passing.append(_ut_id(name, where))
        elif status in {"FAIL", "ERROR", "unexpected success"}:
            failing.append(_ut_id(name, where))
    # The FAIL:/ERROR: blocks are printed with or without -v, and they name a
    # failing subtest whose verbose line carries no status of its own.
    failing += [_ut_id(name, where) for name, where in _UT_BLOCK.findall(output)]
    return passing, failing, "unittest -v"


_TAP_SUBTEST = re.compile(r"^(\s*)# Subtest: (.+?)\s*$")
_TAP_RESULT = re.compile(r"^(\s*)(not ok|ok)\b(?:\s+\d+)?(?:\s+-)?(?:\s+(.*?))?\s*$")
_TAP_DIRECTIVE = re.compile(r"\s+#\s*(SKIP|TODO)\b.*$", re.I)


def _parse_tap(output: str) -> tuple[list[str], list[str], str]:
    """TAP, as node --test prints it when piped. Nested tests are named by their
    chain (`suite > inner`); YAML diagnostic blocks are skipped, since an error
    message can contain a line that reads like a result."""
    passing, failing = [], []
    parents: dict[int, str] = {}
    in_yaml = False
    for line in output.splitlines():
        stripped = line.strip()
        if in_yaml:
            in_yaml = stripped != "..."
            continue
        if stripped == "---":
            in_yaml = True
            continue
        subtest = _TAP_SUBTEST.match(line)
        if subtest:
            depth = len(subtest.group(1))
            parents = {d: n for d, n in parents.items() if d < depth}
            parents[depth] = subtest.group(2)
            continue
        result = _TAP_RESULT.match(line)
        if not result:
            continue
        depth, status, description = len(result.group(1)), result.group(2), result.group(3) or ""
        chain = [parents[d] for d in sorted(parents) if d < depth]
        parents = {d: n for d, n in parents.items() if d < depth}
        if _TAP_DIRECTIVE.search(description):
            continue
        name = description.replace("\\#", "#").strip()
        if not name:
            continue
        (passing if status == "ok" else failing).append(" > ".join(chain + [name]))
    return passing, failing, "TAP"


_DURATION = r"(?:\s+\(\d+(?:\.\d+)?\s*m?s\))"
_MARK_PASS = re.compile(r"^\s*(?:✔|✓|√)\s+(.+?)" + _DURATION + r"?\s*$")
_MARK_FAIL = re.compile(r"^\s*(?:✖|✕|×)\s+(.+?)" + _DURATION + r"?\s*$")
_SPEC_TIMED = re.compile(r"^\s*(✔|✖)\s+(.+?)" + _DURATION + r"\s*$")
_JEST_FILE = re.compile(r"^(PASS|FAIL)\s+(\S+?)(?:\s+\(\d+(?:\.\d+)?\s*m?s\))?\s*$")


def _parse_node_spec(output: str) -> tuple[list[str], list[str], str]:
    """node's spec reporter: `✔ name (0.8ms)` / `✖ name (0.9ms)`. Only timed
    lines are results; `✖ failing tests:` is a heading."""
    passing, failing = [], []
    for line in output.splitlines():
        match = _SPEC_TIMED.match(line)
        if match:
            (passing if match.group(1) == "✔" else failing).append(match.group(2).strip())
    return passing, failing, "node spec reporter"


def _parse_node(output: str) -> tuple[list[str], list[str], str]:
    tap = _parse_tap(output)
    return tap if tap[0] or tap[1] else _parse_node_spec(output)


def _parse_js(output: str) -> tuple[list[str], list[str], str]:
    """npm test: whatever runner the script calls. TAP first; otherwise the
    check marks jest, vitest, mocha and node's spec reporter print, plus jest's
    per-file PASS/FAIL lines."""
    tap = _parse_tap(output)
    if tap[0] or tap[1]:
        return tap
    passing, failing = [], []
    for line in output.splitlines():
        jest_file = _JEST_FILE.match(line)
        if jest_file:
            status, path = jest_file.groups()
            (passing if status == "PASS" else failing).append(path)
            continue
        for pattern, bucket in ((_MARK_PASS, passing), (_MARK_FAIL, failing)):
            match = pattern.match(line)
            if match and not match.group(1).rstrip().endswith(":"):
                bucket.append(match.group(1).strip())
                break
    return passing, failing, "test-runner marks (jest/vitest/mocha/node spec)"


_GO_TEST = re.compile(r"^\s*--- (PASS|FAIL|SKIP): (\S+)")
_GO_PACKAGE = re.compile(r"^(ok|FAIL)\s+(\S+)(?:\s.*)?$")


def _parse_go(output: str) -> tuple[list[str], list[str], str]:
    """go test -v: `--- FAIL: TestX` per test, then `ok|FAIL <package>`. A
    package that FAILS with no failing test named (a build failure, a panic in
    TestMain) is itself named as failing."""
    passing, failing = [], []
    pending: list[tuple[str, str]] = []
    for line in output.splitlines():
        test = _GO_TEST.match(line)
        if test:
            pending.append(test.groups())
            continue
        package = _GO_PACKAGE.match(line)
        if not package:
            continue
        status, name = package.groups()
        for outcome, test_name in pending:
            if outcome != "SKIP":
                (passing if outcome == "PASS" else failing).append(f"{name}.{test_name}")
        if status == "FAIL" and not any(outcome == "FAIL" for outcome, _ in pending):
            failing.append(name)
        elif status == "ok" and not pending:
            passing.append(name)
        pending = []
    for outcome, test_name in pending:
        if outcome != "SKIP":
            (passing if outcome == "PASS" else failing).append(test_name)
    return passing, failing, "go test -v"


_CARGO = re.compile(r"^test (.+?) \.\.\. (ok|FAILED|ignored)\s*$")


def _parse_cargo(output: str) -> tuple[list[str], list[str], str]:
    passing, failing = [], []
    for line in output.splitlines():
        match = _CARGO.match(line)
        if match and match.group(2) != "ignored":
            (passing if match.group(2) == "ok" else failing).append(match.group(1))
    return passing, failing, "cargo test"


_PER_TEST_PARSERS = {"pytest": _parse_pytest, "unittest": _parse_unittest, "node--test": _parse_node,
                     "npm": _parse_js, "go": _parse_go, "cargo": _parse_cargo}


def _unique(ids: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for test_id in ids:
        test_id = test_id.strip()[:PER_TEST_MAX_ID_CHARS]
        if test_id:
            seen.setdefault(test_id, None)
    return list(seen)


def parse_per_test(command: list[str], output: str, returncode: int | None) -> dict[str, Any]:
    """Which tests passed and which failed, from the runner's own output.

    Returns {"available": True, "format", "passing", "failing", "counts",
    "truncated"} or {"available": False, "reason": "per-test results
    unavailable: ..."}. Two outputs are refused rather than trusted: a RED run
    that names no failing test (the parse missed what made it red, so its pass
    list cannot be believed), and a run that names no test at all.
    """
    runner = runner_of(command)
    parser = _PER_TEST_PARSERS.get(runner)
    if parser is None:
        shown = runner or (Path(command[0]).name if command else "none")
        return _unavailable(f"no per-test parser for this runner ({shown})")
    passing, failing, source = parser(output or "")
    failing = _unique(failing)
    red = set(failing)
    # A test named both ways (a subtest failed, a parent line said ok) is red.
    passing = [test_id for test_id in _unique(passing) if test_id not in red]
    if returncode not in (0, None) and not failing:
        return _unavailable(f"the run was red (exit {returncode}) but its output named no failing test")
    if not passing and not failing:
        return _unavailable("the runner's output named no individual test")
    truncated = len(passing) > PER_TEST_MAX_IDS or len(failing) > PER_TEST_MAX_IDS
    return {"available": True, "format": source,
            "passing": passing[:PER_TEST_MAX_IDS], "failing": failing[:PER_TEST_MAX_IDS],
            "counts": {"passing": len(passing), "failing": len(failing)},
            "truncated": truncated}


def per_test_line(per: dict[str, Any]) -> str:
    """One plain line: how many tests were green and red at baseline, and which were red."""
    if not per.get("available"):
        return str(per.get("reason") or PER_TEST_UNAVAILABLE)
    counts = per.get("counts") or {}
    green = counts.get("passing", len(per.get("passing") or []))
    failing = per.get("failing") or []
    red = counts.get("failing", len(failing))
    line = f"{green} green, {red} red at baseline"
    if failing:
        shown = ", ".join(failing[:3])
        line += f" (red: {shown}{f' and {red - 3} more' if red > 3 else ''})"
    return line


def _tracked_state(root: Path) -> list[str]:
    """`git status --porcelain`, or an empty list where git cannot answer.

    Empty is the honest answer for a non-git directory: it means "no evidence
    either way", and the caller reports a mutation only when a file APPEARS in
    the after-state, never when the before-state was simply unknowable.
    """
    try:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=root, text=True,
                             capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else []


def init(root: Path, verify: bool = True) -> dict[str, Any]:
    root = Path(root).resolve()
    project = detect(root)
    if verify and project["test"]["command"]:
        command_run = baseline_command(project["test"]["command"])
        run = verify_test_command(root, command_run)
        run.setdefault("per_test", _unavailable("the baseline run recorded no per-test results"))
        run["command_run"] = command_run
        run["recorded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        project["test"]["baseline_run"] = run
        if run.get("runner_missing"):
            project["test"]["problem"] = (
                f"the {project['test']['runner']} runner is not installed here, so the repository's tests could not be "
                f"run. This is NOT a failing test suite. Install it and re-run `awbp init`; until then the loop has the "
                f"symbol sweep and the completion gate but no acceptance check.")
            project["test"]["fix"] = {"pytest": "pip install pytest", "npm": "npm install",
                                      "go": "install Go", "cargo": "install Rust",
                                      "dotnet": "install the .NET SDK"}.get(project["test"]["runner"])
        elif run.get("green") is False:
            project["test"]["problem"] = ("the repository's own tests are RED before any agent work; they cannot be used "
                                          "as an acceptance check until they pass")
        elif run.get("green") is not True:
            project["test"]["problem"] = (
                f"the repository's tests did not run to a verdict ({run.get('reason') or 'no result'}), so nothing "
                f"shows they pass today; they cannot be used as an acceptance check until a run comes back green")
    agentic = root / ".agentic"
    agentic.mkdir(exist_ok=True)
    (agentic / "project.json").write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return project


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--no-verify", action="store_true", help="skip the one-time baseline test run")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    project = init(args.workspace, verify=not args.no_verify)
    rendered = json.dumps(project, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")

    # A SUMMARY, not the file. The full record is always written to
    # .agentic/project.json; printing it meant a stranger's very first command
    # dumped 561 test paths into the terminal and buried the one line that
    # mattered, which was that those tests do not pass.
    print(json.dumps({k: v for k, v in project.items() if k != "test"},
                     ensure_ascii=False, indent=2))
    test = project.get("test", {})
    command = test.get("command") or []
    # Truncated for display only. On a repo with 561 suites the command IS the
    # 561 paths, and printing it in full buried the verdict under a screenful.
    shown = " ".join(command[:4])
    if len(command) > 4:
        shown += f" ... (+{len(command) - 4} more arguments)"
    print(f'\ntest command   {shown or "NONE FOUND"}')
    print(f'runner         {test.get("runner") or "-"}')
    print(f'evidence       {test.get("evidence") or "-"}')
    run = test.get("baseline_run") or {}
    if run and run.get("ran") is False:
        # Not "RED (exit None)": nothing ran, so there is no colour to report.
        print(f'baseline run   NOT RUN ({run.get("reason") or "no result"})')
    elif run:
        print(f'baseline run   {"GREEN" if run.get("green") else "RED"} (exit {run.get("exit_code")})')
    if run and run.get("ran") is not False:
        print(f"per test       {per_test_line(run.get('per_test') or {})}")
    touched = run.get("working_tree_touched") or []
    if touched:
        print(f'\nHEADS UP       running your suite MODIFIED {len(touched)} file(s) '
              f'in your working tree:')
        for line in touched[:6]:
            print(f'               {line}')
        if len(touched) > 6:
            print(f'               ... and {len(touched) - 6} more')
        print('               awbp did not write these. Your suite did, most likely a '
              'code-generation step.')
    if test.get("problem"):
        print(f'\nPROBLEM        {test["problem"]}')
    print("\nfull record    .agentic/project.json")

    # Exit status follows the ORACLE, not the search. The first version exited 0
    # whenever a test command had been FOUND, so a repository whose suite is red
    # before any agent touches it was greeted with "Ready." That is the same shape
    # as reporting a green nobody earned, made by the first command a stranger runs.
    # And ONLY a run that came back green counts. `green is not False` let through
    # every run that never produced a verdict (runner missing, timed out), because
    # there `green` is absent rather than False, and awbp init printed "Ready".
    # --no-verify records no baseline run at all; awbp says so in its own words.
    verified = "baseline_run" in test
    usable = bool(test.get("command")) and (run.get("green") is True or not verified)
    raise SystemExit(0 if usable else 1)


if __name__ == "__main__":
    main()
