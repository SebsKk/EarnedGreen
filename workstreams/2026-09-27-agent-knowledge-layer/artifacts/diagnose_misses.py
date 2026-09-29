"""Where does each missed must-surface item sit? Dev set only (never the held-out set).

For every must item a returned list missed, find the cards whose `covers` name it and
report: scope, concerns, whether any of its concerns is chosen / a neighbour /
suggested / outside, and its BM25 rank within the task's pool (all eligible cards).

  python diagnose_misses.py dev choices-dev-v2.json retrieval-dev.json
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main(name, choices_path, result_path):
    kb = K.Knowledge(REPO)
    cards = kb.cards()
    vocab = {c["id"]: c for c in kb.concerns()}
    tasks = {t["id"]: t for t in load(HERE / "sealed" / f"eval-{name}.json")["tasks"]}
    choices = load(HERE / choices_path)["choices"]
    rows = load(HERE / result_path)["rows"]
    index_all = K._bm25(cards, lambda cd: cd["status"] == "current")
    covering = {}
    for cid, cd in cards.items():
        for m in cd.get("covers", []):
            covering.setdefault(m, []).append(cid)
    tally = Counter()
    out = []
    for row in rows:
        t = tasks[row["id"]]
        chosen = choices.get(row["id"], [])
        neigh = {r for c in chosen for r in vocab[c].get("related", [])} - set(chosen)
        sugg = {s["concern"] for s in K.suggest_concerns(t["task_text"], list(vocab.values()), exclude=chosen)}
        ranked = sorted(((-index_all.score(t["task_text"], cid)[0], cid) for cid, cd in cards.items()
                         if cd["status"] == "current" and cd["type"] != "dead-end"))
        rank = {cid: i + 1 for i, (_s, cid) in enumerate(ranked)}
        for m in row["layer"]["missed"]:
            for cid in covering.get(m, ["<no covering card>"]):
                cd = cards.get(cid)
                if not cd:
                    out.append({"task": row["id"], "must": m, "card": cid, "where": "no-card"})
                    tally["no-card"] += 1
                    continue
                cs = set(cd["concerns"])
                where = ("chosen" if cs & set(chosen) else "neighbour" if cs & neigh
                         else "suggested" if cs & sugg else "outside")
                verdict = where if cd["scope"] == "portable" else f"{where}+internal"
                tally[verdict] += 1
                out.append({"task": row["id"], "must": m, "card": cid, "type": cd["type"], "tier": cd["tier"],
                            "scope": cd["scope"], "concerns": cd["concerns"], "where": verdict,
                            "bm25_rank_of_all": rank.get(cid), "of": len(ranked),
                            "score": round(-dict((c, s) for s, c in ranked).get(cid, 0), 2)})
    for o in out:
        print(json.dumps(o))
    print(dict(tally))


if __name__ == "__main__":
    main(*sys.argv[1:4])
