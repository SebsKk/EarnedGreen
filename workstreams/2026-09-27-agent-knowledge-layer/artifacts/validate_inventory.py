"""Phase-0 gate: every inventory item must be traceable to a verbatim quote in its source.

Run from the repo root: python workstreams/2026-09-27-agent-knowledge-layer/artifacts/validate_inventory.py
Exit 0 only when every item passes. Written independently of the agents that produced the inventory.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path.cwd()
ART = Path(__file__).resolve().parent
ENUMS = {
    "G1": {"type": {"rule", "policy", "procedure", "definition"}},
    "G2": {"type": {"finding", "dead-end", "mechanism", "lesson"},
           "evidence": {"measured-positive", "measured-null", "retracted", "mechanism-promoted", "operational-lesson"}},
    "G3": {"type": {"procedure", "definition", "finding", "dead-end", "external-evidence", "guidance", "profile"},
           "evidence": {"stable-guide", "measured-positive", "measured-null", "external-corroboration", "untested"}},
    "G4": {"kind": {"awbp-cli", "awbp-module", "mcp-tool", "ps1-tool"}, "mcp_recommendation": {"expose", "exclude"}},
}
REQUIRED = {
    "G1": ["id", "type", "statement", "applies_when", "phases", "concerns", "evidence", "source"],
    "G2": ["id", "type", "statement", "scope", "evidence", "evidence_detail", "release", "applies_when", "phases", "concerns", "source"],
    "G3": ["id", "type", "statement", "applies_when", "phases", "concerns", "evidence", "restates", "source"],
    "G4": ["id", "kind", "name", "invocation", "purpose", "when_to_use", "reads", "writes", "runs_subprocesses",
           "network_or_provider_calls", "exposed_in_mcp_today", "mcp_recommendation", "reason", "tests", "source"],
}
PHASES = {"orient", "plan", "implement", "verify", "report", "handoff", "configure", "research"}
_cache = {}


def strings_in(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from strings_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings_in(v)


def haystacks(path):
    if path not in _cache:
        text = (ROOT / path).read_bytes().decode("utf-8-sig")
        hs = [text]
        if path.endswith(".json"):
            hs += list(strings_in(json.loads(text)))
        _cache[path] = hs
    return _cache[path]


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


results, ids, fails, warns = [], {}, 0, 0
files = sorted(ART.glob("inventory-G*.json"))
if not files:
    sys.exit("no inventory files found")
for f in files:
    data = json.loads(f.read_text(encoding="utf-8-sig"))
    group = data.get("group") or f.stem.split("-")[-1]
    items = data.get("items") or data.get("capabilities") or []
    for it in items:
        problems, notes = [], []
        for k in REQUIRED[group]:
            if k not in it or it[k] in (None, ""):
                problems.append(f"missing {k}")
        for k, allowed in ENUMS[group].items():
            if k in it and it[k] not in allowed:
                problems.append(f"{k}={it[k]!r} not in {sorted(allowed)}")
        if group != "G4":
            bad = [p for p in it.get("phases", []) if p not in PHASES]
            if bad:
                problems.append(f"unknown phases {bad}")
            if not (1 <= len(it.get("concerns", [])) <= 4):
                problems.append("concerns must have 1-4 tags")
        src = it.get("source") or {}
        q, path = src.get("quote", ""), src.get("path", "")
        if not path or not (ROOT / path).is_file():
            problems.append(f"source path not a file: {path!r}")
        elif not (20 <= len(q) <= 300):
            problems.append(f"quote length {len(q)} outside 20-300")
        elif "\n" in q:
            problems.append("quote spans a line break")
        else:
            hs = haystacks(path)
            if not any(q in h for h in hs):
                if any(norm(q) in norm(h) for h in hs):
                    notes.append("quote matches only after whitespace normalisation")
                else:
                    problems.append("quote NOT found in source")
        iid = it.get("id", "")
        if iid in ids:
            problems.append(f"duplicate id (also in {ids[iid]})")
        ids[iid] = group
        fails += bool(problems)
        warns += bool(notes and not problems)
        results.append({"group": group, "id": iid, "ok": not problems, "problems": problems, "notes": notes})

known = set(ids)
dangling = []
for f in files:
    data = json.loads(f.read_text(encoding="utf-8-sig"))
    for it in data.get("items") or []:
        for ref in list(it.get("related", [])) + ([it["superseded_by"]] if it.get("superseded_by") else []):
            if ref not in known:
                dangling.append(f"{it['id']} -> {ref}")

summary = {"items": len(results), "passed": len(results) - fails, "failed": fails, "whitespace_only_matches": warns,
           "by_group": {g: sum(1 for r in results if r["group"] == g) for g in sorted({r["group"] for r in results})},
           "dangling_refs": dangling}
(ART / "inventory-validation.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
for r in results:
    if not r["ok"]:
        print("FAIL", r["group"], r["id"], "|", "; ".join(r["problems"]))
sys.exit(1 if fails else 0)
