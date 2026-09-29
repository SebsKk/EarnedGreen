#!/usr/bin/env python3
"""Org readiness O1, items 1 and 2: every command awbp tells an agent to run is runnable,
and `awbp task` ends with ONE ordered Next list.

Item 1. Nothing puts `awbp` on PATH, yet awbp's own messages said `awbp init`,
`awbp task --finish`, `(awbp facts --report)` and so on. Every line that TELLS the
reader to run an awbp subcommand must carry the runnable form (this interpreter, -B,
the absolute awbp.py, plus --workspace when the workspace is not the current
directory). A descriptive mention ("another awbp task is starting") is not an
instruction; one at the start of a line, after a colon or bracket, or after
run/re-run/then/next/use/try/declare/fix is.

Item 2. After `awbp task`: read the appendix; build the oracle first when the ORACLE
PLAN says so (merged into the same list); implement; check; probe; the pre-submit gate
(its exact command); task --finish. The appendix names the same awbp commands instead
of `python .agentic/verification_loop.py step`, and that step, run directly, refreshes
.agentic/task.lock so the task never looks abandoned.

    python -B awbp/tests/test_org_cli_runnable.py
"""
from __future__ import annotations

import itertools
import json
import os
import re
import shlex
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
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-runnable-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

PASS, FAIL = [], []
SUBS = "init|task|author|admit|check|probe|adversary|status|demo|support|facts|mcp|knowledge"
BARE = re.compile(r"(?<![\w/.\\-])awbp (" + SUBS + r")\b")
INSTRUCTION_BEFORE = re.compile(
    r"(?:^\s*(?:\d+\.|[-*·])?\s*|[:(]\s*|\b(?:run|re-run|rerun|then|next|use|try|declare(?: one)?|fix)\s*)"
    r"[`'\"]?$", re.I)


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def env() -> dict:
    out = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS")}
    out["NO_COLOR"] = "1"
    return out


def forms(*parts: str) -> list[str]:
    """Every way a printed command can render these tokens in a row: bare, double-quoted
    (cmd.exe, and any backslash path for Git Bash), list2cmdline or shlex.quote (a POSIX
    shell, PowerShell's single quotes). A path with a space or a non-ASCII letter is
    quoted, so a bare marker would miss it."""
    options = [sorted({part, f'"{part}"', subprocess.list2cmdline([part]), shlex.quote(part)}) for part in parts]
    return [" ".join(combo) for combo in itertools.product(*options)]


def has_command(text: str, *parts: str) -> bool:
    return any(form in text for form in forms(*parts))


def awbp(ws: Path, *args: str, cwd: Path | None = None) -> tuple[int, str]:
    argv = [sys.executable, "-B", str(AWBP_PY)]
    if cwd is None or Path(cwd).resolve() != ws.resolve():
        argv += ["--workspace", str(ws)]
    done = subprocess.run(argv + list(args), cwd=cwd or SANDBOX, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env(), timeout=600)
    return done.returncode, done.stdout + done.stderr


def repo(name: str, green: bool = True) -> Path:
    ws = SANDBOX / name
    (ws / "tests").mkdir(parents=True)
    body = "self.assertIn(mod.value(), (1, 2))" if green else "self.assertEqual(mod.value(), 99)"
    (ws / "tests" / "test_a.py").write_text(
        f"import unittest\nimport mod\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        {body}\n",
        encoding="utf-8")
    (ws / "mod.py").write_text("# a comment with a tpyo\ndef value():\n    return 1\n", encoding="utf-8")
    return ws


def oracle_lines(ws: Path) -> set[str]:
    """The ORACLE PLAN's own rendered lines (oracle_plan.py's text, another owner's)."""
    path = ws / ".agentic" / "oracle-plan.json"
    if not path.is_file():
        return set()
    import oracle_plan
    return {line.strip() for line in oracle_plan.render(json.loads(path.read_text(encoding="utf-8"))).splitlines()}


def bare_instructions(text: str, skip: set[str] = frozenset()) -> list[str]:
    """Lines that tell the reader to run a bare `awbp <sub>` without the runnable form."""
    runnable = (str(AWBP_PY), str(AWBP_PY).replace("\\", "\\\\"))
    bad = []
    for line in text.splitlines():
        if line.strip() in skip or any(r in line for r in runnable):
            continue
        for match in BARE.finditer(line):
            if INSTRUCTION_BEFORE.search(line[:match.start()]):
                bad.append(line.strip()[:220])
                break
    return bad


def test_runnable_everywhere() -> None:
    outputs: dict[str, tuple[str, set]] = {}
    ws = repo("green")
    for label, args in (("init", ["init"]),
                        ("task", ["task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard",
                                  "--state-lives-in", "none"]),
                        ("refused", ["task", "a second agent's task"]),
                        ("no-text", ["task"]),
                        ("status", ["status"]),
                        ("author", ["author"]),
                        ("adversary-brief", ["adversary"]),
                        ("support", ["support"])):
        code, out = awbp(ws, *args)
        outputs[label] = (out, oracle_lines(ws))
        if label == "task":
            check("fixture: the standard task prepared (exit 0)", code == 0, out[-600:])
            check("item 2: the task names no dead '(awbp facts --report)' pointer", "facts --report" not in out)
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    for label, args in (("check", ["check"]), ("probe", ["probe"]), ("finish", ["task", "--finish"])):
        outputs[label] = (awbp(ws, *args)[1], set())

    lite = repo("lite")
    outputs["lite-init"] = (awbp(lite, "init")[1], set())
    code, out = awbp(lite, "task", "Fix a typo in a comment", "--state-lives-in", "none")
    outputs["lite-task"] = (out, oracle_lines(lite))
    for label, args in (("lite-check", ["check"]), ("lite-probe", ["probe"]), ("lite-admit", ["admit", "x.md"])):
        outputs[label] = (awbp(lite, *args)[1], set())

    red = repo("red", green=False)
    outputs["red-init"] = (awbp(red, "init")[1], set())
    code, out = awbp(red, "task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard",
                     "--state-lives-in", "none")
    outputs["red-task"] = (out, oracle_lines(red))
    check("fixture: the red repo's task carries the NO REPO-TESTS CHECK notice", "NO REPO-TESTS CHECK" in out, out[-500:])

    fresh = SANDBOX / "not-initialised"
    fresh.mkdir()
    outputs["uninitialised-status"] = (awbp(fresh, "status")[1], set())
    outputs["uninitialised-finish"] = (awbp(fresh, "task", "--finish")[1], set())

    # The same, run FROM the workspace: the runnable form then has no --workspace.
    code, out = awbp(ws, "status", cwd=ws)
    outputs["status-in-cwd"] = (out, set())

    for label, (text, skip) in outputs.items():
        bad = bare_instructions(text, skip)
        check(f"item 1: {label}: every line that says to run an awbp subcommand carries the runnable form",
              not bad, bad[:4])
        check(f"item 1: {label}: never 'python -m awbp' (it fails from any other repository)",
              "python -m awbp" not in text)
    check("item 1: from another folder the runnable form carries --workspace",
          has_command(outputs["status"][0], "--workspace", str(ws)), outputs["status"][0][-400:])
    check("item 1: from the workspace itself the runnable form has no --workspace",
          str(AWBP_PY) in outputs["status-in-cwd"][0] and "--workspace" not in outputs["status-in-cwd"][0],
          outputs["status-in-cwd"][0][-400:])

    # The notices prepare_context writes into the pack (read by the agent later) are runnable too.
    appendix = (ws / ".agentic" / "agent_prompt_appendix.txt").read_text(encoding="utf-8")
    check("item 2: the appendix no longer sends the agent to run verification_loop.py directly",
          "verification_loop.py step" not in appendix, appendix[:300])
    for sub in ("check", "probe", "task --finish"):
        check(f"item 2: the appendix names the runnable {sub} command",
              has_command(appendix, str(AWBP_PY), "--workspace", str(ws), *sub.split()), appendix[-900:])
    check("item 2: the appendix names the pre-submit gate's script", "run-pre-submit" in appendix, appendix[-600:])
    check("item 1: the appendix has no bare awbp instruction", not bare_instructions(appendix),
          bare_instructions(appendix))
    suite = json.loads((red / ".agentic" / "check-suite.json").read_text(encoding="utf-8"))
    notice = (suite.get("repo_tests") or {}).get("notice") or ""
    check("item 1: the NO REPO-TESTS notice in the pack carries runnable init/--finish/task commands",
          notice.count(str(AWBP_PY)) >= 3 and "awbp init" in notice, notice)


def test_next_list_order() -> None:
    ws = repo("order")
    awbp(ws, "init")
    code, out = awbp(ws, "task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard",
                     "--state-lives-in", "none")
    tail = out.split("Prepared. Next:")[-1]
    lines = [line.strip() for line in tail.splitlines() if re.match(r"^\s+\d+\. ", line)]
    joined = "\n".join(lines)
    command = (str(AWBP_PY), "--workspace", str(ws))
    markers = (["agent_prompt_appendix.txt"], ["implement the change"], forms(*command, "check"),
               forms(*command, "probe"), ["pre-submit gate"], forms(*command, "task", "--finish"))
    order = [next((i for i, line in enumerate(lines) if any(form in line for form in marker)), -1)
             for marker in markers]
    check("item 2: one ordered list: appendix, implement, check, probe, the gate, --finish",
          code == 0 and all(p >= 0 for p in order) and order == sorted(order) and len(set(order)) == len(order),
          f"{order}\n{joined}")
    enforcement = json.loads((ws / ".agentic" / "enforcement.json").read_text(encoding="utf-8"))
    platform = "windows" if os.name == "nt" else "posix"
    recorded = enforcement["completion_commands"][platform]
    gate_line = next((line for line in lines if "pre-submit gate" in line), "")
    script = str(ws / ".agentic" / ("run-pre-submit.ps1" if os.name == "nt" else "run-pre-submit.sh"))
    check("item 2: the gate step is the exact enforcement.json command (absolute script from another folder)",
          recorded.split(".agentic/")[0] in gate_line and script in gate_line, f"{recorded} | {gate_line}")
    oracle = next((line for line in lines if "ORACLE PLAN" in line), "")
    check("item 2: the ORACLE PLAN's advice is merged into the list (repo-tests: already built, before implement)",
          "repo-tests" in oracle and joined.find(oracle) < joined.find("implement the change"), joined)

    import awbp as cli
    context = cli.Context(ws)
    suite = json.loads((ws / ".agentic" / "check-suite.json").read_text(encoding="utf-8"))
    plan = {"verdict": "STRONG", "strongest_available": ["diff-derived"],
            "sources": [{"source": "diff-derived", "available": True, "how": "oracle_cli derive: ..."}]}
    steps = cli.next_steps(context, plan, suite)
    names = [step["step"] for step in steps]
    oracle_step = next((step for step in steps if step["step"] == "oracle"), {})
    manifest = json.loads((AWBP_DIR.parent / "Runtime" / "stable" / "manifest.json").read_text(encoding="utf-8-sig"))
    entry = str(AWBP_DIR.parent / manifest["oracle_entry_point"])
    check("item 2: a diff-derived STRONG plan puts 'build the oracle' before implement",
          "oracle" in names and names.index("oracle") < names.index("implement"), names)
    check("item 2: ... with the runnable oracle_cli derive command and the oracle guide",
          entry in (oracle_step.get("command") or "") and " derive " in (oracle_step.get("command") or "")
          and manifest["oracle_guide"].split("/")[-1] in oracle_step.get("text", ""), oracle_step)
    lite_steps = [step["step"] for step in cli.next_steps(context, {"verdict": "WEAK"}, None)]
    check("item 2: a task without a suite lists appendix, implement, the gate and --finish (no check or probe)",
          lite_steps == ["read", "implement", "gate", "finish"], lite_steps)


def test_loop_step_refreshes_lock() -> None:
    ws = repo("refresh")
    awbp(ws, "init")
    awbp(ws, "task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard", "--state-lives-in", "none")
    agentic = ws / ".agentic"
    lock_path = agentic / "task.lock"
    old = (datetime.now(timezone.utc) - timedelta(hours=3.5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def step() -> None:
        subprocess.run([sys.executable, "-B", str(agentic / "verification_loop.py"), "step", "--suite",
                        str(agentic / "check-suite.json"), "--workspace", str(ws)], cwd=ws, capture_output=True,
                       env=env(), timeout=300)

    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    lock["last_activity"] = old
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    step()
    after = json.loads(lock_path.read_text(encoding="utf-8")).get("last_activity", "")
    fresh = datetime.fromisoformat(after.replace("Z", "+00:00")) > datetime.now(timezone.utc) - timedelta(minutes=5)
    check("item 2: the pack's verification_loop step refreshes task.lock's last_activity", fresh, after)
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    lock.update(last_activity=old, finished_at=old)
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    step()
    check("item 2: ... and never revives a finished task",
          json.loads(lock_path.read_text(encoding="utf-8")).get("last_activity") == old)
    lock_path.unlink()
    step()
    check("item 2: ... and never creates a lock", not lock_path.exists())
    import awbp as cli
    import verification_loop
    check("item 2: awbp.py and the loop name the same lock file", cli.TASK_LOCK == verification_loop.TASK_LOCK)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_runnable_everywhere, test_next_list_order, test_loop_step_refreshes_lock):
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
