"""Build the release 0.7.2 payload from the live Stable files.

    python -B promotion/build_payload.py [--root <repo>]

One correction (PLAN.md, org-readiness, "Next Stable release", found by the 0.7.1 card round 2026-10-01):
three texts say a pre-submit gate PASS finishes a task, but awbp/awbp.py gate_change_known_nonempty counts
only a PASS on a change the gate measured as not empty, so a lite task (no baseline snapshot) is never
finished by its PASS. The Stable texts are corrected here:

1. START-HERE.md (the manifest's onboarding_entry_point): one exact replacement in step 2 (STEP2_OLD ->
   STEP2_NEW), the anchor found exactly once; LF line ends kept.
2. Runtime/stable/release-notes/0.7.2.md (new): "# Release 0.7.2", a blank line, the notes
   (promotion/release_notes_0_7_2.txt, ASCII, one paragraph), CRLF like the other notes files. It corrects
   0.7.1 item (3); 0.7.1.md is history and is not rewritten.
3. Runtime/stable/manifest.json: release, promoted_at, promoted_by name 0.7.2 and release_notes gains 0.7.2
   first; every other key keeps its value and order. The build refuses unless re-serialising the live
   manifest (json.dumps indent 2, ensure_ascii False, CRLF, no BOM) gives back its exact bytes.

Not in this release: Runtime/adaptive-modes.json. Its continuity conditions already read
"multi-session AND mode rank >= standard" and its texts "routed standard or critical" (release 0.7.1), which
is what awbp/adaptive_router.py route does (MODE_RANK >= 1); the file is unchanged.

Writes only inside this candidate package; hashes are computed by build_manifest.py.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE / "payload"
RELEASE = "0.7.2"
PREVIOUS = "0.7.1"
EOL = "\r\n"
MANIFEST = "Runtime/stable/manifest.json"
START = "START-HERE.md"
NOTES_DIR = "Runtime/stable/release-notes"
NOTES_SOURCE = HERE / "release_notes_0_7_2.txt"


def notes_path(version: str) -> str:
    return f"{NOTES_DIR}/{version}.md"


HANDOFF = "Core/knowledge-modules/session-handoff.md"
WORKSTREAM = "Core/policies/workstream-logging.md"
REGISTRY = "Research/sources/registry.json"
TARGETS = [MANIFEST, notes_path(RELEASE), START, HANDOFF, WORKSTREAM, REGISTRY]

STEP2_OLD = "- the pre-submit gate passed on a change that is not empty, and no awbp command ran after it;\n"
STEP2_NEW = ("- the pre-submit gate passed on a change it measured as not empty, and no awbp command ran after\n"
             "  it. With no snapshot to measure against (every lite task, or a snapshot skipped over its size\n"
             "  cap) the PASS never ends the task: run `task --finish`;\n")


def dump(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").replace("\n", EOL).encode("utf-8")


def read_notes(path: Path | None = None) -> str:
    notes = (path or NOTES_SOURCE).read_text(encoding="utf-8").strip()
    if any(ord(c) > 127 for c in notes) or "\n" in notes or "\r" in notes:
        raise SystemExit("release_notes_0_7_2.txt: keep the notes ASCII and one paragraph")
    return notes


def notes_bytes(version: str, text: str) -> bytes:
    return f"# Release {version}{EOL}{EOL}{text}{EOL}".encode("utf-8")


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


def build_start(live_raw: bytes) -> bytes:
    if live_raw.startswith(b"\xef\xbb\xbf") or b"\r" in live_raw:
        raise SystemExit("START-HERE.md: expected UTF-8 without BOM and LF line ends")
    text = live_raw.decode("utf-8")
    n = text.count(STEP2_OLD)
    if n != 1:
        raise SystemExit(f"START-HERE.md: the step 2 anchor was found {n} times")
    return text.replace(STEP2_OLD, STEP2_NEW).encode("utf-8")


def build_handoff(live_raw: bytes) -> bytes:
    """Append the Living step plan section (step_plan_texts.HANDOFF_SECTION); CRLF like the live file."""
    import step_plan_texts as sp
    if live_raw.startswith(b"\xef\xbb\xbf") or b"\r\n" not in live_raw:
        raise SystemExit(f"{HANDOFF}: expected UTF-8 without BOM and CRLF line ends")
    text = live_raw.decode("utf-8").replace("\r\n", "\n")
    if "## Living step plan" in text:
        raise SystemExit(f"{HANDOFF}: already has the section")
    return (text.rstrip("\n") + "\n" + sp.HANDOFF_SECTION).replace("\n", "\r\n").encode("utf-8")


def build_workstream(live_raw: bytes) -> bytes:
    """Add the decision record bullet after the log bullet (step_plan_texts.WORKSTREAM_NEW); LF like the live file."""
    import step_plan_texts as sp
    if live_raw.startswith(b"\xef\xbb\xbf") or b"\r" in live_raw:
        raise SystemExit(f"{WORKSTREAM}: expected UTF-8 without BOM and LF line ends")
    text = live_raw.decode("utf-8")
    if text.count(sp.WORKSTREAM_OLD) != 1:
        raise SystemExit(f"{WORKSTREAM}: the decisions bullet was found {text.count(sp.WORKSTREAM_OLD)} times")
    return text.replace(sp.WORKSTREAM_OLD, sp.WORKSTREAM_NEW).encode("utf-8")


def build_registry(live_raw: bytes) -> bytes:
    """Update the post's existing entry (one line, in place); every other byte unchanged."""
    import step_plan_texts as sp
    if live_raw.startswith(b"\xef\xbb\xbf") or b"\r" in live_raw:
        raise SystemExit(f"{REGISTRY}: expected UTF-8 without BOM and LF line ends")
    lines = live_raw.decode("utf-8").splitlines(keepends=True)
    at = [i for i, line in enumerate(lines) if f'"id": "{sp.SOURCE_ID}"' in line]
    if len(at) != 1:
        raise SystemExit(f"{REGISTRY}: the entry {sp.SOURCE_ID} was found {len(at)} times")
    old_line = lines[at[0]]
    body = old_line.strip()
    comma = body.endswith(",")
    old = json.loads(body.rstrip(","))
    new_body = json.dumps(sp.registry_entry(old), ensure_ascii=False).replace('{"', '{ "', 1)
    new_body = new_body[:-1] + " }" if new_body.endswith("}") else new_body
    lines[at[0]] = old_line[:len(old_line) - len(old_line.lstrip())] + new_body + ("," if comma else "") + "\n"
    out = "".join(lines)
    json.loads(out)
    return out.encode("utf-8")


def build_all(root: Path, notes: str | None = None) -> dict[str, bytes]:
    files = {MANIFEST: build_manifest((root / MANIFEST).read_bytes()),
             notes_path(RELEASE): notes_bytes(RELEASE, read_notes() if notes is None else notes),
             START: build_start((root / START).read_bytes()),
             HANDOFF: build_handoff((root / HANDOFF).read_bytes()),
             WORKSTREAM: build_workstream((root / WORKSTREAM).read_bytes()),
             REGISTRY: build_registry((root / REGISTRY).read_bytes())}
    if (root / notes_path(RELEASE)).exists():
        raise SystemExit(f"{notes_path(RELEASE)} already exists in the live repository")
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
