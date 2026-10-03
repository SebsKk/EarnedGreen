#!/usr/bin/env python3
"""Org readiness O1, item 3: finishing a task says what the last probe and gate found.

`awbp task --finish` used to succeed silently after a NOT EARNED probe and a gate
that never ran, and a gate PASS on an EMPTY change counted the task finished (so
another agent's `awbp task` could archive it). Now:

  * --finish prints the last probe and gate verdicts, and warns in plain words when
    the probe is NOT EARNED, missing or stale, or the gate never ran. It still
    finishes (exit 0): the user decides.
  * a gate PASS finishes the task only when pre-submit-result.json's change.empty is
    false; with no `change` field (a gate that predates it) the PASS counts as before.
  * the NOT EARNED line says "N of M substantive hunks necessary; uncovered: <ids>"
    and the exact remedy as runnable commands; EARNED always prints its counts.

    python -B awbp/tests/test_org_cli_finish.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-finish-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

import awbp as cli  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def iso(hours_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def awbp(ws: Path, *args: str) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS")}
    env["NO_COLOR"] = "1"
    done = subprocess.run([sys.executable, "-B", str(AWBP_PY), "--workspace", str(ws), *args], cwd=SANDBOX,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=600)
    return done.returncode, done.stdout + done.stderr


CHECKER = "import a\nassert a.VALUE == 2\n"
KEEP = "\n\n\ndef keep():\n    return 0\n"


def task_fixture(name: str, current: dict[str, str], checks: list[dict] | None = None) -> Path:
    """A task in progress: lock, baseline snapshot, frozen suite with one acceptance check."""
    ws = SANDBOX / name
    agentic = ws / ".agentic"
    for rel, text in {"a.py": "VALUE = 1\n" + KEEP, "chk.py": CHECKER}.items():
        write(agentic / "baseline-workspace" / rel, text)
    for rel, text in {"a.py": "VALUE = 1\n" + KEEP, "chk.py": CHECKER, **current}.items():
        write(ws / rel, text)
    write(agentic / "check-suite.json", json.dumps({"checks": checks or [
        {"id": "c1", "kind": "acceptance", "command": ["python3", "chk.py"]}]}))
    write(agentic / "task.md", "make VALUE two")
    write(agentic / "project.json", json.dumps({"test": {}}))
    write(agentic / "task.lock", json.dumps({
        "schema_version": 1, "task_id": f"20260928T000000Z-{name[:6]}", "short_id": name[:6],
        "started_at": iso(1), "last_activity": iso(0.2), "finished_at": None,
        "present_at_start": ["project.json"]}))
    old = time.time() - 3600
    for path in (ws / "a.py", ws / "chk.py", ws / "extra.py"):
        if path.exists():
            os.utime(path, (old, old))
    return ws


def gate_result(ws: Path, **fields) -> None:
    write(ws / ".agentic" / "pre-submit-result.json",
          json.dumps({"verdict": "PASS", "completion_allowed": True, "failures": [], **fields}))


def test_probe_lines() -> None:
    ws = task_fixture("earned", {"a.py": "VALUE = 2\n" + KEEP})
    code, out = awbp(ws, "probe")
    line = next((row for row in out.splitlines() if row.startswith("EARNED")), "")
    check("item 3: EARNED always prints its counts ('1 of 1 substantive hunks')", code == 0 and "1 of 1" in line,
          out[-400:])

    ws = task_fixture("not-earned", {"a.py": "VALUE = 2\n" + KEEP + "\n\ndef extra():\n    return 42\n"})
    code, out = awbp(ws, "probe")
    line = next((row for row in out.splitlines() if row.startswith("NOT EARNED")), "")
    report = json.loads((ws / ".agentic" / "necessity-report.json").read_text(encoding="utf-8"))
    ids = [row["hunk_id"] for row in report.get("uncovered_hunks", [])]
    check("fixture: one hunk necessary, one uncovered", report.get("necessary") == 1 and len(ids) == 1, report)
    check("item 3: NOT EARNED prints 'N of M substantive hunks necessary' and names every uncovered hunk",
          code == 1 and re.search(r"\b1 of 2 substantive hunk", line) is not None
          and all(hunk in line for hunk in ids), line or out[-400:])
    if report.get("summary"):
        check("item 3: ... in the probe report's own words (its summary: one source)",
              line.startswith(report["summary"]), f"{line!r} vs {report['summary']!r}")
    after = out.split(line, 1)[-1] if line else ""
    check("item 3: ... followed by the exact remedy as runnable commands (probe again; admit only as the opt in)",
          str(AWBP_PY) in after and " probe" in after and " admit " in after and "opt in" in after, after[:600])
    check("item 3: ... and the remedy no longer names the deprecated author (keep review 2026-10-03)",
          " author" not in after, after[:600])
    if report.get("remedy"):
        remedy = str(report["remedy"]).strip()
        check("item 3: ... the probe report's own remedy (one source)", remedy[1:60] in after, after[:400])


def test_finish_warnings() -> None:
    # NOT EARNED, and the gate never ran: both said, and it still finishes.
    ws = task_fixture("finish-not-earned", {"a.py": "VALUE = 2\n" + KEEP + "\n\ndef extra():\n    return 42\n"})
    awbp(ws, "probe")
    code, out = awbp(ws, "task", "--finish")
    lock = json.loads((ws / ".agentic" / "task.lock").read_text(encoding="utf-8"))
    probe_line = next((row for row in out.splitlines() if row.startswith("Last probe")), "")
    gate_line = next((row for row in out.splitlines() if row.startswith("Last gate")), "")
    check("item 3: --finish prints the last probe verdict with its counts and uncovered hunk",
          "NOT EARNED" in probe_line and "1 of 2" in probe_line and "a.py#" in probe_line, out[-700:])
    check("item 3: --finish prints that the gate never ran", "never ran" in gate_line, out[-700:])
    check("item 3: --finish warns in plain words about both", "WARNING" in out and "NOT EARNED" in out.split(
        "WARNING")[-1] and "never ran" in out.split("WARNING")[-1], out[-900:])
    check("item 3: --finish still finishes (exit 0, lock finished): the user decides",
          code == 0 and bool(lock.get("finished_at")), f"exit {code} {lock}")

    # No probe at all.
    ws = task_fixture("finish-missing", {"a.py": "VALUE = 2\n" + KEEP})
    code, out = awbp(ws, "task", "--finish")
    check("item 3: a probe that never ran is reported missing, with a warning",
          "missing" in next((r for r in out.splitlines() if r.startswith("Last probe")), "")
          and "probe never ran" in out, out[-700:])

    # Stale: the change was edited after the probe ran.
    ws = task_fixture("finish-stale", {"a.py": "VALUE = 2\n" + KEEP})
    awbp(ws, "probe")
    gate_result(ws, change={"empty": False, "substantive_hunks": 1})
    time.sleep(1.1)
    write(ws / "a.py", "VALUE = 2  # edited after the probe\n" + KEEP)
    code, out = awbp(ws, "task", "--finish")
    check("item 3: a probe older than the last edit of the change is reported STALE",
          "stale" in next((r for r in out.splitlines() if r.startswith("Last probe")), "").lower()
          and "STALE" in out and "a.py" in out.split("STALE")[-1], out[-700:])

    # EARNED, gate PASS on a real change: no warning.
    ws = task_fixture("finish-clean", {"a.py": "VALUE = 2\n" + KEEP})
    awbp(ws, "probe")
    time.sleep(1.1)
    gate_result(ws, change={"empty": False, "substantive_hunks": 1})
    code, out = awbp(ws, "task", "--finish")
    check("item 3: EARNED and a gate PASS on a real change finish with no warning",
          code == 0 and "WARNING" not in out and "EARNED" in out and "PASS" in out, out[-700:])

    # A gate PASS on an EMPTY change is said out loud.
    ws = task_fixture("finish-empty", {})
    gate_result(ws, change={"empty": True, "substantive_hunks": 0})
    code, out = awbp(ws, "task", "--finish")
    check("item 3: --finish warns that the gate passed on an EMPTY change", "EMPTY change" in out, out[-700:])


def test_gate_pass_needs_a_change() -> None:
    unmeasured = "no baseline snapshot, so the change could not be measured"
    for label, fields, expected in (
            ("change.empty true", {"change": {"empty": True, "substantive_hunks": 0}}, "live"),
            ("change.empty false", {"change": {"empty": False, "substantive_hunks": 2}}, "finished"),
            ("no change but change_unmeasured (not known to be non-empty)", {"change_unmeasured": unmeasured}, "live"),
            ("neither field (a gate that predates them)", {}, "finished")):
        ws = task_fixture(f"gate-{expected}-{len(label)}", {"a.py": "VALUE = 2\n" + KEEP})
        gate_result(ws, **fields)
        previous = cli.previous_task(cli.Context(ws)) or {}
        check(f"item 3: a gate PASS with {label} leaves the task {expected}", previous.get("state") == expected,
              previous.get("state"))
        if expected == "live":
            code, out = awbp(ws, "status")
            check(f"item 3: status says why that PASS ({label}) does not finish the task",
                  "does not finish" in out and ("EMPTY" in out or unmeasured in out), out[-600:])
    ws = task_fixture("gate-unmeasured-finish", {"a.py": "VALUE = 2\n" + KEEP})
    gate_result(ws, change_unmeasured=unmeasured)
    code, out = awbp(ws, "task", "--finish")
    gate_line = next((row for row in out.splitlines() if row.startswith("Last gate")), "")
    check("item 3: --finish says the gate could not measure the change", unmeasured in gate_line, gate_line)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_probe_lines, test_finish_warnings, test_gate_pass_needs_a_change):
            try:
                test()
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed ({time.time() - started:.0f} s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
