#!/usr/bin/env python3
"""Bug-backs for G3 (awbp/client_identifiers.py) and G11 (awbp/dependency_names.py), rebuilt for RQ-001 G-001-13.

How a catch is earned (GPT's fix for G-001-13, as the lead's design states it):
  1. One frozen snapshot. The checkout (without Research, Evals, workstreams and caches) is copied once into a temp
     folder at the start; every baseline, plant and mutation reads that copy, never the live tree, so a concurrent
     edit elsewhere cannot change what is measured.
  2. The baseline must pass. Each suite a mutation uses runs once on the unmutated snapshot. A suite that is red
     there, or that does not run to its "N passed, M failed" line, stops the run: BASELINE RED, exit 1, and no
     mutation is counted.
  3. A named assertion must turn red. Each mutation names the check (a substring of its printed name) that exists
     for that bug. CAUGHT means the mutated suite ran to its summary line and that named check is among its FAIL
     lines. Red elsewhere only (RED-ELSEWHERE) and a crash or a missing summary line (ERROR) are reported apart and
     never counted as catches.
  4. Explicit Git Bash and LF bytes. The planted pre-push run uses Git for Windows' bash (never the WSL launcher in
     System32 or WindowsApps) and hands the hook its stdin as LF bytes.

Two parts, both in temp folders only (never the real awbp/, never the real home folder):
  plant      the bug each check exists for is put into a scratch git repository (a client slug in a branch in
             production code; a misspelled package in requirements.txt); the snapshot's CLIs, and the next release
             pre-push draft in build-G3-G11/pre-push.next, must fire on it. The registry is a fixture: no network.
  mutations  one bug at a time is put back into a copy of the snapshot and the copy's own suite runs.

Every child process gets private HOME, USERPROFILE, APPDATA, LOCALAPPDATA, TEMP, TMP and PSModuleAnalysisCachePath
under the run's temp folder, and EG_OFFLINE=1, so nothing reaches a registry.

    python -B workstreams/2026-10-03-review-and-security/artifacts/build-G3-G11-bugback.py [--json PATH] [--only ID ...]

Exit 0: the baseline passed, every plant fired and every mutation was CAUGHT (or not testable here, named). Exit 1
otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PRE_PUSH_DRAFT = HERE / "build-G3-G11" / "pre-push.next"
G3 = "tests/test_client_identifiers.py"
G11 = "tests/test_dependency_names.py"
CI = "tests/test_ci_templates.py"
SETUP = "tests/test_repo_setup.py"
CLIENT = "zeta" + "corp"
SUMMARY = re.compile(r"^\s*(\d+) passed, (\d+) failed\s*$", re.M)

# (id, file in awbp/, old text, new text, suite, the named check that must turn red, what the bug is)
MUTATIONS = [
    ("G3-1", "client_identifiers.py", 'return "block" if (gate or mode == "block") else "warn"',
     'return "block" if (mode == "block") else "warn"', G3,
     "the gate: a listed value and a branch on one block in warn mode", "the gate no longer blocks a listed value"),
    ("G3-2", "client_identifiers.py", '        if secret_scan.is_test_data(clean):\n            return "test"',
     '        if False:\n            return "test"', G3, "classify(tests/test_main.py) is test",
     "test and fixture files are read as production code"),
    ("G3-3", "client_identifiers.py", 'kind = "client-branch" if branch else "listed-client"',
     'kind = "listed-client"', G3, "G-001-02: GPT's multiline equality is a client-branch",
     "a branch on a listed value is not recognised as a branch"),
    ("G3-4", "client_identifiers.py",
     'return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I)',
     'return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])")', G3,
     "detectors: every planted client fact fires once", "a listed identifier in another case is missed"),
    ("G3-5", "client_identifiers.py", '        if tag in ("replace", "insert"):\n            keep.update',
     "        if True:\n            keep.update", G3, "added_line_numbers names the added and changed lines",
     "the gate reads unchanged lines as added"),
    ("G3-6", "client_identifiers.py", '        if piece.kind != "comment":\n            continue\n        body',
     '        if piece.kind not in ("comment", "string"):\n            continue\n        body', G3,
     "G-001-01: an allow marker inside GPT's exact string allows nothing",
     "an allow marker inside a string allows the finding again (G-001-01)"),
    ("G3-7", "client_identifiers.py", '        if piece.kind == "string":\n            for match in _UUID.finditer(body):',
     "        if False:\n            for match in _UUID.finditer(body):", G3,
     "G-001-07: the sparse valid UUID", "UUID literals are never reported"),
    ("G3-8", "pre_submit_gate.py", "    for row in result.blocking[:NAMED_AT_MOST]:\n        failures.append({\"id\": "
     "\"client-identifier-in-change\"", "    for row in result.blocking[:0]:\n        failures.append({\"id\": "
     "\"client-identifier-in-change\"", G3, "gate: a branch on a listed client in production code fails",
     "the gate drops client-identifier-in-change failures"),
    ("G3-9", "templates/ci/eg-required.yml",
     "code=${PIPESTATUS[0]}\n          note=$(grep -E '^client identifiers \\(",
     "code=0\n          note=$(grep -E '^client identifiers \\(", CI,
     "G3 in CI: client-identifiers-mode block fails the step", "the CI step hides block mode's exit 1"),
    ("G3-10", "repo_setup.py", "        if registry_row is not None:\n            rows.append(registry_row)",
     "        if registry_row is not None:\n            pass", SETUP,
     "a first setup plans the empty client registry from the template", "setup no longer writes the client registry"),
    ("G3-11", "prepare_context.py", '    "client_identifiers.py",     # the gate',
     '    # "client_identifiers.py",     # the gate', G3, "the task pack carries client_identifiers.py",
     "the task pack no longer carries client_identifiers.py"),
    ("G3-12", "client_identifiers.py", 'return "block" if (gate or mode == "block") else "warn"', 'return "block"', G3,
     "warn mode: every finding warns", "a finding blocks in warn mode (breaks D6)"),
    ("G3-13", "client_identifiers.py", "if (match.group(0).lower() in RFC_UUIDS or not touched(line, line)",
     "if (match.group(0).lower() in RFC_UUIDS or len(set(match.group(0).lower().replace(\"-\", \"\"))) <= 3 "
     "or not touched(line, line)", G3, "G-001-07: the sparse valid UUID 00000000-0000-4000-8000-000000000004",
     "fiction is inferred from digit diversity again (G-001-07)"),
    ("G3-14", "client_identifiers.py", "        if any(reasons):\n            allowed = f\"eg-allow-client in a comment: "
     "{next(r for r in reasons if r)}\"", "        if reasons:\n            allowed = f\"eg-allow-client in a comment: "
     "{next((r for r in reasons if r), '')}\"", G3, "an eg-allow-client mark without a reason allows nothing",
     "an allow marker without a reason allows the line"),
    ("G3-15", "client_identifiers.py",
     "first, last = (branch.first_line, branch.last_line) if branch else (line, line)", "first, last = (line, line)",
     G3, "CLI G-001-02: a branch whose operator line changed counts",
     "a branch counts only on its literal's line, not its whole span (G-001-02)"),
    ("G3-16", "client_identifiers.py", "    if not registry.identifiers:\n        return [",
     "    if False:\n        return [", G3, "G-001-03: an empty inventory is reported",
     "an empty inventory passes silently (G-001-03)"),
    ("G3-17", "client_identifiers.py", "    if not isinstance(entries, list):\n        registry.problems.append(f\"{label}: "
     "allow must be", "    if False:\n        registry.problems.append(f\"{label}: allow must be", G3,
     'G-001-07: registry {"allow": 1} is a named problem', "a wrong allow type crashes the check (G-001-07)"),
    ("G3-18", "client_identifiers.py", '        if kind == "no parser":', "        if False:", G3,
     "closed lists: changed files with no parser here are named as not read",
     "a changed file with no parser is silently left out"),
    ("G3-19", "client_identifiers.py", '    if pure.suffix not in PARSERS:\n        return "no parser"\n',
     '    if pure.suffix not in PARSERS:\n        return "no parser"\n    if folders & {"settings", "deploy", "config"}:'
     '\n        return "excluded"\n', G3, "closed lists: executable code under settings and deploy folders is read",
     "file meaning is guessed from folder names again"),
    ("G3-20", "client_identifiers.py",
     'pieces.append(Piece("doc" if (tok.start[0], byte_col) in docs else "string", start, end))',
     'pieces.append(Piece("string", start, end))', G3, "closed lists: a client name in a docstring is documentation",
     "a docstring is read as code (the gate would block documentation)"),
    ("G3-21", "client_identifiers.py", "        tree = ast.Module(body=[], type_ignores=[])\n",
     "        raise\n", G3, "Python syntax newer than this interpreter is read as tokens",
     "a file with newer Python syntax is not read at all (found on the real repositories)"),
    ("G3-22", "client_identifiers.py", '    if text.startswith("\\ufeff"):\n        text = text[1:]',
     '    if False:\n        text = text[1:]', G3, "a file that starts with a UTF-8 byte order mark is parsed",
     "a file with a byte order mark is not parsed (found on the real repositories)"),
    ("G11-1", "dependency_names.py", 'notes.insert(0, ("missing", "block",', 'notes.insert(0, ("missing", "warn",', G11,
     "outcomes: missing blocks", "a package missing from its registry only warns"),
    ("G11-2", "dependency_names.py", '            elif found.status == "error":\n                notes.insert(0, '
     '("not checked"', '            elif False:\n                notes.insert(0, ("not checked"', G11,
     "offline: every package is not checked", "a registry that could not be asked counts as checked"),
    ("G11-3", "dependency_names.py", "now - found.created < _dt.timedelta(days=COOLDOWN_DAYS)",
     "now - found.created < _dt.timedelta(days=0)", G11, "outcomes: missing blocks, new and lookalike warn",
     "a brand new package is not reported"),
    ("G11-4", "dependency_names.py", "        if distance <= limit and", "        if distance < 0 and", G11,
     "lookalike_of(pypi, reqeusts) is requests", "lookalike names are never reported"),
    ("G11-5", "dependency_names.py", "        if key not in old:\n            added.append(dep)",
     "        if True:\n            added.append(dep)", G11, "added: a version bump and a respelled name are not new",
     "a version bump counts as a new package"),
    ("G11-6", "dependency_names.py", "        if status == 404:", "        if status == 410:", G11,
     "HttpRegistry: 404 is missing", "a 404 from the registry is read as an error, not missing"),
    ("G11-7", "pre_submit_gate.py", "        for row in result.blocking]\n    warnings: list[Finding] = []\n    unchecked",
     "        for row in result.blocking[:0]]\n    warnings: list[Finding] = []\n    unchecked", G11,
     "gate: a missing package fails as dependency-not-in-registry", "the gate drops dependency-not-in-registry failures"),
    ("G11-8", "dependency_names.py", "                if not isinstance(reason, str) or not reason.strip():\n"
     "                    settings.problems.append(f\"{REPO_CONFIG} private[{index}]",
     "                if False:\n                    settings.problems.append(f\"{REPO_CONFIG} private[{index}]", G11,
     "one without a reason is a warning", "a private package without a reason is trusted"),
    ("G11-9", "templates/ci/eg-required.yml",
     "code=${PIPESTATUS[0]}\n          note=$(grep -E '^dependency names \\(",
     "code=0\n          note=$(grep -E '^dependency names \\(", CI,
     "G11 in CI: a new package missing from PyPI fails the step", "the CI step hides a missing package's exit 1"),
    ("G11-10", "prepare_context.py", '    "dependency_names.py",       # the gate',
     '    # "dependency_names.py",       # the gate', G11, "the task pack carries dependency_names.py",
     "the task pack no longer carries dependency_names.py"),
    ("G11-11", "dependency_names.py", "        if key in deps and any(isinstance(r, dict)",
     "        if False and any(isinstance(r, dict)", G11, "a [tool.uv.sources] git source, are not from the registry",
     "a [tool.uv.sources] git dependency is looked up as a public package"),
    ("G11-12", "dependency_names.py", '                if public.status == "missing":',
     '                if public.status == "never":', G11, "G-001-04: a free name still warns",
     "a uv sourced name free on PyPI is not reported"),
    ("G11-13", "dependency_names.py", '                elif public.status == "error":', "                elif False:",
     G11, "G-001-04: a uv source lookup that errors is not checked",
     "a failed uv lookup is reported as not from the registry and PASS (G-001-04)"),
    ("G11-14", "dependency_names.py", "        if self.unchecked or self.not_checked:", "        if self.unchecked:", G11,
     "G-001-05: package.json text { is NOT CHECKED", "an unreadable manifest earns PASS (G-001-05)"),
    ("G11-15", "dependency_names.py", '    problems.append(f"{where} must be a table, not {type(value).__name__}; its '
     'packages were not checked")\n    return {}', "    return value", G11,
     "G-001-05: optional-dependencies as a list", "a dependency table of the wrong type crashes the check (G-001-05)"),
    ("G11-16", "dependency_names.py", '        elif dep.source == "registry" and old[key].source != "registry":',
     "        elif False:", G11, "G-001-06: a URL wheel becomes a pinned version",
     "a move to public registry resolution is never looked up (G-001-06)"),
    ("G11-17", "dependency_names.py", '    return bool(host) and host.lower().rstrip(".") in hosts',
     "    return any(h in url for h in hosts)", G11, "PUBLIC_PYPI: https://pypi.org.evil.example/simple is another index",
     "index hosts are compared by substring again"),
    ("G11-18", "dependency_names.py", "near = lookalike_of(dep.ecosystem, dep.name, popular, others)",
     "near = lookalike_of(dep.ecosystem, dep.name, popular)", G11,
     "G-001-03: a near spelling of a name the repository already uses",
     "the repository's own dependency names are not compared (G-001-03)"),
    ("G11-19", "dependency_names.py", "        result.problems += snapshot_age_problems(popular, now)", "        pass", G11,
     "G-001-03: a stale snapshot is reported", "a stale popularity snapshot is trusted silently (G-001-03)"),
    ("G11-20", "dependency_names.py", '                return Lookup("error", detail=f"more than {max_lookups}',
     '                return Lookup("found", detail=f"more than {max_lookups}', G11,
     "past the lookup cap the rest are not checked", "packages past the lookup cap count as found"),
    ("CI-1", "templates/ci/eg-required.yml",
     '            if [ -d .eg/awbp ]; then\n              if [ "${EG_CLIENT_MODE:-}" = "block" ]',
     '            if false; then\n              if [ "${EG_CLIENT_MODE:-}" = "block" ]', CI,
     "G-001-11 clientids: an older pinned release", "an older pinned release fails the G3 step again (G-001-11)"),
    ("CI-2", "templates/ci/eg-required.yml",
     '            if [ -d .eg/awbp ]; then\n              echo "::warning::Dependency names NOT CHECKED',
     '            if false; then\n              echo "::warning::Dependency names NOT CHECKED', CI,
     "G-001-11 depnames: an older pinned release", "an older pinned release fails the G11 step again (G-001-11)"),
]
# A mutation whose catching check is skipped on this machine, with the SKIP text that says so.
NEEDS = {"G3-9": "bash not found", "G11-9": "bash not found", "CI-1": "bash not found", "CI-2": "bash not found"}
SKIP_TOP = {".git", "node_modules", "Research", "Evals", "workstreams", "research-outputs"}


def git_bash() -> str | None:
    """Git for Windows' bash, never the WSL launcher (System32) or the WindowsApps stub; plain bash elsewhere."""
    if os.name == "nt":
        for candidate in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
            if Path(candidate).is_file():
                return candidate
        found = shutil.which("bash")
        if found and not any(part in found.lower() for part in ("system32", "windowsapps")):
            return found
        return None
    return shutil.which("bash")


def private_env(root: Path) -> dict:
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "LANG", "LC_ALL",
                                             "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS") if key in os.environ}
    bash = git_bash()
    if bash:        # suites that look bash up on PATH find Git Bash first, never the WSL launcher
        env["PATH"] = str(Path(bash).parent) + os.pathsep + env.get("PATH", "")
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"):
        folder = root / "home" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        env[name] = str(folder)
    (Path(env["USERPROFILE"]) / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
    (Path(env["USERPROFILE"]) / "AppData" / "Roaming").mkdir(parents=True, exist_ok=True)
    # The private APPDATA would move Python's user site folder away, and suites that import packages installed
    # there (pytest's own dependencies on this machine) would fail for reasons unrelated to the mutation: keep the
    # real user base for reading packages only.
    env["PYTHONUSERBASE"] = site.getuserbase()
    env.update({"PSModuleAnalysisCachePath": str(root / "home" / "ps-cache"), "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONIOENCODING": "utf-8", "EG_OFFLINE": "1", "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    return env


def failed_lines(stdout: str) -> list[str]:
    """The failed checks a suite printed: "FAIL: name" or "FAIL name" (the two styles in awbp/tests)."""
    out = []
    for line in stdout.splitlines():
        bare = line.strip()
        if bare.startswith("FAIL:"):
            out.append(bare[5:].strip())
        elif bare.startswith("FAIL "):
            out.append(bare[5:].strip())
    return out


def freeze(dest: Path) -> None:
    """One copy of the checkout, taken once; every later step reads it."""
    dest.mkdir(parents=True)
    for item in REPO.iterdir():
        if item.name in SKIP_TOP:
            continue
        if item.is_dir():
            shutil.copytree(item, dest / item.name, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        else:
            shutil.copy2(item, dest / item.name)


def run_suite(checkout: Path, suite: str, base: Path) -> dict:
    env = private_env(base)
    try:
        done = subprocess.run([sys.executable, "-B", str(checkout / "awbp" / suite)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=1500, cwd=base, env=env)
    except subprocess.TimeoutExpired:
        return {"ran": False, "returncode": None, "failed": [], "summary": "timed out", "stdout": "", "stderr": ""}
    summary = SUMMARY.findall(done.stdout)
    return {"ran": bool(summary), "returncode": done.returncode, "failed": failed_lines(done.stdout),
            "summary": (done.stdout.strip().splitlines() or ["(no output)"])[-1], "stdout": done.stdout,
            "stderr": done.stderr.strip()[-600:]}


def baseline(snapshot: Path, root: Path, suites: set[str]) -> dict[str, dict]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(sorted(suites), pool.map(lambda s: run_suite(snapshot, s, root / f"baseline-{Path(s).stem}"),
                                                     sorted(suites))))
    return results


def one(mutation: tuple, snapshot: Path, root: Path) -> dict:
    ident, rel, old, new, suite, named, what = mutation
    base = root / ident
    copy = base / "EarnedGreen"
    shutil.copytree(snapshot, copy)
    path = copy / "awbp" / rel
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    before, after = (old.replace("\n", "\r\n"), new.replace("\n", "\r\n")) if crlf else (old, new)
    if text.count(before) != 1:
        return {"id": ident, "what": what, "named": named, "status": "BAD-MUTATION",
                "detail": f"{old[:60]!r} found {text.count(before)} times"}
    path.write_bytes(text.replace(before, after).encode("utf-8"))
    res = run_suite(copy, suite, base)
    hit = [f for f in res["failed"] if named in f]
    if not res["ran"]:
        status = "ERROR"            # crashed or never printed its summary: not a catch
    elif hit and res["returncode"] != 0:
        status = "CAUGHT"
    elif res["failed"]:
        status = "RED-ELSEWHERE"    # red, but not on the check that exists for this bug: not a catch
    else:
        status = "MISSED"
    if status != "CAUGHT" and ident in NEEDS and NEEDS[ident] in res["stdout"]:
        status = "NOT-HERE"
    return {"id": ident, "what": what, "named": named, "suite": suite, "status": status, "summary": res["summary"],
            "named_failed": [f[:160] for f in hit][:2], "other_failed": [f[:160] for f in res["failed"] if f not in hit][:4],
            "stderr": res["stderr"][-400:] if status == "ERROR" else ""}


def run(cmd: list[str], cwd: Path, env: dict, stdin: str | None = None) -> subprocess.CompletedProcess:
    """Run with stdin as LF bytes: text mode on Windows would turn LF into CRLF, and git hands a hook LF lines."""
    done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=300,
                          input=stdin.encode("utf-8") if stdin is not None else None)
    return subprocess.CompletedProcess(done.args, done.returncode, done.stdout.decode("utf-8", "replace"),
                                       done.stderr.decode("utf-8", "replace"))


def plant(snapshot: Path, root: Path) -> list[dict]:
    """The bug each check exists for, planted in a scratch repository: the snapshot's CLIs and the pre-push draft
    must fire."""
    awbp = snapshot / "awbp"
    env = private_env(root / "plant")
    repo = root / "plant" / "repo"
    repo.mkdir(parents=True)
    git = lambda *a: run(["git", *a], repo, env).stdout.strip()   # noqa: E731
    git("init", "-q", "-b", "main")
    (repo / "app").mkdir()
    (repo / "app" / "pricing.py").write_text("def rate(client):\n    return client.rate\n", encoding="utf-8")
    (repo / "requirements.txt").write_text("requests==2.32.3\n", encoding="utf-8")
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "client-registry.json").write_text(
        json.dumps({"clients": [{"slug": CLIENT, "name": "Zeta Corp Holdings"}], "source": "fictional fixture",
                    "exported": "2026-10-01"}), encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    base = git("rev-parse", "HEAD")
    (repo / "app" / "pricing.py").write_text(
        f'def rate(client):\n    if client.slug == "{CLIENT}":\n        return 0.5\n    return client.rate\n',
        encoding="utf-8")
    (repo / "requirements.txt").write_text("requests==2.32.3\nreqeusts==2.0\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "special case one client; add a package")
    head = git("rev-parse", "HEAD")
    fixture = root / "plant" / "registry.json"
    fixture.write_text(json.dumps({"pypi": {"requests": {"created": "2011-02-14T00:00:00Z"}, "reqeusts": None}}),
                       encoding="utf-8")
    rows = []
    g3 = run([sys.executable, "-B", str(awbp / "client_identifiers.py"), "--root", str(repo), "--diff", base], repo, env)
    rows.append({"id": "plant-G3-warn", "what": "a client slug in a branch, default mode",
                 "ok": g3.returncode == 0 and "WARN  app/pricing.py:2: client-branch" in g3.stdout,
                 "detail": g3.stdout.strip().splitlines()[-1:]})
    g3b = run([sys.executable, "-B", str(awbp / "client_identifiers.py"), "--root", str(repo), "--diff", base,
               "--mode", "block"], repo, env)
    rows.append({"id": "plant-G3-block", "what": "the same change in block mode",
                 "ok": g3b.returncode == 1 and "BLOCK app/pricing.py:2: client-branch" in g3b.stdout,
                 "detail": g3b.stdout.strip().splitlines()[-1:]})
    g11 = run([sys.executable, "-B", str(awbp / "dependency_names.py"), "--root", str(repo), "--diff", base,
               "--registry-fixture", str(fixture)], repo, env)
    rows.append({"id": "plant-G11-missing", "what": "a misspelled package in requirements.txt",
                 "ok": g11.returncode == 1 and "reqeusts: missing" in g11.stdout and "requests" in g11.stdout,
                 "detail": g11.stdout.strip().splitlines()[-1:]})
    g11o = run([sys.executable, "-B", str(awbp / "dependency_names.py"), "--root", str(repo), "--diff", base], repo, env)
    rows.append({"id": "plant-G11-offline", "what": "the same change offline: NOT CHECKED, exit 0, never PASS",
                 "ok": g11o.returncode == 0 and g11o.stdout.strip().endswith("NOT CHECKED"),
                 "detail": g11o.stdout.strip().splitlines()[-1:]})
    bash = git_bash()
    if bash and PRE_PUSH_DRAFT.is_file():
        hook = root / "plant" / "pre-push"
        hook.write_text(PRE_PUSH_DRAFT.read_text(encoding="utf-8").replace("__EG_ROOT__", snapshot.as_posix()),
                        encoding="utf-8", newline="\n")
        hook_env = {**env, "EG_HOOK_LOG": str(root / "plant" / "hook-events.jsonl"),
                    "EG_DEPENDENCY_REGISTRY_FIXTURE": str(fixture)}
        done = run([bash, str(hook), "origin"], repo, hook_env, stdin=f"refs/heads/main {head} refs/heads/main {base}\n")
        text = done.stdout + done.stderr
        rows.append({"id": "plant-pre-push-draft", "what": f"the next release pre-push draft warns on both, push goes "
                     f"on (bash: {bash})", "ok": done.returncode == 0 and "client-branch" in text
                     and "reqeusts: missing" in text and "dependency_names flagged" in text,
                     "detail": [line for line in text.splitlines() if "Earned Green pre-push" in line][-2:]})
    else:
        rows.append({"id": "plant-pre-push-draft", "what": "pre-push draft", "ok": None,
                     "detail": "Git Bash not found (the WSL launcher is never used)"})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    chosen = [m for m in MUTATIONS if not args.only or m[0] in args.only]
    root = Path(tempfile.mkdtemp(prefix="awbp-g3g11-bugback-"))
    report: dict = {"planted": [], "baseline": {}, "mutations": []}
    try:
        snapshot = root / "snapshot" / "EarnedGreen"
        freeze(snapshot)
        report["baseline"] = baseline(snapshot, root, {m[4] for m in chosen})
        red = {suite: res for suite, res in report["baseline"].items() if not res["ran"] or res["failed"]
               or res["returncode"] != 0}
        for suite, res in report["baseline"].items():
            print(f"{'BASELINE OK' if suite not in red else 'BASELINE RED':14} {suite}  [{res['summary']}]")
            for name in res["failed"][:5]:
                print(f"               {name[:200]}")
            if suite in red and not res["ran"]:
                print(f"               (did not run to its summary line) {res['stderr'][-300:]}")
        if red:
            print("baseline is red: no mutation is run or counted (fix the suite or the environment first)")
            report["mutations"] = []
        else:
            report["planted"] = plant(snapshot, root) if not args.only else []
            with ThreadPoolExecutor(max_workers=6) as pool:
                report["mutations"] = list(pool.map(lambda m: one(m, snapshot, root), chosen))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for row in report["planted"]:
        status = "FIRED" if row["ok"] else ("NOT-HERE" if row["ok"] is None else "SILENT")
        print(f"{status:14} {row['id']:22} {row['what']}  {row['detail']}")
    for row in report["mutations"]:
        print(f"{row['status']:14} {row['id']:7} {row['what']}  [{row.get('summary', row.get('detail'))}]")
        print(f"               named check: {row['named']}")
        for name in row.get("other_failed", [])[:2]:
            print(f"               also red: {name}")
        if row.get("stderr"):
            print(f"               stderr: {row['stderr']}")
    for res in report["baseline"].values():
        res.pop("stdout", None)
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2), encoding="utf-8")
    rows = report["mutations"]
    caught = sum(r["status"] == "CAUGHT" for r in rows)
    not_caught = [r for r in rows if r["status"] not in ("CAUGHT", "NOT-HERE")]
    silent = [r for r in report["planted"] if r["ok"] is False]
    missed_text = ", ".join(r["id"] + " " + r["status"] for r in not_caught) or "none"
    baseline_red = any(not r["ran"] or r["failed"] or r["returncode"] != 0 for r in report["baseline"].values())
    print(f"baseline: {'red' if baseline_red else 'green'}; planted: {sum(bool(r['ok']) for r in report['planted'])} of "
          f"{len(report['planted'])} fired; mutations: {caught} caught on their named check, {len(not_caught)} not "
          f"caught ({missed_text}), "
          f"{sum(r['status'] == 'NOT-HERE' for r in rows)} not testable here")
    return 1 if baseline_red or not_caught or silent or not rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
