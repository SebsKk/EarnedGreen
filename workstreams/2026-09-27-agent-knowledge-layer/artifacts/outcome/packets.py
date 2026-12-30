"""Blind grading packets for the outcome test (see PREREGISTRATION.md).

  python packets.py <set>

Per task: the task text, its sealed defects, and every completed plan of both arms plus the
known-good and known-hollow calibration plans, shuffled under neutral ids (seeded). Writes
<set>/grade-packets.json (what graders read) and <set>/grade-key.json (never shown to graders).
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ART = HERE.parent


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main(name: str) -> None:
    out = HERE / name
    runs = load(out / "runs-summary.json")
    calib = load(out / "calibration-plans.json")["plans"]
    tasks = load(ART / "sealed" / f"eval-{name}.json")["tasks"]
    packets, key = [], {}
    for t in tasks:
        entries = [(rid, r["plan"]) for rid, r in sorted(runs.items()) if r["task"] == t["id"] and r["plan"]]
        entries += [("calibration-good", calib[t["id"]]["good"]), ("calibration-hollow", calib[t["id"]]["hollow"])]
        random.Random(f"grade:{t['id']}").shuffle(entries)
        pids = {f"P{i + 1}": src for i, (src, _) in enumerate(entries)}
        key[t["id"]] = pids
        packets.append({"task": t["id"], "task_text": t["task_text"],
                        "defects": [{"did": f"d{i + 1}", "text": d} for i, d in enumerate(t["plan_defects"])],
                        "plans": [{"pid": pid, "text": text} for pid, (_, text) in zip(pids, entries)]})
    (out / "grade-packets.json").write_text(json.dumps({"set": name, "packets": packets}, indent=1, ensure_ascii=False),
                                            encoding="utf-8")
    (out / "grade-key.json").write_text(json.dumps({"set": name, "key": key}, indent=1), encoding="utf-8")
    print(f"{name}: {len(packets)} packets, {sum(len(p['plans']) for p in packets)} plans, "
          f"{sum(len(p['defects']) for p in packets)} defects")


if __name__ == "__main__":
    main(sys.argv[1])
