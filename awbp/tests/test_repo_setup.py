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
import importlib.util
import json
import os
import re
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
    # "" plans the copy of eg-required.yml these tests were written for; test_shared_workflow.py covers the
    # default (a new eg-ci.yml calls Earned Green's published workflow at the recorded commit).
    d = {"target_path": target, "earned_green_path": eg, "files": files or [], "git": git or {"state": "none"},
         "shared_workflow_sha": ""}
    d.update(extra)
    return d


def copying(description: dict) -> dict:
    """A described target set up the way these tests expect: with its own copy of eg-required.yml."""
    return {**description, "shared_workflow_sha": ""}


def content_of(row) -> str:
    return row["_content"].decode("utf-8")


def template_text(row) -> str:
    """The planned copy of a template, read as LF: a core.autocrlf checkout has CRLF templates and a plan keeps them."""
    return content_of(row).replace("\r\n", "\n")


def manifest_file(records: dict, release: str = "0.0.1") -> dict:
    return {"path": R.MANIFEST_PATH, "content": R.manifest_content(release, records).decode("utf-8")}


# ── the pointer block ───────────────────────────────────────────────────────────
def test_pointer_block():
    r = rows(R.plan(desc()))
    agents = content_of(r["AGENTS.md"])
    check(r["AGENTS.md"]["action"] == "create" and agents.startswith(R.BEGIN) and agents.endswith(R.END + "\r\n"),
          "a missing AGENTS.md gets the block alone, CRLF (as init wrote a new file)")
    check("C:/work/EarnedGreen/Runtime/stable/manifest.json" not in agents and
          "../EarnedGreen/Runtime/stable/manifest.json" in agents, "a sibling target names Earned Green as ../<name>/")
    far = content_of(rows(R.plan(desc(target="D:/elsewhere/deep/app")))["AGENTS.md"])
    check("C:/work" not in far and "D:/" not in far and "EarnedGreen/" not in far and "\\" not in far
          and "Runtime/stable/manifest.json in your Earned Green clone" in far and "eg_status" in far
          and "tools/route.ps1 in that clone" in far,
          "a target that is not a sibling gets a portable block: no machine path, the files named inside your Earned "
          "Green clone, eg_status to find it (ci-first-run-prep finding 8)", far)
    scratch = content_of(rows(R.plan(desc(target="C:/Users/x/AppData/Local/Temp/wt",
                                          eg="C:/Users/x/Desktop/GithubRepos/EarnedGreen")))["AGENTS.md"])
    check(not re.search(r"[A-Za-z]:/|/Users/|/home/", scratch),
          "a worktree in a scratch folder gets no drive letter or home path in its block", scratch)
    home = R.plan_global("C:/Users/x", "C:/Users/x/Desktop/GithubRepos/EarnedGreen", {})
    check("C:/Users/x/Desktop/GithubRepos/EarnedGreen/Runtime/stable/manifest.json"
          in content_of(rows(home)[".claude/CLAUDE.md"]),
          "the user's global pointer (one machine's own file) still names the clone by its path")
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

        def pre(existing: bytes | None, with_content=True, record: bytes | None = None):
            files = [] if existing is None else [{"path": ".git/hooks/pre-push", **({"content": existing.decode()} if with_content else {"sha256": sha(existing)})}]
            if record is not None:
                files.append(manifest_file({".git/hooks/pre-push": sha(record)}))
            return rows(R.plan(desc(files, git={"state": "clone", "hooks_dir": ".git/hooks"}, eg="C:/it's/EG"), [drafts, REPO]))[".git/hooks/pre-push"]
        old_eg = b"#!/bin/sh\n# earned-green-pre-push v0\nexit 0\n"
        check(pre(b"#!/bin/sh\nexit 0\n")["action"] == "conflict", "a pre-push hook Earned Green did not write is kept (conflict)")
        nrec = pre(old_eg)
        check(nrec["action"] == "conflict" and "no record" in nrec["reason"] and "_content" not in nrec,
              "an Earned Green pre-push hook with no setup manifest record is a conflict (edited or not is unknown)")
        check(pre(old_eg, record=old_eg)["action"] == "update",
              "an Earned Green pre-push hook that still hashes to its record is refreshed (update)")
        edited = pre(old_eg + b"echo mine\n", record=old_eg)
        check(edited["action"] == "conflict" and "edited" in edited["reason"] and edited["hand_merge"],
              "an Earned Green pre-push hook edited since its record is a conflict with a hand merge note")
        check(pre(mark)["action"] == "same", "an identical pre-push hook is same")
        check(pre(b"#!/bin/sh\n# earned-green-pre-push v0\n", with_content=False)["action"] == "conflict",
              "an existing pre-push hook described by its hash only is a conflict (who wrote it is unknown)")
        check(pre(old_eg, with_content=False, record=old_eg)["action"] == "update",
              "a pre-push hook described by its hash only that matches its record is Earned Green's (update)")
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
    check(r[".claude/settings.json"]["action"] == "same" and r["Claude/hooks/protect-files.ps1"]["action"] == "conflict",
          "settings already ours: same; a hook file that differs and has no setup manifest record is a conflict")
    r = rows(R.plan(desc([same, old_hook, manifest_file({old_hook["path"]: sha(old_hook["content"].encode())})])))
    check(r["Claude/hooks/protect-files.ps1"]["action"] == "update",
          "a hook file that differs but still hashes to its setup manifest record is refreshed (update)")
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
    own_copy = [i for i in ci_templates.catalogue() if i.dest != ci_templates.SWEEP_DEST]
    wanted = [ci_templates.dest_path(i, "tests/security") for i in own_copy]
    check(all(p in full and full[p]["group"] == "ci" for p in wanted), "with the whole stack every catalogue file is planned")
    check(all(full[ci_templates.dest_path(i, "tests/security")]["_content"] == i.source.read_bytes()
              for i in own_copy), "each from ci_templates' own source, byte for byte")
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
            "sha256": R.lf_sha256((AWBP / "templates" / "ci" / "eg-required.yml").read_bytes())}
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


def test_crlf_checkout():
    """F-168: on a clone with core.autocrlf=true every file Earned Green wrote is checked out with CRLF. Its committed
    content still matches the setup manifest, so it is the same file, not an edited one (hashes read CRLF as LF)."""
    def crlf(data: bytes) -> bytes:
        return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "app"
        (root / ".git" / "hooks").mkdir(parents=True)
        (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (root / "pyproject.toml").write_text("[project]\nname='x'\ndependencies=['fastapi']\n", encoding="utf-8")
        R.apply(R.plan(copying(R.describe(root, EG))), root)
        manifest = root / R.MANIFEST_PATH
        records = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        check(len(records) > 5, "F-168: the first setup recorded the files it wrote", len(records))
        for rel in records:
            path = root / rel
            if path.is_file():
                path.write_bytes(crlf(path.read_bytes()))
        described = {f["path"]: f for f in R.describe(root, EG)["files"]}
        missing = [p for p in records if p in described and "content" not in described[p]
                   and (root / p).stat().st_size <= R.CONTENT_LIMIT]
        check(not missing, "F-168: describe sends a CRLF file with its content up to the content limit (both hashes "
                           "are then known)", missing)
        r = rows(R.plan(R.describe(root, EG)))
        bad = {p: r.get(p, {}).get("action") for p in records if r.get(p, {}).get("action") != "same"}
        check(not bad, "F-168: files Earned Green wrote, checked out with CRLF, plan as same (not edited, no "
                       "conflict)", bad)
        wf = ".github/workflows/eg-required.yml"
        old = b"name: eg-required (an older Earned Green release)\n"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"][wf] = sha(old)
        manifest.write_bytes(crlf(json.dumps(data, indent=1).encode("utf-8") + b"\n"))
        (root / wf).write_bytes(crlf(old))
        res = R.plan(R.describe(root, EG))
        row = rows(res)[wf]
        check(row["action"] == "update", "F-168: an older Earned Green file, recorded LF and checked out CRLF, is "
                                         "refreshed (update), not a conflict", row.get("reason"))
        written, skipped = R.apply(res, root)
        check(wf in written and not any(s.startswith(wf) for s in skipped)
              and (root / wf).read_bytes() == (AWBP / "templates" / "ci" / "eg-required.yml").read_bytes(),
              "F-168: and apply writes it (its CRLF bytes still match the planned existing_sha256)", skipped)
    # A record written before F-168 hashed the exact bytes (a CRLF file): it still matches, so no false conflict.
    git = {"state": "clone", "hooks_dir": ".git/hooks"}
    old_crlf = "name: eg-required (an older Earned Green release)\r\n"
    r = rows(R.plan(desc([{"path": wf, "content": old_crlf}, manifest_file({wf: sha(old_crlf.encode())})], git=git)))
    check(r[wf]["action"] == "update", "F-168: a record of the exact CRLF bytes (written before F-168) still matches: "
                                       "update, not a conflict", r[wf].get("reason"))
    r = rows(R.plan(desc([{"path": wf, "content": old_crlf + "# ours\r\n"},
                          manifest_file({wf: sha(old_crlf.encode())})], git=git)))
    check(r[wf]["action"] == "conflict", "F-168: an edited file is still a conflict", r[wf]["action"])


def test_apply_and_describe():
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "app"
        (root / ".git" / "hooks").mkdir(parents=True)
        (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (root / ".claude").mkdir()
        # LF (a CRLF file goes with its content, F-168; test_crlf_checkout covers that)
        (root / ".claude" / "settings.json").write_text('{"mine": true}\n', encoding="utf-8", newline="\n")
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


# ── the setup manifest: refresh only what nobody edited ─────────────────────────
def test_setup_manifest():
    release = R.release_of([REPO])
    check(release == json.loads((REPO / "Runtime/stable/manifest.json").read_text(encoding="utf-8"))["release"],
          "the manifest names this checkout's release", release)
    git = {"state": "clone", "hooks_dir": ".git/hooks"}
    res = R.plan(desc(git=git, stack={"python": True}))
    r = rows(res)
    m = r.get(R.MANIFEST_PATH, {})
    data = json.loads(content_of(m)) if "_content" in m else {}
    recs = data.get("files", {})
    check(m.get("action") == "create" and m.get("group") == "manifest" and res["files"][-1]["path"] == R.MANIFEST_PATH,
          "a first setup plans the manifest, last")
    check(data.get("earned_green_release") == release and data.get("schema_version") == 1,
          "the manifest records the Earned Green release", str(data)[:200])
    # A record reads CRLF as LF (F-168): for an LF file it is the file's sha256, for a CRLF one (the .cmd hooks) not.
    want = {p: R.lf_sha256(f["_content"]) for p, f in r.items() if f["group"] not in ("pointer", "manifest")}
    check(all(recs.get(p) == f["sha256"] for p, f in r.items() if p in recs and b"\r\n" not in f["_content"]),
          "an LF file's record is its sha256")
    check(recs == want and "AGENTS.md" not in recs and "Claude/hooks/protect-files.ps1" in recs
          and ".earned-green/ci/sast_gate.py" in recs, "it records the sha256 of every file written, the pointer files excepted",
          str(sorted(set(recs) ^ set(want)))[:300])
    check(R.MANIFEST_PATH in res["checked_paths"], "the manifest is a checked path")
    bare = R.plan(desc(), no_hooks=True, no_ci=True)
    check(bare["counts"]["create"] == 2 and R.MANIFEST_PATH not in rows(bare),
          "nothing to record and no manifest yet: no manifest planned")
    check(R.MANIFEST_PATH not in rows(R.plan(desc(target=EG, git=git))), "inside Earned Green itself: no manifest")

    hook = "Claude/hooks/protect-files.ps1"
    keep = {"Claude/hooks/zz-gone.ps1": "a" * 64}
    old = {hook: sha(b"# old\n"), **keep}
    edited = rows(R.plan(desc([{"path": hook, "content": "# old, edited\n"}, manifest_file(old)], git=git)))
    check(edited[hook]["action"] == "conflict" and "edited" in edited[hook]["reason"] and "_content" not in edited[hook],
          "an edited hook file (differs from its record) is a conflict, never written")
    mrecs = json.loads(content_of(edited[R.MANIFEST_PATH]))["files"]
    check(edited[R.MANIFEST_PATH]["action"] == "update" and mrecs[hook] == old[hook]
          and mrecs["Claude/hooks/zz-gone.ps1"] == "a" * 64,
          "a conflict keeps its earlier record, and records of files not planned this run are kept")
    fresh = rows(R.plan(desc([{"path": hook, "content": "# old\n"}, manifest_file(old)], git=git)))
    check(fresh[hook]["action"] == "update" and json.loads(content_of(fresh[R.MANIFEST_PATH]))["files"][hook]
          == R.lf_sha256(fresh[hook]["_content"]), "an unedited hook file is refreshed and its new sha256 recorded")
    shaonly = rows(R.plan(desc([{"path": hook, "content": "# old\n"}, {"path": R.MANIFEST_PATH, "sha256": "b" * 64}], git=git)))
    check(shaonly[R.MANIFEST_PATH]["action"] == "conflict" and "send its content" in shaonly[R.MANIFEST_PATH]["reason"]
          and shaonly[hook]["action"] == "conflict", "a manifest described by its sha256 only: a conflict, and no record is trusted")
    broken = rows(R.plan(desc([{"path": R.MANIFEST_PATH, "content": "{not json"}], git=git)))
    check(broken[R.MANIFEST_PATH]["action"] == "conflict" and "_content" not in broken[R.MANIFEST_PATH],
          "an unreadable manifest is a conflict, never overwritten")

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "app"
        (root / ".git" / "hooks").mkdir(parents=True)
        (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        written, skipped = R.apply(R.plan(R.describe(root, EG)), root)
        check((root / R.MANIFEST_PATH).is_file() and not skipped, "apply writes the manifest")
        again = R.plan(R.describe(root, EG))
        check(again["counts"]["create"] == again["counts"]["update"] == again["counts"]["conflict"] == 0,
              "planning again after apply: everything same, the manifest included", str(again["counts"]))
        drafts = Path(raw) / "drafts"
        (drafts / "Claude" / "hooks").mkdir(parents=True)
        names = sorted(R.hook_sources([REPO]))[:2]
        for n in names:
            (drafts / "Claude" / "hooks" / n).write_bytes(b"# a newer Earned Green release\n")
        (root / "Claude" / "hooks" / names[1]).write_bytes(b"# edited here\n")
        newer = R.plan(R.describe(root, EG), [drafts, REPO])
        nr = rows(newer)
        check(nr[f"Claude/hooks/{names[0]}"]["action"] == "update", "a newer release refreshes an unedited hook file")
        check(nr[f"Claude/hooks/{names[1]}"]["action"] == "conflict" and "edited" in nr[f"Claude/hooks/{names[1]}"]["reason"],
              "a hook file edited in the repository is a conflict, kept")
        before = (root / "Claude" / "hooks" / names[1]).read_bytes()
        (root / "Claude" / "hooks" / names[0]).write_bytes(b"# changed after planning\n")   # the race
        written, skipped = R.apply(newer, root)
        mrecs = json.loads((root / R.MANIFEST_PATH).read_text(encoding="utf-8"))["files"]
        check((root / "Claude" / "hooks" / names[1]).read_bytes() == before and any(names[0] in s for s in skipped)
              and mrecs[f"Claude/hooks/{names[0]}"] == nr[f"Claude/hooks/{names[0]}"]["existing_sha256"],
              "apply keeps the edited file, and a file skipped in a race keeps its earlier record")


def _record_old(root: Path, rel: str, old: bytes) -> None:
    """Put an older Earned Green copy of `rel` in `root` and record it in the setup manifest, as an earlier setup
    of an older release would have left it."""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(old)
    mpath = root / R.MANIFEST_PATH
    data = json.loads(mpath.read_text(encoding="utf-8"))
    data["files"][rel] = sha(old)
    mpath.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


# ── settings and CI templates: the same refresh rule ────────────────────────────
def test_settings_and_ci_refresh():
    git = {"state": "clone", "hooks_dir": ".git/hooks"}
    settings = R.SETTINGS_PATH
    old_settings = '{"hooks": {"old": true}}\n'
    wf = ".github/workflows/eg-required.yml"
    old_wf = "name: eg-required (an older Earned Green release)\n"
    rec = manifest_file({settings: sha(old_settings.encode()), wf: sha(old_wf.encode())})

    r = rows(R.plan(desc([{"path": settings, "content": old_settings}, {"path": wf, "content": old_wf}, rec], git=git)))
    check(r[settings]["action"] == "update" and r[settings].get("existing_sha256") == sha(old_settings.encode())
          and "_content" in r[settings], "settings that still hash to their record are refreshed (update)")
    check(any(p.startswith("Claude/hooks/") for p in r), "with the settings refreshed, the Claude hook files are planned")
    check(r[wf]["action"] == "update" and r[wf]["_content"] == (AWBP / "templates" / "ci" / "eg-required.yml").read_bytes(),
          "a CI template that still hashes to its record is refreshed with the current template")
    mrecs = json.loads(content_of(r[R.MANIFEST_PATH]))["files"]
    check(mrecs[settings] == R.lf_sha256(r[settings]["_content"]) and mrecs[wf] == R.lf_sha256(r[wf]["_content"]),
          "the refreshed settings and CI file are recorded anew")
    strict = R.plan(desc([{"path": settings, "content": old_settings}, rec], git=git), strict_hooks=True)
    check(not strict["refused"] and rows(strict)[settings]["action"] == "update",
          "--install-hooks does not refuse settings Earned Green wrote and nobody edited")

    ed = rows(R.plan(desc([{"path": settings, "content": old_settings + " "}, {"path": wf, "content": old_wf + "# ours\n"},
                           rec], git=git)))
    check(ed[settings]["action"] == "conflict" and "edited" in ed[settings]["reason"]
          and "no Claude hook files" in ed[settings]["reason"] and "by hand" in ed[settings]["hand_merge"]
          and "_content" not in ed[settings], "edited settings: a conflict with the hand merge note, never written")
    check(not any(p.startswith("Claude/hooks/") for p in ed), "edited settings: no Claude hook file is planned")
    check(ed[wf]["action"] == "conflict" and "edited" in ed[wf]["reason"] and "awbp/templates" in ed[wf]["hand_merge"]
          and "_content" not in ed[wf], "an edited CI template: a conflict with the hand merge note, never written")
    erecs = json.loads(content_of(ed[R.MANIFEST_PATH]))["files"]
    check(erecs[settings] == sha(old_settings.encode()) and erecs[wf] == sha(old_wf.encode()),
          "an edited settings or CI file keeps its earlier record")
    strict = R.plan(desc([{"path": settings, "content": old_settings + " "}, rec], git=git), strict_hooks=True)
    check(strict["refused"] and "edited" in strict["refused"] and "nothing is written" in strict["refused"],
          "--install-hooks with edited settings refuses the whole plan")

    norec = rows(R.plan(desc([{"path": settings, "content": old_settings}, {"path": wf, "content": old_wf}], git=git)))
    check(norec[settings]["action"] == "conflict" and "no record" in norec[settings]["reason"]
          and norec[wf]["action"] == "conflict" and "no record" in norec[wf]["reason"],
          "settings or a CI file that differ with no record: conflicts (edited or not is unknown)")
    hashed = rows(R.plan(desc([{"path": wf, "sha256": sha(old_wf.encode())}, rec], git=git)))
    check(hashed[wf]["action"] == "update", "a CI file described by its sha256 only that matches its record is refreshed")
    ptr = rows(R.plan(desc([{"path": "AGENTS.md", "content": "# a\n\n" + R.BEGIN + "\nold\n" + R.END + "\n"}], git=git)))
    check(ptr["AGENTS.md"]["action"] == "update" and "AGENTS.md" not in json.loads(content_of(ptr[R.MANIFEST_PATH]))["files"],
          "the pointer block keeps its managed rule (update with no record) and is not recorded")

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "app"
        (root / ".git" / "hooks").mkdir(parents=True)
        (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        R.apply(R.plan(copying(R.describe(root, EG))), root)
        _record_old(root, settings, old_settings.encode())
        _record_old(root, wf, old_wf.encode())
        res = R.plan(R.describe(root, EG))
        r = rows(res)
        check(r[settings]["action"] == "update" and r[wf]["action"] == "update",
              "real folder: an older unedited settings file and workflow are planned as updates")
        written, skipped = R.apply(res, root)
        check(settings in written and wf in written and not skipped
              and (root / wf).read_bytes() == (AWBP / "templates" / "ci" / "eg-required.yml").read_bytes(),
              "real folder: apply refreshes them to the current templates")
        again = R.plan(R.describe(root, EG))
        check(again["counts"]["update"] == again["counts"]["conflict"] == again["counts"]["create"] == 0,
              "real folder: planning again after the refresh is all same", str(again["counts"]))
        (root / wf).write_bytes((root / wf).read_bytes() + b"# edited here\n")
        before = (root / wf).read_bytes()
        res = R.plan(R.describe(root, EG))
        written, skipped = R.apply(res, root)
        check(rows(res)[wf]["action"] == "conflict" and (root / wf).read_bytes() == before and wf not in written,
              "real folder: a workflow edited in the repository is a conflict and kept by apply")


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
        edited = Path(raw) / "edited"
        (edited / ".git" / "hooks").mkdir(parents=True)
        R.apply(R.plan(R.describe(edited, EG)), edited)
        first_hook = sorted((edited / "Claude" / "hooks").iterdir())[0]
        first_hook.write_bytes(first_hook.read_bytes() + b"\n# edited\n")
        cases["after-setup-one-hook-edited"] = edited
        older = Path(raw) / "older"
        (older / ".git" / "hooks").mkdir(parents=True)
        R.apply(R.plan(R.describe(older, EG)), older)
        _record_old(older, R.SETTINGS_PATH, b'{"hooks": {"old": true}}\n')
        _record_old(older, ".github/workflows/eg-ci.yml", b"name: eg-ci (older)\n")
        cases["after-setup-older-settings-and-ci"] = older
        ciedit = Path(raw) / "ciedit"
        (ciedit / ".git" / "hooks").mkdir(parents=True)
        R.apply(R.plan(copying(R.describe(ciedit, EG))), ciedit)
        wf_path = ciedit / ".github" / "workflows" / "eg-required.yml"
        wf_path.write_bytes(wf_path.read_bytes() + b"# edited\n")
        cases["after-setup-ci-edited"] = ciedit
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
        res = json.loads(cli("--target", str(edited), "--earned-green-path", EG, "--plan-json")[1])
        hook_rel = f"Claude/hooks/{first_hook.name}"
        check(rows(res)[hook_rel]["action"] == "conflict" and rows(res)[R.MANIFEST_PATH]["action"] == "same",
              "after-setup-one-hook-edited: the edited hook is a conflict, the manifest unchanged")
        res = json.loads(cli("--target", str(older), "--earned-green-path", EG, "--plan-json")[1])
        check(rows(res)[R.SETTINGS_PATH]["action"] == "update" and rows(res)[".github/workflows/eg-ci.yml"]["action"] == "update",
              "after-setup-older-settings-and-ci: both are updates")
        res = json.loads(cli("--target", str(ciedit), "--earned-green-path", EG, "--plan-json")[1])
        check(rows(res)[".github/workflows/eg-required.yml"]["action"] == "conflict",
              "after-setup-ci-edited: the edited workflow is a conflict")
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


# ── a monorepo: the Python project in a first level folder (ci-first-run-prep finding 6) ──────────────────────
SECURITY = ("test_route_auth_inventory.py", "test_cross_tenant.py", "eg_route_inventory.py", "eg_security_config.py")


def test_monorepo():
    backend = {"path": "backend/requirements.txt", "content": "fastapi==0.115\nasyncpg\n"}
    # No package.json at the root: a root Node project keeps the root (F-138, test_node_project).
    res = R.plan(desc([backend]))
    r = rows(res)
    check(res["stack"] == {"python": True, "fastapi": True, "alembic": False, "node": False}
          and res["project_dir"] == "backend",
          "backend/requirements.txt naming fastapi, nothing at the root: the stack is Python and FastAPI from backend/",
          str((res["stack"], res["project_dir"])))
    check(all(f"backend/tests/security/{n}" in r for n in SECURITY) and ".earned-green/ci/sast_gate.py" in r
          and not any(p.startswith("tests/security/") for p in r),
          "T2, T3 and T4 are planned, the security tests in backend/tests/security", sorted(r))
    check(any("the Python project is backend/" in n for n in res["notes"]), "the chosen project folder is said")
    caller = template_text(r[".github/workflows/eg-ci.yml"])
    check('      working-directory: "backend"\n' in caller and '# working-directory: "."' not in caller,
          "eg-ci.yml is planned with working-directory backend", caller[-600:])
    check("*/requirements*.txt" in res["checked_paths"] and "backend/tests/security/test_cross_tenant.py" in
          res["checked_paths"], "checked_paths asks for first level manifests and names the project's test files")
    root_too = R.plan(desc([{"path": "requirements.txt", "content": "flask\n"}, backend]))
    check(root_too["project_dir"] == "." and root_too["stack"]["fastapi"] is False
          and "tests/security/test_cross_tenant.py" not in rows(root_too),
          "a root Python manifest keeps the root as the project (as before)")
    two = [backend, {"path": "worker/pyproject.toml", "content": "[project]\nname='w'\n"}]
    check(R.plan(desc(two))["project_dir"] == "backend", "of two Python folders, the one naming fastapi is chosen")
    both = [backend, {"path": "api2/requirements.txt", "content": "fastapi\n"}]
    res = R.plan(desc(both))
    check(res["project_dir"] == "." and any("none was chosen" in n for n in res["notes"])
          and "backend/tests/security/test_cross_tenant.py" not in rows(res),
          "two FastAPI folders: none is guessed, a note asks for project_dir")
    res = R.plan(desc(both, project_dir="api2"))
    check(res["project_dir"] == "api2" and "api2/tests/security/test_cross_tenant.py" in rows(res),
          "project_dir chooses the folder")
    res = R.plan(desc(both, project_dir="api2", tests_dir="qa/sec"))
    check("qa/sec/test_cross_tenant.py" in rows(res), "an explicit tests_dir still wins")
    res = R.plan(desc([backend], project_dir="."))
    check(res["project_dir"] == "." and res["stack"]["python"] is False, "project_dir . pins the root")
    for bad in ("../x", "/abs", 'a"b', "C:/x", "a/../b"):
        try:
            R.plan(desc([backend], project_dir=bad))
            check(False, f"project_dir {bad} is refused")
        except R.SetupError:
            check(True, f"project_dir {bad} is refused")

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "mono"
        (root / "backend" / "app").mkdir(parents=True)
        (root / "backend" / "requirements.txt").write_text("fastapi\npydantic\n", encoding="utf-8")
        (root / "backend" / "app" / "main.py").write_text("app = None\n", encoding="utf-8")
        for skipped in ("node_modules/pkg", ".venv"):
            (root / skipped).mkdir(parents=True)
            (root / skipped / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
        d = R.describe(root, EG)
        paths = [f["path"] for f in d["files"]]
        check("backend/requirements.txt" in paths and not any(p.startswith(("node_modules", ".venv")) for p in paths),
              "describe reads first level manifests, not node_modules or hidden folders", str(paths))
        res = R.plan(d, no_hooks=True)
        check(res["project_dir"] == "backend" and "backend/tests/security/test_cross_tenant.py" in rows(res),
              "describe and plan of a real monorepo folder plan T4 under backend/")
        written, _skipped = R.apply(res, root)
        check((root / "backend/tests/security/test_route_auth_inventory.py").is_file()
              and 'working-directory: "backend"' in (root / ".github/workflows/eg-ci.yml").read_text(encoding="utf-8"),
              "apply writes the backend security tests and the filled in caller")
        again = R.plan(R.describe(root, EG), no_hooks=True)
        check(again["counts"]["create"] == 0 and again["counts"]["update"] <= 2 and again["counts"]["conflict"] == 0,
              "a second plan of the monorepo finds every file as planned", str(again["counts"]))
        code, out, err = cli("--target", str(root), "--earned-green-path", EG, "--plan-json", "--no-hooks",
                             "--project-dir", ".")
        plan = json.loads(out) if code == 0 else {}
        check(code == 0 and plan.get("project_dir") == "." and plan["stack"]["python"] is False,
              "CLI --project-dir . pins the root", err[-300:])
        code, out, err = cli("--target", str(root), "--earned-green-path", EG, "--plan-json", "--no-hooks")
        plan = json.loads(out) if code == 0 else {}
        first, _joined = tool_plan(R.describe(root, EG, target_path=str(root.resolve())), no_hooks=True)
        check(code == 0 and plan.get("project_dir") == "backend" and first.get("plan_hash") == plan.get("plan_hash")
              and first.get("project_dir") == "backend",
              "the CLI and eg_repo_setup agree on the monorepo plan", err[-300:] + str(first.get("error", "")))
        first, _joined = tool_plan({"target_path": "C:/work/mono", "earned_green_path": EG, "files": [
            {"path": "backend/requirements.txt", "content": "fastapi\n"},
            {"path": "api2/requirements.txt", "content": "fastapi\n"}]}, project_dir="api2", no_hooks=True)
        check(first.get("project_dir") == "api2" and any(f["path"] == "api2/tests/security/test_cross_tenant.py"
                                                         for f in first.get("files", [])),
              "eg_repo_setup takes project_dir", str(first)[:300])
        code, _out, err = cli("--target", str(root), "--project-dir", "../up", "--plan-json")
        check(code == 2 and "project_dir" in err, "CLI: a bad --project-dir exits 2", err[-200:])


# ── a Node project (F-138) and Semgrep for Node only repositories (F-139a) ────────────────────────────────────
T3_FILES = (".earned-green/ci/hermes-semgrep.yml", ".earned-green/ci/bandit.yml", ".earned-green/ci/sast_gate.py",
            ".earned-green/ci/gate_policy.py", ".earned-green/ci/gate-policy.json")
CALLER = ".github/workflows/eg-ci.yml"


def _node_cases(module, sources) -> dict[str, bool]:
    """Each F-138 / F-139a expectation, judged on `module` (the real planner or a bug back copy)."""
    out: dict[str, bool] = {}
    brand = [{"path": "package.json", "content": '{"name": "web", "scripts": {"test": "vitest"}}\n'},
             {"path": "package-lock.json", "sha256": "4" * 64}, {"path": ".nvmrc", "content": "v20.11.1\n"},
             {"path": "brand_mcp/requirements.txt", "content": "mcp\nhttpx\n"}]
    res = module.plan(desc(brand), sources)
    r = rows(res)
    caller = template_text(r[CALLER]) if CALLER in r else ""
    out["root package.json and a Python subfolder: the root is the project"] = res["project_dir"] == "."
    out["the stack is Node"] = res["stack"].get("node") is True and res["stack"].get("python") is False
    out["eg-ci.yml gets no working-directory and node-version from .nvmrc"] = (
        '      node-version: "v20.11.1"\n' in caller and '      # working-directory: "."\n' in caller)
    out["a note names the Python subfolder the workflow does not reach"] = any(
        "brand_mcp/" in n and "project_dir" in n for n in res["notes"])
    out["T3 (Semgrep) is planned for the Node project"] = all(p in r for p in T3_FILES)
    node_only = module.plan(desc([{"path": "package.json", "content": '{"engines": {"node": ">=18 <21"}}'}]), sources)
    r = rows(node_only)
    out["engines.node is the version when there is no .nvmrc"] = '      node-version: ">=18 <21"\n' in template_text(r[CALLER])
    out["a Node only repository gets T3"] = all(p in r for p in T3_FILES)
    out["no npm lock file is said"] = any("package-lock.json" in n for n in node_only["notes"])
    plain = module.plan(desc([{"path": "package.json", "content": "{}"}, {"path": "package-lock.json",
                                                                         "sha256": "5" * 64}]), sources)
    r = rows(plain)
    template = (AWBP / "templates" / "ci" / "eg-ci.yml").read_bytes()
    out["no version anywhere: eg-ci.yml is the template, the default named"] = (
        r[CALLER]["_content"] == template and any("workflow default (20)" in n for n in plain["notes"])
        and not any("package-lock.json" in n for n in plain["notes"]))
    node_ver = module.plan(desc([{"path": "package.json", "content": "{}"}, {"path": ".node-version",
                                                                            "content": "# pinned\n22\n"}]), sources)
    out[".node-version is read, comments skipped"] = '      node-version: "22"\n' in template_text(rows(node_ver)[CALLER])
    bad = module.plan(desc([{"path": "package.json", "content": "{}"},
                            {"path": ".nvmrc", "content": '20"\n  secrets: inherit\n'}]), sources)
    out["a version that is not a version is named and never written"] = (
        rows(bad)[CALLER]["_content"] == template and any("cannot be written" in n for n in bad["notes"]))
    mixed = module.plan(desc([{"path": "package.json", "content": "{}"},
                              {"path": "requirements.txt", "content": "fastapi\n"}]), sources)
    out["a mixed root gets both stacks"] = (mixed["stack"]["node"] and mixed["stack"]["python"]
                                            and mixed["stack"]["fastapi"] and all(p in rows(mixed) for p in T3_FILES))
    front = module.plan(desc([{"path": "frontend/package.json", "content": "{}"},
                              {"path": "frontend/.nvmrc", "content": "18\n"}]), sources)
    out["a Node project in one first level folder is the project"] = (
        front["project_dir"] == "frontend" and '      working-directory: "frontend"\n' in template_text(rows(front)[CALLER])
        and '      node-version: "18"\n' in template_text(rows(front)[CALLER]))
    chosen = module.plan(desc(brand, project_dir="brand_mcp"), sources)
    out["project_dir still chooses the Python subfolder"] = (chosen["project_dir"] == "brand_mcp"
                                                             and chosen["stack"]["python"] is True)
    nothing = module.plan(desc(), sources)
    out["a repository showing no stack still gets no T3"] = not any(p in rows(nothing) for p in T3_FILES)
    return out


def test_node_project():
    sources = [AWBP.parent]
    for label, ok in _node_cases(R, sources).items():
        check(ok, f"node: {label}")
    check(all(p in R.checked_paths(desc()) for p in ("package.json", "*/package.json", ".nvmrc", "*/.node-version",
                                                     "package-lock.json")),
          "node: checked_paths asks for package.json, the version files and the lock file")
    try:
        ci_templates.render(next(i for i in ci_templates.catalogue() if i.source.name == "eg-ci.yml"), "", 'x"y')
        check(False, "node: render refuses a node version with a quote")
    except ValueError:
        check(True, "node: render refuses a node version with a quote")
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "web"
        (root / "brand_mcp").mkdir(parents=True)
        (root / "package.json").write_text('{"name": "web"}\n', encoding="utf-8")
        (root / "package-lock.json").write_text("{}\n", encoding="utf-8", newline="\n")   # LF: by sha256 only
        (root / ".nvmrc").write_text("20\n", encoding="utf-8")
        (root / "brand_mcp" / "requirements.txt").write_text("mcp\n", encoding="utf-8")
        d = R.describe(root, EG)
        described = {f["path"]: f for f in d["files"]}
        check("package.json" in described and ".nvmrc" in described and "content" in described[".nvmrc"]
              and "package-lock.json" in described and "content" not in described["package-lock.json"],
              "node: describe reads package.json and .nvmrc with content, the lock file by sha256", str(sorted(described)))
        res = R.plan(d, no_hooks=True)
        check(res["project_dir"] == "." and '      node-version: "20"\n' in template_text(rows(res)[CALLER]),
              "node: describe and plan of a real folder (the VextrumFrontend shape) keep the root, node-version 20")
    # bug backs: each fix taken out on a copy of the planner fails its own expectations
    source = (AWBP / "repo_setup.py").read_text(encoding="utf-8")
    mutations = {
        "F-138 root package.json preference removed": (
            '    if _node_in(files, ""):\n        if not subs:', '    if False:\n        if not subs:',
            ["root package.json and a Python subfolder: the root is the project"]),
        "F-139a T3 for Python only": ('"T3": ("python", "node")', '"T3": ("python",)',
                                      ["a Node only repository gets T3"]),
        "F-138 node version not written": ("ci_templates.render(item, project, node_version)",
                                           "ci_templates.render(item, project)",
                                           ["eg-ci.yml gets no working-directory and node-version from .nvmrc"]),
    }
    with tempfile.TemporaryDirectory() as raw:
        for i, (label, (old, new, expect_failing)) in enumerate(mutations.items()):
            check(source.count(old) == 1, f"node bug back anchor present: {label}")
            folder = Path(raw) / f"m{i}"
            folder.mkdir()
            path = folder / "repo_setup.py"
            path.write_text(source.replace(old, new, 1), encoding="utf-8", newline="\n")
            spec = importlib.util.spec_from_file_location(f"repo_setup_bugback_{i}", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            got = _node_cases(module, sources)
            check(all(not got[name] for name in expect_failing), f"node bug back: {label} is caught",
                  str({k: got[k] for k in expect_failing}))


# ── worktrees: the pre-push hook goes where git reads it, never silently into a shared folder ────────────────
def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main",
                           "-c", "core.autocrlf=false", *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def test_worktree_hooks():
    if shutil.which("git") is None:
        check(False, "git is needed for the worktree checks")
        return
    with tempfile.TemporaryDirectory() as raw:
        main_repo = Path(raw) / "main"
        main_repo.mkdir()
        _git(main_repo, "init", "-q")
        (main_repo / "a.txt").write_text("a\n", encoding="utf-8")
        _git(main_repo, "add", "-A")
        _git(main_repo, "commit", "-q", "-m", "base")
        alone = R.describe(main_repo, EG)["git"]
        check(alone == {"state": "clone", "hooks_dir": ".git/hooks"}, "a clone with no worktree: .git/hooks, not shared",
              str(alone))
        wt = Path(raw) / "wt"
        _git(main_repo, "worktree", "add", "-q", str(wt), "-b", "side")
        g = R.describe(wt, EG)["git"]
        main_hooks = R.norm_path(os.path.realpath(main_repo / ".git" / "hooks"))
        check(g["state"] == "clone" and R._same_path(os.path.realpath(g["hooks_dir"]), main_hooks)
              and len(g.get("shared_with", [])) == 1 and R._same_path(os.path.realpath(g["shared_with"][0]),
                                                                      os.path.realpath(main_repo)),
              "a worktree: git's own hooks folder (the main clone's), shared with the main worktree", str(g))
        res = R.plan(R.describe(wt, EG))
        check(not any(f["group"] == "pre-push" for f in res["files"])
              and any(n.startswith("WARNING:") and "shared with 1 other worktree" in n and "--shared-hooks" in n
                      for n in res["notes"]),
              "a shared hooks folder: no pre-push hook planned, a warning says why and how to opt in", str(res["notes"]))
        check(res["counts"]["create"] > 0 and not res["refused"], "the rest of the setup is still planned (D6: no block)")
        res = R.plan(R.describe(wt, EG), shared_hooks=True)
        pre = [f for f in res["files"] if f["group"] == "pre-push"]
        check(len(pre) == 1 and R._same_path(os.path.realpath(_parent_of(pre[0]["path"])), main_hooks),
              "--shared-hooks plans it in the shared folder", str(pre))
        g = R.describe(main_repo, EG)["git"]
        check(len(g.get("shared_with", [])) == 1, "the main clone with a worktree also shares its hooks folder", str(g))
        code, out, err = cli("--target", str(wt), "--earned-green-path", EG)
        check(code == 0 and "WARNING:" in err and "shared with 1 other worktree" in err and "pre-push" not in out,
              "the CLI prints the warning on stderr and plans no pre-push hook", (out[-300:], err[-300:]))
        code, out, err = cli("--target", str(wt), "--earned-green-path", EG, "--shared-hooks")
        check(code == 0 and "pre-push" in out, "CLI --shared-hooks plans it", out[-300:])
        _git(main_repo, "config", "core.hooksPath", ".husky")
        g = R.describe(wt, EG)["git"]
        check(g["state"] == "hooks-path" and g["hooks_path"] == ".husky", "core.hooksPath is honoured", str(g))
        _git(main_repo, "config", "--unset", "core.hooksPath")
        glob = Path(raw) / "global.gitconfig"
        glob.write_text("[core]\n\thooksPath = /opt/hooks\n", encoding="utf-8")
        old = os.environ.get("GIT_CONFIG_GLOBAL")
        os.environ["GIT_CONFIG_GLOBAL"] = str(glob)
        try:
            g = R.describe(main_repo, EG)["git"]
        finally:
            if old is None:
                os.environ.pop("GIT_CONFIG_GLOBAL", None)
            else:
                os.environ["GIT_CONFIG_GLOBAL"] = old
        check(g["state"] == "hooks-path" and g["hooks_path"] == "/opt/hooks",
              "core.hooksPath from the user's global config is honoured too (git decides)", str(g))
        files_only = R._read_git_files(wt)
        check(files_only["state"] == "clone" and len(files_only.get("shared_with", [])) == 1,
              "without git, the files say the same: a linked worktree shares its hooks folder", str(files_only))


def _parent_of(path: str) -> str:
    return path.rsplit("/", 1)[0]


def test_client_registry():
    """G3: the setup writes the repository's client registry empty, once; afterwards it is the repository's file."""
    template = (AWBP / "templates" / "config" / "client-registry.json").read_bytes()
    res = R.plan(desc())
    row = rows(res).get(R.CLIENT_REGISTRY_PATH, {})
    check(row.get("action") == "create" and row.get("group") == "config" and row.get("_content") == template,
          "a first setup plans the empty client registry from the template", str(row)[:200])
    data = json.loads(template.decode("utf-8"))
    check(not {"clients", "source", "exported", "max_age_days"} & set(data) and data.get("enforcement") == "warn"
          and data.get("allow") == [] and data.get("exclude_paths") == [],
          "the template holds no client list (the inventory comes from the AI Space), only enforcement warn, allow "
          "and exclude_paths")
    check(R.CLIENT_REGISTRY_PATH in res["checked_paths"], "the client registry is a checked path")
    same = rows(R.plan(desc([{"path": R.CLIENT_REGISTRY_PATH, "content": template.decode("utf-8")}])))
    check(same.get(R.CLIENT_REGISTRY_PATH, {}).get("action") == "same", "an unedited registry is same")
    edited = R.plan(desc([{"path": R.CLIENT_REGISTRY_PATH, "content": '{"clients": ["x"]}'}]))
    check(R.CLIENT_REGISTRY_PATH not in rows(edited) and edited["counts"]["conflict"] == 0
          and any("own client registry" in n for n in edited["notes"]),
          "an edited registry is the repository's own: no row, no conflict, a note", edited["notes"])
    check(R.CLIENT_REGISTRY_PATH not in rows(R.plan(desc(), no_ci=True)), "--no-ci plans no client registry")
    check(R.CLIENT_REGISTRY_PATH not in rows(R.plan(desc(target=EG))), "inside Earned Green itself: no client registry")
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "app"
        root.mkdir()
        written, skipped = R.apply(R.plan(R.describe(root, EG)), root)
        target = root / R.CLIENT_REGISTRY_PATH
        check(target.is_file() and target.read_bytes() == template and not skipped,
              "apply writes the registry byte for byte")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('{"clients": ["example-client"]}\n', encoding="utf-8")
        again = R.plan(R.describe(root, EG))
        check(R.CLIENT_REGISTRY_PATH not in rows(again) and again["counts"]["conflict"] == 0,
              "after the repository fills it in, a new setup keeps it untouched", again["counts"])


def test_public_route_helper():
    """T2 markers: a FastAPI repository gets the public_route helper in its app package, once; setup writes no
    PUBLIC_ROUTES list any more, and a repository's own config with one gets a deprecation note."""
    template = (AWBP / "templates" / "security" / "public_route.py").read_bytes()
    config_template = (AWBP / "templates" / "security" / "eg_security_config.py").read_text(encoding="utf-8")
    check("\nPUBLIC_ROUTES" not in config_template and "DEPRECATED_PUBLIC_LIST_FAILS = True" in config_template,
          "the shipped eg_security_config.py defines no PUBLIC_ROUTES list and sets DEPRECATED_PUBLIC_LIST_FAILS")
    fast = {"path": "requirements.txt", "content": "fastapi\n"}
    app = {"path": "app/__init__.py", "sha256": "3" * 64}
    res = R.plan(desc([fast, app]))
    row = rows(res).get("app/public_route.py", {})
    check(row.get("action") == "create" and row.get("group") == "config" and row.get("_content") == template,
          "FastAPI with an app/ package: the helper is planned as app/public_route.py from the template", str(row)[:200])
    check(all(p in res["checked_paths"] for p in ("app/__init__.py", "app/main.py", "app/public_route.py",
                                                    "public_route.py", "*/app/__init__.py")),
          "the app package and helper paths are checked paths", res["checked_paths"])
    bare = R.plan(desc([fast]))
    check("public_route.py" in rows(bare) and any("move it into your app package" in n for n in bare["notes"]),
          "no app package seen: the helper goes to the project root with a note to move it", bare["notes"])
    plain = R.plan(desc([{"path": "requirements.txt", "content": "flask\n"}]))
    check(not any(r["path"].endswith("public_route.py") for r in plain["files"]), "no FastAPI: no helper")
    check(not any(r["path"].endswith("public_route.py") for r in R.plan(desc([fast, app]), no_ci=True)["files"]),
          "--no-ci: no helper")
    mono = R.plan(desc([{"path": "backend/requirements.txt", "content": "fastapi\n"},
                        {"path": "backend/app/main.py", "sha256": "4" * 64}]))
    check("backend/app/public_route.py" in rows(mono), "a monorepo's backend/ gets backend/app/public_route.py",
          sorted(rows(mono)))
    same = R.plan(desc([fast, app, {"path": "app/public_route.py", "content": template.decode("utf-8")}]))
    check(rows(same).get("app/public_route.py", {}).get("action") == "same", "the unedited helper is same")
    own = R.plan(desc([fast, app, {"path": "app/public_route.py", "sha256": "5" * 64}]))
    check("app/public_route.py" not in rows(own) and own["counts"]["conflict"] == 0
          and any("own public_route helper" in n for n in own["notes"]),
          "a repository's own helper is kept: no row, no conflict, a note", own["notes"])
    legacy = R.plan(desc([fast, app, {"path": "tests/security/eg_security_config.py", "content":
                                      'PUBLIC_ROUTES = {("GET", "/health"): "probe"}\n'}]))
    check(any("PUBLIC_ROUTES" in n and "DEPRECATED_PUBLIC_LIST_FAILS" in n for n in legacy["notes"]),
          "a repository's own security config: a note that its PUBLIC_ROUTES list warns until the flag is set",
          legacy["notes"])
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw) / "svc"
        (root / "app").mkdir(parents=True)
        (root / "app" / "main.py").write_text("app = None\n", encoding="utf-8")
        (root / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
        written, skipped = R.apply(R.plan(R.describe(root, EG)), root)
        target = root / "app" / "public_route.py"
        check(target.is_file() and target.read_bytes() == template and not skipped,
              "describe and apply write app/public_route.py byte for byte", (written, skipped))
        target.write_text(template.decode("utf-8") + "# ours\n", encoding="utf-8")
        again = R.plan(R.describe(root, EG))
        check("app/public_route.py" not in rows(again) and again["counts"]["conflict"] == 0,
              "after the repository edits it, a new setup keeps it untouched", again["counts"])


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_client_registry()
    test_public_route_helper()
    test_monorepo()
    test_node_project()
    test_worktree_hooks()
    test_pointer_block()
    test_hooks()
    test_ci()
    test_description_problems()
    test_apply_and_describe()
    test_crlf_checkout()
    test_setup_manifest()
    test_settings_and_ci_refresh()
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
