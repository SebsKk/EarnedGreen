"""v13 (amendment 6): card summary rewrite tooling.

  python -B summary_v13.py batches          write summary-v13/catalogue.json and batch-S1..S6.json (the inputs
                                            for the blind writers: cards only, no eval material)
  python -B summary_v13.py lint             mechanical form checks on the writers' summaries
  python -B summary_v13.py audit-batches   write audit-A1..A3.json: per card the full card, the old summary and
                                            the writer's new summary, for the independent verifier
  python -B summary_v13.py apply            write every verified summary into its card file (summary only);
                                            refuses unless every card has a PASS verdict
  python -B summary_v13.py restore          put every old summary back (from summary-v13/old-summaries.json)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402

OUT = HERE / "summary-v13"
WRITERS = [f"S{i}" for i in range(1, 7)]
AUDITORS = [f"A{i}" for i in range(1, 4)]


def _portable():
    cards = K.Knowledge(REPO).cards()
    return {cid: cd for cid, cd in sorted(cards.items()) if cd["status"] == "current" and cd["scope"] == "portable"}


def _reading(cd):
    return {k: v for k, v in cd.items() if k not in ("_file", "situations", "covers")}


def _load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def _dump(p, obj):
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def batches():
    cards = _portable()
    OUT.mkdir(exist_ok=True)
    _dump(OUT / "catalogue.json", [{"id": cid, "title": cd["title"], "when": cd["applies_when"],
                                    "summary": cd["summary"]} for cid, cd in cards.items()])
    _dump(OUT / "old-summaries.json", {cid: cd["summary"] for cid, cd in cards.items()})
    ids = list(cards)
    for i, w in enumerate(WRITERS):
        _dump(OUT / f"batch-{w}.json", [_reading(cards[cid]) for cid in ids[i::len(WRITERS)]])
    print(len(ids), "cards in", len(WRITERS), "batches")


def _new():
    new = {}
    for w in WRITERS:
        for row in _load(OUT / f"summaries-{w}.json"):
            assert row["id"] not in new, f"duplicate {row['id']}"
            new[row["id"]] = row
    return new


def audit_batches():
    cards = _portable()
    new = _new()
    missing = sorted(set(cards) - set(new))
    extra = sorted(set(new) - set(cards))
    assert not missing and not extra, f"missing {missing} extra {extra}"
    ids = list(cards)
    for i, a in enumerate(AUDITORS):
        _dump(OUT / f"audit-{a}.json", [{"card": {**_reading(cards[cid]), "summary": _old(cid)}, "old_summary": _old(cid),
                                         "new_summary": new[cid]["summary"], "kept_facts": new[cid].get("kept_facts")}
                                        for cid in ids[i::len(AUDITORS)]])
    print(len(ids), "cards in", len(AUDITORS), "audit batches")


def _verdicts():
    v = {}
    for a in AUDITORS:
        for row in _load(OUT / f"verdicts-{a}.json"):
            v[row["id"]] = row
    for p in sorted(OUT.glob("verdicts-R*.json")):      # re-verification rounds override earlier verdicts
        for row in _load(p):
            v[row["id"]] = row
    return v


def fix_batch(round_no):
    """fix-R<n>.json: every card whose latest verdict is not PASS, with its card, old summary, the summary that
    failed and the verifier's detail. The fixer writes fixes-R<n>.json; a fresh verifier then writes
    verdicts-R<n>.json from reverify-R<n>.json."""
    cards = _portable()
    new = _new()
    for p in sorted(OUT.glob("fixes-R*.json")):
        for row in _load(p):
            new[row["id"]] = row
    v = _verdicts()
    failed = [cid for cid in cards if v.get(cid, {}).get("verdict") != "PASS"]
    _dump(OUT / f"fix-R{round_no}.json", [{"card": {**_reading(cards[cid]), "summary": _old(cid)}, "old_summary": _old(cid),
                                           "failed_summary": new[cid]["summary"], "verdict": v.get(cid)}
                                          for cid in failed])
    print(len(failed), "to fix:", failed)


def reverify_batch(round_no):
    cards = _portable()
    fixes = {row["id"]: row for row in _load(OUT / f"fixes-R{round_no}.json")}
    asked = {e["card"]["id"] for e in _load(OUT / f"fix-R{round_no}.json")}
    assert set(fixes) == asked, f"fixes differ from the fix list: {sorted(set(fixes) ^ asked)}"
    assert not lint(fixes), "lint problems in the fixes"
    _dump(OUT / f"reverify-R{round_no}.json", [{"card": {**_reading(cards[cid]), "summary": _old(cid)}, "old_summary": _old(cid),
                                                "new_summary": fixes[cid]["summary"],
                                                "kept_facts": fixes[cid].get("kept_facts")} for cid in sorted(fixes)])
    print(len(fixes), "to re-verify")


def _old(cid):
    """The summary before v13: from the saved copy, so it stays right after apply has written new ones."""
    return _load(OUT / "old-summaries.json")[cid]


def _write_summary(cid, text):
    path = REPO / "Knowledge" / "data" / "cards" / f"{cid}.json"
    raw = _load(path)
    raw["summary"] = text
    path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def lint(rows=None):
    """Mechanical form checks on the new summaries (the same rules knowledge check applies, plus the brief's)."""
    import re
    old = _load(OUT / "old-summaries.json")
    rows = rows if rows is not None else _new()
    probs = []
    for cid, row in rows.items():
        s = row["summary"]
        if len(s) > 300:
            probs.append(f"{cid}: {len(s)} characters")
        if " - " in s or "–" in s or "—" in s:
            probs.append(f"{cid}: dash used as punctuation")
        if "\n" in s or s != s.strip():
            probs.append(f"{cid}: not one clean line")
        if re.search(r"\d", s) and not re.search(r"\d", old[cid]):
            probs.append(f"{cid}: digit the old summary did not have")
        if K.IMPERATIVE.search(s):
            probs.append(f"{cid}: agent-directed instruction text")
        if K.LINK.search(s):
            probs.append(f"{cid}: link")
        if any(m in s for m in K.MOJIBAKE):
            probs.append(f"{cid}: mojibake")
        if s == old[cid]:
            probs.append(f"{cid}: unchanged")
    print("\n".join(probs) or "lint clean", f"({len(rows)} summaries)")
    return probs


def apply():
    cards = _portable()
    new = _new()
    for p in sorted(OUT.glob("fixes-R*.json")):          # rewritten summaries from fix rounds
        for row in _load(p):
            new[row["id"]] = row
    v = _verdicts()
    bad = [cid for cid in cards if v.get(cid, {}).get("verdict") != "PASS"]
    assert not bad, f"not PASS: {bad}"
    assert not lint(new), "lint problems: nothing applied"
    for cid in cards:
        _write_summary(cid, new[cid]["summary"])
    print("applied", len(cards))


def restore():
    for cid, text in _load(OUT / "old-summaries.json").items():
        _write_summary(cid, text)
    print("restored")


if __name__ == "__main__":
    {"batches": batches, "audit-batches": audit_batches, "apply": apply, "restore": restore,
     "lint": lint, "fix-batch": lambda: fix_batch(sys.argv[2]),
     "reverify-batch": lambda: reverify_batch(sys.argv[2])}[sys.argv[1]]()
