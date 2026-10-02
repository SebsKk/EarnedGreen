#!/usr/bin/env python3
"""Arm B's Earned Green connection for the outcome measurement: a stdio MCP server that serves a frozen
Earned Green bundle the way the AI Space does, with no sign in.

    python3 -B eg_space_bridge.py --bundle <unpacked bundle folder>

It starts the bundle's own loopback service (<bundle>/awbp/eg_service.py, which refuses a bundle that does not
verify) on a free 127.0.0.1 port, then answers MCP over stdio exactly as the AI Space gateway answers it for a
json-tools service (ArtificialIntelligence backend/app/space/mcp_gateway.py, JsonToolsService and SpaceGateway):
server name hermes-ai-space, tools listed from GET /tools with the eg_ prefix and read-only annotations, a call
forwarded to POST /tools/<name> and returned as text plus structuredContent. No Evaluations tools, no network
beyond loopback, no paid call (the hosted tools are catalogue and BM25 only). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
SUPPORTED_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
PREFIX = "eg_"
MAX_BODY = 1024 * 1024
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # loopback only, never a proxy
SUMMARY = ("Rules, lessons and measured findings for agentic coding work, checked against your task before "
           "you build.")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http(method: str, url: str, body: dict | None = None, timeout: float = 30) -> tuple[int, dict | None]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BODY + 1)
            status = resp.status
    except urllib.error.HTTPError as err:
        raw, status = err.read(MAX_BODY + 1), err.code
    if len(raw) > MAX_BODY:
        return status, None
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


class Bridge:
    def __init__(self, bundle: Path):
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.proc = subprocess.Popen([sys.executable, "-B", str(bundle / "awbp" / "eg_service.py"),
                                      "--port", str(self.port), "--host", "127.0.0.1"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 20
        self.health = None
        while time.monotonic() < deadline and self.proc.poll() is None:
            try:
                status, body = http("GET", self.base + "/health", timeout=2)
                if status == 200 and isinstance(body, dict) and body.get("ok"):
                    self.health = body
                    break
            except OSError:
                pass
            time.sleep(0.1)
        if self.health is None:
            err = self.proc.stderr.read().decode("utf-8", "replace")[-500:] if self.proc.poll() is not None else ""
            raise SystemExit(f"eg_service did not start: {err}")
        self._tools = None

    def tools(self) -> list[dict]:
        if self._tools is None:
            status, listed = http("GET", self.base + "/tools")
            items = listed.get("tools") if isinstance(listed, dict) else listed
            self._tools = [
                {k: item[k] for k in ("name", "title", "description", "inputSchema", "outputSchema") if k in item}
                | {"annotations": {"readOnlyHint": True, "openWorldHint": False}}
                for item in (items if status == 200 and isinstance(items, list) else [])
                if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].startswith(PREFIX)]
        return self._tools

    def call(self, name: str, arguments: dict) -> dict:
        status, answer = http("POST", f"{self.base}/tools/{name}", {"arguments": arguments})
        if not isinstance(answer, dict) or answer.get("isError") or status != 200:
            message = answer.get("error") if isinstance(answer, dict) and isinstance(answer.get("error"), str) \
                else f"Earned Green refused the call (HTTP {status})."
            return {"content": [{"type": "text", "text": message[:2000]}], "isError": True}
        result = answer.get("result")
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        out = {"content": [{"type": "text", "text": text}], "isError": False}
        if isinstance(result, dict):
            out["structuredContent"] = result
        return out

    def handle(self, message):
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request."}}
        if "id" not in message:
            return None
        rid, method, params = message["id"], message["method"], message.get("params") or {}
        ok = lambda result: {"jsonrpc": "2.0", "id": rid, "result": result}
        err = lambda code, text: {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": text}}
        if method == "initialize":
            asked = params.get("protocolVersion") if isinstance(params, dict) else None
            return ok({"protocolVersion": asked if asked in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0],
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": "hermes-ai-space", "title": "Hermes AI Space", "version": "1.0.0"},
                       "instructions": "Hermes AI Space: the internal AI tools of Hermes Intelligence behind one "
                                       f"connection.\n\nEarned Green (tools named {PREFIX}*, read only): {SUMMARY}"})
        if method == "tools/list":
            return ok({"tools": self.tools()})
        if method == "tools/call":
            name = params.get("name") if isinstance(params, dict) else None
            arguments = params.get("arguments") or {}
            if not isinstance(name, str) or not isinstance(arguments, dict):
                return err(-32602, "tools/call needs a tool name and an arguments object.")
            if name not in {t["name"] for t in self.tools()}:
                return err(-32602, f"Unknown tool: {name}")
            return ok(self.call(name, arguments))
        if method in ("resources/list", "prompts/list"):
            return ok({method.split("/")[0]: []})
        if method == "resources/templates/list":
            return ok({"resourceTemplates": []})
        if method == "ping":
            return ok({})
        return err(-32601, f"Method not found: {method}")

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--health", action="store_true", help="print the service health (bundle hash) and exit")
    args = ap.parse_args()
    bridge = Bridge(args.bundle.resolve())
    try:
        if args.health:
            print(json.dumps({"health": bridge.health, "tools": [t["name"] for t in bridge.tools()]}))
            return 0
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error."}}
            else:
                reply = bridge.handle(message)
            if reply is not None:
                sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    finally:
        bridge.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
