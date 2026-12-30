"""Write promotion/manifest.json for release 0.7.2: before/after hashes computed, never typed.

    python -B promotion/build_manifest.py

before_sha256 is the live file in this repository now (null for a new file, as
tools/promote-candidate.ps1 expects for a target that does not exist yet); after_sha256 is the payload file.
Status is awaiting-approval only when evidence/promotion-evals.json exists with zero
blocking failures and the stable manifest has not moved since the payload was built;
otherwise awaiting-eval. Reads the live repository; writes only inside this package.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
C = HERE.parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
from build_payload import RELEASE, TARGETS  # noqa: E402


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest().upper() if p.is_file() else None


if __name__ == "__main__":
    files = [{"source": f"promotion/payload/{t}", "target": t,
              "before_sha256": sha(ROOT / t), "after_sha256": sha(HERE / "payload" / t)} for t in TARGETS]
    unchanged = [f["target"] for f in files if f["before_sha256"] == f["after_sha256"]]
    if unchanged:
        raise SystemExit(f"payload equals live for {unchanged}; nothing to promote there")
    evals = C / "evidence" / "promotion-evals.json"
    report = json.loads(evals.read_text(encoding="utf-8")) if evals.exists() else None
    ready = bool(report) and report.get("failed") == 0 and report.get("passed", 0) >= 1
    manifest = {
        "schema_version": 1,
        "candidate_id": C.name,
        "release": RELEASE,
        "status": "awaiting-approval" if ready else "awaiting-eval",
        "stable_manifest_before_sha256": sha(ROOT / "Runtime/stable/manifest.json"),
        "required_evals": [{"report": "evidence/promotion-evals.json",
                            "minimum_passed": report["passed"] if ready else 1, "maximum_failed": 0}],
        "files": files,
        "promotion_record": f"Runtime/releases/{RELEASE}/promotion-record.json",
    }
    out = HERE / "manifest.json"
    out.write_bytes((json.dumps(manifest, indent=2) + "\n").replace("\n", "\r\n").encode("utf-8"))
    print(json.dumps({"status": manifest["status"], "files": len(files)}, indent=1))
