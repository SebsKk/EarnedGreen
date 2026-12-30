#!/usr/bin/env python3
"""run_all.py and the pytest adapter (conftest.py) judge a suite the same way, and never
report a false green.

Org-readiness round 2026-09-28, owner O6, contract C4. Before this round nothing in the
repository ran awbp/tests as a whole, and pytest collected the scripts as modules: a
check()-style test_* function never asserts, so a failing script passed under pytest.

Fixture suites are written into a temporary folder in the style of the real ones (check(),
PASS/FAIL lists, main()): passing, failing, crashing, no summary, zero checks, timing out
(with a grandchild process still holding the output), skipping, skipping-but-failing,
unittest passing and failing, and two sandbox probes. run_all.py is run on that folder
(--tests-dir), then pytest with a copy of conftest.py and run_all.py beside them, and the
two verdicts are compared suite by suite. A control run of plain pytest without the
conftest shows the false green the adapter removes.

    python -B awbp/tests/test_org_tests_runner.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
RUN_ALL = HERE / "run_all.py"
CONFTEST = HERE / "conftest.py"

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' | ' + detail if detail and not condition else ''}")


HARNESS = '''import sys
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
'''

SUITES = {
    "test_pass.py": HARNESS + '''

def test_one():
    check("one", True)


def test_two(tmp):          # a parameter pytest would treat as a missing fixture
    check("two", tmp == "x")


if __name__ == "__main__":
    test_one()
    test_two("x")
    raise SystemExit(report())
''',
    "test_fail.py": HARNESS + '''

def test_widget_works():
    check("widget works", False)


def test_other():
    check("other", True)


if __name__ == "__main__":
    test_widget_works()
    test_other()
    raise SystemExit(report())
''',
    "test_crash.py": '''raise RuntimeError("the suite crashed before any summary")
''',
    "test_nosummary.py": '''print("everything looks fine, but no summary line")
''',
    "test_zero.py": HARNESS + '''

if __name__ == "__main__":
    raise SystemExit(report())
''',
    "test_timeout.py": '''import os, subprocess, sys, time

if __name__ == "__main__":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    pidfile = os.environ.get("EG_FIXTURE_PIDFILE")
    if pidfile:
        with open(pidfile, "a", encoding="utf-8") as fh:
            fh.write(f"{child.pid}\\n")
    print("started a grandchild that keeps the output open", flush=True)
    time.sleep(300)
    print("\\n1 passed, 0 failed")
''',
    "test_skip.py": HARNESS + '''

if __name__ == "__main__":
    check("the python half ran", True)
    print("SKIP: the PowerShell half did not run: no PowerShell here")
    raise SystemExit(report())
''',
    "test_skipfail.py": HARNESS + '''

if __name__ == "__main__":
    check("a real failure", False)
    print("SKIP: something else was skipped")
    report()
    raise SystemExit(0)       # a wrong exit code: the summary line must still decide
''',
    "test_timed.py": '''print("  ok    a")
print("  ok    b")
print("\\n2 passed, 0 failed (3 s)")
''',
    "test_timed_fail.py": '''print("  FAIL  a")
print("\\n1 passed, 1 failed (0 s)")
''',
    "test_trailing_words.py": '''print("\\n3 passed, 0 failed and then some words")
''',
    "test_unit_ok.py": '''import unittest


class T(unittest.TestCase):
    def test_a(self):
        self.assertEqual(1, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
''',
    "test_unit_bad.py": '''import unittest


class T(unittest.TestCase):
    def test_a(self):
        self.assertEqual(1, 2)

    def test_b(self):
        self.assertEqual(2, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
''',
}

PROBE = HARNESS + '''
import json, os, tempfile

if __name__ == "__main__":
    names = ("HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR", "AWBP_ANCHOR_DIR")
    seen = {n: os.environ.get(n) for n in names}
    seen["gettempdir"] = tempfile.gettempdir()
    seen["expanduser"] = os.path.expanduser("~")
    for n in ("HOME", "TEMP", "AWBP_ANCHOR_DIR"):
        with open(os.path.join(os.environ[n], "written-by-probe.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
    with open(os.environ["EG_FIXTURE_ENVFILE"] + "-" + os.path.basename(__file__) + ".json", "w", encoding="utf-8") as fh:
        json.dump(seen, fh)
    check("probe wrote its environment", True)
    raise SystemExit(report())
'''

EXPECTED = {
    "test_pass.py": "PASS", "test_fail.py": "FAIL", "test_crash.py": "CRASH",
    "test_nosummary.py": "NO-SUMMARY", "test_zero.py": "NO-SUMMARY", "test_timeout.py": "TIMEOUT",
    "test_skip.py": "SKIP", "test_skipfail.py": "FAIL", "test_unit_ok.py": "PASS",
    "test_unit_bad.py": "FAIL", "test_probe_a.py": "PASS", "test_probe_b.py": "PASS",
    "test_timed.py": "PASS", "test_timed_fail.py": "FAIL", "test_trailing_words.py": "NO-SUMMARY",
}
ORDER = ["FAIL", "CRASH", "TIMEOUT", "NO-SUMMARY", "SKIP", "PASS"]
TIMEOUT = "6"


def alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel.CloseHandle(handle)
        return code.value == 259                                # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def write_suites(folder: Path) -> None:
    folder.mkdir(parents=True)
    for name, body in SUITES.items():
        (folder / name).write_text(body, encoding="utf-8")
    for name in ("test_probe_a.py", "test_probe_b.py"):
        (folder / name).write_text(PROBE, encoding="utf-8")


def run(cmd: list[str], env: dict, cwd: Path, timeout: int = 300) -> tuple[subprocess.CompletedProcess, float]:
    start = time.monotonic()
    try:
        done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:   # a hang is a failed check, not a crash of this suite
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        done = subprocess.CompletedProcess(cmd, -999, out, f"timed out after {timeout}s")
    return done, time.monotonic() - start


def probe_reports(tmp: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(tmp.glob("env-*.json"))]


def test_run_all(tmp: Path, suites: Path, env: dict) -> dict[str, str]:
    report = tmp / "report.json"
    done, took = run([sys.executable, "-B", str(RUN_ALL), "--tests-dir", str(suites), "--jobs", "6",
                      "--timeout", TIMEOUT, "--json", str(report), "--no-knowledge", "--no-tracked"], env, tmp)
    check("run_all exits 1 when any suite is not a pass", done.returncode == 1,
          f"exit={done.returncode} {done.stderr[-400:]}")
    check("run_all does not hang on a timed-out suite whose grandchild holds the output",
          took < 60, f"{took:.1f}s")
    data = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    rows = {row["name"]: row for row in data.get("rows", [])}
    got = {name: rows.get(name, {}).get("status") for name in EXPECTED}
    for name, want in EXPECTED.items():
        check(f"run_all judges {name} as {want}", got[name] == want, f"got {got[name]}: {rows.get(name, {}).get('reason')}")
    check("run_all lists exactly the discovered suites (no extra rows with --no-knowledge --no-tracked)",
          set(rows) == set(EXPECTED), str(sorted(set(rows) ^ set(EXPECTED))))
    check("a SKIP row carries the suite's reason",
          "no PowerShell here" in (rows.get("test_skip.py", {}).get("reason") or ""))
    check("a FAIL row counts its failures", rows.get("test_fail.py", {}).get("failed") == 1
          and rows.get("test_fail.py", {}).get("passed") == 1, str(rows.get("test_fail.py")))
    check("a unittest suite is counted from its own summary",
          rows.get("test_unit_bad.py", {}).get("failed") == 1 and rows.get("test_unit_ok.py", {}).get("passed") == 1,
          f"{rows.get('test_unit_bad.py')} {rows.get('test_unit_ok.py')}")
    check("the JSON says not ok", data.get("ok") is False)
    statuses = [row["status"] for row in data.get("rows", [])]
    check("rows are sorted by status (worst first)",
          statuses == sorted(statuses, key=ORDER.index), str(statuses))
    table = done.stdout[done.stdout.find("\nstatus "):]      # the table, after the progress lines
    positions = [table.find(f" {name}") for name in ("test_fail.py", "test_timeout.py", "test_skip.py", "test_pass.py")]
    check("the printed table puts failures before skips before passes",
          all(p >= 0 for p in positions) and positions == sorted(positions), str(positions))
    check("the printed total names each status", "TOTAL" in table and "SKIP" in table and "TIMEOUT" in table,
          table[-400:])

    pids = [int(x) for x in (tmp / "pids.txt").read_text(encoding="utf-8").split()] if (tmp / "pids.txt").exists() else []
    time.sleep(1)
    check("the timed-out suite's grandchild process was killed with it",
          bool(pids) and not any(alive(pid) for pid in pids), f"pids={pids}")

    real_home = os.path.expanduser("~")
    real_temp = tempfile.gettempdir()
    probes = probe_reports(tmp)
    check("both sandbox probes reported", len(probes) == 2, str(len(probes)))
    for i, seen in enumerate(probes):
        tag = f"probe {i + 1}"
        check(f"{tag}: HOME and USERPROFILE point at the sandbox home, not the real one",
              seen["HOME"] == seen["USERPROFILE"] == seen["expanduser"]
              and os.path.normcase(seen["HOME"]) != os.path.normcase(real_home), str(seen))
        check(f"{tag}: TEMP, TMP and TMPDIR point at the sandbox temp, and Python uses it",
              seen["TEMP"] == seen["TMP"] == seen["TMPDIR"]
              and os.path.normcase(seen["gettempdir"]) == os.path.normcase(seen["TEMP"])
              and os.path.normcase(seen["TEMP"]) != os.path.normcase(real_temp), str(seen))
        check(f"{tag}: AWBP_ANCHOR_DIR is set to a sandbox folder", bool(seen["AWBP_ANCHOR_DIR"]), str(seen))
        check(f"{tag}: the sandbox folders were removed afterwards",
              not any(Path(seen[n]).exists() for n in ("HOME", "TEMP", "AWBP_ANCHOR_DIR")), str(seen))
    if len(probes) == 2:
        check("each suite gets its own sandbox", probes[0]["HOME"] != probes[1]["HOME"]
              and probes[0]["AWBP_ANCHOR_DIR"] != probes[1]["AWBP_ANCHOR_DIR"])

    only, _ = run([sys.executable, "-B", str(RUN_ALL), "--tests-dir", str(suites), "--only", "test_pass*",
                   "--no-knowledge", "--no-tracked", "--json", str(tmp / "only.json")], env, tmp)
    only_rows = json.loads((tmp / "only.json").read_text(encoding="utf-8"))["rows"] if (tmp / "only.json").exists() else []
    check("--only runs just the matching suite and exits 0 when it passes",
          only.returncode == 0 and [r["name"] for r in only_rows] == ["test_pass.py"],
          f"exit={only.returncode} {[r['name'] for r in only_rows]}")
    skip, _ = run([sys.executable, "-B", str(RUN_ALL), "--tests-dir", str(suites), "--only", "test_skip.py",
                   "--no-knowledge", "--no-tracked"], env, tmp)
    check("a SKIP alone is allowed: exit 0, and the reason is printed",
          skip.returncode == 0 and "no PowerShell here" in skip.stdout, f"exit={skip.returncode}")
    for pattern in ("test_nosummary*", "test_zero*", "test_crash*"):
        bad, _ = run([sys.executable, "-B", str(RUN_ALL), "--tests-dir", str(suites), "--only", pattern,
                      "--no-knowledge", "--no-tracked"], env, tmp)
        check(f"--only {pattern} alone still exits 1 (never a pass)", bad.returncode == 1, f"exit={bad.returncode}")
    none, _ = run([sys.executable, "-B", str(RUN_ALL), "--tests-dir", str(suites), "--only", "no-such-suite",
                   "--no-knowledge", "--no-tracked"], env, tmp)
    check("a pattern that matches nothing exits non-zero (nothing ran is not a pass)", none.returncode != 0,
          f"exit={none.returncode}")
    return got


def junit_outcomes(xml_path: Path) -> dict[str, str]:
    outcomes = {}
    for case in ET.parse(xml_path).getroot().iter("testcase"):
        tags = {child.tag for child in case}
        outcome = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
        outcomes[case.get("name")] = outcome
    return outcomes


def test_pytest(tmp: Path, suites: Path, env: dict, run_all_status: dict[str, str], earlier_homes: set[str]) -> None:
    try:
        import pytest  # noqa: F401
    except ImportError:
        print("SKIP: pytest is not installed here, so the pytest adapter was not exercised")
        return
    control = tmp / "control"
    control.mkdir()
    shutil.copy2(suites / "test_fail.py", control / "test_fail.py")
    (control / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    done, _ = run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", str(control)], env, control)
    check("control: without the adapter, plain pytest passes the failing script (the false green)",
          done.returncode == 0, f"exit={done.returncode} {done.stdout[-300:]}")

    adapted = tmp / "adapted"
    shutil.copytree(suites, adapted)
    shutil.copy2(CONFTEST, adapted / "conftest.py")
    shutil.copy2(RUN_ALL, adapted / "run_all.py")
    (adapted / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    junit = tmp / "junit.xml"
    penv = dict(env, EG_RUN_ALL_TIMEOUT=TIMEOUT)
    done, took = run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junit-xml={junit}",
                      str(adapted)], penv, adapted)
    check("pytest with the adapter exits non-zero on these suites", done.returncode == 1,
          f"exit={done.returncode} {done.stdout[-400:]}")
    check("pytest with the adapter does not hang on the timed-out suite", took < 180, f"{took:.1f}s")
    outcomes = junit_outcomes(junit) if junit.exists() else {}
    check("pytest makes exactly one item per script", set(outcomes) == set(EXPECTED),
          str(sorted(set(outcomes) ^ set(EXPECTED))))
    want = {"PASS": "passed", "SKIP": "skipped"}
    for name, status in run_all_status.items():
        check(f"pytest agrees with run_all on {name} ({status})",
              outcomes.get(name) == want.get(status, "failed"), f"pytest={outcomes.get(name)}")
    probes = probe_reports(tmp)
    check("pytest adapter: both probes ran in fresh sandboxes, not the real home",
          len(probes) == 2 and not any(p["HOME"] in earlier_homes for p in probes)
          and not any(os.path.normcase(p["HOME"]) == os.path.normcase(os.path.expanduser("~")) for p in probes),
          str([p.get("HOME") for p in probes]))
    check("pytest adapter: each suite's sandbox was removed after it ran",
          bool(probes) and not any(Path(p[n]).exists() for p in probes for n in ("HOME", "TEMP", "AWBP_ANCHOR_DIR")),
          str([p.get("HOME") for p in probes]))
    single, _ = run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                     str(adapted / "test_fail.py")], penv, adapted)
    check("with the adapter, the same failing script now fails under pytest", single.returncode == 1,
          f"exit={single.returncode}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for path in (RUN_ALL, CONFTEST):
        if not path.is_file():
            check(f"{path.name} exists", False, str(path))
    raw = tempfile.mkdtemp(prefix="eg-org-runner-")
    try:
        tmp = Path(raw)
        suites = tmp / "suites"
        write_suites(suites)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", EG_FIXTURE_PIDFILE=str(tmp / "pids.txt"),
                   EG_FIXTURE_ENVFILE=str(tmp / "env"))
        if RUN_ALL.is_file():
            status = test_run_all(tmp, suites, env)
            if CONFTEST.is_file():
                test_pytest(tmp, suites, env, status, {p["HOME"] for p in probe_reports(tmp)})
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
