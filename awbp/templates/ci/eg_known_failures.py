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

  A test file pytest cannot import only because a dependency the repository declares is not installed here (a light
  CI install) is reported as not run, with the dependency and the file that declares it, instead of a collection error
  that stops the run; every other collection error still fails. A not run file that ran on the base commit fails the
  run (coverage lost by the change). The rule is eg_environment_gaps.py's (shipped next to this file); without that
  file, with EG_ENVIRONMENT_GAPS=off, or with a pluggy older than 1.1, collection errors are left as they are.

Environment: EG_KNOWN_FAILURES names another file; EG_ENVIRONMENT_GAPS=off turns the environment gap rule off;
EG_BASE names the base commit (else the GitHub Actions event's).
Standard library only (pytest only when loaded as a plugin).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

LIST_REL = ".earned-green/known-failing-tests.txt"
GAPS_ENV = "EG_ENVIRONMENT_GAPS"
REPORT_ENV = "EG_GAPS_REPORT"  # eg_environment_gaps.REPORT_ENV: the base collection of a lost coverage check
_WRAPPER = False  # True once the collection report wrapper is registered (pluggy 1.1 and later)
LIST_ENV = "EG_KNOWN_FAILURES"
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
             "lost": {}, "unchecked": None, "base_files": {}, "gap_rule": _gap_rule(config)}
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
        Path(os.environ[REPORT_ENV]).write_text(json.dumps({"files": state["base_files"], "head_imports": imported}),
                                                encoding="utf-8")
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


# ---------------------------------------------------------------- command loop

def _command_main(argv: list[str]) -> int:
    usage = ("usage: eg_known_failures.py run [--record] <name> -- <command ...>\n"
             "       eg_known_failures.py check-commands <name> [<name> ...]")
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
