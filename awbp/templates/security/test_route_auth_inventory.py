"""T2: every route of the app carries the auth dependency or a public route marker with a reason,
and no route takes an untyped body.

Shipped by Earned Green (awbp/templates/security); repository facts live in
eg_security_config.py next to this file. Why: Broken Access Control is OWASP A01 and missing
authorization (CWE-862) has no sink for a scanner to match, so the inventory is a test.

Public routes are declared in code, next to the route, with a marker dependency (see
eg_route_inventory.py, PUBLIC_MARKER_ATTRIBUTE); the reason travels with the route. The old
PUBLIC_ROUTES list in eg_security_config.py is a deprecated fallback: its entries still pass, are
reported, and fail when DEPRECATED_PUBLIC_LIST_FAILS is true.

Only new problems fail (the ratchet): a route without auth and an untyped body recorded in the repository's
.earned-green/security-baseline.json are known problems and pass; a recorded one that is fixed fails until its
entry is removed; each run prints how many are still open. Write the file with
EG_SECURITY_BASELINE_WRITE=1 python -m pytest -q tests/security (see eg_route_inventory.py).

Cannot catch: auth done in middleware or inline in the endpoint body (mark those routes public
with the reason), a dependency that is named like the auth dependency but does not check
anything, wrong roles (a VIEWER allowed to write), and untyped fields nested inside a Pydantic
model.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

import eg_route_inventory as inv
import eg_security_config as cfg

LEGACY_PUBLIC = getattr(cfg, "PUBLIC_ROUTES", None) or {}
HERE = Path(__file__).resolve().parent   # the baseline is found from the git root above this folder


@pytest.fixture(scope="module")
def routes():
    app = inv.load_app(cfg.APP_IMPORT)
    found = [r for r in inv.iter_routes(app) if r.path not in cfg.IGNORED_PATHS and not inv.is_framework_route(r)]
    assert found, f"no routes found in {cfg.APP_IMPORT}; is APP_IMPORT right?"
    return found


@pytest.fixture(scope="module")
def classified(routes):
    return inv.classify(routes, cfg.AUTH_DEPENDENCIES, LEGACY_PUBLIC)


def _fmt(rows):
    return "\n  " + "\n  ".join(rows)


def test_auth_dependencies_are_configured():
    assert cfg.AUTH_DEPENDENCIES, "AUTH_DEPENDENCIES is empty, so every route would count as public"


def test_every_route_is_authenticated_or_public(classified, capsys):
    problems = [(f"{r.method} {r.path}", f"{r.method} {r.path} ({r.kind}, {r.endpoint}) has none of "
                 f"{sorted(cfg.AUTH_DEPENDENCIES)} and no public route marker") for r in classified["missing"]]
    problems += [(f"{r.method} {r.path}", f"{r.method} {r.path} ({r.endpoint}): public route marker with an empty "
                  f"reason; say why it is safe") for r in classified["empty_reason"]]
    inv.enforce_baseline("unauthenticated_route", problems, "routes without auth:", capsys, HERE)


def test_public_markers_are_not_redundant(classified):
    redundant = [f"{r.method} {r.path} ({r.endpoint}) has an auth dependency and a public route marker; "
                 f"remove the marker" for r in classified["redundant"]]
    assert not redundant, "redundant public markers:" + _fmt(redundant)


def test_deprecated_public_list(classified):
    if not LEGACY_PUBLIC:
        return
    used = [f"{r.method} {r.path}" for r in classified["legacy_public"]]
    message = ("PUBLIC_ROUTES in eg_security_config.py is deprecated; mark these routes in code with a public "
               "route marker and the same reason:" + _fmt(used or [str(k) for k in LEGACY_PUBLIC]))
    if getattr(cfg, "DEPRECATED_PUBLIC_LIST_FAILS", False):
        pytest.fail(message)
    warnings.warn(message, DeprecationWarning)


def test_at_least_one_route_is_authenticated(routes):
    # Guards against a renamed auth dependency making the test pass on an all public app.
    assert any(inv.matches_auth(r, cfg.AUTH_DEPENDENCIES) for r in routes), (
        f"no route matches {sorted(cfg.AUTH_DEPENDENCIES)}; the dependency was renamed or the config is wrong")


def test_public_list_has_reasons_and_no_stale_entries(routes):
    keys = {r.key for r in routes} | {("*", r.path) for r in routes if r.kind == "mount"}
    problems = []
    for name, table in (("PUBLIC_ROUTES", LEGACY_PUBLIC), ("RAW_BODY_ALLOWED", cfg.RAW_BODY_ALLOWED)):
        for key, reason in table.items():
            if not isinstance(reason, str) or len(reason.strip()) < 8:
                problems.append(f"{name}{key}: give a real reason, got {reason!r}")
            if key not in keys:
                problems.append(f"{name}{key}: no such route any more; remove the entry")
    assert not problems, "exception lists:" + _fmt(problems)


def test_no_untyped_request_bodies(routes, capsys):
    problems = []
    for r in routes:
        if r.kind != "api" or r.key in cfg.RAW_BODY_ALLOWED:
            continue
        for key, p in inv.body_problem_items(r, raw_request_fails=cfg.RAW_REQUEST_ON_WRITE_FAILS):
            problems.append((key, f"{r.method} {r.path}: {p}"))
    inv.enforce_baseline("untyped_body", problems, "untyped bodies:", capsys, HERE)


def test_id_pattern_compiles():
    re.compile(cfg.ID_PARAM_PATTERN)
