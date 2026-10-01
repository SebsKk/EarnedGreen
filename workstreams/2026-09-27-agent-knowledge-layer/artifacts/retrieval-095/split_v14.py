"""v14 (amendment 7): split every multi-idea card, driven through `knowledge split` (awbp/knowledge.py).

  python -B split_v14.py audit-batches      catalogue.json and two independent audit rounds over every current
                                            portable card: audit-X1..X3.json and audit-Y1..Y3.json (the same
                                            cards, grouped differently, so no auditor pair shares a batch)
  python -B split_v14.py decide             checks decisions-X*.json and decisions-Y*.json; both split: split,
                                            both one: one, else tiebreak.json for a third auditor
  python -B split_v14.py writer-batches     after decisions-T.json (if any): decisions.json and write-W1..Wn.json
  python -B split_v14.py specs              collects specs-W*.json and dry-runs every spec through split_plan
                                            (with provisional covers: the parent keeps all), lists problems
  python -B split_v14.py covers-batches     covers.json: each split's resulting cards and the parent's covers ids
                                            with their inventory statements, for two independent mappers
  python -B split_v14.py reaudit-batches    after covers-map-A.json and -B.json: reaudit-R1-n.json, each split's parent
                                            as it is, the resulting cards exactly as split would write them and
                                            the placement report
  python -B split_v14.py apply              refuses unless every resulting card has a PASS (verdicts-R*.json,
                                            later rounds override); backs up every parent, splits, promotes the
                                            new cards
  python -B split_v14.py restore            puts the parents back from the backup and removes the new cards

Nothing here is specific to a card: every rule lives in knowledge.split_plan, this script only routes files.
"""
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
ART = HERE.parent
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402

OUT = HERE / "split-v14"
AUDITORS = 3
WRITERS = 6
REAUDITORS = 4
LISTS = ("do", "check", "limits", "claims")
SEED = 20261001


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _dump(p, obj):
    Path(p).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _kb():
    return K.Knowledge(REPO)


def _portable(kb=None):
    cards = (kb or _kb()).cards()
    return {cid: cd for cid, cd in sorted(cards.items()) if cd["status"] == "current" and cd["scope"] == "portable"}


def _reading(cd, situations=False):
    drop = {"_file", "covers"} | (set() if situations else {"situations"})
    return {k: v for k, v in cd.items() if k not in drop}


def audit_batches():
    OUT.mkdir(exist_ok=True)
    cards = _portable()
    _dump(OUT / "catalogue.json", [{"id": c, "title": d["title"], "when": d["applies_when"], "summary": d["summary"]}
                                   for c, d in cards.items()])
    ids = list(cards)
    shuffled = ids[:]
    random.Random(SEED).shuffle(shuffled)
    for i in range(AUDITORS):
        _dump(OUT / f"audit-X{i + 1}.json", [_reading(cards[c]) for c in ids[i::AUDITORS]])
        _dump(OUT / f"audit-Y{i + 1}.json", [_reading(cards[c]) for c in shuffled[i::AUDITORS]])
    print(len(ids), "cards,", AUDITORS, "auditors per round, 2 rounds")


def _decision_problems(row, card):
    e = []
    if row.get("verdict") not in ("one", "split"):
        return [f"{row.get('id')}: verdict must be one or split"]
    ideas = row.get("ideas")
    if not isinstance(ideas, list):
        return [f"{row['id']}: ideas must be a list"]
    if row["verdict"] == "one":
        return [] if not ideas else [f"{row['id']}: a one-idea card lists no ideas"]
    if len(ideas) < 2:
        return [f"{row['id']}: a split names at least two ideas"]
    for f in LISTS:
        n = len(card.get(f) or [])
        seen = set()
        for k, idea in enumerate(ideas):
            for x in idea.get(f, []) or []:
                if isinstance(x, bool) or not isinstance(x, int) or not 0 <= x < n:
                    e.append(f"{row['id']}: ideas[{k}].{f} has {x!r}, outside 0 to {n - 1}")
                else:
                    seen.add(x)
        if set(range(n)) - seen:
            e.append(f"{row['id']}: {f} {sorted(set(range(n)) - seen)} placed in no idea")
    return e


def _round(prefix, cards):
    rows, e = {}, []
    for p in sorted(OUT.glob(f"decisions-{prefix}*.json")):
        for row in _load(p):
            if row.get("id") in rows:
                e.append(f"{prefix}: {row.get('id')} decided twice")
            rows[row.get("id")] = row
    missing = sorted(set(cards) - set(rows))
    extra = sorted(set(rows) - set(cards))
    if missing or extra:
        e.append(f"{prefix}: missing {missing} extra {extra}")
    for cid, row in rows.items():
        if cid in cards:
            e += [f"{prefix} {p}" for p in _decision_problems(row, cards[cid])]
    return rows, e


def decide():
    cards = _portable()
    x, ex = _round("X", cards)
    y, ey = _round("Y", cards)
    if ex or ey:
        print("\n".join(ex + ey))
        raise SystemExit("decision files have problems")
    both = {c for c in cards if x[c]["verdict"] == y[c]["verdict"] == "split"}
    neither = {c for c in cards if x[c]["verdict"] == y[c]["verdict"] == "one"}
    tie = sorted(set(cards) - both - neither)
    _dump(OUT / "tiebreak.json", [{"card": _reading(cards[c]), "auditor_a": x[c], "auditor_b": y[c]} for c in tie])
    print(f"split by both: {len(both)}, one by both: {len(neither)}, tie: {len(tie)}")
    print("agreement:", round((len(both) + len(neither)) / len(cards), 3))
    return x, y, both, tie


def writer_batches():
    cards = _portable()
    x, y, both, tie = decide()
    t = {}
    if tie:
        for row in _load(OUT / "decisions-T.json"):
            t[row["id"]] = row
        assert set(t) == set(tie), f"tie-break covers {sorted(set(t) ^ set(tie))} wrongly"
        for cid, row in t.items():
            p = _decision_problems(row, cards[cid])
            assert not p, p
    split = sorted(both | {c for c, r in t.items() if r["verdict"] == "split"})
    final = {c: {"verdict": "split" if c in split else "one",
                 "by": "both" if c in both else ("tie-break" if c in t else "both"),
                 "auditor_a": x[c], "auditor_b": y[c], **({"tie_break": t[c]} if c in t else {})} for c in cards}
    _dump(OUT / "decisions.json", final)
    for i in range(WRITERS):
        _dump(OUT / f"write-W{i + 1}.json", [{"card": _reading(cards[c], situations=True),
                                               "decisions": [d for d in (x[c], y[c], t.get(c)) if d and d["verdict"] == "split"]}
                                              for c in split[i::WRITERS]])
    print(len(split), "cards to split in", WRITERS, "writer batches")


def _specs():
    specs = {}
    for p in sorted(OUT.glob("specs-W*.json")):
        for s in _load(p):
            assert s["parent"] not in specs, f"{s['parent']} spec given twice"
            specs[s["parent"]] = s
    for p in sorted(OUT.glob("specfix-R*.json")):            # re-written specs from fix rounds override
        for s in _load(p):
            specs[s["parent"]] = s
    return specs


def _with_covers(spec, parent, covers_map=None):
    s = json.loads(json.dumps(spec))
    for i, row in enumerate(s["cards"]):
        if covers_map is not None:
            row["covers"] = covers_map.get(row["id"], [])
        else:
            row["covers"] = list(parent.get("covers") or []) if i == 0 else []
    return s


def check_specs(path):
    """For a writer: dry-run the specs in one file (provisional covers, so covers never show); print problems."""
    kb = _kb()
    cards = kb.cards()
    problems = []
    for spec in _load(path):
        pid = spec.get("parent")
        if pid not in cards:
            problems.append(f"{pid}: not a card")
            continue
        try:
            K.split_plan(kb, _with_covers(spec, cards[pid]))
        except K.KnowledgeError as exc:
            problems.append(f"{pid}: {exc}")
    print("\n".join(problems) or "all specs in the file dry-run clean")
    return problems


def specs():
    kb = _kb()
    cards = kb.cards()
    final = _load(OUT / "decisions.json")
    want = {c for c, d in final.items() if d["verdict"] == "split"}
    got = _specs()
    problems = []
    if set(got) != want:
        problems.append(f"specs for {sorted(set(got))} but splits decided for {sorted(want)}: "
                        f"missing {sorted(want - set(got))} extra {sorted(set(got) - want)}")
    new_ids = {}
    for pid, spec in sorted(got.items()):
        for row in spec.get("cards", [])[1:]:
            if row.get("id") in new_ids:
                problems.append(f"{row.get('id')} is a new id in both {new_ids[row['id']]} and {pid}")
            new_ids[row.get("id")] = pid
        try:
            K.split_plan(kb, _with_covers(spec, cards[pid]))
        except K.KnowledgeError as exc:
            problems.append(f"{pid}: {exc}")
    print("\n".join(problems) or f"all {len(got)} specs dry-run clean ({len(new_ids)} new cards)")
    return problems


def _inventory():
    inv = {}
    for g in ("G1", "G2", "G3"):
        for it in _load(ART / f"inventory-{g}.json")["items"]:
            inv[it["id"]] = it["statement"]
    return inv


def covers_batches():
    """covers.json: every split's resulting cards and the parent's covers ids with their statements. Two
    mappers each map all of it (covers-map-A.json, covers-map-B.json: {parent: {card id: [covers ids]}})."""
    kb = _kb()
    cards = kb.cards()
    inv = _inventory()
    entries = []
    for pid, spec in sorted(_specs().items()):
        out, _report = K.split_plan(kb, _with_covers(spec, cards[pid]))
        entries.append({"parent": pid,
                        "covers": [{"id": c, "statement": inv.get(c, "(no statement recorded)")}
                                   for c in cards[pid].get("covers") or []],
                        "cards": [_reading(c) for c in out]})
    _dump(OUT / "covers.json", entries)
    print(len(entries), "splits,", sum(len(e["covers"]) for e in entries), "covers ids to place")


def _covers_maps():
    """Per split, per covers id: the cards both mappers gave it; when they share none, every card either gave
    it (so no id is lost). Every parent covers id must be placed by both maps."""
    cards = _kb().cards()
    a, b = _load(OUT / "covers-map-A.json")["map"], _load(OUT / "covers-map-B.json")["map"]
    final, report = {}, {"agreed": 0, "union": []}
    for pid in _specs():
        ids = [r["id"] for r in _specs()[pid]["cards"]]
        per = {cid: [] for cid in ids}
        for cov in cards[pid].get("covers") or []:
            in_a = {cid for cid in ids if cov in (a.get(pid, {}).get(cid) or [])}
            in_b = {cid for cid in ids if cov in (b.get(pid, {}).get(cid) or [])}
            assert in_a and in_b, f"{pid}: {cov} placed by {'neither' if not (in_a or in_b) else 'one'} map"
            chosen = (in_a & in_b) or (in_a | in_b)
            if in_a & in_b:
                report["agreed"] += 1
            else:
                report["union"].append(f"{pid}: {cov} -> {sorted(chosen)}")
            for cid in ids:
                if cid in chosen:
                    per[cid].append(cov)
        final[pid] = per
    _dump(OUT / "covers-final-report.json", report)
    return final


def _plans():
    kb = _kb()
    cards = kb.cards()
    maps = _covers_maps()
    plans = {}
    for pid, spec in sorted(_specs().items()):
        assert pid in maps, f"no covers map for {pid}"
        plans[pid] = (spec, *K.split_plan(kb, _with_covers(spec, cards[pid], maps[pid])))
    return plans


def reaudit_batches(round_no="1"):
    """reaudit-R<round>-<n>.json; from round 2 on, only splits with a card whose latest verdict is not PASS."""
    cards = _kb().cards()
    v = _verdicts()
    entries = [{"parent_before": _reading(cards[pid], situations=True),
                "cards_after": [_reading(c, situations=True) for c in out], "report": report}
               for pid, (_spec, out, report) in _plans().items()
               if round_no == "1" or any(v.get(c["id"], {}).get("verdict") != "PASS" for c in out)]
    n = min(REAUDITORS, len(entries))
    for i in range(n):
        _dump(OUT / f"reaudit-R{round_no}-{i + 1}.json", entries[i::n])
    print(len(entries), "splits in", n, "re-audit batches, round", round_no)


def _verdicts():
    v = {}
    for p in sorted(OUT.glob("verdicts-R*.json"), key=lambda q: (len(q.stem), q.stem)):
        for row in _load(p):
            v[row["id"]] = row
    return v


def apply():
    kb = _kb()
    plans = _plans()
    v = _verdicts()
    every = [c["id"] for _s, out, _r in plans.values() for c in out]
    bad = [c for c in every if v.get(c, {}).get("verdict") != "PASS"]
    assert not bad, f"not PASS: {bad}"
    backup = OUT / "backup"
    assert not backup.exists(), "a backup exists already: restore or remove it first"
    backup.mkdir()
    for pid in plans:
        shutil.copy2(kb.data / "cards" / f"{pid}.json", backup / f"{pid}.json")
    _dump(backup / "new-ids.json", [c["id"] for _s, out, _r in plans.values() for c in out[1:]])
    maps = _covers_maps()
    cards = kb.cards()
    for pid, (spec, _out, _report) in plans.items():
        K.split_card(kb, _with_covers(spec, cards[pid], maps[pid]))
    new = _load(backup / "new-ids.json")
    K.promote(kb, new)
    print("split", len(plans), "cards into", len(plans) + len(new), "; promoted", len(new))


def restore():
    kb = _kb()
    backup = OUT / "backup"
    for cid in _load(backup / "new-ids.json"):
        p = kb.data / "cards" / f"{cid}.json"
        if p.exists():
            p.unlink()
    for p in backup.glob("*.json"):
        if p.name != "new-ids.json":
            shutil.copy2(p, kb.data / "cards" / p.name)
    print("restored")


if __name__ == "__main__":
    if sys.argv[1] == "check-specs":
        raise SystemExit(1 if check_specs(sys.argv[2]) else 0)
    if sys.argv[1] == "reaudit-batches" and len(sys.argv) > 2:
        reaudit_batches(sys.argv[2])
        raise SystemExit(0)
    {"audit-batches": audit_batches, "decide": decide, "writer-batches": writer_batches, "specs": specs,
     "covers-batches": covers_batches, "reaudit-batches": reaudit_batches, "apply": apply,
     "restore": restore}[sys.argv[1]]()
