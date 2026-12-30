#!/usr/bin/env python3
"""preflight recognises this checkout however -TargetRepo names it.

Found by the card round 4 A4 fixer (2026-09-28): tools/preflight.ps1 trimmed the resolved
target with TrimEnd('', '/'), which always throws in Windows PowerShell (an empty string is
not a char); the catch fell back to the raw argument, so `-TargetRepo .` (or any relative or
trailing-slash form) was never recognised as the checkout and the handoff check was skipped.

    python -B tests/test_org_preflight_target.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def workstream_status(shell: str, target: str, sandbox: Path) -> str:
    env = {k: v for k, v in os.environ.items()}
    for key in ("USERPROFILE", "HOME"):
        env[key] = str(sandbox / "home")
    env["LOCALAPPDATA"] = str(sandbox / "local")
    env["APPDATA"] = str(sandbox / "roaming")
    done = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools" / "preflight.ps1"),
                           "-Mode", "core", "-TargetRepo", target, "-NoWrite", "-Json"],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300)
    text = done.stdout
    start = text.find("{")
    try:
        report = json.loads(text[start:]) if start >= 0 else {}
    except ValueError:
        return "unparsed"
    rows = [row for row in report.get("checks", []) if "workstream" in str(row.get("id") or row.get("name"))]
    return rows[0].get("status", "missing") if rows else "missing"


def main() -> int:
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        print("SKIP: no PowerShell (powershell or pwsh) on PATH; preflight is a PowerShell script")
        print("\n0 passed, 0 failed")
        return 0
    sandbox = Path(tempfile.mkdtemp(prefix="awbp-preflight-target-"))
    try:
        for name in ("home", "local", "roaming", "other"):
            (sandbox / name).mkdir()
        for label, target in ((". from inside the checkout", "."), ("the absolute path", str(ROOT)),
                              ("the absolute path with a trailing separator", str(ROOT) + os.sep)):
            status = workstream_status(shell, target, sandbox)
            check(f"-TargetRepo as {label} is recognised as this checkout (handoff checked)",
                  status in ("PASS", "WARN"), status)
        status = workstream_status(shell, str(sandbox / "other"), sandbox)
        check("another repository is not this checkout (handoff not checked, INFO)", status == "INFO", status)
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
