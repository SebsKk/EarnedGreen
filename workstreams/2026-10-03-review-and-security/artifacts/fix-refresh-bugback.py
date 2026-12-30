#!/usr/bin/env python3
"""Bug-backs for the settings and CI refresh rule (fix-refresh-and-cards.md): each puts one bug back on a COPY of
awbp (with the Claude/, Runtime/ and Knowledge/ folders the suite reads beside it) and runs test_repo_setup.py,
which must catch it. The checkout is never written.

    python -B workstreams/2026-10-03-review-and-security/artifacts/fix-refresh-bugback.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SUITE = "tests/test_repo_setup.py"
SET_ARG = "files.get(SETTINGS_PATH), records, also="
CI_ARG = "item.source.read_bytes(), files.get(rel),\n                               records,"
CASES = [
    ("settings keep the old rule (a differing file is always a conflict)",
     [(SET_ARG, "files.get(SETTINGS_PATH), {}, also=")]),
    ("CI templates keep the old rule (a differing file is always a conflict)",
     [(CI_ARG, "item.source.read_bytes(), files.get(rel),\n                               {},")]),
    ("settings refreshed even when edited (managed)",
     [(SET_ARG, "files.get(SETTINGS_PATH), {SETTINGS_PATH: (files.get(SETTINGS_PATH) or {}).get('sha256')}, also=")]),
    ("CI templates refreshed even when edited (managed)",
     [(CI_ARG, "item.source.read_bytes(), files.get(rel),\n                               "
               "{rel: (files.get(rel) or {}).get('sha256')},")]),
    ("refreshed settings plan no hook files",
     [('        else:\n            for name, source in hook_files.items():\n',
       '        elif settings["action"] != "update":\n            for name, source in hook_files.items():\n')]),
    ("a settings conflict no longer says no hook files are planned",
     [('also="; no Claude hook files are planned"', 'also=""')]),
]


def main() -> int:
    caught = 0
    for name, pairs in CASES:
        tmp = Path(tempfile.mkdtemp(prefix="eg-refresh-bb-"))
        try:
            for folder in ("awbp", "Claude", "Knowledge"):
                shutil.copytree(REPO / folder, tmp / folder, ignore=shutil.ignore_patterns("__pycache__"))
            (tmp / "Runtime" / "stable").mkdir(parents=True)
            shutil.copy2(REPO / "Runtime/stable/manifest.json", tmp / "Runtime/stable/manifest.json")
            target = tmp / "awbp" / "repo_setup.py"
            text = target.read_bytes().decode("utf-8")
            missing = [old for old, _new in pairs if text.count(old) != 1]
            if missing:
                print(f"ANCHOR MISSING  {name}")
                continue
            for old, new in pairs:
                text = text.replace(old, new)
            target.write_bytes(text.encode("utf-8"))
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([sys.executable, "-B", str(tmp / "awbp" / SUITE)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, cwd=str(tmp), timeout=900)
            fails = [line.strip() for line in r.stdout.splitlines() if line.lstrip().startswith("FAIL")]
            ok = r.returncode != 0 and bool(fails)
            caught += ok
            print(f"{'CAUGHT' if ok else 'MISSED'}  {name}  (exit {r.returncode}, {len(fails)} failing checks)")
            for line in fails[:5]:
                print(f"    {line[:170]}")
            if r.returncode != 0 and not fails:          # the suite stopped without a FAIL line: show why
                for line in (r.stderr or r.stdout).strip().splitlines()[-4:]:
                    print(f"    {line[:170]}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{caught} of {len(CASES)} bug-backs caught")
    return 0 if caught == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
