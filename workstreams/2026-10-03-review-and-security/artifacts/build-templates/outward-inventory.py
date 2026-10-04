"""Read-only: import a real FastAPI app and print the T2 inventory verdicts. Writes nothing."""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
repo, spec, auth = sys.argv[1], sys.argv[2], set(sys.argv[3].split(","))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "awbp" / "templates" / "security"))
os.chdir(repo)
sys.path.insert(0, repo)
os.environ.setdefault("AUTH_SECRET", "dummy-for-import-only")
import eg_route_inventory as inv  # noqa: E402

from unittest import mock  # noqa: E402
import datetime, zoneinfo  # noqa: E401,E402
zoneinfo.ZoneInfo = lambda key: datetime.timezone.utc
stubbed = []
for _ in range(40):
    try:
        app = inv.load_app(spec)
        break
    except ModuleNotFoundError as exc:
        name = exc.name
        parts = name.split(".")
        for i in range(1, len(parts) + 1):
            sys.modules.setdefault(".".join(parts[:i]), mock.MagicMock())
        stubbed.append(name)
        for k in [k for k in sys.modules if k == "app" or k.startswith("app.")]:
            del sys.modules[k]
print("stubbed (not installed here):", stubbed)
routes = [r for r in inv.iter_routes(app) if not inv.is_framework_route(r)
          and r.path not in {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}]
noauth = [r for r in routes if not inv.matches_auth(r, auth)]
body = [(r, p) for r in routes if r.kind == "api" for p in inv.body_problems(r)]
kinds = {}
for r in routes:
    kinds[r.kind] = kinds.get(r.kind, 0) + 1
print(f"routes {len(routes)} kinds {kinds}; without auth {len(noauth)}; body problems {len(body)}")
for r in noauth[:60]:
    print("  NOAUTH", r.method, r.path, r.endpoint)
for r, p in body[:30]:
    print("  BODY  ", r.method, r.path, p)
