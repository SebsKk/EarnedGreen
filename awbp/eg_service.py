#!/usr/bin/env python3
"""Earned Green's knowledge tools as a loopback JSON service, for a host that serves a bundle.

    python -B <bundle>/awbp/eg_service.py [--port 8765] [--host 127.0.0.1]

A host (the AI platform) builds or fetches a bundle (`knowledge bundle --out DIR`), verifies it (`knowledge bundle
--verify DIR`) and runs this file from inside it. The host's own gateway authenticates the caller and forwards
requests here; this service has no authentication of its own, so it binds to a loopback address only and refuses
any other. It serves the read-only knowledge tools and eg_repo_setup, the setup planner, which answers from a description of
the user's repository that the caller sends and never writes (no repository tools: they read the user's own
repository, so they run from a local clone), with the MCP server's own validation, answers and response cap:

    GET  /health              {"ok": true, "knowledge_release", "content_hash", "tools"}
    GET  /tools               {"content_hash", "tools"}: each tool's name (always eg_*), title, description,
                              inputSchema and outputSchema; the same for a given content_hash, so a host may
                              cache it by that hash
    POST /tools/<name>        body {"arguments": {...}}; answer {"isError": false, "result": {...}}, or
                              {"isError": true, "error": "..."} for an argument the caller can fix

Anything else: 404 (unknown path or tool), 405 (method), 400 (body not a JSON object), 413 (body too large).
Standard library only. It refuses to start unless the folder it runs from is a bundle that verifies.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledge  # noqa: E402
import mcp_server  # noqa: E402

HOSTED_TOOLS = ("eg_status", "eg_list_concerns", "eg_catalogue", "eg_retrieve", "eg_find_guidance", "eg_check_plan",
                "eg_get_card", "eg_get_cards", "eg_list_cards", "eg_search")
HOSTED_TOOLS += ("eg_repo_setup",)     # owner decision D5: the setup plan from a description; it never writes
MAX_BODY = 1024 * 1024
DEFAULT_PORT = 8765


class ServiceError(Exception):
    """The service cannot start: not a bundle, a bundle that does not verify, or a non-loopback address."""


def loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def prepare(root: Path | None = None) -> dict:
    """Verify the bundle this file runs from and switch the server module to hosted mode; return the manifest."""
    root = Path(root) if root is not None else mcp_server.REPO
    if not (root / knowledge.BUNDLE_MANIFEST).exists():
        raise ServiceError(f"{root} is not a bundle (no {knowledge.BUNDLE_MANIFEST}): serve a built bundle, never "
                           "a checkout")
    problems = knowledge.verify_bundle(root)
    if problems:
        raise ServiceError("the bundle does not verify: " + "; ".join(problems[:5]))
    manifest = json.loads((root / knowledge.BUNDLE_MANIFEST).read_text(encoding="utf-8"))
    mcp_server.HOSTED = {"tools": list(HOSTED_TOOLS), "content_hash": manifest["content_hash"]}
    return manifest


def tool_list() -> list[dict]:
    out = []
    for name in HOSTED_TOOLS:
        tool = mcp_server.TOOL_BY_NAME[name]
        out.append({"name": name, "title": tool["title"], "description": tool["description"],
                    "inputSchema": tool["inputSchema"], "outputSchema": mcp_server.OUTPUT_SCHEMAS.get(name)})
    return out


def call(name: str, arguments) -> tuple[int, dict]:
    """(HTTP status, body) for one tool call."""
    if name not in HOSTED_TOOLS:
        return 404, {"error": f"unknown tool {name!r}; GET /tools lists the tools"}
    if not isinstance(arguments, dict):
        return 400, {"error": "`arguments` must be a JSON object"}
    payload, error = mcp_server.call_knowledge_tool(name, arguments)
    if error is not None:
        return 200, {"isError": True, "error": error}
    return 200, {"isError": False, "result": json.loads(mcp_server.fit(name, payload))}


class Handler(BaseHTTPRequestHandler):
    server_version = "earned-green-service"
    manifest: dict = {}

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args) -> None:          # no request lines (they could carry task text) on stderr
        return

    def do_GET(self) -> None:                           # noqa: N802  (http.server's name)
        if self.path == "/health":
            self._send(200, {"ok": True, "knowledge_release": self.manifest.get("knowledge_release"),
                             "content_hash": self.manifest.get("content_hash"), "tools": len(HOSTED_TOOLS)})
        elif self.path == "/tools":
            # Fixed for a bundle: the list comes only from the bundle's own hashed code, so a host may cache it by
            # content_hash. Every name starts eg_, so it cannot collide with another service's tools.
            self._send(200, {"content_hash": self.manifest.get("content_hash"), "tools": tool_list()})
        else:
            self._send(404, {"error": "unknown path; GET /health, GET /tools, POST /tools/<name>"})

    def do_POST(self) -> None:                          # noqa: N802
        if not self.path.startswith("/tools/"):
            self._send(404, {"error": "unknown path; POST /tools/<name>"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self._send(413, {"error": f"the body must be at most {MAX_BODY} bytes"})
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"error": "the body must be a JSON object"})
            return
        if not isinstance(body, dict):
            self._send(400, {"error": "the body must be a JSON object"})
            return
        status, out = call(self.path[len("/tools/"):], body.get("arguments", {}))
        self._send(status, out)

    def _refuse(self) -> None:
        self._send(405, {"error": "use GET /health, GET /tools or POST /tools/<name>"})

    do_PUT = do_DELETE = do_PATCH = _refuse              # noqa: N815


def make_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT, root: Path | None = None) -> ThreadingHTTPServer:
    if not loopback(host):
        raise ServiceError(f"{host} is not a loopback address: this service has no authentication of its own and "
                           "is reached only through the host's gateway")
    manifest = prepare(root)
    handler = type("BoundHandler", (Handler,), {"manifest": manifest})
    return ThreadingHTTPServer((host, port), handler)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="eg_service", description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default="127.0.0.1", help="a loopback address (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args(argv)
    try:
        server = make_server(args.host, args.port)
    except ServiceError as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 2
    print(f"serving Earned Green {server.RequestHandlerClass.manifest.get('knowledge_release')} on "
          f"http://{args.host}:{server.server_address[1]}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
