#!/usr/bin/env python3
"""The baseline snapshot must not copy secrets or git-ignored files, and must say what it copied.

issue-awbp-snapshot-copies-secrets: harness_checks.snapshot_baseline copied every
workspace file except a few tool folders into .agentic/baseline-workspace, so a
gitignored .env (and .venv, build output) was copied and counted toward the
512 MB cap, while its own messages called the copy "tracked source".

    python -B tests/test_fix_snapshot_secrets.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import harness_checks       # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def write(root: Path, rel: str, body: str = "x\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def have_git() -> bool:
    try:
        return subprocess.run(["git", "--version"], capture_output=True).returncode == 0
    except OSError:
        return False


def git_repo(ws: Path) -> None:
    ws.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(ws)], check=True)
    write(ws, ".gitignore", ".env\nbuild/\n*.log\n.venv/\n")
    write(ws, ".env", "API_KEY=real-secret\n")
    write(ws, ".env.local", "API_KEY=another-secret\n")      # NOT ignored: still a secret
    write(ws, ".env.example", "API_KEY=\n")                   # a template: copied
    write(ws, "build/out.bin", "b" * 1000)
    write(ws, ".venv/lib/site.py", "v" * 1000)
    write(ws, "app.log", "log\n")
    write(ws, "src/a.py", "def a():\n    return 1\n")
    write(ws, "untracked.txt", "kept\n")                      # untracked, not ignored: copied
    write(ws, "tests/test_a.py", "import unittest\n")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-snapshot-"))
    try:
        if have_git():
            ws = root / "repo"
            git_repo(ws)
            dest = ws / ".agentic" / "baseline-workspace"
            record = harness_checks.snapshot_baseline(ws, dest)
            copied = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
            inventory = set(record["inventory"])
            for rel in (".env", ".env.local", "build/out.bin", ".venv/lib/site.py", "app.log"):
                check(f"not copied: {rel}", rel not in copied)
                check(f"not in inventory: {rel}", rel not in inventory)
            for rel in ("src/a.py", "untracked.txt", ".env.example", ".gitignore", "tests/test_a.py"):
                check(f"copied: {rel}", rel in copied)
            check("ignored bytes do not count toward the cap", record["total_bytes"] < 1000,
                  str(record["total_bytes"]))
            selection = record.get("selection") or {}
            check("the record says how files were chosen",
                  selection.get("git_ignore_applied") is True and "git" in str(selection.get("description")),
                  str(selection))

            # The size-cap remedy must describe the copy truthfully.
            capped = harness_checks.snapshot_baseline(ws, root / "capped", max_bytes=1)
            remedy = str(capped.get("remedy", ""))
            check("size-cap remedy no longer calls everything 'tracked source'",
                  "tracked source" not in remedy, remedy)

            # A workspace that sits inside an IGNORED folder of an outer repository
            # is not governed by that .gitignore: its files must still be copied.
            inner = ws / "build" / "inner"
            write(inner, "keep.py", "def k():\n    return 1\n")
            inner_record = harness_checks.snapshot_baseline(inner, root / "inner-dest")
            check("workspace inside an ignored outer folder keeps its files",
                  "keep.py" in inner_record["inventory"], str(sorted(inner_record["inventory"])))
        else:
            check("git is available for this test", False, "git not found")

        # Not a git work tree: .env-style files are still never copied.
        plain = root / "plain"
        write(plain, ".env", "SECRET=1\n")
        write(plain, "config/.env.production", "SECRET=2\n")
        write(plain, "main.py", "print(1)\n")
        record = harness_checks.snapshot_baseline(plain, root / "plain-dest")
        check("no git: .env not copied", ".env" not in record["inventory"])
        check("no git: nested .env.production not copied", "config/.env.production" not in record["inventory"])
        check("no git: ordinary file copied", "main.py" in record["inventory"])
    finally:
        shutil.rmtree(root, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
