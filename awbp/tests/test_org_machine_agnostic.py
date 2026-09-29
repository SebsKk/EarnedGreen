#!/usr/bin/env python3
"""Nothing Earned Green ships names a machine: no home folder, no user name, no local path.

Owner rule (2026-09-29): Earned Green must work fully agnostically on any machine, with no reference
to the author's machine. Code, docs, cards, Stable files, setup, skills and tests must reach every
path through the environment (Path.home(), the clone's own location, placeholders such as
<earned-green>), never through a path written into a file.

This test scans every file a clone ships (git's tracked and not-ignored files, or a walk when there
is no git) outside the record folders, and fails on:
- THIS machine's identity, worked out at run time (never written here): the home folder in its
  backslash, slash, /c/, /mnt/c/ and Claude-project-slug forms, and the user name;
- ANY absolute home folder of ANY user (C:\\Users\\<name>, /home/<name>, /Users/<name>) whose name
  is not one of the obviously fictional fixture names below, so a second developer's path is
  caught too.

Record folders are history, not what runs: workstream logs, evaluation reports and runs, candidate
packages, release rollback copies and research outputs keep the paths of the runs they record.

    python -B tests/test_org_machine_agnostic.py
"""
from __future__ import annotations

import getpass
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
PASS, FAIL = [], []

# History, not what runs: each keeps the paths of the runs it records.
RECORD_PREFIXES = ("workstreams/", "Evals/reports/", "Evals/runs/", "Evals/local/", "Research/candidate-packages/",
                   "Runtime/releases/", "Runtime/session/", "research-outputs/", ".agentic/", "node_modules/")
# Fictional user names the tests use as fixtures (a Polish name checks non-ASCII handling).
FIXTURE_USERS = {"someone", "alex", "a", "x", "u", "user", "username", "name", "<name>", "<user>", "you", "me", "test",
                 "runner", "public", "default", "all users", "\u0141ukasz", "j\u00f3zef", "rosa", "xavi", "dev",
                 "jane", "john", "ci", "vscode", "node", "root", "ubuntu", "runneradmin", "stub"}
# Accounts the product itself creates, the same on every machine: setup's dedicated AgenticBench WSL user.
PRODUCT_ACCOUNTS = {"agenticbench"}
# An absolute home folder: not preceded by a name, a variable or a dot ("$root/home/.codex" is a sandbox folder).
HOME_RX = re.compile(r"(?<![\w}$.])(?:[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}|/home/|/Users/|/mnt/[a-z]/Users/|/[a-z]/Users/)"
                     r"([^\\/\s\"'`<>|:*?,;&)\]]+)", re.I)
TEXT_SUFFIXES = {".py", ".ps1", ".psm1", ".sh", ".cmd", ".bat", ".md", ".json", ".toml", ".txt", ".yml", ".yaml",
                 ".js", ".mjs", ".ts", ".html", ".css", ".cfg", ".ini", ".gitignore", ".gitattributes", ""}


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def shipped_files() -> list[str]:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "-z"],
                             capture_output=True, timeout=120)
        if out.returncode == 0 and out.stdout:
            return sorted({p for p in out.stdout.decode("utf-8", "replace").split("\0") if p})
    except (OSError, subprocess.SubprocessError):
        pass
    found = []
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT).as_posix()
        if path.is_file() and not rel.startswith(".git/"):
            found.append(rel)
    return sorted(found)


def machine_markers() -> list[str]:
    """This machine's identity in every form a file could carry it; computed, never stored."""
    home = str(Path.home())
    markers = set()
    if len(home) > 4:
        posix = home.replace("\\", "/")
        markers |= {home, posix, home.replace("\\", "\\\\")}
        drive = re.match(r"^([A-Za-z]):/(.*)$", posix)
        if drive:
            letter, rest = drive.group(1).lower(), drive.group(2)
            markers |= {f"/{letter}/{rest}", f"/mnt/{letter}/{rest}", re.sub(r"[^A-Za-z0-9]", "-", home)}
    for name in {os.environ.get("USERNAME", ""), os.environ.get("USER", ""), _login()}:
        if len(name) >= 4 and name.lower() not in FIXTURE_USERS:
            markers.add(name)
    return sorted(m for m in markers if m)


def _login() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return ""


def main() -> int:
    files = [f for f in shipped_files() if not f.startswith(RECORD_PREFIXES)
             and (Path(f).suffix.lower() in TEXT_SUFFIXES or Path(f).name.startswith("."))]
    check("the scan covers the shipped files (code, docs, cards, Stable, setup, tests)",
          any(f.startswith("awbp/") for f in files) and any(f.startswith("Knowledge/") for f in files)
          and "README.md" in files, f"{len(files)} files")
    markers = machine_markers()
    own, foreign = [], []
    for rel in files:
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lower = text.lower()
        for marker in markers:
            if marker.lower() in lower:
                line = lower[:lower.find(marker.lower())].count("\n") + 1
                own.append(f"{rel}:{line} names this machine ({'the user name' if os.sep not in marker and '/' not in marker else 'the home folder'})")
                break
        for match in HOME_RX.finditer(text):
            name = match.group(1).strip()
            if text[match.end():match.end() + 2] in ("\\u", "\\U"):
                continue                  # a fixture name written with an escape (józef), not a real folder
            if (name.lower() not in {u.lower() for u in FIXTURE_USERS | PRODUCT_ACCOUNTS}
                    and not name.startswith(("<", "$", "%", "{", "."))):
                foreign.append(f"{rel}:{text[:match.start()].count(chr(10)) + 1} {match.group(0)[:60]}")
    check("no shipped file names this machine's home folder or user name", not own, "; ".join(own[:15]))
    check("no shipped file names any user's absolute home folder (use Path.home(), ~ or a placeholder)",
          not foreign, "; ".join(foreign[:15]))
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
