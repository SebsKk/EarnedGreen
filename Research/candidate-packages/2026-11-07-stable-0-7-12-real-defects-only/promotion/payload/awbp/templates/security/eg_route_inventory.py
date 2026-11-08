"""Route inventory for FastAPI apps, shared by the Earned Green security tests (T2, T4).

Shipped by Earned Green (awbp/templates/security). Copied into a product repository by
`python -B awbp/ci_templates.py --target <repo>`. Do not edit the copy for one repository's
needs; put repository facts in eg_security_config.py instead.

What it reads: every route of the app, including routes of FastAPI or Starlette apps mounted
with app.mount(...), and for each route the whole dependency tree (route, router and nested
dependencies), the request body parameters and whether the endpoint takes the raw Request.

What it cannot see: authentication done by middleware, inline checks inside the endpoint body
(for example `if not token_ok(request): raise ...`), and anything decided at request time.
Such routes show up as unauthenticated and must carry a public route marker with the reason.

Public route marker: a dependency whose callable has the attribute PUBLIC_MARKER_ATTRIBUTE set to
the reason the route is safe without authentication, declared next to the route, for example
`@router.get("/health", dependencies=[public_route("load balancer probe")])` where public_route
returns Depends(<a no-op function carrying the attribute>). The inventory reads markers from the
app (route, router and nested dependencies), so there is no separate list to keep in step.
classify() is the one rule: a route passes with an auth dependency, or with a marker whose reason
is not empty; a marker on a route that has an auth dependency is redundant. The old PUBLIC_ROUTES
list in eg_security_config.py is still accepted as a deprecated fallback, and reported.

Security baseline (the ratchet, at the end of this file): known problems recorded in the repository's
.earned-green/security-baseline.json do not fail; new ones do, and a recorded one that has gone is a notice asking
for its entry to be removed. enforce_baseline() is the one rule the three checks share; the tests write the file when run
with EG_SECURITY_BASELINE_WRITE=1.
"""
from __future__ import annotations

import collections.abc
import datetime
import importlib
import inspect
import json
import os
import re
import types
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

IGNORED_METHODS = {"HEAD", "OPTIONS"}
PUBLIC_MARKER_ATTRIBUTE = "__public_route__"


@dataclass
class RouteInfo:
    method: str                     # GET, POST, ..., WS for websockets, * for opaque mounts
    path: str                       # full path including mount prefixes
    kind: str                       # api, websocket, starlette, mount
    endpoint: str                   # module.qualname of the endpoint, or the mounted app type
    dependency_tokens: set[str] = field(default_factory=set)
    body_params: list[tuple[str, Any]] = field(default_factory=list)
    takes_request: bool = False
    path_params: list[str] = field(default_factory=list)
    public_reasons: list[str] = field(default_factory=list)   # one per public route marker found

    @property
    def key(self) -> tuple[str, str]:
        return (self.method, self.path)


def load_app(spec: str):
    """Import "package.module:attribute" and return the attribute."""
    if ":" not in spec:
        raise ValueError(f"APP_IMPORT must look like 'package.module:app', got {spec!r}")
    module_name, attr = spec.split(":", 1)
    module = importlib.import_module(module_name)
    obj = module
    for part in attr.split("."):
        obj = getattr(obj, part)
    return obj() if inspect.isfunction(obj) else obj


def _call_tokens(call: Any) -> set[str]:
    """Names a dependency can be matched by: its name, qualified name, module.name, and for a
    closure made by a factory (require_role("ADMIN") returns _guard) the factory name."""
    if call is None:
        return set()
    target = call
    if not (inspect.isfunction(target) or inspect.ismethod(target) or inspect.isclass(target)):
        target = type(call)          # a callable instance such as HTTPBearer()
    name = getattr(target, "__name__", type(target).__name__)
    qual = getattr(target, "__qualname__", name)
    module = getattr(target, "__module__", "") or ""
    tokens = {name, qual}
    if module:
        tokens.add(f"{module}.{name}")
        tokens.add(f"{module}.{qual}")
    if ".<locals>." in qual:
        factory = qual.split(".<locals>.")[0]
        tokens.add(factory)
        if module:
            tokens.add(f"{module}.{factory}")
    return tokens


def _walk_dependant(dependant: Any, seen: set[int] | None = None) -> set[str]:
    seen = set() if seen is None else seen
    tokens: set[str] = set()
    for dep in getattr(dependant, "dependencies", []) or []:
        if id(dep) in seen:
            continue
        seen.add(id(dep))
        tokens |= _call_tokens(getattr(dep, "call", None))
        tokens |= _walk_dependant(dep, seen)
    return tokens


def _walk_markers(dependant: Any, seen: set[int] | None = None) -> list[str]:
    """The reason of every public route marker in the dependency tree. A marker whose reason is not
    a string counts as an empty reason."""
    seen = set() if seen is None else seen
    reasons: list[str] = []
    for dep in getattr(dependant, "dependencies", []) or []:
        if id(dep) in seen:
            continue
        seen.add(id(dep))
        call = getattr(dep, "call", None)
        if call is not None and hasattr(call, PUBLIC_MARKER_ATTRIBUTE):
            reason = getattr(call, PUBLIC_MARKER_ATTRIBUTE)
            reasons.append(reason.strip() if isinstance(reason, str) else "")
        reasons += _walk_markers(dep, seen)
    return reasons


def _field_annotation(model_field: Any) -> Any:
    info = getattr(model_field, "field_info", None)
    ann = getattr(info, "annotation", None) if info is not None else None
    if ann is None:
        ann = getattr(model_field, "type_", None)
    return ann


def _endpoint_name(endpoint: Any) -> str:
    return f"{getattr(endpoint, '__module__', '?')}.{getattr(endpoint, '__qualname__', repr(endpoint))}"


def _expand(routes: Iterable[Any]) -> Iterable[Any]:
    """FastAPI 0.13x and later keep an included router as one lazy _IncludedRouter entry;
    expand it into its effective routes (prefix and router dependencies applied). Older
    FastAPI already lists the copied APIRoutes, so they pass through unchanged."""
    for route in routes:
        contexts = getattr(route, "effective_route_contexts", None)
        if callable(contexts):
            for ctx in contexts():
                starlette_route = getattr(ctx, "starlette_route", None)
                yield starlette_route if starlette_route is not None else ctx
        else:
            yield route


def iter_routes(app: Any, prefix: str = "") -> Iterable[RouteInfo]:
    from fastapi.routing import APIWebSocketRoute
    from starlette.routing import Mount, Route, WebSocketRoute

    routes = getattr(app, "routes", None)
    if routes is None and hasattr(app, "router"):
        routes = app.router.routes
    for route in _expand(routes or []):
        dependant = getattr(route, "dependant", None)
        if isinstance(route, APIWebSocketRoute):
            yield RouteInfo("WS", prefix + route.path, "websocket", _endpoint_name(route.endpoint),
                            _walk_dependant(dependant), [], False,
                            [p.name for p in (dependant.path_params or [])], _walk_markers(dependant))
        elif dependant is not None and getattr(route, "methods", None):
            tokens = _walk_dependant(dependant)
            reasons = _walk_markers(dependant)
            body = [(f.name, _field_annotation(f)) for f in (dependant.body_params or [])]
            path = prefix + route.path
            params = [p.name for p in (dependant.path_params or [])]
            for method in sorted(set(route.methods) - IGNORED_METHODS):
                yield RouteInfo(method, path, "api", _endpoint_name(route.endpoint), set(tokens), list(body),
                                bool(dependant.request_param_name), list(params), list(reasons))
        elif isinstance(route, Mount):
            sub_routes = getattr(route.app, "routes", None)
            if sub_routes:
                yield from iter_routes(route.app, prefix + route.path)
            else:
                yield RouteInfo("*", prefix + route.path, "mount", type(route.app).__name__)
        elif isinstance(route, (Route, WebSocketRoute)):
            methods = sorted(set(getattr(route, "methods", None) or {"WS"}) - IGNORED_METHODS)
            for method in methods:
                yield RouteInfo(method, prefix + route.path, "starlette", _endpoint_name(route.endpoint))
        else:
            # Unknown route type: report it so the test fails loudly instead of skipping it.
            yield RouteInfo("*", prefix + str(getattr(route, "path", None) or "?"), "mount", type(route).__name__)


def is_framework_route(info: RouteInfo) -> bool:
    """FastAPI's own docs and schema routes (also inside mounted apps); they serve no data."""
    return info.kind == "starlette" and info.endpoint.startswith("fastapi.applications.")


def matches_auth(info: RouteInfo, auth_dependencies: Iterable[str]) -> bool:
    wanted = set(auth_dependencies)
    return bool(info.dependency_tokens & wanted)


def classify(routes: Iterable[RouteInfo], auth_dependencies: Iterable[str],
             legacy_public: dict | None = None) -> dict[str, list[RouteInfo]]:
    """The route auth rule, used by the inventory test and by its proofs.

    missing        no auth dependency, no public route marker, not on the deprecated list
    empty_reason   a public route marker with an empty reason (and no auth dependency)
    redundant      a public route marker on a route that has an auth dependency
    legacy_public  passes only because of the deprecated PUBLIC_ROUTES list
    """
    legacy = legacy_public or {}
    result: dict[str, list[RouteInfo]] = {"missing": [], "empty_reason": [], "redundant": [], "legacy_public": []}
    for r in routes:
        authed = matches_auth(r, auth_dependencies)
        if r.public_reasons:
            if authed:
                result["redundant"].append(r)
            elif not all(reason.strip() for reason in r.public_reasons):
                result["empty_reason"].append(r)
            continue
        if authed:
            continue
        if r.key in legacy or ("*", r.path) in legacy:
            result["legacy_public"].append(r)
            continue
        result["missing"].append(r)
    return result


def _is_untyped(ann: Any) -> bool:
    if ann is None or ann is Any or ann is object or ann is dict or ann is list or ann is bytes:
        return True
    origin = typing.get_origin(ann)
    args = typing.get_args(ann)
    if origin is typing.Annotated:
        return _is_untyped(args[0])
    if origin in (typing.Union, types.UnionType):
        return any(_is_untyped(a) for a in args if a is not type(None))
    if origin in (dict, collections.abc.Mapping, collections.abc.MutableMapping):
        return not args or any(a is Any or a is object for a in args)
    if origin in (list, set, frozenset, tuple, collections.abc.Sequence, collections.abc.Iterable):
        return not args or any(_is_untyped(a) for a in args if a is not Ellipsis)
    return False


def body_problem_items(info: RouteInfo, write_methods: Iterable[str] = ("POST", "PUT", "PATCH", "DELETE"),
                       raw_request_fails: bool = True) -> list[tuple[str, str]]:
    """(baseline key, message) per body problem of the route. The key names the route and the parameter only, so a
    changed type name does not make a known problem look new."""
    problems = []
    for name, ann in info.body_params:
        if _is_untyped(ann):
            problems.append((f"{info.method} {info.path} body {name}",
                             f"body parameter '{name}' is untyped ({_type_name(ann)}); declare a Pydantic model"))
    if raw_request_fails and info.takes_request and info.method in set(write_methods):
        problems.append((f"{info.method} {info.path} raw Request",
                         "endpoint takes the raw Request on a write method, so its body is unchecked"))
    return problems


def body_problems(info: RouteInfo, write_methods: Iterable[str] = ("POST", "PUT", "PATCH", "DELETE"),
                  raw_request_fails: bool = True) -> list[str]:
    return [message for _key, message in body_problem_items(info, write_methods, raw_request_fails)]


def _type_name(ann: Any) -> str:
    if ann is None:
        return "no annotation"
    return getattr(ann, "__name__", None) or re.sub(r"typing\.", "", repr(ann))


# ---------------------------------------------------------------- the security baseline (only new problems fail)
#
# Known problems found on the day a repository was set up live in .earned-green/security-baseline.json at the
# repository root, one entry per problem: kind, key, ledger_id, owner, reason. A tool writes the entries from the
# actual findings (never typed by hand), and a person fills ledger_id, owner and reason in the pull request.
# Each of the three checks below subtracts the baseline: a problem not in it fails; an entry that no longer occurs is
# a notice with "fixed: remove this entry", because someone who fixed a problem has broken nothing, and the line stays
# until the entry goes; every run prints how many known problems are still open. A malformed baseline fails, it never
# passes silently. A missing file is an empty baseline.
#
# Writer: run the security tests with EG_SECURITY_BASELINE_WRITE=1 (or =strict) on a developer machine, from the
# folder CI runs the tests in:
#     EG_SECURITY_BASELINE_WRITE=1 python -m pytest -q tests/security
# Each check then writes its own kind from the current findings and passes. Filled ledger_id, owner and reason
# are carried over for problems already listed; new entries get them empty for a person to fill (the checks fail
# until they are filled). With =strict the writer refuses, writing nothing, when an entry would be left unfilled.
# Writing is refused under CI: the baseline is the repository's file, reviewed in a pull request.

BASELINE_REL = ".earned-green/security-baseline.json"
BASELINE_SCHEMA = 1
BASELINE_PATH_ENV = "EG_SECURITY_BASELINE"          # another path for the baseline file (tests, unusual layouts)
BASELINE_WRITE_ENV = "EG_SECURITY_BASELINE_WRITE"   # "1" writes, "strict" writes only fully filled entries
# Our own schema values (a closed set): the check each kind belongs to.
BASELINE_KINDS = {
    "unauthenticated_route": "test_route_auth_inventory.py::test_every_route_is_authenticated_or_public",
    "untyped_body": "test_route_auth_inventory.py::test_no_untyped_request_bodies",
    "uncovered_id_route": "test_cross_tenant.py::test_every_id_route_has_a_cross_tenant_case",
}
BASELINE_ENTRY_FIELDS = ("kind", "key", "ledger_id", "owner", "reason")
BASELINE_FILLED_FIELDS = ("ledger_id", "owner", "reason")
BASELINE_TOP_FIELDS = {"schema_version", "created", "note", "entries"}
BASELINE_NOTE = ("Known security problems of this repository, written by Earned Green's security tests "
                 "(EG_SECURITY_BASELINE_WRITE=1 python -m pytest tests/security) from the actual findings. Fill "
                 "ledger_id, owner and reason for each entry. Only new problems fail; an entry that no longer occurs "
                 "gets a notice until it is removed, so this list only shrinks.")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class BaselineError(ValueError):
    """The baseline file cannot be used: not JSON, wrong schema, or an entry without its fields."""


def baseline_path(start: Any = None) -> Path:
    """EG_SECURITY_BASELINE when set; else .earned-green/security-baseline.json at the git root found walking up
    from `start` (default: the current folder); else in the current folder."""
    override = os.environ.get(BASELINE_PATH_ENV, "").strip()
    if override:
        return Path(override)
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / ".git").exists():
            return folder / BASELINE_REL
    return Path.cwd() / BASELINE_REL


def _unfilled(value: Any) -> bool:
    return not isinstance(value, str) or not value.strip() or value.strip().upper() == "TODO"


def load_baseline(path: Path, require_filled: bool = True) -> dict[tuple[str, str], dict] | None:
    """The entries by (kind, key), or None when the file does not exist. Raises BaselineError on anything that is
    not exactly the schema; with require_filled, also on an entry whose ledger_id, owner or reason is empty or
    TODO."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise BaselineError(f"cannot read it ({exc})") from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise BaselineError(f"not valid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise BaselineError("the top level must be an object")
    extra = set(data) - BASELINE_TOP_FIELDS
    if extra:
        raise BaselineError(f"unknown top level fields {sorted(extra)}; allowed {sorted(BASELINE_TOP_FIELDS)}")
    if data.get("schema_version") != BASELINE_SCHEMA:
        raise BaselineError(f"schema_version must be {BASELINE_SCHEMA}, got {data.get('schema_version')!r}")
    created = data.get("created")
    if created is not None and not (isinstance(created, str) and _DATE.match(created)):
        raise BaselineError(f"created must be a date YYYY-MM-DD or null, got {created!r}")
    note = data.get("note")
    if note is not None and not isinstance(note, str):
        raise BaselineError("note must be a string")
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise BaselineError("entries must be a list")
    out: dict[tuple[str, str], dict] = {}
    unfilled = []
    for i, entry in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(entry, dict):
            raise BaselineError(f"{where} must be an object")
        if set(entry) != set(BASELINE_ENTRY_FIELDS):
            raise BaselineError(f"{where} must have exactly the fields {list(BASELINE_ENTRY_FIELDS)}, got {sorted(entry)}")
        if not all(isinstance(entry[f], str) for f in BASELINE_ENTRY_FIELDS):
            raise BaselineError(f"{where}: every field must be a string")
        if entry["kind"] not in BASELINE_KINDS:
            raise BaselineError(f"{where}: unknown kind {entry['kind']!r}; known {sorted(BASELINE_KINDS)}")
        if not entry["key"].strip():
            raise BaselineError(f"{where}: key is empty")
        ident = (entry["kind"], entry["key"])
        if ident in out:
            raise BaselineError(f"{where}: {entry['kind']} {entry['key']!r} is listed twice")
        missing = [f for f in BASELINE_FILLED_FIELDS if _unfilled(entry[f])]
        if missing:
            unfilled.append(f"{entry['kind']} {entry['key']}: fill {', '.join(missing)}")
        out[ident] = entry
    if require_filled and unfilled:
        raise BaselineError("entries a person must complete (ledger row, owner, reason):\n  " + "\n  ".join(unfilled))
    return out


def write_baseline_kind(path: Path, kind: str, keys: Iterable[str], strict: bool = False) -> dict:
    """Replace the entries of `kind` with one per key, carrying ledger_id, owner and reason over from entries
    already listed; other kinds are kept. With strict, refuse (BaselineError, nothing written) when an entry of
    `kind` would be left unfilled. Returns {"added": [...], "removed": [...], "unfilled": [...]}."""
    if kind not in BASELINE_KINDS:
        raise BaselineError(f"unknown kind {kind!r}")
    old = load_baseline(path, require_filled=False)
    raw = json.loads(path.read_text(encoding="utf-8-sig")) if old is not None else {}
    wanted = sorted(set(keys))
    kept = [e for e in (old or {}).values() if e["kind"] != kind]
    mine = []
    for key in wanted:
        prior = (old or {}).get((kind, key)) or {}
        mine.append({"kind": kind, "key": key, "ledger_id": prior.get("ledger_id", ""),
                     "owner": prior.get("owner", ""), "reason": prior.get("reason", "")})
    unfilled = [f"{kind} {e['key']}" for e in mine if any(_unfilled(e[f]) for f in BASELINE_FILLED_FIELDS)]
    if strict and unfilled:
        raise BaselineError("strict: these entries have no ledger_id, owner or reason, so nothing was written:\n  "
                            + "\n  ".join(unfilled))
    before = {k for (kd, k) in (old or {}) if kd == kind}
    data = {"schema_version": BASELINE_SCHEMA,
            "created": raw.get("created") or datetime.date.today().isoformat(),
            "note": raw.get("note") or BASELINE_NOTE,
            "entries": sorted(kept + mine, key=lambda e: (e["kind"], e["key"]))}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return {"added": sorted(set(wanted) - before), "removed": sorted(before - set(wanted)), "unfilled": unfilled}


def _say(line: str, capsys: Any = None, level: str = "notice") -> None:
    """Print past pytest's capture: a GitHub notice (or warning) under Actions, a plain line elsewhere."""
    text = (f"::{level} title=Earned Green baseline::{line}" if os.environ.get("GITHUB_ACTIONS") == "true"
            else f"Earned Green baseline{' warning' if level == 'warning' else ''}: {line}")
    if capsys is not None:
        with capsys.disabled():
            print("\n" + text)
    else:
        print(text)


def enforce_baseline(kind: str, findings: list[tuple[str, str]], header: str, capsys: Any = None,
                     start: Any = None, warn_only: bool = False) -> None:
    """The ratchet for one check. `findings` is (baseline key, message) per problem found now. Fails (pytest.fail)
    on a problem whose key is not in the baseline and on a malformed baseline; a baseline entry of this kind that no
    longer occurs is a notice naming the entry; prints the count of known problems still open. In write mode it
    writes instead. With warn_only (set by an owner ruling, for example UNCOVERED_ID_ROUTES_FAIL = False) the
    comparison is the same, but new and fixed entries are reported as warnings with their counts (a GitHub
    ::warning:: line under Actions and a pytest warning) and the test passes; a malformed baseline still fails."""
    import pytest
    path = baseline_path(start)
    mode = os.environ.get(BASELINE_WRITE_ENV, "").strip().lower()
    if mode:
        if mode not in ("1", "true", "strict"):
            pytest.fail(f"{BASELINE_WRITE_ENV} must be 1 or strict, got {mode!r}", pytrace=False)
        if os.environ.get("CI", "").lower() == "true" or os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail(f"{BASELINE_WRITE_ENV} is set under CI: the baseline is written on a developer machine and "
                        "reviewed in a pull request, never in CI", pytrace=False)
        try:
            result = write_baseline_kind(path, kind, [key for key, _m in findings], strict=(mode == "strict"))
        except BaselineError as exc:
            pytest.fail(f"{path}: {exc}", pytrace=False)
        _say(f"wrote {kind} to {path}: {len({k for k, _m in findings})} entries, added {len(result['added'])}, "
             f"removed {len(result['removed'])}, left for a person to fill {len(result['unfilled'])}", capsys)
        return
    try:
        baseline = load_baseline(path)
    except BaselineError as exc:
        pytest.fail(f"the security baseline {path} is malformed, so no check can rely on it: {exc}", pytrace=False)
    known = {k for (kd, k) in (baseline or {}) if kd == kind}
    found_keys = {key for key, _m in findings}
    new = [message for key, message in findings if key not in known]
    fixed = sorted(known - found_keys)
    if baseline is not None:
        open_now = sorted(known & found_keys)
        ledger = sorted({baseline[(kind, k)]["ledger_id"] for k in open_now})
        _say(f"{kind}: {len(open_now)} known problem(s) still open in {BASELINE_REL}"
             + (f" (ledger {', '.join(ledger)})" if ledger else ""), capsys)
    problems = []
    if new:
        problems.append(header + "\n  " + "\n  ".join(new))
    gone = (f"fixed: remove this entry from {BASELINE_REL}, so the list only shrinks: "
            + "; ".join(f"{kind} {k}" for k in fixed)) if fixed else ""
    if gone and not warn_only:
        _say(gone, capsys)
    elif gone:
        problems.append(gone)
    if problems and warn_only:
        import warnings
        summary = (f"{kind}: {len(new)} new, {len(fixed)} fixed against {BASELINE_REL}; warning only by owner "
                   "ruling, so the test passes")
        _say(summary, capsys, level="warning")
        warnings.warn(UserWarning(summary + "\n" + "\n".join(problems)), stacklevel=2)
        return
    if problems:
        pytest.fail("\n".join(problems), pytrace=False)
