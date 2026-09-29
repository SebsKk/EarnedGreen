"""Parse every run of a set (see PREREGISTRATION.md): isolation evidence, the sanitised plan, cost.

  python collect.py <set>

Writes <set>/runs-summary.json and <set>/redo.tsv (schedule rows whose run has no <plan> block).
Prints counts and isolation results only, never plan or task text.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge as K  # noqa: E402

CARD_IDS = sorted(K.Knowledge(REPO).cards(), key=len, reverse=True)
CARD_RE = re.compile(r"`?\b(?:" + "|".join(re.escape(c) for c in CARD_IDS) + r")\b`?")
EG_RE = re.compile(r"Earned[\s-]*Green|\beg_[a-z_]+\b|\bEG\b", re.IGNORECASE)
PLAN_RE = re.compile(r"<plan>(.*?)</plan>", re.DOTALL | re.IGNORECASE)


def sanitise(plan: str) -> tuple[str, int]:
    plan, n1 = CARD_RE.subn("", plan)
    plan, n2 = EG_RE.subn("", plan)
    return re.sub(r"[ \t]+\n", "\n", plan), n1 + n2


def parse(path: Path) -> dict:
    tools_available, servers, calls, final, result = [], [], [], None, {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "system" and e.get("subtype") == "init":
            tools_available = e.get("tools", [])
            servers = [(s.get("name"), s.get("status")) for s in e.get("mcp_servers", [])]
        elif e.get("type") == "assistant":
            for c in e["message"].get("content", []):
                if c.get("type") == "tool_use":
                    calls.append((c["name"], c.get("input", {})))
        elif e.get("type") == "result":
            result, final = e, e.get("result")
    m = PLAN_RE.search(final or "")
    plan, removed = sanitise(m.group(1).strip()) if m else (None, 0)
    opened = [i for n, a in calls if n.endswith("eg_get_cards") for i in a.get("ids", [])]
    opened += [a.get("id") for n, a in calls if n.endswith("eg_get_card")]
    usage = result.get("usage") or {}
    return {"plan": plan, "sanitised_removals": removed, "tools_available": tools_available, "mcp_servers": servers,
            "calls": [n for n, _ in calls], "eg_calls": sum(1 for n, _ in calls if "earned-green" in n),
            "skill_calls": sum(1 for n, _ in calls if n == "Skill"), "cards_opened": len(set(opened)),
            "is_error": result.get("is_error"), "turns": result.get("num_turns"),
            "cost_usd": result.get("total_cost_usd"), "duration_ms": result.get("duration_ms"),
            "input_tokens": sum(usage.get(k, 0) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                                                  "cache_read_input_tokens")),
            "output_tokens": usage.get("output_tokens"), "plan_chars": len(plan) if plan else 0}


def main(name: str) -> None:
    out = HERE / name
    rows = [l.split("\t") for l in (out / "schedule.tsv").read_text(encoding="utf-8").splitlines() if l.strip()]
    summary, redo, problems = {}, [], []
    for rid, arm, task, idx in rows:
        log = out / "runs" / f"{rid}.jsonl"
        if not log.exists():
            redo.append("\t".join([rid, arm, task, idx]))
            continue
        r = parse(log) | {"arm": arm, "task": task, "index": int(idx)}
        summary[rid] = r
        if r["plan"] is None:
            redo.append("\t".join([rid, arm, task, idx]))
        if arm == "control" and (r["calls"] or r["tools_available"] or any(s[0] for s in r["mcp_servers"])):
            problems.append(f"{rid}: control not isolated (tools {r['tools_available']}, calls {r['calls']}, servers {r['mcp_servers']})")
        if arm == "treatment" and ("earned-green", "connected") not in r["mcp_servers"]:
            problems.append(f"{rid}: earned-green not connected ({r['mcp_servers']})")
        if arm == "treatment" and [s for s in r["mcp_servers"] if s[0] != "earned-green"]:
            problems.append(f"{rid}: extra MCP servers {r['mcp_servers']}")
    (out / "runs-summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "redo.tsv").write_text("\n".join(redo) + ("\n" if redo else ""), encoding="utf-8", newline="\n")
    by_arm = Counter(r["arm"] for r in summary.values() if r["plan"])
    total = Counter(r[1] for r in rows)
    print(f"{name}: completed with a plan {dict(by_arm)} of {dict(total)}; redo {len(redo)}")
    for arm in ("control", "treatment"):
        rs = [r for r in summary.values() if r["arm"] == arm and r["plan"]]
        if rs:
            mean = lambda k: round(sum((r[k] or 0) for r in rs) / len(rs), 3)  # noqa: E731
            print(f"  {arm}: cost ${mean('cost_usd')}/run, turns {mean('turns')}, in-tokens {mean('input_tokens'):.0f}, "
                  f"out-tokens {mean('output_tokens'):.0f}, eg calls {mean('eg_calls')}, cards opened {mean('cards_opened')}, "
                  f"plan chars {mean('plan_chars'):.0f}, sanitised removals {sum(r['sanitised_removals'] for r in rs)}, "
                  f"runs without an EG call {sum(1 for r in rs if not r['eg_calls'])}")
    print("isolation problems:", problems or "none")


if __name__ == "__main__":
    main(sys.argv[1])
