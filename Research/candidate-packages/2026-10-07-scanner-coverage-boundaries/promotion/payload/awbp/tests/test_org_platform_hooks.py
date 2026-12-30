#!/usr/bin/env python3
"""The safety hooks run on every platform the harnesses run on, and fail closed.

Org-readiness round 2026-09-28, owner O5, item 1. The Claude Code hooks in .claude/settings.json and
Claude/templates/settings.json, and the Codex hook in Codex/templates/config.toml, used to run the literal
`powershell`, which does not exist on macOS, Linux or WSL: the hook exited 127, which both harnesses treat
as a non-blocking error, so secret, Stable-surface and destructive-command protection switched off
silently. They now run a launcher that uses powershell or pwsh and exits 2 (the only blocking code) with
the reason on stderr when the hook crashes. With no PowerShell at all (F-140, release 0.7.7, owner rule D6)
only a hook marked "# eg-hook: guards-secrets" (protect-files) blocks and says why; every other hook lets
the call through and the first one prints a one time notice.

How each harness runs a command hook (the docs are cited in owner-decisions/O5-platform.json):
  Claude Code  sh -c on macOS/Linux, Git Bash on Windows, PowerShell when Git Bash is missing;
               ${CLAUDE_PROJECT_DIR} is substituted into the command and exported.
  Codex        the session shell with the session cwd (possibly a subdirectory); command_windows
               replaces command on Windows; exit 2 blocks only with a non-empty stderr.

This suite runs the configured commands exactly, with the shells this host has. The fail-closed cases need
only a POSIX sh, so they run on a Linux or macOS machine with no PowerShell at all, which is the case they
guard. No real git runs: a stand-in `git` answers rev-parse for the Codex cases.

    python -B awbp/tests/test_org_platform_hooks.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOOKS = ROOT / "Claude" / "hooks"
CODEX = ROOT / "Codex" / "templates"
ON_WINDOWS = os.name == "nt"
INSTALL_MESSAGE = "Install PowerShell 7 (pwsh)"

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + detail if detail and not condition else ''}")


def skip(reason: str) -> None:
    SKIP.append(reason)


def find_sh() -> str | None:
    sh = shutil.which("sh")
    if sh and ON_WINDOWS:
        # Git for Windows' bin\sh.exe puts its own git first on PATH; usr\bin\sh.exe keeps the PATH we set.
        plain = Path(sh).resolve().parent.parent / "usr" / "bin" / "sh.exe"
        if plain.is_file():
            return str(plain)
    return sh


def find_powershell() -> str | None:
    names = ("powershell", "pwsh") if ON_WINDOWS else ("pwsh", "powershell")
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


SH = find_sh()
PS = find_powershell()


def checkout_footprint() -> set[str]:
    """What a run could write into the checkout: its top-level entries and the files under the folders a hook,
    a Context Pack or a PowerShell cache would land in (with size and time, so a rewrite shows too)."""
    out = {f"top:{p.name}" for p in ROOT.iterdir()}
    for rel in ("Microsoft", ".agentic", "Runtime/session", "Evals/local", "Claude/hooks", "Codex/templates"):
        folder = ROOT / rel
        if folder.is_dir():
            out |= {f"{p.relative_to(ROOT).as_posix()}|{p.stat().st_size}|{p.stat().st_mtime_ns}" for p in folder.rglob("*") if p.is_file()}
    return out


def run(argv: list[str], stdin: str, cwd: Path, env_extra: dict | None = None, path: str | None = None) -> subprocess.CompletedProcess:
    # A child PowerShell with no resolvable LocalApplicationData writes its module cache into its working
    # directory; every child here runs in a scratch folder and gets an explicit cache path.
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PSModuleAnalysisCachePath=str(Path(tempfile.gettempdir()) / "eg-org-hooks-ModuleAnalysisCache"))
    env.update(env_extra or {})
    if path is not None:
        env["PATH"] = path
    return subprocess.run(argv, input=stdin.encode("utf-8"), cwd=cwd, capture_output=True, env=env, timeout=120)


def err(done: subprocess.CompletedProcess) -> str:
    return done.stderr.decode("utf-8", "replace").strip()


def no_powershell_path(work: Path) -> str | None:
    """A PATH on which sh is found and nothing named powershell or pwsh is."""
    if not SH:
        return None
    if ON_WINDOWS:
        return str(Path(SH).parent)
    folder = work / "bin-no-powershell"
    folder.mkdir(exist_ok=True)
    link = folder / "sh"
    if not link.exists():
        os.symlink(SH, link)
    return str(folder)


# --- static: the configurations name the launchers, never a bare interpreter ---------------------------

def test_configuration() -> tuple[list[str], dict]:
    live = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8-sig"))
    template = json.loads((ROOT / "Claude" / "templates" / "settings.json").read_text(encoding="utf-8-sig"))

    def commands(cfg: dict) -> list[str]:
        return [h["command"] for group in cfg["hooks"]["PreToolUse"] for h in group["hooks"]]

    live_cmds = commands(live)
    check("template hook commands equal the live ones", live_cmds == commands(template), f"{live_cmds} vs {commands(template)}")
    check("two Claude hooks configured", len(live_cmds) == 2, str(live_cmds))
    for cmd in live_cmds:
        check(f"Claude command does not start a bare PowerShell: {cmd}",
              not cmd.lstrip().lower().startswith(("powershell", "pwsh")))
        check(f"Claude command uses the documented ${{CLAUDE_PROJECT_DIR}} placeholder: {cmd}", "${CLAUDE_PROJECT_DIR}" in cmd)
        # P1 (re-audit N1): `exit $LASTEXITCODE` exited 0 under PowerShell when the entry point never ran. The
        # command now sets an sh EXIT trap first and ends with an exit that is 0 only on the entry point's
        # success token (99); awbp/tests/test_org_platform_hook_failclosed.py runs the broken cases.
        check(f"Claude command starts with the sh EXIT trap and ends with the fail-closed PowerShell exit: {cmd}",
              cmd.lstrip().startswith("{ \\trap '") and cmd.rstrip().endswith("exit $(( 2 - 2 * !($LASTEXITCODE - 99) ))"))
    for name in ("run-hook.sh", "run-hook.cmd", "protect-files.cmd", "block-dangerous-command.cmd",
                 "protect-files.ps1", "block-dangerous-command.ps1"):
        check(f"Claude/hooks/{name} exists", (HOOKS / name).is_file())
    def data(path: Path) -> bytes:
        return path.read_bytes() if path.is_file() else b""

    marked = sorted(p.name for p in [*HOOKS.glob("*.ps1"), *CODEX.glob("*.ps1")]
                    if any(line.strip() == "# eg-hook: guards-secrets" for line in p.read_text(encoding="utf-8-sig").splitlines()))
    check("F-140: only protect-files.ps1 is marked as guarding secrets (it alone blocks with no PowerShell)",
          marked == ["protect-files.ps1"], str(marked))
    for name in ("run-hook.sh", "run-hook.cmd"):
        check(f"Codex/templates/{name} is byte-identical to Claude/hooks/{name}",
              (CODEX / name).is_file() and data(CODEX / name) == data(HOOKS / name))
    for path in (HOOKS / "run-hook.sh", CODEX / "run-hook.sh"):
        check(f"{path.relative_to(ROOT)} has LF endings (sh cannot read CR)", path.is_file() and b"\r" not in data(path))
    for path in (HOOKS / "run-hook.cmd", HOOKS / "protect-files.cmd", HOOKS / "block-dangerous-command.cmd", CODEX / "run-hook.cmd"):
        raw = data(path)
        check(f"{path.relative_to(ROOT)} has CRLF endings (cmd.exe)", b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b""))
    for shim in ("protect-files.cmd", "block-dangerous-command.cmd"):
        sh_lines = [l for l in data(HOOKS / shim).decode("ascii", "replace").splitlines() if l.startswith(":;")]
        check(f"{shim}: its sh lines each end in a comment, so a CR cannot reach sh",
              bool(sh_lines) and all(l.rstrip().endswith("#") or l.startswith(":; #") for l in sh_lines))

    codex = tomllib.loads((CODEX / "config.toml").read_text(encoding="utf-8"))
    hook = dict(codex["hooks"]["PreToolUse"][0]["hooks"][0])
    hook.setdefault("command_windows", hook.get("command", ""))
    check("Codex template has a POSIX command and a command_windows", bool(hook.get("command")) and bool(hook.get("command_windows")))
    for key in ("command", "command_windows"):
        value = hook.get(key, "")
        check(f"Codex {key} finds the hooks from the git root, not the session cwd", "git rev-parse --show-toplevel" in value)
        check(f"Codex {key} does not start a bare PowerShell", not value.lstrip().lower().startswith(("powershell", "pwsh")))
    return live_cmds, hook


# --- dynamic: the commands as the harnesses run them ---------------------------------------------------

# Owner rule D6 (2026-10-04): block-dangerous-command now ASKS about git reset --hard and the other destructive
# commands, and denies (exit 2) only a force push to, or deletion of, the default branch; naming both main and
# master keeps this a deny whichever one the checkout's origin HEAD names.
# The hooks that keep blocking with no PowerShell: their file carries "# eg-hook: guards-secrets" (F-140).
GUARDS_SECRETS = {"protect-files"}
PAYLOADS = {
    "protect-files": ('{"tool_input":{"file_path":"C:/repo/src/app.py"}}', '{"tool_input":{"file_path":"C:/repo/.env"}}', "Protected path"),
    "block-dangerous-command": ('{"tool_input":{"command":"python -m unittest"}}', '{"tool_input":{"command":"git push --force origin main master"}}', "default branch"),
}


def test_claude_commands(commands: list[str], work: Path) -> None:
    env = {"CLAUDE_PROJECT_DIR": str(ROOT)}
    no_ps = no_powershell_path(work)
    for name, (allow, block, reason) in PAYLOADS.items():
        matching = [c for c in commands if f"{name}.cmd" in c]
        if len(matching) != 1:
            check(f"{name} configured exactly once", False, str(commands))
            continue
        command = matching[0].replace("${CLAUDE_PROJECT_DIR}", str(ROOT))
        if SH:
            # F-140: no PowerShell. Each hook gets its own fresh hook log folder, so the one time notice shows.
            log = work / f"no-ps-log-{name}" / "hook-events.jsonl"
            no_ps_env = dict(env, EG_HOOK_LOG=str(log))
            done = run([SH, "-c", command], allow, work, no_ps_env, no_ps)
            if name in GUARDS_SECRETS:
                check(f"sh: {name} (guards secrets) with no PowerShell installed blocks (exit 2), says why and names what to install",
                      done.returncode == 2 and INSTALL_MESSAGE in err(done) and "secret files" in err(done),
                      f"exit {done.returncode}: {err(done)[-300:]}")
            else:
                notice = done.stdout.decode("utf-8", "replace")
                check(f"sh: {name} with no PowerShell installed lets the call through (exit 0) with a notice naming what to install",
                      done.returncode == 0 and INSTALL_MESSAGE in err(done) and '"systemMessage"' in notice,
                      f"exit {done.returncode}: {err(done)[-300:]}")
                again = run([SH, "-c", command], allow, work, no_ps_env, no_ps)
                check(f"sh: {name} with no PowerShell shows the notice once (second call exit 0, silent)",
                      again.returncode == 0 and not err(again) and not again.stdout.strip(),
                      f"exit {again.returncode}: {err(again)[-300:]}")
                rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
                check(f"sh: {name} with no PowerShell counts each skip in the hook log",
                      len(rows) == 2 and all(r.get("decision") == "skip" and r.get("rule") == "no-powershell"
                                             and r.get("hook") == name for r in rows), str(rows))
            if PS:
                done = run([SH, "-c", command], allow, work, env)
                check(f"sh: {name} allows a harmless call (exit 0)", done.returncode == 0, f"exit {done.returncode}: {err(done)[-300:]}")
                done = run([SH, "-c", command], block, work, env)
                check(f"sh: {name} blocks with its own reason (exit 2)", done.returncode == 2 and reason in err(done),
                      f"exit {done.returncode}: {err(done)[-300:]}")
            else:
                skip(f"sh: {name} allow/block end-to-end needs PowerShell (the no-PowerShell case ran)")
        else:
            skip(f"no POSIX sh here: {name} sh cases")
        if ON_WINDOWS and PS:
            done = run([PS, "-NoProfile", "-Command", command], allow, work, env)
            check(f"PowerShell shell: {name} allows (exit 0)", done.returncode == 0, f"exit {done.returncode}: {err(done)[-300:]}")
            done = run([PS, "-NoProfile", "-Command", command], block, work, env)
            check(f"PowerShell shell: {name} blocks with its own reason (exit 2)", done.returncode == 2 and reason in err(done),
                  f"exit {done.returncode}: {err(done)[-300:]}")
            system32 = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
            done = run([PS, "-NoProfile", "-Command", command], allow, work, env, system32)
            check(f"PowerShell shell: {name} with no PowerShell on PATH blocks and names what to install",
                  done.returncode == 2 and INSTALL_MESSAGE in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
        elif not ON_WINDOWS:
            skip("Claude Code uses a PowerShell hook shell only on Windows")


def test_crash_and_missing(work: Path) -> None:
    folder = work / "crash hooks"
    folder.mkdir()
    for name in ("run-hook.sh", "run-hook.cmd"):
        if not (HOOKS / name).is_file():
            check(f"Claude/hooks/{name} exists for the crash cases", False)
            return
        shutil.copyfile(HOOKS / name, folder / name)
    (folder / "crash.ps1").write_text("exit 1\n", encoding="ascii")
    if SH:
        done = run([SH, str(folder / "run-hook.sh"), "absent.ps1"], "{}", work)
        check("run-hook.sh: a missing hook blocks (exit 2)", done.returncode == 2 and "is missing" in err(done), err(done)[-200:])
        done = run([SH, str(folder / "run-hook.sh")], "{}", work)
        check("run-hook.sh: no hook name blocks (exit 2)", done.returncode == 2 and "without a hook name" in err(done), err(done)[-200:])
        if PS:
            done = run([SH, str(folder / "run-hook.sh"), "crash.ps1"], "{}", work)
            check("run-hook.sh: a hook that crashes with exit 1 blocks (exit 2) and says so",
                  done.returncode == 2 and "exited 1" in err(done), f"exit {done.returncode}: {err(done)[-200:]}")
        else:
            skip("run-hook.sh crash case needs PowerShell to run the crashing hook")
    else:
        skip("no POSIX sh here: run-hook.sh crash/missing cases")
    if ON_WINDOWS:
        cmd = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe")
        done = run([cmd, "/d", "/c", str(folder / "run-hook.cmd"), "crash.ps1"], "{}", work)
        check("run-hook.cmd: a hook that crashes with exit 1 blocks (exit 2) and says so",
              done.returncode == 2 and "exited 1" in err(done), f"exit {done.returncode}: {err(done)[-200:]}")
        done = run([cmd, "/d", "/c", str(folder / "run-hook.cmd"), "absent.ps1"], "{}", work)
        check("run-hook.cmd: a missing hook blocks (exit 2)", done.returncode == 2 and "is missing" in err(done), err(done)[-200:])


def test_codex(hook: dict, work: Path) -> None:
    repo = work / "codex repo"
    (repo / ".codex" / "hooks").mkdir(parents=True)
    sub = repo / "src" / "deep"
    sub.mkdir(parents=True)
    for name in ("protect-eval-files.ps1", "run-hook.sh", "run-hook.cmd"):
        if (CODEX / name).is_file():
            shutil.copyfile(CODEX / name, repo / ".codex" / "hooks" / name)
    fake = work / "fake-git"
    fake.mkdir()
    (fake / "git").write_bytes(b'#!/bin/sh\nif [ -n "$EG_FAKE_TOPLEVEL" ]; then echo "$EG_FAKE_TOPLEVEL"; exit 0; fi\n'
                               b"echo 'fatal: not a git repository' >&2\nexit 128\n")
    (fake / "git").chmod(0o755)
    (fake / "git.cmd").write_bytes(b"@echo off\r\nif not defined EG_FAKE_TOPLEVEL (echo fatal: not a git repository 1>&2 & exit /b 128)\r\n"
                                   b"echo %EG_FAKE_TOPLEVEL%\r\n")
    top = str(repo).replace("\\", "/")
    hidden = '{"tool_name":"apply_patch","tool_input":{"command":"*** Update File: Evals/hidden/grade.py"}}'
    normal = '{"tool_name":"apply_patch","tool_input":{"command":"*** Update File: src/app.py"}}'
    base_path = os.environ.get("PATH", "")
    if SH:
        posix = hook["command"]
        no_ps = no_powershell_path(work)
        log = work / "no-ps-log-codex" / "hook-events.jsonl"
        done = run([SH, "-c", posix], normal, sub, {"EG_FAKE_TOPLEVEL": top, "EG_HOOK_LOG": str(log)}, str(fake) + os.pathsep + no_ps)
        check("Codex POSIX: no PowerShell installed lets the patch through (exit 0, F-140) with a notice naming what to install",
              done.returncode == 0 and INSTALL_MESSAGE in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
        done = run([SH, "-c", posix], normal, sub, {"EG_FAKE_TOPLEVEL": ""}, str(fake) + os.pathsep + no_ps)
        check("Codex POSIX: no git root blocks (exit 2, message on stderr)",
              done.returncode == 2 and "not found under the git root" in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
        if PS:
            done = run([SH, "-c", posix], hidden, sub, {"EG_FAKE_TOPLEVEL": top}, str(fake) + os.pathsep + base_path)
            check("Codex POSIX: a hidden-eval patch from a subdirectory is blocked with the hook's reason",
                  done.returncode == 2 and "immutable evaluation material" in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
            done = run([SH, "-c", posix], normal, sub, {"EG_FAKE_TOPLEVEL": top}, str(fake) + os.pathsep + base_path)
            check("Codex POSIX: an ordinary patch from a subdirectory is allowed", done.returncode == 0,
                  f"exit {done.returncode}: {err(done)[-300:]}")
        else:
            skip("Codex POSIX allow/block end-to-end needs PowerShell (the fail-closed cases ran)")
    else:
        skip("no POSIX sh here: Codex POSIX cases")
    if ON_WINDOWS and PS:
        windows = hook["command_windows"]
        done = run([PS, "-NoProfile", "-Command", windows], hidden, sub, {"EG_FAKE_TOPLEVEL": top}, str(fake) + os.pathsep + base_path)
        check("Codex Windows: a hidden-eval patch from a subdirectory is blocked with the hook's reason",
              done.returncode == 2 and "immutable evaluation material" in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
        done = run([PS, "-NoProfile", "-Command", windows], normal, sub, {"EG_FAKE_TOPLEVEL": top}, str(fake) + os.pathsep + base_path)
        check("Codex Windows: an ordinary patch from a subdirectory is allowed", done.returncode == 0, f"exit {done.returncode}: {err(done)[-300:]}")
        done = run([PS, "-NoProfile", "-Command", windows], normal, sub, {"EG_FAKE_TOPLEVEL": ""}, str(fake) + os.pathsep + base_path)
        check("Codex Windows: no git root blocks (exit 2, message on stderr)",
              done.returncode == 2 and "not found under the git root" in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
        system32 = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
        done = run([PS, "-NoProfile", "-Command", windows], normal, sub, {"EG_FAKE_TOPLEVEL": top}, str(fake) + os.pathsep + system32)
        check("Codex Windows: no PowerShell on PATH blocks and names what to install",
              done.returncode == 2 and INSTALL_MESSAGE in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
    elif not ON_WINDOWS:
        skip("command_windows runs only on Windows")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    commands, codex_hook = test_configuration()
    work = Path(tempfile.mkdtemp(prefix="eg-org-hooks-"))
    before = checkout_footprint()
    try:
        test_claude_commands(commands, work)
        test_crash_and_missing(work)
        test_codex(codex_hook, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    appeared = sorted(checkout_footprint() - before)
    check("the run left the checkout unchanged (no PowerShell cache, pack or report written into it)", not appeared, appeared)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for reason in SKIP:
        print(f"SKIP: {reason}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
