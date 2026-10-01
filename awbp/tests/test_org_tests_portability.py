#!/usr/bin/env python3
"""run_all.py --portability-copy and --hide-pytest (follow-up round P3, 2026-09-28).

N4: the suite was not portable. A checkout path with a space or non-ASCII letters broke
three suites, and one suite FAILED instead of skipping when pytest could not be imported.
The fixes live in those suites; this file pins the two runner options that let anyone
repeat the whole check:

    python -B awbp/tests/run_all.py --portability-copy [--hide-pytest]

  copy     portability_copy() copies a checkout to <base>/pört ł/Earned Green ż without
           .git, node_modules and bytecode
  run      run_portability() on a small fake checkout: its suites run from the copy with
           TEMP in a "tmp ż" folder; --only and --json are forwarded; a failing suite makes
           it exit 1; the copy is removed afterwards
  cli      the runner's own --portability-copy refuses --tests-dir (it runs the checkout's
           suites, never a fixture folder)
  hide     --hide-pytest: `import pytest` and `python -m pytest` both fail as not installed,
           so a suite that needs pytest SKIPs with its reason

The fake checkout keeps every path short; the real checkout (paths up to ~180 characters)
is copied only by the opt-in command above, never inside this suite's deep sandbox.

    python -B awbp/tests/test_org_tests_portability.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
RUN_ALL = HERE / "run_all.py"
sys.path.insert(0, str(HERE))

import run_all  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' | ' + str(detail)[:600] if detail and not condition else ''}")


HARNESS = '''import json, os, subprocess, sys, tempfile
PASS, FAIL = [], []


def check(name, condition):
    (PASS if condition else FAIL).append(name)


def report():
    for line in PASS:
        print("  ok    " + line)
    for line in FAIL:
        print("  FAIL  " + line)
    print(f"\\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


def record(name, data):
    folder = os.environ.get("EG_PORT_REPORTS")
    if folder:
        with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
'''

SUITES = {
    "test_where.py": HARNESS + '''

if __name__ == "__main__":
    here, temp = os.path.abspath(__file__), tempfile.gettempdir()
    record("where", {"file": here, "temp": temp, "cwd": os.getcwd()})
    check("runs from a path with a space and non-ASCII letters", "pört ł" in here and "Earned Green ż" in here)
    check("TEMP is in the tmp ż folder", "tmp ż" in temp)
    raise SystemExit(report())
''',
    "test_red.py": HARNESS + '''

if __name__ == "__main__":
    check("a failing check", False)
    raise SystemExit(report())
''',
    "test_needs_pytest.py": HARNESS + '''

if __name__ == "__main__":
    check("the part without pytest ran", True)
    try:
        import pytest  # noqa: F401
        imported = ""
    except ImportError as error:
        imported = f"{type(error).__name__}: {error}"
    done = subprocess.run([sys.executable, "-B", "-m", "pytest", "--version"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    record("pytest", {"import_error": imported, "module_exit": done.returncode,
                      "module_output": (done.stdout + done.stderr)[-400:]})
    if imported:
        print(f"SKIP: pytest cannot be imported here ({imported})")
    raise SystemExit(report())
''',
}


def fake_checkout(root: Path) -> Path:
    tests = root / "awbp" / "tests"
    tests.mkdir(parents=True)
    shutil.copy2(RUN_ALL, tests / "run_all.py")
    for name, body in SUITES.items():
        (tests / name).write_text(body, encoding="utf-8")
    for junk in (".git/HEAD", "node_modules/dep/index.js", "awbp/__pycache__/mod.cpython-311.pyc",
                 ".pytest_cache/v/cache/lastfailed", "awbp/tests/stale.pyc"):
        (root / junk).parent.mkdir(parents=True, exist_ok=True)
        (root / junk).write_text("x", encoding="utf-8")
    (root / "keep.txt").write_text("kept", encoding="utf-8")
    return root


def run(argv: list[str], env: dict, cwd: Path, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def portability(fake: Path, parent: Path, args: list[str], env: dict, cwd: Path) -> subprocess.CompletedProcess:
    """run_all.run_portability(fake, args, parent) in a fresh interpreter, as the CLI calls it."""
    driver = ("import sys; from pathlib import Path; sys.dont_write_bytecode = True; "
              f"sys.path.insert(0, {str(HERE)!r}); import run_all; "
              f"sys.exit(run_all.run_portability(Path({str(fake)!r}), {args!r}, Path({str(parent)!r})))")
    return run([sys.executable, "-B", "-c", driver], env, cwd)


def test_copy(tmp: Path) -> None:
    fake = fake_checkout(tmp / "copy-src")
    base = tmp / "copy-base"
    base.mkdir()
    dest = run_all.portability_copy(fake, base)
    check("copy: the destination is <base>/pört ł/Earned Green ż", dest == base / "pört ł" / "Earned Green ż", dest)
    check("copy: its path has a space and non-ASCII letters",
          " " in str(dest) and any(ord(ch) > 127 for ch in str(dest)), dest)
    check("copy: files and the runner are copied",
          (dest / "keep.txt").read_text(encoding="utf-8") == "kept" and (dest / "awbp" / "tests" / "run_all.py").is_file())
    left = [p for p in (".git", "node_modules", "awbp/__pycache__", ".pytest_cache", "awbp/tests/stale.pyc")
            if (dest / p).exists()]
    check("copy: .git, node_modules, bytecode and .pytest_cache are left out", not left, left)


def test_run(tmp: Path, env: dict) -> None:
    fake = fake_checkout(tmp / "run-src")
    parent = tmp / "run-parent"
    parent.mkdir()
    reports = tmp / "reports"
    reports.mkdir()
    penv = dict(env, EG_PORT_REPORTS=str(reports))
    report = tmp / "where.json"
    done = portability(fake, parent, ["--only", "test_where.py", "--no-knowledge", "--jobs", "1",
                                      "--json", str(report)], penv, tmp)
    out = done.stdout + done.stderr
    check("run: a passing suite in the copy exits 0", done.returncode == 0, out[-800:])
    check("run: it says where the copy is", "portability copy" in out and "Earned Green ż" in out, out[:400])
    data = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}
    rows = {row["name"]: row["status"] for row in data.get("rows", [])}
    check("run: --only and --json are forwarded (one row, PASS)", rows == {"test_where.py": "PASS"}, rows)
    # Records name no machine (test_org_machine_agnostic.py): the checkout is <earned-green>, wherever it is;
    # "the suite ran from the copy" below proves where it ran.
    check("run: the JSON names the checkout portably (<earned-green>), not the copy's path",
          data.get("root") == "<earned-green>", data.get("root"))
    where = json.loads((reports / "where.json").read_text(encoding="utf-8")) if (reports / "where.json").is_file() else {}
    check("run: the suite ran from the copy", "pört ł" in where.get("file", "") and "Earned Green ż" in where.get("file", ""),
          where)
    check("run: its TEMP was in the tmp ż folder, in a per-suite sandbox",
          run_all.PORTABLE_TEMP in where.get("temp", "") and "eg-run-all-" in where.get("temp", ""), where)
    check("run: the copy and its temp folder are removed afterwards", not any(parent.iterdir()),
          [p.name for p in parent.iterdir()])

    done = portability(fake, parent, ["--no-knowledge", "--jobs", "2"], penv, tmp)
    out = done.stdout + done.stderr
    check("run: a failing suite in the copy makes it exit 1", done.returncode == 1, out[-800:])
    check("run: the failing suite is named", "FAIL" in out and "test_red.py" in out, out[-800:])
    check("run: the tracked-files row is SKIP in the copy (no .git)", "not a git checkout" in out, out[-800:])
    check("run: removed after a red run too", not any(parent.iterdir()), [p.name for p in parent.iterdir()])


def test_cli(tmp: Path, env: dict) -> None:
    done = run([sys.executable, "-B", str(RUN_ALL), "--portability-copy", str(tmp), "--tests-dir", str(tmp)], env, tmp)
    check("cli: --portability-copy with --tests-dir is refused (exit 2, nothing copied)",
          done.returncode == 2 and "--tests-dir" in done.stderr and not list(tmp.glob("eg-port-*")),
          f"exit {done.returncode}: {done.stderr[-300:]}")
    done = run([sys.executable, "-B", str(RUN_ALL), "--help"], env, tmp)
    check("cli: --help lists --portability-copy and --hide-pytest",
          "--portability-copy" in done.stdout and "--hide-pytest" in done.stdout, done.stdout[-600:])


def test_hide(tmp: Path, env: dict) -> None:
    fake = fake_checkout(tmp / "hide-src")
    reports = tmp / "hide-reports"
    reports.mkdir()
    report = tmp / "hide.json"
    done = run([sys.executable, "-B", str(fake / "awbp" / "tests" / "run_all.py"), "--only", "test_needs_pytest.py",
                "--no-knowledge", "--hide-pytest", "--json", str(report)], dict(env, EG_PORT_REPORTS=str(reports)), tmp)
    out = done.stdout + done.stderr
    data = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}
    rows = {row["name"]: (row["status"], row.get("reason", "")) for row in data.get("rows", [])}
    status, reason = rows.get("test_needs_pytest.py", ("missing", ""))
    check("hide: a suite that needs pytest is SKIP with its reason (exit 0)",
          done.returncode == 0 and status == "SKIP" and "pytest cannot be imported" in reason, f"{rows} {out[-500:]}")
    seen = json.loads((reports / "pytest.json").read_text(encoding="utf-8")) if (reports / "pytest.json").is_file() else {}
    check("hide: `import pytest` fails as not installed", "No module named 'pytest'" in seen.get("import_error", ""), seen)
    check("hide: `python -m pytest` fails as not installed (what awbp init runs)",
          seen.get("module_exit") not in (None, 0) and "No module named 'pytest'" in seen.get("module_output", ""), seen)
    check("hide: the JSON records it", data.get("hide_pytest") is True, data.get("hide_pytest"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    env = {k: v for k, v in os.environ.items() if k not in ("EG_RUN_ALL_TIMEOUT",)}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    with tempfile.TemporaryDirectory(prefix="eg-p3port-", ignore_cleanup_errors=True) as raw:
        for index, test in enumerate((test_copy, test_run, test_cli, test_hide)):
            folder = Path(raw) / str(index)        # short folder names keep every path short
            folder.mkdir()
            try:
                test(folder) if test is test_copy else test(folder, env)
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed ({time.time() - started:.0f} s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
