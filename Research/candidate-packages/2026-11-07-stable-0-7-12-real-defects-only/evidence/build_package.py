"""Build the 0.7.12 candidate's payload and promotion/manifest.json.

    python -B build_package.py payload                  copy every file the release changes, from git, into the payload
    python -B build_package.py stable-manifest          write the payload's Runtime/stable/manifest.json from main's
    python -B build_package.py knowledge <clone>        copy the rebuilt Knowledge index files from a clone into the payload
    python -B build_package.py install <clone>          copy the payload over a clone of main (its targets, nothing else)
    python -B build_package.py tree-check <clone>       prove main plus the payload is the feature commit plus the release
    python -B build_package.py manifest <minimum passed> write promotion/manifest.json

Same shape as 0.7.11, with one difference: the feature is committed on eg/real-defects-only, so the payload is read
from the commit's blobs (git show, LF bytes) and not from a working tree. FEATURE is the top of the branch and BASE is
main (Stable 0.7.11). b8d9959 and BASE hold the same tree, so the file list is exactly the diff b8d9959..FEATURE.
The manifest records each target's sha256 at BASE (null for a new file) and the sha256 of the payload file. The
promotion therefore runs where the targets hold BASE's LF bytes: a fresh LF clone of BASE with this package copied in,
never the branch, whose targets already hold the new bytes.

The release notes are written into the payload by hand. The stable manifest is BASE's bytes with the 0.7.12 fields.
REBUILT is what the release number and the new notes touch: the Knowledge index files, the claims that cover the notes
(add_release_claims.py) and two re-hashed cards. They are made on a clone with the payload installed, because knowledge
check fails otherwise and a failed knowledge check stops the bundle. SHARED_WORKFLOW_SHA is not moved here: it can only name a merged commit."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
ROOT = PKG.parents[2]
BASE = "ea526e1c4d1976085eef5032adf3401c3109d4f2"
FEATURE = "8a99e1f3523f2e60ef9bf4256e1cf0f4226b913f"
RELEASE = ("Runtime/stable/manifest.json", "Runtime/stable/release-notes/0.7.12.md")
REBUILT = ("Knowledge/INDEX.md", "Knowledge/MENU.md", "Knowledge/index.json", "Knowledge/cards/tool-eg-ci-steps.md",
           "Knowledge/data/cards/tool-eg-ci-steps.json", "Knowledge/data/cards/rule-eg-model-mapping-changes-gated.json",
           "Knowledge/data/cards/tool-promote-and-rollback.json")

WHAT = ("Earned Green stops a change only for a real defect, and a red run tells the right person. One policy file, "
        "gate-policy.json, copied to .earned-green/ci with gate_policy.py, holds one decision per check, rule and path "
        "class; anything not listed blocks, a missing policy blocks everything and a malformed one fails the step. "
        "Bandit B324 and the high-entropy-string, getenv-password-default and user-home-path rules report. "
        "password-assignment, secret-name-assignment, generic-api-key, database-url-password and env-file-secret block "
        "in production paths and report in test paths. Other SAST rules report in test paths; provider key formats and "
        "a suppression without a reason block everywhere. Test integrity judges removed tests per file, skip and xfail "
        "markers block only on a test that existed at the base, fewer assertions alone warn and a test emptied of its "
        "assertions fails, a deleted test warns when the code it tested is gone too, and suite-narrowed and "
        "config-unreadable are new blocks. The dependency audit blocks only when the change adds or moves the package. "
        "Red on base picks the runner per file; a bug fix file that could not run is NOT CHECKED. A check that could "
        "not run is one SETUP line and NOT CHECKED rows, and the job stays red. A test that is also red on the base is "
        "labelled and not charged to the author; the label never changes the verdict. Bars are read from the base: "
        "SAST, the migration check, the gitleaks config and the test integrity config. Named exemptions are read from "
        "the change and listed: .earned-green/accepted-findings.json (replaces the test-change-approved label), "
        "known-failing-tests.txt, the secret allowlist, .gitleaksignore and eg-reason on a line. The constant proof is "
        "removed from sast_gate.py. New: awbp/ci_notify.py, job eg-notify in eg-required.yml, which runs only on a red "
        "run and sends one Slack message from approved fields and keeps one open list issue per repository; "
        "eg-sweep-shared.yml, a weekday sweep per repository; the same notice for the bundle workflow; "
        ".github/eg-people.json. Callers need issues: write on the calling job and EG_SLACK_BOT_TOKEN, in the same "
        "commit as the pin. Replay of 88 real failed runs: 34 block, 8 red not charged, 9 setup, 37 no block, 0 real "
        "problems missed.")
NOT_CLAIMED = ("No automatic check can promise no false alarms: 12 of the 88 replayed runs (13.6 percent) still block "
               "with no real defect, over the 10 percent bar, kept with reasons: 6 real test removals, 4 SAST findings "
               "a line reason clears, 1 throwaway CI value cleared by its fingerprint, 1 correct install stop. Replay rows for DEPS, TESTS, gitleaks and all setup "
               "rows are modelled from the logs, not run; Earned Green's secret scan, test integrity and SAST ran on the "
               "real commits. "
               "The Verdict still shares a job with the tests. Forged green is caught by the job output forged, but the "
               "red lands on eg-notify, so it blocks only where branch protection requires eg / eg-notify too. No real "
               "Slack message has been sent: the drills ran without a token and the Slack ids are empty. The merge queue "
               "and timeout cases were not drilled on GitHub. An accepted finding covers a rule in a whole file, not a "
               "line. eg-reason lines are not on the exemption list. A static test check cannot see a return before an "
               "assertion, assert x or True, a swallowed AssertionError, a shadowing def or a marker built at run time. "
               "SHARED_WORKFLOW_SHA is not moved by this release, so setup keeps writing the old pin until a later "
               "commit. Nothing here measures product security.")


def git_bytes(ref, rel):
    done = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True)
    return done.stdout if done.returncode == 0 else None


def feature_files():
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", BASE, FEATURE], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    rows = [line.split("\t", 1) for line in out.splitlines()]
    deleted = [rel for kind, rel in rows if kind not in ("A", "M")]
    assert not deleted, f"the promotion manifest cannot express a deletion: {deleted}"
    return tuple(rel for _, rel in rows)


def payload(*_):
    for rel in feature_files():
        data = git_bytes(FEATURE, rel)
        assert data is not None and b"\r" not in data, f"{rel}: the payload must be the LF bytes git holds"
        target = PKG / "promotion" / "payload" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print("payload", len(feature_files()), "files from", FEATURE[:7])


def stable_manifest(*_):
    text = git_bytes(BASE, "Runtime/stable/manifest.json").decode("utf-8")
    assert "\r" not in text
    data = json.loads(text)
    assert data["release"] == "0.7.11", data["release"]
    edits = [
        ('"release": "0.7.11",', '"release": "0.7.12",'),
        ('"promoted_at": "see Runtime/releases/0.7.11/promotion-record.json",',
         '"promoted_at": "see Runtime/releases/0.7.12/promotion-record.json",'),
        ('approver and time in Runtime/releases/0.7.11/promotion-record.json"',
         'approver and time in Runtime/releases/0.7.12/promotion-record.json"'),
        ('  "release_notes": {\n    "0.7.11":',
         '  "release_notes": {\n    "0.7.12": "Runtime/stable/release-notes/0.7.12.md",\n    "0.7.11":'),
    ]
    for old, new in edits:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    block = json.dumps({"what_changes": WHAT, "not_claimed": NOT_CLAIMED,
                        "release_notes": "Runtime/stable/release-notes/0.7.12.md"}, indent=2, ensure_ascii=False)
    block = "\n".join("  " + line if i else line for i, line in enumerate(block.splitlines()))
    body = text.rstrip()
    assert body.endswith("}")
    text = body[:-1].rstrip() + ',\n  "release_0_7_12": ' + block + "\n}\n"
    parsed = json.loads(text)
    assert parsed["release"] == "0.7.12" and "release_0_7_12" in parsed
    changed = sorted(k for k in set(parsed) | set(data) if parsed.get(k) != data.get(k))
    assert changed == ["promoted_at", "promoted_by", "release", "release_0_7_12", "release_notes"], changed
    out = PKG / "promotion/payload/Runtime/stable/manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.encode("utf-8"))
    print("stable manifest", changed)


def listed():
    return tuple(dict.fromkeys(feature_files() + REBUILT + RELEASE))


def knowledge(clone):
    for rel in REBUILT:
        data = (Path(clone) / rel).read_bytes()
        assert b"\r" not in data, rel
        target = PKG / "promotion/payload" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print("rebuilt", rel, len(data))


def install(clone):
    done = 0
    for rel in listed():
        source = PKG / "promotion/payload" / rel
        if not source.is_file():
            continue                      # first install: a REBUILT file not yet in the payload
        target = Path(clone) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        done += 1
    print("installed", done, "files into", clone)


def tree_check(clone):
    """Every file git holds at FEATURE is byte for byte in the clone, apart from the release files and rebuilt index."""
    names = subprocess.run(["git", "ls-tree", "-r", "--name-only", "-z", FEATURE], cwd=ROOT, capture_output=True,
                           check=True).stdout.decode("utf-8").split("\0")
    names = [n for n in names if n]
    wanted = "".join(f"{FEATURE}:{n}\n" for n in names).encode("utf-8")
    blobs = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=wanted, capture_output=True, check=True).stdout
    differ, at = [], 0
    for n in names:                       # one process for all files: one git show per file took over half an hour
        end = blobs.index(b"\n", at)
        size = int(blobs[at:end].split()[2])
        blob = blobs[end + 1:end + 1 + size]
        at = end + 1 + size + 1
        path = Path(clone) / n
        have = path.read_bytes() if path.is_file() else None
        if have is not None and n.endswith((".cmd", ".bat")):
            have = have.replace(b"\r\n", b"\n")   # .gitattributes checks these out with eol=crlf; the blob is LF
        if n not in REBUILT + RELEASE and have != blob:
            differ.append(n)
    report = {"feature_commit": FEATURE, "base_commit": BASE, "files_at_feature": len(names),
              "different_from_feature": differ, "allowed_to_differ": list(REBUILT + RELEASE)}
    (PKG / "evidence/tree-check.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2))
    assert not differ


def manifest(minimum):
    rows = []
    for rel in listed():
        before = git_bytes(BASE, rel)
        source = PKG / "promotion/payload" / rel
        assert b"\r" not in source.read_bytes(), rel
        rows.append({"source": f"promotion/payload/{rel}", "target": rel,
                     "before_sha256": hashlib.sha256(before).hexdigest() if before is not None else None,
                     "after_sha256": hashlib.sha256(source.read_bytes()).hexdigest()})
    data = {"schema_version": 1, "candidate_id": PKG.name, "release": "0.7.12", "status": "awaiting-approval",
            "stable_manifest_before_sha256": hashlib.sha256(git_bytes(BASE, "Runtime/stable/manifest.json")).hexdigest(),
            "required_evals": [{"report": "evidence/release-evals.json", "minimum_passed": int(minimum),
                                "maximum_failed": 0}],
            "files": rows}
    (PKG / "promotion/manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("manifest", len(rows), "files, minimum passed", minimum)


if __name__ == "__main__":
    {"payload": payload, "stable-manifest": stable_manifest, "knowledge": knowledge, "install": install,
     "tree-check": tree_check, "manifest": manifest}[sys.argv[1]](*sys.argv[2:])
