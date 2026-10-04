"""T2: every route of the app carries the auth dependency or is on a named public list, and no
route takes an untyped body.

Shipped by Earned Green (awbp/templates/security); repository facts live in
eg_security_config.py next to this file. Why: Broken Access Control is OWASP A01 and missing
authorization (CWE-862) has no sink for a scanner to match, so the inventory is a test.

Cannot catch: auth done in middleware or inline in the endpoint body (list those routes as
public with the reason), a dependency that is named like the auth dependency but does not
check anything, wrong roles (a VIEWER allowed to write), and untyped fields nested inside a
Pydantic model.
"""
from __future__ import annotations

import re

import pytest

import eg_route_inventory as inv
import eg_security_config as cfg


@pytest.fixture(scope="module")
def routes():
    app = inv.load_app(cfg.APP_IMPORT)
    found = [r for r in inv.iter_routes(app) if r.path not in cfg.IGNORED_PATHS and not inv.is_framework_route(r)]
    assert found, f"no routes found in {cfg.APP_IMPORT}; is APP_IMPORT right?"
    return found


def _fmt(rows):
    return "\n  " + "\n  ".join(rows)


def test_auth_dependencies_are_configured():
    assert cfg.AUTH_DEPENDENCIES, "AUTH_DEPENDENCIES is empty, so every route would count as public"


def test_every_route_is_authenticated_or_public(routes):
    missing = []
    for r in routes:
        if r.key in cfg.PUBLIC_ROUTES or ("*", r.path) in cfg.PUBLIC_ROUTES:
            continue
        if not inv.matches_auth(r, cfg.AUTH_DEPENDENCIES):
            missing.append(f"{r.method} {r.path} ({r.kind}, {r.endpoint}) has none of "
                           f"{sorted(cfg.AUTH_DEPENDENCIES)} and is not in PUBLIC_ROUTES")
    assert not missing, "routes without auth:" + _fmt(missing)


def test_at_least_one_route_is_authenticated(routes):
    # Guards against a renamed auth dependency making the test pass on an all public list.
    assert any(inv.matches_auth(r, cfg.AUTH_DEPENDENCIES) for r in routes), (
        f"no route matches {sorted(cfg.AUTH_DEPENDENCIES)}; the dependency was renamed or the config is wrong")


def test_public_list_has_reasons_and_no_stale_entries(routes):
    keys = {r.key for r in routes} | {("*", r.path) for r in routes if r.kind == "mount"}
    problems = []
    for name, table in (("PUBLIC_ROUTES", cfg.PUBLIC_ROUTES), ("RAW_BODY_ALLOWED", cfg.RAW_BODY_ALLOWED)):
        for key, reason in table.items():
            if not isinstance(reason, str) or len(reason.strip()) < 8:
                problems.append(f"{name}{key}: give a real reason, got {reason!r}")
            if key not in keys:
                problems.append(f"{name}{key}: no such route any more; remove the entry")
    assert not problems, "exception lists:" + _fmt(problems)


def test_no_untyped_request_bodies(routes):
    problems = []
    for r in routes:
        if r.kind != "api" or r.key in cfg.RAW_BODY_ALLOWED:
            continue
        for p in inv.body_problems(r, raw_request_fails=cfg.RAW_REQUEST_ON_WRITE_FAILS):
            problems.append(f"{r.method} {r.path}: {p}")
    assert not problems, "untyped bodies:" + _fmt(problems)


def test_id_pattern_compiles():
    re.compile(cfg.ID_PARAM_PATTERN)
