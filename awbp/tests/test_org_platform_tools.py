#!/usr/bin/env python3
"""The PowerShell tools work off the owner's machine: no hard-coded host, interpreter, distro, path or date.

Org-readiness round 2026-09-28, owner O5, items 2, 3, 5, 6, 7 and 9 (item 1 is test_org_platform_hooks.py,
item 4 test_org_platform_eol.py). What each part checks:

  static    no script launches the literal `powershell` (absent on macOS/Linux/WSL) or looks Python up
            itself; no hard-coded WSL distro; the release gate runs the Python suites and knowledge check
  python    tools/_python.ps1 Get-EGPython skips a broken alias and a too-old Python, says what it tried
  handoff   an old workstreams/current.json warns (preflight) instead of failing; other repos never see it
  doctor    global pointers are checked only for installed agents; broken knowledge data and mere drift
            are told apart with the remedy for each
  init      pointer blocks use forward slashes and keep the file's own line endings
  paths     objective-check and route resolve their defaults against the checkout / the target repository
  model     model-route.ps1 prints exactly what awbp/resolve_capability_profile.py prints
  platform  OneDrive placement is recorded, not required; setup.ps1 is core-ready with no WSL at all

The PowerShell parts print SKIP when neither powershell nor pwsh exists.

    python -B awbp/tests/test_org_platform_tools.py
"""
from __future__ import annotations

import hashlib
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

PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail)[:400] if detail and not condition else ''}")


def find_powershell() -> str | None:
    for name in (("powershell", "pwsh") if ON_WINDOWS else ("pwsh", "powershell")):
        found = shutil.which(name)
        if found:
            return found
    return None


PS = find_powershell()
SCRATCH: Path | None = None   # the run's scratch folder: every child's default working directory


def ps_file(script: Path, *args: str, cwd: Path | None = None, env_extra: dict | None = None, path: str | None = None,
            timeout: int = 300) -> subprocess.CompletedProcess:
    # Never the checkout as working directory: a child PowerShell with no resolvable LocalApplicationData writes
    # Microsoft\Windows\PowerShell\ModuleAnalysisCache there. The cache path is set explicitly as well.
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PSModuleAnalysisCachePath=str((SCRATCH or Path(tempfile.gettempdir())) / "ModuleAnalysisCache"))
    env.update(env_extra or {})
    if path is not None:
        env["PATH"] = path
    return subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
                          cwd=cwd or SCRATCH or Path(tempfile.gettempdir()), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=timeout)


def checkout_footprint() -> set[str]:
    """What a run could write into the checkout: its top-level entries and the files under the folders a pack,
    a setup record or a PowerShell cache would land in (with size and time, so a rewrite shows too)."""
    out = {f"top:{p.name}" for p in ROOT.iterdir()}
    for rel in ("Microsoft", ".agentic", "Runtime/session", "Evals/local"):
        folder = ROOT / rel
        if folder.is_dir():
            out |= {f"{p.relative_to(ROOT).as_posix()}|{p.stat().st_size}|{p.stat().st_mtime_ns}" for p in folder.rglob("*") if p.is_file()}
    return out


def ps_snippet(work: Path, code: str, **kw) -> subprocess.CompletedProcess:
    script = work / f"snippet-{len(list(work.glob('snippet-*')))}.ps1"
    script.write_text(code, encoding="utf-8-sig")
    return ps_file(script, **kw)


def last_json(text: str):
    start = text.find("{")
    return json.loads(text[start:]) if start >= 0 else None


def sandbox_home(work: Path, name: str) -> dict:
    """A fake home with its own AppData, so Windows PowerShell resolves LocalApplicationData inside it."""
    home = work / name
    (home / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
    (home / "AppData" / "Roaming").mkdir(parents=True, exist_ok=True)
    return {"HOME": str(home), "USERPROFILE": str(home), "AWBP_ANCHOR_DIR": str(home / "anchors"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"), "APPDATA": str(home / "AppData" / "Roaming")}


# --- static ---------------------------------------------------------------------------------------------

OWNED_PS1 = [p for folder in ("tools", "Evals", "Setup", "Claude/hooks", "Codex/templates") for p in (ROOT / folder).rglob("*.ps1")
             if "runs" not in p.relative_to(ROOT).parts] + [ROOT / "awbp" / "awbp.ps1", ROOT / "setup.ps1"]


def code_lines(path: Path):
    """(number, line) for every line outside comments (# lines and <# ... #> blocks)."""
    in_block = False
    for number, line in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        stripped = line.lstrip()
        if in_block:
            in_block = "#>" not in line
            continue
        if stripped.startswith("<#"):
            in_block = "#>" not in stripped[2:]
            continue
        if not stripped.startswith("#"):
            yield number, line


def test_static() -> None:
    launches = [f"{p.relative_to(ROOT)}:{n}" for p in OWNED_PS1 for n, line in code_lines(p)
                if re.search(r"(^|[;|&(]\s*)&?\s*(powershell|pwsh)(\.exe)?\s+-", line, re.I)
                or re.search(r"\|\s*(powershell|pwsh)(\.exe)?\s", line, re.I)]
    check("no script launches the literal powershell/pwsh (the running host via Get-EGPowerShell)", not launches, launches)
    lookups = [f"{p.relative_to(ROOT)}:{n}" for p in OWNED_PS1 for n, line in code_lines(p)
               if re.search(r"Get-Command\s+(python3?|py)\b", line, re.I)
               and p.name not in ("_python.ps1", "vault-hygiene.ps1")]
    check("no script looks Python up itself (tools/_python.ps1 Get-EGPython)", not lookups, lookups)
    distro = [f"{p.relative_to(ROOT)}:{n}" for p in OWNED_PS1 for n, line in code_lines(p) if re.search(r"(^|[;|&(]\s*)&?\s*wsl(\.exe)?\s+-d\s+Ubuntu\b", line)]
    check("no hard-coded WSL distro 'Ubuntu'", not distro, distro)
    for name in ("Setup/bootstrap/setup.ps1", "Evals/test-wsl-isolation.ps1", "Evals/adapters/providers/invoke-codex-wsl.ps1"):
        text = (ROOT / name).read_text(encoding="utf-8-sig")
        check(f"{name} takes -Distro and converts paths with wslpath", "$Distro" in text and "wslpath" in text)
        check(f"{name} builds no /mnt/<drive> path by hand", not re.search(r'"/mnt/\$\(', text))
    gate = (ROOT / "tools" / "release-gate.ps1").read_text(encoding="utf-8-sig")
    check("release gate runs awbp/tests/run_all.py", "awbp/tests/run_all.py" in gate)
    check("release gate runs awbp knowledge check", re.search(r"awbp/awbp\.py'\)\s+knowledge\s+check", gate) is not None)
    check("release gate is one statement per line (no ';' between statements outside hashtables)",
          not [l for l in gate.splitlines() if re.search(r"\}\s*;\s*\$|\)\s*;\s*\$|'\s*;\s*Run-", l)])
    agentic = (ROOT / "tools" / "agentic.ps1").read_text(encoding="utf-8-sig")
    objective = (ROOT / "tools" / "objective-check.ps1").read_text(encoding="utf-8-sig")
    check("agentic.ps1 and objective-check.ps1 hold no cwd-relative objective path",
          "Objectives/active/OBJ-" not in agentic and "Objectives/active/OBJ-" not in objective)
    route = (ROOT / "tools" / "route.ps1").read_text(encoding="utf-8-sig")
    check("route.ps1 no longer writes into Runtime/session by default", "Runtime/session" not in route)
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for entry in ("/node_modules/", ".pytest_cache/", "/Runtime/session/"):
        check(f".gitignore lists {entry}", entry in ignore)


# --- PowerShell-dependent ------------------------------------------------------------------------------

def test_python_resolver(work: Path) -> None:
    fake = work / "fake python"
    fake.mkdir()
    if ON_WINDOWS:
        (fake / "python3.cmd").write_text("@echo Python was not found; run without arguments to install from the Microsoft Store 1>&2\r\n@exit /b 9009\r\n", encoding="ascii")
        (fake / "python.cmd").write_text("@echo 3.9.0\r\n", encoding="ascii")
    else:
        for name, body in (("python3", "echo 'not a python' >&2\nexit 127\n"), ("python", "echo 3.9.0\n")):
            (fake / name).write_text("#!/bin/sh\n" + body, encoding="ascii")
            (fake / name).chmod(0o755)
    real = Path(sys.executable).parent
    system = [str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")] if ON_WINDOWS else ["/usr/bin", "/bin"]
    code = ("$ErrorActionPreference = 'Stop'\n. '" + str(ROOT / "tools" / "_python.ps1").replace("'", "''") + "'\n"
            "$p = Get-EGPython -Optional\n"
            "$e = try { $null = Get-EGPython; '' } catch { $_.Exception.Message }\n"
            "[ordered]@{ found = if ($p) { $p.Path } else { $null }; version = if ($p) { \"$($p.Version)\" } else { $null }; error = $e;"
            " host = Get-EGPowerShell; self = (Get-Process -Id $PID).Path } | ConvertTo-Json\n")
    only_fakes = os.pathsep.join([str(fake)] + system)
    done = ps_snippet(work, code, path=only_fakes)
    out = last_json(done.stdout) or {}
    check("Get-EGPython with only a broken alias and Python 3.9: none found", out.get("found") is None, done.stdout + done.stderr)
    check("... and the error names each candidate it rejected and what to install",
          all(s in (out.get("error") or "") for s in ("python3", "not a working Python", "3.9.0, too old", "3.11")), out.get("error"))
    check("Get-EGPowerShell is the running PowerShell", out.get("host") and out.get("host") == out.get("self"), out)
    done = ps_snippet(work, code, path=os.pathsep.join([str(fake), str(real)] + system))
    out = last_json(done.stdout) or {}
    check("Get-EGPython skips the broken alias and the old Python and finds this Python",
          out.get("found") and Path(out["found"]).resolve().parent == real.resolve() and out.get("version", "").startswith("3."), out)


def test_handoff_and_preflight(work: Path) -> None:
    handoff = {"schema_version": 1, "objective_id": "OBJ-x", "task": "t", "status": "in_progress",
               "updated_at": "2020-01-01T00:00:00+00:00", "decisions": [], "evidence": [], "blockers": [],
               "next_action": "Owner-only next step 7f3a", "changed_paths": []}
    path = work / "handoff.json"
    path.write_text(json.dumps(handoff), encoding="utf-8")
    done = ps_file(ROOT / "tools" / "handoff-check.ps1", "-HandoffPath", str(path))
    out = last_json(done.stdout) or {}
    check("handoff-check: an old in-progress handoff still fails by default (exit 2)", done.returncode == 2 and out.get("stale") is True, done.stdout[-300:])
    done = ps_file(ROOT / "tools" / "handoff-check.ps1", "-HandoffPath", str(path), "-StaleIsWarning")
    out = last_json(done.stdout) or {}
    check("handoff-check -StaleIsWarning: exit 0, valid, the age reported as a warning",
          done.returncode == 0 and out.get("valid") is True and any("stale" in w for w in out.get("warnings", [])), done.stdout[-300:])

    env = sandbox_home(work, "home-preflight")
    other = work / "other repo"
    other.mkdir()
    real = json.loads((ROOT / "workstreams" / "current.json").read_text(encoding="utf-8-sig"))
    done = ps_file(ROOT / "tools" / "preflight.ps1", "-TargetRepo", str(other), "-Json", "-NoWrite", env_extra=env)
    out = last_json(done.stdout) or {}
    rows = {c["id"]: c for c in out.get("checks", [])}
    check("preflight on another repository: current-workstream is INFO, not checked", rows.get("current-workstream", {}).get("status") == "INFO", rows.get("current-workstream"))
    check("preflight on another repository never shows this checkout's next step",
          real["next_action"][:40] not in json.dumps(out) and out.get("current_workstream") is None, out.get("next_action"))
    check("preflight setup advice is the core setup, not a required -InstallCodex",
          "setup.ps1" in out.get("next_action", "") and "-InstallCodex -GlobalPointers" not in out.get("next_action", ""), out.get("next_action"))
    done = ps_file(ROOT / "tools" / "preflight.ps1", "-TargetRepo", str(ROOT), "-Json", "-NoWrite", env_extra=env)
    out = last_json(done.stdout) or {}
    rows = {c["id"]: c for c in out.get("checks", [])}
    status = rows.get("current-workstream", {}).get("status")
    check("preflight on this checkout checks the handoff and never fails it for age", status in ("PASS", "WARN"), rows.get("current-workstream"))
    check("... and reports its next step as the checkout's, in its own field, not as the reader's next action",
          out.get("current_workstream_next_action") == real["next_action"] and out.get("next_action") != real["next_action"], out.get("next_action"))


def test_doctor(work: Path) -> None:
    env = sandbox_home(work, "home-doctor")
    home = Path(env["HOME"])
    done = ps_file(ROOT / "tools" / "doctor.ps1", "-TargetRepo", str(ROOT), "-Json", env_extra=env)
    rows = {c["id"]: c for c in (last_json(done.stdout) or {}).get("checks", [])}
    for pointer, cli in (("global-claude", "claude"), ("global-codex", "codex")):
        expected = "FAIL" if shutil.which(cli) else "INFO"
        check(f"doctor {pointer} with an empty home: {expected} ({cli} {'is' if shutil.which(cli) else 'is not'} on PATH)",
              rows.get(pointer, {}).get("status") == expected, rows.get(pointer))
    (home / ".claude").mkdir()
    done = ps_file(ROOT / "tools" / "doctor.ps1", "-TargetRepo", str(ROOT), "-Json", env_extra=env)
    rows = {c["id"]: c for c in (last_json(done.stdout) or {}).get("checks", [])}
    check("doctor: Claude installed (~/.claude exists) but no pointer is a FAIL", rows.get("global-claude", {}).get("status") == "FAIL", rows.get("global-claude"))
    (home / ".claude" / "CLAUDE.md").write_text(f"read {str(ROOT).replace(os.sep, '/')}/Runtime/stable/manifest.json\n", encoding="utf-8")
    done = ps_file(ROOT / "tools" / "doctor.ps1", "-TargetRepo", str(ROOT), "-Json", env_extra=env)
    rows = {c["id"]: c for c in (last_json(done.stdout) or {}).get("checks", [])}
    check("doctor: a forward-slash pointer to this checkout passes", rows.get("global-claude", {}).get("status") == "PASS", rows.get("global-claude"))
    real_message = rows.get("knowledge-layer", {}).get("message", "")

    # The knowledge-layer wording, from doctor's own function, for broken data, drift only and a clean check.
    code = ("$ErrorActionPreference = 'Stop'\n"
            "$t = $null; $e = $null\n"
            "$ast = [Management.Automation.Language.Parser]::ParseFile('" + str(ROOT / "tools" / "doctor.ps1").replace("'", "''") + "', [ref]$t, [ref]$e)\n"
            "$fn = $ast.Find({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Get-KnowledgeLayerCheck' }, $true)\n"
            ". ([scriptblock]::Create($fn.Extent.Text))\n"
            "$broken = @('FAIL card-a: claims[0]: quote not found at X.md > H', 'FAIL card-b: claims[1]: source section changed since it was reviewed; re-read it and run ack card-b',"
            " 'by kind: 1 broken, 1 drift; 0 warnings', '9 cards, 2 problems')\n"
            "$drift = @('FAIL card-b: claims[1]: source section changed since it was reviewed; re-read it and run ack card-b', 'by kind: 1 drift; 3 warnings', '9 cards, 1 problems')\n"
            "$clean = @('9 cards, 0 problems')\n"
            "[ordered]@{ broken = Get-KnowledgeLayerCheck $broken 1; drift = Get-KnowledgeLayerCheck $drift 1; clean = Get-KnowledgeLayerCheck $clean 0 } | ConvertTo-Json -Depth 4\n")
    done = ps_snippet(work, code)
    out = last_json(done.stdout) or {}
    broken, drift, clean = out.get("broken", {}), out.get("drift", {}), out.get("clean", {})
    check("knowledge-layer, broken data: strong WARN naming the card and both commands",
          broken.get("status") == "WARN" and "BROKEN DATA" in broken.get("message", "") and "card-a" in broken.get("message", "")
          and "knowledge ack" in broken.get("message", "") and "knowledge build" in broken.get("message", ""), broken)
    check("knowledge-layer, drift only: mild WARN that says the cards still serve reviewed text, no BROKEN",
          drift.get("status") == "WARN" and "Drift only" in drift.get("message", "") and "BROKEN" not in drift.get("message", "")
          and "knowledge ack" in drift.get("message", ""), drift)
    check("knowledge-layer, clean check: PASS", clean.get("status") == "PASS", clean)
    check("the old claim 'Agents are told the layer is out of date' is gone", "Agents are told" not in (ROOT / "tools" / "doctor.ps1").read_text(encoding="utf-8-sig"))
    # And the live layer: doctor's wording agrees with the by-kind line knowledge check prints right now.
    kc = subprocess.run([sys.executable, "-B", str(ROOT / "awbp" / "awbp.py"), "knowledge", "check"], cwd=ROOT, capture_output=True,
                        text=True, encoding="utf-8", errors="replace", env=dict(os.environ, **env), timeout=300)
    by_kind = next((l for l in kc.stdout.splitlines() if l.startswith("by kind:")), "")
    has_broken = re.search(r"\b[1-9]\d* (broken|installed)\b", by_kind) is not None
    has_drift = re.search(r"\b[1-9]\d* drift\b", by_kind) is not None
    if kc.returncode == 0:
        check("live knowledge layer clean: doctor PASS", "problems" in real_message, real_message)
    else:
        check(f"live knowledge layer ({by_kind or 'no by-kind line'}): doctor's wording matches",
              ("BROKEN DATA" in real_message) == has_broken and (has_broken or not has_drift or "Drift only" in real_message), real_message[:300])


def test_init(work: Path) -> None:
    target = work / "target repo"
    target.mkdir()
    (target / "AGENTS.md").write_bytes(b"# rules\nkeep LF\n")
    (target / "CLAUDE.md").write_bytes(b"# claude\r\nkeep CRLF\r\n")
    for _ in range(2):
        done = ps_file(ROOT / "tools" / "init.ps1", "-TargetRepo", str(target))
    agents = (target / "AGENTS.md").read_bytes()
    claude = (target / "CLAUDE.md").read_bytes()
    block = agents[agents.find(b"<!-- AGENTIC-WORK:BEGIN"):]
    # The target is not a sibling of the checkout: the committed block names no machine path (ci-first-run-prep
    # finding 8), only the files inside "your Earned Green clone".
    check("init: pointer block uses forward slashes only and holds no machine path", b"\\" not in block
          and str(ROOT).replace(os.sep, "/").encode() not in block and b"in your Earned Green clone" in block, block[:300])
    check("init: an LF file stays LF-only", b"\r" not in agents)
    check("init: a CRLF file stays CRLF-only", b"\n" not in claude.replace(b"\r\n", b""))
    check("init: idempotent (one managed block)", agents.count(b"AGENTIC-WORK:BEGIN") == 1 and claude.count(b"AGENTIC-WORK:BEGIN") == 1)
    text = (ROOT / "tools" / "init.ps1").read_text(encoding="utf-8-sig")
    check("init: no backslash reference templates left (sibling or absolute)", '..\\$sourceName' not in text and '$sourceRoot\\Runtime' not in text)


def test_paths(work: Path) -> None:
    manifest = json.loads((ROOT / "Runtime" / "stable" / "manifest.json").read_text(encoding="utf-8-sig"))
    objective = json.loads((ROOT / manifest["objective"]).read_text(encoding="utf-8-sig"))
    done = ps_file(ROOT / "tools" / "objective-check.ps1", "-AllowIncomplete", "-Json", cwd=work)
    out = last_json(done.stdout) or {}
    check("objective-check from another directory reads the manifest's objective", done.returncode == 0 and out.get("objective") == objective.get("id"),
          done.stdout[-200:] + done.stderr[-200:])
    repo = work / "route target"
    repo.mkdir()
    session = ROOT / "Runtime" / "session" / "context-pack.json"
    before = hashlib.sha256(session.read_bytes()).hexdigest() if session.exists() else None
    done = ps_file(ROOT / "tools" / "route.ps1", "-Task", "Fix a typo in the README", "-Repo", str(repo), cwd=work)
    pack = repo / ".agentic" / "context-pack.json"
    check("route.ps1 writes its Context Pack into the target's .agentic/", done.returncode == 0 and pack.is_file(), done.stderr[-300:])
    after = hashlib.sha256(session.read_bytes()).hexdigest() if session.exists() else None
    check("route.ps1 leaves Runtime/session/ in the checkout untouched", before == after)


def test_model_route() -> None:
    args = [("anthropic-claude-code", "balanced-daily", "low"), ("openai-codex", "deep-implementation", "medium")]
    for provider, profile, risk in args:
        done = ps_file(ROOT / "tools" / "model-route.ps1", "-Provider", provider, "-Profile", profile, "-Risk", risk)
        py = subprocess.run([sys.executable, "-B", str(ROOT / "awbp" / "resolve_capability_profile.py"), "--provider", provider,
                             "--profile", profile, "--risk", risk], capture_output=True, text=True, encoding="utf-8")
        a, b = last_json(done.stdout), last_json(py.stdout)
        check(f"model-route.ps1 prints the resolver's JSON ({provider}/{profile})", a is not None and a == b and a.get("recommendation_only") is True,
              f"{done.stdout[-200:]} {done.stderr[-200:]}")
    done = ps_file(ROOT / "tools" / "model-route.ps1", "-Provider", "anthropic-claude-code", "-Profile", "fast-low-risk", "-Risk", "high")
    check("model-route.ps1 refuses with the resolver's reason", done.returncode != 0 and "adequate risk floor" in (done.stdout + done.stderr), done.stderr[-300:])


def test_platform(work: Path) -> None:
    if ON_WINDOWS:
        report = work / "winplat.json"
        done = ps_file(ROOT / "Evals" / "test-windows-platform.ps1", "-OutputPath", str(report))
        data = json.loads(report.read_text(encoding="utf-8-sig")) if report.exists() else {}
        row = next((r for r in data.get("results", []) if r.get("id") == "onedrive-detection"), {})
        check("windows-platform: OneDrive placement is recorded, not required", row.get("passed") is True and "under_onedrive" in row, row)
        check("windows-platform passes on a clone outside OneDrive", done.returncode == 0 or "OneDrive" in str(ROOT), done.stdout[-300:])
    else:
        SKIP.append("test-windows-platform.ps1 is Windows-only")
    # setup.ps1 with no WSL at all: a copy of setup and the resolver, stub init and isolation, no wsl on PATH.
    root = work / "setup root"
    (root / "Setup" / "bootstrap").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "Evals" / "local").mkdir(parents=True)
    shutil.copyfile(ROOT / "Setup" / "bootstrap" / "setup.ps1", root / "Setup" / "bootstrap" / "setup.ps1")
    if not (ROOT / "tools" / "_python.ps1").is_file():
        check("tools/_python.ps1 exists (the shared resolver setup.ps1 uses)", False)
        return
    shutil.copyfile(ROOT / "tools" / "_python.ps1", root / "tools" / "_python.ps1")
    (root / "tools" / "init.ps1").write_text("param([string]$TargetRepo,[switch]$Global)\n", encoding="utf-8")
    (root / "Evals" / "test-wsl-isolation.ps1").write_text("param([string]$OutputPath,[string]$Distro)\nthrow 'must not run without WSL'\n", encoding="utf-8")
    git = shutil.which("git")
    path_dirs = [str(Path(sys.executable).parent)] + ([str(Path(git).parent)] if git else [])
    if not ON_WINDOWS:
        path_dirs += ["/usr/bin", "/bin"]
    env = sandbox_home(work, "home-setup")
    done = ps_file(root / "Setup" / "bootstrap" / "setup.ps1", "-SkipSelfTest", cwd=root, env_extra=env, path=os.pathsep.join(path_dirs))
    status = json.loads((root / "Evals" / "local" / "setup-status.json").read_text(encoding="utf-8-sig")) if (root / "Evals" / "local" / "setup-status.json").exists() else {}
    rows = {c["id"]: c for c in status.get("checks", [])}
    if git:
        check("setup.ps1 with no WSL on PATH: core_ready, exit 0", status.get("core_ready") is True and done.returncode == 0,
              f"exit {done.returncode}: {[(k, v['status']) for k, v in rows.items()]} {done.stderr[-300:]}")
    else:
        SKIP.append("git is not on PATH, so setup.ps1 cannot be core-ready here (its git check is core)")
    check("setup.ps1 with no WSL: WSL, Codex and login are INFO, not FAIL",
          all(rows.get(k, {}).get("status") == "INFO" for k in ("command:wsl", "codex-wsl", "codex-login", "wsl-isolation")),
          {k: rows.get(k, {}).get("status") for k in ("command:wsl", "codex-wsl", "codex-login", "wsl-isolation")})
    check("setup.ps1 found this Python through Get-EGPython", rows.get("command:python", {}).get("status") == "PASS", rows.get("command:python"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_static()
    if not PS:
        SKIP.append("neither powershell nor pwsh is installed: the PowerShell tool checks did not run")
    else:
        global SCRATCH
        work = Path(tempfile.mkdtemp(prefix="eg-org-tools-"))
        SCRATCH = work
        before = checkout_footprint()
        try:
            test_python_resolver(work)
            test_handoff_and_preflight(work)
            test_doctor(work)
            test_init(work)
            test_paths(work)
            test_model_route()
            test_platform(work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        appeared = sorted(checkout_footprint() - before)
        check("the run left the checkout unchanged (no PowerShell cache, Context Pack or setup record written into it)", not appeared, appeared)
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
