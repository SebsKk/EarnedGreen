#!/usr/bin/env python3
"""awbp - the whole environment, from the repository you are in.

  awbp init                 once per repo: detect the stack, verify the tests run
                            today, write .agentic/project.json
  awbp task "<text>"        route it, snapshot the baseline, compile and freeze
                            the check suite. Archives a finished previous task;
                            refuses (exit 3) while another task is LIVE here
  awbp task --strategy S --reason "..."
                            declare the current task's strategy (never applied
                            for you: without it the strategy stays undeclared)
  awbp task --finish        mark the current task finished
  awbp check                run the frozen suite once (what the loop and the gate run)
  awbp probe                after green: is it EARNED? revert each hunk and demand
                            that some check notices
  awbp author               DEPRECATED, optional: write the check-authoring brief for
                            a clean-context subagent (no provider call is made here);
                            self-authored checks measured no correctness lift
                            (BENCHMARKS.md, Null 1). Write the check as a test that
                            fails on the old code instead, then admit it
  awbp admit <response>     OPTIONAL, opt in: add checks to the frozen suite with a
                            verified refreeze, when a requirement needs a frozen check.
                            Each runs against the pre-change code: a new-behaviour check
                            only if it FAILS there via an assertion, a regression guard
                            only if it passes. <response> is a JSON reply: "checks" and
                            "files" (check_authoring.py, _DEFAULT_DELIVERY)
  awbp adversary [response] brief, then evaluate, an attack on the frozen checks
  awbp evidence inspected <path> --note "<what you checked>"
                            record a consumer file the symbol sweep named as read and
                            still working (never hand-edit .agentic/evidence.json)
  awbp evidence requirement <id> --command "<command>" | --not-applicable "<why>"
                            prove a ledger requirement: the command must pass now,
                            and the pre-submit gate re-runs it
  awbp evidence requirement <id> --kind documentation --path <file>
                            evidence of a kind a command cannot give
  awbp evidence ambiguity <id> --resolution "<...>" --authority "<who>"
  awbp evidence run --command "<command>"
                            a verification run, re-run by the gate; the gate demands
                            one only when a frozen suite holds no executable check
  awbp evidence done --summary "<one line>"
                            optional: mark the completion claim ready; the gate no
                            longer demands it
  awbp evidence approval --by "<who>" --scope "<what>"
                            critical tasks: RECORD a human's scope approval you have
  awbp evidence verification --by "<verifier>" --verdict PASS --report <file>
                            critical tasks: RECORD an independent verifier's result
  awbp evidence list        what evidence.json records
  awbp status               what this repo currently has
  awbp support             emit briefs for the declared reviewer/council roles
  awbp facts [--close KEY]  what this repo's store knows (paid-for facts, prefs, gaps)
  awbp knowledge <args>     check, build or query the agent knowledge layer (Knowledge/)
  awbp mcp [--tools]        serve the read-only tools over MCP stdio (--tools lists them)
  awbp demo                 see the whole idea in ten seconds (shipped fixture, no provider call)

`awbp` above is this file's name, not a command on PATH: nothing installs one.
Run it as  python -B <earned-green>/awbp/awbp.py <subcommand>  (python3 where
that is the name), with --workspace <repo> when the repository is not the
current directory. Every next step awbp prints is written out in that runnable
form, quoted so that it runs as printed in cmd.exe, PowerShell, Git Bash and sh
(eg_paths.command_forms). task, check, probe, status, demo and evidence take --json: one
JSON object on stdout {verdict, exit, next_command, files, detail} and nothing
else there. next_command is the one to run next; when that step takes more than
one command, detail.next_commands lists them in order, next_command first.

Python, not PowerShell, is the entry point on purpose: the same command has to
work in Claude on Windows and in Codex under WSL, and every step is Python
already. `awbp.ps1` is a thin shim over this file.

NOTHING here calls a model. Briefs go out, responses come back as files. In daily
use the agent driving the session IS the responder (it spawns the subagent
itself); in a benchmark the campaign runner is. That keeps spend where the
approval ceiling lives, and keeps this tool free to run.
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import fnmatch
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

sys.dont_write_bytecode = True   # read-only tools write no __pycache__ into the checkout, with or without -B
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import eg_paths  # noqa: E402  (stdlib only; the one place the checkout and the runnable command are found)

GREEN, YELLOW, RED, CYAN, DIM, OFF = "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[2m", "\033[0m"

# ── one exit-code table for every subcommand ──────────────────────────────────
# The same code used to mean different things in different subcommands: 3 was
# "refused: a LIVE task" in `task` and "the frozen suite was tampered with" in
# `check`; 2 was "missing prerequisite" in most places and "stopped by the
# iteration budget" in `check`. A wrapper or CI could not tell a refusal from
# tampering. cmd_check maps verification_loop.py's own codes onto this table.
EXIT_OK, EXIT_RED, EXIT_USAGE, EXIT_REFUSED, EXIT_INTEGRITY, EXIT_STOPPED = 0, 1, 2, 3, 4, 5
EXIT_CODES = (
    (EXIT_OK, "ok: done, GREEN, EARNED"),
    (EXIT_RED, "red: a check, the probe or a step failed; read the output, fix the cause, run it again"),
    (EXIT_USAGE, "usage error, or a missing prerequisite (the output names the command to run first)"),
    (EXIT_REFUSED, "refused: another task is live or starting in this working copy; nothing was touched"),
    (EXIT_INTEGRITY, "integrity failure: the frozen check suite was modified"),
    (EXIT_STOPPED, "stopped: iteration budget spent or no progress; escalate to a human, never weaken a check"),
)
EXIT_TABLE = "exit codes (every awbp subcommand):\n" + "\n".join(
    f"  {code}  {meaning}" for code, meaning in EXIT_CODES)
# verification_loop.py: 0 green | 1 failures remain | 2 budget or no progress | 3 integrity.
LOOP_EXIT_TO_AWBP = {0: EXIT_OK, 1: EXIT_RED, 2: EXIT_STOPPED, 3: EXIT_INTEGRITY}

# ── --json: one object on stdout, prose on stderr ─────────────────────────────
# In JSON mode every human line goes to stderr and every child step's stdout is
# sent there too, so stdout carries exactly one JSON object: what the command
# concluded, its exit code, the runnable next command and the files it wrote.
JSON_MODE = False
_RESULT: dict = {}


def conclude(verdict: str, next_command: str | None = None, files: dict | None = None, **detail) -> None:
    """Record what this command concluded, for --json. Later calls refine earlier ones."""
    _RESULT["verdict"] = verdict
    _RESULT["next_command"] = next_command
    if files is not None:
        _RESULT.setdefault("files", {}).update({k: str(v) for k, v in files.items() if v is not None})
    if detail:
        _RESULT.setdefault("detail", {}).update(detail)


def _child_stdout():
    """Where a child step's stdout goes: inherited, or our stderr in JSON mode."""
    return 2 if JSON_MODE else None


def _is_cwd(folder: Path) -> bool:
    try:
        return Path.cwd().resolve() == Path(folder).resolve()
    except OSError:
        return False


def awbp_command(context: "Context | None", *args: str, raw: str = "") -> str:
    """The runnable awbp command line, never a bare `awbp` (nothing puts one on PATH).

    This interpreter, -B and the absolute awbp.py (eg_paths.cli_command), then
    --workspace when the workspace is not the current directory, then `args`,
    quoted for this platform. `raw` is appended as written: a placeholder such
    as "<text>" or a choice list is shown to be replaced, not quoted."""
    prefix = [] if context is None or _is_cwd(context.workspace) else ["--workspace", str(context.workspace)]
    line = eg_paths.cli_command(*prefix, *args)
    return f"{line} {raw}" if raw else line


def _script_command(script: str, *args: str, raw: str = "") -> str:
    """The runnable command for another awbp/*.py script (same interpreter, -B, absolute path)."""
    line = eg_paths.join_command([sys.executable or "python", "-B", str(HERE / script), *args])
    return f"{line} {raw}" if raw else line


def _manifest() -> dict:
    """Runtime/stable/manifest.json of this checkout, or {} when it cannot be read."""
    try:
        return load(eg_paths.find_root(HERE) / "Runtime" / "stable" / "manifest.json")
    except (RuntimeError, OSError, ValueError):
        return {}


def release() -> str:
    """The promoted release this awbp belongs to (the manifest's `release`)."""
    return str(_manifest().get("release") or "unknown")


def _supports_colour() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def say(text: str, colour: str = "") -> None:
    # flush: stdout is block-buffered whenever this is piped or captured -- which
    # is exactly how an agent reads it -- so without this our lines land AFTER a
    # subprocess's output and the narration describes the wrong step.
    if colour and _supports_colour():
        print(f"{colour}{text}{OFF}", flush=True)
    else:
        print(text, flush=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _short_command(command: list[str] | None, keep: int = 4) -> str:
    """A command line fit to read. Some runners take every test path explicitly."""
    command = list(command or [])
    if not command:
        return "(none detected)"
    if len(command) <= keep:
        return " ".join(command)
    return " ".join(command[:keep]) + f" ... (+{len(command) - keep} more arguments)"


def run_step(script: str, arguments: list[str]) -> int:
    # -B: a child step writes no __pycache__ into the checkout even when the script
    # itself imports before setting sys.dont_write_bytecode.
    return subprocess.run([sys.executable, "-B", str(HERE / script), *arguments], stdout=_child_stdout()).returncode


class Context:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()
        self.agentic = self.workspace / ".agentic"

    @property
    def project(self) -> Path:
        return self.agentic / "project.json"

    @property
    def suite(self) -> Path:
        return self.agentic / "check-suite.json"

    @property
    def baseline(self) -> Path:
        return self.agentic / "baseline-workspace"

    @property
    def ledger(self) -> Path:
        return self.agentic / "objective-ledger.json"

    @property
    def task_file(self) -> Path:
        return self.agentic / "task.md"

    def display(self, path: Path) -> str:
        """A path as the reader can use it: relative to the workspace when that is
        the current directory, absolute otherwise."""
        if _is_cwd(self.workspace):
            try:
                return path.resolve().relative_to(self.workspace).as_posix()
            except ValueError:
                pass
        return str(path)

    def require(self, path: Path, hint: str, next_command: str | None = None,
                then: list[str] | None = None) -> None:
        """Stop with EXIT_USAGE when `path` is missing. `then`: every command the hint
        names, in order, when there is more than one (detail.next_commands)."""
        if path.exists():
            return
        conclude("missing-prerequisite", next_command, missing=path.name, hint=hint,
                 **({"next_commands": then} if then else {}))
        # The pre-change tree can be absent for two completely different reasons,
        # and one of them used to be reported as the other. Telling somebody to
        # "run awbp task" when they have just run it, and the snapshot was skipped
        # by a size cap they were never shown, sends them round a loop that cannot
        # terminate.
        if path == self.baseline:
            record_path = self.agentic / "baseline-record.json"
            record = load(record_path) if record_path.exists() else {}
            if record.get("snapshot") == "skipped-size-cap":
                conclude("missing-prerequisite", None, missing=path.name, hint="the snapshot was skipped at task time",
                       remedy=record.get("remedy", ""))
                say("No pre-change tree: the snapshot was SKIPPED at task time.", RED)
                say(f'  {record.get("total_bytes", 0) / 1048576:.1f} MB of tracked source '
                    f'exceeded the {record.get("max_bytes", 0) / 1048576:.0f} MB cap.', RED)
                say(f'  {record.get("lost", "")}', YELLOW)
                say(f'  {record.get("remedy", "")}', DIM)
                raise SystemExit(EXIT_USAGE)
        say(f"Missing: {path.name}. {hint}", RED)
        raise SystemExit(EXIT_USAGE)


# ── one task per working copy: the lock, the archive, and LIVE ────────────────
#
# Owner decision (archive and concurrency, 2026-09-28). A new `awbp task` used to
# write over whatever the previous task left in .agentic, so a stale check suite,
# loop state or probe report was quietly mixed into the new task. And two agents
# in one working copy share every file and the one .agentic folder: the baseline
# snapshot and the probe would mix their edits. So:
#
#   * `awbp task` writes .agentic/task.lock (task id, start time, last activity);
#     every command that works on the task refreshes the last activity;
#   * the task is FINISHED once the pre-submit gate passed for it (a PASS in
#     .agentic/pre-submit-result.json written after it started and at or after
#     its last awbp activity) or once `awbp task --finish` ran; it is ABANDONED
#     after AWBP_TASK_IDLE_HOURS
#     (default 4) with no awbp activity; otherwise it is LIVE;
#   * a finished or abandoned task is ARCHIVED into
#     .agentic/archive/<UTC time>-<short task id>/ before the new one starts, and
#     what moved is printed; project.json and facts.jsonl persist;
#   * a LIVE task is never touched: the new task stops and points at a git
#     worktree, unless the user confirms the live task is theirs
#     (--archive-anyway).
#   * ONE awbp task AT A TIME moves anything. Before it inspects or archives the
#     previous task, `awbp task` takes .agentic/task.claim with an exclusive
#     create (O_EXCL), and holds it until the new task.lock exists. A second
#     `awbp task` that finds the claim stops (exit 3) and touches nothing. Without
#     it, two runs each archived the previous task from their own list: the task
#     ended split across folders, and the slower run swept the faster run's new
#     pack into the old archive (found by the batch-2 verifier). A claim whose
#     process has ended is broken at once; any claim after CLAIM_STALE_AFTER, even
#     one naming a running process id (ids are reused; a claim lives seconds).

TASK_LOCK = "task.lock"
CLAIM = "task.claim"
CLAIM_STALE_AFTER = timedelta(minutes=10)
ARCHIVE_DIR = "archive"
PERSISTENT = ("project.json", "facts.jsonl")      # the repo's, not a task's: never archived
GATE_RESULT = "pre-submit-result.json"
IDLE_ENV = "AWBP_TASK_IDLE_HOURS"
DEFAULT_IDLE_HOURS = 4.0
LIVE_RULE = ("live until the pre-submit gate passes for this task on a change that is not empty, with no awbp "
             "activity after it, or it is marked finished (task --finish), "
             f"or there is no awbp activity for {IDLE_ENV} hours (default {DEFAULT_IDLE_HOURS:g}), "
             "read when the next task starts")


def strategy_choices() -> str:
    """"<solo|reviewed|council|full>", from execution_strategy.STRATEGIES in rank order."""
    import execution_strategy

    ranked = sorted(execution_strategy.STRATEGIES, key=lambda name: execution_strategy.STRATEGIES[name]["rank"])
    return "<" + "|".join(ranked) + ">"


def declare_command(context: "Context | None") -> str:
    """The runnable declaration for the task already in this working copy."""
    return awbp_command(context, "task", "--strategy", raw=f'{strategy_choices()} --reason "<why this task>"')


# What awbp writes into .agentic per task. Used only where no task.lock says what
# the task added (state left by an awbp that predates the lock): anything not on
# this list is left where it is, because .agentic can hold things that are not
# awbp's at all (a repo's tracked mock data, for one). The awbp modules a pack
# carries are not repeated here: they are prepare_context.PACK_MODULES.
LEGACY_TASK_FILES = frozenset({
    "task.md", "task-contract.md", "check-suite.json", "baseline-workspace", "baseline-record.json",
    "baseline.json", "loop-state.json", "loop-report.json", "loop-feedback.json", "necessity-report.json",
    "adversary-report.json", "adversary-brief.md", "adversary-scratch", "admission-report.json",
    "author-brief.md", "author-scratch", "execution-strategy.json", "oracle-plan.json", "state.json",
    "mode-decision.json", "relevant-findings.json", "agent_prompt_appendix.txt", "objective-ledger.json",
    "core.md", "checkpoint.json", "session-handoff.json", "modules", "harness-checks", "evidence.json",
    "enforcement.json", "context-manifest.json", "spec.json", "spec.md", "spec-freeze.json",
    "risk-discovery.md", "run-pre-submit.ps1", "run-pre-submit.sh", GATE_RESULT,
    "finding-resolutions.json", "verifier-findings.json", "reviewer-brief.md", "calibration.json",
    "impact-map.json", "schemas", "__pycache__",
})
LEGACY_TASK_PATTERNS = ("council-brief-*.md",)


def pack_module_names() -> frozenset:
    """The awbp modules a task pack carries: prepare_context.PACK_MODULES, the one list."""
    import prepare_context

    return frozenset(prepare_context.PACK_MODULES)


def legacy_task_state() -> frozenset:
    return LEGACY_TASK_FILES | pack_module_names()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(text: object) -> datetime | None:
    if not text:
        return None
    try:
        value = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _mtime(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except OSError:
        return None


def idle_hours() -> float:
    """Hours without awbp activity after which a task counts as abandoned."""
    raw = os.environ.get(IDLE_ENV, "").strip()
    try:
        value = float(raw) if raw else DEFAULT_IDLE_HOURS
    except ValueError:
        return DEFAULT_IDLE_HOURS
    return value if value > 0 else DEFAULT_IDLE_HOURS


def read_lock(context: Context) -> dict | None:
    path = context.agentic / TASK_LOCK
    if not path.is_file():
        return None
    try:
        data = load(path)
        if isinstance(data, dict):
            return data
    except (ValueError, OSError):
        pass
    # It exists, so a task claimed this working copy; what it says is unknown.
    moment = _mtime(path)
    return {"unreadable": True, "last_activity": _stamp(moment) if moment else None}


def _write_lock(context: Context, lock: dict) -> None:
    path = context.agentic / TASK_LOCK
    temporary = path.with_name(f"{TASK_LOCK}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def touch_task(context: Context) -> None:
    """Refresh the current task's last activity. Never creates a lock, never
    revives a finished task, and never breaks the command it runs inside.

    The rule lives in verification_loop.touch_task_lock, because the pack's own
    loop step (.agentic/verification_loop.py step, which an agent may run
    directly) refreshes the lock too: a task driven that way used to look
    abandoned after the idle limit and could be archived by another agent."""
    import verification_loop

    verification_loop.touch_task_lock(context.agentic)


def _agentic_entries(context: Context) -> list[str]:
    try:
        return sorted(p.name for p in context.agentic.iterdir())
    except OSError:
        return []


def _is_legacy_state(name: str) -> bool:
    return name in legacy_task_state() or any(fnmatch.fnmatch(name, p) for p in LEGACY_TASK_PATTERNS)


def _task_entries(context: Context, lock: dict | None) -> list[str]:
    """The .agentic entries that belong to the task: everything it added since it
    started (the lock names what was already there), or, with no usable lock,
    only what awbp is known to write per task."""
    never = set(PERSISTENT) | {ARCHIVE_DIR, TASK_LOCK}
    names = [n for n in _agentic_entries(context) if n not in never and not _is_claim(n)]
    if lock is None or lock.get("unreadable") or lock.get("legacy"):
        return [n for n in names if _is_legacy_state(n)]
    present = set(lock.get("present_at_start") or [])
    return [n for n in names if n not in present]


def _is_claim(name: str) -> bool:
    """The claim and any tombstone of a broken one: never a task's state."""
    return name == CLAIM or name.startswith(CLAIM + ".")


def _not_future(moment: datetime | None) -> datetime | None:
    """A recorded time later than now is not evidence of anything: None."""
    return None if moment is None or moment > _now() else moment


def gate_change_known_nonempty(result: dict) -> bool:
    """May this gate result's PASS finish a task? Only when its change is not empty.

    A PASS on an EMPTY change finishes nothing: the gate passes on unchanged code,
    and counting that as finished let another agent archive a task nobody had done.
    The gate says so in `change.empty` (contract C3). With no `change` but a
    `change_unmeasured` reason (no baseline snapshot, so the gate could not
    measure the change), the change is not known to be non-empty: that PASS does
    not finish the task either. With neither field (a gate that predates them)
    the PASS counts as it always did."""
    change = result.get("change")
    if isinstance(change, dict):
        return change.get("empty") is not True
    return not result.get("change_unmeasured")


def _gate_passed(context: Context, lock: dict | None, entries: list[str],
                 last: datetime | None = None) -> bool:
    """The pre-submit gate passed FOR THIS TASK and nothing happened after it: a
    PASS written after the task started AND at or after its last awbp activity.

    The gate passes on unchanged code right after `awbp task`, so an agent that
    ran it early and kept working (awbp check a second later) had its task
    counted FINISHED and archived by another agent's plain `awbp task` (found by
    the batch-2 verifier). last_activity is stamped to the second, so a PASS in
    the same second as the last activity still counts."""
    if GATE_RESULT not in entries:
        return False
    path = context.agentic / GATE_RESULT
    try:
        result = load(path)
    except (ValueError, OSError):
        return False
    if not isinstance(result, dict) or result.get("verdict") != "PASS" or result.get("completion_allowed") is False:
        return False
    if not gate_change_known_nonempty(result):
        return False
    written = _mtime(path)
    started = _not_future(_parse_time((lock or {}).get("started_at")))
    if started is None and (context.agentic / "task.md").exists():
        started = _mtime(context.agentic / "task.md")
    if written is None:
        return False
    floors = [moment.replace(microsecond=0) for moment in (started, last) if moment is not None]
    return all(written >= floor for floor in floors)


def previous_task(context: Context) -> dict | None:
    """The task this working copy already holds, and whether it is LIVE.

    Returns None when there is none. Otherwise a dict with `state` ("live",
    "finished" or "abandoned"), `why`, the `entries` that belong to it, and its
    ids and times."""
    lock = read_lock(context)
    entries = _task_entries(context, lock)
    if lock is None and not entries:
        return None
    legacy = lock is None or bool(lock.get("legacy"))
    unreadable = bool((lock or {}).get("unreadable"))
    if unreadable:
        # A lock exists but says nothing readable: not "legacy (no task.lock)".
        task_id, short_id = "unknown (task.lock is unreadable)", "unreadable"
    else:
        task_id = (lock or {}).get("task_id") or "legacy (no task.lock)"
        short_id = (lock or {}).get("short_id") or ("legacy" if legacy else str(task_id)[-6:])
    last = _parse_time((lock or {}).get("last_activity"))
    if last is not None and last > _now():
        # A time in the future (hand-edited, or a clock that ran ahead) kept the
        # task live whatever the idle limit. The lock file's own write time
        # stands in for it, never later than now.
        last = min(_mtime(context.agentic / TASK_LOCK) or _now(), _now())
    if legacy or last is None:
        # No recorded activity: the newest thing the task wrote stands in for it.
        stamps = [m for m in (_mtime(context.agentic / n) for n in entries) if m]
        if lock is not None:
            stamps.append(_mtime(context.agentic / TASK_LOCK) or _now())
        last = max(stamps) if stamps else None
    info = {"lock": lock, "entries": entries, "task_id": task_id, "short_id": short_id,
            "started_at": (lock or {}).get("started_at"), "last_activity": _stamp(last) if last else None}
    limit = idle_hours()
    if lock and lock.get("finished_at"):
        info.update(state="finished",
                    why=f"finished {lock['finished_at']}, by {lock.get('finished_by') or 'awbp task --finish'}")
    elif _gate_passed(context, lock, entries, last):
        info.update(state="finished", why="the pre-submit gate passed for it, after its last awbp activity")
    elif last is None or _now() - last > timedelta(hours=limit):
        idle = "unknown" if last is None else f"{(_now() - last).total_seconds() / 3600:.1f} h"
        info.update(state="abandoned",
                    why=f"abandoned: no awbp activity for {idle} (idle limit {limit:g} h, {IDLE_ENV})")
    else:
        info.update(state="live", why=f"live: last awbp activity {info['last_activity']}"
                                      + _unfinishing_pass(context, entries))
    return info


def _unfinishing_pass(context: Context, entries: list[str]) -> str:
    """Why a gate PASS in this task did not finish it, or ''."""
    if GATE_RESULT not in entries:
        return ""
    try:
        result = load(context.agentic / GATE_RESULT)
    except (OSError, ValueError):
        return ""
    if not isinstance(result, dict) or result.get("verdict") != "PASS" or gate_change_known_nonempty(result):
        return ""
    if isinstance(result.get("change"), dict):
        return "; its pre-submit gate PASS does not finish it: the gate measured an EMPTY change"
    return (f"; its pre-submit gate PASS does not finish it: the change was not measured "
            f"({result.get('change_unmeasured')})")


def _move_entry(source: Path, target: Path) -> None:
    """Move one .agentic entry into the archive, all or nothing.

    A rename, never shutil.move: when a rename fails on Windows (a file held
    open) shutil.move falls back to copy-then-delete and left a full copy in the
    archive that its record listed as failed. A sharing violation is usually a
    reader that holds the file for milliseconds (another awbp command reading
    task.lock), so it is retried for about three seconds before it counts."""
    delays = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.2)
    for attempt in range(len(delays) + 1):
        try:
            os.rename(source, target)
            return
        except PermissionError:
            if attempt == len(delays):
                raise
            time.sleep(delays[attempt])
        except OSError as error:
            if error.errno == errno.EXDEV:          # another volume: a rename cannot do it
                shutil.move(str(source), str(target))
                return
            raise


def archive_previous(context: Context, previous: dict, why: str) -> bool:
    """Move the previous task's state into .agentic/archive/<UTC time>-<short id>/."""
    moment = _now()
    base = context.agentic / ARCHIVE_DIR
    name = f"{moment.strftime('%Y%m%dT%H%M%SZ')}-{previous['short_id']}"
    folder, serial = base / name, 2
    while True:
        try:
            folder.mkdir(parents=True, exist_ok=False)
            break
        except FileExistsError:
            folder, serial = base / f"{name}-{serial}", serial + 1
    moved: list[str] = []
    failed: list[str] = []
    not_moved: set[str] = set()
    for entry in previous["entries"]:
        try:
            _move_entry(context.agentic / entry, folder / entry)
            moved.append(entry)
        except OSError as error:
            failed.append(f"{entry} ({type(error).__name__}: {error})")
            not_moved.add(entry)
    lock_path = context.agentic / TASK_LOCK
    if not failed and lock_path.exists():
        try:
            _move_entry(lock_path, folder / TASK_LOCK)
            moved.append(TASK_LOCK)
        except OSError as error:
            failed.append(f"{TASK_LOCK} ({type(error).__name__}: {error})")
    left = [n for n in _agentic_entries(context)
            if n not in PERSISTENT and n not in (ARCHIVE_DIR, TASK_LOCK) and not _is_claim(n)
            and n not in not_moved]
    dump(folder / "archive-record.json", {
        "schema_version": 1, "task_id": previous["task_id"], "archived_at": _stamp(moment),
        "why": why, "started_at": previous.get("started_at"), "last_activity": previous.get("last_activity"),
        "moved": moved, "failed": failed, "kept": [n for n in PERSISTENT if (context.agentic / n).exists()],
        "left_in_place": left})
    shown = folder.relative_to(context.workspace).as_posix()
    say(f"\nArchived the previous task {previous['task_id']} ({why}) into {shown}/", CYAN)
    say(f"  moved: {', '.join(moved) or '(nothing)'}", DIM)
    kept = [n for n in PERSISTENT if (context.agentic / n).exists()]
    if kept:
        say(f"  kept:  {', '.join(kept)}", DIM)
    if left:
        say(f"  left in place (not recognised as that task's state): {', '.join(left)}", DIM)
    if failed:
        say("ARCHIVE INCOMPLETE - these could not be moved, so the new task was NOT started:", RED)
        for row in failed:
            say(f"  {row}", RED)
        say("Close whatever holds them and run the same task command again.", YELLOW)
        conclude("archive-incomplete", None, failed=failed)
        return False
    return True


def claim_lock(context: Context) -> dict | None:
    """Write a new task.lock, exclusively: None if another task claimed it first."""
    context.agentic.mkdir(parents=True, exist_ok=True)
    moment = _now()
    short = secrets.token_hex(3)
    lock = {"schema_version": 1, "task_id": f"{moment.strftime('%Y%m%dT%H%M%SZ')}-{short}",
            "short_id": short, "started_at": _stamp(moment), "last_activity": _stamp(moment),
            "finished_at": None, "live_rule": LIVE_RULE,
            "present_at_start": [n for n in _agentic_entries(context) if n != TASK_LOCK and not _is_claim(n)]}
    try:
        handle = os.open(context.agentic / TASK_LOCK, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        return None
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(lock, indent=2) + "\n")
    return lock


def _mark_finished(context: Context, lock: dict, by: str) -> None:
    lock["finished_at"] = _stamp(_now())
    lock["finished_by"] = by
    _write_lock(context, lock)


def refuse_live(context: Context, previous: dict) -> None:
    """The live task is left exactly as it is; say why and where to go instead."""
    task_md = context.agentic / "task.md"
    try:
        text = " ".join(task_md.read_text(encoding="utf-8-sig").split())[:100] if task_md.is_file() else ""
    except OSError:
        text = ""
    last = _parse_time(previous.get("last_activity"))
    ago = f", {max(0, int((_now() - last).total_seconds() // 60))} min ago" if last else ""
    say("\nREFUSED - another task is still LIVE in this working copy. Nothing was touched.", RED)
    say(f"  live task      {previous['task_id']}  (started {previous.get('started_at') or 'unknown'}, "
        f"last awbp activity {previous.get('last_activity') or 'unknown'}{ago})", YELLOW)
    if text:
        say(f'  its task       "{text}"', YELLOW)
    unfinished = (previous.get("why") or "").partition("; ")[2]
    if unfinished:
        say(f"  {unfinished}", YELLOW)
    worktree = _say_worktree(context)
    finish = awbp_command(context, "task", "--finish")
    anyway = awbp_command(context, "task", raw='"<text>" --archive-anyway')
    say(f"\nA task is {LIVE_RULE}.", DIM)
    say("If the live task is YOUR OWN:", DIM)
    say("    declare its strategy (no task text needed):", DIM)
    say(f"      {declare_command(context)}", DIM)
    say("    mark it finished (the next task then archives it):", DIM)
    say(f"      {finish}", DIM)
    say("Only if the user confirms the live task is theirs and may be put away:", DIM)
    say(f"      {anyway}", DIM)
    conclude("refused", worktree, reason="another task is LIVE in this working copy",
           live_task=previous.get("task_id"), last_activity=previous.get("last_activity"),
           options={"second_agent": worktree, "declare_own": declare_command(context),
                    "finish_own": finish, "archive_anyway_after_user_confirms": anyway})


def _say_worktree(context: Context) -> str:
    """Print where a second concurrent agent belongs; return that command."""
    token = secrets.token_hex(2)
    target = context.workspace.parent / f"{context.workspace.name}-{token}"
    is_git = any((folder / ".git").exists() for folder in (context.workspace, *context.workspace.parents))
    say("\nTwo agents in one working copy share every file and the one .agentic folder: the baseline",
        YELLOW)
    say("snapshot, the frozen checks and the probe would mix both agents' edits. A second concurrent",
        YELLOW)
    say("agent belongs in its own git worktree:", YELLOW)
    worktree = f'git worktree add "{target}" -b awbp-{token}'
    say(f"    {worktree}", CYAN)
    # No --workspace: in that folder the workspace IS the current directory.
    there = awbp_command(None, "task", raw='"<text>"')
    say(f"    then, in that folder:  {there}", CYAN)
    if not is_git:
        say("  (this working copy is not inside a git repository: use a separate copy of it instead)", DIM)
    return worktree


def _pid_alive(pid: int) -> bool | None:
    """Is this process id running on THIS machine? None when that cannot be told.
    Never os.kill(pid, 0) on Windows: there it terminates the process."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            handle = kernel32.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return ctypes.get_last_error() == 5                 # access denied: it exists
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return None
                return code.value == 259                            # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except (OSError, AttributeError, ValueError):
            return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


def _claim_state(path: Path) -> tuple[bool, str, str | None]:
    """(stale, why, the exact text judged) for an existing claim file.

    STALE means no awbp task can still be working under it: its process is known
    to have ended (same host and platform, so the process id means something
    here), or the file is older than CLAIM_STALE_AFTER. A claim is held only while
    the previous task is inspected and archived and the new lock is written, which
    takes seconds, so an old claim is stale even when its process id is running:
    Windows reuses process ids quickly, and a crashed run's claim that names an
    unrelated live process would otherwise refuse every later task."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return True, "it was released a moment ago", None
    except OSError:
        raw = None
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        data = None
    data = data if isinstance(data, dict) else None
    holder = (f"process {data.get('pid')} on {data.get('host')} since {data.get('started_at')}" if data
              else "an unreadable claim")
    written = _mtime(path)
    age = (_now() - written) if written else timedelta(0)
    limit = f"{CLAIM_STALE_AFTER.total_seconds() / 60:.0f} min"
    alive = None
    if data and data.get("host") == socket.gethostname() and data.get("platform") == sys.platform:
        alive = _pid_alive(data.get("pid"))
        if alive is False:
            return True, f"its {holder} is no longer running", raw
    if age > CLAIM_STALE_AFTER:
        how = ("its process id is running, but a claim is held for seconds, so the id was reused or the run hung"
               if alive else "not checkable from here")
        return True, f"{holder}, {age.total_seconds() / 60:.0f} min old (limit {limit}); {how}", raw
    return False, f"held by {holder}{', still running' if alive else ''}", raw


def _break_claim(path: Path, judged: str | None) -> bool:
    """Take a stale claim away, only if it is still exactly the one judged stale.

    An atomic rename to a unique tombstone lets exactly one breaker win. If the
    renamed file is not the claim that was judged (a new claim was made in
    between), it is put back without overwriting anything, and nothing is broken."""
    tomb = path.with_name(f"{CLAIM}.stale-{secrets.token_hex(4)}")
    try:
        if path.read_text(encoding="utf-8") != (judged or ""):
            return False
        os.rename(path, tomb)
    except OSError:
        return False
    try:
        taken = tomb.read_text(encoding="utf-8")
    except OSError:
        taken = None
    if taken == (judged or ""):
        try:
            tomb.unlink()
        except OSError:
            pass
        return True
    try:
        if os.name == "nt":
            os.rename(tomb, path)            # never overwrites on Windows
        else:
            os.link(tomb, path)              # never overwrites
            tomb.unlink()
    except OSError:
        pass
    return False


def acquire_claim(context: Context) -> tuple[dict | None, str]:
    """Take .agentic/task.claim with an exclusive create. Returns (claim, "") when
    this process holds it, else (None, who holds it)."""
    context.agentic.mkdir(parents=True, exist_ok=True)
    path = context.agentic / CLAIM
    why = "held by another awbp task"
    for _attempt in range(5):
        claim = {"schema_version": 1, "pid": os.getpid(), "host": socket.gethostname(),
                 "platform": sys.platform, "started_at": _stamp(_now()), "token": secrets.token_hex(8),
                 "by": "awbp task"}
        try:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except (FileExistsError, PermissionError):
            stale, why, judged = _claim_state(path)
            if not stale:
                return None, why
            if judged is None:
                continue                              # released while it was being read
            if _break_claim(path, judged):
                say(f"Broke a stale claim on this working copy ({why}).", DIM)
                continue
            if not path.exists():
                continue                              # its holder released it meanwhile
            return None, why
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(claim))
        return claim, ""
    return None, why


def release_claim(context: Context, claim: dict | None) -> None:
    """Remove the claim, only if it is still this process's own."""
    if not claim:
        return
    path = context.agentic / CLAIM
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("token") != claim["token"]:
            return
    except (OSError, ValueError, AttributeError):
        return
    # On Windows a file another process is reading cannot be deleted; that reader
    # (a racer looking at who holds the claim) lets go within milliseconds.
    for delay in (0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.2, None):
        try:
            path.unlink()
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if delay is None:
                return          # left behind: the next run finds its process ended and breaks it
            time.sleep(delay)
        except OSError:
            return


def refuse_claimed(context: Context, why: str) -> None:
    say("\nREFUSED - another awbp task is starting in this working copy right now. Nothing was touched.",
        RED)
    say(f"  .agentic/{CLAIM}: {why}", YELLOW)
    worktree = _say_worktree(context)
    say(f"\nThe claim is held only while that run archives the previous task and writes its lock. "
        f"A claim whose process has ended is broken by the next run, and any claim older than "
        f"{CLAIM_STALE_AFTER.total_seconds() / 60:.0f} min. If you are sure no awbp task is running "
        f"in this working copy, delete .agentic/{CLAIM} and run the task again.", DIM)
    conclude("refused", worktree, reason="another awbp task is starting in this working copy", claim=why,
           files={"claim": context.agentic / CLAIM})


PROBE_REPORT = "necessity-report.json"


def probe_verdict(report: dict) -> dict:
    """The verdict of a necessity report, in the words awbp probe prints, with its
    counts: {"verdict", "necessary", "substantive", "probed", "uncovered_ids",
    "unjudged", "truncated", "counts"}. One classifier for probe, --finish and status."""
    necessary = int(report.get("necessary") or 0)
    substantive = int(report.get("hunks_substantive") or 0)
    probed = int(report.get("hunks_probed") or 0)
    unjudged = int(report.get("inconclusive_structural") or 0)
    uncovered_ids = [str(row.get("hunk_id")) for row in report.get("uncovered_hunks") or [] if isinstance(row, dict)]
    if report.get("nothing_to_probe"):
        verdict = "NOTHING TO PROBE"
    elif report.get("problem"):
        verdict = "CANNOT PROBE"
    elif report.get("earned"):
        verdict = "EARNED FOR THE PROBED HUNKS ONLY" if report.get("truncated") else "EARNED"
    elif not necessary and not uncovered_ids and not report.get("uncovered"):
        verdict = "INCONCLUSIVE"
    else:
        verdict = "NOT EARNED"
    counts = f"{necessary} of {substantive} substantive hunks necessary"
    if uncovered_ids:
        counts += f"; uncovered: {', '.join(uncovered_ids)}"
    if unjudged:
        counts += f"; {unjudged} could not be judged (the revert leaves the file unparseable)"
    if report.get("truncated"):
        counts += f"; only {probed} of {substantive} were probed"
    # The report's own words when it has them (necessity_probe is the single source
    # for the NOT EARNED summary and its remedy; it knows the check-addition hunks).
    summary = str(report.get("summary") or "").strip() or f"{verdict} - {counts}"
    return {"verdict": verdict, "necessary": necessary, "substantive": substantive, "probed": probed,
            "uncovered_ids": uncovered_ids, "unjudged": unjudged, "truncated": bool(report.get("truncated")),
            "counts": counts, "summary": summary, "remedy": str(report.get("remedy") or "").strip(),
            "check_addition_hunks": [str(row.get("hunk_id") if isinstance(row, dict) else row)
                                     for row in report.get("check_addition_hunks") or []]}


def not_earned_remedy(context: Context, report: dict | None = None) -> str:
    """What to do about an uncovered hunk, as commands that run: the probe report's
    own remedy when it states one (necessity_probe knows which hunks count as check
    additions), otherwise awbp's."""
    own = str((report or {}).get("remedy") or "").strip()
    if own:
        return own[0].upper() + own[1:] + ("" if own.endswith(".") else ".")
    return (f"Each uncovered hunk is unneeded code or untested code. Remove it, or add a test that fails "
            f"without it, in the repository's test folder where the frozen public-tests check runs it; then probe "
            f"again: {awbp_command(context, 'probe')}. Only when a requirement needs a check of its own in the "
            f"frozen suite, admit it: {awbp_command(context, 'admit', raw='<reply-file>')} (opt in). If an "
            f"uncovered hunk is itself a new test, removing it breaks no check: say so in your report.")


# awbp author is deprecated (keep review 2026-10-03): self-authored checks measured no
# correctness lift (BENCHMARKS.md, Null 1). It still works this release and prints this
# line first; nothing else in awbp sends an agent to it.
AUTHOR_DEPRECATED = ("awbp author is deprecated: self-authored checks measured no correctness lift (BENCHMARKS.md, "
                     "Null 1). Instead write the check as a test that fails on the old code, then admit it: {admit}")


def advisory_pack(context: Context) -> bool:
    """Is the task here ADVISORY? The router judged it read-only, and prepare_context
    stopped after the routing: its pack is mode-decision.json and the appendix ("Do
    not mutate files; answer with sources"), plus what awbp task adds (task.md,
    task.lock, oracle-plan.json, execution-strategy.json). No requirement ledger, check
    suite, baseline snapshot, enforcement.json or pre-submit gate, so nothing may send
    the agent to one: its Next list, --finish and status used to name
    .agentic/run-pre-submit.ps1, which does not exist in such a pack. A task forced
    into a mode (--force-mode) has a full pack even when the router called it advisory."""
    try:
        decision = load(context.agentic / "mode-decision.json")
    except (OSError, ValueError):
        return False
    analysis = decision.get("analysis") if isinstance(decision, dict) else None
    return (isinstance(analysis, dict) and analysis.get("advisory") is True
            and not (context.agentic / "enforcement.json").exists())


ADVISORY_NO_GATE = "not applicable: an advisory (read-only) task has no pre-submit gate"


def gate_command(context: Context) -> str:
    """The pre-submit gate for this platform, as enforcement.json records it,
    pointed at the absolute script when the workspace is not the current directory."""
    commands = {"windows": "powershell -ExecutionPolicy Bypass -File .agentic/run-pre-submit.ps1",
                "posix": "bash .agentic/run-pre-submit.sh"}
    try:
        recorded = load(context.agentic / "enforcement.json").get("completion_commands")
        if isinstance(recorded, dict):
            commands.update({k: v for k, v in recorded.items() if isinstance(v, str) and v})
    except (OSError, ValueError, AttributeError):
        pass
    command = commands["windows" if os.name == "nt" else "posix"]
    if not _is_cwd(context.workspace):
        for name in ("run-pre-submit.ps1", "run-pre-submit.sh"):
            token = f".agentic/{name}"
            if token in command:
                command = command.replace(token, eg_paths.quote_argument(str(context.agentic / name)))
    return command


def _edited_after(context: Context, moment: datetime | None) -> list[str] | None:
    """Files of the change (those that differ from the baseline snapshot) written
    after `moment`, or None when that cannot be told (no snapshot)."""
    if moment is None or not context.baseline.is_dir():
        return None
    try:
        import necessity_probe

        suite = load(context.suite) if context.suite.exists() else {}
        owned = necessity_probe.suite_owned_paths(suite, context.workspace)
        changed = necessity_probe.changed_files(context.baseline, context.workspace, exclude=owned)
    except (OSError, ValueError, ImportError):
        return None
    return [rel for rel in changed if (_mtime(context.workspace / rel) or moment) > moment]


def task_verdicts(context: Context) -> dict:
    """The last probe and gate verdicts of the task in this working copy, and a
    plain warning for each one that does not show the work is done."""
    lock = read_lock(context) or {}
    started = _not_future(_parse_time(lock.get("started_at")))
    warnings: list[str] = []
    probe_cmd, gate_cmd = awbp_command(context, "probe"), gate_command(context)

    # ── the probe ──
    report_path = context.agentic / PROBE_REPORT
    written = _mtime(report_path) if report_path.is_file() else None
    advisory = advisory_pack(context)
    if not context.suite.exists() and not context.baseline.exists() and written is None:
        probe = {"verdict": "not applicable", "line": "not applicable: this task froze no check suite and took "
                                                      f"no baseline snapshot ({'an advisory, read-only' if advisory else 'a lite'}"
                                                      " route), so there is nothing to probe"}
    elif written is None or (started is not None and written < started.replace(microsecond=0)):
        probe = {"verdict": "missing", "line": "missing: the probe never ran for this task"}
        warnings.append(f"the probe never ran for this task, so nothing shows that a check needs any line of the "
                        f"change. Run it: {probe_cmd}")
    else:
        try:
            probe_report = load(report_path)
            probe = probe_verdict(probe_report)
        except (OSError, ValueError, AttributeError):
            probe_report, probe = {}, {"verdict": "unreadable", "counts": ""}
        if probe["verdict"] == "NOT EARNED" and probe_report.get("summary"):
            probe["line"] = f"{probe['summary']} ({_stamp(written)})"
        else:
            probe["line"] = (probe["verdict"] + (f" - {probe['counts']}" if probe.get("counts") else "")
                             + f" ({_stamp(written)})")
        edited = _edited_after(context, written)
        if edited:
            probe["stale_because"] = edited[:10]
            warnings.append(f"the probe is STALE: the change was edited after it ran ({', '.join(edited[:5])}"
                            f"{', ...' if len(edited) > 5 else ''}), so its {probe['verdict']} says nothing about the "
                            f"code as it is now. Run it again: {probe_cmd}")
            probe["line"] = f"stale (last verdict {probe['line']})"
            probe["verdict_before_edit"], probe["verdict"] = probe["verdict"], "stale"
        elif probe["verdict"] == "NOT EARNED":
            said = probe["summary"] if probe_report.get("summary") else f"NOT EARNED: {probe['counts']}."
            warnings.append(f"the probe is {said} {not_earned_remedy(context, probe_report)}")
        elif probe["verdict"] != "EARNED":
            warnings.append(f"the probe did not show the green is earned ({probe['verdict']}: {probe['counts']}). "
                            f"Read .agentic/{PROBE_REPORT}, or probe again: {probe_cmd}")

    # ── the pre-submit gate ──
    gate_path = context.agentic / GATE_RESULT
    gate_written = _mtime(gate_path) if gate_path.is_file() else None
    if advisory:
        gate = {"verdict": "not applicable", "line": ADVISORY_NO_GATE}
    elif gate_written is None or (started is not None and gate_written < started.replace(microsecond=0)):
        gate = {"verdict": "never ran", "line": "never ran for this task"}
        warnings.append(f"the pre-submit gate never ran for this task, and a FAIL there blocks completion. "
                        f"Run it: {gate_cmd}")
    else:
        try:
            result = load(gate_path)
        except (OSError, ValueError):
            result = {}
        result = result if isinstance(result, dict) else {}
        verdict = str(result.get("verdict") or "unreadable")
        gate = {"verdict": verdict, "line": f"{verdict} ({_stamp(gate_written)})"}
        change = result.get("change") if isinstance(result.get("change"), dict) else {}
        necessity = result.get("necessity") if isinstance(result.get("necessity"), dict) else {}
        if change:
            gate["change"] = change
        if necessity.get("verdict"):
            gate["necessity"] = necessity.get("verdict")
            gate["line"] += f"; the gate saw the probe as {necessity.get('verdict')}"
        if not change and result.get("change_unmeasured"):
            gate["change_unmeasured"] = str(result["change_unmeasured"])
            gate["line"] += (f"; the change was not measured ({result['change_unmeasured']}), so this PASS does "
                             f"not finish the task by itself" if verdict == "PASS" else
                             f"; the change was not measured ({result['change_unmeasured']})")
        edited = _edited_after(context, gate_written)
        if verdict != "PASS" or result.get("completion_allowed") is False:
            reasons = [str(row.get("reason") or row) for row in (result.get("failures") or [])
                       if isinstance(row, dict)][:3]
            warnings.append(f"the pre-submit gate did not pass ({verdict}{': ' + '; '.join(reasons) if reasons else ''})."
                            f" Fix what it lists and run it again: {gate_cmd}")
        elif change.get("empty") is True:
            warnings.append(f"the pre-submit gate passed on an EMPTY change: nothing was changed, so the PASS "
                            f"certifies nothing. Run it again after the work: {gate_cmd}")
        elif edited:
            gate["stale_because"] = edited[:10]
            warnings.append(f"the pre-submit gate is STALE: the change was edited after it passed "
                            f"({', '.join(edited[:5])}). Run it again: {gate_cmd}")
    return {"probe": probe, "gate": gate, "warnings": warnings}


def finish_task(context: Context) -> int:
    files = {"task_lock": context.agentic / TASK_LOCK, "probe_report": context.agentic / PROBE_REPORT,
             "gate_result": context.agentic / GATE_RESULT}
    lock = read_lock(context)
    if lock is None:
        previous = previous_task(context)
        if previous is None:
            # A missing prerequisite (the table's 2), not a red check.
            say("No task to finish: this working copy has no task.lock and no task state.", YELLOW)
            conclude("no-task", awbp_command(context, "task", raw='"<text>"'), files)
            return EXIT_USAGE
        # State from an awbp that predates the lock: record it as finished.
        lock = {"schema_version": 1, "task_id": previous["task_id"], "short_id": previous["short_id"],
                "legacy": True, "started_at": None, "last_activity": previous.get("last_activity")}
    elif lock.get("unreadable"):
        anyway = awbp_command(context, "task", raw='"<text>" --archive-anyway')
        say(f".agentic/{TASK_LOCK} is unreadable; it cannot be marked finished. Once the user confirms it is "
            f"theirs, archive it with:  {anyway}", RED)
        conclude("unreadable-lock", anyway, files)
        return EXIT_RED
    elif lock.get("finished_at"):
        say(f"Task {lock.get('task_id')} was already finished at {lock['finished_at']}.", GREEN)
        conclude("already-finished", awbp_command(context, "task", raw='"<text>"'), files,
               task_id=lock.get("task_id"), finished_at=lock["finished_at"])
        return EXIT_OK
    # THE VERDICTS, BEFORE ANYTHING IS MARKED. --finish used to succeed silently
    # after a NOT EARNED probe and a gate that never ran. It still finishes (the
    # user decides whether that is acceptable), but never without saying so.
    verdicts = task_verdicts(context)
    say(f"Last probe   {verdicts['probe']['line']}")
    say(f"Last gate    {verdicts['gate']['line']}")
    if verdicts["warnings"]:
        say("\nWARNING - this task is being finished although:", YELLOW)
        for warning in verdicts["warnings"]:
            say(f"  - {warning}", YELLOW)
        say("It still finishes: the user decides whether that is acceptable. Say these verdicts in your "
            "report; do not report the work as verified.", YELLOW)
    _mark_finished(context, lock, "awbp task --finish")
    say(f"\nTask {lock.get('task_id')} marked finished. The next task started here archives its state into "
        f".agentic/{ARCHIVE_DIR}/.", GREEN)
    conclude("finished", None, files, task_id=lock.get("task_id"), probe=verdicts["probe"], gate=verdicts["gate"],
           warnings=verdicts["warnings"])
    return EXIT_OK


def per_test_note(per: dict) -> str:
    """One plain line on what a red baseline leaves usable as an oracle.

    Owner decision 2026-09-28: repo tests count only against the baseline, and
    only the tests that were green in it. oracle_plan reads the same record."""
    if not per.get("available"):
        return ("Per test: results unavailable, so no single test is known green and the "
                "suite does not count as an oracle.")
    counts = per.get("counts") or {}
    green = counts.get("passing", len(per.get("passing") or []))
    red = counts.get("failing", len(per.get("failing") or []))
    if green:
        counted = ("the 1 test green at baseline still counts" if green == 1
                   else f"the {green} tests green at baseline still count")
        dropped = "the 1 red one does not" if red == 1 else f"the {red} red ones do not"
        return f"Per test: {counted} as an oracle; {dropped} (named in .agentic/project.json)."
    named = "the 1 test the runner named was red" if red == 1 else f"all {red} tests the runner named were red"
    return f"Per test: {named}, so none counts as an oracle."


def cmd_init(context: Context, args: argparse.Namespace) -> int:
    say(f"Detecting the stack in {context.workspace} ...", CYAN)
    arguments = ["--workspace", str(context.workspace)]
    if args.no_verify:
        arguments.append("--no-verify")
    code = run_step("project_detect.py", arguments)
    task_cmd = awbp_command(context, "task", raw='"<what you want done>"')
    init_cmd = awbp_command(context, "init")
    if code != 0:
        project = load(context.agentic / "project.json").get("test", {})
        run = project.get("baseline_run") or {}
        if project.get("command") and run.get("green") is False:
            # Distinguished from "no test command": the repository HAS a suite and
            # it is red. Saying "Ready" here, as this used to, offers an oracle
            # that cannot certify anything.
            say("\nNOT READY - the repository's own tests are RED before any agent work.", YELLOW)
            say("They cannot serve as an acceptance check until they pass. This is a fact", YELLOW)
            say("about the repo, not a failure of awbp.", YELLOW)
            say(per_test_note(run.get("per_test") or {}), YELLOW)
            say("\nEither fix the suite first, or proceed knowing the loop has only the symbol", YELLOW)
            say("sweep and the completion gate, with NO acceptance check:", YELLOW)
            say(f"    {task_cmd}", DIM)
        elif project.get("command") and run:
            # The suite exists but never produced a verdict: runner missing, or the
            # run timed out. Neither is "no test command", and neither is Ready.
            say(f"\nNOT READY - the repository's tests did not run to a verdict "
                f"({run.get('reason') or 'no result'}).", YELLOW)
            say("Nothing shows they pass today, so they cannot serve as an acceptance check.", YELLOW)
            if project.get("fix"):
                say(f"Fix:  {project['fix']}, then re-run:  {init_cmd}", DIM)
            say("Until then the loop has only the symbol sweep and the completion gate.", YELLOW)
        else:
            say("\nNo test command could be identified.", YELLOW)
            say("The loop still gives you the symbol sweep and the completion gate, but acceptance", YELLOW)
            say(f"checks need a test command. Fix .agentic/project.json and re-run:  {init_cmd}", YELLOW)
        return EXIT_RED
    if args.no_verify:
        # Never a plain "Ready" here. Nothing has shown that this repo's suite
        # passes, so awbp task freezes no check that runs it (prepare_context
        # repo_tests_check) rather than rest an acceptance check on an untested
        # assumption; the line that says so is the whole difference from a green
        # nobody earned.
        say("\nReady, but the baseline was NOT verified (--no-verify).", YELLOW)
        say(f"Nothing has yet shown this repo's own tests pass today, so awbp task will freeze no "
            f"check that runs them. Re-run init without --no-verify to get one:  {init_cmd}", YELLOW)
        say(f"Next:  {task_cmd}", DIM)
        return EXIT_OK
    say('\nReady. The repo\'s own tests pass today, so they can serve as an acceptance check.',
        GREEN)
    say(f"Next:  {task_cmd}", GREEN)
    return EXIT_OK


def _say_strategy(record: dict, proposal: dict, context: "Context | None" = None) -> None:
    """Show what was declared, or that nothing was, with the proposal as advice."""
    import execution_strategy

    floor = proposal.get("floor") or {}
    if execution_strategy.is_declared(record):
        roles = (record.get("models") or {}).get("roles") or {}
        say(f"\nStrategy: {record['strategy']}  (declared by you)   "
            f"executor={(roles.get('executor') or {}).get('selector')}   "
            f"reviewer={(roles.get('reviewer') or {}).get('selector') or '-'}   "
            f"(suggested models: advice only, nothing switches a model for you)", GREEN)
        say(f"    reason: {record.get('reason')}", DIM)
        if proposal.get("proposed"):
            say(f"    the environment's proposal was {proposal['proposed']} (advice only, never applied)", DIM)
        if record.get("below_floor"):
            say(f"    note: {floor.get('rule')}, and this task trips it "
                f"({', '.join(floor.get('because') or [])}); you declared {record['strategy']}, "
                f"below it. Recorded as below_floor.", YELLOW)
        return
    say("\nStrategy: UNDECLARED - nothing was applied. Declare one before the work starts.", YELLOW)
    say(f"  The environment proposes {proposal.get('proposed')} (advice only, "
        f"confidence {proposal.get('confidence')}):")
    for signal in proposal.get("signals") or []:
        say(f"    · {signal}", DIM)
    if floor:
        where = (f"applies here ({', '.join(floor.get('because') or [])})" if floor.get("applies")
                 else "does not apply here")
        say(f"    floor: {floor.get('rule')} - {where}", DIM)
    say(f"  Caveat: this proposal is {proposal.get('caveat')}", YELLOW)
    say("  council and full are never proposed; declare them explicitly if you want them.", DIM)
    say("  Declare the strategy for this task (no need to repeat the task text):", YELLOW)
    say(f"    {declare_command(context)}", YELLOW)


def _below_floor(strategy: str, proposal: dict) -> bool:
    import execution_strategy

    floor = proposal.get("floor") or {}
    ranks = execution_strategy.STRATEGIES
    minimum = floor.get("minimum") or "reviewed"
    return bool(floor.get("applies")) and strategy in ranks and minimum in ranks \
        and ranks[strategy]["rank"] < ranks[minimum]["rank"]


def declare_current(context: Context, args: argparse.Namespace) -> int:
    """`awbp task --strategy S --reason R` with no task text: declare the strategy
    of the task already prepared here. Writes only execution-strategy.json (and refreshes
    the task's activity time in task.lock)."""
    import execution_strategy
    from resolve_capability_profile import RISK

    strategy_file = context.agentic / "execution-strategy.json"
    lock = read_lock(context)
    start = awbp_command(context, "task", raw=f'"<text>" --strategy {strategy_choices()} --reason "<why this task>"')
    if not strategy_file.is_file() or (lock is None and not context.task_file.exists()):
        say(f"No current task to declare a strategy for. Start one:  {start}", RED)
        conclude("missing-prerequisite", start, missing="the current task")
        return EXIT_USAGE
    if not _answer_for_live_task(context, start):
        return EXIT_USAGE
    try:
        existing = load(strategy_file)
    except (ValueError, OSError):
        existing = {}
    # The TASK's risk, recorded when it started, exactly as a declaration made at
    # the start would use it. The --risk default (medium) used to win here, so a
    # critical task declared later resolved its roles at medium.
    recorded = existing.get("risk") if isinstance(existing, dict) else None
    asked = getattr(args, "risk", "") or ""
    risk = recorded if recorded in RISK else (asked or "medium")
    if asked and asked != risk:
        say(f"--risk {asked} ignored: this task was started at risk {risk}, and a declaration uses the "
            f"task's risk. Start a new task to change it.", YELLOW)
    try:
        record = execution_strategy.declare(args.strategy, args.reason, risk,
                                            executor_profile=getattr(args, "executor", "") or None)
    except ValueError as error:
        say(f"\n{error}", RED)
        conclude("usage", declare_command(context), error=str(error))
        return EXIT_USAGE
    proposal = existing.get("proposal") or {}
    record["origin"] = "declared by you"
    record["proposal"] = proposal
    if existing.get("task_id") or (lock or {}).get("task_id"):
        record["task_id"] = existing.get("task_id") or lock.get("task_id")
    record["declared_at"] = _stamp(_now())
    if execution_strategy.is_declared(existing):
        record["replaces"] = existing.get("strategy")
    if _below_floor(record["strategy"], proposal):
        record["below_floor"] = True
    strategy_file.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    touch_task(context)
    say(f"Strategy declared for the current task{' ' + record['task_id'] if record.get('task_id') else ''}.",
        GREEN)
    _say_strategy(record, proposal, context)
    conclude("declared", None, {"execution_strategy": strategy_file}, strategy=record["strategy"],
           task_id=record.get("task_id"))
    return EXIT_OK


def _answer_for_live_task(context: Context, start: str) -> bool:
    """True when the task here is LIVE, so a declaration or an answer may be recorded for
    it. Otherwise it says why, concludes and returns False: a finished task (task --finish,
    or a gate PASS after its last activity on a change the gate measured as not empty, see
    gate_change_known_nonempty; a lite task has no snapshot, so its PASS never finishes it)
    or an abandoned one must stay as it is, and recording for it would refresh its activity
    time and make it live again (found by the card round 5 re-audit, 2026-09-29: only task
    --finish was refused)."""
    previous = previous_task(context)
    if previous is None or previous["state"] == "live":
        return True
    say(f"The current task {previous['task_id']} is {previous['state']} ({previous['why']}); start a new one:  {start}",
        RED)
    conclude("missing-prerequisite", start, missing="a live task", task_state=previous["state"])
    return False


def record_state_current(context: Context, args: argparse.Namespace) -> int:
    """`awbp task --state-lives-in "<where>"` with no task text: answer the state
    question for the task already prepared here. Writes only state.json (and refreshes the
    task's activity time in task.lock). The
    question is asked when the task starts, and the answer often needs the code
    read first; before, the answer could only be given at the start, so agents
    hand-wrote the file."""
    lock = read_lock(context)
    start = awbp_command(context, "task", raw='"<text>" --state-lives-in "<where>"')
    if lock is None and not context.task_file.exists():
        say(f"No current task to record the state for. Start one:  {start}", RED)
        conclude("missing-prerequisite", start, missing="the current task")
        return EXIT_USAGE
    if not _answer_for_live_task(context, start):
        return EXIT_USAGE
    answer = (args.state_lives_in or "").strip()
    if not answer:
        say(f'Say where the state lives, e.g.  {state_command(context)}   ("browser-only (demo)" and "none" are '
            f"answers too)", RED)
        conclude("usage", state_command(context), error="an empty --state-lives-in")
        return EXIT_USAGE
    state_file = _write_state(context, answer)
    touch_task(context)
    task_id = (lock or {}).get("task_id")
    say(f"State recorded for the current task{' ' + task_id if task_id else ''}: {answer}", GREEN)
    conclude("recorded", None, {"state": state_file}, state_lives_in=answer, task_id=task_id)
    return EXIT_OK


def state_command(context: "Context | None") -> str:
    """The runnable answer to the state question, for the task already in this working copy."""
    return awbp_command(context, "task", "--state-lives-in", raw='"<where it lives, who can see it>"')


def _write_state(context: Context, answer: str) -> Path:
    state_file = context.agentic / "state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"state_lives_in": answer}, indent=1) + "\n", encoding="utf-8")
    return state_file


def cmd_task(context: Context, args: argparse.Namespace) -> int:
    """`awbp task`: finish the task here (--finish), declare its strategy (--strategy with
    no text), or start one. Starting runs each step below in this order, each its own
    function: the declaration check, one task per working copy, init when needed, the
    claim and archive, the task file, the recorded facts, prepare_context.py, then the
    skipped-snapshot notice, where state lives, the ORACLE PLAN, the strategy and the
    Next list."""
    import execution_strategy  # noqa: F401  (imported first, as before the split: a broken checkout fails here)

    if getattr(args, "finish", False):
        return finish_task(context)
    strategy = getattr(args, "strategy", "") or ""
    has_text = bool(getattr(args, "task_file", "")) or bool(getattr(args, "text", None))
    if not has_text and getattr(args, "state_lives_in", None) is not None:
        code = record_state_current(context, args)
        return declare_current(context, args) if code == EXIT_OK and strategy else code
    if not has_text and strategy:
        return declare_current(context, args)
    if not has_text:
        start = awbp_command(context, "task", raw='"<text>"')
        say(f"Give the task:  {start}   (or --task-file <path>)", RED)
        say(f"To declare the strategy of the task already here:  {declare_command(context)}", DIM)
        say(f"To say where its user-visible state lives:  {state_command(context)}", DIM)
        conclude("usage", start, error="no task text")
        return EXIT_USAGE

    # The task's risk: --risk, or medium. Recorded in execution-strategy.json, and
    # a later declaration for this task uses it (declare_current).
    risk = getattr(args, "risk", "") or "medium"
    args.risk = risk
    usable, declared = _task_declaration(args, strategy, risk)
    if not usable:
        return EXIT_USAGE

    # ONE TASK PER WORKING COPY. A live task is left exactly as it is: this first
    # look only reads, so a refusal here writes nothing at all.
    archive_anyway = getattr(args, "archive_anyway", False)
    previous = previous_task(context)
    if previous and previous["state"] == "live" and not archive_anyway:
        refuse_live(context, previous)
        return EXIT_REFUSED
    # Read before anything moves: a --task-file may live inside .agentic.
    task_text = (Path(args.task_file).read_text(encoding="utf-8-sig") if args.task_file
                 else " ".join(args.text))

    if not context.project.exists():
        say("This repository has not been initialised. Running init first ...", YELLOW)
        if run_step("project_detect.py", ["--workspace", str(context.workspace)]) != 0:
            conclude("init-failed", awbp_command(context, "init"), {"project": context.project})
            return EXIT_RED

    lock, code = _claim_and_archive(context, archive_anyway)
    if lock is None:
        return code
    task_file = _write_task_file(context, args, task_text)
    _apply_recorded_facts(context, args)
    code = _run_prepare(context, args, task_file, lock)
    if code != EXIT_OK:
        return code
    _say_skipped_snapshot(context)
    _ask_where_state_lives(context, args)
    plan = _task_oracle_plan(context, task_file)
    _record_task_strategy(context, args, declared, plan, task_file, lock)
    return _say_prepared(context, plan, task_file, lock)


def _task_declaration(args: argparse.Namespace, strategy: str, risk: str) -> tuple[bool, dict | None]:
    """(usable, the declared record or None). A declaration is checked BEFORE anything
    moves: a reason that is too short must not leave a half-started task behind."""
    import execution_strategy

    if strategy:
        try:
            return True, execution_strategy.declare(strategy, args.reason, risk,
                                                    executor_profile=getattr(args, "executor", "") or None)
        except ValueError as error:
            say(f"\n{error}", RED)
            conclude("usage", None, error=str(error))
            return False, None
    if getattr(args, "reason", "") or getattr(args, "executor", ""):
        say("A --reason or --executor without --strategy declares nothing, so it is ignored.", YELLOW)
    return True, None


def _claim_and_archive(context: Context, archive_anyway: bool) -> tuple[dict | None, int]:
    """(the new task.lock, EXIT_OK), or (None, the exit code) when this run stops.

    THE CLAIM: nothing is inspected for archiving, moved or locked without it,
    and it is held until the new task.lock exists. The previous task is read
    again under it, because another run may have started since the first look."""
    claim, holder = acquire_claim(context)
    if claim is None:
        refuse_claimed(context, holder)
        return None, EXIT_REFUSED
    try:
        previous = previous_task(context)
        if previous and previous["state"] == "live" and not archive_anyway:
            refuse_live(context, previous)
            return None, EXIT_REFUSED
        if previous:
            why = previous["why"] if previous["state"] != "live" else (
                "LIVE, archived with --archive-anyway after the user confirmed it is theirs")
            if not archive_previous(context, previous, why):
                return None, EXIT_RED
        lock = claim_lock(context)
        if lock is None:
            refuse_live(context, previous_task(context) or {"task_id": "unknown"})
            return None, EXIT_REFUSED
    finally:
        release_claim(context, claim)
    return lock, EXIT_OK


def _write_task_file(context: Context, args: argparse.Namespace, task_text: str) -> Path:
    """The task file prepare_context reads: --task-file when it still exists inside the
    workspace, else .agentic/task.md. A task file outside the workspace (a notes folder, a
    ticket export) is copied into .agentic/task.md, because the pack protects its task file
    by a path relative to the workspace; before, such a file crashed the preparation."""
    task_file = Path(args.task_file) if args.task_file else context.task_file
    outside = bool(args.task_file) and task_file.exists() and not _inside_workspace(context, task_file)
    if not args.task_file or not task_file.exists() or outside:
        task_file = context.task_file
        task_file.parent.mkdir(parents=True, exist_ok=True)
        task_file.write_text(task_text, encoding="utf-8")
        if outside:
            say(f"The task file is outside the workspace; its text was copied to .agentic/task.md, "
                f"which this task protects from now on ({args.task_file} is not read again).", DIM)
    return task_file


def _inside_workspace(context: Context, path: Path) -> bool:
    try:
        path.resolve().relative_to(context.workspace.resolve())
        return True
    except ValueError:
        return False


def _apply_recorded_facts(context: Context, args: argparse.Namespace) -> None:
    """FACTS ACT BEFORE THE WORK STARTS. This is the consumer half of the store:
    knowledge a previous session paid for changes THIS session's behaviour
    mechanically, with no model comprehension in the loop. The concrete case
    that earned the wiring: a snapshot silently skipped by a size cap, followed
    by a probe telling the user to run the command they had just run."""
    import facts_store as _facts
    _store = _facts.store_for(context.workspace)
    cap_fact = _store.get("baseline-exceeds-default-cap")
    if cap_fact and not getattr(args, "max_baseline_bytes", 0):
        recommended = int(cap_fact.data.get("recommended_bytes") or 0)
        if recommended:
            args.max_baseline_bytes = recommended
            say(f"Applying a recorded fact: baseline cap raised to "
                f"{recommended / 1048576:.0f} MB (learned "
                f"{cap_fact.first_recorded[:10]}, source: {cap_fact.source})", DIM)
    for fact in _store.open_facts("repo-fact"):
        if fact.key not in ("baseline-exceeds-default-cap",):
            say(f"Known about this repo: {fact.statement}", DIM)
    open_gaps = _store.open_facts("gap")
    if open_gaps:
        say(f"Open gaps recorded for this repo: {len(open_gaps)} "
            f"(list them: {awbp_command(context, 'facts')})", DIM)


def _run_prepare(context: Context, args: argparse.Namespace, task_file: Path, lock: dict) -> int:
    """Run prepare_context.py; EXIT_OK, or EXIT_RED after marking this attempt finished."""
    say("Routing and preparing ...", CYAN)
    prepare_args = ["--task-file", str(task_file), "--workspace", str(context.workspace)]
    if getattr(args, "max_baseline_bytes", 0):
        prepare_args += ["--max-baseline-bytes", str(args.max_baseline_bytes)]
    if getattr(args, "force_mode", ""):
        prepare_args += ["--force-mode", args.force_mode]
    code = run_step("prepare_context.py", prepare_args)
    if code != 0:
        # Not left LIVE: the re-run that fixes this would otherwise be refused
        # as a second agent. Marked finished, so the next awbp task archives it.
        _mark_finished(context, lock, f"awbp task: preparation failed (exit {code})")
        say(f"Preparation failed (exit {code}). This attempt is marked finished; the next task started "
            f"here archives it.", YELLOW)
        conclude("preparation-failed", None, {"task_lock": context.agentic / TASK_LOCK}, step_exit=code)
        return EXIT_RED
    return EXIT_OK


def _say_skipped_snapshot(context: Context) -> None:
    """A SKIPPED SNAPSHOT IS A LOST CAPABILITY, SO IT IS SAID OUT LOUD. It used to
    be recorded in JSON and nowhere else: on a large repository `task` printed
    "Prepared", and `probe` then answered "No baseline snapshot. Run: awbp task"
    to somebody who had just run exactly that."""
    record = load(context.agentic / "baseline-record.json") if (
        context.agentic / "baseline-record.json").exists() else {}
    if record.get("snapshot") == "skipped-size-cap":
        say("")
        say("NO BASELINE SNAPSHOT - this workspace is larger than the cap.", YELLOW)
        say(f'  {record.get("total_bytes", 0) / 1048576:.1f} MB of tracked source, '
            f'cap {record.get("max_bytes", 0) / 1048576:.0f} MB', YELLOW)
        say(f'  LOST: {record.get("lost", "")}', YELLOW)
        say(f'  {record.get("remedy", "")}', DIM)


def _ask_where_state_lives(context: Context, args: argparse.Namespace) -> None:
    """WHERE DOES THE STATE LIVE? Asked at the START, because the answer stops
    being cheap later. A task once scoped "local-first is fine and expected"
    produced a polished TEAM board that stored the team's ideas in one person's
    browser. The scope line was correct; nothing connected it to shippability,
    and nobody noticed until the owner asked whether it worked in production.
    "browser-only (demo)" is a fine answer — it just has to be CHOSEN."""
    answer = (getattr(args, "state_lives_in", None) or "").strip()
    if answer:
        _write_state(context, answer)
        say(f"State recorded: {answer}", GREEN)
    elif advisory_pack(context):
        # A read-only task changes no state, and its appendix says not to write
        # files: asking it to write .agentic/state.json contradicted both.
        return
    else:
        say("\nIf this task creates or changes state a USER can see, answer this now:", YELLOW)
        say("  where does that state live in production, and who else can see it? Answer for this task with")
        say(f"  {state_command(context)}")
        say('  e.g. "postgres, shared across the internal team". "browser-only (demo)" is a valid answer;')
        say("  defaulting into it is not.")


def _task_oracle_plan(context: Context, task_file: Path) -> dict:
    """WHERE WILL THE ORACLE COME FROM? Asked FIRST, ahead of mode and strategy,
    because it decides how much any later green is worth. The mode ladder was
    measured at zero for correctness; the source of the oracle is what the two
    positive campaigns actually differed on."""
    import oracle_plan

    plan = oracle_plan.plan(context.workspace, task_file.read_text(encoding="utf-8-sig"))
    (context.agentic / "oracle-plan.json").write_text(
        json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    say("", DIM)
    say(oracle_plan.render(plan), CYAN if plan["verdict"] != "WEAK" else YELLOW)
    if plan["verdict"] == "WEAK":
        say("\n  A green from a spec-only instrument means the work agrees with its own "
            "description. Say so in the report.", YELLOW)
    return plan


def _record_task_strategy(context: Context, args: argparse.Namespace, declared: dict | None, plan: dict,
                          task_file: Path, lock: dict) -> None:
    """WHO DOES THE WORK AND WHO CHECKS IT. Declared at the start, because the
    measured answer is "it depends on the task": on one client deliverable a
    cheap executor with a strong reviewer produced the best-formatted output at
    52% of the cost and dropped three of four checkable figures. A default would
    be a guess dressed as a policy, so the agent declares and the reason is kept.

    THE ENVIRONMENT PROPOSES; IT NEVER APPLIES (owner decision #42). The
    proposal is a heuristic whose rules are unmeasured, and on the one family
    benchmarked the arm it picked won nothing. It used to be applied whenever no
    --strategy was given, and recorded exactly like a declaration. Now it is
    shown with that caveat, and an undeclared task is recorded as "undeclared":
    no model roles, nothing any reader can take for solo or for the proposal."""
    import execution_strategy

    proposal = execution_strategy.propose(
        task_file.read_text(encoding="utf-8-sig"),
        oracle_verdict=plan["verdict"],
        risk=getattr(args, "risk", "medium"),
        # What COUNTS, not what exists: repo tests with no baseline, or a red one,
        # must not argue for solo as if they were a rank-4 oracle.
        available_sources=[s["source"] for s in plan["sources"]
                           if s.get("counts_as_oracle", s["available"])])

    if declared:
        record = declared
        record["origin"] = "declared by you"
        if _below_floor(record["strategy"], proposal):
            record["below_floor"] = True
    else:
        record = execution_strategy.undeclared(proposal, args.risk)
    record["proposal"] = proposal
    record["task_id"] = lock["task_id"]
    (context.agentic / "execution-strategy.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8")
    _say_strategy(record, proposal, context)


def _say_prepared(context: Context, plan: dict, task_file: Path, lock: dict) -> int:
    """The Next list after a prepared task, and what --json concludes."""
    try:
        suite = load(context.suite) if context.suite.exists() else None
    except (ValueError, OSError):
        suite = {}
    steps = next_steps(context, plan, suite)
    files = {"task": task_file, "appendix": context.agentic / "agent_prompt_appendix.txt",
             "task_lock": context.agentic / TASK_LOCK, "oracle_plan": context.agentic / "oracle-plan.json",
             "execution_strategy": context.agentic / "execution-strategy.json",
             "enforcement": context.agentic / "enforcement.json",
             "check_suite": context.suite if suite is not None else None}
    # Only files this pack holds (an advisory pack has no enforcement.json).
    files = {key: path for key, path in files.items() if path is not None and Path(path).exists()}
    first_command = next((step["command"] for step in steps if step.get("command")), None)
    if suite is None and advisory_pack(context):
        _say_advisory(context, steps)
        conclude("prepared-without-suite", first_command, files, task_id=lock["task_id"],
                 mode=_routed_mode(context), advisory=True, next_steps=steps, oracle_verdict=plan.get("verdict"))
        return EXIT_OK
    if suite is None:
        say(f"\nPrepared WITHOUT a check suite: "
            f"{lite_hint(context, 'no check-suite.json was written; see the notice above.')}", YELLOW)
        say("  Only the pre-submit gate applies to this task. Next:")
        say_steps(steps)
        conclude("prepared-without-suite", first_command, files, task_id=lock["task_id"],
               mode=_routed_mode(context), next_steps=steps, oracle_verdict=plan.get("verdict"))
        return EXIT_OK
    # ONE ordered list: the prompt appendix, the oracle when the ORACLE PLAN says
    # to build it first, then the steps that earn a green (implement, the frozen
    # suite, the probe), the gate and --finish. It used to say "1. implement"
    # right under an ORACLE PLAN that said "build the oracle before any code", and
    # never named the appendix, the gate or --finish. Self-authored checks
    # (author, admit) measured no correctness lift (BENCHMARKS.md, Null 1): author
    # is deprecated and admit is opt in (keep review 2026-10-03), so neither is
    # named here at all.
    say("\nPrepared. Next:", GREEN)
    say_steps(steps)
    repo_tests = (suite or {}).get("repo_tests") or {}
    if repo_tests.get("notice"):
        # prepare_context printed the full NO REPO-TESTS CHECK notice above.
        again = awbp_command(context, "task", raw='"<text>"')
        say(f"  This suite has no repo-tests check (NO REPO-TESTS CHECK above): fix the repository's suite or "
            f"re-run awbp init ({awbp_command(context, 'init')}) as it says, then start the task again to "
            f"freeze it ({awbp_command(context, 'task', '--finish')}, then {again}).", YELLOW)
    conclude("prepared", first_command, files, task_id=lock["task_id"], mode=_routed_mode(context),
           next_steps=steps, oracle_verdict=plan.get("verdict"),
           repo_tests_notice=repo_tests.get("notice"))
    return EXIT_OK


def _say_advisory(context: Context, steps: list[dict]) -> None:
    """The Next list of an ADVISORY task, and the way to a full pack if it needs a change after all."""
    say("\nPrepared an ADVISORY (read-only) task: the router judged it a question to answer from the code, "
        "not a change to make, so no requirement ledger, check suite, baseline snapshot or pre-submit gate "
        "was written. Next:", YELLOW)
    say_steps(steps)
    commands = lite_next(context) or []
    if len(commands) == 2:
        say(f"  If it needs a change after all, finish it and start it again with --force-mode standard for the "
            f"full pack:  {commands[0]}  then  {commands[1]}", DIM)


def _routed_mode(context: Context) -> str | None:
    try:
        return load(context.agentic / "mode-decision.json").get("mode")
    except (OSError, ValueError, AttributeError):
        return None


# Which awbp script builds an oracle from each source the ORACLE PLAN can name
# first. repo-tests needs none: it is frozen as the public-tests check.
ORACLE_BUILDERS = {"host": "host_rules.py", "data": "fact_ledger.py"}


def _oracle_step(context: Context, plan: dict | None, suite: dict | None) -> dict | None:
    """The ORACLE PLAN's advice as a step of the Next list, or None when it asks for nothing first."""
    plan = plan or {}
    strongest = plan.get("strongest_available") or []
    if plan.get("verdict") not in ("STRONG", "WORKABLE") or not strongest:
        return None
    source = strongest[0]
    if source == "repo-tests":
        if ((suite or {}).get("repo_tests") or {}).get("frozen"):
            return {"step": "oracle", "command": None,
                    "text": "the ORACLE PLAN's oracle (repo-tests) is already built: the repository's own tests "
                            "are frozen as the public-tests check, so there is nothing to build before you implement"}
        return None
    manifest = _manifest()
    if source == "diff-derived":
        entry = manifest.get("oracle_entry_point") or "awbp/oracle_cli.py"
        guide = manifest.get("oracle_guide")
        root = eg_paths.find_root(HERE)
        command = (eg_paths.join_command([sys.executable or "python", "-B", str(root / entry), "derive",
                                          "--repo", str(context.workspace)])
                   + " --before-ref <ref> --after-ref <ref> --output <pins.json> --capture <your capture command>")
        where = f" ({root / guide} says how to write the capture command)" if guide else ""
        return {"step": "oracle", "command": command,
                "text": f"before you implement, build the oracle from diff-derived, as the ORACLE PLAN says{where}"}
    script = ORACLE_BUILDERS.get(source)
    how = next((row.get("how") for row in plan.get("sources") or [] if row.get("source") == source), "")
    if script == "host_rules.py":
        command = _script_command(script, "--repo", str(context.workspace), "--discover")
    elif script:
        command = _script_command(script, "--demo")
    else:
        command = None
    return {"step": "oracle", "command": command,
            "text": f"before you implement, build the oracle from {source}, as the ORACLE PLAN says: {how}".rstrip(": ")}


def next_steps(context: Context, plan: dict | None, suite: dict | None) -> list[dict]:
    """The one ordered list of what to do after the task is prepared. Every step names
    only files and commands this task's pack has."""
    appendix = context.display(context.agentic / "agent_prompt_appendix.txt")
    if advisory_pack(context):
        # Nothing to implement, check, probe or gate: the pack holds none of them.
        return [{"step": "read", "command": None,
                 "text": f"read {appendix}: this task is advisory (read-only), so change no file"},
                {"step": "answer", "command": None,
                 "text": "answer from the code, naming the files and lines you read"},
                {"step": "finish", "label": "awbp task --finish", "command": awbp_command(context, "task", "--finish"),
                 "text": "marks the task finished; an advisory task has no check suite, probe or pre-submit "
                         "gate to report"}]
    steps: list[dict] = [{"step": "read", "command": None,
                          "text": f"read {appendix} (the rules this task runs under) before you implement anything"}]
    oracle = _oracle_step(context, plan, suite)
    if oracle:
        steps.append(oracle)
    steps.append({"step": "implement", "command": None, "text": "implement the change"})
    if suite is not None:
        steps.append({"step": "check", "label": "awbp check", "command": awbp_command(context, "check"),
                      "text": "run the frozen check suite until GREEN (the same run the gate makes)"})
        steps.append({"step": "probe", "label": "awbp probe", "command": awbp_command(context, "probe"),
                      "text": "after GREEN: revert each hunk of the change and see whether a check notices"})
    steps.append({"step": "gate", "label": "the pre-submit gate", "command": gate_command(context),
                  "text": "a FAIL blocks completion; a PASS on a change that is not empty finishes the task"})
    steps.append({"step": "finish", "label": "awbp task --finish", "command": awbp_command(context, "task", "--finish"),
                  "text": "prints the last probe and gate verdicts and marks the task finished"})
    return steps


def say_steps(steps: list[dict]) -> None:
    """Each step on its own numbered line; a command is always the runnable form."""
    for number, step in enumerate(steps, 1):
        if step.get("label"):
            say(f"  {number}. {step['label']}:  {step['command']}")
            say(f"     {step['text']}", DIM)
        elif step.get("command"):
            say(f"  {number}. {step['text']}:")
            say(f"     {step['command']}")
        else:
            say(f"  {number}. {step['text']}")


def lite_next(context: Context) -> list[str] | None:
    """In a task routed lite (no suite, no baseline): the two commands that get both, in
    order. `task "<text>"` alone is refused while the lite task is live (exit 3), so it
    is finished first."""
    decision = context.agentic / "mode-decision.json"
    mode = load(decision).get("mode") if decision.exists() else None
    if mode == "lite" and not context.suite.exists():
        return [awbp_command(context, "task", "--finish"),
                awbp_command(context, "task", raw=_TEXT + " --force-mode standard")]
    return None


def lite_hint(context: Context, default: str = "") -> str:
    """Why there is no suite or baseline, when the reason is the routed mode."""
    commands = lite_next(context)
    if commands and advisory_pack(context):
        return (f"this task was routed ADVISORY (read-only): it has no check suite, baseline snapshot or "
                f"pre-submit gate. If it needs a change after all, finish it and start it again with "
                f"--force-mode standard:  {commands[0]}  then  {commands[1]}")
    if commands:
        return (f"this task was routed 'lite', which freezes no check suite and takes no baseline "
                f"snapshot. For both, finish it and start it again with --force-mode standard:  "
                f"{commands[0]}  then  {commands[1]}")
    return default


def require_task_state(context: Context, path: Path, hint: str) -> None:
    """Stop when the task's suite or baseline (`path`) is missing. In a lite task the
    hint and next_command say what gets one (lite_next); otherwise `hint` is said and
    the next command starts a task."""
    commands = lite_next(context)
    context.require(path, lite_hint(context, hint),
                    commands[0] if commands else awbp_command(context, "task", raw=_TEXT), then=commands)


_TEXT = '"<text>"'


def _start_hint(context: Context, what: str = "") -> str:
    """'Run: <runnable task>' with an optional reason in brackets."""
    return f"Run:  {awbp_command(context, 'task', raw=_TEXT)}{'  first (' + what + ')' if what else ''}"


def cmd_author(context: Context, args: argparse.Namespace) -> int:
    """Emit the brief. No provider call: the caller decides who answers it.
    Deprecated: it works this release and says so first (AUTHOR_DEPRECATED)."""
    import check_authoring

    say(AUTHOR_DEPRECATED.format(admit=awbp_command(context, "admit", raw="<reply-file>")), YELLOW)
    touch_task(context)
    context.require(context.project, f"Run:  {awbp_command(context, 'init')}", awbp_command(context, "init"))
    context.require(context.task_file, _start_hint(context), awbp_command(context, "task", raw=_TEXT))
    detected = load(context.project)
    ledger = load(context.ledger) if context.ledger.exists() else {"requirements": []}
    existing = load(context.suite) if context.suite.exists() else None
    brief = check_authoring.build_brief(
        context.task_file.read_text(encoding="utf-8-sig"), context.workspace, ledger, detected,
        existing_suite=existing)
    target = context.agentic / "author-brief.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(brief, encoding="utf-8")
    say(f"Brief written: {target}", GREEN)
    say("\nHave a subagent with a CLEAN CONTEXT answer it. Clean context is the point: an author")
    say("that has read your reasoning inherits your assumptions about what 'done' means.")
    say("Save its raw reply to a file, then:")
    say(f"  {awbp_command(context, 'admit', raw='<that file>')}")
    return EXIT_OK


def cmd_admit(context: Context, args: argparse.Namespace) -> int:
    import check_authoring

    touch_task(context)
    require_task_state(context, context.baseline, _start_hint(context, "it snapshots the pre-change code"))
    detected = load(context.project)
    ledger = load(context.ledger) if context.ledger.exists() else {"requirements": []}
    response = Path(args.response).read_text(encoding="utf-8-sig")
    say("Running each proposed check against the PRE-CHANGE code ...", CYAN)
    result = check_authoring.author(
        "", lambda _prompt: response, context.baseline, context.agentic / "author-scratch",
        detected, ledger, max_calls=1)
    dump(context.agentic / "admission-report.json", result)

    round_one = result["rounds"][0] if result["rounds"] else {}
    if "error" in round_one:
        say(f"\nThe response could not be used: {round_one['error']}", RED)
        return 1
    say(f"\nadmitted {round_one.get('admitted', 0)} of {round_one.get('proposed', 0)} proposed checks", GREEN)
    for reason, colour in (("rejected", RED), ("suspicious", YELLOW)):
        for check_id in round_one.get(reason, []):
            say(f"  {reason}: {check_id}", colour)
    if not result["checks"]:
        say("\nNothing was admitted. A check that passes before the feature exists proves nothing.", YELLOW)
        say("Read .agentic/admission-report.json, fix the checks it rejected, and admit them again.", YELLOW)
        return 1

    suite = load(context.suite) if context.suite.exists() else {"schema_version": 1, "config": {}, "checks": []}
    try:
        merged = check_authoring.merge(suite, result, detected)
    except check_authoring.AuthoringError as error:
        say(f"\n{error}", RED)
        return 1
    check_authoring.materialize(result, context.workspace)
    dump(context.suite, merged)
    say(f"\nFrozen into {context.suite.name}: {len(merged['checks'])} checks total.", GREEN)
    coverage = result.get("requirement_coverage")
    if coverage and not coverage["complete"]:
        say(f"Still uncovered: {', '.join(coverage['uncovered_requirement_ids'])}", YELLOW)
        say("Write a test for each that fails on the old code and admit it the same way, or accept that they "
            "are unproven.", YELLOW)
    say(f"\nNext: implement, then  {awbp_command(context, 'check')}")
    return EXIT_OK


# ── the pack and the live awbp ────────────────────────────────────────────────
def _sha256(path: Path) -> str | None:
    import hashlib

    try:
        return hashlib.sha256(path.read_bytes()).hexdigest().lower()
    except OSError:
        return None


def pack_skew(context: Context) -> tuple[list[str], dict]:
    """Plain warnings when the task pack and the live awbp differ, and the facts.

    `awbp check` and the gate run the module copies frozen into .agentic when the
    task started; `awbp probe` runs the live awbp. A fix to harness_checks used to
    reach probe at once and check only after a new task, with nothing saying so.
    enforcement.json's `pack` stamp (release + each copy's sha256) also shows a
    copy edited after the task started."""
    import prepare_context

    warnings: list[str] = []
    stamp = {}
    try:
        stamp = load(context.agentic / "enforcement.json").get("pack") or {}
    except (OSError, ValueError, AttributeError):
        stamp = {}
    stamped = stamp.get("modules") if isinstance(stamp.get("modules"), dict) else {}
    changed_live, edited_copy, missing = [], [], []
    for name in prepare_context.PACK_MODULES:
        copy = context.agentic / name
        copy_sha = _sha256(copy) if copy.is_file() else None
        if name in stamped and copy_sha is None:
            missing.append(name)
        if copy_sha is None:
            continue
        if name in stamped and str(stamped[name]).lower() != copy_sha:
            edited_copy.append(name)
        live_sha = _sha256(HERE / name)
        if live_sha and live_sha != (str(stamped[name]).lower() if name in stamped else copy_sha):
            changed_live.append(name)
    live_release, pack_release = release(), stamp.get("release")
    again = (f"{awbp_command(context, 'task', '--finish')}, then {awbp_command(context, 'task', raw=_TEXT)}")
    if changed_live or (pack_release and pack_release != live_release):
        which = f" and these modules changed: {', '.join(changed_live)}" if changed_live else ""
        written = f"release {pack_release}" if pack_release else "an awbp that recorded no release"
        warnings.append(f"NOTE - this task's pack was written by {written}; the live awbp is release "
                        f"{live_release}{which}. The check and the gate run the copies frozen into .agentic when "
                        f"the task started, while the probe runs the live awbp, so the two can judge the same code "
                        f"differently. To run everything on the live code, start the task again: {again}")
    if edited_copy:
        warnings.append(f"WARNING - the pack's own copy of {', '.join(edited_copy)} differs from the one written "
                        f"when the task started (.agentic/enforcement.json, pack.modules): something edited it, and "
                        f"the check and the gate run that copy. Restore it by starting the task again: {again}")
    if missing:
        warnings.append(f"WARNING - the pack is missing {', '.join(missing)}, which it had when the task started. "
                        f"Start the task again: {again}")
    return warnings, {"pack_release": pack_release, "live_release": live_release, "changed_live": changed_live,
                      "edited_copy": edited_copy, "missing": missing}


def _say_skew(context: Context) -> dict:
    try:
        warnings, facts = pack_skew(context)
    except Exception as error:  # noqa: BLE001 - a skew report must never break check or probe
        return {"unavailable": f"{type(error).__name__}: {error}"}
    for warning in warnings:
        say(warning, YELLOW)
    facts["warnings"] = warnings
    return facts


# The one remedy for a symbol-sweep failure, said where the failure is shown
# (the appendix used to be the only place that named consumer_inspections).
def sweep_remedy(context: "Context | None", path: str = "<file>") -> str:
    """The remedy for a symbol-sweep row whose reason lacks the pack's CONSUMER_REMEDY: the
    runnable `evidence inspected` command (never a hand edit of evidence.json, owner request E1)."""
    return ("a consumer file flagged by the symbol sweep must be updated, or, after you have actually read it, "
            f"recorded as inspected with a note:  {evidence_inspected_command(context, path)}")


def cmd_check(context: Context, args: argparse.Namespace) -> int:
    touch_task(context)
    start = awbp_command(context, "task", raw=_TEXT)
    require_task_state(context, context.suite, f"No frozen check suite. Run:  {start}")
    loop = subprocess.run([sys.executable, "-B", str(context.agentic / "verification_loop.py"), "step",
                           "--suite", str(context.suite), "--workspace", str(context.workspace)],
                          stdout=_child_stdout()).returncode
    # verification_loop.py's own codes, mapped onto awbp's one table.
    code = LOOP_EXIT_TO_AWBP.get(loop, EXIT_RED)
    feedback_path = context.agentic / "loop-feedback.json"
    try:
        feedback = load(feedback_path) if loop in (0, 1, 2) else {}
    except (OSError, ValueError):
        feedback = {}
    failures = [row for row in (feedback.get("failures") or []) if isinstance(row, dict)]
    files = {"check_suite": context.suite, "loop_feedback": feedback_path,
             "loop_report": context.agentic / "loop-report.json", "loop_state": context.agentic / "loop-state.json"}
    check_cmd, probe_cmd = awbp_command(context, "check"), awbp_command(context, "probe")
    if loop == 0:
        say(f"GREEN - every independent check passes. Next:  {probe_cmd}", GREEN)
        conclude("green", probe_cmd, files)
    elif loop == 1:
        say(f"RED - fix the causes in .agentic/loop-feedback.json, then:  {check_cmd}", YELLOW)
        for row in failures[:8]:
            first = (row.get("failures") or [""])[0]
            first = first.get("reason") or first if isinstance(first, dict) else first
            say(f"  {row.get('check_id')} [{row.get('kind')}]: {str(first)[:600]}", YELLOW)
            if row.get("kind") == "symbol-sweep" and "consumer_inspections" not in json.dumps(row):
                named = next((str(item.get("path")) for item in row.get("failures") or []
                              if isinstance(item, dict) and item.get("path")), "<file>")
                say(f"    remedy: {sweep_remedy(context, named)}", DIM)
        conclude("red", check_cmd, files, failing=[row.get("check_id") for row in failures])
    elif loop == 2:
        say("STOPPED - iteration budget or no progress. Escalate to a human; do not weaken checks.", RED)
        conclude("stopped", None, files, failing=[row.get("check_id") for row in failures])
    elif loop == 3:
        # verification_loop.py defines 3, and only 3, as an integrity failure.
        say("Suite integrity failure - the frozen checks were modified.", RED)
        conclude("integrity-failure", None, files)
    else:
        # Anything else is a crash or an exit the loop does not define. Calling it
        # tampering sends the agent to restore frozen files nobody changed.
        say(f"UNEXPECTED EXIT {loop} - the check step crashed or exited with a code it does not "
            "define. This is NOT a proven integrity failure; read the output above.", RED)
        conclude("unexpected-exit", check_cmd, files)
    _RESULT.setdefault("detail", {}).update(loop_exit=loop, pack=_say_skew(context))
    return code


def cmd_probe(context: Context, args: argparse.Namespace) -> int:
    touch_task(context)
    start = awbp_command(context, "task", raw=_TEXT)
    require_task_state(context, context.baseline, f"No baseline snapshot. Run:  {start}")
    say("Reverting each hunk of your change to see whether any check notices ...", CYAN)
    report_path = context.agentic / PROBE_REPORT
    try:
        report_path.unlink()      # a crashed probe must not leave the previous verdict looking current
    except OSError:
        pass
    code = run_step("necessity_probe.py", [
        "--suite", str(context.suite), "--baseline", str(context.baseline),
        "--workspace", str(context.workspace), "--output", str(report_path),
        "--max-hunks", str(getattr(args, "max_hunks", 40))])
    probe_cmd = awbp_command(context, "probe")
    files = {"probe_report": report_path, "check_suite": context.suite, "baseline": context.baseline}
    try:
        report = load(report_path)
    except (OSError, ValueError):
        say(f"The probe step exited {code} and wrote no readable report ({context.display(report_path)}): "
            f"read the output above.", RED)
        conclude("probe-failed", probe_cmd, files, step_exit=code)
        return EXIT_RED
    code = EXIT_OK if code == 0 else EXIT_RED
    judged = probe_verdict(report)
    # NOT EARNED: add a test that fails without the uncovered hunk, then probe again.
    # CANNOT PROBE: the suite has no behavioural check, so one must be added to the
    # frozen suite, which only admit does (author is deprecated: AUTHOR_DEPRECATED).
    next_after = {"EARNED": gate_command(context), "NOT EARNED": probe_cmd,
                  "CANNOT PROBE": awbp_command(context, "admit", raw="<reply-file>"),
                  "EARNED FOR THE PROBED HUNKS ONLY": awbp_command(
                      context, "probe", "--max-hunks", str(judged["substantive"]))}
    conclude(judged["verdict"], next_after.get(judged["verdict"]), files,
             **{k: judged[k] for k in ("necessary", "substantive", "probed", "uncovered_ids", "unjudged",
                                       "truncated", "counts")},
             remedy=not_earned_remedy(context, report) if judged["verdict"] == "NOT EARNED" else None)
    probed, substantive = report.get("hunks_probed", 0), report.get("hunks_substantive", 0)
    unprobed_note = (f"Only the first {probed} of {substantive} substantive hunks were probed; the other "
                     f"{substantive - probed} were NOT probed and are unproven. "
                     f"Probe them all:  {awbp_command(context, 'probe', '--max-hunks', str(substantive))}")
    # EARNED needs at least one hunk shown necessary and none uncovered; a hunk
    # whose revert leaves a .py file unparseable is judged neither way
    # (inconclusive-structural). So an EARNED line states that count whenever it
    # is not zero, rather than claim every hunk is necessary.
    necessary = report.get("necessary", 0)
    unjudged = report.get("inconclusive_structural", 0)
    unjudged_note = (f"{unjudged} could not be judged because reverting {'it' if unjudged == 1 else 'them'} "
                     f"leaves the file unparseable (.agentic/necessity-report.json)")
    if report.get("nothing_to_probe"):
        # Distinguished from NOT EARNED on purpose: nothing is wrong with the
        # change, there is nothing in it a check could need. Collapsing the two
        # would teach the reader that an empty diff is a failing diff, which is a
        # different lie. It fires whenever NO hunk is substantive, not only on an
        # empty diff: files the check suite owns are not probed at all, and a hunk
        # of only blank, comment or import lines is never substantive.
        total = report.get("hunks_total", 0)
        if total and report.get("check_addition_hunks"):
            # The report words it (necessity_probe): the hunks are in test files, counted as
            # check additions, and no product code changed. One source for that sentence.
            say(str(report.get("summary") or "NOTHING TO PROBE - the change holds only hunks in test files, "
                    "counted as check additions, and no product code."), YELLOW)
        elif total:
            say(f"NOTHING TO PROBE - no hunk of the change is substantive: {total} changed, each holding "
                f"only blank lines, comment lines (#, //, /*, *, --, or a triple quote) or import lines.", YELLOW)
        else:
            say("NOTHING TO PROBE - no line of any file the probe reads differs from the baseline (it "
                "skips .agentic, tool folders, git-ignored and .env files, .pyc/.pdf/.png files and the "
                "check suite's own files).", YELLOW)
        say("It says this whenever no hunk is substantive: an empty change, a change of only comments, "
            "blank lines or imports, a change only to test files (check additions), or a change only to "
            "files the check suite owns.", YELLOW)
        say("This is not a pass. 'Is the green earned' has no answer when nothing a check could "
            "need was changed.", YELLOW)
    elif report.get("problem"):
        # The probe refused to run, so no hunk was judged. "NOT EARNED - some hunks
        # are covered by no check" pointed at hunks nobody had reverted.
        say(f"CANNOT PROBE - {report['problem']}.", YELLOW)
        say(f"Only an acceptance, differential or property check can say whether a hunk is needed. Add one to "
            f"the frozen suite: write it as a test that fails on the old code, then admit it "
            f"({awbp_command(context, 'admit', raw='<reply-file>')}); then probe again:  {probe_cmd}", YELLOW)
    elif code == 0 and report.get("truncated"):
        # A partial probe is not called EARNED without the caveat in the same line.
        if unjudged:
            say(f"EARNED FOR THE PROBED HUNKS ONLY - {probed} of {substantive} substantive hunks were "
                f"probed: {necessary} of those {'is' if necessary == 1 else 'are'} necessary for a check; "
                f"{unjudged_note}.", YELLOW)
        else:
            say(f"EARNED FOR THE PROBED HUNKS ONLY - {probed} of {substantive} substantive hunks were "
                f"probed and each is necessary for at least one check.", YELLOW)
        say(unprobed_note, YELLOW)
    elif code == 0:
        # EARNED always states its counts: "every hunk" read as a claim nobody had counted.
        if unjudged:
            say(f"EARNED - {necessary} of {substantive} substantive hunks are necessary for a check; "
                f"{unjudged_note}.", GREEN)
        else:
            say(f"EARNED - {necessary} of {substantive} substantive hunks are necessary for at least one check.",
                GREEN)
        say(f"Next, the pre-submit gate:  {gate_command(context)}", DIM)
    elif judged["verdict"] == "INCONCLUSIVE":
        # Every probed revert broke the file's syntax: the reds say nothing about
        # coverage, and no hunk was shown necessary. Neither EARNED nor NOT EARNED.
        say(f"INCONCLUSIVE - no hunk was shown necessary: all {report.get('inconclusive_structural', 0)} "
            f"probed reverts left the file unparseable, so no check's verdict says anything about "
            f"coverage (.agentic/necessity-report.json).", YELLOW)
        if report.get("truncated"):
            say(unprobed_note, YELLOW)
    else:
        # The counts and the hunk ids in the line itself: "some hunks are covered by
        # no check" named none of them, and only the report file said which. The
        # report's own summary and remedy when it has them (one source); awbp's
        # composed line only for a report that predates them.
        if report.get("summary"):
            say(f"{judged['summary']} (.agentic/necessity-report.json)", YELLOW)
        else:
            say(f"NOT EARNED - {judged['counts']} (.agentic/necessity-report.json).", YELLOW)
        say(not_earned_remedy(context, report), YELLOW)
        if report.get("truncated"):
            say(unprobed_note, YELLOW)
    _RESULT.setdefault("detail", {}).update(pack=_say_skew(context))
    return code


def cmd_adversary(context: Context, args: argparse.Namespace) -> int:
    import check_adversary
    import necessity_probe

    touch_task(context)
    start = awbp_command(context, "task", raw=_TEXT)
    require_task_state(context, context.suite, f"No frozen check suite. Run:  {start}")
    suite = load(context.suite)
    if not args.response:
        sources = {}
        for check in suite.get("checks", []):
            script = check.get("script")
            path = context.workspace / script if script else None
            if path and path.is_file():
                sources[script] = path.read_text(encoding="utf-8-sig")
        # The adversary gets each writable file's CURRENT CONTENT, not just its
        # name: given names only it rewrites from scratch, drops unrelated code,
        # and dies on an existing test -- which we would then misread as our
        # checks being strong.
        interface = {}
        for rel in sorted(necessity_probe.changed_files(
                context.baseline, context.workspace,
                exclude=necessity_probe.suite_owned_paths(suite, context.workspace))):
            path = context.workspace / rel
            interface[rel] = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        brief = check_adversary.build_brief(
            context.task_file.read_text(encoding="utf-8-sig"), suite, sources, interface)
        target = context.agentic / "adversary-brief.md"
        target.write_text(brief, encoding="utf-8")
        say(f"Brief written: {target}", GREEN)
        say("\nHave a subagent try to DEFEAT your checks. Save its raw reply, then:")
        say(f"  {awbp_command(context, 'adversary', raw='<that file>')}")
        return EXIT_OK

    response = Path(args.response).read_text(encoding="utf-8-sig")
    say("Running the attack against the frozen checks ...", CYAN)
    result = check_adversary.attack("", lambda _prompt: response, suite, context.baseline,
                                    context.workspace, context.agentic / "adversary-scratch")
    dump(context.agentic / "adversary-report.json", result)
    verdict = result["verdict"]
    if verdict == "checks-held":
        say("\nCHECKS HELD - the frozen suite caught the attack.", GREEN)
        say(f"  caught by: {', '.join(result['failed_checks'])}", DIM)
        say("  Read that list before taking comfort in it: if the attack died on a check that has", DIM)
        say("  nothing to do with this task, it failed by accident and proves little.", DIM)
        return 0
    if verdict == "suite-defeated":
        say("\nSUITE DEFEATED - your checks are green on an implementation that provably behaves", RED)
        say("differently from yours. At most one of them is right, and the checks cannot tell.", RED)
        say(f"  {result['reason']}", DIM)
        say(f"Add a check that pins the difference, then run the suite again:  {awbp_command(context, 'check')}",
            YELLOW)
        return EXIT_RED
    if verdict == "no-divergence":
        say("\nNO HOLE DEMONSTRATED - the attack passes, but nothing observable separates it", YELLOW)
        say("from your implementation, so there is nothing to fix.", YELLOW)
        return 0
    say(f"\nINCONCLUSIVE - {result['reason']}", YELLOW)
    say("An attack that could not be run is not an attack your checks defeated.", DIM)
    return 0


def _status_task(context: Context) -> dict | None:
    """Print the task and its strategy AS THEY ARE, before this command refreshes
    anything: reading after the refresh always showed 'live, last activity now'."""
    import execution_strategy

    previous = previous_task(context)
    if previous is None:
        say("task          none")
    else:
        last = _parse_time(previous.get("last_activity"))
        idle = (f", idle {max(0.0, (_now() - last).total_seconds()) / 3600:.1f} h of {idle_hours():g} h"
                if last and previous["state"] != "finished" else "")
        say(f"task          {previous['task_id']}  {previous['state']}  "
            f"(started {previous.get('started_at') or 'unknown'}, "
            f"last activity {previous.get('last_activity') or 'unknown'}{idle})")
        if previous["state"] == "abandoned":
            say("              the next task started here archives it; status does not revive it", DIM)
        unfinished = (previous.get("why") or "").partition("; ")[2] if previous["state"] == "live" else ""
        if unfinished:
            say(f"              {unfinished}", DIM)
    strategy_file = context.agentic / "execution-strategy.json"
    if previous is None or not strategy_file.is_file():
        return previous
    try:
        record = load(strategy_file)
    except (ValueError, OSError):
        say("strategy      unreadable (.agentic/execution-strategy.json)", YELLOW)
        return previous
    if execution_strategy.is_declared(record):
        say(f"strategy      {record['strategy']} (declared)")
        previous["strategy"] = record["strategy"]
    else:
        proposed = (record.get("proposal") or {}).get("proposed")
        say(f"strategy      undeclared{f' (proposal {proposed}, advice only)' if proposed else ''}"
            f" - declare:  {declare_command(context)}", YELLOW)
        previous["strategy"] = "undeclared"
        legacy = execution_strategy.legacy_note(record)
        if legacy:
            say(f"              {legacy}", YELLOW)
    return previous


def _last_check(context: Context) -> str | None:
    try:
        feedback = load(context.agentic / "loop-feedback.json")
    except (OSError, ValueError):
        return None
    failing = [str(row.get("check_id")) for row in feedback.get("failures") or [] if isinstance(row, dict)]
    return (f"{feedback.get('verdict')} (iteration {feedback.get('iteration')} of {feedback.get('max_iterations')}"
            f"{'; failing: ' + ', '.join(failing) if failing else ''})")


def cmd_status(context: Context, args: argparse.Namespace) -> int:
    if not context.project.exists():
        init = awbp_command(context, "init")
        say(f"not initialised - run:  {init}", YELLOW)
        conclude("not-initialised", init, {"project": context.project})
        return EXIT_USAGE
    import project_detect

    project = load(context.project)
    say(f"workspace     {context.workspace}")
    # Truncated, for the same reason `init` truncates it: on a repo whose runner
    # takes explicit paths the command IS every test file, and `status` exists to
    # be read at a glance. Fixed in init first and missed here, which is why the
    # rule is now in one helper.
    say(f"test command  {_short_command(project_detect.test_command(project))}")
    say(f"evidence      {project_detect.test_evidence(project)}")
    previous = _status_task(context)
    if previous and previous["state"] == "live":
        # Only a live task counts status as activity: an abandoned one is not revived.
        touch_task(context)
    checks = []
    if context.suite.exists():
        suite = load(context.suite)
        checks = [{"id": check.get("id"), "kind": check.get("kind")} for check in suite.get("checks", [])]
        say(f"frozen suite  {len(checks)} checks")
        for check in checks:
            say(f"  {check['id']}  [{check['kind']}]", DIM)
    else:
        # A live task refuses `task "<text>"` (exit 3): in a live lite task, say what gets a suite.
        start = f"run:  {awbp_command(context, 'task', raw=_TEXT)}"
        say(f"frozen suite  none - {lite_hint(context, start) if previous and previous['state'] == 'live' else start}")
    # The last verdicts, as awbp task --finish reads them.
    last_check = _last_check(context)
    verdicts = task_verdicts(context) if previous else None
    if last_check:
        say(f"last check    {last_check}")
    if verdicts:
        say(f"last probe    {verdicts['probe']['line']}")
        say(f"last gate     {verdicts['gate']['line']}")
    if previous is None:
        state, next_command = "no-task", awbp_command(context, "task", raw=_TEXT)
    elif previous["state"] == "live":
        state = "live"
        if advisory_pack(context):
            next_command = awbp_command(context, "task", "--finish")   # no gate in an advisory pack
        elif not context.suite.exists():
            next_command = gate_command(context)
        elif not last_check or not last_check.startswith("green"):
            next_command = awbp_command(context, "check")
        elif verdicts and verdicts["probe"].get("verdict") != "EARNED":
            next_command = awbp_command(context, "probe")
        elif verdicts and verdicts["gate"].get("verdict") != "PASS":
            next_command = gate_command(context)
        else:
            next_command = awbp_command(context, "task", "--finish")
    else:
        state, next_command = previous["state"], awbp_command(context, "task", raw=_TEXT)
    conclude(state, next_command,
             {"project": context.project, "task_lock": context.agentic / TASK_LOCK,
              "check_suite": context.suite if context.suite.exists() else None,
              "loop_feedback": context.agentic / "loop-feedback.json",
              "probe_report": context.agentic / PROBE_REPORT, "gate_result": context.agentic / GATE_RESULT},
             task_id=(previous or {}).get("task_id"), task_state=(previous or {}).get("state"),
             last_activity=(previous or {}).get("last_activity"), strategy=(previous or {}).get("strategy"),
             checks=checks, last_check=last_check,
             probe=(verdicts or {}).get("probe"), gate=(verdicts or {}).get("gate"))
    return EXIT_OK


def cmd_demo(context: Context, args: argparse.Namespace) -> int:
    """The shop window. Runs against the shipped fixture, never the user's repo.

    --json passes through to demo.py: its own --json result becomes `detail` of
    awbp's one object, and its prose goes to stderr with every other human line."""
    import demo as demo_module
    import io

    if not JSON_MODE:
        return demo_module.main([])
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        code = demo_module.main(["--json"])
    text = captured.getvalue()
    start = text.rfind("\n{")          # demo.py prints its JSON object last, indented
    try:
        result = json.loads(text[start + 1:]) if start >= 0 else None
    except ValueError:
        result = None
    say(text[:start + 1].rstrip("\n") if isinstance(result, dict) else text.rstrip("\n"))
    if not isinstance(result, dict):
        conclude("refused-to-grade" if code else "error", None, error="the demo printed no result; read the output")
        return code or EXIT_RED
    conclude("demonstrated", awbp_command(context, "init"), **result)
    return code


def cmd_support(context: Context, args: argparse.Namespace) -> int:
    """Emit the briefs for the DECLARED support roles, so the driving agent can
    dispatch them as subagents. Until this command existed nothing turned the
    strategy record into anything a session could actually run, which made
    `reviewed` a label rather than a mechanism. No provider call happens here."""
    import execution_strategy
    import support_briefs

    touch_task(context)
    strategy_file = context.agentic / "execution-strategy.json"
    context.require(strategy_file, _start_hint(context, "it records the strategy"),
                    awbp_command(context, "task", raw=_TEXT))
    record = load(strategy_file)
    if not execution_strategy.is_declared(record):
        # Undeclared is not solo, and the proposal is not a declaration: briefing
        # the proposal's roles would apply it by the back door.
        proposed = (record.get("proposal") or {}).get("proposed")
        say("This task's strategy is undeclared, so there are no support roles to brief "
            "(undeclared is not solo).", YELLOW)
        legacy = execution_strategy.legacy_note(record)
        if legacy:
            say(f"  {legacy}", YELLOW)
        if proposed:
            say(f"  The environment's proposal was {proposed}: advice only, it was not applied.", DIM)
        say(f"  Declare one:  {declare_command(context)}", YELLOW)
        return EXIT_USAGE
    task_text = context.task_file.read_text(encoding="utf-8-sig") if context.task_file.exists() else ""
    emitted = support_briefs.emit(record, task_text, context.agentic)
    if not emitted:
        say(f"Strategy is {record['strategy']!r}: no support roles are declared, so there is nothing "
            f"to brief.", YELLOW)
        return 0
    say(f"Support briefs for strategy {record['strategy']!r}:", GREEN)
    for role, model, name in emitted:
        say(f"  {role:<11} -> spawn a {model} subagent with .agentic/{name}", CYAN)
    say("Save each response to a file; reviewer findings are evidence to resolve,", DIM)
    say("not decoration.", DIM)
    return 0


def cmd_facts(context: Context, args: argparse.Namespace) -> int:
    import facts_store
    from datetime import datetime, timezone
    store = facts_store.store_for(context.workspace)
    if args.close:
        ok = store.close(args.close, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        say(f"{'closed' if ok else 'NOT FOUND'}: {args.close}", GREEN if ok else RED)
        return EXIT_OK if ok else EXIT_RED
    say(store.render())
    return EXIT_OK


# ── awbp evidence: evidence is recorded by a command, never by hand ─────────────
# Owner request E1 (2026-09-29). The sweep's remedy, the gate's advice for an unproven
# requirement, the pack appendix and START-HERE all told the agent to hand-write
# .agentic/evidence.json, and the hand-written file is where the mistakes were: a bare
# path for an inspection, a trailing comma, a second row for the same requirement, a
# "verified" row whose command had never been run. This command checks what it records
# (the path exists in the workspace, the note is not empty, the requirement id is in the
# ledger, the command exits 0 now), keeps every other key, replaces the row for the same
# path or id, writes atomically, and only for a LIVE task (the rule declare and
# --state-lives-in use: recording for a finished task would make it live again).
EVIDENCE_FILE = "evidence.json"
_NOTE = '"<what you checked in it>"'
_PROOF = '"<a command that fails without your change>"'


def evidence_inspected_command(context: "Context | None", path: str = "<file>") -> str:
    """The runnable `awbp evidence inspected <path> --note "<...>"`."""
    return awbp_command(context, "evidence", "inspected", path, raw=f"--note {_NOTE}")


def evidence_requirement_command(context: "Context | None", rid: str = "<id>") -> str:
    """The runnable `awbp evidence requirement <id> --command "<...>"`."""
    return awbp_command(context, "evidence", "requirement", rid, raw=f"--command {_PROOF}")


def cmd_evidence(context: Context, args: argparse.Namespace) -> int:
    """`awbp evidence inspected|requirement|ambiguity|run|done|list`: record, or list, what evidence.json holds,
    so no agent edits it by hand."""
    if args.evidence_action == "list":
        return _evidence_list(context)
    start = awbp_command(context, "task", raw=_TEXT)
    if read_lock(context) is None and not context.task_file.exists():
        say(f"No task here to record evidence for. Start one:  {start}", RED)
        conclude("missing-prerequisite", start, missing="a live task")
        return EXIT_USAGE
    if not _answer_for_live_task(context, start):
        say("Evidence is recorded only for a live task: recording it for this one would make it live again.", DIM)
        return EXIT_USAGE
    current = _read_evidence(context)
    if current is None:
        return EXIT_USAGE
    handlers = {"inspected": _record_inspection, "requirement": _record_requirement, "ambiguity": _record_ambiguity,
                "run": _record_run, "done": _record_done, "approval": _record_approval,
                "verification": _record_verification}
    return handlers[args.evidence_action](context, args, current)


def _read_evidence(context: Context) -> dict | None:
    """evidence.json as it is ({} when absent), or None after saying why it cannot be kept."""
    import harness_checks

    target = context.agentic / EVIDENCE_FILE
    if not target.exists():
        return {}
    data, problems = harness_checks.load_evidence(target)
    if problems:
        say(f"{context.display(target)} cannot be updated without losing what it holds: " + "; ".join(problems), RED)
        say("Fix the file (or move it aside), then run this command again.", DIM)
        conclude("usage", None, {"evidence": target}, error="evidence.json is malformed", problems=problems)
        return None
    return data


def _write_evidence(context: Context, data: dict) -> Path | None:
    """Write evidence.json atomically (a temporary file in .agentic, then a rename), only
    when the result passes evidence_shape_problems. None after saying why not."""
    import harness_checks
    import tempfile

    problems = harness_checks.evidence_shape_problems(data)
    target = context.agentic / EVIDENCE_FILE
    if problems:
        say("Nothing written: the result would not have the shape check and the gate read: " + "; ".join(problems), RED)
        conclude("usage", None, error="the result has the wrong shape", problems=problems)
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".evidence-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    return target


def _upsert(rows: object, key: str, value: str, row: dict) -> tuple[list, bool]:
    """`rows` with the row whose `key` is `value` replaced in place by `row` (the first one;
    any later duplicate dropped), or `row` appended. Returns (rows, replaced)."""
    kept, replaced = [], False
    for existing in rows if isinstance(rows, list) else []:
        if isinstance(existing, dict) and existing.get(key) == value:
            if not replaced:
                kept.append(row)
            replaced = True
            continue
        kept.append(existing)
    if not replaced:
        kept.append(row)
    return kept, replaced


def _record_inspection(context: Context, args: argparse.Namespace, current: dict) -> int:
    note = (args.note or "").strip()
    given = Path(args.path)
    full = given if given.is_absolute() else context.workspace / given
    if not _inside_workspace(context, full):
        say(f"{args.path} is outside the workspace {context.workspace}: only a file in it can be a consumer.", RED)
        conclude("usage", evidence_inspected_command(context), error="the path is outside the workspace")
        return EXIT_USAGE
    if not full.is_file():
        say(f"No file {args.path} in the workspace. Give the path the symbol sweep named, relative to the "
            f"repository:  {evidence_inspected_command(context)}", RED)
        conclude("usage", evidence_inspected_command(context), error="no such file in the workspace")
        return EXIT_USAGE
    rel = full.resolve().relative_to(context.workspace).as_posix()
    if not note:
        say(f"Say what you checked in {rel}: an empty note does not count.  "
            f"{evidence_inspected_command(context, rel)}", RED)
        conclude("usage", evidence_inspected_command(context, rel), error="an empty --note")
        return EXIT_USAGE
    current["consumer_inspections"], replaced = _upsert(current.get("consumer_inspections"), "path", rel,
                                                        {"path": rel, "note": note})
    target = _write_evidence(context, current)
    if target is None:
        return EXIT_USAGE
    touch_task(context)
    next_command = awbp_command(context, "check")
    say(f"Recorded{' (replacing the earlier note)' if replaced else ''}: {rel} inspected: {note}", GREEN)
    say(f"Next:  {next_command}")
    conclude("recorded", next_command, {"evidence": target}, path=rel, note=note, replaced=replaced)
    return EXIT_OK


def _record_requirement(context: Context, args: argparse.Namespace, current: dict) -> int:
    if not context.ledger.exists():
        say(f"This task has no requirement ledger ({context.display(context.ledger)}). "
            f"{_start_hint(context)}", RED)
        conclude("missing-prerequisite", awbp_command(context, "task", raw=_TEXT), missing=context.ledger.name)
        return EXIT_USAGE
    rid = args.requirement_id
    ledger = {str(row["id"]): row for row in load(context.ledger).get("requirements") or []
              if isinstance(row, dict) and row.get("id")}
    if rid not in ledger:
        known = ", ".join(ledger) or "(none)"
        say(f"{rid} is not a requirement in {context.display(context.ledger)}. Its requirements: {known}", RED)
        conclude("usage", evidence_requirement_command(context, next(iter(ledger), "<id>")),
                 error="an unknown requirement id", requirements=list(ledger))
        return EXIT_USAGE
    existing = next((row for row in current.get("requirements") or []
                     if isinstance(row, dict) and row.get("requirement_id") == rid), None)
    if args.not_applicable is not None:
        reason = args.not_applicable.strip()
        if not reason:
            say(f"Say why {rid} does not apply: an empty reason does not count.", RED)
            conclude("usage", awbp_command(context, "evidence", "requirement", rid,
                                           raw='--not-applicable "<why>"'), error="an empty --not-applicable")
            return EXIT_USAGE
        row = {"requirement_id": rid, "status": "not_applicable", "reason": reason}
    else:
        items = _requirement_items(context, args, rid)
        if items is None:
            return EXIT_RED if _RESULT.get("verdict") == "red" else EXIT_USAGE
        # A verified row gathers one item per kind: a new record replaces the items of its
        # kinds and keeps the others (a requirement may need test AND documentation).
        kinds = {item["kind"] for item in items}
        kept = [item for item in (existing or {}).get("evidence") or []
                if (existing or {}).get("status") == "verified" and isinstance(item, dict)
                and item.get("kind") not in kinds]
        row = {"requirement_id": rid, "status": "verified", "evidence": kept + items}
    current["requirements"], replaced = _upsert(current.get("requirements"), "requirement_id", rid, row)
    target = _write_evidence(context, current)
    if target is None:
        return EXIT_USAGE
    touch_task(context)
    other = sorted(set(ledger[rid].get("evidence_required") or []) - {"behavior"} - set(
        item.get("kind") for item in row.get("evidence", [])))
    if other and row["status"] == "verified":
        say(f"The ledger also asks {rid} for evidence of kind {', '.join(other)}; the gate fails the row until "
            f"each is recorded:", YELLOW)
        for kind in other:
            say(f"  {_kind_command(context, rid, kind)}", YELLOW)
    next_command = _kind_command(context, rid, other[0]) if other and row["status"] == "verified" \
        else gate_command(context)
    what = "not applicable" if row["status"] == "not_applicable" else "verified by: " + "; ".join(
        f"{item.get('kind')} {item.get('command') or item.get('path')}" for item in row["evidence"])
    say(f"Recorded{' (updating the earlier row)' if replaced else ''}: {rid} {what}", GREEN)
    say(f"Next:  {next_command}")
    conclude("recorded", next_command, {"evidence": target}, requirement_id=rid, row=row, replaced=replaced,
             **({"other_kinds_required": other} if other and row["status"] == "verified" else {}))
    return EXIT_OK


def _run_kinds() -> set[str]:
    """The evidence kinds the gate re-runs as a command (pre_submit_gate._RUN_KINDS, the one source)."""
    try:
        from pre_submit_gate import _RUN_KINDS
    except ImportError:
        return {"test", "migration"}
    return set(_RUN_KINDS)


def _kind_command(context: Context, rid: str, kind: str) -> str:
    """The runnable command that records evidence of `kind` for `rid`."""
    if kind in _run_kinds():
        return awbp_command(context, "evidence", "requirement", rid, "--kind", kind, raw=f"--command {_PROOF}")
    return awbp_command(context, "evidence", "requirement", rid, "--kind", kind, raw='--path "<file>"')


def _workspace_path(context: Context, given: str, usage: str) -> str | None:
    """`given` as a workspace-relative posix path when it exists inside the workspace;
    otherwise None after saying why (exit 2, next command `usage`)."""
    full = Path(given) if Path(given).is_absolute() else context.workspace / given
    if not _inside_workspace(context, full):
        say(f"{given} is outside the workspace {context.workspace}.", RED)
        conclude("usage", usage, error="the path is outside the workspace")
        return None
    if not full.exists():
        say(f"No {given} in the workspace (give the path relative to the repository):  {usage}", RED)
        conclude("usage", usage, error="no such path in the workspace")
        return None
    return full.resolve().relative_to(context.workspace).as_posix()


def _run_now(context: Context, command: str, what: str, retry: str) -> bool:
    """Run `command` in the workspace now (harness_checks.run: the python3 rule the gate
    uses). True on exit 0; otherwise False after saying why (verdict red)."""
    import harness_checks

    say(f"Running, in {context.workspace}:  {command}", DIM)
    code, stdout, stderr = harness_checks.run(command, context.workspace)
    if code == 0:
        return True
    said = "did not finish" if code is None else f"exited {code}"
    tail = (stdout + stderr).strip()[-1500:]
    say(f"Not recorded: the command {said}. Only a command that passes now {what}.", RED)
    if tail:
        say(tail, DIM)
    conclude("red", retry, error=f"the command {said}", command=command, exit_code=code)
    return False


def _requirement_items(context: Context, args: argparse.Namespace, rid: str) -> list[dict] | None:
    """The evidence items `requirement --command` or `--path` records, or None after
    saying why not (usage, or red when the command failed)."""
    run_kinds = _run_kinds()
    if args.path is not None:
        kinds = list(dict.fromkeys(kind.strip() for kind in args.kind or []))
        usage = _kind_command(context, rid, next((k for k in kinds if k not in run_kinds), "documentation"))
        if not kinds or not all(kinds):
            say(f"Say what the file is evidence of:  {usage}", RED)
            conclude("usage", usage, error="--path without --kind")
            return None
        wrong = [kind for kind in kinds if kind in run_kinds or kind == "behavior"]
        if wrong:
            say(f"Kind {', '.join(wrong)} cannot be proven by a file: the gate re-runs "
                f"{' and '.join(sorted(run_kinds))} evidence as a command (--command), and behavior is proven "
                f"by that run.", RED)
            conclude("usage", _kind_command(context, rid, "test"), error="a file for a kind the gate re-runs")
            return None
        rel = _workspace_path(context, args.path, usage)
        if rel is None:
            return None
        return [{"kind": kind, "path": rel} for kind in kinds]
    command = (args.command or "").strip()
    if not command:
        say(f"Give the command that proves {rid}:  {evidence_requirement_command(context, rid)}", RED)
        conclude("usage", evidence_requirement_command(context, rid), error="an empty --command")
        return None
    kinds = list(dict.fromkeys(args.kind or ["test"]))
    wrong = [kind for kind in kinds if kind not in run_kinds]
    if wrong:
        say(f"The gate re-runs only {' and '.join(sorted(run_kinds))} evidence as a command; record kind "
            f"{', '.join(wrong)} with the file that shows it:  {_kind_command(context, rid, wrong[0])}", RED)
        conclude("usage", _kind_command(context, rid, wrong[0]), error="a command for a kind the gate does not re-run")
        return None
    if not _run_now(context, command, f"proves {rid}", evidence_requirement_command(context, rid)):
        return None
    return [{"kind": kind, "command": command, "exit_code": 0} for kind in kinds]


def _record_ambiguity(context: Context, args: argparse.Namespace, current: dict) -> int:
    """`evidence ambiguity <id> --resolution "<...>" --authority "<...>"`: resolve a
    material ambiguity from the ledger (ambiguity_resolutions)."""
    usage = awbp_command(context, "evidence", "ambiguity", args.ambiguity_id,
                         raw='--resolution "<what was decided>" --authority "<who decided it>"')
    ledger = load(context.ledger) if context.ledger.exists() else {}
    known = [str(row["id"]) for row in ledger.get("ambiguities") or [] if isinstance(row, dict) and row.get("id")]
    if args.ambiguity_id not in known:
        say(f"{args.ambiguity_id} is not an ambiguity in {context.display(context.ledger)}. Its ambiguities: "
            f"{', '.join(known) or '(none)'}", RED)
        conclude("usage", usage, error="an unknown ambiguity id", ambiguities=known)
        return EXIT_USAGE
    resolution, authority = (args.resolution or "").strip(), (args.authority or "").strip()
    if not resolution or not authority:
        say(f"Say what was decided and who decided it (neither may be empty):  {usage}", RED)
        conclude("usage", usage, error="an empty --resolution or --authority")
        return EXIT_USAGE
    row = {"ambiguity_id": args.ambiguity_id, "resolution": resolution, "authority": authority}
    current["ambiguity_resolutions"], replaced = _upsert(current.get("ambiguity_resolutions"), "ambiguity_id",
                                                         args.ambiguity_id, row)
    return _recorded(context, current, f"{args.ambiguity_id} resolved: {resolution} (authority: {authority})",
                     replaced, ambiguity=row)


def _record_run(context: Context, args: argparse.Namespace, current: dict) -> int:
    """`evidence run --command "<...>"`: a verification run (verification_runs), run now
    and recorded only on exit 0; the gate re-runs it."""
    command = (args.command or "").strip()
    retry = awbp_command(context, "evidence", "run", raw='--command "<the command that verifies the change>"')
    if not command:
        say(f"Give the command:  {retry}", RED)
        conclude("usage", retry, error="an empty --command")
        return EXIT_USAGE
    if not _run_now(context, command, "is a verification run", retry):
        return EXIT_RED
    row = {"command": command, "exit_code": 0}
    current["verification_runs"], replaced = _upsert(current.get("verification_runs"), "command", command, row)
    return _recorded(context, current, f"verification run: {command}", replaced, run=row)


def _record_done(context: Context, args: argparse.Namespace, current: dict) -> int:
    """`evidence done --summary "<...>"`: completion_claim ready. Refused on exactly the gate's
    findings in these parts of what the agent records (pre_submit_gate.recorded_evidence_findings):
    a requirement row or proof, an ambiguity, a verification run, the approval, the verifier's result.
    done does not check the rest of the gate (the consumer sweep, protected files and the like); run the gate."""
    import pre_submit_gate

    summary = (args.summary or "").strip()
    retry = awbp_command(context, "evidence", "done", raw='--summary "<one line: what was done>"')
    if not summary:
        say(f"Say in one line what was done:  {retry}", RED)
        conclude("usage", retry, error="an empty --summary")
        return EXIT_USAGE
    ledger = load(context.ledger) if context.ledger.exists() else {}
    suite = load(context.suite) if context.suite.exists() else None
    # The gate's own rules (pre_submit_gate.recorded_evidence_findings), never a second copy:
    # done refuses on exactly the gate's findings in those parts of what the agent records.
    missing = [(str(problem.get("id")), str(problem.get("reason")))
               for problem in pre_submit_gate.recorded_evidence_findings(ledger, current, context.workspace, suite,
                                                                              context.agentic)]
    if missing:
        say("Not ready: the gate would fail on what is still missing. Record each, then run this again:", RED)
        for item, why in missing:
            say(f"  {item}: {why}")
        conclude("usage", gate_command(context), error="evidence the gate reads is missing",
                 missing=[{"id": item, "reason": why} for item, why in missing])
        return EXIT_USAGE
    claim = current.get("completion_claim") if isinstance(current.get("completion_claim"), dict) else {}
    current["completion_claim"] = {**claim, "status": "ready", "summary": summary}
    # The gate demands no completion claim in any task since the keep review of 2026-10-03
    # (command:evidence); done stays as a check, before the gate, of what the agent records.
    say("The gate does not read the completion claim; run the gate:  " + gate_command(context), DIM)
    return _recorded(context, current, f"completion claim ready: {summary}", bool(claim), claim=current["completion_claim"])


# The approval of a person and the verdict of a separate verifier are facts the agent
# must already HAVE: these two commands record who and what, and never decide either.
_ATTESTED = ("It records what a person or a separate verifier already gave you; it never grants or decides it. "
             "Never record an approval or a verdict you do not actually have.")


def evidence_approval_command(context: "Context | None") -> str:
    return awbp_command(context, "evidence", "approval",
                        raw='--by "<name or role of the person who approved>" --scope "<what they approved>"')


def evidence_verification_command(context: "Context | None") -> str:
    return awbp_command(context, "evidence", "verification",
                        raw='--by "<the independent verifier>" --verdict PASS --report "<its report, a file in the repository>"')


def _record_approval(context: Context, args: argparse.Namespace, current: dict) -> int:
    """`evidence approval --by --scope`: RECORD a human's scope approval (scope_approval)."""
    by, scope = (args.by or "").strip(), (args.scope or "").strip()
    if not by or not scope:
        say(f"Name the person who approved and what they approved (neither may be empty):  "
            f"{evidence_approval_command(context)}", RED)
        conclude("usage", evidence_approval_command(context), error="an empty --by or --scope")
        return EXIT_USAGE
    existing = current.get("scope_approval") if isinstance(current.get("scope_approval"), dict) else {}
    current["scope_approval"] = {**existing, "status": "approved", "approved_by": by, "scope": scope}
    say(f"This records a human's approval of the scope. {_ATTESTED}", DIM)
    return _recorded(context, current, f"scope approved by {by}: {scope}", bool(existing.get("approved_by")),
                     scope_approval=current["scope_approval"])


def _record_verification(context: Context, args: argparse.Namespace, current: dict) -> int:
    """`evidence verification --by --verdict --report`: RECORD an independent verifier's
    result (independent_verification). The verdict is the verifier's, as given."""
    by = (args.by or "").strip()
    if not by:
        say(f"Name the independent verifier:  {evidence_verification_command(context)}", RED)
        conclude("usage", evidence_verification_command(context), error="an empty --by")
        return EXIT_USAGE
    rel = _workspace_path(context, args.report, evidence_verification_command(context))
    if rel is None:
        return EXIT_USAGE
    existing = current.get("independent_verification") \
        if isinstance(current.get("independent_verification"), dict) else {}
    items = [item for item in existing.get("evidence") or []
             if isinstance(item, dict) and not (item.get("kind") == "report")]
    profile = (args.profile or "").strip() or str(existing.get("verifier_profile") or "").strip() or by
    current["independent_verification"] = {**existing, "status": args.verdict, "verifier_profile": profile,
                                           "verified_by": by, "evidence": items + [{"kind": "report", "path": rel}]}
    say(f"This records an independent verifier's result, as the verifier gave it. {_ATTESTED}", DIM)
    if args.verdict != "PASS":
        say("The verdict is not PASS: the gate fails until the verifier passes the work.", YELLOW)
    return _recorded(context, current, f"independent verification by {by} ({profile}): {args.verdict}, report {rel}",
                     bool(existing.get("verified_by")), independent_verification=current["independent_verification"])


def _recorded(context: Context, current: dict, what: str, replaced: bool, **detail) -> int:
    """Write, refresh the task's activity, say what was recorded and that the gate is next."""
    target = _write_evidence(context, current)
    if target is None:
        return EXIT_USAGE
    touch_task(context)
    next_command = gate_command(context)
    say(f"Recorded{' (replacing the earlier entry)' if replaced else ''}: {what}", GREEN)
    say(f"Next:  {next_command}")
    conclude("recorded", next_command, {"evidence": target}, replaced=replaced, **detail)
    return EXIT_OK


def _evidence_list(context: Context) -> int:
    """What evidence.json records: the inspections, the requirement rows, and the ledger
    requirements with no row (a check naming one proves it too)."""
    target = context.agentic / EVIDENCE_FILE
    if not target.exists() and read_lock(context) is None and not context.task_file.exists():
        start = awbp_command(context, "task", raw=_TEXT)
        say(f"No task here, so no evidence. Start one:  {start}", RED)
        conclude("missing-prerequisite", start, missing="the current task")
        return EXIT_USAGE
    current = _read_evidence(context)
    if current is None:
        return EXIT_USAGE
    inspections = [row for row in current.get("consumer_inspections") or [] if isinstance(row, dict)]
    rows = [row for row in current.get("requirements") or [] if isinstance(row, dict)]
    ledger = load(context.ledger).get("requirements") or [] if context.ledger.exists() else []
    recorded = {row.get("requirement_id") for row in rows}
    missing = [str(row["id"]) for row in ledger if isinstance(row, dict) and row.get("id") and row["id"] not in recorded]
    say(f"Consumer inspections ({len(inspections)}):", CYAN)
    for row in inspections:
        say(f"  {row.get('path')}: {row.get('note') or '(empty note: does not count)'}")
    say(f"Requirement rows ({len(rows)}):", CYAN)
    for row in rows:
        commands = [str(item.get("command")) for item in row.get("evidence") or []
                    if isinstance(item, dict) and item.get("command")]
        detail = row.get("reason") if row.get("status") == "not_applicable" else "; ".join(commands)
        say(f"  {row.get('requirement_id')}  {row.get('status')}  {detail or ''}".rstrip())
    if missing:
        say(f"No row for: {', '.join(missing)} (a check naming it proves it too)", DIM)
    resolutions = [row for row in current.get("ambiguity_resolutions") or [] if isinstance(row, dict)]
    runs = [row for row in current.get("verification_runs") or [] if isinstance(row, dict)]
    claim = current.get("completion_claim") if isinstance(current.get("completion_claim"), dict) else None
    say(f"Ambiguity resolutions ({len(resolutions)}):", CYAN)
    for row in resolutions:
        say(f"  {row.get('ambiguity_id')}: {row.get('resolution')} (authority: {row.get('authority')})")
    say(f"Verification runs ({len(runs)}):", CYAN)
    for row in runs:
        say(f"  {row.get('command')}  exit {row.get('exit_code')}")
    if claim is not None:
        say(f"Completion claim: {claim.get('status')}{': ' + str(claim.get('summary')) if claim.get('summary') else ''}",
            CYAN)
    next_command = evidence_requirement_command(context, missing[0]) if missing else awbp_command(context, "check")
    say(f"Next:  {next_command}")
    conclude("listed", next_command, {"evidence": target} if target.exists() else None,
             consumer_inspections=inspections, requirements=rows, no_row=missing,
             ambiguity_resolutions=resolutions, verification_runs=runs, completion_claim=claim)
    return EXIT_OK


def cmd_knowledge(context: Context, args: argparse.Namespace) -> int:
    """The agent knowledge layer (Knowledge/): its own subcommands, run by knowledge.main."""
    import knowledge

    if not args.rest:
        _knowledge_help()
    return knowledge.main(args.rest)


def _knowledge_help() -> None:
    """knowledge's own help, which lists its subcommands (argparse's did not), then exit 0."""
    import knowledge

    try:
        knowledge.main(["--help"])
    except SystemExit:
        pass
    print(f"\nRun each as:  {awbp_command(None, 'knowledge', raw='<subcommand> --help')}\n\n{EXIT_TABLE}")
    raise SystemExit(EXIT_OK)


class _KnowledgeHelp(argparse.Action):
    """-h/--help for `awbp knowledge`: show knowledge's subcommands, not an empty REMAINDER."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest=argparse.SUPPRESS, default=argparse.SUPPRESS, nargs=0,
                         help="show the knowledge subcommands and exit")

    def __call__(self, parser, namespace, values, option_string=None):
        _knowledge_help()


def cmd_mcp(context: Context, args: argparse.Namespace) -> int:
    """Read-only tools over stdio. The workspace comes from each call, not from here."""
    import mcp_server
    return mcp_server.main(["--tools"] if args.tools else [])


def _profile_ids() -> list[str] | None:
    """Executor profile ids from Models/profiles.json (the catalogue MCP reads too), or None."""
    try:
        data = load(eg_paths.find_root(HERE) / "Models" / "profiles.json")
        ids = [row["id"] for row in data.get("profiles", []) if isinstance(row, dict) and row.get("id")]
    except (RuntimeError, OSError, ValueError, AttributeError, KeyError):
        return None
    return ids or None


def _ranked(table: dict) -> list[str]:
    return sorted(table, key=lambda name: table[name] if not isinstance(table[name], dict) else table[name]["rank"])


def _choice_sources() -> tuple[list | None, list | None, list | None]:
    """(strategies, modes, risk levels) from their single sources, in rank order.

    None for all three when this awbp.py is not inside an Earned Green checkout
    (the routers find their policy files from the root and raise without it):
    help, status and facts still run, and each value is validated downstream."""
    try:
        import execution_strategy
        from adaptive_router import MODE_RANK
        from resolve_capability_profile import RISK
    except RuntimeError:
        return None, None, None
    return _ranked(execution_strategy.STRATEGIES), _ranked(MODE_RANK), _ranked(RISK)


def build_parser() -> argparse.ArgumentParser:
    strategies, modes, risks = _choice_sources()
    raw = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(prog="awbp", description=__doc__, formatter_class=raw, epilog=EXIT_TABLE)
    parser.add_argument("--workspace", type=Path, default=Path.cwd(),
                        help="the repository to work in (default: current directory)")
    parser.add_argument("--version", action="version",
                        version=f"awbp {release()} (the Earned Green release in Runtime/stable/manifest.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, **kwargs) -> argparse.ArgumentParser:
        return sub.add_parser(name, formatter_class=raw, epilog=EXIT_TABLE, **kwargs)

    def json_flag(subparser: argparse.ArgumentParser) -> None:
        subparser.add_argument("--json", action="store_true",
                               help="print ONE JSON object on stdout {verdict, exit, next_command, files, detail} "
                                    "and nothing else there; the human lines go to stderr")

    init = command("init", help="detect the stack; verify the tests run today")
    init.add_argument("--no-verify", action="store_true",
                      help="detect the stack without running the repository's tests. Nothing then shows they "
                           "pass today, so the task freezes no check that runs them (re-run init without it "
                           "to get one)")
    init.set_defaults(handler=cmd_init)

    list_strategies = _script_command("execution_strategy.py", "--list").replace("%", "%%")
    task = command(
        "task", help="route, snapshot the baseline, freeze the check suite",
        description=("Start a task in this working copy. One task per working copy: a finished or "
                     "abandoned previous task is archived into .agentic/archive/<UTC time>-<id>/ "
                     "(project.json and facts.jsonl stay); a LIVE one is never touched and this "
                     f"command stops with exit 3. A task is {LIVE_RULE}. A second concurrent agent "
                     "belongs in its own git worktree."))
    task.add_argument("text", nargs="*", help="the task, in one sentence")
    task.add_argument("--task-file", metavar="PATH",
                      help="read the task text from this file instead of the command line")
    task.add_argument("--strategy", choices=strategies, default="",
                      help=f"declare who does the work and who checks it (list them: {list_strategies}, "
                           f"or the MCP tool eg_execution_strategy with mode list). Without it the strategy is "
                           f"recorded as UNDECLARED and the environment's proposal is shown as advice, never "
                           f"applied. With no task text it declares the strategy of the task already here")
    task.add_argument("--reason", default="", help="why THIS task warrants that strategy")
    task.add_argument("--finish", action="store_true",
                      help="mark the current task finished (done, or about to be replaced by your own re-run), "
                           "after printing its last probe and gate verdicts and a warning for each that does not "
                           "show the work is done; the next task started here archives its state")
    task.add_argument("--archive-anyway", action="store_true",
                      help="archive the previous task even though it is LIVE, and start this one. "
                           "Use it only after the user confirms the live task is theirs and may be "
                           "put away: a live task may be another agent's work in progress, and a "
                           "second concurrent agent belongs in its own git worktree")
    task.add_argument("--executor", default="", choices=_profile_ids(),
                      help="override the base tier with a profile from Models/profiles.json: the support "
                           "stack and the executor are orthogonal knobs ('opus solo' = --strategy solo "
                           "--executor architecture-high-risk)")
    task.add_argument("--risk", default="", choices=risks,
                      help="the task's risk (default medium). A later --strategy declaration for the "
                           "task already here uses the risk it was started with")
    task.add_argument("--max-baseline-bytes", type=int, default=0,
                      help="raise the pre-change snapshot size cap for a large repository")
    task.add_argument("--force-mode", default="", choices=modes,
                      help="override the routed mode; standard freezes a check suite and snapshots "
                           "the baseline even for a task the router judged trivial")
    task.add_argument("--state-lives-in", default=None, metavar="WHERE",
                      help='where user-visible state lives in production, e.g. '
                           '"postgres, shared across the internal team" or "browser-only (demo)". With no task '
                           "text it answers for the task already here (it writes only .agentic/state.json and refreshes "
                           "the task's activity time in task.lock)")
    json_flag(task)
    task.set_defaults(handler=cmd_task)

    author = command("author", help="deprecated: write the check-authoring brief (no provider call); write the "
                                    "check as a test that fails on the old code, then admit it")
    author.set_defaults(handler=cmd_author)

    admit = command("admit", help="opt in: add checks to the frozen suite, each run against the pre-change code "
                                  "first (a verified refreeze)")
    admit.add_argument("response", help='a JSON reply with "checks" and "files" (the format check_authoring.py '
                                        "documents in _DEFAULT_DELIVERY)")
    admit.set_defaults(handler=cmd_admit)

    check = command("check", help="run the frozen suite once")
    json_flag(check)
    check.set_defaults(handler=cmd_check)

    probe = command("probe", help="is the green earned? revert each hunk and see")
    probe.add_argument("--max-hunks", type=int, default=40,
                       help="probe at most this many substantive hunks (default 40); "
                            "a larger change is probed only in part, and awbp says so")
    json_flag(probe)
    probe.set_defaults(handler=cmd_probe)

    adversary = command("adversary", help="brief, then evaluate, an attack on the frozen checks")
    adversary.add_argument("response", nargs="?", help="the attacker's raw reply; without it, write the brief")
    adversary.set_defaults(handler=cmd_adversary)

    status = command("status", help="what this repo currently has")
    json_flag(status)
    status.set_defaults(handler=cmd_status)

    demo = command("demo", help="see the whole idea in ten seconds (no provider call)")
    json_flag(demo)
    demo.set_defaults(handler=cmd_demo)

    support = command("support", help="emit briefs for the declared reviewer/council roles")
    support.set_defaults(handler=cmd_support)

    try:
        from pre_submit_gate import _RUN_KINDS as run_kinds
    except ImportError:
        run_kinds = {"test", "migration"}
    evidence = command(
        "evidence", help="record a consumer inspection or a requirement's proof (never hand-edit evidence.json)",
        description=("Record evidence in .agentic/evidence.json for the LIVE task here, instead of editing the "
                     "file by hand. Each write keeps every other key, replaces the row for the same path or "
                     "requirement id, and is atomic."))
    evidence_sub = evidence.add_subparsers(dest="evidence_action", required=True,
                                           metavar="{inspected,requirement,ambiguity,run,done,approval,verification,list}")
    inspected = evidence_sub.add_parser(
        "inspected", formatter_class=raw, epilog=EXIT_TABLE,
        help="a file the symbol sweep named still works as it is: record what you checked in it")
    inspected.add_argument("path", help="the file, relative to the repository (it must exist there)")
    inspected.add_argument("--note", required=True, help="what you checked in it; an empty note does not count")
    json_flag(inspected)
    requirement = evidence_sub.add_parser(
        "requirement", formatter_class=raw, epilog=EXIT_TABLE,
        help="record a ledger requirement verified (by a command, or by a file for a kind such as "
             "documentation) or not applicable")
    requirement.add_argument("requirement_id", help="an id from .agentic/objective-ledger.json")
    proof = requirement.add_mutually_exclusive_group(required=True)
    proof.add_argument("--command", help="a command that fails without your change; it must exit 0 now, and the "
                                         "pre-submit gate re-runs it (a leading python3 runs under awbp's Python "
                                         "where python3 is missing)")
    proof.add_argument("--path", help="a file in the repository that is the evidence (with --kind, e.g. "
                                      "documentation); it must exist")
    proof.add_argument("--not-applicable", metavar="REASON", help="record it not applicable, with the reason")
    requirement.add_argument("--kind", action="append",
                             help=f"the evidence kind (repeat for more): with --command {' or '.join(sorted(run_kinds))} "
                                  f"(default test); with --path any kind the ledger's evidence_required names "
                                  f"(documentation, observability, security). A new record replaces the row's "
                                  f"items of the same kind and keeps the others")
    json_flag(requirement)
    ambiguity = evidence_sub.add_parser(
        "ambiguity", formatter_class=raw, epilog=EXIT_TABLE,
        help="resolve a material ambiguity from the ledger (who decided it, and what)")
    ambiguity.add_argument("ambiguity_id", help="an ambiguity id from .agentic/objective-ledger.json")
    ambiguity.add_argument("--resolution", required=True, help="what was decided")
    ambiguity.add_argument("--authority", required=True, help="who decided it (the user, the task text, ...)")
    json_flag(ambiguity)
    run_parser = evidence_sub.add_parser(
        "run", formatter_class=raw, epilog=EXIT_TABLE,
        help="record a verification run: the command runs now, is recorded only on exit 0, and the gate re-runs it; "
             "the gate demands one only when a frozen suite holds no executable check")
    run_parser.add_argument("--command", required=True, help="the command that verifies the change")
    json_flag(run_parser)
    done = evidence_sub.add_parser(
        "done", formatter_class=raw, epilog=EXIT_TABLE,
        help="optional: mark the completion claim ready (the gate does not read it); refused while a requirement "
             "row, a verification run, an ambiguity resolution, or (critical tasks) the approval or the verifier's "
             "result the gate reads is missing")
    done.add_argument("--summary", required=True, help="one line: what was done")
    json_flag(done)
    approval = evidence_sub.add_parser(
        "approval", formatter_class=raw, epilog=EXIT_TABLE,
        help="critical tasks: RECORD a human's approval of the scope, which you must actually have (never grant it)",
        description=("Record the approval a HUMAN gave for the task's scope (scope_approval: status approved, "
                     "approved_by, scope). It records who approved what; it never grants or decides the approval. "
                     "Never record an approval you do not actually have."))
    approval.add_argument("--by", required=True, help="the name or role of the person who approved")
    approval.add_argument("--scope", required=True, help="what they approved")
    json_flag(approval)
    verification = evidence_sub.add_parser(
        "verification", formatter_class=raw, epilog=EXIT_TABLE,
        help="critical tasks: RECORD an independent verifier's result, which you must actually have (never decide it)",
        description=("Record the result a separate, INDEPENDENT verifier gave (independent_verification: status = "
                     "its verdict, verifier_profile, verified_by, its report). It records the verifier's verdict as "
                     "given; it never decides it. Never record a verdict you do not actually have."))
    verification.add_argument("--by", required=True, help="the independent verifier (who or what reviewed the work)")
    verification.add_argument("--verdict", required=True, choices=["PASS", "FAIL"], help="the verifier's verdict, as given")
    verification.add_argument("--report", required=True, help="the verifier's report, a file in the repository")
    verification.add_argument("--profile", help="the verifier profile (default: the one the task pack names)")
    json_flag(verification)
    listing = evidence_sub.add_parser("list", formatter_class=raw, epilog=EXIT_TABLE,
                                      help="what evidence.json records, and the requirements with no row")
    json_flag(listing)
    evidence.set_defaults(handler=cmd_evidence)

    facts = command("facts", help="what this repo's store knows (paid-for facts, prefs, gaps)")
    facts.add_argument("--close", metavar="KEY", help="close a gap that has been built")
    facts.set_defaults(handler=cmd_facts)

    kn = command("knowledge", help="check, build or query the agent knowledge layer (Knowledge/)",
                 add_help=False)
    kn.add_argument("-h", "--help", action=_KnowledgeHelp)
    kn.add_argument("rest", nargs=argparse.REMAINDER, help="a knowledge subcommand and its arguments")
    kn.set_defaults(handler=cmd_knowledge)

    mcp = command("mcp", help="serve the read-only tools over MCP stdio")
    mcp.add_argument("--tools", action="store_true", help="list the tools and exit")
    mcp.set_defaults(handler=cmd_mcp)
    return parser


def main(argv: list[str] | None = None) -> None:
    global JSON_MODE
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        # A usage error under --json still answers with one object on stdout.
        if "--json" in argv and stop.code not in (0, None):
            print(json.dumps({"verdict": "usage", "exit": EXIT_USAGE,
                              "next_command": awbp_command(None, "--help"), "files": {},
                              "detail": {"error": "the arguments were rejected; the reason is on stderr"}}),
                  flush=True)
            raise SystemExit(EXIT_USAGE)
        raise
    context = Context(Path(args.workspace))
    JSON_MODE = bool(getattr(args, "json", False))
    if not JSON_MODE:
        raise SystemExit(args.handler(context, args))
    _RESULT.clear()
    real_stdout = sys.stdout
    try:
        with contextlib.redirect_stdout(sys.stderr):
            try:
                code = args.handler(context, args)
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else EXIT_RED
    except Exception as error:  # noqa: BLE001 - a crash still answers with one object
        import traceback

        traceback.print_exc(file=sys.stderr)
        code = EXIT_RED
        conclude("error", None, error=f"{type(error).__name__}: {error}")
    answer = {"verdict": _RESULT.get("verdict") or ("ok" if code == EXIT_OK else "error"), "exit": code,
              "next_command": _RESULT.get("next_command"), "files": _RESULT.get("files", {}),
              "detail": _RESULT.get("detail", {})}
    real_stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
    real_stdout.flush()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
