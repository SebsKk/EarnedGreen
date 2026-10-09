#!/usr/bin/env python3
"""The configured hook COMMANDS fail closed when what they launch is missing, wrong or broken.

Fix round 2026-09-28, owner P1, defect N1 of the re-audit. The Claude Code hook command in
.claude/settings.json and Claude/templates/settings.json used to be
    cd "${CLAUDE_PROJECT_DIR}/Claude/hooks"; . ./protect-files.cmd; exit $LASTEXITCODE
With the Claude/hooks folder missing (the template copied without it, a wrong project dir) bash exited 1
and Windows PowerShell 0, both non-blocking, so every Edit/Write/Bash call went through unguarded. The
same happened under PowerShell when run-hook.cmd was missing or crashed (exit 1), and the Codex commands
could exit 2 with an empty stderr, which Codex does not treat as a block.

Which shells run the commands (P1-platform.json cites the sources):
  Claude Code  "sh -c on macOS and Linux, Git Bash on Windows, or PowerShell when Git Bash isn't
               installed" (code.claude.com/docs/en/hooks). macOS sh is bash in POSIX mode, Linux sh is
               often dash. Only exit 2 blocks a PreToolUse call.
  Codex        the session shell: bash/zsh/sh -c on POSIX, PowerShell -NoProfile -Command on Windows
               (codex-rs core/src/shell.rs derive_exec_args); exit 2 blocks only with a non-empty stderr
               (codex-rs hooks/src/events/pre_tool_use.rs).

Every case here must end in exit 2 with a message on stderr that names what is missing or broken, in
every shell this host has: sh, bash, bash --posix, dash and zsh when present, and on Windows the
PowerShell hook shell. None of these cases needs PowerShell to be installed, so they all run in WSL or
on a Linux or macOS machine without it.

    python -B awbp/tests/test_org_platform_hook_failclosed.py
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

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + detail if detail and not condition else ''}")


def posix_shells() -> list[tuple[str, list[str]]]:
    """(label, argv prefix) for every POSIX shell a harness may use that this host has."""
    shells: list[tuple[str, list[str]]] = []
    sh = shutil.which("sh")
    bash = None
    if ON_WINDOWS:
        # Git for Windows: usr\bin\sh.exe and usr\bin\bash.exe are the shells themselves (bin\*.exe are
        # launchers that rewrite PATH). C:\Windows\System32\bash.exe is WSL, not Git Bash: never use it.
        if sh:
            found_in = Path(sh).resolve().parent
            for usr in (found_in, found_in.parent / "usr" / "bin"):
                if usr.name.lower() == "bin" and usr.parent.name.lower() == "usr" and (usr / "sh.exe").is_file():
                    sh = str(usr / "sh.exe")
                    if (usr / "bash.exe").is_file():
                        bash = str(usr / "bash.exe")
                    break
    else:
        bash = shutil.which("bash")
    if sh:
        shells.append(("sh", [sh, "-c"]))
    if bash:
        shells.append(("bash", [bash, "-c"]))
        shells.append(("bash --posix", [bash, "--posix", "-c"]))   # what macOS /bin/sh is
    for name in ("dash", "zsh"):
        found = shutil.which(name)
        if found and (not sh or Path(found).resolve() != Path(sh).resolve()):
            shells.append((name, [found, "-c"]))
    return shells


def powershells() -> list[tuple[str, list[str]]]:
    if not ON_WINDOWS:
        return []
    out = []
    for name in ("powershell", "pwsh"):
        found = shutil.which(name)
        if found:
            out.append((name, [found, "-NoProfile", "-Command"]))
    return out


def run(argv: list[str], stdin: str, cwd: Path, env_extra: dict) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PSModuleAnalysisCachePath=str(Path(tempfile.gettempdir()) / "eg-failclosed-ModuleAnalysisCache"))
    env.update(env_extra)
    return subprocess.run(argv, input=stdin.encode("utf-8"), cwd=cwd, capture_output=True, env=env, timeout=120)


def err(done: subprocess.CompletedProcess) -> str:
    return done.stderr.decode("utf-8", "replace").strip()


def checkout_footprint() -> set[str]:
    out = {f"top:{p.name}" for p in ROOT.iterdir()}
    for rel in ("Microsoft", ".agentic", "Claude/hooks", "Codex/templates"):
        folder = ROOT / rel
        if folder.is_dir():
            out |= {f"{p.relative_to(ROOT).as_posix()}|{p.stat().st_size}|{p.stat().st_mtime_ns}" for p in folder.rglob("*") if p.is_file()}
    return out


def claude_commands() -> dict[str, str]:
    live = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8-sig"))
    template = json.loads((ROOT / "Claude" / "templates" / "settings.json").read_text(encoding="utf-8-sig"))

    def commands(cfg: dict) -> list[str]:
        return [h["command"] for group in cfg["hooks"]["PreToolUse"] for h in group["hooks"]]

    check("template hook commands equal the live ones", commands(live) == commands(template))
    found = {}
    for name in ("protect-files", "block-dangerous-command"):
        matching = [c for c in commands(live) if f"{name}.cmd" in c]
        check(f"{name} configured exactly once", len(matching) == 1, str(commands(live)))
        if len(matching) == 1:
            found[name] = matching[0]
    return found


# Each scenario: a project folder built from the checkout's Claude/hooks with one thing missing or broken.
# (name, applies to 'posix'/'powershell'/'both', builder, what stderr must contain)
def build_project(base: Path, label: str, hook: str, drop: tuple[str, ...] = (), replace: dict | None = None,
                  with_hooks: bool = True) -> Path:
    project = base / label
    folder = project / "Claude" / "hooks"
    if with_hooks:
        folder.mkdir(parents=True)
        for item in HOOKS.iterdir():
            if item.is_file() and item.name not in drop:
                shutil.copyfile(item, folder / item.name)
        for name, data in (replace or {}).items():
            (folder / name).write_bytes(data)
    else:
        project.mkdir(parents=True)
    return project


def scenarios(hook: str) -> list[tuple[str, str, dict, str]]:
    return [
        ("hooks folder missing", "both", {"with_hooks": False}, "proj-nohooks"),
        ("CLAUDE_PROJECT_DIR wrong", "both", {"absent": True}, "proj-absent"),
        (f"{hook}.cmd missing", "both", {"drop": (f"{hook}.cmd",)}, f"{hook}.cmd"),
        # sh: the command's EXIT trap reports it; PowerShell: its own error names the file it could not run.
        (f"{hook}.cmd empty (starts no launcher)", "both", {"replace": {f"{hook}.cmd": b""}},
         {"posix": "did not start its launcher", "powershell": f"{hook}.cmd"}),
        ("run-hook.sh missing", "posix", {"drop": ("run-hook.sh",)}, "run-hook.sh"),
        ("run-hook.sh crashes (exit 1)", "posix", {"replace": {"run-hook.sh": b"exit 1\n"}}, "run-hook.sh exited 1"),
        ("run-hook.cmd missing", "powershell", {"drop": ("run-hook.cmd",)}, "run-hook.cmd"),
        ("run-hook.cmd crashes (exit 1)", "powershell", {"replace": {"run-hook.cmd": b"@exit /b 1\r\n"}}, "exited 1"),
    ]


SAFE_PAYLOAD = {
    "protect-files": '{"tool_input":{"file_path":"C:/repo/src/app.py"}}',
    "block-dangerous-command": '{"tool_input":{"command":"python -m unittest"}}',
}
# Owner rule D6 (2026-10-04): block-dangerous-command now ASKS about git reset --hard and the other destructive
# commands, and denies (exit 2) only a force push to, or deletion of, the default branch; naming both main and
# master keeps this a deny whichever one the checkout's origin HEAD names.
BLOCK_PAYLOAD = {
    "protect-files": ('{"tool_input":{"file_path":"C:/repo/.env"}}', "Protected path"),
    "block-dangerous-command": ('{"tool_input":{"command":"git push --force origin main master"}}', "default branch"),
}
INSTALL_MESSAGE = "Install PowerShell 7 (pwsh)"


def has_powershell() -> bool:
    """Whether the launchers will find a PowerShell (run-hook.sh looks for powershell or pwsh on PATH)."""
    return any(shutil.which(name) for name in ("powershell", "pwsh"))


def test_claude_intact(work: Path) -> None:
    """The fail-closed wrapping must not break the working path: with the real Claude/hooks the commands allow
    a harmless call (exit 0) and block a guarded one with the hook's own reason, in every shell here. Without
    any PowerShell (F-140, release 0.7.7) protect-files, which guards secrets, still blocks and says what to
    install; the other hooks let the call through with a one time notice."""
    commands = claude_commands()
    shells = [(label, argv, "posix") for label, argv in posix_shells()] + [(label, argv, "powershell") for label, argv in powershells()]
    env = {"CLAUDE_PROJECT_DIR": str(ROOT)}
    for hook, command in commands.items():
        text = command.replace("${CLAUDE_PROJECT_DIR}", str(ROOT))
        block, reason = BLOCK_PAYLOAD[hook]
        for shell_label, argv, shell_kind in shells:
            if has_powershell():
                done = run(argv + [text], SAFE_PAYLOAD[hook], work, env)
                check(f"{shell_label}: {hook} allows a harmless call (exit 0)", done.returncode == 0, f"exit {done.returncode}: {err(done)[-300:]}")
                done = run(argv + [text], block, work, env)
                check(f"{shell_label}: {hook} blocks a guarded call with its own reason (exit 2)",
                      done.returncode == 2 and reason in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
            else:
                no_ps_env = dict(env, EG_HOOK_LOG=str(work / f"no-ps-{hook}-{shell_kind}" / "hook-events.jsonl"))
                done = run(argv + [text], SAFE_PAYLOAD[hook], work, no_ps_env)
                if hook == "protect-files":
                    check(f"{shell_label}: {hook} (guards secrets) with no PowerShell installed blocks (exit 2) and names what to install",
                          done.returncode == 2 and INSTALL_MESSAGE in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
                else:
                    check(f"{shell_label}: {hook} with no PowerShell installed lets the call through (exit 0) with a notice",
                          done.returncode == 0 and INSTALL_MESSAGE in err(done), f"exit {done.returncode}: {err(done)[-300:]}")


def test_claude(work: Path) -> None:
    commands = claude_commands()
    shells = [(label, argv, "posix") for label, argv in posix_shells()] + [(label, argv, "powershell") for label, argv in powershells()]
    if not shells:
        SKIP.append("no POSIX shell and no PowerShell here: Claude command cases")
        return
    if not powershells():
        SKIP.append("PowerShell hook-shell cases run only on Windows (Claude Code uses PowerShell only there)")
    for hook, command in commands.items():
        for index, (title, kind, spec, marker) in enumerate(scenarios(hook)):
            label = {"hooks folder missing": "proj-nohooks", "CLAUDE_PROJECT_DIR wrong": "proj-absent"}.get(title, "proj") + f"-{hook}-{index}"
            if spec.get("absent"):
                project = work / label
            else:
                project = build_project(work, label, hook, spec.get("drop", ()), spec.get("replace"), spec.get("with_hooks", True))
            # The harness substitutes the placeholder and also exports the variable (Claude Code docs).
            text = command.replace("${CLAUDE_PROJECT_DIR}", str(project))
            env = {"CLAUDE_PROJECT_DIR": str(project)}
            for shell_label, argv, shell_kind in shells:
                if kind not in ("both", shell_kind):
                    continue
                done = run(argv + [text], SAFE_PAYLOAD[hook], work, env)
                expected = marker[shell_kind] if isinstance(marker, dict) else marker
                check(f"{shell_label}: {hook} with {title} blocks (exit 2) and says so",
                      done.returncode == 2 and expected in err(done),
                      f"exit {done.returncode}: {err(done)[-300:]}")


def test_codex(work: Path) -> None:
    codex = tomllib.loads((CODEX / "config.toml").read_text(encoding="utf-8"))
    hook = dict(codex["hooks"]["PreToolUse"][0]["hooks"][0])
    fake = work / "fake-git"
    fake.mkdir()
    (fake / "git").write_bytes(b'#!/bin/sh\nif [ -n "$EG_FAKE_TOPLEVEL" ]; then echo "$EG_FAKE_TOPLEVEL"; exit 0; fi\n'
                               b"echo 'fatal: not a git repository' >&2\nexit 128\n")
    (fake / "git").chmod(0o755)
    (fake / "git.cmd").write_bytes(b"@echo off\r\nif not defined EG_FAKE_TOPLEVEL (echo fatal: not a git repository 1>&2 & exit /b 128)\r\n"
                                   b"echo %EG_FAKE_TOPLEVEL%\r\n")
    normal = '{"tool_name":"apply_patch","tool_input":{"command":"*** Update File: src/app.py"}}'
    cases = [
        ("run-hook.sh crashes (exit 1)", "posix", {"run-hook.sh": b"exit 1\n"}, "run-hook.sh exited 1"),
        ("run-hook.sh exits 2 silently", "posix", {"run-hook.sh": b"exit 2\n"}, "Earned Green hook blocked this patch"),
        ("run-hook.cmd crashes (exit 1)", "powershell", {"run-hook.cmd": b"@exit /b 1\r\n"}, "run-hook.cmd exited 1"),
        ("run-hook.cmd exits 2 silently", "powershell", {"run-hook.cmd": b"@exit /b 2\r\n"}, "Earned Green hook blocked this patch"),
    ]
    runners = [(label, argv, "posix") for label, argv in posix_shells()] + [(label, argv, "powershell") for label, argv in powershells()]
    for index, (title, kind, replace, marker) in enumerate(cases):
        repo = work / f"codex-repo-{index}"
        hooks = repo / ".codex" / "hooks"
        hooks.mkdir(parents=True)
        sub = repo / "src"
        sub.mkdir()
        for name in ("protect-eval-files.ps1", "run-hook.sh", "run-hook.cmd"):
            shutil.copyfile(CODEX / name, hooks / name)
        for name, data in replace.items():
            (hooks / name).write_bytes(data)
        env = {"EG_FAKE_TOPLEVEL": str(repo).replace("\\", "/"), "PATH": str(fake) + os.pathsep + os.environ.get("PATH", "")}
        for shell_label, argv, shell_kind in runners:
            if shell_kind != kind:
                continue
            text = hook["command"] if kind == "posix" else hook["command_windows"]
            done = run(argv + [text], normal, sub, env)
            check(f"Codex {shell_label}: {title} blocks (exit 2) with a reason on stderr (Codex needs one)",
                  done.returncode == 2 and marker in err(done), f"exit {done.returncode}: {err(done)[-300:]}")
    # Codex falls back to cmd.exe as the session shell when it finds no PowerShell, and runs a hook as
    # `cmd.exe /C "<command>"` (codex-rs hooks/src/engine/command_runner.rs). command_windows is PowerShell,
    # so under cmd it must still block, with a reason.
    if ON_WINDOWS:
        comspec = os.environ.get("COMSPEC", str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe"))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run(f'"{comspec}" /C "{hook["command_windows"]}"', input=normal.encode("utf-8"), cwd=work,
                              capture_output=True, env=env, timeout=120)
        reason = done.stderr.decode("utf-8", "replace")
        check("Codex cmd.exe (fallback session shell): command_windows blocks (exit 2) with a reason on stderr",
              done.returncode == 2 and "needs PowerShell" in reason, f"exit {done.returncode}: {reason[-300:]}")
    else:
        SKIP.append("the cmd.exe fallback of Codex exists only on Windows")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    work = Path(tempfile.mkdtemp(prefix="eg-failclosed-"))
    before = checkout_footprint()
    try:
        test_claude_intact(work)
        test_claude(work)
        test_codex(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    appeared = sorted(checkout_footprint() - before)
    check("the run left the checkout unchanged", not appeared, str(appeared))
    shells = ", ".join(label for label, _ in posix_shells() + powershells()) or "none"
    print(f"shells: {shells}")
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
