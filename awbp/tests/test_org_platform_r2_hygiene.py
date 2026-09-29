#!/usr/bin/env python3
"""Round R2 (2026-09-28): the stray Microsoft/Windows/PowerShell/ModuleAnalysisCache in the checkout.

Proven chain (bisected on scratch copies of the checkout): run_all.py -> test_org_preflight_target.py ->
`powershell -File tools/preflight.ps1` with the checkout as working directory and USERPROFILE an empty
sandbox folder; the same happens when an agent starts setup.ps1, tools/preflight.ps1 or tools/release-gate.ps1
from the checkout with a sandboxed USERPROFILE. Windows PowerShell 5.1 resolves LocalApplicationData from
USERPROFILE (%USERPROFILE%\\AppData\\Local; the LOCALAPPDATA variable is not read) and gets "" when that folder
does not exist, so the module analysis cache path it fixes at start is the relative
Microsoft\\Windows\\PowerShell\\ModuleAnalysisCache, written about ten seconds after its first module auto-load
into the process working directory. The writer is that top-level process; its children already got
PSModuleAnalysisCachePath from Get-EGPowerShell.

  source   run_all.py's sandbox gives every suite a home with AppData\\Local and AppData\\Roaming, LOCALAPPDATA
           and APPDATA pointing there, and PSModuleAnalysisCachePath inside the sandbox (inherited by a suite
           that moves USERPROFILE to its own empty folder): Windows PowerShell started with it resolves
           LocalApplicationData inside the sandbox.
  self     tools/_python.ps1, dot-sourced by the entry scripts, moves a relative cache location of the running
           Windows PowerShell into the temp folder. A control script that does not load it still writes the
           cache into its working directory (so this check can see the bug); the real tools/preflight.ps1,
           started the way the chain starts it, leaves nothing there.
  guard    run_all.py and tools/release-gate.ps1 fail when a run leaves a new top-level entry in the checkout
           and name it (each run as a scratch copy with stub suites or stub checks).

Every child runs from a scratch folder; the run must leave the checkout unchanged.

    python -B awbp/tests/test_org_platform_r2_hygiene.py
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ON_WINDOWS = os.name == "nt"
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
sys.dont_write_bytecode = True

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail)[:700] if detail and not condition else ''}")


def windows_powershell() -> str | None:
    if not ON_WINDOWS:
        return None
    found = shutil.which("powershell")
    return found if found and Path(found).stem.lower() == "powershell" else None


PS = windows_powershell()
CACHE_DIR = ("Microsoft", "Windows", "PowerShell")


def top_level() -> set[str]:
    return {p.name for p in ROOT.iterdir()}


def empty_profile_env(work: Path, label: str) -> dict:
    """The environment of the proven chain: USERPROFILE an empty folder (no AppData), LOCALAPPDATA and APPDATA
    pointing at other temp folders (Windows PowerShell does not read them), no PSModuleAnalysisCachePath."""
    box = work / label
    for sub in ("home", "local", "roaming", "tmp", "anchors"):
        (box / sub).mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEANALYSISCACHEPATH"}
    env.update(HOME=str(box / "home"), USERPROFILE=str(box / "home"), LOCALAPPDATA=str(box / "local"),
               APPDATA=str(box / "roaming"), TEMP=str(box / "tmp"), TMP=str(box / "tmp"),
               AWBP_ANCHOR_DIR=str(box / "anchors"), PYTHONDONTWRITEBYTECODE="1")
    drive, rest = os.path.splitdrive(str(box / "home"))
    env.update(HOMEDRIVE=drive, HOMEPATH=rest)
    return env


def run_ps(argv: list[str], cwd: Path, env: dict, timeout: int = 300) -> tuple[int, str]:
    done = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", *argv], cwd=cwd, env=env,
                          capture_output=True, timeout=timeout, creationflags=NO_CONSOLE, stdin=subprocess.DEVNULL)
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def stray_cache(folder: Path) -> bool:
    return folder.joinpath(*CACHE_DIR).exists() or (folder / "Microsoft").exists()


# --- source: run_all.py's sandbox ---------------------------------------------------------------------------

def test_sandbox(work: Path) -> None:
    sys.path.insert(0, str(HERE))
    import run_all  # noqa: E402  (the runner of this checkout)
    box = work / "sandbox"
    box.mkdir()
    env = run_all.sandbox_env(box, base={k: v for k, v in os.environ.items() if k.upper() != "PSMODULEANALYSISCACHEPATH"})
    home = Path(env["USERPROFILE"])
    local, roaming = home / "AppData" / "Local", home / "AppData" / "Roaming"
    check("run_all sandbox: the home has AppData\\Local and AppData\\Roaming", local.is_dir() and roaming.is_dir(),
          sorted(str(p.relative_to(box)) for p in box.rglob("*")))
    check("run_all sandbox: LOCALAPPDATA and APPDATA point at the sandbox home's AppData folders",
          env.get("LOCALAPPDATA") == str(local) and env.get("APPDATA") == str(roaming),
          f"{env.get('LOCALAPPDATA')} {env.get('APPDATA')}")
    cache = env.get("PSModuleAnalysisCachePath", "")
    check("run_all sandbox: PSModuleAnalysisCachePath is an absolute path inside the sandbox (a suite that moves "
          "USERPROFILE to its own empty folder inherits it)",
          bool(cache) and Path(cache).is_absolute() and Path(cache).resolve().is_relative_to(box.resolve()), cache)
    if not PS:
        SKIP.append("no Windows PowerShell here: how it resolves LocalApplicationData in the run_all sandbox was not run")
        return
    cwd = work / "sandbox-cwd"
    cwd.mkdir()
    code, out = run_ps(["-Command", "[Environment]::GetFolderPath('LocalApplicationData')"], cwd, env)
    got = out.strip().splitlines()[-1].strip() if out.strip() else ""
    check("Windows PowerShell started with the run_all sandbox resolves LocalApplicationData inside it (not \"\")",
          code == 0 and got and Path(got).resolve() == local.resolve(), f"exit {code}: {got!r}")


# --- self: the running Windows PowerShell -------------------------------------------------------------------

CONTROL = """# Loads a module the way every entry script does, then lives long enough for the cache to be saved.
try { Some-CommandThatDoesNotExist-R2 } catch { }
Start-Sleep -Seconds 14
"""
WITH_RESOLVER = """param([string]$Resolver)
. $Resolver
try { Some-CommandThatDoesNotExist-R2 } catch { }
Start-Sleep -Seconds 14
"""
# The proven chain's script, run in-process so this top-level process stays alive after it (the save is timed).
PREFLIGHT_WRAPPER = """param([string]$Preflight, [string]$Target)
& $Preflight -Mode core -TargetRepo $Target -NoWrite -Json | Out-Null
"preflight exit $LASTEXITCODE"
Start-Sleep -Seconds 14
"""


def test_self(work: Path) -> None:
    if not PS:
        SKIP.append("no Windows PowerShell here: the module analysis cache it writes into its working directory was not reproduced")
        return
    scripts = work / "scripts"
    scripts.mkdir()
    (scripts / "control.ps1").write_text(CONTROL, encoding="utf-8")
    (scripts / "with-resolver.ps1").write_text(WITH_RESOLVER, encoding="utf-8")
    (scripts / "preflight-wrapper.ps1").write_text(PREFLIGHT_WRAPPER, encoding="utf-8")
    target = work / "preflight-target"
    target.mkdir()
    cases = {
        "control": ["-File", str(scripts / "control.ps1")],
        "resolver": ["-File", str(scripts / "with-resolver.ps1"), "-Resolver", str(ROOT / "tools" / "_python.ps1")],
        "preflight": ["-File", str(scripts / "preflight-wrapper.ps1"), "-Preflight", str(ROOT / "tools" / "preflight.ps1"),
                      "-Target", str(target)],
    }
    cwds = {name: work / f"cwd-{name}" for name in cases}
    for folder in cwds.values():
        folder.mkdir()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {name: pool.submit(run_ps, argv, cwds[name], empty_profile_env(work, f"env-{name}"), 600)
                   for name, argv in cases.items()}
        results = {name: f.result() for name, f in futures.items()}
    if not stray_cache(cwds["control"]):
        SKIP.append("this Windows PowerShell did not write its module analysis cache into the working directory "
                    "with an empty USERPROFILE (control): the self-protection was not exercised")
        return
    check("control: with an empty USERPROFILE, a Windows PowerShell that does not load tools/_python.ps1 writes "
          "Microsoft\\Windows\\PowerShell\\ModuleAnalysisCache into its working directory (the bug, reproduced)",
          cwds["control"].joinpath(*CACHE_DIR, "ModuleAnalysisCache").is_file(), results["control"])
    check("the same process after dot-sourcing tools/_python.ps1 writes nothing into its working directory",
          results["resolver"][0] == 0 and not any(cwds["resolver"].iterdir()),
          f"exit {results['resolver'][0]}: {sorted(p.name for p in cwds['resolver'].iterdir())} {results['resolver'][1][-300:]}")
    check("the proven chain: tools/preflight.ps1 started with an empty USERPROFILE leaves nothing in its working "
          "directory (the top-level process included)",
          "preflight exit" in results["preflight"][1] and not any(cwds["preflight"].iterdir()),
          f"{sorted(p.name for p in cwds['preflight'].iterdir())} {results['preflight'][1][-300:]}")


# --- guard: run_all.py --------------------------------------------------------------------------------------

CLEAN_SUITE = "print('1 passed, 0 failed')\n"
DIRTY_SUITE = ("import os\nos.makedirs(os.path.join(os.getcwd(), 'STRAY-r2-suite'), exist_ok=True)\n"
               "print('1 passed, 0 failed')\n")


def fake_runner(work: Path, label: str, suites: dict[str, str]) -> Path:
    """A scratch checkout holding a copy of this run_all.py and the given suites; returns its root."""
    root = work / label
    tests = root / "awbp" / "tests"
    tests.mkdir(parents=True)
    shutil.copyfile(HERE / "run_all.py", tests / "run_all.py")
    for name, body in suites.items():
        (tests / name).write_text(body, encoding="utf-8")
    return root


def run_runner(root: Path, work: Path, label: str) -> tuple[int, str, dict]:
    report = work / f"{label}.json"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-B", str(root / "awbp" / "tests" / "run_all.py"), "--no-knowledge",
                           "--no-tracked", "--jobs", "2", "--timeout", "120", "--json", str(report)],
                          cwd=work, env=env, capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
    data = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace"), data


def test_runner_guard(work: Path) -> None:
    root = fake_runner(work, "runner-dirty", {"test_clean.py": CLEAN_SUITE, "test_dirty.py": DIRTY_SUITE})
    code, out, data = run_runner(root, work, "runner-dirty")
    bad = [r for r in data.get("rows", []) if r.get("status") not in ("PASS", "SKIP")]
    check("run_all: a run that leaves a new top-level entry in the checkout exits 1",
          code == 1 and data.get("ok") is False, f"exit {code} ok={data.get('ok')} {out[-400:]}")
    check("... with a failing row that names the entry, in the JSON and in the printed table",
          any("STRAY-r2-suite" in (r.get("reason") or "") for r in bad) and "STRAY-r2-suite" in out,
          f"{bad} {out[-400:]}")
    check("... while every suite itself passed", all(r.get("status") == "PASS" for r in data.get("rows", [])
                                                      if r.get("name", "").startswith("test_")), data.get("rows"))
    root = fake_runner(work, "runner-clean", {"test_clean.py": CLEAN_SUITE})
    code, out, data = run_runner(root, work, "runner-clean")
    check("run_all: a clean run still exits 0 with exactly the suite rows (no extra row)",
          code == 0 and [r.get("name") for r in data.get("rows", [])] == ["test_clean.py"], f"exit {code} {data.get('rows')}")


# --- guard: tools/release-gate.ps1 --------------------------------------------------------------------------

GATE_EVALS = ["Evals/run-evals.ps1", "Evals/run-model-routing.ps1", "Evals/test-runtime-controls.ps1",
              "Evals/validate-outcome-harness.ps1", "Evals/test-run-lifecycle.ps1", "Evals/test-real-world-battery.ps1",
              "Evals/test-benchmark-safety.ps1", "Evals/test-security-hooks.ps1", "Evals/test-windows-platform.ps1",
              "Evals/test-wsl-isolation.ps1", "Evals/tools/check-secret-hygiene.ps1",
              "Evals/tools/check-platform-portability.ps1"]
EVAL_STUB = "param([string]$OutputPath)\n'{\"passed\": 1, \"failed\": 0, \"cases\": 1}'\n"
EVAL_STUB_DIRTY = ("param([string]$OutputPath)\n"
                   "New-Item -ItemType Directory -Force -Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'STRAY-r2-gate') | Out-Null\n"
                   "'{\"passed\": 1, \"failed\": 0, \"cases\": 1}'\n")
DOCTOR_STUB = "param([string]$TargetRepo,[switch]$Json)\n'{\"passed\": true, \"failures\": 0, \"warnings\": 0}'\n"
RUN_ALL_STUB = ("import json, sys\nargs = sys.argv[1:]\npath = args[args.index('--json') + 1]\n"
                "open(path, 'w', encoding='utf-8').write(json.dumps({'ok': True, 'rows': [{'name': 'stub', 'status': 'PASS'}]}))\n")
AWBP_STUB = "print('1 cards, 0 problems')\n"


def fake_gate(work: Path, label: str, dirty: bool) -> Path:
    root = work / label
    for rel in ("tools/release-gate.ps1", "tools/_python.ps1"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, root / rel)
    for rel in GATE_EVALS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(EVAL_STUB_DIRTY if dirty and rel == "Evals/run-evals.ps1" else EVAL_STUB, encoding="utf-8")
    (root / "tools" / "doctor.ps1").write_text(DOCTOR_STUB, encoding="utf-8")
    (root / "awbp" / "tests").mkdir(parents=True)
    (root / "awbp" / "tests" / "run_all.py").write_text(RUN_ALL_STUB, encoding="utf-8")
    (root / "awbp" / "awbp.py").write_text(AWBP_STUB, encoding="utf-8")
    return root


def run_gate(work: Path, label: str, dirty: bool) -> tuple[int, dict, str]:
    root = fake_gate(work, label, dirty)
    cwd = work / f"cwd-{label}"
    cwd.mkdir()
    env = empty_profile_env(work, f"env-{label}")
    home = Path(env["USERPROFILE"])
    for sub in ("AppData/Local", "AppData/Roaming"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    env.update(LOCALAPPDATA=str(home / "AppData" / "Local"), APPDATA=str(home / "AppData" / "Roaming"))
    report = work / f"{label}-report.json"
    code, out = run_ps(["-File", str(root / "tools" / "release-gate.ps1"), "-Mode", "infrastructure", "-OutputPath", str(report)],
                       cwd, env, timeout=600)
    data = json.loads(report.read_text(encoding="utf-8-sig")) if report.exists() else {}
    return code, data, out


def test_gate_guard(work: Path) -> None:
    if not PS:
        SKIP.append("no Windows PowerShell here: the release gate's checkout guard was not run")
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        dirty_f = pool.submit(run_gate, work, "gate-dirty", True)
        clean_f = pool.submit(run_gate, work, "gate-clean", False)
        (code, data, out), (ccode, cdata, cout) = dirty_f.result(), clean_f.result()
    rows = {c.get("id"): c for c in data.get("checks", [])}
    others_ok = all(c.get("passed") for i, c in rows.items() if i != "checkout-unchanged")
    guard = rows.get("checkout-unchanged", {})
    check("release gate (stubbed checks): every other check passes in the scratch copy", bool(rows) and others_ok,
          {i: c.get("summary") for i, c in rows.items() if not c.get("passed")} or out[-400:])
    check("release gate: a run that leaves a new top-level entry in the checkout fails (exit 1) on a checkout-unchanged "
          "check that names it", code == 1 and guard.get("passed") is False and "STRAY-r2-gate" in str(guard.get("summary")),
          f"exit {code}: {guard or out[-400:]}")
    crows = {c.get("id"): c for c in cdata.get("checks", [])}
    check("release gate: a clean run passes, the checkout-unchanged check included",
          ccode == 0 and crows.get("checkout-unchanged", {}).get("passed") is True, f"exit {ccode}: {crows.get('checkout-unchanged')} {cout[-300:]}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    work = Path(tempfile.mkdtemp(prefix="eg-r2-hyg-"))
    before = top_level()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [pool.submit(test_self, work), pool.submit(test_gate_guard, work), pool.submit(test_runner_guard, work)]
            test_sandbox(work)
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
