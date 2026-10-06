"""Bring a SCRATCH payload copy up to a rebuilt payload: copy every payload file whose bytes differ there.

    python -B promotion/refresh_payload_copy.py <scratch-payload-copy>

Used once in this run: after the battery started, two payload files changed (the notes, from their provisional text
to the final one, and Evals/test-security-hooks.ps1, whose new client identifier case expected the wrong exit). The
script prints each file it replaced; the evals that read those files were then rerun on the payload copy
(the security hooks eval, the knowledge check, doctor, and the two awbp suites that read the eval file), and their
results replace the battery's rows. Refuses the live repository and any path outside build_payload.TARGETS.
"""
import hashlib
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LIVE = HERE.parents[3]
sys.path.insert(0, str(HERE))
from build_payload import TARGETS  # noqa: E402

if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    if target == LIVE.resolve() or LIVE.resolve() in target.parents:
        raise SystemExit("a scratch copy only")
    for rel in TARGETS:
        src, dst = HERE / "payload" / rel, target / rel
        if not dst.exists() or hashlib.sha256(src.read_bytes()).digest() != hashlib.sha256(dst.read_bytes()).digest():
            shutil.copyfile(src, dst)
            print("replaced", rel)
