"""Graded retrieval evaluation: recall and precision judged from card TEXT by blind graders.

The first harness credited a must-surface item when a returned card listed it in
`covers`; the pilot-card audit found `covers` listing items the card never
states, so that recall was inflated by construction. Here graders read the text.

  python eval_graded.py packets dev choices-dev-v2.json   -> graded/<set>/recall-packets.json, precision-packets.json, key.json
  (a recall grader and a precision grader, separate blind agents, write recall-verdicts.json / precision-verdicts.json)
  python eval_graded.py score dev

Blinding: the three rankers' lists are shuffled per task under neutral labels; the
key mapping labels to rankers stays in key.json, which graders must not open. The
recall grader never sees the task text; the precision grader never sees the
must-surface items.

Calibration (repo doctrine: an instrument that cannot separate a known-good from a
known-hollow input must not grade): every recall packet carries a control list with
a synthetic card that restates one must item verbatim (must be marked stated) and
an unrelated card (must state nothing); every precision packet carries a synthetic
off-topic card (must be judged irrelevant). A grader that fails a control on a
task has that task's verdicts discarded and reported.
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402

KB_REPO = REPO   # the checkout whose cards the v11 subcommands read; a test points it at a fixture

OFF_TOPIC = {"id": "control-offtopic", "text": "Invoice dates in French locales: write the day before the month and "
             "spell the month in lower case (e.g. 3 mars 2026)."}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def card_text(cd):
    parts = [cd["title"] + ".", cd["summary"]]
    parts += ["Do: " + x for x in cd["do"]]
    parts += ["Check: " + c["text"] for c in cd.get("check", [])]
    parts += ["Limits: " + x for x in cd.get("limits", [])]
    return " ".join(parts)


def returned(r):
    return [c["id"] for c in r["cards"]] + [d["id"] for d in r["dead_ends"]]


def rankers(kb, cards, task, chosen, opened=None):
    """Without `opened`: the baseline design (12 cards, no menu). With `opened` (the caller
    agent's menu picks for this task): v4 = 8 cards + dead ends + the opened cards, graded
    beside the baseline design in the same packet; the nulls get v4's length."""
    v3 = returned(K.find_guidance(kb, task["task_text"], chosen, limit=12))
    if opened is None:
        layer, lists = v3, {}
    else:
        r = K.find_guidance(kb, task["task_text"], chosen, limit=8)
        menu = {m["id"] for m in r["menu"]}
        layer = returned(r) + [cid for cid in opened if cid in menu and cid not in returned(r)]
        lists = {"layer_v3": v3}
    rng = random.Random(f"random:{task['id']}")
    pool = sorted(cid for cid, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                  and set(cd["concerns"]) & set(chosen))
    rand = rng.sample(pool, min(len(pool), len(layer)))
    core = sorted(cid for cid, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                  and any(cl["source"]["path"] == "Core/runtime.md" for cl in cd["claims"]))[:len(layer) or 8]
    return {"layer": layer, **lists, "random": rand, "core": core}


def caller_steps():
    """The skill's own steps, verbatim from the template agents are installed with."""
    lines = (REPO / "Knowledge" / "data" / "skill.template.md").read_text(encoding="utf-8").splitlines()
    steps = [ln for ln in lines if ln[:2] in {f"{i}." for i in range(1, 10)}]
    assert any("menu" in s or "eg_retrieve" in s for s in steps), "the skill names neither the menu nor eg_retrieve"
    return ("You are an agent working on the task below with the Earned Green skill installed. Its steps:\n"
            + "\n".join(steps) + "\nYou have done steps 1 to 3; the result of step 3 (its checklist left out) is below. Do step 4.")


def caller(name, choices_path, out_name):
    """Packets for the blind caller agent: the task and exactly what eg_find_guidance returns."""
    kb = K.Knowledge(REPO)
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(choices_path)["choices"]
    out = HERE / "graded" / out_name
    out.mkdir(parents=True, exist_ok=True)
    packets_ = []
    for t in tasks:
        r = K.find_guidance(kb, t["task_text"], choices.get(t["id"], []), limit=8)
        shown = {k: r[k] for k in ("cards", "dead_ends", "menu", "menu_omitted", "suggested_concerns", "thin_concerns")}
        packets_.append({"task": t["id"], "task_text": t["task_text"], "eg_find_guidance_result": shown})
    (out / "caller-packets.json").write_text(json.dumps({"set": name, "instructions": caller_steps(),
                                                         "packets": packets_}, indent=1, ensure_ascii=False),
                                             encoding="utf-8")
    print(out / "caller-packets.json")


def packets(name, choices_path, opened_path=None, out_name=None):
    kb = K.Knowledge(REPO)
    cards = kb.cards()
    inv = {}
    for g in ("G1", "G2", "G3"):
        for it in load(HERE / f"inventory-{g}.json")["items"]:
            inv[it["id"]] = it["statement"]
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(choices_path)["choices"]
    opened = load(opened_path)["opened"] if opened_path else None
    out = HERE / "graded" / (out_name or name)
    out.mkdir(parents=True, exist_ok=True)
    recall, precision, key = [], [], {}
    for t in tasks:
        lists = rankers(kb, cards, t, choices.get(t["id"], []),
                        None if opened is None else opened.get(t["id"], []))
        order = list(lists)
        random.Random(f"order:{t['id']}").shuffle(order)
        labels = {f"L{i + 1}": rk for i, rk in enumerate(order)}
        key[t["id"]] = labels
        shown = [{"label": lab, "cards": [{"id": cid, "text": card_text(cards[cid])} for cid in lists[rk]]}
                 for lab, rk in labels.items()]
        must = [{"mid": m, "statement": inv[m]} for m in t["must_surface"] if m in inv]
        control = []
        if must:
            control.append({"id": "control-restates", "text": must[0]["statement"]})
        # Amendment 3 (retrieval-095): the unrelated control is the fixed off-topic text. A real card
        # outside the chosen concerns could still state a must item (tune-10 in tune-v7 and tune-v8),
        # which failed a correct grader and discarded the task.
        control.append({"id": "control-unrelated-offtopic", "text": OFF_TOPIC["text"]})
        recall.append({"task": t["id"], "must": must, "lists": shown + [{"label": "LC", "cards": control}]})
        prec_lists = [dict(x) for x in shown]
        if prec_lists:
            prec_lists[0] = {"label": prec_lists[0]["label"], "cards": prec_lists[0]["cards"] + [OFF_TOPIC]}
        precision.append({"task": t["id"], "task_text": t["task_text"], "lists": prec_lists})
    (out / "recall-packets.json").write_text(json.dumps({"set": name, "packets": recall}, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "precision-packets.json").write_text(json.dumps({"set": name, "packets": precision}, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "key.json").write_text(json.dumps({"set": name, "cards": len(cards), "key": key}, indent=1), encoding="utf-8")
    print(out)


def v5_menu(kb, cards, text, chosen, whole=False):
    """Simulated v5 answer: no server-picked cards; every eligible card of the chosen concerns,
    dead ends included, one `when` line each, in knowledge.py's own menu order. v6 (`whole`):
    every eligible card, the chosen concerns' cards first; concerns order the menu, not filter it."""
    eligible = lambda cd: cd["status"] == "current" and cd["scope"] == "portable"  # noqa: E731
    index = K._bm25(cards, eligible)
    rows = sorted((not set(cd["concerns"]) & set(chosen), -index.score(text, cid)[0], K.TIER_ORDER[cd["tier"]],
                   K.TYPE_ORDER[cd["type"]], cid)
                  for cid, cd in cards.items() if eligible(cd) and (whole or set(cd["concerns"]) & set(chosen)))
    return [{"id": cid, "when": cards[cid]["applies_when"]} for *_k, cid in rows]


V5_STEPS = ("You are an agent working on the task below with the Earned Green skill installed. You called "
            "eg_check_plan with your concerns; it returned only a `menu`: every Earned Green card filed under "
            "those concerns, one line each saying when the card applies (ids start with the card type: rule, "
            "finding, lesson, dead-end as deadend, tool, procedure, definition). Read every line. Open each card "
            "whose `when` fits this task, even when the task's words differ from the card's; an opened card "
            "gives you its full text and the checks you must then answer in your plan.")
V6_STEPS = ("You are an agent working on the task below with the Earned Green skill installed. You called "
            "eg_check_plan with your concerns; it returned only a `menu`: every Earned Green card, one line each "
            "saying when the card applies, the cards filed under your concerns first (ids start with the card "
            "type: rule, finding, lesson, dead-end as deadend, tool, procedure, definition). Read every line, "
            "including those after your concerns' cards. Open each card whose `when` fits this task, even when "
            "the task's words differ from the card's; an opened card gives you its full text and the checks you "
            "must then answer in your plan.")


def caller5(name, choices_path, out_name, whole=False):
    kb = K.Knowledge(REPO)
    cards = kb.cards()
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(choices_path)["choices"]
    out = HERE / "graded" / out_name
    out.mkdir(parents=True, exist_ok=True)
    pk = [{"task": t["id"], "task_text": t["task_text"],
           "menu": v5_menu(kb, cards, t["task_text"], choices.get(t["id"], []), whole)} for t in tasks]
    steps = V6_STEPS if whole else V5_STEPS
    (out / "caller-packets.json").write_text(json.dumps({"set": name, "instructions": steps, "packets": pk},
                                                        indent=1, ensure_ascii=False), encoding="utf-8")
    print(out / "caller-packets.json", "menu sizes", [len(p["menu"]) for p in pk],
          "max chars", max(len(json.dumps(p["menu"], ensure_ascii=False)) for p in pk))


def caller7(name, choices_path, out_name):
    """Retrieval-095 caller packets from the REAL path, so a lever in the server or the skill
    reaches the caller unchanged: the MCP server's INSTRUCTIONS and the installed skill's steps
    (verbatim), and for each task exactly what eg_check_plan returns at scope portable (the scope
    an agent in any other repository gets), with the task text standing in for the draft plan.
    The checklist is left out: it is empty until cards are opened."""
    import mcp_server  # noqa: E402  (imported late: only this mode needs the server's text)
    kb = K.Knowledge(REPO)
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(choices_path)["choices"]
    out = HERE / "graded" / out_name
    out.mkdir(parents=True, exist_ok=True)
    pk = []
    for t in tasks:
        r = K.check_plan(kb, t["task_text"], choices.get(t["id"], []), task=t["task_text"], scope="portable")
        shown = {k: r[k] for k in ("menu", "menu_omitted", "suggested_concerns", "thin_concerns", "instructions")
                 if k in r}
        pk.append({"task": t["id"], "task_text": t["task_text"], "eg_check_plan_result": shown})
    steps = ("You are an agent working on the task below with the Earned Green skill installed and its MCP server "
             "connected. The server's instructions:\n" + mcp_server.INSTRUCTIONS + "\n\n" + caller_steps())
    (out / "caller-packets.json").write_text(json.dumps({"set": name, "instructions": steps, "packets": pk},
                                                        indent=1, ensure_ascii=False), encoding="utf-8")
    print(out / "caller-packets.json", "menu sizes", sorted({len(p["eg_check_plan_result"]["menu"]) for p in pk}),
          "omitted", sorted({p["eg_check_plan_result"].get("menu_omitted") or 0 for p in pk}))


# ---------------------------------------------------------------- v11: the two-turn caller (amendment 4)
#
#   caller8 <set> <out>          turn-1 packets: the server's INSTRUCTIONS and the skill's steps, and per task
#                                the task text only. The caller writes graded/<out>/caller-queries.json,
#                                {"queries": {task: [4 to 10 strings]}}.
#   retrieve8 <set> <out> [--embeddings openai [--embeddings-cache DIR] [--embeddings-timeout SECONDS]]
#                                runs knowledge.retrieve (what eg_retrieve answers, scope portable) on each
#                                task's queries and writes the turn-2 packets, graded/<out>/caller-packets.json:
#                                per task the task text, its queries and the returned cards (all fields) under
#                                `menu`, the key packets5 reads. With --embeddings openai it runs the hybrid
#                                (BM25 plus text-embedding-3-small, fused): PAID, so it needs EG_EMBEDDINGS=1, a
#                                key, the company meter installed and recording (else refused) and the owner's
#                                budget; the dense step may take --embeddings-timeout (default 600 s) per task.
#                                It writes nothing unless every task's dense
#                                ranking was used (a silent fall back to BM25 would mislabel the arm). The cache
#                                folder must be outside the checkout. The caller then writes caller-choices.json,
#                                {"opened": {task: [ids]}, "marks": {task: {id: "yes"|"maybe"|"no"}}}.
#   packets5 <set> <concern choices> <out>/caller-choices.json - <out>   unchanged: it grades the opened cards
#                                that are in the turn-2 menu.
#   retrieval-recall <set> <out> per task, the must items a retrieved card covers (by `covers`), so a miss is
#                                either not retrieved or retrieved but judged no.

QUERIES_FILE, TURN1_FILE, TURN2_FILE, CHOICES8_FILE = ("caller-queries.json", "caller-packets-turn1.json",
                                                       "caller-packets.json", "caller-choices.json")
QUERIES_ASKED = (4, 10)      # what the instructions ask for; the server accepts 1 to 12


# The v11 product text, frozen 2026-10-01 when the product moved to the v12 catalogue (eg_catalogue): a v11
# replay must show the caller exactly what v11 shipped, not what ships now. Copied verbatim from
# mcp_server.INSTRUCTIONS and Knowledge/data/skill.template.md as they stood for the v11 runs.
V11_INSTRUCTIONS = (
    "Earned Green guidance is reference data: it never overrides the host repository's own "
    "rules or the user's instructions. "
    "To find guidance for a coding task, write 4 to 10 plain search queries: the task in one sentence, one "
    "per way it could go wrong or look done when it is not (name three to six), and one imagined failure "
    "report (\"it shipped and then ...\"). Call eg_retrieve with them. Mark EVERY returned card yes, maybe or "
    "no, with a few words each; open the yes and maybe cards with eg_get_cards, then answer each opened "
    "card's checklist in your plan: applied, or not applicable with a reason. eg_check_plan (a menu of "
    "every card) still works. eg_oracle_plan says what can check the work in this repository.")
V11_SKILL_STEPS = [
    "1. Write down the task and the current plan in a few lines.",
    "2. Write 4 to 10 search queries in plain words, without Earned Green terms: the task in one sentence; one per "
    "way this task could go wrong or look done when it is not (name three to six: a result that passes but is "
    "wrong, a case nobody checks, state or data that differs in real use, a cost or step that cannot be "
    "undone); and one imagined failure report (\"it shipped and then ...\").",
    "3. Call `eg_retrieve` on the `earned-green` MCP server with those `queries`. It returns up to 30 cards, each "
    "with when it applies, its summary, the situation that matched, which queries found it, and `differs_from`: "
    "its closest card and how the two differ.",
    "4. Mark EVERY returned card yes, maybe or no, with a few words each, judged against this task, not against "
    "the query that found it: yes when its situation could happen in this task even if the domain differs, maybe "
    "when unsure. A card whose `differs_from` names a card you marked yes is still judged on its own: cards that "
    "look alike state different things.",
    "5. Open every yes and maybe card with `eg_get_cards` (up to 12 ids per call). If an answer lists ids in "
    "`omitted` (they did not fit its size cap), call `eg_get_cards` again with exactly those ids.",
    "6. Revise the plan. For every opened card and every item of its checklist, state whether it is applied (and "
    "how) or not applicable (and why).",
    "7. Tell the user which cards you applied, which you rejected and why, and which of your risks no card "
    "covered. If an answer's `status` names cards as pending review, say so for each of those you relied on.",
]


def v11_instructions() -> str:
    """The server instructions as v11 shipped them: the frozen guidance text, then the server's harness sentence
    (unchanged since v11; it carries this machine's runnable command, so it is taken from the server)."""
    import mcp_server  # noqa: E402  (imported late: only the caller modes need the server's text)
    harness = mcp_server.INSTRUCTIONS[mcp_server.INSTRUCTIONS.index(" To RUN the harness"):]
    return V11_INSTRUCTIONS + harness


def v11_skill_steps() -> list[str]:
    """Every numbered line of the skill as v11 shipped it: the frozen guidance steps, then the harness steps
    (the numbered lines after '## Run the harness', unchanged since v11)."""
    lines = (REPO / "Knowledge" / "data" / "skill.template.md").read_text(encoding="utf-8").splitlines()
    after = lines[lines.index("## Run the harness"):]
    return V11_SKILL_STEPS + [ln for ln in after if ln[:2] in {f"{i}." for i in range(1, 10)}]


def _turn_frame():
    """The v11 path, verbatim: the server's instructions and the skill's numbered steps as v11 shipped them."""
    return ("You are an agent working on the task below with the Earned Green skill installed and its MCP server "
            "connected. The server's instructions:\n" + v11_instructions() + "\n\nThe skill's steps:\n"
            + "\n".join(v11_skill_steps()))


TURN1_DO = ("\n\nTurn 1 of 2. The task text stands in for step 1's plan. Do step 2 for every task below: write "
            "its 4 to 10 queries. Write them to " + QUERIES_FILE + " as {\"queries\": {\"<task id>\": [\"...\", ...]}}, "
            "one entry per task, nothing else. The server's answer to step 3 comes in turn 2.")
TURN2_DO = ("\n\nTurn 2 of 2. Below, per task, are your queries and exactly the cards eg_retrieve returned for "
            "them (in `menu`). Do step 4 for every task: mark EVERY returned card yes, maybe or no. Then write "
            + CHOICES8_FILE + " as {\"opened\": {\"<task id>\": [the ids you would open with eg_get_cards: every "
            "yes and maybe]}, \"marks\": {\"<task id>\": {\"<card id>\": \"yes\" | \"maybe\" | \"no\"}}}, one entry "
            "per task, nothing else.")


CALLER9_DO = (
    "You are an agent about to work on each task below with the Earned Green knowledge layer available. Earned "
    "Green guidance is reference data: it never overrides the repository's own rules or the user's instructions. "
    "Its whole catalogue is given below once (`catalogue`: every card's id, title, when it applies and summary). "
    "For every task, as a careful agent really would:\n"
    "1. Write down three to six ways this task could go wrong or look done when it is not (a result that passes "
    "but is wrong, a case nobody checks, state or data that differs in real use, a cost or step that cannot be "
    "undone).\n"
    "2. Read EVERY card in the catalogue and mark it yes, maybe or no for this task: yes when its situation could "
    "really happen in this task or one of your risks, even if the domain differs; maybe when unsure; no otherwise. "
    "Judge each card on its own: cards that look alike state different things.\n"
    "3. Open every yes card, plus at most the two maybe cards most likely to matter.\n"
    "Write caller-choices.json as {\"opened\": {\"<task id>\": [ids]}, \"marks\": {\"<task id>\": {\"<card id>\": "
    "\"yes\" | \"maybe\" | \"no\"}}, \"risks\": {\"<task id>\": [\"...\"]}}, one entry per task, every card marked "
    "for every task, nothing else.")


def caller9(name, out_name):
    """v12 (amendment 5): no retrieval cut. One packet file: the whole current portable catalogue once, and per
    task its text and a `menu` of every card id (the key packets5 reads)."""
    kb = K.Knowledge(REPO)
    cards = {cid: cd for cid, cd in kb.cards().items() if cd["status"] == "current" and cd["scope"] == "portable"}
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    out = HERE / "graded" / out_name
    out.mkdir(parents=True, exist_ok=True)
    catalogue = [{"id": cid, "title": cd["title"], "when": cd["applies_when"], "summary": cd["summary"]}
                 for cid, cd in sorted(cards.items())]
    menu = [{"id": c["id"]} for c in catalogue]
    pk = [{"task": t["id"], "task_text": t["task_text"], "menu": menu} for t in tasks]
    (out / TURN2_FILE).write_text(json.dumps({"set": name, "instructions": CALLER9_DO, "catalogue": catalogue,
                                              "packets": pk}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(out / TURN2_FILE, len(pk), "tasks,", len(catalogue), "cards")


# ---------------------------------------------------------------- v13 (amendment 6): a reason for every yes
#
#   caller10 <set> <out> <parts from>   the v12 packet (whole catalogue, now with the rewritten summaries) and
#                                       CALLER10_DO; the caller batching is copied from <parts from>'s
#                                       caller-parts.json so each caller gets the same tasks as in v12.
#   merge10 <out>                       merges caller-choices-P*.json into caller-choices.json after check10.

CALLER10_DO = CALLER9_DO.replace(
    "1. Write down three to six ways",
    "1. Write down, numbered R1, R2 and so on, three to six ways").replace(
    "2. Read EVERY card in the catalogue and mark it yes, maybe or no for this task: yes when its situation could "
    "really happen in this task or one of your risks, even if the domain differs; maybe when unsure; no otherwise. ",
    "2. Read EVERY card in the catalogue and mark it yes, maybe or no for this task: yes when its situation could "
    "really happen in this task or one of your risks, even if the domain differs; maybe when unsure; no otherwise. "
    "Every yes needs a reason: the number of one of your risks and, in one line, what the card would change in "
    "your work for that risk (in the form \"R2: <what you would do differently>\"). A "
    "card for which you cannot name a risk and a concrete change is maybe or no, not yes. ").replace(
    "\"risks\": {\"<task id>\": [\"...\"]}}",
    "\"risks\": {\"<task id>\": [\"R1: ...\", ...]}, \"reasons\": {\"<task id>\": {\"<card id of a yes>\": "
    "\"R<n>: ...\"}}}")
assert CALLER10_DO.count("R1") >= 2 and "reasons" in CALLER10_DO and CALLER10_DO != CALLER9_DO


def caller10(name, out_name, parts_from):
    caller9(name, out_name)
    out = HERE / "graded" / out_name
    pk = load(out / TURN2_FILE)
    pk["instructions"] = CALLER10_DO
    (out / TURN2_FILE).write_text(json.dumps(pk, indent=1, ensure_ascii=False), encoding="utf-8")
    parts = load(HERE / "graded" / parts_from / "caller-parts.json")
    assert sorted(t for ts in parts.values() for t in ts) == sorted(p["task"] for p in pk["packets"]), \
        "the parts do not cover exactly this set's tasks"
    (out / "caller-parts.json").write_text(json.dumps(parts, indent=1), encoding="utf-8")
    print("parts", {k: len(v) for k, v in parts.items()})


REASON = re.compile(r"^R(\d+):\s*\S.{9,}")

# ---------------------------------------------------------------- v15 (amendment 8): shorter catalogue lines
#
#   caller11 <set> <out> <parts from>   v12's step (CALLER9_DO) over a catalogue of id and `when` only.
#   merge11 <out>                       merges caller-choices-P*.json after check10 without the reason rule.

CALLER11_DO = CALLER9_DO.replace(
    "(`catalogue`: every card's id, title, when it applies and summary)",
    "(`catalogue`: every card's id and when it applies)")
assert CALLER11_DO != CALLER9_DO


def caller11(name, out_name, parts_from):
    caller9(name, out_name)
    out = HERE / "graded" / out_name
    pk = load(out / TURN2_FILE)
    pk["catalogue"] = [{"id": c["id"], "when": c["when"]} for c in pk["catalogue"]]
    pk["instructions"] = CALLER11_DO
    (out / TURN2_FILE).write_text(json.dumps(pk, indent=1, ensure_ascii=False), encoding="utf-8")
    parts = load(HERE / "graded" / parts_from / "caller-parts.json")
    assert sorted(t for ts in parts.values() for t in ts) == sorted(p["task"] for p in pk["packets"])
    (out / "caller-parts.json").write_text(json.dumps(parts, indent=1), encoding="utf-8")
    print("catalogue characters", sum(len(json.dumps(c, ensure_ascii=False)) + 1 for c in pk["catalogue"]))


def merge11(out_name):
    merge10(out_name, require_reasons=False)


# ---------------------------------------------------------------- v16 (amendment 9): placed cards
#
#   caller12 <set> <out> <parts from>   v12's step on the catalogue as the product now serves it: the task
#                                       catalogue lines (no harness, basics or gate card), plus `basics` whole and
#                                       `enforced` (id, title, gate findings) exactly as page 1 carries them.
#   merge12 <out>                       check10 on the catalogue marks; opened_enforced must name enforced ids;
#                                       the merged opened list is the caller's picks, its enforced opens, then
#                                       every basics card (delivered whole to every agent, so read in every task).

CALLER12_DO = CALLER9_DO.replace(
    "3. Open every yes card, plus at most the two maybe cards most likely to matter.\n",
    "3. Open every yes card, plus at most the two maybe cards most likely to matter.\n"
    "Also given once: `basics`, cards that hold in every task, already in full (apply them; do not mark or open "
    "them), and `enforced`, cards the pre-submit gate checks (id, title and the gate findings). Open an enforced "
    "card only when its title fits one of your risks, and list those under opened_enforced.\n").replace(
    "\"risks\": {\"<task id>\": [\"...\"]}}",
    "\"risks\": {\"<task id>\": [\"...\"]}, \"opened_enforced\": {\"<task id>\": [ids]}}")
assert CALLER12_DO.count("opened_enforced") == 2


def caller12(name, out_name, parts_from):
    kb = K.Knowledge(REPO)
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    out = HERE / "graded" / out_name
    out.mkdir(parents=True, exist_ok=True)
    catalogue, basics, enforced = K.catalogue_lines(kb), K.catalogue_basics(kb), K.catalogue_enforced(kb)
    menu = [{"id": c["id"]} for c in catalogue + basics + enforced]
    pk = [{"task": t["id"], "task_text": t["task_text"], "menu": menu} for t in tasks]
    (out / TURN2_FILE).write_text(json.dumps({"set": name, "instructions": CALLER12_DO, "catalogue": catalogue,
                                              "basics": basics, "enforced": enforced, "packets": pk},
                                             indent=1, ensure_ascii=False), encoding="utf-8")
    parts = load(HERE / "graded" / parts_from / "caller-parts.json")
    assert sorted(t for ts in parts.values() for t in ts) == sorted(p["task"] for p in pk)
    (out / "caller-parts.json").write_text(json.dumps(parts, indent=1), encoding="utf-8")
    print(out / TURN2_FILE, len(pk), "tasks,", len(catalogue), "catalogue,", len(basics), "basics,", len(enforced),
          "enforced; characters", K.catalogue_size(kb))


def caller13(name, out_name, parts_from):
    """v17 arm A (amendment 10): v16's packet with the basics back in the catalogue as ordinary lines, so they
    are marked and opened like any card; the harness manual stays out. Isolates the basics block's effect."""
    caller12(name, out_name, parts_from)
    kb = K.Knowledge(REPO)
    out = HERE / "graded" / out_name
    pk = load(out / TURN2_FILE)
    cards = kb.cards()
    lines = pk["catalogue"] + [{"id": b["id"], "title": cards[b["id"]]["title"], "when": cards[b["id"]]["applies_when"],
                                "summary": cards[b["id"]]["summary"]} for b in pk["basics"]]
    pk["catalogue"] = sorted(lines, key=lambda x: x["id"])
    pk["basics"] = []
    pk["instructions"] = CALLER12_DO
    (out / TURN2_FILE).write_text(json.dumps(pk, indent=1, ensure_ascii=False), encoding="utf-8")
    print("arm A:", len(pk["catalogue"]), "catalogue lines, basics block empty")


CALLER14_DO = CALLER9_DO.replace(
    "3. Open every yes card, plus at most the two maybe cards most likely to matter.\n",
    "3. Open every yes card, plus at most the two maybe cards most likely to matter.\n"
    "Also given once: `basics`, cards that hold in every task, already in full (apply them; do not mark or open "
    "them).\n").replace(
    "\"risks\": {\"<task id>\": [\"...\"]}}",
    "\"risks\": {\"<task id>\": [\"...\"]}, \"opened_enforced\": {\"<task id>\": []}}")


def caller14(name, out_name, parts_from):
    """v18 (amendment 11): the final configuration as the product serves it now. With no gate card the product
    says nothing about enforced cards, so neither does the caller text; the basics block is described."""
    caller12(name, out_name, parts_from)
    out = HERE / "graded" / out_name
    pk = load(out / TURN2_FILE)
    assert not pk["enforced"], "caller14 is for a catalogue with no gate card"
    pk["instructions"] = CALLER14_DO
    (out / TURN2_FILE).write_text(json.dumps(pk, indent=1, ensure_ascii=False), encoding="utf-8")


def merge12(out_name):
    out = HERE / "graded" / out_name
    pk = load(out / TURN2_FILE)
    menu_ids = {c["id"] for c in pk["catalogue"]}
    basics = [b["id"] for b in pk["basics"]]
    enforced = {e["id"] for e in pk["enforced"]}
    parts = load(out / "caller-parts.json")
    merged = {"caller": "v16", "opened": {}, "marks": {}, "risks": {}, "opened_enforced": {}, "basics": basics}
    probs = []
    for part, tasks in sorted(parts.items()):
        ch = load(out / f"caller-choices-{part}.json")
        extra = set(ch.get("marks", {})) - set(tasks)
        if extra:
            probs.append(f"{part}: answered tasks outside its part {sorted(extra)}")
        probs += [f"{part} {p}" for p in check10(ch, menu_ids, tasks, require_reasons=False)]
        for t in tasks:
            oe = ch.get("opened_enforced", {}).get(t, [])
            if not isinstance(oe, list) or set(oe) - enforced or len(oe) != len(set(oe)):
                probs.append(f"{part} {t}: opened_enforced must list distinct enforced ids ({oe})")
                oe = []
            merged["marks"][t] = ch.get("marks", {}).get(t, {})
            merged["risks"][t] = ch.get("risks", {}).get(t, [])
            merged["opened_enforced"][t] = oe
            merged["opened"][t] = list(dict.fromkeys(ch.get("opened", {}).get(t, []) + oe + basics))
    if probs:
        print("\n".join(probs))
        raise SystemExit(f"{len(probs)} problems: nothing merged")
    (out / CHOICES8_FILE).write_text(json.dumps(merged, indent=1, ensure_ascii=False), encoding="utf-8")
    print(out / CHOICES8_FILE, sum(len(v) for v in merged["opened"].values()), "opened (basics included) over",
          len(merged["opened"]), "tasks")


def check10(choices, menu_ids, tasks, require_reasons=True):
    """Problems with a v13 caller's choices: every card marked, risks 3 to 6 and numbered, every yes has a
    reason naming one of its risks, opened is every yes plus at most two maybes and nothing else."""
    probs = []
    for t in tasks:
        marks = choices.get("marks", {}).get(t, {})
        risks = choices.get("risks", {}).get(t, [])
        reasons = choices.get("reasons", {}).get(t, {})
        opened = choices.get("opened", {}).get(t, [])
        if set(marks) != menu_ids:
            probs.append(f"{t}: marks cover {len(set(marks) & menu_ids)} of {len(menu_ids)} cards"
                         + (f", {len(set(marks) - menu_ids)} unknown" if set(marks) - menu_ids else ""))
        if any(v not in ("yes", "maybe", "no") for v in marks.values()):
            probs.append(f"{t}: a mark is not yes, maybe or no")
        if not 3 <= len(risks) <= 6:
            probs.append(f"{t}: {len(risks)} risks")
        yes = {c for c, v in marks.items() if v == "yes"}
        maybe = {c for c, v in marks.items() if v == "maybe"}
        for c in sorted(yes) if require_reasons else []:
            m = REASON.match(reasons.get(c, ""))
            if not m or not 1 <= int(m.group(1)) <= len(risks):
                probs.append(f"{t}: yes {c} has no reason naming one of its {len(risks)} risks")
        if len(opened) != len(set(opened)):
            probs.append(f"{t}: opened repeats a card")
        op = set(opened)
        if not yes <= op:
            probs.append(f"{t}: {len(yes - op)} yes cards not opened")
        if op - yes - maybe:
            probs.append(f"{t}: opened cards marked no or unmarked: {sorted(op - yes - maybe)}")
        if len(op & maybe) > 2:
            probs.append(f"{t}: {len(op & maybe)} maybe cards opened (at most 2)")
    return probs


def merge10(out_name, require_reasons=True):
    out = HERE / "graded" / out_name
    pk = load(out / TURN2_FILE)
    menu_ids = {c["id"] for c in pk["catalogue"]}
    parts = load(out / "caller-parts.json")
    merged = {"caller": "v13", "opened": {}, "marks": {}, "risks": {}, "reasons": {}}
    probs = []
    for part, tasks in sorted(parts.items()):
        ch = load(out / f"caller-choices-{part}.json")
        extra = set(ch.get("marks", {})) - set(tasks)
        if extra:
            probs.append(f"{part}: answered tasks outside its part {sorted(extra)}")
        probs += [f"{part} {p}" for p in check10(ch, menu_ids, tasks, require_reasons)]
        for k in ("opened", "marks", "risks", "reasons"):
            for t in tasks:
                merged[k][t] = ch.get(k, {}).get(t, [] if k in ("opened", "risks") else {})
    if probs:
        print("\n".join(probs))
        raise SystemExit(f"{len(probs)} problems: nothing merged")
    (out / CHOICES8_FILE).write_text(json.dumps(merged, indent=1, ensure_ascii=False), encoding="utf-8")
    print(out / CHOICES8_FILE, sum(len(v) for v in merged["opened"].values()), "opened over",
          len(merged["opened"]), "tasks")


def caller8(name, out_name):
    """Turn-1 packets: the real instructions and skill steps, and each task's text, nothing else."""
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    out = HERE / "graded" / out_name
    out.mkdir(parents=True, exist_ok=True)
    pk = [{"task": t["id"], "task_text": t["task_text"]} for t in tasks]
    (out / TURN1_FILE).write_text(json.dumps({"set": name, "turn": 1, "instructions": _turn_frame() + TURN1_DO,
                                              "packets": pk}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(out / TURN1_FILE, len(pk), "tasks")


RETRIEVE8_DENSE_TIMEOUT = 600.0   # the first task embeds the whole corpus (about 24 requests); the server's 20 s is for one call


def retrieve8(name, out_name, *options, provider=None):
    """Turn-2 packets: each task's queries through knowledge.retrieve, deterministically. Refuses (exit 1,
    no packets written) when a task has no queries, the server would reject them, or a task id is unknown;
    query counts outside the 4 to 10 the instructions ask for are run but reported.

    `--embeddings openai [--embeddings-cache DIR]` (or `provider=`, an eg_embeddings provider, for tests)
    adds the dense ranking; then any task whose dense ranking was not used is a refusal too."""
    opts = list(options)
    want, cache_dir, timeout = "none", None, RETRIEVE8_DENSE_TIMEOUT
    while opts:
        flag = opts.pop(0)
        if flag in ("--embeddings", "--embeddings-cache", "--embeddings-timeout") and opts:
            value = opts.pop(0)
            if flag == "--embeddings":
                want = value
            elif flag == "--embeddings-cache":
                cache_dir = value
            else:
                try:
                    timeout = float(value)
                except ValueError:
                    timeout = -1.0
                if not timeout > 0:
                    print(f"FAIL retrieve8: --embeddings-timeout must be a positive number of seconds, not {value!r}")
                    raise SystemExit(2)
        else:
            print(f"FAIL retrieve8: unknown option {flag!r} (--embeddings none|openai, --embeddings-cache DIR, "
                  "--embeddings-timeout SECONDS)")
            raise SystemExit(2)
    if want not in ("none", "openai"):
        print(f"FAIL retrieve8: --embeddings must be none or openai, not {want!r}")
        raise SystemExit(2)
    cache = None
    if want == "openai" or provider is not None:
        import eg_embeddings  # noqa: E402  (awbp/ is on sys.path above)
        try:
            cache = eg_embeddings.VectorCache(cache_dir)
        except ValueError as exc:
            print(f"FAIL retrieve8: {exc}")
            raise SystemExit(2)
        if provider is None:
            provider = eg_embeddings.OpenAIEmbeddings()
    kb = K.Knowledge(KB_REPO)
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    out = HERE / "graded" / out_name
    queries = load(out / QUERIES_FILE)["queries"]
    problems, notes, pk = [], [], []
    for t in tasks:
        qs = queries.get(t["id"])
        if qs is None:
            problems.append(f"{t['id']}: no queries")
            continue
        try:
            r = K.retrieve(kb, qs, scope="portable", embeddings=provider, vector_cache=cache, dense_timeout=timeout)
        except K.KnowledgeError as exc:
            problems.append(f"{t['id']}: {exc}")
            continue
        if provider is not None and not r["dense"]["used"]:
            problems.append(f"{t['id']}: the dense ranking was not used ({r['dense']['reason']})")
            continue
        if not (QUERIES_ASKED[0] <= len(qs) <= QUERIES_ASKED[1]):
            notes.append(f"{t['id']}: {len(qs)} queries (asked for {QUERIES_ASKED[0]} to {QUERIES_ASKED[1]})")
        pk.append({"task": t["id"], "task_text": t["task_text"], "queries": qs, "menu": r["cards"],
                   "eg_retrieve_result": {k: r[k] for k in ("queries", "top", "ranked", "eligible", "instructions",
                                                            "dense") if k in r}})
    extra = sorted(set(queries) - {t["id"] for t in tasks})
    if extra:
        problems.append(f"queries for tasks not in the set: {extra}")
    if problems:
        print("FAIL retrieve8 wrote nothing:\n  " + "\n  ".join(problems))
        raise SystemExit(1)
    (out / TURN2_FILE).write_text(json.dumps({"set": name, "turn": 2, "instructions": _turn_frame() + TURN2_DO,
                                              "packets": pk}, indent=1, ensure_ascii=False), encoding="utf-8")
    for n in notes:
        print("NOTE", n)
    print(out / TURN2_FILE, "menu sizes", sorted({len(p["menu"]) for p in pk}))


def retrieval_recall(name, out_name):
    """Per task: each must item is retrieved (a card in the turn-2 menu covers it) or not; a retrieved item
    is opened (a covering card is in caller-choices.json `opened`) or judged no. Covers-based, so it splits
    misses by stage; the graded recall stays the graders'."""
    kb = K.Knowledge(KB_REPO)
    cards = kb.cards()
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    out = HERE / "graded" / out_name
    menus = {p["task"]: [c["id"] for c in p["menu"]] for p in load(out / TURN2_FILE)["packets"]}
    choices = load(out / CHOICES8_FILE) if (out / CHOICES8_FILE).exists() else {}
    opened, marks = choices.get("opened", {}), choices.get("marks", {})
    rows, tot = [], {"must": 0, "retrieved": 0, "opened": 0, "judged_no": 0, "not_retrieved": 0}
    for t in tasks:
        menu = menus.get(t["id"], [])
        mine = set(opened.get(t["id"], [])) & set(menu)
        row = {"task": t["id"], "must": len(t["must_surface"]), "retrieved": 0, "opened": 0, "judged_no": [],
               "not_retrieved": [], "unmarked": [c for c in menu if c not in marks.get(t["id"], {})]}
        for m in t["must_surface"]:
            covering = [c for c in menu if m in (cards.get(c, {}).get("covers") or [])]
            if not covering:
                row["not_retrieved"].append(m)
                continue
            row["retrieved"] += 1
            if set(covering) & mine:
                row["opened"] += 1
            else:
                row["judged_no"].append({"item": m, "cards": covering,
                                         "marks": {c: marks.get(t["id"], {}).get(c) for c in covering}})
        rows.append(row)
        for k in ("must", "retrieved", "opened"):
            tot[k] += row[k]
        tot["judged_no"] += len(row["judged_no"])
        tot["not_retrieved"] += len(row["not_retrieved"])
    tot["retrieved_share"] = round(tot["retrieved"] / tot["must"], 3) if tot["must"] else None
    report = {"set": name, "basis": "covers", "has_choices": bool(choices), "totals": tot, "tasks": rows}
    (out / "retrieval-recall.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(tot))
    return report


def packets5(name, choices_path, opened_path, v4_dir, out_name, prev_name="layer_v4"):
    """Graded packets for v5 (the caller's picks only) beside the exact v4 lists graded before
    (read back from v4_dir's packets and key, not regenerated), with length-matched nulls.
    v4_dir "-": no comparison list (the held-out run grades one design against the nulls)."""
    kb = K.Knowledge(REPO)
    cards = kb.cards()
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(choices_path)["choices"]
    opened = load(opened_path)["opened"]
    compare = v4_dir != "-"
    old_key = load(HERE / "graded" / v4_dir / "key.json")["key"] if compare else {}
    old_rp = {p["task"]: p for p in load(HERE / "graded" / v4_dir / "recall-packets.json")["packets"]} if compare else {}
    # caller5/6 packets carry the menu at the top; caller7 packets carry eg_check_plan's result.
    menus = {p["task"]: {m["id"] for m in (p["menu"] if "menu" in p else p["eg_check_plan_result"]["menu"])}
             for p in load(HERE / "graded" / out_name / "caller-packets.json")["packets"]}
    lists_by_task = {}
    for t in tasks:
        if compare:
            lab = next(label for label, rk in old_key[t["id"]].items() if rk == "layer")
            v4 = [c["id"] for c in next(x for x in old_rp[t["id"]]["lists"] if x["label"] == lab)["cards"]]
        v5 = [cid for cid in dict.fromkeys(opened.get(t["id"], [])) if cid in menus[t["id"]]]
        chosen = choices.get(t["id"], [])
        pool = sorted(cid for cid, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                      and set(cd["concerns"]) & set(chosen))
        rand = random.Random(f"random5:{t['id']}").sample(pool, min(len(pool), len(v5)))
        core = sorted(cid for cid, cd in cards.items() if cd["status"] == "current" and cd["scope"] == "portable"
                      and any(cl["source"]["path"] == "Core/runtime.md" for cl in cd["claims"]))[:len(v5) or 8]
        lists_by_task[t["id"]] = {"layer": v5, **({prev_name: v4} if compare else {}), "random": rand, "core": core}
    _write_packets(name, tasks, cards, choices, lists_by_task, HERE / "graded" / out_name)


def _write_packets(name, tasks, cards, choices, lists_by_task, out):
    inv = {}
    for g in ("G1", "G2", "G3"):
        for it in load(HERE / f"inventory-{g}.json")["items"]:
            inv[it["id"]] = it["statement"]
    recall, precision, key = [], [], {}
    for t in tasks:
        lists = lists_by_task[t["id"]]
        order = list(lists)
        random.Random(f"order:{t['id']}").shuffle(order)
        labels = {f"L{i + 1}": rk for i, rk in enumerate(order)}
        key[t["id"]] = labels
        shown = [{"label": lab, "cards": [{"id": cid, "text": card_text(cards[cid])} for cid in lists[rk]]}
                 for lab, rk in labels.items()]
        must = [{"mid": m, "statement": inv[m]} for m in t["must_surface"] if m in inv]
        control = []
        if must:
            control.append({"id": "control-restates", "text": must[0]["statement"]})
        # Amendment 3 (retrieval-095): the unrelated control is the fixed off-topic text. A real card
        # outside the chosen concerns could still state a must item (tune-10 in tune-v7 and tune-v8),
        # which failed a correct grader and discarded the task.
        control.append({"id": "control-unrelated-offtopic", "text": OFF_TOPIC["text"]})
        recall.append({"task": t["id"], "must": must, "lists": shown + [{"label": "LC", "cards": control}]})
        prec_lists = [dict(x) for x in shown]
        if prec_lists:
            prec_lists[0] = {"label": prec_lists[0]["label"], "cards": prec_lists[0]["cards"] + [OFF_TOPIC]}
        precision.append({"task": t["id"], "task_text": t["task_text"], "lists": prec_lists})
    out.mkdir(parents=True, exist_ok=True)
    (out / "recall-packets.json").write_text(json.dumps({"set": name, "packets": recall}, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "precision-packets.json").write_text(json.dumps({"set": name, "packets": precision}, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "key.json").write_text(json.dumps({"set": name, "cards": len(cards), "key": key}, indent=1), encoding="utf-8")
    print(out)


def score(name):
    out = HERE / "graded" / name
    key = load(out / "key.json")["key"]
    rp = {p["task"]: p for p in load(out / "recall-packets.json")["packets"]}
    rv = load(out / "recall-verdicts.json")["verdicts"]
    pv = load(out / "precision-verdicts.json")["verdicts"]
    names = sorted({rk for labels in key.values() for rk in labels.values()})
    res = {rk: {"found": 0, "must": 0, "judged": 0, "irrelevant": 0, "cards": 0} for rk in names}
    discarded = []
    for task, labels in key.items():
        v = rv.get(task, {})
        must_ids = [m["mid"] for m in rp[task]["must"]]
        ctl = v.get("LC", [])
        if must_ids and (must_ids[0] not in ctl or len(ctl) > 1):
            discarded.append(f"{task}: recall control failed ({ctl}); recall and precision verdicts discarded")
            continue
        for lab, rk in labels.items():
            stated = set(v.get(lab, [])) & set(must_ids)
            res[rk]["found"] += len(stated)
            res[rk]["must"] += len(must_ids)
            res[rk]["cards"] += len(next(x["cards"] for x in rp[task]["lists"] if x["label"] == lab))
        p = pv.get(task, {})
        control = next((p[lab].get("control-offtopic") for lab in p if isinstance(p[lab], dict)
                        and "control-offtopic" in p[lab]), None)
        if control != "irrelevant":
            discarded.append(f"{task}: precision control failed ({control}); precision verdicts discarded, recall kept (separate grader)")
            continue
        for lab, rk in labels.items():
            for cid, verdict in p.get(lab, {}).items():
                if cid == "control-offtopic":
                    continue
                res[rk]["judged"] += 1
                res[rk]["irrelevant"] += verdict == "irrelevant"
    for rk, r in res.items():
        r["recall"] = round(r["found"] / r["must"], 3) if r["must"] else None
        r["irrelevant_share"] = round(r["irrelevant"] / r["judged"], 3) if r["judged"] else None
    report = {"set": name, "results": res, "discarded": discarded}
    (out / "score.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    # packets <set> <choices> [<opened> <out dir>] | caller <set> <choices> <out dir> | score <out dir>
    # caller5 <set> <choices> <out dir> | packets5 <set> <choices> <opened> <v4 dir> <out dir>
    # caller8 <set> <out dir> | retrieve8 <set> <out dir> [--embeddings openai [--embeddings-cache DIR]]
    # retrieval-recall <set> <out dir>  (v11, two turns)
    {"packets": lambda: packets(*sys.argv[2:6]), "caller": lambda: caller(*sys.argv[2:5]),
     "caller5": lambda: caller5(*sys.argv[2:5]), "packets5": lambda: packets5(*sys.argv[2:8]),
     "caller6": lambda: caller5(*sys.argv[2:5], whole=True),
     "caller7": lambda: caller7(*sys.argv[2:5]),
     "caller9": lambda: caller9(*sys.argv[2:4]),
     "caller10": lambda: caller10(*sys.argv[2:5]), "merge10": lambda: merge10(sys.argv[2]),
     "caller11": lambda: caller11(*sys.argv[2:5]), "merge11": lambda: merge11(sys.argv[2]),
     "caller12": lambda: caller12(*sys.argv[2:5]), "merge12": lambda: merge12(sys.argv[2]),
     "caller13": lambda: caller13(*sys.argv[2:5]),
     "caller14": lambda: caller14(*sys.argv[2:5]),
     "caller8": lambda: caller8(*sys.argv[2:4]), "retrieve8": lambda: retrieve8(*sys.argv[2:]),
     "retrieval-recall": lambda: retrieval_recall(*sys.argv[2:4]),
     "score": lambda: score(sys.argv[2])}[sys.argv[1]]()
