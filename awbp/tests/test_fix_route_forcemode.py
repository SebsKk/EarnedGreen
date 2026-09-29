#!/usr/bin/env python3
"""tools/route.ps1 -Adaptive -ForceMode must accept the modes the Python side accepts.

Defect issue-route-forcemode-legacy-names: route.ps1 validated -ForceMode
against legacy names (vanilla, mode-1-lean, mode-2-routed, mode-3-assured,
full) and passed the value to awbp/prepare_or_route.py --force-mode, whose
choices are lite, standard and critical. A current name was refused by the
PowerShell ValidateSet, and a legacy name was refused by argparse, so every
forced adaptive route failed.

The test runs the real route.ps1 with -NoWrite (route-only: no file writes)
against an empty temporary repository, with PYTHONDONTWRITEBYTECODE set so no
__pycache__ lands in awbp/.

    python -B tests/test_fix_route_forcemode.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))

import adaptive_router  # noqa: E402
from mcp_capabilities import powershell_executable  # noqa: E402

ROUTE = ROOT / "tools" / "route.ps1"
# The interpreter the MCP server uses (Windows PowerShell or pwsh on Windows, pwsh elsewhere);
# None where neither exists, and then the suite prints a SKIP line instead of crashing.
POWERSHELL = powershell_executable()

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def run_route(repo: Path, *extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROUTE),
         "-Task", "fix a typo in the readme", "-Repo", str(repo), *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=180)


def test_each_current_mode_is_forced(repo: Path) -> None:
    for mode in sorted(adaptive_router.MODE_RANK):
        done = run_route(repo, "-Adaptive", "-NoWrite", "-ForceMode", mode)
        payload = None
        try:
            payload = json.loads(done.stdout)
        except ValueError:
            pass
        ok = done.returncode == 0 and isinstance(payload, dict) and payload.get("mode") == mode
        check(f"-Adaptive -ForceMode {mode} succeeds and routes to {mode}", ok,
              f"exit={done.returncode} mode={payload.get('mode') if isinstance(payload, dict) else None} "
              f"stderr={done.stderr.strip()[:160]!r}")


def test_legacy_name_refused_before_python(repo: Path) -> None:
    done = run_route(repo, "-Adaptive", "-NoWrite", "-ForceMode", "full")
    check("legacy name 'full' is refused", done.returncode != 0, f"exit={done.returncode}")
    check("legacy name is refused by route.ps1 itself, not by argparse downstream",
          "prepare_or_route.py" not in done.stderr and "usage:" not in done.stderr,
          done.stderr.strip()[:160])


def test_forcemode_still_adaptive_only(repo: Path) -> None:
    done = run_route(repo, "-NoWrite", "-ForceMode", "lite")
    check("-ForceMode without -Adaptive is still refused",
          done.returncode != 0 and "only valid with -Adaptive" in done.stderr,
          f"exit={done.returncode}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if POWERSHELL is None:
        print("SKIP: tools/route.ps1 -ForceMode was not exercised: neither Windows PowerShell nor pwsh was found "
              "(mcp_capabilities.powershell_executable())")
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 0
    raw = tempfile.mkdtemp(prefix="eg-fix-route-")
    try:
        repo = Path(raw)
        test_each_current_mode_is_forced(repo)
        test_legacy_name_refused_before_python(repo)
        test_forcemode_still_adaptive_only(repo)
        check("route-only wrote nothing into the target repo", not any(repo.iterdir()))
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
