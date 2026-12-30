#!/usr/bin/env python3
"""Tools described as report-only or status-only must not write.

Defect issue-report-only-tools-write:
  * awbp/vault_hygiene.py and tools/vault-hygiene.ps1 call the scan REPORT-ONLY
    ("It NEVER deletes or edits anything"), yet the command line always wrote
    two dated report files into the repository (default research-outputs/hygiene).
  * tools/loop-checkpoint.ps1 -Action status rewrote the loop state file
    (and created one when none existed).

The fixed contract, pinned here:
  * a bare scan writes nothing; the report files are written only when an
    explicit output option is given (--output-dir DIR or --write-report);
  * -Action status reads the state and prints it, writing nothing;
  * the mutating loop actions still persist state as before.

Everything runs on TEMP COPIES: a skeleton repository holding a copy of
vault_hygiene.py / vault-hygiene.ps1 / loop-checkpoint.ps1, so nothing in the
real repository is scanned into or written.

    python -B tests/test_fix_report_only_tools.py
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
sys.dont_write_bytecode = True

from mcp_capabilities import powershell_executable  # noqa: E402

# The interpreter the MCP server uses (Windows PowerShell or pwsh on Windows, pwsh elsewhere);
# None where neither exists: the .ps1 checks are then skipped with a SKIP line and the
# Python checks still run.
POWERSHELL = powershell_executable()

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def diff(before: dict[str, bytes], after: dict[str, bytes]) -> list[str]:
    changed = [k for k in after if k not in before or before[k] != after[k]]
    removed = [k for k in before if k not in after]
    return changed + [f"-{k}" for k in removed]


ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def ps(script: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
                          cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=ENV, timeout=180)


def py(script: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(script), *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=ENV, timeout=180)


# --- vault hygiene -------------------------------------------------------------------

def build_skeleton(repo: Path) -> None:
    (repo / "Runtime" / "stable").mkdir(parents=True)
    (repo / "Runtime" / "stable" / "manifest.json").write_text("{}", encoding="utf-8")
    (repo / "Research" / "candidate-packages").mkdir(parents=True)
    (repo / "awbp").mkdir()
    (repo / "tools").mkdir()
    shutil.copy2(ROOT / "awbp" / "vault_hygiene.py", repo / "awbp" / "vault_hygiene.py")
    # vault_hygiene finds the checkout through eg_paths.find_root (contract C1, 2026-09-28);
    # it reads no risk vocabulary, so awbp/risk-signals.json is not needed here.
    shutil.copy2(ROOT / "awbp" / "eg_paths.py", repo / "awbp" / "eg_paths.py")
    shutil.copy2(ROOT / "tools" / "vault-hygiene.ps1", repo / "tools" / "vault-hygiene.ps1")


def summary(done: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {}


def test_vault_hygiene(repo: Path) -> None:
    script = repo / "awbp" / "vault_hygiene.py"
    launcher = repo / "tools" / "vault-hygiene.ps1"

    before = snapshot(repo)
    done = py(script, "--as-of", "2026-09-27", cwd=repo)
    written = diff(before, snapshot(repo))
    check("vault_hygiene.py bare scan exits 0", done.returncode == 0, done.stderr.strip()[-200:])
    check("vault_hygiene.py bare scan writes nothing", not written, f"wrote {written}")
    check("bare scan still prints the headline summary", "broken_references" in summary(done))

    # A fresh tree for the launcher, so a report left by the call above cannot
    # mask a second write of identical bytes.
    if POWERSHELL is not None:
        shutil.rmtree(repo / "research-outputs", ignore_errors=True)
        before = snapshot(repo)
        done = ps(launcher, "--as-of", "2026-09-27", cwd=repo)
        written = diff(before, snapshot(repo))
        check("tools/vault-hygiene.ps1 bare scan exits 0", done.returncode == 0, done.stderr.strip()[-200:])
        check("tools/vault-hygiene.ps1 bare scan writes nothing", not written, f"wrote {written}")

    out = repo / "explicit-out"
    done = py(script, "--as-of", "2026-09-27", "--output-dir", str(out), cwd=repo)
    names = sorted(p.name for p in out.glob("*")) if out.exists() else []
    check("--output-dir DIR writes both dated reports there",
          names == ["vault-hygiene-report-20260927.json", "vault-hygiene-report-20260927.md"], f"{names}")
    check("summary names the written report", summary(done).get("report_json", "") is not None
          and str(summary(done).get("report_json", "")).endswith("vault-hygiene-report-20260927.json"))

    if POWERSHELL is not None:
        shutil.rmtree(repo / "research-outputs", ignore_errors=True)
        done = ps(launcher, "--as-of", "2026-09-27", "--write-report", cwd=repo)
        default_dir = repo / "research-outputs" / "hygiene"
        names = sorted(p.name for p in default_dir.glob("*")) if default_dir.exists() else []
        check("--write-report writes to the default hygiene folder",
              done.returncode == 0 and len(names) == 2, f"exit={done.returncode} {names} {done.stderr.strip()[-160:]}")


# --- loop checkpoint -----------------------------------------------------------------

def test_loop_status(root: Path) -> None:
    loop = root / "loop"
    loop.mkdir()
    shutil.copy2(ROOT / "tools" / "loop-checkpoint.ps1", root / "loop-checkpoint.ps1")
    script = root / "loop-checkpoint.ps1"
    manifest = {"id": "t-loop", "objective": "x",
                "budgets": {"max_iterations": 10, "max_failures": 2, "max_no_progress": 2,
                            "max_seconds": 600, "max_cost": 10},
                "kill_file": "STOP", "state_path": "state.json"}
    (loop / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    state = loop / "state.json"
    mpath = str(loop / "manifest.json")

    done = ps(script, "-ManifestPath", mpath, "-Action", "status", cwd=root)
    check("status with no state prints the ready state", done.returncode == 0 and '"ready"' in done.stdout,
          f"exit={done.returncode} {done.stderr.strip()[-160:]}")
    check("status with no state creates no state file", not state.exists())

    ps(script, "-ManifestPath", mpath, "-Action", "start", cwd=root)
    check("start still persists state", state.exists())
    if not state.exists():
        return
    saved = state.read_bytes()
    done = ps(script, "-ManifestPath", mpath, "-Action", "status", cwd=root)
    check("status on a running loop exits 0 and reports running",
          done.returncode == 0 and '"running"' in done.stdout, f"exit={done.returncode}")
    check("status leaves the state file byte-identical", state.read_bytes() == saved)

    (loop / "STOP").write_text("", encoding="utf-8")
    done = ps(script, "-ManifestPath", mpath, "-Action", "status", cwd=root)
    check("status still reports a tripped kill switch (exit 4)",
          done.returncode == 4 and "kill-switch" in done.stdout, f"exit={done.returncode}")
    check("status with a tripped kill switch still writes nothing", state.read_bytes() == saved)
    (loop / "STOP").unlink()

    ps(script, "-ManifestPath", mpath, "-Action", "progress", "-Fingerprint", "a", cwd=root)
    after = json.loads(state.read_text(encoding="utf-8-sig"))
    check("progress still persists state", int(after.get("iterations", 0)) == 1, f"{after.get('iterations')}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    raw = tempfile.mkdtemp(prefix="eg-fix-report-only-")
    try:
        repo = Path(raw) / "repo"
        repo.mkdir()
        build_skeleton(repo)
        test_vault_hygiene(repo)
        if POWERSHELL is not None:
            loop_root = Path(raw) / "loopcase"
            loop_root.mkdir()
            test_loop_status(loop_root)
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    if POWERSHELL is None:
        print("SKIP: the tools/vault-hygiene.ps1 and tools/loop-checkpoint.ps1 checks did not run: neither Windows "
              "PowerShell nor pwsh was found (mcp_capabilities.powershell_executable()); the Python checks ran")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
