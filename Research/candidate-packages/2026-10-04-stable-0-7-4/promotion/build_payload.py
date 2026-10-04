"""Build the release 0.7.4 payload from the review and security drafts and the live Stable manifest.

    python -B promotion/build_payload.py [--root <repo>]

The review and security plan (workstreams/2026-10-03-review-and-security/PLAN.md; candidates A and B merged into
one 0.7.4 candidate on 2026-10-04) drafted every Stable change of its batch under
workstreams/2026-10-03-review-and-security/stable-drafts/ (CANDIDATE-A.md and HOOKS.md list each file; the P4b
init wrapper is described in artifacts/build-P4b.md). This script:

1. copies each Stable draft (STABLE_DRAFTS) byte for byte into promotion/payload/<same path>, refusing a draft
   with a BOM, a draft equal to the live file, a new file that already exists live, or a JSON draft that does
   not parse. Line endings are copied as drafted: where a draft is LF and the live file CRLF (the .ps1 and
   .json drafts), .gitattributes marks the type text, so the committed bytes do not depend on it; the list is
   printed and recorded in the evidence (EV-PAYLOAD-FILES);
2. writes the release notes from this package's own text (promotion/notes-0.7.4.md, LF, turned into CRLF as
   every earlier notes file is): the drafted notes of candidate A, widened to the whole batch and with the
   VERIFIED sentence filled from the run;
3. writes Evals/tools/secret-allowlist.json from promotion/secret-allowlist.json (the 17 findings the new
   Evals/tools/check-secret-hygiene.ps1 makes on this checkout, each with its reason; artifacts/build-G1-G17.md
   item 4);
4. builds Runtime/stable/manifest.json from the live manifest: release, promoted_at, promoted_by name 0.7.4 and
   release_notes gains 0.7.4 first; every other key keeps its value and order. It refuses unless re-serialising
   the live manifest (json.dumps indent 2, ensure_ascii False, CRLF, no BOM) gives back its exact bytes, the live
   release is 0.7.3 and its release_notes map starts with 0.7.3;
5. writes promotion/nonstable-edits.json: the two awbp test drafts (NONSTABLE_DRAFTS) as exact old and new hunks
   against the live files, each old text found exactly once, plus the .gitattributes line HOOKS.md (Left 7) asks
   for, for the lead to apply after promotion. .gitattributes is not a Stable path (CONTRIBUTING.md: Stable is
   Runtime/, Core/, Router/, Models/, Research/sources/, AGENTS.md, CLAUDE.md and the two BOOTSTRAP files) and no
   release has promoted it, so it is a non-Stable edit. The payload never carries these.

Writes only inside this candidate package; hashes are computed by build_manifest.py.
"""
from __future__ import annotations

import argparse
import difflib
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE / "payload"
RELEASE = "0.7.4"
PREVIOUS = "0.7.3"
EOL = "\r\n"
MANIFEST = "Runtime/stable/manifest.json"
WORKSTREAM = "workstreams/2026-10-03-review-and-security"
DRAFTS_REL = f"{WORKSTREAM}/stable-drafts"
NOTES_DIR = "Runtime/stable/release-notes"
ALLOWLIST = "Evals/tools/secret-allowlist.json"


def notes_path(version: str) -> str:
    return f"{NOTES_DIR}/{version}.md"


NOTES = notes_path(RELEASE)
STABLE_DRAFTS = [
    ".claude/settings.json",
    "Claude/OPERATING_CONTRACT.md",
    "Claude/hooks/block-dangerous-command.cmd",
    "Claude/hooks/block-dangerous-command.ps1",
    "Claude/hooks/eg-hook-lib.ps1",
    "Claude/hooks/protect-files.cmd",
    "Claude/hooks/protect-files.ps1",
    "Claude/hooks/stop-checks.cmd",
    "Claude/hooks/stop-checks.ps1",
    "Claude/templates/earned-green-hooks.json",
    "Claude/templates/pre-push",
    "Claude/templates/settings.json",
    "Evals/test-security-hooks.ps1",
    "Evals/tools/check-secret-hygiene.ps1",
    "Setup/review-and-security-sources.md",
    "tools/init.ps1",
]
# Written by this package, not copied from a draft: the notes (from the drafted notes, widened and filled) and the
# allowlist the new secret hygiene eval needs on this checkout.
PACKAGE_FILES = {NOTES: "notes-0.7.4.md", ALLOWLIST: "secret-allowlist.json"}
NEW_FILES = sorted(["Claude/hooks/eg-hook-lib.ps1", "Claude/hooks/stop-checks.cmd", "Claude/hooks/stop-checks.ps1",
                    "Claude/templates/earned-green-hooks.json", "Claude/templates/pre-push",
                    "Setup/review-and-security-sources.md", NOTES, ALLOWLIST])
NONSTABLE_DRAFTS = [
    "awbp/tests/test_org_platform_hooks.py",
    "awbp/tests/test_org_platform_hook_failclosed.py",
]
# Files in the drafts folder that are notes for people, not payload.
DRAFT_NOTES = ["CANDIDATE-A.md", "HOOKS.md", NOTES]
GITATTRIBUTES = ".gitattributes"
GITATTRIBUTES_OLD = "*.sh text eol=lf\n"
GITATTRIBUTES_NEW = ("*.sh text eol=lf\n"
                     "# The git pre-push hook template has no extension and is run by sh: keep it LF in every clone\n"
                     "# (tools/init.ps1 writes the installed hook LF regardless; release 0.7.4).\n"
                     "Claude/templates/pre-push text eol=lf\n")
NONSTABLE_FILES = NONSTABLE_DRAFTS + [GITATTRIBUTES]
TARGETS = [MANIFEST] + STABLE_DRAFTS + list(PACKAGE_FILES)


def dump(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").replace("\n", EOL).encode("utf-8")


def eol(raw: bytes) -> str:
    if b"\r\n" in raw:
        rest = raw.replace(b"\r\n", b"")
        return "mixed" if (b"\n" in rest or b"\r" in rest) else "CRLF"
    return "LF" if b"\r" not in raw else "mixed"


def build_manifest(live_raw: bytes) -> bytes:
    if live_raw.startswith(b"\xef\xbb\xbf"):
        raise SystemExit("live manifest: unexpected BOM")
    live = json.loads(live_raw.decode("utf-8"))
    if dump(live) != live_raw:
        raise SystemExit("live manifest does not re-serialise to its own bytes; refusing to rewrite it")
    if live.get("release") != PREVIOUS:
        raise SystemExit(f"live release is {live.get('release')}, this payload was written against {PREVIOUS}")
    notes = live.get("release_notes")
    if not isinstance(notes, dict) or next(iter(notes), None) != PREVIOUS or RELEASE in notes:
        raise SystemExit(f"live release_notes does not start with {PREVIOUS} (or already has {RELEASE})")
    new: dict = {}
    for k, v in live.items():
        if k == "release":
            new[k] = RELEASE
        elif k == "promoted_at":
            new[k] = f"see Runtime/releases/{RELEASE}/promotion-record.json"
        elif k == "promoted_by":
            new[k] = ("owner approval through tools/promote-candidate.ps1 -Approve; approver and time in "
                      f"Runtime/releases/{RELEASE}/promotion-record.json")
        elif k == "release_notes":
            new[k] = {RELEASE: notes_path(RELEASE), **v}
        else:
            new[k] = v
    return dump(new)


def eol_differences(root: Path) -> list[str]:
    out = []
    for rel in STABLE_DRAFTS:
        live = root / rel
        if live.exists():
            d, l = eol((root / DRAFTS_REL / rel).read_bytes()), eol(live.read_bytes())
            if d != l:
                out.append(f"{rel}: draft {d}, live {l}")
    return out


def draft_bytes(root: Path, rel: str) -> bytes:
    draft = root / DRAFTS_REL / rel
    raw = draft.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise SystemExit(f"{rel}: the draft has a BOM")
    raw.decode("utf-8")
    if eol(raw) == "mixed":
        raise SystemExit(f"{rel}: the draft mixes line endings")
    live = root / rel
    if rel in NEW_FILES:
        if live.exists():
            raise SystemExit(f"{rel}: drafted as new but it exists live")
    elif raw == live.read_bytes():
        raise SystemExit(f"{rel}: the draft equals the live file")
    if rel.endswith(".json"):
        json.loads(raw.decode("utf-8"))
    return raw


def package_bytes(root: Path, rel: str) -> bytes:
    src = HERE / PACKAGE_FILES[rel]
    raw = src.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise SystemExit(f"{src.name}: expected LF without a BOM")
    if (root / rel).exists():
        raise SystemExit(f"{rel}: new in this release but it exists live")
    if rel == NOTES:
        return raw.replace(b"\n", b"\r\n")
    json.loads(raw.decode("utf-8"))
    return raw.replace(b"\n", b"\r\n")


def build_all(root: Path) -> dict[str, bytes]:
    files = {MANIFEST: build_manifest((root / MANIFEST).read_bytes())}
    for rel in STABLE_DRAFTS:
        files[rel] = draft_bytes(root, rel)
    for rel in PACKAGE_FILES:
        files[rel] = package_bytes(root, rel)
    drafted = sorted(p.relative_to(root / DRAFTS_REL).as_posix() for p in (root / DRAFTS_REL).rglob("*") if p.is_file())
    expected = sorted(STABLE_DRAFTS + NONSTABLE_DRAFTS + DRAFT_NOTES)
    if drafted != expected:
        raise SystemExit(f"the drafts folder holds {sorted(set(drafted) ^ set(expected))} beyond (or short of) the "
                         "listed Stable drafts, non-Stable drafts and notes")
    if sorted(files) != sorted(TARGETS):
        raise SystemExit(f"built {sorted(files)}, expected {sorted(TARGETS)}")
    return files


def hunks(old_text: str, new_text: str, rel: str) -> list[dict]:
    """Exact old/new pairs: each changed block with whole lines of context grown until its old text occurs
    exactly once in the file, so the lead can apply it with one find and replace."""
    a, b = old_text.splitlines(keepends=True), new_text.splitlines(keepends=True)
    out = []
    groups = [g for g in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_grouped_opcodes(0)]
    for g in groups:
        i1, i2, j1, j2 = g[0][1], g[-1][2], g[0][3], g[-1][4]
        ctx = 1
        while True:
            lo, hi = max(0, i1 - ctx), min(len(a), i2 + ctx)
            old = "".join(a[lo:hi])
            if old and old_text.count(old) == 1:
                break
            ctx += 1
            if lo == 0 and hi == len(a):
                break
        new = "".join(a[lo:i1]) + "".join(b[j1:j2]) + "".join(a[i2:hi])
        out.append({"old": old, "new": new})
    merged, text = [], old_text
    for h in out:
        if text.count(h["old"]) != 1:
            raise SystemExit(f"{rel}: a hunk's old text is not unique after earlier hunks; widen by hand")
        text = text.replace(h["old"], h["new"])
        merged.append(h)
    if text != new_text:
        raise SystemExit(f"{rel}: the hunks do not rebuild the draft")
    return merged


def build_nonstable(root: Path) -> dict:
    edits = []
    for rel in NONSTABLE_DRAFTS:
        live = (root / rel).read_bytes().decode("utf-8")
        draft = (root / DRAFTS_REL / rel).read_bytes().decode("utf-8")
        if "\r" in live or "\r" in draft:
            raise SystemExit(f"{rel}: expected LF on both the live file and the draft")
        for n, h in enumerate(hunks(live, draft, rel), 1):
            edits.append({"file": rel, "where": f"hunk {n}", **h})
    attrs = (root / GITATTRIBUTES).read_bytes().decode("utf-8")
    if "\r" in attrs or attrs.count(GITATTRIBUTES_OLD) != 1 or "Claude/templates/pre-push" in attrs:
        raise SystemExit(".gitattributes: expected LF, the *.sh line once, and no pre-push line yet")
    edits.append({"file": GITATTRIBUTES, "where": "after the *.sh line (HOOKS.md, Left 7)",
                  "old": GITATTRIBUTES_OLD, "new": GITATTRIBUTES_NEW})
    return {"schema_version": 1,
            "note": ("Non-Stable edits for the lead, applied after promotion in the same batch; this candidate does not "
                     "apply them to the live repository. Applied in order, each 'old' occurs exactly once in the file at "
                     "that point. The awbp test edits give the drafts in "
                     f"{DRAFTS_REL}/awbp/tests/ byte for byte (their block example was git reset --hard, which the new "
                     "command hook asks about instead of refusing; it is now a force push to the default branch, which "
                     "it refuses). The .gitattributes line keeps Claude/templates/pre-push LF in every clone "
                     "(stable-drafts/HOOKS.md, Left 7); .gitattributes is not a Stable path."),
            "edits": edits}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(HERE.parents[3]))
    args = ap.parse_args()
    root = Path(args.root)
    files = build_all(root)
    ns = build_nonstable(root)
    if PAYLOAD.exists():
        shutil.rmtree(PAYLOAD)          # this package's own payload folder only
    for rel, raw in files.items():
        out = PAYLOAD / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw)
        print("wrote", out.relative_to(HERE.parent).as_posix(), len(raw))
    (HERE / "nonstable-edits.json").write_bytes((json.dumps(ns, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    print("wrote promotion/nonstable-edits.json", len(ns["edits"]), "edits")
    for line in eol_differences(root):
        print("line endings as drafted:", line)
