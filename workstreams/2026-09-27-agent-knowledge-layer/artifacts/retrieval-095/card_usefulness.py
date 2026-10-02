"""How useful each current portable card was in practice: across the graded v12 and v13 runs (TUNE and dev,
34 tasks, 4 runs, every card in front of a blind agent), how often agents opened it, and how often a blind
grader judged it relevant to the task when it was opened. Writes card-usefulness.json; prints a summary."""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ART = HERE.parent
sys.path.insert(0, str(HERE.parents[3] / "awbp"))
import knowledge as K  # noqa: E402

RUNS = ["tune-v12", "tune-v13", "dev-v12", "dev-v13"]
cards = {cid: cd for cid, cd in K.Knowledge(HERE.parents[3]).cards().items()
         if cd["status"] == "current" and cd["scope"] == "portable"}
opened, relevant, judged, task_slots = Counter(), Counter(), Counter(), 0
for run in RUNS:
    g = ART / "graded" / run
    choices = json.loads((g / "caller-choices.json").read_text(encoding="utf-8"))
    key = json.loads((g / "key.json").read_text(encoding="utf-8"))["key"]
    verdicts = json.loads((g / "precision-verdicts.json").read_text(encoding="utf-8"))["verdicts"]
    for task, ids in choices["opened"].items():
        task_slots += 1
        opened.update(set(ids))
        layer = next((lab for lab, rk in key.get(task, {}).items() if rk == "layer"), None)
        for cid, v in (verdicts.get(task, {}).get(layer, {}) if layer else {}).items():
            judged[cid] += 1
            relevant[cid] += v == "relevant"
rows = []
for cid, cd in sorted(cards.items()):
    rows.append({"id": cid, "type": cd["type"], "tier": cd["tier"], "opened": opened[cid],
                 "judged": judged[cid], "relevant": relevant[cid],
                 "relevant_share": round(relevant[cid] / judged[cid], 2) if judged[cid] else None})
(HERE / "card-usefulness.json").write_text(json.dumps({"runs": RUNS, "task_slots": task_slots, "cards": rows},
                                                      indent=1), encoding="utf-8")
never = [r for r in rows if r["opened"] == 0]
rarely = [r for r in rows if 0 < r["opened"] <= 2]
noisy = [r for r in rows if r["judged"] >= 3 and r["relevant_share"] is not None and r["relevant_share"] < 0.34]
print(f"{len(rows)} cards over {task_slots} task runs")
print(f"never opened: {len(never)}  by type {dict(Counter(r['type'] for r in never))}")
print(f"opened 1 or 2 times: {len(rarely)}")
print(f"opened 3+ times but judged relevant under a third of the time: {len(noisy)}")
print("most used:", [(r["id"], r["opened"]) for r in sorted(rows, key=lambda r: -r["opened"])[:8]])
print("never opened:", [r["id"] for r in never])
print("noisy:", [(r["id"], r["relevant"], r["judged"]) for r in noisy])
