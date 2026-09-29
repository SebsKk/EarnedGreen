#!/usr/bin/env python3
"""Org readiness O1, item 5: no dead or broken pointers in awbp's own words.

  * `awbp task` printed "(awbp facts --report)", which argparse rejects (there is no
    --report); it now names the runnable `facts` command, and that command runs.
  * --strategy's help said "execution_strategy.py --list" with no path; it now gives
    the runnable form (or the MCP tool eg_execution_strategy).
  * --task-file and init --no-verify had no help text.
  * `awbp knowledge --help` showed an empty "rest" argument; it now lists the
    knowledge subcommands.
  * `awbp --version` prints the release in Runtime/stable/manifest.json.

    python -B awbp/tests/test_org_cli_pointers.py
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-pointers-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def env() -> dict:
    out = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS")}
    out["NO_COLOR"] = "1"
    return out


def run(argv: list[str] | str, cwd: Path = SANDBOX) -> tuple[int, str]:
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env(), timeout=600)
    return done.returncode, done.stdout + done.stderr


def split(command: str) -> list[str] | str:
    """A printed command, ready to run the way its platform runs it, for any path.

    Windows: the command line itself, which CreateProcess splits exactly as it was quoted
    (double quotes, eg_paths.join_command); shlex with posix=False kept the quotes around a
    path with a space, so a checkout under "Earned Green" could not run. A PowerShell form
    is the same line behind the call operator "& ", which is not part of the command.
    POSIX: shlex.split, the inverse of shlex.join."""
    if os.name == "nt":
        return command[2:] if command.startswith("& ") else command
    return shlex.split(command)


def test_facts_pointer() -> None:
    import facts_store
    ws = SANDBOX / "gaps"
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text("import unittest\n\nclass T(unittest.TestCase):\n"
                                            "    def test_a(self):\n        self.assertTrue(True)\n", encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "project.json").write_text(json.dumps({"test": {}}), encoding="utf-8")
    facts_store.store_for(ws).record("o1-gap", "gap", "a capability nobody built yet", source="test",
                                     now="2026-09-28T00:00:00+00:00")
    code, out = run([sys.executable, "-B", str(AWBP_PY), "--workspace", str(ws), "task", "Fix a typo in a comment",
                     "--state-lives-in", "none"])
    line = next((row for row in out.splitlines() if "Open gaps recorded" in row), "")
    check("fixture: the task mentions the open gap", code == 0 and bool(line), out[-400:])
    check("item 5: no '(awbp facts --report)' (argparse rejects --report)", "facts --report" not in out, line)
    command = line.split("list them:", 1)[-1].strip().rstrip(")") if "list them:" in line else ""
    code, text = run(split(command)) if command else (-1, "")
    check("item 5: the facts pointer is a runnable command that works and lists the gap",
          str(AWBP_PY) in command and code == 0 and "o1-gap" in text, f"{command!r} exit {code} {text[-300:]}")


def test_help_texts() -> None:
    import awbp as cli
    parser = cli.build_parser()
    sub = next(action for action in parser._actions if action.__class__.__name__ == "_SubParsersAction")
    task_help = " ".join(sub.choices["task"].format_help().split())
    init_help = " ".join(sub.choices["init"].format_help().split())
    check("item 5: --strategy's help no longer points at a bare 'execution_strategy.py --list'",
          not re.search(r"\(execution_strategy\.py --list\)", task_help), task_help[:600])
    script = str(AWBP_DIR / "execution_strategy.py")
    check("item 5: --strategy's help gives the runnable list command or the MCP tool",
          script in task_help.replace(" ", "") or script in task_help or "eg_execution_strategy" in task_help,
          task_help[:900])
    code, out = run([sys.executable, "-B", script, "--list"])
    check("item 5: that list command runs", code == 0 and "solo" in out, out[-300:])
    def help_of(subparser, option: str) -> str:
        return next((action.help or "" for action in subparser._actions if option in action.option_strings), "")

    block = help_of(sub.choices["task"], "--task-file")
    check("item 5: --task-file has help text", "file" in block.lower() and "task" in block.lower(), block)
    block = help_of(sub.choices["init"], "--no-verify")
    check("item 5: init --no-verify has help text", len(block) > 30 and "test" in block.lower(), block)
    check("fixture: both appear in the rendered help", "--task-file" in task_help and "--no-verify" in init_help)


def test_knowledge_help_and_version() -> None:
    code, out = run([sys.executable, "-B", str(AWBP_PY), "knowledge", "--help"])
    check("item 5: `awbp knowledge --help` lists the knowledge subcommands",
          code == 0 and all(name in out for name in ("check", "build", "find", "install-skill")), out[:600])
    manifest = json.loads((AWBP_DIR.parent / "Runtime" / "stable" / "manifest.json").read_text(encoding="utf-8-sig"))
    code, out = run([sys.executable, "-B", str(AWBP_PY), "--version"])
    check("item 5: `awbp --version` prints the manifest's release",
          code == 0 and manifest["release"] in out, f"exit {code}: {out[:200]}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_facts_pointer, test_help_texts, test_knowledge_help_and_version):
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
