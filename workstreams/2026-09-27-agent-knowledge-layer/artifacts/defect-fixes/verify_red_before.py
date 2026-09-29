"""Independent check of the fixers' claim that every new regression test fails on the code before
its fix. For each group: copy the working tree to a temp folder, put back the HEAD (last commit)
version of every file the group changed, and run the group's new tests there; each must FAIL. Then
run them in the real tree; each must PASS. Read-only on the repository (git show only).

  python verify_red_before.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
LOGS = Path(__file__).resolve().parent
SKIP = {".git", "node_modules", "__pycache__"}


def copy_tree(dst: Path) -> None:
    for item in REPO.iterdir():
        if item.name in SKIP:
            continue
        if item.is_dir():
            shutil.copytree(item, dst / item.name, ignore=shutil.ignore_patterns(*SKIP))
        else:
            shutil.copy2(item, dst / item.name)


def run(test: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-B", str(test)], capture_output=True, text=True, timeout=900,
                       cwd=test.parent)
    tail = [l for l in p.stdout.splitlines() if "passed" in l and "failed" in l]
    return p.returncode, (tail[-1] if tail else (p.stdout + p.stderr).strip().splitlines()[-1:] or [""])[0] if tail else \
        ((p.stdout + p.stderr).strip().splitlines() or [""])[-1][:160]


results, bad = [], 0
for log in sorted(LOGS.glob("F[1-4]-*.json")):
    d = json.loads(log.read_text(encoding="utf-8-sig"))
    files = sorted({c.replace("\\", "/") for x in d["defects"] for c in x.get("files_changed", [])})
    tests = sorted({Path(x["test_file"].replace("\\", "/")).name for x in d["defects"] if x.get("test_file")})
    tmp = Path(tempfile.mkdtemp(prefix="eg-redbefore-"))
    try:
        copy_tree(tmp)
        for f in files:
            old = subprocess.run(["git", "-C", str(REPO), "show", f"HEAD:{f}"], capture_output=True)
            if old.returncode == 0:
                (tmp / f).write_bytes(old.stdout)
        for t in tests:
            before = run(tmp / "awbp" / "tests" / t)
            after = run(REPO / "awbp" / "tests" / t)
            ok = before[0] != 0 and after[0] == 0
            bad += not ok
            results.append((d["group"], t, before, after, ok))
            print(f"{'ok  ' if ok else 'FAIL'} {d['group']:16s} {t:38s} before: exit {before[0]} {before[1][:60]!r} | now: exit {after[0]} {after[1][:40]!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
print(f"{len(results) - bad}/{len(results)} tests red on the pre-fix code and green now")
