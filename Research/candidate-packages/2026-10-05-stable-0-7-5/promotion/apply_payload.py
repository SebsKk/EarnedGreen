"""(Copied unchanged from the 0.7.4 package for 0.7.5.) Copy this candidate's payload over a SCRATCH copy of the repository (never the live one).

    python -B promotion/apply_payload.py <scratch-copy-root>

Refuses a target that is the repository holding this candidate, and refuses when a
target file's hash is not the before_sha256 recorded by build_manifest.py (when the
promotion manifest exists; null means the file must not exist yet), so a copy taken from a different state is not evaluated.
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LIVE = HERE.parents[3]


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest().upper() if p.is_file() else None


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    if target == LIVE.resolve():
        raise SystemExit("refusing to apply the payload to the live repository; promotion is the owner's step")
    pm = HERE / "manifest.json"
    files = json.loads(pm.read_text(encoding="utf-8"))["files"] if pm.exists() else None
    payload = HERE / "payload"
    for src in sorted(p for p in payload.rglob("*") if p.is_file()):
        rel = src.relative_to(payload).as_posix()
        dst = target / rel
        if files is not None:
            entry = next(f for f in files if f["target"] == rel)
            if sha(dst) != entry["before_sha256"]:
                raise SystemExit(f"{rel}: scratch copy differs from before_sha256; take a fresh copy")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print("applied", rel)
