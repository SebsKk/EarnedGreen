#!/usr/bin/env python3
"""Bug-backs for fix-W1 (the three card writer findings): each puts one bug back on a COPY of awbp (with the
Claude/, Runtime/ and Knowledge/ folders the suites read beside it) and runs the suite that must catch it.
The checkout is never written.

    python -B workstreams/2026-10-03-review-and-security/artifacts/fix-W1-bugback.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
STEP_START = "      - name: Secret scan with Earned Green's shared list"
STEP_NEXT = "      - name: Test integrity (G2)"
RS, CI = "tests/test_repo_setup.py", "tests/test_ci_templates.py"
YML = "templates/ci/eg-required.yml"
CASES = [
    # (name, file in awbp, [(old, new or None to cut the step)], suite, extra env)
    ("F2 hooks and pre-push refreshed even when edited (the old managed rule)", "repo_setup.py",
     [('if existing is not None and recorded is not None and existing["sha256"] == recorded:',
       "if existing is not None:")], RS, {}),
    ("F2 a file skipped in a race still gets its new record", "repo_setup.py",
     [('if row["group"] == "manifest" and skipped_paths:', "if False:")], RS, {}),
    ("F1 SAST runs without the T3 files (the 0.7.4 step)", YML,
     [('          if [ "$have" -eq 0 ]; then\n', "          if false; then\n"),
      ('          if [ -n "$missing" ]; then', "          if false; then")], CI,
     {"PIP_NO_INDEX": "1"}),                     # pip then fails fast offline instead of installing semgrep
    ("F1 migration check runs without T18 (the 0.7.4 step)", YML,
     [("          if [ ! -f .earned-green/ci/migration_check.py ]; then\n", "          if false; then\n")], CI, {}),
    ("F3 no Earned Green secret scan step (the 0.7.4 template)", YML,
     [(STEP_START, None), ("          R_EGSECRETS: ${{ steps.egsecrets.outcome }}\n", ""), (" EGSECRETS", "")], CI, {}),
    ("F3 Earned Green secret scan runs without the checkout", YML,
     [("          if [ ! -f .eg/awbp/secret_scan.py ]; then\n", "          if false; then\n")], CI, {}),
]


def mutate(text: str, pairs: list) -> str | None:
    for old, new in pairs:
        if text.count(old) != 1:
            return None
        if new is None:                            # cut a whole step: from `old` to the next step
            start = text.index(old)
            text = text[:start] + text[text.index(STEP_NEXT, start):]
        else:
            text = text.replace(old, new)
    return text


def main() -> int:
    caught = 0
    for name, rel, pairs, suite, env_extra in CASES:
        tmp = Path(tempfile.mkdtemp(prefix="eg-w1-bb-"))
        try:
            for folder in ("awbp", "Claude", "Knowledge"):
                shutil.copytree(REPO / folder, tmp / folder, ignore=shutil.ignore_patterns("__pycache__"))
            (tmp / "Runtime" / "stable").mkdir(parents=True)
            shutil.copy2(REPO / "Runtime/stable/manifest.json", tmp / "Runtime/stable/manifest.json")
            target = tmp / "awbp" / rel
            text = mutate(target.read_bytes().decode("utf-8"), pairs)
            if text is None:
                print(f"ANCHOR MISSING  {name}")
                continue
            target.write_bytes(text.encode("utf-8"))
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **env_extra}
            r = subprocess.run([sys.executable, "-B", str(tmp / "awbp" / suite)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, cwd=str(tmp), timeout=900)
            fails = [line.strip() for line in r.stdout.splitlines() if "FAIL" in line]
            ok = r.returncode != 0 and fails
            caught += bool(ok)
            print(f"{'CAUGHT' if ok else 'MISSED'}  {name}  (exit {r.returncode}, {len(fails)} failing checks)")
            for line in fails[:6]:
                print(f"    {line[:170]}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{caught} of {len(CASES)} bug-backs caught")
    return 0 if caught == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
