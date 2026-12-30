"""Apply promotion/nonstable-edits.json to a SCRATCH copy of the repository (never the live one).

    python -B promotion/apply_nonstable.py <scratch-copy-root>

Release 0.7.5 has one non-Stable edit: the new suite awbp/tests/test_pre_push_hook.py (a create entry: the file must
not exist yet, and its content must hash to the recorded sha256). An old/new entry (as in 0.7.4) is also accepted:
its 'old' must occur exactly once at the moment it is applied. Nothing is written unless every entry applies. After
promotion the lead applies the same file to the live repository; this script refuses the live repository.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LIVE = HERE.parents[3]

if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    if target == LIVE.resolve():
        raise SystemExit("refusing the live repository; the lead applies these edits after promotion")
    edits = json.loads((HERE / "nonstable-edits.json").read_text(encoding="utf-8"))["edits"]
    texts: dict[str, str] = {}
    for e in edits:
        path = target / e["file"]
        if e.get("create"):
            if path.exists() or e["file"] in texts:
                raise SystemExit(f"{e['file']}: to be created but it exists; nothing written")
            raw = e["content"].encode("utf-8")
            if hashlib.sha256(raw).hexdigest().upper() != e["sha256"]:
                raise SystemExit(f"{e['file']}: content does not hash to its sha256; nothing written")
            texts[e["file"]] = e["content"]
            continue
        text = texts.get(e["file"]) or path.read_bytes().decode("utf-8")
        n = text.count(e["old"])
        if n != 1:
            raise SystemExit(f"{e['file']} {e['where']}: old text found {n} times; nothing written")
        texts[e["file"]] = text.replace(e["old"], e["new"])
    for rel, text in texts.items():
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        (target / rel).write_bytes(text.encode("utf-8"))
        print("wrote", rel)
