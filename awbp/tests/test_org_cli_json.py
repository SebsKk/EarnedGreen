#!/usr/bin/env python3
"""Org readiness O1, item 4: machine-readable output and one exit-code table.

  * task, check, probe and status take --json and then print ONE JSON object on
    stdout, {verdict, exit, next_command, files, detail}, and nothing else there (the
    human lines go to stderr). The exit-3 refusals and usage errors answer the same way.
  * one documented exit-code table (0 ok, 1 red, 2 usage or missing prerequisite,
    3 refused, 4 integrity failure, 5 stopped by budget or no progress) is shown in
    `awbp --help` and in each subcommand's help.
  * `awbp check` maps verification_loop.py's own codes onto it: 0 -> 0, 1 -> 1,
    2 (budget or no progress) -> 5, 3 (integrity) -> 4, anything else -> 1 and never
    called an integrity failure. It used to pass them through, so 3 meant "refused"
    in `task` and "tampered" in `check`, and 2 meant "missing prerequisite" in most
    subcommands and "stopped" in `check`.

    python -B awbp/tests/test_org_cli_json.py
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-json-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

PASS, FAIL = [], []
TABLE = {0: "ok", 1: "red", 2: "usage", 3: "refused", 4: "integrity", 5: "stopped"}


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def run(ws: Path, *args: str) -> tuple[int, str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS")}
    env["NO_COLOR"] = "1"
    done = subprocess.run([sys.executable, "-B", str(AWBP_PY), "--workspace", str(ws), *args], cwd=SANDBOX,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=600)
    return done.returncode, done.stdout, done.stderr


def one_object(label: str, code: int, stdout: str, verdict: str | None = None, exit_code: int | None = None) -> dict:
    """Assert stdout is exactly one JSON object with the contract's keys; return it."""
    try:
        answer = json.loads(stdout)
    except ValueError:
        answer = None
    check(f"item 4: {label}: stdout is exactly one JSON object and nothing else",
          isinstance(answer, dict) and stdout.strip().count("\n") == 0, stdout[:400])
    answer = answer if isinstance(answer, dict) else {}
    check(f"item 4: {label}: it has verdict, exit, next_command and files",
          {"verdict", "exit", "next_command", "files"} <= set(answer), sorted(answer))
    check(f"item 4: {label}: its exit is the process exit code", answer.get("exit") == code,
          f"{answer.get('exit')} vs {code}")
    if verdict is not None:
        check(f"item 4: {label}: verdict {verdict}", answer.get("verdict") == verdict, answer.get("verdict"))
    if exit_code is not None:
        check(f"item 4: {label}: exit {exit_code} ({TABLE.get(exit_code)})", code == exit_code, f"exit {code}")
    return answer


def repo(name: str) -> Path:
    ws = SANDBOX / name
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text(
        "import unittest\nimport mod\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        self.assertIn(mod.value(), (1, 2))\n", encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    return ws


def test_json_objects() -> None:
    ws = repo("flow")
    code, out, err = run(ws, "status", "--json")
    one_object("status, not initialised", code, out, "not-initialised", 2)
    run(ws, "init")
    code, out, err = run(ws, "task", "--json")
    one_object("task with no text", code, out, "usage", 2)
    code, out, err = run(ws, "task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard",
                         "--state-lives-in", "none", "--json")
    answer = one_object("task, prepared", code, out, "prepared", 0)
    check("item 4: task: next_command is runnable and the files name the appendix and the suite",
          str(AWBP_PY) in str(answer.get("next_command")) and "appendix" in answer.get("files", {})
          and "check_suite" in answer.get("files", {}), answer)
    check("item 4: task: the human lines went to stderr", "Prepared. Next:" in err, err[-300:])
    code, out, err = run(ws, "task", "a second agent's task", "--json")
    answer = one_object("task refused (a LIVE task)", code, out, "refused", 3)
    check("item 4: the refusal's next_command is the git worktree command",
          str(answer.get("next_command", "")).startswith("git worktree add"), answer.get("next_command"))
    code, out, err = run(ws, "status", "--json")
    one_object("status, live task", code, out, "live", 0)
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    code, out, err = run(ws, "check", "--json")
    one_object("check", code, out)
    code, out, err = run(ws, "probe", "--json")
    answer = one_object("probe", code, out)
    check("item 4: probe: the verdict and its counts are in the object",
          answer.get("verdict") in ("EARNED", "NOT EARNED") and "counts" in answer.get("detail", {}), answer)
    code, out, err = run(ws, "task", "--finish", "--json")
    one_object("task --finish", code, out, "finished", 0)

    claimed = repo("claimed")
    (claimed / ".agentic").mkdir()
    (claimed / ".agentic" / "project.json").write_text(json.dumps({"test": {}}), encoding="utf-8")
    (claimed / ".agentic" / "task.claim").write_text(json.dumps({
        "schema_version": 1, "pid": os.getpid(), "host": socket.gethostname(), "platform": sys.platform,
        "started_at": "2026-01-01T00:00:00Z", "token": "planted", "by": "awbp task"}), encoding="utf-8")
    code, out, err = run(claimed, "task", "Fix a typo in a comment", "--json")
    one_object("task refused (another run holds the claim)", code, out, "refused", 3)
    code, out, err = run(ws, "check", "--json", "--no-such-flag")
    one_object("a usage error under --json", code, out, "usage", 2)


def test_help_shows_the_table() -> None:
    import awbp as cli
    parser = cli.build_parser()
    texts = {"awbp": parser.format_help()}
    sub = next(action for action in parser._actions if action.__class__.__name__ == "_SubParsersAction")
    for name, subparser in sub.choices.items():
        if name == "knowledge":
            texts[name] = subprocess.run([sys.executable, "-B", str(AWBP_PY), "knowledge", "--help"],
                                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                                         timeout=120).stdout
        else:
            texts[name] = subparser.format_help()
    for name, text in texts.items():
        lines = [line.strip() for line in text.splitlines()]
        rows = {code: any(line.startswith(f"{code}  ") and word in line.lower() for line in lines)
                for code, word in TABLE.items()}
        check(f"item 4: `{name} --help` shows the exit-code table", all(rows.values()), text[-700:])


def test_check_maps_the_loop_codes() -> None:
    for loop, expected, verdict, words in ((0, 0, "green", "GREEN"), (1, 1, "red", "RED"),
                                           (2, 5, "stopped", "STOPPED"), (3, 4, "integrity-failure", "integrity"),
                                           (7, 1, "unexpected-exit", "NOT a proven integrity failure")):
        ws = SANDBOX / f"loop-{loop}"
        (ws / ".agentic").mkdir(parents=True)
        (ws / ".agentic" / "check-suite.json").write_text(json.dumps({"checks": []}), encoding="utf-8")
        (ws / ".agentic" / "verification_loop.py").write_text(f"import sys\nsys.exit({loop})\n", encoding="utf-8")
        code, out, err = run(ws, "check")
        check(f"item 4: loop exit {loop} -> awbp check exit {expected} and says {words}",
              code == expected and words in out, f"exit {code}: {out[:200]}")
        code, out, err = run(ws, "check", "--json")
        one_object(f"check with loop exit {loop}", code, out, verdict, expected)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_json_objects, test_help_shows_the_table, test_check_maps_the_loop_codes):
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
