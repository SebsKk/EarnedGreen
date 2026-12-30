#!/usr/bin/env python3
"""Run the G3 and G11 checks read only over the last 30 days of each local company repository.

For each repository folder next to Earned Green that is a git clone with commits in the window: the base is the
last commit before the window (git rev-list -1 --before=<days>.days HEAD), and both CLIs run with --diff <base>
--json from Earned Green's awbp/. Nothing is written into any repository: the CLIs read git objects and files only.
G3 uses the repository's own client registry when it has one, else an optional hand list given with --registry (a
file outside every repository; its names never enter this script or its output, which shows counts, paths, lines
and kinds only). G11 asks the public PyPI and npm registries (free GETs) unless --offline.

    python -B measure-real-repos.py [--days 30] [--registry FILE] [--offline] [--out FILE] [--awbp DIR]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
EG = Path(__file__).resolve().parents[4]
REPOS = EG.parent
AWBP = EG / "awbp"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stdout.strip() if done.returncode == 0 else ""


def run_json(cmd: list[str], cwd: Path) -> tuple[int, dict]:
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError:
        return done.returncode, {"verdict": "ERROR", "reason": (done.stdout + done.stderr)[-400:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--registry", help="a client hand list outside every repository (names never printed)")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--awbp", help="the awbp folder whose CLIs run (default: this checkout's); a frozen copy measures a before")
    args = ap.parse_args()
    awbp = Path(args.awbp).resolve() if args.awbp else AWBP
    rows = []
    for repo in sorted(p for p in REPOS.iterdir() if (p / ".git").exists() and p != EG):
        base = git(repo, "rev-list", "-1", f"--before={args.days}.days", "HEAD")
        commits = git(repo, "rev-list", "--count", f"--since={args.days}.days", "HEAD")
        if commits in ("", "0"):
            continue
        if not base:            # the repository is younger than the window: its whole history is the change
            base = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
        g3_cmd = [sys.executable, "-B", str(awbp / "client_identifiers.py"), "--root", str(repo), "--diff", base, "--json",
                  "--mode", "warn"]
        own = any((repo / p).is_file() for p in (".earned-green/client-registry.json", ".agentic/client-registry.json"))
        if args.registry and not own:
            g3_cmd += ["--registry", args.registry]
        code3, g3 = run_json(g3_cmd, repo)
        g11_cmd = [sys.executable, "-B", str(awbp / "dependency_names.py"), "--root", str(repo), "--diff", base, "--json"]
        if args.offline:
            g11_cmd.append("--offline")
        code11, g11 = run_json(g11_cmd, repo)
        findings3 = g3.get("warnings", []) + g3.get("blocking", [])
        by_kind: dict[str, int] = {}
        for row in findings3:
            by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + 1
        rows.append({
            "repo": repo.name, "commits": int(commits), "base": base[:12],
            "g3": {"exit": code3, "verdict": g3.get("verdict"), "files_checked": g3.get("files_checked"),
                   "left_out": g3.get("files_left_out"), "registry": "own" if own else ("hand list" if args.registry
                                                                                       else "none"),
                   "by_kind": by_kind,
                   "findings": [{"path": r["path"], "line": r["line"], "kind": r["kind"],
                                 "value": r["value"] if r["kind"] != "listed-client" else "(listed name)",
                                 "comment": r["comment"]} for r in findings3],
                   "problems": g3.get("problems"), "reason": g3.get("reason"),
                   "not_read": g3.get("not_read"), "unparsed": g3.get("unparsed"), "inventory": g3.get("inventory")},
            "g11": {"exit": code11, "verdict": g11.get("verdict"), "manifests": g11.get("manifests"),
                    "findings": [{"path": r["path"], "line": r["line"], "name": r["name"], "outcome": r["outcome"],
                                  "why": r["why"][:200]} for r in g11.get("findings", [])],
                    "problems": g11.get("problems"), "reason": g11.get("reason"),
                    "not_checked": g11.get("not_checked")}})
        print(f"{repo.name:28} commits={commits:>4}  G3 {g3.get('verdict')} {by_kind}  "
              f"G11 {g11.get('verdict')} added={len(g11.get('findings', []))} "
              f"{[(r['name'], r['outcome']) for r in g11.get('findings', []) if r['outcome'] != 'ok'][:6]}")
    if args.out:
        text = json.dumps(rows, indent=2)
        # The hand list lives outside every repository and the repositories sit in this machine's folders:
        # a kept record names neither (test_org_machine_agnostic scans every shipped file).
        for path, mark in ((args.registry, "<hand list>"), (str(REPOS), "<repos>")):
            if path:
                for form in {str(Path(path).resolve()), str(Path(path).resolve()).replace("\\", "/"), path}:
                    text = text.replace(json.dumps(form)[1:-1], mark).replace(form, mark)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
