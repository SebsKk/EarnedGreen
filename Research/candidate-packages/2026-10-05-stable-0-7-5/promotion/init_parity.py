"""(0.7.5: adapted from the 0.7.4 package. New: the -ProjectDir and -SharedHooks options, with a monorepo fixture
holding two Python projects and a real git worktree whose hooks folder is shared with the main checkout; the
variants -ProjectDir backend, a worktree by default and with -SharedHooks; what each new option changes in init's
own plan; and init refusing -Global with either new option, and -SharedHooks with -NoHooks, before the planner runs.)

EV-INIT-PARITY: on the payload copy, tools/init.ps1 gives the same plan as awbp/repo_setup.py and the MCP tool
eg_repo_setup, on fixture repositories (adapted from workstreams/2026-10-03-review-and-security/artifacts/p4b/
parity_proof.py; every child process sandboxed through sandbox.env_for).

    python -B promotion/init_parity.py <payload-copy> <work-folder> --out <report.json>

Fixtures (built in <work-folder>, outside the copy): an empty folder; a clone whose CLAUDE.md imports AGENTS.md; a
clone with its own .claude/settings.json and a FastAPI and Alembic pyproject; a clone with a pre-push hook Earned
Green did not write; a clone whose AGENTS.md (CRLF) holds a stale managed block. Variants: the default on each, and
-NoHooks, -NoCI and -InstallHooks on the settings fixture (-InstallHooks there is a refusal, which must be the same
refusal everywhere). For each variant:

  init      powershell -File <copy>/tools/init.ps1 -TargetRepo <fixture> -PlanJson [options]
  planner   python -B <copy>/awbp/repo_setup.py --target <fixture> --earned-green-path <copy> --plan-json [options]
  tool      <copy>/awbp/awbp.py mcp (stdio), tools/call eg_repo_setup with the description repo_setup.py
            --describe-json prints and the same options, every content page fetched

and compares plan_hash, every row (path, group, action, sha256, reason, ...), the notes and the refusal, and joins the
tool's content pages: every file equals init's content and hashes to its sha256. Then init runs for real on a fresh
copy of each default fixture: every planned create and update is written as planned, a conflict is left as it was,
and a second plan has nothing left to write. The hosted service is not run here: building its bundle needs a clean
knowledge check, and the payload copy's knowledge check lists the expected after promotion lines (EV-KNOWLEDGE);
P4b proved the hosted tool plans as the stdio one (artifacts/p4b/parity.json).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sandbox  # noqa: E402

PS = shutil.which("powershell") or shutil.which("pwsh")
OPTIONS = {"NoHooks": ("--no-hooks", "no_hooks"), "NoCI": ("--no-ci", "no_ci"),
           "InstallHooks": ("--install-hooks", "install_hooks"), "SharedHooks": ("--shared-hooks", "shared_hooks")}
ORIGINAL = ("empty", "claude-imports-agents", "different-settings", "foreign-pre-push", "stale-block")


def split_opts(opts: list[str]) -> tuple[list[str], str | None]:
    """Switches, and the value of ProjectDir=<folder> when given."""
    switches = [o for o in opts if not o.startswith("ProjectDir=")]
    project = next((o.split("=", 1)[1] for o in opts if o.startswith("ProjectDir=")), None)
    return switches, project


def git(cwd: Path, *args: str) -> None:
    r = run(["git", *args], cwd, "gf")
    if r.returncode != 0:
        raise SystemExit(f"git {args}: {r.stderr[-300:]}")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clone(base: Path, name: str) -> Path:
    d = base / name
    (d / ".git" / "hooks").mkdir(parents=True)
    (d / ".git" / "config").write_bytes(b"[core]\n")
    return d


def build_fixtures(base: Path) -> dict[str, Path]:
    out = {}
    empty = base / "fx-empty"
    empty.mkdir(parents=True)
    out["empty"] = empty
    imports = clone(base, "fx-imports")
    (imports / "CLAUDE.md").write_bytes(b"# team rules\r\n@AGENTS.md\r\n")
    (imports / "AGENTS.md").write_bytes(b"# agents\n")
    out["claude-imports-agents"] = imports
    settings = clone(base, "fx-settings")
    (settings / ".claude").mkdir()
    (settings / ".claude" / "settings.json").write_bytes(b'{\n  "permissions": {"allow": ["Bash(npm test)"]}\n}\n')
    (settings / "pyproject.toml").write_bytes(b"[project]\nname = 'svc'\ndependencies = ['fastapi', 'alembic']\n")
    out["different-settings"] = settings
    foreign = clone(base, "fx-foreign-pre-push")
    (foreign / ".git" / "hooks" / "pre-push").write_bytes(b"#!/bin/sh\nexit 0\n")
    (foreign / "package.json").write_bytes(b'{"name": "web", "scripts": {"test": "vitest"}}\n')
    out["foreign-pre-push"] = foreign
    stale = clone(base, "fx-stale-block")
    (stale / "AGENTS.md").write_bytes(b"# rules\r\n\r\n<!-- AGENTIC-WORK:BEGIN -->\r\nold text\r\n"
                                      b"<!-- AGENTIC-WORK:END -->\r\n\r\nkeep this line\r\n")
    out["stale-block"] = stale
    mono = clone(base, "fx-monorepo")
    for folder, deps in (("backend", "['fastapi']"), ("worker", "['fastapi', 'celery']")):
        (mono / folder).mkdir()
        (mono / folder / "pyproject.toml").write_bytes(f"[project]\nname = '{folder}'\ndependencies = {deps}\n".encode())
    out["monorepo"] = mono
    main = base / "fx-main"
    main.mkdir()
    git(main, "init", "-q")
    git(main, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "base")
    git(main, "worktree", "add", "-q", "-b", "side", str(base / "fx-worktree"))
    out["worktree"] = base / "fx-worktree"
    return out


VARIANTS = [("empty", []), ("claude-imports-agents", []), ("different-settings", []),
            ("different-settings", ["NoHooks"]), ("different-settings", ["NoCI"]),
            ("different-settings", ["InstallHooks"]), ("foreign-pre-push", []), ("stale-block", []),
            ("monorepo", []), ("monorepo", ["ProjectDir=backend"]), ("worktree", []), ("worktree", ["SharedHooks"])]


def run(args, cwd, key, stdin=None, timeout=300):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(cwd),
                          env=sandbox.env_for(key), timeout=timeout, input=stdin,
                          stdin=None if stdin is not None else subprocess.DEVNULL)


def init_plan(copy: Path, target: Path, opts: list[str], cwd: Path) -> tuple[int, dict | None, str]:
    switches, project = split_opts(opts)
    r = run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "tools" / "init.ps1"),
             "-TargetRepo", str(target), "-PlanJson"] + [f"-{o}" for o in switches]
            + (["-ProjectDir", project] if project else []), cwd, "ip")
    try:
        return r.returncode, json.loads(r.stdout), r.stderr
    except ValueError:
        return r.returncode, None, (r.stdout + r.stderr)[-600:]


def planner_plan(copy: Path, target: Path, opts: list[str], cwd: Path) -> tuple[int, dict | None, str]:
    switches, project = split_opts(opts)
    r = run([sys.executable, "-B", str(copy / "awbp" / "repo_setup.py"), "--target", str(target),
             "--earned-green-path", str(copy), "--plan-json"] + [OPTIONS[o][0] for o in switches]
            + (["--project-dir", project] if project else []), cwd, "pp")
    try:
        return r.returncode, json.loads(r.stdout), r.stderr
    except ValueError:
        return r.returncode, None, (r.stdout + r.stderr)[-600:]


def describe(copy: Path, target: Path, cwd: Path, project: str | None = None) -> dict:
    r = run([sys.executable, "-B", str(copy / "awbp" / "repo_setup.py"), "--target", str(target), "--earned-green-path",
             str(copy), "--describe-json"] + (["--project-dir", project] if project else []), cwd, "pd")
    if r.returncode != 0:
        raise SystemExit(f"describe failed: {r.stderr[-500:]}")
    return json.loads(r.stdout)


def tool_args(description: dict, opts: list[str]) -> dict:
    keys = ("target_path", "earned_green_path", "files", "git", "stack", "tests_dir", "project_dir")
    args = {k: description[k] for k in keys if description.get(k) is not None}
    for o in split_opts(opts)[0]:
        args[OPTIONS[o][1]] = True
    return args


def stdio_call(copy: Path, calls: list[dict], cwd: Path) -> dict:
    init = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "c075", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    msgs = init + [{"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": "eg_repo_setup", "arguments": a}}
                   for i, a in enumerate(calls)]
    r = run([sys.executable, "-B", str(copy / "awbp" / "awbp.py"), "mcp"], cwd, "pm",
            stdin="\n".join(json.dumps(m) for m in msgs) + "\n")
    out = {m.get("id"): m for m in (json.loads(x) for x in r.stdout.splitlines() if x.strip())}
    return {i: out.get(10 + i) for i in range(len(calls))}


def stdio_pages(copy: Path, args: dict, cwd: Path) -> tuple[list[dict], str | None]:
    first = stdio_call(copy, [args], cwd)[0]
    res = (first or {}).get("result") or {}
    if res.get("isError") or "structuredContent" not in res:
        text = " ".join(c.get("text", "") for c in res.get("content", [])) or json.dumps(first)[:400]
        return [], text
    pages = [res["structuredContent"]]
    if pages[0]["pages"] > 1:
        more = stdio_call(copy, [dict(args, page=p) for p in range(2, pages[0]["pages"] + 1)], cwd)
        pages += [more[i]["result"]["structuredContent"] for i in range(len(more))]
    return pages, None


def joined(pages: list[dict]) -> dict[str, bytes]:
    import base64
    parts: dict[str, list] = {}
    for page in pages:
        for part in page["content"]:
            parts.setdefault(part["path"], []).append(part)
    out = {}
    for path, items in parts.items():
        items.sort(key=lambda p: p["part"])
        if items[0]["encoding"] == "base64":
            out[path] = base64.b64decode("".join(p["text"] for p in items))
        else:
            out[path] = "".join(p["text"] for p in items).encode("utf-8")
    return out


def rows(plan: dict) -> list[dict]:
    return [{k: v for k, v in f.items() if k not in ("content", "encoding")} for f in plan["files"]]


def compare_plans(tag: str, a: dict, b: dict, label: str) -> list[str]:
    problems = []
    for key in ("plan_hash", "notes", "refused", "counts"):
        if a.get(key) != b.get(key):
            problems.append(f"{tag}/{label}: {key} differs")
    if rows(a) != rows(b):
        problems.append(f"{tag}/{label}: rows differ")
    ca = {f["path"]: f.get("content") for f in a["files"] if "content" in f}
    cb = {f["path"]: f.get("content") for f in b["files"] if "content" in f}
    if ca != cb:
        problems.append(f"{tag}/{label}: content differs")
    return problems


def compare_tool(tag: str, init: dict, pages: list[dict]) -> list[str]:
    problems = []
    first = pages[0]
    for key in ("plan_hash", "notes", "refused", "counts"):
        if first.get(key) != init.get(key):
            problems.append(f"{tag}/tool: {key} differs")
    if first["files"] != rows(init):
        problems.append(f"{tag}/tool: rows differ")
    content = joined(pages)
    want = {}
    for f in init["files"]:
        if "content" in f:
            want[f["path"]] = (__import__("base64").b64decode(f["content"]) if f.get("encoding") == "base64"
                               else f["content"].encode("utf-8"))
    if content != want:
        problems.append(f"{tag}/tool: joined content differs from init's ({sorted(set(content) ^ set(want))[:3]})")
    for f in first["files"]:
        if f["path"] in content and f.get("sha256") and sha(content[f["path"]]) != f["sha256"]:
            problems.append(f"{tag}/tool: {f['path']} does not hash to its sha256")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("copy")
    ap.add_argument("work")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    copy, base = Path(a.copy).resolve(), Path(a.work).resolve()
    if base.exists():
        raise SystemExit(f"{base} exists; delete it by exact path first")
    base.mkdir(parents=True)
    fixtures = build_fixtures(base)
    report = {"variants": [], "problems": [], "hosted": "not run: its bundle needs a clean knowledge check (see docstring)"}
    for name, opts in VARIANTS:
        tag = name + ("" if not opts else " -" + " -".join(opts))
        target = fixtures[name]
        problems = []
        ie, iplan, ierr = init_plan(copy, target, opts, base)
        pe, pplan, perr = planner_plan(copy, target, opts, base)
        refused = "InstallHooks" in opts
        if iplan is None or pplan is None:
            problems.append(f"{tag}: no plan JSON (init exit {ie}: {ierr[-200:]}; planner exit {pe}: {perr[-200:]})")
        else:
            problems += compare_plans(tag, iplan, pplan, "planner")
            if refused and not iplan.get("refused"):
                problems.append(f"{tag}: -InstallHooks over a different settings file is not refused")
        pages, err = stdio_pages(copy, tool_args(describe(copy, target, base, split_opts(opts)[1]), opts), base)
        if err:
            problems.append(f"{tag}/tool: error {err[:200]}")
        elif iplan is not None:
            problems += compare_tool(tag, iplan, pages)
        row = {"variant": tag, "init_exit": ie, "planner_exit": pe,
               "plan_hash": (iplan or {}).get("plan_hash", "")[:12], "counts": (iplan or {}).get("counts"),
               "refused": bool((iplan or {}).get("refused")), "tool_pages": len(pages)}
        if not opts and name in ORIGINAL and iplan is not None:
            real = base / f"real-{name}"
            shutil.copytree(target, real)
            r = run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "tools" / "init.ps1"),
                     "-TargetRepo", str(real)], base, "ia")
            row["apply_exit"] = r.returncode
            for f in iplan["files"]:
                path = Path(f["path"]) if os.path.isabs(f["path"]) else real / f["path"]
                if f["action"] in ("create", "update"):
                    if not path.is_file() or sha(path.read_bytes()) != f["sha256"]:
                        problems.append(f"{tag}/apply: {f['path']} is not as planned")
                elif f["action"] == "conflict":
                    if sha(path.read_bytes()) != f["existing_sha256"]:
                        problems.append(f"{tag}/apply: the conflict {f['path']} was overwritten")
            _, again, _ = init_plan(copy, real, [], base)
            if again is None or again["counts"]["create"] or again["counts"]["update"]:
                problems.append(f"{tag}/apply: a second plan still has writes ({(again or {}).get('counts')})")
        row["problems"] = problems
        report["variants"].append(row)
        report["problems"] += problems
        print(f"{'SAME' if not problems else 'DIFF'}  {tag}: plan {row['plan_hash']} {row['counts']} refused="
              f"{row['refused']} tool pages {row['tool_pages']} apply {row.get('apply_exit', '-')}")
        for p in problems:
            print("   ", p)
    # What the new options change, read from init's own plans (each must differ from its default variant).
    plans = {}
    for name, opts in (("monorepo", []), ("monorepo", ["ProjectDir=backend"]), ("worktree", []),
                       ("worktree", ["SharedHooks"])):
        _, plan, _ = init_plan(copy, fixtures[name], opts, base)
        plans[name + "".join(" -" + o for o in opts)] = plan or {}

    def pre(plan: dict) -> list[str]:
        return [f["path"] for f in plan.get("files", []) if f.get("group") == "pre-push"]
    effects = {
        "project_dir_default": plans["monorepo"].get("project_dir"),
        "project_dir_backend": plans["monorepo -ProjectDir=backend"].get("project_dir"),
        "worktree_default_pre_push_rows": pre(plans["worktree"]),
        "worktree_default_warns_shared": any("shared with" in n for n in plans["worktree"].get("notes", [])),
        "worktree_shared_hooks_pre_push_rows": pre(plans["worktree -SharedHooks"]),
    }
    if effects["project_dir_backend"] != "backend" or effects["project_dir_default"] == "backend":
        report["problems"].append(f"-ProjectDir backend does not choose backend where the default does not: {effects}")
    if effects["worktree_default_pre_push_rows"] or not effects["worktree_default_warns_shared"] \
            or len(effects["worktree_shared_hooks_pre_push_rows"]) != 1:
        report["problems"].append(f"-SharedHooks does not turn the shared folder warning into one pre-push row: {effects}")
    refusals = {}
    for flags in (["-Global", "-SharedHooks"], ["-Global", "-ProjectDir", "backend"], ["-SharedHooks", "-NoHooks"]):
        r = run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "tools" / "init.ps1"),
                 "-TargetRepo", str(fixtures["monorepo"]), "-PlanJson"] + flags, base, "ir")
        said = " ".join(r.stderr.split())[:300]
        refusals[" ".join(flags)] = {"exit": r.returncode, "said": said}
        if r.returncode == 0 or ("cannot be used with -Global" not in said and "name one" not in said):
            report["problems"].append(f"init {' '.join(flags)} is not refused with a reason: {refusals[' '.join(flags)]}")
    report["new_option_effects"], report["refusals"] = effects, refusals
    print("effects", json.dumps(effects))
    print("refusals", json.dumps(refusals))
    Path(a.out).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0 if not report["problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
