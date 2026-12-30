#!/usr/bin/env python3
"""P4b proof: tools/init.ps1 (Stable draft) and the MCP tool eg_repo_setup give the same plan.

    python -B parity_proof.py <copy> <init.ps1 the cards quote, for the bundle build> [--out report.json]

<copy> is a scratch copy of the checkout with the Stable drafts laid over it (make_copy.py), so its
tools/init.ps1 is the new draft and its Claude/ tree holds the hooks drafts. Three fixture repositories are built
beside it: an empty folder, a clone whose CLAUDE.md imports AGENTS.md, and a clone with a different
.claude/settings.json. For each:

  init      powershell -File <copy>/tools/init.ps1 -TargetRepo <fixture> -PlanJson
  stdio     <copy>/awbp/awbp.py mcp, tools/call eg_repo_setup with the description repo_setup.py --describe-json
            prints (what a local agent sends), every content page fetched
  hosted    a bundle built from the copy, served by its eg_service.py on a free loopback port, POST
            /tools/eg_repo_setup with the same description; the service is stopped and checked gone by PID

and compares plan_hash, every row (path, action, sha256, reason) and the notes; joins each tool's content pages
and checks every file hashes to its sha256 and equals init's content. Then init runs for real on a fresh fixture
and every written file must hash to the plan. The bundle is built with an init.ps1 the knowledge cards still quote
(the live tools/init.ps1) at tools/init.ps1 for the moment of the build only, because two cards quote functions
the new init no longer has and the knowledge check would refuse the build; init.ps1 is not part of a bundle.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
PS = shutil.which("powershell") or shutil.which("pwsh")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_fixtures(base: Path) -> dict[str, Path]:
    out = {}
    empty = base / "fx-empty"
    empty.mkdir(parents=True)
    out["empty"] = empty
    imports = base / "fx-imports"
    (imports / ".git" / "hooks").mkdir(parents=True)
    (imports / ".git" / "config").write_bytes(b"[core]\n")
    (imports / "CLAUDE.md").write_bytes(b"# team rules\r\n@AGENTS.md\r\n")
    (imports / "AGENTS.md").write_bytes(b"# agents\n")
    out["claude-imports-agents"] = imports
    settings = base / "fx-settings"
    (settings / ".git" / "hooks").mkdir(parents=True)
    (settings / ".git" / "config").write_bytes(b"[core]\n")
    (settings / ".claude").mkdir()
    (settings / ".claude" / "settings.json").write_bytes(b'{\n  "permissions": {"allow": ["Bash(npm test)"]}\n}\n')
    (settings / "pyproject.toml").write_bytes(b"[project]\nname = 'svc'\ndependencies = ['fastapi', 'alembic']\n")
    out["different-settings"] = settings
    return out


def run(args, cwd=None, env=None, timeout=300):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd,
                          env=env, timeout=timeout)


def init_plan(copy: Path, target: Path, home: Path) -> dict:
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    r = run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "tools" / "init.ps1"),
             "-TargetRepo", str(target), "-PlanJson"], cwd=str(home), env=env)
    if r.returncode != 0:
        raise SystemExit(f"init -PlanJson failed: {r.stderr[-500:]}")
    return json.loads(r.stdout)


def describe(copy: Path, target: Path) -> dict:
    r = run([sys.executable, "-B", str(copy / "awbp" / "repo_setup.py"), "--target", str(target), "--earned-green-path",
             str(copy), "--describe-json"])
    if r.returncode != 0:
        raise SystemExit(f"describe failed: {r.stderr[-500:]}")
    return json.loads(r.stdout)


def tool_args(description: dict) -> dict:
    keys = ("target_path", "earned_green_path", "files", "git", "stack", "tests_dir")
    return {k: description[k] for k in keys if description.get(k) is not None}


def stdio_pages(copy: Path, args: dict, cwd: Path) -> list[dict]:
    """Every page of eg_repo_setup from the stdio server, in one session."""
    def session(messages):
        lines = "\n".join(json.dumps(m) for m in messages) + "\n"
        r = subprocess.run([sys.executable, "-B", str(copy / "awbp" / "awbp.py"), "mcp"], input=lines,
                           capture_output=True, text=True, encoding="utf-8", cwd=str(cwd), timeout=300)
        return {m.get("id"): m for m in (json.loads(x) for x in r.stdout.splitlines() if x.strip())}
    init = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "p4b", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    first = session(init + [{"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                             "params": {"name": "eg_repo_setup", "arguments": args}}])[2]["result"]["structuredContent"]
    pages = [first]
    if first["pages"] > 1:
        more = session(init + [{"jsonrpc": "2.0", "id": 10 + p, "method": "tools/call",
                                "params": {"name": "eg_repo_setup", "arguments": dict(args, page=p)}}
                               for p in range(2, first["pages"] + 1)])
        pages += [more[10 + p]["result"]["structuredContent"] for p in range(2, first["pages"] + 1)]
    return pages


def joined(pages: list[dict]) -> dict[str, bytes]:
    parts: dict[str, list] = {}
    for page in pages:
        for part in page["content"]:
            parts.setdefault(part["path"], []).append(part)
    out = {}
    for path, items in parts.items():
        items.sort(key=lambda p: p["part"])
        out[path] = "".join(p["text"] for p in items).encode("utf-8")
    return out


def rows(plan: dict) -> list[dict]:
    return [{k: v for k, v in f.items() if k not in ("content", "encoding")} for f in plan["files"]]


def compare(name: str, init: dict, label: str, pages: list[dict]) -> list[str]:
    problems = []
    first = pages[0]
    if first["plan_hash"] != init["plan_hash"]:
        problems.append(f"{name}/{label}: plan_hash {first['plan_hash'][:12]} vs init {init['plan_hash'][:12]}")
    if first["files"] != rows(init):
        problems.append(f"{name}/{label}: rows differ")
    if first["notes"] != init["notes"]:
        problems.append(f"{name}/{label}: notes differ")
    content = joined(pages)
    want = {f["path"]: f["content"].encode("utf-8") for f in init["files"] if "content" in f}
    if content != want:
        problems.append(f"{name}/{label}: joined content differs from init's ({sorted(set(content) ^ set(want))[:3]})")
    for f in first["files"]:
        if f["path"] in content and sha(content[f["path"]]) != f["sha256"]:
            problems.append(f"{name}/{label}: {f['path']} does not hash to its sha256")
    return problems


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        r = run(["tasklist", "/FI", f"PID eq {pid}", "/NH"])
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("copy")
    ap.add_argument("old_init")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    copy = Path(a.copy).resolve()
    base = copy.parent / "parity"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir()
    home = base / "home"
    home.mkdir()
    fixtures = build_fixtures(base)
    report = {"fixtures": {}, "problems": []}

    # the bundle, built with the old init in place for the build only
    new_init = (copy / "tools" / "init.ps1").read_bytes()
    shutil.copyfile(a.old_init, copy / "tools" / "init.ps1")
    bundle = base / "bundle"
    r = run([sys.executable, "-B", str(copy / "awbp" / "awbp.py"), "knowledge", "bundle", "--out", str(bundle)],
            cwd=str(copy))
    (copy / "tools" / "init.ps1").write_bytes(new_init)
    if r.returncode != 0:
        raise SystemExit(f"bundle build failed: {r.stdout[-400:]} {r.stderr[-400:]}")
    proc = subprocess.Popen([sys.executable, "-B", str(bundle / "awbp" / "eg_service.py"), "--port", "0"],
                            cwd=str(base), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline()
    url = "http://" + line.strip().split("http://", 1)[1]
    report["service"] = {"pid": proc.pid, "url": url}
    try:
        for name, target in fixtures.items():
            init = init_plan(copy, target, home)
            description = describe(copy, target)
            args = tool_args(description)
            stdio = stdio_pages(copy, args, base)
            hosted = []
            for page in range(1, 50):
                req = urllib.request.Request(url + "/tools/eg_repo_setup", method="POST",
                                             data=json.dumps({"arguments": dict(args, page=page)}).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    hosted.append(json.loads(resp.read().decode("utf-8"))["result"])
                if page >= hosted[0]["pages"]:
                    break
            problems = compare(name, init, "stdio", stdio) + compare(name, init, "hosted", hosted)
            # init for real on a fresh copy of the fixture: every written file hashes to the plan
            real = base / f"real-{name}"
            shutil.copytree(target, real)
            r = run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "tools" / "init.ps1"),
                     "-TargetRepo", str(real)], cwd=str(home), env=dict(os.environ, HOME=str(home), USERPROFILE=str(home)))
            real_plan = init_plan(copy, real, home)
            planned_writes = [f for f in init["files"] if f["action"] in ("create", "update")]
            for f in planned_writes:
                path = Path(f["path"]) if os.path.isabs(f["path"]) else real / f["path"]
                if not path.is_file() or sha(path.read_bytes()) != f["sha256"]:
                    problems.append(f"{name}/apply: {f['path']} is not as planned")
            if real_plan["counts"]["create"] or real_plan["counts"]["update"]:
                problems.append(f"{name}/apply: a second plan still has writes ({real_plan['counts']})")
            for f in init["files"]:
                if f["action"] == "conflict":
                    path = real / f["path"]
                    if sha(path.read_bytes()) != f["existing_sha256"]:
                        problems.append(f"{name}/apply: the conflict {f['path']} was overwritten")
            report["fixtures"][name] = {
                "plan_hash": init["plan_hash"], "counts": init["counts"],
                "rows": [(f["path"], f["action"]) for f in init["files"]],
                "stdio_pages": len(stdio), "hosted_pages": len(hosted), "init_exit": r.returncode,
                "problems": problems}
            report["problems"] += problems
            print(f"{'SAME' if not problems else 'DIFF'}  {name}: plan {init['plan_hash'][:12]} {init['counts']}, "
                  f"stdio {len(stdio)} page(s), hosted {len(hosted)} page(s), init applied exit {r.returncode}")
            for p in problems:
                print("   ", p)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=30)
        time.sleep(1)
        report["service"]["gone_by_pid"] = not pid_alive(proc.pid)
        print(f"service pid {proc.pid} stopped; gone by PID check: {report['service']['gone_by_pid']}")
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")
    return 0 if not report["problems"] and report["service"]["gone_by_pid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
