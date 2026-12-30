"""(Copied unchanged from the 0.7.4 package for 0.7.5.) Take the two scratch copies of the whole repository at the same moment.

    python -B promotion/take_copies.py <scratch-folder>

Copies the live repository once to <scratch>/cb (base), without .git and without the sealed and graded eval
sets (workstreams/*/artifacts/sealed and graded), then copies cb to <scratch>/cp (payload), so both hold the
same state. Refuses a scratch folder inside the repository or one that already holds cb or cp. Then apply
the payload to cp only (apply_payload.py) and the non-Stable test edits to cp only (apply_nonstable.py).
"""
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LIVE = HERE.parents[3].resolve()


def ignore(folder: str, names: list[str]) -> set[str]:
    skip = set()
    for n in names:
        if n == ".git" and Path(folder).resolve() == LIVE:
            skip.add(n)
        elif n in ("sealed", "graded") and Path(folder).name == "artifacts":
            skip.add(n)
    return skip


if __name__ == "__main__":
    s = Path(sys.argv[1]).resolve()
    if s == LIVE or LIVE in s.parents or s.parent == s:
        raise SystemExit(f"refusing scratch folder {s}")
    cb, cp = s / "cb", s / "cp"
    if cb.exists() or cp.exists():
        raise SystemExit("cb or cp already exists; delete them by exact path first")
    shutil.copytree(LIVE, cb, ignore=ignore, symlinks=True)
    shutil.copytree(cb, cp, symlinks=True)
    print("copied", sum(1 for p in cb.rglob("*") if p.is_file()), "files to cb and cp")
