"""Response sizes through the real MCP path, and the menu's reachability ceiling. Dev set only.

  python measure_menu.py dev choices-dev-v2.json

sizes        eg_find_guidance / eg_check_plan content characters per task, and any truncation
reachable    for each evaluable must item (one some card `covers`): is a covering card
             returned (cards / dead ends), listed on the menu, or unreachable, and why
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
sys.path.insert(0, str(REPO / "awbp" / "tests"))
import knowledge as K  # noqa: E402
import mcp_server  # noqa: E402
import test_mcp_v2 as T  # noqa: E402


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main(name, choices_path):
    kb = K.Knowledge(REPO)
    cards = kb.cards()
    tasks = load(HERE / "sealed" / f"eval-{name}.json")["tasks"]
    choices = load(HERE / choices_path)["choices"]
    session = mcp_server.Session()
    session.handle(T.msg("initialize", {"protocolVersion": "2025-11-25"}, 1))
    sizes, truncated, menus = {"eg_find_guidance": [], "eg_check_plan": []}, [], []
    for i, t in enumerate(tasks):
        for tool, args in (("eg_find_guidance", {"task": t["task_text"], "concerns": choices[t["id"]]}),
                           ("eg_check_plan", {"plan": t["task_text"], "concerns": choices[t["id"]]})):
            r = session.handle(T.msg("tools/call", {"name": tool, "arguments": args}, 10 + i))["result"]
            sc = r["structuredContent"]
            sizes[tool].append(T.content_chars(r))
            if sc["truncated"]:
                truncated.append((t["id"], tool))
            if tool == "eg_find_guidance":
                menus.append((t["id"], len(sc["menu"]), sc["menu_omitted"]))
    covering = {}
    for cid, cd in cards.items():
        for m in cd.get("covers", []):
            covering.setdefault(m, set()).add(cid)
    tally, unreachable = Counter(), []
    for t in tasks:
        chosen = set(choices[t["id"]])
        r = K.find_guidance(kb, t["task_text"], list(chosen))
        returned = {c["id"] for c in r["cards"]} | {d["id"] for d in r["dead_ends"]}
        menu = {m["id"] for m in r["menu"]}
        for m in t["must_surface"]:
            cov = covering.get(m, set())
            if not cov:
                continue
            if cov & returned:
                tally["returned"] += 1
            elif cov & menu:
                tally["menu"] += 1
            else:
                why = ("internal scope" if all(cards[c]["scope"] != "portable" for c in cov)
                       else "concern not chosen" if not any(set(cards[c]["concerns"]) & chosen for c in cov)
                       else "cut by menu budget")
                tally[why] += 1
                unreachable.append({"task": t["id"], "must": m, "why": why})
    report = {"sizes": {k: {"min": min(v), "max": max(v), "mean": sum(v) // len(v)} for k, v in sizes.items()},
              "cap": mcp_server.RESPONSE_CAP, "menu_budget": K.MENU_BUDGET, "truncated": truncated,
              "menus": menus, "reachability": dict(tally), "unreachable": unreachable}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
