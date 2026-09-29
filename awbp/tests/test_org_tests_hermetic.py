#!/usr/bin/env python3
"""Suites that depended on the owner's machine, clock or Python version.

Org-readiness round 2026-09-28, owner O6 (audit-hardcoding and maintainability 12(d), 13):

  test_api_catalog.py    pinned the live sibling repository ../VextrumBackend (exactly 152
                         endpoints) and recorded a PASS when it was absent. Now it runs on a
                         checked-in, anonymised fixture of the mount shapes; the live check
                         runs only when EG_API_CATALOG_LIVE_REPO asks for it, and a requested
                         repository that is absent is a SKIP, never a PASS.
  five PowerShell suites crashed with FileNotFoundError: 'powershell' where there is none
                         (WSL, Linux, macOS). They now resolve the interpreter the way the MCP
                         server does (mcp_capabilities.powershell_executable(), pwsh fallback)
                         and print "SKIP: <reason>" for the part that needs it.
  test_fix_batch2_followups.py  "future" times were the literal 2030-01-01; now now + 3650 days.
  safe_git.py            an invalid escape in its docstring: a SyntaxWarning on Python 3.12+
                         and an error under -W error.

    python -B awbp/tests/test_org_tests_hermetic.py
"""
from __future__ import annotations

import ast
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
sys.path.insert(0, str(HERE))

import run_all  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []
POWERSHELL_SUITES = ("test_owner_router_signals.py", "test_fix_route_forcemode.py", "test_fix_setup_globalpointers.py",
                     "test_fix_report_only_tools.py", "test_owner_security_slot.py")
SIBLING = run_all.ROOT.parent / "VextrumBackend"
LIVE_ENV = "EG_API_CATALOG_LIVE_REPO"


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' | ' + detail if detail and not condition else ''}")


# A wrapper that runs a suite with an audit hook recording every open/scandir/listdir
# under a watched folder, and can reinstate the historic lazy-regex regression.
WATCH = r'''import json, os, re, runpy, sys
target, watch, log, mode = sys.argv[1], os.path.normcase(os.path.abspath(sys.argv[2])), sys.argv[3], sys.argv[4]
hits = []
def hook(event, args):
    if event in ("open", "os.scandir", "os.listdir") and args and not isinstance(args[0], int):
        try:
            path = os.path.normcase(os.path.abspath(os.fsdecode(args[0])))
        except Exception:
            return
        if path == watch or path.startswith(watch + os.sep):
            hits.append(event + " " + path)
sys.addaudithook(hook)
if mode == "lazy-regex":
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(target)))))
    import api_catalog
    api_catalog.MOUNT = re.compile(r"\.include_router\(\s*(?P<body>[\w.]+?)", re.DOTALL)
def dump():
    with open(log, "w", encoding="utf-8") as fh:
        json.dump(hits[:20], fh)
import atexit
atexit.register(dump)
sys.argv = [target]
runpy.run_path(target, run_name="__main__")
'''


def watched_run(tmp: Path, suite: str, env_extra: dict, mode: str = "plain") -> tuple[dict, list[str], str]:
    wrapper = tmp / "watch.py"
    wrapper.write_text(WATCH, encoding="utf-8")
    log = tmp / f"hits-{mode}-{len(list(tmp.glob('hits-*')))}.json"
    base = {k: v for k, v in os.environ.items() if k != LIVE_ENV}
    base.update(env_extra)
    run = run_all.run_command(suite, [sys.executable, "-B", str(wrapper), str(HERE / suite), str(SIBLING), str(log), mode],
                              600, run_all.ROOT, base_env=base)
    hits = json.loads(log.read_text(encoding="utf-8")) if log.exists() else ["(no log written)"]
    return run_all.judge(suite, run), hits, run["output"]


def test_api_catalog(tmp: Path) -> None:
    row, hits, out = watched_run(tmp, "test_api_catalog.py", {})
    check("test_api_catalog passes by default on the checked-in fixture", row["status"] == "PASS",
          f"{row['status']}: {row['reason']} {out[-300:]}")
    check("by default it opens nothing in the sibling VextrumBackend checkout", hits == [], str(hits[:3]))
    check("it runs the mount-shape fixture", "mount-shape fixture" in out, out[-300:])

    missing = tmp / "no-such-backend"
    row, hits, out = watched_run(tmp, "test_api_catalog.py", {LIVE_ENV: str(missing)})
    check(f"{LIVE_ENV} naming an absent repository is a SKIP, never a PASS", row["status"] == "SKIP",
          f"{row['status']}: {row['reason']}")
    check("the SKIP names the variable and the path", LIVE_ENV in row["reason"] and str(missing) in row["reason"],
          row["reason"])
    check("the requested-but-absent case still reads nothing in the sibling", hits == [], str(hits[:3]))

    row, _hits, out = watched_run(tmp, "test_api_catalog.py", {}, mode="lazy-regex")
    check("the fixture catches the historic lazy-regex regression (a mount collapsing to one character)",
          row["status"] == "FAIL" and re.search(r"FAIL .*mount-shape fixture", out) is not None,
          f"{row['status']} {out[-400:]}")


def path_without_powershell() -> str:
    names = ("powershell.exe", "pwsh.exe", "powershell", "pwsh")
    keep = [entry for entry in os.environ.get("PATH", "").split(os.pathsep)
            if entry and not any((Path(entry) / n).is_file() for n in names)]
    return os.pathsep.join(keep)


def test_powershell_guard() -> None:
    for name in POWERSHELL_SUITES:
        text = (HERE / name).read_text(encoding="utf-8")
        check(f"{name}: no literal 'powershell' executable in a command line",
              re.search(r"""\[\s*["']powershell["']""", text) is None)
        check(f"{name}: resolves the interpreter through mcp_capabilities.powershell_executable()",
              "powershell_executable" in text)

    base = dict(os.environ, PATH=path_without_powershell())
    probe = subprocess.run([sys.executable, "-B", "-c", "import mcp_capabilities as m; print(m.powershell_executable())"],
                           cwd=AWBP, env=base, capture_output=True, text=True, timeout=120)
    if probe.stdout.strip() != "None":
        print(f"SKIP: could not hide PowerShell from PATH here ({probe.stdout.strip()!r}), so the no-PowerShell "
              "behaviour of the five suites was not exercised")
        return
    check("precondition: with PowerShell removed from PATH the MCP resolver finds none", True)

    def one(name: str) -> tuple[str, dict]:
        run = run_all.run_command(name, [sys.executable, "-B", str(HERE / name)], 900, run_all.ROOT, base_env=base)
        return run["output"], run_all.judge(name, run)

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(POWERSHELL_SUITES)) as pool:
        results = dict(zip(POWERSHELL_SUITES, pool.map(one, POWERSHELL_SUITES)))
    for name, (out, row) in results.items():
        check(f"{name}: without PowerShell it is a SKIP, not a crash", row["status"] == "SKIP",
              f"{row['status']}: {row['reason']} {out[-300:]}")
        check(f"{name}: the SKIP says PowerShell is missing", "PowerShell" in row["reason"], row["reason"])
        check(f"{name}: no FileNotFoundError", "FileNotFoundError" not in out, out[-300:])


def test_future_stamps() -> None:
    path = HERE / "test_fix_batch2_followups.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    funcs = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    item = funcs.get("item12_future_times")
    literals = [n.value for n in ast.walk(item) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and re.match(r"\d{4}-\d{2}-\d{2}T", n.value)] if item else ["(function missing)"]
    check("item12_future_times has no fixed ISO timestamps", not literals, str(literals))
    helper = funcs.get("future_stamp")
    check("a future_stamp() helper exists", helper is not None)
    if helper is None or "stamp" not in funcs:
        return
    module = ast.Module(body=[ast.parse("from datetime import datetime, timedelta, timezone").body[0],
                              funcs["stamp"], helper], type_ignores=[])
    scope: dict = {}
    exec(compile(module, str(path), "exec"), scope)
    value = scope["future_stamp"]()
    try:
        moment = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        moment = None
    check("future_stamp() is an ISO UTC time at least 3000 days after now",
          moment is not None and moment - datetime.now(timezone.utc) > timedelta(days=3000), value)


def test_safe_git(tmp: Path) -> None:
    prefix = tmp / "no-pyc"
    prefix.mkdir()
    env = dict(os.environ, PYTHONPYCACHEPREFIX=str(prefix))
    done = subprocess.run([sys.executable, "-W", "error", "-B", "-c", "import safe_git"], cwd=AWBP, env=env,
                          capture_output=True, text=True, timeout=120)
    check("python -W error -B -c 'import safe_git' is clean", done.returncode == 0 and not done.stderr.strip(),
          f"exit={done.returncode} {done.stderr.strip()[-300:]}")
    doc = ast.get_docstring(ast.parse((AWBP / "safe_git.py").read_text(encoding="utf-8"))) or ""
    check("the safe_git docstring still shows the Windows extended-path prefix \\\\?\\", "`\\\\?\\`" in doc)
    bad = []
    for source in sorted(AWBP.rglob("*.py")):
        if "__pycache__" in source.parts:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            try:
                compile(source.read_bytes(), str(source), "exec")
            except (SyntaxError, Warning) as exc:
                bad.append(f"{source.relative_to(AWBP).as_posix()}: {exc}")
    check("every awbp .py compiles with warnings as errors (no invalid escapes)", not bad, "; ".join(bad[:3]))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    raw = tempfile.mkdtemp(prefix="eg-org-hermetic-")
    try:
        tmp = Path(raw)
        test_api_catalog(tmp)
        test_powershell_guard()
        test_future_stamps()
        test_safe_git(tmp)
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
