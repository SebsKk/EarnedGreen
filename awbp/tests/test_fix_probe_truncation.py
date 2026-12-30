#!/usr/bin/env python3
"""A probe that stopped at 40 hunks must say so before it says EARNED.

issue-probe-truncation-silent: necessity_probe.probe() probes at most 40
substantive hunks and sets truncated=true beyond that, computing `earned` over
the probed hunks only. awbp probe passed no --max-hunks and printed "EARNED -
every substantive hunk is necessary" with no mention of the hunks it never
reverted, so a large change could be certified with unprobed code in it.

Fixture: 43 new functions, each pinned by the check, so every probed hunk is
genuinely necessary and only the truncation separates EARNED from the truth.

    python -B tests/test_fix_probe_truncation.py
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
N = 43


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def build(workspace: Path) -> None:
    baseline = workspace / ".agentic" / "baseline-workspace"
    baseline.mkdir(parents=True, exist_ok=True)
    checker = f"import m\nfor i in range({N}):\n    assert getattr(m, f'f{{i}}')() == i\n"
    (baseline / "m.py").write_text("BASE = 1\n", encoding="utf-8")
    (baseline / "chk.py").write_text(checker, encoding="utf-8")
    lines = ["BASE = 1"]
    for i in range(N):
        lines += [f"def f{i}():", f"    return {i}"]
    (workspace / "m.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (workspace / "chk.py").write_text(checker, encoding="utf-8")
    (workspace / ".agentic" / "check-suite.json").write_text(json.dumps(
        {"checks": [{"id": "c1", "kind": "acceptance", "command": ["python3", "chk.py"]}]}), encoding="utf-8")


def probe_cli(workspace: Path, *extra: str) -> tuple[int, str, dict]:
    completed = subprocess.run(
        [sys.executable, "-B", str(AWBP / "awbp.py"), "--workspace", str(workspace), "probe", *extra],
        text=True, capture_output=True, encoding="utf-8", errors="replace",
        env={**os.environ, "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=600)
    lines = [line for line in (completed.stdout + completed.stderr).splitlines()
             if line and not line.startswith((" ", "{", "}", "]"))]
    report_path = workspace / ".agentic" / "necessity-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    return completed.returncode, "\n".join(lines), report


def test_truncated_probe_says_so(root: Path) -> None:
    workspace = root / "large"
    build(workspace)
    code, output, report = probe_cli(workspace)
    check("fixture: the default probe is truncated at 40 of 43",
          report.get("truncated") is True and report.get("hunks_probed") == 40
          and report.get("hunks_substantive") == N, str({k: report.get(k) for k in
                                                         ("truncated", "hunks_probed", "hunks_substantive")}))
    check("a truncated probe does not print a bare 'EARNED -' line",
          not any(line.startswith("EARNED -") for line in output.splitlines()), output[-160:])
    check("a truncated probe says how many hunks it probed", f"40 of {N}" in output, output[-160:])
    check("a truncated probe says the rest were not probed", "NOT probed" in output, output[-160:])

    # With a cap that covers the change, the plain verdict is back.
    code, output, report = probe_cli(workspace, "--max-hunks", str(N + 5))
    check("--max-hunks lets awbp probe the whole change",
          report.get("truncated") is False and report.get("hunks_probed") == N, str(report.get("hunks_probed")))
    check("an untruncated, fully necessary probe prints EARNED and exits 0",
          code == 0 and any(line.startswith("EARNED -") for line in output.splitlines()), output[-160:])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="f2-trunc-") as raw:
        test_truncated_probe_says_so(Path(raw))

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
