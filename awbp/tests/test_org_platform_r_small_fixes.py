#!/usr/bin/env python3
"""Round R small fixes (2026-09-28): four defects the independent card re-auditors reproduced.

  setup   Setup/bootstrap/setup.ps1: core_ready no longer depends on the WSL isolation proof. The infrastructure
          release gate still runs that proof (and the gate itself, promotion's -Mode promotion included, still fails
          on it), but setup counts every gate check except wsl-isolation, which it reports in its own optional
          row. The rows that can be FAIL are exactly the four the setup.ps1 header and Setup/README.md name, and
          the pointer row is FAIL when tools/init.ps1 fails.
  init    tools/init.ps1: an existing empty (0-byte) AGENTS.md or CLAUDE.md is empty text, not a crash, with and
          without -WhatIf; CLAUDE.md is left alone only when one of its lines is @AGENTS.md alone, and the
          script's help says so.
  route   tools/route.ps1 -Adaptive -ForceMode accepts any case (its ValidateSet ignores case) and passes the
          mode on in lower case (prepare_or_route.py's choices are lower case).
  oracle  Setup/oracle-guide.md says what PowerShell does with a bare {python} (-encodedCommand in its place,
          or a refusal when the line also holds an argument PowerShell takes for -Command), checked against a
          real Windows PowerShell run, and every command in the guide quotes it.

Every PowerShell child runs from a scratch folder with HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP and
AWBP_ANCHOR_DIR inside it, and the run must leave the checkout unchanged. Without PowerShell (or off Windows for
the setup cases, whose sandbox stubs wsl with a .bat file) the affected parts print SKIP lines.

    python -B awbp/tests/test_org_platform_r_small_fixes.py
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
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail)[:600] if detail and not condition else ''}")


def find_powershell() -> str | None:
    for name in (("powershell", "pwsh") if ON_WINDOWS else ("pwsh",)):
        found = shutil.which(name)
        if found:
            return found
    return None


PS = find_powershell()
IS_WINDOWS_POWERSHELL = bool(PS) and Path(PS).stem.lower() == "powershell"


def sandbox_env(work: Path, label: str) -> dict:
    """Home, app data, temp and anchors for one child, all inside the scratch folder."""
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
    env = dict(os.environ)
    env.update(env_extra)
    if path is not None:
        env["PATH"] = path
    done = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", *argv], cwd=cwd, env=env, capture_output=True,
                          timeout=timeout, creationflags=NO_CONSOLE, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")


def last_json(text: str):
    start = text.find("{")
    try:
        return json.loads(text[start:]) if start >= 0 else None
    except json.JSONDecodeError:
        return None


def checkout_footprint() -> set[str]:
    """What a run could write into the checkout: its top-level entries and the files under the folders a pack,
    a setup record or a PowerShell cache would land in (size and time, so a rewrite shows too)."""
    out = {f"top:{p.name}" for p in ROOT.iterdir()}
    for rel in ("Microsoft", ".agentic", "Runtime/session", "Evals/local"):
        folder = ROOT / rel
        if folder.is_dir():
            out |= {f"{p.relative_to(ROOT).as_posix()}|{p.stat().st_size}|{p.stat().st_mtime_ns}" for p in folder.rglob("*") if p.is_file()}
    return out


def section(markdown: str, heading: str) -> str:
    """The body of one '## heading' section, whitespace folded to single spaces."""
    parts = markdown.split(f"\n## {heading}\n", 1)
    body = parts[1].split("\n## ", 1)[0] if len(parts) == 2 else ""
    return " ".join(body.split())


# --- setup: what decides core_ready -----------------------------------------------------------------------

CORE_ROWS = ["command:git", "command:python", "infrastructure-gate", "repo-pointers"]


def infrastructure_gate_ids() -> list[str]:
    """The check ids the real release gate reports in -Mode infrastructure, in its own order."""
    text = (ROOT / "tools" / "release-gate.ps1").read_text(encoding="utf-8-sig")
    text = text.split("if($Mode -eq 'full'){\n    # The objective", 1)[0]
    ids: list[str] = []
    for a, b in re.findall(r"Run-JsonTest\s+'([^']+)'|\bid='([^']+)'", text):
        if (a or b) not in ids:
            ids.append(a or b)
    return ids


def test_setup_static() -> None:
    ids = infrastructure_gate_ids()
    gate = (ROOT / "tools" / "release-gate.ps1").read_text(encoding="utf-8-sig")
    check("the release gate itself still runs the wsl-isolation proof (the promotion gate keeps it)",
          "wsl-isolation" in ids and "Run-JsonTest 'wsl-isolation' 'Evals/test-wsl-isolation.ps1'" in gate, ids)
    check("... and still fails on any check it runs (its verdict leaves no check out)",
          "$failed=@($checks|Where-Object{-not $_.passed}).Count" in gate)
    text = (ROOT / "Setup" / "bootstrap" / "setup.ps1").read_text(encoding="utf-8-sig")
    can_fail = sorted({m for m in re.findall(r"Add '([^']+)'[^\n]*'FAIL'", text)})
    check("setup.ps1: exactly git, Python, the pointers and the infrastructure gate can be FAIL rows", can_fail == CORE_ROWS, can_fail)
    check("setup.ps1: no WSL, Codex or isolation row can be FAIL", not [r for r in can_fail if re.search(r"wsl|codex|isolation", r)], can_fail)
    header = " ".join(" ".join(line.lstrip("# ") for line in text.split("$ErrorActionPreference", 1)[0].splitlines()
                               if line.lstrip().startswith("#")).split())
    missing = [r for r in CORE_ROWS + ["core_ready", "wsl-isolation", "-Mode promotion"] if r not in header]
    check("setup.ps1 header names every row that decides core_ready, and says the gate's wsl-isolation check is not one",
          not missing and re.search(r"except wsl-isolation", header) is not None, f"missing {missing}: {header[:400]}")
    readme = section((ROOT / "Setup" / "README.md").read_text(encoding="utf-8"), "Clone-to-ready")
    missing = [r for r in CORE_ROWS + ["core_ready", "wsl-isolation", "-Mode promotion", "optional_failed"] if r not in readme]
    check("Setup/README.md Clone-to-ready names every row that decides core_ready and the wsl-isolation exception",
          not missing and "except `wsl-isolation`" in readme, f"missing {missing}")
    check("Setup/README.md keeps the sentence cards quote (optional WSL, Codex and login)",
          "WSL, Codex in WSL and its login are optional: setup reports them as PASS, WARN or INFO and never lets them decide whether "
          "the core setup (git, PowerShell, Python 3.11 or newer, pointers, the infrastructure gate) is ready." in readme)


ISOLATION_FAILS = """param([string]$OutputPath,[string]$Distro)
'{"passed": false, "type": "wsl-user-mount-namespace", "reason": "stub: a Windows drive is reachable"}' | Set-Content -Encoding UTF8 -LiteralPath $OutputPath
exit 1
"""
INIT_OK = "param([string]$TargetRepo,[switch]$Global)\n"
INIT_LOGS = ("param([string]$TargetRepo,[switch]$Global)\n"
             "Set-Content -LiteralPath (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'init-args.txt') "
             "-Value ('global=' + [bool]$Global + ';target=' + $TargetRepo + ';extra=' + ($args -join ','))\n")
INIT_FAILS = "param([string]$TargetRepo,[switch]$Global)\n[Console]::Error.WriteLine('stub: init could not write AGENTS.md')\nexit 1\n"
# A usable distribution named Stub, no Codex. No real WSL call happens.
WSL_STUB = ("@echo off\r\n"
            "if \"%~3\"==\"WSL_DISTRO_NAME\" (echo Stub& exit /b 0)\r\n"
            "if \"%~3\"==\"HOME\" (echo /home/stub& exit /b 0)\r\n"
            "exit /b 1\r\n")


def gate_stub(failed: set[str], ids: list[str], valid: bool = True) -> str:
    """A stand-in tools/release-gate.ps1 that prints a report shaped like the real one."""
    if not valid:
        return "param([string]$Mode,[string]$OutputPath)\n'the gate stopped before writing its report'\nexit 1\n"
    checks = [{"id": i, "passed": i not in failed, "exit_code": 1 if i in failed else 0, "summary": "stub"} for i in ids]
    report = {"schema_version": 1, "mode": "infrastructure", "passed": not failed, "checks_passed": len(ids) - len(failed),
              "checks_failed": len(failed), "checks": checks}
    return "param([string]$Mode,[string]$OutputPath)\n@'\n" + json.dumps(report, indent=2) + f"\n'@\nexit {1 if failed else 0}\n"


def run_setup(work: Path, label: str, gate: str, init: str = INIT_OK, skip_self_test: bool = False,
              entry: str = "Setup/bootstrap/setup.ps1", extra: tuple[str, ...] = ()) -> tuple[int, dict, str]:
    root = work / label / "repo"
    (root / "Setup" / "bootstrap").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "Evals" / "local").mkdir(parents=True)
    shutil.copyfile(ROOT / "Setup" / "bootstrap" / "setup.ps1", root / "Setup" / "bootstrap" / "setup.ps1")
    shutil.copyfile(ROOT / "setup.ps1", root / "setup.ps1")
    shutil.copyfile(ROOT / "tools" / "_python.ps1", root / "tools" / "_python.ps1")
    (root / "tools" / "init.ps1").write_text(init, encoding="utf-8")
    (root / "tools" / "release-gate.ps1").write_text(gate, encoding="utf-8")
    (root / "Evals" / "test-wsl-isolation.ps1").write_text(ISOLATION_FAILS, encoding="utf-8")
    stub_bin = work / label / "bin"
    stub_bin.mkdir()
    (stub_bin / "wsl.bat").write_text(WSL_STUB, encoding="ascii")
    dirs = [str(stub_bin), str(Path(sys.executable).parent)]
    git = shutil.which("git")
    if git:
        dirs.append(str(Path(git).parent))
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    dirs += [str(Path(system_root) / "System32"), str(Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0")]
    code, _out, err = ps(["-File", str(root / entry)] + (["-SkipSelfTest"] if skip_self_test else []) + list(extra), work,
                         sandbox_env(work, f"home-{label}"), path=os.pathsep.join(dirs))
    status_file = root / "Evals" / "local" / "setup-status.json"
    status = json.loads(status_file.read_text(encoding="utf-8-sig")) if status_file.exists() else {}
    return code, status, err


def rows_of(status: dict) -> dict:
    return {c.get("id"): c for c in status.get("checks", [])}


def test_setup(work: Path) -> None:
    if not shutil.which("git"):
        SKIP.append("git is not on PATH, so setup.ps1 cannot be core-ready here: the setup cases did not run")
        return
    ids = infrastructure_gate_ids()
    # wsl-isolation and knowledge-check are reported WARN rows that never decide core_ready
    # (R2, owner intent: setup answers "is this machine ready", not "is the knowledge data perfect").
    core = [i for i in ids if i not in ("wsl-isolation", "knowledge-check")]
    for entry, label in (("Setup/bootstrap/setup.ps1", "gate-iso"), ("setup.ps1", "gate-iso-root")):
        code, status, err = run_setup(work, label, gate_stub({"wsl-isolation"}, ids), entry=entry)
        rows = rows_of(status)
        check(f"{entry}: a usable WSL whose isolation proof fails (in setup and in the gate) leaves core_ready true, exit 0",
              code == 0 and status.get("core_ready") is True,
              f"exit {code}, core_ready {status.get('core_ready')}: {[(k, v.get('status')) for k, v in rows.items()]} {err[-300:]}")
    gate_row, iso = rows.get("infrastructure-gate", {}), rows.get("wsl-isolation", {})
    message = gate_row.get("message", "")
    check("infrastructure-gate PASS counting the core checks, naming wsl-isolation as not counted and its failure",
          gate_row.get("status") == "PASS" and f"{len(core)}/{len(core)}" in message and "wsl-isolation" in message
          and "fail" in message.lower(), gate_row)
    check("the failed proof is still reported: wsl-isolation WARN, optional_failed, next_action, benchmark_ready false",
          iso.get("status") == "WARN" and status.get("optional_failed") == ["wsl-isolation"]
          and "wsl-isolation" in status.get("next_action", "") and status.get("benchmark_ready") is False,
          f"{iso} optional_failed={status.get('optional_failed')} benchmark_ready={status.get('benchmark_ready')}")

    code, status, err = run_setup(work, "gate-core", gate_stub({"wsl-isolation", "awbp-tests"}, ids))
    row = rows_of(status).get("infrastructure-gate", {})
    check("a gate with a failing core check (awbp-tests) still gives core_ready false and exit 1, the row naming it",
          code == 1 and status.get("core_ready") is False and row.get("status") == "FAIL" and "awbp-tests" in row.get("message", ""),
          f"exit {code}: {row} {err[-300:]}")

    code, status, err = run_setup(work, "gate-broken", gate_stub(set(), ids, valid=False))
    row = rows_of(status).get("infrastructure-gate", {})
    check("a gate that prints no report: setup still writes its record, infrastructure-gate FAIL, core_ready false, exit 1",
          code == 1 and status.get("core_ready") is False and row.get("status") == "FAIL", f"exit {code}: {row} {err[-300:]}")

    code, status, err = run_setup(work, "init-fails", gate_stub(set(), ids), init=INIT_FAILS, skip_self_test=True)
    row = rows_of(status).get("repo-pointers", {})
    check("tools/init.ps1 failing is a repo-pointers FAIL with init's message, core_ready false, exit 1",
          code == 1 and status.get("core_ready") is False and row.get("status") == "FAIL"
          and "could not write AGENTS.md" in row.get("message", ""), f"exit {code}: {row} {err[-300:]}")

    # Now that setup reads init's exit code, init must still get its arguments whole (a one-item argument list
    # splatted as a string reaches a native command one character at a time).
    for label, extra, expected in (("init-args-global", ("-GlobalPointers",), "global=True;target=;extra="),
                                   ("init-args-repo", (), "global=False;target={root};extra=")):
        code, status, err = run_setup(work, label, gate_stub(set(), ids), init=INIT_LOGS, skip_self_test=True, extra=extra)
        root = work / label / "repo"
        logged = (work / label / "init-args.txt").read_text(encoding="utf-8-sig").strip() if (work / label / "init-args.txt").exists() else ""
        check(f"setup.ps1 {' '.join(extra) or '(default)'}: tools/init.ps1 gets exactly its arguments and repo-pointers is PASS",
              code == 0 and logged == expected.format(root=root) and rows_of(status).get("repo-pointers", {}).get("status") == "PASS",
              f"exit {code}: logged {logged!r}; {rows_of(status).get('repo-pointers')} {err[-200:]}")


# --- init: empty files and the @AGENTS.md rule --------------------------------------------------------------

def test_init(work: Path) -> None:
    init = ROOT / "tools" / "init.ps1"
    env = sandbox_env(work, "home-init")
    target = work / "empty target"
    target.mkdir()
    for name in ("AGENTS.md", "CLAUDE.md"):
        (target / name).write_bytes(b"")
    code, out, err = ps(["-File", str(init), "-TargetRepo", str(target), "-WhatIf"], work, env)
    check("init.ps1 -WhatIf with 0-byte AGENTS.md and CLAUDE.md: exit 0, no null-valued error",
          code == 0 and "null-valued" not in out + err, f"exit {code}: {err[-400:]}")
    check("... names both files and writes neither",
          "AGENTS.md" in out and "CLAUDE.md" in out and all((target / n).read_bytes() == b"" for n in ("AGENTS.md", "CLAUDE.md")),
          out[-400:])
    code, out, err = ps(["-File", str(init), "-TargetRepo", str(target)], work, env)
    agents, claude = (target / "AGENTS.md").read_bytes(), (target / "CLAUDE.md").read_bytes()
    check("init.ps1 on 0-byte AGENTS.md and CLAUDE.md: exit 0, each gets exactly the managed block",
          code == 0 and agents.startswith(b"<!-- AGENTIC-WORK:BEGIN -->") and claude.startswith(b"<!-- AGENTIC-WORK:BEGIN -->")
          and agents.count(b"AGENTIC-WORK:BEGIN") == 1 and claude.count(b"AGENTIC-WORK:BEGIN") == 1, f"exit {code}: {err[-400:]}")

    cases = (("alone on its line", b"# claude\r\n@AGENTS.md\r\n", True),
             ("alone with spaces around it", b"# claude\n  @AGENTS.md  \n", True),
             ("inside a sentence", b"Read @AGENTS.md first.\n", False),
             ("as part of another name", b"@AGENTS.md.bak\n", False))
    for label, body, left_alone in cases:
        repo = work / f"claude {label}"
        repo.mkdir()
        (repo / "AGENTS.md").write_bytes(b"# agents\n")
        (repo / "CLAUDE.md").write_bytes(body)
        code, _out, err = ps(["-File", str(init), "-TargetRepo", str(repo)], work, env)
        after = (repo / "CLAUDE.md").read_bytes()
        ok = after == body if left_alone else after.count(b"AGENTIC-WORK:BEGIN") == 1 and after.startswith(body.rstrip())
        check(f"CLAUDE.md with @AGENTS.md {label}: {'left alone byte for byte' if left_alone else 'gets its own block'}",
              code == 0 and ok and (repo / "AGENTS.md").read_bytes().count(b"AGENTIC-WORK:BEGIN") == 1, f"exit {code}: {after[:200]!r} {err[-200:]}")

    quoted = str(init).replace("'", "''")
    code, out, err = ps(["-Command", f"Get-Help -Full -Name '{quoted}' | Out-String -Width 400"], work, env)
    text = " ".join(out.split())
    check("init.ps1 help (Get-Help) states the @AGENTS.md rule and the empty-file behaviour",
          code == 0 and re.search(r"exactly @AGENTS\.md", text) is not None and re.search(r"empty \(0-byte\)", text) is not None
          and "-WhatIf" in text, text[:500])


# --- route: -ForceMode in any case -------------------------------------------------------------------------

def test_route(work: Path) -> None:
    env = sandbox_env(work, "home-route")
    target = work / "route target"
    target.mkdir()
    base = ["-File", str(ROOT / "tools" / "route.ps1"), "-Adaptive", "-Task", "Rename the helper variable in utils",
            "-Repo", str(target), "-NoWrite"]
    runs = {}
    for mode in ("lite", "Lite", "LITE", "Critical", "standard"):
        code, out, err = ps(base + ["-ForceMode", mode], work, env)
        runs[mode] = (code, last_json(out) or {}, err)
    code, data, err = runs["lite"]
    check("route.ps1 -Adaptive -ForceMode lite: exit 0, mode lite", code == 0 and data.get("mode") == "lite", err[-300:])
    for mode in ("Lite", "LITE", "Critical"):
        code, data, err = runs[mode]
        check(f"route.ps1 -Adaptive -ForceMode {mode}: exit 0 and mode {mode.lower()} (argparse no longer refuses it)",
              code == 0 and data.get("mode") == mode.lower(), f"exit {code}: {err[-300:]}")
    check("-ForceMode Lite and -ForceMode lite give the same routing decision", runs["Lite"][1] == runs["lite"][1] and runs["lite"][1])
    check("-ForceMode standard is unchanged (mode standard)", runs["standard"][0] == 0 and runs["standard"][1].get("mode") == "standard")
    code, out, err = ps(base + ["-ForceMode", "fast"], work, env)
    check("an unknown mode is still refused by the parameter check", code != 0 and "ForceMode" in err, f"exit {code}: {err[-300:]}")
    code, out, err = ps(["-File", str(ROOT / "tools" / "route.ps1"), "-Task", "Rename the helper variable in utils", "-Repo", str(target),
                         "-NoWrite", "-ForceMode", "Lite"], work, env)
    check("the classic path still refuses -ForceMode (any case)", code != 0 and "only valid with -Adaptive" in out + err, f"exit {code}: {err[-300:]}")
    check("route.ps1 -NoWrite wrote nothing into the target", not any(target.iterdir()), list(target.iterdir()))


# --- oracle guide: what a bare {python} does ----------------------------------------------------------------

GUIDE_LINE = "a portable interpreter reference, written `\"{python}\"` with double quotes:"


def test_oracle_guide_static() -> None:
    guide = (ROOT / "Setup" / "oracle-guide.md").read_text(encoding="utf-8")
    capture = section(guide, "The one thing you write: a capture")
    check("oracle-guide keeps the line cards quote", GUIDE_LINE in guide)
    check("oracle-guide no longer says a bare {python} always makes PowerShell refuse the command",
          "as a script block and refuses the command" not in capture)
    check("oracle-guide says what PowerShell passes in its place (-encodedCommand) and when it refuses (-Command)",
          all(s in capture for s in ("-encodedCommand", "-Command", "ParameterBindingException")), capture[:600])
    commands = re.findall(r"```.*?```", guide, re.S) + [m for m in re.findall(r"`([^`\n]+)`", guide) if "--capture" in m]
    bare = [c for c in commands if re.search(r'(?<!")\{python\}', c)]
    check("every command in the guide writes {python} double-quoted", not bare, bare)


BARE_PYTHON_PS1 = r"""param([string]$Python, [string]$Echo)
$ErrorActionPreference = 'Continue'
function Run([scriptblock]$Line) {
    try { $o = & $Line 2>&1 | Out-String; return "EXIT $LASTEXITCODE $($o.Trim())" }
    catch { return "REFUSED $($_.Exception.GetType().Name): $($_.Exception.Message)" }
}
'bare=' + (Run { & $Python -B $Echo derive --repo r --output pins.json --capture {python} cap.py })
'quoted=' + (Run { & $Python -B $Echo derive --repo r --output pins.json --capture "{python}" cap.py })
'dash_c=' + (Run { & $Python -B $Echo guards --output g.json --capture {python} -c "print(1)" })
"""


def test_oracle_guide_behaviour(work: Path) -> None:
    if not IS_WINDOWS_POWERSHELL:
        SKIP.append("no Windows PowerShell here: what a bare {python} does was not reproduced (the guide states Windows PowerShell 5.1)")
        return
    env = sandbox_env(work, "home-oracle")
    echo = work / "echo_args.py"
    echo.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    script = work / "bare-python.ps1"
    script.write_text(BARE_PYTHON_PS1, encoding="utf-8-sig")
    code, out, err = ps(["-File", str(script), sys.executable, str(echo)], work, env)
    got = dict(line.split("=", 1) for line in out.splitlines() if re.match(r"^(bare|quoted|dash_c)=", line))
    bare = got.get("bare", "")
    check("Windows PowerShell: a bare {python} reaches the program as -encodedCommand <base64>, never as {python}",
          bare.startswith("EXIT 0") and '"-encodedCommand"' in bare and "{python}" not in bare, got)
    check("Windows PowerShell: \"{python}\" reaches the program as the text {python}",
          '"--capture", "{python}", "cap.py"' in got.get("quoted", ""), got)
    check("Windows PowerShell: a bare {python} on a line that also holds -c is refused (ParameterBindingException)",
          got.get("dash_c", "").startswith("REFUSED ParameterBindingException"), got)

    tree = work / "capture tree"
    tree.mkdir()
    capture = tree / "cap.py"
    capture.write_text("import json\nprint(json.dumps({'a': ['1']}))\n", encoding="utf-8")
    runner = work / "guards.ps1"
    runner.write_text(
        "param([string]$Python, [string]$Cli, [string]$Tree, [string]$Capture, [string]$Out)\n"
        "$ErrorActionPreference = 'Continue'\n"
        "$null = & $Python -B $Cli guards --tree $Tree --output \"$Out-bare.json\" --capture {python} $Capture 2>&1\n"
        "'bare=' + $LASTEXITCODE\n"
        "$null = & $Python -B $Cli guards --tree $Tree --output \"$Out-quoted.json\" --capture \"{python}\" $Capture 2>&1\n"
        "'quoted=' + $LASTEXITCODE\n", encoding="utf-8-sig")
    out_base = work / "guards"
    code, out, err = ps(["-File", str(runner), sys.executable, str(ROOT / "awbp" / "oracle_cli.py"), str(tree), str(capture), str(out_base)],
                        work, env)
    got = dict(line.split("=", 1) for line in out.splitlines() if re.match(r"^(bare|quoted)=", line))
    check("oracle_cli guards with a bare {python}: the capture cannot start (non-zero exit, no pins written)",
          got.get("bare") not in (None, "0") and not Path(f"{out_base}-bare.json").exists(), got)
    check("oracle_cli guards with \"{python}\": exit 0 and pins written", got.get("quoted") == "0" and Path(f"{out_base}-quoted.json").exists(), got)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_setup_static()
    test_oracle_guide_static()
    if not PS:
        SKIP.append("neither powershell nor pwsh is installed: the setup, init, route and quoting runs did not happen")
    else:
        work = Path(tempfile.mkdtemp(prefix="eg-r-small-"))
        before = checkout_footprint()
        try:
            if ON_WINDOWS:
                test_setup(work)
            else:
                SKIP.append("setup.ps1 cases are Windows-only (the sandbox stubs wsl with a .bat file)")
            test_init(work)
            test_route(work)
            test_oracle_guide_behaviour(work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        appeared = sorted(checkout_footprint() - before)
        check("the run left the checkout unchanged", not appeared, appeared)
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
