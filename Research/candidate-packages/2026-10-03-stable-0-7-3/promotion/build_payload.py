"""Build the release 0.7.3 payload from the keep review drafts and the live Stable manifest.

    python -B promotion/build_payload.py [--root <repo>]

The first keep review (owner rulings D1 to D5, workstreams/2026-09-27-agent-knowledge-layer/artifacts/
keep-review/PLAN.md) drafted every Stable change of its batch under
workstreams/2026-09-27-agent-knowledge-layer/artifacts/keep-review/stable-drafts/ (DRAFTS.md lists each file
and the verdict it applies). This script:

1. copies each Stable draft (STABLE_DRAFTS) byte for byte into promotion/payload/<same path>, refusing a
   draft with a BOM, a draft whose line endings differ from the live file's, a draft equal to the live file,
   or a new file that already exists live;
2. builds Runtime/stable/manifest.json from the live manifest: release, promoted_at, promoted_by name 0.7.3
   and release_notes gains 0.7.3 first; every other key keeps its value and order. It refuses unless
   re-serialising the live manifest (json.dumps indent 2, ensure_ascii False, CRLF, no BOM) gives back its
   exact bytes, the live release is 0.7.2 and its release_notes map starts with 0.7.2;
3. writes promotion/nonstable-edits.json: the three awbp test drafts (NONSTABLE_DRAFTS) as exact old and new
   hunks against the live files, each old text found exactly once, for the lead to apply after promotion
   (as in 0.7.2). The payload never carries them.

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
RELEASE = "0.7.3"
PREVIOUS = "0.7.2"
EOL = "\r\n"
MANIFEST = "Runtime/stable/manifest.json"
DRAFTS_REL = "workstreams/2026-09-27-agent-knowledge-layer/artifacts/keep-review/stable-drafts"
NOTES_DIR = "Runtime/stable/release-notes"


def notes_path(version: str) -> str:
    return f"{NOTES_DIR}/{version}.md"


STABLE_DRAFTS = [
    "AGENTS.md",
    "START-HERE.md",
    "Claude/commands/keep-review.md",
    "Claude/templates/settings.json",
    "Core/runtime.md",
    "Core/knowledge-modules/keep-review.md",
    "Core/knowledge-modules/verification-loop.md",
    "Core/policies/change-impact.md",
    "Evals/cases.json",
    "Evals/test-security-hooks.ps1",
    "Evals/tools/new-benchmark-calibration.ps1",
    "Router/catalog/modules.json",
    "Router/catalog/adaptive-modules.json",
    notes_path(RELEASE),
    "Setup/earned-green.md",
    "Setup/quickstart.md",
    "tools/init.ps1",
    "tools/model-refresh-plan.ps1",
    "tools/preflight.ps1",
    "tools/route.ps1",
]
NEW_FILES = ["Claude/commands/keep-review.md", "Core/knowledge-modules/keep-review.md", notes_path(RELEASE)]
NONSTABLE_DRAFTS = [
    "awbp/tests/test_owner_router_signals.py",
    "awbp/tests/test_owner_security_slot.py",
    "awbp/tests/test_org_evidence_command.py",
]
TARGETS = [MANIFEST] + STABLE_DRAFTS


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


def draft_bytes(root: Path, rel: str) -> bytes:
    draft = root / DRAFTS_REL / rel
    raw = draft.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise SystemExit(f"{rel}: the draft has a BOM")
    raw.decode("utf-8")
    live = root / rel
    if rel in NEW_FILES:
        if live.exists():
            raise SystemExit(f"{rel}: drafted as new but it exists live")
    else:
        lraw = live.read_bytes()
        if eol(raw) != eol(lraw):
            raise SystemExit(f"{rel}: draft line endings {eol(raw)}, live {eol(lraw)}")
        if raw == lraw:
            raise SystemExit(f"{rel}: the draft equals the live file")
    if rel.endswith(".json"):
        json.loads(raw.decode("utf-8"))
    return raw


def build_all(root: Path) -> dict[str, bytes]:
    files = {MANIFEST: build_manifest((root / MANIFEST).read_bytes())}
    for rel in STABLE_DRAFTS:
        files[rel] = draft_bytes(root, rel)
    drafted = sorted(p.relative_to(root / DRAFTS_REL).as_posix() for p in (root / DRAFTS_REL).rglob("*")
                     if p.is_file() and p.name != "DRAFTS.md")
    if drafted != sorted(STABLE_DRAFTS + NONSTABLE_DRAFTS):
        raise SystemExit(f"the drafts folder holds {sorted(set(drafted) ^ set(STABLE_DRAFTS + NONSTABLE_DRAFTS))} "
                         "beyond (or short of) the listed Stable and non-Stable drafts")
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
    # merge overlapping hunks (context of one reaching into the next) by re-deriving from the full file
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
    return {"schema_version": 1,
            "note": ("Non-Stable edits for the lead (awbp tests, outside Stable), applied after promotion in the same "
                     "batch; this candidate does not apply them to the live repository. Applied in order, each 'old' "
                     "occurs exactly once in the file at that point; applying all of them gives the drafts in "
                     f"{DRAFTS_REL}/awbp/tests/ byte for byte."),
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
