#!/usr/bin/env python3
"""`awbp probe` names what it found, not the nearest verdict it has a line for.

Two defects found by the 2026-09-27 card audit, both reproduced by hand:

1. EARNED with nothing shown necessary. `earned = not uncovered`, and a hunk
   whose revert leaves the file unparseable counts as neither necessary nor
   uncovered. A change whose every revert breaks syntax therefore scored
   earned=True with necessary=0, and awbp printed "EARNED - every substantive
   hunk is necessary for at least one check" about a change no check was ever
   shown to need.

2. NOT EARNED for a suite that cannot be probed. With no acceptance,
   differential or property check the probe refuses ("the suite has no
   behavioural check"), and awbp printed "NOT EARNED - some hunks are covered by
   no check", pointing at hunks that were never probed.

    python -B tests/test_fix_probe_verdicts.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))

import necessity_probe  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def build(workspace: Path, baseline: dict[str, str], current: dict[str, str], checks: list[dict]) -> None:
    for rel, body in baseline.items():
        path = workspace / ".agentic" / "baseline-workspace" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    for rel, body in current.items():
        path = workspace / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    (workspace / ".agentic" / "check-suite.json").write_text(
        json.dumps({"checks": checks}), encoding="utf-8")


def probe_cli(workspace: Path, *extra: str) -> tuple[int, str, dict]:
    completed = subprocess.run(
        [sys.executable, "-B", str(AWBP / "awbp.py"), "--workspace", str(workspace), "probe", *extra],
        text=True, capture_output=True, encoding="utf-8", errors="replace",
        env={**os.environ, "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=300)
    # awbp's own lines, without the JSON the probe step prints.
    lines = [line for line in completed.stdout.splitlines()
             if line and not line.startswith((" ", "{", "}", "]"))]
    report_path = workspace / ".agentic" / "necessity-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    return completed.returncode, "\n".join(lines), report


PASSING = [{"id": "c1", "kind": "acceptance", "command": ["python3", "-c", "pass"]}]


def test_all_reverts_break_syntax(root: Path) -> None:
    workspace = root / "all-structural"
    # Two hunks, each needing the other: reverting either alone is a SyntaxError.
    build(workspace, {"m.py": "a = 0\n1\nc = 0\n"}, {"m.py": "a = (\n1\n)\n"}, PASSING)
    report = necessity_probe.probe(json.loads((workspace / ".agentic" / "check-suite.json").read_text()),
                                   workspace / ".agentic" / "baseline-workspace", workspace)
    check("fixture: both hunks are inconclusive-structural, none necessary",
          report["inconclusive_structural"] == 2 and report["necessary"] == 0,
          f"necessary={report['necessary']} inconclusive={report['inconclusive_structural']}")
    check("a probe with no hunk shown necessary is not earned", report["earned"] is False,
          f"earned={report['earned']}")
    code, output, _ = probe_cli(workspace)
    check("awbp probe does not print EARNED when no hunk was shown necessary",
          not any(line.startswith("EARNED") for line in output.splitlines()), output[-120:])
    check("awbp probe does not blame uncovered hunks when there are none",
          "covered by no check" not in output, output[-120:])
    check("awbp probe names the result inconclusive", "INCONCLUSIVE" in output, output[-120:])
    check("awbp probe exits non-zero when nothing was shown necessary", code != 0, f"exit {code}")


def test_no_behavioural_check(root: Path) -> None:
    workspace = root / "no-behavioural"
    build(workspace, {"m.py": "x = 1\n"}, {"m.py": "x = 2\n"}, [{"id": "s1", "kind": "symbol-sweep"}])
    code, output, _ = probe_cli(workspace)
    check("a suite with no behavioural check is not reported NOT EARNED",
          "NOT EARNED" not in output, output[-120:])
    check("a suite with no behavioural check says why it cannot be probed",
          "no behavioural check" in output, output[-120:])
    check("a suite with no behavioural check still exits non-zero", code != 0, f"exit {code}")


def test_controls_unchanged(root: Path) -> None:
    """A necessary hunk is still EARNED; an uncovered one is still NOT EARNED."""
    workspace = root / "necessary"
    build(workspace, {"m.py": "VALUE = 1\n", "chk.py": "import m\nassert m.VALUE == 2\n"},
          {"m.py": "VALUE = 2\n", "chk.py": "import m\nassert m.VALUE == 2\n"},
          [{"id": "c1", "kind": "acceptance", "command": ["python3", "chk.py"]}])
    code, output, report = probe_cli(workspace)
    check("a necessary hunk is still EARNED (exit 0)",
          code == 0 and any(line.startswith("EARNED -") for line in output.splitlines())
          and report.get("earned") is True, output[-120:])

    workspace = root / "uncovered"
    build(workspace, {"m.py": "VALUE = 1\n"}, {"m.py": "VALUE = 2\n"}, PASSING)
    code, output, report = probe_cli(workspace)
    check("an uncovered hunk is still NOT EARNED (exit 1)",
          code == 1 and "NOT EARNED" in output and report.get("earned") is False, output[-120:])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="f2-probe-") as raw:
        root = Path(raw)
        test_all_reverts_break_syntax(root)
        test_no_behavioural_check(root)
        test_controls_unchanged(root)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
