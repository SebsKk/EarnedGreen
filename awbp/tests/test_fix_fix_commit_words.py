#!/usr/bin/env python3
"""A fix commit is one whose subject says fix as a WORD, not as a substring.

oracle_plan counted a commit as a fix when its subject merely CONTAINED "fix",
"bug", "correct", "repair" or "regress", so "add prefix handling", "debug
logging", "trim suffix" and "refresh fixtures" were each counted as a fix, and
any one of them was enough to mark the rank-4 `diff-derived` source available
and the whole plan STRONG. Found by the card audit on 2026-09-27.

The git log is stubbed so the check is about the matcher alone.

    python -B tests/test_fix_fix_commit_words.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import oracle_plan          # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


NOT_FIXES = [
    "a1b2c3d add prefix handling to the router",
    "b2c3d4e debug logging for the worker",
    "c3d4e5f trim suffix from export names",
    "d4e5f6a refresh fixtures for the parser",
    "e5f6a7b rename incorrectly named helper",
    "f6a7b8c autocorrect toggle in settings",
    "0a1b2c3 debugger config",
]
FIXES = [
    "1a2b3c4 fix: null deref in loader",
    "2b3c4d5 Fixes #12 crash on empty input",
    "3c4d5e6 bugfix for date parser",
    "4d5e6f7 regression in totals after refactor",
    "5e6f7a8 repair index after migration",
    "6f7a8b9 corrected rounding in report",
    "7a8b9c0 hotfix: token refresh",
    "8b9c0d1 fix(api): wrong status code",
    "9c0d1e2 Bug in pagination",
]


def run_with_log(repo: Path, subjects: list[str]) -> dict | None:
    real = oracle_plan.safe_git.capture

    def fake(where, *args, **kwargs):
        if args and args[0] == "log":
            return "\n".join(subjects) + "\n"
        return real(where, *args, **kwargs)

    oracle_plan.safe_git.capture = fake
    try:
        oracle_plan._NESTED_CACHE.clear()
        return {row["source"]: row for row in oracle_plan.detect(repo)}.get("diff-derived")
    finally:
        oracle_plan.safe_git.capture = real


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    base = Path(tempfile.mkdtemp(prefix="eg-fix-commit-words-"))
    try:
        (base / "app.py").write_text("print(1)\n", encoding="utf-8")

        row = run_with_log(base, NOT_FIXES)
        check("substring-only subjects: diff-derived is not available",
              row is not None and not row["available"], str(row and row["evidence"]))
        check("substring-only subjects: zero commits look like fixes",
              row is not None and ", 0 look like fixes" in row["evidence"],
              str(row and row["evidence"]))
        for subject in NOT_FIXES:
            one = run_with_log(base, [subject])
            check(f"not a fix: {subject[8:]!r}", one is not None and not one["available"],
                  str(one and one["evidence"]))

        row = run_with_log(base, FIXES)
        check("real fix subjects: diff-derived is available",
              row is not None and row["available"], str(row and row["evidence"]))
        check(f"real fix subjects: all {len(FIXES)} counted",
              row is not None and f", {len(FIXES)} look like fixes" in row["evidence"],
              str(row and row["evidence"]))

        mixed = run_with_log(base, NOT_FIXES + FIXES[:2])
        check("mixed log: only the two real fixes are counted",
              mixed is not None and ", 2 look like fixes" in mixed["evidence"],
              str(mixed and mixed["evidence"]))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
