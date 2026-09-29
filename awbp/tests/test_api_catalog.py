#!/usr/bin/env python3
"""The mounted-endpoint catalog, extracted from any FastAPI repo.

Generalised out of a campaign artifact on the owner's correction. Two regressions
are pinned here because both shipped, minutes apart, in the first generic draft:

  - a lazy `[\\w.]+?` with nothing anchoring its end matched a single character,
    and a 152-endpoint service catalogued as 1 — a regex that believed it had
    succeeded;
  - `from app.routes.vextrum import router as vextrum_router` resolved the alias
    to the literal word "router", and a service mounting six hundred endpoints
    catalogued as 6.

Every layout below is one of the real mount shapes in this estate.

The large-service case runs on fixtures/api_catalog_mount_shapes.json: the mount shapes of
the VextrumBackend service, derived once (2026-09-28) and anonymised (every name, folder,
prefix and path segment is a token), with the endpoint counts the live extraction gave for
them. It used to read the live sibling checkout and pin its count (152; the service has
since grown to 372), so it failed where the service moved on and passed, testing nothing,
where the checkout was absent.

The live check is opt-in: set EG_API_CATALOG_LIVE_REPO to a FastAPI checkout (or to 1 for
the sibling VextrumBackend checkout), and optionally EG_API_CATALOG_LIVE_COUNT to the exact
endpoint count expected. A requested checkout that is absent prints a SKIP line: never a pass.

    python -B awbp/tests/test_api_catalog.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import api_catalog          # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "api_catalog_mount_shapes.json"
LIVE_ENV = "EG_API_CATALOG_LIVE_REPO"
LIVE_COUNT_ENV = "EG_API_CATALOG_LIVE_COUNT"

PASS, FAIL, SKIPS = [], [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def build(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def paths_of(catalog: dict) -> set[tuple[str, str]]:
    return {(row["method"], row["path"]) for row in catalog["endpoints"]}


def test_module_alias_shape(tmp: Path) -> None:
    """`import app.routes.auth as auth_routes` — the VextrumBackend shape."""
    repo = build(tmp / "alias", {
        "app/main.py": (
            "import app.routes.auth as auth_routes\n"
            "from fastapi import FastAPI\napp = FastAPI()\n"
            'app.include_router(auth_routes.router, prefix="/v0/auth", tags=["Auth"])\n'),
        "app/routes/auth.py": (
            "from fastapi import APIRouter\nrouter = APIRouter()\n"
            '@router.post("/login")\ndef login(): ...\n'
            '@router.get("/me")\ndef me(): ...\n'),
    })
    catalog = api_catalog.extract(repo)
    check("module-alias mounts resolve", catalog["count"] == 2, str(catalog["count"]))
    check("prefix is applied", ("POST", "/v0/auth/login") in paths_of(catalog),
          str(sorted(paths_of(catalog))))


def test_router_object_alias_shape(tmp: Path) -> None:
    """`from .routes.vextrum import router as vextrum_router` — the portal shape.

    The imported NAME is `router`; the module lives in the `from` clause. The
    first draft resolved this to the word "router" and found six endpoints in a
    service that mounts six hundred.
    """
    repo = build(tmp / "object", {
        "app/main.py": (
            "from app.routes.vextrum import router as vextrum_router\n"
            "from fastapi import FastAPI\napp = FastAPI()\n"
            "app.include_router(vextrum_router)\n"),
        "app/routes/vextrum.py": (
            "from fastapi import APIRouter\n"
            'router = APIRouter(\n    prefix="/vextrum",\n    tags=["vextrum"],\n)\n'
            '@router.get("/ideas")\ndef ideas(): ...\n'
            '@router.delete("/ideas/{idea_id}")\ndef drop(idea_id): ...\n'),
    })
    catalog = api_catalog.extract(repo)
    check("router-object aliases resolve through the from-clause",
          catalog["count"] == 2, str(catalog["count"]))
    check("the router's OWN prefix is applied",
          ("GET", "/vextrum/ideas") in paths_of(catalog), str(sorted(paths_of(catalog))))


def test_mount_call_is_parsed_whole(tmp: Path) -> None:
    """The lazy-regex regression: extra kwargs must not truncate the target."""
    repo = build(tmp / "kwargs", {
        "main.py": (
            "import routes.items as items_routes\n"
            "from fastapi import FastAPI\napp = FastAPI()\n"
            "app.include_router(\n    items_routes.router,\n"
            '    prefix="/api/items",\n    tags=["items"],\n'
            "    dependencies=[],\n)\n"),
        "routes/items.py": (
            "from fastapi import APIRouter\nrouter = APIRouter()\n"
            '@router.get("")\ndef all_items(): ...\n'),
    })
    catalog = api_catalog.extract(repo)
    check("a multi-line mount with kwargs still resolves",
          catalog["count"] == 1 and ("GET", "/api/items") in paths_of(catalog),
          str(sorted(paths_of(catalog))))


def test_single_file_app(tmp: Path) -> None:
    repo = build(tmp / "single", {
        "server.py": (
            "from fastapi import FastAPI\napp = FastAPI()\n"
            '@app.get("/health")\ndef health(): ...\n'
            '@app.post("/items")\ndef create(): ...\n'),
    })
    catalog = api_catalog.extract(repo)
    check("a single-file app with no include_router is catalogued",
          paths_of(catalog) == {("GET", "/health"), ("POST", "/items")},
          str(sorted(paths_of(catalog))))


def _render_kwarg(kwarg: str) -> str:
    name, value = kwarg.split("=", 1)
    if name == "prefix":
        return f'prefix="{value}"'
    return f"{name}=[Depends(d)]" if value == "call" else f"{name}=[]"


def files_from_shapes(shapes: dict) -> dict[str, str]:
    """Source files that reproduce the fixture's mount shapes: each mount call in its
    recorded form (one line or several, keyword order, a call inside a keyword), each
    module's own prefix and its route decorators."""
    files = {}
    for rel, mounts in shapes["mount_files"].items():
        lines = ["from fastapi import Depends, FastAPI", "app = FastAPI()"]
        for mount in mounts:
            args = [mount["target"]] + [_render_kwarg(k) for k in mount["kwargs"]]
            if mount["multiline"]:
                lines.append("app.include_router(\n" + "".join(f"    {a},\n" for a in args) + ")")
            else:
                lines.append(f"app.include_router({', '.join(args)})")
        files[rel] = "\n".join(lines) + "\n"
    for rel, module in shapes["modules"].items():
        own = module["own_prefix"]
        lines = ["from fastapi import APIRouter",
                 f'router = APIRouter(prefix="{own}")' if own else "router = APIRouter()"]
        for i, route in enumerate(module["routes"]):
            method, path = route.split(" ", 1)
            lines.append(f'@router.{method.lower()}("{path}")\ndef handler_{i}(): ...')
        files[rel] = "\n".join(lines) + "\n"
    return files


def test_backend_mount_shapes(tmp: Path) -> None:
    """The real service's mount shapes, anonymised, with the counts the live run gave."""
    shapes = json.loads(FIXTURE.read_text(encoding="utf-8"))
    expected = shapes["expected"]
    catalog = api_catalog.extract(build(tmp / "backend-shapes", files_from_shapes(shapes)))
    by_prefix = Counter(row["mounted_prefix"] for row in catalog["endpoints"])
    check(f"mount-shape fixture: catalogues exactly {expected['count']} endpoints",
          catalog["count"] == expected["count"], str(catalog["count"]))
    check("mount-shape fixture: every mount file is read", catalog["mount_files"] == expected["mount_files"],
          str(catalog["mount_files"]))
    check("mount-shape fixture: endpoints per mounted prefix match the live run",
          dict(sorted(by_prefix.items())) == expected["by_prefix"], str(dict(sorted(by_prefix.items()))))
    shared = expected["shared_prefix"]
    modules = {row["module"] for row in catalog["endpoints"] if row["mounted_prefix"] == shared["prefix"]}
    check("mount-shape fixture: several modules mounted at one prefix are all catalogued",
          len(modules) == shared["modules"], str(sorted(modules)))


def test_live_repository() -> None:
    """Opt-in: the extractor on a live checkout. Absent when requested is a SKIP."""
    wanted = os.environ.get(LIVE_ENV, "").strip()
    if not wanted:
        print(f"  info  live check not requested (set {LIVE_ENV} to a FastAPI checkout, or 1 for the sibling "
              "VextrumBackend checkout)")
        return
    repo = Path(__file__).resolve().parents[3] / "VextrumBackend" if wanted == "1" else Path(wanted)
    if not repo.is_dir():
        SKIPS.append(f"the live check did not run: {LIVE_ENV} names {repo}, which is not a folder here")
        return
    catalog = api_catalog.extract(repo)
    mounts = sum(path.read_text(encoding="utf-8-sig", errors="replace").count(".include_router(")
                 for path in repo.rglob("*.py")
                 if path.stem in ("main", "app")
                 and not any(part in api_catalog.EXCLUDED for part in path.relative_to(repo).parts))
    # Both historic regressions collapsed a whole mount table to a handful of rows
    # (152 endpoints catalogued as 1; six hundred as 6).
    check(f"live {repo.name}: at least one endpoint per include_router mount ({catalog['count']} endpoints, "
          f"{mounts} mounts)", mounts > 0 and catalog["count"] >= mounts)
    want = os.environ.get(LIVE_COUNT_ENV, "").strip()
    if want:
        check(f"live {repo.name}: exactly {want} endpoints ({LIVE_COUNT_ENV})", str(catalog["count"]) == want,
              str(catalog["count"]))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        test_module_alias_shape(tmp)
        test_router_object_alias_shape(tmp)
        test_mount_call_is_parsed_whole(tmp)
        test_single_file_app(tmp)
        test_backend_mount_shapes(tmp)
    test_live_repository()

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for reason in SKIPS:
        print(f"SKIP: {reason}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
