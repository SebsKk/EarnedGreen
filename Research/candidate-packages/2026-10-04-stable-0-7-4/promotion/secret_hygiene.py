"""EV-SECRET-HYGIENE: the new Evals/tools/check-secret-hygiene.ps1 on the payload copy, with and without the allowlist.

    python -B promotion/secret_hygiene.py <base-copy> <payload-copy> <battery-dir>

The script lists files with git ls-files --cached --others --exclude-standard, and a scratch copy has no .git. So
each copy gets an empty git repository OUTSIDE it (<battery-dir>/git-<label>, git init --bare) and the scan runs
with GIT_DIR pointing there and GIT_WORK_TREE at the copy: git then lists every file .gitignore does not exclude, and
nothing is written into the copy. Every child process is sandboxed (sandbox.env_for). Runs:

  payload, default allowlist   the payload copy's script finds Evals/tools/secret-allowlist.json (the copy has no
                               .agentic/secret-allowlist.json) and must exit 0 with no finding and no problem
  payload, no allowlist        -Allowlist <a path that does not exist>: the findings must be exactly the allowlist's
                               entries (path and fingerprint), so the allowlist is seen doing the work
  base, shipped script         the 0.7.3 script on the base copy, recorded for comparison (informational)

Writes <battery-dir>/secret-hygiene-*.json and prints one JSON summary.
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


def git_env(key: str, gitdir: Path, worktree: Path) -> dict:
    e = sandbox.env_for(key)
    e.update({"GIT_DIR": str(gitdir), "GIT_WORK_TREE": str(worktree)})
    return e


def scan(copy: Path, label: str, out: Path, gitdir: Path, extra: list[str]) -> dict:
    p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(copy / "Evals" / "tools" / "check-secret-hygiene.ps1"), "-Root", str(copy)] + extra,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200,
                       env=git_env("sh" + label[0], gitdir, copy), stdin=subprocess.DEVNULL, cwd=str(copy))
    (out / f"secret-hygiene-{label}.json").write_text(p.stdout + ("\n--- stderr ---\n" + p.stderr if p.stderr.strip() else ""),
                                                     encoding="utf-8")
    try:
        report = json.loads(p.stdout)
    except ValueError:
        report = {"unparsed": p.stdout[-400:] + p.stderr[-400:]}
    report["exit"] = p.returncode
    return report


if __name__ == "__main__":
    base, payload, out = (Path(x).resolve() for x in sys.argv[1:4])
    summary = {}
    for label, copy in (("base", base), ("payload", payload)):
        gitdir = out / f"git-{label}"
        if not gitdir.exists():
            subprocess.run(["git", "init", "--bare", "-q", str(gitdir)], check=True, env=sandbox.env_for("gi"))
    summary["payload-allowlist"] = scan(payload, "payload-allowlist", out, out / "git-payload", [])
    summary["payload-no-allowlist"] = scan(payload, "payload-no-allowlist", out, out / "git-payload",
                                           ["-Allowlist", str(out / "no-such-allowlist.json")])
    summary["base-shipped"] = scan(base, "base-shipped", out, out / "git-base", [])
    allow = json.loads((payload / "Evals/tools/secret-allowlist.json").read_text(encoding="utf-8"))["entries"]
    want = sorted((e["path"], e["fingerprint"]) for e in allow)
    got = sorted((f["path"], f["fingerprint"]) for f in summary["payload-no-allowlist"].get("findings", []))
    summary["allowlist_entries"] = len(want)
    summary["no_allowlist_findings_equal_entries"] = got == want
    summary["no_allowlist_extra"] = sorted(set(got) - set(want))
    summary["no_allowlist_missing"] = sorted(set(want) - set(got))
    (out / "secret-hygiene-summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: ({kk: v[kk] for kk in ("exit", "cases", "passed", "failed", "reason") if kk in v}
                          if isinstance(v, dict) else v) for k, v in summary.items()}, indent=1))
