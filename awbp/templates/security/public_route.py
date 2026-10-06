"""Public route marker for FastAPI: a route that answers without the auth dependency says so next to itself.

Written by Earned Green's setup (awbp/repo_setup.py, from awbp/templates/security/public_route.py) into the app
package; it is this repository's file from then on. Use it on the route:

    from app.public_route import public_route      # the import path of this file in your package

    @router.get("/health", dependencies=[public_route("load balancer probe; returns only status")])
    async def health(): ...

public_route(reason) returns a FastAPI dependency that does nothing when a request comes in. It only carries the
reason, which the route auth inventory (tests/security/test_route_auth_inventory.py, eg_route_inventory.py) reads
from the app: every route must have an auth dependency or this marker with a reason, and a marker on a route that
already has an auth dependency is reported as redundant. There is no separate list of public routes to keep in
step, so the reason travels with the route.

Keep MARKER_ATTRIBUTE equal to eg_route_inventory.PUBLIC_MARKER_ATTRIBUTE; that attribute is the whole contract.
"""
from fastapi import Depends

# The attribute the inventory looks for (eg_route_inventory.py, PUBLIC_MARKER_ATTRIBUTE).
MARKER_ATTRIBUTE = "__public_route__"


def public_route(reason: str):
    """Depends(...) marking the route public, with the reason it is safe to answer without a signed in caller."""
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("public_route needs the reason the route is safe without authentication")

    async def public_route_marker() -> None:
        return None

    setattr(public_route_marker, MARKER_ATTRIBUTE, reason.strip())
    return Depends(public_route_marker)
