#!/usr/bin/env python3
"""Regression tests for the consumers of the secret-free baseline snapshot.

issue-awbp-snapshot-copies-secrets was fixed by leaving .env files and git-ignored
files out of .agentic/baseline-workspace. Three consumers still assumed the old
full copy:

  A. necessity_probe.changed_files walked every workspace file, so every
     git-ignored file and every .env (absent from the baseline now) looked like
     a file the agent had added.
  B. a differential check runs the BEFORE code inside the baseline copy; a
     command that needs .env failed there, so an unchanged repo failed the check.
  C. awbp adversary copied the whole workspace, .env included, into
     .agentic/adversary-scratch, where it stayed.

Run: python -B awbp/tests/test_fix_snapshot_consumers.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.dont_write_bytecode = True

import harness_checks  # noqa: E402
import necessity_probe  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASS if ok else FAIL).append(name + (f" - {detail}" if detail and not ok else ""))


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def make_repo(root: Path) -> Path:
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    (repo / ".gitignore").write_text("build/\n.env\n", encoding="utf-8")
    (repo / "app.py").write_text(
        "from pathlib import Path\n"
        "print('greeting=' + Path('.env').read_text(encoding='utf-8').strip().split('=')[1])\n",
        encoding="utf-8")
    (repo / ".env").write_text("GREETING=hello\n", encoding="utf-8")
    (repo / "build").mkdir()
    (repo / "build" / "out.txt").write_text("generated\n", encoding="utf-8")
    git(repo, "add", ".gitignore", "app.py")
    git(repo, "commit", "-q", "-m", "init")
    return repo


def snapshot(repo: Path) -> Path:
    dest = repo / ".agentic" / "baseline-workspace"
    harness_checks.snapshot_baseline(repo, dest)
    return dest


def test_probe_changed_files(root: Path) -> None:
    repo = make_repo(root)
    base = snapshot(repo)
    check("A: the baseline snapshot holds no .env (the original fix)", not (base / ".env").exists())
    changed = necessity_probe.changed_files(base, repo)
    check("A: an unchanged repo has no changed files for the probe", changed == [], str(changed))
    (repo / "app.py").write_text((repo / "app.py").read_text(encoding="utf-8") + "# edit\n", encoding="utf-8")
    changed = necessity_probe.changed_files(base, repo)
    check("A: a real edit is still found", changed == ["app.py"], str(changed))


def test_differential_needs_env(root: Path) -> None:
    repo = make_repo(root)
    base = snapshot(repo)
    row = {"id": "diff-1", "kind": "differential", "command": [sys.executable, "app.py"]}
    failures = harness_checks._check_differential(row, repo, base, None)
    check("B: a differential check on unchanged code that reads .env passes", failures == [], json.dumps(failures)[:300])
    check("B: the baseline copy holds no .env after the check", not (base / ".env").exists())


def test_adversary_leaves_no_secret(root: Path) -> None:
    import check_adversary
    repo = make_repo(root)
    base = snapshot(repo)
    scratch = repo / ".agentic" / "adversary-scratch"
    suite = {"checks": [], "config": {}}
    attack = {"files": {}, "witness": {}, "witness_command": [sys.executable, "app.py"],
              "violated_requirement": "R1", "explanation": "x"}
    try:
        check_adversary.review(attack, suite, base, repo, scratch)
    except Exception as exc:  # noqa: BLE001  the verdict does not matter here, only what stays on disk
        check("C: review ran", True, repr(exc))
    left = [p.relative_to(repo).as_posix() for p in scratch.rglob(".env")] if scratch.exists() else []
    check("C: no .env is left under .agentic/adversary-scratch", left == [], str(left))


def main() -> int:
    for test in (test_probe_changed_files, test_differential_needs_env, test_adversary_leaves_no_secret):
        root = Path(tempfile.mkdtemp(prefix="eg-snapshot-consumers-"))
        try:
            test(root)
        except Exception as exc:  # noqa: BLE001
            check(f"{test.__name__} ran without crashing", False, f"{type(exc).__name__}: {exc}")
        finally:
            shutil.rmtree(root, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
