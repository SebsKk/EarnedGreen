"""Write promotion/manifest.json for the 0.7.9 hotfix candidate: each payload file with the sha256 of its target in
the committed tree (LF bytes, read with git show HEAD:<path>, so a CRLF working copy cannot change the record) and
the sha256 of the payload file.

    python -B build_manifest.py <minimum passed from evidence/release-evals.json>"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
ROOT = PKG.parents[2]
FILES = (".github/workflows/eg-required.yml", "awbp/templates/ci/eg-required.yml", "awbp/secret_scan.py",
         "awbp/pre_submit_gate.py", "awbp/tests/test_ci_templates.py", "awbp/tests/test_secret_scan.py",
         "Runtime/stable/manifest.json", "Runtime/stable/release-notes/0.7.9.md")


def head_sha(rel):
    done = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True)
    return hashlib.sha256(done.stdout).hexdigest() if done.returncode == 0 else None


rows = [{"source": f"promotion/payload/{rel}", "target": rel, "before_sha256": head_sha(rel),
         "after_sha256": hashlib.sha256((PKG / "promotion/payload" / rel).read_bytes()).hexdigest()} for rel in FILES]
manifest = {"schema_version": 1, "candidate_id": PKG.name, "release": "0.7.9", "status": "awaiting-approval",
            "stable_manifest_before_sha256": head_sha("Runtime/stable/manifest.json"),
            "required_evals": [{"report": "evidence/release-evals.json", "minimum_passed": int(sys.argv[1]),
                                "maximum_failed": 0}],
            "files": rows}
(PKG / "promotion/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(manifest, indent=2))
