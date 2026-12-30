#!/usr/bin/env python3
"""Keep review: the `retired` status, the review fields and `knowledge review` (awbp/keep_review.py).

A retired card is still true but no longer needed: it needs last_review and a "Retired <date>:" reason, and it is
never served. The review fields are maintenance data, never reading. `knowledge review` lists every reviewable
item with its evidence, writes four files into its own folder and nothing else, and a later review carries the
unchanged items the previous one judged, unless the model changed or --full is given.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import keep_review as R  # noqa: E402
import knowledge as K  # noqa: E402
import test_knowledge as TK  # noqa: E402

PASS, FAIL = [], []


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def problems_of(repo, cid, **change):
    card = TK.load_card(repo, cid)
    for k, v in change.items():
        if v is None:
            card.pop(k, None)
        else:
            card[k] = v
    TK.write_card(repo, card)
    return [p for p in K.check(K.Knowledge(repo), coverage=False) if p.startswith(f"{cid}:")]


def some_card(repo, status="current"):
    return next(cid for cid, c in sorted(K.Knowledge(repo).cards().items()) if c["status"] == status)


def tree_hash(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(folder).as_posix().encode() + p.read_bytes())
    return h.hexdigest()


def run_cli(repo, *argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = K.main(["review", *argv], repo=repo)
    return code, buf.getvalue()


def test_retired_status():
    repo = TK.make_repo()
    try:
        cid = some_card(repo)
        detail = TK.load_card(repo, cid)["evidence"]["detail"]
        ps = problems_of(repo, cid, status="retired")
        expect(any("status retired requires last_review" in p for p in ps), "R1 retired without last_review is refused")
        ps = problems_of(repo, cid, last_review="2026-10-03")
        expect(any("status retired requires" in p for p in ps), "R2 retired without a Retired reason is refused")
        card = TK.load_card(repo, cid)
        card["evidence"]["detail"] = detail + " Retired 2026-10-03: the model does this unaided (keep review)."
        TK.write_card(repo, card)
        ps = [p for p in K.check(K.Knowledge(repo), coverage=False) if p.startswith(f"{cid}:")]
        expect(not any("retired" in p for p in ps), f"R3 a complete retired card validates ({ps})")
        kb = K.Knowledge(repo)
        lines = "\n".join(json.dumps(K.catalogue(kb, 1, "all"), ensure_ascii=False).split("\\n"))
        expect(f'"{cid}"' not in lines and cid not in json.dumps(K.catalogue(kb, 1, "all")["cards"]),
               "R4 a retired card is not in the catalogue")
        menu = K.find_guidance(kb, TK.load_card(repo, cid)["title"], [])
        expect(cid not in json.dumps(menu), "R5 a retired card is not in the guidance menu")
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_review_fields():
    repo = TK.make_repo()
    try:
        cid = some_card(repo)
        ps = problems_of(repo, cid, last_review="3 Oct 2026")
        expect(any("last_review must be a date" in p for p in ps), "F1 last_review must be YYYY-MM-DD")
        ps = problems_of(repo, cid, last_review="2026-10-03", measured_on="  ")
        expect(any("measured_on is empty" in p for p in ps), "F2 an empty measured_on is refused")
        ps = problems_of(repo, cid, measured_on="claude-sonnet-5-5 2026-10-02", retire_when="the model writes tests unasked")
        expect(not ps, f"F3 filled review fields validate ({ps})")
        cand = TK.load_card(repo, cid)
        strength = cand["evidence"]["strength"]
        cand.pop("retire_when", None)
        cand["status"] = "candidate"
        cand["evidence"] = {"strength": "candidate", "detail": cand["evidence"]["detail"] + f" Proposed strength: {strength}."}
        TK.write_card(repo, cand)
        ps = [p for p in K.check(K.Knowledge(repo), coverage=False) if p.startswith(f"{cid}:")]
        expect(any("requires retire_when" in p for p in ps), f"F3b a new (candidate) card without retire_when is refused ({ps})")
        cand["retire_when"] = "a model reviews diffs this way unaided in a measured run"
        TK.write_card(repo, cand)
        ps = [p for p in K.check(K.Knowledge(repo), coverage=False) if p.startswith(f"{cid}:")]
        expect(not any("retire_when" in p for p in ps), f"F3c a candidate with retire_when validates ({ps})")
        K.promote(K.Knowledge(repo), [cid])
        expect(TK.load_card(repo, cid).get("retire_when"), "F3d promote keeps retire_when")
        kb = K.Knowledge(repo)
        got = json.dumps(K.get_card(kb, cid), ensure_ascii=False)
        expect(all(k in K.NOT_READING for k in K.REVIEW_FIELDS), "F4 the review fields are not reading material")
        expect("retire_when" not in got, "F5 get_card leaves the review fields out")
        hints = K.card_hints(kb.cards()[cid], kb.cards())
        expect(any(h.startswith("H10 (C14)") for h in hints), f"F6 retire_when raises hint H10 ({hints})")
        expect(any(item == "C14" for item, _t, _d in K.CARD_CHECKLIST), "F7 C14 is in the checklist")
        authoring = (HERE.parent.parent / "Knowledge/AUTHORING.md").read_text(encoding="utf-8")
        expect("**C14. Still needed on the current model.**" in authoring and "| H10 | C14 |" in authoring
               and "| `retired` |" in authoring, "F8 AUTHORING.md documents C14, H10 and the retired status")
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_inventory_and_files():
    repo = TK.make_repo()
    try:
        cid = some_card(repo)
        card = TK.load_card(repo, cid)
        card["concerns"] = ["security-boundary"] if "security-boundary" in json.dumps(TK.CONCERNS) else card["concerns"]
        TK.write_card(repo, card)
        (repo / "Claude/hooks").mkdir(parents=True)
        (repo / "Claude/hooks/protect-files.ps1").write_text("# hook\n", encoding="utf-8")
        (repo / "awbp").mkdir()
        (repo / "awbp/mcp_server.py").write_text('TOOLS = [\n    {"name": "eg_alpha", "kind": "knowledge"},\n'
                                                 '    {"name": "eg_beta", "kind": "knowledge"},\n]\n', encoding="utf-8")
        (repo / "awbp/eg_service.py").write_text('HOSTED_TOOLS = ("eg_alpha",)\n', encoding="utf-8")
        (repo / "tools").mkdir()
        for name in ("release-gate.ps1", "route.ps1", "_python.ps1"):
            (repo / "tools" / name).write_text("# script\n", encoding="utf-8")
        items = {i["id"]: i for i in R.inventory(K.Knowledge(repo))}
        expect(f"card:{cid}" in items, "I1 every current card is an item")
        expect({"mcp:eg_alpha", "mcp:eg_beta"} <= set(items) and not any(
            i.startswith("mcp:eg_catalogue") for i in items), "I2 tools come from the checkout's own server file only")
        expect(items["mcp:eg_alpha"]["hosted"] and not items["mcp:eg_beta"]["hosted"], "I3 hosted tools are marked")
        expect(items["hook:protect-files"]["protected"], "I4 hooks are protected")
        expect(items["core:loop-control"]["protected"], "I5 the loop-control module is protected")
        expect(items["script:release-gate"]["protected"] and not items["script:route"]["protected"]
               and "script:_python" not in items, "I5b scripts are items; release controls are protected, helpers left out")
        if "security-boundary" in json.dumps(TK.CONCERNS):
            expect(items[f"card:{cid}"]["protected"], "I6 a security card is protected")
        expect(all(i["kind"] == "card" or "evidence" in i for i in items.values()), "I7 non-card items carry evidence")
        before = tree_hash(repo / "Knowledge")
        out = repo.parent / (repo.name + "-review")
        code, text = run_cli(repo, "--model", "m1", "--out", str(out))
        expect(code == 0, f"I8 review exits 0 ({text})")
        expect(all((out / n).exists() for n in (R.INVENTORY, "REVIEW.md", "DRAFTER-BRIEF.md", "CHECKER-BRIEF.md")),
               "I9 review writes its four files")
        expect(tree_hash(repo / "Knowledge") == before, "I10 review changes nothing under Knowledge/")
        code, text = run_cli(repo, "--out", str(out))
        expect(code == 2 and "already holds a review" in text, "I11 a folder that holds a review is refused")
        code, text = run_cli(repo, "--out", str(repo / "Knowledge" / "x"))
        expect(code == 2 and "inside Knowledge" in text, "I12 a folder inside Knowledge/ is refused")
        shutil.rmtree(out, ignore_errors=True)
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_since_carries_only_unchanged_judged():
    repo = TK.make_repo()
    first = repo.parent / (repo.name + "-r1")
    try:
        kb = K.Knowledge(repo)
        cards = sorted(c for c, v in kb.cards().items() if v["status"] == "current")
        a, b, c = cards[0], cards[1], cards[2]
        plan = R.review_plan(kb, model="m1", today="2026-10-03")
        R.write_review(kb, plan, first)
        (first / R.VERDICTS).write_text(json.dumps([
            {"id": f"card:{a}", "verdict": "keep"}, {"id": f"card:{b}", "verdict": "keep"},
            {"id": f"card:{c}", "verdict": "check"}]), encoding="utf-8")
        (first / R.CHECK).write_text(json.dumps([{"id": f"card:{b}", "verdict": "retire", "agrees": False}]),
                                     encoding="utf-8")
        card = TK.load_card(repo, b)
        card["summary"] = card["summary"] + " Changed."
        TK.write_card(repo, card)
        plan2 = R.review_plan(K.Knowledge(repo), since=str(first), model="m1", today="2026-10-04")
        expect(f"card:{a}" in plan2["carried"], "S1 an unchanged item with a verdict is carried")
        expect(f"card:{b}" in plan2["work"], "S2 a changed item is worked again")
        expect(f"card:{c}" in plan2["work"], "S3 a check verdict is worked again")
        why = {i["id"]: i.get("why_work") for i in plan2["items"]}
        expect(why[f"card:{b}"] == "changed" and why[f"card:{c}"] == "previous verdict was check",
               f"S4 the reason to work is stated ({why[f'card:{b}']}, {why[f'card:{c}']})")
        plan3 = R.review_plan(K.Knowledge(repo), since=str(first), model="m2")
        expect(not plan3["carried"] and plan3["model_changed"], "S5 a new model works every item")
        plan4 = R.review_plan(K.Knowledge(repo), since=str(first), model="m1", full=True)
        expect(not plan4["carried"], "S6 --full works every item")
        try:
            R.review_plan(K.Knowledge(repo), since=str(repo / "nowhere"))
            expect(False, "S7 a --since folder with no inventory is refused")
        except K.KnowledgeError:
            expect(True, "S7 a --since folder with no inventory is refused")
    finally:
        shutil.rmtree(first, ignore_errors=True)
        shutil.rmtree(repo, ignore_errors=True)


def test_real_checkout_inventory():
    items = R.inventory(K.Knowledge())
    kinds = {i["kind"] for i in items}
    expect({"card", "core", "mcp", "command", "hook", "skill", "script"} <= kinds, f"C1 the real checkout lists every kind ({kinds})")
    expect(not [i for i in items if i["kind"] == "card" and i.get("status") not in ("current", "candidate")],
           "C2 only current and candidate cards are items")
    ids = [i["id"] for i in items]
    expect(len(ids) == len(set(ids)), "C3 item ids are unique")


def main():
    for t in (test_retired_status, test_review_fields, test_inventory_and_files, test_since_carries_only_unchanged_judged,
              test_real_checkout_inventory):
        try:
            t()
        except Exception as exc:                   # a crash is a failure with its reason, not a silent stop
            FAIL.append(f"{t.__name__} crashed: {type(exc).__name__}: {exc}")
    for f in FAIL:
        print(f"FAIL {f}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
