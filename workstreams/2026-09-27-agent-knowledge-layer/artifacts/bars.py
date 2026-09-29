"""The pre-registered bars for a graded run (written before the held-out run; see README).

  python bars.py <set> <graded dir> <choices> <caller choices>

(1) graded recall of `layer` >= 0.8 overall and in each class (the sealed task's `grounding`)
(2) at most 2 irrelevant cards in `layer` in every task
(3) graded recall of `layer` beats `random` and `core`; and the covers-based layer recall is
    above the 95th percentile of 2,000 random draws from the chosen concerns at the same lengths
Discards follow eval_graded.score's rules (a failed recall control drops the task from recall
and precision; a failed precision control drops precision only).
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


def main(name, graded, choices_path, opened_path):
    out = HERE / "graded" / graded
    key = load(out / "key.json")["key"]
    rp = {p["task"]: p for p in load(out / "recall-packets.json")["packets"]}
    rv = load(out / "recall-verdicts.json")["verdicts"]
    pv = load(out / "precision-verdicts.json")["verdicts"]
    tasks = {t["id"]: t for t in load(HERE / "sealed" / f"eval-{name}.json")["tasks"]}
    choices = load(HERE / choices_path)["choices"]
    opened = load(HERE / opened_path)["opened"]
    cards = K.Knowledge(REPO).cards()

    recall = {}            # class -> ranker -> [found, must]
    per_task_irrelevant, discarded = {}, []
    for t, labels in key.items():
        cls = tasks[t].get("grounding", "all")
        mids = [m["mid"] for m in rp[t]["must"]]
        ctl = rv.get(t, {}).get("LC", [])
        if mids and (mids[0] not in ctl or len(ctl) > 1):
            discarded.append(f"{t}: recall control failed")
            continue
        for lab, rk in labels.items():
            for c in (cls, "overall"):
                r = recall.setdefault(c, {}).setdefault(rk, [0, 0])
                r[0] += len(set(rv.get(t, {}).get(lab, [])) & set(mids))
                r[1] += len(mids)
        p = pv.get(t, {})
        control = next((p[lab].get("control-offtopic") for lab in p if "control-offtopic" in p[lab]), None)
        if control != "irrelevant":
            discarded.append(f"{t}: precision control failed")
            continue
        lab = next(label for label, rk in labels.items() if rk == "layer")
        per_task_irrelevant[t] = sum(1 for cid, v in p.get(lab, {}).items() if cid != "control-offtopic" and v == "irrelevant")

    covers = {}
    for cid, cd in cards.items():
        for m in cd.get("covers", []):
            covers.setdefault(m, set()).add(cid)
    evaluable = {t: [m for m in tasks[t]["must_surface"] if m in covers] for t in key}
    layer_hits = sum(bool(covers[m] & set(opened.get(t, []))) for t in key for m in evaluable[t])
    rng, draws = random.Random(2026), []
    for _ in range(2000):
        hits = 0
        for t in key:
            pool = sorted(c for c, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                          and set(cd["concerns"]) & set(choices.get(t, [])))
            s = set(rng.sample(pool, min(len(pool), len(set(opened.get(t, []))))))
            hits += sum(bool(covers[m] & s) for m in evaluable[t])
        draws.append(hits)
    draws.sort()
    p95 = draws[int(0.95 * len(draws))]

    rec = {c: {rk: (f, n, round(f / n, 3) if n else None) for rk, (f, n) in v.items()} for c, v in recall.items()}
    bar1 = all(v["layer"][2] is not None and v["layer"][2] >= 0.8 for v in rec.values())
    bar2 = bool(per_task_irrelevant) and all(x <= 2 for x in per_task_irrelevant.values())
    o = rec["overall"]
    bar3 = o["layer"][0] > o["random"][0] and o["layer"][0] > o["core"][0] and layer_hits > p95
    report = {"set": name, "graded": graded, "recall": rec, "irrelevant_per_task": per_task_irrelevant,
              "covers": {"layer": layer_hits, "evaluable": sum(map(len, evaluable.values())),
                         "random_mean": round(sum(draws) / len(draws), 2), "random_p95": p95, "random_max": draws[-1]},
              "bars": {"1_recall_0.8_overall_and_each_class": bar1, "2_at_most_2_irrelevant_every_task": bar2,
                       "3_nulls_beaten": bar3},
              "discarded": discarded}
    (out / "bars.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:5])
