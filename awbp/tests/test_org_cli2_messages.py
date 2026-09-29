#!/usr/bin/env python3
"""P2 N5, N6, M10: what awbp tells an agent to run next is what works.

N5. In a LIVE lite task, `check --json` and `probe --json` answered a missing suite or
    baseline with next_command `<cli> task "<text>"`, which awbp refuses (exit 3) while
    that task is live; the prose beside it said the right thing (finish it, then start
    it again with --force-mode standard). next_command is now the first of those
    commands and detail.next_commands lists them in order; `status` says the same.
N6. `task --finish` with no task exited 1 (red); the exit-code table says a missing
    prerequisite is 2.
M10. `awbp demo --json` was rejected by awbp's parser (exit 2, unrecognized arguments)
    although demo.py takes --json; it now answers with one JSON object whose detail is
    demo.py's own result.

    python -B awbp/tests/test_org_cli2_messages.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
SANDBOX = Path(tempfile.mkdtemp(prefix="p2-messages-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")
LITE_TASK = "Fix a typo in the comment in mod.py."

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def env() -> dict:
    out = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS", "AWBP_SHELL")}
    out["NO_COLOR"] = "1"
    return out


def awbp(ws: Path, *args: str) -> tuple[int, str, str]:
    done = subprocess.run([sys.executable, "-B", str(AWBP_PY), "--workspace", str(ws), *args], cwd=SANDBOX,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env(), timeout=600)
    return done.returncode, done.stdout, done.stderr


def answer(stdout: str) -> dict:
    try:
        value = json.loads(stdout)
    except ValueError:
        return {"unparseable": stdout[-400:]}
    return value if isinstance(value, dict) else {"not-an-object": value}


def shell(line: str) -> tuple[int, str]:
    """Run a printed command line as a user would paste it into this platform's shell."""
    if os.name == "nt":
        done = subprocess.run(f'cmd /d /s /c "{line}"', cwd=SANDBOX, capture_output=True, env=env(), timeout=600)
    else:
        done = subprocess.run(["sh", "-c", line], cwd=SANDBOX, capture_output=True, env=env(), timeout=600)
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", errors="replace")


def repo(name: str) -> Path:
    ws = SANDBOX / name
    (ws / "tests").mkdir(parents=True)
    (ws / "mod.py").write_text("# a comment with a tpyo\ndef value():\n    return 1\n", encoding="utf-8")
    (ws / "tests" / "test_mod.py").write_text(
        "import unittest\nimport mod\n\n\nclass T(unittest.TestCase):\n    def test_value(self):\n"
        "        self.assertEqual(mod.value(), 1)\n", encoding="utf-8")
    return ws


def test_lite_next_command() -> None:
    ws = repo("lite")
    code, out, err = awbp(ws, "init")
    check("fixture: init", code == 0, out[-300:] + err[-300:])
    code, out, err = awbp(ws, "task", LITE_TASK, "--state-lives-in", "none")
    mode = json.loads((ws / ".agentic" / "mode-decision.json").read_text(encoding="utf-8")).get("mode") \
        if (ws / ".agentic" / "mode-decision.json").is_file() else None
    check("fixture: the task routes lite and freezes no suite", code == 0 and mode == "lite"
          and not (ws / ".agentic" / "check-suite.json").exists(), f"exit {code} mode {mode} {out[-300:]}")
    if mode != "lite":
        return
    for sub in ("check", "probe"):
        code, out, err = awbp(ws, sub, "--json")
        got = answer(out)
        nxt = str(got.get("next_command") or "")
        listed = (got.get("detail") or {}).get("next_commands") or []
        check(f"N5 {sub} --json: exit 2, a missing prerequisite", code == 2 and got.get("verdict") == "missing-prerequisite",
              (code, got))
        check(f"N5 {sub} --json: next_command is `task --finish`, not a task start awbp refuses while this task "
              f"is live", nxt.endswith("task --finish") and str(AWBP_PY) in nxt, nxt)
        check(f"N5 {sub} --json: detail.next_commands lists finish, then task ... --force-mode standard",
              len(listed) == 2 and listed[0] == nxt and "--force-mode standard" in listed[1]
              and '"<text>"' in listed[1], listed)
        check(f"N5 {sub}: the prose says the same", "--force-mode standard" in err and "--finish" in err, err[-500:])
    code, out, err = awbp(ws, "status")
    line = next((row for row in out.splitlines() if row.startswith("frozen suite")), "")
    check("N5 status: in a live lite task the frozen-suite line says finish first, not a bare task start",
          "--finish" in line and "--force-mode standard" in line, line)
    code, out, err = awbp(ws, "status", "--json")
    check("N5 status --json: a live lite task's next step is the gate", "run-pre-submit" in str(answer(out).get("next_command")),
          answer(out))

    # The printed commands, run as printed: the first finishes the task, the second starts it again
    # with a suite once <text> is filled in.
    code, out, err = awbp(ws, "check", "--json")
    got = answer(out)
    listed = (got.get("detail") or {}).get("next_commands") or [got.get("next_command") or ""]
    code, text = shell(str(got.get("next_command") or "echo missing"))
    lock = json.loads((ws / ".agentic" / "task.lock").read_text(encoding="utf-8"))
    check("N5: the printed next_command runs and finishes the task", code == 0 and bool(lock.get("finished_at")),
          f"exit {code} {text[-400:]}")
    if len(listed) == 2:
        restart = listed[1].replace('"<text>"', '"' + LITE_TASK + '"') + " --state-lives-in none"
        code, text = shell(restart)
        check("N5: the second listed command (with <text> filled in) starts the task again with a frozen suite",
              code == 0 and (ws / ".agentic" / "check-suite.json").is_file(), f"exit {code} {text[-500:]}")


def test_finish_without_task() -> None:
    ws = repo("no-task")
    awbp(ws, "init")
    code, out, err = awbp(ws, "task", "--finish")
    check("N6 task --finish with no task: exit 2 (missing prerequisite), not 1", code == 2, f"exit {code} {out[-300:]}")
    check("N6: it still says there is no task", "no task" in out.lower(), out[-300:])
    code, out, err = awbp(ws, "task", "--finish", "--json")
    got = answer(out)
    check("N6 --json: exit 2 and verdict no-task", code == 2 and got.get("exit") == 2 and got.get("verdict") == "no-task",
          (code, got))
    fresh = SANDBOX / "never-initialised"
    fresh.mkdir()
    code, out, err = awbp(fresh, "task", "--finish")
    check("N6 in a folder awbp never touched: exit 2", code == 2, f"exit {code} {out[-300:]}")


def test_demo_json() -> None:
    code, out, err = awbp(SANDBOX, "demo", "--json")
    got = answer(out)
    check("M10 demo --json: accepted (not a usage error) and exit 0", code == 0, f"exit {code} {out[-200:]} {err[-300:]}")
    check("M10 demo --json: stdout is ONE JSON object with verdict, exit, next_command, files, detail",
          {"verdict", "exit", "next_command", "files", "detail"} <= set(got), got)
    done = subprocess.run([sys.executable, "-B", str(AWBP_DIR / "demo.py"), "--json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env(), timeout=600)
    text = done.stdout
    own = json.loads(text[text.rfind("\n{") + 1:]) if "\n{" in text else {}
    check("M10 demo --json: detail is demo.py's own --json result", bool(own) and got.get("detail") == own,
          (own, got.get("detail")))
    check("M10 demo --json: the demo's prose went to stderr, not stdout", "ARM 1" in err and "ARM 1" not in out,
          err[-200:])
    check("M10 demo --json: no provider call", (got.get("detail") or {}).get("provider_calls") == 0, got)
    code, out, err = awbp(SANDBOX, "demo")
    check("M10 demo without --json: unchanged prose, exit 0", code == 0 and "ARM 1" in out and not out.lstrip().startswith("{"),
          out[-200:])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_lite_next_command, test_finish_without_task, test_demo_json):
        try:
            test()
        except Exception as error:  # noqa: BLE001 - a crash is a failure; the next test still runs
            check(f"{test.__name__} ran", False, f"{type(error).__name__}: {error}")
    shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
