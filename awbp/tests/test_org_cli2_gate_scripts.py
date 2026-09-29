#!/usr/bin/env python3
"""P2 N7: the generated .agentic/run-pre-submit.sh and .ps1 find a real Python 3.11+ and run it with -B.

Before: run-pre-submit.sh hard-coded `python3`, which on Windows Git Bash is the
Microsoft Store alias (exit 49, "Python was not found"); run-pre-submit.ps1 tried only
`python` then `py -3`, never `python3` (a pwsh host with only python3 failed), checked
no version, and ran the gate without -B, so the pack's modules wrote .agentic/__pycache__.

Both scripts now try python3, python, then `py -3`, each version-checked (3.11+),
the order tools/_python.ps1 uses (the pack cannot import that file: it lives in the
user's repository), and run the gate with -B. Each case below RUNS the script and
asks whether the gate itself ran (it rewrites .agentic/pre-submit-result.json).

    python -B awbp/tests/test_org_cli2_gate_scripts.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
SANDBOX = Path(tempfile.mkdtemp(prefix="p2-gate-scripts-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")
WINDOWS = os.name == "nt"

PASS, FAIL, NOTES = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def env(path: str | None = None) -> dict:
    # PYTHONDONTWRITEBYTECODE is dropped on purpose: run_all sets it, and it would hide a missing -B.
    out = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS", "PYTHONDONTWRITEBYTECODE")}
    out["NO_COLOR"] = "1"
    if path is not None:
        out["PATH"] = path
    return out


def git_bash_dir() -> Path | None:
    roots = []
    git = shutil.which("git")
    if git:
        here = Path(git).resolve().parent
        roots += [here.parent, here.parent.parent]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), r"C:\Program Files"):
        if base:
            roots.append(Path(base) / "Git")
    for root in roots:
        if (root / "usr" / "bin" / "bash.exe").is_file():
            return root / "usr" / "bin"
    return None


def pack() -> Path:
    ws = SANDBOX / "work space ż"
    (ws / "tests").mkdir(parents=True)
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / "tests" / "test_mod.py").write_text(
        "import unittest\nimport mod\n\n\nclass T(unittest.TestCase):\n    def test_value(self):\n"
        "        self.assertEqual(mod.value(), 1)\n", encoding="utf-8")
    for args in (("init",), ("task", "Fix a typo in the comment in mod.py.", "--state-lives-in", "none")):
        done = subprocess.run([sys.executable, "-B", str(AWBP_PY), "--workspace", str(ws), *args], cwd=SANDBOX,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env(), timeout=600)
        check(f"fixture: awbp {args[0]}", done.returncode == 0, done.stdout[-300:] + done.stderr[-300:])
    return ws


def gate_ran(ws: Path, command: list[str], path: str | None = None) -> tuple[bool, str]:
    """Run a gate script; True when the gate itself ran (it rewrote pre-submit-result.json)."""
    result = ws / ".agentic" / "pre-submit-result.json"
    cache = ws / ".agentic" / "__pycache__"
    shutil.rmtree(cache, ignore_errors=True)
    if result.exists():
        result.unlink()
    before = time.time()
    done = subprocess.run(command, cwd=SANDBOX, capture_output=True, env=env(path), timeout=600)
    text = (done.stdout + done.stderr).decode("utf-8", errors="replace")
    ran = result.is_file() and result.stat().st_mtime >= before - 1 and done.returncode in (0, 1)
    try:
        json.loads(result.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ran = False
    return ran, f"exit {done.returncode}: {text[-500:]}"


def fake_bin(name: str, files: dict[str, str | Path]) -> Path:
    """A folder holding only `files`: text becomes a script, a Path is copied."""
    folder = SANDBOX / name
    folder.mkdir(parents=True, exist_ok=True)
    for file_name, content in files.items():
        target = folder / file_name
        if isinstance(content, Path):
            shutil.copyfile(content, target)
        else:
            target.write_text(content, encoding="utf-8", newline="\n")
        target.chmod(0o755)
    return folder


def python3_only() -> Path | None:
    """A folder where the one Python is named python3 (a venv's launcher copied to that name on Windows)."""
    venv = SANDBOX / "venv3"
    done = subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], capture_output=True, timeout=300)
    if done.returncode != 0:
        return None
    if WINDOWS:
        scripts = venv / "Scripts"
        shutil.copyfile(scripts / "python.exe", scripts / "python3.exe")
        for other in ("python.exe", "pythonw.exe"):
            (scripts / other).unlink()
        return scripts
    folder = SANDBOX / "only-python3"
    folder.mkdir()
    os.symlink(venv / "bin" / "python", folder / "python3")
    return folder


def test_static(ws: Path) -> None:
    sh = (ws / ".agentic" / "run-pre-submit.sh").read_text(encoding="utf-8")
    ps1 = (ws / ".agentic" / "run-pre-submit.ps1").read_text(encoding="utf-8")
    for label, text in (("sh", sh), ("ps1", ps1)):
        check(f"{label}: runs the gate with -B", "-B .agentic/pre_submit_gate.py" in text, text[-400:])
        check(f"{label}: names python3, python and the py -3 launcher", all(word in text for word in ("python3", "python", "-3")),
              text[:700])
        check(f"{label}: checks the version (3.11+)", "3, 11" in text or "3.11" in text, text[:700])
    check("sh: still LF and still moves to the workspace first", "\r\n" not in sh and 'cd "$(dirname "$0")/.."' in sh)
    check("ps1: still moves to the workspace first", "Set-Location" in ps1 and "$PSScriptRoot" in ps1)
    check("ps1: ASCII only (Windows PowerShell reads a BOM-less file as ANSI)", ps1.isascii())


def test_sh(ws: Path) -> None:
    bash = str(git_bash_dir() / "bash.exe") if WINDOWS and git_bash_dir() else shutil.which("bash")
    if not bash:
        NOTES.append("no bash: run-pre-submit.sh was not executed")
        return
    script = str(ws / ".agentic" / "run-pre-submit.sh")
    ran, text = gate_ran(ws, [bash, script])
    check("sh: runs the gate with this host's PATH (on Windows python3 there is the Store alias)", ran, text)
    check("sh: the gate ran and wrote no bytecode into .agentic (-B)", ran and not (ws / ".agentic" / "__pycache__").exists())
    usr_bin = str(Path(bash).parent)
    only3 = python3_only()
    if only3 is None:
        NOTES.append("no venv: the python3-only case was not executed")
    else:
        ran, text = gate_ran(ws, [bash, script], os.pathsep.join([str(only3), usr_bin]) if not WINDOWS
                             else f"{only3};{usr_bin}")
        check("sh: runs the gate where the only Python is python3", ran, text)
    old = fake_bin("old-python3", {"python3": "#!/bin/sh\nexit 1\n"})
    real = Path(sys.executable)
    ran, text = gate_ran(ws, [bash, script], os.pathsep.join([str(old), str(real.parent), usr_bin]))
    check("sh: skips a python3 that fails the version check and uses python", ran, text)


def test_ps1(ws: Path) -> None:
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        NOTES.append("no PowerShell: run-pre-submit.ps1 was not executed")
        return
    script = str(ws / ".agentic" / "run-pre-submit.ps1")
    command = [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]
    ran, text = gate_ran(ws, command)
    check("ps1: runs the gate with this host's PATH", ran, text)
    check("ps1: the gate ran and wrote no bytecode into .agentic (-B)", ran and not (ws / ".agentic" / "__pycache__").exists())
    ps_dir = str(Path(exe).parent)
    system = [ps_dir] + ([str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")] if WINDOWS else ["/usr/bin", "/bin"])
    only3 = python3_only() if not (SANDBOX / "venv3").exists() else (SANDBOX / "venv3" / "Scripts" if WINDOWS
                                                                     else SANDBOX / "only-python3")
    if only3 is None:
        NOTES.append("no venv: the python3-only case was not executed")
        return
    ran, text = gate_ran(ws, command, os.pathsep.join([str(only3), *system]))
    check("ps1: runs the gate where the only Python is python3 (no python, no py)", ran, text)
    if WINDOWS:
        old = fake_bin("old-python3-cmd", {"python3.cmd": "@echo 3.8.0\r\n"})
        real = Path(sys.executable)
        ran, text = gate_ran(ws, command, os.pathsep.join([str(old), str(real.parent), *system]))
        check("ps1: skips a python3 older than 3.11 and uses python", ran, text)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        ws = pack()
        for test in (test_static, test_sh, test_ps1):
            try:
                test(ws)
            except Exception as error:  # noqa: BLE001 - a crash is a failure; the next test still runs
                check(f"{test.__name__} ran", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for line in NOTES:
        print(f"  note  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
