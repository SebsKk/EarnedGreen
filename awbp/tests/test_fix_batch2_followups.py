#!/usr/bin/env python3
"""Batch-2 follow-ups to the owner decisions of 2026-09-28 (B1 strategy, B2 model
advice, the W4 audit). One check group per item; each group was seen failing on
the code before its fix.

  [1] prepare_context froze `python3 -m unittest discover -s tests` as the
      public-tests acceptance check whenever tests/ existed and no GREEN detected
      command was available, including after awbp init recorded the suite red, a
      missing runner, or --no-verify. The fallback is now only for a repository
      where detection has not run (no project.json, or no test block). Otherwise
      no repo-test check is frozen and the pack, and awbp task's output, say why
      and what to do.
  [2] awbp task ended with "Next: awbp author ... CLEAN-CONTEXT subagent", the
      step the owner made optional (self-authored checks measured zero lift).
      The next steps are now implement, awbp check, awbp probe. Since the keep
      review of 2026-10-03 neither author (deprecated) nor admit (opt in) is named.
  [3] awbp probe's EARNED line said "every substantive hunk is necessary" while
      the code also accepts hunks whose revert leaves a .py file unparseable;
      the line now states that count. NOTHING TO PROBE said "the workspace
      matches the baseline" for any diff with no substantive hunk (comment-,
      blank-line- or import-only, or suite-owned files only).
  [4] awbp.py's module docstring (also its --help description) now lists every
      subcommand the parser has.
  [5] pre_submit_gate reported provenance "authored" for every strategy record,
      including an undeclared one; it now repeats the record's own provenance
      and declared fields. The instrument-hygiene comment is exact to the code.
  [6] #41: execution_strategy.resolve and resolve_capability_profile.resolve
      reported automation_allowed True; it is False by default with the same
      plain reason the pack uses. Strategy records never name a model version.
  [7] prepare_context's lite notice sent the reader to re-run with --force-mode
      while the lite task is live, which awbp task now refuses; it says
      "awbp task --finish" first.

Found by the independent batch-2 verifier (scratchpad verify-batch2.json):
  [8] two awbp task runs with a finished previous task both archived it: the
      lock was claimed only after the moves. An exclusive claim (.agentic/
      task.claim, created with O_EXCL) is now taken before anything is moved and
      held until the new task.lock exists; the loser stops (exit 3) and touches
      nothing. A claim whose process has ended is broken at once; one whose
      process cannot be checked (another host or platform, or unreadable) after
      10 minutes. Reproduced with two real CLI processes, one slowed.
  [9] a gate PASS finished the task even when awbp activity came after it.
 [10] a strategy record from an older awbp (no "declared" field) counted as
      declared, so status and support briefed an applied proposal.
 [11] a later `awbp task --strategy` used the --risk default (medium), not the
      risk the task was started with.
 [12] status always said live (it refreshed before reading); a corrupt lock was
      labelled "legacy (no task.lock)" and archived as "<time>-.lock)"; a future
      time in the lock kept a task live forever and printed a negative age; an
      expired catalogue was flagged not expired when no slot resolved.
 [13] #41 everywhere: the MCP tools eg_resolve_model and eg_execution_strategy,
      the resolve_capability_profile CLI and a declared pack record say
      automation_allowed false with the plain reason; no stale version.

Every awbp command under test runs in THIS process (its child steps are real
subprocesses), so a bite run can swap one fix back out by monkeypatching. Every
fixture lives in a temp folder and is removed; AWBP_ANCHOR_DIR points at a temp
folder, never the real home.

    python -B tests/test_fix_batch2_followups.py
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ANCHORS = tempfile.mkdtemp(prefix="awbp-f5-anchors-")
os.environ["AWBP_ANCHOR_DIR"] = ANCHORS          # inherited by every child step
os.environ.pop("AWBP_FORCE_MODE", None)
os.environ.pop("AWBP_TASK_IDLE_HOURS", None)

AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))
sys.dont_write_bytecode = True

import awbp                                      # noqa: E402
import execution_strategy                        # noqa: E402
import pre_submit_gate                           # noqa: E402
import prepare_context                           # noqa: E402
import project_detect                            # noqa: E402
import resolve_capability_profile as rcp         # noqa: E402

# Item 5 reads the gate's comment as text; a bite run points this at the old file.
GATE_SOURCE = AWBP / "pre_submit_gate.py"

PASS: list[str] = []
FAIL: list[str] = []
UNITTEST_FALLBACK = ["python3", "-m", "unittest", "discover", "-s", "tests"]
GREEN_TEST = ("import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
              "        self.assertTrue(True)\n")
RED_TEST = ("import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
            "        self.assertEqual(1, 2)\n")
TASK = "Change value() in mod.py so it returns 2."


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:600] if detail and not condition else ''}")


def guarded(item: str):
    """A crash inside one item is that item's failure, never the whole run's."""
    def wrap(function):
        def run(*args):
            try:
                function(*args)
            except Exception as error:  # noqa: BLE001
                FAIL.append(f"{item} {function.__name__} raised {type(error).__name__}: {error}")
        return run
    return wrap


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def child_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH")}
    env.update(NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def run_awbp(handler: str, ws: Path, argv: list[str], stub_steps: bool = False) -> tuple[int, str, str]:
    """One awbp command in this process: (exit, awbp's own lines, the child steps' output).
    stub_steps skips the child steps (prepare_context, project_detect, the probe) entirely."""
    args = awbp.build_parser().parse_args(["--workspace", str(ws), *argv])
    child: list[str] = []

    def capturing(script: str, arguments: list[str]) -> int:
        if stub_steps:
            return 0
        done = subprocess.run([sys.executable, "-B", str(AWBP / script), *arguments],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=child_env(), timeout=600)
        child.append(done.stdout + done.stderr)
        return done.returncode

    original = awbp.run_step
    awbp.run_step = capturing
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            try:
                code = getattr(awbp, handler)(awbp.Context(ws), args)
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else 1
    finally:
        awbp.run_step = original
    return code, buffer.getvalue(), "\n".join(child)


def repo(root: Path, name: str, test_body: str | None = GREEN_TEST, extra: dict | None = None) -> Path:
    ws = root / name
    if test_body is not None:
        write(ws / "tests" / "test_a.py", test_body)
    write(ws / "mod.py", "def value():\n    return 1\n")
    for rel, text in (extra or {}).items():
        write(ws / rel, text)
    return ws


def public_tests(suite: dict) -> dict | None:
    return next((row for row in suite.get("checks", []) if row.get("id") == "public-tests"), None)


# ── [1] no invented repo-test command once detection has run ─────────────────
@guarded("[1]")
def item1_fallback(root: Path) -> None:
    red = repo(root, "red", RED_TEST)
    project_detect.init(red)
    missing = repo(root, "runner-missing")
    write(missing / ".agentic" / "project.json", json.dumps({
        "schema_version": 1,
        "test": {"command": ["python3", "-m", "f5_no_such_runner"], "runner": "pytest", "evidence": "fixture",
                 "baseline_run": {"ran": False, "runner_missing": True, "missing": "f5_no_such_runner",
                                  "reason": "runner not installed"},
                 "fix": "pip install pytest"}}))
    unverified = repo(root, "no-verify")
    project_detect.init(unverified, verify=False)
    no_command = repo(root, "no-command", None, {"tests/helpers.py": "X = 1\n"})
    project_detect.init(no_command)
    green = repo(root, "green")
    project_detect.init(green)
    never = repo(root, "never-initialised")
    empty_block = repo(root, "empty-test-block")
    write(empty_block / ".agentic" / "project.json", json.dumps({"test": {}}))

    def test_block(ws: Path) -> dict:
        return load(ws / ".agentic" / "project.json").get("test") or {}

    check("[1] fixture: init recorded the red suite red", (test_block(red).get("baseline_run") or {}).get("green") is False)
    check("[1] fixture: --no-verify recorded no baseline run", "baseline_run" not in test_block(unverified))
    check("[1] fixture: init found no test command", test_block(no_command).get("command") is None,
          test_block(no_command))
    check("[1] fixture: init recorded the green suite green",
          (test_block(green).get("baseline_run") or {}).get("green") is True)

    for label, ws, word in (("red suite", red, "RED"), ("runner missing", missing, "not installed"),
                            ("--no-verify", unverified, "--no-verify"),
                            ("no test command", no_command, "no test command")):
        suite = prepare_context.compile_check_suite(ws, False)
        row = public_tests(suite)
        check(f"[1] {label}: no public-tests check is frozen", row is None, row)
        notice = str((suite.get("repo_tests") or {}).get("notice") or "")
        check(f"[1] {label}: the suite carries a plain notice", "NO REPO-TESTS CHECK" in notice, suite.get("repo_tests"))
        check(f"[1] {label}: the notice says why ({word})", word in notice, notice)
        check(f"[1] {label}: the notice says what to do (awbp init)", "awbp init" in notice, notice)
        check(f"[1] {label}: the suite records it froze no repo tests",
              (suite.get("repo_tests") or {}).get("frozen") is False, suite.get("repo_tests"))

    # Controls: the fallback is kept exactly where detection has not run.
    for label, ws in (("no project.json", never), ("project.json with an empty test block", empty_block)):
        suite = prepare_context.compile_check_suite(ws, False)
        row = public_tests(suite) or {}
        check(f"[1] control, {label}: the unittest fallback is still frozen", row.get("command") == UNITTEST_FALLBACK, row)
        check(f"[1] control, {label}: no notice", not (suite.get("repo_tests") or {}).get("notice"), suite.get("repo_tests"))
    suite = prepare_context.compile_check_suite(green, False)
    row = public_tests(suite) or {}
    check("[1] control, green init: the detected command is frozen",
          row.get("command") == test_block(green).get("command"), row)
    check("[1] control, green init: recorded as frozen, no notice",
          (suite.get("repo_tests") or {}).get("frozen") is True and not (suite.get("repo_tests") or {}).get("notice"),
          suite.get("repo_tests"))

    # The pack itself: the prompt the agent reads and the frozen suite on disk.
    task = red / ".agentic" / "task.md"
    write(task, TASK)
    result = prepare_context.prepare(task, red, red / ".agentic", [], forced_mode="standard")
    check("[1] prepare: the result carries the notice", "NO REPO-TESTS CHECK" in str(result.get("no_repo_tests")),
          result)
    appendix = (red / ".agentic" / "agent_prompt_appendix.txt").read_text(encoding="utf-8")
    check("[1] prepare: the agent's prompt carries the notice", "NO REPO-TESTS CHECK" in appendix, appendix[-400:])
    on_disk = load(red / ".agentic" / "check-suite.json")
    check("[1] prepare: the frozen suite on disk has no public-tests check", public_tests(on_disk) is None)


@guarded("[1]")
def item1_task_output(root: Path) -> None:
    ws = repo(root, "red-task", RED_TEST)
    project_detect.init(ws)
    code, own, child = run_awbp("cmd_task", ws, ["task", TASK, "--force-mode", "standard",
                                                  "--state-lives-in", "none"])
    check("[1] awbp task on a red repo prepares a suite", code == 0 and (ws / ".agentic" / "check-suite.json").is_file(),
          f"exit {code}\n{own[-300:]}\n{child[-300:]}")
    check("[1] awbp task's output carries the notice", "NO REPO-TESTS CHECK" in own + child, (own + child)[-600:])
    tail = own.split("Prepared")[-1]
    check("[1] awbp task's next steps say to fix the suite or re-run awbp init", "awbp init" in tail, tail)

    ws = repo(root, "init-no-verify")
    code, own, _ = run_awbp("cmd_init", ws, ["init", "--no-verify"])
    check("[1] awbp init --no-verify still exits 0 and says NOT verified", code == 0 and "NOT verified" in own,
          f"exit {code}\n{own[-300:]}")
    check("[1] awbp init --no-verify says awbp task will freeze no check that runs the tests",
          "freeze no check" in own, own[-300:])


# ── [2] next steps after awbp task ───────────────────────────────────────────
@guarded("[2]")
def item2_next_steps(root: Path) -> None:
    ws = repo(root, "green-task")
    project_detect.init(ws)
    code, own, child = run_awbp("cmd_task", ws, ["task", TASK, "--force-mode", "standard",
                                                  "--state-lives-in", "none"])
    check("[2] fixture: awbp task prepared a suite", code == 0 and "Prepared. Next:" in own, f"exit {code}\n{own[-400:]}")
    tail = own.split("Prepared. Next:")[-1]
    lines = [line.strip() for line in tail.splitlines() if line.strip()]
    check("[2] the first next step is to implement", bool(lines) and "implement" in lines[0].lower(), lines[:2])
    lowered = tail.lower()
    positions = [lowered.find("implement"), tail.find("awbp check"), tail.find("awbp probe")]
    check("[2] the next steps are implement, awbp check, awbp probe, in that order",
          all(p >= 0 for p in positions) and positions == sorted(positions), positions)
    check("[2] no CLEAN-CONTEXT author step", "CLEAN-CONTEXT" not in tail, tail)
    steering = [line for line in lines if ("awbp author" in line or "awbp admit" in line)
                and "optional" not in line.lower()]
    check("[2] awbp author/admit appear only as optional", not steering, steering)
    check("[2] awbp author and awbp admit are off the default path: neither is named after a task "
          "(keep review 2026-10-03: author deprecated, admit opt in)",
          not any("awbp author" in line or "awbp admit" in line for line in lines), lines)
    check("[2] control: a green init gives no repo-tests warning", "NO REPO-TESTS" not in own + child
          and "awbp init" not in tail, tail)


# ── [3] probe verdict wording ────────────────────────────────────────────────
def probe_fixture(ws: Path, baseline: dict[str, str], current: dict[str, str], checks: list[dict]) -> None:
    for rel, text in baseline.items():
        write(ws / ".agentic" / "baseline-workspace" / rel, text)
    for rel, text in current.items():
        write(ws / rel, text)
    write(ws / ".agentic" / "check-suite.json", json.dumps({"checks": checks}))


CHK = {"id": "c1", "kind": "acceptance", "command": ["python3", "chk.py"]}
CHECKER = "import a\nassert a.VALUE == 2\n"
BROKEN_BEFORE, BROKEN_AFTER = "a = 0\n1\nc = 0\n", "a = (\n1\n)\n"   # each revert alone is a SyntaxError


def verdict_lines(own: str) -> list[str]:
    return [line for line in own.splitlines() if line and not line.startswith(" ")]


@guarded("[3]")
def item3_probe(root: Path) -> None:
    ws = root / "earned-with-unjudged"
    probe_fixture(ws, {"a.py": "VALUE = 1\n", "b.py": BROKEN_BEFORE, "chk.py": CHECKER},
                  {"a.py": "VALUE = 2\n", "b.py": BROKEN_AFTER, "chk.py": CHECKER}, [CHK])
    code, own, _ = run_awbp("cmd_probe", ws, ["probe"])
    report = load(ws / ".agentic" / "necessity-report.json")
    check("[3] fixture: 1 necessary, 2 inconclusive-structural, 0 uncovered, earned",
          (report.get("necessary"), report.get("inconclusive_structural"), report.get("uncovered"),
           report.get("earned")) == (1, 2, 0, True), {k: report.get(k) for k in
                                                     ("necessary", "inconclusive_structural", "uncovered", "earned")})
    earned = [line for line in verdict_lines(own) if line.startswith("EARNED -")]
    line = earned[0] if earned else ""
    check("[3] the verdict is still EARNED (exit 0)", code == 0 and bool(earned), own[-300:])
    check("[3] EARNED states how many hunks are necessary (1 of 3)", "1 of 3" in line, line)
    check("[3] EARNED states how many could not be judged (2) and why",
          "2 could not be judged" in line and "unparseable" in line, line)
    check("[3] EARNED does not claim every hunk is necessary", "every substantive hunk" not in line, line)

    ws = root / "earned-partial-with-unjudged"
    probe_fixture(ws, {"a.py": "VALUE = 1\n", "b.py": BROKEN_BEFORE, "c.py": "X = 1\n", "chk.py": CHECKER},
                  {"a.py": "VALUE = 2\n", "b.py": BROKEN_AFTER, "c.py": "X = 2\n", "chk.py": CHECKER}, [CHK])
    code, own, _ = run_awbp("cmd_probe", ws, ["probe", "--max-hunks", "2"])
    report = load(ws / ".agentic" / "necessity-report.json")
    check("[3] fixture: truncated at 2 of 4, 1 necessary, 1 inconclusive",
          (report.get("truncated"), report.get("hunks_probed"), report.get("hunks_substantive"),
           report.get("necessary"), report.get("inconclusive_structural")) == (True, 2, 4, 1, 1),
          {k: report.get(k) for k in ("truncated", "hunks_probed", "hunks_substantive", "necessary",
                                      "inconclusive_structural")})
    partial = [line for line in verdict_lines(own) if line.startswith("EARNED FOR THE PROBED HUNKS ONLY")]
    line = partial[0] if partial else ""
    check("[3] a truncated EARNED keeps its caveat (2 of 4 probed)", bool(partial) and "2 of 4" in line, own[-300:])
    check("[3] a truncated EARNED does not say each probed hunk is necessary", "each is necessary" not in line, line)
    check("[3] a truncated EARNED states the unjudged hunk", "1 could not be judged" in line, line)

    ws = root / "comment-only"
    probe_fixture(ws, {"a.py": "VALUE = 2\n", "chk.py": CHECKER},
                  {"a.py": "# why the value is two\nVALUE = 2\n", "chk.py": CHECKER}, [CHK])
    code, own, _ = run_awbp("cmd_probe", ws, ["probe"])
    report = load(ws / ".agentic" / "necessity-report.json")
    check("[3] fixture: a comment-only change is nothing to probe with one hunk",
          report.get("nothing_to_probe") is True and report.get("hunks_total") == 1, report)
    check("[3] NOTHING TO PROBE on a comment-only change does not say the workspace matches the baseline",
          "NOTHING TO PROBE" in own and "matches the baseline" not in own, own[-300:])
    check("[3] NOTHING TO PROBE names comment, blank-line or import-only hunks",
          "comment" in own.lower() and "import" in own.lower() and "blank" in own.lower(), own[-400:])
    check("[3] NOTHING TO PROBE is still not a pass (exit non-zero)", code != 0, f"exit {code}")

    ws = root / "suite-owned-only"
    probe_fixture(ws, {"a.py": "VALUE = 2\n", "chk.py": CHECKER},
                  {"a.py": "VALUE = 2\n", "chk.py": "import a\nassert a.VALUE >= 2\n"}, [CHK])
    code, own, _ = run_awbp("cmd_probe", ws, ["probe"])
    check("[3] NOTHING TO PROBE when only the check suite's own file changed says so",
          "NOTHING TO PROBE" in own and "matches the baseline" not in own and "check suite" in own, own[-300:])

    ws = root / "empty-diff"
    probe_fixture(ws, {"a.py": "VALUE = 2\n", "chk.py": CHECKER}, {"a.py": "VALUE = 2\n", "chk.py": CHECKER}, [CHK])
    code, own, _ = run_awbp("cmd_probe", ws, ["probe"])
    check("[3] control: an empty diff is still NOTHING TO PROBE, exit non-zero",
          "NOTHING TO PROBE" in own and code != 0, own[-300:])


# ── [4] the module docstring lists every subcommand ──────────────────────────
@guarded("[4]")
def item4_docstring(_root: Path) -> None:
    parser = awbp.build_parser()
    sub = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    names = list(sub.choices)
    doc = awbp.__doc__ or ""
    for name in names:
        check(f"[4] the docstring lists awbp {name}", re.search(rf"^\s+awbp {name}\b", doc, re.M) is not None)
    for name in ("author", "admit"):
        line = next((row for row in doc.splitlines() if re.match(rf"^\s+awbp {name}\b", row)), "")
        check(f"[4] the docstring marks awbp {name} optional", "optional" in line.lower(), line)
    author_line = next((row for row in doc.splitlines() if re.match(r"^\s+awbp author\b", row)), "")
    check("[4] the docstring marks awbp author deprecated", "deprecated" in author_line.lower(), author_line)
    check("[4] the parser has the five subcommands the docstring used to miss",
          {"demo", "support", "facts", "knowledge", "mcp"} <= set(names), names)


# ── [5] the gate repeats the record's own provenance ─────────────────────────
def gate_execution(folder: Path, record: dict) -> dict:
    write(folder / "execution-strategy.json", json.dumps(record))
    original = pre_submit_gate.HERE
    pre_submit_gate.HERE = folder
    try:
        result = pre_submit_gate.validate({"schema_version": 2, "task_sha256": "0" * 64, "requirements": []},
                                          {}, folder, reexecute=False)
    finally:
        pre_submit_gate.HERE = original
    return result.get("execution_strategy") or {}


@guarded("[5]")
def item5_gate(root: Path) -> None:
    proposal = execution_strategy.propose("rename a helper", risk="medium")
    undeclared = gate_execution(root / "gate-undeclared", execution_strategy.undeclared(proposal))
    check("[5] undeclared: strategy undeclared", undeclared.get("strategy") == "undeclared", undeclared)
    check("[5] undeclared: provenance is the record's own (undeclared), not authored",
          undeclared.get("provenance") == "undeclared", undeclared)
    check("[5] undeclared: declared is false", undeclared.get("declared") is False, undeclared)
    check("[5] undeclared: no model roles", not undeclared.get("models"), undeclared)
    declared = gate_execution(root / "gate-declared", execution_strategy.declare(
        "solo", "a narrow mechanical rename that the repository's own tests pin completely"))
    check("[5] declared: provenance authored, declared true",
          declared.get("provenance") == "authored" and declared.get("declared") is True, declared)

    source = GATE_SOURCE.read_text(encoding="utf-8")
    check("[5] the stale comment ('is reported, not failed' for an example-less check) is gone",
          "A check with no `must_fire_on` example is reported, not failed" not in source)
    comment = source[source.find("EVERY FROZEN PREDICATE MUST PROVE"):source.find("hygiene = None")]
    check("[5] the comment says example-less checks are skipped", "skipped" in comment, comment[-600:])
    check("[5] the comment names both requirements for a selftest (pattern and example)",
          "pattern" in comment and "must_fire_on" in comment and "red_on" in comment, comment[-600:])
    check("[5] the comment says when 'no-examples' is reported", "no-examples" in comment, comment[-600:])


# ── [6] #41: automation off by default, no stale version ─────────────────────
def catalogue_times() -> tuple[dict, datetime, datetime]:
    catalog = load(rcp.REPO / "Models" / "providers.json")
    fresh = datetime.fromisoformat(catalog["generated_at"]) + timedelta(hours=1)
    expired = datetime.fromisoformat(catalog["expires_at"]) + timedelta(days=1)
    return catalog, fresh, expired


@guarded("[6]")
def item6_defaults(_root: Path) -> None:
    """Only arguments both the old and the new code accept."""
    _catalog, fresh, _expired = catalogue_times()
    reason = prepare_context.UNMEASURED_SWITCHING

    models = execution_strategy.resolve("reviewed")
    check("[6] execution_strategy.resolve: automation_allowed False by default",
          models.get("automation_allowed") is False, models)
    check("[6] execution_strategy.resolve: the pack's plain reason is given",
          reason in (models.get("automation_blocked_by") or []), models.get("automation_blocked_by"))
    record = execution_strategy.declare("council", "a wide migration of client billing data that cannot be undone")
    check("[6] a declared record (.agentic/execution-strategy.json) says automation_allowed False",
          record["models"].get("automation_allowed") is False, record["models"])
    for profile, risk in (("balanced-daily", "low"), ("architecture-high-risk", "critical")):
        decision = rcp.resolve("anthropic-claude-code", profile, risk, now=fresh)
        check(f"[6] resolve_capability_profile {profile}: automation_allowed False by default",
              decision.get("automation_allowed") is False, decision)
        check(f"[6] resolve_capability_profile {profile}: the pack's plain reason is given",
              reason in (decision.get("automation_blocked_by") or []), decision.get("automation_blocked_by"))


@guarded("[6]")
def item6_opt_in_and_versions(_root: Path) -> None:
    catalog, fresh, expired = catalogue_times()
    opted = execution_strategy.resolve("solo", allow_automation=True, now=fresh)
    check("[6] control: an explicit opt-in on a current catalogue allows it", opted.get("automation_allowed") is True,
          opted)
    stale = execution_strategy.resolve("solo", allow_automation=True, now=expired)
    check("[6] an expired catalogue blocks automation even with the opt-in",
          stale.get("automation_allowed") is False and any("expired" in r for r in stale.get("automation_blocked_by") or []),
          stale)
    decision = rcp.resolve("openai-codex", "balanced-daily", "low", now=fresh, allow_automation=True)
    check("[6] control: resolve_capability_profile opt-in on a current catalogue allows it",
          decision.get("automation_allowed") is True, decision)
    decision = rcp.resolve("openai-codex", "balanced-daily", "low", now=expired, allow_automation=True)
    check("[6] resolve_capability_profile: an expired catalogue still blocks it",
          decision.get("automation_allowed") is False and decision.get("catalog_expired") is True, decision)

    versions = set(re.findall(r"\b(gpt-[0-9][a-z0-9.]*(?:-[a-z0-9]+)*)", json.dumps(catalog)))
    check("[6] fixture: the catalogue names concrete versions to leak", len(versions) >= 3, versions)
    aliases = {"haiku", "sonnet", "opus", "fable"}
    leaks = []
    for strategy in sorted(execution_strategy.STRATEGIES):
        for provider in ("anthropic-claude-code", "openai-codex"):
            for when in (fresh, expired):
                try:
                    resolved = execution_strategy.resolve(strategy, "medium", provider, now=when)
                except TypeError:
                    resolved = execution_strategy.resolve(strategy, "medium", provider)
                text = json.dumps(resolved)
                leaks += [f"{strategy}/{provider}: {v}" for v in versions if v in text]
                roles = [row for row in [*resolved["roles"].values(), *resolved["council"]] if row]
                if provider == "anthropic-claude-code":
                    leaks += [f"{strategy}: non-alias {row.get('selector')}" for row in roles
                              if row.get("selector") and row["selector"] not in aliases]
    check("[6] no strategy record names a model version (Claude: aliases; OpenAI: tier selectors)", not leaks, leaks)


# ── [7] the lite notice says awbp task --finish first ────────────────────────
@guarded("[7]")
def item7_lite_notice(root: Path) -> None:
    notice = prepare_context.NO_SUITE_NOTICE
    finish = notice.find("awbp task --finish")
    check("[7] the lite notice says awbp task --finish", finish >= 0, notice)
    check("[7] ... before the --force-mode re-run",
          finish >= 0 and finish < notice.find("--force-mode standard") and finish < notice.find("AWBP_FORCE_MODE"),
          notice)
    check("[7] the lite notice says why (a new awbp task is refused while this one is live)",
          "live" in notice and "refused" in notice, notice)
    ws = repo(root, "lite")
    write(ws / ".agentic" / "project.json", json.dumps({"test": {}}))
    task = ws / ".agentic" / "task.md"
    write(task, "Fix a typo in a comment")
    result = prepare_context.prepare(task, ws, ws / ".agentic", [])
    check("[7] fixture: the typo task routed lite", result.get("mode") == "lite", result.get("mode"))
    check("[7] prepare's lite result carries the --finish advice",
          "awbp task --finish" in str(result.get("no_check_suite")), result.get("no_check_suite"))


# ── shared by items 8 to 12: a working copy holding a previous task ──────────
REASON = "a narrow mechanical rename that the repository's own tests pin completely"
PREVIOUS_STATE = {
    "task.md": "the previous task",
    "check-suite.json": '{"checks": []}',
    "loop-state.json": '{"iterations": 2}',
    "necessity-report.json": "{}",
    "execution-strategy.json": '{"strategy": "undeclared", "declared": false}',
    "mode-decision.json": '{"mode": "standard"}',
    "enforcement.json": "{}",
    "baseline-workspace/mod.py": "def value():\n    return 1\n",
}


def stamp(seconds_ago: float = 0.0) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def future_stamp(days: int = 3650) -> str:
    """A time in the future whenever the suite runs (was the fixed 2030-01-01T00:00:00Z)."""
    return stamp(-days * 86400.0)


def age(path: Path, seconds: float) -> None:
    moment = time.time() - seconds
    os.utime(path, (moment, moment))


def seed_previous(root: Path, name: str, lock: dict | None) -> Path:
    ws = repo(root, name)
    agentic = ws / ".agentic"
    write(agentic / "project.json", json.dumps({"test": {}}))
    for rel, text in PREVIOUS_STATE.items():
        write(agentic / rel, text)
    if lock is not None:
        base = {"schema_version": 1, "task_id": "20260101T000000Z-abc123", "short_id": "abc123",
                "started_at": stamp(6 * 3600), "last_activity": stamp(), "finished_at": None,
                "present_at_start": ["project.json"]}
        base.update(lock)
        write(agentic / "task.lock", json.dumps(base, indent=2))
    return ws


def archives(ws: Path) -> list[Path]:
    folder = ws / ".agentic" / "archive"
    return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


# ── [8] two awbp task runs at once: one claim, taken before anything moves ────
SLOW_MOVE = ("import os, shutil, time\n_move, _rename = shutil.move, os.rename\n"
             "def _slow_move(*args, **kwargs):\n    time.sleep(0.4)\n    return _move(*args, **kwargs)\n"
             "def _slow_rename(*args, **kwargs):\n    time.sleep(0.4)\n    return _rename(*args, **kwargs)\n"
             "shutil.move, os.rename = _slow_move, _slow_rename\n")
# A racer is the real CLI in its own process. Modules named in F5_RACER_PRELOAD are
# imported first: this test uses that to slow every move (shutil.move and
# os.rename) in ONE racer, and a bite run may use it to put old code back.
RACER_CODE = ("import os, sys\n"
              f"sys.path.insert(0, {str(AWBP)!r})\n"
              "for name in filter(None, os.environ.get('F5_RACER_PRELOAD', '').split(os.pathsep)):\n"
              "    __import__(name)\n"
              "import awbp\n"
              "awbp.main()\n")


def racer(ws: Path, site: Path, text: str, slow: bool) -> subprocess.Popen:
    env = child_env()
    env["PYTHONPATH"] = os.pathsep.join([str(site), *filter(None, [os.environ.get("F5_RACER_PYTHONPATH")])])
    preload = [p for p in os.environ.get("F5_RACER_PRELOAD", "").split(os.pathsep) if p]
    env["F5_RACER_PRELOAD"] = os.pathsep.join(preload + (["f5_slow_move"] if slow else []))
    return subprocess.Popen([sys.executable, "-B", "-c", RACER_CODE, "--workspace", str(ws), "task", text],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")


@guarded("[8]")
def item8_race(root: Path) -> None:
    ws = seed_previous(root, "race", {"finished_at": stamp(3600), "last_activity": stamp(3600)})
    site = root / "racer-site"
    write(site / "f5_slow_move.py", SLOW_MOVE)
    agentic = ws / ".agentic"
    slow = racer(ws, site, "Task LIMA: fix a typo in a comment", slow=True)
    deadline = time.time() + 120
    while time.time() < deadline and not archives(ws) and slow.poll() is None:
        time.sleep(0.02)
    inside = bool(archives(ws))
    fast = racer(ws, site, "Task WHISKEY: fix a typo in a comment", slow=False)
    fast_out = fast.communicate(timeout=600)[0]
    slow_out = slow.communicate(timeout=600)[0]
    codes = (slow.returncode, fast.returncode)
    check("[8] fixture: the slowed racer was archiving when the second one started", inside, slow_out[-300:])
    check("[8] exactly one racer starts its task and the other is refused (exit 3)",
          sorted(codes) == [0, 3], f"codes {codes}\nslow: {slow_out[-500:]}\nfast: {fast_out[-500:]}")
    check("[8] the racer that holds the claim (the one archiving) is the one that starts", codes == (0, 3),
          f"codes {codes}")
    found = archives(ws)
    check("[8] the previous task is archived into exactly one folder", len(found) == 1, [p.name for p in found])
    if found:
        missing = [rel for rel in [*PREVIOUS_STATE, "task.lock"] if not (found[0] / rel).exists()]
        check("[8] ... whole: every entry of the previous task is in that folder", not missing, missing)
        record = load(found[0] / "archive-record.json") if (found[0] / "archive-record.json").is_file() else {}
        check("[8] ... and its record lists no failed move", record.get("failed") == [], record.get("failed"))
    swept = [str(p.relative_to(agentic)) for folder in found for p in folder.rglob("task.md")
             if "LIMA" in p.read_text(encoding="utf-8") or "WHISKEY" in p.read_text(encoding="utf-8")]
    check("[8] no archive folder holds a new task's files", not swept, swept)
    lock = load(agentic / "task.lock") if (agentic / "task.lock").is_file() else {}
    record = load(agentic / "execution-strategy.json") if (agentic / "execution-strategy.json").is_file() else {}
    task_md = (agentic / "task.md").read_text(encoding="utf-8") if (agentic / "task.md").is_file() else ""
    check("[8] the live task's pack is whole and belongs to the winner",
          "LIMA" in task_md and lock.get("task_id") and record.get("task_id") == lock.get("task_id")
          and (agentic / "mode-decision.json").is_file(), f"{task_md[:40]!r} {lock.get('task_id')} {record.get('task_id')}")
    leaked = [str(p.relative_to(agentic)) for p in agentic.rglob("*") if p.is_file()
              and p.suffix in (".md", ".json", ".txt") and "WHISKEY" in p.read_text(encoding="utf-8", errors="replace")]
    check("[8] the refused racer left no trace in .agentic", not leaked, leaked)
    check("[8] the refused racer says another awbp task is starting here and names a git worktree",
          "another awbp task" in fast_out.lower() and "git worktree" in fast_out, fast_out[-600:])
    check("[8] no claim file is left behind", not any(agentic.glob("task.claim*")), list(agentic.glob("task.claim*")))
    check("[8] neither racer crashed", "Traceback" not in slow_out + fast_out, (slow_out + fast_out)[-600:])


def write_claim(ws: Path, pid: int, platform: str = sys.platform) -> Path:
    path = ws / ".agentic" / "task.claim"
    write(path, json.dumps({"schema_version": 1, "pid": pid, "host": socket.gethostname(), "platform": platform,
                            "started_at": stamp(), "token": "f5-test", "by": "awbp task"}))
    return path


@guarded("[8]")
def item8_stale_claim(root: Path) -> None:
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    try:
        ws = seed_previous(root, "claim-live", {"finished_at": stamp(3600)})
        claim = write_claim(ws, holder.pid)
        before = claim.read_bytes()
        code, own, _ = run_awbp("cmd_task", ws, ["task", "the next task", "--state-lives-in", "none"], stub_steps=True)
        check("[8] a claim held by a running process refuses the new task (exit 3)", code == 3, f"exit {code}\n{own[-400:]}")
        check("[8] ... touching nothing: no archive, the claim and the old lock unchanged",
              not archives(ws) and claim.read_bytes() == before
              and load(ws / ".agentic" / "task.lock").get("task_id") == "20260101T000000Z-abc123")
        check("[8] ... and says another awbp task is starting here", "another awbp task" in own.lower(), own[-400:])
    finally:
        holder.kill()
        holder.wait()

    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    ws = seed_previous(root, "claim-dead", {"finished_at": stamp(3600)})
    write_claim(ws, gone.pid)
    code, own, _ = run_awbp("cmd_task", ws, ["task", "the next task", "--state-lives-in", "none"], stub_steps=True)
    check("[8] a claim whose process has ended is broken and the task starts", code == 0 and len(archives(ws)) == 1,
          f"exit {code}\n{own[-400:]}")
    check("[8] ... it says it broke a stale claim", "stale claim" in own.lower(), own[-400:])
    check("[8] ... and leaves no claim file", not any((ws / ".agentic").glob("task.claim*")))

    for label, seconds, expect in (("fresh", 0, 3), ("20 min old", 1200, 0)):
        ws = seed_previous(root, f"claim-elsewhere-{seconds}", {"finished_at": stamp(3600)})
        age(write_claim(ws, 424242, platform="f5-another-platform"), seconds)
        code, own, _ = run_awbp("cmd_task", ws, ["task", "the next task", "--state-lives-in", "none"], stub_steps=True)
        check(f"[8] a claim whose process cannot be checked ({label}) gives exit {expect}", code == expect,
              f"exit {code}\n{own[-300:]}")
        ws = seed_previous(root, f"claim-empty-{seconds}", {"finished_at": stamp(3600)})
        empty = ws / ".agentic" / "task.claim"
        write(empty, "")
        age(empty, seconds)
        code, own, _ = run_awbp("cmd_task", ws, ["task", "the next task", "--state-lives-in", "none"], stub_steps=True)
        check(f"[8] an empty claim ({label}) gives exit {expect}", code == expect, f"exit {code}\n{own[-300:]}")


# ── [9] a gate PASS finishes the task only if nothing happened after it ──────
@guarded("[9]")
def item9_gate_then_activity(root: Path) -> None:
    ws = seed_previous(root, "gate-then-check", {"last_activity": stamp()})
    gate = ws / ".agentic" / "pre-submit-result.json"
    write(gate, json.dumps({"verdict": "PASS", "completion_allowed": True}))
    age(gate, 5)
    code, own, _ = run_awbp("cmd_task", ws, ["task", "agent B's task"], stub_steps=True)
    check("[9] a PASS older than the task's last activity does not finish it: refused as live",
          code == 3 and not archives(ws), f"exit {code}\n{own[-400:]}")
    ws = seed_previous(root, "check-then-gate", {"last_activity": stamp(60)})
    write(ws / ".agentic" / "pre-submit-result.json", json.dumps({"verdict": "PASS", "completion_allowed": True}))
    code, own, _ = run_awbp("cmd_task", ws, ["task", "agent B's task", "--state-lives-in", "none"], stub_steps=True)
    check("[9] control: a PASS newer than the last activity still finishes it (archived)",
          code == 0 and len(archives(ws)) == 1, f"exit {code}\n{own[-400:]}")


# ── [10] a record from an older awbp is not a declaration ───────────────────
@guarded("[10]")
def item10_legacy_record(root: Path) -> None:
    old = execution_strategy.declare("reviewed", REASON)
    old.pop("declared", None)
    old["origin"] = "proposed by the environment"
    check("[10] is_declared: an old-format record (no 'declared' field) is not declared",
          execution_strategy.is_declared(old) is False, old.get("origin"))
    check("[10] control: a declaration is declared", execution_strategy.is_declared(execution_strategy.declare("solo", REASON)))
    ws = seed_previous(root, "legacy-record", {"last_activity": stamp()})
    write(ws / ".agentic" / "execution-strategy.json", json.dumps(old))
    code, own, _ = run_awbp("cmd_status", ws, ["status"], stub_steps=True)
    line = next((row for row in own.splitlines() if row.startswith("strategy")), "")
    check("[10] awbp status does not call it declared", "(declared)" not in line and "undeclared" in line, line)
    check("[10] awbp status says it came from an older awbp", "older awbp" in own, own[-400:])
    code, own, _ = run_awbp("cmd_support", ws, ["support"], stub_steps=True)
    check("[10] awbp support refuses it (exit 2) and writes no brief",
          code == 2 and not (ws / ".agentic" / "reviewer-brief.md").exists(), f"exit {code}\n{own[-300:]}")
    check("[10] awbp support says it came from an older awbp", "older awbp" in own, own[-300:])


# ── [11] a later declaration uses the task's own risk ───────────────────────
@guarded("[11]")
def item11_late_declaration(root: Path) -> None:
    ws = repo(root, "late-declare")
    write(ws / ".agentic" / "project.json", json.dumps({"test": {}}))
    code, own, _ = run_awbp("cmd_task", ws, ["task", "Deploy the billing migration to production", "--risk", "critical",
                                             "--state-lives-in", "none"], stub_steps=True)
    record = load(ws / ".agentic" / "execution-strategy.json")
    check("[11] fixture: the task is recorded at risk critical, undeclared",
          code == 0 and record.get("risk") == "critical" and record.get("declared") is False, record.get("risk"))
    code, own, _ = run_awbp("cmd_task", ws, ["task", "--strategy", "solo", "--reason", REASON], stub_steps=True)
    late = load(ws / ".agentic" / "execution-strategy.json")
    at_start = execution_strategy.declare("solo", REASON, "critical")
    check("[11] a later declaration keeps the task's risk (critical), not the --risk default",
          code == 0 and late.get("risk") == "critical", f"exit {code} risk {late.get('risk')}\n{own[-300:]}")
    check("[11] ... and resolves the roles exactly as a declaration at the start would",
          late.get("models") == at_start["models"], {"late": late.get("models"), "start": at_start["models"]})
    check("[11] ... and the irreversible-work floor is applied (below_floor)", late.get("below_floor") is True, late)
    check("[11] ... automation stays off in the declared record", (late.get("models") or {}).get("automation_allowed") is False)
    code, own, _ = run_awbp("cmd_task", ws, ["task", "--strategy", "reviewed", "--reason", REASON, "--risk", "low"],
                            stub_steps=True)
    late = load(ws / ".agentic" / "execution-strategy.json")
    check("[11] an explicit --risk on a later declaration cannot lower the task's risk",
          late.get("risk") == "critical" and "critical" in own, f"risk {late.get('risk')}\n{own[-300:]}")


# ── [12] status, corrupt locks, future times, the expired flag ───────────────
@guarded("[12]")
def item12_status(root: Path) -> None:
    ws = seed_previous(root, "status-idle", {"last_activity": stamp(5 * 3600)})
    before = load(ws / ".agentic" / "task.lock").get("last_activity")
    code, own, _ = run_awbp("cmd_status", ws, ["status"], stub_steps=True)
    line = next((row for row in own.splitlines() if row.startswith("task ")), "")
    check("[12] status shows an idle task as abandoned, not live", "abandoned" in line and " live " not in line, line)
    check("[12] status says how long it has been idle", "idle 5.0 h" in own, own[-400:])
    check("[12] status does not revive an abandoned task",
          load(ws / ".agentic" / "task.lock").get("last_activity") == before)
    ws = seed_previous(root, "status-live", {"last_activity": stamp(3600)})
    code, own, _ = run_awbp("cmd_status", ws, ["status"], stub_steps=True)
    line = next((row for row in own.splitlines() if row.startswith("task ")), "")
    check("[12] control: a task idle 1 h is live, shown with its idle time", " live " in line and "idle 1.0 h" in line, line)
    check("[12] control: status still refreshes a live task",
          load(ws / ".agentic" / "task.lock").get("last_activity") >= stamp(60))


@guarded("[12]")
def item12_corrupt_lock(root: Path) -> None:
    ws = seed_previous(root, "corrupt-lock", None)
    write(ws / ".agentic" / "task.lock", "{not json")
    code, own, _ = run_awbp("cmd_status", ws, ["status"], stub_steps=True)
    check("[12] a corrupt task.lock is not labelled 'legacy (no task.lock)'", "no task.lock" not in own, own[-300:])
    check("[12] ... it is called unreadable", "unreadable" in own, own[-300:])
    code, own, _ = run_awbp("cmd_task", ws, ["task", "the next task", "--archive-anyway", "--state-lives-in", "none"],
                            stub_steps=True)
    names = [p.name for p in archives(ws)]
    check("[12] its archive folder is named <time>-unreadable",
          code == 0 and len(names) == 1 and names[0].endswith("-unreadable"), f"exit {code} {names}")


@guarded("[12]")
def item12_future_times(root: Path) -> None:
    future = future_stamp()
    saved = os.environ.get("AWBP_TASK_IDLE_HOURS")
    try:
        os.environ["AWBP_TASK_IDLE_HOURS"] = "1"
        ws = seed_previous(root, "future-idle", {"last_activity": future, "started_at": future})
        age(ws / ".agentic" / "task.lock", 2 * 3600)
        state = awbp.previous_task(awbp.Context(ws))
        check("[12] a future last_activity does not keep a task live forever (lock written 2 h ago, limit 1 h)",
              state and state["state"] == "abandoned", state and state.get("state"))
    finally:
        if saved is None:
            os.environ.pop("AWBP_TASK_IDLE_HOURS", None)
        else:
            os.environ["AWBP_TASK_IDLE_HOURS"] = saved
    ws = seed_previous(root, "future-live", {"last_activity": future})
    code, own, _ = run_awbp("cmd_task", ws, ["task", "the next task"], stub_steps=True)
    check("[12] fixture: a fresh lock with a future time is refused as live", code == 3, f"exit {code}")
    check("[12] the refusal never prints a negative age", re.search(r"-\d+ min ago", own) is None, own[-500:])
    ws = seed_previous(root, "future-start", {"last_activity": future, "started_at": future})
    age(ws / ".agentic" / "task.lock", 30)
    age(ws / ".agentic" / "task.md", 30)
    write(ws / ".agentic" / "pre-submit-result.json", json.dumps({"verdict": "PASS", "completion_allowed": True}))
    state = awbp.previous_task(awbp.Context(ws))
    check("[12] a future started_at does not stop a later gate PASS from finishing the task",
          state and state["state"] == "finished", state and (state.get("state"), state.get("why")))


@guarded("[12]")
def item12_expired_flag(_root: Path) -> None:
    _catalog, _fresh, expired = catalogue_times()
    selection = prepare_context.resolve_models({"primary_profile": "balanced-daily", "verifier_profile": None},
                                               "high", now=expired)
    check("[12] fixture: every slot is unresolved (balanced-daily is below risk high)",
          all(((row or {}).get("unresolved")) for row in selection["resolved"].values() if row), selection["resolved"])
    check("[12] an expired catalogue is flagged expired even when no slot resolved",
          (selection.get("catalog") or {}).get("expired") is True, selection.get("catalog"))
    check("[12] ... and its expiry is among the reasons automation is off",
          any("expired" in reason for reason in selection.get("automation_blocked_by") or []),
          selection.get("automation_blocked_by"))


# ── [13] #41 everywhere: MCP tools, the CLI, a declared pack record ──────────
@guarded("[13]")
def item13_everywhere(root: Path) -> None:
    import mcp_capabilities as caps
    reason = prepare_context.UNMEASURED_SWITCHING
    data = json.loads(caps.h_resolve_model({"provider": "openai-codex", "profile": "balanced-daily", "risk": "medium"}, None))
    check("[13] MCP eg_resolve_model: automation_allowed false", data.get("automation_allowed") is False, data)
    check("[13] MCP eg_resolve_model: with the plain reason", reason in (data.get("automation_blocked_by") or []), data)
    check("[13] MCP eg_resolve_model: names a tier selector, never a version",
          data.get("selector") == "current-balanced" and "gpt-" not in json.dumps(data), data.get("selector"))
    data = json.loads(caps.h_execution_strategy({"mode": "declare", "strategy": "reviewed", "reason": REASON,
                                                 "risk": "medium"}, None))
    models = data.get("models") or {}
    check("[13] MCP eg_execution_strategy declare: automation_allowed false, with the reason",
          models.get("automation_allowed") is False and reason in (models.get("automation_blocked_by") or []), models)
    description = next(spec for spec in caps.SPECS if spec["name"] == "eg_resolve_model")["description"]
    check("[13] eg_resolve_model's description no longer says automation is allowed until the catalogue expires",
          "it is not once the catalogue has expired" not in description, description)
    check("[13] eg_resolve_model's description says automation is off by default (Models/README.md)",
          "off by default" in description and "Models/README.md" in description, description)
    done = subprocess.run([sys.executable, "-B", str(AWBP / "resolve_capability_profile.py"), "--provider",
                           "anthropic-claude-code", "--profile", "balanced-daily", "--risk", "low"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=child_env(), timeout=120)
    check("[13] the resolve_capability_profile CLI says automation_allowed false",
          json.loads(done.stdout or "{}").get("automation_allowed") is False, done.stdout[-300:] + done.stderr[-300:])
    ws = repo(root, "declared-pack")
    write(ws / ".agentic" / "project.json", json.dumps({"test": {}}))
    code, own, _ = run_awbp("cmd_task", ws, ["task", "rename value to amount", "--strategy", "reviewed", "--reason",
                                             REASON, "--state-lives-in", "none"], stub_steps=True)
    record = load(ws / ".agentic" / "execution-strategy.json")
    check("[13] a declared pack record (.agentic/execution-strategy.json) says automation_allowed false",
          code == 0 and record.get("declared") is True and record["models"].get("automation_allowed") is False,
          record.get("models"))


# ── [14] keep review 2026-10-03: author deprecated, admit opt in, evidence narrowed ──
@guarded("[14]")
def item14_probe_next(root: Path) -> None:
    """The probe never sends an agent to the deprecated author: NOT EARNED says add a test
    and probe again; CANNOT PROBE (no behavioural check) names admit, the only way to add a
    check to the frozen suite."""
    ws = root / "kr-not-earned"
    probe_fixture(ws, {"a.py": "VALUE = 1\n", "b.py": "X = 1\n", "chk.py": CHECKER},
                  {"a.py": "VALUE = 2\n", "b.py": "X = 2\n", "chk.py": CHECKER}, [CHK])
    awbp._RESULT.clear()
    code, own, _ = run_awbp("cmd_probe", ws, ["probe"])
    nxt = str(awbp._RESULT.get("next_command"))
    check("[14] fixture: NOT EARNED", awbp._RESULT.get("verdict") == "NOT EARNED", own[-300:])
    check("[14] NOT EARNED: the next command is the probe again, not awbp author",
          " probe" in nxt and " author" not in nxt, nxt)
    check("[14] NOT EARNED: nothing printed names awbp author", " author" not in own, own[-600:])

    ws = root / "kr-cannot-probe"
    probe_fixture(ws, {"a.py": "VALUE = 1\n"}, {"a.py": "VALUE = 2\n"},
                  [{"id": "symbol-sweep", "kind": "symbol-sweep", "authored_by": "harness"}])
    awbp._RESULT.clear()
    code, own, _ = run_awbp("cmd_probe", ws, ["probe"])
    nxt = str(awbp._RESULT.get("next_command"))
    check("[14] fixture: CANNOT PROBE", awbp._RESULT.get("verdict") == "CANNOT PROBE", own[-300:])
    check("[14] CANNOT PROBE: the next command is awbp admit (a frozen check is needed), not awbp author",
          " admit " in nxt and " author" not in nxt, nxt)
    check("[14] CANNOT PROBE: nothing printed names awbp author", " author" not in own, own[-600:])


@guarded("[14]")
def item14_author_deprecated(root: Path) -> None:
    """awbp author still writes its brief this release, and says first that it is deprecated,
    why (BENCHMARKS.md Null 1) and what to do instead."""
    ws = repo(root, "kr-author")
    write(ws / ".agentic" / "project.json", json.dumps({"test": {}}))
    write(ws / ".agentic" / "task.md", TASK + "\n")
    code, own, _ = run_awbp("cmd_author", ws, ["author"], stub_steps=True)
    first = next((line for line in own.splitlines() if line.strip()), "")
    check("[14] awbp author still works: exit 0 and the brief is written",
          code == 0 and (ws / ".agentic" / "author-brief.md").exists(), f"exit {code}\n{own[-300:]}")
    check("[14] its first line says it is deprecated, with the measurement",
          "deprecated" in first and "BENCHMARKS.md" in first and "Null 1" in first, first)
    check("[14] ... and what to do instead: write the check as a test, then admit it (runnable)",
          "test that fails on the old code" in first and " admit " in first, first)
    sub = next(action for action in awbp.build_parser()._actions if isinstance(action, argparse._SubParsersAction))
    helps = {row.dest: str(row.help) for row in sub._choices_actions}
    check("[14] awbp author's help says deprecated", helps.get("author", "").startswith("deprecated"),
          helps.get("author"))
    check("[14] awbp admit's help says opt in", helps.get("admit", "").startswith("opt in"), helps.get("admit"))


@guarded("[14]")
def item14_admit_works(root: Path) -> None:
    """admit is a protected verification control: off the default path, still fully working.
    A check that fails on the pre-change code via an assertion is admitted and frozen; one
    that passes there is rejected and nothing is frozen."""
    ws = repo(root, "kr-admit")
    project_detect.init(ws)
    write(ws / ".agentic" / "task.md", TASK + "\n")
    write(ws / ".agentic" / "baseline-workspace" / "mod.py", "def value():\n    return 1\n")
    write(ws / ".agentic" / "baseline-workspace" / "tests" / "test_a.py", GREEN_TEST)
    script = "import sys\nsys.path.insert(0, '.')\nimport mod\nassert mod.value() == 2, mod.value()\n"

    def reply(name: str, body: str) -> Path:
        path = ws / f"{name}.json"
        write(path, json.dumps({"checks": [{"id": name, "kind": "acceptance", "script": f"checks/{name}.py",
                                            "requirement_ref": "REQ-1", "expectation": "red-before-green-after"}],
                                "files": {f"checks/{name}.py": body}}))
        return path

    code, own, _ = run_awbp("cmd_admit", ws, ["admit", str(reply("value-is-two", script))], stub_steps=True)
    suite = load(ws / ".agentic" / "check-suite.json") if (ws / ".agentic" / "check-suite.json").exists() else {}
    check("[14] admit still admits a check that fails on the old code, and freezes it (exit 0)",
          code == 0 and any(row.get("id") == "value-is-two" for row in suite.get("checks", [])),
          f"exit {code}\n{own[-500:]}")
    check("[14] admit writes the check file it froze", (ws / "checks" / "value-is-two.py").exists())
    code, own, _ = run_awbp("cmd_admit", ws, ["admit", str(reply("vacuous", "print('ok')\n"))], stub_steps=True)
    suite = load(ws / ".agentic" / "check-suite.json")
    check("[14] admit still rejects a check that passes on the old code (exit 1), nothing more frozen",
          code == 1 and not any(row.get("id") == "vacuous" for row in suite.get("checks", [])),
          f"exit {code}\n{own[-500:]}")
    check("[14] admit's advice never names the deprecated author", " author" not in own.replace("author-", ""),
          own[-400:])


@guarded("[14]")
def item14_evidence_demands(root: Path) -> None:
    """command:evidence, narrowed: no run and no completion claim are demanded from a task
    without harness evidence; a recorded run is still re-run; the empty-suite fallback stays."""
    ws = root / "kr-evidence"
    ws.mkdir(parents=True, exist_ok=True)
    cache: dict = {}
    check("[14] lite: no recorded run is not a failure",
          pre_submit_gate._verification_runs({}, ws, cache, True, False) == [])
    check("[14] lite: no completion claim is not a failure", pre_submit_gate._completion_claim({}, False) == [])
    failing = {"verification_runs": [{"command": [sys.executable, "-c", "raise SystemExit(3)"], "exit_code": 0}]}
    found = pre_submit_gate._verification_runs(failing, ws, cache, True, False)
    check("[14] a recorded run that fails now still fails the gate", bool(found), found)
    empty_suite = {"checks": [{"id": "symbol-sweep", "kind": "symbol-sweep"}]}
    found = pre_submit_gate._lean_runs_missing({}, empty_suite)
    check("[14] kept: a harness-evidence suite with no executable check still demands a recorded run (evidence run)",
          [row.get("id") for row in found] == ["verification-runs"] and "evidence run" in str(found), found)
    check("[14] kept: ... and a recorded run satisfies it",
          pre_submit_gate._lean_runs_missing({"verification_runs": [{"command": "x"}]}, empty_suite) == [])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-f5-"))
    try:
        for test in (item1_fallback, item1_task_output, item2_next_steps, item3_probe, item4_docstring,
                     item5_gate, item6_defaults, item6_opt_in_and_versions, item7_lite_notice,
                     item8_race, item8_stale_claim, item9_gate_then_activity, item10_legacy_record,
                     item11_late_declaration, item12_status, item12_corrupt_lock, item12_future_times,
                     item12_expired_flag, item13_everywhere, item14_probe_next, item14_author_deprecated,
                     item14_admit_works, item14_evidence_demands):
            test(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(ANCHORS, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
