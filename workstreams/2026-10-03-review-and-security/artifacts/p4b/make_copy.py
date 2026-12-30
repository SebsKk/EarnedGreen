#!/usr/bin/env python3
"""P4b: make a scratch copy of the Earned Green checkout with the Stable drafts laid over it.

    python -B make_copy.py <dest> [--no-drafts] [--init <path to an init.ps1 to use as tools/init.ps1>]

Copies the checkout without .git, node_modules, workstreams (but workstreams/current.json, which a card names),
caches and bytecode; then copies every file of
workstreams/2026-10-03-review-and-security/stable-drafts (except its two notes, HOOKS.md and CANDIDATE-A.md) to
the same path in the copy, so the copy is the checkout as it would be after the drafts are promoted. Never
writes inside the checkout. Refuses a destination inside the checkout or one that is not empty.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[4]
DRAFTS = REPO / "workstreams" / "2026-10-03-review-and-security" / "stable-drafts"
SKIP_TOP = {".git", "node_modules", "workstreams", ".pytest_cache"}
SKIP_ANY = {"__pycache__"}
DRAFT_NOTES = {"HOOKS.md", "CANDIDATE-A.md"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dest")
    ap.add_argument("--no-drafts", action="store_true")
    ap.add_argument("--init", help="an init.ps1 to place at tools/init.ps1 after the drafts")
    a = ap.parse_args(argv)
    dest = Path(a.dest).resolve()
    if dest == REPO or REPO in dest.parents:
        print("refusing: the destination is inside the checkout", file=sys.stderr)
        return 2
    if dest.exists() and any(dest.iterdir()):
        print(f"refusing: {dest} is not empty", file=sys.stderr)
        return 2

    def ignore(folder, names):
        here = Path(folder)
        out = {n for n in names if n in SKIP_ANY}
        if here == REPO:
            out |= {n for n in names if n in SKIP_TOP}
        return out

    shutil.copytree(REPO, dest, ignore=ignore, dirs_exist_ok=True)
    (dest / "workstreams").mkdir(exist_ok=True)              # a card names this file; the rest stays out
    shutil.copyfile(REPO / "workstreams" / "current.json", dest / "workstreams" / "current.json")
    laid = 0
    if not a.no_drafts:
        for src in sorted(DRAFTS.rglob("*")):
            if not src.is_file() or src.name in DRAFT_NOTES and src.parent == DRAFTS or "__pycache__" in src.parts:
                continue
            target = dest / src.relative_to(DRAFTS)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
            laid += 1
    if a.init:
        shutil.copyfile(a.init, dest / "tools" / "init.ps1")
    print(f"copied the checkout to {dest}; {laid} draft files laid over it"
          f"{'; tools/init.ps1 from ' + a.init if a.init else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
