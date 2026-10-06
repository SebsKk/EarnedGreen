"""EV-SECRET-HYGIENE (0.7.5): the promoted Evals/tools/check-secret-hygiene.ps1 reads value_check as
awbp/secret_scan.py does (findings-ledger.md F-080), so its findings equal the Python scan's on the same files.

    python -B promotion/secret_hygiene.py <base-copy> <payload-copy> <battery-dir>

Both scripts list files with git, and a scratch copy has no .git, so each copy gets an empty git repository OUTSIDE it
(<battery-dir>/git-<label>, git init --bare) and every scan runs with GIT_DIR there and GIT_WORK_TREE at the copy:
git then lists every file .gitignore does not exclude, and nothing is written into the copy. Every child process is
sandboxed (sandbox.env_for). Runs, each with the shipped allowlist Evals/tools/secret-allowlist.json:

  payload  the 0.7.5 script on the payload copy
  base     the 0.7.4 script on the base copy (the same files: only Stable files and one new test differ)
  python   python -B awbp/secret_scan.py --files --only secrets --json on the payload copy (the reference twin)

and compares findings as (path, line, pattern, fingerprint). Writes <battery-dir>/secret-hygiene-*.json and
<battery-dir>/secret-hygiene-summary.json, prints a JSON summary.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sandbox  # noqa: E402

ALLOW = "Evals/tools/secret-allowlist.json"


def git_env(key: str, gitdir: Path, worktree: Path) -> dict:
    e = sandbox.env_for(key)
    e.update({"GIT_DIR": str(gitdir), "GIT_WORK_TREE": str(worktree)})
    return e


def parse(text: str) -> dict:
    try:
        return json.loads(text.lstrip("﻿"))
    except ValueError:
        return {"unparsed": text[-600:]}


def ps_scan(copy: Path, label: str, out: Path, gitdir: Path) -> dict:
    p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(copy / "Evals" / "tools" / "check-secret-hygiene.ps1"), "-Root", str(copy),
                        "-Allowlist", str(copy / ALLOW)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
                       env=git_env("sh" + label[0], gitdir, copy), stdin=subprocess.DEVNULL, cwd=str(copy))
    (out / f"secret-hygiene-{label}.json").write_text(p.stdout + ("\n--- stderr ---\n" + p.stderr if p.stderr.strip() else ""),
                                                     encoding="utf-8")
    report = parse(p.stdout)
    report["exit"] = p.returncode
    return report


def py_scan(copy: Path, out: Path, gitdir: Path) -> dict:
    p = subprocess.run([sys.executable, "-B", str(copy / "awbp" / "secret_scan.py"), "--root", str(copy), "--files",
                        "--only", "secrets", "--allowlist", str(copy / ALLOW), "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
                       env=git_env("shy", gitdir, copy), stdin=subprocess.DEVNULL, cwd=str(copy))
    (out / "secret-hygiene-python.json").write_text(p.stdout + ("\n--- stderr ---\n" + p.stderr if p.stderr.strip() else ""),
                                                   encoding="utf-8")
    report = parse(p.stdout)
    report["exit"] = p.returncode
    return report


def keys(rows: list[dict]) -> set[tuple]:
    return {(r["path"], r["line"], r["pattern"], r["fingerprint"]) for r in rows}


if __name__ == "__main__":
    base, payload, out = (Path(x).resolve() for x in sys.argv[1:4])
    for label in ("base", "payload"):
        gitdir = out / f"git-{label}"
        if not gitdir.exists():
            subprocess.run(["git", "init", "--bare", "-q", str(gitdir)], check=True, env=sandbox.env_for("gi"))
    runs = {"payload": ps_scan(payload, "payload", out, out / "git-payload"),
            "base": ps_scan(base, "base", out, out / "git-base"),
            "python": py_scan(payload, out, out / "git-payload")}
    fp, fb = keys(runs["payload"].get("findings", [])), keys(runs["base"].get("findings", []))
    py = keys(runs["python"].get("blocking", []) + runs["python"].get("warnings", []))
    secret_patterns = {r["pattern"] for r in runs["python"].get("blocking", []) + runs["python"].get("warnings", [])}
    summary = {
        "runs": {k: {kk: v.get(kk) for kk in ("exit", "cases", "passed", "failed", "reason", "schema_version",
                                              "pattern_file", "files_scanned", "verdict") if kk in v}
                 for k, v in runs.items()},
        "payload_findings": len(fp), "base_findings": len(fb), "python_findings": len(py),
        "payload_equals_python": fp == py,
        "payload_only": sorted(fp - py)[:20], "python_only": sorted(py - fp)[:20],
        "payload_subset_of_base": fp <= fb,
        "base_only_over_reports": len(fb - fp),
        "base_only_by_pattern": {pat: sum(1 for r in fb - fp if r[2] == pat) for pat in sorted({r[2] for r in fb - fp})},
        "remaining_by_pattern": {pat: sum(1 for r in fp if r[2] == pat) for pat in sorted({r[2] for r in fp})},
        "remaining_by_file": {path: sum(1 for r in fp if r[0] == path) for path in sorted({r[0] for r in fp})},
        "python_patterns": sorted(secret_patterns),
        "finding_keys_payload": sorted({k for r in runs["payload"].get("findings", []) for k in r}),
    }
    (out / "secret-hygiene-summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("remaining_by_file",)}, indent=1))
