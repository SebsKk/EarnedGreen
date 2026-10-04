"""Apply promotion/nonstable-edits.json to a SCRATCH copy of the repository (never the live one).

    python -B promotion/apply_nonstable.py <scratch-copy-root>

The edits are the two awbp test changes the 0.7.4 batch needs once the payload is in (their block example
moves from git reset --hard, now an ask, to a force push of the default branch, still a deny) and the .gitattributes
line that keeps Claude/templates/pre-push LF. After
promotion the lead applies the same file to the live repository; this script refuses the live repository.
Each 'old' must occur exactly once in its file at the moment it is applied, else nothing is written.
"""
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
        text = texts.get(e["file"]) or path.read_bytes().decode("utf-8")
        n = text.count(e["old"])
        if n != 1:
            raise SystemExit(f"{e['file']} {e['where']}: old text found {n} times; nothing written")
        texts[e["file"]] = text.replace(e["old"], e["new"])
    for rel, text in texts.items():
        (target / rel).write_bytes(text.encode("utf-8"))
        print("edited", rel)
