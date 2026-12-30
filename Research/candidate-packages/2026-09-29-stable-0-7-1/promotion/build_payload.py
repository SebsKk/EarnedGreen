"""Build the release 0.7.1 payload from the live Stable files.

    python -B promotion/build_payload.py [--root <repo>]

Owner decisions of 2026-09-29, all in this one release:

1. Release notes out of the manifest. Each release_X_Y_Z_delta string of the live manifest becomes
   Runtime/stable/release-notes/<X.Y.Z>.md: "# Release X.Y.Z", a blank line, then the string as one
   paragraph, byte-identical to the manifest string (UTF-8), CRLF line ends like the manifest. The
   manifest loses every release_*_delta key and gains one map, "release_notes": {version: path},
   newest first, placed where the first delta key was, including 0.7.1's own notes file
   (promotion/release_notes_0_7_1.txt, ASCII). release, promoted_at and promoted_by change as the
   0.7.0 payload changed them; every other key keeps its value and order.
2. One definition of durable checkpoints: exact string replacements in Runtime/adaptive-modes.json
   (MODES_EDITS), each anchor found exactly once; the result must parse as JSON.
3. Clarification (j) of release 0.7.0 item (9.12): text in the 0.7.1 notes only.

The live manifest is UTF-8 without BOM, CRLF, written by json.dumps(indent=2, ensure_ascii=False);
the build refuses unless re-serialising it that way gives back its exact bytes. Writes only inside
this candidate package; hashes are computed by build_manifest.py.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE / "payload"
RELEASE = "0.7.1"
PREVIOUS = "0.7.0"
EOL = "\r\n"
MANIFEST = "Runtime/stable/manifest.json"
MODES = "Runtime/adaptive-modes.json"
NOTES_DIR = "Runtime/stable/release-notes"
NOTES_SOURCE = HERE / "release_notes_0_7_1.txt"
DELTA_KEY = re.compile(r"release_(\d+)_(\d+)_(\d+)_delta")
# Newest first, as the manifest listed its delta keys; the live manifest must have exactly the older ones.
VERSIONS = ["0.7.1", "0.7.0", "0.6.9", "0.6.8", "0.6.7", "0.6.6", "0.6.5", "0.6.4", "0.6.3", "0.6.2", "0.6.1"]
OLDER = VERSIONS[1:]


def notes_path(version: str) -> str:
    return f"{NOTES_DIR}/{version}.md"


TARGETS = [MANIFEST, MODES] + [notes_path(v) for v in VERSIONS]

CONTINUITY_OLD = ("Multi-session work receives the durable-checkpoints and session-handoff-state capabilities inside "
                  "its selected mode. Continuity never changes the mode")
CONTINUITY_NEW = ("Multi-session work routed standard or critical receives the durable-checkpoints and "
                  "session-handoff-state capabilities inside its selected mode, and the pre-submit gate then requires "
                  "a ready checkpoint and handoff. A multi-session task routed lite receives neither: a lite route "
                  "carries no gate step that enforces a checkpoint, and Core/runtime.md rule 8 (keep state resumable) "
                  "governs every task in every mode. Continuity never changes the mode")
CLARITY_OLD = ("An underspecified mutating task receives the spec-synthesis capability inside its selected mode: discover")
CLARITY_NEW = ("An underspecified mutating task routed standard or critical receives the spec-synthesis capability "
               "inside its selected mode; a task routed lite, including a benchmark-forced lite route, receives "
               "none, because lite freezes no check suite for the acceptance tests to join. The capability means: discover")
MODES_EDITS = [
    ("continuity axis description", CONTINUITY_OLD, CONTINUITY_NEW),
    ("clarity axis description (spec-synthesis stated the same way)", CLARITY_OLD, CLARITY_NEW),
    ("durable-checkpoints condition",
     '{"id": "durable-checkpoints", "axis": "continuity", "condition": "multi-session", ',
     '{"id": "durable-checkpoints", "axis": "continuity", "condition": "multi-session AND mode rank >= standard", '),
    ("session-handoff-state condition",
     '{"id": "session-handoff-state", "axis": "continuity", "condition": "multi-session", ',
     '{"id": "session-handoff-state", "axis": "continuity", "condition": "multi-session AND mode rank >= standard", '),
    ("session-boundary rule",
     '"action": "activate durable-checkpoints and session-handoff-state; the mode does not change"}',
     '"action": "in standard or critical, activate durable-checkpoints and session-handoff-state; in lite, add '
     'neither (a lite route carries no gate step that enforces a checkpoint, and Core/runtime.md rule 8 keeps the '
     'state resumable); the mode does not change"}'),
]


def dump(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").replace("\n", EOL).encode("utf-8")


def read_notes(path: Path | None = None) -> str:
    notes = (path or NOTES_SOURCE).read_text(encoding="utf-8").strip()
    if any(ord(c) > 127 for c in notes) or "\n" in notes or "\r" in notes:
        raise SystemExit("release_notes_0_7_1.txt: keep the notes ASCII and one paragraph")
    return notes


def notes_bytes(version: str, text: str) -> bytes:
    return f"# Release {version}{EOL}{EOL}{text}{EOL}".encode("utf-8")


def version_of(key: str) -> str | None:
    m = DELTA_KEY.fullmatch(key)
    return ".".join(m.groups()) if m else None


def build_manifest(live_raw: bytes, notes: str) -> dict[str, bytes]:
    """{target: bytes} for the manifest and every notes file."""
    if live_raw.startswith(b"\xef\xbb\xbf"):
        raise SystemExit("live manifest: unexpected BOM")
    live = json.loads(live_raw.decode("utf-8"))
    if dump(live) != live_raw:
        raise SystemExit("live manifest does not re-serialise to its own bytes; refusing to rewrite it")
    if live.get("release") != PREVIOUS:
        raise SystemExit(f"live release is {live.get('release')}, this payload was written against {PREVIOUS}")
    if "release_notes" in live:
        raise SystemExit("live manifest already has release_notes")
    deltas = [(k, version_of(k)) for k in live if version_of(k)]
    if [v for _, v in deltas] != OLDER:
        raise SystemExit(f"live delta keys {[k for k, _ in deltas]} are not exactly the releases {OLDER}, newest first")
    out: dict[str, bytes] = {}
    new: dict = {}
    for k, v in live.items():
        if k == "release":
            new[k] = RELEASE
        elif k == "promoted_at":
            new[k] = f"see Runtime/releases/{RELEASE}/promotion-record.json"
        elif k == "promoted_by":
            new[k] = ("owner approval through tools/promote-candidate.ps1 -Approve; approver and time in "
                      f"Runtime/releases/{RELEASE}/promotion-record.json")
        elif version_of(k):
            if "release_notes" not in new:
                new["release_notes"] = {ver: notes_path(ver) for ver in VERSIONS}
            if not isinstance(v, str) or "\n" in v or "\r" in v:
                raise SystemExit(f"{k}: not a one-paragraph string")
            out[notes_path(version_of(k))] = notes_bytes(version_of(k), v)
        else:
            new[k] = v
    out[notes_path(RELEASE)] = notes_bytes(RELEASE, notes)
    out[MANIFEST] = dump(new)
    return out


def build_modes(live_raw: bytes) -> bytes:
    text = live_raw.decode("utf-8")
    for label, old, new in MODES_EDITS:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"adaptive-modes.json: anchor for {label} found {n} times")
        text = text.replace(old, new)
    json.loads(text)
    return text.encode("utf-8")


def build_all(root: Path, notes: str | None = None) -> dict[str, bytes]:
    files = build_manifest((root / MANIFEST).read_bytes(), read_notes() if notes is None else notes)
    files[MODES] = build_modes((root / MODES).read_bytes())
    if sorted(files) != sorted(TARGETS):
        raise SystemExit(f"built {sorted(files)}, expected {sorted(TARGETS)}")
    return files


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(HERE.parents[3]))
    args = ap.parse_args()
    files = build_all(Path(args.root))
    if PAYLOAD.exists():
        shutil.rmtree(PAYLOAD)          # this package's own payload folder only
    for rel, raw in files.items():
        out = PAYLOAD / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw)
        print("wrote", out.relative_to(HERE.parent).as_posix(), len(raw))
