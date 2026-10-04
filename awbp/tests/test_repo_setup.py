#!/usr/bin/env python3
"""awbp/repo_setup.py, the one setup planner (owner decision D5), and eg_repo_setup, its read-only MCP tool.

    python -B awbp/tests/test_repo_setup.py

The planner is a pure function of a description of the target and the Earned Green sources: these checks build
descriptions by hand and from real folders (describe), plan them, apply plans to temporary folders, and call the
MCP tool in process and through the stdio server. Each run of the CLI and the tool on the same target must give
the same plan (plan_hash, rows, content). Every target is a temporary folder; the checkout is never written.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
REPO = AWBP.parent
sys.path.insert(0, str(AWBP))
import ci_templates  # noqa: E402
import repo_setup as R  # noqa: E402

PASS, FAIL = [], []
EG = "C:/work/EarnedGreen"


def check(cond, label, detail=""):
    (PASS if cond else FAIL).append(label + (f" - {detail}" if detail and not cond else ""))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rows(result) -> dict:
    return {r["path"]: r for r in result["files"]}


def desc(files=None, git=None, target="C:/work/app", eg=EG, **extra):
    d = {"target_path": target, "earned_green_path": eg, "files": files or [], "git": git or {"state": "none"}}
    d.update(extra)
    return d


def content_of(row) -> str:
    return row["_content"].decode("utf-8")


# ── the pointer block ───────────────────────────────────────────────────────────
def test_pointer_block():
    r = rows(R.plan(desc()))
    agents = content_of(r["AGENTS.md"])
    check(r["AGENTS.md"]["action"] == "create" and agents.startswith(R.BEGIN) and agents.endswith(R.END + "\r\n"),
          "a missing AGENTS.md gets the block alone, CRLF (as init wrote a new file)")
    check("C:/work/EarnedGreen/Runtime/stable/manifest.json" not in agents and
          "../EarnedGreen/Runtime/stable/manifest.json" in agents, "a sibling target names Earned Green as ../<name>/")
    far = content_of(rows(R.plan(desc(target="D:/elsewhere/deep/app")))["AGENTS.md"])
    check("C:/work/EarnedGreen/Runtime/stable/manifest.json" in far and "\\" not in far,
          "a target that is not a sibling names Earned Green by its absolute path, forward slashes")
    own = rows(R.plan(desc(target="c:\\WORK\\earnedgreen\\")))
    check("Runtime/stable/manifest.json, then Core/runtime.md" in content_of(own["AGENTS.md"])
          and "../" not in content_of(own["AGENTS.md"]),
          "inside Earned Green itself the block is repository relative (folders compared ignoring case)")
    none = R.plan(desc(eg=None))
    check("../EarnedGreen/Runtime" in content_of(rows(none)["AGENTS.md"]) and any("No Earned Green clone" in n for n in none["notes"]),
          "with no clone named, the usual sibling layout is assumed and said")

    lf = {"path": "AGENTS.md", "content": "# rules\nkeep LF\n"}
    crlf = {"path": "CLAUDE.md", "content": "# claude\r\nkeep CRLF\r\n"}
    r = rows(R.plan(desc([lf, crlf])))
    a, c = r["AGENTS.md"], r["CLAUDE.md"]
    check(a["action"] == "update" and "\r" not in content_of(a) and content_of(a).startswith("# rules\nkeep LF\n\n" + R.BEGIN),
          "an LF file stays LF, its text kept, the block appended after a blank line")
    check("\n" not in content_of(c).replace("\r\n", "") and content_of(c).startswith("# claude\r\nkeep CRLF\r\n\r\n"),
          "a CRLF file stays CRLF")
    again = rows(R.plan(desc([{"path": "AGENTS.md", "content": content_of(a)}])))
    check(again["AGENTS.md"]["action"] == "same", "planning the result again is `same` (idempotent)")
    stale = "top\n\n" + R.BEGIN + "\nold\n" + R.END + "\n\nbottom\n"
    fresh = content_of(rows(R.plan(desc([{"path": "AGENTS.md", "content": stale}])))["AGENTS.md"])
    check(fresh.startswith("top\n\n" + R.BEGIN) and fresh.endswith(R.END + "\n\nbottom\n") and "\nold\n" not in fresh
          and fresh.count(R.BEGIN) == 1, "a stale block is replaced in place, text around it kept")
    zero = rows(R.plan(desc([{"path": "AGENTS.md", "content": ""}])))["AGENTS.md"]
    check(zero["action"] == "update" and content_of(zero).startswith(R.BEGIN), "a 0-byte file gets the block alone")
    bom = rows(R.plan(desc([{"path": "AGENTS.md", "content": "\ufeff# x\r\n"}])))["AGENTS.md"]
    check(not content_of(bom).startswith("\ufeff") and content_of(bom).startswith("# x\r\n"),
          "a byte order mark is dropped, as init's text read and write did")
    for body, left in (("# c\r\n@AGENTS.md\r\n", True), ("# c\n  @agents.md  \n", True),
                       ("Read @AGENTS.md first.\n", False), ("@AGENTS.md.bak\n", False)):
        res = R.plan(desc([{"path": "CLAUDE.md", "content": body}]))
        check(("CLAUDE.md" not in rows(res)) == left,
              f"CLAUDE.md {body!r}: {'left alone (imports AGENTS.md)' if left else 'gets its own block'}")
    hashed = rows(R.plan(desc([{"path": "AGENTS.md", "sha256": "0" * 64}])))["AGENTS.md"]
    check(hashed["action"] == "conflict" and "send its content" in hashed["reason"] and "_content" not in hashed,
          "AGENTS.md described by its hash only is a conflict asking for its content, never written")


# ── hooks, settings and the pre-push hook ───────────────────────────────────────
def test_hooks():
    sources = R.hook_sources([REPO])
    res = R.plan(desc(git={"state": "clone", "hooks_dir": ".git/hooks"}))
    r = rows(res)
    template = (REPO / R.SETTINGS_TEMPLATE).read_bytes()
    check(r[".claude/settings.json"]["action"] == "create" and r[".claude/settings.json"]["_content"]
          == R.settings_content(template) and b"Installed by Earned Green" in r[".claude/settings.json"]["_content"],
          "settings: the template with its _status replaced by the installed note")
    check(all(r[f"Claude/hooks/{n}"]["_content"] == p.read_bytes() for n, p in sources.items()),
          "every Claude/hooks file is planned byte for byte", str(sorted(sources)))
    check(r.get("Claude/hooks/run-hook.sh", {}).get("mode") == "755", "run-hook.sh is planned executable")
    pp = r[".git/hooks/pre-push"]["_content"].decode("utf-8") if ".git/hooks/pre-push" in r else ""
    if (REPO / R.PRE_PUSH_TEMPLATE).is_file():
        check("\r" not in pp and f"EG_ROOT='{EG}'" in pp and "__EG_ROOT__" not in pp,
              "pre-push: LF, this Earned Green path written in")
    else:
        check(".git/hooks/pre-push" not in r and any(R.PRE_PUSH_TEMPLATE in n for n in res["notes"]),
              "pre-push: not in these sources, so none is planned and that is said")
    with tempfile.TemporaryDirectory() as raw:
        drafts = Path(raw)
        (drafts / "Claude" / "hooks").mkdir(parents=True)
        (drafts / "Claude" / "templates").mkdir(parents=True)
        (drafts / "Claude" / "hooks" / "protect-files.ps1").write_bytes(b"# draft\n")
        (drafts / "Claude" / "hooks" / "new-hook.ps1").write_bytes(b"# new\n")
        (drafts / "Claude" / "templates" / "pre-push").write_bytes(b"#!/bin/sh\r\n# earned-green-pre-push v1\r\nEG_ROOT='__EG_ROOT__'\r\n")
        layered = rows(R.plan(desc(git={"state": "clone", "hooks_dir": ".git/hooks"}, eg="C:/it's/EG"), [drafts, REPO]))
        check(layered["Claude/hooks/protect-files.ps1"]["_content"] == b"# draft\n"
              and "Claude/hooks/new-hook.ps1" in layered and "Claude/hooks/run-hook.cmd" in layered,
              "a drafts folder listed first overlays the checkout per file, the rest still comes from the checkout")
        check(layered[".git/hooks/pre-push"]["_content"] == b"#!/bin/sh\n# earned-green-pre-push v1\nEG_ROOT='C:/it'\\''s/EG'\n",
              "pre-push: CRLF made LF, a quote in the path escaped for sh")
        mark = layered[".git/hooks/pre-push"]["_content"]

        def pre(existing: bytes | None, with_content=True):
            files = [] if existing is None else [{"path": ".git/hooks/pre-push", **({"content": existing.decode()} if with_content else {"sha256": sha(existing)})}]
            return rows(R.plan(desc(files, git={"state": "clone", "hooks_dir": ".git/hooks"}, eg="C:/it's/EG"), [drafts, REPO]))[".git/hooks/pre-push"]
        check(pre(b"#!/bin/sh\nexit 0\n")["action"] == "conflict", "a pre-push hook Earned Green did not write is kept (conflict)")
        check(pre(b"#!/bin/sh\n# earned-green-pre-push v0\nexit 0\n")["action"] == "update", "an Earned Green pre-push hook is refreshed (update)")
        check(pre(mark)["action"] == "same", "an identical pre-push hook is same")
        check(pre(b"#!/bin/sh\n# earned-green-pre-push v0\n", with_content=False)["action"] == "conflict",
              "an existing pre-push hook described by its hash only is a conflict (who wrote it is unknown)")
        for git, word in (({"state": "none"}, "not a git clone"), ({"state": "hooks-path", "config": ".git/config", "hooks_path": ".husky"}, "hooksPath"),
                          ({"state": "bad-gitfile"}, "does not name a git dir"), (None, "No git hooks folder")):
            res = R.plan(desc(git=git) if git else {"target_path": "C:/work/app", "earned_green_path": EG, "files": []},
                         [drafts, REPO])
            check(not any(f["group"] == "pre-push" for f in res["files"]) and any(word in n for n in res["notes"]),
                  f"git {git and git['state']}: no pre-push hook, and a note saying why ({word})")
    worktree = rows(R.plan(desc(git={"state": "clone", "hooks_dir": "D:/main/.git/worktrees/wt/../../hooks"})))
    pre_rows = [p for p in worktree if p.endswith("/pre-push")]
    if (REPO / R.PRE_PUSH_TEMPLATE).is_file():
        check(pre_rows == ["D:/main/.git/worktrees/wt/../../hooks/pre-push"], "a worktree's shared hooks folder is used as given")

    own = {"path": ".claude/settings.json", "content": '{"hooks": {}}\n'}
    res = R.plan(desc([own], git={"state": "clone", "hooks_dir": ".git/hooks"}))
    r = rows(res)
    s = r[".claude/settings.json"]
    check(s["action"] == "conflict" and "by hand" in s["hand_merge"] and "_content" not in s,
          "a different settings file is a conflict with the hand merge note, never written")
    check(not any(p.startswith("Claude/hooks/") for p in r), "with a settings conflict no Claude hook file is planned")
    check("AGENTS.md" in r and (".git/hooks/pre-push" in r or not (REPO / R.PRE_PUSH_TEMPLATE).is_file()),
          "the pointer block and the pre-push hook are still planned")
    strict = R.plan(desc([own]), strict_hooks=True)
    check(strict["refused"] and "nothing is written" in strict["refused"] and [f["action"] for f in strict["files"]] == ["conflict"],
          "--install-hooks with a different settings file refuses the whole plan")
    same = {"path": ".claude/settings.json", "content": R.settings_content(template).decode("utf-8")}
    old_hook = {"path": "Claude/hooks/protect-files.ps1", "content": "# an old copy\n"}
    r = rows(R.plan(desc([same, old_hook])))
    check(r[".claude/settings.json"]["action"] == "same" and r["Claude/hooks/protect-files.ps1"]["action"] == "update",
          "settings already ours: same; an Earned Green hook file that differs is refreshed (update), as init did")
    nohooks = R.plan(desc([own], git={"state": "clone", "hooks_dir": ".git/hooks"}), no_hooks=True)
    check(not any(f["group"] in ("hooks", "pre-push") for f in nohooks["files"]), "--no-hooks plans no hooks at all")
    try:
        R.plan(desc(), no_hooks=True, strict_hooks=True)
        check(False, "--install-hooks with --no-hooks is refused")
    except R.SetupError:
        check(True, "--install-hooks with --no-hooks is refused")
    inside = R.plan(desc(target=EG, git={"state": "clone", "hooks_dir": ".git/hooks"}))
    check(not any(f["group"] in ("hooks", "pre-push", "ci") for f in inside["files"]),
          "inside Earned Green itself: no hooks and no CI templates (already live, and the templates are for products)")


# ── CI and security templates ───────────────────────────────────────────────────
def test_ci():
    full = rows(R.plan(desc(stack={"python": True, "fastapi": True, "alembic": True})))
    wanted = [ci_templates.dest_path(i, "tests/security") for i in ci_templates.catalogue()]
    check(all(p in full and full[p]["group"] == "ci" for p in wanted), "with the whole stack every catalogue file is planned")
    check(all(full[ci_templates.dest_path(i, "tests/security")]["_content"] == i.source.read_bytes()
              for i in ci_templates.catalogue()), "each from ci_templates' own source, byte for byte")
    plain = R.plan(desc())
    ci = [f["path"] for f in plain["files"] if f["group"] == "ci"]
    check(sorted(ci) == [".github/workflows/eg-ci.yml", ".github/workflows/eg-required.yml"],
          "a repository showing no stack gets the workflows only", str(ci))
    check(any("T3 not planned" in n for n in plain["notes"]), "what was left out is said, with how to include it")
    py = {"path": "pyproject.toml", "content": "[project]\ndependencies = ['FastAPI>=0.110']\n"}
    r = rows(R.plan(desc([py])))
    check("tests/security/test_cross_tenant.py" in r and ".earned-green/ci/hermes-semgrep.yml" in r
          and ".earned-green/ci/migration_check.py" not in r, "FastAPI named in pyproject.toml: Python and FastAPI templates, no Alembic")
    r = rows(R.plan(desc([{"path": "requirements-dev.txt", "content": "alembic==1.13\n"}])))
    check(".earned-green/ci/migration_check.py" in r, "Alembic in a requirements file: the migration check")
    r = rows(R.plan(desc([{"path": "alembic.ini", "sha256": "1" * 64}, {"path": "setup.py", "sha256": "2" * 64}])))
    check(".earned-green/ci/migration_check.py" in r, "alembic.ini present: the migration check")
    edited = {"path": ".github/workflows/eg-ci.yml", "content": "name: ours\n"}
    same = {"path": ".github/workflows/eg-required.yml",
            "sha256": sha((AWBP / "templates" / "ci" / "eg-required.yml").read_bytes())}
    r = rows(R.plan(desc([edited, same])))
    check(r[".github/workflows/eg-ci.yml"]["action"] == "conflict" and "_content" not in r[".github/workflows/eg-ci.yml"],
          "an edited template is kept (conflict), never written")
    check(r[".github/workflows/eg-required.yml"]["action"] == "same", "a matching template is same, by hash alone")
    r = rows(R.plan(desc(stack={"fastapi": True, "python": True}, tests_dir="tests/sec")))
    check("tests/sec/test_route_auth_inventory.py" in r, "tests_dir moves the pytest templates")
    for bad in ("../out", "/abs"):
        try:
            R.plan(desc(tests_dir=bad))
            check(False, f"tests_dir {bad} is refused")
        except R.SetupError:
            check(True, f"tests_dir {bad} is refused")
    check(not any(f["group"] == "ci" for f in R.plan(desc(), no_ci=True)["files"]), "--no-ci plans no templates")


def test_description_problems():
    for files, word in (([{"path": "AGENTS.md", "content": "a"}, {"path": "AGENTS.md", "content": "b"}], "twice"),
                        ([{"path": "AGENTS.md", "content": "a", "sha256": "0" * 64}], "does not match"),
                        ([{"path": "AGENTS.md"}], "content or its sha256")):
        try:
            R.plan(desc(files))
            check(False, f"a description with {word} is refused")
        except R.SetupError as exc:
            check(word in str(exc), f"a description with {word} is refused", str(exc))


# ── apply ───────────────────────────────────────────────────────────────────────
def fingerprint(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


def test_apply_and_describe():
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "app"
        (root / ".git" / "hooks").mkdir(parents=True)
        (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (root / ".claude").mkdir()
        (root / ".claude" / "settings.json").write_text('{"mine": true}\n', encoding="utf-8")
        (root / "CLAUDE.md").write_bytes(b"# c\r\n@AGENTS.md\r\n")
        (root / "pyproject.toml").write_text("[project]\nname='x'\ndependencies=['fastapi']\n", encoding="utf-8")
        before = fingerprint(root)
        d = R.describe(root, EG)
        check(fingerprint(root) == before, "describe reads only")
        paths = [f["path"] for f in d["files"]]
        check(d["git"] == {"state": "clone", "hooks_dir": ".git/hooks"} and "CLAUDE.md" in paths
              and ".claude/settings.json" in paths and "pyproject.toml" in paths,
              "describe names the git hooks folder and the files that exist", json.dumps(d)[:300])
        check(all("content" in f for f in d["files"] if f["path"] in ("CLAUDE.md", "pyproject.toml"))
              and "content" not in next(f for f in d["files"] if f["path"] == ".claude/settings.json"),
              "content where the plan merges or reads it, sha256 elsewhere")
        res = R.plan(d)
        check(fingerprint(root) == before, "planning writes nothing")
        written, skipped = R.apply(res, root)
        after = fingerprint(root)
        check(after[".claude/settings.json"] == before[".claude/settings.json"] and after["CLAUDE.md"] == before["CLAUDE.md"],
              "apply never overwrites the conflicting settings, and CLAUDE.md that imports AGENTS.md is untouched")
        want = {f["path"]: f["sha256"] for f in res["files"] if f["action"] in R.WRITE_ACTIONS}
        check(set(written) == set(want) and all(after[p] == h for p, h in want.items()) and not skipped,
              "apply writes exactly the create and update files, each hashing to its planned sha256")
        check(R.plan(R.describe(root, EG))["counts"]["create"] == 0, "after apply nothing is left to create")

        root2 = Path(raw) / "race"
        root2.mkdir()
        res = R.plan(R.describe(root2, EG))
        (root2 / "AGENTS.md").write_text("appeared\n", encoding="utf-8")
        written, skipped = R.apply(res, root2)
        check((root2 / "AGENTS.md").read_text(encoding="utf-8") == "appeared\n" and any("AGENTS.md" in s for s in skipped),
              "a file that appears after planning is kept (skipped with a reason)")
        (root2 / "x").mkdir()
        res = R.plan(R.describe(root2, EG))
        (root2 / "AGENTS.md").write_text("changed again\n", encoding="utf-8")
        written, skipped = R.apply(res, root2)
        check((root2 / "AGENTS.md").read_text(encoding="utf-8") == "changed again\n",
              "an update whose file changed after planning is kept")
        root3 = Path(raw) / "refused"
        (root3 / ".claude").mkdir(parents=True)
        (root3 / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
        before = fingerprint(root3)
        written, skipped = R.apply(R.plan(R.describe(root3, EG), strict_hooks=True), root3)
        check(not written and fingerprint(root3) == before, "a refused plan writes nothing")

        main_git = Path(raw) / "main" / ".git"
        (main_git / "worktrees" / "wt").mkdir(parents=True)
        (main_git / "worktrees" / "wt" / "commondir").write_text("../..\n", encoding="utf-8")
        wt = Path(raw) / "wt"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {(main_git / 'worktrees' / 'wt').as_posix()}\n", encoding="utf-8")
        g = R.describe(wt, EG)["git"]
        check(g["state"] == "clone" and g["hooks_dir"].endswith("/worktrees/wt/../../hooks") and os.path.isabs(g["hooks_dir"]),
              "a worktree: the shared git dir's hooks folder, absolute", str(g))
        (main_git / "config").write_text("[core]\r\n\thooksPath = .husky\r\n", encoding="utf-8")
        g = R.describe(wt, EG)["git"]
        check(g["state"] == "hooks-path" and g["hooks_path"] == ".husky", "core.hooksPath is read without running git", str(g))


# ── the CLI and the MCP tool give the same plan ─────────────────────────────────
def cli(*args):
    r = subprocess.run([sys.executable, "-B", str(AWBP / "repo_setup.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    return r.returncode, r.stdout, r.stderr


def tool_plan(description: dict, **opts) -> tuple[dict, dict]:
    """(first page answer, path -> joined content) from the in-process tool, every page fetched."""
    import mcp_server
    args = dict(description, **opts)
    first, err = mcp_server.call_knowledge_tool("eg_repo_setup", args)
    if err:
        return {"error": err}, {}
    texts: dict[str, list] = {}
    for page in range(1, first["pages"] + 1):
        answer = first if page == 1 else mcp_server.call_knowledge_tool("eg_repo_setup", dict(args, page=page))[0]
        fitted = mcp_server.fit("eg_repo_setup", json.loads(json.dumps(answer)))
        check(len(fitted) <= mcp_server.RESPONSE_CAP and json.loads(fitted)["truncated"] is False,
              f"tool page {page} fits the response cap whole", str(len(fitted)))
        for part in answer["content"]:
            texts.setdefault(part["path"], []).append(part)
    joined = {}
    for path, parts in texts.items():
        parts.sort(key=lambda p: p["part"])
        ok = [p["part"] for p in parts] == list(range(1, parts[0]["parts"] + 1))
        joined[path] = "".join(p["text"] for p in parts).encode("utf-8") if ok else b"<parts missing>"
    return first, joined


def test_cli_and_tool_agree():
    import mcp_server
    with tempfile.TemporaryDirectory() as raw:
        cases = {}
        empty = Path(raw) / "empty"
        empty.mkdir()
        cases["empty"] = empty
        imports = Path(raw) / "imports"
        (imports / ".git" / "hooks").mkdir(parents=True)
        (imports / "CLAUDE.md").write_bytes(b"# rules\r\n@AGENTS.md\r\n")
        (imports / "AGENTS.md").write_bytes(b"# agents\n")
        cases["claude-imports-agents"] = imports
        settings = Path(raw) / "settings"
        (settings / ".claude").mkdir(parents=True)
        (settings / ".git" / "hooks").mkdir(parents=True)
        (settings / ".claude" / "settings.json").write_text('{"permissions": {}}\n', encoding="utf-8")
        (settings / "requirements.txt").write_text("fastapi\nalembic\n", encoding="utf-8")
        cases["different-settings"] = settings
        for name, root in cases.items():
            before = fingerprint(root)
            code, out, err = cli("--target", str(root), "--earned-green-path", EG, "--plan-json")
            plan = json.loads(out) if code == 0 else {}
            d = R.describe(root, EG, target_path=str(root.resolve()))
            first, joined = tool_plan(d)
            check(code == 0 and plan.get("plan_hash") and first.get("plan_hash") == plan["plan_hash"],
                  f"{name}: the CLI and the tool give the same plan_hash", err[-200:] + str(first.get("error", "")))
            strip = lambda f: {k: v for k, v in f.items() if k not in ("content", "encoding")}  # noqa: E731
            check([strip(f) for f in plan.get("files", [])] == first.get("files"), f"{name}: the same rows, actions and hashes")
            want = {f["path"]: f["content"].encode("utf-8") for f in plan.get("files", []) if "content" in f}
            check(want == joined and all(sha(v) == next(f["sha256"] for f in first["files"] if f["path"] == p)
                                         for p, v in joined.items()),
                  f"{name}: the tool's pages join into the same content, each hashing to its sha256")
            check(plan.get("notes") == first.get("notes"), f"{name}: the same notes")
            check(fingerprint(root) == before, f"{name}: neither the CLI plan nor the tool wrote anything")
        res = json.loads(cli("--target", str(settings), "--earned-green-path", EG, "--plan-json")[1])
        check(rows(res)[".claude/settings.json"]["action"] == "conflict", "different-settings: the settings file is a conflict")
        code, out, err = cli("--target", str(settings), "--earned-green-path", EG, "--install-hooks", "--apply")
        check(code == 1 and "refused" in err and not (settings / "AGENTS.md").exists(),
              "CLI --install-hooks with a different settings file exits 1 and writes nothing")
        code, out, err = cli("--target", str(imports), "--earned-green-path", EG, "--apply")
        check(code == 0 and (imports / "AGENTS.md").read_bytes().startswith(b"# agents\n\n" + R.BEGIN.encode())
              and (imports / "CLAUDE.md").read_bytes() == b"# rules\r\n@AGENTS.md\r\n", "CLI --apply writes the plan")
        code, out, err = cli("--target", str(Path(raw) / "missing"))
        check(code == 2 and "not a folder" in err, "CLI: a missing target exits 2")

    answer, err = mcp_server.call_knowledge_tool("eg_repo_setup", {"page": 99})
    check(answer is None and "page must be from 1 to" in err, "tool: a page past the end is a caller error")
    answer, err = mcp_server.call_knowledge_tool("eg_repo_setup", {"files": [{"path": "AGENTS.md"}]})
    check(answer is None and "content or its sha256" in err, "tool: a file with neither content nor sha256 is a caller error")
    answer, err = mcp_server.call_knowledge_tool("eg_repo_setup", {"git": {"state": "maybe"}})
    check(answer is None and "must be one of" in err, "tool: the schema validator refuses a bad git state")
    tool = mcp_server.TOOL_BY_NAME["eg_repo_setup"]
    text = tool["description"]
    check("writes nothing" in text and "never overwrite a" in text and "show the person" in text.lower()
          and "what changed" in text, "the description tells the agent to write locally, show the person and never overwrite a conflict")
    check("\u2014" not in text and " - " not in text, "the description has no dashes as punctuation")
    check(mcp_server.tool_covers("eg_repo_setup") == ["py:repo_setup"], "the tool covers py:repo_setup (parity)")
    import eg_service
    check("eg_repo_setup" in eg_service.HOSTED_TOOLS, "the tool is in the hosted list")


def test_bundle_carries_the_sources():
    import knowledge as K
    kb = K.Knowledge(K.REPO)
    if K.check_report(kb)["problems"]:
        print("SKIP: this checkout's knowledge check has problems right now, so no bundle can be built from it")
        return
    tmp = Path(tempfile.mkdtemp(prefix="eg-setup-bundle-"))
    try:
        out = tmp / "b"
        manifest = K.build_bundle(kb, out)
        needed = {p.relative_to(REPO).as_posix() for folder in K.BUNDLE_SETUP for p in (REPO / folder).rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts}
        check(needed and needed <= set(manifest["files"]) and K.verify_bundle(out) == [],
              "the bundle carries every Claude/hooks, Claude/templates and awbp/templates file, hashed", str(sorted(needed - set(manifest["files"]))[:5]))
        d = desc(git={"state": "clone", "hooks_dir": ".git/hooks"}, stack={"python": True, "fastapi": True, "alembic": True})
        child = ("import json, sys; sys.path.insert(0, sys.argv[1] + '/awbp'); import mcp_server; "
                 "a, e = mcp_server.call_knowledge_tool('eg_repo_setup', json.loads(sys.argv[2])); "
                 "print(json.dumps({'hash': a and a['plan_hash'], 'files': a and a['files'], 'e': e}))")
        got = {}
        for label, root in (("checkout", REPO), ("bundle", out)):
            r = subprocess.run([sys.executable, "-B", "-c", child, str(root), json.dumps(d)], capture_output=True,
                               text=True, encoding="utf-8", cwd=str(tmp), timeout=300)
            got[label] = json.loads(r.stdout) if r.returncode == 0 else {"e": r.stderr[-300:]}
        check(got["bundle"].get("hash") and got["bundle"] == got["checkout"],
              "served from the bundle, the tool plans exactly as the checkout", str(got["bundle"].get("e")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_pointer_block()
    test_hooks()
    test_ci()
    test_description_problems()
    test_apply_and_describe()
    test_cli_and_tool_agree()
    test_bundle_carries_the_sources()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
