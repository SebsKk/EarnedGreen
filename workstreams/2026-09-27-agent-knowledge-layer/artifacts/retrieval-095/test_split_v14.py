#!/usr/bin/env python3
"""split_v14.py's own logic on fixtures (no card, no agent): the auditors' decisions are checked for shape
and full placement, and the two covers maps combine as stated (agreement, else union, never a lost id).

    python -B test_split_v14.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import split_v14 as S  # noqa: E402

PASS, FAIL = [], []
CARD = {"do": ["a", "b", "c"], "check": [{"text": "x", "kind": "mechanical"}], "limits": [], "claims": [1, 2]}


def check(label, cond, detail=""):
    (PASS if cond else FAIL).append(label + (f" ({detail})" if detail and not cond else ""))


def split_row(**over):
    row = {"id": "rule-x", "verdict": "split", "why": "w", "ideas": [
        {"name": "a", "moment": "m", "do": [0, 2], "check": [0], "limits": [], "claims": [0, 1]},
        {"name": "b", "moment": "n", "do": [1], "check": [], "limits": [], "claims": [0]}]}
    row.update(over)
    return row


def main() -> int:
    check("a full split passes", S._decision_problems(split_row(), CARD) == [])
    check("a one-idea verdict with no ideas passes",
          S._decision_problems({"id": "rule-x", "verdict": "one", "ideas": []}, CARD) == [])
    p = S._decision_problems({"id": "rule-x", "verdict": "one", "ideas": [{}]}, CARD)
    check("a one-idea verdict listing ideas is named", any("lists no ideas" in x for x in p), p)
    p = S._decision_problems({"id": "rule-x", "verdict": "maybe", "ideas": []}, CARD)
    check("a verdict other than one or split is named", any("one or split" in x for x in p), p)
    r = split_row()
    r["ideas"] = r["ideas"][:1]
    p = S._decision_problems(r, CARD)
    check("a split with one idea is named", any("at least two ideas" in x for x in p), p)
    r = split_row()
    r["ideas"][0]["do"] = [0]
    p = S._decision_problems(r, CARD)
    check("a do index placed in no idea is named", any("do [2] placed in no idea" in x for x in p), p)
    r = split_row()
    r["ideas"][1]["claims"] = [5]
    p = S._decision_problems(r, CARD)
    check("an index out of range is named", any("outside 0 to 1" in x for x in p), p)
    r = split_row()
    r["ideas"][1]["do"] = [True]
    p = S._decision_problems(r, CARD)
    check("a boolean index is named", any("True" in x for x in p), p)

    # covers maps: agreement wins; no shared card means the union; one map missing an id stops the run.
    with tempfile.TemporaryDirectory() as tmp:
        saved = (S.OUT, S._specs, S._kb, S._dump)
        S.OUT = Path(tmp)

        class KB:
            def cards(self):
                return {"rule-p": {"covers": ["c1", "c2", "c3"]}}
        S._kb = lambda: KB()
        S._specs = lambda: {"rule-p": {"cards": [{"id": "rule-p"}, {"id": "rule-q"}]}}
        try:
            def write(a, b):
                (S.OUT / "covers-map-A.json").write_text(json.dumps({"map": {"rule-p": a}}), encoding="utf-8")
                (S.OUT / "covers-map-B.json").write_text(json.dumps({"map": {"rule-p": b}}), encoding="utf-8")
            write({"rule-p": ["c1", "c2"], "rule-q": ["c3", "c1"]}, {"rule-p": ["c1"], "rule-q": ["c2", "c3"]})
            m = S._covers_maps()["rule-p"]
            check("an id both maps put on the same card goes there only (c1 on rule-p)",
                  "c1" in m["rule-p"] and "c1" not in m["rule-q"], m)
            check("an id the maps put on different cards goes to both (c2)", "c2" in m["rule-p"] and "c2" in m["rule-q"], m)
            check("an id both put on rule-q goes to rule-q (c3)", m["rule-q"].count("c3") == 1 and "c3" not in m["rule-p"], m)
            rep = json.loads((S.OUT / "covers-final-report.json").read_text(encoding="utf-8"))
            check("the report counts agreements and lists unions", rep["agreed"] == 2 and len(rep["union"]) == 1, rep)
            write({"rule-p": ["c1", "c2"], "rule-q": []}, {"rule-p": ["c1", "c2", "c3"], "rule-q": []})
            try:
                S._covers_maps()
                stopped = False
            except AssertionError as exc:
                stopped = "c3 placed by one map" in str(exc)
            check("an id one map left out stops the run (no silent loss)", stopped)
        finally:
            S.OUT, S._specs, S._kb, S._dump = saved

    for x in FAIL:
        print("FAIL", x)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
