#!/usr/bin/env python3
"""Dependency name check for Earned Green (synthesis item G11).

A change that adds a package to requirements*.txt, pyproject.toml or package.json must name a package that
exists in its registry. Generated code names packages that do not exist, and the same fake names come back,
so an attacker can register them (Setup/review-and-security-sources.md, SRC-52). For each package the change
makes resolve from the public registry (a name the old manifest lacks, or a name whose source moves from a URL,
path, git or uv source to the registry: RQ-001 G-001-06):

  missing     the registry has no such package (PyPI JSON API, npm registry): BLOCK. Installing it would
              fail, or pull whatever someone registers under that name later.
  new         the package was first published less than COOLDOWN_DAYS (7) days ago: WARN. Most notable
              supply chain attacks were caught within a week (SRC-54; the 7 days is judgement).
  lookalike   the name is one or two edits away from a name in the measured popularity snapshot
              (awbp/popular-packages.json, refreshed by awbp/refresh_popular_packages.py, reported stale past its
              max_age_days) or from a name the repository already depends on: WARN.
  not checked the registry could not be asked (offline, a timeout, an error, the lookup cap, --offline): WARN.
              Never a pass: the verdict says NOT CHECKED, and it never blocks. A manifest that could not be read
              (invalid JSON or TOML, or a dependency table of the wrong type) is NOT CHECKED the same way.

A name that does not come from the public registry (a URL, a path, a git source, npm file:/link:/workspace:)
is listed and not looked up, with one exception: a name pyproject.toml serves from [tool.uv.sources] is looked up
on PyPI, and a name nobody holds there warns as "name free on PyPI" (pip ignores uv sources, so anyone who
registers that name would be installed: dependency confusion); when that lookup fails or is capped, the package is
NOT CHECKED, never passed (RQ-001 G-001-04). A name the repository declares private in
.earned-green/dependency-names.json ({"private": [{"name": ..., "reason": ...}]}), or an npm scope whose .npmrc
registry is on another host, is not looked up either. When a requirements file or pyproject names an index on
another host (host names are compared exactly, never by substring), a name missing from PyPI only warns: it may
live on that index.

Coverage, stated on every run: direct dependencies in requirements*.txt and requirements*.in, pyproject.toml
(project, optional, dependency groups, Poetry and uv tables) and package.json (four sections). Lockfiles, setup.py
and every other dependency file are not read.

    python -B awbp/dependency_names.py --diff <base> [--head <rev>]   packages the commits after <base> add
    python -B awbp/dependency_names.py --staged                       packages staged for the next commit
    python -B awbp/dependency_names.py --working-tree [--diff <base>] packages the working tree adds (to HEAD)
    python -B awbp/dependency_names.py --pre-push                     a git pre-push hook: refs on stdin

    options: --root DIR (default: the git top level of the current folder)
             --offline (ask no registry; every package is "not checked")
             --registry-fixture FILE (a JSON file standing in for the registries: tests and offline review)
             --timeout SECONDS (per registry call, default 8)   --json

    environment: EG_OFFLINE=1 is --offline; EG_DEPENDENCY_REGISTRY_FIXTURE=<file> is --registry-fixture.

Exit 0: nothing blocks (warnings and "not checked" are printed). Exit 1: a new package is missing from its
registry. Exit 2: the check could not run (git failed, a bad option). Free public registry calls only, each
with a timeout; nothing is installed. Standard library only; it imports secret_scan for git and diffs.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Protocol

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import secret_scan  # noqa: E402  (git, diffs and the pre-push refs, one implementation)

POPULAR_FILE = HERE / "popular-packages.json"
REPO_CONFIG = ".earned-green/dependency-names.json"
COOLDOWN_DAYS = 7                # a package first published fewer days ago than this warns as new
DEFAULT_TIMEOUT = 8.0
MAX_LOOKUPS = 40                 # registry calls per run; the rest are "not checked (cap)"
MAX_RESPONSE_BYTES = 40 * 1024 * 1024
PYPI_URL = "https://pypi.org/pypi/{name}/json"
NPM_URL = "https://registry.npmjs.org/{name}"
USER_AGENT = "earned-green-dependency-names (+https://github.com/Hermes-Intelligence)"
NPM_SECTIONS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
NPM_NOT_REGISTRY = ("file:", "link:", "workspace:", "portal:", "git:", "git+", "github:", "gitlab:", "bitbucket:",
                    "http:", "https:", "patch:", "exec:")
# The public registries' own host names (closed: the vendors' fixed service hosts). A URL is public only when its
# parsed host name is exactly one of these; a host that merely contains one is another index.
PUBLIC_PYPI_HOSTS = frozenset({"pypi.org", "files.pythonhosted.org", "pypi.python.org"})
PUBLIC_NPM_HOSTS = frozenset({"registry.npmjs.org", "registry.yarnpkg.com"})
UV_SOURCE = "a [tool.uv.sources]"
COVERAGE = ("direct dependencies in requirements*.txt and requirements*.in, pyproject.toml (project, optional, "
            "dependency groups, Poetry and uv tables) and package.json (dependencies, devDependencies, "
            "peerDependencies, optionalDependencies); lockfiles, setup.py and every other dependency file are not read")
_REQ_NAME = re.compile(r"^\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)")
_NPM_NAME = re.compile(r"^(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$", re.I)
RULE = ("a package the change makes resolve from the public registry (a new name, or a name whose source moves to the "
        "registry) must exist there (missing blocks); a package first published less than "
        f"{COOLDOWN_DAYS} days ago and a name one or two edits from a measured popular package or an existing "
        "dependency warn; a registry that could not be asked, the lookup cap and a manifest that could not be read are "
        "NOT CHECKED, a warning, never a pass")


def public_host(url: str, hosts: frozenset[str]) -> bool:
    """Whether `url` names one of `hosts` exactly (its parsed host name, lower case)."""
    try:
        host = urllib.parse.urlsplit(url.strip()).hostname
    except ValueError:
        return False
    return bool(host) and host.lower().rstrip(".") in hosts


class CheckError(RuntimeError):
    """The check could not run (git failed, a bad option)."""


# ── manifests ────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Dep:
    ecosystem: str          # "pypi" or "npm"
    name: str               # as written
    key: str                # normalised for comparison
    line: int
    source: str             # "registry", or why it is not looked up
    section: str = ""
    moved_from: str = ""     # the source it had before the change, when it moved to the registry (G-001-06)


def pypi_key(name: str) -> str:
    """PEP 503: lower case, runs of - _ . as one -."""
    return re.sub(r"[-_.]+", "-", name).lower()


def manifest_kind(path: str) -> str | None:
    name = PurePosixPath(path.replace("\\", "/")).name.lower()
    if name == "package.json":
        return "npm"
    if name == "pyproject.toml":
        return "pyproject"
    if re.fullmatch(r"requirements[^/]*\.(?:txt|in)", name):
        return "requirements"
    return None


def _line_of(text: str, needle: str) -> int:
    for number, line in enumerate(text.splitlines(), 1):
        if needle and needle in line:
            return number
    return 0


def parse_requirements(text: str) -> tuple[dict[str, Dep], list[str]]:
    """({key: Dep}, the package indexes the file names other than PyPI)."""
    deps: dict[str, Dep] = {}
    indexes: list[str] = []
    joined = re.sub(r"\\\r?\n", " ", text)
    for number, raw in enumerate(joined.splitlines(), 1):
        line = re.split(r"(?:^|\s)#", raw, maxsplit=1)[0].strip()
        if not line:
            continue
        if line.startswith("-"):
            found = re.match(r"(?:--index-url|--extra-index-url|-i)\s*=?\s*(\S+)", line)
            if found and not public_host(found.group(1), PUBLIC_PYPI_HOSTS):
                indexes.append(found.group(1))
            if re.match(r"-e\b|--editable\b", line):
                target = line.split(None, 1)[1] if " " in line else ""
                name = re.search(r"#egg=([A-Za-z0-9._-]+)", raw)
                if name:
                    key = pypi_key(name.group(1))
                    deps[key] = Dep("pypi", name.group(1), key, number, "editable install (-e), not from the registry")
                elif target:
                    deps[f"-e {target}"] = Dep("pypi", target, f"-e {target}", number, "editable install (-e), not from "
                                               "the registry")
            continue
        # A bare local path or URL (pip install ./libs/, C:/libs/x.whl, https://host/x.whl) names no package: it is
        # listed as not from the registry, never read as a package called "C" or "https" (RQ-001 probe rerun).
        if line.startswith((".", "/", "~")) or re.match(r"^[A-Za-z]:[\\/]", line) or re.match(r"^[A-Za-z][\w+.-]*://", line):
            egg = re.search(r"#egg=([A-Za-z0-9._-]+)", raw)
            local = not re.match(r"^[A-Za-z][\w+.-]*://", line)
            key = pypi_key(egg.group(1)) if egg else f"{'path' if local else 'url'} {line}"
            deps[key] = Dep("pypi", egg.group(1) if egg else line, key, number,
                            "a local path, not the registry" if local else "a URL or VCS source, not the registry")
            continue
        found = _REQ_NAME.match(line)
        if not found:
            continue
        name = found.group(1)
        key = pypi_key(name)
        rest = line[found.end():]
        if "://" in line.split(";")[0] and ("@" in rest or line.startswith(("http", "git+"))):
            source = "a URL or VCS source, not the registry"
        elif line.startswith((".", "/")) or re.match(r"^[A-Za-z]:[\\/]", line):
            source = "a local path, not the registry"
        else:
            source = "registry"
        deps[key] = Dep("pypi", name, key, number, source)
    return deps, indexes


def _pep508(spec: str) -> tuple[str, str] | None:
    found = _REQ_NAME.match(spec or "")
    if not found:
        return None
    rest = spec[found.end():]
    source = "a URL or VCS source, not the registry" if re.match(r"\s*(?:\[[^\]]*\])?\s*@", rest) else "registry"
    return found.group(1), source


def _table(value: Any, where: str, problems: list[str]) -> dict[str, Any]:
    """`value` as a TOML table; a value of another type is a named problem (its packages are not checked)."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    problems.append(f"{where} must be a table, not {type(value).__name__}; its packages were not checked")
    return {}


def _array(value: Any, where: str, problems: list[str]) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    problems.append(f"{where} must be an array of requirement strings, not {type(value).__name__}; its packages were "
                    "not checked")
    return []


def parse_pyproject(text: str) -> tuple[dict[str, Dep], list[str], list[str]]:
    """({key: Dep}, other package indexes, problems). Invalid TOML and every dependency table of the wrong type is a
    named problem, never a crash and never an empty pass (RQ-001 G-001-05); the valid tables are still read."""
    try:
        import tomllib
    except ImportError:            # Python 3.10 and older
        return {}, [], ["pyproject.toml needs Python 3.11 or newer (tomllib) to read"]
    try:
        data = tomllib.loads(text)
    except (ValueError, TypeError) as error:
        return {}, [], [f"pyproject.toml is not valid TOML ({error})"]
    problems: list[str] = []
    deps: dict[str, Dep] = {}

    def add(spec: Any, section: str) -> None:
        if not isinstance(spec, str):
            problems.append(f"{section} holds a {type(spec).__name__}, not a requirement string; it was not checked")
            return
        parsed = _pep508(spec)
        if parsed:
            name, source = parsed
            key = pypi_key(name)
            deps.setdefault(key, Dep("pypi", name, key, _line_of(text, spec), source, section))

    project = _table(data.get("project"), "project", problems)
    for spec in _array(project.get("dependencies"), "project.dependencies", problems):
        add(spec, "project.dependencies")
    for group, specs in _table(project.get("optional-dependencies"), "project.optional-dependencies", problems).items():
        for spec in _array(specs, f"project.optional-dependencies.{group}", problems):
            add(spec, f"project.optional-dependencies.{group}")
    for group, specs in _table(data.get("dependency-groups"), "dependency-groups", problems).items():
        for spec in _array(specs, f"dependency-groups.{group}", problems):
            if isinstance(spec, dict) and "include-group" in spec:
                continue            # PEP 735: an include of another group, read where that group is
            add(spec, f"dependency-groups.{group}")
    tool = _table(data.get("tool"), "tool", problems)
    poetry = _table(tool.get("poetry"), "tool.poetry", problems)
    tables = [("tool.poetry.dependencies", poetry.get("dependencies")),
              ("tool.poetry.dev-dependencies", poetry.get("dev-dependencies"))]
    for group, body in _table(poetry.get("group"), "tool.poetry.group", problems).items():
        tables.append((f"tool.poetry.group.{group}.dependencies",
                       _table(body, f"tool.poetry.group.{group}", problems).get("dependencies")))
    for section, table in tables:
        for name, value in _table(table, section, problems).items():
            if name.lower() == "python" or not _REQ_NAME.fullmatch(name):
                continue
            source = "registry"
            rows = value if isinstance(value, list) else [value]
            if any(isinstance(r, dict) and any(k in r for k in ("git", "path", "url")) for r in rows):
                source = "a git, path or URL source, not the registry"
            key = pypi_key(name)
            deps.setdefault(key, Dep("pypi", name, key, _line_of(text, name), source, section))
    uv = _table(tool.get("uv"), "tool.uv", problems)
    for name, value in _table(uv.get("sources"), "tool.uv.sources", problems).items():
        key = pypi_key(name)
        rows = value if isinstance(value, list) else [value]
        if key in deps and any(isinstance(r, dict) and any(k in r for k in ("git", "path", "url", "workspace", "index"))
                               for r in rows):
            old = deps[key]
            deps[key] = Dep(old.ecosystem, old.name, old.key, old.line, UV_SOURCE + " git, path, URL, workspace "
                            "or index source, not the public registry", old.section)
    indexes: list[str] = []
    for where, rows in (("tool.uv.index", uv.get("index")), ("tool.poetry.source", poetry.get("source"))):
        for row in _array(rows, where, problems):
            if isinstance(row, dict) and isinstance(row.get("url"), str):
                indexes.append(row["url"])
    indexes = [url for url in indexes if not public_host(url, PUBLIC_PYPI_HOSTS)]
    return deps, indexes, problems


def parse_package_json(text: str) -> tuple[dict[str, Dep], list[str]]:
    """({key: Dep}, problems). Invalid JSON, a document that is not an object and a dependency section that is not an
    object are named problems (RQ-001 G-001-05)."""
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError as error:
        return {}, [f"package.json is not valid JSON ({error})"]
    if not isinstance(data, dict):
        return {}, [f"package.json must be a JSON object, not {type(data).__name__}"]
    problems: list[str] = []
    deps: dict[str, Dep] = {}
    for section in NPM_SECTIONS:
        table = data.get(section)
        if table is None:
            continue
        if not isinstance(table, dict):
            problems.append(f"package.json {section} must be an object, not {type(table).__name__}; its packages were "
                            "not checked")
            continue
        for name, spec in table.items():
            spec = spec if isinstance(spec, str) else ""
            real, source = name, "registry"
            if spec.startswith("npm:"):
                target = spec[4:]
                real = target.rsplit("@", 1)[0] if target.rfind("@") > 0 else target
            elif spec.lower().startswith(NPM_NOT_REGISTRY):
                source = f"{spec.split(':', 1)[0]} source, not the registry"
            elif re.match(r"^[\w.-]+/[\w.-]+(?:#.*)?$", spec):
                source = "a GitHub shorthand, not the registry"
            if not _NPM_NAME.match(real):
                continue
            deps.setdefault(real.lower(), Dep("npm", real, real.lower(), _line_of(text, f'"{name}"'), source, section))
    return deps, problems


def parse_manifest(path: str, text: str) -> tuple[dict[str, Dep], list[str], list[str]]:
    """({key: Dep}, other package indexes it names, problems) for one manifest's text."""
    kind = manifest_kind(path)
    if kind == "requirements":
        deps, indexes = parse_requirements(text)
        return deps, indexes, []
    if kind == "pyproject":
        return parse_pyproject(text)
    if kind == "npm":
        deps, problems = parse_package_json(text)
        return deps, [], problems
    return {}, [], []


def added_dependencies(path: str, before: str | None, after: str) -> tuple[list[Dep], list[str], list[str],
                                                                         list[str]]:
    """(the packages `after` makes resolve from the public registry that `before` did not, other indexes `after`
    names, problems, why parts of `after` were not checked). A package counts when its name is new, or when its
    source moves to the registry from a URL, path, git or uv source (RQ-001 G-001-06); a version bump of a name
    already on the registry does not. `before` None means the manifest is new, so every package in it is added."""
    problems: list[str] = []
    new, indexes, unread = parse_manifest(path, after)
    not_checked = [f"{path}: {why}" for why in unread]
    old: dict[str, Dep] = {}
    if before:
        old, _, before_problems = parse_manifest(path, before)
        if before_problems:
            problems.append(f"{path} before the change: {before_problems[0]}; every package in it is treated as added")
            old = {}
    added: list[Dep] = []
    for key, dep in sorted(new.items()):
        if key not in old:
            added.append(dep)
        elif dep.source == "registry" and old[key].source != "registry":
            added.append(Dep(dep.ecosystem, dep.name, dep.key, dep.line, dep.source, dep.section,
                             moved_from=old[key].source))
    return added, indexes, problems, not_checked


# ── the registries ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Lookup:
    status: str                         # "found", "missing" or "error"
    created: _dt.datetime | None = None
    detail: str = ""


class Registry(Protocol):
    def lookup(self, ecosystem: str, name: str) -> Lookup: ...


def _parse_time(value: Any) -> _dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=_dt.timezone.utc)


class HttpRegistry:
    """The public registries over HTTPS: PyPI's JSON API and the npm registry. Free, read only, one GET per name,
    each with a timeout; an answer larger than MAX_RESPONSE_BYTES is an error, never a guess."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout

    def _get(self, url: str) -> tuple[int, Any]:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:     # noqa: S310 (fixed https hosts)
                data = response.read(MAX_RESPONSE_BYTES + 1)
                if len(data) > MAX_RESPONSE_BYTES:
                    raise ValueError(f"the answer is larger than {MAX_RESPONSE_BYTES} bytes")
                return response.status, json.loads(data.decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, None

    def lookup(self, ecosystem: str, name: str) -> Lookup:
        try:
            if ecosystem == "pypi":
                status, data = self._get(PYPI_URL.format(name=urllib.parse.quote(name, safe="")))
            else:
                status, data = self._get(NPM_URL.format(name=urllib.parse.quote(name, safe="@")))
        except (urllib.error.URLError, OSError, ValueError, TimeoutError) as error:
            return Lookup("error", detail=f"{type(error).__name__}: {str(error)[:160]}")
        if status == 404:
            return Lookup("missing", detail=f"{ecosystem} answered 404")
        if status != 200 or not isinstance(data, dict):
            return Lookup("error", detail=f"{ecosystem} answered HTTP {status}")
        if ecosystem == "pypi":
            uploads = [_parse_time(f.get("upload_time_iso_8601") or f.get("upload_time"))
                       for files in (data.get("releases") or {}).values() if isinstance(files, list)
                       for f in files if isinstance(f, dict)]
            uploads = [u for u in uploads if u is not None]
            return Lookup("found", min(uploads) if uploads else None,
                          "" if uploads else "the project has no uploaded files")
        times = data.get("time") if isinstance(data.get("time"), dict) else {}
        if times.get("unpublished") and not data.get("versions"):
            return Lookup("missing", detail="the package was unpublished from npm")
        return Lookup("found", _parse_time(times.get("created")))


class OfflineRegistry:
    def __init__(self, why: str = "offline (--offline or EG_OFFLINE)") -> None:
        self.why = why

    def lookup(self, ecosystem: str, name: str) -> Lookup:
        return Lookup("error", detail=self.why)


class FixtureRegistry:
    """A JSON stand in for the registries: {"pypi": {"<name>": {"created": "<ISO time>"} | null | "error"},
    "npm": {...}}. null is missing, "error" a failed call; a name the file does not list is an error, so a test
    never passes by a name it forgot."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    @classmethod
    def from_file(cls, path: str | Path) -> "FixtureRegistry":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            raise CheckError(f"registry fixture {path} is unreadable: {error}") from None
        if not isinstance(data, dict):
            raise CheckError(f"registry fixture {path} must be a JSON object")
        return cls(data)

    def lookup(self, ecosystem: str, name: str) -> Lookup:
        table = self.data.get(ecosystem) or {}
        key = pypi_key(name) if ecosystem == "pypi" else name.lower()
        rows = {(pypi_key(k) if ecosystem == "pypi" else k.lower()): v for k, v in table.items()}
        if key not in rows:
            return Lookup("error", detail="not in the registry fixture")
        row = rows[key]
        if row is None:
            return Lookup("missing", detail=f"{ecosystem} has no such package (fixture)")
        if row == "error":
            return Lookup("error", detail="the registry call failed (fixture)")
        return Lookup("found", _parse_time(row.get("created")) if isinstance(row, dict) else None)


def default_registry(offline: bool = False, fixture: str | None = None,
                     timeout: float = DEFAULT_TIMEOUT) -> Registry:
    """--registry-fixture or EG_DEPENDENCY_REGISTRY_FIXTURE, then --offline or EG_OFFLINE, else the public HTTPS
    registries."""
    fixture = fixture or os.environ.get("EG_DEPENDENCY_REGISTRY_FIXTURE") or None
    if fixture:
        return FixtureRegistry.from_file(fixture)
    if offline or os.environ.get("EG_OFFLINE", "").strip() not in ("", "0"):
        return OfflineRegistry()
    return HttpRegistry(timeout)


# ── lookalike names ──────────────────────────────────────────────────────────────────

def edit_distance(a: str, b: str, limit: int = 3) -> int:
    """Optimal string alignment distance (insert, delete, substitute, swap two neighbours), stopped at `limit`."""
    if abs(len(a) - len(b)) >= limit:
        return limit
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
        if min(cur) >= limit:
            return limit
    return min(prev[len(b)], limit)


def load_popular(path: str | Path | None = None) -> dict[str, Any]:
    """{"pypi": [names], "npm": [names], "_meta": {"pypi": {source_url, data_date, retrieved, size, ...}, "npm": {...},
    "max_age_days": N}} from the measured snapshot (schema 2, written by refresh_popular_packages.py)."""
    source = Path(path) if path else POPULAR_FILE
    try:
        data = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise CheckError(f"{source} is unreadable: {error}") from None
    if not isinstance(data, dict) or data.get("schema_version") != 2:
        raise CheckError(f"{source}: expected the measured snapshot, a JSON object with schema_version 2 (write it with "
                         "awbp/refresh_popular_packages.py)")
    out: dict[str, Any] = {"_meta": {"max_age_days": data.get("max_age_days") if isinstance(
        data.get("max_age_days"), int) else 365}}
    for eco in ("pypi", "npm"):
        block = data.get(eco)
        if not (isinstance(block, dict) and isinstance(block.get("names"), list)):
            raise CheckError(f"{source}: {eco} must be an object with a names list")
        out[eco] = [str(n) for n in block["names"]]
        out["_meta"][eco] = {k: v for k, v in block.items() if k != "names"}
    return out


def snapshot_age_problems(popular: dict[str, Any], now: _dt.datetime) -> list[str]:
    """A note for each ecosystem whose popularity snapshot is older than its max_age_days (or has no date)."""
    meta = popular.get("_meta") if isinstance(popular.get("_meta"), dict) else None
    if meta is None:
        return []
    limit = meta.get("max_age_days", 365)
    problems = []
    for eco in ("pypi", "npm"):
        stamp = _parse_time(str((meta.get(eco) or {}).get("data_date") or "").replace(" ", "T"))
        if stamp is None:
            problems.append(f"the {eco} popularity snapshot has no data date, so its age is unknown: refresh it with "
                            "awbp/refresh_popular_packages.py")
        elif (now - stamp).days > limit:
            problems.append(f"the {eco} popularity snapshot is {(now - stamp).days} days old (data of "
                            f"{stamp.date().isoformat()}, max_age_days {limit}): lookalikes are compared with old data; "
                            "refresh it with awbp/refresh_popular_packages.py")
    return problems


def lookalike_of(ecosystem: str, name: str, popular: dict[str, Any],
                 extra: Iterable[str] = ()) -> tuple[str, int] | None:
    """(the reference name, the distance) when `name` is one edit (names of 5 to 7 characters) or up to two edits
    (8 or more) from a name in the popularity snapshot or in `extra` (the repository's own dependencies), and is not
    itself one of them; None otherwise. Names under 5 are not compared."""
    norm = pypi_key if ecosystem == "pypi" else str.lower
    key = norm(name)
    names = {norm(p): p for p in [*popular.get(ecosystem, []), *extra]}
    if key in names or len(key) < 5:
        return None
    limit = 1 if len(key) <= 7 else 2
    best: tuple[str, int] | None = None
    for other_key, other in names.items():
        if abs(len(other_key) - len(key)) > limit:
            continue
        distance = edit_distance(key, other_key, limit + 1)
        if distance <= limit and (best is None or distance < best[1]):
            best = (other, distance)
    return best


# ── the repository's own settings ────────────────────────────────────────────────────

@dataclass
class RepoSettings:
    private: list[tuple[str, str, str]] = field(default_factory=list)     # (ecosystem or "", name glob, reason)
    npm_scopes: dict[str, str] = field(default_factory=dict)              # "@scope" -> registry from .npmrc
    problems: list[str] = field(default_factory=list)

    def private_reason(self, dep: Dep) -> str | None:
        for ecosystem, pattern, reason in self.private:
            if ecosystem and ecosystem != dep.ecosystem:
                continue
            norm = pypi_key if dep.ecosystem == "pypi" else str.lower
            if fnmatch.fnmatchcase(norm(dep.name), norm(pattern)):
                return f"private by {REPO_CONFIG}: {reason}"
        if dep.ecosystem == "npm" and dep.name.startswith("@"):
            scope = dep.name.split("/", 1)[0].lower()
            if scope in self.npm_scopes:
                return f"the scope {scope} has its own registry in .npmrc ({self.npm_scopes[scope]})"
        return None


def load_settings(root: Path, texts: dict[str, str] | None = None) -> RepoSettings:
    """The repository's private package names (.earned-green/dependency-names.json) and npm scopes with their own
    registry (.npmrc at the root). `texts` overrides a file's content (the gate passes the workspace's)."""
    settings = RepoSettings()
    texts = texts or {}

    def read(rel: str) -> str | None:
        if rel in texts:
            return texts[rel]
        path = Path(root) / rel
        return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else None

    raw = read(REPO_CONFIG)
    if raw is not None:
        try:
            data = json.loads(raw)
            rows = data.get("private", []) if isinstance(data, dict) else None
            if not isinstance(rows, list):
                raise ValueError('expected {"private": [{"name": ..., "reason": ...}]}')
            for index, row in enumerate(rows):
                if not (isinstance(row, dict) and isinstance(row.get("name"), str) and row["name"].strip()):
                    settings.problems.append(f"{REPO_CONFIG} private[{index}] needs a name; it is ignored")
                    continue
                reason = row.get("reason")
                if not isinstance(reason, str) or not reason.strip():
                    settings.problems.append(f"{REPO_CONFIG} private[{index}] ({row['name']}) gives no reason, so it "
                                             "makes nothing private: say where the package lives")
                    continue
                settings.private.append((str(row.get("ecosystem") or ""), row["name"].strip(), reason.strip()))
        except ValueError as error:
            settings.problems.append(f"{REPO_CONFIG} is unreadable ({error}); it makes nothing private")
    npmrc = read(".npmrc")
    for line in (npmrc or "").splitlines():
        found = re.match(r"\s*(@[\w.-]+):registry\s*=\s*(\S+)", line)
        if found and not public_host(found.group(2), PUBLIC_NPM_HOSTS):
            settings.npm_scopes[found.group(1).lower()] = found.group(2)
    return settings


# ── the check ────────────────────────────────────────────────────────────────────────

@dataclass
class Result:
    manifests: list[str] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)      # one row per added package
    problems: list[str] = field(default_factory=list)                 # settings and snapshot notes (warnings)
    not_checked: list[str] = field(default_factory=list)              # manifests or tables that could not be read

    @property
    def blocking(self) -> list[dict[str, Any]]:
        return [row for row in self.findings if row["severity"] == "block"]

    @property
    def warnings(self) -> list[dict[str, Any]]:
        return [row for row in self.findings if row["severity"] == "warn"]

    @property
    def unchecked(self) -> list[dict[str, Any]]:
        return [row for row in self.findings if row["outcome"] == "not checked"]

    @property
    def verdict(self) -> str:
        if self.blocking:
            return "FAIL"
        if self.unchecked or self.not_checked:
            return "NOT CHECKED"
        return "PASS"


def check_manifests(changes: Iterable[tuple[str, str | None, str]], *, registry: Registry,
                    settings: RepoSettings | None = None, popular: dict[str, Any] | None = None,
                    now: _dt.datetime | None = None, max_lookups: int = MAX_LOOKUPS) -> Result:
    """Check each (manifest path, its text before or None when new, its text after). One row per package the change
    makes resolve from the public registry: {path, line, ecosystem, name, section, outcome, severity, why}; outcome
    is ok, missing, new, lookalike, not checked, not from the registry, name free on PyPI or private."""
    settings = settings or RepoSettings()
    popular = popular if popular is not None else load_popular()
    now = now or _dt.datetime.now(_dt.timezone.utc)
    result = Result(problems=list(settings.problems))
    cache: dict[tuple[str, str], Lookup] = {}
    lookups = 0
    changes = [row for row in changes if manifest_kind(row[0]) is not None]
    # The repository's own dependency names (before the change, and the ones it keeps): a near spelling of one of
    # them is the most likely typo.
    known: dict[str, set[str]] = {"pypi": set(), "npm": set()}
    for path, before, after in changes:
        for text in (before, after):
            if text:
                for dep in parse_manifest(path, text)[0].values():
                    known[dep.ecosystem].add(dep.name)
    planned: list[tuple[str, list[Dep], list[str]]] = []
    for path, before, after in changes:
        result.manifests.append(path)
        added, indexes, problems, not_checked = added_dependencies(path, before, after)
        result.problems += problems
        result.not_checked += not_checked
        planned.append((path, added, indexes))
    added_names = {(dep.ecosystem, dep.name) for _p, deps, _i in planned for dep in deps if not dep.moved_from}
    if any(deps for _p, deps, _i in planned):
        result.problems += snapshot_age_problems(popular, now)

    def ask(dep: Dep) -> Lookup:
        nonlocal lookups
        cache_key = (dep.ecosystem, dep.key)
        if cache_key not in cache:
            if lookups >= max_lookups:
                return Lookup("error", detail=f"more than {max_lookups} new packages; the rest were not looked up")
            lookups += 1
            cache[cache_key] = registry.lookup(dep.ecosystem, dep.name)
        return cache[cache_key]

    for path, added, indexes in planned:
        for dep in added:
            row: dict[str, Any] = {"path": path, "line": dep.line, "ecosystem": dep.ecosystem, "name": dep.name,
                                   "section": dep.section}
            if dep.source.startswith(UV_SOURCE):
                # Served from a uv source, but pip and other tools that ignore [tool.uv.sources] resolve the bare
                # name on PyPI: a name nobody holds there can be registered by anyone (dependency confusion). A
                # lookup that failed or was capped is NOT CHECKED, never a pass (RQ-001 G-001-04).
                public = ask(dep)
                if public.status == "missing":
                    result.findings.append(dict(row, outcome="name free on PyPI", severity="warn", why=(
                        f"{dep.source}, but PyPI has no package named {dep.name}: pip and any tool that ignores "
                        "[tool.uv.sources] would install whatever someone registers under that name. Use a direct "
                        f"reference ({dep.name} @ git+https://...) in the dependency list, or hold the name on PyPI")))
                elif public.status == "error":
                    result.findings.append(dict(row, outcome="not checked", severity="warn", why=(
                        f"{dep.source}; could not ask PyPI whether someone else holds the name {dep.name} "
                        f"({public.detail}), so the dependency confusion check did NOT run; this package is NOT "
                        "checked, not passed")))
                else:
                    result.findings.append(dict(row, outcome="not from the registry", severity="info",
                                                why=f"{dep.source}; PyPI holds the name {dep.name}"))
                continue
            if dep.source != "registry":
                result.findings.append(dict(row, outcome="not from the registry", severity="info",
                                            why=f"{dep.source}; not looked up"))
                continue
            private = settings.private_reason(dep)
            if private:
                result.findings.append(dict(row, outcome="private", severity="info", why=f"{private}; not looked up"))
                continue
            notes: list[tuple[str, str, str]] = []          # (outcome, severity, why)
            if dep.moved_from:
                notes.append(("moved", "info", f"its source moved to the public registry (it was {dep.moved_from})"))
            others = {n for n in known[dep.ecosystem] if (dep.ecosystem, n) not in added_names}
            near = lookalike_of(dep.ecosystem, dep.name, popular, others) if not dep.moved_from else None
            if near:
                ref = near[0]
                norm = pypi_key if dep.ecosystem == "pypi" else str.lower
                own = norm(ref) in {norm(n) for n in others}
                notes.append(("lookalike", "warn", f"the name is {near[1]} edit{'s' if near[1] > 1 else ''} from "
                              f"{'a dependency this repository already uses' if own else 'the popular package'} "
                              f"{ref}; confirm it is the package you mean, not a typo or a typosquat"))
            found = ask(dep)
            where = "PyPI" if dep.ecosystem == "pypi" else "the npm registry"
            if found.status == "missing":
                if indexes:
                    notes.insert(0, ("not on PyPI", "warn", f"{where} has no package named {dep.name} ({found.detail}); "
                                     f"{path} names another index ({', '.join(indexes)[:120]}), so it may live there: "
                                     f"confirm it does, or list it as private in {REPO_CONFIG}"))
                else:
                    notes.insert(0, ("missing", "block", f"{where} has no package named {dep.name} ({found.detail}). "
                                     "Installing it would fail, or pull whatever someone registers under that name "
                                     f"later. Fix the name; if it is an internal package, list it in {REPO_CONFIG} "
                                     "with a reason"))
            elif found.status == "error":
                notes.insert(0, ("not checked", "warn", f"could not ask {where} ({found.detail}); this package is NOT "
                                 "checked, not passed"))
            elif found.created is not None and now - found.created < _dt.timedelta(days=COOLDOWN_DAYS):
                age = now - found.created
                days = age.days
                notes.append(("new", "warn", f"first published on {where} {found.created.date().isoformat()}, "
                              f"{days} day{'s' if days != 1 else ''} ago (under the {COOLDOWN_DAYS} day cooldown): a "
                              "brand new package; confirm it is the one meant and who publishes it"))
            if not any(n[1] != "info" for n in notes):
                why = f"exists on {where}"
                if dep.moved_from:
                    why += f"; {notes[0][2]}"
                result.findings.append(dict(row, outcome="ok", severity="info", why=why))
                continue
            rank = {"block": 0, "warn": 1, "info": 2}
            notes.sort(key=lambda n: rank[n[1]])
            result.findings.append(dict(row, outcome=notes[0][0], severity=notes[0][1],
                                        why="; ".join(n[2] for n in notes),
                                        also=[n[0] for n in notes[1:]]))
    return result


# ── git ──────────────────────────────────────────────────────────────────────────────

def _show(root: Path, rev: str, path: str) -> str | None:
    try:
        return secret_scan._git(root, "show", f"{rev}:{path}")
    except secret_scan.GitError:
        return None


def _changed_manifests(root: Path, *args: str) -> list[str]:
    out = secret_scan._git(root, "diff", "--name-only", "--no-renames", "--diff-filter=ACMRT", *args)
    return [p for p in out.splitlines() if p and manifest_kind(p)]


def changes_between(root: Path, base: str, head: str) -> list[tuple[str, str | None, str]]:
    return [(p, _show(root, base, p), _show(root, head, p) or "") for p in _changed_manifests(root, base, head)]


def changes_staged(root: Path) -> list[tuple[str, str | None, str]]:
    rows = []
    for path in _changed_manifests(root, "--cached"):
        staged = secret_scan._git(root, "show", f":{path}")
        rows.append((path, _show(root, "HEAD", path), staged))
    return rows


def changes_working_tree(root: Path, base: str) -> list[tuple[str, str | None, str]]:
    rows = []
    paths = set(_changed_manifests(root, base))
    untracked = secret_scan._git(root, "ls-files", "--others", "--exclude-standard").splitlines()
    paths |= {p for p in untracked if manifest_kind(p)}
    for path in sorted(paths):
        target = root / path
        if target.is_file():
            rows.append((path, _show(root, base, path), target.read_text(encoding="utf-8-sig", errors="replace")))
    return rows


def changes_pre_push(root: Path, stdin: str) -> list[tuple[str, str | None, str]]:
    rows: list[tuple[str, str | None, str]] = []
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4 or secret_scan.ZERO_SHA.match(parts[1]):
            continue
        local, remote = parts[1], parts[3]
        if secret_scan.ZERO_SHA.match(remote):
            known = secret_scan._git(root, "rev-list", "--reverse", local, "--not", "--remotes").split()
            if not known:
                continue
            parent = secret_scan._git(root, "rev-list", "--parents", "-n", "1", known[0]).split()
            base = parent[1] if len(parent) > 1 else secret_scan.EMPTY_TREE
        else:
            base = remote
        rows += changes_between(root, base, local)
    return rows


# ── CLI ──────────────────────────────────────────────────────────────────────────────

def _annotation(row: dict[str, Any]) -> str:
    level = "error" if row["severity"] == "block" else "warning"
    message = f"{row['name']}: {row['outcome']}: {row['why']}".replace("%", "%25").replace("\r", "").replace("\n", " ")
    return f"::{level} file={row['path']},line={max(row['line'], 1)}::{message}"


def summary_line(result: Result, mode: str) -> str:
    added = len(result.findings)
    return (f"dependency names ({mode}): {len(result.manifests)} manifests, {added} added packages, "
            f"{len(result.blocking)} missing, {len(result.warnings)} warnings, {len(result.unchecked)} not checked, "
            f"{len(result.not_checked)} manifest parts not read: {result.verdict}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dependency_names.py", description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--diff", metavar="BASE", help="check the packages the commits after BASE add (to --head)")
    mode.add_argument("--staged", action="store_true", help="check the packages staged for the next commit")
    mode.add_argument("--working-tree", action="store_true",
                      help="check the packages the working tree adds against HEAD (or --base)")
    mode.add_argument("--pre-push", action="store_true", help="a git pre-push hook: read the refs on stdin")
    parser.add_argument("--head", default="HEAD", help="the last commit for --diff (default HEAD)")
    parser.add_argument("--base", default="HEAD", help="what --working-tree compares with (default HEAD)")
    parser.add_argument("--root", help="the repository root (default: the git top level of this folder)")
    parser.add_argument("--offline", action="store_true", help="ask no registry: every package is not checked")
    parser.add_argument("--registry-fixture", help="a JSON file standing in for the registries (tests, offline review)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds per registry call (default 8)")
    parser.add_argument("--json", action="store_true", help="print one JSON report instead of lines")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        root = Path(args.root).resolve() if args.root else Path(
            secret_scan._git(Path.cwd(), "rev-parse", "--show-toplevel").strip()).resolve()
        if args.pre_push:
            mode_name, changes = "pre-push", changes_pre_push(root, sys.stdin.read())
        elif args.staged:
            mode_name, changes = "staged", changes_staged(root)
        elif args.working_tree:
            mode_name, changes = "working tree", changes_working_tree(root, args.base)
        else:
            mode_name, changes = "diff", changes_between(root, args.diff, args.head)
        registry = default_registry(args.offline, args.registry_fixture, args.timeout)
        result = check_manifests(changes, registry=registry, settings=load_settings(root))
    except (CheckError, secret_scan.GitError) as error:
        message = f"dependency name check could not run: {error}"
        print(json.dumps({"schema_version": 1, "verdict": "ERROR", "reason": message}) if args.json else message,
              file=sys.stdout if args.json else sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"schema_version": 1, "mode": mode_name, "root": str(root), "verdict": result.verdict,
                          "manifests": result.manifests, "findings": result.findings, "problems": result.problems,
                          "not_checked": result.not_checked, "coverage": COVERAGE, "cooldown_days": COOLDOWN_DAYS,
                          "rule": RULE}, indent=2))
    else:
        label = {"block": "BLOCK", "warn": "WARN ", "info": "NOTE "}
        for row in sorted(result.findings, key=lambda r: ({"block": 0, "warn": 1, "info": 2}[r["severity"]],
                                                          r["path"], r["line"])):
            print(f"{label[row['severity']]} {row['path']}:{row['line']}: {row['ecosystem']} package {row['name']}: "
                  f"{row['outcome']}: {row['why']}")
        for part in result.not_checked:
            print(f"WARN  NOT CHECKED {part}")
        for problem in result.problems:
            print(f"WARN  {problem}")
        if result.manifests:
            print(f"NOTE  read: {COVERAGE}")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            for part in result.not_checked:
                print(f"::warning::dependency names NOT CHECKED: {part}")
            for row in result.findings:
                if row["severity"] != "info":
                    print(_annotation(row))
        print(summary_line(result, mode_name))
    return 1 if result.blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
