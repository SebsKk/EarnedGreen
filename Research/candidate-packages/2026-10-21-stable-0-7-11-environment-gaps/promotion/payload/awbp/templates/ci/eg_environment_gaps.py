"""Environment gaps: a test file that cannot be imported only because a dependency the project declares is not
installed where the tests run (a light CI install) was not run; it did not fail.

Shipped by Earned Green (awbp/templates/ci/eg_environment_gaps.py); setup writes it as
.earned-green/ci/eg_environment_gaps.py next to eg_known_failures.py, whose pytest plugin uses it. Standard library
only, no pytest.

The rule. A collection error is an environment gap only when ALL of these hold; anything else stays a failure:
  1. The exception pytest caught is a ModuleNotFoundError naming a module, with nothing chained around it: the
     plugin passes the exception object itself (never its printed text), so a wrapped or re-raised error, or a message
     that merely quotes "No module named", is a failure.
  2. The interpreter cannot find the missing module's top level package at all (importlib.util.find_spec is None):
     a missing submodule of an installed package, such as an API removed by an upgrade, is a failure.
  3. That top level name is not the project's own code: no package or module of that name at the repository root,
     under src/, or next to the test file.
  4. The name equals, after PEP 503 normalisation, a distribution the project itself declares, and that distribution
     is not installed (importlib.metadata finds no distribution of it). Declarations are read only from the project's
     own dependency files: requirements*.txt / requirements*.in at the repository root and at the pytest root, any
     .txt or .in in a requirements/ or reqs/ folder there, the files they include with -r inside the repository,
     pyproject.toml ([project] dependencies and optional-dependencies, [dependency-groups], Poetry's dependencies
     and groups), setup.cfg (install_requires, extras_require), Pipfile and environment.yml at those two roots.
     A requirement string is parsed as PEP 508 (packaging, which pytest depends on): a malformed one is not counted,
     and one whose environment marker is false here (python_version < "3", an extra) is not a declaration for this
     environment. Without packaging, a string with a marker is not counted. Constraints files (-c, constraints*.txt)
     only limit versions of what is installed; they declare nothing. Nested sub-projects, documentation and fixtures
     elsewhere in the tree are not this project's declarations.
A distribution imported under another name (beautifulsoup4 as bs4) is not guessed: it stays a failure, with a hint.

Coverage lost against the base. Not run is not the same as passing, so a test file the change stops running fails:
when a base commit is known (EG_BASE, else the GitHub Actions event: a pull request's target, a push's previous
commit, a merge queue's base), every not run file that existed at the base (renames followed) is collected on the base
commit itself, checked out into a temporary folder through a private index (the repository's index, worktrees and
refs are untouched), in the same environment and with this same rule. A file that collected tests there was running
before: losing it fails the run, by its path, never by a count. A file that was not run or not importable at the base
either, or that the change adds, loses nothing. When the base cannot be checked, its files count as lost. Without
a base (a local run, a first push) not run files are reported, not compared.

Every file reader is fault isolated: a file that cannot be read or parsed is skipped, never fatal. Includes outside
the repository, files over 1 MB, more than 400 entries per folder and include chains deeper than 8 are not followed.
Not handled: an ImportError raised while pytest loads a conftest.py happens before collection and stops the run as
before. A base collection that imports a module from the head checkout (an editable install, a .pth file or a path
entry) counts as unchecked, so its files count as lost; it is seen only by where the loaded modules came from.

Public: Gap, normalise, declared_distributions(repo, roots), own_names(repo, roots, test_dir), classify(exc, ...),
unresolved_hint(exc), git_root(path), base_commit(repo), lost_coverage(repo, base, root, files, plugin_dir).
"""
from __future__ import annotations

import configparser
import importlib.metadata
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

try:  # Python 3.11 and later
    import tomllib
except ImportError:  # pragma: no cover - older Python: pyproject and Pipfile are not read, nothing is guessed
    tomllib = None

MAX_FILE_BYTES = 1_000_000
MAX_INCLUDE_DEPTH = 8
MAX_FOLDER_ENTRIES = 400
_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_REQUIREMENT_FILE = re.compile(r"^requirements([-_.][\w.-]*)?\.(txt|in)$", re.IGNORECASE)
_REQUIREMENT_DIRS = ("requirements", "reqs")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class Gap:
    """A test file not run because a declared dependency is not installed."""
    module: str          # the missing top level module, as imported
    distribution: str    # the declared distribution's name as written
    source: str          # the project file that declares it (relative to the repository)

    def reason(self) -> str:
        return (f"not run: needs {self.distribution} (declared in {self.source}), which is not installed in this "
                f"environment")


def normalise(name: str) -> str:
    """PEP 503 normalised project name."""
    return re.sub(r"[-_.]+", "-", name).lower()


# ---------------------------------------------------------------- reading declarations (each reader fault isolated)

def _read_text(path: Path) -> str | None:
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def _inside(path: Path, repo: Path) -> bool:
    try:
        path.resolve().relative_to(repo.resolve())
        return True
    except (ValueError, OSError):
        return False


def _relative(path: Path, repo: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except (ValueError, OSError):
        return path.name


try:  # pytest depends on packaging, so it is there wherever the plugin runs; without it markers are not evaluated
    from packaging.requirements import Requirement as _Requirement
except ImportError:  # pragma: no cover
    _Requirement = None


def _requirement_name(line: str) -> str | None:
    """The distribution a requirement string declares for this environment: None for options, URLs, paths, malformed
    strings and strings whose environment marker is false here (see the module docstring)."""
    line = line.split(" #", 1)[0].split("\t#", 1)[0].strip().rstrip("\\").strip()
    if not line or line.startswith(("#", "-", "git+", "http:", "https:", "file:", ".", "/")):
        return None
    line = re.split(r"\s+--?[A-Za-z]", line, maxsplit=1)[0]  # pip's per requirement options (--hash=...)
    if _Requirement is None:
        match = _REQUIREMENT_NAME.match(line)
        return match.group(1) if match and ";" not in line else None
    try:
        requirement = _Requirement(line)
        if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
            return None
    except Exception:  # noqa: BLE001 - InvalidRequirement, an unknown marker variable: not a declaration
        return None
    return requirement.name


def _add(out: dict, name, source: str) -> None:
    if isinstance(name, str) and name.strip():
        out.setdefault(normalise(name.strip()), (name.strip(), source))


def _read_requirements(path: Path, repo: Path, out: dict, seen: set, depth: int = 0) -> None:
    if depth > MAX_INCLUDE_DEPTH or not _inside(path, repo):
        return
    key = path.resolve()
    if key in seen:
        return
    seen.add(key)
    text = _read_text(path)
    if text is None:
        return
    source = _relative(path, repo)
    for raw in text.splitlines():
        line = raw.strip()
        include = re.match(r"^(?:-r|--requirement)(?:\s+|=)(\S+)", line)  # -c only limits versions
        if include:
            _read_requirements(path.parent / include.group(1), repo, out, seen, depth + 1)
            continue
        _add(out, _requirement_name(line), source)


def _names(values, source: str, out: dict) -> None:
    """Requirement strings, or a table of names (Poetry, Pipfile), into out; anything else is ignored."""
    if isinstance(values, dict):
        for key in values:
            if isinstance(key, str) and key.lower() != "python":
                _add(out, key, source)
    elif isinstance(values, list):
        for value in values:
            if isinstance(value, str):
                _add(out, _requirement_name(value), source)


def _table(value) -> dict:
    return value if isinstance(value, dict) else {}


def _read_toml(path: Path) -> dict:
    text = _read_text(path)
    if text is None or tomllib is None:
        return {}
    try:
        data = tomllib.loads(text)
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_pyproject(path: Path, repo: Path, out: dict) -> None:
    data, source = _read_toml(path), _relative(path, repo)
    project = _table(data.get("project"))
    _names(project.get("dependencies"), source, out)
    for group in _table(project.get("optional-dependencies")).values():
        _names(group, source, out)
    for group in _table(data.get("dependency-groups")).values():
        _names(group, source, out)
    poetry = _table(_table(data.get("tool")).get("poetry"))
    _names(poetry.get("dependencies"), source, out)
    _names(poetry.get("dev-dependencies"), source, out)
    for group in _table(poetry.get("group")).values():
        _names(_table(group).get("dependencies"), source, out)


def _read_setup_cfg(path: Path, repo: Path, out: dict) -> None:
    text = _read_text(path)
    if text is None:
        return
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error:
        return
    source = _relative(path, repo)
    if parser.has_option("options", "install_requires"):
        _names(parser.get("options", "install_requires").splitlines(), source, out)
    if parser.has_section("options.extras_require"):
        for _, value in parser.items("options.extras_require"):
            _names(value.splitlines(), source, out)


def _read_pipfile(path: Path, repo: Path, out: dict) -> None:
    data, source = _read_toml(path), _relative(path, repo)
    _names(data.get("packages"), source, out)
    _names(data.get("dev-packages"), source, out)


def _read_environment_yml(path: Path, repo: Path, out: dict) -> None:
    """environment.yml without a YAML library: the list items under dependencies, and its pip list."""
    text = _read_text(path)
    if text is None:
        return
    source, inside = _relative(path, repo), False
    for raw in text.splitlines():
        if re.match(r"^dependencies\s*:", raw):
            inside = True
            continue
        if inside and raw and not raw.startswith((" ", "-", "\t")):
            inside = False
        item = re.match(r"^\s*-\s*([^\s:#]+)\s*$", raw) if inside else None
        if item:
            _add(out, _requirement_name(re.split(r"[=<>!~]", item.group(1))[0]), source)


def _entries(folder: Path) -> list[Path]:
    """A folder's entries, at most MAX_FOLDER_ENTRIES (a generated folder at a root is not read whole)."""
    entries = []
    for entry in folder.iterdir():
        if len(entries) >= MAX_FOLDER_ENTRIES:
            break
        entries.append(entry)
    return entries


def _roots(repo: Path, roots) -> list[Path]:
    unique: list[Path] = []
    for root in (repo, *roots):
        root = Path(root)
        if root.is_dir() and _inside(root, repo) and all(root.resolve() != u.resolve() for u in unique):
            unique.append(root)
    return unique


def declared_distributions(repo: Path, roots=()) -> dict[str, tuple[str, str]]:
    """{normalised name: (distribution as written, declaring file)} from the project's own dependency files at the
    repository root and the given roots (the pytest root), never from elsewhere in the tree."""
    repo, found, seen = Path(repo), {}, set()
    readers = {"pyproject.toml": _read_pyproject, "setup.cfg": _read_setup_cfg, "Pipfile": _read_pipfile,
               "environment.yml": _read_environment_yml, "environment.yaml": _read_environment_yml}
    for root in _roots(repo, roots):
        try:
            files = sorted(p for p in _entries(root) if p.is_file())
        except OSError:
            files = []
        for path in files:
            try:
                if _REQUIREMENT_FILE.match(path.name):
                    _read_requirements(path, repo, found, seen)
                elif path.name in readers:
                    readers[path.name](path, repo, found)
            except Exception:  # noqa: BLE001 - one unreadable file must never break a test run
                continue
        for folder in _REQUIREMENT_DIRS:
            try:
                listed = sorted(_entries(root / folder)) if (root / folder).is_dir() else []
            except OSError:
                listed = []
            for path in listed:
                if path.suffix.lower() in (".txt", ".in"):
                    try:
                        _read_requirements(path, repo, found, seen)
                    except Exception:  # noqa: BLE001 - fault isolation, as above
                        continue
    for interpreter in ("python", "pip"):  # the interpreter and its installer are never an importable dependency
        found.pop(interpreter, None)
    return found


def own_names(repo: Path, roots=(), test_dir: Path | None = None) -> set[str]:
    """The project's own importable top level names: packages and modules at the repository root, the given roots,
    their src/ folders, and next to the test file."""
    names: set[str] = set()
    places = [p for root in _roots(Path(repo), roots) for p in (root, root / "src")]
    if test_dir is not None:
        places.append(Path(test_dir))
    for base in places:
        try:
            entries = _entries(base)
        except OSError:
            continue
        for entry in entries:
            stem = entry.stem if entry.suffix == ".py" else entry.name
            if _IDENTIFIER.fullmatch(stem) and (entry.suffix == ".py" or entry.is_dir()):
                names.add(stem)
    return names


# ---------------------------------------------------------------- the decision

def missing_module(exc: BaseException | None) -> str | None:
    """The module a collection error is about, when the error is exactly a ModuleNotFoundError naming it: pytest's
    CollectError carries the import error as its __cause__; that error must have nothing chained to it."""
    cause = getattr(exc, "__cause__", None) if exc is not None and type(exc).__name__ == "CollectError" else exc
    if type(cause) is not ModuleNotFoundError or not isinstance(getattr(cause, "name", None), str):
        return None
    if cause.__cause__ is not None or (cause.__context__ is not None and not cause.__suppress_context__):
        return None
    return cause.name


def _installed(distribution: str) -> bool:
    try:
        importlib.metadata.distribution(distribution)
        return True
    except importlib.metadata.PackageNotFoundError:
        return False
    except Exception:  # noqa: BLE001 - an unreadable metadata folder: not proven absent, so not a gap
        return True


def _findable(top: str) -> bool:
    try:
        return importlib.util.find_spec(top) is not None
    except (ImportError, ValueError):
        return False


def classify(exc: BaseException | None, repo: Path, declared: dict[str, tuple[str, str]], own: set[str]) -> Gap | None:
    """The environment gap a collection error is, or None when it is a real failure (see the module docstring)."""
    module = missing_module(exc)
    if not module:
        return None
    top = module.split(".", 1)[0]
    if top in own or _findable(top):
        return None
    match = declared.get(normalise(top))
    if match is None or _installed(match[0]):
        return None
    return Gap(module=top, distribution=match[0], source=match[1])


def unresolved_hint(exc: BaseException | None) -> str | None:
    """For a ModuleNotFoundError that is not a gap: what would resolve it."""
    module = missing_module(exc)
    if not module:
        return None
    top = module.split(".", 1)[0]
    if _findable(top):
        return (f"{module} is missing although {top} is installed: a module the code imports no longer exists in "
                f"the installed version, or never did")
    return (f"{top} is missing: install it where the tests run, or declare it in the project's dependency files "
            f"when it is a dependency (a declared dependency left out of a light CI install is reported as not "
            f"run, not failed). If it is declared under another distribution name, add that distribution to the "
            f"test install.")


# ---------------------------------------------------------------- coverage lost against the base

BASE_ENV = "EG_BASE"
REPORT_ENV = "EG_GAPS_REPORT"  # set only for the base collection's own pytest run: where it writes what it collected
HEAD_ENV = "EG_GAPS_HEAD"  # the head checkout, for that run to report any module it imported from there
BASE_TIMEOUT = 900
_NO_COMMIT = ("", "0" * 40)


def _git(repo: Path, *args: str, env: dict | None = None) -> str | None:
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=300, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def git_root(start: Path) -> Path | None:
    out = (_git(Path(start), "rev-parse", "--show-toplevel") or "").strip()
    return Path(out) if out else None


def _event(environ) -> dict:
    if not environ.get("GITHUB_EVENT_PATH"):
        return {}
    try:
        loaded = json.loads(Path(environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"_unreadable": environ["GITHUB_EVENT_PATH"]}
    return loaded if isinstance(loaded, dict) else {"_unreadable": environ["GITHUB_EVENT_PATH"]}


def base_candidates(repo: Path, environ=None) -> list[tuple[str, str]]:
    """Every base this run was given, in order, as (commit, where it came from): EG_BASE, else the GitHub Actions
    event's (a pull request: the target branch as GitHub merged it, the first parent of its test merge, then
    pull_request.base.sha; a merge queue: its base_sha; a push: before). An all zero commit (a first push) is no
    base. An unreadable event file is a base that was expected and cannot be read."""
    environ = os.environ if environ is None else environ
    given = [(environ.get(BASE_ENV, ""), BASE_ENV)]
    event = _event(environ)
    if "_unreadable" in event:
        given.append(("unreadable", f"the event file {event['_unreadable']}"))
    pull = event.get("pull_request") if isinstance(event.get("pull_request"), dict) else None
    if pull is not None:
        head = pull.get("head") if isinstance(pull.get("head"), dict) else {}
        parents = (_git(repo, "rev-list", "--parents", "-n", "1", "HEAD") or "").split()
        if len(parents) == 3 and parents[2] == head.get("sha"):
            given.append((parents[1], "the pull request's test merge"))
        base = pull.get("base") if isinstance(pull.get("base"), dict) else {}
        given.append((base.get("sha", ""), "pull_request.base.sha"))
    elif isinstance(event.get("merge_group"), dict):
        given.append((event["merge_group"].get("base_sha", ""), "merge_group.base_sha"))
    elif environ.get("GITHUB_EVENT_NAME") == "push":
        given.append((event.get("before", ""), "the push's before"))
    return [(c.strip(), source) for c, source in given if isinstance(c, str) and c.strip() not in _NO_COMMIT]


def base_commit(repo: Path, environ=None) -> tuple[str | None, str | None]:
    """(the base commit, None), or (None, why) when a base was given but cannot be used: a commit not in this clone
    (a shallow checkout), a malformed value, an unreadable event. (None, None): no base was given at all (a local run,
    a first push). A base that was given and cannot be used is never treated as no base, and no other base is
    chosen in its place."""
    given = base_candidates(repo, environ)
    if not given:
        return None, None
    commit, source = given[0]
    if _git(repo, "cat-file", "-e", f"{commit}^{{commit}}") is not None:
        return commit, None
    return None, (f"the base {commit[:40]!r} from {source} is not a commit in this clone (fetch the full history, "
                  f"fetch-depth: 0)")


def _renamed_from(repo: Path, base: str) -> dict[str, str]:
    """{head path: base path} for files the change renamed."""
    out = _git(repo, "diff", "--name-status", "-M", "-z", "--no-color", base, "HEAD") or ""
    tokens, renames, i = out.split("\0"), {}, 0
    while i < len(tokens) and tokens[i]:
        status = tokens[i]
        if status[:1] in ("R", "C") and i + 2 < len(tokens):
            renames[tokens[i + 2]] = tokens[i + 1]
            i += 3
        else:
            i += 2
    return renames


def _key(path: Path) -> str:
    return os.path.normcase(str(Path(path).resolve()))


def collected_entry(path: Path, outcome: str, items: int) -> tuple[str, dict]:
    """One line of the base collection's report (written by the plugin under REPORT_ENV)."""
    return _key(path), {"outcome": outcome, "items": items}


def head_imports(head: Path, allowed: Path) -> list[str]:
    """Modules the base collection imported from the head checkout instead of the base copy (an editable install, a
    .pth file, an absolute path entry): any loaded module whose file is inside `head`, except the plugin's own folder
    (`allowed`) and installed packages inside it (a virtual environment in the repository)."""
    head, found = Path(head).resolve(), []
    for name, module in list(sys.modules.items()):
        where = getattr(module, "__file__", None)
        if not where:
            continue
        try:
            path = Path(where).resolve()
            path.relative_to(head)
        except (ValueError, OSError):
            continue
        if path.is_relative_to(Path(allowed).resolve()) or {"site-packages", "dist-packages"} & set(path.parts):
            continue
        found.append(name)
    return sorted(found)


def _export(repo: Path, commit: str, tree: Path) -> str | None:
    """Write the commit's files under `tree` from git's raw objects (ls-tree, cat-file --batch): no checkout, so no
    smudge or other filter, hook, attribute or index of the repository runs or changes. Symbolic links and submodules
    are not written (a test reached only through one is then not in the base report, so it counts as lost). None, or
    the problem."""
    listing = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "-z", "--full-tree", commit],
                             capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
    if listing.returncode != 0:
        return "git could not list the base commit"
    blobs = []
    for entry in listing.stdout.split(b"\0"):
        if not entry:
            continue
        meta, _, name = entry.partition(b"\t")
        mode, kind, sha = meta.split(b" ")
        rel = Path(name.decode("utf-8", "surrogateescape"))
        if kind != b"blob" or mode == b"120000" or rel.is_absolute() or ".." in rel.parts:
            continue
        blobs.append((sha, rel))
    batch = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        writer_input = b"".join(sha + b"\n" for sha, _ in blobs)
        import threading
        feeder = threading.Thread(target=lambda: (batch.stdin.write(writer_input), batch.stdin.close()), daemon=True)
        feeder.start()
        for sha, rel in blobs:
            header = batch.stdout.readline().split()
            if len(header) != 3 or header[0] != sha or header[1] != b"blob":
                return "git could not read a file of the base commit"
            data = batch.stdout.read(int(header[2]))
            batch.stdout.read(1)
            target = tree / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        feeder.join(timeout=60)
    except (OSError, ValueError) as exc:
        return f"the base could not be written ({type(exc).__name__})"
    finally:
        batch.kill()
        batch.wait()
    return None


def lost_coverage(repo: Path, base: str, start: Path, files, plugin_dir: Path, options=(), python: str | None = None,
                  timeout: int = BASE_TIMEOUT) -> dict[str, str]:
    """Of the not run test files, those that collected tests on the base: {path relative to the repository: why}.
    See the module docstring. The base is collected as the head run was: from the same folder (`start`, the folder
    pytest was started in), with the same options (the head's command line without its test paths, and
    PYTEST_ADDOPTS). Every file asked about must be in the base report: a file the base collection did not reach, a
    report that imported head code, or a base that could not be written counts as lost, with the reason."""
    repo, start = Path(repo), Path(start)
    renames = _renamed_from(repo, base)
    at_base: dict[str, str] = {}
    for path in files:
        rel = _relative(Path(path), repo)
        old = renames.get(rel, rel)
        if _git(repo, "cat-file", "-e", f"{base}:{old}") is not None:
            at_base[rel] = old
    if not at_base:
        return {}
    short = base[:12]

    def unchecked(problem: str, only=None) -> dict[str, str]:
        return {rel: f"existed at the base {short} and could not be compared with it ({problem}), so it counts as "
                     f"lost" for rel in (only or at_base)}

    with tempfile.TemporaryDirectory(prefix="eg-gaps-base-") as raw:
        scratch = Path(raw)
        tree = scratch / "tree"
        problem = _export(repo, base, tree)
        if problem:
            return unchecked(problem)
        try:
            where = tree / start.resolve().relative_to(repo.resolve())
        except ValueError:
            where = tree
        report = scratch / "collected.json"
        run_env = {k: v for k, v in os.environ.items() if k != BASE_ENV}
        moved = []
        for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep):
            if entry:
                try:  # a path entry inside the repository points at the base copy's same folder
                    moved.append(str(tree / Path(entry).resolve().relative_to(repo.resolve())))
                except (ValueError, OSError):
                    moved.append(entry)
        run_env.update({REPORT_ENV: str(report), HEAD_ENV: str(repo.resolve()),
                        "PYTHONPATH": os.pathsep.join([str(plugin_dir), *moved]), "PYTHONDONTWRITEBYTECODE": "1"})
        command = [python or sys.executable, "-m", "pytest", *options, "--collect-only", "-q",
                   "-p", "no:cacheprovider", "-p", "eg_known_failures", *(str(tree / old) for old in at_base.values())]
        try:
            subprocess.run(command, cwd=where if where.is_dir() else tree, env=run_env, capture_output=True,
                           timeout=timeout, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            return unchecked(f"the base collection did not finish: {type(exc).__name__}")
        try:
            collected = json.loads(report.read_text(encoding="utf-8"))
            files_seen, imported = collected["files"], collected["head_imports"]
            assert isinstance(files_seen, dict) and isinstance(imported, list)
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            return unchecked("pytest could not start on the base, or wrote no complete report")
        if imported:
            return unchecked("the base collection imported code from the head checkout, an editable install or a "
                             f"path entry: {', '.join(imported[:5])}")
        lost = {}
        for rel, old in at_base.items():
            entry = files_seen.get(_key(tree / old))
            if not isinstance(entry, dict) or entry.get("outcome") not in ("collected", "gap", "error"):
                lost.update(unchecked("the base collection did not reach it", [rel]))
            elif entry["outcome"] == "collected" and entry.get("items", 0) > 0:
                lost[rel] = f"collected {entry['items']} test item(s) on the base {short}"
        return lost
