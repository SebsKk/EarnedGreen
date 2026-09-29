"""Retrieval evaluation against a sealed task set (design v2, section 9).

  python eval_retrieval.py extract dev            -> sealed/tasks-only-dev.json (ids + task text; no answers)
  python eval_retrieval.py run dev choices-dev.json [--pilot]

`choices-<set>.json` is written by a blind concern-picker agent that sees only the
tasks-only file and the vocabulary: {"choices": {"<task id>": ["concern", ...]}}.

Recall counts a must-surface inventory item as found when a card that `covers`
it is among the returned cards or dead ends. With --pilot, must items no card
covers yet are reported as not evaluable instead of counted as misses; without
it they are misses, because a layer that never carded the guidance failed to
surface it. Two null rankers get the same scoring: random current cards from the
chosen concerns (seeded), and the Core runtime rule cards always.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def extract(name):
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    out = {"set": name, "tasks": [{"id": t["id"], "task_text": t["task_text"]} for t in tasks]}
    path = HERE / "sealed" / f"tasks-only-{name}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(path)


def run(name, choices_path, pilot):
    kb = K.Knowledge(REPO)
    cards = kb.cards()
    covers = {}
    for cd in cards.values():
        for item in cd.get("covers", []):
            covers.setdefault(item, set()).add(cd["id"])
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(choices_path)["choices"]
    core = sorted(cid for cid, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                  and any(cl["source"]["path"] == "Core/runtime.md" for cl in cd["claims"]))

    def score(returned, must):
        found, missed, blind = [], [], []
        for m in must:
            owners = covers.get(m, set())
            if not owners:
                (blind if pilot else missed).append(m)
            elif owners & set(returned):
                found.append(m)
            else:
                missed.append(m)
        return found, missed, blind

    rows, tot = [], {"layer": [0, 0], "random": [0, 0], "core": [0, 0]}
    for t in tasks:
        chosen = choices.get(t["id"], [])
        r = K.find_guidance(kb, t["task_text"], chosen)
        returned = [c["id"] for c in r["cards"]] + [d["id"] for d in r["dead_ends"]]
        rng = random.Random(f"{name}:{t['id']}")
        pool = sorted(cid for cid, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                      and set(cd["concerns"]) & set(chosen))
        rand = rng.sample(pool, min(len(pool), len(returned)))
        row = {"id": t["id"], "chosen": chosen, "returned": returned, "thin": r["thin_concerns"],
               "suggested": [s["concern"] for s in r["suggested_concerns"]]}
        for label, ret in (("layer", returned), ("random", rand), ("core", core[:len(returned) or 6])):
            f, m, b = score(ret, t["must_surface"])
            row[label] = {"found": f, "missed": m, "not_evaluable": b}
            tot[label][0] += len(f)
            tot[label][1] += len(f) + len(m)
        rows.append(row)
    summary = {lab: {"found": a, "evaluable": b, "recall": round(a / b, 3) if b else None} for lab, (a, b) in tot.items()}
    out = HERE / f"retrieval-{name}{'-pilot' if pilot else ''}.json"
    out.write_text(json.dumps({"set": name, "pilot": pilot, "cards": len(cards), "summary": summary, "rows": rows},
                              indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    print(out)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "extract":
        extract(sys.argv[2])
    elif cmd == "run":
        run(sys.argv[2], sys.argv[3], "--pilot" in sys.argv)
