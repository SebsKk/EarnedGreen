"""Known failing tests: old failures do not turn a pull request red; new ones do, and fixed ones must be removed.

Shipped by Earned Green (awbp/templates/ci/eg_known_failures.py); setup writes it as .earned-green/ci/eg_known_failures.py.
It reads .earned-green/known-failing-tests.txt at the repository root (the repository's own file), one entry per line:

    <test id> | <ledger id> | <owner> | <reason>
    tests/test_billing.py::test_invoice_rounding | F-201 | Karol | rounding differs on master since the 2026-09 refactor
    cmd:e2e | F-202 | Ana | the end to end suite needs a staging token CI does not have

Lines starting with # and blank lines are ignored. A pytest test id is the node id pytest prints (path::name[param]),
relative to the folder pytest runs in. An id starting with cmd: names a test command of a Node (or any) command loop.
Every field is required; TODO counts as empty. A malformed line, a duplicate id or an unfilled field fails the run.

As a pytest plugin (load it with -p, the folder on PYTHONPATH):

    PYTHONPATH=.earned-green/ci python -m pytest -q -p eg_known_failures

  each listed test is an expected failure in strict mode: still failing is expected (xfail); passing fails the run
  with "fixed: remove it"; a listed id that does not exist fails (judged for files this run collected, and for files
  that are gone); the count of listed tests still failing is printed (a GitHub notice under Actions).
  --eg-record-known-failures appends every failing test that is not listed, with TODO fields for a person to fill in
  the pull request (the run then fails until they are filled). Never record under CI.

As a command for a command loop (no pytest needed):

    python .earned-green/ci/eg_known_failures.py run <name> -- <command and arguments>
        runs the command. Listed as cmd:<name>: a failure is expected (exit 0, notice), a pass fails with "fixed:
        remove it" (exit 1). Not listed: the command's own exit code. --record appends cmd:<name> with TODO fields
        when it fails and is not listed.
    python .earned-green/ci/eg_known_failures.py check-commands <name> [<name> ...]
        fails when a cmd: entry names a command not in the list (it no longer exists), prints the count.

Also failing on the base, as a label (no pytest in the head run needed; eg-required runs this when its Tests step is
red):

    python eg_known_failures.py base-compare --base <commit> --log <test output> [--project-dir <folder>]

  This names the failure for a person. It never changes the job's result: the comparison runs where the code under test
  has run, so that code can write its files and its environment, and a verdict must not rest on anything it can write.
  TESTS stays red on every exit below. A wrong label only sends a person to the wrong place, so it is still earned.

  It reads the FAILED and ERROR lines pytest printed, writes the base commit to a temporary folder and runs only those
  tests there, up to three times. A test is old only when it fails on the base on every run, with the same summary
  text as on the head once digits, hex addresses and temporary paths are set aside; the first pass ends its runs and
  makes it this change's, because a flaky test on the base must not hide a real failure. Exit 0: every failing test
  also fails on the base. Exit 1: at least one test is this change's. Exit 3: not compared: no pytest ids in the output
  (a test runner other than pytest, where one command holds many tests, so a new failure could hide behind an old
  one), a collection error, a base that cannot run, or a base run that imported head code (an editable install), which
  would prove nothing. Exit 4: not compared, because the change touches what builds the test environment. The base copy
  runs in the head's environment, so a dependency bump that breaks a test fails on both sides and would read as old.

  Which files build the environment is decided by the names the tools give them (ENV_FILES, ENV_PATTERNS, the
  workflow folders): Python and Node manifests, locks, constraints and version files, Dockerfiles and compose files,
  and the repository's workflows. The limit: only those names can be seen. A setup script or a Makefile that installs
  something, a package index that changed, or an unpinned dependency that moved with no change in the repository is
  not detected, and the base then runs in that same environment.

  A test file pytest cannot import only because a dependency the repository declares is not installed here (a light
  CI install) is reported as not run, with the dependency and the file that declares it, instead of a collection error
  that stops the run; every other collection error still fails. A not run file that ran on the base commit fails the
  run (coverage lost by the change). The rule is eg_environment_gaps.py's (shipped next to this file); without that
  file, with EG_ENVIRONMENT_GAPS=off, or with a pluggy older than 1.1, collection errors are left as they are.

Environment: EG_KNOWN_FAILURES names another file; EG_ENVIRONMENT_GAPS=off turns the environment gap rule off;
EG_BASE names the base commit (else the GitHub Actions event's). EG_BASE_TESTS names a JSON list of test ids: the
base run of base-compare keeps only those.
Standard library only (pytest only when loaded as a plugin).
"""
from __future__ import annotations

import json
import os
import fnmatch
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

LIST_REL = ".earned-green/known-failing-tests.txt"
GAPS_ENV = "EG_ENVIRONMENT_GAPS"
REPORT_ENV = "EG_GAPS_REPORT"  # eg_environment_gaps.REPORT_ENV: the base collection of a lost coverage check
_WRAPPER = False  # True once the collection report wrapper is registered (pluggy 1.1 and later)
LIST_ENV = "EG_KNOWN_FAILURES"
WANTED_ENV = "EG_BASE_TESTS"  # base-compare's base run: the tests to keep
BASE_RUN_TIMEOUT = 600
BASE_RUNS = 3  # a test counts as old only when it fails on the base on every one of these
ENV_FILES = frozenset({
    "pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "Pipfile.lock", "poetry.lock", "poetry.toml", "uv.lock",
    "uv.toml", "hatch.toml", "pdm.lock",
    "environment.yml", "environment.yaml", "conda-lock.yml", "tox.ini", "noxfile.py", "pip.conf", ".python-version",
    "runtime.txt", "package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
    "pnpm-workspace.yaml", "bun.lock", "bun.lockb", ".npmrc", ".yarnrc", ".yarnrc.yml", ".nvmrc", ".node-version",
    ".tool-versions", "Dockerfile", ".dockerignore"})
ENV_PATTERNS = ("*requirements*.txt", "*requirements*.in", "constraints*.txt", "constraints*.in", "Dockerfile.*", "*.Dockerfile", "*.dockerfile",
                "docker-compose*.yml", "docker-compose*.yaml", "compose*.yml", "compose*.yaml")
ENV_FOLDERS = (".github/workflows/", ".github/actions/")
COMMAND_PREFIX = "cmd:"
SEPARATOR = " | "


@dataclass(frozen=True)
class Entry:
    test_id: str
    ledger_id: str
    owner: str
    reason: str
    line: int

    def label(self) -> str:
        return f"{self.ledger_id}, {self.owner}: {self.reason}"


class ListError(ValueError):
    """The known failing list cannot be used."""


def list_path(start: Path | None = None) -> Path:
    """EG_KNOWN_FAILURES when set; else the list at the git root found walking up from `start`; else in `start`."""
    override = os.environ.get(LIST_ENV, "").strip()
    if override:
        return Path(override)
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / ".git").exists():
            return folder / LIST_REL
    return here / LIST_REL


def _unfilled(value: str) -> bool:
    return not value.strip() or value.strip().upper() == "TODO"


def load(path: Path, require_filled: bool = True) -> dict[str, Entry]:
    """Entries by test id; {} when the file does not exist. Raises ListError on a malformed line, a duplicate id
    and, with require_filled, an entry whose ledger id, owner or reason is empty or TODO."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ListError(f"{path}: cannot read it ({exc})") from exc
    entries: dict[str, Entry] = {}
    problems: list[str] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(SEPARATOR.strip(), 3)]
        if len(parts) != 4 or not parts[0]:
            problems.append(f"line {number}: expected '<test id> | <ledger id> | <owner> | <reason>', got {line!r}")
            continue
        entry = Entry(parts[0], parts[1], parts[2], parts[3], number)
        if entry.test_id in entries:
            problems.append(f"line {number}: {entry.test_id} is listed twice (first on line {entries[entry.test_id].line})")
            continue
        if require_filled:
            missing = [name for name, value in (("ledger id", entry.ledger_id), ("owner", entry.owner),
                                                ("reason", entry.reason)) if _unfilled(value)]
            if missing:
                problems.append(f"line {number}: {entry.test_id}: fill {', '.join(missing)}")
        entries[entry.test_id] = entry
    if problems:
        raise ListError(f"{path} is malformed, so no known failure can be relied on:\n  " + "\n  ".join(problems))
    return entries


def append(path: Path, test_ids: list[str]) -> None:
    """Append test ids with TODO fields (the recorder); a person fills them in the pull request."""
    if not test_ids:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_bytes() if path.exists() else b""
    lead = b"" if not existing or existing.endswith(b"\n") else b"\n"
    lines = "".join(f"{t}{SEPARATOR}TODO{SEPARATOR}TODO{SEPARATOR}TODO\n" for t in test_ids)
    with open(path, "ab") as handle:
        handle.write(lead + lines.encode("utf-8"))


def _under_ci() -> bool:
    return os.environ.get("CI", "").lower() == "true" or os.environ.get("GITHUB_ACTIONS") == "true"


def notice(line: str) -> str:
    return (f"::notice title=Earned Green known failures::{line}" if os.environ.get("GITHUB_ACTIONS") == "true"
            else f"Earned Green known failures: {line}")


def error(line: str) -> str:
    return (f"::error title=Earned Green known failures::{line}" if os.environ.get("GITHUB_ACTIONS") == "true"
            else f"Earned Green known failures: {line}")


# ---------------------------------------------------------------- pytest plugin

try:
    import pytest
except ImportError:          # the command loop needs no pytest
    pytest = None

_STATE_KEY = "_eg_known_failures"


def pytest_addoption(parser):
    group = parser.getgroup("earned-green")
    group.addoption("--eg-known-failures", default=None,
                    help=f"the known failing tests list (default: {LIST_REL} at the git root, or ${LIST_ENV})")
    group.addoption("--eg-record-known-failures", action="store_true",
                    help="append every failing test that is not listed, with TODO fields for a person to fill")


def pytest_configure(config):
    record = config.getoption("--eg-record-known-failures")
    if record and _under_ci():
        raise pytest.UsageError("--eg-record-known-failures under CI: the list is written on a developer machine and "
                                "reviewed in a pull request, never in CI")
    path = Path(config.getoption("--eg-known-failures") or list_path(Path(str(config.rootpath))))
    try:
        entries = load(path, require_filled=not record)
    except ListError as exc:
        raise pytest.UsageError(str(exc)) from exc
    tests = {k: v for k, v in entries.items() if not k.startswith(COMMAND_PREFIX)}
    state = {"path": path, "entries": tests, "record": record, "collected": set(), "files": set(),
             "xfailed": set(), "xpassed": set(), "failed_new": [], "missing": [], "gaps": [], "unresolved": [],
             "lost": {}, "unchecked": None, "base_files": {}, "base_failed": {}, "gap_rule": _gap_rule(config)}
    setattr(config, _STATE_KEY, state)


def _state(config):
    return getattr(config, _STATE_KEY, None)


def _gap_rule(config):
    """The environment gap rule for this run, or None when switched off or eg_environment_gaps.py is not next to this
    file. The project's declarations are read on the first collection error only (a clean run reads nothing)."""
    if not _WRAPPER or os.environ.get(GAPS_ENV, "").strip().lower() in ("off", "0", "false", "no"):
        return None
    try:
        import eg_environment_gaps as gaps
    except ImportError:
        return None
    root = Path(str(config.rootpath))
    repo = list_path(root).parent.parent  # the git root (the list lives in <repo>/.earned-green/)
    cache: dict = {}

    def rule(exc, test_file: Path):
        if "declared" not in cache:
            cache["declared"] = gaps.declared_distributions(repo, (root,))
            cache["own"] = gaps.own_names(repo, (root,))
        own = cache["own"] | gaps.own_names(repo, (), test_file.parent)
        return gaps.classify(exc, repo, cache["declared"], own), gaps.unresolved_hint(exc)
    return rule


def pytest_make_collect_report(collector):
    """A collection error that is an environment gap becomes a skipped collection: not run, with the reason. The
    exception object is taken from the collector's own collect call (never from printed text), and the report is
    changed where it is made, so the session's error count, the reporter and junit all see it as skipped."""
    state = _state(collector.config)
    caught: dict = {}
    wrapped = state is not None and state["gap_rule"] is not None and hasattr(collector, "path")
    if wrapped:
        original = collector.collect

        def collect():
            try:
                return list(original())
            except BaseException as exc:
                caught["exc"] = exc
                raise

        collector.collect = collect
    try:
        report = yield
    finally:
        if wrapped:
            del collector.collect  # back to the class's own method
    gap = None
    if wrapped and report.failed and "exc" in caught:
        gap, hint = state["gap_rule"](caught["exc"], Path(str(collector.path)))
        if gap is None and hint:
            state["unresolved"].append((report.nodeid, hint))
        if gap is not None:
            report.outcome = "skipped"
            report.longrepr = (str(collector.path), 0, f"Skipped: {gap.reason()}")
            state["gaps"].append((report.nodeid, gap, Path(str(collector.path))))
    if state is not None and os.environ.get(REPORT_ENV) and isinstance(collector, pytest.File):
        import eg_environment_gaps as gaps
        outcome = "gap" if gap is not None else "collected" if report.passed else "error"
        key, entry = gaps.collected_entry(Path(str(collector.path)), outcome, len(report.result or []))
        state["base_files"][key] = entry
    return report


def _file_of(test_id: str) -> str:
    return test_id.split("::", 1)[0]


def pytest_collection_modifyitems(session, config, items):
    state = _state(config)
    if state is None:
        return
    if os.environ.get(WANTED_ENV):  # the base run of base-compare: only the tests the head reported
        wanted = set(json.loads(Path(os.environ[WANTED_ENV]).read_text(encoding="utf-8")))
        config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in wanted])
        items[:] = [item for item in items if item.nodeid in wanted]
    for item in items:
        state["collected"].add(item.nodeid)
        state["files"].add(_file_of(item.nodeid))
        entry = state["entries"].get(item.nodeid)
        if entry is not None:
            item.add_marker(pytest.mark.xfail(
                strict=True,
                reason=(f"known failing ({entry.label()}). If this passes it is fixed: remove it from "
                        f"{LIST_REL}")))
    root = Path(str(config.rootpath))
    # A file named down to single tests on the command line (path::name) was not collected whole.
    narrowed = set()
    for arg in config.args:
        if "::" in str(arg):
            where = Path(str(config.invocation_params.dir)) / str(arg).split("::", 1)[0]
            try:
                narrowed.add(where.resolve().relative_to(root.resolve()).as_posix())
            except ValueError:
                pass
    for test_id, entry in state["entries"].items():
        if test_id in state["collected"]:
            continue
        file_part = _file_of(test_id)
        gone = not (root / file_part).exists()
        if gone or (file_part in state["files"] and file_part not in narrowed):
            state["missing"].append(f"line {entry.line}: {test_id} does not exist "
                                    f"({'no such file' if gone else 'not in the collected tests'}); remove it")

def pytest_runtest_makereport(item, call):
    outcome = yield
    state = _state(item.config)
    if state is None:
        return
    rep = outcome.get_result()
    listed = item.nodeid in state["entries"]
    if listed and getattr(rep, "wasxfail", None) is not None and rep.skipped:
        state["xfailed"].add(item.nodeid)
    elif listed and rep.when == "call" and rep.failed:
        state["xpassed"].add(item.nodeid)
        rep.longrepr = (f"fixed: remove it. {item.nodeid} is listed in {LIST_REL} (line "
                        f"{state['entries'][item.nodeid].line}) as known failing, and it passed")
    elif not listed and rep.failed:
        state["failed_new"].append(item.nodeid)
        crash = getattr(rep.longrepr, "reprcrash", None)
        state["base_failed"][item.nodeid] = str(getattr(crash, "message", ""))

def _check_lost(config, state) -> None:
    """Not run files that ran on the base: state["lost"] (they fail the run), or state["unchecked"] (no base)."""
    import eg_environment_gaps as gaps
    root = Path(str(config.rootpath))
    repo = gaps.git_root(root)
    base, problem = gaps.base_commit(repo) if repo else (None, None)
    if problem:  # a base was given and cannot be used: every not run file counts as lost, never as no base
        state["lost"] = {gaps._relative(path, repo): f"could not be compared with the base: {problem}"
                         for _, _, path in state["gaps"]}
        return
    if base is None:
        state["unchecked"] = ("not compared with a base commit (none was given for this run: set EG_BASE, or run "
                              "under a pull request or a push), so coverage against the base is not established")
        return
    files = [path for _, _, path in state["gaps"]]
    positional = {str(arg) for arg in config.args}  # the head's own options, without its test paths
    options = [str(arg) for arg in config.invocation_params.args if str(arg) not in positional]
    state["lost"] = gaps.lost_coverage(repo, base, Path(str(config.invocation_params.dir)), files,
                                       Path(__file__).resolve().parent, options)


def pytest_sessionfinish(session, exitstatus):
    state = _state(session.config)
    if state is None:
        return
    if os.environ.get(REPORT_ENV):  # the base collection of a lost coverage check: write what it collected
        import eg_environment_gaps as gaps
        imported = gaps.head_imports(Path(os.environ.get("EG_GAPS_HEAD") or Path.cwd()), Path(__file__).parent)
        Path(os.environ[REPORT_ENV]).write_text(json.dumps({"files": state["base_files"], "head_imports": imported,
                                                            "failed": state["base_failed"]}), encoding="utf-8")
        return
    if state["gaps"]:
        _check_lost(session.config, state)
        if state["lost"] and session.exitstatus == 0:
            session.exitstatus = 1
    if state["record"]:
        new = sorted(set(state["failed_new"]) - set(state["entries"]))
        append(state["path"], new)
        state["recorded"] = new
    if state["missing"] and session.exitstatus == 0:
        session.exitstatus = 1

def pytest_terminal_summary(terminalreporter, exitstatus, config):
    state = _state(config)
    if state is None:
        return
    write = terminalreporter.write_line
    if state["entries"] or state["missing"]:
        write(notice(f"{len(state['xfailed'])} known failing test(s) still failing, {len(state['entries'])} "
                     f"listed in {LIST_REL}"))
    for line in state["missing"]:
        write(error(line))
    if state["gaps"]:
        write(notice(f"{len(state['gaps'])} test file(s) or folder(s) not run: a dependency the project declares "
                     "is not installed here (install it in the test environment to run them)"))
        for nodeid, gap, _ in state["gaps"]:
            write(notice(f"{nodeid}: {gap.reason()}"))
        if state["unchecked"]:
            write(notice(state["unchecked"]))
    for rel, why in sorted(state["lost"].items()):
        write(error(f"{rel}: coverage lost. It {why}; now it is not run because a dependency is not installed here. "
                    "Install the dependency in the test environment so the file runs again."))
    for nodeid, hint in state["unresolved"]:
        write(error(f"{nodeid}: {hint}"))
    for test_id in sorted(state["xpassed"]):
        write(error(f"fixed: remove it. {test_id} passed and is listed in {LIST_REL}"))
    if state.get("recorded"):
        write(notice(f"recorded {len(state['recorded'])} failing test(s) in {state['path']} with TODO fields; "
                     "fill ledger id, owner and reason before the pull request"))


if pytest is not None:
    # tryfirst: see every collected item before deselection; the report wrapper outermost, after the xfail plugin.
    pytest_collection_modifyitems = pytest.hookimpl(tryfirst=True)(pytest_collection_modifyitems)
    pytest_runtest_makereport = pytest.hookimpl(hookwrapper=True, tryfirst=True)(pytest_runtest_makereport)
    # A wrapper around the report's making (new style): every reader of the report (the session's collection error
    # count, which would stop the run, the reporter, junit) sees the reclassified outcome. A pluggy older than 1.1
    # has no new style wrappers: the hook is then not registered and collection errors stay as they are.
    try:
        pytest_make_collect_report = pytest.hookimpl(wrapper=True)(pytest_make_collect_report)
        _WRAPPER = True
    except TypeError:  # pragma: no cover - pluggy < 1.1
        del pytest_make_collect_report


# ---------------------------------------------------------------- also failing on the base

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_TEMP_PATH = re.compile(r"""(?:[A-Za-z]:)?(?:[\\/][^\s'"\\/]*)*?[\\/]_?te?mp\b[^\s'"]*""", re.I)
_HEX = re.compile(r"\b0x[0-9a-f]+\b", re.I)


def failure_text(message: str, roots=()) -> str:
    """A failure's summary line with what changes from run to run set aside: the checkout's own folder, temporary
    paths, hex addresses and digits (28 == 25 on the head, 26 == 25 on the base is the same stale pin), and pytest's
    two spellings of a failed assert. All else counts, so one failed assert is not taken for another."""
    lines = (message or "").strip().splitlines()
    text = lines[0].strip() if lines else ""
    for root in roots:
        for spelling in {str(root), Path(root).as_posix()}:
            text = text.replace(spelling, "<root>")
    text = re.sub(r"\d+", "0", _HEX.sub("<hex>", _TEMP_PATH.sub("<tmp>", text)))
    text = re.sub(r"^AssertionError:\s*", "", text)
    return " ".join(text.split())


def same_failure(head: str, base: str, roots=()) -> bool:
    """When unsure, no: an empty summary is never the same as anything. A summary pytest cut short with ... is compared
    as far as it goes."""
    one, two = failure_text(head, roots), failure_text(base, roots)
    if not one or not two:
        return False
    return two.startswith(one[:-3].rstrip()) if one.endswith("...") else one == two


def _split_summary(rest: str) -> tuple[str, str]:
    """(test id, message) from what follows FAILED or ERROR. The id ends at the first " - " outside square brackets,
    because a parametrized id can hold one: test_p[x - y]."""
    depth = 0
    for index, char in enumerate(rest):
        if char == "[":
            depth += 1
        elif char == "]":
            depth = max(0, depth - 1)
        elif depth == 0 and rest.startswith(" - ", index):
            return rest[:index], rest[index + 3:]
    return rest, ""


def parse_failures(text: str) -> tuple[dict[str, str], list[str]]:
    """({test id: its summary message}, collection errors) from pytest's short summary lines. A failure of a whole file
    has no test id, so it is listed apart."""
    failed: dict[str, str] = {}
    errors: list[str] = []
    for raw in text.splitlines():
        line = _ANSI.sub("", raw).strip()
        word, _, rest = line.partition(" ")
        if word in ("FAILED", "ERROR") and rest.strip():
            test_id, message = _split_summary(rest.strip())
            if "::" in test_id:
                failed[test_id] = message
            else:
                errors.append(test_id)
    return failed, errors


def environment_files(paths) -> list[str]:
    """The changed files that build the test environment, by the names the tools give them (see the module docstring
    for what this cannot see)."""
    found = []
    for path in paths:
        posix = path.replace("\\", "/")
        name = posix.rsplit("/", 1)[-1]
        if name in ENV_FILES or any(fnmatch.fnmatchcase(name, pattern) for pattern in ENV_PATTERNS) \
                or any(folder in f"/{posix}" for folder in (f"/{f}" for f in ENV_FOLDERS)) \
                or "/requirements/" in f"/{posix}":
            found.append(posix)
    return found


def _base_folder(tree: Path, test_file: str, project_dir: str) -> Path | None:
    """The folder the head's pytest ran in, as the base copy has it: where this test file's path is valid. The
    project folder first, then the root, then anywhere one folder fits (a test command that changes folder)."""
    for folder in (tree / project_dir, tree):
        if (folder / test_file).is_file():
            return folder
    found = sorted(path for path in tree.rglob(Path(test_file).name)
                   if path.as_posix().endswith("/" + Path(test_file).as_posix()))
    return Path(found[0].as_posix()[:-len(Path(test_file).as_posix()) - 1]) if len(found) == 1 else None


def _run_on_base(repo: Path, folder: Path, tree: Path, ids: list[str], plugin_dir: Path, scratch: Path,
                 python: str | None = None) -> tuple[dict[str, str] | None, str]:
    """({test id: kind} of the tests that failed on the base, ""), or (None, why not)."""
    import eg_environment_gaps as gaps
    report, wanted = scratch / f"report-{folder.name}.json", scratch / f"wanted-{folder.name}.json"
    wanted.write_text(json.dumps(ids), encoding="utf-8")
    run_env = {k: v for k, v in os.environ.items() if k != gaps.BASE_ENV}
    moved = []
    for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep):
        if entry:
            try:  # a path entry inside the repository points at the base copy's same folder
                moved.append(str(tree / Path(entry).resolve().relative_to(repo.resolve())))
            except (ValueError, OSError):
                moved.append(entry)
    run_env.update({REPORT_ENV: str(report), gaps.HEAD_ENV: str(repo.resolve()), WANTED_ENV: str(wanted),
                    LIST_ENV: str(scratch / "no-list.txt"), GAPS_ENV: "off", "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": os.pathsep.join([str(plugin_dir), *moved])})
    files = sorted({_file_of(test_id) for test_id in ids})
    command = [python or sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "eg_known_failures",
               "--maxfail=1000000", *files]
    try:
        subprocess.run(command, cwd=folder, env=run_env, capture_output=True, timeout=BASE_RUN_TIMEOUT,
                       stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"the base run did not finish: {type(exc).__name__}"
    try:
        result = json.loads(report.read_text(encoding="utf-8"))
        failed, imported = result["failed"], result["head_imports"]
    except (OSError, ValueError, KeyError, TypeError):
        return None, "pytest could not start on the base, or wrote no complete report"
    if imported:
        return None, f"the base run imported code from the head checkout: {', '.join(imported[:5])}"
    return failed, ""


def base_compare(log: Path, base: str, project_dir: str = ".", start: Path | None = None,
                 python: str | None = None) -> int:
    """See the module docstring. Exit 0 all also fail on the base, 1 at least one is this change's, 3 not compared,
    4 not compared because the change touches what builds the test environment."""
    plugin_dir = Path(__file__).resolve().parent
    if str(plugin_dir) not in sys.path:
        sys.path.insert(0, str(plugin_dir))
    try:
        import eg_environment_gaps as gaps
    except ImportError:
        print(notice("not compared with the base: eg_environment_gaps.py is not next to this file"))
        return 3
    repo = gaps.git_root(Path(start or Path.cwd()))
    try:
        failed, errors = parse_failures(log.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        failed, errors = {}, []
    if repo is None or errors or not failed:
        why = ("not a git repository" if repo is None else
               f"pytest could not collect {', '.join(errors[:3])}" if errors else
               "the test output names no pytest test, and a command that holds many tests cannot be compared by test")
        print(notice(f"not compared with the base: {why}"))
        return 3
    listed = gaps._git(repo, "diff", "--name-only", "-z", "--no-renames", base, "HEAD", "--")
    if listed is None:
        print(notice("not compared with the base: git could not list what the change touches"))
        return 3
    touched = environment_files([path for path in listed.split("\0") if path])
    if touched:
        print(error("not compared with the base: the change touches what builds the test environment "
                    f"({', '.join(touched[:5])}), and the base would run in the head's environment, so a test this "
                    "change broke would look old"))
        return 4
    with tempfile.TemporaryDirectory(prefix="eg-tests-base-") as raw:
        scratch = Path(raw)
        tree = scratch / "tree"
        problem = gaps._export(repo, base, tree)
        if problem:
            print(notice(f"not compared with the base: {problem}"))
            return 3
        groups: dict[Path, list[str]] = {}
        for test_id in failed:
            folder = _base_folder(tree, _file_of(test_id), project_dir)
            if folder is not None:
                groups.setdefault(folder, []).append(test_id)
        charged: dict[str, str] = {t: "does not exist" for t in failed if not any(t in ids for ids in groups.values())}
        for attempt in range(1, BASE_RUNS + 1):       # stops at the first run that charges a test: the answer is known
            if charged:
                break
            at_base: dict[str, str] = {}
            for folder, ids in sorted(groups.items()):
                found, why = _run_on_base(repo, folder, tree, ids, plugin_dir, scratch, python)
                if found is None:
                    print(notice(f"not compared with the base: {why}"))
                    return 3
                at_base.update(found)
            roots = (repo.resolve(), tree.resolve(), tree)
            for test_id, message in failed.items():
                if test_id not in at_base:
                    charged[test_id] = f"passes or does not exist (run {attempt} of {BASE_RUNS})"
                elif not same_failure(message, at_base[test_id], roots):
                    charged[test_id] = "fails differently"
    for test_id, word in sorted(charged.items()):
        print(error(f"this change's: {test_id} {word} on the base {base[:12]}"))
    if charged:
        return 1
    for test_id in sorted(failed):
        print(notice(f"failed on all {BASE_RUNS} runs of the base {base[:12]}, so it is not this change's: {test_id}"))
    return 0


def _compare_main(argv: list[str]) -> int:
    values = {"--base": "", "--log": "", "--project-dir": "."}
    if len(argv) % 2 or any(flag not in values for flag in argv[::2]):
        print("usage: eg_known_failures.py base-compare --base <commit> --log <file> [--project-dir <folder>]",
              file=sys.stderr)
        return 2
    values.update(zip(argv[::2], argv[1::2]))
    if not all((values["--base"], values["--log"])):
        print("base-compare needs --base and --log", file=sys.stderr)
        return 2
    return base_compare(Path(values["--log"]), values["--base"], values["--project-dir"])


# ---------------------------------------------------------------- command loop

def _command_main(argv: list[str]) -> int:
    usage = ("usage: eg_known_failures.py run [--record] <name> -- <command ...>\n"
             "       eg_known_failures.py check-commands <name> [<name> ...]\n"
             "       eg_known_failures.py base-compare --base <commit> --log <file>")
    if argv and argv[0] == "base-compare":
        return _compare_main(argv[1:])
    if not argv or argv[0] not in ("run", "check-commands"):
        print(usage, file=sys.stderr)
        return 2
    path = list_path()
    if argv[0] == "check-commands":
        names = set(argv[1:])
        if not names:
            print(usage, file=sys.stderr)
            return 2
        try:
            entries = load(path)
        except ListError as exc:
            print(error(str(exc)))
            return 1
        commands = {k[len(COMMAND_PREFIX):]: v for k, v in entries.items() if k.startswith(COMMAND_PREFIX)}
        stale = sorted(set(commands) - names)
        for name in stale:
            print(error(f"line {commands[name].line}: {COMMAND_PREFIX}{name} names no command of this loop; remove it"))
        print(notice(f"{len(commands)} known failing command(s) listed in {LIST_REL}"))
        return 1 if stale else 0
    rest = argv[1:]
    record = False
    if rest and rest[0] == "--record":
        record, rest = True, rest[1:]
    if len(rest) < 3 or rest[1] != "--":
        print(usage, file=sys.stderr)
        return 2
    name, command = rest[0], rest[2:]
    if record and _under_ci():
        print(error("--record under CI: the list is written on a developer machine and reviewed in a pull request"))
        return 2
    try:
        entries = load(path, require_filled=not record)
    except ListError as exc:
        print(error(str(exc)))
        return 1
    entry = entries.get(COMMAND_PREFIX + name)
    code = subprocess.call(command)
    if entry is None:
        if code != 0 and record:
            append(path, [COMMAND_PREFIX + name])
            print(notice(f"recorded {COMMAND_PREFIX}{name} in {path} with TODO fields; fill them before the pull request"))
        return code
    if code == 0:
        print(error(f"fixed: remove it. {COMMAND_PREFIX}{name} passed and is listed in {LIST_REL} (line {entry.line})"))
        return 1
    print(notice(f"{COMMAND_PREFIX}{name} failed as known ({entry.label()})"))
    return 0


if __name__ == "__main__":
    sys.exit(_command_main(sys.argv[1:]))
