"""Build the 0.7.10 candidate's payload and promotion/manifest.json.

    python -B build_package.py payload <trial commit>    copy every changed file from that commit into the payload
    python -B build_package.py manifest <minimum passed> write promotion/manifest.json

The trial commit is the branch commit the product repositories pinned (the changes in the tree). The payload copies
each file's bytes from it (git show, so the record never depends on a working copy's line endings); the two release
files are written into the payload by hand. The manifest records each target's sha256 in the committed tree of HEAD
(after the tree went back to main, LF bytes) and the sha256 of the payload file."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
ROOT = PKG.parents[2]
FROM_TRIAL = (".github/workflows/eg-required.yml", "awbp/templates/ci/eg-required.yml", "awbp/ci_findings.py",
              "awbp/eg_test_selection.py", "awbp/test_select.py", "awbp/templates/ci/eg_known_failures.py",
              "awbp/mcp_exclusions.json", "awbp/tests/test_ci_findings.py", "awbp/tests/test_test_select.py",
              "awbp/tests/test_ci_templates.py", "awbp/tests/test_shared_workflow.py",
              "Knowledge/cards/tool-eg-ci-workflow.md", "Knowledge/data/cards/tool-eg-ci-workflow.json")
RELEASE = ("Runtime/stable/manifest.json", "Runtime/stable/release-notes/0.7.10.md")


def git_bytes(ref, rel):
    done = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True)
    return done.stdout if done.returncode == 0 else None


def payload(commit):
    for rel in FROM_TRIAL:
        data = git_bytes(commit, rel)
        assert data is not None, rel
        target = PKG / "promotion" / "payload" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print("payload", rel, len(data))


def manifest(minimum):
    rows = []
    for rel in FROM_TRIAL + RELEASE:
        before = git_bytes("HEAD", rel)
        rows.append({"source": f"promotion/payload/{rel}", "target": rel,
                     "before_sha256": hashlib.sha256(before).hexdigest() if before is not None else None,
                     "after_sha256": hashlib.sha256((PKG / "promotion/payload" / rel).read_bytes()).hexdigest()})
    data = {"schema_version": 1, "candidate_id": PKG.name, "release": "0.7.10", "status": "awaiting-approval",
            "stable_manifest_before_sha256": hashlib.sha256(git_bytes("HEAD", "Runtime/stable/manifest.json")).hexdigest(),
            "required_evals": [{"report": "evidence/release-evals.json", "minimum_passed": int(minimum),
                                "maximum_failed": 0}],
            "files": rows}
    (PKG / "promotion/manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    {"payload": payload, "manifest": manifest}[sys.argv[1]](sys.argv[2])
