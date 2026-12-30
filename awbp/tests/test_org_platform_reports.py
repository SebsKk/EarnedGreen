#!/usr/bin/env python3
"""Running an eval or the release gate writes nothing into the checkout unless the caller asks for it.

Fix round 2026-09-28, owner P1, re-audit finding M13. Every Evals script defaulted -OutputPath to
<checkout>/Evals/reports and the release gate ran them without one, so one gate run left ten new report
files in the repository (plus the gate's own report). The self-tests that need fresh fixture validity
records (test-benchmark-safety, test-real-world-battery) also wrote regenerated records into
<checkout>/Evals/reports whenever the tracked ones were stale, which is every fresh clone (git gives every
file the checkout time).

Now:
  * an eval run without -OutputPath writes its report under <temp>/earned-green-reports (Get-EGReportPath in
    tools/_python.ps1); an explicit -OutputPath is honoured as before;
  * Evals/validate-outcome-harness.ps1 keeps Evals/reports as its default, because that report is the fixture
    validity record Evals/tools/fixture-admission.ps1 reads from there (running it is asking for one); the
    release gate passes it a temporary -OutputPath;
  * the release gate passes a temporary -OutputPath to every suite and writes its own report to the temp
    folder unless -OutputPath is given (promote-candidate.ps1 gives one);
  * the two self-tests build their campaigns over a scratch mirror of what admission reads
    (Evals/_admission-mirror.ps1) and put any regenerated record there.

The release gate itself is not run here (it runs this runner's suites, so it would recurse); its checkout
footprint is checked on a copy of the repository in the P1 log.

    python -B awbp/tests/test_org_platform_reports.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ON_WINDOWS = os.name == "nt"
RECORD_WRITER = "validate-outcome-harness.ps1"

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail) if detail and not condition else ''}")


def find_powershell() -> str | None:
    for name in (("powershell", "pwsh") if ON_WINDOWS else ("pwsh",)):
        found = shutil.which(name)
        if found:
            return found
    return None


PS = find_powershell()


def code_lines(path: Path):
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.lstrip().startswith("#"):
            yield number, line


def report_scripts() -> list[Path]:
    """Every Evals script that takes -OutputPath."""
    out = []
    for path in sorted(list((ROOT / "Evals").glob("*.ps1")) + list((ROOT / "Evals" / "tools").glob("*.ps1"))):
        text = path.read_text(encoding="utf-8-sig")
        if re.search(r"\[string\]\$OutputPath", text):
            out.append(path)
    return out


# --- static --------------------------------------------------------------------------------------------------

def test_static() -> None:
    helper = (ROOT / "tools" / "_python.ps1").read_text(encoding="utf-8-sig")
    check("tools/_python.ps1 defines Get-EGReportPath", "function Get-EGReportPath" in helper)
    scripts = report_scripts()
    check("found the Evals scripts that take -OutputPath", len(scripts) >= 9, [p.name for p in scripts])
    for path in scripts:
        rel = path.relative_to(ROOT).as_posix()
        into_checkout = [n for n, line in code_lines(path) if re.search(r"Evals/reports", line) and re.search(r"OutputPath|reportsDir", line)]
        if path.name == RECORD_WRITER:
            check(f"{rel}: still records into Evals/reports by default (fixture admission reads its records there)", bool(into_checkout))
            continue
        check(f"{rel}: the default report goes to the temp folder, not <checkout>/Evals/reports",
              not into_checkout and "Get-EGReportPath" in path.read_text(encoding="utf-8-sig"), f"lines {into_checkout}")
    gate = ROOT / "tools" / "release-gate.ps1"
    gate_text = gate.read_text(encoding="utf-8-sig")
    runs = [line.strip() for _, line in code_lines(gate) if line.strip().startswith("Run-JsonTest ")]
    check("release gate: every suite that takes -OutputPath is given one (-WithReport)",
          len(runs) >= 12 and all("-WithReport" in r for r in runs if not re.search(r"test-real-world-battery|check-secret-hygiene", r)),
          runs)
    check("release gate: its own report defaults to the temp folder", "Get-EGReportPath" in gate_text and "Evals/reports" not in
          "\n".join(line for _, line in code_lines(gate)))
    for name in ("test-benchmark-safety.ps1", "test-real-world-battery.ps1"):
        path = ROOT / "Evals" / name
        bare = [n for n, line in code_lines(path) if RECORD_WRITER in line and "-OutputPath" not in line]
        check(f"Evals/{name}: never runs {RECORD_WRITER} without -OutputPath (no record written into the checkout)", not bare, bare)
        check(f"Evals/{name}: builds its campaigns over the admission mirror", "New-EGAdmissionMirror" in path.read_text(encoding="utf-8-sig"))


# --- dynamic -------------------------------------------------------------------------------------------------

def sandbox(work: Path, label: str) -> dict:
    home = work / label
    temp = home / "tmp"
    for sub in (home / "AppData" / "Local", home / "AppData" / "Roaming", temp):
        sub.mkdir(parents=True, exist_ok=True)
    return {"HOME": str(home), "USERPROFILE": str(home), "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "APPDATA": str(home / "AppData" / "Roaming"), "TEMP": str(temp), "TMP": str(temp),
            "PSModuleAnalysisCachePath": str(home / "ModuleAnalysisCache"), "PYTHONDONTWRITEBYTECODE": "1"}


def ps_file(script: Path, *args: str, cwd: Path, env: dict, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args], cwd=cwd,
                          env=dict(os.environ, **env), capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, stdin=subprocess.DEVNULL)


def listing(folder: Path) -> set[str]:
    return {f"{p.name}|{p.stat().st_size}|{p.stat().st_mtime_ns}" for p in folder.iterdir()} if folder.is_dir() else set()


def test_default_and_explicit(work: Path) -> None:
    reports = ROOT / "Evals" / "reports"
    for name in ("run-model-routing.ps1", "test-windows-platform.ps1"):
        if name == "test-windows-platform.ps1" and not ON_WINDOWS:
            SKIP.append("test-windows-platform.ps1 is Windows-only")
            continue
        env = sandbox(work, f"home-{name}")
        before = listing(reports)
        done = ps_file(ROOT / "Evals" / name, cwd=work, env=env)
        written = sorted(p.name for p in (Path(env["TEMP"]) / "earned-green-reports").glob("*.json")) if (Path(env["TEMP"]) / "earned-green-reports").is_dir() else []
        check(f"{name} without -OutputPath: exit 0, report in <temp>/earned-green-reports, nothing new in Evals/reports",
              done.returncode == 0 and len(written) == 1 and listing(reports) == before,
              f"exit {done.returncode}, temp reports {written}, new in Evals/reports {sorted(listing(reports) - before)}; {done.stderr[-300:]}")
        explicit = work / f"explicit {name}.json"
        done = ps_file(ROOT / "Evals" / name, "-OutputPath", str(explicit), cwd=work, env=env)
        data = json.loads(explicit.read_text(encoding="utf-8-sig")) if explicit.exists() else {}
        check(f"{name} with -OutputPath: the report is written exactly there", done.returncode == 0 and data.get("failed") == 0,
              f"exit {done.returncode}; {done.stderr[-300:]}")


def test_stale_records_stay_out_of_the_checkout(work: Path) -> None:
    """test-real-world-battery.ps1 -Root <copy> on a copy whose fixtures are newer than every tracked validity
    record (what a fresh clone looks like): it must pass and leave the copy's Evals/reports as it was."""
    copy = work / "stale copy"

    def skip_run_state(folder: str, names: list[str]) -> set[str]:
        # Evals/runs, experiments and local hold run state, not what the battery test reads.
        return {n for n in names if n == "__pycache__" or (Path(folder) == ROOT / "Evals" and n in ("runs", "experiments", "local"))}

    for rel in ("Evals", "tools"):
        shutil.copytree(ROOT / rel, copy / rel, ignore=skip_run_state)
    (copy / "Evals" / "runs").mkdir()
    for path in (copy / "Evals" / "fixtures").rglob("*"):
        if path.is_file():
            os.utime(path)   # newer than every record: all stale, as on a fresh clone
    reports = copy / "Evals" / "reports"
    before = listing(reports)
    env = sandbox(work, "home-battery")
    done = ps_file(copy / "Evals" / "test-real-world-battery.ps1", "-Root", str(copy), cwd=work, env=env, timeout=1800)
    added = sorted(listing(reports) - before)
    try:
        data = json.loads(done.stdout[done.stdout.index("{"):])
    except ValueError:
        data = {}
    check("test-real-world-battery.ps1 with every validity record stale passes and writes no record into Evals/reports",
          done.returncode == 0 and data.get("failed") == 0 and not added,
          f"exit {done.returncode}, failed {data.get('failed')}, added {added}; {done.stderr[-400:]}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_static()
    if not PS:
        SKIP.append("no PowerShell (powershell or pwsh) here: the eval runs did not happen")
    else:
        work = Path(tempfile.mkdtemp(prefix="eg-reports-"))
        try:
            test_default_and_explicit(work)
            test_stale_records_stay_out_of_the_checkout(work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for reason in SKIP:
        print(f"SKIP: {reason}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
