#!/usr/bin/env python3
"""The catalogue (`knowledge catalogue`, MCP `eg_catalogue`): the measured way an agent finds guidance.

Every current card in scope appears exactly once across the pages, in id order, with the four fields the
measurement used (id, title, when, summary); candidates, superseded and withdrawn cards never; each page stays
within its budget and, on the real catalogue, inside one MCP answer without being cut; the hash changes when
any card line changes; a page outside the range is refused, never answered empty.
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


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def all_pages(kb, scope="portable", page_chars=K.CATALOGUE_PAGE_CHARS):
    first = K.catalogue(kb, 1, scope, page_chars)
    return [first] + [K.catalogue(kb, p, scope, page_chars) for p in range(2, first["pages"] + 1)]


def test_fixture():
    repo = TK.make_repo()
    kb = K.Knowledge(repo)
    card = TK.load_card(repo, "rule-retry-transient")
    card["status"], card["evidence"]["strength"] = "candidate", "candidate"
    TK.write_card(repo, card)
    card = TK.load_card(repo, "rule-loop-budget")
    card["status"] = "withdrawn"
    TK.write_card(repo, card)
    want = sorted(cid for cid, cd in kb.cards().items() if cd["status"] == "current" and cd["scope"] == "portable")
    pages = all_pages(kb, page_chars=300)               # small pages, so the fixture spans several
    ids = [c["id"] for p in pages for c in p["cards"]]
    expect(len(pages) > 1 and pages[0]["pages"] == len(pages), f"small pages split the catalogue ({len(pages)})")
    expect(ids == want, f"every current portable card exactly once, in id order ({ids} vs {want})")
    expect("rule-retry-transient" not in ids and "rule-loop-budget" not in ids,
           "candidate and withdrawn cards are never in the catalogue")
    expect("definition-internal-hunk" not in ids, "portable scope leaves internal cards out")
    every = [c["id"] for p in all_pages(kb, "all", 300) for c in p["cards"]]
    expect("definition-internal-hunk" in every and "rule-retry-transient" not in every,
           "scope all adds internal cards, still only current ones")
    line = pages[0]["cards"][0]
    cd = kb.cards()[line["id"]]
    expect(line == {"id": cd["id"], "title": cd["title"], "when": cd["applies_when"], "summary": cd["summary"]},
           f"a line is exactly id, title, when and summary ({sorted(line)})")
    expect(all(p["total"] == len(want) and p["catalogue_hash"] == pages[0]["catalogue_hash"] for p in pages),
           "every page names the same total and catalogue hash")
    expect(all(sum(len(json.dumps(c, ensure_ascii=False)) + 1 for c in p["cards"]) <= 300 or len(p["cards"]) == 1
               for p in pages), "each page stays within its budget (a single longer line gets its own page)")
    expect(K.catalogue(kb, 1, "portable", 300) == pages[0], "the same page twice is the same answer")
    before = pages[0]["catalogue_hash"]
    card = TK.load_card(repo, want[-1])
    card["summary"] = card["summary"] + " Changed."
    TK.write_card(repo, card)
    expect(K.catalogue(kb, 1, "portable", 300)["catalogue_hash"] != before,
           "a changed card line changes the catalogue hash (so an agent knows to start again)")
    for bad in (0, len(pages) + 1, True, "1"):
        try:
            K.catalogue(kb, bad, "portable", 300)
            msg = ""
        except K.KnowledgeError as exc:
            msg = str(exc)
        expect("page must be from 1 to" in msg, f"page {bad!r} is refused ({msg})")
    try:
        K.catalogue(kb, 1, "everything")
        msg = ""
    except K.KnowledgeError as exc:
        msg = str(exc)
    expect("scope must be one of" in msg, "an unknown scope is refused")
    for word in ("three to six", "EVERY page", "yes, maybe or no", "at most the two maybe", "eg_get_cards",
                 "catalogue_hash"):
        expect(word in K.CATALOGUE_INSTRUCTIONS, f"the instructions carry the measured step: {word!r}")
    out = io.StringIO()
    with redirect_stdout(out):
        code = K.main(["catalogue", "--page", "1"], repo=repo)
    expect(code == 0 and json.loads(out.getvalue())["page"] == 1, "the CLI prints page 1 as JSON")
    out = io.StringIO()
    with redirect_stdout(out):
        code = K.main(["catalogue", "--page", "99"], repo=repo)
    expect(code == 1 and "page must be from 1 to" in out.getvalue(), "the CLI refuses a page past the end")
    shutil.rmtree(repo)


def test_reading_budget():
    """check warns when the catalogue agents read passes CATALOGUE_BUDGET_CHARS, and only then; a warning never
    counts as a problem."""
    repo = TK.make_repo()
    kb = K.Knowledge(repo)
    K.build(kb)
    size = K.catalogue_size(kb)
    expect(size == sum(len(json.dumps(x, ensure_ascii=False)) + 1 for x in K.catalogue_lines(kb))
           + len(json.dumps(K.catalogue_basics(kb), ensure_ascii=False))
           + len(json.dumps(K.catalogue_enforced(kb), ensure_ascii=False)),
           "catalogue_size measures the portable lines, the basics and the enforced list as JSON characters")
    saved = K.CATALOGUE_BUDGET_CHARS
    try:
        K.CATALOGUE_BUDGET_CHARS = size
        rep = K.check_report(kb)
        expect(not any("reading budget" in w for w in rep["warnings"]), "at the budget exactly, no warning")
        K.CATALOGUE_BUDGET_CHARS = size - 1
        rep = K.check_report(kb)
        expect(any("reading budget" in w and f"{size:,}" in w for w in rep["warnings"]),
               "one character over the budget, check warns and names the size")
        expect(rep["problems"] == [], "the budget warning is a warning, not a problem")
    finally:
        K.CATALOGUE_BUDGET_CHARS = saved
    expect(K.catalogue_size(K.Knowledge(K.REPO)) <= K.CATALOGUE_BUDGET_CHARS,
           f"this checkout's catalogue is within the reading budget ({K.catalogue_size(K.Knowledge(K.REPO)):,})")
    shutil.rmtree(repo)


def test_real_catalogue_fits_one_answer():
    """On this checkout's real cards: every page fits mcp_server's response cap whole, at both scopes."""
    import mcp_server
    kb = K.Knowledge(K.REPO)
    for scope in ("portable", "all"):
        pages = all_pages(kb, scope)
        ids = [c["id"] for p in pages for c in p["cards"]]
        expect(len(ids) == len(set(ids)) == pages[0]["total"], f"{scope}: every card once across {len(pages)} pages")
        for p in pages:
            payload = dict(p, scope={"used": scope, "why": "test"}, status={"knowledge_release": p["knowledge_release"],
                                                                         "server_version": "t", "check_passes": True})
            mcp_server.fit("eg_catalogue", payload)
            expect(payload["truncated"] is False and len(payload["cards"]) == len(p["cards"]),
                   f"{scope} page {p['page']} of {p['pages']} fits one answer uncut")


def test_retrieve_pages():
    """eg_retrieve on the real cards: a wide query set at top 50 spans several pages; every card appears once, in
    ranking order; each page fits one MCP answer uncut; a page past the end is refused; the ranking hash holds."""
    import mcp_server
    kb = K.Knowledge(K.REPO)
    queries = ["verify the final state", "tests pass but the result is wrong", "retry transient failures",
               "secrets in logs", "benchmark comparison grader", "frontend rendered page in a browser",
               "cache and shared state", "migration and backfill", "a scheduled job never runs",
               "numbers need their query and scope", "flaky test", "measure before claiming"]
    first = K.retrieve(kb, queries, top=50)
    pages = [first] + [K.retrieve(kb, queries, top=50, page=p) for p in range(2, first["pages"] + 1)]
    ids = [c["id"] for p in pages for c in p["cards"]]
    expect(first["pages"] > 1, f"a wide query set at top 50 spans several pages ({first['pages']})")
    expect(len(ids) == len(set(ids)) == first["returned"], f"every returned card once across the pages ({len(ids)})")
    expect([c["score"] for p in pages for c in p["cards"]] == sorted((c["score"] for p in pages for c in p["cards"]),
                                                                       reverse=True), "pages keep the ranking order")
    expect(len({p["ranking_hash"] for p in pages}) == 1, "the ranking hash is the same on every page")
    expect(K.RETRIEVE_PAGES_NOTE in first["instructions"], "with several pages the instructions say to read them all")
    for p in pages:
        payload = dict(p, scope={"used": "portable", "why": "test"},
                       status={"knowledge_release": p["knowledge_release"], "server_version": "t", "check_passes": True})
        n = len(payload["cards"])
        mcp_server.fit("eg_retrieve", payload)
        expect(payload["truncated"] is False and len(payload["cards"]) == n,
               f"retrieve page {p['page']} of {p['pages']} fits one answer uncut")
    try:
        K.retrieve(kb, queries, top=50, page=first["pages"] + 1)
        expect(False, "a retrieve page past the end is refused")
    except K.KnowledgeError:
        expect(True, "a retrieve page past the end is refused")
    one = K.retrieve(kb, ["ocelot zebra"])
    expect(one["pages"] == 1 and K.RETRIEVE_PAGES_NOTE not in one["instructions"],
           "a single page says nothing about pages")


def main():
    test_fixture()
    test_retrieve_pages()
    test_reading_budget()
    test_real_catalogue_fits_one_answer()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
