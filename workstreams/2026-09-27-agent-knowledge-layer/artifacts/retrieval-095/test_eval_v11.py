#!/usr/bin/env python3
"""The v11 two-turn caller in eval_graded.py, on a fixture (no sealed set, no agent, no network).

    python -B test_eval_v11.py

caller8 writes turn-1 packets holding only the instructions and each task's text; retrieve8 runs the
caller's queries through knowledge.retrieve and writes turn-2 packets, refusing bad or missing queries;
packets5, unchanged, grades the opened cards that are in the turn-2 menu; retrieval-recall splits each
must item into opened, retrieved but judged no, and not retrieved.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ARTIFACTS = HERE.parent
REPO = HERE.parents[3]
sys.path.insert(0, str(ARTIFACTS))
sys.path.insert(0, str(REPO / "awbp" / "tests"))
import eval_graded as E  # noqa: E402
import test_knowledge as TK  # noqa: E402

K = E.K
PASS, FAIL = [], []
A, B, C = "rule-verify-final-state", "procedure-run-twice", "rule-review-by-other"


def check(label, cond, detail=""):
    (PASS if cond else FAIL).append(label + (f" ({detail})" if detail and not cond else ""))


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1), encoding="utf-8")


def fixture() -> tuple[Path, Path]:
    repo = TK.retrieval_repo()
    for cid, covers in ((A, ["item-a"]), (B, ["item-b"]), (C, ["item-c"])):
        card = TK.load_card(repo, cid)
        card["covers"] = covers
        TK.write_card(repo, card)
    here = Path(tempfile.mkdtemp(prefix="eg-v11-harness-"))
    write(here / "sealed" / "eval-fix.json", {"tasks": [
        {"id": "fix-1", "task_text": "Ship the nightly export and say when it is done.",
         "must_surface": ["item-a", "item-b", "item-c"]},
        {"id": "fix-2", "task_text": "Make the flaky report stable.", "must_surface": ["item-b"]}]})
    write(here / "inventory-G1.json", {"items": [{"id": "item-a", "statement": "Record what ran."},
                                                 {"id": "item-b", "statement": "Run it twice."},
                                                 {"id": "item-c", "statement": "Have another check it."}]})
    for g in ("G2", "G3"):
        write(here / f"inventory-{g}.json", {"items": []})
    write(here / "choices-fix.json", {"choices": {"fix-1": ["false-completion"], "fix-2": ["nondeterministic-output"]}})
    return repo, here


def run(fn, *args):
    try:
        fn(*args)
        return 0
    except SystemExit as exc:
        return exc.code


def main() -> int:
    repo, here = fixture()
    saved = (E.HERE, E.KB_REPO)
    E.HERE, E.KB_REPO = here, repo
    out = here / "graded" / "v11"
    try:
        E.caller8("fix", "v11")
        t1 = json.loads((out / E.TURN1_FILE).read_text(encoding="utf-8"))
        check("caller8: turn-1 instructions carry the server instructions as v11 shipped them, verbatim",
              E.v11_instructions() in t1["instructions"])
        recorded = ARTIFACTS / "graded" / "tune-v11" / "caller-packets-turn1.json"
        if recorded.exists():
            check("caller8: the frozen v11 frame reproduces the recorded tune-v11 turn-1 instructions exactly",
                  json.loads(recorded.read_text(encoding="utf-8"))["instructions"] == E._turn_frame() + E.TURN1_DO)
        check("caller8: ... and the skill's eg_retrieve step", "Call `eg_retrieve`" in t1["instructions"])
        check("caller8: each packet is the task id and text only",
              [sorted(p) for p in t1["packets"]] == [["task", "task_text"]] * 2)
        check("caller8: no must item reaches the caller", "item-" not in json.dumps(t1))

        queries = {"fix-1": ["zebra", "quokka", "narwhal", "ocelot", "a fifth plain query"], "fix-2": ["quokka"]}
        write(out / E.QUERIES_FILE, {"queries": {"fix-1": queries["fix-1"]}})
        check("retrieve8: a task without queries is refused", run(E.retrieve8, "fix", "v11") == 1)
        check("retrieve8: ... and nothing is written", not (out / E.TURN2_FILE).exists())
        write(out / E.QUERIES_FILE, {"queries": {**queries, "fix-2": ["quokka", "  "]}})
        check("retrieve8: a blank query is refused as the server would", run(E.retrieve8, "fix", "v11") == 1)
        write(out / E.QUERIES_FILE, {"queries": {**queries, "fix-9": ["zebra"]}})
        check("retrieve8: queries for a task not in the set are refused", run(E.retrieve8, "fix", "v11") == 1)
        write(out / E.QUERIES_FILE, {"queries": queries})
        check("retrieve8: valid queries run", run(E.retrieve8, "fix", "v11") == 0)
        t2 = json.loads((out / E.TURN2_FILE).read_text(encoding="utf-8"))
        kb = K.Knowledge(repo)
        by_task = {p["task"]: p for p in t2["packets"]}
        for task, qs in queries.items():
            want = json.loads(json.dumps(K.retrieve(kb, qs, scope="portable")["cards"]))
            check(f"retrieve8: {task}'s menu is exactly knowledge.retrieve at scope portable",
                  by_task[task]["menu"] == want and by_task[task]["queries"] == qs)
        check("retrieve8: fix-1 retrieved A and B, not C", {c["id"] for c in by_task["fix-1"]["menu"]} >= {A, B}
              and C not in {c["id"] for c in by_task["fix-1"]["menu"]}, str([c["id"] for c in by_task["fix-1"]["menu"]]))
        check("retrieve8: the portable scope: no internal card (ocelot matches only one) reaches the menu",
              "definition-internal-hunk" not in {c["id"] for p in t2["packets"] for c in p["menu"]})
        check("retrieve8: the menu cards carry every field the caller judges by",
              all({"id", "title", "type", "applies_when", "summary", "strength", "matched", "queries_hit",
                   "differs_from"} <= set(c) for c in by_task["fix-1"]["menu"]))
        check("retrieve8: turn-2 instructions ask for a mark on every card and the choices file",
              "EVERY returned card" in t2["instructions"] and E.CHOICES8_FILE in t2["instructions"])

        write(out / E.CHOICES8_FILE, {"opened": {"fix-1": [A, "rule-not-in-menu"], "fix-2": [B]},
                                      "marks": {"fix-1": {A: "yes", B: "no"}, "fix-2": {B: "maybe"}}})
        real_repo, E.REPO = E.REPO, repo                # packets5 reads REPO's cards, unchanged
        try:
            E.packets5("fix", here / "choices-fix.json", out / E.CHOICES8_FILE, "-", "v11")
        finally:
            E.REPO = real_repo
        key = json.loads((out / "key.json").read_text(encoding="utf-8"))["key"]
        rp = {p["task"]: p for p in json.loads((out / "recall-packets.json").read_text(encoding="utf-8"))["packets"]}
        lab = next(label for label, rk in key["fix-1"].items() if rk == "layer")
        layer = [c["id"] for c in next(x for x in rp["fix-1"]["lists"] if x["label"] == lab)["cards"]]
        check("packets5 (unchanged): grades the opened cards that are in the turn-2 menu", layer == [A], str(layer))

        rr = E.retrieval_recall("fix", "v11")
        tot = rr["totals"]
        check("retrieval-recall: totals split opened, judged no and not retrieved",
              (tot["must"], tot["retrieved"], tot["opened"], tot["judged_no"], tot["not_retrieved"]) == (4, 3, 2, 1, 1),
              str(tot))
        row = next(r for r in rr["tasks"] if r["task"] == "fix-1")
        check("retrieval-recall: item-c is not retrieved, item-b retrieved but judged no (marked no)",
              row["not_retrieved"] == ["item-c"] and row["judged_no"] == [{"item": "item-b", "cards": [B],
                                                                          "marks": {B: "no"}}], str(row))
        check("retrieval-recall: written to retrieval-recall.json", (out / "retrieval-recall.json").exists())

        # P1 hybrid: retrieve8 takes the embedding provider (P2 measures with it); no network, no paid call.
        import os
        import eg_embeddings as EE
        import test_retrieval_dense as TD
        saved_env = {k: os.environ.pop(k, None) for k in ("EG_EMBEDDINGS", "EG_EMBEDDINGS_CACHE")}
        try:
            before = (out / E.TURN2_FILE).read_bytes()
            check("retrieve8 --embeddings openai without EG_EMBEDDINGS=1 is refused (no silent BM25 arm)",
                  run(E.retrieve8, "fix", "v11", "--embeddings", "openai") == 1)
            check("retrieve8: ... and nothing is written", (out / E.TURN2_FILE).read_bytes() == before)
            check("retrieve8: an unknown option is a usage error", run(E.retrieve8, "fix", "v11", "--dense") == 2)
            check("retrieve8: a non-positive --embeddings-timeout is a usage error",
                  run(E.retrieve8, "fix", "v11", "--embeddings", "openai", "--embeddings-timeout", "0") == 2)
            check("retrieve8: a cache folder inside the checkout is refused",
                  run(E.retrieve8, "fix", "v11", "--embeddings", "openai", "--embeddings-cache",
                      str(EE.CHECKOUT / "cache-here")) == 2 and not (EE.CHECKOUT / "cache-here").exists())
            texts = sorted({t for cd in K.Knowledge(repo).cards().values() for _f, t in K._retrieval_fields(cd)}
                           | {q for qs in queries.values() for q in qs})
            vectors = TD.hash_vectors(texts)
            check("retrieve8 with a recorded provider runs",
                  run(lambda *a: E.retrieve8(*a, provider=EE.FixtureEmbeddings(vectors)), "fix", "v11") == 0)
            t2 = json.loads((out / E.TURN2_FILE).read_text(encoding="utf-8"))
            by_task = {p["task"]: p for p in t2["packets"]}
            for task, qs in queries.items():
                want = json.loads(json.dumps(K.retrieve(kb, qs, scope="portable",
                                                        embeddings=EE.FixtureEmbeddings(vectors))))
                check(f"retrieve8 hybrid: {task}'s menu is exactly the hybrid knowledge.retrieve",
                      by_task[task]["menu"] == want["cards"] and by_task[task]["eg_retrieve_result"]["dense"]["used"])
            failing = EE.FixtureEmbeddings({"only": [1.0] * 8})
            check("retrieve8: a provider that fails on any task is refused, nothing written",
                  run(lambda *a: E.retrieve8(*a, provider=failing), "fix", "v11") == 1
                  and json.loads((out / E.TURN2_FILE).read_text(encoding="utf-8")) == t2)
        finally:
            for k, v in saved_env.items():
                if v is not None:
                    os.environ[k] = v
    finally:
        E.HERE, E.KB_REPO = saved
        shutil.rmtree(here, ignore_errors=True)
        shutil.rmtree(repo, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
