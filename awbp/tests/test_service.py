#!/usr/bin/env python3
"""eg_service.py: the knowledge tools a host serves from a bundle, over loopback HTTP, run for real.

The service starts only from a bundle that verifies and only on a loopback address; it lists and answers the ten
read-only knowledge tools and eg_repo_setup (the setup plan from a description; it writes nothing) with the MCP
server's own validation and cap; hosted, it defaults to portable cards
and names the harness as a command to run from a local clone, so no host path reaches an answer; every bad
request gets a plain error, never a traceback.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import eg_service  # noqa: E402
import knowledge as K  # noqa: E402

PASS, FAIL = [], []


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def request(base, method, path, body=None, raw=None, headers=None):
    data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def start(bundle: Path, cwd: Path):
    env = {k: v for k, v in os.environ.items() if k not in ("AWBP_MCP_ALL_TOOLS", "AWBP_MCP_ROOTS")}
    proc = subprocess.Popen([sys.executable, "-B", str(bundle / "awbp" / "eg_service.py"), "--port", "0"],
                            cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    line = proc.stdout.readline()
    if "http://" not in line:
        proc.kill()
        return None, line + proc.stderr.read()
    return proc, "http://" + line.strip().split("http://", 1)[1]


def test_service():
    kb = K.Knowledge(K.REPO)
    if K.check_report(kb)["problems"]:
        print("SKIP: this checkout's knowledge check has problems right now, so no bundle can be built from it")
        return
    tmp = Path(tempfile.mkdtemp(prefix="eg-service-test-"))
    proc = None
    try:
        bundle = tmp / "bundle"
        K.build_bundle(kb, bundle)
        proc, base = start(bundle, bundle)                # started inside the bundle: still portable by default
        expect(proc is not None, f"the service starts from a verified bundle ({base if proc is None else 'ok'})")
        if proc is None:
            return
        status, health = request(base, "GET", "/health")
        expect(status == 200 and health["ok"] and health["tools"] == len(eg_service.HOSTED_TOOLS) == 11 and health["content_hash"]
               == json.loads((bundle / K.BUNDLE_MANIFEST).read_text(encoding="utf-8"))["content_hash"],
               f"GET /health names the bundle's release and content hash ({health})")
        status, tools = request(base, "GET", "/tools")
        names = [t["name"] for t in tools.get("tools", [])]
        expect(status == 200 and names == list(eg_service.HOSTED_TOOLS) and all(t["inputSchema"] for t in tools["tools"]),
               f"GET /tools lists exactly the ten knowledge tools and eg_repo_setup with their schemas ({names})")
        expect(all(n.startswith("eg_") for n in names) and tools.get("content_hash") == health["content_hash"],
               "every tool name starts eg_ (no collision with another service) and the list names its content hash")
        first_tools = tools
        status, out = request(base, "POST", "/tools/eg_catalogue", {"arguments": {}})
        res = out.get("result", {})
        expect(status == 200 and out.get("isError") is False and res.get("page") == 1 and res.get("pages", 0) >= 1
               and res["cards"] and res.get("truncated") is False,
               "POST /tools/eg_catalogue answers page 1, whole")
        expect(res.get("scope", {}).get("used") == "portable",
               f"hosted, the default scope is portable even when started inside the bundle ({res.get('scope')})")
        expect(res.get("status", {}).get("check_passes") is True, "the answer carries the recorded check: it passes")
        ids = [c["id"] for p in range(1, res["pages"] + 1)
               for c in request(base, "POST", "/tools/eg_catalogue", {"arguments": {"page": p}})[1]["result"]["cards"]]
        expect(len(ids) == len(set(ids)) == res["total"], "every page together holds every card once")
        status, out = request(base, "POST", "/tools/eg_status", {"arguments": {}})
        text = json.dumps(out)
        expect(out.get("result", {}).get("cli") == "python -B <earned-green>/awbp/awbp.py",
               "hosted eg_status names the harness as a command to run from a local clone")
        expect(str(Path.home()) not in text and str(bundle) not in text and str(K.REPO) not in text,
               "no host path reaches the eg_status answer")
        status, out = request(base, "POST", "/tools/eg_get_cards", {"arguments": {"ids": [ids[0]]}})
        expect(status == 200 and out["result"]["cards"][0]["id"] == ids[0], "eg_get_cards opens a card")
        status, out = request(base, "POST", "/tools/eg_get_card", {"arguments": {"id": "rule-no-such-card"}})
        expect(status == 200 and out.get("isError") is True and "no card" in out.get("error", ""),
               "an unknown card is a caller error, isError true")
        status, out = request(base, "POST", "/tools/eg_catalogue", {"arguments": {"page": 999}})
        expect(out.get("isError") is True and "page must be from 1 to" in out.get("error", ""), "a page past the end is a caller error")
        status, out = request(base, "POST", "/tools/eg_catalogue", {"arguments": {"page": "one"}})
        expect(out.get("isError") is True, "an argument of the wrong type is refused by the schema validator")
        status, out = request(base, "POST", "/tools/eg_repo_setup", {"arguments": {
            "target_path": "/home/someone/app", "files": [{"path": "CLAUDE.md", "content": "# c\n@AGENTS.md\n"}],
            "git": {"state": "clone", "hooks_dir": ".git/hooks"}}})
        res = out.get("result", {})
        actions = {f["path"]: f["action"] for f in res.get("files", [])}
        expect(status == 200 and out.get("isError") is False and actions.get("AGENTS.md") == "create"
               and "CLAUDE.md" not in actions and actions.get(".claude/settings.json") == "create"
               and res.get("pages", 0) >= 1 and res.get("truncated") is False,
               f"POST /tools/eg_repo_setup answers a plan from the description ({str(out)[:200]})")
        expect(K.verify_bundle(bundle) == [], "planning wrote nothing into the bundle (it still verifies)")
        status, out = request(base, "POST", "/tools/eg_oracle_plan", {"arguments": {"repo": "."}})
        expect(status == 404, "a repository tool is not served (404)")
        status, out = request(base, "POST", "/tools/eg_catalogue", raw=b"not json", headers={"Content-Type": "application/json"})
        expect(status == 400, "a body that is not JSON is refused (400)")
        status, out = request(base, "POST", "/tools/eg_catalogue", raw=b"[1]")
        expect(status == 400, "a body that is not a JSON object is refused (400)")
        status, out = request(base, "POST", "/tools/eg_catalogue", {"arguments": [1]})
        expect(status == 400, "arguments that are not an object are refused (400)")
        status, out = request(base, "POST", "/tools/eg_catalogue", raw=b"{}",
                              headers={"Content-Length": str(eg_service.MAX_BODY + 1)})
        expect(status == 413, f"a body over the limit is refused (413), got {status}")
        status, out = request(base, "PUT", "/tools/eg_catalogue", {"arguments": {}})
        expect(status == 405, "another method is refused (405)")
        status, out = request(base, "GET", "/etc/passwd")
        expect(status == 404, "an unknown path is 404")
        proc.terminate()
        proc.wait(timeout=30)
        proc, base = start(bundle, tmp)                   # a second start, from another folder
        expect(proc is not None and request(base, "GET", "/tools") == (200, first_tools),
               "GET /tools is identical across starts of the same bundle (a host may cache it by content_hash)")
        if proc is not None:
            proc.terminate()
            proc.wait(timeout=30)
        proc = None
        # refusals at start
        try:
            eg_service.make_server("0.0.0.0", 0, bundle)
            refused = False
        except eg_service.ServiceError as exc:
            refused = "not a loopback address" in str(exc)
        expect(refused, "a non-loopback address is refused")
        for bad in ("10.0.0.5", "example.com"):
            expect(not eg_service.loopback(bad), f"{bad} is not loopback")
        expect(all(eg_service.loopback(h) for h in ("127.0.0.1", "::1", "localhost")), "loopback names are accepted")
        r = subprocess.run([sys.executable, "-B", str(K.REPO / "awbp" / "eg_service.py"), "--port", "0"],
                           capture_output=True, text=True, timeout=120)
        expect(r.returncode == 2 and "is not a bundle" in r.stderr, "run from a checkout, it refuses to serve")
        (bundle / "Knowledge/data/concerns.json").write_text("{}", encoding="utf-8")
        r = subprocess.run([sys.executable, "-B", str(bundle / "awbp" / "eg_service.py"), "--port", "0"],
                           capture_output=True, text=True, timeout=120)
        expect(r.returncode == 2 and "does not verify" in r.stderr, "a tampered bundle is refused at start")
    finally:
        if proc is not None:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_service()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
