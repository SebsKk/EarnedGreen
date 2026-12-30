"""The pre-registered bars of the retrieval push to 0.95 (retrieval-095/PREREGISTRATION.md).

Written before any TUNE or CONFIRM run. Same discard rules and nulls as ../bars.py; only the
thresholds differ, and the Wilson interval is always reported.

  python -B bars095.py <set> <graded dir> <choices> <caller choices>

(1) graded recall of `layer` >= 0.95 overall
(2) graded recall of `layer` >= 0.90 in each class (the sealed task's `grounding`)
(3) at most 2 irrelevant cards in `layer` in every task
(4) graded recall of `layer` beats `random` and `core`, and the covers-based layer recall is above
    the 95th percentile of 2,000 random draws from the chosen concerns at the same lengths
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ART = HERE.parent
REPO = ART.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def wilson(found: int, n: int, z: float = 1.96) -> list:
    if not n:
        return [None, None]
    p = found / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 3), round(centre + half, 3)]


def main(name, graded, choices_path, opened_path):
    out = ART / "graded" / graded
    key = load(out / "key.json")["key"]
    rp = {p["task"]: p for p in load(out / "recall-packets.json")["packets"]}
    rv = load(out / "recall-verdicts.json")["verdicts"]
    pv = load(out / "precision-verdicts.json")["verdicts"]
    tasks = {t["id"]: t for t in load(ART / "sealed" / f"eval-{name}.json")["tasks"]}
    choices = load(ART / choices_path)["choices"]
    opened = load(ART / opened_path)["opened"]
    cards = K.Knowledge(REPO).cards()

    recall, per_task_irrelevant, per_task_missed, discarded = {}, {}, {}, []
    for t, labels in key.items():
        cls = tasks[t].get("grounding", "all")
        mids = [m["mid"] for m in rp[t]["must"]]
        ctl = rv.get(t, {}).get("LC", [])
        if mids and (mids[0] not in ctl or len(ctl) > 1):
            discarded.append(f"{t}: recall control failed")
            continue
        for lab, rk in labels.items():
            found = set(rv.get(t, {}).get(lab, [])) & set(mids)
            for c in (cls, "overall"):
                r = recall.setdefault(c, {}).setdefault(rk, [0, 0])
                r[0] += len(found)
                r[1] += len(mids)
            if rk == "layer":
                per_task_missed[t] = sorted(set(mids) - found)
        p = pv.get(t, {})
        control = next((p[lab].get("control-offtopic") for lab in p if "control-offtopic" in p[lab]), None)
        if control != "irrelevant":
            discarded.append(f"{t}: precision control failed")
            continue
        lab = next(label for label, rk in labels.items() if rk == "layer")
        per_task_irrelevant[t] = sum(1 for cid, v in p.get(lab, {}).items()
                                     if cid != "control-offtopic" and v == "irrelevant")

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

    rec = {c: {rk: {"found": f, "must": n, "recall": round(f / n, 3) if n else None, "wilson95": wilson(f, n)}
               for rk, (f, n) in v.items()} for c, v in recall.items()}
    o = rec["overall"]
    classes = [c for c in rec if c != "overall"]
    bar1 = o["layer"]["recall"] is not None and o["layer"]["recall"] >= 0.95
    bar2 = all(rec[c]["layer"]["recall"] is not None and rec[c]["layer"]["recall"] >= 0.90 for c in classes)
    bar3 = bool(per_task_irrelevant) and all(x <= 2 for x in per_task_irrelevant.values())
    bar4 = (o["layer"]["found"] > o["random"]["found"] and o["layer"]["found"] > o["core"]["found"]
            and layer_hits > p95)
    report = {"set": name, "graded": graded, "recall": rec,
              "opened_per_task": {t: len(set(opened.get(t, []))) for t in key},
              "irrelevant_per_task": per_task_irrelevant, "missed_per_task": per_task_missed,
              "covers": {"layer": layer_hits, "evaluable": sum(map(len, evaluable.values())),
                         "random_mean": round(sum(draws) / len(draws), 2), "random_p95": p95, "random_max": draws[-1]},
              "bars": {"1_recall_0.95_overall": bar1, "2_recall_0.90_each_class": bar2,
                       "3_at_most_2_irrelevant_every_task": bar3, "4_nulls_beaten": bar4},
              "discarded": discarded}
    (out / "bars095.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("recall", "bars", "discarded")}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:5])
