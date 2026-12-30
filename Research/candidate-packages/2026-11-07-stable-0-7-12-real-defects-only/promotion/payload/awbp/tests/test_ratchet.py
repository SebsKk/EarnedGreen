#!/usr/bin/env python3
"""Tests for the ratchet (only new problems fail): the security baseline the route, body and cross tenant
templates subtract (awbp/templates/security/eg_route_inventory.py, enforce_baseline) and the known failing tests
plugin and command helper (awbp/templates/ci/eg_known_failures.py).

    python -B awbp/tests/test_ratchet.py

Design: workstreams/2026-10-03-review-and-security/artifacts/ratchet-design.md, items 1 and 2.

Every scenario runs on copies in a temporary folder, each a git repository so the files are found at its root.
The security scenarios run the shipped templates against the FastAPI fixture app (awbp/tests/fixtures/ci_templates)
with faults put in; the plugin scenarios run pytest on a small generated suite. Then each rule is proved by
putting its bug back into a copy of the template (bug-backs): the named scenario must turn red, so a check that
always passes cannot hide here.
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
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
TEMPLATES = AWBP / "templates"
FIX = TESTS / "fixtures" / "ci_templates"
CLI = AWBP / "ci_templates.py"
INVENTORY = TEMPLATES / "security" / "eg_route_inventory.py"
PLUGIN = TEMPLATES / "ci" / "eg_known_failures.py"
PY = sys.executable

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
# The scenarios run as on a developer machine: no CI markers, no override of where the files are.
_DROP = {"CI", "GITHUB_ACTIONS", "EG_SECURITY_BASELINE", "EG_SECURITY_BASELINE_WRITE", "EG_KNOWN_FAILURES",
         "PYTEST_ADDOPTS"}
ENV = {k: v for k, v in os.environ.items() if k not in _DROP}
ENV.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def run(cmd: list[str], cwd: Path, env: dict | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env or ENV, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)


def git_init(folder: Path) -> None:
    out = run(["git", "init", "-q"], cwd=folder)
    if out.returncode != 0:
        raise RuntimeError(out.stderr)


def mutate(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"mutation anchor not found in {path.name}: {old[:70]!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def _have_fastapi() -> str | None:
    code = ("import importlib.util as u, sys; miss=[m for m in ('fastapi','httpx','pytest','pydantic') "
            "if u.find_spec(m) is None]; print(','.join(miss)); sys.exit(1 if miss else 0)")
    probe = run([PY, "-B", "-c", code], cwd=TESTS)
    return None if probe.returncode == 0 else (probe.stdout.strip() or probe.stderr.strip()[-200:])


# ------------------------------------------------------------------ security baseline

APP = "app/main.py"
BASELINE = ".earned-green/security-baseline.json"
NO_ADMIN_AUTH = ('admin = APIRouter(dependencies=[Depends(require_role("ADMIN"))])', "admin = APIRouter()")
UNTYPED = [("async def import_notes(body: ImportIn,", "async def import_notes(body: dict,"),
           ("len(body.titles)", "len(body)")]
DELETE_ROUTE = ("\n\n@admin.get(\"/admin/export\")",
                '\n\n@app.delete("/notes/{note_id}")\nasync def delete_note(note_id: int, '
                'user: dict = Depends(get_current_user)):\n    NOTES.pop(note_id, None)\n'
                '    return {}\n\n\n@admin.get("/admin/export")')
NEW_OPEN_ROUTE = ("\n\n@admin.get(\"/admin/export\")",
                  '\n\n@app.get("/debug/dump")\nasync def dump():\n    return list(NOTES.values())'
                  '\n\n\n@admin.get("/admin/export")')
KNOWN = [("unauthenticated_route", "GET /admin/export"), ("untyped_body", "POST /notes/import body body"),
         ("uncovered_id_route", "DELETE /notes/{note_id}")]


def _copy(tmp: Path, name: str, inventory: Path, faults: bool, cross_tenant: Path | None = None) -> Path:
    """The fixed fixture app with the templates installed, `inventory` as its eg_route_inventory.py (and
    `cross_tenant`, when given, as its test_cross_tenant.py), a git repo; with `faults`, the three known problems
    put in (an open admin route, an untyped body, an id route without a cross tenant case)."""
    dest = tmp / name
    shutil.copytree(FIX / "fastapi_fixed", dest)
    out = run([PY, "-B", str(CLI), "--target", str(dest), "--only", "T2,T4"], cwd=dest)
    if out.returncode != 0:
        raise RuntimeError(out.stderr)
    shutil.copy2(inventory, dest / "tests/security/eg_route_inventory.py")
    if cross_tenant is not None:
        shutil.copy2(cross_tenant, dest / "tests/security/test_cross_tenant.py")
    git_init(dest)
    if faults:
        mutate(dest / APP, *NO_ADMIN_AUTH)
        for old, new in UNTYPED:
            mutate(dest / APP, old, new)
        mutate(dest / APP, *DELETE_ROUTE)
    return dest


def _pytest(repo: Path, **env: str) -> subprocess.CompletedProcess:
    return run([PY, "-B", "-m", "pytest", "-q", "-rA", "--tb=short", "-p", "no:cacheprovider", "tests/security"],
               cwd=repo, env={**ENV, **env})


def _baseline(entries: list[tuple[str, str]], filled: bool = True, **top) -> str:
    data = {"schema_version": 1, "created": "2026-10-09", "note": "test",
            "entries": [{"kind": k, "key": key, "ledger_id": "F-900" if filled else "", "owner": "Owner" if filled
                         else "", "reason": "known on the day of setup" if filled else ""} for k, key in entries]}
    data.update(top)
    return json.dumps(data, indent=1) + "\n"


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _red(out: subprocess.CompletedProcess) -> bool:
    return out.returncode == 1 and re.search(r"\b\d+ failed\b", out.stdout) is not None


def security_scenarios(tmp: Path, inventory: Path,
                       groups: set[str] = frozenset({"chain", "fixed", "malformed", "warn"}),
                       cross_tenant: Path | None = None) -> dict[str, tuple[bool, str]]:
    """Named scenario -> (held, detail). Every scenario holds on the shipped template. `groups` picks the
    independent chains to run (a bug-back runs only the chain holding its scenario)."""
    res: dict[str, tuple[bool, str]] = {}

    def faulty(name: str) -> Path:
        return _copy(tmp, name, inventory, faults=True, cross_tenant=cross_tenant)

    def tail(out: subprocess.CompletedProcess) -> str:
        return out.stdout[-1800:] + out.stderr[-500:]

    if "chain" in groups:
        _chain(res, faulty, tail)
    if "fixed" in groups:
        _fixed(res, faulty, tail)
    if "malformed" in groups:
        _malformed(res, tmp, inventory, tail)
    if "warn" in groups:
        _warn(res, faulty, tail)
    return res


WARN_FLAG = ("UNCOVERED_ID_ROUTES_FAIL = True", "UNCOVERED_ID_ROUTES_FAIL = False")
GONE_ID_ROUTE = ("uncovered_id_route", "GET /gone/{gone_id}")


def _warn(res, faulty, tail) -> None:
    """Owner ruling 2026-10-09: with UNCOVERED_ID_ROUTES_FAIL False an uncovered id route warns and passes; the
    same ratchet still runs (counts printed), a malformed baseline still fails, a route with no login still fails."""
    repo = faulty("warn_mode")
    mutate(repo / "tests/security/eg_security_config.py", *WARN_FLAG)
    # the open admin route and the untyped body are known; the uncovered DELETE id route is new, and a
    # baseline entry for an id route that no longer exists is fixed
    _write(repo, BASELINE, _baseline(KNOWN[:2] + [GONE_ID_ROUTE]))
    out = _pytest(repo, GITHUB_ACTIONS="true")
    res["warn: new uncovered id route warns and passes"] = (
        out.returncode == 0 and "::warning title=Earned Green baseline::uncovered_id_route: 1 new, 1 fixed"
        in out.stdout and "DELETE /notes/{note_id}" in out.stdout and "GET /gone/{gone_id}" in out.stdout
        and "UserWarning" in out.stdout, tail(out))
    _write(repo, BASELINE, _baseline(KNOWN[:2], schema_version=2))
    out = _pytest(repo)
    res["warn: malformed baseline still fails"] = (
        _red(out) and "is malformed" in out.stdout
        and "FAILED tests/security/test_cross_tenant.py::test_every_id_route_has_a_cross_tenant_case" in out.stdout,
        tail(out))
    _write(repo, BASELINE, _baseline(KNOWN[:2]))
    mutate(repo / APP, *NEW_OPEN_ROUTE)
    out = _pytest(repo)
    res["warn: route without login still fails"] = (
        _red(out) and "GET /debug/dump" in out.stdout and "routes without auth:" in out.stdout
        and re.search(r"\b1 failed\b", out.stdout) is not None, tail(out))


def _chain(res, faulty, tail) -> None:
    # 1. No baseline file: the three known problems are new and fail, each named (behaviour before the ratchet).
    repo = faulty("no_baseline")
    out = _pytest(repo)
    res["no baseline: every finding fails"] = (
        _red(out) and all(k in out.stdout for _kind, k in KNOWN[:1]) and "POST /notes/import: body parameter 'body'"
        in out.stdout and "DELETE /notes/{note_id}" in out.stdout and "Earned Green baseline" not in out.stdout,
        tail(out))

    # 2. The writer: from the findings, empty owner fields; the checks pass in write mode.
    out = _pytest(repo, EG_SECURITY_BASELINE_WRITE="1")
    data = json.loads((repo / BASELINE).read_text(encoding="utf-8")) if (repo / BASELINE).is_file() else {}
    got = sorted((e["kind"], e["key"]) for e in data.get("entries", []))
    res["writer: writes exactly the current findings, fields left empty"] = (
        out.returncode == 0 and got == sorted(KNOWN) and all(e["ledger_id"] == e["owner"] == e["reason"] == ""
                                                             for e in data["entries"])
        and data["schema_version"] == 1 and re.match(r"^\d{4}-\d{2}-\d{2}$", data.get("created") or "") is not None,
        tail(out) + json.dumps(data)[:600])

    # 3. Unfilled entries fail (a person must fill ledger id, owner, reason).
    out = _pytest(repo)
    res["unfilled entries fail"] = (_red(out) and "fill ledger_id, owner, reason" in out.stdout, tail(out))

    # 4. Strict writer refuses to leave an entry unfilled and writes nothing.
    before = (repo / BASELINE).read_bytes()
    out = _pytest(repo, EG_SECURITY_BASELINE_WRITE="strict")
    res["strict writer refuses unfilled entries"] = (
        _red(out) and "strict:" in out.stdout and (repo / BASELINE).read_bytes() == before, tail(out))

    # 5. Filled: known problems pass, and the count of known open problems is printed.
    _write(repo, BASELINE, _baseline(KNOWN))
    out = _pytest(repo)
    res["known problems pass, count printed"] = (
        out.returncode == 0 and out.stdout.count("1 known problem(s) still open") == 3 and "F-900" in out.stdout,
        tail(out))

    # 6. The strict writer carries filled fields over and then succeeds.
    out = _pytest(repo, EG_SECURITY_BASELINE_WRITE="strict")
    data = json.loads((repo / BASELINE).read_text(encoding="utf-8"))
    res["strict writer keeps filled fields"] = (
        out.returncode == 0 and all(e["ledger_id"] == "F-900" and e["owner"] == "Owner" for e in data["entries"])
        and len(data["entries"]) == 3, tail(out))

    # 7. A new problem fails even with a baseline; known ones are not reported as new.
    _write(repo, BASELINE, _baseline(KNOWN))
    mutate(repo / APP, *NEW_OPEN_ROUTE)
    out = _pytest(repo)
    res["new finding fails"] = (
        _red(out) and "GET /debug/dump" in out.stdout and "routes without auth:" in out.stdout
        and "GET /admin/export (" not in out.stdout, tail(out))

    # 11. The writer refuses to run under CI.
    out = _pytest(repo, EG_SECURITY_BASELINE_WRITE="1", CI="true")
    res["writer refused under CI"] = (_red(out) and "never in CI" in out.stdout, tail(out))


def _fixed(res, faulty, tail) -> None:
    # 8. A baseline entry that no longer occurs is a notice ("fixed: remove this entry"), not a failure: the person who
    # fixed the problem broke nothing (FabrikamPortal 4b7278da, three fixed routes). The notice stays until it is removed.
    fixed = faulty("fixed_entry")
    mutate(fixed / APP, NO_ADMIN_AUTH[1], NO_ADMIN_AUTH[0])
    _write(fixed, BASELINE, _baseline(KNOWN))
    out = _pytest(fixed)
    res["fixed entry is a notice, not a failure"] = (
        out.returncode == 0 and "fixed: remove this entry" in out.stdout and "unauthenticated_route GET /admin/export"
        in out.stdout, tail(out))
    out = _pytest(fixed, GITHUB_ACTIONS="true")
    res["fixed entry under Actions is a ::notice"] = (
        out.returncode == 0 and "::notice title=Earned Green baseline::fixed: remove this entry" in out.stdout, tail(out))
    mutate(fixed / APP, NO_ADMIN_AUTH[0], NO_ADMIN_AUTH[1])
    _write(fixed, BASELINE, _baseline(KNOWN[1:]))
    out = _pytest(fixed)
    res["a fixed entry beside a new problem: the new problem still fails"] = (
        _red(out) and "GET /admin/export" in out.stdout, tail(out))
    mutate(fixed / APP, NO_ADMIN_AUTH[1], NO_ADMIN_AUTH[0])
    _write(fixed, BASELINE, _baseline(KNOWN[1:]))
    out = _pytest(fixed)
    res["fixed entry removed: green and silent"] = (
        out.returncode == 0 and "fixed: remove this entry" not in out.stdout, tail(out))



def _malformed(res, tmp, inventory, tail) -> None:
    # 9. A malformed baseline fails, also on the fixed app with no finding at all.
    clean = _copy(tmp, "malformed", inventory, faults=False)
    bad = {"not json": "{ nope", "wrong schema": _baseline([], schema_version=2),
           "unknown kind": _baseline([("sql", "x")]), "unknown top field": _baseline([], extra=1),
           "entry field missing": json.dumps({"schema_version": 1, "created": None, "entries": [
               {"kind": "untyped_body", "key": "POST /x body b", "owner": "o", "reason": "r"}]}),
           "duplicate": _baseline([KNOWN[0], KNOWN[0]])}
    for label, text in bad.items():
        _write(clean, BASELINE, text)
        out = _pytest(clean)
        res[f"malformed baseline fails ({label})"] = (_red(out) and "is malformed" in out.stdout, tail(out))

    # 10. The empty baseline setup writes passes the clean app and prints zero open.
    shutil.copy2(TEMPLATES / "config" / "security-baseline.json", clean / BASELINE)
    out = _pytest(clean)
    res["setup's empty baseline passes a clean app"] = (
        out.returncode == 0 and "0 known problem(s) still open" in out.stdout, tail(out))


SECURITY_BUGBACKS = [   # (label, scenario that must turn red, its chain, anchor, mutation)
    ("every finding treated as known", "new finding fails", "chain",
     "new = [message for key, message in findings if key not in known]", "new = []"),
    ("fixed entries ignored", "fixed entry is a notice, not a failure", "fixed", "fixed = sorted(known - found_keys)", "fixed = []"),
    ("a fixed entry fails again", "fixed entry is a notice, not a failure", "fixed",
     "    if gone and not warn_only:\n        _say(gone, capsys)\n    elif gone:\n        problems.append(gone)\n",
     "    if gone:\n        problems.append(gone)\n"),
    ("malformed baseline read as empty", "malformed baseline fails (wrong schema)", "malformed",
     '        pytest.fail(f"the security baseline {path} is malformed, so no check can rely on it: {exc}", '
     'pytrace=False)', "        baseline = None"),
    ("strict writer writes unfilled entries", "strict writer refuses unfilled entries", "chain", "    if strict and unfilled:",
     "    if False:"),
    ("unfilled entries accepted", "unfilled entries fail", "chain", "    if require_filled and unfilled:", "    if False:"),
    ("warn mode fails like fail mode", "warn: new uncovered id route warns and passes", "warn",
     "    if problems and warn_only:", "    if False:"),
    ("warn mode on for every check", "warn: route without login still fails", "warn",
     "start: Any = None, warn_only: bool = False)", "start: Any = None, warn_only: bool = True)"),
    ("malformed baseline read as empty in warn mode", "warn: malformed baseline still fails", "warn",
     '        pytest.fail(f"the security baseline {path} is malformed, so no check can rely on it: {exc}", '
     'pytrace=False)', "        baseline = None"),
    ("uncovered id routes skipped when the flag is off (the old behaviour)",
     "warn: new uncovered id route warns and passes", "warn",
     '    inv.enforce_baseline("uncovered_id_route",', '    if cfg.UNCOVERED_ID_ROUTES_FAIL: inv.enforce_baseline("uncovered_id_route",',
     "cross_tenant"),
]
CROSS_TENANT = TEMPLATES / "security" / "test_cross_tenant.py"


def test_security(tmp: Path) -> None:
    missing = _have_fastapi()
    if missing:
        SKIPS.append(f"not importable here ({missing}): the security baseline scenarios were not run")
        return
    def shipped(group):
        area = tmp / f"shipped_{group}"
        area.mkdir()
        return security_scenarios(area, INVENTORY, {group})

    def one(case):
        label, scenario, group, old, new, *target = case
        area = tmp / ("bb_" + re.sub(r"\W+", "_", label))
        area.mkdir()
        if target == ["cross_tenant"]:
            copy = area / "test_cross_tenant.py"
            shutil.copy2(CROSS_TENANT, copy)
            mutate(copy, old, new)
            return label, scenario, security_scenarios(area, INVENTORY, {group}, cross_tenant=copy)
        copy = area / "eg_route_inventory.py"
        shutil.copy2(INVENTORY, copy)
        mutate(copy, old, new)
        return label, scenario, security_scenarios(area, copy, {group})

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        chains = [pool.submit(shipped, g) for g in ("chain", "fixed", "malformed", "warn")]
        bugbacks = [pool.submit(one, case) for case in SECURITY_BUGBACKS]
    for future in chains:
        for name, (held, detail) in future.result().items():
            check(f"security: {name}", held, detail)
    for label, scenario, res in (f.result() for f in bugbacks):
        check(f"security bug-back caught: {label} turns '{scenario}' red", not res[scenario][0], res[scenario][1])


# ------------------------------------------------------------------ known failing tests plugin

SUITE = '''import pytest


def test_ok():
    assert True


def test_old():
    assert 1 == 2, "fails on master"


@pytest.mark.parametrize("n", [1, 2])
def test_param(n):
    assert n == 1
'''
LIST = ".earned-green/known-failing-tests.txt"
OLD = "tests/test_suite.py::test_old"
PARAM = "tests/test_suite.py::test_param[2]"


def _suite(tmp: Path, name: str, plugin: Path) -> Path:
    repo = tmp / name
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_suite.py").write_text(SUITE, encoding="utf-8", newline="\n")
    (repo / "pytest.ini").write_text("[pytest]\n", encoding="utf-8", newline="\n")
    (repo / ".earned-green" / "ci").mkdir(parents=True)
    shutil.copy2(plugin, repo / ".earned-green" / "ci" / "eg_known_failures.py")
    git_init(repo)
    return repo


def _plug(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    pythonpath = os.pathsep.join(p for p in (str(repo / ".earned-green" / "ci"), ENV.get("PYTHONPATH", "")) if p)
    return run([PY, "-B", "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "-p", "eg_known_failures", *args],
               cwd=repo, env={**ENV, "PYTHONPATH": pythonpath, **env})


def _cmd(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    return run([PY, "-B", str(repo / ".earned-green" / "ci" / "eg_known_failures.py"), *args], cwd=repo,
               env={**ENV, **env})


def _line(test_id: str, filled: bool = True) -> str:
    return f"{test_id} | F-901 | Owner | fails on master since the refactor\n" if filled else f"{test_id} | TODO | TODO | TODO\n"


FAIL_CMD = [PY, "-c", "import sys; sys.exit(3)"]
PASS_CMD = [PY, "-c", "pass"]


def plugin_scenarios(tmp: Path, plugin: Path) -> dict[str, tuple[bool, str]]:
    res: dict[str, tuple[bool, str]] = {}

    def tail(out):
        return out.stdout[-1500:] + out.stderr[-500:]

    repo = _suite(tmp, "suite", plugin)
    out = _plug(repo)
    res["no list: old failures fail"] = (out.returncode == 1 and "2 failed" in out.stdout, tail(out))

    out = _plug(repo, "--eg-record-known-failures")
    text = (repo / LIST).read_text(encoding="utf-8") if (repo / LIST).is_file() else ""
    res["recorder appends failing tests with TODO fields"] = (
        _line(OLD, False) in text and _line(PARAM, False) in text and "test_ok" not in text, tail(out) + text)

    out = _plug(repo)
    res["unfilled entries fail"] = (out.returncode == 4 and "fill ledger id, owner, reason" in out.stdout + out.stderr,
                                    tail(out))

    _write(repo, LIST, "# known\n" + _line(OLD) + _line(PARAM))
    out = _plug(repo)
    res["listed failures are expected, count printed"] = (
        out.returncode == 0 and "2 xfailed" in out.stdout and "2 known failing test(s) still failing, 2 listed"
        in out.stdout, tail(out))

    new = _suite(tmp, "new_failure", plugin)
    _write(new, LIST, _line(OLD) + _line(PARAM))
    with open(new / "tests" / "test_suite.py", "a", encoding="utf-8", newline="\n") as handle:
        handle.write("\n\ndef test_new():\n    assert False, 'new failure'\n")
    out = _plug(new)
    res["new failure fails"] = (out.returncode == 1 and "FAILED tests/test_suite.py::test_new" in out.stdout,
                                tail(out))

    fixed = _suite(tmp, "fixed", plugin)
    _write(fixed, LIST, _line(OLD) + _line(PARAM))
    mutate(fixed / "tests" / "test_suite.py", 'assert 1 == 2, "fails on master"', "assert True")
    out = _plug(fixed)
    res["strict xfail: a listed test that passes fails with fixed: remove it"] = (
        out.returncode == 1 and "fixed: remove it" in out.stdout and OLD in out.stdout, tail(out))

    gone = _suite(tmp, "gone", plugin)
    _write(gone, LIST, _line(OLD) + _line(PARAM) + _line("tests/test_suite.py::test_gone"))
    out = _plug(gone)
    res["a listed id that does not exist fails"] = (
        out.returncode == 1 and "test_gone does not exist" in out.stdout, tail(out))
    _write(gone, LIST, _line(OLD) + _line(PARAM) + _line("tests/test_removed.py::test_x"))
    out = _plug(gone)
    res["a listed id in a removed file fails"] = (out.returncode == 1 and "no such file" in out.stdout, tail(out))
    _write(gone, LIST, _line(OLD) + _line(PARAM) + _line("tests/test_suite.py::test_gone"))
    out = _plug(gone, "tests/test_suite.py::test_ok")
    res["one test named on the command line: other ids of its file are not judged"] = (
        out.returncode == 0 and "1 passed" in out.stdout, tail(out))

    bad = _suite(tmp, "malformed", plugin)
    for label, text in (("two fields", f"{OLD} | F-1\n"), ("duplicate", _line(OLD) + _line(OLD))):
        _write(bad, LIST, text)
        out = _plug(bad)
        res[f"malformed list fails ({label})"] = (out.returncode == 4 and "is malformed" in out.stdout + out.stderr,
                                                   tail(out))

    out = _plug(repo, "--eg-record-known-failures", CI="true")
    res["recorder refused under CI"] = (out.returncode == 4 and "never in CI" in out.stdout + out.stderr, tail(out))

    # command loop
    cmds = _suite(tmp, "commands", plugin)
    _write(cmds, LIST, _line("cmd:e2e") + _line("cmd:lint"))
    out = _cmd(cmds, "run", "e2e", "--", *FAIL_CMD)
    res["command: listed and failing is expected"] = (out.returncode == 0 and "failed as known" in out.stdout, tail(out))
    out = _cmd(cmds, "run", "e2e", "--", *PASS_CMD)
    res["command: listed and passing fails with fixed: remove it"] = (
        out.returncode == 1 and "fixed: remove it" in out.stdout, tail(out))
    out = _cmd(cmds, "run", "unit", "--", *FAIL_CMD)
    res["command: not listed keeps its own exit code"] = (out.returncode == 3, tail(out))
    out = _cmd(cmds, "check-commands", "e2e", "unit")
    res["command: a listed name the loop no longer has fails"] = (
        out.returncode == 1 and "cmd:lint names no command" in out.stdout
        and "2 known failing command(s) listed" in out.stdout, tail(out))
    out = _cmd(cmds, "check-commands", "e2e", "lint", "unit")
    res["command: every listed name present passes"] = (out.returncode == 0, tail(out))
    out = _cmd(cmds, "run", "--record", "unit", "--", *FAIL_CMD)
    text = (cmds / LIST).read_text(encoding="utf-8")
    res["command: --record appends a failing unlisted command"] = (
        out.returncode == 3 and _line("cmd:unit", False) in text, tail(out) + text)
    # the pytest plugin ignores cmd: lines, and the command helper ignores test ids
    _write(cmds, LIST, _line(OLD) + _line(PARAM) + _line("cmd:e2e"))
    out = _plug(cmds)
    res["plugin ignores cmd: entries"] = (out.returncode == 0 and "2 listed" in out.stdout, tail(out))
    return res


PLUGIN_BUGBACKS = [
    ("xfail not strict", "strict xfail: a listed test that passes fails with fixed: remove it",
     "                strict=True,", "                strict=False,"),
    ("missing ids never fail the run", "a listed id that does not exist fails",
     "    if state[\"missing\"] and session.exitstatus == 0:", "    if False:"),
    ("malformed lines skipped", "malformed list fails (two fields)",
     "            problems.append(f\"line {number}: expected", "            pass  # problems.append(f\"line {number}: expected"),
    ("passing listed command accepted", "command: listed and passing fails with fixed: remove it",
     "    if code == 0:\n        print(error(f\"fixed: remove it.", "    if False:\n        print(error(f\"fixed: remove it."),
]


def test_plugin(tmp: Path) -> None:
    probe = run([PY, "-B", "-c", "import pytest"], cwd=TESTS)
    if probe.returncode != 0:
        SKIPS.append("pytest is not importable here: the known failing tests plugin scenarios were not run")
        return
    for name, (held, detail) in plugin_scenarios(tmp / "shipped", PLUGIN).items():
        check(f"known failures: {name}", held, detail)

    def one(case):
        label, scenario, old, new = case
        area = tmp / ("bb_" + re.sub(r"\W+", "_", label))
        area.mkdir()
        copy = area / "eg_known_failures.py"
        shutil.copy2(PLUGIN, copy)
        mutate(copy, old, new)
        return label, scenario, plugin_scenarios(area, copy)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for label, scenario, res in pool.map(one, PLUGIN_BUGBACKS):
            check(f"known failures bug-back caught: {label} turns '{scenario}' red", not res[scenario][0],
                  res[scenario][1])


# ------------------------------------------------------------------ setup and documentation

def test_setup_and_docs(tmp: Path) -> None:
    import repo_setup as R
    plan = R.plan({"target_path": str(tmp / "x"), "files": [
        {"path": "requirements.txt", "content": "fastapi\n"}], "git": {"state": "none"}}, no_hooks=True)
    rows = {r["path"]: r for r in plan["files"]}
    for path in (R.SECURITY_BASELINE_PATH, R.KNOWN_FAILING_PATH, R.KNOWN_FAILURES_PLUGIN_PATH):
        check(f"setup plans {path} for a FastAPI project", rows.get(path, {}).get("action") == "create", sorted(rows))
    check("the two lists are the repository's (config group), the plugin a CI file",
          rows[R.SECURITY_BASELINE_PATH]["group"] == rows[R.KNOWN_FAILING_PATH]["group"] == "config"
          and rows[R.KNOWN_FAILURES_PLUGIN_PATH]["group"] == "ci")
    check("setup ships the plugin's environment gap rule next to it, a CI file it owns",
          rows.get(R.ENVIRONMENT_GAPS_PATH, {}).get("action") == "create"
          and rows[R.ENVIRONMENT_GAPS_PATH]["group"] == "ci"
          and R.ENVIRONMENT_GAPS_PATH.rsplit("/", 1)[0] == R.KNOWN_FAILURES_PLUGIN_PATH.rsplit("/", 1)[0], sorted(rows))
    check("setup's notes give the writer and the recorder command",
          any("EG_SECURITY_BASELINE_WRITE=1 python -m pytest -q tests/security" in n for n in plan["notes"])
          and any("--eg-record-known-failures" in n for n in plan["notes"]), plan["notes"])
    # an edited list is the repository's: no row, never refreshed, never a conflict
    edited = R.plan({"target_path": str(tmp / "x"), "files": [
        {"path": "requirements.txt", "content": "fastapi\n"},
        {"path": R.SECURITY_BASELINE_PATH, "content": _baseline(KNOWN)},
        {"path": R.KNOWN_FAILING_PATH, "content": _line(OLD)}], "git": {"state": "none"}}, no_hooks=True)
    paths = {r["path"] for r in edited["files"]}
    check("an edited baseline and list are kept: no row, a note",
          R.SECURITY_BASELINE_PATH not in paths and R.KNOWN_FAILING_PATH not in paths
          and sum("is this repository's own file" in n for n in edited["notes"]) == 2, edited["notes"])
    node = R.plan({"target_path": str(tmp / "x"), "files": [
        {"path": "package.json", "content": '{"scripts": {"test": "jest"}}'}], "git": {"state": "none"}}, no_hooks=True)
    node_rows = {r["path"] for r in node["files"]}
    check("a Node project gets the list and the helper, no security baseline",
          R.KNOWN_FAILING_PATH in node_rows and R.KNOWN_FAILURES_PLUGIN_PATH in node_rows
          and R.SECURITY_BASELINE_PATH not in node_rows, sorted(node_rows))
    plain = R.plan({"target_path": str(tmp / "x"), "files": [], "git": {"state": "none"}}, no_hooks=True)
    check("a repository with no Python or Node project gets none of the ratchet files",
          not ({R.SECURITY_BASELINE_PATH, R.KNOWN_FAILING_PATH, R.KNOWN_FAILURES_PLUGIN_PATH}
               & {r["path"] for r in plain["files"]}))
    # the shipped empty baseline is valid and its note matches the writer's
    sys.path.insert(0, str(TEMPLATES / "security"))
    try:
        import eg_route_inventory as inv
    finally:
        sys.path.pop(0)
    shipped = TEMPLATES / "config" / "security-baseline.json"
    check("the shipped empty baseline loads as an empty baseline", inv.load_baseline(shipped) == {})
    check("the shipped baseline's note is the writer's note",
          json.loads(shipped.read_text(encoding="utf-8"))["note"] == inv.BASELINE_NOTE)
    caller = (TEMPLATES / "ci" / "eg-ci.yml").read_text(encoding="utf-8")
    check("eg-ci.yml documents the plugin and the command loop",
          "-p eg_known_failures" in caller and "eg_known_failures.py run" in caller
          and "check-commands" in caller)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    sys.path.insert(0, str(AWBP))
    with tempfile.TemporaryDirectory(prefix="eg-ratchet-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        def area(item):
            name, fn = item
            folder = tmp / name
            folder.mkdir()
            try:
                fn(folder)
            except Exception as exc:          # a crash in one area is a failure, not a silent stop
                check(f"{name} area ran without crashing", False, repr(exc))

        area(("setup", test_setup_and_docs))
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:   # the two areas share no files
            list(pool.map(area, (("plugin", test_plugin), ("security", test_security))))
    for row in FAIL:
        print("FAIL " + row)
    for reason in SKIPS:
        print("SKIP: " + reason)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
