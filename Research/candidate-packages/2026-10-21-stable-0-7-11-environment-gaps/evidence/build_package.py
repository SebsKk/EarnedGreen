"""Build the 0.7.11 candidate's payload and promotion/manifest.json.

    python -B build_package.py payload                  copy every changed file from the working tree into the payload
    python -B build_package.py stable-manifest          write the payload's Runtime/stable/manifest.json from HEAD's
    python -B build_package.py manifest <minimum passed> write promotion/manifest.json

The feature is uncommitted in the owner's working tree (git is the owner's; nothing here commits). The payload copies
each changed file's bytes from the working tree, refusing any file with a CR, so the payload is the LF bytes git
would commit. The release notes are written into the payload by hand; the stable manifest is HEAD's bytes with the
0.7.11 fields. The manifest records each target's sha256 in the committed tree of HEAD (LF bytes, null for a new
file) and the sha256 of the payload file, as 0.7.10 did. The promotion therefore runs where the targets hold HEAD's
LF bytes: a fresh LF clone of HEAD (core.autocrlf=false) with this package copied in, never the working tree, whose
targets already hold the new bytes (and whose stable manifest git checked out with CRLF)."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
ROOT = PKG.parents[2]
FROM_TREE = ("awbp/templates/ci/eg_environment_gaps.py", "awbp/templates/ci/eg_known_failures.py", "awbp/repo_setup.py",
             "awbp/tests/test_environment_gaps.py", "awbp/tests/test_ratchet.py",
             "Knowledge/data/cards/tool-repo-setup.json")
RELEASE = ("Runtime/stable/manifest.json", "Runtime/stable/release-notes/0.7.11.md")

WHAT = ("The known failing tests plugin (.earned-green/ci/eg_known_failures.py) gets an environment gap rule, shipped "
        "by setup next to it as .earned-green/ci/eg_environment_gaps.py. A test file pytest cannot import only because "
        "a dependency the project declares is not installed where the tests run is reported as not run (a skipped "
        "collection naming the file, the dependency and the declaring file) instead of a collection error that stops "
        "the run. It counts only when the exception is exactly a ModuleNotFoundError with nothing chained, the top "
        "level module cannot be found, it is not the project's own code, and it equals (PEP 503) a distribution the "
        "project declares (PEP 508, markers evaluated, constraints not declarations) that is not installed. With a "
        "base commit (EG_BASE or the GitHub event) every not run file that existed at the base is collected on the "
        "base, exported from raw git objects into a temporary folder; a file that collected tests there fails the "
        "run as coverage lost, by its path. A base that cannot be used, a file the base collection did not reach and "
        "a base collection that imported head code all count as lost. EG_ENVIRONMENT_GAPS=off turns the rule off.")
NOT_CLAIMED = ("A delete plus an unrelated add is test integrity's (G2), not lost coverage. Editable installs are "
               "detected only by import origin after the base collection. There is no import name map (bs4 for "
               "beautifulsoup4 stays a failure with a hint). Errors pytest raises before the plugin loads (conftest "
               "imports, unreadable setup.cfg) stop the run as before. The base check compares collection, not "
               "execution. Measured on Python 3.11 with one pytest and pluggy, timed on FabrikamAirflow only.")


def git_bytes(ref, rel):
    done = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True)
    return done.stdout if done.returncode == 0 else None


def payload(*_):
    for rel in FROM_TREE:
        data = (ROOT / rel).read_bytes()
        assert b"\r" not in data, f"{rel} has a CR: the payload must be the LF bytes git commits"
        target = PKG / "promotion" / "payload" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print("payload", rel, len(data), hashlib.sha256(data).hexdigest())


def stable_manifest(*_):
    text = git_bytes("HEAD", "Runtime/stable/manifest.json").decode("utf-8")
    assert "\r" not in text
    data = json.loads(text)
    assert data["release"] == "0.7.10", data["release"]
    edits = [
        ('"release": "0.7.10",', '"release": "0.7.11",'),
        ('"promoted_at": "see Runtime/releases/0.7.10/promotion-record.json",',
         '"promoted_at": "see Runtime/releases/0.7.11/promotion-record.json",'),
        ('approver and time in Runtime/releases/0.7.10/promotion-record.json"',
         'approver and time in Runtime/releases/0.7.11/promotion-record.json"'),
        ('  "release_notes": {\n    "0.7.10":',
         '  "release_notes": {\n    "0.7.11": "Runtime/stable/release-notes/0.7.11.md",\n    "0.7.10":'),
    ]
    for old, new in edits:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    block = json.dumps({"what_changes": WHAT, "not_claimed": NOT_CLAIMED,
                        "release_notes": "Runtime/stable/release-notes/0.7.11.md"}, indent=2, ensure_ascii=False)
    block = "\n".join("  " + line if i else line for i, line in enumerate(block.splitlines()))
    body = text.rstrip()
    assert body.endswith("}")
    text = body[:-1].rstrip() + ',\n  "release_0_7_11": ' + block + "\n}\n"
    parsed = json.loads(text)
    assert parsed["release"] == "0.7.11" and "release_0_7_11" in parsed
    old = json.loads(git_bytes("HEAD", "Runtime/stable/manifest.json"))
    changed = sorted(k for k in set(parsed) | set(old) if parsed.get(k) != old.get(k))
    assert changed == ["promoted_at", "promoted_by", "release", "release_0_7_11", "release_notes"], changed
    out = PKG / "promotion/payload/Runtime/stable/manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.encode("utf-8"))
    print("stable manifest", changed)


def manifest(minimum):
    rows = []
    for rel in FROM_TREE + RELEASE:
        before = git_bytes("HEAD", rel)
        source = PKG / "promotion/payload" / rel
        assert b"\r" not in source.read_bytes(), rel
        rows.append({"source": f"promotion/payload/{rel}", "target": rel,
                     "before_sha256": hashlib.sha256(before).hexdigest() if before is not None else None,
                     "after_sha256": hashlib.sha256(source.read_bytes()).hexdigest()})
    data = {"schema_version": 1, "candidate_id": PKG.name, "release": "0.7.11", "status": "awaiting-approval",
            "stable_manifest_before_sha256": hashlib.sha256(git_bytes("HEAD", "Runtime/stable/manifest.json")).hexdigest(),
            "required_evals": [{"report": "evidence/release-evals.json", "minimum_passed": int(minimum),
                                "maximum_failed": 0}],
            "files": rows}
    (PKG / "promotion/manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    {"payload": payload, "stable-manifest": stable_manifest, "manifest": manifest}[sys.argv[1]](*sys.argv[2:])
