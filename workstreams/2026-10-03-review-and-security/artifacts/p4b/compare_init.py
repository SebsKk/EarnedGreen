#!/usr/bin/env python3
"""P4b: the new tools/init.ps1 (a wrapper over awbp/repo_setup.py) keeps the behaviour of the hooks builder's draft.

    python -B compare_init.py <copy> <old init.ps1> [--out report.json]

<copy> is a scratch copy of the checkout with the Stable drafts laid over it and the NEW init at tools/init.ps1
(make_copy.py). The old draft is placed beside it as tools/init_old.ps1, so both run with the same Earned Green
root. Each fixture repository is built twice (once per init) in the folder that holds the copy (so a sibling
layout is real), each init runs with the same arguments and a private HOME, and the two resulting trees are
compared byte for byte, with exit codes. The new init runs with -NoCI, since CI templates are new in P4b (they are
compared separately by the parity proof). Writes only under the folder that holds the copy.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PS = shutil.which("powershell") or shutil.which("pwsh")


def tree(root: Path) -> dict[str, str]:
    import hashlib
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def fixtures(eg_root: Path):
    """(name, builder(path), extra init args, where): where is 'work' (a folder away from the copy) or 'sibling'."""
    def empty(p):
        p.mkdir(parents=True)

    def clone(p):
        (p / ".git" / "hooks").mkdir(parents=True)
        (p / ".git" / "config").write_text("[core]\n\tbare = false\n", encoding="utf-8")

    def zero_bytes(p):
        clone(p)
        (p / "AGENTS.md").write_bytes(b"")
        (p / "CLAUDE.md").write_bytes(b"")

    def imports(p):
        clone(p)
        (p / "AGENTS.md").write_bytes(b"# agents\n")
        (p / "CLAUDE.md").write_bytes(b"# claude\r\n  @AGENTS.md  \r\n")

    def mixed_endings(p):
        clone(p)
        (p / "AGENTS.md").write_bytes(b"# rules\nkeep LF\n")
        (p / "CLAUDE.md").write_bytes(b"# claude\r\nkeep CRLF\r\n")

    def mention_only(p):
        clone(p)
        (p / "CLAUDE.md").write_bytes(b"Read @AGENTS.md first.\n")

    def stale_block(p):
        clone(p)
        (p / "AGENTS.md").write_bytes(b"top\n\n<!-- AGENTIC-WORK:BEGIN -->\nold block\n<!-- AGENTIC-WORK:END -->\n\nbottom\n")

    def bom(p):
        clone(p)
        (p / "AGENTS.md").write_bytes(b"\xef\xbb\xbf# with bom\r\n")

    def own_settings(p):
        clone(p)
        (p / ".claude").mkdir()
        (p / ".claude" / "settings.json").write_text('{"hooks": {}}\n', encoding="utf-8")

    def foreign_pre_push(p):
        clone(p)
        (p / ".git" / "hooks" / "pre-push").write_bytes(b"#!/bin/sh\nexit 0\n")

    def old_eg_pre_push(p):
        clone(p)
        (p / ".git" / "hooks" / "pre-push").write_bytes(b"#!/bin/sh\n# earned-green-pre-push v0\nexit 0\n")

    def hooks_path(p):
        clone(p)
        (p / ".git" / "config").write_text("[core]\r\n\thooksPath = .husky\r\n", encoding="utf-8")

    def worktree(p):
        main = p.parent / (p.name + "-main")
        (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
        (main / ".git" / "hooks").mkdir(parents=True)
        (main / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (main / ".git" / "worktrees" / "wt" / "commondir").write_text("../..\n", encoding="utf-8")
        p.mkdir(parents=True)
        (p / ".git").write_text(f"gitdir: {(main / '.git' / 'worktrees' / 'wt').as_posix()}\n", encoding="utf-8")

    def stale_hook_file(p):
        clone(p)
        (p / "Claude" / "hooks").mkdir(parents=True)
        (p / "Claude" / "hooks" / "protect-files.ps1").write_text("# an old copy\n", encoding="utf-8")

    return [
        ("empty-folder", empty, [], "work"),
        ("empty-clone", clone, [], "work"),
        ("zero-byte-files", zero_bytes, [], "work"),
        ("claude-imports-agents", imports, [], "work"),
        ("mixed-line-endings", mixed_endings, [], "work"),
        ("claude-mentions-only", mention_only, [], "work"),
        ("stale-block-refreshed", stale_block, [], "work"),
        ("agents-with-bom", bom, [], "work"),
        ("own-settings-default", own_settings, [], "work"),
        ("own-settings-install-hooks", own_settings, ["-InstallHooks"], "work"),
        ("own-settings-no-hooks", own_settings, ["-NoHooks"], "work"),
        ("no-hooks", clone, ["-NoHooks"], "work"),
        ("install-hooks-clean", clone, ["-InstallHooks"], "work"),
        ("foreign-pre-push-kept", foreign_pre_push, [], "work"),
        ("old-eg-pre-push-replaced", old_eg_pre_push, [], "work"),
        ("hooks-path-manager", hooks_path, [], "work"),
        ("worktree-common-hooks", worktree, [], "work"),
        ("stale-hook-file-refreshed", stale_hook_file, [], "work"),
        ("sibling-layout", clone, [], "sibling"),
        ("whatif-writes-nothing", mixed_endings, ["-WhatIf"], "work"),
        ("no-hooks-and-install-hooks", clone, ["-NoHooks", "-InstallHooks"], "work"),
    ]


def run_init(script: Path, target: Path, extra: list[str], home: Path, global_: bool = False):
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1")
    args = [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    args += ["-Global"] if global_ else ["-TargetRepo", str(target)]
    r = subprocess.run(args + extra, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                       timeout=300, cwd=str(home))
    return r.returncode, r.stdout, r.stderr


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("copy")
    ap.add_argument("old_init")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    copy = Path(a.copy).resolve()
    shutil.copyfile(a.old_init, copy / "tools" / "init_old.ps1")
    base = copy.parent / "cmp"
    if base.exists():
        shutil.rmtree(base)
    rows = []
    for name, build, extra, where in fixtures(copy):
        result = {"fixture": name, "args": extra}
        trees = {}
        for label, script, more in (("old", copy / "tools" / "init_old.ps1", []),
                                    ("new", copy / "tools" / "init.ps1", ["-NoCI"])):
            root = (copy.parent if where == "sibling" else base / label) / f"{name}-{label}"
            if root.exists():
                shutil.rmtree(root)
            home = base / f"home-{label}-{name}"
            home.mkdir(parents=True)
            build(root)
            code, out, err = run_init(script, root, extra + more, home)
            snap = tree(root)
            snap.pop(".git", None)          # a worktree's .git file names its own fixture folder; init never writes it
            main_git = root.parent / (root.name + "-main")
            if main_git.exists():
                snap.update({"<main>/" + k: v for k, v in tree(main_git).items()})
            trees[label] = snap
            result[label] = {"exit": code, "stdout": out[-600:], "stderr": err[-600:]}
            if where == "sibling":
                pointer = (root / "AGENTS.md").read_text(encoding="utf-8") if (root / "AGENTS.md").exists() else ""
                result[label]["sibling_reference"] = f"../{copy.name}/Runtime" in pointer
                shutil.rmtree(root)
                if main_git.exists():
                    shutil.rmtree(main_git)
        same_tree = trees["old"] == trees["new"]
        same_exit = (result["old"]["exit"] == 0) == (result["new"]["exit"] == 0)
        result["same_tree"] = same_tree
        result["same_exit"] = same_exit
        if not same_tree:
            result["differs"] = sorted(set(trees["old"].items()) ^ set(trees["new"].items()))[:20]
        rows.append(result)
        print(f"{'SAME' if same_tree and same_exit else 'DIFF'}  {name}  exit old {result['old']['exit']} new "
              f"{result['new']['exit']}")
    # -Global, with a private home each
    trees = {}
    for label, script in (("old", copy / "tools" / "init_old.ps1"), ("new", copy / "tools" / "init.ps1")):
        home = base / f"global-home-{label}"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "CLAUDE.md").write_bytes(b"# my global rules\r\n")
        code, out, err = run_init(script, home, [], home, global_=True)
        trees[label] = (code == 0, tree(home))
    rows.append({"fixture": "global-pointers", "same_tree": trees["old"] == trees["new"], "same_exit": True})
    print(f"{'SAME' if trees['old'] == trees['new'] else 'DIFF'}  global-pointers")
    same = sum(1 for r in rows if r["same_tree"] and r["same_exit"])
    print(f"{same} of {len(rows)} fixtures give the same files and the same success or failure")
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1), encoding="utf-8", newline="\n")
    return 0 if same == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
