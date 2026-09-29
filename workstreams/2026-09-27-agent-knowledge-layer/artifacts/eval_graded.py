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
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402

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
    assert any("menu" in s for s in steps), "the skill no longer mentions the menu"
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
        unrelated = sorted(cid for cid, cd in cards.items() if cd["status"] == "current"
                           and not set(cd["concerns"]) & set(choices.get(t["id"], [])))
        control = []
        if must:
            control.append({"id": "control-restates", "text": must[0]["statement"]})
        if unrelated:
            u = random.Random(f"unrelated:{t['id']}").choice(unrelated)
            control.append({"id": "control-unrelated-" + u, "text": card_text(cards[u])})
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
          "omitted", sorted({len(p["eg_check_plan_result"].get("menu_omitted") or []) for p in pk}))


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
    menus = {p["task"]: {m["id"] for m in p["menu"]}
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
        unrelated = sorted(cid for cid, cd in cards.items() if cd["status"] == "current"
                           and not set(cd["concerns"]) & set(choices.get(t["id"], [])))
        control = []
        if must:
            control.append({"id": "control-restates", "text": must[0]["statement"]})
        if unrelated:
            u = random.Random(f"unrelated:{t['id']}").choice(unrelated)
            control.append({"id": "control-unrelated-" + u, "text": card_text(cards[u])})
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
    {"packets": lambda: packets(*sys.argv[2:6]), "caller": lambda: caller(*sys.argv[2:5]),
     "caller5": lambda: caller5(*sys.argv[2:5]), "packets5": lambda: packets5(*sys.argv[2:8]),
     "caller6": lambda: caller5(*sys.argv[2:5], whole=True),
     "caller7": lambda: caller7(*sys.argv[2:5]),
     "score": lambda: score(sys.argv[2])}[sys.argv[1]]()
