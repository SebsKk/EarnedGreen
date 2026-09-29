#!/usr/bin/env python3
"""Read-only entry points must not write __pycache__ into the Earned Green checkout.

issue-report-only-tools-write (minor part): oracle_plan.py, commit_miner.py and
awbp.py's read-only commands (status, facts) wrote __pycache__ into <earned-green>/awbp
on a clean clone unless run with python -B. This test runs each WITHOUT -B from a
fresh copy of awbp/ and checks that no bytecode appears.

    python -B tests/test_fix_no_bytecode.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-fix-bytecode-"))
    try:
        copy = root / "awbp"
        shutil.copytree(HERE, copy, ignore=shutil.ignore_patterns("__pycache__", "tests"))
        ws = root / "ws"
        ws.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPATH")}
        runs = {"oracle_plan.py": [sys.executable, str(copy / "oracle_plan.py"), "--workspace", str(ws)],
                "commit_miner.py": [sys.executable, str(copy / "commit_miner.py"), "--help"],
                "host_rules.py": [sys.executable, str(copy / "host_rules.py"), "--discover", "--repo", str(ws)],
                "awbp.py status": [sys.executable, str(copy / "awbp.py"), "--workspace", str(ws), "status"],
                **{f"{m} --help": [sys.executable, str(copy / m), "--help"] for m in (
                    "check_admission.py", "check_adversary.py", "check_authoring.py", "necessity_probe.py",
                    "oracle_cli.py", "prepare_context.py", "prepare_or_route.py", "spec_synthesis.py",
                    "verification_loop.py")},
                "awbp.py facts": [sys.executable, str(copy / "awbp.py"), "--workspace", str(ws), "facts"]}
        # Every other entry point too, found rather than listed: a hand-kept list is how
        # fourteen of them were missed (2026-09-28 org-readiness round).
        listed = {name.split()[0] for name in runs}
        for module in sorted(copy.glob("*.py")):
            source = module.read_text(encoding="utf-8", errors="replace")
            if module.name not in listed and "__name__ == \"__main__\"" in source.replace("'", "\""):
                runs[f"{module.name} --help"] = [sys.executable, str(module), "--help"]
        for name, command in runs.items():
            subprocess.run(command, cwd=ws, capture_output=True, text=True, env=env, timeout=120)
            left = sorted(p.relative_to(root).as_posix() for p in copy.rglob("*.pyc"))
            check(f"{name} run without -B writes no bytecode into awbp/", not left, str(left[:4]))
            for p in copy.rglob("__pycache__"):
                shutil.rmtree(p, ignore_errors=True)
        # the module form: python -m awbp, run from the folder that holds awbp/
        subprocess.run([sys.executable, "-m", "awbp", "--workspace", str(ws), "status"], cwd=root,
                       capture_output=True, text=True, env=env, timeout=120)
        # Python compiles and caches __main__ itself before any of its code runs, so only -B
        # prevents that one file; nothing loaded after it may be written.
        left = sorted(p.name.split(".")[0] for p in copy.rglob("*.pyc"))
        check("python -m awbp status without -B writes no bytecode beyond its own __main__", left in ([], ["__main__"]),
              str(left[:6]))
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
