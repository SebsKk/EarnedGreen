#!/usr/bin/env python3
"""`awbp init` may print Ready only for a suite that RAN and came back green.

issue-awbp-init-ready-on-unrun-suite: project_detect.main exited 0 whenever
baseline_run.green was not False, and `green` is ABSENT (not False) when the
runner is missing, when the run times out, and whenever a red run's output
contains "No module named". A unittest suite failing on an ordinary
ModuleNotFoundError in the code under test was greeted with

    baseline run   RED (exit None)
    PROBLEM        the unittest runner is not installed here ...
    Ready. The repo's own tests pass today ...

and exit 0. Only a suite that ran green may print Ready.

    python -B tests/test_fix_init_ready_unrun.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))

import awbp            # noqa: E402
import project_detect  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _init(workspace: Path, *extra: str) -> tuple[int, str]:
    completed = subprocess.run(
        [sys.executable, "-B", str(AWBP / "awbp.py"), "--workspace", str(workspace), "init", *extra],
        text=True, capture_output=True, encoding="utf-8", errors="replace",
        env={**os.environ, "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=300)
    return completed.returncode, completed.stdout + completed.stderr


def _says_ready(output: str) -> bool:
    return any(line.startswith("Ready") for line in output.splitlines())


def test_module_not_found_suite_is_not_ready(root: Path) -> None:
    repo = root / "missing-import"
    _write(repo / "tests" / "test_a.py",
           "import unittest\nimport no_such_module_f2_xyz\n\n"
           "class T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
    code, output = _init(repo)
    check("a suite failing with 'No module named' exits non-zero", code != 0, f"exit {code}")
    check("a suite failing with 'No module named' does not print Ready",
          not _says_ready(output), output.strip().splitlines()[-1] if output.strip() else "")
    check("the stdlib unittest runner is not reported as 'not installed'",
          "unittest runner is not installed" not in output)
    # Compatibility: a genuinely missing `python -m <runner>` is still a missing runner.
    run = project_detect.verify_test_command(repo, ["python3", "-m", "f2_no_such_runner_xyz", "-q"])
    check("a missing `python -m <runner>` is still classified runner_missing",
          run.get("runner_missing") is True and run.get("missing") == "f2_no_such_runner_xyz", str(run)[:120])


def test_green_suite_still_ready(root: Path) -> None:
    repo = root / "green"
    _write(repo / "tests" / "test_a.py",
           "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n")
    code, output = _init(repo)
    check("a green suite still exits 0", code == 0, f"exit {code}")
    check("a green suite still prints Ready", _says_ready(output))
    check("a green suite still prints 'baseline run GREEN'", "baseline run   GREEN" in output)
    code, output = _init(repo, "--no-verify")
    check("--no-verify still exits 0", code == 0, f"exit {code}")
    check("--no-verify still says the baseline was NOT verified", "NOT verified" in output)


def _main_exit(repo: Path, fake_run: dict) -> tuple[int, str]:
    """project_detect.main in-process with the baseline run replaced."""
    original, argv = project_detect.verify_test_command, sys.argv
    project_detect.verify_test_command = lambda root, command, timeout=300: dict(fake_run)
    sys.argv = ["project_detect.py", "--workspace", str(repo)]
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            try:
                project_detect.main()
                code = 0
            except SystemExit as stop:
                code = int(stop.code or 0)
    finally:
        project_detect.verify_test_command, sys.argv = original, argv
    return code, buffer.getvalue()


def test_unrun_suites_exit_nonzero(root: Path) -> None:
    repo = root / "unrun"
    _write(repo / "tests" / "test_a.py", "import unittest\n")
    for label, fake in (
            ("timed out", {"ran": False, "reason": "timed out after 300s"}),
            ("runner missing", {"ran": False, "runner_missing": True,
                                "reason": "runner not installed: [WinError 2]"})):
        code, output = _main_exit(repo, fake)
        check(f"project_detect exits non-zero when the suite {label}", code != 0, f"exit {code}")
        check(f"project_detect does not print 'baseline run RED (exit None)' when the suite {label}",
              "(exit None)" not in output)


def test_awbp_names_an_unrun_suite(root: Path) -> None:
    """awbp.cmd_init's non-zero branch must not call a timed-out suite 'no test command'."""
    repo = root / "timeout-msg"
    ctx = awbp.Context(repo)
    record = {"test": {"command": ["python3", "-m", "unittest"], "runner": "unittest",
                       "baseline_run": {"ran": False, "reason": "timed out after 300s"}}}
    original = awbp.run_step

    def fake_step(script: str, arguments: list[str]) -> int:
        awbp.dump(ctx.project, record)
        return 1 if project_detect_exit_is_fixed() else 0

    awbp.run_step = fake_step
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            code = awbp.cmd_init(ctx, type("A", (), {"no_verify": False})())
    finally:
        awbp.run_step = original
    output = buffer.getvalue()
    check("awbp init on a timed-out suite does not print Ready", not _says_ready(output))
    check("awbp init on a timed-out suite exits non-zero", code != 0, f"exit {code}")
    check("awbp init on a timed-out suite names the reason, not 'no test command'",
          "timed out" in output and "No test command could be identified" not in output,
          output.strip().splitlines()[0] if output.strip() else "")


def project_detect_exit_is_fixed() -> bool:
    """What the real project_detect returns for a timed-out run (1 once fixed)."""
    with tempfile.TemporaryDirectory(prefix="f2-init-") as raw:
        repo = Path(raw)
        _write(repo / "tests" / "test_a.py", "import unittest\n")
        code, _ = _main_exit(repo, {"ran": False, "reason": "timed out after 300s"})
    return code != 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="f2-init-") as raw:
        root = Path(raw)
        test_module_not_found_suite_is_not_ready(root)
        test_green_suite_still_ready(root)
        test_unrun_suites_exit_nonzero(root)
        test_awbp_names_an_unrun_suite(root)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
