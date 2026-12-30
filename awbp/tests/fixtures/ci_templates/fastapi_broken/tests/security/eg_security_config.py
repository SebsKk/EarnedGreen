"""Fixture repository facts for the Earned Green T2 and T4 templates (see
awbp/templates/security/eg_security_config.py for the documented template)."""
from __future__ import annotations

APP_IMPORT = "app.main:app"
AUTH_DEPENDENCIES = {"get_current_user", "require_role"}
PUBLIC_ROUTES = {
    ("GET", "/health"): "load balancer probe, returns no data",
    ("POST", "/login"): "issues the token, so it cannot require one",
}
IGNORED_PATHS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}
RAW_BODY_ALLOWED: dict = {}
RAW_REQUEST_ON_WRITE_FAILS = True

ID_PARAM_PATTERN = r"(^id$|_id$|^slug$|_slug$)"
NOT_TENANT_SCOPED = {
    ("GET", "/clients/acme/reports/{report_id}"): "fixture report is computed per caller, holds no stored data",
}
UNCOVERED_ID_ROUTES_FAIL = True

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"
_TOKENS = {"tenant-a": "tok-a", "tenant-b": "tok-b"}


def make_client():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app)


def tenant_headers(tenant: str) -> dict:
    return {"Authorization": f"Bearer {_TOKENS[tenant]}"}


def _create(client, headers, extra=None):
    body = {"title": "x", **(extra or {})}
    return {"note_id": client.post("/notes", json=body, headers=headers).json()["id"]}


RESOURCES = [
    {
        "name": "note",
        "create": lambda c, h: _create(c, h),
        "requests": [("GET", "/notes/{note_id}", None), ("PUT", "/notes/{note_id}", {"title": "y"})],
        "forge": lambda c, h, b: _create(c, h, {"organization_id": b}),
        "read": ("GET", "/notes/{note_id}"),
    },
]
