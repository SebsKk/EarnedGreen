#!/usr/bin/env python3
"""commit_miner must report the commits it scanned, not the --limit it was given.

issue-awbp-commit-miner-scanned-count: `commits_scanned` was set to the limit
argument, so a 2-commit repository printed "0 candidate(s) from 400 commits
scanned". The count is a claim about what was read; it has to come from what
git returned.

git itself is not run here: `_git` is replaced by a fixed `git log --numstat`
transcript, which is what the parser consumes.

    python -B tests/test_fix_commit_miner_scanned.py
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import commit_miner  # noqa: E402

PASS, FAIL = [], []

F = "\x1f"
# Two commits: a focused fix with one parent, and a root commit.
LOG = (f"aaaaaaaaaaaaaaaa{F}bbbbbbbbbbbbbbbb{F}2026-09-01{F}fix the rounding bug\n\n"
       "6\t4\tsrc/price.py\n"
       f"bbbbbbbbbbbbbbbb{F}{F}2026-08-01{F}initial import\n\n"
       "40\t0\tsrc/price.py\n")


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def _with_log(raw: str):
    original = commit_miner._git
    commit_miner._git = lambda repo, *args: raw
    return original


def test_count_is_what_git_returned(root: Path) -> None:
    original = _with_log(LOG)
    try:
        result = commit_miner.mine(root, limit=400)
        check("a 2-commit history reports 2 commits scanned, not the limit",
              result["commits_scanned"] == 2, f"commits_scanned={result['commits_scanned']}")
        check("the candidates are unchanged (one fix commit)", len(result["candidates"]) == 1,
              str(len(result["candidates"])))

        # The CLI's closing line says the same number.
        buffer = io.StringIO()
        argv = sys.argv
        sys.argv = ["commit_miner.py", "--repo", str(root), "--output", str(root / "out.json")]
        try:
            with contextlib.redirect_stdout(buffer):
                commit_miner.main()
        finally:
            sys.argv = argv
        closing = buffer.getvalue().strip().splitlines()[-1]
        check("the closing line reports 2 commits scanned", "from 2 commits scanned" in closing, closing)
        written = json.loads((root / "out.json").read_text(encoding="utf-8"))
        check("--output carries the real count", written["commits_scanned"] == 2,
              str(written["commits_scanned"]))

        commit_miner._git = lambda repo, *args: ""
        empty = commit_miner.mine(root, limit=400)
        check("an empty history reports 0 commits scanned", empty["commits_scanned"] == 0,
              str(empty["commits_scanned"]))
    finally:
        commit_miner._git = original


def test_limit_still_bounded(root: Path) -> None:
    """Compatibility: the limit is still validated before it reaches git."""
    try:
        commit_miner.mine(root, limit="-output=x")
        check("a non-integer limit is still refused", False)
    except ValueError:
        check("a non-integer limit is still refused", True)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="f2-miner-") as raw:
        root = Path(raw)
        test_count_is_what_git_returned(root)
        test_limit_still_bounded(root)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
