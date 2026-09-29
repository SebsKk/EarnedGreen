#!/usr/bin/env python3
"""Round R2 (2026-09-28): setup answers "is this machine ready"; its reports say what failed and what to do.

  knowledge  Setup/bootstrap/setup.ps1: the infrastructure gate's knowledge-check (awbp knowledge check: card
             drift, stale generated knowledge files) is reported in setup's own knowledge-check row, PASS or WARN,
             and named in next_action; it never decides core_ready. The release gate itself keeps it blocking.
  optional   setup.ps1: optional_failed lists every optional capability that was requested and failed
             (-InstallCodex with no usable WSL, or with Codex still missing after the installer; -LoginCodex with
             no Codex CLI; -Distro naming a distribution that is not usable; a failed isolation proof), and
             next_action says what failed and what to do instead of "Environment is ready".
  provider   tools/preflight.ps1 -Mode benchmark: a provider snapshot it cannot use (setup.ps1's Codex-in-WSL
             record, a bad or missing expires_at, an expired or incomplete snapshot, no file, not JSON) is a
             provider-record FAIL naming the file, the field and what to run, never a raw cast error.

Setup runs on a scratch copy of the two setup scripts and tools/_python.ps1 with stubs for tools/init.ps1, the
release gate, the isolation proof and wsl (a .bat file); preflight on a scratch copy with stub doctors. Every
child runs from a scratch folder with HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP and AWBP_ANCHOR_DIR inside
it; the run must leave the checkout unchanged.

    python -B awbp/tests/test_org_platform_r2_setup.py
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ON_WINDOWS = os.name == "nt"
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
sys.dont_write_bytecode = True

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail)[:700] if detail and not condition else ''}")


def find_powershell() -> str | None:
    for name in (("powershell", "pwsh") if ON_WINDOWS else ("pwsh",)):
        found = shutil.which(name)
        if found:
            return found
    return None


PS = find_powershell()


def sandbox_env(work: Path, label: str) -> dict:
    home = work / label
    for sub in ("AppData/Local", "AppData/Roaming", "tmp", "anchors"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    env = {"HOME": str(home), "USERPROFILE": str(home), "LOCALAPPDATA": str(home / "AppData" / "Local"),
           "APPDATA": str(home / "AppData" / "Roaming"), "TEMP": str(home / "tmp"), "TMP": str(home / "tmp"),
           "AWBP_ANCHOR_DIR": str(home / "anchors"), "PSModuleAnalysisCachePath": str(home / "ModuleAnalysisCache"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    if ON_WINDOWS:
        drive, rest = os.path.splitdrive(str(home))
        env.update(HOMEDRIVE=drive, HOMEPATH=rest)
    return env


def ps(argv: list[str], cwd: Path, env_extra: dict, path: str | None = None, timeout: int = 300) -> tuple[int, str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in {n.upper() for n in env_extra}}
    env.update(env_extra)
    if path is not None:
        env["PATH"] = path
    done = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", *argv], cwd=cwd, env=env,
                          capture_output=True, timeout=timeout, creationflags=NO_CONSOLE, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")


def last_json(text: str):
    start = text.find("{")
    try:
        return json.loads(text[start:]) if start >= 0 else None
    except json.JSONDecodeError:
        return None


def top_level() -> set[str]:
    return {p.name for p in ROOT.iterdir()}


def header_of(text: str) -> str:
    return " ".join(" ".join(line.lstrip("# ") for line in text.split("$ErrorActionPreference", 1)[0].splitlines()
                             if line.lstrip().startswith("#")).split())


def section(markdown: str, heading: str) -> str:
    parts = markdown.split(f"\n## {heading}\n", 1)
    body = parts[1].split("\n## ", 1)[0] if len(parts) == 2 else ""
    return " ".join(body.split())


def infrastructure_gate_ids() -> list[str]:
    text = (ROOT / "tools" / "release-gate.ps1").read_text(encoding="utf-8-sig")
    text = text.split("if($Mode -eq 'full'){\n    # The objective", 1)[0]
    ids: list[str] = []
    for a, b in re.findall(r"Run-JsonTest\s+'([^']+)'|\bid='([^']+)'", text):
        if (a or b) not in ids:
            ids.append(a or b)
    return ids


# --- static: what the scripts and the README say -----------------------------------------------------------

def test_static() -> None:
    setup = (ROOT / "Setup" / "bootstrap" / "setup.ps1").read_text(encoding="utf-8-sig")
    header = header_of(setup)
    check("setup.ps1 header: the infrastructure-gate row counts every gate check except wsl-isolation and knowledge-check",
          re.search(r"except wsl-isolation and knowledge-check", header) is not None, header[:600])
    check("setup.ps1 header: knowledge-check is its own reported row that never decides core_ready, and the release "
          "gate keeps it blocking", re.search(r"knowledge-check[^.]*never decides core_ready", header) is not None
          and re.search(r"release gate[^.]*keeps it blocking", header) is not None, header[:900])
    check("setup.ps1 header: optional_failed lists every optional capability that was requested and failed",
          "requested and failed" in header and all(i in header for i in ("codex-install", "codex-login", "optional_failed")),
          header[-900:])
    can_fail = sorted({m for m in re.findall(r"Add '([^']+)'[^\n]*'FAIL'", setup)})
    check("setup.ps1: still only git, Python, the pointers and the infrastructure gate can be FAIL rows",
          can_fail == ["command:git", "command:python", "infrastructure-gate", "repo-pointers"], can_fail)
    readme = section((ROOT / "Setup" / "README.md").read_text(encoding="utf-8"), "Clone-to-ready")
    check("Setup/README.md Clone-to-ready: the gate row excludes `knowledge-check`, which is reported and never decides core_ready",
          "except `wsl-isolation` and `knowledge-check`" in readme
          and re.search(r"`knowledge-check`[^.]*never decides `core_ready`", readme) is not None, readme[:900])
    check("Setup/README.md Clone-to-ready: optional_failed names every requested optional capability that failed",
          "requested and failed" in readme and "`codex-install`" in readme and "`codex-login`" in readme, readme[-900:])
    gate = (ROOT / "tools" / "release-gate.ps1").read_text(encoding="utf-8-sig")
    check("the release gate still runs awbp knowledge check as a check that fails the gate when it fails",
          "id='knowledge-check';passed=($code -eq 0)" in gate and "$failed=@($checks|Where-Object{-not $_.passed}).Count" in gate
          and "knowledge-check" in infrastructure_gate_ids())


# --- setup runs -----------------------------------------------------------------------------------------------

INIT_OK = "param([string]$TargetRepo,[switch]$Global)\n"
ISOLATION_PASSES = """param([string]$OutputPath,[string]$Distro)
'{"passed": true, "type": "wsl-user-mount-namespace"}' | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
"""
ISOLATION_FAILS = """param([string]$OutputPath,[string]$Distro)
'{"passed": false, "type": "wsl-user-mount-namespace", "reason": "stub: a Windows drive is reachable"}' | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
exit 1
"""
# wsl present, no usable distribution: every call fails.
WSL_NONE = "@echo off\r\necho stub: there is no installed distribution 1>&2\r\nexit /b 1\r\n"
# A usable distribution named Stub without Codex; the installer "runs" and installs nothing.
WSL_USABLE = ("@echo off\r\n"
              "if \"%~3\"==\"WSL_DISTRO_NAME\" (echo Stub& exit /b 0)\r\n"
              "if \"%~3\"==\"HOME\" (echo /home/stub& exit /b 0)\r\n"
              "if \"%~2\"==\"wslpath\" (echo /mnt/stub/repo& exit /b 0)\r\n"
              "if \"%~2\"==\"bash\" (echo stub installer ran and installed nothing& exit /b 0)\r\n"
              "exit /b 1\r\n")


def gate_stub(failed: set[str], ids: list[str]) -> str:
    checks = [{"id": i, "passed": i not in failed, "exit_code": 1 if i in failed else 0,
               "summary": "208 cards, 118 problems" if i == "knowledge-check" else "stub"} for i in ids]
    report = {"schema_version": 1, "mode": "infrastructure", "passed": not failed, "checks_passed": len(ids) - len(failed),
              "checks_failed": len(failed), "checks": checks}
    return "param([string]$Mode,[string]$OutputPath)\n@'\n" + json.dumps(report, indent=2) + f"\n'@\nexit {1 if failed else 0}\n"


def run_setup(work: Path, label: str, wsl: str, extra: tuple[str, ...] = (), gate: str | None = None,
              isolation: str = ISOLATION_PASSES) -> tuple[int, dict, str]:
    root = work / label / "repo"
    (root / "Setup" / "bootstrap").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "Evals" / "local").mkdir(parents=True)
    shutil.copyfile(ROOT / "Setup" / "bootstrap" / "setup.ps1", root / "Setup" / "bootstrap" / "setup.ps1")
    shutil.copyfile(ROOT / "setup.ps1", root / "setup.ps1")
    shutil.copyfile(ROOT / "tools" / "_python.ps1", root / "tools" / "_python.ps1")
    (root / "tools" / "init.ps1").write_text(INIT_OK, encoding="utf-8")
    (root / "tools" / "release-gate.ps1").write_text(gate or gate_stub(set(), infrastructure_gate_ids()), encoding="utf-8")
    (root / "Evals" / "test-wsl-isolation.ps1").write_text(isolation, encoding="utf-8")
    stub_bin = work / label / "bin"
    stub_bin.mkdir()
    (stub_bin / "wsl.bat").write_text(wsl, encoding="ascii")
    dirs = [str(stub_bin), str(Path(sys.executable).parent)]
    git = shutil.which("git")
    if git:
        dirs.append(str(Path(git).parent))
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    dirs += [str(Path(system_root) / "System32"), str(Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0")]
    cwd = work / label / "cwd"
    cwd.mkdir()
    argv = ["-File", str(root / "setup.ps1")] + ([] if gate else ["-SkipSelfTest"]) + list(extra)
    code, out, err = ps(argv, cwd, sandbox_env(work, f"home-{label}"), path=os.pathsep.join(dirs))
    status_file = root / "Evals" / "local" / "setup-status.json"
    status = json.loads(status_file.read_text(encoding="utf-8-sig")) if status_file.exists() else {}
    return code, status, err + out[-300:]


def rows_of(status: dict) -> dict:
    return {c.get("id"): c for c in status.get("checks", [])}


SETUP_CASES = {
    # item 2: the knowledge data check
    "k-only": dict(wsl=WSL_NONE, gate_failed={"knowledge-check"}),
    "k-and-core": dict(wsl=WSL_NONE, gate_failed={"knowledge-check", "awbp-tests"}),
    "k-pass": dict(wsl=WSL_NONE, gate_failed=set()),
    # item 3: requested optional capabilities that failed
    "install-no-wsl": dict(wsl=WSL_NONE, extra=("-InstallCodex",)),
    "login-no-wsl": dict(wsl=WSL_NONE, extra=("-LoginCodex",)),
    "install-login-no-wsl": dict(wsl=WSL_NONE, extra=("-InstallCodex", "-LoginCodex")),
    "install-nothing-installed": dict(wsl=WSL_USABLE, extra=("-InstallCodex",)),
    "login-no-codex": dict(wsl=WSL_USABLE, extra=("-LoginCodex",)),
    "distro-unusable": dict(wsl=WSL_NONE, extra=("-Distro", "NoSuchDistro")),
    "plain-no-wsl": dict(wsl=WSL_NONE),
    "plain-isolation-fails": dict(wsl=WSL_USABLE, isolation=ISOLATION_FAILS),
}


def run_case(work: Path, label: str, spec: dict) -> tuple[int, dict, str]:
    gate = gate_stub(spec["gate_failed"], infrastructure_gate_ids()) if "gate_failed" in spec else None
    return run_setup(work, label, spec["wsl"], spec.get("extra", ()), gate, spec.get("isolation", ISOLATION_PASSES))


def test_setup(work: Path) -> None:
    if not ON_WINDOWS or not PS:
        SKIP.append("setup.ps1 cases need Windows PowerShell (the sandbox stubs wsl with a .bat file): not run here")
        return
    if not shutil.which("git"):
        SKIP.append("git is not on PATH, so setup.ps1 cannot be core-ready here: the setup cases did not run")
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = {label: pool.submit(run_case, work, label, spec) for label, spec in SETUP_CASES.items()}
        results = {label: f.result() for label, f in futures.items()}

    # item 2
    code, status, err = results["k-only"]
    rows = rows_of(status)
    k, gate = rows.get("knowledge-check", {}), rows.get("infrastructure-gate", {})
    check("a gate whose only failure is knowledge-check: core_ready true, exit 0 (setup answers 'is this machine ready')",
          code == 0 and status.get("core_ready") is True, f"exit {code}: {[(i, r.get('status')) for i, r in rows.items()]} {err[-300:]}")
    check("... infrastructure-gate PASS, counting neither wsl-isolation nor knowledge-check, and saying so",
          gate.get("status") == "PASS" and "knowledge-check" in gate.get("message", "") and "not counted" in gate.get("message", ""), gate)
    check("... a knowledge-check WARN row with the gate's summary", k.get("status") == "WARN" and "118 problems" in k.get("message", ""), k)
    check("... next_action says core setup is ready and names the knowledge check and how to list its problems",
          status.get("next_action", "").startswith("Core setup is ready") and "knowledge check" in status.get("next_action", ""),
          status.get("next_action"))
    check("... the knowledge data is not an optional capability: optional_failed stays empty",
          status.get("optional_failed") == [], status.get("optional_failed"))
    code, status, err = results["k-and-core"]
    gate = rows_of(status).get("infrastructure-gate", {})
    failed_part = gate.get("message", "").split("failed:", 1)[-1].split(";", 1)[0] if "failed:" in gate.get("message", "") else ""
    check("a gate failing knowledge-check and awbp-tests: core_ready false, exit 1, the gate row naming awbp-tests only",
          code == 1 and status.get("core_ready") is False and gate.get("status") == "FAIL" and "awbp-tests" in failed_part
          and "knowledge-check" not in failed_part, f"exit {code}: {gate}")
    code, status, err = results["k-pass"]
    k = rows_of(status).get("knowledge-check", {})
    check("a passing gate: knowledge-check PASS row, core_ready true, next_action 'Environment is ready ...'",
          code == 0 and k.get("status") == "PASS" and status.get("next_action") == "Environment is ready for full-gate fixture work.",
          f"exit {code}: {k} {status.get('next_action')}")

    # item 3
    def optional_case(label: str, want: list[str], words: tuple[str, ...], row_id: str) -> None:
        code, status, err = results[label]
        row = rows_of(status).get(row_id, {})
        nxt = status.get("next_action", "")
        check(f"{label}: exit 0, core_ready true, optional_failed == {want}",
              code == 0 and status.get("core_ready") is True and status.get("optional_failed") == want,
              f"exit {code}: optional_failed={status.get('optional_failed')} {err[-300:]}")
        check(f"{label}: {row_id} is a WARN row", row.get("status") == "WARN", row)
        check(f"{label}: next_action is not 'Environment is ready', names {', '.join(want)} and says what to do ({', '.join(words)})",
              "Environment is ready" not in nxt and all(i in nxt for i in want) and all(w in nxt for w in words), nxt)
        check(f"{label}: benchmark_ready false", status.get("benchmark_ready") is False, status.get("benchmark_ready"))

    optional_case("install-no-wsl", ["codex-install"], ("wsl --install", "-InstallCodex"), "codex-install")
    optional_case("login-no-wsl", ["codex-login"], ("-InstallCodex -LoginCodex",), "codex-login")
    optional_case("install-login-no-wsl", ["codex-install", "codex-login"], ("wsl --install",), "codex-login")
    optional_case("install-nothing-installed", ["codex-install"], ("-InstallCodex",), "codex-install")
    code, status, err = results["install-nothing-installed"]
    check("install-nothing-installed: the codex-install row says the installer ran and Codex is still missing",
          "still" in rows_of(status).get("codex-install", {}).get("message", ""), rows_of(status).get("codex-install"))
    optional_case("login-no-codex", ["codex-login"], ("-InstallCodex -LoginCodex",), "codex-login")
    optional_case("distro-unusable", ["command:wsl"], ("NoSuchDistro", "wsl -l -v"), "command:wsl")
    code, status, err = results["plain-no-wsl"]
    check("no switches and no WSL (nothing optional was requested): optional_failed empty, next_action unchanged",
          code == 0 and status.get("optional_failed") == [] and status.get("next_action") == "Environment is ready for full-gate fixture work.",
          f"exit {code}: {status.get('optional_failed')} {status.get('next_action')}")
    code, status, err = results["plain-isolation-fails"]
    check("a failed isolation proof is still named: optional_failed == ['wsl-isolation'], next_action names it",
          code == 0 and status.get("optional_failed") == ["wsl-isolation"] and "wsl-isolation" in status.get("next_action", ""),
          f"exit {code}: {status.get('optional_failed')} {status.get('next_action')}")


# --- preflight -Mode benchmark: the provider snapshot ----------------------------------------------------------

DOCTOR = "param([string]$TargetRepo,[switch]$Json)\n'{\"passed\": true, \"failures\": 0, \"warnings\": 0}'\n"
OBJECTIVE = "param([string]$ObjectivePath,[switch]$AllowIncomplete,[switch]$Json)\n'{\"requirements\": 1, \"complete\": true, \"errors\": []}'\n"
BENCH_DOCTOR = ("param([string]$DistroName,[string]$OutputPath,[string]$Root)\n"
                "'{\"ready\": true, \"failures\": 0}' | Set-Content -Encoding UTF8 -LiteralPath $OutputPath\n")
MANIFEST = {"release": "stub", "core": "Core/runtime.md", "router_catalog": "Router/catalog.json", "objective": "Objectives/o.json",
            "platform_adapters": {"codex": "Codex/BOOTSTRAP.md", "claude": "Claude/BOOTSTRAP.md"}}


def iso(delta_days: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=delta_days)).isoformat()


# What setup.ps1 writes to Evals/local/provider-settings.json when WSL is usable (its exact field set).
SETUP_RECORD = {"schema_version": 1, "generated_at": iso(0), "providers": [
    {"id": "codex-wsl", "adapter": "Evals/adapters/providers/invoke-codex-wsl.ps1", "distro": "Ubuntu", "version": "",
     "authenticated": False, "isolation": "wsl-user-mount-namespace", "model": "set per experiment from current provider catalog",
     "effort": "set per experiment"}]}
GOOD = {"schema_version": 1, "generated_at": iso(0), "expires_at": iso(7), "distro": "AgenticBench",
        "providers": [{"id": "codex", "model": "m", "effort": "medium", "cli_version": "t"},
                      {"id": "claude", "model": "m", "effort": "medium", "cli_version": "t"}]}
PROVIDER_CASES = {
    "setup-record": json.dumps(SETUP_RECORD),
    "bad-expiry": json.dumps(dict(GOOD, expires_at="next week")),
    "missing": None,
    "expired": json.dumps(dict(GOOD, expires_at=iso(-1))),
    "codex-only": json.dumps(dict(GOOD, providers=GOOD["providers"][:1])),
    "not-json": "{ this is not json",
    "good": json.dumps(GOOD),
}


def run_preflight(work: Path, label: str, content: str | None) -> tuple[int, dict, str]:
    root = work / f"pf-{label}" / "repo"
    for rel in ("tools/preflight.ps1", "tools/_python.ps1"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, root / rel)
    (root / "tools" / "doctor.ps1").write_text(DOCTOR, encoding="utf-8")
    (root / "tools" / "objective-check.ps1").write_text(OBJECTIVE, encoding="utf-8")
    (root / "Setup" / "bootstrap").mkdir(parents=True)
    (root / "Setup" / "bootstrap" / "doctor-agenticbench.ps1").write_text(BENCH_DOCTOR, encoding="utf-8")
    (root / "Runtime" / "stable").mkdir(parents=True)
    (root / "Runtime" / "stable" / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    for rel in ("Core/runtime.md", "Router/catalog.json", "Objectives/o.json", "Codex/BOOTSTRAP.md", "Claude/BOOTSTRAP.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("{}", encoding="utf-8")
    (root / "Evals" / "local").mkdir(parents=True)
    if content is not None:
        (root / "Evals" / "local" / "provider-settings.json").write_text(content, encoding="utf-8")
    cwd = work / f"pf-{label}" / "cwd"
    cwd.mkdir()
    code, out, err = ps(["-File", str(root / "tools" / "preflight.ps1"), "-Mode", "benchmark", "-TargetRepo", str(root),
                         "-NoWrite", "-Json"], cwd, sandbox_env(work, f"home-pf-{label}"))
    report = last_json(out) or {}
    row = next((c for c in report.get("checks", []) if c.get("id") == "provider-record"), {})
    return code, row, err


def test_preflight(work: Path) -> None:
    if not PS:
        SKIP.append("no PowerShell here: tools/preflight.ps1 -Mode benchmark was not run")
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        futures = {label: pool.submit(run_preflight, work, label, content) for label, content in PROVIDER_CASES.items()}
        results = {label: f.result() for label, f in futures.items()}
    fix = "Setup/benchmark.ps1 -RefreshProviderCatalog"

    def failed_with(label: str, words: tuple[str, ...], what: str) -> None:
        code, row, err = results[label]
        msg = row.get("message", "")
        check(f"preflight -Mode benchmark, {what}: provider-record FAIL naming {', '.join(words)} and what to run ({fix}), "
              "no raw cast error", row.get("status") == "FAIL" and all(w in msg for w in words) and fix in msg
              and "Cannot convert" not in msg, f"{row or err[-300:]}")

    failed_with("setup-record", ("provider-settings.json", "expires_at", "setup.ps1", "codex-wsl"), "setup.ps1's Codex-in-WSL record")
    failed_with("bad-expiry", ("expires_at", "next week"), "an expires_at that is not a date")
    failed_with("missing", ("provider-settings.json", "missing"), "no snapshot file")
    failed_with("expired", ("expired",), "an expired snapshot")
    failed_with("codex-only", ("claude",), "a snapshot without claude")
    failed_with("not-json", ("provider-settings.json", "not valid JSON"), "a file that is not JSON")
    code, row, err = results["good"]
    check("preflight -Mode benchmark with a valid snapshot: provider-record PASS (unchanged)",
          row.get("status") == "PASS" and "providers=claude,codex" in row.get("message", ""), row or err[-300:])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_static()
    work = Path(tempfile.mkdtemp(prefix="eg-r2-setup-"))
    before = top_level()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(test_setup, work), pool.submit(test_preflight, work)]
            for job in jobs:
                job.result()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    appeared = sorted(top_level() - before)
    check("the run left no new top-level entry in the checkout", not appeared, appeared)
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
