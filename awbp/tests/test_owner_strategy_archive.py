#!/usr/bin/env python3
"""awbp task: the strategy is declared, never silently applied; a previous
task's state is archived, and a LIVE task is never touched.

Owner decision #42 (strategy proposal): `awbp task` with no --strategy used to
apply execution_strategy.propose() as if it were the agent's choice. Required now:
  * the proposal is SHOWN with its caveat (a heuristic, unmeasured; Earned
    Green's own execution-strategy benchmark found the proposed arm won nothing)
    and the irreversible-work floor stays visible in it;
  * .agentic/execution-strategy.json records the strategy as "undeclared", with
    no model roles, so no reader can take it for solo or for the proposal;
  * the agent is told how to declare: --strategy <solo|reviewed|council|full>
    --reason "<why this task>", and can do so for the current task without
    repeating the task text; a declared --strategy works as before;
  * `awbp support` refuses an undeclared strategy instead of calling it solo;
  * the pre-submit gate reports "undeclared", not a strategy.

Owner decision (archive and concurrency):
  * awbp task writes .agentic/task.lock (task id, start time, last activity);
    check, probe, author, admit, adversary and status refresh last activity;
  * a finished task (awbp task --finish, or the pre-submit gate passed for it)
    or an abandoned one (idle longer than AWBP_TASK_IDLE_HOURS, default 4) is
    ARCHIVED into .agentic/archive/<UTC time>-<short id>/ and what moved is
    printed; project.json and facts.jsonl stay;
  * a LIVE task is not touched: the new task stops, says two agents in one
    working copy share files and .agentic, and gives the git worktree command;
  * --archive-anyway archives a live task once the user confirms it is theirs.

Every fixture lives in a temp folder; AWBP_ANCHOR_DIR points at a temp folder.

    python -B tests/test_owner_strategy_archive.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ANCHORS = tempfile.mkdtemp(prefix="awbp-owner-strat-anchors-")
os.environ["AWBP_ANCHOR_DIR"] = ANCHORS
os.environ.pop("AWBP_TASK_IDLE_HOURS", None)
os.environ.pop("AWBP_FORCE_MODE", None)

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import awbp  # noqa: E402

PASS, FAIL = [], []
STRATEGIES = "<solo|reviewed|council|full>"
REASON = "a narrow mechanical rename that the repository's own tests pin completely"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:600] if detail and not condition else ''}")


def iso(hours_ago: float = 0.0) -> str:
    moment = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def workspace(root: Path, name: str) -> Path:
    ws = root / name
    write(ws / "tests" / "test_a.py",
          "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
          "        self.assertTrue(True)\n")
    write(ws / "mod.py", "# a comment with a tpyo\ndef value():\n    return 1\n")
    write(ws / ".agentic" / "project.json", json.dumps({"test": {}}))
    write(ws / ".agentic" / "facts.jsonl", '{"key": "kept-fact"}\n')
    return ws


PREVIOUS_STATE = {
    "task.md": "the previous task",
    "check-suite.json": '{"checks": []}',
    "loop-state.json": '{"iterations": 2}',
    "necessity-report.json": "{}",
    "adversary-report.json": "{}",
    "execution-strategy.json": '{"strategy": "solo"}',
    "mode-decision.json": '{"mode": "standard"}',
    "baseline-workspace/mod.py": "def value():\n    return 1\n",
}


def seed_previous(ws: Path, lock: dict | None, old_mtime_hours: float = 0.0) -> None:
    agentic = ws / ".agentic"
    for rel, text in PREVIOUS_STATE.items():
        write(agentic / rel, text)
    if lock is not None:
        base = {"schema_version": 1, "task_id": "20260101T000000Z-abc123", "short_id": "abc123",
                "started_at": iso(6), "last_activity": iso(0), "finished_at": None,
                "present_at_start": ["project.json", "facts.jsonl"]}
        base.update(lock)
        write(agentic / "task.lock", json.dumps(base, indent=2))
    if old_mtime_hours:
        stamp = time.time() - old_mtime_hours * 3600
        for path in agentic.rglob("*"):
            if path.name not in ("project.json", "facts.jsonl"):
                os.utime(path, (stamp, stamp))


def snapshot(ws: Path) -> dict:
    out = {}
    for path in sorted(ws.rglob("*")):
        rel = path.relative_to(ws).as_posix()
        if path.is_file():
            out[rel] = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
        else:
            out[rel] = "dir"
    return out


def run(ws: Path, *argv: str) -> tuple[int, str]:
    """awbp in-process, with prepare_context/project_detect stubbed out."""
    buffer = io.StringIO()
    original = awbp.run_step
    awbp.run_step = lambda script, arguments: 0
    try:
        with contextlib.redirect_stdout(buffer):
            try:
                args = awbp.build_parser().parse_args(["--workspace", str(ws), *argv])
                code = args.handler(awbp.Context(ws), args)
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else 1
    finally:
        awbp.run_step = original
    return code, buffer.getvalue()


def archives(ws: Path) -> list[Path]:
    folder = ws / ".agentic" / "archive"
    return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


def guarded(fn):
    def wrapper(root: Path) -> None:
        try:
            fn(root)
        except Exception as error:  # noqa: BLE001 - a crash is a failed test, never an abort
            check(f"{fn.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    wrapper.__name__ = fn.__name__
    return wrapper


# ── decision #42: the strategy ────────────────────────────────────────────────
@guarded
def test_undeclared_strategy(root: Path) -> None:
    ws = workspace(root, "undeclared")
    code, out = run(ws, "task", "write the client report on the quarterly figures",
                    "--state-lives-in", "none")
    check("undeclared: awbp task still prepares the task (exit 0)", code == 0, f"exit {code}\n{out[-600:]}")
    record = load(ws / ".agentic" / "execution-strategy.json")
    proposal = record.get("proposal") or {}
    check("undeclared: the record says the strategy is undeclared",
          record.get("strategy") == "undeclared" and record.get("declared") is False, record)
    check("undeclared: the record is not the proposal and not solo",
          record.get("strategy") not in ("solo", proposal.get("proposed")), record.get("strategy"))
    roles = (record.get("models") or {}).get("roles") or {}
    check("undeclared: no model role is resolved (nothing to run as if declared)",
          not any(roles.values()) and not (record.get("models") or {}).get("council"), record.get("models"))
    check("undeclared: the proposal is kept in the record", proposal.get("proposed") in ("solo", "reviewed"),
          proposal)
    caveat = str(proposal.get("caveat", "")).lower()
    check("undeclared: the proposal carries its caveat (heuristic, unmeasured, won nothing)",
          "heuristic" in caveat and "unmeasured" in caveat and "won nothing" in caveat, caveat)
    lower = out.lower()
    check("undeclared: the output says the strategy is undeclared", "undeclared" in lower, out[-800:])
    check("undeclared: the output shows the caveat",
          "heuristic" in lower and "unmeasured" in lower and "won nothing" in lower, out[-800:])
    check("undeclared: the output tells the agent how to declare",
          f"--strategy {STRATEGIES}" in out and '--reason "<why this task>"' in out, out[-800:])
    check("undeclared: the output does not present the proposal as the strategy",
          "(proposed by the environment)" not in out, out[-800:])

    code, out = run(ws, "support")
    check("undeclared: awbp support refuses (non-zero exit)", code != 0, f"exit {code}")
    check("undeclared: awbp support says undeclared, not solo",
          "undeclared" in out.lower() and "'solo'" not in out, out[-400:])
    check("undeclared: awbp support wrote no brief", not (ws / ".agentic" / "reviewer-brief.md").exists())

    # Declaring for the CURRENT task, without the task text, touches only the record.
    task_before = (ws / ".agentic" / "task.md").read_text(encoding="utf-8")
    code, out = run(ws, "task", "--strategy", "reviewed", "--reason", REASON)
    record = load(ws / ".agentic" / "execution-strategy.json")
    check("declare in place: exit 0", code == 0, f"exit {code}\n{out[-600:]}")
    check("declare in place: the record now says reviewed, declared, with the reason",
          record.get("strategy") == "reviewed" and record.get("declared") is True
          and record.get("reason") == REASON, record)
    check("declare in place: the proposal is kept", (record.get("proposal") or {}).get("proposed"), record)
    check("declare in place: the task text is unchanged",
          (ws / ".agentic" / "task.md").read_text(encoding="utf-8") == task_before)
    check("declare in place: nothing was archived", archives(ws) == [], archives(ws))
    check("declare in place: a reviewer role is resolved",
          bool(((record.get("models") or {}).get("roles") or {}).get("reviewer")), record.get("models"))


@guarded
def test_declared_and_floor(root: Path) -> None:
    ws = workspace(root, "declared")
    code, out = run(ws, "task", "rename value to amount in mod.py", "--strategy", "solo",
                    "--reason", REASON, "--state-lives-in", "none")
    record = load(ws / ".agentic" / "execution-strategy.json")
    check("declared: --strategy solo is recorded as declared solo",
          code == 0 and record.get("strategy") == "solo" and record.get("declared") is True
          and record.get("origin") == "declared by you", record)
    check("declared: the executor role is resolved", bool((record["models"]["roles"] or {}).get("executor")))

    ws = workspace(root, "floor")
    code, out = run(ws, "task", "delete the stale customer rows in production", "--state-lives-in", "none")
    proposal = load(ws / ".agentic" / "execution-strategy.json").get("proposal") or {}
    floor = proposal.get("floor") or {}
    check("floor: the proposal records the irreversible-work floor and that it applies",
          floor.get("minimum") == "reviewed" and floor.get("applies") is True, floor)
    check("floor: the output shows the floor", "never below reviewed" in out.lower(), out[-800:])

    ws = workspace(root, "floor-none")
    run(ws, "task", "rename value to amount in mod.py", "--state-lives-in", "none")
    floor = (load(ws / ".agentic" / "execution-strategy.json").get("proposal") or {}).get("floor") or {}
    check("floor: stated even when it does not apply", floor.get("applies") is False and floor.get("rule"), floor)


# ── decision (archive and concurrency) ────────────────────────────────────────
@guarded
def test_no_previous_task(root: Path) -> None:
    ws = workspace(root, "fresh")
    code, out = run(ws, "task", "rename value to amount", "--strategy", "solo", "--reason", REASON,
                    "--state-lives-in", "none")
    lock_path = ws / ".agentic" / "task.lock"
    check("fresh: awbp task succeeds", code == 0, f"exit {code}\n{out[-400:]}")
    check("fresh: task.lock is written", lock_path.is_file())
    lock = load(lock_path) if lock_path.is_file() else {}
    check("fresh: the lock records task id, start time and last activity",
          bool(lock.get("task_id")) and bool(lock.get("started_at")) and bool(lock.get("last_activity"))
          and not lock.get("finished_at"), lock)
    check("fresh: nothing is archived", archives(ws) == [] and "archived" not in out.lower(), out[-400:])
    check("fresh: the new task text is written",
          (ws / ".agentic" / "task.md").read_text(encoding="utf-8") == "rename value to amount")


@guarded
def test_finished_task_archived(root: Path) -> None:
    ws = workspace(root, "finished")
    seed_previous(ws, {"finished_at": iso(1), "last_activity": iso(1)})
    facts_before = (ws / ".agentic" / "facts.jsonl").read_bytes()
    project_before = (ws / ".agentic" / "project.json").read_bytes()
    code, out = run(ws, "task", "the next task", "--state-lives-in", "none")
    found = archives(ws)
    check("finished: awbp task succeeds", code == 0, f"exit {code}\n{out[-600:]}")
    check("finished: exactly one archive folder", len(found) == 1, found)
    if found:
        folder = found[0]
        check("finished: archive folder is <UTC timestamp>-<short task id>",
              folder.name.endswith("-abc123") and folder.name[:8].isdigit() and "T" in folder.name
              and folder.name.split("-")[0].endswith("Z"), folder.name)
        for rel in PREVIOUS_STATE:
            check(f"finished: {rel} moved into the archive", (folder / rel).is_file())
        check("finished: the previous task.lock is in the archive", (folder / "task.lock").is_file())
        check("finished: archived task.md keeps the previous text",
              (folder / "task.md").read_text(encoding="utf-8") == "the previous task")
    agentic = ws / ".agentic"
    check("finished: project.json kept in place, unchanged", (agentic / "project.json").read_bytes() == project_before)
    check("finished: facts.jsonl kept in place, unchanged", (agentic / "facts.jsonl").read_bytes() == facts_before)
    for rel in ("check-suite.json", "loop-state.json", "necessity-report.json", "adversary-report.json",
                "baseline-workspace", "mode-decision.json"):
        check(f"finished: {rel} no longer in .agentic (not mixed into the new task)", not (agentic / rel).exists())
    check("finished: the new task.md holds the new text",
          (agentic / "task.md").read_text(encoding="utf-8") == "the next task")
    check("finished: the output names what was moved",
          "archived" in out.lower() and "check-suite.json" in out and "baseline-workspace" in out, out[-900:])
    new_lock = load(agentic / "task.lock") if (agentic / "task.lock").is_file() else {}
    check("finished: a new lock with a new id", new_lock.get("task_id") not in (None, "20260101T000000Z-abc123"),
          new_lock)


@guarded
def test_gate_passed_task_archived(root: Path) -> None:
    ws = workspace(root, "gate-passed")
    seed_previous(ws, {"last_activity": iso(0)})
    write(ws / ".agentic" / "pre-submit-result.json", json.dumps({"verdict": "PASS", "completion_allowed": True}))
    code, out = run(ws, "task", "the next task", "--state-lives-in", "none")
    found = archives(ws)
    check("gate passed: the task counts as finished and is archived", code == 0 and len(found) == 1,
          f"exit {code} {found}\n{out[-600:]}")
    if found:
        check("gate passed: the gate result is archived with it", (found[0] / "pre-submit-result.json").is_file())

    ws = workspace(root, "gate-failed")
    seed_previous(ws, {"last_activity": iso(0)})
    write(ws / ".agentic" / "pre-submit-result.json", json.dumps({"verdict": "FAIL", "completion_allowed": False}))
    code, out = run(ws, "task", "the next task")
    check("gate failed: a FAIL does not finish the task (refused as live)", code == 3 and archives(ws) == [],
          f"exit {code}")


@guarded
def test_live_task_refused(root: Path) -> None:
    ws = workspace(root, "live")
    seed_previous(ws, {"last_activity": iso(0.5)})
    before = snapshot(ws)
    code, out = run(ws, "task", "a second agent's task", "--state-lives-in", "none")
    after = snapshot(ws)
    lower = out.lower()
    check("live: refused with exit 3", code == 3, f"exit {code}\n{out[-600:]}")
    check("live: nothing in the working copy was touched", before == after,
          sorted(set(before.items()) ^ set(after.items()))[:6])
    check("live: the message says two agents share files and .agentic",
          "two agents" in lower and "share" in lower and ".agentic" in out, out[-900:])
    check("live: the message gives the git worktree add command", "git worktree add" in out, out[-900:])
    check("live: the message names --finish and --archive-anyway",
          "--finish" in out and "--archive-anyway" in out, out[-900:])

    code, out = run(ws, "task", "a second agent's task", "--strategy", "solo", "--reason", REASON)
    check("live: a declared strategy with task text is refused too", code == 3 and before == snapshot(ws),
          f"exit {code}")


@guarded
def test_abandoned_task_archived(root: Path) -> None:
    ws = workspace(root, "abandoned")
    seed_previous(ws, {"last_activity": iso(5)})
    code, out = run(ws, "task", "the next task", "--state-lives-in", "none")
    check("abandoned (5h idle, default 4h): archived", code == 0 and len(archives(ws)) == 1,
          f"exit {code}\n{out[-600:]}")
    check("abandoned: the output says why", "abandoned" in out.lower() or "idle" in out.lower(), out[-600:])

    saved = os.environ.get("AWBP_TASK_IDLE_HOURS")
    try:
        os.environ["AWBP_TASK_IDLE_HOURS"] = "10"
        ws = workspace(root, "idle-10")
        seed_previous(ws, {"last_activity": iso(5)})
        code, _ = run(ws, "task", "the next task")
        check("AWBP_TASK_IDLE_HOURS=10: 5h idle is still live", code == 3 and archives(ws) == [], f"exit {code}")
        os.environ["AWBP_TASK_IDLE_HOURS"] = "1"
        ws = workspace(root, "idle-1")
        seed_previous(ws, {"last_activity": iso(2)})
        code, _ = run(ws, "task", "the next task", "--state-lives-in", "none")
        check("AWBP_TASK_IDLE_HOURS=1: 2h idle is abandoned and archived", code == 0 and len(archives(ws)) == 1,
              f"exit {code}")
    finally:
        if saved is None:
            os.environ.pop("AWBP_TASK_IDLE_HOURS", None)
        else:
            os.environ["AWBP_TASK_IDLE_HOURS"] = saved


@guarded
def test_legacy_state_without_lock(root: Path) -> None:
    ws = workspace(root, "legacy-old")
    seed_previous(ws, None, old_mtime_hours=30)
    write(ws / ".agentic" / "mock" / "data.json", "{}")          # not awbp's: never moved
    stamp = time.time() - 30 * 3600
    os.utime(ws / ".agentic" / "mock" / "data.json", (stamp, stamp))
    code, out = run(ws, "task", "the next task", "--state-lives-in", "none")
    found = archives(ws)
    check("legacy (no lock, idle): archived", code == 0 and len(found) == 1, f"exit {code}\n{out[-600:]}")
    if found:
        check("legacy: task state moved", (found[0] / "check-suite.json").is_file()
              and (found[0] / "baseline-workspace" / "mod.py").is_file())
    check("legacy: an entry awbp does not recognise stays in place", (ws / ".agentic" / "mock" / "data.json").is_file())

    ws = workspace(root, "legacy-recent")
    seed_previous(ws, None)
    before = snapshot(ws)
    code, out = run(ws, "task", "the next task")
    check("legacy (no lock, recent activity): refused as live, nothing touched",
          code == 3 and before == snapshot(ws), f"exit {code}\n{out[-400:]}")


@guarded
def test_foreign_entries_kept(root: Path) -> None:
    ws = workspace(root, "foreign")
    write(ws / ".agentic" / "mock" / "data.json", "{}")
    seed_previous(ws, {"finished_at": iso(1), "present_at_start": ["project.json", "facts.jsonl", "mock"]})
    code, out = run(ws, "task", "the next task", "--state-lives-in", "none")
    check("foreign: an entry present before the previous task started is not archived",
          code == 0 and (ws / ".agentic" / "mock" / "data.json").is_file(), f"exit {code}\n{out[-400:]}")


@guarded
def test_finish(root: Path) -> None:
    ws = workspace(root, "finish")
    code, out = run(ws, "task", "the first task", "--state-lives-in", "none")
    lock_before = load(ws / ".agentic" / "task.lock")
    code, out = run(ws, "task", "--finish")
    lock = load(ws / ".agentic" / "task.lock")
    check("--finish: exit 0", code == 0, f"exit {code}\n{out[-400:]}")
    check("--finish: the lock records finished_at", bool(lock.get("finished_at")), lock)
    check("--finish: same task id", lock.get("task_id") == lock_before.get("task_id"), lock)
    check("--finish: nothing archived yet", archives(ws) == [])
    check("--finish: task state left in place", (ws / ".agentic" / "task.md").is_file()
          and (ws / ".agentic" / "execution-strategy.json").is_file())
    code, out = run(ws, "task", "the second task", "--state-lives-in", "none")
    check("--finish: the next task archives it", code == 0 and len(archives(ws)) == 1,
          f"exit {code}\n{out[-400:]}")

    ws = workspace(root, "finish-none")
    code, out = run(ws, "task", "--finish")
    check("--finish with no task: non-zero and says there is none", code != 0 and "no task" in out.lower(),
          f"exit {code} {out[-300:]}")


@guarded
def test_archive_anyway(root: Path) -> None:
    ws = workspace(root, "anyway")
    seed_previous(ws, {"last_activity": iso(0.1)})
    code, out = run(ws, "task", "the owner's own new task", "--archive-anyway", "--state-lives-in", "none")
    found = archives(ws)
    check("--archive-anyway: a live task is archived and the new task proceeds",
          code == 0 and len(found) == 1 and (found[0] / "check-suite.json").is_file(), f"exit {code}\n{out[-500:]}")
    check("--archive-anyway: the new task.md holds the new text",
          (ws / ".agentic" / "task.md").read_text(encoding="utf-8") == "the owner's own new task")
    task_parser = next(action for action in awbp.build_parser()._subparsers._group_actions[0].choices.items()
                       if action[0] == "task")[1]
    help_text = task_parser.format_help().lower()
    check("--archive-anyway: help says the user must confirm the task is theirs",
          "--archive-anyway" in help_text and "confirm" in help_text and "user" in help_text, help_text[-900:])
    check("--finish is in the help", "--finish" in help_text)


@guarded
def test_activity_refresh(root: Path) -> None:
    ws = workspace(root, "refresh")
    seed_previous(ws, {"last_activity": iso(3.5)})
    write(ws / "response.md", "nothing useful")
    for command in (["status"], ["check"], ["probe"], ["author"], ["admit", str(ws / "response.md")],
                    ["adversary"]):
        lock_path = ws / ".agentic" / "task.lock"
        lock = load(lock_path)
        lock["last_activity"] = iso(3.5)
        lock_path.write_text(json.dumps(lock), encoding="utf-8")
        original = awbp.subprocess.run
        awbp.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 1)   # no real loop/probe
        try:
            run(ws, *command)
        except Exception:  # noqa: BLE001 - only the refresh is under test; the fixture is not a real task
            pass
        finally:
            awbp.subprocess.run = original
        refreshed = load(lock_path).get("last_activity", "")
        check(f"refresh: awbp {command[0]} refreshes last activity",
              bool(refreshed) and parse_iso(refreshed) > datetime.now(timezone.utc) - timedelta(minutes=5),
              refreshed)
    ws = workspace(root, "refresh-none")
    run(ws, "status")
    check("refresh: status never creates a lock", not (ws / ".agentic" / "task.lock").exists())


# ── end to end, with the real prepare_context and the real in-pack gate ──────
def cli(ws: Path, *argv: str) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH")}
    env["NO_COLOR"] = "1"
    done = subprocess.run([sys.executable, "-B", str(HERE / "awbp.py"), "--workspace", str(ws), *argv],
                          cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=600)
    return done.returncode, done.stdout + done.stderr


@guarded
def test_end_to_end(root: Path) -> None:
    ws = workspace(root, "e2e")
    code, out = cli(ws, "task", "Fix a typo in a comment", "--state-lives-in", "none")
    agentic = ws / ".agentic"
    check("e2e: the first task prepares", code == 0 and (agentic / "task.lock").is_file(), f"exit {code}\n{out[-600:]}")
    record = load(agentic / "execution-strategy.json") if (agentic / "execution-strategy.json").is_file() else {}
    check("e2e: the strategy is recorded undeclared", record.get("strategy") == "undeclared", record.get("strategy"))

    gate = subprocess.run(
        [sys.executable, "-B", str(agentic / "pre_submit_gate.py"), "--ledger", str(agentic / "objective-ledger.json"),
         "--evidence", str(agentic / "evidence.json"), "--workspace", str(ws), "--no-reexecute"],
        cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, timeout=300)
    try:
        execution = json.loads(gate.stdout).get("execution_strategy") or {}
    except ValueError:
        execution = {"unparsed": gate.stdout[-300:] + gate.stderr[-300:]}
    check("e2e: the pre-submit gate reports the strategy as undeclared, not solo or the proposal",
          execution.get("strategy") == "undeclared" and not execution.get("models"), execution)

    before = snapshot(ws)
    code, out = cli(ws, "task", "Rename value to amount")
    check("e2e: a second task while the first is live is refused, nothing touched",
          code == 3 and "git worktree add" in out and before == snapshot(ws), f"exit {code}\n{out[-600:]}")
    code, out = cli(ws, "status")
    check("e2e: status shows the live task and its undeclared strategy",
          code == 0 and "live" in out.lower() and "undeclared" in out.lower(), out[-500:])
    code, out = cli(ws, "task", "--finish")
    check("e2e: --finish", code == 0, f"exit {code}\n{out[-300:]}")
    code, out = cli(ws, "task", "Rename value to amount", "--strategy", "solo", "--reason", REASON,
                    "--state-lives-in", "none")
    found = archives(ws)
    check("e2e: the next task archives the finished one", code == 0 and len(found) == 1, f"exit {code}\n{out[-600:]}")
    if found:
        for name in ("task.md", "mode-decision.json", "context-manifest.json", "execution-strategy.json",
                     "task.lock", "pre_submit_gate.py"):
            check(f"e2e: {name} archived", (found[0] / name).exists())
    check("e2e: project.json kept", (agentic / "project.json").is_file())
    check("e2e: the new task's text and declared strategy are in place",
          (agentic / "task.md").read_text(encoding="utf-8") == "Rename value to amount"
          and load(agentic / "execution-strategy.json").get("strategy") == "solo")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-owner-strat-"))
    try:
        for test in (test_undeclared_strategy, test_declared_and_floor, test_no_previous_task,
                     test_finished_task_archived, test_gate_passed_task_archived, test_live_task_refused,
                     test_abandoned_task_archived, test_legacy_state_without_lock, test_foreign_entries_kept,
                     test_finish, test_archive_anyway, test_activity_refresh, test_end_to_end):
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
