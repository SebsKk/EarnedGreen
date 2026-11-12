"""The read map for test selection: which project files read each non Python file, recorded on a full test run.

Loaded on full runs of the eg-required workflow with PYTEST_ADDOPTS="-p eg_read_map" (copied next to pytest like
eg_test_selection.py). With EG_READ_MAP_DIR set it installs one audit hook (sys.addaudithook) and records, under the
project dir (EG_READ_MAP_ROOT, else pytest's rootdir):
  readers   a non Python file opened for reading -> the project .py file whose code opened it (the first frame on
            the stack inside the project; an import time read counts for the module that does it)
  listers   a folder listed (os.listdir, os.scandir, glob) -> the project .py file that listed it
  spawners  the test file running when a child process starts (subprocess, os.system, exec, spawn): what a child
            reads is not traced, so a selector adds these tests whenever a non Python file changes
Each process (pytest-xdist workers too) writes one JSON file to EG_READ_MAP_DIR when pytest ends. Then

    python eg_read_map.py merge --dir D --commit SHA --out FILE

merges them into {"schema": 1, "commit", "readers", "listers", "spawners"}, the --read-map input of
awbp/test_select.py. Without EG_READ_MAP_DIR the plugin does nothing. Standard library and pytest only.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import threading
from pathlib import Path

ENV_DIR = "EG_READ_MAP_DIR"
ENV_ROOT = "EG_READ_MAP_ROOT"
SKIP_PARTS = {".git", "__pycache__", ".venv", "venv", "node_modules", "site-packages", "dist-packages"}
OPEN_EVENTS = {"open"}
# sqlite3 opens its database in C, with no "open" event; its own event names the file (0.7.12.1 review).
SQLITE_EVENTS = {"sqlite3.connect"}
LIST_EVENTS = {"os.listdir", "os.scandir"}
GLOB_EVENTS = {"glob.glob", "glob.glob/2"}
SPAWN_EVENTS = {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn"}
WATCHED = OPEN_EVENTS | SQLITE_EVENTS | LIST_EVENTS | GLOB_EVENTS | SPAWN_EVENTS
_SELF = os.path.normcase(os.path.abspath(__file__))
_SELF_STEM = Path(__file__).stem


class _State:
    def __init__(self) -> None:
        self.root = ""                     # normcased absolute project dir, no trailing separator
        self.root_prefix = ""
        self.readers: dict[str, set[str]] = {}
        self.listers: dict[str, set[str]] = {}
        self.spawners: set[str] = set()
        # importer (project file) -> project files it loaded with importlib.import_module (0.7.12.3): every call is
        # seen, a cached module too, so the selector can follow the dynamic imports static reading cannot.
        self.imports: dict[str, set[str]] = {}
        self.import_lines: dict[str, set[int]] = {}   # the lines whose import_module calls ran (every call site seen?)
        self.shared_spawn = False          # a child process started outside a test's call phase (a fixture)
        self.phase = ""                    # "call" while a test function itself runs
        self.current = ""                  # the test file (relative) being collected or run
        self.frame_cache: dict[str, str | None] = {}
        self.local = threading.local()
        self.installed = False

    def set_root(self, root: str) -> None:
        self.root = os.path.normcase(os.path.abspath(root)).rstrip("\\/")
        self.root_prefix = self.root + os.sep
        self.frame_cache.clear()

    def rel(self, path: str) -> str | None:
        """The path relative to the project dir with forward slashes, or None when outside it or in a skipped
        folder."""
        full = os.path.normcase(os.path.abspath(path))
        if full == self.root:
            return ""
        if not full.startswith(self.root_prefix):
            return None
        rel = full[len(self.root_prefix):].replace(os.sep, "/")
        if any(part in SKIP_PARTS for part in rel.split("/")):
            return None
        return rel

    def project_py(self, filename: str) -> str | None:
        found = self.frame_cache.get(filename, False)
        if found is False:
            found = None
            if filename.endswith(".py"):
                norm = os.path.normcase(os.path.abspath(filename))
                if norm != _SELF:
                    found = self.rel(filename) or None
            self.frame_cache[filename] = found
        return found

    def reader(self) -> str | None:
        """The project .py file whose code caused the event; None when the import system itself caused it (its
        folder listings and source reads are how modules load, not reads of data)."""
        frame = sys._getframe(2)
        while frame is not None:
            name = frame.f_code.co_filename
            if name.startswith("<frozen importlib"):
                return None
            found = self.project_py(name)
            if found:
                return found
            frame = frame.f_back
        return None

    def importer(self, depth: int = 2) -> tuple[str, int] | None:
        """(project .py file, line) of the code that ran an import: library frames first are passed."""
        frame = sys._getframe(depth)
        while frame is not None:
            found = self.project_py(frame.f_code.co_filename)
            if found:
                return found, frame.f_lineno
            frame = frame.f_back
        return None


STATE = _State()


def _path_of(value: object) -> str | None:
    if isinstance(value, (str, bytes, os.PathLike)):
        try:
            return os.fsdecode(os.fspath(value))
        except (TypeError, ValueError):
            return None
    return None


def _reads(mode: object, flags: object) -> bool:
    if isinstance(mode, str):
        return "r" in mode
    if isinstance(flags, int):
        return flags & (os.O_RDONLY | os.O_WRONLY | os.O_RDWR) != os.O_WRONLY
    return True


def _glob_dir(pattern: str, root_dir: object) -> str:
    parts = pattern.replace("\\", "/").split("/")
    literal = []
    for part in parts:
        if any(ch in part for ch in "*?["):
            break
        literal.append(part)
    else:
        literal = literal[:-1]
    folder = "/".join(literal) or "."
    base = _path_of(root_dir)
    return os.path.join(base, folder) if base and not os.path.isabs(folder) else folder


def _hook(event: str, args: tuple) -> None:
    if event not in WATCHED:
        return
    local = STATE.local
    if getattr(local, "busy", False) or not STATE.root:
        return
    local.busy = True
    try:
        if event in OPEN_EVENTS or event in SQLITE_EVENTS:
            path = _path_of(args[0]) if args else None
            if event in SQLITE_EVENTS:
                if not path or path == ":memory:" or path.startswith("file:"):
                    return
            elif not path or path.endswith((".py", ".pyc")) or not _reads(args[1] if len(args) > 1 else None,
                                                                            args[2] if len(args) > 2 else None):
                return
            rel = STATE.rel(path)
            if not rel or os.path.isdir(path):
                return
            who = STATE.reader()
            if who:
                STATE.readers.setdefault(rel, set()).add(who)
        elif event in LIST_EVENTS or event in GLOB_EVENTS:
            if event in GLOB_EVENTS:
                pattern = _path_of(args[0]) if args else None
                if not pattern:
                    return
                path = _glob_dir(pattern, args[2] if len(args) > 2 else None)
            else:
                path = _path_of(args[0]) if args and args[0] is not None else "."
                if path is None:
                    return
            rel = STATE.rel(path)
            if rel is None:
                return
            who = STATE.reader()
            if who:
                STATE.listers.setdefault(rel or ".", set()).add(who)
        else:
            # Outside a test's own call (collection, a fixture's setup, a session fixture) the child may serve every
            # later test, and its reads are not traced: the selector then runs every test for a data file change.
            # Only the project's own code counts: pytest-xdist and other plugins start workers outside any test,
            # and marking those shared would make every data change in such a repository run every test.
            caller = STATE.reader()
            if STATE.phase != "call" and caller:
                STATE.shared_spawn = True
            who = STATE.current or caller
            if who:
                STATE.spawners.add(who)
    except Exception:                      # noqa: BLE001  the hook must never break the code under test
        return
    finally:
        local.busy = False


def _record_import(module: object) -> None:
    local = STATE.local
    if getattr(local, "busy", False):
        return
    local.busy = True
    try:
        where = _path_of(getattr(module, "__file__", None))
        target = STATE.rel(where) if where and where.endswith(".py") else None
        found = STATE.importer(3)
        if found:
            who, line = found
            STATE.import_lines.setdefault(who, set()).add(line)
            if target and target != who:
                STATE.imports.setdefault(who, set()).add(target)
    except Exception:                      # noqa: BLE001  never break the code under test
        return
    finally:
        local.busy = False


def _wrap_import_module() -> None:
    original = importlib.import_module
    if getattr(original, "_eg_read_map", False):
        return

    def import_module(name, package=None):
        module = original(name, package)
        _record_import(module)
        return module

    import_module._eg_read_map = True          # type: ignore[attr-defined]
    import_module.__doc__ = original.__doc__
    importlib.import_module = import_module


def install(root: str) -> None:
    STATE.set_root(root)
    if not STATE.installed:
        sys.addaudithook(_hook)
        _wrap_import_module()
        STATE.installed = True


def _enabled() -> bool:
    return bool(os.environ.get(ENV_DIR, "").strip())


def dump(folder: str) -> Path:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"read-map-{os.getpid()}-{threading.get_ident()}.json"
    def snapshot(table: dict) -> dict:
        # A thread of the code under test may still add while this runs: copy, retrying a changed-size error.
        for _ in range(5):
            try:
                return {k: sorted(set(v)) for k, v in list(table.items()) if v}
            except RuntimeError:
                continue
        return {}

    data = {"root": STATE.root, "imports": snapshot(STATE.imports), "import_lines": snapshot(STATE.import_lines),
            "readers": snapshot(STATE.readers), "listers": snapshot(STATE.listers),
            "spawners": sorted(set(STATE.spawners)), "shared_spawn": STATE.shared_spawn}
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, sort_keys=True)
    return target


# ---------------------------------------------------------------- pytest hooks

def pytest_configure(config):
    if not _enabled():
        return
    root = os.environ.get(ENV_ROOT, "").strip() or str(getattr(config, "rootpath", None) or config.rootdir)
    install(root)


def _set_current(path: object) -> str:
    before = STATE.current
    text = _path_of(path)
    rel = STATE.rel(text) if text and text.endswith(".py") else None
    if rel:
        STATE.current = rel
    return before


def pytest_unconfigure(config):
    if _enabled() and STATE.installed:
        try:
            dump(os.environ[ENV_DIR])
        except OSError as exc:
            sys.stderr.write(f"eg read map: could not write ({type(exc).__name__}: {exc})\n")


try:
    import pytest
except ImportError:                      # imported outside pytest (the merge command): no hook wrappers needed
    pytest = None

if pytest is not None:
    @pytest.hookimpl(hookwrapper=True)
    def pytest_make_collect_report(collector):
        before = _set_current(getattr(collector, "path", None)) if _enabled() else None
        try:
            yield
        finally:
            if before is not None:
                STATE.current = before

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(item):
        STATE.phase = "call"
        try:
            yield
        finally:
            STATE.phase = ""

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_protocol(item, nextitem):
        before = _set_current(getattr(item, "path", None)) if _enabled() else None
        try:
            yield
        finally:
            if before is not None:
                STATE.current = before


# ---------------------------------------------------------------- merge

def merge(folder: Path, commit: str, complete: bool = False) -> dict:
    """The merged map. complete is set only when asked (the workflow asks when the tests step passed) and at least
    one process wrote a readable part: an empty map from a run that died early must never read as "nothing reads"."""
    readers: dict[str, set[str]] = {}
    listers: dict[str, set[str]] = {}
    spawners: set[str] = set()
    imports: dict[str, set[str]] = {}
    lines: dict[str, set[int]] = {}
    shared = False
    parts = 0
    for part in sorted(folder.glob("read-map-*.json")) if folder.is_dir() else []:
        try:
            data = json.loads(part.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        parts += 1
        shared = shared or data.get("shared_spawn") is not False
        for key, items in (data.get("readers") or {}).items():
            readers.setdefault(key, set()).update(i for i in items if i.endswith(".py"))
        for key, items in (data.get("listers") or {}).items():
            listers.setdefault(key, set()).update(i for i in items if i.endswith(".py"))
        spawners.update(data.get("spawners") or [])
        for key, items in (data.get("imports") or {}).items():
            imports.setdefault(key, set()).update(i for i in items if i.endswith(".py"))
        for key, items in (data.get("import_lines") or {}).items():
            lines.setdefault(key, set()).update(i for i in items if isinstance(i, int))
    return {"schema": 1, "commit": commit, "complete": bool(complete and parts), "parts": parts,
            "readers": {k: sorted(v) for k, v in sorted(readers.items()) if v},
            "listers": {k: sorted(v) for k, v in sorted(listers.items()) if v},
            "spawners": sorted(spawners), "shared_spawn": shared,
            "imports": {k: sorted(v) for k, v in sorted(imports.items()) if v},
            "import_lines": {k: sorted(v) for k, v in sorted(lines.items()) if v}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Merge the per process read map files of a full test run.")
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("merge")
    m.add_argument("--dir", required=True)
    m.add_argument("--commit", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--complete", action="store_true", help="the tests passed: mark the map usable (needs a part)")
    args = parser.parse_args(argv)
    data = merge(Path(args.dir), args.commit.strip(), args.complete)
    if args.complete and not data["complete"]:
        print("read map: no process wrote a part, so this run says nothing about reads; not marked complete")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, sort_keys=True)
        handle.write("\n")
    print(f"read map {args.commit.strip()[:12]}: {len(data['readers'])} file(s) read, {len(data['listers'])} "
          f"folder(s) listed, {len(data['spawners'])} test(s) start child processes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
