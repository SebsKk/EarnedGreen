"""Build the 0.7.13 candidate on a scratch LF clone of the branch at BASE.

    python -B build_package.py prepare <clone>      write the release files and the claims, rebuild the knowledge index
    python -B build_package.py collect <clone>      copy every changed file into the payload
    python -B build_package.py manifest <minimum>   write promotion/manifest.json

BASE is the branch commit that already holds the card refresh and the fixes: they are no Stable files, so they land as
ordinary commits. The payload is only what the release number and the notes touch, and the release gate therefore
judges the code that ships. Earlier packages carried everything on top of the old main, whose own tests failed.
The payload holds LF bytes. SHARED_WORKFLOW_SHA is not moved here: it can only name a merged commit."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
ROOT = PKG.parents[2]
PAYLOAD = PKG / "promotion" / "payload"
BASE = "01c43e7b7ca92687aabd28453de8afc2ba7d65ae"
STABLE = "Runtime/stable/manifest.json"
NOTES = "Runtime/stable/release-notes/0.7.13.md"
CLAIM_CARD = "tool-promote-and-rollback"
WHAT = ("Knowledge cards follow the research up to December 2026: 10 new, 4 made active, 17 merged into another card "
        "(superseded_by names it), 34 updated, 210 current. The two caller SQL warning rules, "
        "hermes-sql-string-from-caller and hermes-sql-built-from-parameter, broken since 0.7.7, match SQL behind an "
        "opening parenthesis again and no longer warn on plain English around the word select. Tests pass on a Windows "
        "checkout with CRLF line ends, with packages in the per-user folder and with the newer AI meter.")
NOT_CLAIMED = ("No measurement that the refresh makes agents better. The two rules still do not match a fragment that "
               "opens with a column list, ' FROM t' or 'INNER JOIN '. A parenthesised English phrase starting with a "
               "word such as from or with can warn. A repository gets the rule fix only when Earned Green setup runs "
               "there again.")
CLAIMS = [
    ("Release 0.7.13: the cards follow the research up to December 2026 and a scanner rule wrong since 0.7.7 works again.",
     "Release 0.7.13", "a security scanner rule that had been wrong since 0.7.7 works again."),
    ("Release 0.7.13: a merged card's content lives on in the card its superseded_by field names.",
     "Knowledge cards", "Every merged card's content lives on in the card named in its `superseded_by` field."),
    ("Release 0.7.13: the two caller SQL rules only warn; the blocking rule did not change.",
     "Scanner rule", "The rule that blocks, `hermes-sql-built-from-strings`, did not change."),
    ("Release 0.7.13: a repository gets the scanner fix when Earned Green setup runs there again.",
     "How to get it", "so it gets the fix when Earned Green setup runs there again."),
    ("Release 0.7.13: the effect of the card refresh on agents was not measured.",
     "Not claimed", "We did not measure whether the refresh makes agents better."),
]


def git(*args, cwd=ROOT, text=True):
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True).stdout
    return out.decode("utf-8") if text else out


def put(root, rel, data):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def stable_manifest():
    text = git("show", f"{BASE}:{STABLE}")
    for old, new in [
        ('"release": "0.7.12",', '"release": "0.7.13",'),
        ('"promoted_at": "see Runtime/releases/0.7.12/promotion-record.json",',
         '"promoted_at": "see Runtime/releases/0.7.13/promotion-record.json",'),
        ('approver and time in Runtime/releases/0.7.12/promotion-record.json"',
         'approver and time in Runtime/releases/0.7.13/promotion-record.json"'),
        ('  "release_notes": {\n', f'  "release_notes": {{\n    "0.7.13": "{NOTES}",\n'),
    ]:
        assert text.count(old) == 1, (old, text.count(old))
        text = text.replace(old, new)
    block = json.dumps({"what_changes": WHAT, "not_claimed": NOT_CLAIMED, "release_notes": NOTES}, indent=2)
    text = text.rstrip()[:-1].rstrip() + ',\n  "release_0_7_13": ' + block.replace("\n", "\n  ") + "\n}\n"
    assert json.loads(text)["release"] == "0.7.13"
    return text.encode("utf-8")


def prepare(clone):
    put(clone, STABLE, stable_manifest())
    put(clone, NOTES, (PAYLOAD / NOTES).read_bytes().replace(b"\r\n", b"\n"))
    path = Path(clone) / f"Knowledge/data/cards/{CLAIM_CARD}.json"
    card = json.loads(path.read_text(encoding="utf-8"))
    have = {c["text"] for c in card["claims"]}
    card["claims"] += [{"text": t, "source": {"path": NOTES, "locator": loc, "quote": q}, "section_hash": ""}
                       for t, loc, q in CLAIMS if t not in have]
    path.write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    cli = [sys.executable, "-B", "awbp/awbp.py", "knowledge"]
    for args in (["ack", CLAIM_CARD], ["ack", "rule-eg-model-mapping-changes-gated"], ["build"], ["check"]):
        subprocess.run(cli + args, cwd=clone, check=True, capture_output=True)
    print("prepared", clone)


def collect(clone):
    files = [r[3:] for r in git("status", "--porcelain", "-uall", cwd=clone).splitlines()]
    files = sorted(f for f in files if not f.startswith("Research/candidate-packages/"))
    for rel in files:
        data = (Path(clone) / rel).read_bytes()
        assert b"\r" not in data, rel
        put(PAYLOAD, rel, data)
    print("payload", files)


def manifest(minimum):
    digest = lambda data: hashlib.sha256(data).hexdigest()
    rows = []
    for path in sorted(p for p in PAYLOAD.rglob("*") if p.is_file()):
        rel = path.relative_to(PAYLOAD).as_posix()
        old = subprocess.run(["git", "show", f"{BASE}:{rel}"], cwd=ROOT, capture_output=True)
        rows.append({"source": f"promotion/payload/{rel}", "target": rel,
                     "before_sha256": digest(old.stdout) if old.returncode == 0 else None,
                     "after_sha256": digest(path.read_bytes().replace(b"\r\n", b"\n"))})
    data = {"schema_version": 1, "candidate_id": PKG.name, "release": "0.7.13", "status": "awaiting-approval",
            "stable_manifest_before_sha256": digest(git("show", f"{BASE}:{STABLE}", text=False)),
            "required_evals": [{"report": "evidence/release-evals.json", "minimum_passed": int(minimum),
                                "maximum_failed": 2}], "files": rows}
    (PKG / "promotion/manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("manifest", len(rows), "files")


if __name__ == "__main__":
    {"prepare": prepare, "collect": collect, "manifest": manifest}[sys.argv[1]](sys.argv[2])
