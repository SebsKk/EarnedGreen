#!/usr/bin/env python3
"""Change based test selection for the Earned Green shared CI workflow: which pytest files a change needs.

    python -B awbp/test_select.py --base <sha or empty> --root <project dir> --out <file>
                                  [--event <github event name>] [--default-branch-push]

Writes to --out the single line ALL, the single line NONE, or one test file path per line (relative to --root,
forward slashes), and prints one paragraph saying why. Exit 0 always; exit 3 on an internal error (the caller then
runs everything). Standard library only; reads git and the files under --root, never writes anything else.

The rules, in order; ALL wins whenever the selector is unsure:
  ALL   no base, a base that is not a commit, a push to the default branch, an event other than push, pull
        request or merge group, a Node project (package.json in --root), pytest run with --doctest-modules or a
        custom python_files with a folder in it, a change to conftest.py, pytest.ini, pyproject.toml, setup.cfg,
        tox.ini, requirements*, Pipfile*, package.json, any lockfile, .github/, .earned-green/, an __init__.py
        under tests, a non Python file tests may read (anything under tests or inside a package, other than
        Python), any file it cannot map, a change outside --root that is not documentation, more than
        MAX_CHANGED changed Python files.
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

def decide(base: str, root: Path, event: str, default_branch_push: bool) -> tuple[str, list[str], str]:
    """(verdict ALL, NONE or LIST, test files, reason)."""
    if not base:
        raise Unsure("no base commit was given")
    if event and event not in EVENTS:
        raise Unsure(f"the event is {event}, not a push or pull request")
    if default_branch_push:
        raise Unsure("this is a push to the default branch")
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
    python_changed: set[str] = set()
    phantoms: set[str] = set()
    relevant = False
    for status, paths in changes:
        for i, rel_top in enumerate(paths):
            kind, rel = _classify_top(rel_top, prefix, root, cfg)
            if kind == "doc":
                continue
            if kind in ("config", "outside", "unmapped"):
                what = {"config": "a configuration or CI file", "outside": "a file outside the project dir",
                        "unmapped": "a file the selector cannot map to tests"}[kind]
                raise Unsure(f"{rel_top} changed, {what}")
            relevant = True
            python_changed.add(rel)
            gone = status == "D" or (status == "R" and i == 0)
            if gone:
                phantoms.add(rel)
    if not relevant:
        return "NONE", [], (f"only documentation changed ({len(changes)} file(s)), so no test needs to run")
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
    hit = _reach(graph, python_changed)
    mapped = {rel for rel in hit if rel in test_set}
    if not mapped:
        raise Unsure(f"{len(python_changed)} Python file(s) changed and no test imports them "
                     f"({', '.join(sorted(python_changed)[:5])})")
    always = _reach(graph, tainted)
    always_tests = {rel for rel in always if rel in test_set}
    selected = sorted(mapped | always_tests)
    if len(selected) == len(tests):
        raise Unsure(f"every one of the {len(tests)} test files is selected")
    reason = (f"{len(python_changed)} Python file(s) changed ({', '.join(sorted(python_changed)[:5])}"
              f"{', ...' if len(python_changed) > 5 else ''}); selected {len(selected)} of {len(tests)} test files: "
              f"{len(mapped)} changed or importing a changed module"
              + (f", {len(always_tests - mapped)} more always run because a dynamic import is on their path"
                 if always_tests - mapped else "") + ".")
    return "LIST", selected, reason


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", default="")
    parser.add_argument("--root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--event", default="")
    parser.add_argument("--default-branch-push", action="store_true")
    args = parser.parse_args(argv)
    out = Path(args.out)
    try:
        try:
            verdict, selected, reason = decide(args.base.strip(), Path(args.root).resolve(), args.event.strip(),
                                               args.default_branch_push)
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
