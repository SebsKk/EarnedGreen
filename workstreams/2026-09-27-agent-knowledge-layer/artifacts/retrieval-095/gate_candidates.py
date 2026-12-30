"""Cards whose check is mechanical: candidates to become gate checks instead of reading material. Practice cards
only (rules, lessons, findings, dead ends); tool, procedure and definition cards describe the harness itself.
Writes gate-candidates.json with each card's mechanical checks and how often agents opened it (card-usefulness)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "awbp"))
import knowledge as K  # noqa: E402

cards = {c: d for c, d in K.Knowledge(HERE.parents[3]).cards().items()
         if d["status"] == "current" and d["scope"] == "portable"}
use = {r["id"]: r for r in json.loads((HERE / "card-usefulness.json").read_text(encoding="utf-8"))["cards"]}
rows = []
for cid, cd in sorted(cards.items()):
    if cd["type"] in ("tool", "procedure", "definition"):
        continue
    mech = [ch["text"] for ch in cd.get("check", []) if ch["kind"] == "mechanical"]
    if mech:
        rows.append({"id": cid, "type": cd["type"], "title": cd["title"], "opened": use[cid]["opened"],
                     "mechanical_checks": mech})
(HERE / "gate-candidates.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(rows), "practice cards with a mechanical check")
for r in rows:
    print(f"{r['id']} [opened {r['opened']}]: {r['mechanical_checks'][0][:140]}")
