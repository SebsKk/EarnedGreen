#!/usr/bin/env python3
"""`awbp check` may call only the loop's exit 3 an integrity failure.

Found by the 2026-09-27 card audit: cmd_check labelled EVERY exit code other
than 0, 1 or 2 "Suite integrity failure - the frozen checks were modified".
verification_loop.py documents exit 3 as the integrity failure and nothing
else; any other code is a crash or an exit the loop does not define, and
telling the agent its frozen checks were tampered with sends it to restore
files nobody changed.

Since the 2026-09-28 org-readiness round awbp has one exit-code table for every
subcommand (awbp.EXIT_CODES): the loop's 3 is reported as awbp's 4 (integrity),
its 2 as 5 (stopped), and a code the loop does not define as 1 (red), labelled
as NOT an integrity failure with the loop's own code named.

The loop is replaced by a stub in .agentic/ that exits with a chosen code.

    python -B tests/test_fix_check_exit_codes.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def _check_with_exit(root: Path, code: int) -> tuple[int, str]:
    workspace = root / f"exit-{code}"
    agentic = workspace / ".agentic"
    agentic.mkdir(parents=True, exist_ok=True)
    (agentic / "check-suite.json").write_text(json.dumps({"checks": []}), encoding="utf-8")
    (agentic / "verification_loop.py").write_text(f"import sys\nsys.exit({code})\n", encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-B", str(AWBP / "awbp.py"), "--workspace", str(workspace), "check"],
        text=True, capture_output=True, encoding="utf-8", errors="replace",
        env={**os.environ, "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=120)
    return completed.returncode, completed.stdout + completed.stderr


def test_exit_codes(root: Path) -> None:
    sys.path.insert(0, str(AWBP))
    import awbp  # noqa: E402  (the one exit-code table)

    code, output = _check_with_exit(root, 3)
    check("loop exit 3 is reported as a suite integrity failure (awbp's integrity code)",
          code == awbp.EXIT_INTEGRITY and "integrity failure" in output and "NOT a proven" not in output,
          f"exit {code}: {output.strip()[:90]}")

    for unknown in (7, 4):
        code, output = _check_with_exit(root, unknown)
        check(f"loop exit {unknown} is reported as red, never as integrity or stopped",
              code == awbp.EXIT_RED, f"exit {code}")
        check(f"loop exit {unknown} is not labelled 'the frozen checks were modified'",
              "frozen checks were modified" not in output, output.strip()[:90])
        check(f"loop exit {unknown} says it is not a proven integrity failure and names the loop's code",
              "NOT a proven integrity failure" in output and f"EXIT {unknown}" in output, output.strip()[:90])

    code, output = _check_with_exit(root, 0)
    check("loop exit 0 is still GREEN", code == awbp.EXIT_OK and output.startswith("GREEN"), output.strip()[:60])
    code, output = _check_with_exit(root, 2)
    check("loop exit 2 is STOPPED (awbp's stopped code)",
          code == awbp.EXIT_STOPPED and output.startswith("STOPPED"), f"exit {code}: {output.strip()[:60]}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="f2-check-") as raw:
        test_exit_codes(Path(raw))

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
