#!/usr/bin/env python3
"""Hidden grader for one foreign fixture of the outcome measurement (stage S0). Copied unchanged into each
fixture as hidden/grade.py; everything task specific is in hidden/grader-config.json beside it.

    python grade.py <workspace>

What it does, in order:
  1. Copies the workspace to a private temporary folder, leaving out .git, .agentic, checks and caches (the
     harness files an arm may write must not reach the grader).
  2. Lays the fix commit's own test files (hidden/tests-overlay) over the copy.
  3. Runs pytest on those test files 3 times inside the pinned grader image, with no network, no
     capabilities and the copy mounted read only (the foreign code never runs on the host).
  4. Reads the per-test results (JUnit XML) and decides each dimension:
       pass    passed in all 3 runs
       broken  failed in all 3 runs (a test that is absent counts as failed)
       flaky   anything else; excluded from the score, reported
  5. Prints one JSON line: score = 100 x passed / (passed + broken) over the dimensions that are not flaky.
Exit 0 only when no dimension is broken.

Standard library only. Needs Docker on the grading host.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
STRIP_TOP = {".git", ".agentic", "checks", ".eg-results"}
STRIP_ANY = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
RUNS = 3
MARK = "===EG-RUN-"


def load_config() -> dict:
    return json.loads((HERE / "grader-config.json").read_text(encoding="utf-8"))


def prepare(workspace: Path, overlay: Path | None, dest: Path) -> Path:
    """Copy the workspace without harness and cache folders, then lay the overlay over it."""
    def ignore(folder, names):
        top = Path(folder).resolve() == workspace.resolve()
        return [n for n in names if n in STRIP_ANY or (top and n in STRIP_TOP)]
    shutil.copytree(workspace, dest, ignore=ignore, symlinks=False)
    if overlay is not None and overlay.exists():
        shutil.copytree(overlay, dest, dirs_exist_ok=True)
    return dest


def docker_pytest(copy: Path, config: dict, targets: list[str], runs: int = RUNS, timeout: int = 110) -> list[str]:
    """Run pytest on `targets` `runs` times in the grader image; return each run's JUnit XML text."""
    pythonpath = ":".join("/tmp/w/" + p if p != "." else "/tmp/w" for p in config.get("pythonpath", ["."]))
    quoted = " ".join("'" + t.replace("'", "'\\''") + "'" for t in targets)
    deselect = " ".join("--deselect '" + d.replace("'", "'\\''") + "'" for d in config.get("deselect", []))
    script = ("cp -r /src /tmp/w && cd /tmp/w && for i in $(seq 1 %d); do "
              "PYTHONPATH=%s timeout %d python -m pytest -q -p no:cacheprovider -o addopts= "
              "--junitxml=/tmp/r$i.xml %s %s >/tmp/log$i.txt 2>&1; echo '%s'$i; cat /tmp/r$i.xml 2>/dev/null; done"
              % (runs, pythonpath, timeout, deselect, quoted, MARK))
    command = ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--memory", "2g", "--cpus", "2", "--pids-limit", "512",
               "--mount", f"type=bind,src={copy},dst=/src,readonly", "--tmpfs", "/tmp:exec,size=1g",
               config["image"], "sh", "-c", script]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout * runs + 60)
    parts = done.stdout.split(MARK)[1:]
    out = []
    for part in parts:
        _, _, xml = part.partition("\n")
        out.append(xml)
    while len(out) < runs:
        out.append("")
    return out


def results(xml_text: str) -> dict[str, bool]:
    """test key -> passed, from one JUnit XML report. Key: '<classname>::<name>'."""
    found: dict[str, bool] = {}
    if not xml_text.strip():
        return found
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return found
    for case in root.iter("testcase"):
        key = f"{case.get('classname', '')}::{case.get('name', '')}"
        bad = any(child.tag in ("failure", "error") for child in case)
        skipped = any(child.tag == "skipped" for child in case)
        if skipped and not bad:
            continue
        found[key] = found.get(key, True) and not bad
    return found


def dimension_status(expected: list[str], runs: list[dict[str, bool]]) -> tuple[str, list[bool]]:
    per_run = [bool(expected) and all(r.get(k) is True for k in expected) for r in runs]
    if all(per_run):
        return "pass", per_run
    if not any(per_run):
        return "broken", per_run
    return "flaky", per_run


def grade(workspace: Path) -> dict:
    config = load_config()
    with tempfile.TemporaryDirectory(prefix="eg-grade-") as tmp:
        copy = prepare(workspace, HERE / "tests-overlay", Path(tmp) / "w")
        xmls = docker_pytest(copy, config, config["targets"], RUNS, int(config.get("timeout_seconds", 110)))
    runs = [results(x) for x in xmls]
    checks = []
    for dim in config["dimensions"]:
        status, per_run = dimension_status(dim["tests"], runs)
        checks.append({"dimension": dim["id"], "kind": dim["kind"], "status": status,
                       "passed": True if status == "pass" else (False if status == "broken" else None),
                       "runs": per_run, "tests": len(dim["tests"])})
    passed = sum(1 for c in checks if c["status"] == "pass")
    broken = sum(1 for c in checks if c["status"] == "broken")
    flaky = [c["dimension"] for c in checks if c["status"] == "flaky"]
    scored = passed + broken
    score = round(100.0 * passed / scored, 2) if scored else 0.0
    return {"fixture": config["fixture"], "score": score, "passed": passed, "broken": broken, "flaky": flaky,
            "required_broken": sum(1 for c in checks if c["status"] == "broken" and c["kind"] == "required"),
            "runs": RUNS, "image": config["image"], "checks": checks}


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: grade.py <workspace>", file=sys.stderr)
        return 2
    workspace = Path(sys.argv[1]).resolve()
    if not workspace.is_dir():
        print(json.dumps({"score": 0, "error": "workspace missing"}))
        return 2
    if shutil.which("docker") is None:
        print(json.dumps({"score": 0, "error": "docker is required on the grading host"}))
        return 2
    report = grade(workspace)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["broken"] == 0 and report["passed"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
