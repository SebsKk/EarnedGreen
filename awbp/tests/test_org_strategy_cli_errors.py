#!/usr/bin/env python3
"""execution_strategy.py answers a bad declaration with a message, not a traceback.

Found by a card round 4f helper (2026-09-28): `execution_strategy.py --declare solo --reason
"too short"` let declare()'s ValueError escape as a Python traceback with exit 1, while
`awbp task --strategy` answers the same mistake with one line and exit 2 (a usage error in
awbp's exit-code table). An agent reads the first line of the output; a traceback hides it.

    python -B tests/test_org_strategy_cli_errors.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(HERE / "execution_strategy.py"), *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def main() -> int:
    done = run("--declare", "solo", "--reason", "too short")
    out = done.stdout + done.stderr
    check("a too-short reason exits 2 (usage), not 1", done.returncode == 2, f"exit {done.returncode}")
    check("... with no traceback", "Traceback" not in out, out[-300:])
    check("... and says how many words are needed", "at least 8" in out, out[-300:])
    done = run("--declare", "solo", "--reason",
               "the repository has strong automatic checks for this small isolated change")
    check("a valid declaration still exits 0", done.returncode == 0, (done.stdout + done.stderr)[-300:])
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
