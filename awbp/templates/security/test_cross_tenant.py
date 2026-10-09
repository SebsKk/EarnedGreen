"""T4: for each resource read or written by id, a second tenant's token gets 403 or 404.

Shipped by Earned Green (awbp/templates/security); the cases and the two tenants live in
eg_security_config.py (or your conftest's eg_tenant_context fixture). Why: IDOR (CWE-639)
and missing authorization (CWE-862) leak one client's data to another, and scanners rarely
see them.

Three checks:
  coverage  every authenticated route with an id path parameter has a case or is listed in
            NOT_TENANT_SCOPED with a reason (a new id route without a case warns, or fails when
            UNCOVERED_ID_ROUTES_FAIL is True in the config)
  isolation tenant B gets 403 or 404 on each request of each case, then tenant A does not
  forging   an object A creates while sending tenant B's id in the body stays A's; with no
            forge case, FORGE_NOT_APPLICABLE in the config must say why (no create takes a
            tenant id in its body), or the test fails. There is no skip: an untested case
            either fails or carries a stated reason a reviewer reads in the config.

Only new problems fail (the ratchet): an id route without a case recorded in the repository's
.earned-green/security-baseline.json (kind uncovered_id_route) is a known problem and passes; a recorded one that
gets a case or goes away fails until its entry is removed; each run prints how many are still open. With
UNCOVERED_ID_ROUTES_FAIL False (the default, owner ruling 2026-10-09) the same comparison runs, but new and fixed
entries are warnings with counts (a GitHub ::warning:: line and a pytest warning) and the test passes; a malformed
baseline still fails, and a route with no login check still fails in test_route_auth_inventory.py. Write the
file with EG_SECURITY_BASELINE_WRITE=1 python -m pytest -q tests/security (see eg_route_inventory.py). Leaks
found by the isolation and forging checks are never baselined: they fail.

Cannot catch: leaks through list or search endpoints without an id in the path (add them as
cases whose request checks the body yourself), leaks inside a 200 response that only hides
some fields, routes whose case you wrote wrongly, and a tenant boundary the token does not
carry (for example a shared admin token).
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import eg_route_inventory as inv
import eg_security_config as cfg

DENIED = {403, 404}
HERE = Path(__file__).resolve().parent   # the baseline is found from the git root above this folder


@pytest.fixture
def ctx(request):
    try:
        return request.getfixturevalue("eg_tenant_context")
    except pytest.FixtureLookupError:
        return SimpleNamespace(client=cfg.make_client(), headers_a=cfg.tenant_headers(cfg.TENANT_A),
                               headers_b=cfg.tenant_headers(cfg.TENANT_B), tenant_a=cfg.TENANT_A,
                               tenant_b=cfg.TENANT_B)


def _send(client, method, path, body, headers):
    return client.request(method, path, json=body, headers=headers)


def _template_key(method, template):
    return (method.upper(), template)


def test_tenants_are_distinct(ctx):
    assert ctx.tenant_a != ctx.tenant_b
    assert ctx.headers_a != ctx.headers_b, "both tenants send the same headers"


def test_every_id_route_has_a_cross_tenant_case(capsys):
    app = inv.load_app(cfg.APP_IMPORT)
    pattern = re.compile(cfg.ID_PARAM_PATTERN)
    covered = {_template_key(m, p) for res in cfg.RESOURCES for (m, p, _b) in res["requests"]}
    uncovered, stale = [], []
    keys = set()
    for r in inv.iter_routes(app):
        keys.add(r.key)
        legacy = getattr(cfg, "PUBLIC_ROUTES", None) or {}
        if r.public_reasons or r.key in legacy or not inv.matches_auth(r, cfg.AUTH_DEPENDENCIES):
            continue
        if not any(pattern.search(p) for p in r.path_params):
            continue
        if r.key not in covered and r.key not in cfg.NOT_TENANT_SCOPED:
            uncovered.append((f"{r.method} {r.path}", f"{r.method} {r.path}"))
    for key, reason in cfg.NOT_TENANT_SCOPED.items():
        if key not in keys:
            stale.append(f"NOT_TENANT_SCOPED{key}: no such route any more")
        elif not isinstance(reason, str) or len(reason.strip()) < 8:
            stale.append(f"NOT_TENANT_SCOPED{key}: give a real reason")
    for key in covered - keys:
        stale.append(f"case request {key}: no such route")
    assert not stale, "stale entries:\n  " + "\n  ".join(stale)
    # UNCOVERED_ID_ROUTES_FAIL False (owner ruling) runs the same ratchet as warnings, so the routes stay visible.
    inv.enforce_baseline("uncovered_id_route", uncovered, "id routes with no cross tenant case (add one to "
                         "RESOURCES or list it in NOT_TENANT_SCOPED with a reason):", capsys, HERE,
                         warn_only=not cfg.UNCOVERED_ID_ROUTES_FAIL)


@pytest.mark.parametrize("res", cfg.RESOURCES, ids=lambda r: r["name"])
def test_second_tenant_is_denied(ctx, res):
    params = res["create"](ctx.client, ctx.headers_a)
    leaks = []
    for method, template, body in res["requests"]:
        path = template.format(**params)
        resp = _send(ctx.client, method, path, body, ctx.headers_b)
        if resp.status_code not in DENIED:
            leaks.append(f"{method} {template} as tenant B -> {resp.status_code}, expected 403 or 404")
    assert not leaks, f"cross tenant leak on {res['name']}:\n  " + "\n  ".join(leaks)
    vacuous = []
    for method, template, body in res["requests"]:
        resp = _send(ctx.client, method, template.format(**params), body, ctx.headers_a)
        if resp.status_code in DENIED or resp.status_code >= 500:
            vacuous.append(f"{method} {template} as owner -> {resp.status_code}")
    assert not vacuous, (f"the owner is refused too, so the denial above proves nothing for "
                         f"{res['name']}:\n  " + "\n  ".join(vacuous))


FORGE_CASES = [r for r in cfg.RESOURCES if r.get("forge")]


def test_forge_cases_or_a_stated_reason():
    """No forge case is allowed only with a reason in the config; a forge case and a reason contradict."""
    reason = getattr(cfg, "FORGE_NOT_APPLICABLE", "")
    stated = isinstance(reason, str) and len(reason.strip()) >= 8
    if FORGE_CASES:
        assert not stated, ("FORGE_NOT_APPLICABLE is set but RESOURCES has forge cases; clear the reason or "
                            "drop the cases")
        return
    assert stated, ("no resource defines forge: add one for each create that accepts a body, or, when no create "
                    "accepts a tenant id in its body, say so in FORGE_NOT_APPLICABLE in eg_security_config.py "
                    "(a real reason, read by the reviewer)")


@pytest.mark.parametrize("res", FORGE_CASES, ids=lambda r: r["name"])
def test_forged_tenant_in_body_is_ignored(ctx, res):
    params = res["forge"](ctx.client, ctx.headers_a, ctx.tenant_b)
    method, template = res["read"]
    path = template.format(**params)
    as_b = _send(ctx.client, method, path, None, ctx.headers_b)
    assert as_b.status_code in DENIED, (f"{res['name']}: A sent tenant B's id in the body and B can now read "
                                        f"it ({method} {template} -> {as_b.status_code})")
    as_a = _send(ctx.client, method, path, None, ctx.headers_a)
    assert as_a.status_code not in DENIED, f"{res['name']}: the creator cannot read its own object"


if not FORGE_CASES:
    # Not collected without a case: an empty parameter list would make pytest report a skip, and the no case
    # situation is judged by test_forge_cases_or_a_stated_reason instead (it fails unless the config says why).
    del test_forged_tenant_in_body_is_ignored
