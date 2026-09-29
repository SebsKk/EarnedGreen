#!/usr/bin/env python3
"""setup.ps1 must report the pointers it actually refreshed.

Defect issue-setup-globalpointers-skips-repo-pointers: Setup/bootstrap/setup.ps1
runs tools/init.ps1 -Global when -GlobalPointers is given (rewriting only the
user's ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md) and tools/init.ps1
-TargetRepo <root> otherwise, yet recorded 'repository and global pointers
refreshed' in the first case. The repository's pointers were never touched.

SAFETY: setup.ps1 is NEVER run against the real repository or the real home.
The test builds a sandbox holding a COPY of setup.ps1 plus stubs:
  * tools/init.ps1 is a stub that only logs how it was called (it cannot write
    a pointer file anywhere);
  * Evals/test-wsl-isolation.ps1 is a stub that writes a passing proof;
  * wsl is shadowed by a stub wsl.bat first on PATH (no real WSL call);
  * HOME / USERPROFILE / HOMEDRIVE / HOMEPATH point at a fake home in the sandbox;
  * -SkipSelfTest skips the release gate.

    python -B tests/test_fix_setup_globalpointers.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
sys.dont_write_bytecode = True

from mcp_capabilities import powershell_executable  # noqa: E402

# The interpreter the MCP server uses (Windows PowerShell or pwsh on Windows, pwsh elsewhere).
# setup.ps1 is Windows-only and the sandbox stubs wsl with a .bat file, so off Windows, or
# with no PowerShell at all, the suite prints a SKIP line instead of crashing.
POWERSHELL = powershell_executable()

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


INIT_STUB = """param([string]$TargetRepo,[switch]$Global)
$log = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'init-calls.log'
Add-Content -Encoding UTF8 -LiteralPath $log -Value ('global=' + [bool]$Global + ';target=' + $TargetRepo + ';home=' + $HOME)
"""

ISOLATION_STUB = """param([string]$OutputPath)
$parent = Split-Path -Parent $OutputPath
if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
'{"passed": true, "type": "stub"}' | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
"""

WSL_STUB = "@echo off\r\necho codex-cli 0.0.0-stub\r\nexit /b 0\r\n"


def build(sandbox: Path) -> tuple[Path, Path, Path]:
    root = sandbox / "repo"
    (root / "Setup" / "bootstrap").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "Evals" / "local").mkdir(parents=True)
    shutil.copy2(ROOT / "Setup" / "bootstrap" / "setup.ps1", root / "Setup" / "bootstrap" / "setup.ps1")
    (root / "tools" / "init.ps1").write_text(INIT_STUB, encoding="utf-8")
    (root / "Evals" / "test-wsl-isolation.ps1").write_text(ISOLATION_STUB, encoding="utf-8")
    (root / "AGENTS.md").write_text("repo agents\n", encoding="utf-8")
    (root / "CLAUDE.md").write_text("repo claude\n", encoding="utf-8")
    bin_dir = sandbox / "bin"
    bin_dir.mkdir()
    (bin_dir / "wsl.bat").write_text(WSL_STUB, encoding="ascii")
    home = sandbox / "home"
    home.mkdir()
    return root, bin_dir, home


def run_setup(root: Path, bin_dir: Path, home: Path, *extra: str) -> tuple[subprocess.CompletedProcess, dict, list[str]]:
    log = root.parent / "init-calls.log"
    if log.exists():
        log.unlink()
    status_file = root / "Evals" / "local" / "setup-status.json"
    if status_file.exists():
        status_file.unlink()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", HOME=str(home), USERPROFILE=str(home),
               HOMEDRIVE=str(home)[:2], HOMEPATH=str(home)[2:],
               PATH=str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    done = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(root / "Setup" / "bootstrap" / "setup.ps1"), "-SkipSelfTest", *extra],
                          cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=240)
    status = {}
    if status_file.exists():
        status = json.loads(status_file.read_text(encoding="utf-8-sig"))
    calls = log.read_text(encoding="utf-8-sig").splitlines() if log.exists() else []
    return done, status, calls


def pointer_message(status: dict) -> str:
    for row in status.get("checks", []):
        if row.get("id") == "repo-pointers":
            return str(row.get("message", ""))
    return ""


def test_global_pointers(root: Path, bin_dir: Path, home: Path) -> None:
    done, status, calls = run_setup(root, bin_dir, home, "-GlobalPointers")
    check("sandbox setup ran and wrote its status", bool(status), f"exit={done.returncode} {done.stderr.strip()[-200:]}")
    check("sandbox init stub saw the FAKE home, never the real one",
          all(f"home={home}" in call for call in calls) and calls, f"{calls}")
    check("-GlobalPointers ran init.ps1 -Global only",
          len(calls) == 1 and calls[0].startswith("global=True;target=;"), f"{calls}")
    message = pointer_message(status)
    check("-GlobalPointers does not claim the repository pointers were refreshed",
          "repository and global" not in message and "repository pointers refreshed" not in message, repr(message))
    check("-GlobalPointers says the global pointers were refreshed", "global pointers refreshed" in message,
          repr(message))


def test_default_run(root: Path, bin_dir: Path, home: Path) -> None:
    done, status, calls = run_setup(root, bin_dir, home)
    check("default run refreshes the repository pointers via -TargetRepo",
          len(calls) == 1 and calls[0].startswith("global=False;target=") and str(root) in calls[0], f"{calls}")
    check("default run message is unchanged", pointer_message(status) == "repository pointers refreshed",
          repr(pointer_message(status)))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if POWERSHELL is None or os.name != "nt":
        why = ("neither Windows PowerShell nor pwsh was found (mcp_capabilities.powershell_executable())"
               if POWERSHELL is None else "setup.ps1 is Windows-only and this sandbox stubs wsl with a .bat file")
        print(f"SKIP: Setup/bootstrap/setup.ps1 was not exercised: {why}")
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 0
    raw = tempfile.mkdtemp(prefix="eg-fix-setup-")
    try:
        sandbox = Path(raw)
        root, bin_dir, home = build(sandbox)
        test_global_pointers(root, bin_dir, home)
        test_default_run(root, bin_dir, home)
        # (PowerShell itself caches under the fake AppData; only pointer files matter.)
        check("fake home received no pointer files",
              not (home / ".claude" / "CLAUDE.md").exists() and not (home / ".codex" / "AGENTS.md").exists())
        check("sandbox repository pointers untouched",
              (root / "AGENTS.md").read_text(encoding="utf-8") == "repo agents\n"
              and (root / "CLAUDE.md").read_text(encoding="utf-8") == "repo claude\n")
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
