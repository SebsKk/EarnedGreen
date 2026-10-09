"""Repository facts for the Earned Green security tests. EDIT THIS FILE; it is yours.

Written once by `python -B awbp/ci_templates.py --target <repo>` and never overwritten. The
tests next to it (test_route_auth_inventory.py for T2, test_cross_tenant.py for T4) read only
the names below. Public routes are not listed here: each one carries a public_route marker with
its reason next to the route in code (the public_route helper setup writes into the app package),
and the inventory reads the markers from the app. Every exception list needs a reason per entry;
an entry for a route that no longer exists fails the test, so the lists cannot go stale quietly.

Presets seen in Hermes repositories on 2026-10-04 (read only):
  VextrumBackend (app.main:app):  get_current_user (app.auth and the Kairos client app),
      require_role (a factory, matched through the closure it returns), feature_gate (a
      factory that itself depends on get_current_user), require_client_scope.
      Client apps are mounted with app.mount(...); the inventory walks into them.
  ArtificialIntelligence backend (app.main:app):  get_current_user, require_internal
      (depends on get_current_user). /machine/{path:path} checks machine credentials inline,
      so it has no dependency and carries a public_route marker with that reason.

A read only dry run of the inventory on 2026-10-04 (FastAPI 0.141.1 installed locally):
  VextrumBackend: 409 routes, 18 without an auth dependency (login, register, password
      recovery, health, /metrics, /v0/make-error, /v0/demo-shells, Kairos auth routes, the
      kairos-proposals tester), 13 untyped dict bodies (config, home layout, exposure,
      skill library). Each needs a public_route marker or a RAW_BODY_ALLOWED line with a reason,
      or a fix.
  AI backend: 41 routes, 15 without an auth dependency (login, OAuth, MCP and machine routes
      that check tokens inline, health, /metrics), 9 write routes taking the raw Request
      (the evaluations proxy, OAuth, MCP).
"""
from __future__ import annotations

import os

# ---------------------------------------------------------------- T2: route auth inventory

# "package.module:attribute". An app factory function is called with no arguments.
APP_IMPORT = os.environ.get("EG_APP_IMPORT", "app.main:app")

# A route counts as authenticated when any dependency in its tree matches one of these, by
# function name, qualified name, "module.name", or the factory name for a closure.
AUTH_DEPENDENCIES = {"get_current_user", "require_role", "require_internal", "feature_gate",
                     "require_client_scope"}

# Routes reachable without the auth dependency are declared next to the route, never listed here:
#     @app.get("/health", dependencies=[public_route("load balancer probe, returns no data")])
# The old PUBLIC_ROUTES list is deprecated: a repository set up before markers keeps its list (its
# entries still pass, with a warning) until it moves each reason to a marker; with this flag True an
# entry in PUBLIC_ROUTES fails the test.
DEPRECATED_PUBLIC_LIST_FAILS = True

# Framework routes that serve no data.
IGNORED_PATHS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}

# Routes allowed to take an untyped body or the raw Request on a write method.
RAW_BODY_ALLOWED: dict[tuple[str, str], str] = {
    # ("POST", "/api/{path:path}"): "proxy; size and content type checked in read_body",
}

# Set False only by owner ruling: a raw Request on POST, PUT, PATCH or DELETE then passes.
RAW_REQUEST_ON_WRITE_FAILS = True

# ---------------------------------------------------------------- T4: cross tenant tests

# A route needs a cross tenant case when it is authenticated and one of its path parameters
# matches this pattern (ids and slugs that name one tenant's object).
ID_PARAM_PATTERN = r"(^id$|_id$|^slug$|_slug$)"

# Authenticated id routes that are not tenant scoped, with the reason.
NOT_TENANT_SCOPED: dict[tuple[str, str], str] = {
    # ("GET", "/v0/users/{user_id}"): "returns only the caller; user_id must equal the token's",
}

# Owner ruling 2026-10-09: a new id route without a cross tenant case warns (a GitHub warning and a pytest
# warning, with counts) and does not fail; a route with no login check still fails. Set True to make uncovered
# id routes fail once the team is ready.
UNCOVERED_ID_ROUTES_FAIL = False

# Leave empty while RESOURCES has forge cases. With none, say here why no create accepts a tenant
# id in its body (for example "every create takes the tenant from the token; no body field names
# one"); test_forge_cases_or_a_stated_reason fails while it is empty and there is no forge case.
FORGE_NOT_APPLICABLE = ""

# ---------------------------------------------------------------- REPO FIXTURES: edit here
#
# Two tenants (organizations, workspaces, clients: whatever your boundary is), each with a
# token. Either fill the three functions below, or define a pytest fixture named
# eg_tenant_context in your conftest.py returning an object with the attributes
# client, headers_a, headers_b, tenant_a, tenant_b (it wins over these functions, so it
# can use your database fixtures).

TENANT_A = os.environ.get("EG_TENANT_A", "tenant-a")
TENANT_B = os.environ.get("EG_TENANT_B", "tenant-b")


def make_client():
    """Return a client for the app, for example fastapi.testclient.TestClient(app)."""
    raise NotImplementedError("eg_security_config.make_client: return a TestClient for your app")


def tenant_headers(tenant: str) -> dict:
    """Return request headers authenticating a user of `tenant` (TENANT_A or TENANT_B)."""
    raise NotImplementedError("eg_security_config.tenant_headers: return auth headers for a tenant")


# One entry per resource read or written by id. Keys:
#   name      label in test output
#   create    create(client, headers_a) -> dict of path parameters for an object owned by A
#   requests  [(METHOD, path template, json body or None), ...]; B must get 403 or 404 on each,
#             then A must not (proves the case is not vacuous). List DELETE last.
#   forge     optional forge(client, headers_a, tenant_b) -> path params of an object A created
#             while sending tenant B's id in the body; B must still get 403 or 404 reading it
#   read      (METHOD, path template) used by the forge check
RESOURCES: list[dict] = [
    # {
    #     "name": "note",
    #     "create": lambda c, h: {"note_id": c.post("/notes", json={"title": "x"}, headers=h).json()["id"]},
    #     "requests": [("GET", "/notes/{note_id}", None), ("PUT", "/notes/{note_id}", {"title": "y"}),
    #                  ("DELETE", "/notes/{note_id}", None)],
    #     "forge": lambda c, h, b: {"note_id": c.post("/notes", json={"title": "x", "organization_id": b},
    #                                                   headers=h).json()["id"]},
    #     "read": ("GET", "/notes/{note_id}"),
    # },
]
