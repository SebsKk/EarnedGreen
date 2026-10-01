#!/usr/bin/env python3
"""Windows paths with non-ASCII letters survive the trip into WSL, and setup's exit code agrees with core_ready.

Fix round 2026-09-28, owner P1, defect N2 of the re-audit. Evals/test-wsl-isolation.ps1,
Evals/adapters/providers/invoke-codex-wsl.ps1 and Setup/bootstrap/setup.ps1 read `wsl -e wslpath` output
through the PowerShell pipeline, which decodes a native command's output in the console code page. In a
console nobody set to UTF-8 (any process started from a non-console parent gets a fresh one, in the OEM
code page) a checkout under a Polish user name came back as mojibake ('pört ł' -> 'p├Ârt ┼é'), so the
isolation proof failed with 'wsl-sandbox.sh: No such file'. setup.ps1 then exited 1 (the last native exit
code leaked) while reporting core_ready true.

The PowerShell children here are started with CREATE_NO_WINDOW, so each gets such a fresh console whatever
console this suite runs in. The WSL cases need Windows with a usable WSL distribution; the setup cases
need Windows PowerShell or pwsh. Missing either is a SKIP line, never a pass.

    python -B awbp/tests/test_org_platform_wslpath.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ON_WINDOWS = os.name == "nt"
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WSL_SCRIPTS = ("Evals/test-wsl-isolation.ps1", "Evals/adapters/providers/invoke-codex-wsl.ps1", "Setup/bootstrap/setup.ps1")
NON_ASCII = ("pört ł", "Earned Green ż")

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail) if detail and not condition else ''}")


def find_powershell() -> str | None:
    for name in (("powershell", "pwsh") if ON_WINDOWS else ("pwsh",)):
        found = shutil.which(name)
        if found:
            return found
    return None


PS = find_powershell()


def sandbox_env(work: Path, label: str) -> dict:
    home = work / label
    for sub in ("AppData/Local", "AppData/Roaming", "tmp"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    return {"HOME": str(home), "USERPROFILE": str(home), "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "APPDATA": str(home / "AppData" / "Roaming"), "PSModuleAnalysisCachePath": str(home / "ModuleAnalysisCache"),
            "PYTHONDONTWRITEBYTECODE": "1"}


def ps(argv: list[str], cwd: Path, env_extra: dict, path: str | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(env_extra)
    if path is not None:
        env["PATH"] = path
    return subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass"] + argv, cwd=cwd, env=env, capture_output=True,
                          timeout=timeout, creationflags=NO_CONSOLE, stdin=subprocess.DEVNULL)


def text(data: bytes) -> str:
    return data.decode("utf-8", "replace")


def code_lines(path: Path):
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.lstrip().startswith("#"):
            yield number, line


# --- static: no wslpath output through the PowerShell pipeline ---------------------------------------------

def test_static() -> None:
    helper = (ROOT / "tools" / "_python.ps1").read_text(encoding="utf-8-sig")
    check("tools/_python.ps1 defines ConvertTo-EGWslPath and Invoke-EGNative (UTF-8 decoding of native output)",
          "function ConvertTo-EGWslPath" in helper and "function Invoke-EGNative" in helper)
    for name in WSL_SCRIPTS:
        path = ROOT / name
        piped = [f"{name}:{n}" for n, line in code_lines(path)
                 if "wslpath" in line and re.search(r"(&\s*wsl\b|\bwsl\s+@|Invoke-Quiet|Invoke-Wsl\s+@)", line)]
        check(f"{name}: wslpath output is not read through the PowerShell pipeline", not piped, piped)
        uses = "ConvertTo-EGWslPath" in path.read_text(encoding="utf-8-sig")
        check(f"{name}: converts Windows paths with ConvertTo-EGWslPath", uses)
        # Any other captured wsl output goes through Invoke-EGNative as well. The one exception is setup.ps1's
        # fallback for a checkout without tools/_python.ps1 (which setup already reports as a FAIL).
        captured = [f"{name}:{n}" for n, line in code_lines(path)
                    if (re.search(r"(^|[;{(&=|]\s*)wsl(\.exe)?\s[^#]*\|\s*Out-String", line.strip()) or re.search(r"Invoke-Quiet\s*\{\s*wsl\b", line))
                    and "Invoke-Quiet { wsl @wslTarget @Arguments }" not in line]
        check(f"{name}: no other wsl output is captured through the PowerShell pipeline", not captured, captured)


# --- dynamic: WSL ------------------------------------------------------------------------------------------

def wsl_usable() -> bool:
    if not ON_WINDOWS or not shutil.which("wsl") or not PS:
        return False
    try:
        done = subprocess.run(["wsl", "-e", "printenv", "WSL_DISTRO_NAME"], capture_output=True, timeout=120,
                              env=dict(os.environ, WSL_UTF8="1"), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0 and bool(done.stdout.strip())


def test_convert(work: Path) -> None:
    folder = work.joinpath(*NON_ASCII)
    folder.mkdir(parents=True)
    # The expected answer, read as bytes and decoded as UTF-8 here (no PowerShell involved).
    expected = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(folder)], capture_output=True, timeout=120,
                              stdin=subprocess.DEVNULL).stdout.decode("utf-8").strip()
    script = work / "convert.ps1"
    script.write_text(
        "param([string]$Root, [string]$Target)\n"
        ". (Join-Path $Root 'tools/_python.ps1')\n"
        "$converted = ConvertTo-EGWslPath $Target\n"
        "[IO.File]::WriteAllText((Join-Path $env:EG_OUT 'converted.txt'), $converted, [Text.UTF8Encoding]::new($false))\n",
        encoding="utf-8-sig")
    done = ps(["-File", str(script), str(ROOT), str(folder)], work, dict(sandbox_env(work, "home-convert"), EG_OUT=str(work)))
    out = work / "converted.txt"
    got = out.read_text(encoding="utf-8") if out.exists() else ""
    check("ConvertTo-EGWslPath returns the WSL path of a non-ASCII folder unchanged (from a fresh OEM console)",
          done.returncode == 0 and got == expected and all(part in got for part in NON_ASCII),
          f"exit {done.returncode}: got {got!r}, expected {expected!r}; {text(done.stderr)[-300:]}")
    exists = subprocess.run(["wsl", "-e", "test", "-d", got or "/nonexistent"], capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    check("the converted path exists inside WSL", exists.returncode == 0)


def test_isolation_on_non_ascii_copy(work: Path) -> None:
    # The sandbox (bubblewrap) refuses to run without its packages, so the proof cannot pass there: say so.
    have = subprocess.run(["wsl", "-e", "sh", "-c", "command -v bwrap >/dev/null && command -v socat >/dev/null"],
                          capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    if have.returncode != 0:
        SKIP.append("bubblewrap or socat is not installed in the default WSL distribution: the isolation proof from a "
                    "non-ASCII path did not run (install with sudo apt-get install -y bubblewrap socat)")
        return
    copy = work.joinpath("iso", *NON_ASCII)
    for rel in ("Evals/test-wsl-isolation.ps1", "tools/_python.ps1"):
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, copy / rel)
    shutil.copytree(ROOT / "Evals" / "isolation", copy / "Evals" / "isolation")
    report = work / "isolation.json"
    done = ps(["-File", str(copy / "Evals" / "test-wsl-isolation.ps1"), "-OutputPath", str(report)], work,
              sandbox_env(work, "home-iso"), timeout=600)
    data = json.loads(report.read_text(encoding="utf-8-sig")) if report.exists() else {}
    check("test-wsl-isolation.ps1 passes from a checkout under a non-ASCII path (fresh OEM console)",
          done.returncode == 0 and data.get("passed") is True,
          f"exit {done.returncode}: {str(data.get('evidence', ''))[-300:]} {text(done.stderr)[-300:]}")


# --- dynamic: setup's exit code and core_ready agree --------------------------------------------------------

ISOLATION_FAILS = """param([string]$OutputPath,[string]$Distro)
'{"passed": false, "type": "wsl-user-mount-namespace", "reason": "stub: the isolation probe failed"}' | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
exit 1
"""
ISOLATION_NO_REPORT = "param([string]$OutputPath,[string]$Distro)\nexit 3\n"


def setup_sandbox(work: Path, label: str, isolation_stub: str) -> tuple[Path, Path]:
    root = work / label / "repo"
    (root / "Setup" / "bootstrap").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "Evals" / "local").mkdir(parents=True)
    shutil.copyfile(ROOT / "Setup" / "bootstrap" / "setup.ps1", root / "Setup" / "bootstrap" / "setup.ps1")
    shutil.copyfile(ROOT / "setup.ps1", root / "setup.ps1")   # the documented entry point, which forwards to it
    shutil.copyfile(ROOT / "tools" / "_python.ps1", root / "tools" / "_python.ps1")
    (root / "tools" / "init.ps1").write_text("param([string]$TargetRepo,[switch]$Global)\n", encoding="utf-8")
    (root / "Evals" / "test-wsl-isolation.ps1").write_text(isolation_stub, encoding="utf-8")
    stub_bin = work / label / "bin"
    stub_bin.mkdir()
    # A stand-in wsl: a usable distribution named Stub, no Codex. No real WSL call happens.
    (stub_bin / "wsl.bat").write_text(
        "@echo off\r\n"
        "if \"%~3\"==\"WSL_DISTRO_NAME\" (echo Stub& exit /b 0)\r\n"
        "if \"%~3\"==\"HOME\" (echo /home/stub& exit /b 0)\r\n"
        "exit /b 1\r\n", encoding="ascii")
    return root, stub_bin


def run_setup(work: Path, label: str, isolation_stub: str, with_git: bool = True,
              entry: str = "Setup/bootstrap/setup.ps1") -> tuple[subprocess.CompletedProcess, dict]:
    root, stub_bin = setup_sandbox(work, label, isolation_stub)
    dirs = [str(stub_bin), str(Path(sys.executable).parent)]
    git = shutil.which("git")
    if with_git and git:
        dirs.append(str(Path(git).parent))
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    dirs += [str(Path(system_root) / "System32"), str(Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0")]
    done = ps(["-File", str(root / entry), "-SkipSelfTest"], work,
              sandbox_env(work, f"home-{label}"), path=os.pathsep.join(dirs))
    status_file = root / "Evals" / "local" / "setup-status.json"
    status = json.loads(status_file.read_text(encoding="utf-8-sig")) if status_file.exists() else {}
    return done, status


def test_setup_exit_code(work: Path) -> None:
    # The root setup.ps1 runs the bootstrap in-process and exits with $LASTEXITCODE, so a native exit code
    # left over from the last child (the failed isolation proof) used to become setup's exit code.
    for entry, label in (("setup.ps1", "iso-fails-root"), ("Setup/bootstrap/setup.ps1", "iso-fails")):
        done, status = run_setup(work, label, ISOLATION_FAILS, entry=entry)
        check(f"{entry}: a failing optional WSL isolation proof leaves core_ready true and exits 0",
              status.get("core_ready") is True and done.returncode == 0,
              f"exit {done.returncode}, core_ready {status.get('core_ready')}; {text(done.stderr)[-300:]}")
    rows = {c["id"]: c for c in status.get("checks", [])}
    iso = rows.get("wsl-isolation", {})
    check("setup.ps1: the failed optional capability is named (WARN row, optional_failed, next_action)",
          iso.get("status") == "WARN" and "fail" in iso.get("message", "").lower()
          and status.get("optional_failed") == ["wsl-isolation"] and "wsl-isolation" in status.get("next_action", ""),
          f"{iso} optional_failed={status.get('optional_failed')} next={status.get('next_action')}")
    done, status = run_setup(work, "iso-no-report", ISOLATION_NO_REPORT)
    iso = {c["id"]: c for c in status.get("checks", [])}.get("wsl-isolation", {})
    check("setup.ps1: an isolation proof that writes no report is a WARN naming it, and setup still exits 0",
          done.returncode == 0 and status.get("core_ready") is True and iso.get("status") == "WARN" and "report" in iso.get("message", ""),
          f"exit {done.returncode}: {iso} {text(done.stderr)[-300:]}")
    if shutil.which("git"):
        done, status = run_setup(work, "no-git", ISOLATION_FAILS, with_git=False)
        check("setup.ps1: a failing core check (no git) gives core_ready false and exit 1",
              status.get("core_ready") is False and done.returncode == 1,
              f"exit {done.returncode}, core_ready {status.get('core_ready')}; {text(done.stderr)[-300:]}")
    else:
        SKIP.append("git is not on PATH here: the core-failure case of setup.ps1 was not run")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_static()
    work = Path(tempfile.mkdtemp(prefix="eg-wslpath-"))
    try:
        if wsl_usable():
            test_convert(work)
            test_isolation_on_non_ascii_copy(work)
        else:
            SKIP.append("no Windows with a usable WSL distribution and PowerShell here: the wslpath and isolation cases did not run")
        if ON_WINDOWS and PS:
            test_setup_exit_code(work)
        else:
            SKIP.append("setup.ps1 is Windows-only (its sandbox stubs wsl with a .bat file): the exit-code cases did not run")
    finally:
        shutil.rmtree(work, ignore_errors=True)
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
