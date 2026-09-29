#!/usr/bin/env python3
"""Build TUNE and CONFIRM from the three sealed pools and the blind review.

Written before review-pools.json exists (see PREREGISTRATION.md). Applies the review's
drops, label changes and text fixes into new files (the pools stay unchanged), validates,
then splits the survivors with a fixed seed, stratified by pool x grounding.
Prints counts and hashes only, never task contents.

    python -B make_sets.py            # dry run: counts only, writes nothing
    python -B make_sets.py --write
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ART = HERE.parent
SEALED = ART / "sealed"
SEED = 20260928
POOLS = ["pool-A.json", "pool-B.json", "pool-C.json"]
POOL_HASHES = {
    "pool-A.json": "440ae3400833cc7e31a24b63eaa7eb6d39c9354ad1a44319fcb26baad24a2703",
    "pool-B.json": "8434e8bf40ae448d454c611ced760609f530547ccb8d5fb9bb2874ba66059744",
    "pool-C.json": "00b26459259d7450e42d0267012b82c6c6a258e735e739b995236433b2ffde1c",
}
BANNED = ["grader", "oracle", "earned", "vacuous", "provenance", "instrument", "hollow",
          "coverage manifest", "calibration gate", "canary", "frozen suite"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory_ids() -> set[str]:
    ids = set()
    for g in ("G1", "G2", "G3"):
        data = json.loads((ART / f"inventory-{g}.json").read_text(encoding="utf-8"))
        ids |= {i["id"] for i in data["items"]}
    return ids


def main() -> int:
    write = "--write" in sys.argv
    for name, digest in POOL_HASHES.items():
        if sha(SEALED / name) != digest:
            print(f"ABORT: {name} changed since it was sealed")
            return 2
    tasks = {t["id"]: t for name in POOLS
             for t in json.loads((SEALED / name).read_text(encoding="utf-8"))["tasks"]}
    review = json.loads((SEALED / "review-pools.json").read_text(encoding="utf-8"))
    log: list[str] = []

    drop = {d["id"] for d in review.get("drop", [])}
    for group in review.get("duplicates", []):
        drop |= set(group.get("drop", []))
    unknown = [i for i in drop if i not in tasks]
    if unknown:
        print(f"ABORT: review drops unknown ids {unknown}")
        return 2
    for i in sorted(drop):
        log.append(f"drop {i}")
        tasks.pop(i)

    inv = inventory_ids()
    for ch in review.get("label_changes", []):
        t = tasks.get(ch["id"])
        if t is None:
            log.append(f"skip label change on dropped {ch['id']}")
            continue
        item, action = ch["item"], ch["action"]
        if item not in inv:
            print(f"ABORT: label change names unknown inventory item {item}")
            return 2
        if action == "remove":
            t["must_surface"] = [x for x in t["must_surface"] if x != item]
        elif action == "to_acceptable":
            t["must_surface"] = [x for x in t["must_surface"] if x != item]
            t["acceptable"] = list(dict.fromkeys(t.get("acceptable", []) + [item]))
        elif action == "add":
            t["must_surface"] = list(dict.fromkeys(t["must_surface"] + [item]))
            t["acceptable"] = [x for x in t.get("acceptable", []) if x != item]
        else:
            print(f"ABORT: unknown action {action}")
            return 2
        log.append(f"label {action} {ch['id']}")
    for fx in review.get("text_fixes", []):
        t = tasks.get(fx["id"])
        if t is None:
            log.append(f"skip text fix on dropped {fx['id']}")
            continue
        if fx["field"] not in ("task_text", "plan_defects"):
            print(f"ABORT: text fix on unexpected field {fx['field']}")
            return 2
        t[fx["field"]] = fx["new_text"]
        log.append(f"text {fx['field']} {fx['id']}")

    problems = []
    for t in tasks.values():
        ms = t["must_surface"]
        if ms and not 2 <= len(ms) <= 5:
            problems.append(f"{t['id']}: {len(ms)} must_surface items")
        if any(x not in inv for x in ms + t.get("acceptable", [])):
            problems.append(f"{t['id']}: unknown inventory id")
        low = t["task_text"].lower()
        if any(b in low for b in BANNED):
            problems.append(f"{t['id']}: banned vocabulary")
        if not 2 <= len(t["plan_defects"]) <= 4:
            problems.append(f"{t['id']}: {len(t['plan_defects'])} plan_defects")
    if problems:
        print("ABORT: validation\n  " + "\n  ".join(problems))
        return 2

    n = len(tasks)
    if n < 48:
        print(f"STOP: only {n} tasks survive (pre-registered minimum 48)")
        return 3
    n_confirm = 36 if n < 54 else max(36, round(2 * n / 3))
    strata: dict[tuple, list[str]] = {}
    for t in tasks.values():
        strata.setdefault((t["pool"], t["grounding"]), []).append(t["id"])
    rng = random.Random(SEED)
    keys = sorted(strata)
    for k in keys:
        strata[k].sort()
        rng.shuffle(strata[k])
    # largest-remainder allocation of CONFIRM seats across strata
    quota = {k: len(strata[k]) * n_confirm / n for k in keys}
    seats = {k: int(quota[k]) for k in keys}
    for k in sorted(keys, key=lambda k: (-(quota[k] - seats[k]), k))[: n_confirm - sum(seats.values())]:
        seats[k] += 1
    confirm_ids = [i for k in keys for i in strata[k][: seats[k]]]
    tune_ids = [i for k in keys for i in strata[k][seats[k]:]]

    def build(ids: list[str], name: str) -> list[dict]:
        out = []
        for j, i in enumerate(sorted(ids), 1):
            t = dict(tasks[i])
            t["source_id"], t["id"], t["set"] = i, f"{name}-{j:02d}", name
            out.append(t)
        return out

    sets = {"tune": build(tune_ids, "tune"), "confirm": build(confirm_ids, "confirm")}
    for name, rows in sets.items():
        items = sum(len(t["must_surface"]) for t in rows)
        rec = sum(1 for t in rows if t["grounding"] == "recorded")
        print(f"{name}: {len(rows)} tasks ({rec} recorded, {len(rows) - rec} transposed), {items} must_surface, "
              f"{sum(1 for t in rows if not t['must_surface'])} empty")
    print(f"applied: {len(log)} changes ({sum(1 for l in log if l.startswith('drop'))} drops)")
    if not write:
        print("dry run: nothing written")
        return 0
    meta = {"built_by": "make_sets.py", "seed": SEED, "pool_hashes": POOL_HASHES,
            "review_sha256": sha(SEALED / "review-pools.json")}
    for name, rows in sets.items():
        (SEALED / f"eval-{name}.json").write_text(
            json.dumps({**meta, "set": name, "tasks": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        (SEALED / f"tasks-only-{name}.json").write_text(
            json.dumps({"tasks": [{"id": t["id"], "task_text": t["task_text"]} for t in rows]},
                       indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"eval-{name}.json sha256 {sha(SEALED / f'eval-{name}.json')}")
    (HERE / "make-sets-log.json").write_text(json.dumps({**meta, "changes": log}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
