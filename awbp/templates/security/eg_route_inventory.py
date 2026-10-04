"""Route inventory for FastAPI apps, shared by the Earned Green security tests (T2, T4).

Shipped by Earned Green (awbp/templates/security). Copied into a product repository by
`python -B awbp/ci_templates.py --target <repo>`. Do not edit the copy for one repository's
needs; put repository facts in eg_security_config.py instead.

What it reads: every route of the app, including routes of FastAPI or Starlette apps mounted
with app.mount(...), and for each route the whole dependency tree (route, router and nested
dependencies), the request body parameters and whether the endpoint takes the raw Request.

What it cannot see: authentication done by middleware, inline checks inside the endpoint body
(for example `if not token_ok(request): raise ...`), and anything decided at request time.
Such routes show up as unauthenticated and must be listed in PUBLIC_ROUTES with the reason.
"""
from __future__ import annotations

import collections.abc
import importlib
import inspect
import re
import types
import typing
from dataclasses import dataclass, field
from typing import Any, Iterable

IGNORED_METHODS = {"HEAD", "OPTIONS"}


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
                            [p.name for p in (dependant.path_params or [])])
        elif dependant is not None and getattr(route, "methods", None):
            tokens = _walk_dependant(dependant)
            body = [(f.name, _field_annotation(f)) for f in (dependant.body_params or [])]
            path = prefix + route.path
            params = [p.name for p in (dependant.path_params or [])]
            for method in sorted(set(route.methods) - IGNORED_METHODS):
                yield RouteInfo(method, path, "api", _endpoint_name(route.endpoint), set(tokens), list(body),
                                bool(dependant.request_param_name), list(params))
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


def body_problems(info: RouteInfo, write_methods: Iterable[str] = ("POST", "PUT", "PATCH", "DELETE"),
                  raw_request_fails: bool = True) -> list[str]:
    problems = []
    for name, ann in info.body_params:
        if _is_untyped(ann):
            problems.append(f"body parameter '{name}' is untyped ({_type_name(ann)}); declare a Pydantic model")
    if raw_request_fails and info.takes_request and info.method in set(write_methods):
        problems.append("endpoint takes the raw Request on a write method, so its body is unchecked")
    return problems


def _type_name(ann: Any) -> str:
    if ann is None:
        return "no annotation"
    return getattr(ann, "__name__", None) or re.sub(r"typing\.", "", repr(ann))
