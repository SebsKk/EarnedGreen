#!/usr/bin/env python3
"""Replay the outside review's counterexamples (GPT RESULT-008 P1, RESULT-009 part A) on the candidate bytes.

    python -B replay_review_cases.py <Earned Green copy with the payload installed> <output json>

The case definitions are the reviewer's own (claude-assignments/probe-009.py and probe-009-extras.py, owner's
documents): synthetic repositories in a temporary folder, built with the suite's own helpers, a fictional declared
dependency zzfake_declared that is not installed. The reviewer's results on the earlier snapshot: ordinary-loss exit 1,
unavailable-known-base exit 0, partial-base-report exit 0 (both P1), base-filter-excludes-victim exit 1, the smudge
filter ran inside the original repository (P2). After the fixes every case must fail the run (exit not 0) and the
smudge filter must not run. Writes nothing outside the temporary folder and the output file. No network.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

REGRESS = "import zzfake_declared\ndef test_prev():\n    assert False\n"
CASES = (
    ("ordinary-loss", {}, {"tests/test_prev.py": REGRESS}, "valid", ()),
    ("unavailable-known-base", {}, {"tests/test_prev.py": REGRESS}, "missing", ()),
    ("partial-base-report",
     {"conftest.py": "import pytest\ndef pytest_collectreport(report):\n    if report.nodeid.endswith('test_declared.py'):\n"
                     "        pytest.exit('base collection interrupted', returncode=2)\n"},
     {"conftest.py": "", "tests/test_prev.py": REGRESS}, "valid", ()),
    ("base-filter-excludes-victim", {}, {"tests/test_prev.py": REGRESS}, "valid", ("-k", "test_ok")),
)


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    eg, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    d = load("driver_replay", eg / "awbp/tests/test_environment_gaps.py")
    result = {"eg_sha256": {rel: hashlib.sha256((eg / rel).read_bytes()).hexdigest() for rel in
                            ("awbp/templates/ci/eg_environment_gaps.py", "awbp/templates/ci/eg_known_failures.py")},
              "cases": []}
    with tempfile.TemporaryDirectory(prefix="eg-0711-replay-", ignore_cleanup_errors=True) as raw:
        root = Path(raw)
        for name, old, new, kind, args in CASES:
            repo, base = d._history(root / name, old, new)
            before = d._git(repo, "status", "--porcelain")
            index = hashlib.sha256((repo / ".git/index").read_bytes()).hexdigest()
            run = d._pytest(repo, *args, EG_BASE=base if kind == "valid" else "f" * 40)
            text = run.stdout + run.stderr
            result["cases"].append({
                "name": name, "exit": run.returncode, "fails_run": run.returncode != 0,
                "lines": [line for line in text.splitlines() if "coverage lost" in line or "passed" in line
                          or "could not be compared" in line or "not compared" in line][-6:],
                "index_unchanged": hashlib.sha256((repo / ".git/index").read_bytes()).hexdigest() == index,
                "status_unchanged": d._git(repo, "status", "--porcelain") == before})
        g = load("eg_environment_gaps", eg / "awbp/templates/ci/eg_environment_gaps.py")
        repo, base = d._history(root / "smudge", {".gitattributes": "*.dat filter=egprobe\n",
                                                  "fixture.dat": "fictional bytes\n"},
                                {"tests/test_prev.py": REGRESS})
        helper, target = root / "smudge.py", repo / "smudge-side-effect.txt"
        helper.write_text("import sys\nfrom pathlib import Path\nPath(" + repr(str(target)) + ").write_text('smudge executed')\n"
                          "sys.stdout.buffer.write(sys.stdin.buffer.read())\n", encoding="utf-8")
        d._git(repo, "config", "filter.egprobe.smudge", '"' + sys.executable.replace("\\", "/") + '" "' + helper.as_posix() + '"')
        d._git(repo, "config", "filter.egprobe.required", "true")
        d._git(repo, "config", "filter.egprobe.clean", "cat")
        index = hashlib.sha256((repo / ".git/index").read_bytes()).hexdigest()
        lost = g.lost_coverage(repo, base, repo, [repo / "tests/test_prev.py"], eg / "awbp/templates/ci", timeout=60)
        result["smudge"] = {"filter_ran": target.exists(), "lost": lost,
                            "index_unchanged": hashlib.sha256((repo / ".git/index").read_bytes()).hexdigest() == index,
                            "git_status": g._git(repo, "status", "--porcelain")}
    result["all_cases_fail_the_run"] = all(c["fails_run"] for c in result["cases"])
    result["smudge_filter_never_ran"] = not result["smudge"]["filter_ran"]
    result["passed"] = result["all_cases_fail_the_run"] and result["smudge_filter_never_ran"]
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({c["name"]: c["exit"] for c in result["cases"]}), "smudge ran:", result["smudge"]["filter_ran"])
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
