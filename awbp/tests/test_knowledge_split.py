#!/usr/bin/env python3
"""`knowledge split` and `knowledge promote`, each refusal shown firing on a planted defect.

A split turns a card carrying several ideas into one card per idea (Knowledge/AUTHORING.md, C12) by moving
the parent's own items by index, so the guarantees are mechanical: every do, check, limit, claim and
situation lands in at least one card, a claim moves verbatim, covers are shared out without loss, new cards
are candidates linked both ways, every card passes the card validator, and a refused spec writes nothing.
`promote` makes candidates current with the strength they proposed, all or none.
"""
from __future__ import annotations

import copy
import io
import json
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledge as K  # noqa: E402
import test_knowledge as TK  # noqa: E402

PASS, FAIL = [], []
P = "rule-verify-final-state"
C = "rule-record-check-environment"


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def split_repo():
    """The base fixture with a parent carrying two ideas: verify the final state, and record the environment."""
    repo = TK.make_repo()
    card = TK.load_card(repo, P)
    card["do"] = ["Run the checks that prove the change and record their output.",
                  "Record the environment and versions each check ran under.",
                  "Say plainly when something is unproven."]
    card["check"] = [{"text": "The report names each command run and its result.", "kind": "mechanical"},
                     {"text": "The report names the environment of each check.", "kind": "judgement"}]
    card["limits"] = ["A check proves only what it exercises."]
    card["claims"].append(TK.claim(repo, "Core rule 6, second half.", "Core/runtime.md", "Stable Runtime Core",
                                   "A claim or green status is not evidence by itself."))
    card["situations"] = TK.sits("zebra", n=6) + TK.sits("versions", n=6)[:1] + [
        "the tests passed on my laptop but nobody wrote down which runtime version",
        "the report says green without naming the interpreter or library versions",
        "a check ran in a container whose image tag nobody recorded",
        "the benchmark numbers came from a machine with a different driver version",
        "we cannot tell which database version the migration test ran against"]
    card["covers"] = ["item-verify", "item-record-what-ran", "item-environment"]
    # O7: new cards need retire_when; a split's new cards inherit the parent's unless the spec gives their own.
    card["retire_when"] = "a model records what it ran and the environment unaided in a measured run"
    TK.write_card(repo, card)
    K.build(K.Knowledge(repo))
    return repo


def good_spec():
    return {"parent": P, "cards": [
        {"id": P, "do": [0, 2], "check": [0], "limits": [0], "claims": [0, 1], "situations": list(range(0, 7)),
         "covers": ["item-verify", "item-record-what-ran"]},
        {"id": C, "type": "rule", "title": "Record the environment each check ran in",
         "summary": "A check passed but nobody wrote down where: record the environment and versions each check "
                    "ran under, so the result can be reproduced.",
         "applies_when": "about to report a check result without the runtime, image or versions it ran under",
         "tier": "supporting", "concerns": ["false-completion"], "phases": ["verify", "report"],
         "evidence_detail": "Core rule 6: record what ran and what it proved.",
         "do": [1, {"from": 0, "text": "Keep each check's output with the environment it came from."}],
         "check": [1], "limits": [], "claims": [0], "situations": list(range(7, 12)) + [
             {"text": "the release notes list results but not the toolchain that produced them"}],
         "covers": ["item-environment"]}]}


def files(repo):
    return {p.name: p.read_text(encoding="utf-8") for p in sorted((repo / "Knowledge/data/cards").glob("*.json"))}


def refused(label, mutate, needle):
    repo = split_repo()
    kb = K.Knowledge(repo)
    before = files(repo)
    spec = good_spec()
    mutate(spec)
    try:
        K.split_card(kb, spec)
        msg = ""
    except K.KnowledgeError as exc:
        msg = str(exc)
    expect(needle in msg, f"{label} (wanted {needle!r}; got {msg[:300]!r})")
    expect(files(repo) == before, f"{label}: a refused split writes nothing")
    shutil.rmtree(repo)


def test_split_happy_path():
    repo = split_repo()
    kb = K.Knowledge(repo)
    before = files(repo)
    report = K.split_card(kb, good_spec(), dry_run=True)
    expect(report["written"] is False and files(repo) == before, "a dry run checks the spec and writes nothing")
    expect(report["placed"]["do"] == {"0": [P, C], "1": [C], "2": [P]},
           f"the report says where each parent item went ({report['placed']['do']})")
    expect(report["shared"].get("do") == {"0": [P, C]} and report["shared"].get("claims") == {"0": [P, C]},
           f"items placed in more than one card are listed for the re-auditor ({report['shared']})")
    report = K.split_card(kb, good_spec())
    expect(report["written"] is True and report["cards"] == [P, C], "the split writes the parent and the new card")
    cards = kb.cards()
    parent, child = cards[P], cards[C]
    expect(parent["status"] == "current" and parent["evidence"]["strength"] == "stable-rule",
           "the narrowed parent keeps its status and strength")
    expect(parent["do"] == ["Run the checks that prove the change and record their output.",
                            "Say plainly when something is unproven."], "the parent keeps only the do items it was given")
    expect(child["status"] == "candidate" and child["evidence"]["strength"] == "candidate"
           and child["evidence"]["detail"].startswith(f"Proposed strength: stable-rule. Split from {P}"),
           f"a new card is a candidate proposing the parent's strength ({child['evidence']})")
    expect(child["claims"][0] == parent["claims"][0], "a claim moves verbatim, hash included")
    expect(child["evidence"]["detail"].endswith("Core rule 6: record what ran and what it proved."),
           "a new card's evidence detail is its own, never the parent's")
    shutil.rmtree(repo)
    # A new claim for a new card's own text: hashed by the command, checked at its locator by the validator.
    repo = split_repo()
    kb = K.Knowledge(repo)
    spec = good_spec()
    spec["cards"][1]["claims"].append({"text": "Doctor first.", "source": {
        "path": "Core/runtime.md", "locator": "Startup", "quote": "Run the repository's doctor before substantive work."}})
    K.split_card(kb, spec)
    added = kb.cards()[C]["claims"][-1]
    expect(added["section_hash"] == K.hash_for(kb, "Core/runtime.md", "Startup") and added["text"] == "Doctor first.",
           "a new claim is written with the hash of its located section")
    K.build(kb)
    expect(K.check(kb, coverage=False) == [], "a split with a new claim checks clean")
    shutil.rmtree(repo)
    repo = split_repo()
    kb = K.Knowledge(repo)
    K.split_card(kb, good_spec())
    cards = kb.cards()
    parent, child = cards[P], cards[C]
    expect(child["do"][1] == "Keep each check's output with the environment it came from.",
           "a re-worded part of a parent item is kept as written")
    expect(child["check"] == [{"text": "The report names the environment of each check.", "kind": "judgement"}],
           "a check moves with its kind")
    expect(child["scope"] == parent["scope"] and child["superseded_by"] is None and child["tool"] is None,
           "a new card takes the parent's scope and carries no tool block unless asked")
    expect(C in parent["related"] and P in child["related"], "parent and new card are linked both ways")
    expect(parent["covers"] == ["item-verify", "item-record-what-ran"] and child["covers"] == ["item-environment"],
           "covers are shared out as the spec says")
    expect(len(child["situations"]) == 6 and child["situations"][-1].startswith("the release notes"),
           "situations move by index, and a new one may be added")
    K.build(kb)
    expect(K.check(kb, coverage=False) == [], f"the result passes knowledge check ({K.check(kb, coverage=False)[:3]})")
    expect(K.promote(kb, [C]) == [C], "promote makes the re-audited candidate current")
    child = kb.cards()[C]
    expect(child["status"] == "current" and child["evidence"]["strength"] == "stable-rule"
           and "Proposed strength" not in child["evidence"]["detail"]
           and child["evidence"]["detail"].startswith(f"Split from {P}"),
           f"promote sets the proposed strength and drops the sentence ({child['evidence']})")
    K.build(kb)
    expect(K.check(kb, coverage=False) == [], "after promote the checkout still checks clean")
    shutil.rmtree(repo)


def test_split_refusals():
    refused("a parent do item placed nowhere is refused", lambda s: s["cards"][0]["do"].remove(2),
            "parent do [2] placed in no card")
    refused("a parent claim placed nowhere is refused",
            lambda s: (s["cards"][0]["claims"].remove(1)), "parent claims [1] placed in no card")
    refused("a parent situation placed nowhere is refused",
            lambda s: s["cards"][0]["situations"].remove(3), "parent situations [3] placed in no card")
    refused("an index outside the parent's list is refused", lambda s: s["cards"][1]["do"].append(9),
            "index 9 is outside the parent's do")
    refused("a claim re-written instead of moved is refused",
            lambda s: s["cards"][1]["claims"].append({"from": 1, "text": "x"}), "re-writing a parent claim is not allowed")
    refused("a new card without its own evidence_detail is refused (the parent's is never inherited)",
            lambda s: s["cards"][1].pop("evidence_detail"), "evidence_detail is required on a new card")
    refused("a new claim whose quote is not at its locator is refused by the validator",
            lambda s: s["cards"][1]["claims"].append(
                {"text": "Invented.", "source": {"path": "Core/runtime.md", "locator": "Startup",
                                                 "quote": "This sentence is nowhere in the runtime file at all."}}),
            "quote not found at Core/runtime.md > Startup")
    refused("a new claim citing a missing file is refused",
            lambda s: s["cards"][1]["claims"].append(
                {"text": "Gone.", "source": {"path": "Core/nope.md", "locator": "", "quote": "nothing here to quote at all"}}),
            "nope.md")
    refused("a re-worded part without its parent index is refused",
            lambda s: s["cards"][1]["do"].append({"text": "invented"}), "a re-worded part is")
    refused("a boolean is not an index", lambda s: s["cards"][1]["do"].append(True), "an index into the parent's do")
    refused("a parent covers entry given to no card is refused", lambda s: s["cards"][1].update(covers=[]),
            "parent covers given to no card ['item-environment']")
    refused("a covers entry the parent does not have is refused",
            lambda s: s["cards"][1]["covers"].append("item-new"), "covers not on the parent ['item-new']")
    refused("a card without covers, when the parent has covers, is refused", lambda s: s["cards"][1].pop("covers"),
            "covers is required")
    refused("the parent must come first", lambda s: s["cards"].reverse(), "the first card keeps the parent's id")
    refused("one card is not a split", lambda s: s["cards"].pop(), "at least one new card")
    refused("a new id that already exists is refused", lambda s: s["cards"][1].update(id="procedure-run-twice"),
            "procedure-run-twice already exists")
    refused("an unknown key is refused", lambda s: s["cards"][1].update(colour="blue"), "unknown keys ['colour']")
    refused("the parent cannot change type", lambda s: s["cards"][0].update(type="lesson"), "the parent keeps its type")
    refused("a new card's id must match its type", lambda s: s["cards"][1].update(type="lesson"),
            "id must be kebab-case starting 'lesson-'")
    refused("a new card fails the card validator like any card (too few situations)",
            lambda s: s["cards"][1].update(situations=[7, 8]), "situations must have 6 to 20")
    refused("a new card fails the card validator like any card (summary too long)",
            lambda s: s["cards"][1].update(summary="x" * 301), "summary longer than 300")
    refused("a parent list left out is refused, so each item is placed on purpose",
            lambda s: s["cards"][0].pop("limits"), "give the parent's limits too")
    refused("tool must be true or false", lambda s: s["cards"][1].update(tool="yes"), "tool: true to carry")
    refused("an unknown parent is refused", lambda s: s.update(parent="rule-nope"), "is not a card")

    repo = split_repo()
    kb = K.Knowledge(repo)
    card = TK.load_card(repo, P)
    card["status"], card["evidence"]["strength"] = "candidate", "candidate"
    TK.write_card(repo, card)
    try:
        K.split_card(kb, good_spec())
        msg = ""
    except K.KnowledgeError as exc:
        msg = str(exc)
    expect("only a current card is split" in msg, f"a parent that is not current is refused ({msg[:120]})")
    shutil.rmtree(repo)


def test_new_tool_block():
    """A new card may take its own tool block when its command differs from the parent's: the parent's fields,
    and a cli its own do items state word for word."""
    block = {"cli": "python -B <earned-green>/awbp/awbp.py check", "mcp_tool": None, "read_only": False,
             "platform": "any"}

    def tool_repo():
        repo = split_repo()
        (repo / "tools").mkdir(exist_ok=True)
        (repo / "tools/env.py").write_text("print('env')\n", encoding="utf-8")   # do items name only real files
        card = TK.load_card(repo, P)
        card["tool"] = dict(block)
        card["do"][1] = "Record the environment with python -B tools/env.py before each check."
        TK.write_card(repo, card)
        return repo

    def run(new_block):
        repo = tool_repo()
        spec = good_spec()
        spec["cards"][1]["tool"] = new_block
        try:
            out, _r = K.split_plan(K.Knowledge(repo), spec)
            return out, ""
        except K.KnowledgeError as exc:
            return None, str(exc)
        finally:
            shutil.rmtree(repo)

    own = dict(block, cli="python -B tools/env.py")
    out, msg = run(own)
    expect(out is not None and out[1]["tool"] == own and out[0]["tool"] == block,
           f"a new card takes its own block whose cli its do states; the parent keeps its own ({msg[:160]})")
    out, msg = run(dict(block, cli="python -B tools/invented.py"))
    expect("must appear word for word in the card's own do items" in msg, f"an invented command is refused ({msg[:160]})")
    out, msg = run({"cli": "python -B tools/env.py"})
    expect("a new tool block has the parent's fields" in msg, f"a block with other fields is refused ({msg[:160]})")
    repo = tool_repo()
    spec = good_spec()
    spec["cards"][0]["tool"] = own
    try:
        K.split_plan(K.Knowledge(repo), spec)
        msg = ""
    except K.KnowledgeError as exc:
        msg = str(exc)
    expect("tool: true to carry" in msg, f"the parent cannot be given a new block in a split ({msg[:160]})")
    shutil.rmtree(repo)


def test_promote_refusals():
    repo = split_repo()
    kb = K.Knowledge(repo)
    K.split_card(kb, good_spec())
    for ids, needle, label in (([P], "is current, not candidate", "promoting a current card is refused"),
                               (["rule-nope"], "no such card", "promoting an unknown card is refused")):
        try:
            K.promote(kb, ids)
            msg = ""
        except K.KnowledgeError as exc:
            msg = str(exc)
        expect(needle in msg, f"{label} ({msg[:120]})")
    card = TK.load_card(repo, C)
    card["evidence"]["detail"] = "Split without a proposed strength."
    TK.write_card(repo, card)
    other = copy.deepcopy(card)
    other.update(id="rule-second-candidate", evidence={"strength": "candidate",
                                                       "detail": "Proposed strength: stable-rule. Fine."})
    other["related"] = [P]
    TK.write_card(repo, other)
    before = files(repo)
    try:
        K.promote(kb, ["rule-second-candidate", C])
        msg = ""
    except K.KnowledgeError as exc:
        msg = str(exc)
    expect("names no 'Proposed strength" in msg, f"a candidate with no proposed strength is refused ({msg[:120]})")
    expect(files(repo) == before, "promote is all or none: one bad card and nothing is written")
    card["evidence"]["detail"] = "Proposed strength: measured-positive. Wrong for a rule."
    TK.write_card(repo, card)
    try:
        K.promote(kb, [C])
        msg = ""
    except K.KnowledgeError as exc:
        msg = str(exc)
    expect("cannot have evidence.strength measured-positive" in msg,
           f"a proposed strength the card type cannot carry is refused by the validator ({msg[:160]})")
    shutil.rmtree(repo)


def test_cli():
    repo = split_repo()
    spec_path = repo / "spec.json"
    spec_path.write_text(json.dumps(good_spec()), encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out):
        code = K.main(["split", str(spec_path), "--dry-run"], repo=repo)
    expect(code == 0 and json.loads(out.getvalue())["written"] is False, "the CLI dry run exits 0 and prints the report")
    bad = good_spec()
    bad["cards"][0]["do"] = [0]
    spec_path.write_text(json.dumps(bad), encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out):
        code = K.main(["split", str(spec_path)], repo=repo)
    expect(code == 1 and "placed in no card" in out.getvalue(), "the CLI exits 1 and names the problem")
    out = io.StringIO()
    with redirect_stdout(out):
        code = K.main(["split", str(repo / "missing.json")], repo=repo)
    expect(code == 1 and "cannot read" in out.getvalue(), "a missing spec file exits 1, not a traceback")
    spec_path.write_text(json.dumps(good_spec()), encoding="utf-8")
    with redirect_stdout(io.StringIO()):
        code = K.main(["split", str(spec_path)], repo=repo)
    out = io.StringIO()
    with redirect_stdout(out):
        code2 = K.main(["promote", C], repo=repo)
    expect(code == 0 and code2 == 0 and f"current {C}" in out.getvalue(), "the CLI splits, then promotes")
    shutil.rmtree(repo)


def main():
    test_split_happy_path()
    test_split_refusals()
    test_new_tool_block()
    test_promote_refusals()
    test_cli()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
