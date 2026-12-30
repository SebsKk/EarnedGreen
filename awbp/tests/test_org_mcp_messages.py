#!/usr/bin/env python3
"""Org readiness, item 8: the smaller things the audits found in the MCP and knowledge files.

  eg_host_rules          points at eg_oracle_plan (the MCP name), not `oracle_plan`
  eg_execution_strategy  `declare` says it recorded nothing and how to record the strategy for a task
  eg_resolve_model       refusing an explicit selector lists the selectors that would satisfy the profile
  knowledge --help       lists its subcommands (install-skill included), each with a line of help
  mcp_worker             the worker really runs with PYTHONDONTWRITEBYTECODE=1, as its docstring says
  dead code              mcp_capabilities.untrusted_body is gone (nothing called it)

    python -B awbp/tests/test_org_mcp_messages.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

import mcp_capabilities as caps    # noqa: E402
import mcp_server                  # noqa: E402
import mcp_worker                  # noqa: E402

PASS, FAIL = [], []
REASON = "a client-facing report that nobody can check mechanically, so a second reader is worth it"


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def test_host_rules_names_the_mcp_tool() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo = Path(raw).resolve() / "plain"
        repo.mkdir()
        (repo / "a.txt").write_text("nothing here", encoding="utf-8")
        result = mcp_worker.dispatch("eg_host_rules", {"repo": str(repo)}, [str(repo.parent)])
        text = result.get("text", "")
        check("eg_host_rules: with no host files, points at eg_oracle_plan",
              result.get("ok") and "eg_oracle_plan" in text and "run oracle_plan" not in text, text[-200:])


def test_declare_says_nothing_was_recorded() -> None:
    result = mcp_worker.dispatch("eg_execution_strategy",
                                 {"mode": "declare", "strategy": "reviewed", "reason": REASON}, [])
    body = json.loads(result.get("text", "{}")) if result.get("ok") else {}
    check("eg_execution_strategy declare: says recorded false", body.get("recorded") is False, str(body)[:200])
    note = body.get("record_note", "")
    check("eg_execution_strategy declare: names the command that records it for a task",
          "task --strategy reviewed" in note and "eg_status" in note, note)


def test_resolve_model_lists_satisfying_selectors() -> None:
    catalog = json.loads((REPO / "Models" / "providers.json").read_text(encoding="utf-8-sig"))
    profiles = json.loads((REPO / "Models" / "profiles.json").read_text(encoding="utf-8-sig"))
    provider = catalog["providers"][0]
    profile = next((p["id"] for p in profiles["profiles"] if p.get("max_risk") in ("high", "critical")),
                   profiles["profiles"][0]["id"])
    good = [s["id"] for s in provider["selectors"] if profile in s.get("profiles", [])]
    wrong = next((s["id"] for s in provider["selectors"] if profile not in s.get("profiles", [])), "no-such-selector")
    result = mcp_worker.dispatch("eg_resolve_model", {"provider": provider["id"], "profile": profile, "risk": "low",
                                                      "explicit_selector": wrong}, [])
    error = result.get("error", "")
    check("eg_resolve_model: a refused explicit selector is an error", result.get("ok") is False, str(result)[:200])
    check("eg_resolve_model: the refusal lists the selectors that would satisfy the profile",
          bool(good) and all(g in error for g in good), error)


def test_knowledge_help_lists_subcommands() -> None:
    done = subprocess.run([sys.executable, "-B", str(ROOT / "knowledge.py"), "--help"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)
    lines = done.stdout.splitlines()
    for sub in ("check", "build", "ack", "new", "fmt", "find", "hash", "install-skill"):
        at = next((i for i, line in enumerate(lines) if line.split()[:1] == [sub]), None)
        helped = at is not None and (len(lines[at].split()) > 1
                                     or (at + 1 < len(lines) and lines[at + 1].startswith(" " * 8)))
        check(f"knowledge --help: lists `{sub}` with a line of help", helped, done.stdout[-300:])


def test_worker_runs_without_bytecode() -> None:
    probe = Path(tempfile.mkdtemp()) / "env_probe.py"
    probe.write_text("import os, json\nprint(json.dumps({'ok': True, 'text': os.environ.get('PYTHONDONTWRITEBYTECODE', '')}))\n",
                     encoding="utf-8")
    saved, inherited = mcp_server._WORKER, os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
    try:
        mcp_server._WORKER = probe       # the server itself must set it, not the environment it inherited
        text, is_error = mcp_server._run_tool("eg_demo", {})
    finally:
        mcp_server._WORKER = saved
        if inherited is not None:
            os.environ["PYTHONDONTWRITEBYTECODE"] = inherited
    check("worker: runs with PYTHONDONTWRITEBYTECODE=1 as mcp_worker's docstring says", not is_error and text == "1",
          text[:80])


def test_dead_code_is_gone() -> None:
    check("dead code: mcp_capabilities.untrusted_body is gone", not hasattr(caps, "untrusted_body"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_host_rules_names_the_mcp_tool,
                 test_declare_says_nothing_was_recorded, test_resolve_model_lists_satisfying_selectors,
                 test_knowledge_help_lists_subcommands, test_worker_runs_without_bytecode, test_dead_code_is_gone):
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
