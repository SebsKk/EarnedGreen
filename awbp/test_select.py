#!/usr/bin/env python3
"""Change based test selection for the Earned Green shared CI workflow: which pytest files a change needs.

    python -B awbp/test_select.py --base <sha or empty> --root <project dir> --out <file>
                                  [--event <github event name>] [--default-branch-push] [--read-map <json>]

Writes to --out the single line ALL, the single line NONE (documentation only), the single line NOTESTS (only non
Python files no test reads changed: no test runs, every other check does), or one test file path per line (relative
to --root, forward slashes), and prints one paragraph saying why. Exit 0 always; exit 3 on an internal error (the caller then
runs everything). Standard library only; reads git and the files under --root, never writes anything else.

The rules, in order; ALL wins whenever the selector is unsure:
  ALL   no base, a base that is not a commit, an event other than push, pull
        request or merge group, a Node project (package.json in --root), pytest run with --doctest-modules or a
        custom python_files with a folder in it, a change to conftest.py, pytest.ini, pyproject.toml, setup.cfg,
        tox.ini, requirements*, Pipfile*, package.json, any lockfile, .github/, .earned-green/, an __init__.py
        under tests, a non Python file tests may read (anything under tests or inside a package, other than
        Python), any file it cannot map, a change outside --root that is not documentation, more than
        MAX_CHANGED changed Python files. A push to the default branch selects against its before commit like a
        pull request (0.7.12.1).
  map   with --read-map (written by awbp/eg_read_map.py on a full run of an ancestor of the base), a changed non
        Python file the map's commit had is not unmapped: its readers are the files the run saw reading it or
        listing a folder above it, plus Python files changed since the map's commit that name it. A reading test
        is selected, a reading module counts as changed, and every test that starts a child process (not traced)
        is selected. A file the map's commit did not have: ALL. Only unread non Python files: NOTESTS.
  NONE  only documentation changed: a *.md, *.rst or image file at the top of the project dir or the repository,
        or a *.md, *.rst, *.txt or image file under a top level docs/ folder. Nothing deeper counts, since code
        and tests read prompts, templates, fixtures and images there. A rename counts both of its paths. This
        holds for Node projects too: the shared workflow's docs only fast path reads this NONE.
  ALL   an empty change.
  list  the changed test files, plus every test file that imports, directly or through the project's own
        modules, a changed Python module (deleted and renamed files included, by their old path too). A test
        depends on its imports, on the conftest.py files above it and on pytest -p plugins; an import is ast
        based (absolute, relative, from x import submodule, package __init__ re exports). A module is known by
        every dotted suffix of its path, so src layout, project dirs and sys.path tricks inside --root resolve.
        A string that names a project module ("app.a.func" in mock.patch) or a project file name ("script.py")
        counts as an import. A dynamic import (importlib.import_module or __import__ with a computed name,
        spec_from_file_location, run_path, load_source) in a test or a module on its path, or a file that does
        not parse, makes that test always selected.
  ALL   when the change touches Python source and the rules above select no test.
"""
from __future__ import annotations

import argparse
import ast
import configparser
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True

MAX_CHANGED = 200
EVENTS = {"push", "pull_request", "pull_request_target", "merge_group"}
CONFIG_NAMES = {"conftest.py", "pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini", "setup.py", "package.json",
                "package-lock.json", "pnpm-lock.yaml", "npm-shrinkwrap.json", "uv.lock", "poetry.lock"}
CONFIG_TOP = {".github", ".earned-green"}
DOC_SUFFIXES = {".md", ".rst", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".bmp"}
DOCS_DIR_SUFFIXES = DOC_SUFFIXES | {".txt"}
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "site-packages", "build", "dist", "CVS", "_darcs"}
DEFAULT_TEST_FILES = ("test_*.py", "*_test.py")
DYNAMIC_CALLS = {"spec_from_file_location", "module_from_spec", "load_source", "load_module", "run_path",
                 "run_module", "exec_module"}
NAMED_IMPORT_CALLS = {"import_module", "__import__", "importorskip"}
DOTTED = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)+$")
PY_FILE = re.compile(r"[\w.-]+\.py$")
CODE_IMPORT = re.compile(r"^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]+\(?([\w ,\t]+)|import[ \t]+([\w., \t]+))",
                         re.MULTILINE)


class Unsure(Exception):
    """The selector cannot decide safely: run everything, and say why."""


# ---------------------------------------------------------------- git

def _git(top: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(top), *args], capture_output=True, stdin=subprocess.DEVNULL)


def _is_commit(top: Path, ref: str) -> bool:
    return _git(top, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0


def changed_paths(top: Path, base: str) -> list[tuple[str, list[str]]]:
    """(status, paths relative to the repository top) for every change between the merge base of `base` and HEAD,
    and HEAD; a rename or copy lists the old and the new path."""
    merge = _git(top, "merge-base", base, "HEAD")
    if merge.returncode != 0:
        raise Unsure(f"git finds no merge base of {base[:12]} and HEAD (a shallow clone?)")
    start = merge.stdout.decode().strip()
    out = _git(top, "-c", "core.quotepath=false", "diff", "--name-status", "-z", "-M", "--no-ext-diff", start, "HEAD")
    if out.returncode != 0:
        raise Unsure(f"git diff failed: {out.stderr.decode(errors='replace').strip()[:200]}")
    fields = out.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    result, i = [], 0
    while i < len(fields) and fields[i]:
        status = fields[i]
        count = 2 if status[:1] in ("R", "C") else 1
        parts = fields[i + 1:i + 1 + count]
        paths = []
        if parts:
            paths.append(parts[0])
        if count == 2 and len(parts) == 2:
            paths.append(parts[1])
        result.append((status[:1], paths))
        i += 1 + count
    return result


# ---------------------------------------------------------------- pytest configuration

@dataclass
class Config:
    testpaths: list[str] = field(default_factory=list)
    python_files: tuple[str, ...] = DEFAULT_TEST_FILES
    doctest: bool = False
    plugins: list[str] = field(default_factory=list)


def _ini_section(path: Path, section: str) -> dict | None:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(path.read_text(encoding="utf-8-sig", errors="replace"))
    except (configparser.Error, OSError) as exc:
        raise Unsure(f"{path.name} cannot be read ({type(exc).__name__})") from exc
    return dict(parser[section]) if parser.has_section(section) else None


def _pyproject(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        import tomllib
    except ImportError:
        if "[tool.pytest" in text:
            raise Unsure("pyproject.toml has pytest settings and this Python has no tomllib to read them")
        return None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise Unsure("pyproject.toml does not parse") from exc
    found = data.get("tool", {}).get("pytest", {}).get("ini_options")
    if found is None:
        return None
    return {k: (" ".join(map(str, v)) if isinstance(v, list) else str(v)) for k, v in found.items()}


def _options_in(folder: Path) -> dict | None:
    """The pytest options of the configuration file pytest would pick in `folder`, or None."""
    for name, section in (("pytest.ini", "pytest"), (".pytest.ini", "pytest"), ("pyproject.toml", None),
                          ("tox.ini", "pytest"), ("setup.cfg", "tool:pytest")):
        path = folder / name
        if not path.is_file():
            continue
        options = _pyproject(path) if section is None else _ini_section(path, section)
        if options is not None or name in ("pytest.ini", ".pytest.ini"):
            return options or {}
    return None


def read_config(root: Path, top: Path | None = None) -> Config:
    """The pytest settings that decide which files are tests, read the way pytest picks its configuration file:
    in the project dir, else in a folder above it up to the repository top."""
    options = _options_in(root)
    if options is None and top is not None and root != top and top in root.parents:
        for folder in root.parents:
            options = _options_in(folder)
            if options is not None:
                if options.get("testpaths") or options.get("python_files"):
                    raise Unsure(f"the pytest configuration in {folder.name or folder} above the project dir sets "
                                 "testpaths or python_files")
                break
            if folder == top:
                break
    cfg = Config()
    if not options:
        return cfg
    cfg.testpaths = (options.get("testpaths") or "").split()
    if any(ch in p for p in cfg.testpaths for ch in "*?["):
        raise Unsure("testpaths uses a glob")
    if options.get("python_files"):
        cfg.python_files = tuple(options["python_files"].split())
        if any("/" in p or "\\" in p for p in cfg.python_files):
            raise Unsure("python_files names a folder")
    try:
        addopts = shlex.split(options.get("addopts") or "")
    except ValueError as exc:
        raise Unsure("addopts does not parse") from exc
    cfg.doctest = any(a.startswith("--doctest-modules") for a in addopts)
    for i, arg in enumerate(addopts):
        name = addopts[i + 1] if arg == "-p" and i + 1 < len(addopts) else arg[2:] if arg.startswith("-p") else ""
        if name and not name.startswith("no:"):
            cfg.plugins.append(name)
    return cfg


# ---------------------------------------------------------------- classifying a change

def _parts(rel: str) -> tuple[str, ...]:
    return PurePosixPath(rel).parts


def _in_tests(rel: str, cfg: Config) -> bool:
    parts = _parts(rel)
    if any(p in ("tests", "test", "testing") for p in parts[:-1]):
        return True
    return any(rel.startswith(t.rstrip("/") + "/") for t in cfg.testpaths if t not in (".", "./"))


def _in_package(rel: str, root: Path) -> bool:
    parts = _parts(rel)
    return any((root.joinpath(*parts[:i]) / "__init__.py").is_file() for i in range(1, len(parts)))


def is_test_file(rel: str, cfg: Config) -> bool:
    name = PurePosixPath(rel).name
    return name != "conftest.py" and any(fnmatch.fnmatch(name, p) for p in cfg.python_files)


def is_doc_path(rel: str) -> bool:
    """Documentation no code reads: a doc or image file at the top of the folder, or a doc, .txt or image file under
    its top level docs/ folder (R-0710-03)."""
    parts = _parts(rel)
    suffix = PurePosixPath(rel).suffix.lower()
    if len(parts) > 1 and parts[0] == "docs":
        return suffix in DOCS_DIR_SUFFIXES
    return len(parts) == 1 and suffix in DOC_SUFFIXES


def _is_doc(rel: str, root: Path, cfg: Config) -> bool:
    return is_doc_path(rel)


def classify(rel: str, root: Path, cfg: Config) -> str:
    """config, doc, python or unmapped, for a path relative to --root."""
    name = PurePosixPath(rel).name
    parts = _parts(rel)
    if parts and parts[0] in CONFIG_TOP:
        return "config"
    if (name in CONFIG_NAMES or name.startswith("requirements") or name.startswith("Pipfile")
            or name.endswith(".lock") or name.endswith("-lock.json") or name.endswith("-lock.yaml")):
        return "config"
    if name.endswith(".py"):
        if name == "__init__.py" and _in_tests(rel, cfg):
            return "config"
        return "python"
    if _is_doc(rel, root, cfg):
        return "doc"
    return "unmapped"


def _classify_top(rel_top: str, prefix: str, root: Path, cfg: Config) -> tuple[str, str]:
    """(class, path relative to --root) for a path relative to the repository top."""
    parts = _parts(rel_top)
    if parts and parts[0] in CONFIG_TOP:
        return "config", rel_top
    if prefix:
        if not rel_top.startswith(prefix + "/"):
            if is_doc_path(rel_top):
                return "doc", rel_top
            return "outside", rel_top
        rel_top = rel_top[len(prefix) + 1:]
    return classify(rel_top, root, cfg), rel_top


# ---------------------------------------------------------------- the import graph

def _walk_python(root: Path) -> list[str]:
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS and not d.endswith(".egg-info")
                   and not (Path(folder) / d / "pyvenv.cfg").exists()]
        rel_folder = Path(folder).relative_to(root).as_posix()
        for name in files:
            if name.endswith(".py"):
                found.append(name if rel_folder == "." else f"{rel_folder}/{name}")
    return sorted(found)


def module_names(rel: str) -> list[str]:
    """Every dotted suffix of a file's module path: a/b/c.py is a.b.c, b.c and c; a/b/__init__.py is a.b and b."""
    parts = list(_parts(rel))
    parts[-1] = parts[-1][:-3]
    if parts[-1] == "__init__":
        parts.pop()
    return [".".join(parts[i:]) for i in range(len(parts))]


def index_add(index: dict, rel: str) -> None:
    for name in module_names(rel):
        index.setdefault(name, set()).add(rel)
    index.setdefault("file:" + PurePosixPath(rel).name, set()).add(rel)


def _relative_targets(rel: str, level: int, module: str | None, names: list[str]) -> list[str]:
    folder = PurePosixPath(rel).parent
    for _ in range(level - 1):
        folder = folder.parent
    base = folder.joinpath(*module.split(".")) if module else folder
    out = [str(base) + ".py", str(base / "__init__.py"), str(folder / "__init__.py")]
    for name in names:
        out += [str(base / name) + ".py", str(base / name / "__init__.py")]
    return [PurePosixPath(p).as_posix() for p in out]


def parse_file(path: Path, rel: str) -> tuple[set[str], set[str], set[str], bool]:
    """(dotted names imported, files imported by relative path, strings to resolve, dynamic) for one file. A file
    that does not parse is dynamic: what it imports is unknown."""
    try:
        tree = ast.parse(path.read_bytes(), filename=rel)
    except (SyntaxError, ValueError, OSError):
        return set(), set(), set(), True
    names: list[str] = []
    files: list[str] = []
    strings: set[str] = set()
    dynamic = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            members = [a.name for a in node.names if a.name != "*"]
            if node.level:
                files += _relative_targets(rel, node.level, node.module, members)
                continue
            base = node.module or ""
            names.append(base)
            for alias in node.names:
                if alias.name != "*":
                    names.append(f"{base}.{alias.name}" if base else alias.name)
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if called in NAMED_IMPORT_CALLS:
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    names.append(first.value)
                else:
                    dynamic = True
            elif called in DYNAMIC_CALLS:
                dynamic = True
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            strings.add(node.value)
            if "import" in node.value:            # code run by python -c or exec: its imports count too
                names += code_imports(node.value)
    return {n for n in names if n}, set(files), strings, dynamic


def code_imports(text: str) -> list[str]:
    """Module names imported by Python code held in a string (import x.y; from x import y, z)."""
    found = []
    for module, members, plain in CODE_IMPORT.findall(text):
        if module:
            found.append(module)
            found += [f"{module}.{m.split()[0]}" for m in members.split(",") if m.split()]
        else:
            found += [m.strip().split(" ")[0] for m in plain.split(",") if m.strip()]
    return [n for n in found if n and not n.startswith(".")]


def _resolve(index: dict, names: set[str], strings: set[str]) -> set[str]:
    found: set[str] = set()
    for name in names:
        bits = name.split(".")
        for i in range(1, len(bits) + 1):
            found |= index.get(".".join(bits[:i]), set())
    for text in strings:
        if DOTTED.match(text):
            bits = text.split(".")
            for i in range(1, len(bits) + 1):
                found |= index.get(".".join(bits[:i]), set())
        elif PY_FILE.search(text):
            base_name = PY_FILE.search(text).group(0).rsplit("/", 1)[-1]
            if base_name not in ("__init__.py", "conftest.py"):
                found |= index.get("file:" + base_name, set())
    return found


def build_graph(root: Path, files: list[str], phantoms: set[str], cfg: Config) -> tuple[dict, set[str]]:
    """file -> files it depends on, and the files with a dynamic import (or that do not parse)."""
    index: dict = {}
    for rel in files:
        index_add(index, rel)
    for gone in phantoms:                     # deleted files and old names of renamed files: importers still name them
        index_add(index, gone)
    known = set(files) | phantoms
    conftest_of: dict[str, set[str]] = {}
    for rel in files:
        if PurePosixPath(rel).name == "conftest.py":
            conftest_of.setdefault(PurePosixPath(rel).parent.as_posix(), set()).add(rel)
    plugins = _resolve(index, set(cfg.plugins), set())
    graph: dict[str, set[str]] = {}
    tainted: set[str] = set()
    for rel in files:
        names, rel_files, strings, dynamic = parse_file(root / rel, rel)
        if dynamic:
            tainted.add(rel)
        edges = _resolve(index, names, strings) | (rel_files & known)
        if is_test_file(rel, cfg) or PurePosixPath(rel).name == "conftest.py":
            folder = PurePosixPath(rel).parent
            conftests = set()
            for parent in (folder, *folder.parents):
                conftests |= conftest_of.get(parent.as_posix(), set())
            edges |= conftests
            edges |= plugins
        edges.discard(rel)
        graph[rel] = edges
    return graph, tainted


def _reach(graph: dict, targets: set[str]) -> set[str]:
    """Every file that depends, directly or transitively, on one of `targets` (the targets included)."""
    reverse: dict[str, set[str]] = {}
    for src, deps in graph.items():
        for dep in deps:
            reverse.setdefault(dep, set()).add(src)
    seen = set(targets)
    stack = list(targets)
    while stack:
        current = stack.pop()
        for parent in reverse.get(current, ()):
            if parent not in seen:
                seen.add(parent)
                stack.append(parent)
    return seen


# ---------------------------------------------------------------- the decision

@dataclass
class ReadMap:
    """What a full run recorded (awbp/eg_read_map.py): which project files read, or listed the folder of, each
    non Python file, and which tests start child processes (not traced). Paths are relative to --root."""
    commit: str
    readers: dict[str, set[str]]
    listers: dict[str, set[str]]
    spawners: set[str]
    # A child process started while a test was being set up or collected (a fixture, often session wide): every
    # later test may use it and its reads are not traced, so a changed data file cannot be mapped.
    shared_spawn: bool = False
    # Project file -> the project files it loaded with importlib.import_module during the full run (0.7.12.3).
    imports: dict[str, set[str]] = field(default_factory=dict)
    # Project file -> the lines whose import_module calls ran in the full run.
    import_lines: dict[str, set[int]] = field(default_factory=dict)


def import_module_sites(path: Path) -> list[tuple[int, int]] | None:
    """The (first, last) lines of every importlib.import_module call with a computed name, when those are the file's
    only dynamic imports: the one kind the read map records call by call. None for anything else (__import__,
    importorskip, exec_module, run_path, a file that does not parse): its dynamic imports stay unknown."""
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError, OSError):
        return None
    sites: list[tuple[int, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        called = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
        if called in DYNAMIC_CALLS:
            return None
        if called in NAMED_IMPORT_CALLS:
            first = node.args[0] if node.args else None
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                continue
            if called != "import_module":
                return None
            sites.append((node.lineno, getattr(node, "end_lineno", None) or node.lineno))
    return sites


def every_site_ran(sites: list[tuple[int, int]], lines: set[int]) -> bool:
    """Each import_module call site ran at least once in the full run (a call behind an untaken branch did not, and
    what it would import is unknown)."""
    return all(any(first <= line <= last for line in lines) for first, last in sites)


def _str_sets(value: object) -> dict[str, set[str]]:
    if not isinstance(value, dict):
        raise ValueError("a section is not an object")
    out: dict[str, set[str]] = {}
    for key, items in value.items():
        if not isinstance(key, str) or not isinstance(items, list) or not all(isinstance(i, str) for i in items):
            raise ValueError("a section entry is not a list of paths")
        out[key] = set(items)
    return out


def _int_sets(value: object) -> dict[str, set[int]]:
    if not isinstance(value, dict):
        raise ValueError("a section is not an object")
    out: dict[str, set[int]] = {}
    for key, items in value.items():
        if not isinstance(key, str) or not isinstance(items, list) or not all(type(i) is int for i in items):
            raise ValueError("a section entry is not a list of line numbers")
        out[key] = set(items)
    return out


def load_read_map(path: str, top: Path, base: str) -> tuple[ReadMap | None, str]:
    """(the map, "") when it is usable for this base, else (None, why not)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"the read map cannot be read ({type(exc).__name__})"
    try:
        if not isinstance(data, dict) or data.get("schema") != 1:
            return None, "the read map has an unknown schema"
        # Only a map from a full run whose tests ran and recorded something is a statement about reads; an empty map
        # from a run that died at install or collection would say no test reads anything.
        if data.get("complete") is not True:
            return None, "the read map is not from a complete full run"
        commit = data.get("commit")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            return None, "the read map names no commit"
        spawners = data.get("spawners", [])
        if not isinstance(spawners, list) or not all(isinstance(s, str) for s in spawners):
            return None, "the read map's spawners are not a list of paths"
        found = ReadMap(commit, _str_sets(data.get("readers", {})), _str_sets(data.get("listers", {})), set(spawners),
                        data.get("shared_spawn") is not False, _str_sets(data.get("imports", {})),
                        _int_sets(data.get("import_lines", {})))
    except ValueError as exc:
        return None, f"the read map is malformed ({exc})"
    if not _is_commit(top, commit):
        return None, f"the read map's commit {commit[:12]} is not in this clone"
    if _git(top, "merge-base", "--is-ancestor", commit, base).returncode != 0:
        return None, f"the read map's commit {commit[:12]} is not an ancestor of the base"
    return found, ""


def _parents(rel: str) -> list[str]:
    """Every folder above a path relative to --root, '.' included."""
    parent = PurePosixPath(rel).parent
    return [p.as_posix() for p in (parent, *parent.parents)]


def data_readers(rel: str, top: Path, prefix: str, root: Path, base: str, rmap: ReadMap,
                 window: list[str]) -> set[str]:
    """The project files that read a changed non Python file: recorded readers, readers of a folder above it, and
    Python files changed since the map's commit that name the file (their reads were not recorded yet)."""
    found = set(rmap.readers.get(rel, set()))
    for folder in _parents(rel):
        found |= rmap.listers.get(folder, set())
    name = PurePosixPath(rel).name
    for py in window:
        texts = []
        shown = _git(top, "show", f"{base}:{prefix + '/' if prefix else ''}{py}")
        if shown.returncode == 0:
            texts.append(shown.stdout.decode("utf-8", errors="replace"))
        try:
            texts.append((root / py).read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
        if any(name in text for text in texts):
            found.add(py)
    return found


def _window(top: Path, prefix: str, start: str, base: str) -> list[str]:
    """Python files (relative to --root) changed between the map's commit and the base."""
    out = _git(top, "-c", "core.quotepath=false", "diff", "--name-only", "-z", "--no-ext-diff", start, base)
    if out.returncode != 0:
        raise Unsure(f"git diff from the read map's commit failed: {out.stderr.decode(errors='replace').strip()[:200]}")
    found = []
    for rel_top in out.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
        if not rel_top.endswith(".py"):
            continue
        if prefix:
            if not rel_top.startswith(prefix + "/"):
                continue
            rel_top = rel_top[len(prefix) + 1:]
        found.append(rel_top)
    return found


def decide(base: str, root: Path, event: str, default_branch_push: bool,
           read_map: str = "") -> tuple[str, list[str], str]:
    """(verdict ALL, NONE, NOTESTS or LIST, test files, reason). A push to the default branch (default_branch_push)
    selects against its before commit exactly as a pull request does against its base."""
    if not base:
        raise Unsure("no base commit was given")
    if event and event not in EVENTS:
        raise Unsure(f"the event is {event}, not a push or pull request")
    if not root.is_dir():
        raise Unsure(f"the project dir {root} does not exist")
    top_out = _git(root, "rev-parse", "--show-toplevel")
    if top_out.returncode != 0:
        raise Unsure("the project dir is not in a git repository")
    top = Path(top_out.stdout.decode().strip()).resolve()
    if not _is_commit(top, base):
        raise Unsure(f"the base {base[:40]} is not a commit in this clone")
    node = (root / "package.json").is_file()
    cfg = read_config(root, top)
    if cfg.doctest:
        raise Unsure("pytest runs with --doctest-modules, so every module is a test")
    prefix = root.resolve().relative_to(top).as_posix()
    prefix = "" if prefix == "." else prefix
    changes = changed_paths(top, base)
    if not changes:
        raise Unsure("the change touches no file")
    rmap, map_note = (load_read_map(read_map, top, base) if read_map else (None, ""))
    python_changed: set[str] = set()
    phantoms: set[str] = set()
    data_changed: list[str] = []
    relevant = False
    for status, paths in changes:
        for i, rel_top in enumerate(paths):
            kind, rel = _classify_top(rel_top, prefix, root, cfg)
            if kind == "doc":
                continue
            if kind == "unmapped" and rmap is not None:
                # A file the map's commit did not have was never read by its run: its readers are unknown.
                if _git(top, "cat-file", "-e", f"{rmap.commit}:{rel_top}").returncode != 0:
                    raise Unsure(f"{rel_top} changed, a file the read map ({rmap.commit[:12]}) does not know")
                relevant = True
                data_changed.append(rel)
                continue
            if kind in ("config", "outside", "unmapped"):
                what = {"config": "a configuration or CI file", "outside": "a file outside the project dir",
                        "unmapped": "a file the selector cannot map to tests"}[kind]
                raise Unsure(f"{rel_top} changed, {what}" + (f" ({map_note})" if kind == "unmapped" and map_note
                                                              else ""))
            relevant = True
            python_changed.add(rel)
            gone = status == "D" or (status == "R" and i == 0)
            if gone:
                phantoms.add(rel)
    if not relevant:
        return "NONE", [], (f"only documentation changed ({len(changes)} file(s)), so no test needs to run")
    data_tests: set[str] = set()
    data_modules: set[str] = set()
    data_note = ""
    if data_changed:
        if rmap.shared_spawn:
            raise Unsure(f"{data_changed[0]} changed, and a fixture starts a child process the read map cannot see into")
        window = _window(top, prefix, rmap.commit, base)
        unread = 0
        for rel in data_changed:
            readers = data_readers(rel, top, prefix, root, base, rmap, window)
            if not readers:
                unread += 1
            for reader in readers:
                (data_tests if is_test_file(reader, cfg) else data_modules).add(reader)
        data_note = (f"{len(data_changed)} non Python file(s) mapped through the read map of {rmap.commit[:12]}"
                     f" ({len(data_tests)} reading test(s), {len(data_modules)} reading module(s), {unread} read by no"
                     f" test, {len(rmap.spawners)} test(s) starting child processes added)")
    if node:
        raise Unsure("this is a Node project (package.json); Node selection is out of scope")
    if len(python_changed) > MAX_CHANGED:
        raise Unsure(f"{len(python_changed)} Python files changed, more than {MAX_CHANGED}")
    files = _walk_python(root)
    tests = [rel for rel in files if is_test_file(rel, cfg)]
    if cfg.testpaths and not any(t in (".", "./") for t in cfg.testpaths):
        tests = [rel for rel in tests if any(rel == t.rstrip("/") or rel.startswith(t.rstrip("/") + "/")
                                             for t in cfg.testpaths)]
    test_set = set(tests)
    graph, tainted = build_graph(root, files, phantoms - set(files), cfg)
    # A file whose only dynamic imports are importlib.import_module calls, recorded by the full run and unchanged
    # since, imports exactly what the run saw it import (0.7.12.3): its tests follow those edges instead of always
    # running. Changed since the map, or another kind of dynamic import, and it stays dynamic.
    # A Python file new since the map, under a folder a loader loads from, may be loaded by it too (a new client app):
    # that loader stays dynamic.
    followed: list[str] = []
    if rmap is not None and tainted:
        changed_since = set(_window(top, prefix, rmap.commit, base)) | python_changed
        new_since = {rel for rel in changed_since
                     if _git(top, "cat-file", "-e", f"{rmap.commit}:{prefix + '/' if prefix else ''}{rel}").returncode != 0}
        known_files = set(files)
        for rel in sorted(tainted):
            targets = rmap.imports.get(rel)
            if not targets or rel in changed_since:
                continue
            sites = import_module_sites(root / rel)
            if sites is None or not every_site_ran(sites, rmap.import_lines.get(rel, set())):
                continue
            folders = {PurePosixPath(t).parent.as_posix() for t in targets}
            if any(folder == "." or new.startswith(folder + "/") for folder in folders for new in new_since):
                continue
            graph[rel] = graph.get(rel, set()) | (targets & known_files)
            tainted.discard(rel)
            followed.append(rel)
    hit = _reach(graph, python_changed)
    mapped = {rel for rel in hit if rel in test_set}
    if python_changed and not mapped:
        raise Unsure(f"{len(python_changed)} Python file(s) changed and no test imports them "
                     f"({', '.join(sorted(python_changed)[:5])})")
    from_data: set[str] = set()
    if data_changed:
        module_hit = {rel for rel in _reach(graph, data_modules) if rel in test_set}
        if data_modules and not module_hit:
            raise Unsure(f"a changed non Python file is read by {', '.join(sorted(data_modules)[:3])}, which no test"
                         " imports")
        from_data = module_hit | (data_tests & test_set) | (rmap.spawners & test_set)
    if not python_changed and not from_data:
        return "NOTESTS", [], (f"only non Python files changed and no test reads them: {data_note}")
    always = _reach(graph, tainted)
    always_tests = {rel for rel in always if rel in test_set}
    selected = sorted(mapped | from_data | always_tests)
    if len(selected) == len(tests):
        raise Unsure(f"every one of the {len(tests)} test files is selected")
    reason = (f"{len(python_changed)} Python file(s) changed ({', '.join(sorted(python_changed)[:5])}"
              f"{', ...' if len(python_changed) > 5 else ''}); selected {len(selected)} of {len(tests)} test files: "
              f"{len(mapped)} changed or importing a changed module"
              + (f", {len(from_data - mapped)} more reading a changed non Python file" if from_data - mapped else "")
              + (f", {len(always_tests - mapped - from_data)} more always run because a dynamic import is on their"
                 " path" if always_tests - mapped - from_data else "")
              + (f"; the dynamic imports of {len(followed)} file(s) followed through the read map"
                 f" ({', '.join(followed[:3])})" if followed else "")
              + (f". {data_note}" if data_note else "") + ".")
    return "LIST", selected, reason


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", default="")
    parser.add_argument("--root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--event", default="")
    parser.add_argument("--default-branch-push", action="store_true")
    parser.add_argument("--read-map", default="")
    args = parser.parse_args(argv)
    out = Path(args.out)
    try:
        try:
            verdict, selected, reason = decide(args.base.strip(), Path(args.root).resolve(), args.event.strip(),
                                               args.default_branch_push, args.read_map.strip())
        except Unsure as exc:
            verdict, selected, reason = "ALL", [], f"Running all tests: {exc}."
        body = "\n".join(selected) if verdict == "LIST" else verdict
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body + "\n")
        print(reason if verdict != "LIST" else f"Running selected tests: {reason}")
        return 0
    except Exception as exc:                      # noqa: BLE001  any surprise: the caller runs everything
        print(f"test selection internal error ({type(exc).__name__}: {exc}); run all tests", file=sys.stderr)
        try:
            with open(out, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("ALL\n")
        except OSError:
            pass
        return 3


if __name__ == "__main__":
    sys.exit(main())
