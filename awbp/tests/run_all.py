#!/usr/bin/env python3
"""Run every awbp/tests/test_*.py suite, each in its own sandbox, and print one table.

    python -B awbp/tests/run_all.py [--jobs N] [--json PATH] [--only PATTERN]
                                    [--timeout SECONDS] [--no-knowledge] [--no-tracked]

Contract C4 (org-readiness round 2026-09-28): the exit code is 0 only when every row
passed; a SKIP is allowed and is listed with its reason. tools/release-gate.ps1 calls this.

Each suite runs as `<this interpreter> -B <suite>` from the checkout root, in parallel
(--jobs, default the CPU count capped at 8). HOME/USERPROFILE, LOCALAPPDATA/APPDATA (the
home's AppData folders), TEMP/TMP/TMPDIR, PSModuleAnalysisCachePath and AWBP_ANCHOR_DIR point
at fresh temporary folders made for that suite alone and removed afterwards, so no suite
writes into the real home folder, temp folder or anchor store.

The checkout itself must come out of a run as it went in: when a run leaves a new top-level
entry in it (a stray Microsoft/ PowerShell module cache, a report, a folder), a FAIL row
"checkout top level" names each one and the exit code is 1.

A row is never a pass by default:
  PASS        exit 0 and a last "N passed, M failed" line (an optional "(...)" may
              follow, e.g. "(12 s)") with M = 0 and N > 0
              (a unittest suite: "Ran N tests" and "OK")
  FAIL        failures in the summary, or a non-zero exit after a summary
  CRASH       a non-zero exit and no summary line
  NO-SUMMARY  exit 0 without a summary line, or a summary of zero checks
  TIMEOUT     still running after --timeout seconds; its whole process tree is killed
  SKIP        exit 0, no failures, and a line "SKIP: <reason>" (a suite prints one when
              part of it cannot run here, for example no PowerShell)

Two extra rows:
  awbp knowledge check   `awbp/awbp.py knowledge check` in the same kind of sandbox
                         (--no-knowledge leaves it out)
  tracked files          every awbp module that awbp/*.py or a suite imports, every
                         suite, this runner, conftest.py and awbp/tests/fixtures/ must be
                         tracked by git, so an organisation clone gets what was tested.
                         Read with `git ls-files` only; SKIP outside a git checkout
                         (--no-tracked leaves it out).

--only PATTERN keeps the rows whose name matches (a glob such as "test_mcp_*", or a plain
substring). --tests-dir DIR discovers suites in DIR instead (used by this runner's tests).

Portability (opt-in; a full run takes minutes):
  --portability-copy [DIR]  copy this checkout (without .git, node_modules and bytecode) to
                            <DIR or the temp folder>/eg-port-*/pört ł/Earned Green ż, run this
                            runner there with the other options and TEMP/TMP set to a folder
                            named "tmp ż" beside it, print where, return its exit code, and
                            remove the copy. The tracked-files row is SKIP there (no .git).
  --hide-pytest             make pytest unimportable for every suite (a `pytest` package that
                            raises ModuleNotFoundError, first on PYTHONPATH), so the suites
                            that need pytest must SKIP with a reason instead of failing.
conftest.py imports run_suite() and judge() from here, so `python -B -m pytest awbp/tests`
reaches the same verdict for every suite.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
import datetime as _dt
import fnmatch
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
ROOT = AWBP.parent

DEFAULT_TIMEOUT = 900
TIMEOUT_ENV = "EG_RUN_ALL_TIMEOUT"
ORDER = ("FAIL", "CRASH", "TIMEOUT", "NO-SUMMARY", "SKIP", "PASS")
OK_STATUSES = {"PASS", "SKIP"}
KNOWLEDGE_ROW = "awbp knowledge check"
TRACKED_ROW = "tracked files"

# "N passed, M failed", optionally followed by one parenthetical such as "(12 s)".
SUMMARY = re.compile(r"^\s*(\d+) passed, (\d+) failed(?:\s*\([^()\n]*\))?\s*$", re.MULTILINE)
UNITTEST_RAN = re.compile(r"^Ran (\d+) tests? in [\d.]+s\s*$", re.MULTILINE)
UNITTEST_END = re.compile(r"^(OK|FAILED)(?: \(([^)]*)\))?\s*$", re.MULTILINE)
SKIP_LINE = re.compile(r"^SKIP: *(.+?)\s*$", re.MULTILINE)
KNOWLEDGE_SUMMARY = re.compile(r"^(\d+) cards, (\d+) problems\s*$", re.MULTILINE)

_RUNNING: set[subprocess.Popen] = set()
_RUNNING_LOCK = threading.Lock()


# ── portable paths ──────────────────────────────────────────────────────────────
# The --json report can end up tracked (release evidence), so it names no machine: awbp/portable.py
# does the conversion (the one Python place; its PowerShell twin is ConvertTo-EGPortableText).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from portable import portable_text  # noqa: E402
except ImportError:
    # The runner copied on its own into a fixture (several suites test it that way). In a checkout
    # portable.py is always beside it: the tracked-files row requires it.
    def portable_text(text: str, root=None) -> str:
        sys.stderr.write("run_all: awbp/portable.py is not beside this runner; paths in --json are left as they are\n")
        return text


# ── sandbox ─────────────────────────────────────────────────────────────────────
def sandbox_env(box: Path, base: dict | None = None) -> dict:
    """The environment a suite runs with: the caller's, with home, app data, temp and anchors
    moved into `box` (the folders are created here).

    The home gets AppData/Local and AppData/Roaming, and LOCALAPPDATA/APPDATA point at them:
    Windows PowerShell resolves LocalApplicationData from USERPROFILE (it does not read
    LOCALAPPDATA) and gets "" when USERPROFILE/AppData/Local does not exist; its module analysis
    cache path is then relative, and about ten seconds after its first module load it writes
    Microsoft/Windows/PowerShell/ModuleAnalysisCache into its working directory, which for a
    suite is the checkout. PSModuleAnalysisCachePath (read by every PowerShell at start and
    inherited by its children) points into the box too, so a suite that moves USERPROFILE to an
    empty folder of its own is covered (test_org_preflight_target.py did; round R2)."""
    home, tmp, anchors = box / "home", box / "tmp", box / "anchors"
    local, roaming = home / "AppData" / "Local", home / "AppData" / "Roaming"
    for folder in (home, tmp, anchors, local, roaming):
        folder.mkdir(parents=True, exist_ok=True)
    updates = dict(HOME=str(home), USERPROFILE=str(home), TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
                   LOCALAPPDATA=str(local), APPDATA=str(roaming),
                   PSModuleAnalysisCachePath=str(tmp / "ModuleAnalysisCache"),
                   AWBP_ANCHOR_DIR=str(anchors), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
                   PYTHONUNBUFFERED="1",
                   # The runnable-path form in every printed command, whether or not `awbp` is installed on this
                   # machine: suites pin that form, and test_org_installable_cli sets its own value to test the other.
                   AWBP_CLI_FORM="path")
    # Windows names are case-insensitive (os.environ holds them upper-cased): drop any spelling of a name
    # set here, so the child's environment block holds each once.
    fold = str.upper if os.name == "nt" else str
    replaced = {fold(name) for name in updates}
    env = {k: v for k, v in (os.environ if base is None else base).items() if fold(k) not in replaced}
    env.update(updates)
    # Moving APPDATA/HOME hides this interpreter's per-user site folder (pip install --user), so packages
    # installed there (httpx's certifi, say) would vanish and their suites would SKIP. Keep that folder
    # importable, read-only and by its real path, after any PYTHONPATH already set; home and app data stay
    # sandboxed. Its .pth files are not run (a PYTHONPATH entry is not a site folder).
    user_site = _user_site()
    if user_site:
        parts = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
        if user_site not in parts:
            env["PYTHONPATH"] = os.pathsep.join(parts + [user_site])
    if os.name == "nt":
        drive, rest = os.path.splitdrive(str(home))
        if drive:
            env.update(HOMEDRIVE=drive, HOMEPATH=rest)
    return env


def _user_site() -> str | None:
    """This interpreter's per-user site-packages folder, when user site is enabled and the folder exists."""
    import site
    if not site.ENABLE_USER_SITE:
        return None
    try:
        folder = site.getusersitepackages()
    except Exception:                                 # noqa: BLE001  an odd interpreter: no user site
        return None
    return folder if folder and os.path.isdir(folder) else None


def _remove(path: Path) -> bool:
    """Remove a sandbox; retry briefly (Windows releases handles late). True when gone."""
    def unlock(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass
    hook = {"onexc": unlock} if sys.version_info >= (3, 12) else {"onerror": unlock}
    for attempt in range(5):
        shutil.rmtree(path, **hook)
        if not path.exists():
            return True
        time.sleep(0.3 * (attempt + 1))
    return not path.exists()


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
        subprocess.run([str(taskkill) if taskkill.exists() else "taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def run_command(name: str, cmd: list[str], timeout: float, cwd: Path, workdir: Path | None = None,
                base_env: dict | None = None) -> dict:
    """Run one command in a fresh sandbox. Output goes to a file, not a pipe, so a
    grandchild that keeps the output open cannot stall the runner. `base_env` replaces
    os.environ as the starting environment (the sandbox folders still override it)."""
    parent = workdir if workdir is not None else Path(tempfile.gettempdir())
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)[:40]
    box = Path(tempfile.mkdtemp(prefix=f"eg-{safe}-", dir=parent))
    out_path = box / "output.txt"
    env = sandbox_env(box, base_env)
    extra = {"start_new_session": True} if os.name != "nt" else {}
    start = time.monotonic()
    timed_out, code, error = False, None, ""
    with open(out_path, "wb") as out:
        try:
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, **extra)
        except OSError as exc:
            proc, error = None, f"could not start: {exc}"
        if proc is not None:
            with _RUNNING_LOCK:
                _RUNNING.add(proc)
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_tree(proc)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
            finally:
                with _RUNNING_LOCK:
                    _RUNNING.discard(proc)
    seconds = time.monotonic() - start
    output = out_path.read_bytes().decode("utf-8", errors="replace") if out_path.exists() else ""
    if error:
        output += error + "\n"
    removed = _remove(box)
    return {"output": output, "exit_code": code, "timed_out": timed_out, "seconds": round(seconds, 2),
            "timeout": timeout, "sandbox_left": None if removed else str(box)}


# ── verdicts ────────────────────────────────────────────────────────────────────
def _unittest_counts(output: str) -> tuple[int, int, int] | None:
    ran, end = UNITTEST_RAN.findall(output), UNITTEST_END.findall(output)
    if not ran or not end:
        return None
    total = int(ran[-1])
    counts = {}
    for part in (end[-1][1] or "").split(","):
        if "=" in part:
            key, value = part.split("=", 1)
            counts[key.strip()] = int(value.strip())
    failed = counts.get("failures", 0) + counts.get("errors", 0) + counts.get("unexpected successes", 0)
    skipped = counts.get("skipped", 0)
    return max(total - failed - skipped, 0), failed, skipped


def _tail(output: str, lines: int = 20) -> str:
    return "\n".join(output.rstrip().splitlines()[-lines:])


def judge(name: str, run: dict, kind: str = "suite") -> dict:
    """One row from a finished run. Anything short of a clean summary is not a pass."""
    output, code = run["output"], run["exit_code"]
    passed = failed = None
    summaries = SUMMARY.findall(output)
    skips = SKIP_LINE.findall(output)
    if summaries:
        passed, failed = (int(x) for x in summaries[-1])
    else:
        unit = _unittest_counts(output)
        if unit:
            passed, failed, skipped = unit
            if skipped:
                skips.append(f"{skipped} unittest test(s) skipped")
    last = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "no output")
    if run["timed_out"]:
        status, reason = "TIMEOUT", f"still running after {run['timeout']:g}s; process tree killed"
    elif failed:
        status, reason = "FAIL", f"{failed} failed"
    elif code != 0:
        if passed is not None:
            status, reason = "FAIL", f"exit {code} after a summary of {passed} passed, 0 failed"
        else:
            status, reason = "CRASH", f"exit {code}, no summary line; last line: {last[:200]}"
    elif skips:
        status, reason = "SKIP", "; ".join(skips)
    elif passed is None:
        status, reason = "NO-SUMMARY", "exit 0 but no 'N passed, M failed' line"
    elif passed == 0:
        status, reason = "NO-SUMMARY", "the summary reports zero checks"
    else:
        status, reason = "PASS", ""
    row = {"name": name, "kind": kind, "status": status, "passed": passed, "failed": failed,
           "seconds": run["seconds"], "exit_code": code, "reason": reason}
    if status != "PASS":
        row["tail"] = _tail(output)
    if run.get("sandbox_left"):
        row["sandbox_left"] = run["sandbox_left"]
    return row


def run_suite(path: Path, timeout: float = DEFAULT_TIMEOUT, cwd: Path | None = None,
              workdir: Path | None = None) -> dict:
    """Run one suite script exactly as the runner does and return its row."""
    path = Path(path).resolve()
    run = run_command(path.name, [sys.executable, "-B", str(path)], timeout,
                      cwd if cwd is not None else (ROOT if ROOT.is_dir() else path.parent), workdir)
    return judge(path.name, run)


def knowledge_row(timeout: float, workdir: Path | None = None) -> dict:
    run = run_command("knowledge", [sys.executable, "-B", str(AWBP / "awbp.py"), "knowledge", "check"],
                      timeout, ROOT, workdir)
    found = KNOWLEDGE_SUMMARY.findall(run["output"])
    cards, problems = (int(x) for x in found[-1]) if found else (None, None)
    last = next((line.strip() for line in reversed(run["output"].splitlines()) if line.strip()), "no output")
    if run["timed_out"]:
        status, reason = "TIMEOUT", f"still running after {timeout:g}s"
    elif found and run["exit_code"] == 0 and problems == 0:
        status, reason = "PASS", ""
    elif found and problems:
        status, reason = "FAIL", f"{cards} cards, {problems} problems"
    else:
        status, reason = "CRASH", f"exit {run['exit_code']}; last line: {last[:200]}"
    row = {"name": KNOWLEDGE_ROW, "kind": "knowledge", "status": status, "passed": cards if status == "PASS" else None,
           "failed": problems, "seconds": run["seconds"], "exit_code": run["exit_code"], "reason": reason}
    if status != "PASS":
        row["tail"] = _tail(run["output"])
    return row


# ── tracked files ───────────────────────────────────────────────────────────────
def imported_names(path: Path) -> set[str]:
    """Top-level names a file imports anywhere (lazy imports inside functions included),
    plus import_module("x") / __import__("x") with a literal name."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                names.add(node.module.split(".")[0])
            if node.level:
                names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if (called in ("import_module", "__import__") and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                names.add(node.args[0].value.split(".")[0])
    return names


def required_files(root: Path) -> tuple[list[str], list[str]]:
    """(files an organisation clone needs to run what was tested, parse errors).

    Seeds: awbp/*.py and awbp/tests/test_*.py. Required: every local module in their
    import closure, every suite, run_all.py, conftest.py and awbp/tests/fixtures/**."""
    awbp, tests = root / "awbp", root / "awbp" / "tests"
    suites = sorted(tests.glob("test_*.py"))
    required: set[Path] = set(suites)
    required.update(p for p in (tests / "run_all.py", tests / "conftest.py") if p.is_file())
    if (tests / "fixtures").is_dir():
        required.update(p for p in (tests / "fixtures").rglob("*")
                        if p.is_file() and "__pycache__" not in p.parts)
    errors: list[str] = []
    seen: set[Path] = set()
    queue = sorted(awbp.glob("*.py")) + suites + [tests / "run_all.py", tests / "conftest.py"]
    while queue:
        path = queue.pop()
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        search = [tests, awbp] if path.parent == tests else [path.parent, awbp]
        try:
            names = imported_names(path)
        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            errors.append(f"{path.relative_to(root).as_posix()}: {type(exc).__name__}: {exc}")
            continue
        for name in names:
            for base in search:
                module, package = base / f"{name}.py", base / name / "__init__.py"
                if module.is_file():
                    required.add(module)
                    queue.append(module)
                    break
                if package.is_file():
                    required.update(p for p in package.parent.rglob("*.py") if "__pycache__" not in p.parts)
                    queue.extend(package.parent.rglob("*.py"))
                    break
    return sorted(p.relative_to(root).as_posix() for p in required), errors


def _git_checkout(root: Path) -> bool:
    return any((folder / ".git").exists() for folder in (root, *root.parents))


def _ls_files(git: str, root: Path, *args: str) -> list[str]:
    done = subprocess.run([git, "-c", "core.fsmonitor=false", "-C", str(root), "ls-files", "-z", *args],
                          capture_output=True, timeout=120, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    if done.returncode:
        raise RuntimeError(done.stderr.decode("utf-8", errors="replace").strip()[:300] or f"exit {done.returncode}")
    return [p for p in done.stdout.decode("utf-8", errors="replace").split("\0") if p]


def tracked_row(root: Path = ROOT, git: str | None = None) -> dict:
    start = time.monotonic()
    row = {"name": TRACKED_ROW, "kind": "tracked", "passed": None, "failed": None, "exit_code": None}

    def done(status: str, reason: str, **extra) -> dict:
        row.update(status=status, reason=reason, seconds=round(time.monotonic() - start, 2), **extra)
        return row

    if not _git_checkout(root):
        return done("SKIP", f"not a git checkout (no .git at or above {root})")
    git = git or shutil.which("git")
    if not git:
        return done("SKIP", "git is not on PATH, so what is tracked cannot be read")
    try:
        tracked = _ls_files(git, root, "--", "awbp")
        other = _ls_files(git, root, "--others", "--exclude-standard", "--directory")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        return done("CRASH", f"git ls-files failed: {exc}")
    fold = (lambda s: s.casefold()) if os.name == "nt" else (lambda s: s)
    tracked_set = {fold(p) for p in tracked}
    required, errors = required_files(root)
    missing = [p for p in required if fold(p) not in tracked_set]
    # Everything git reports as untracked and not ignored (folders collapsed), for the
    # owner's commit; informational, only `untracked` decides the row.
    untracked_all = [p for p in other if "__pycache__" not in p and not p.endswith((".pyc", ".pyo"))]
    extra = {"passed": len(required) - len(missing), "failed": len(missing) + len(errors),
             "untracked": missing, "untracked_all": untracked_all, "parse_errors": errors}
    if errors:
        return done("CRASH", f"could not read the imports of {len(errors)} file(s): {errors[0]}", **extra)
    if missing:
        shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
        return done("FAIL", f"{len(missing)} of {len(required)} required files are not tracked by git: {shown}",
                    **extra)
    return done("PASS", "", **extra)


# ── checkout top level ──────────────────────────────────────────────────────────
CHECKOUT_ROW = "checkout top level"


def top_level_entries(root: Path = ROOT) -> set[str]:
    try:
        return {p.name for p in root.iterdir()}
    except OSError:
        return set()


def checkout_row(before: set[str], root: Path = ROOT, seconds: float = 0.0) -> dict | None:
    """A FAIL row naming every top-level entry of the checkout that was not there when the run
    started; None when there is none (a clean run adds no row)."""
    new = sorted(top_level_entries(root) - before)
    if not new:
        return None
    return {"name": CHECKOUT_ROW, "kind": "checkout", "status": "FAIL", "passed": None, "failed": len(new),
            "seconds": round(seconds, 2), "exit_code": None, "new_entries": new,
            "reason": f"the run left {len(new)} new top-level entr{'y' if len(new) == 1 else 'ies'} in the checkout "
                      f"{root}: {', '.join(new)} (a suite or a process it started wrote there; find the writer, "
                      f"then remove the entry)"}


# ── portability ─────────────────────────────────────────────────────────────────
# Folder names with a space and non-ASCII letters: a checkout or a temp folder named like
# this must not change any verdict (a Polish user name, "Earned Green" cloned as is).
PORTABLE_PARTS = ("pört ł", "Earned Green ż")
PORTABLE_TEMP = "tmp ż"
PORTABLE_IGNORE = (".git", "node_modules", "__pycache__", "*.pyc", ".pytest_cache")


def portability_copy(root: Path, base: Path) -> Path:
    """Copy the checkout at `root` to <base>/pört ł/Earned Green ż, without .git,
    node_modules and bytecode, and return the copy."""
    dest = base.joinpath(*PORTABLE_PARTS)
    shutil.copytree(root, dest, ignore=shutil.ignore_patterns(*PORTABLE_IGNORE))
    return dest


def run_portability(root: Path, runner_args: list[str], parent: Path | None = None) -> int:
    """Run this runner, with `runner_args`, inside a portability copy of `root` and with
    TEMP/TMP/TMPDIR in a "tmp ż" folder beside it; the copy is removed afterwards.
    Returns the copied runner's exit code."""
    base = Path(tempfile.mkdtemp(prefix="eg-port-", dir=parent))
    try:
        copy = portability_copy(root, base)
        temp = base / PORTABLE_TEMP
        temp.mkdir()
        env = dict(os.environ, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
        print(f"run_all: portability copy {copy} (TEMP {temp})", flush=True)
        return subprocess.run([sys.executable, "-B", str(copy / "awbp" / "tests" / "run_all.py"), *runner_args],
                              cwd=base, env=env, stdin=subprocess.DEVNULL).returncode
    finally:
        if not _remove(base):
            print(f"run_all: could not remove the portability copy {base}", flush=True)


def hide_pytest(folder: Path) -> str:
    """A folder whose `pytest` package raises ModuleNotFoundError; returns PYTHONPATH with
    it first, so `import pytest` and `python -m pytest` both fail as if it were not installed."""
    package = folder / "pytest"
    package.mkdir(parents=True, exist_ok=True)
    body = "raise ModuleNotFoundError(\"No module named 'pytest'\", name='pytest')\n"
    for name in ("__init__.py", "__main__.py"):
        (package / name).write_text(body, encoding="utf-8")
    return os.pathsep.join(p for p in (str(folder), os.environ.get("PYTHONPATH", "")) if p)


# ── report ──────────────────────────────────────────────────────────────────────
def sort_rows(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (ORDER.index(r["status"]), -r["seconds"], r["name"]))


def _checks(row: dict) -> str:
    if row["passed"] is None and row["failed"] is None:
        return "-"
    if row["kind"] == "knowledge":
        return f"{row['failed']} problems" if row["failed"] is not None else "-"
    if row["kind"] == "tracked":
        return f"{row['failed']} untracked"
    if row["kind"] == "checkout":
        return f"{row['failed']} new entries"
    return f"{row['passed'] or 0} passed, {row['failed'] or 0} failed"


def describe(row: dict) -> str:
    text = f"{row['status']}  {row['name']}  ({row['seconds']:.1f}s)"
    if row.get("reason"):
        text += f"\n  {row['reason']}"
    if row.get("tail"):
        text += "\n" + "\n".join("  | " + line for line in row["tail"].splitlines())
    return text


def render(rows: list[dict], wall: float) -> str:
    rows = sort_rows(rows)
    width = max([len(r["name"]) for r in rows] + [5])
    lines = [f"{'status':<10} {'time':>8}  {'checks':<22} {'row':<{width}}  reason",
             f"{'-' * 10} {'-' * 8}  {'-' * 22} {'-' * width}  {'-' * 6}"]
    for r in rows:
        lines.append(f"{r['status']:<10} {r['seconds']:>7.1f}s  {_checks(r):<22} {r['name']:<{width}}  "
                     f"{(r.get('reason') or '')[:160]}")
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ORDER}
    suites = [r for r in rows if r["kind"] == "suite"]
    passed = sum(r["passed"] or 0 for r in suites)
    failed = sum(r["failed"] or 0 for r in suites)
    lines.append("")
    lines.append(f"TOTAL {len(rows)} rows: " + ", ".join(f"{counts[s]} {s}" for s in ORDER if counts[s])
                 + f"; suite checks {passed} passed, {failed} failed; wall {wall:.1f}s")
    ok = bool(rows) and all(r["status"] in OK_STATUSES for r in rows)
    lines.append("RESULT: " + ("PASSED" if ok else "FAILED")
                 + ("" if rows else " (no rows matched)"))
    skipped = [r for r in rows if r["status"] == "SKIP"]
    if skipped:
        lines.append("\nSkipped (allowed, listed with the reason):")
        lines.extend(f"  {r['name']}: {r['reason']}" for r in skipped)
    bad = [r for r in rows if r["status"] not in OK_STATUSES]
    if bad:
        lines.append("\nNot passing:")
        for r in bad:
            lines.append(describe(r))
    left = [r for r in rows if r.get("sandbox_left")]
    if left:
        lines.append("\nSandboxes that could not be removed (a process may still hold them):")
        lines.extend(f"  {r['name']}: {r['sandbox_left']}" for r in left)
    return "\n".join(lines)


def _matches(name: str, pattern: str | None) -> bool:
    if not pattern:
        return True
    if any(ch in pattern for ch in "*?["):
        return fnmatch.fnmatch(name.casefold(), pattern.casefold())
    return pattern.casefold() in name.casefold()


def timeout_from_env(default: float = DEFAULT_TIMEOUT) -> float:
    try:
        return float(os.environ.get(TIMEOUT_ENV, "") or default)
    except ValueError:
        return default


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8),
                    help="suites run at once (default: CPU count, at most 8)")
    ap.add_argument("--json", type=Path, metavar="PATH", help="also write the rows and totals as JSON here")
    ap.add_argument("--only", metavar="PATTERN", help="run only rows whose name matches (glob or substring)")
    ap.add_argument("--timeout", type=float, default=timeout_from_env(),
                    help=f"seconds before a suite is killed (default {DEFAULT_TIMEOUT}, or ${TIMEOUT_ENV})")
    ap.add_argument("--no-knowledge", action="store_true", help="leave out the 'awbp knowledge check' row")
    ap.add_argument("--no-tracked", action="store_true", help="leave out the tracked-files row")
    ap.add_argument("--portability-copy", nargs="?", const="", metavar="DIR",
                    help="run everything in a copy of this checkout under a path with spaces and non-ASCII "
                         "letters (in DIR, default the temp folder), then remove it")
    ap.add_argument("--hide-pytest", action="store_true", help="make pytest unimportable for every suite")
    ap.add_argument("--tests-dir", type=Path, default=TESTS, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.jobs < 1:
        ap.error("--jobs must be at least 1")
    before = top_level_entries()
    if args.portability_copy is not None:
        if args.tests_dir != TESTS:
            ap.error("--portability-copy runs the checkout's own suites; it does not take --tests-dir")
        forward = ["--jobs", str(args.jobs), "--timeout", f"{args.timeout:g}"]
        forward += ["--only", args.only] if args.only else []
        forward += ["--json", str(args.json.resolve())] if args.json else []
        forward += [flag for flag, on in (("--no-knowledge", args.no_knowledge), ("--no-tracked", args.no_tracked),
                                          ("--hide-pytest", args.hide_pytest)) if on]
        parent = Path(args.portability_copy).resolve() if args.portability_copy else None
        code = run_portability(ROOT, forward, parent)
        stray = checkout_row(before)
        if stray:
            print(f"\n{describe(stray)}\nRESULT: FAILED", flush=True)
            return 1
        return code

    suites = [p for p in sorted(args.tests_dir.resolve().glob("test_*.py")) if _matches(p.name, args.only)]
    # Largest files first: the slowest suites start early and the wall time shrinks.
    suites.sort(key=lambda p: -p.stat().st_size)
    extras = []
    if not args.no_knowledge and _matches(KNOWLEDGE_ROW, args.only):
        extras.append("knowledge")
    if not args.no_tracked and _matches(TRACKED_ROW, args.only):
        extras.append("tracked")
    total = len(suites) + len(extras)
    started = _dt.datetime.now(_dt.timezone.utc)
    print(f"run_all: {len(suites)} suite(s) + {len(extras)} extra row(s), {args.jobs} at a time, "
          f"timeout {args.timeout:g}s, {sys.executable}, checkout {ROOT}", flush=True)

    workdir = Path(tempfile.mkdtemp(prefix="eg-run-all-"))
    if args.hide_pytest:
        os.environ["PYTHONPATH"] = hide_pytest(workdir / "no-pytest")
        print("run_all: pytest is hidden from every suite (--hide-pytest)", flush=True)
    rows: list[dict] = []
    wall_start = time.monotonic()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futures = {pool.submit(run_suite, p, args.timeout, None, workdir): p.name for p in suites}
            if "knowledge" in extras:
                futures[pool.submit(knowledge_row, args.timeout, workdir)] = KNOWLEDGE_ROW
            if "tracked" in extras:
                futures[pool.submit(tracked_row, ROOT)] = TRACKED_ROW
            for future in concurrent.futures.as_completed(futures):
                try:
                    row = future.result()
                except Exception as exc:  # the runner itself failed on this row: never a pass
                    row = {"name": futures[future], "kind": "suite", "status": "CRASH", "passed": None,
                           "failed": None, "seconds": 0.0, "exit_code": None,
                           "reason": f"runner error: {type(exc).__name__}: {exc}"}
                rows.append(row)
                print(f"  [{len(rows):>{len(str(total))}}/{total}] {row['status']:<10} {row['seconds']:>7.1f}s  "
                      f"{row['name']}", flush=True)
    except KeyboardInterrupt:
        with _RUNNING_LOCK:
            for proc in list(_RUNNING):
                _kill_tree(proc)
        raise
    finally:
        _remove(workdir)
    wall = time.monotonic() - wall_start
    stray = checkout_row(before, seconds=wall)
    if stray:
        rows.append(stray)

    print()
    print(render(rows, wall))
    ok = bool(rows) and all(r["status"] in OK_STATUSES for r in rows)
    if args.json:
        counts = {s: sum(1 for r in rows if r["status"] == s) for s in ORDER}
        suite_rows = [r for r in rows if r["kind"] == "suite"]
        payload = {
            "schema_version": 1, "runner": "awbp/tests/run_all.py", "contract": "C4",
            "started_at": started.isoformat(timespec="seconds"), "seconds": round(wall, 2),
            "python": sys.version.split()[0], "platform": sys.platform, "jobs": args.jobs,
            "timeout": args.timeout, "only": args.only, "root": "<earned-green>", "temp": "<temp>",
            "hide_pytest": args.hide_pytest, "ok": ok,
            "totals": {"rows": len(rows), "by_status": counts,
                       "suite_checks_passed": sum(r["passed"] or 0 for r in suite_rows),
                       "suite_checks_failed": sum(r["failed"] or 0 for r in suite_rows)},
            # Portable: rows carry suites' output tails, and the report may be kept as evidence.
            "rows": json.loads(portable_text(json.dumps(sort_rows(rows), ensure_ascii=False), ROOT)),
        }
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
