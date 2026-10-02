#!/usr/bin/env python3
"""Card placement: where a card reaches an agent (knowledge.PLACEMENTS).

A card without the field is in the task catalogue. `harness` moves it to the harness manual (eg_catalogue section
harness), `basics` delivers it whole on page 1 of the catalogue and with every eg_check_plan answer, `gate` lists it
on page 1 as checked by the pre-submit gate, naming the gate findings (enforced_by) that must exist in the gate's
sources. No placed card is in the catalogue's lines, the eg_check_plan menu or eg_retrieve. Validation refuses every
inconsistent placement; at most BASICS_MAX current cards are basics.
"""
from __future__ import annotations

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
import knowledge as K  # noqa: E402
import test_knowledge as TK  # noqa: E402

PASS, FAIL = [], []
GATE_ID = "secret-in-change"


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def placed_repo():
    """The knowledge fixture with one card of each placement and a gate source naming GATE_ID."""
    repo = TK.make_repo()
    (repo / "awbp").mkdir()
    (repo / "awbp" / "pre_submit_gate.py").write_text(
        f'FINDING = {{"id": "{GATE_ID}"}}\nTEXT = open("x", encoding="utf-8")\nKIND = "ls-files"\n', encoding="utf-8")
    for cid, extra in (("rule-loop-budget", {"placement": "harness"}),
                       ("rule-review-by-other", {"placement": "basics"}),
                       ("rule-retry-transient", {"placement": "gate", "enforced_by": [GATE_ID]})):
        card = TK.load_card(repo, cid)
        card.update(extra)
        TK.write_card(repo, card)
    return repo


def problems_of(repo, cid, **change):
    card = TK.load_card(repo, cid)
    for k, v in change.items():
        if v is None:
            card.pop(k, None)
        else:
            card[k] = v
    TK.write_card(repo, card)
    return [p for p in K.check(K.Knowledge(repo), coverage=False) if p.startswith(f"{cid}:") or "BASICS_MAX" in p]


def test_catalogue_sections():
    repo = placed_repo()
    kb = K.Knowledge(repo)
    expect(K.check(kb, coverage=False) == [] or all("generated" in p for p in K.check(kb, coverage=False)),
           f"the placed fixture validates ({K.check(kb, coverage=False)})")
    lines = [x["id"] for x in K.catalogue_lines(kb)]
    expect(not {"rule-loop-budget", "rule-review-by-other", "rule-retry-transient"} & set(lines),
           f"no placed card is a catalogue line ({lines})")
    expect("procedure-run-twice" in lines or len(lines) > 0, "unplaced cards stay in the catalogue")
    expect([x["id"] for x in K.catalogue_lines(kb, section="harness")] == ["rule-loop-budget"],
           "the harness section lists exactly the harness cards")
    page = K.catalogue(kb, 1)
    cd = kb.cards()["rule-review-by-other"]
    expect(page["basics"] == [{"id": cd["id"], "title": cd["title"], "do": cd["do"], "check": cd.get("check", [])}],
           f"page 1 carries the basics whole: id, title, do and check ({page.get('basics')})")
    expect(page["enforced"] == [{"id": "rule-retry-transient", "title": kb.cards()["rule-retry-transient"]["title"],
                                 "enforced_by": [GATE_ID]}],
           f"page 1 lists the gate cards with their findings ({page.get('enforced')})")
    expect(page["section"] == "catalogue" and "basics" in page["instructions"],
           "the catalogue's instructions say to apply the basics")
    small = K.catalogue(kb, 1, page_chars=300)
    expect(small["pages"] > 1, f"small pages span several ({small['pages']})")
    second = K.catalogue(kb, 2, page_chars=300)
    expect("basics" not in second and "enforced" not in second, "only page 1 carries basics and enforced")
    reserve = len(json.dumps({"basics": page["basics"], "enforced": page["enforced"]}, ensure_ascii=False))
    sizes = [len(json.dumps(x, ensure_ascii=False)) + 1 for x in K.catalogue_lines(kb)]
    fit_two = sizes[0] + sizes[1] + 1             # without the reserve, page 1 would hold the first two lines
    tight = K.catalogue(kb, 1, page_chars=fit_two)
    used = sum(len(json.dumps(x, ensure_ascii=False)) + 1 for x in tight["cards"])
    expect(reserve > 1 and (not tight["cards"] or used + reserve <= fit_two),
           f"page 1 keeps room for basics and enforced ({used} + {reserve} vs {fit_two})")
    ids = [c["id"] for p in range(1, tight["pages"] + 1) for c in K.catalogue(kb, p, page_chars=fit_two)["cards"]]
    expect(ids == [x["id"] for x in K.catalogue_lines(kb)], "with the reserve every line still appears once, in order")
    harness = K.catalogue(kb, 1, section="harness")
    expect(harness["section"] == "harness" and "basics" not in harness and harness["instructions"] == K.HARNESS_INSTRUCTIONS,
           "the harness section has its own instructions and no basics")
    before = page["catalogue_hash"]
    card = TK.load_card(repo, "rule-review-by-other")
    card["do"] = card["do"] + ["Also say what the check proved."]
    TK.write_card(repo, card)
    expect(K.catalogue(K.Knowledge(repo), 1)["catalogue_hash"] != before, "changing a basics card changes the hash")
    try:
        K.catalogue(kb, 1, section="manual")
        expect(False, "an unknown section is refused")
    except K.KnowledgeError:
        expect(True, "an unknown section is refused")
    expect(K.catalogue_size(kb) == sum(len(json.dumps(x, ensure_ascii=False)) + 1 for x in K.catalogue_lines(kb))
           + len(json.dumps(K.catalogue_basics(kb), ensure_ascii=False))
           + len(json.dumps(K.catalogue_enforced(kb), ensure_ascii=False)),
           "the reading budget counts lines, basics and enforced, not the harness section")
    shutil.rmtree(repo)


def test_menus_and_retrieval():
    repo = placed_repo()
    kb = K.Knowledge(repo)
    placed = {"rule-loop-budget", "rule-review-by-other", "rule-retry-transient"}
    menu = K.find_guidance(kb, "add retry logic to a loop and review it", ["false-completion", "self-grading"])
    shown = {x["id"] for x in menu.get("menu", [])} | {x["id"] for x in menu["cards"]} | {x["id"] for x in menu["dead_ends"]}
    expect(not placed & shown, f"the eg_check_plan menu leaves placed cards out ({sorted(placed & shown)})")
    plan = K.check_plan(kb, "retry every timeout in the loop", ["false-completion"])
    expect([b["id"] for b in plan["basics"]] == ["rule-review-by-other"] and
           [e["id"] for e in plan["enforced"]] == ["rule-retry-transient"],
           "eg_check_plan carries the basics and the enforced list")
    expect(plan["instructions"].startswith(K.BASICS_SENTENCE + K.ENFORCED_SENTENCE),
           "eg_check_plan's instructions start with the basics and enforced sentences")
    for cid in placed:
        sits = [kb.cards()[cid]["title"], kb.cards()[cid]["applies_when"]]
        got = {c["id"] for c in K.retrieve(kb, sits)["cards"]}
        expect(cid not in got, f"eg_retrieve never returns the placed card {cid}")
    expect("placement" not in K.get_card(kb, "rule-loop-budget") and
           "enforced_by" not in K.get_card(kb, "rule-retry-transient"),
           "eg_get_card leaves the routing fields out")
    expect(K.list_cards(kb) and any(x["id"] == "rule-loop-budget" for x in K.list_cards(kb)),
           "eg_list_cards still lists placed cards")
    hit = next((x for x in K.search(kb, kb.cards()["rule-loop-budget"]["title"]) if x["id"] == "rule-loop-budget"), {})
    expect(hit.get("placement") == "harness", f"eg_search finds a placed card and marks its placement ({hit})")
    plain = next((x for x in K.search(kb, kb.cards()["rule-verify-final-state"]["title"])
                  if x["id"] == "rule-verify-final-state"), {})
    expect(plain and "placement" not in plain, "eg_search adds no placement to a catalogue card")
    card = TK.load_card(repo, "rule-loop-budget")
    card["status"], card["evidence"]["strength"] = "candidate", "candidate"
    TK.write_card(repo, card)
    kb2 = K.Knowledge(repo)
    menu = K.find_guidance(kb2, "loops", ["false-completion"], include_candidates=True)
    shown = {x["id"] for x in menu.get("menu", [])} | {x["id"] for x in menu["cards"]}
    expect("rule-loop-budget" not in shown, "a placed candidate card stays out of the menu with include_candidates")
    shutil.rmtree(repo)


def test_conditional_sentences():
    """The sentences about basics and enforced appear only when their list is not empty."""
    repo = placed_repo()
    card = TK.load_card(repo, "rule-retry-transient")      # no gate card left: no sentence about an empty list
    card.pop("placement"); card.pop("enforced_by")
    TK.write_card(repo, card)
    kb3 = K.Knowledge(repo)
    page = K.catalogue(kb3, 1)
    plan = K.check_plan(kb3, "retry every timeout in the loop", ["false-completion"])
    for label, text in (("catalogue", page["instructions"]), ("eg_check_plan", plan["instructions"])):
        expect(K.BASICS_SENTENCE in text and K.ENFORCED_SENTENCE not in text and "enforced" not in text,
               f"{label}: with no gate card the instructions never mention enforced")
    card = TK.load_card(repo, "rule-review-by-other")
    card.pop("placement")
    TK.write_card(repo, card)
    page = K.catalogue(K.Knowledge(repo), 1)
    expect(page["instructions"] == K.CATALOGUE_INSTRUCTIONS,
           "with no basics and no gate card the catalogue's instructions are exactly the measured v12 text")
    shutil.rmtree(repo)


def test_validation():
    repo = placed_repo()
    expect(any("unknown" in p for p in problems_of(repo, "rule-loop-budget", placement="manual")),
           "an unknown placement is refused")
    expect(any("default" in p for p in problems_of(repo, "rule-loop-budget", placement="catalogue")),
           "an explicit placement catalogue is refused (leave the field out)")
    problems_of(repo, "rule-loop-budget", placement="harness")
    expect(any("needs enforced_by" in p for p in problems_of(repo, "rule-retry-transient", enforced_by=None)),
           "placement gate without enforced_by is refused")
    expect(any("no finding id" in p for p in problems_of(repo, "rule-retry-transient", enforced_by=["made-up-finding"])),
           "an enforced_by finding the gate's sources never name is refused")
    expect(problems_of(repo, "rule-retry-transient", enforced_by=[GATE_ID]) == [],
           "a finding id quoted in the gate's source is accepted")
    for not_a_finding in ("utf-8", "ls-files"):
        expect(any("no finding id" in p for p in problems_of(repo, "rule-retry-transient", enforced_by=[not_a_finding])),
               f"a quoted string that is no finding ({not_a_finding!r}) is refused as enforced_by")
    problems_of(repo, "rule-retry-transient", enforced_by=[GATE_ID])
    expect(any("belongs only" in p for p in problems_of(repo, "rule-loop-budget", enforced_by=[GATE_ID])),
           "enforced_by on a card that is not placement gate is refused")
    problems_of(repo, "rule-loop-budget", enforced_by=None)
    expect(any("portable" in p for p in problems_of(repo, "definition-internal-hunk", placement="harness")),
           "an internal card cannot be placed")
    problems_of(repo, "definition-internal-hunk", placement=None)
    card = TK.load_card(repo, "definition-internal-hunk")
    card.update(scope="portable", placement="basics")
    TK.write_card(repo, card)
    expect(any("rule or lesson" in p for p in K.check(K.Knowledge(repo), coverage=False)
               if p.startswith("definition-internal-hunk:")),
           "basics is only for a rule or lesson")
    card.update(scope="earned-green-internal")
    card.pop("placement")
    TK.write_card(repo, card)
    saved = K.BASICS_MAX
    try:
        K.BASICS_MAX = 0
        expect(any("BASICS_MAX" in p for p in K.check(K.Knowledge(repo), coverage=False)),
               "more basics than BASICS_MAX is a broken problem")
    finally:
        K.BASICS_MAX = saved
    card = TK.load_card(repo, "rule-loop-budget")
    big = K.CARD_MAX_CHARS - len(json.dumps({k: v for k, v in card.items() if k not in ("_file", "situations", "placement", "enforced_by")},
                                            ensure_ascii=False)) - 2
    card["limits"] = ["x" * big]
    TK.write_card(repo, card)
    expect(not any("over 24000" in p or "characters, over" in p for p in K.check(K.Knowledge(repo), coverage=False)
                   if p.startswith("rule-loop-budget:")),
           "the size limit ignores the routing fields (a card at the limit stays valid when placed)")
    shutil.rmtree(repo)


def test_rendering_and_cli():
    repo = placed_repo()
    card = TK.load_card(repo, "rule-loop-budget")       # a reference-tier harness card: listed once, not twice
    card["tier"] = "reference"
    TK.write_card(repo, card)
    kb = K.Knowledge(repo)
    K.build(kb)
    index = (repo / "Knowledge" / "INDEX.md").read_text(encoding="utf-8")
    menu = (repo / "Knowledge" / "MENU.md").read_text(encoding="utf-8")
    for heading in [h for _w, h in K.PLACED_HEADINGS]:
        expect(f"## {heading}" in index and f"## {heading}" in menu, f"INDEX.md and MENU.md have the section {heading!r}")
    expect(sum("rule-loop-budget" in ln for ln in menu.splitlines()) == 1
           and menu.index("rule-loop-budget") > menu.index("## Harness manual"),
           "MENU.md lists a harness card once, under the harness heading")
    expect(index.count("(cards/rule-loop-budget.md)") == 1, "INDEX.md lists a reference-tier harness card once")
    card_md = (repo / "Knowledge" / "cards" / "rule-retry-transient.md").read_text(encoding="utf-8")
    expect("placement: gate" in card_md and GATE_ID in card_md, "the rendered card shows its placement and gate findings")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = K.main(["catalogue", "--section", "harness"], repo=repo)
    out = json.loads(buf.getvalue())
    expect(code == 0 and out["section"] == "harness" and [c["id"] for c in out["cards"]] == ["rule-loop-budget"],
           "knowledge catalogue --section harness prints the harness manual")
    shutil.rmtree(repo)


def test_mcp_section():
    import mcp_server
    kb = K.Knowledge(K.REPO)
    out = mcp_server.k_catalogue(kb, {"section": "harness", "scope": "portable"})
    expect(out["section"] == "harness" and all(K.placement(kb.cards()[c["id"]]) == "harness" for c in out["cards"]),
           "eg_catalogue section harness pages the harness manual")
    spec = next(t for t in mcp_server.TOOLS if t["name"] == "eg_catalogue")
    expect(spec["inputSchema"]["properties"]["section"]["enum"] == list(K.CATALOGUE_SECTIONS),
           "eg_catalogue's input schema offers the sections")
    first = mcp_server.k_catalogue(kb, {"scope": "portable"})
    expect("basics" in first and "enforced" in first, "eg_catalogue page 1 carries basics and enforced")


def test_real_placements():
    """This checkout: the placements validate and no placed card leaks into the catalogue."""
    kb = K.Knowledge(K.REPO)
    cards = kb.cards()
    lines = {x["id"] for x in K.catalogue_lines(kb)}
    placed = {cid for cid, cd in cards.items() if K.placement(cd) != "catalogue"}
    expect(not lines & placed, "no placed card in the real catalogue")
    expect(len([c for c in placed if K.placement(cards[c]) == "basics"]) <= K.BASICS_MAX, "real basics within BASICS_MAX")


def main():
    for t in (test_catalogue_sections, test_menus_and_retrieval, test_conditional_sentences, test_validation, test_rendering_and_cli,
              test_mcp_section, test_real_placements):
        t()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
