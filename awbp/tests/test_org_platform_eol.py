#!/usr/bin/env python3
"""Shell scripts keep LF endings, so bash in WSL, Linux and macOS can run them.

Org-readiness round 2026-09-28, owner O5, item 4. With no .gitattributes, a Windows clone (core.autocrlf=true,
the Git for Windows default) checked every .sh out with CRLF, and `bash Evals/isolation/wsl-sandbox.sh` died
with "set: pipefail\\r: invalid option name" (exit 2) instead of printing its usage (exit 64). .gitattributes
now pins *.sh to LF (and the cmd launchers to CRLF) and the working-tree scripts were converted.

The run check uses a bash that is not WSL's launcher (Git's bash on Windows) and proves itself on a CRLF copy
of the same script, which must fail the same check.

    python -B awbp/tests/test_org_platform_eol.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ON_WINDOWS = os.name == "nt"
SKIP_DIRS = {".git", "node_modules", "runs", "__pycache__"}

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + detail if detail and not condition else ''}")


def files(pattern: str) -> list[Path]:
    out = []
    for path in ROOT.rglob(pattern):
        rel = path.relative_to(ROOT).parts
        if SKIP_DIRS.intersection(rel) or rel[0] in ("Research", "Runtime"):
            continue
        out.append(path)
    return sorted(out)


def find_bash() -> str | None:
    if ON_WINDOWS:
        # C:\Windows\System32\bash.exe is WSL's launcher; use Git's own bash next to git.exe.
        for tool in ("sh", "git"):
            found = shutil.which(tool)
            if not found:
                continue
            for folder in list(Path(found).resolve().parents)[:3]:
                for candidate in (folder / "usr" / "bin" / "bash.exe", folder / "bin" / "bash.exe"):
                    if candidate.is_file() and "system32" not in str(candidate).lower():
                        return str(candidate)
        return None
    return shutil.which("bash")


def test_attributes() -> None:
    path = ROOT / ".gitattributes"
    check(".gitattributes exists", path.is_file())
    if not path.is_file():
        return
    rules = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            pattern, *attrs = line.split()
            rules[pattern] = set(attrs)
    check("*.sh is text with eol=lf", {"text", "eol=lf"} <= rules.get("*.sh", set()), str(rules.get("*.sh")))
    check("*.cmd is text with eol=crlf", {"text", "eol=crlf"} <= rules.get("*.cmd", set()), str(rules.get("*.cmd")))
    for ext in ("*.ps1", "*.py", "*.json", "*.md"):
        check(f"{ext} is text without a forced eol (each clone keeps its core.autocrlf, as before)",
              "text" in rules.get(ext, set()) and not any(a.startswith("eol=") for a in rules.get(ext, set())), str(rules.get(ext)))
    check("*.pdf is binary", "binary" in rules.get("*.pdf", set()))


def test_working_tree() -> None:
    sh_files = files("*.sh")
    check("shell scripts found", len(sh_files) >= 10, str(len(sh_files)))
    crlf = [str(p.relative_to(ROOT)) for p in sh_files if b"\r" in p.read_bytes()]
    check("every .sh in the working tree is LF-only", not crlf, str(crlf))


def test_bash_runs(work: Path) -> None:
    bash = find_bash()
    if not bash:
        SKIP.append("no bash here (Git's bash on Windows, bash on POSIX): the run check did not run")
        return
    script = ROOT / "Evals" / "isolation" / "wsl-sandbox.sh"
    control = work / "wsl-sandbox-crlf.sh"
    control.write_bytes(script.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    done = subprocess.run([bash, str(control)], capture_output=True, timeout=60)
    if done.returncode == 64:
        # Git for Windows' bash ignores CR, so here a CRLF script runs too and the check could not fail.
        SKIP.append(f"{bash} ignores CR (a CRLF copy runs), so the run check proves nothing on this host; it runs in WSL/Linux")
        return
    check("control: a CRLF copy of wsl-sandbox.sh does not reach its usage (the check can fail)", done.returncode != 64,
          f"exit {done.returncode}")
    done = subprocess.run([bash, str(script)], capture_output=True, timeout=60)
    text = done.stderr.decode("utf-8", "replace")
    check("bash wsl-sandbox.sh (no arguments) reaches its usage message, exit 64", done.returncode == 64 and "usage:" in text,
          f"exit {done.returncode}: {text.strip()[-200:]}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    work = Path(tempfile.mkdtemp(prefix="eg-org-eol-"))
    try:
        test_attributes()
        test_working_tree()
        test_bash_runs(work)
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
