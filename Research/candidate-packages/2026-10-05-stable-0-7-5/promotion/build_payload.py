"""Build the release 0.7.5 payload from this package's drafts, one workstream draft and the live Stable manifest.

    python -B promotion/build_payload.py [--root <repo>]

Release 0.7.5 is the follow up batch of the review and security plan (workstreams/2026-10-03-review-and-security/
PLAN.md change log, 2026-10-04 and 2026-10-05: "next Stable release"). Its drafts live in this package
(promotion/drafts/<same path>), written from the live files with the smallest edit each item needs, except the
secret hygiene script, whose draft the workstream already holds (stable-drafts/Evals/tools/check-secret-hygiene.ps1,
findings-ledger.md F-080). This script:

1. copies each draft (DRAFTS: target -> source) byte for byte into promotion/payload/<target>, refusing a draft with
   a BOM, mixed line endings, a draft equal to the live file, or line endings that differ from the live file (every
   draft keeps its live file's line ending, so a reviewer's diff shows only the edit);
2. writes the release notes from promotion/notes-0.7.5.md (LF in the package, CRLF in the payload, as every
   earlier notes file is); the file must not exist live;
3. builds Runtime/stable/manifest.json from the live manifest: release, promoted_at, promoted_by name 0.7.5 and
   release_notes gains 0.7.5 first; every other key keeps its value and order. It refuses unless re-serialising
   the live manifest (json.dumps indent 2, ensure_ascii False, CRLF, no BOM) gives back its exact bytes, the live
   release is 0.7.4 and its release_notes map starts with 0.7.4;
4. writes promotion/nonstable-edits.json: one create entry, the new suite awbp/tests/test_pre_push_hook.py
   (promotion/nonstable/awbp/tests/, LF), which runs the hook repo_setup installs and so passes only once the new
   Claude/templates/pre-push is promoted (GPT RQ-001 G-001-12). awbp/tests is not a Stable path, so the lead
   applies it after promotion; the payload never carries it.

Writes only inside this candidate package; hashes are computed by build_manifest.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE / "payload"
RELEASE = "0.7.5"
PREVIOUS = "0.7.4"
EOL = "\r\n"
MANIFEST = "Runtime/stable/manifest.json"
WORKSTREAM = "workstreams/2026-10-03-review-and-security"
NOTES_DIR = "Runtime/stable/release-notes"
PACKAGE_REL = "Research/candidate-packages/2026-10-05-stable-0-7-5/promotion"


def notes_path(version: str) -> str:
    return f"{NOTES_DIR}/{version}.md"


NOTES = notes_path(RELEASE)
NOTES_SOURCE = "notes-0.7.5.md"
# target -> draft, relative to the repository root
DRAFTS = {
    "Claude/templates/pre-push": f"{PACKAGE_REL}/drafts/Claude/templates/pre-push",
    "Evals/test-security-hooks.ps1": f"{PACKAGE_REL}/drafts/Evals/test-security-hooks.ps1",
    "tools/init.ps1": f"{PACKAGE_REL}/drafts/tools/init.ps1",
    "Setup/review-and-security-sources.md": f"{PACKAGE_REL}/drafts/Setup/review-and-security-sources.md",
    "Core/knowledge-modules/security-boundaries.md": f"{PACKAGE_REL}/drafts/Core/knowledge-modules/security-boundaries.md",
    "Evals/tools/check-secret-hygiene.ps1": f"{WORKSTREAM}/stable-drafts/Evals/tools/check-secret-hygiene.ps1",
    "Core/runtime.md": f"{PACKAGE_REL}/drafts/Core/runtime.md",
    "Claude/OPERATING_CONTRACT.md": f"{PACKAGE_REL}/drafts/Claude/OPERATING_CONTRACT.md",
}
STABLE_DRAFTS = list(DRAFTS)
NEW_FILES = [NOTES]
NONSTABLE_CREATE = {"awbp/tests/test_pre_push_hook.py": "nonstable/awbp/tests/test_pre_push_hook.py"}
NONSTABLE_FILES = list(NONSTABLE_CREATE)
TARGETS = [MANIFEST] + STABLE_DRAFTS + [NOTES]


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
    raw = (root / DRAFTS[rel]).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise SystemExit(f"{rel}: the draft has a BOM")
    raw.decode("utf-8")
    style = eol(raw)
    if style == "mixed":
        raise SystemExit(f"{rel}: the draft mixes line endings")
    live = (root / rel).read_bytes()
    if raw == live:
        raise SystemExit(f"{rel}: the draft equals the live file")
    if style != eol(live):
        raise SystemExit(f"{rel}: the draft is {style}, the live file {eol(live)}; keep the live line ending")
    return raw


def notes_bytes(root: Path) -> bytes:
    raw = (HERE / NOTES_SOURCE).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise SystemExit(f"{NOTES_SOURCE}: expected LF without a BOM")
    if (root / NOTES).exists():
        raise SystemExit(f"{NOTES}: new in this release but it exists live")
    return raw.replace(b"\n", b"\r\n")


def build_all(root: Path) -> dict[str, bytes]:
    files = {MANIFEST: build_manifest((root / MANIFEST).read_bytes())}
    for rel in STABLE_DRAFTS:
        files[rel] = draft_bytes(root, rel)
    files[NOTES] = notes_bytes(root)
    drafted = sorted(p.relative_to(HERE / "drafts").as_posix() for p in (HERE / "drafts").rglob("*") if p.is_file())
    expected = sorted(t for t, s in DRAFTS.items() if s.startswith(PACKAGE_REL))
    if drafted != expected:
        raise SystemExit(f"promotion/drafts holds {sorted(set(drafted) ^ set(expected))} beyond (or short of) the drafts")
    if sorted(files) != sorted(TARGETS):
        raise SystemExit(f"built {sorted(files)}, expected {sorted(TARGETS)}")
    return files


def build_nonstable(root: Path) -> dict:
    edits = []
    for rel, src in NONSTABLE_CREATE.items():
        raw = (HERE / src).read_bytes()
        if b"\r" in raw or raw.startswith(b"\xef\xbb\xbf"):
            raise SystemExit(f"{src}: expected LF without a BOM")
        if (root / rel).exists():
            raise SystemExit(f"{rel}: created by this batch but it exists live")
        edits.append({"file": rel, "where": "new file", "create": True, "source": f"promotion/{src}",
                      "sha256": hashlib.sha256(raw).hexdigest().upper(), "content": raw.decode("utf-8")})
    return {"schema_version": 1,
            "note": ("Non-Stable edits for the lead, applied after promotion in the same batch; this candidate does not "
                     "apply them to the live repository. A create entry writes 'content' (LF, UTF-8, no BOM) to a file "
                     "that must not exist yet; its sha256 is the bytes. awbp/tests/test_pre_push_hook.py runs the "
                     "pre-push hook that awbp/repo_setup.py installs from Claude/templates/pre-push, so it passes only "
                     "once the 0.7.5 hook is promoted (GPT RQ-001 G-001-12); awbp/tests is not a Stable path."),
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
