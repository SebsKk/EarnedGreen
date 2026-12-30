#!/usr/bin/env python3
"""A promotion is gated on the release, never on the operator's machine or the programme's progress.

Found promoting 0.7.0 (2026-09-29): tools/promote-candidate.ps1 ran tools/release-gate.ps1 -Mode full,
which is the programme's completion gate (every objective requirement verified, twelve fixtures,
AgenticBench logged in and isolation-proven, and a doctor that also fails on the operator's own
global Codex pointer). That can never all hold for an ordinary release, so 0.6.8, 0.6.9 and 0.7.0
each needed -SkipReleaseGate, and the failure only showed at -Approve because a dry run never ran
the gate. Now:

- doctor tags each row repository or machine (one list, in doctor);
- release-gate -Mode promotion BLOCKS on every check that proves the repository and the release
  (parsers, every Evals suite, doctor's repository rows, the Python suites WITH the tracked-files
  row, the knowledge check, the checkout left unchanged) and RECORDS, with the reason, what only
  describes the machine or the programme (doctor's machine rows, objective-complete,
  twelve-executable-fixtures, the AgenticBench provider and isolation proofs); -Require names
  recorded checks the release does depend on, which then block;
- promote-candidate uses that mode, passes the candidate's release_gate_requires, writes the
  recorded checks into the promotion record, and -CheckReleaseGate runs the gate in a dry run;
- -Mode full (the completion gate) and -Mode infrastructure (setup) are unchanged.

The gate and the promote script run for real, copied into a sandbox beside stub children (the
Evals scripts, doctor, run_all.py, awbp.py; a stub gate for promote-candidate), so neither
production script carries a test hook.

    python -B tests/test_org_promotion_gate.py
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

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
sys.dont_write_bytecode = True
PASS, FAIL = [], []
MACHINE_ROWS_EXACT = {"onedrive", "platform", "powershell-execution-policy", "windows-long-paths"}
RECORDED_IN_PROMOTION = {"objective-complete", "twelve-executable-fixtures", "verified-provider-config",
                         "secure-isolation-proof"}


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def run_ps(shell: str, script: Path, *args: str, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
                          cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600)


def sandbox_env(box: Path) -> dict:
    env = dict(os.environ)
    home = box / "home"
    for folder in (home / "AppData" / "Local", home / "AppData" / "Roaming", box / "tmp"):
        folder.mkdir(parents=True, exist_ok=True)
    env.update(USERPROFILE=str(home), HOME=str(home), LOCALAPPDATA=str(home / "AppData" / "Local"),
               APPDATA=str(home / "AppData" / "Roaming"), TEMP=str(box / "tmp"), TMP=str(box / "tmp"))
    env.pop("PYTHONPATH", None)
    return env


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ── doctor tags every row ───────────────────────────────────────────────────────────────────────

def doctor_scopes(shell: str, box: Path) -> None:
    done = run_ps(shell, ROOT / "tools" / "doctor.ps1", "-TargetRepo", str(ROOT), "-Json", cwd=ROOT,
                  env=sandbox_env(box / "doctor"))
    try:
        report = json.loads(done.stdout[done.stdout.find("{"):])
    except ValueError:
        check("doctor -Json answers", False, done.stdout[-400:] + done.stderr[-400:])
        return
    rows = report.get("checks") or []
    scopes = {row.get("id"): row.get("scope") for row in rows}
    check("doctor tags every row repository or machine",
          bool(rows) and all(s in ("repository", "machine") for s in scopes.values()), json.dumps(scopes)[:500])
    machine = {i for i, s in scopes.items() if s == "machine"}
    want = {i for i in scopes if i.startswith(("global-", "command:")) or i in MACHINE_ROWS_EXACT}
    check("... the machine rows are the global pointers, commands, platform, execution policy, long paths, OneDrive",
          machine == want, f"machine {sorted(machine)} want {sorted(want)}")
    repo_fail = any(r.get("status") == "FAIL" and r.get("scope") == "repository" for r in rows)
    check("... and it reports repository_passed (no repository row FAILs) beside passed",
          report.get("repository_passed") is (not repo_fail) and "passed" in report, json.dumps(report)[:300])


# ── the real gate, beside stub children ─────────────────────────────────────────────────────────

GATE_SCRIPTS = re.findall(r"Run-JsonTest '([^']+)' '([^']+)'", (ROOT / "tools" / "release-gate.ps1").read_text(encoding="utf-8"))

STUB_EVAL = "param([string]$OutputPath)\n'{\"passed\":1,\"failed\":0,\"cases\":1}'\nexit 0\n"
STUB_DOCTOR = ("param([string]$TargetRepo,[switch]$Json)\n"
               "Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'stub-doctor.json')\n")
STUB_RUN_ALL = '''import json, sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]
(root / "awbp" / "tests" / "run-all-args.txt").write_text(" ".join(sys.argv[1:]), encoding="utf-8")
state = json.loads((root / "stub-run-all.json").read_text(encoding="utf-8"))
out = sys.argv[sys.argv.index("--json") + 1]
Path(out).write_text(json.dumps(state), encoding="utf-8")
sys.exit(0 if state["ok"] else 1)
'''
STUB_AWBP = 'print("1 cards, 0 problems")\n'


def gate_fixture(base: Path) -> Path:
    fx = base / "gate"
    for name in ("release-gate.ps1", "_python.ps1"):
        shutil.copy2(ROOT / "tools" / name, write(fx / "tools" / name, ""))
    write(fx / "tools" / "doctor.ps1", STUB_DOCTOR)
    for _, script in GATE_SCRIPTS:
        write(fx / script, STUB_EVAL)
    write(fx / "awbp" / "tests" / "run_all.py", STUB_RUN_ALL)
    write(fx / "awbp" / "awbp.py", STUB_AWBP)
    write(fx / "Runtime" / "stable" / "manifest.json", json.dumps({"release": "0.1.0", "objective": "Objectives/active/obj.json"}))
    write(fx / "Objectives" / "active" / "obj.json",
          json.dumps({"pillars": [{"requirements": [{"id": "R1", "status": "pending"}]}]}))
    write(fx / "Evals" / "fixtures" / "catalog.json", json.dumps({"fixtures": [{"id": "f1"}]}))
    return fx


def set_state(fx: Path, doctor_repo_fail: bool = False, run_all_ok: bool = True) -> None:
    rows = [{"id": "stable-manifest", "status": "FAIL" if doctor_repo_fail else "PASS", "message": "m", "scope": "repository"},
            {"id": "global-codex", "status": "FAIL", "message": "missing ~/.codex/AGENTS.md", "scope": "machine"}]
    fails = sum(r["status"] == "FAIL" for r in rows)
    write(fx / "stub-doctor.json", json.dumps({"passed": False, "repository_passed": not doctor_repo_fail,
                                               "failures": fails, "warnings": 0, "checks": rows}))
    write(fx / "stub-run-all.json", json.dumps({"ok": run_all_ok, "rows": [
        {"name": "test_a.py", "status": "PASS"},
        {"name": "tracked files", "status": "PASS" if run_all_ok else "FAIL"}]}))


def gate(shell: str, fx: Path, box: Path, *args: str) -> tuple[int, dict, str]:
    out = box / "gate-report.json"
    if out.exists():
        out.unlink()
    done = run_ps(shell, fx / "tools" / "release-gate.ps1", *args, "-OutputPath", str(out), cwd=fx,
                  env=sandbox_env(box / "gate-env"))
    try:
        report = json.loads(out.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        report = {}
    return done.returncode, report, done.stdout[-600:] + done.stderr[-600:]


def by_id(rows) -> dict:
    return {r.get("id"): r for r in rows or []}


def gate_modes(shell: str, box: Path) -> None:
    check("the gate runs a known list of Evals scripts", len(GATE_SCRIPTS) >= 10, str(GATE_SCRIPTS))
    fx = gate_fixture(box)
    args_file = fx / "awbp" / "tests" / "run-all-args.txt"

    set_state(fx)
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    checks, recorded = by_id(report.get("checks")), by_id(report.get("recorded"))
    check("promotion: a machine-only doctor failure and an unfinished programme do not block (exit 0, passed)",
          code == 0 and report.get("passed") is True and report.get("mode") == "promotion", f"exit {code}: {out}")
    check("... the blocking checks prove the repository: parsers, every Evals suite, doctor, the suites, knowledge",
          {"json-parse", "powershell-parse", "doctor", "awbp-tests", "knowledge-check", "checkout-unchanged"}
          | {i for i, _ in GATE_SCRIPTS} <= set(checks), sorted(checks))
    check("... the programme checks are recorded, not blocking, each with its result and the reason",
          RECORDED_IN_PROMOTION <= set(recorded) and not (RECORDED_IN_PROMOTION & set(checks))
          and all(recorded[i].get("passed") is False and recorded[i].get("why_not_blocking") for i in RECORDED_IN_PROMOTION),
          json.dumps(report.get("recorded"))[:600])
    check("... doctor's machine rows are recorded with their status (global-codex FAIL)",
          recorded.get("doctor:global-codex", {}).get("passed") is False
          and recorded.get("doctor:global-codex", {}).get("why_not_blocking"), json.dumps(report.get("recorded"))[:400])
    check("... and the suites run WITH the tracked-files row (promotion starts from a committed tree)",
          args_file.is_file() and "--no-tracked" not in args_file.read_text(encoding="utf-8"),
          args_file.read_text(encoding="utf-8") if args_file.is_file() else "run_all not called")

    set_state(fx, doctor_repo_fail=True)
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    check("promotion: a repository row of doctor that FAILs blocks",
          code != 0 and report.get("passed") is False and by_id(report.get("checks")).get("doctor", {}).get("passed") is False,
          f"exit {code}: {out}")

    set_state(fx, run_all_ok=False)
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    suites = by_id(report.get("checks")).get("awbp-tests", {})
    check("promotion: uncommitted files (the tracked-files row) block, and the summary says so",
          code != 0 and suites.get("passed") is False and "tracked files" in str(suites.get("summary")),
          f"exit {code}: {json.dumps(suites)}")

    set_state(fx)
    code, report, out = gate(shell, fx, box, "-Mode", "promotion", "-Require", "objective-complete,verified-provider-config")
    checks = by_id(report.get("checks"))
    check("promotion -Require: a named recorded check blocks (the release depends on it)",
          code != 0 and checks.get("objective-complete", {}).get("passed") is False
          and "verified-provider-config" in checks and "objective-complete" not in by_id(report.get("recorded")),
          f"exit {code}: {out}")

    code, report, out = gate(shell, fx, box, "-Mode", "promotion", "-Require", "no-such-check")
    check("promotion -Require: an unknown id is refused, naming the ids it can take",
          code != 0 and "no-such-check" in out and "objective-complete" in out, f"exit {code}: {out}")

    code, report, out = gate(shell, fx, box, "-Mode", "full")
    checks = by_id(report.get("checks"))
    check("full (the completion gate) is unchanged: the programme checks and the whole doctor block",
          code != 0 and RECORDED_IN_PROMOTION <= set(checks) and checks.get("doctor", {}).get("passed") is False
          and not report.get("recorded"), f"exit {code}: {out}")

    code, report, out = gate(shell, fx, box, "-Mode", "infrastructure")
    check("infrastructure (setup) is unchanged: the suites run without the tracked-files row",
          "--no-tracked" in args_file.read_text(encoding="utf-8") and not (RECORDED_IN_PROMOTION & set(by_id(report.get("checks")))),
          args_file.read_text(encoding="utf-8"))


STUB_ISOLATION_SKIPPED = ("param([string]$OutputPath,[string]$Distro)\n"
                          "'{\"schema_version\":2,\"passed\":true,\"skipped\":true,\"available\":false,"
                          "\"reason\":\"stub: wsl is not available\",\"cases\":0,\"failed\":0}'\nexit 0\n")


def gate_skipped_isolation(shell: str, box: Path) -> None:
    """A skipped sandbox proof (no WSL here) is never a proven row: promotion records it, and it blocks only when
    the release requires secure-isolation-proof; full and infrastructure keep it as a failed (not proven) row."""
    fx = gate_fixture(box / "skip-case")
    write(fx / "Evals" / "test-wsl-isolation.ps1", STUB_ISOLATION_SKIPPED)
    set_state(fx)
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    checks, recorded = by_id(report.get("checks")), by_id(report.get("recorded"))
    row = recorded.get("wsl-isolation", {})
    check("promotion, skipped sandbox proof, no -Require: exit 0, the row recorded as not proven (not blocking)",
          code == 0 and report.get("passed") is True and "wsl-isolation" not in checks
          and row.get("passed") is False and row.get("skipped") is True and row.get("why_not_blocking"),
          f"exit {code}: {json.dumps(row)} {out[-300:]}")
    check("... and secure-isolation-proof is recorded not proven too",
          recorded.get("secure-isolation-proof", {}).get("passed") is False, json.dumps(report.get("recorded"))[:400])
    code, report, out = gate(shell, fx, box, "-Mode", "promotion", "-Require", "secure-isolation-proof")
    checks = by_id(report.get("checks"))
    check("promotion, skipped sandbox proof, -Require secure-isolation-proof: exit 1, the row blocks",
          code == 1 and report.get("passed") is False and checks.get("wsl-isolation", {}).get("passed") is False
          and checks.get("wsl-isolation", {}).get("skipped") is True, f"exit {code}: {out[-300:]}")
    for mode in ("full", "infrastructure"):
        code, report, out = gate(shell, fx, box, "-Mode", mode)
        row = by_id(report.get("checks")).get("wsl-isolation", {})
        check(f"{mode}: a skipped sandbox proof is a blocking row that is not proven",
              code != 0 and row.get("passed") is False and row.get("skipped") is True
              and "skipped" in str(row.get("summary")), f"exit {code}: {json.dumps(row)}")
    # secure-isolation-proof, with the AgenticBench proof present: not proven while the sandbox proof is skipped,
    # proven when it ran and passed.
    write(fx / "Evals" / "local" / "agenticbench-status.json", json.dumps(
        {"ready": True, "checks": [{"id": "windows-drive-not-mounted", "status": "PASS"}]}))
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    secure = by_id(report.get("recorded")).get("secure-isolation-proof", {})
    check("secure-isolation-proof is not proven while this run's sandbox proof was skipped",
          secure.get("passed") is False, json.dumps(secure))
    write(fx / "Evals" / "test-wsl-isolation.ps1",
          "param([string]$OutputPath,[string]$Distro)\n'{\"passed\":true,\"skipped\":false,\"cases\":17,\"failed\":0}'\nexit 0\n")
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    secure = by_id(report.get("recorded")).get("secure-isolation-proof", {})
    check("... and proven when the sandbox proof ran and passed (the check can pass)",
          secure.get("passed") is True and by_id(report.get("checks")).get("wsl-isolation", {}).get("passed") is True,
          json.dumps(secure))
    (fx / "Evals" / "local" / "agenticbench-status.json").unlink()
    # Control: a proof that ran and failed still blocks in promotion without any -Require.
    write(fx / "Evals" / "test-wsl-isolation.ps1",
          "param([string]$OutputPath,[string]$Distro)\n'{\"passed\":false,\"skipped\":false,\"cases\":17,\"failed\":1}'\nexit 1\n")
    code, report, out = gate(shell, fx, box, "-Mode", "promotion")
    check("promotion: a sandbox proof that ran and failed blocks without -Require",
          code != 0 and by_id(report.get("checks")).get("wsl-isolation", {}).get("passed") is False, f"exit {code}")


# ── the real promote script, beside a stub gate ─────────────────────────────────────────────────

STUB_GATE = r'''[CmdletBinding()]
param([string]$Mode,[string]$OutputPath,[string]$Require)
$root=Split-Path -Parent $PSScriptRoot
"$Mode|$Require" | Set-Content -Encoding UTF8 (Join-Path $root 'gate-args.txt')
$ok=(Get-Content -Raw (Join-Path $root 'gate-scenario.txt')).Trim() -eq 'pass'
$checks=@([pscustomobject]@{id='awbp-tests';passed=$ok;exit_code=0;summary=$(if($ok){'99/99 rows ok'}else{'98/99 rows ok; not ok: tracked files FAIL'})})
$recorded=@([pscustomobject]@{id='objective-complete';passed=$false;summary='22 open requirements';why_not_blocking='programme progress'})
$r=[ordered]@{schema_version=1;mode=$Mode;passed=$ok;checks_passed=$(if($ok){1}else{0});checks_failed=$(if($ok){0}else{1});checks=$checks;recorded=$recorded}
$r|ConvertTo-Json -Depth 6|Set-Content -Encoding UTF8 $OutputPath
if(-not $ok){exit 1}
'''


def promote_fixture(base: Path, requires=None) -> Path:
    sb = base / ("promote-req" if requires else "promote")
    for name in ("promote-candidate.ps1", "_python.ps1"):
        shutil.copy2(ROOT / "tools" / name, write(sb / "tools" / name, ""))
    write(sb / "tools" / "release-gate.ps1", STUB_GATE)
    stable = write(sb / "Runtime" / "stable" / "manifest.json", '{"release":"0.1.0"}')
    target = write(sb / "Models" / "providers.json", '{"version":"old"}')
    cand = sb / "Research" / "candidate-packages" / "test-candidate"
    for name, text in (("claims.json", "[]"), ("rejected-claims.json", "[]"), ("source-registry.patch.json", "{}"),
                       ("eval-plan.json", "{}"), ("proposed-changes.md", "# Change"), ("report.md", "# Report"),
                       ("run-manifest.json", '{"status":"awaiting-eval"}'), ("eval-result.json", '{"passed":2,"failed":0}')):
        write(cand / name, text)
    (cand / "report.pdf").write_bytes(b"%PDF")
    payload = write(cand / "promotion" / "payload" / "providers.json", '{"version":"new"}')
    (sb / "Runtime" / "releases").mkdir(parents=True, exist_ok=True)
    sha = lambda p: __import__("hashlib").sha256(p.read_bytes()).hexdigest().upper()
    manifest = {"schema_version": 1, "candidate_id": "test-candidate", "release": "0.2.0-test",
                "status": "awaiting-approval", "stable_manifest_before_sha256": sha(stable),
                "required_evals": [{"report": "eval-result.json", "minimum_passed": 2, "maximum_failed": 0}],
                "files": [{"source": "promotion/payload/providers.json", "target": "Models/providers.json",
                           "before_sha256": sha(target), "after_sha256": sha(payload)}]}
    if requires is not None:
        manifest["release_gate_requires"] = requires
    write(cand / "promotion" / "manifest.json", json.dumps(manifest))
    return sb


def promote(shell: str, sb: Path, box: Path, scenario: str, *args: str) -> tuple[int, str]:
    write(sb / "gate-scenario.txt", scenario)
    gate_args = sb / "gate-args.txt"
    if gate_args.exists():
        gate_args.unlink()
    done = run_ps(shell, sb / "tools" / "promote-candidate.ps1", "-Candidate", "test-candidate", "-Root", str(sb),
                  *args, cwd=sb, env=sandbox_env(box / "promote-env"))
    return done.returncode, done.stdout + done.stderr


def promote_flow(shell: str, box: Path) -> None:
    sb = promote_fixture(box)
    target = sb / "Models" / "providers.json"
    gate_args = sb / "gate-args.txt"

    code, out = promote(shell, sb, box, "pass")
    check("a dry run without -CheckReleaseGate previews (exit 3) and does not run the gate",
          code == 3 and not gate_args.exists(), f"exit {code}: {out[-300:]}")

    code, out = promote(shell, sb, box, "pass", "-CheckReleaseGate")
    check("-CheckReleaseGate: the dry run runs the promotion gate and previews (exit 3) when it passes",
          code == 3 and gate_args.is_file() and gate_args.read_text(encoding="utf-8-sig").startswith("promotion|")
          and '"mode"' in out and "objective-complete" in out, f"exit {code}: {out[-500:]}")
    reports = sb / "Evals" / "reports"
    check("... and writes nothing into the checkout: the preview's gate report goes to the temp folder",
          not reports.exists() or not any(reports.iterdir()), str(list(reports.iterdir()) if reports.exists() else ""))

    code, out = promote(shell, sb, box, "fail", "-CheckReleaseGate")
    check("-CheckReleaseGate: a failing gate stops the dry run (not exit 3), naming the check and its summary",
          code not in (0, 3) and "awbp-tests" in out and "tracked files" in out
          and '"old"' in target.read_text(encoding="utf-8"), f"exit {code}: {out[-500:]}")

    code, out = promote(shell, sb, box, "fail", "-Approve", "-ApprovedBy", "test")
    check("-Approve with a failing gate refuses, writes nothing and names the failing check",
          code != 0 and '"old"' in target.read_text(encoding="utf-8") and "awbp-tests" in out
          and not (sb / "Runtime" / "releases" / "0.2.0-test").exists(), f"exit {code}: {out[-500:]}")

    code, out = promote(shell, sb, box, "pass", "-Approve", "-ApprovedBy", "test")
    record_path = sb / "Runtime" / "releases" / "0.2.0-test" / "promotion-record.json"
    record = json.loads(record_path.read_text(encoding="utf-8-sig")) if record_path.is_file() else {}
    gate_rec = record.get("release_gate") or {}
    check("-Approve with a passing gate promotes, and the gate ran in promotion mode",
          code == 0 and '"new"' in target.read_text(encoding="utf-8")
          and gate_args.read_text(encoding="utf-8-sig").startswith("promotion|"), f"exit {code}: {out[-500:]}")
    check("... the promotion record keeps the gate's mode and every recorded check with its reason",
          gate_rec.get("enforced") is True and gate_rec.get("passed") is True and gate_rec.get("mode") == "promotion"
          and any(r.get("id") == "objective-complete" and r.get("why_not_blocking") for r in gate_rec.get("recorded") or []),
          json.dumps(gate_rec)[:500])

    sbr = promote_fixture(box, requires=["objective-complete", "verified-provider-config"])
    code, out = promote(shell, sbr, box, "pass", "-CheckReleaseGate")
    check("the candidate's release_gate_requires reaches the gate as -Require",
          (sbr / "gate-args.txt").is_file()
          and (sbr / "gate-args.txt").read_text(encoding="utf-8-sig").strip() == "promotion|objective-complete,verified-provider-config",
          (sbr / "gate-args.txt").read_text(encoding="utf-8-sig") if (sbr / "gate-args.txt").is_file() else out[-400:])
    bad = promote_fixture(box / "bad", requires="objective-complete")
    code, out = promote(shell, bad, box, "pass", "-CheckReleaseGate")
    check("a release_gate_requires that is not a list of ids is refused",
          code not in (0, 3) and "release_gate_requires" in out, f"exit {code}: {out[-300:]}")


def main() -> int:
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        print("SKIP: no PowerShell (powershell or pwsh) on PATH; the release gate and promote-candidate are PowerShell")
        print("\n0 passed, 0 failed")
        return 0
    box = Path(tempfile.mkdtemp(prefix="awbp-promo-gate-"))
    try:
        doctor_scopes(shell, box)
        gate_modes(shell, box)
        gate_skipped_isolation(shell, box)
        promote_flow(shell, box)
    finally:
        shutil.rmtree(box, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
