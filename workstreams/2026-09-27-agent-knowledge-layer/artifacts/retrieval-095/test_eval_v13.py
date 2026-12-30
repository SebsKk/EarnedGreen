#!/usr/bin/env python3
"""The v13 caller check (amendment 6) in eval_graded.py, on fixtures (no sealed set, no agent, no network).

    python -B test_eval_v13.py

check10 accepts a well-formed answer and names each way one can be wrong (a card unmarked, a yes without a
reason naming one of the task's risks, too many maybes opened, a no opened, a yes left closed, risk count);
merge10 merges the parts only when every part is clean, and writes nothing otherwise.
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import eval_graded as E  # noqa: E402

PASS, FAIL = [], []
MENU = {"c1", "c2", "c3", "c4", "c5"}


def check(label, cond, detail=""):
    (PASS if cond else FAIL).append(label + (f" ({detail})" if detail and not cond else ""))


def good():
    return {"opened": {"t1": ["c1", "c2", "c3"]},
            "marks": {"t1": {"c1": "yes", "c2": "yes", "c3": "maybe", "c4": "maybe", "c5": "no"}},
            "risks": {"t1": ["R1: totals drift", "R2: errors swallowed", "R3: run twice differs"]},
            "reasons": {"t1": {"c1": "R1: compare against the old output first",
                               "c2": "R3: run it twice on the same input"}}}


def problems(mut):
    ch = good()
    mut(ch)
    return E.check10(ch, MENU, ["t1"])


def main() -> int:
    check("a well-formed answer has no problems", E.check10(good(), MENU, ["t1"]) == [], E.check10(good(), MENU, ["t1"]))

    p = problems(lambda c: c["marks"]["t1"].pop("c5"))
    check("an unmarked card is named", any("marks cover 4 of 5" in x for x in p), p)
    p = problems(lambda c: c["marks"]["t1"].update(c9="no"))
    check("a mark for a card not in the menu is named", any("unknown" in x for x in p), p)
    p = problems(lambda c: c["marks"]["t1"].update(c5="perhaps"))
    check("a mark other than yes, maybe or no is named", any("not yes, maybe or no" in x for x in p), p)
    p = problems(lambda c: c["reasons"]["t1"].pop("c2"))
    check("a yes without a reason is named", any("yes c2 has no reason" in x for x in p), p)
    p = problems(lambda c: c["reasons"]["t1"].update(c2="R7: names a risk the task does not have"))
    check("a reason naming a risk number the task lacks is named", any("yes c2 has no reason" in x for x in p), p)
    p = problems(lambda c: c["reasons"]["t1"].update(c2="R0: zero is not a risk number"))
    check("risk number 0 is named", any("yes c2 has no reason" in x for x in p), p)
    p = problems(lambda c: c["reasons"]["t1"].update(c2="R2:"))
    check("a reason with no change stated is named", any("yes c2 has no reason" in x for x in p), p)
    p = problems(lambda c: c["reasons"]["t1"].update(c2="makes me run it twice, no risk named"))
    check("a reason without a risk number is named", any("yes c2 has no reason" in x for x in p), p)
    p = problems(lambda c: c["opened"]["t1"].remove("c2"))
    check("a yes left closed is named", any("1 yes cards not opened" in x for x in p), p)
    p = problems(lambda c: c["opened"]["t1"].append("c5"))
    check("an opened no card is named", any("marked no or unmarked" in x for x in p), p)

    def three_maybes(c):
        c["marks"]["t1"].update(c5="maybe")
        c["opened"]["t1"] += ["c4", "c5"]
    p = problems(three_maybes)
    check("three opened maybes are named", any("3 maybe cards opened" in x for x in p), p)
    p = problems(lambda c: c["opened"]["t1"].append("c1"))
    check("a repeated opened card is named", any("repeats" in x for x in p), p)
    p = problems(lambda c: c["risks"]["t1"].pop())
    check("two risks are named", any("2 risks" in x for x in p), p)
    p = problems(lambda c: c["risks"]["t1"].extend(["R4: a", "R5: b", "R6: c", "R7: d"]))
    check("seven risks are named", any("7 risks" in x for x in p), p)
    check("no reason is needed for a maybe or a no", "c3" not in str(E.check10(good(), MENU, ["t1"])))
    p = E.check10({}, MENU, ["t1"])
    check("a task missing from the answer is named", any("marks cover 0 of 5" in x for x in p), p)

    # merge10: clean parts merge; one bad part means nothing is written.
    with tempfile.TemporaryDirectory() as tmp:
        old_here = E.HERE
        E.HERE = Path(tmp)
        try:
            out = Path(tmp) / "graded" / "x"
            out.mkdir(parents=True)
            (out / E.TURN2_FILE).write_text(json.dumps({"catalogue": [{"id": c} for c in sorted(MENU)]}),
                                            encoding="utf-8")
            (out / "caller-parts.json").write_text(json.dumps({"P1": ["t1"], "P2": ["t2"]}), encoding="utf-8")
            a = good()
            b = copy.deepcopy(good())
            b = {k: {"t2": v["t1"]} for k, v in b.items()}
            (out / "caller-choices-P1.json").write_text(json.dumps(a), encoding="utf-8")
            (out / "caller-choices-P2.json").write_text(json.dumps(b), encoding="utf-8")
            E.merge10("x")
            m = json.loads((out / E.CHOICES8_FILE).read_text(encoding="utf-8"))
            check("merge10 merges clean parts", sorted(m["opened"]) == ["t1", "t2"] and m["reasons"]["t2"]["c1"], m)
            (out / E.CHOICES8_FILE).unlink()
            b["reasons"]["t2"].pop("c1")
            (out / "caller-choices-P2.json").write_text(json.dumps(b), encoding="utf-8")
            try:
                E.merge10("x")
                refused = False
            except SystemExit:
                refused = True
            check("merge10 refuses when a part has a problem", refused)
            check("merge10 writes nothing when it refuses", not (out / E.CHOICES8_FILE).exists())
            b["reasons"]["t2"]["c1"] = "R1: compare against the old output first"
            b["marks"]["t1"] = b["marks"]["t2"]
            (out / "caller-choices-P2.json").write_text(json.dumps(b), encoding="utf-8")
            try:
                E.merge10("x")
                refused = False
            except SystemExit:
                refused = True
            check("merge10 refuses a part that answered another part's task", refused)
        finally:
            E.HERE = old_here

    check("CALLER10_DO keeps the v12 opening rule", "at most the two maybe cards" in E.CALLER10_DO)
    check("CALLER10_DO asks a reason for every yes", "Every yes needs a reason" in E.CALLER10_DO)
    check("CALLER10_DO example names no card's content", "R2: <what you would do differently>" in E.CALLER10_DO)

    for x in FAIL:
        print("FAIL", x)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
