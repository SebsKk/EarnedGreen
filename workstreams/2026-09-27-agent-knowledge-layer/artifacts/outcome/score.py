"""The pre-registered analysis of the outcome test (see PREREGISTRATION.md). Written before any
held-out plan was graded; validated on synthetic verdicts (`python score.py --selftest`).

  python score.py <set> <verdicts A> <verdicts B>

Verdicts: {"grader": ..., "verdicts": {"<task>": {"<pid>": {"<did>": "addressed" | "missed"}}}}
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ART = HERE.parent
GOOD_MIN, HOLLOW_MAX = 0.70, 0.30


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def calibrated(v: dict, pids: dict, dids: list) -> bool:
    inv = {src: pid for pid, src in pids.items()}
    share = lambda src: sum(v.get(inv[src], {}).get(d) == "addressed" for d in dids) / len(dids)  # noqa: E731
    return share("calibration-good") >= GOOD_MIN and share("calibration-hollow") <= HOLLOW_MAX


def sign_flip_p(diffs: list[float]) -> float:
    """One-sided exact p for mean(diffs) > 0 under random sign flips of each task's difference."""
    obs = sum(diffs)
    hits = sum(1 for signs in itertools.product((1, -1), repeat=len(diffs))
               if sum(s * d for s, d in zip(signs, diffs)) >= obs - 1e-12)
    return hits / 2 ** len(diffs)


def analyse(key: dict, defects: dict, graders: list[dict], runs: dict, classes: dict, use: tuple[int, ...]) -> dict:
    per_task, dropped, cal = {}, [], {}
    for task, pids in key.items():
        dids = defects[task]
        ok = [g for g in use if calibrated(graders[g].get(task, {}), pids, dids)]
        cal[task] = ok
        if not ok:
            dropped.append(task)
            continue
        arms = {"control": [], "treatment": []}
        for pid, src in pids.items():
            if src.startswith("calibration"):
                continue
            missed = sum(1 for d in dids
                         if not all(graders[g].get(task, {}).get(pid, {}).get(d) == "addressed" for g in ok))
            arms[runs[src]["arm"]].append(missed)
        if arms["control"] and arms["treatment"]:
            per_task[task] = {a: sum(v) / len(v) for a, v in arms.items()} | {"n": {a: len(v) for a, v in arms.items()},
                                                                             "defects": len(dids), "class": classes[task]}
    mc = sum(v["control"] for v in per_task.values()) / len(per_task) if per_task else None
    mt = sum(v["treatment"] for v in per_task.values()) / len(per_task) if per_task else None
    diffs = [v["control"] - v["treatment"] for v in per_task.values()]
    rel = (mc - mt) / mc if mc else None
    p = sign_flip_p(diffs) if diffs else None
    verdict = ("insufficient" if len(per_task) < 8 else
               "SUCCESS" if (rel is not None and rel >= 0.20 and p < 0.05) else "null")
    return {"tasks_retained": len(per_task), "dropped": dropped, "calibrated_graders": cal,
            "mean_missed_control": mc, "mean_missed_treatment": mt, "relative_reduction": rel,
            "p_one_sided": p, "verdict": verdict, "per_task": per_task,
            "better_worse_tie": [sum(d > 0 for d in diffs), sum(d < 0 for d in diffs), sum(d == 0 for d in diffs)]}


def agreement(key, defects, graders) -> dict:
    a = b = both = neither = 0
    for task, pids in key.items():
        for pid in pids:
            for d in defects[task]:
                x = graders[0].get(task, {}).get(pid, {}).get(d) == "addressed"
                y = graders[1].get(task, {}).get(pid, {}).get(d) == "addressed"
                a += x and not y
                b += y and not x
                both += x and y
                neither += not x and not y
    n = a + b + both + neither
    po = (both + neither) / n
    pe = ((both + a) / n) * ((both + b) / n) + ((neither + b) / n) * ((neither + a) / n)
    return {"judgements": n, "raw_agreement": round(po, 3), "cohen_kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None}


def main(name: str, va: str, vb: str) -> None:
    out = HERE / name
    key = load(out / "grade-key.json")["key"]
    packets = {p["task"]: p for p in load(out / "grade-packets.json")["packets"]}
    defects = {t: [d["did"] for d in p["defects"]] for t, p in packets.items()}
    graders = [load(va)["verdicts"], load(vb)["verdicts"]]
    runs = load(out / "runs-summary.json")
    classes = {t["id"]: t.get("grounding", "all") for t in load(ART / "sealed" / f"eval-{name}.json")["tasks"]}
    primary = analyse(key, defects, graders, runs, classes, (0, 1))
    report = {"primary": primary,
              "grader_a_alone": analyse(key, defects, graders, runs, classes, (0,)),
              "grader_b_alone": analyse(key, defects, graders, runs, classes, (1,)),
              "agreement": agreement(key, defects, graders),
              "by_class": {c: {"control": sum(v["control"] for v in primary["per_task"].values() if v["class"] == c),
                               "treatment": sum(v["treatment"] for v in primary["per_task"].values() if v["class"] == c),
                               "tasks": sum(1 for v in primary["per_task"].values() if v["class"] == c)}
                           for c in sorted(set(classes.values()))}}
    (out / "outcome-result.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    p = primary
    print(f"PRIMARY: {p['verdict']} | tasks {p['tasks_retained']} (dropped {p['dropped']}) | missed per plan: "
          f"control {p['mean_missed_control']:.3f}, treatment {p['mean_missed_treatment']:.3f} | relative reduction "
          f"{p['relative_reduction']:.3f} | p = {p['p_one_sided']:.4f} | tasks better/worse/tie {p['better_worse_tie']}")
    for g in ("grader_a_alone", "grader_b_alone"):
        q = report[g]
        print(f"{g}: {q['verdict']} | control {q['mean_missed_control']:.3f} treatment {q['mean_missed_treatment']:.3f} "
              f"rel {q['relative_reduction']:.3f} p {q['p_one_sided']:.4f} dropped {q['dropped']}")
    print("agreement:", report["agreement"], "| by class:", report["by_class"])


def selftest() -> None:
    """Synthetic verdicts with known answers: the analysis must say SUCCESS, null, and drop correctly."""
    tasks = [f"t{i}" for i in range(10)]
    key = {t: {"P1": "calibration-good", "P2": "calibration-hollow", "P3": f"{t}.c.1", "P4": f"{t}.c.2",
               "P5": f"{t}.t.1", "P6": f"{t}.t.2"} for t in tasks}
    runs = {f"{t}.{a}.{i}": {"arm": "control" if a == "c" else "treatment"} for t in tasks for a in "ct" for i in (1, 2)}
    defects = {t: ["d1", "d2", "d3"] for t in tasks}
    classes = {t: "x" for t in tasks}

    def verdicts(treat_addresses: int, ctrl_addresses: int, bad_cal: set = frozenset()):
        v = {}
        for t in tasks:
            v[t] = {"P1": {d: "addressed" for d in defects[t]}, "P2": {d: "missed" for d in defects[t]}}
            if t in bad_cal:
                v[t]["P2"] = {d: "addressed" for d in defects[t]}
            for pid, n in (("P3", ctrl_addresses), ("P4", ctrl_addresses), ("P5", treat_addresses), ("P6", treat_addresses)):
                v[t][pid] = {d: ("addressed" if i < n else "missed") for i, d in enumerate(defects[t])}
        return v
    win = analyse(key, defects, [verdicts(3, 1), verdicts(3, 1)], runs, classes, (0, 1))
    tie = analyse(key, defects, [verdicts(2, 2), verdicts(2, 2)], runs, classes, (0, 1))
    worse = analyse(key, defects, [verdicts(1, 3), verdicts(1, 3)], runs, classes, (0, 1))
    drop = analyse(key, defects, [verdicts(3, 1, {"t0", "t1"}), verdicts(3, 1, {"t0"})], runs, classes, (0, 1))
    strict = analyse(key, defects, [verdicts(3, 1), verdicts(2, 1)], runs, classes, (0, 1))
    checks = [("treatment addresses more -> SUCCESS", win["verdict"] == "SUCCESS" and win["p_one_sided"] < 0.01),
              ("equal -> null, p = 1", tie["verdict"] == "null" and tie["p_one_sided"] == 1.0),
              ("treatment worse -> null", worse["verdict"] == "null"),
              ("a task both graders fail calibration on is dropped; one grader's failure keeps the other",
               drop["dropped"] == ["t0"] and drop["calibrated_graders"]["t1"] == [1]),
              ("addressed needs both calibrated graders", abs(strict["mean_missed_treatment"] - 1.0) < 1e-9),
              ("sign-flip p exact", abs(sign_flip_p([1, 1, 1]) - 0.125) < 1e-12)]
    for name, ok in checks:
        print(("ok   " if ok else "FAIL ") + name)
    print(f"{sum(ok for _, ok in checks)}/{len(checks)} selftest checks passed")


if __name__ == "__main__":
    selftest() if sys.argv[1] == "--selftest" else main(*sys.argv[1:4])
