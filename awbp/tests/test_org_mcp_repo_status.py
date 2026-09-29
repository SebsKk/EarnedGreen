#!/usr/bin/env python3
"""Org readiness, item 3: eg_repo_status says where a task stands, read-only.

`awbp status` prints the task (live, finished or abandoned, and how long idle) and the
strategy (declared, or undeclared with the proposal as advice); eg_repo_status said it
gave "the same answer" and printed neither, and nothing over MCP read the last check,
probe or pre-submit gate verdict. These checks demand all of it, from .agentic files
planted in a temporary repository, with the repository byte-identical afterwards, and
the parity data listing eg_repo_status as the read-only form of awbp task, check and probe.

    python -B awbp/tests/test_org_mcp_repo_status.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mcp_worker      # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def stamp(delta_hours: float = 0.0) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=delta_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


def fingerprint(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def planted(base: Path, name: str, **over) -> Path:
    repo = base / name
    agentic = repo / ".agentic"
    write(agentic / "project.json", {"schema_version": 1, "test": {"command": ["python", "-m", "pytest", "-q"],
                                                                   "runner": "pytest", "evidence": "pytest.ini"}})
    write(agentic / "check-suite.json", {"checks": [{"id": "acc-1", "kind": "acceptance"}]})
    write(agentic / "task.md", "# task\n")
    lock = {"task_id": "20260928-abc123", "short_id": "abc123", "started_at": stamp(1.0),
            "last_activity": stamp(over.get("idle_hours", 0.25)), "present_at_start": ["project.json"]}
    if over.get("finished"):
        lock["finished_at"] = stamp(0.1)
        lock["finished_by"] = "awbp task --finish"
    write(agentic / "task.lock", lock)
    strategy = over.get("strategy") or {"schema_version": 2, "strategy": "undeclared", "declared": False,
                                        "proposal": {"proposed": "reviewed"}}
    write(agentic / "execution-strategy.json", strategy)
    write(agentic / "loop-feedback.json", over.get("feedback") or {"schema_version": 1, "verdict": "continue",
                                                                   "iteration": 2, "max_iterations": 8,
                                                                   "failures": [{"check_id": "acc-1"}]})
    write(agentic / "necessity-report.json", over.get("probe") or {
        "schema_version": 1, "nothing_to_probe": False, "hunks_total": 4, "hunks_substantive": 3,
        "hunks_probed": 3, "truncated": False, "necessary": 2, "uncovered": 1, "inconclusive_structural": 0,
        "earned": False, "uncovered_hunks": [{"hunk_id": "src/calc.py#2", "path": "src/calc.py"}]})
    write(agentic / "pre-submit-result.json", over.get("gate") or {
        "schema_version": 3, "verdict": "FAIL", "completion_allowed": False,
        "failures": [{"id": "necessity", "reason": "x"}], "warnings": []})
    return repo


def status(repo: Path, roots: list[str]) -> str:
    result = mcp_worker.dispatch("eg_repo_status", {"repo": str(repo)}, roots)
    check(f"{repo.name}: eg_repo_status answers", result.get("ok") is True, str(result)[:200])
    return result.get("text", "")


def test_live_task_with_every_verdict() -> None:
    with tempfile.TemporaryDirectory() as raw:
        base = Path(raw).resolve()
        repo = planted(base, "live")
        before = fingerprint(repo)
        text = status(repo, [str(base)])
        after = fingerprint(repo)
        check("live: the repository is byte-identical afterwards (read-only)", before == after,
              str(set(before) ^ set(after)))
        check("live: the task line names the id and says live", "20260928-abc123" in text and " live" in text, text[:400])
        check("live: it says how long the task has been idle, against the limit", "idle 0.2 h of 4 h" in text
              or "idle 0.3 h of 4 h" in text, text[:400])
        check("live: an undeclared strategy is said, with the proposal as advice only",
              "undeclared" in text and "reviewed" in text and "advice only" in text, text[:600])
        check("live: the last check verdict (RED, iteration 2 of 8, the failing id)",
              "RED" in text and "2 of 8" in text and "acc-1" in text, text)
        check("live: the probe verdict with its counts and the uncovered hunk",
              "NOT EARNED" in text and "2 necessary" in text and "1 uncovered" in text and "src/calc.py#2" in text, text)
        check("live: the pre-submit gate verdict", "gate" in text and "FAIL" in text and "necessity" in text, text)


def test_finished_abandoned_declared() -> None:
    with tempfile.TemporaryDirectory() as raw:
        base = Path(raw).resolve()
        finished = status(planted(base, "finished", finished=True, gate={"verdict": "PASS", "completion_allowed": True,
                                                                          "failures": [], "warnings": []},
                                  probe={"nothing_to_probe": False, "hunks_substantive": 2, "hunks_probed": 2,
                                         "necessary": 2, "uncovered": 0, "inconclusive_structural": 0,
                                         "earned": True, "truncated": False},
                                  feedback={"verdict": "green", "iteration": 3, "max_iterations": 8, "failures": []}),
                          [str(base)])
        check("finished: the task says finished", " finished" in finished, finished[:300])
        check("finished: GREEN, EARNED and PASS are read back",
              "GREEN" in finished and "EARNED" in finished and "NOT EARNED" not in finished and "PASS" in finished,
              finished)
        abandoned = status(planted(base, "abandoned", idle_hours=30), [str(base)])
        check("abandoned: an idle task past the limit says abandoned", " abandoned" in abandoned, abandoned[:300])
        declared = status(planted(base, "declared", strategy={"strategy": "reviewed", "declared": True,
                                                              "reason": "a reason of eight words for this task"}),
                          [str(base)])
        check("declared: a declared strategy says declared", "reviewed (declared)" in declared, declared[:500])
        bare = base / "bare"
        write(bare / ".agentic" / "project.json", {"test": {"command": ["pytest"]}})
        text = status(bare, [str(base)])
        check("no task: says there is no task and how to start one", "task" in text and "none" in text
              and "eg_status" in text, text[:400])


def test_a_hard_linked_state_file_is_refused() -> None:
    with tempfile.TemporaryDirectory() as raw:
        base = Path(raw).resolve()
        (base / "allowed").mkdir()
        repo = planted(base / "allowed", "linked")
        outside = base / "outside-lock.json"
        write(outside, {"task_id": "OUTSIDE_SECRET_TASK", "last_activity": stamp()})
        (repo / ".agentic" / "task.lock").unlink()
        try:
            os.link(outside, repo / ".agentic" / "task.lock")
        except (OSError, NotImplementedError, AttributeError):
            check("hard-link case skipped (this filesystem cannot hard link)", True)
            return
        result = mcp_worker.dispatch("eg_repo_status", {"repo": str(repo)}, [str(base / "allowed")])
        body = json.dumps(result)
        check("hostile: a hard-linked task.lock is not read", "OUTSIDE_SECRET_TASK" not in body, body[:300])


def test_parity_data_names_the_read_only_form() -> None:
    registry = json.loads((ROOT / "mcp_exclusions.json").read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in registry["excluded"]}
    for ident in ("cli:awbp task", "cli:awbp check", "cli:awbp probe"):
        form = by_id[ident].get("read_only_form")
        forms = form if isinstance(form, list) else [form]
        check(f"parity: {ident} lists eg_repo_status as its read-only form", "eg_repo_status" in forms, str(form))
    reason = by_id["ps1:tools/loop-checkpoint.ps1"]["reason"]
    check("parity: the loop-checkpoint reason no longer claims status writes", "status included" not in reason, reason)
    check("parity: ... and says why status is still not exposed", "status" in reason and "manifest" in reason, reason)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_live_task_with_every_verdict, test_finished_abandoned_declared,
                 test_a_hard_linked_state_file_is_refused, test_parity_data_names_the_read_only_form):
        try:
            test()
        except Exception as exc:                          # noqa: BLE001
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}"[:300])
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
