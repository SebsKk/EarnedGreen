#!/usr/bin/env python3
"""Keep review: is each thing Earned Green ships still needed? (Knowledge/AUTHORING.md, "Keep review").

`knowledge review` lists every card, skill, Core page, MCP tool, harness command, hook and command Earned Green
puts in front of agents, with the evidence the repository already holds about it, and writes a drafter brief and
a checker brief into its own folder. It judges nothing and changes nothing: verdicts (keep, change, retire,
check) come from a drafting session and an independent checking session, and the lead applies them through the
normal routes (a card round for cards, a Stable candidate for Core).

A later review takes --since <the previous review folder>: an item whose content is unchanged and that the
previous review gave a verdict is carried, so only new, changed or unjudged items are worked. --full, or a
different --model from the previous review's, works every item again (a new model is the main reason a piece
stops being needed).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

import knowledge as K

INVENTORY = "inventory.json"
VERDICTS = "verdicts.json"
CHECK = "check.json"
VERDICT_KINDS = ("keep", "change", "retire", "check")
# Evidence the repository already holds. Read in this order; the first ones carry measurements.
EVIDENCE_DOCS = ("BENCHMARKS.md", "CAPABILITIES.md")
EVIDENCE_GLOBS = ("Runtime/stable/release-notes/*.md",)
EVIDENCE_HITS = 4                       # lines per document per item: enough to start reading, not a dump
# Controls that stay whatever the model: safety, security, cost and verification (keep review rule).
# A card is protected by its concern; verification is protected where it is enforced (the check, probe and
# evidence commands, the gate), not in every card that talks about it.
PROTECTED_CONCERNS = {"security-boundary", "privacy", "irreversible-action", "cost-control"}
PROTECTED_NAMES = {"security-boundaries", "loop-control", "verification-evidence", "instruction-precedence",
                   "check", "probe", "evidence", "admit",
                   # spend, release and verification controls among the tools, scripts and MCP tools
                   "release-gate", "rollback-release", "promote-candidate", "preflight", "doctor", "handoff-check",
                   "loop-checkpoint", "objective-check", "eg_check_calibration", "eg_predicate_selftest",
                   "eg_coverage_manifest", "eg_verify_suite", "eg_doctor", "eg_handoff_check", "eg_objective_check"}
RETIRE_STRENGTHS = {"measured-null", "retracted-claim"}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _read(repo: Path, rel: str) -> str:
    try:
        return (repo / rel).read_text(encoding="utf-8")
    except OSError:
        return ""


def _evidence_docs(repo: Path) -> list[tuple[str, list[str]]]:
    rels = list(EVIDENCE_DOCS)
    for g in EVIDENCE_GLOBS:
        rels += sorted(p.relative_to(repo).as_posix() for p in repo.glob(g))
    return [(rel, _read(repo, rel).splitlines()) for rel in rels if (repo / rel).exists()]


def _token_rx(tokens) -> re.Pattern:
    return re.compile("|".join(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])" for t in tokens))


def _mentions(tokens, docs: list[tuple[str, list[str]]]) -> list[str]:
    rx = _token_rx(tokens)
    out = []
    for rel, lines in docs:
        hits = [f"{rel}:{i}" for i, ln in enumerate(lines, 1) if rx.search(ln)]
        out += hits[:EVIDENCE_HITS]
    return out


def _naming_cards(tokens, cards: dict) -> list[dict]:
    """Current cards whose reading text names the token, with their strength: a measured-null dead end that
    names an item is the strongest retire signal the repository can give without a run."""
    rx = _token_rx(tokens)
    out = []
    for cid, cd in sorted(cards.items()):
        if cd.get("status") != "current":
            continue
        text = json.dumps({k: v for k, v in cd.items() if k not in K.NOT_READING}, ensure_ascii=False)
        if rx.search(text):
            out.append({"card": cid, "type": cd.get("type"), "strength": (cd.get("evidence") or {}).get("strength")})
    return out


def _signals(item: dict) -> list[str]:
    s = []
    if item.get("strength") in RETIRE_STRENGTHS and item["kind"] == "card" and item.get("type") != "dead-end":
        s.append(f"own evidence is {item['strength']}")
    nulls = [c["card"] for c in item.get("named_by", []) if c["strength"] in RETIRE_STRENGTHS]
    if nulls:
        s.append("named by measured-null or retracted cards: " + ", ".join(nulls[:4]))
    if item.get("retire_when"):
        s.append(f"retire_when: {item['retire_when'][:120]}")
    if item["kind"] != "card" and not item.get("evidence") and not item.get("named_by"):
        s.append("no evidence in the repository either way")
    return s


def inventory(kb: K.Knowledge) -> list[dict]:
    """Every reviewable item, with its content hash, what protects it and the evidence pointers (no judgement)."""
    repo = Path(kb.repo)
    docs = _evidence_docs(repo)
    cards = kb.cards()
    items: list[dict] = []

    def add(kind, iid, path, text, protected=False, tokens=None, **extra):
        item = {"id": f"{kind}:{iid}", "kind": kind, "name": iid, "path": path, "hash": _hash(text),
                "protected": bool(protected), **extra}
        if kind != "card":
            item["evidence"] = _mentions(tokens or [iid], docs)
            item["named_by"] = _naming_cards(tokens or [iid], cards)
        item["signals"] = _signals(item)
        items.append(item)

    for cid, cd in sorted(cards.items()):
        if cd.get("status") not in ("current", "candidate"):
            continue
        reading = json.dumps({k: v for k, v in cd.items() if k not in K.NOT_READING}, ensure_ascii=False, sort_keys=True)
        add("card", cid, f"Knowledge/data/cards/{cid}.json", reading,
            protected=bool(PROTECTED_CONCERNS & set(cd.get("concerns", []))),
            type=cd.get("type"), status=cd.get("status"), placement=cd.get("placement", "catalogue"),
            strength=(cd.get("evidence") or {}).get("strength"),
            **{k: cd[k] for k in K.REVIEW_FIELDS if k in cd})
    for p in sorted(list(repo.glob("Knowledge/skill/SKILL.md")) + list(repo.glob("Claude/skills/*/SKILL.md"))
                    + list(repo.glob("Codex/skills/*/SKILL.md"))):
        rel = p.relative_to(repo).as_posix()
        text = _read(repo, rel)
        name = p.parent.name if p.parent.name != "skill" else "earned-green"
        add("skill", name, rel, text, lines=len(text.splitlines()),
            tokens=["SKILL.md", "install-skill"] if name == "earned-green" else None)
    always = {}
    try:
        for m in json.loads(_read(repo, "Router/catalog/modules.json") or "{}").get("modules", []):
            always[m.get("path")] = bool(m.get("always"))
    except json.JSONDecodeError:
        pass
    for p in sorted([repo / "Core/runtime.md"] + list(repo.glob("Core/policies/*.md"))
                    + list(repo.glob("Core/knowledge-modules/*.md"))):
        if not p.exists():
            continue
        rel = p.relative_to(repo).as_posix()
        text = _read(repo, rel)
        add("core", p.stem, rel, text, protected=p.stem in PROTECTED_NAMES, always=always.get(rel, rel == "Core/runtime.md"),
            lines=len(text.splitlines()))
    hosted = set(re.findall(r'"(eg_\w+)"', (re.search(r"HOSTED_TOOLS\s*=\s*\(([^)]*)\)",
                                                      _read(repo, "awbp/eg_service.py")) or [None, ""])[1]))
    for rel, name, spec in _mcp_tools(repo):
        add("mcp", name, rel, spec, protected=name in PROTECTED_NAMES, hosted=name in hosted)
    for p in sorted(repo.glob("tools/*.ps1")):
        if p.name.startswith("_"):                     # helpers the scripts share, not practices of their own
            continue
        rel = p.relative_to(repo).as_posix()
        add("script", p.stem, rel, _read(repo, rel), protected=p.stem in PROTECTED_NAMES,
            tokens=[f"{p.stem}.ps1", f"tools/{p.stem}"])
    for sub in K.AWBP_SUBCOMMANDS.split("|"):
        # a subcommand is a common word (task, check, status): look for it as a command, not as a word
        add("command", sub, "awbp/awbp.py", sub, protected=sub in PROTECTED_NAMES,
            tokens=[f"awbp {sub}", f"awbp.py {sub}", f"{{CLI}} {sub}", f"CLI {sub}"])
    for p in sorted(repo.glob("Claude/hooks/*.ps1")):
        rel = p.relative_to(repo).as_posix()
        add("hook", p.stem, rel, _read(repo, rel), protected=True)
    for p in sorted(repo.glob("Claude/commands/*.md")):
        if p.name == "README.md":
            continue
        rel = p.relative_to(repo).as_posix()
        add("slash", p.stem, rel, _read(repo, rel))
    return items


def _mcp_tools(repo: Path) -> list[tuple[str, str, str]]:
    """(file, tool name, the spec text up to the next tool) for every tool spec in the checkout's own server
    files, read as text so a review of another checkout never lists this one's tools."""
    out = []
    for rel in ("awbp/mcp_server.py", "awbp/mcp_capabilities.py"):
        text = _read(repo, rel)
        starts = [(m.start(), m.group(1)) for m in re.finditer(r'\{"name": "(eg_\w+)"', text)]
        for i, (at, name) in enumerate(starts):
            end = starts[i + 1][0] if i + 1 < len(starts) else min(len(text), at + 4000)
            out.append((rel, name, text[at:end]))
    return out


def _previous(since: str | None) -> tuple[dict, dict]:
    """The previous review's inventory and the verdicts it ended with (check.json over verdicts.json)."""
    if not since or since == "none":
        return {}, {}
    folder = Path(since)
    try:
        inv = json.loads((folder / INVENTORY).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise K.KnowledgeError(f"review: --since {folder.as_posix()} has no readable {INVENTORY}: {exc}")
    verdicts = {}
    for name in (VERDICTS, CHECK):                     # the checker's verdict wins over the drafter's
        try:
            for v in json.loads((folder / name).read_text(encoding="utf-8")):
                if isinstance(v, dict) and v.get("id") and v.get("verdict") in VERDICT_KINDS:
                    verdicts[v["id"]] = v
        except (OSError, json.JSONDecodeError):
            continue
    return inv, verdicts


def review_plan(kb: K.Knowledge, since: str | None = None, model: str = "", full: bool = False,
                today: str | None = None) -> dict:
    items = inventory(kb)
    prev_inv, prev_verdicts = _previous(since)
    prev_hash = {i["id"]: i["hash"] for i in prev_inv.get("items", [])}
    model_changed = bool(prev_inv) and bool(model) and model != prev_inv.get("model", "")
    work, carried = [], []
    for it in items:
        v = prev_verdicts.get(it["id"])
        same = prev_hash.get(it["id"]) == it["hash"]
        if not full and not model_changed and same and v is not None and v["verdict"] != "check":
            it["carried"] = {"verdict": v["verdict"], "from": prev_inv.get("date")}
            carried.append(it["id"])
        else:
            it["why_work"] = ("full review" if full else "new model" if model_changed else
                              "new" if it["id"] not in prev_hash else "changed" if not same else
                              "previous verdict was check" if v is not None else "never judged")
            work.append(it["id"])
    order = {it["id"]: (0 if it["signals"] else 1, it["protected"], it["kind"], it["id"]) for it in items}
    work.sort(key=lambda i: order[i])
    return {"schema_version": 1, "date": today or time.strftime("%Y-%m-%d"), "model": model,
            "since": since or "none", "model_changed": model_changed, "full": full,
            "counts": {k: sum(1 for i in items if i["kind"] == k) for k in dict.fromkeys(i["kind"] for i in items)},
            "work": work, "carried": carried, "items": items}


DRAFTER = """# Keep review {date}: drafter brief

You decide, for each item in the work list, whether Earned Green still needs it{model_line}. Read only: write
only `{verdicts}` in this folder. No paid calls, no other agents.

Work list: {n_work} items in `{inventory}` (`work`, in order: items with a signal first). Carried from the last
review, unchanged: {n_carried}.

For each item give one verdict:
- keep: it guards a failure the current model or tools still make, or states an org fact a model cannot infer.
- change: needed, but too long, too prescriptive, in the wrong place (a hook or the gate would enforce it), or
  wrong for the current model.
- retire: still true but no longer needed, or measured as no help on its own scope. A card becomes `retired`;
  code and Stable items are removed through a candidate.
- check: nothing in the repository decides it. Name the smallest check that would.

Evidence, cheapest first; stop at the first that decides:
1. What the repository already measured: the item's `evidence` lines (BENCHMARKS.md, CAPABILITIES.md, release
   notes) and `named_by` cards. A measured null decides only on the item's own scope. Never re-run a measurement.
2. Common sense and outside sources: does the current model do this right by default? Anthropic's guidance says
   to revisit instructions and skills at each model change and drop what the model now does unaided.
3. A small check, only for check items: one real task with the item and once without, in a subscription
   session, the decision rule written first, at most 3 runs in the whole review. A tie retires prose and keeps
   enforcement.

Fixed rules: an item marked `protected` (safety, security, cost, spend or verification) is kept unless
something else enforces the same thing; say what. Before retire, search the repository for what calls or
depends on the item and name what would break. Items used by another repository or the hosted service are
retired only with a regression test of that path.

Write `{verdicts}` as a JSON list of {{"id", "verdict", "reason", "evidence": ["path:line", ...],
"dependents": ["path:line", ...], "action"}}, one entry per work item.
"""

CHECKER = """# Keep review {date}: checker brief

You did not write the verdicts. Read only: write only `{check}` in this folder. No paid calls, no other agents.

Read `{verdicts}`. For every verdict that is not keep, and every keep on an item with a signal in
`{inventory}`: open each cited file and line, confirm the evidence says what the reason claims, search the
repository for dependents the drafter missed, and confirm no protected item is retired without a replacement.

Write `{check}` as a JSON list of {{"id", "verdict" (yours: keep, change, retire or check), "agrees" (true or
false), "reason", "evidence"}}, one entry per verdict you checked. The lead applies only verdicts you agree
with; a disagreement goes to the owner.
"""


def write_review(kb: K.Knowledge, plan: dict, out: Path) -> dict[str, Path]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    port = lambda text: K.portable_text(text, kb.repo)
    fmt = {"date": plan["date"], "inventory": INVENTORY, "verdicts": VERDICTS, "check": CHECK,
           "n_work": len(plan["work"]), "n_carried": len(plan["carried"]),
           "model_line": f" with {plan['model']}" if plan["model"] else ""}
    written = {"inventory": out / INVENTORY, "summary": out / "REVIEW.md",
               "drafter": out / "DRAFTER-BRIEF.md", "checker": out / "CHECKER-BRIEF.md"}
    written["inventory"].write_text(port(json.dumps(plan, indent=1, ensure_ascii=False)) + "\n", encoding="utf-8",
                                    newline="\n")
    written["drafter"].write_text(DRAFTER.format(**fmt), encoding="utf-8", newline="\n")
    written["checker"].write_text(CHECKER.format(**fmt), encoding="utf-8", newline="\n")
    by_id = {i["id"]: i for i in plan["items"]}
    rows = ["| item | why | protected | signals |", "|---|---|---|---|"]
    for iid in plan["work"]:
        it = by_id[iid]
        rows.append(f"| {iid} | {it.get('why_work', '')} | {'yes' if it['protected'] else ''} | "
                    f"{'; '.join(it['signals']).replace('|', '/')} |")
    counts = ", ".join(f"{n} {k}" for k, n in plan["counts"].items())
    summary = (f"# Keep review {plan['date']}\n\nModel: {plan['model'] or 'not given'}. Since: {plan['since']}."
               f"{' New model: every item is worked.' if plan['model_changed'] else ''}\n\nInventory: {counts}. "
               f"Work: {len(plan['work'])}. Carried unchanged: {len(plan['carried'])}.\n\n"
               "Next: a drafting session follows DRAFTER-BRIEF.md and writes verdicts.json; a fresh session follows "
               "CHECKER-BRIEF.md and writes check.json; the lead applies the agreed verdicts (cards through a card "
               "round, Core and code through a Stable candidate) and the next review takes --since this folder.\n\n"
               + "\n".join(rows) + "\n")
    written["summary"].write_text(port(summary), encoding="utf-8", newline="\n")
    return written
