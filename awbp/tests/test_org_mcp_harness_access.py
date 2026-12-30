#!/usr/bin/env python3
"""Org readiness, item 1: an agent that arrives over MCP or through the skill can RUN the harness.

Before this round nothing over MCP gave the CLI's real path (worker outputs redact the
checkout to <earned-green>), messages said a bare `awbp`, which nothing puts on PATH,
and SKILL.md covered plan checking only. These checks demand:

  eg_status        a `cli` field that is eg_paths.cli_command() and actually runs, and
                   which allowed roots were accepted or rejected, and why
  INSTRUCTIONS     the harness steps (init, task, check, probe, the pre-submit gate,
                   task --finish) with the runnable command, and the guidance step
                   (eg_retrieve since v11) still in the first 512 characters
  the skill        a "Run the harness" section: the same steps with the command rendered
                   at install time, the MCP registration lines for Claude Code and Codex,
                   and install-skill; the in-repo render stays machine-free
  redaction        still on everywhere else: a worker answer carries no absolute path

    python -B awbp/tests/test_org_mcp_harness_access.py
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

import eg_paths            # noqa: E402
import knowledge           # noqa: E402
import mcp_server          # noqa: E402
import mcp_worker          # noqa: E402

PASS, FAIL = [], []
STEPS = ("init", "task", "check", "probe", "run-pre-submit", "task --finish")


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def call(session, name: str, arguments: dict) -> dict:
    response = session.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                               "params": {"name": name, "arguments": arguments}})
    return response.get("result") or {}


def session():
    s = mcp_server.Session()
    s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
    return s


def argv_of(command: str) -> list[str] | str:
    return command if os.name == "nt" else shlex.split(command)


def test_status_gives_the_runnable_command() -> None:
    result = call(session(), "eg_status", {})
    status = result.get("structuredContent") or {}
    cli = status.get("cli")
    check("eg_status: carries a `cli` field", isinstance(cli, str) and bool(cli), str(sorted(status))[:200])
    check("eg_status: `cli` is eg_paths.cli_command() (one source for the runnable command)",
          cli == eg_paths.cli_command(), f"{cli!r}")
    if isinstance(cli, str) and cli:
        done = subprocess.run(argv_of(cli + " --help"), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)
        check("eg_status: `cli --help` really runs awbp", done.returncode == 0 and "init" in done.stdout
              and "probe" in done.stdout, (done.stdout + done.stderr)[-200:])
        check("eg_status: `cli` is an absolute path to awbp.py, not a bare `awbp`",
              str(ROOT / "awbp.py") in cli, cli)
    check("eg_status: the text block and structuredContent agree",
          json.loads(result["content"][0]["text"]) == status if status else False)


def test_status_reports_roots() -> None:
    with tempfile.TemporaryDirectory() as raw:
        good = Path(raw).resolve() / "proj"
        good.mkdir()
        drive = Path(raw).anchor or "/"
        saved = (mcp_server.ROOTS, mcp_server.REJECTED_ROOTS, getattr(mcp_server, "ROOTS_SOURCE", None))
        try:
            mcp_server.configure_roots(env=f"{good};{drive}")
            status = call(session(), "eg_status", {}).get("structuredContent") or {}
            roots = status.get("roots") or {}
            check("eg_status: lists the accepted roots", roots.get("accepted") == [str(good)], str(roots)[:300])
            rejected = roots.get("rejected") or []
            check("eg_status: lists each rejected root with the reason",
                  any(r.get("entry") == drive and "root" in r.get("reason", "") for r in rejected), str(rejected))
            check("eg_status: says the roots came from AWBP_MCP_ROOTS", "AWBP_MCP_ROOTS" in roots.get("source", ""),
                  str(roots.get("source")))
            mcp_server.configure_roots(env="", cwd=good)
            roots = (call(session(), "eg_status", {}).get("structuredContent") or {}).get("roots") or {}
            check("eg_status: with AWBP_MCP_ROOTS unset, the source is the folder the server started in",
                  roots.get("accepted") == [str(good)] and "started" in roots.get("source", ""), str(roots)[:300])
            mcp_server.configure_roots(env=drive)
            roots = (call(session(), "eg_status", {}).get("structuredContent") or {}).get("roots") or {}
            check("eg_status: no accepted root is said plainly, with what to do",
                  roots.get("accepted") == [] and "AWBP_MCP_ROOTS" in roots.get("note", ""), str(roots)[:300])
        finally:
            mcp_server.ROOTS, mcp_server.REJECTED_ROOTS = saved[0], saved[1]
            if saved[2] is not None:
                mcp_server.ROOTS_SOURCE = saved[2]


def test_instructions_name_the_harness() -> None:
    text = mcp_server.INSTRUCTIONS
    check("INSTRUCTIONS: carry the runnable command", eg_paths.cli_command() in text, text[-300:])
    for step in STEPS:
        check(f"INSTRUCTIONS: name the harness step `{step}`", step in text)
    check("INSTRUCTIONS: point at eg_status `cli` too", "eg_status" in text and "`cli`" in text)
    # v12 (retrieval-095, the best measured step): the guidance step in the first 512 characters is eg_catalogue;
    # eg_retrieve and eg_check_plan stay named (compatibility), and the harness steps above are unchanged.
    check("INSTRUCTIONS: the catalogue step (eg_catalogue) is in the first 512 characters", "eg_catalogue" in text[:512])
    check("INSTRUCTIONS: eg_retrieve and eg_check_plan are still named", "eg_retrieve" in text and "eg_check_plan" in text)
    init = session().handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                             "params": {"protocolVersion": "2025-11-25"}})
    check("initialize: returns those INSTRUCTIONS", init["result"]["instructions"] == text)


def test_installed_skill_runs_the_harness() -> None:
    kb = knowledge.Knowledge(REPO)
    installed = knowledge.installed_skill_text(kb) or ""
    cli = eg_paths.cli_command()
    check("skill (installed): has a 'Run the harness' section", "## Run the harness" in installed)
    for step in STEPS:
        check(f"skill (installed): names `{step}` with the runnable command",
              f"{cli} {step}" in installed or (step == "run-pre-submit" and step in installed), step)
    check("skill (installed): names install-skill", f"{cli} knowledge install-skill" in installed)
    check("skill (installed): no placeholder is left", "{{" not in installed)
    claude_line = next((line for line in installed.splitlines() if line.strip().startswith("claude mcp add")), "")
    check("skill (installed): the Claude Code registration line runs this server",
          "earned-green" in claude_line and claude_line.rstrip().endswith(f"{cli} mcp"), claude_line)
    block = installed.split("```toml", 1)[1].split("```", 1)[0] if "```toml" in installed else ""
    try:
        parsed = tomllib.loads(block)
    except tomllib.TOMLDecodeError as exc:
        parsed = {"error": str(exc)}
    server = (parsed.get("mcp_servers") or {}).get("earned-green") or {}
    check("skill (installed): the Codex block is valid TOML that runs this server",
          server.get("command") == sys.executable
          and server.get("args") == ["-B", str(ROOT / "awbp.py"), "mcp"], str(parsed)[:300])


def test_in_repo_skill_stays_portable() -> None:
    kb = knowledge.Knowledge(REPO)
    rendered = knowledge.expected_outputs(kb)[kb.root / "skill" / "SKILL.md"]
    check("skill (in repo): has the 'Run the harness' section", "## Run the harness" in rendered)
    check("skill (in repo): uses the portable placeholder command",
          "python -B <earned-green>/awbp/awbp.py init" in rendered, rendered[:200])
    check("skill (in repo): carries no machine path", str(REPO) not in rendered and REPO.as_posix() not in rendered)
    check("skill (in repo): no placeholder is left", "{{" not in rendered)


def test_redaction_still_holds_elsewhere() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo = Path(raw).resolve() / "proj"
        repo.mkdir()
        result = mcp_worker.dispatch("eg_repo_status", {"repo": str(repo)}, [str(repo.parent)])
        text = result.get("text", "")
        check("eg_repo_status (not initialised): answers", result.get("ok") is True, str(result)[:200])
        check("eg_repo_status: still carries no absolute checkout path",
              str(REPO).lower() not in text.lower() and REPO.as_posix().lower() not in text.lower(), text[:300])
        check("eg_repo_status: points at eg_status `cli` instead of a bare `awbp init`",
              "eg_status" in text and "`cli`" in text, text[:300])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_status_gives_the_runnable_command, test_status_reports_roots, test_instructions_name_the_harness,
                 test_installed_skill_runs_the_harness, test_in_repo_skill_stays_portable,
                 test_redaction_still_holds_elsewhere):
        try:
            test()
        except Exception as exc:                          # noqa: BLE001  a crash is a failure, not a skip
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}"[:300])
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
