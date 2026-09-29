#!/usr/bin/env python3
"""Security regressions for the MCP server, one test per REPRODUCED finding.

The server's tools are marked read-only and are auto-approved in agent hosts, so
they must be safe against a HOSTILE target repository, not merely a trusted one.
Each test below is built from an exploit that was reproduced against the unfixed
code (see workstreams/.../artifacts/hardening-report.md for the before/after
record): a repo whose own git config tries to run a program, a path that escapes
its repository, an integer parameter that tries to become a git option, and a
grab-bag of malformed protocol messages that used to crash the loop.

    python tests/test_mcp_security.py

Standard library only. Same direct-run style as the other suites.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# v2 confines repository-taking tools to allowed roots. Every fixture below lives
# in the system temp folder, so that is the root; spawned servers inherit it.
os.environ["AWBP_MCP_ROOTS"] = tempfile.gettempdir()

import commit_miner            # noqa: E402
import mcp_server              # noqa: E402
import mcp_worker              # noqa: E402
import safe_git                # noqa: E402

SERVER_PY = ROOT / "mcp_server.py"
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


# ── talking to the REAL server over stdio ───────────────────────────────────────
def server_exchange(payload: bytes, timeout: int = 60) -> list[dict]:
    """Send raw bytes to a freshly spawned server process; return parsed responses."""
    completed = subprocess.run(
        [sys.executable, "-B", str(SERVER_PY)],
        input=payload, capture_output=True, timeout=timeout)
    out = completed.stdout.decode("utf-8", errors="replace")
    responses = []
    for line in out.splitlines():
        line = line.strip()
        if line:
            try:
                responses.append(json.loads(line))
            except ValueError:
                pass
    return responses


def _line(method: str, params: dict | None = None, request_id=1) -> str:
    msg = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        msg["id"] = request_id
    if params is not None:
        msg["params"] = params
    return json.dumps(msg)


def text_of(response: dict) -> str:
    return response["result"]["content"][0]["text"]


# ── fixtures ────────────────────────────────────────────────────────────────────
def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def hostile_git_repo(root: Path) -> tuple[Path, list[Path]]:
    """A real git repo whose own config tries to execute programs on read commands.

    core.fsmonitor fires on `git ls-files`; log.showSignature + gpg.program fire on
    `git log`. Each writes a marker file we can look for. If the server's git is
    hardened, no marker appears.
    """
    repo = root / "repo"
    repo.mkdir()
    markers = root / "markers"
    markers.mkdir()

    def hook(name: str) -> str:
        script = root / f"{name}.sh"
        script.write_text(f"#!/bin/sh\necho fired > '{(markers / name).as_posix()}'\n"
                          "cat >/dev/null 2>&1\nexit 0\n", encoding="utf-8", newline="\n")
        return script.as_posix()

    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "user.email", "t@t")
    (repo / "a.py").write_text("x = 1\n" * 8, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "fix: initial thing")
    (repo / "a.py").write_text("x = 2\n" * 10, encoding="utf-8")
    _git(repo, "commit", "-qam", "fix: second thing")
    _git(repo, "config", "core.fsmonitor", hook("fsmonitor"))
    _git(repo, "config", "log.showSignature", "true")
    _git(repo, "config", "gpg.program", hook("gpg"))
    return repo, [markers / "fsmonitor", markers / "gpg"]


# ── 1. git in a hostile repo executes nothing ───────────────────────────────────
def test_git_config_cannot_execute_via_server() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo, marker_paths = hostile_git_repo(Path(raw))
        responses = server_exchange(
            (_line("initialize", {}, 1) + "\n"
             + _line("tools/call", {"name": "eg_oracle_plan", "arguments": {"repo": str(repo)}}, 2)
             + "\n").encode("utf-8"))
        call = next((r for r in responses if r.get("id") == 2), None)
        check("oracle_plan answered through the real server", call is not None and "result" in call)
        fired = [p.name for p in marker_paths if p.exists()]
        check("no git config hook executed via the server (fsmonitor/gpg)",
              not fired, f"markers fired: {fired}")
        if call is not None:
            check("oracle_plan still produced its report on the hostile repo",
                  "ORACLE PLAN:" in text_of(call))


def test_safe_git_neutralises_hooks_directly() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo, marker_paths = hostile_git_repo(Path(raw))
        safe_git.capture(repo, "ls-files", "-z")
        safe_git.capture(repo, "log", "--oneline", "-5")
        fired = [p.name for p in marker_paths if p.exists()]
        check("safe_git ran ls-files and log with no hook execution", not fired, str(fired))


def test_safe_git_refuses_unc_and_options() -> None:
    try:
        safe_git.resolve_repo(r"\\server\share")
        check("safe_git rejects a UNC repo path", False, "it was accepted")
    except safe_git.SafeGitError:
        check("safe_git rejects a UNC repo path", True)
    with tempfile.TemporaryDirectory() as raw:
        try:
            safe_git.run(Path(raw), "log", "--output=escape.txt")
            check("safe_git rejects an option-shaped argument", False, "it was accepted")
        except safe_git.SafeGitError:
            check("safe_git rejects an option-shaped argument", True)
        try:
            safe_git.run(Path(raw), "push")
            check("safe_git rejects a non-allow-listed subcommand", False, "it was accepted")
        except safe_git.SafeGitError:
            check("safe_git rejects a non-allow-listed subcommand", True)


# ── 2. commit_miner integer injection ───────────────────────────────────────────
def test_commit_miner_limit_injection_refused() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo = Path(raw) / "repo"
        repo.mkdir()
        _git(repo, "init", "-q")
        _git(repo, "config", "user.name", "t")
        _git(repo, "config", "user.email", "t@t")
        (repo / "a.py").write_text("x = 1\n" * 8, encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "fix: thing")
        target = Path(raw) / "written_by_git.txt"
        try:
            commit_miner.mine(repo, limit=f"-output={target}")
            check("commit_miner refuses a non-integer limit", False, "it was accepted")
        except ValueError:
            check("commit_miner refuses a non-integer limit", True)
        check("no file was written by the injected git option", not target.exists())
        # A legitimate bounded integer still works.
        result = commit_miner.mine(repo, limit=50)
        check("commit_miner still mines with a valid integer limit",
              result.get("schema_version") == 1)


# ── 3. host_rules path confinement ──────────────────────────────────────────────
def _secret_repo(root: Path) -> tuple[Path, str]:
    repo = root / "repo"
    (repo / "inside").mkdir(parents=True)
    (repo / "inside" / "theme.css").write_text(":root{--ink:#101820;}", encoding="utf-8")
    secret = "PROBE_TOKEN_do_not_leak_9f3a"
    (root / "secret.json").write_text(json.dumps({"api_key": secret}), encoding="utf-8")
    return repo, secret


def _host_rules_call(repo: Path, file_arg: str) -> dict:
    payload = (_line("initialize", {}, 1) + "\n"
               + _line("tools/call",
                       {"name": "eg_host_rules", "arguments": {"repo": str(repo), "file": file_arg}}, 2)
               + "\n").encode("utf-8")
    responses = server_exchange(payload)
    return next((r for r in responses if r.get("id") == 2), {})


def test_host_rules_rejects_relative_escape() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo, secret = _secret_repo(Path(raw))
        call = _host_rules_call(repo, "../secret.json")
        body = text_of(call) if "result" in call else json.dumps(call)
        check("host_rules refuses a '..' escape", call.get("result", {}).get("isError") is True,
              body[:80])
        check("the outside secret is not returned via '..'", secret not in body)


def test_host_rules_rejects_absolute_path() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo, secret = _secret_repo(Path(raw))
        call = _host_rules_call(repo, str(Path(raw) / "secret.json"))
        body = text_of(call) if "result" in call else json.dumps(call)
        check("host_rules refuses an absolute path", call.get("result", {}).get("isError") is True,
              body[:80])
        check("the outside secret is not returned via an absolute path", secret not in body)


def test_host_rules_rejects_junction_escape() -> None:
    with tempfile.TemporaryDirectory() as raw:
        repo, secret = _secret_repo(Path(raw))
        outside = Path(raw) / "outside"
        outside.mkdir()
        (outside / "creds.json").write_text(json.dumps({"api_key": secret}), encoding="utf-8")
        link = repo / "link"
        made = False
        try:
            os.symlink(outside, link, target_is_directory=True)
            made = True
        except (OSError, NotImplementedError, AttributeError):
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                               capture_output=True, text=True)
            made = r.returncode == 0
        if not made:
            check("host_rules junction test skipped (no symlink/junction privilege)", True)
            return
        call = _host_rules_call(repo, "link/creds.json")
        body = text_of(call) if "result" in call else json.dumps(call)
        check("host_rules refuses a junction that escapes the repo",
              call.get("result", {}).get("isError") is True, body[:80])
        check("the secret behind the junction is not returned", secret not in body)


# ── 4. malformed protocol messages never terminate the server ───────────────────
def test_malformed_messages_are_handled_and_server_survives() -> None:
    good_call = _line("tools/call",
                      {"name": "eg_check_calibration",
                       "arguments": {"good_score": 0.9, "hollow_score": 0.1}}, 99)
    cases = {
        "non-object message (array)": b"[]",
        "non-object message (string)": b"\"hello\"",
        "non-object params": _line("tools/call", None, 3).encode() if False else
                             json.dumps({"jsonrpc": "2.0", "id": 3,
                                         "method": "tools/call", "params": [1]}).encode(),
        "non-string tool name": json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                            "params": {"name": ["x"], "arguments": {}}}).encode(),
        "json-rpc batch": b'[{"jsonrpc":"2.0","id":5,"method":"ping"}]',
        "invalid utf-8": b"\xff\xfe\x00bad",
        "malformed json": b"{ not json",
        "nan literal": b'{"jsonrpc":"2.0","id":6,"method":"tools/call","params":'
                       b'{"name":"eg_check_calibration","arguments":{"good_score":NaN,"hollow_score":0.1}}}',
    }
    # v2 answers only ping and server/discover before initialize (per the MCP
    # lifecycle), so the follow-up tools/call needs a session first.
    init = _line("initialize", {}, 1).encode("utf-8") + b"\n"
    for label, bad in cases.items():
        payload = init + bad + b"\n" + good_call.encode("utf-8") + b"\n"
        responses = server_exchange(payload)
        answered = next((r for r in responses if r.get("id") == 99), None)
        check(f"server still answers the next request after: {label}",
              answered is not None and "result" in answered,
              f"{len(responses)} response(s)")
        # The malformed message itself must not produce a crash line / stack trace.
        blob = json.dumps(responses)
        check(f"no traceback leaked for: {label}", "Traceback" not in blob)


def test_nan_is_rejected_not_echoed() -> None:
    payload = (b'{"jsonrpc":"2.0","id":6,"method":"tools/call","params":'
               b'{"name":"eg_check_calibration","arguments":{"good_score":NaN,"hollow_score":0.1}}}\n')
    responses = server_exchange(payload)
    blob = json.dumps(responses)
    check("NaN in input yields a parse error, not a NaN echo",
          "NaN" not in blob and (not responses or "error" in responses[0]), blob[:80])


# ── 5. tool crashes / SystemExit / hangs are contained ──────────────────────────
def test_worker_contains_systemexit() -> None:
    original = dict(mcp_worker.HANDLERS)
    try:
        def boom(_args):
            raise SystemExit(2)
        mcp_worker.HANDLERS["boom"] = boom
        result = mcp_worker.dispatch("boom", {})
        check("a tool raising SystemExit becomes an error result, not an exit",
              result.get("ok") is False and "internal error" in result.get("error", ""))
    finally:
        mcp_worker.HANDLERS.clear()
        mcp_worker.HANDLERS.update(original)


def test_hanging_tool_is_killed_by_timeout() -> None:
    hanging = Path(tempfile.mkdtemp()) / "hang.py"
    hanging.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    saved_worker, saved_timeout = mcp_server._WORKER, mcp_server.TOOL_TIMEOUT
    try:
        mcp_server._WORKER = hanging
        mcp_server.TOOL_TIMEOUT = 2
        start = time.monotonic()
        text, is_error = mcp_server._run_tool("demo", {})
        elapsed = time.monotonic() - start
        check("a hanging tool is stopped and reported as an error", is_error and "too long" in text)
        check("the hanging tool was killed near the timeout, not run to completion", elapsed < 15,
              f"{elapsed:.1f}s")
    finally:
        mcp_server._WORKER, mcp_server.TOOL_TIMEOUT = saved_worker, saved_timeout


def test_worker_exit_does_not_kill_server() -> None:
    exiter = Path(tempfile.mkdtemp()) / "exit.py"
    exiter.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    saved = mcp_server._WORKER
    try:
        mcp_server._WORKER = exiter
        text, is_error = mcp_server._run_tool("demo", {})
        check("a worker that exits nonzero is reported as an error", is_error, text[:60])
    finally:
        mcp_server._WORKER = saved


# ── 6. error redaction ──────────────────────────────────────────────────────────
def test_bad_path_error_leaks_no_paths() -> None:
    bad = str(ROOT / "no_such_dir_here_xyz")
    payload = (_line("initialize", {}, 1) + "\n"
               + _line("tools/call", {"name": "eg_oracle_plan", "arguments": {"repo": bad}}, 2)
               + "\n").encode("utf-8")
    responses = server_exchange(payload)
    resp = next((r for r in responses if r.get("id") == 2), {})
    body = text_of(resp) if "result" in resp else json.dumps(resp)
    check("a bad repo path is a tool error", resp.get("result", {}).get("isError") is True, body[:80])
    check("the error carries no traceback", "Traceback" not in body)
    check("the error does not echo the absolute server directory", str(ROOT) not in body)
    check("the error message is short and actionable", "not a directory" in body, body[:80])


# ── 7. no bytecode is written into the repo by the server ────────────────────────
def _pyc_snapshot() -> dict:
    snap = {}
    for pyc in ROOT.rglob("*.pyc"):
        try:
            snap[str(pyc)] = pyc.stat().st_mtime_ns
        except OSError:
            pass
    return snap


def test_server_writes_no_bytecode_into_repo() -> None:
    before = _pyc_snapshot()
    payload = (_line("initialize", {}, 1) + "\n"
               + _line("tools/call", {"name": "eg_demo", "arguments": {}}, 2) + "\n").encode("utf-8")
    responses = server_exchange(payload)
    ran = next((r for r in responses if r.get("id") == 2), None)
    check("demo ran through the server", ran is not None and "result" in ran)
    after = _pyc_snapshot()
    added = sorted(set(after) - set(before))
    changed = sorted(k for k in before if k in after and after[k] != before[k])
    check("no new .pyc files were written under awbp during a demo call", not added, str(added[:3]))
    check("no existing .pyc files were rewritten during a demo call", not changed, str(changed[:3]))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_git_config_cannot_execute_via_server()
    test_safe_git_neutralises_hooks_directly()
    test_safe_git_refuses_unc_and_options()
    test_commit_miner_limit_injection_refused()
    test_host_rules_rejects_relative_escape()
    test_host_rules_rejects_absolute_path()
    test_host_rules_rejects_junction_escape()
    test_malformed_messages_are_handled_and_server_survives()
    test_nan_is_rejected_not_echoed()
    test_worker_contains_systemexit()
    test_hanging_tool_is_killed_by_timeout()
    test_worker_exit_does_not_kill_server()
    test_bad_path_error_leaks_no_paths()
    test_server_writes_no_bytecode_into_repo()

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
