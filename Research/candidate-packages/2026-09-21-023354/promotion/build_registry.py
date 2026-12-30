"""Merge the unapplied source-registry patches (2026-07-30, 2026-09-20, 2026-09-21) into one payload.

Run from the repo root: python Research/candidate-packages/2026-09-21-023354/promotion/build_registry.py
Writes promotion/payload/Research/sources/registry.json and promotion/registry-merge-report.json.
Never touches the live registry; tools/promote-candidate.ps1 does that.
"""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
CP = ROOT / "Research" / "candidate-packages"
PATCHES = [
    ("2026-07-30", CP / "2026-07-30-weekly-research" / "source-registry.patch.json"),
    ("2026-09-20", CP / "2026-09-20-154105" / "source-registry.patch.json"),
    ("2026-09-21", CP / "2026-09-21-023354" / "source-registry.patch.json"),
]
FIELDS = ["id", "title", "url", "type", "tier", "status", "topics", "last_checked", "next_check", "notes"]
# URLs the 2026-09-21 eval plan requires to resolve at promotion time; failures are excluded, not guessed.
UNRESOLVED_URLS = set(json.loads(sys.argv[1])) if len(sys.argv) > 1 else set()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def norm(u):
    s = urlsplit(u)
    path = s.path.rstrip("/") if s.path.endswith("/") and s.path != "/" else s.path
    return urlunsplit((s.scheme, s.netloc.lower(), path, s.query, "")).rstrip("/")


def append_note(entry, date, text):
    if not text:
        return
    prior = entry.get("notes") or ""
    entry["notes"] = (prior + " " if prior else "") + f"[{date}] {text}"


def to_entry(rec, date):
    e = {k: rec[k] for k in FIELDS if k in rec and k != "notes"}
    e.setdefault("topics", [rec["bucket"]] if rec.get("bucket") else [])
    e["notes"] = ""
    append_note(e, date, rec.get("notes") or rec.get("reason"))
    return e


reg_path = ROOT / "Research" / "sources" / "registry.json"
raw = reg_path.read_bytes()
has_bom = raw.startswith(b"\xef\xbb\xbf")
registry = load(reg_path)
migration = {s["id"]: s for s in load(ROOT / "Research" / "sources" / "claude-v1-migration.json")["sources"]}

entries = {s["id"]: dict(s) for s in registry["sources"]}
order = [s["id"] for s in registry["sources"]]
by_url = {norm(e["url"]): i for i, e in entries.items()}
log = []


def upsert_new(rec, date, source_run):
    key = norm(rec["url"])
    if norm(rec["url"]) in {norm(u) for u in UNRESOLVED_URLS}:
        log.append({"action": "excluded-unresolved", "id": rec["id"], "run": source_run, "url": rec["url"]})
        return
    if rec["id"] in entries:
        e = entries[rec["id"]]
        for k in ("status", "last_checked", "next_check", "tier"):
            if rec.get(k):
                e[k] = rec[k]
        append_note(e, date, rec.get("notes") or rec.get("reason"))
        log.append({"action": "add-of-existing-id-applied-as-recheck", "id": rec["id"], "run": source_run})
        return
    if key in by_url:
        old_id = by_url[key]
        new = to_entry(rec, date)
        old = entries.pop(old_id)
        idx = order.index(old_id)
        order[idx] = new["id"]
        new["notes"] = (old.get("notes", "") + " " + new["notes"]).strip()
        append_note(new, date, f"Same URL was first registered as '{old_id}'; merged under this id.")
        entries[new["id"]] = new
        by_url[key] = new["id"]
        log.append({"action": "duplicate-url-merged", "kept_id": new["id"], "dropped_id": old_id, "run": source_run, "url": rec["url"]})
        return
    new = to_entry(rec, date)
    entries[new["id"]] = new
    order.append(new["id"])
    by_url[key] = new["id"]
    log.append({"action": "added", "id": new["id"], "run": source_run})


for date, path in PATCHES:
    patch = load(path)
    run = path.parent.name
    for rec in patch.get("add", []):
        upsert_new(rec, date, run)
    for upd in patch.get("update", []):
        uid = upd["id"]
        if "field" in upd:
            e = entries.get(uid)
            if e is None or e.get(upd["field"]) != upd["old_value"]:
                raise SystemExit(f"CONFLICT {run}: {uid}.{upd['field']} is {e and e.get(upd['field'])!r}, patch expects {upd['old_value']!r}")
            if upd["field"] == "url" and upd["new_value"] in UNRESOLVED_URLS:
                log.append({"action": "excluded-unresolved-url-change", "id": uid, "run": run, "url": upd["new_value"]})
                continue
            e[upd["field"]] = upd["new_value"]
            if upd["field"] == "url":
                by_url.pop(norm(upd["old_value"]), None)
                holder = by_url.get(norm(upd["new_value"]))
                if holder and holder != uid:
                    other = entries.pop(holder)
                    order.remove(holder)
                    if (other.get("last_checked") or "") > (e.get("last_checked") or ""):
                        e["last_checked"], e["next_check"] = other["last_checked"], other.get("next_check")
                    e["notes"] = (e.get("notes", "") + " " + other.get("notes", "")).strip()
                    append_note(e, date, f"Absorbed '{holder}', which had registered the same URL separately.")
                    log.append({"action": "duplicate-url-merged", "kept_id": uid, "dropped_id": holder, "run": run, "url": upd["new_value"]})
                by_url[norm(upd["new_value"])] = uid
            append_note(e, date, f"{upd['field']} changed from {upd['old_value']}: {upd['reason']}")
            log.append({"action": "field-update", "id": uid, "field": upd["field"], "run": run})
            continue
        if uid in entries:
            e = entries[uid]
            for k in ("title", "tier", "status", "last_checked", "next_check"):
                if upd.get(k):
                    e[k] = upd[k]
            append_note(e, date, upd.get("notes") or upd.get("reason"))
            log.append({"action": "updated", "id": uid, "run": run})
        elif uid in migration:
            e = {k: migration[uid][k] for k in FIELDS if k in migration[uid]}
            for k in ("title", "url", "tier", "status", "last_checked", "next_check"):
                if upd.get(k):
                    e[k] = upd[k]
            append_note(e, date, upd.get("notes") or upd.get("reason"))
            entries[uid] = e
            order.append(uid)
            by_url[norm(e["url"])] = uid
            log.append({"action": "reviewed-from-migration-inventory", "id": uid, "run": run})
        else:
            # A recheck of a URL that was never registered and now redirects: keep it historically as retired.
            e = to_entry(upd, date)
            e["type"] = "official-docs"
            e["status"] = "retired"
            e["next_check"] = None
            append_note(e, date, "Registered as retired: superseded by its redirect target, which is registered separately.")
            entries[uid] = e
            order.append(uid)
            log.append({"action": "orphan-update-registered-retired", "id": uid, "run": run})
    for rec in patch.get("retire", []):
        e = to_entry(rec, date)
        e.setdefault("type", "issue-report")
        e["status"] = "retired"
        e["next_check"] = None
        entries[e["id"]] = e
        order.append(e["id"])
        log.append({"action": "retired", "id": e["id"], "run": run})

# URL moves observed while re-verifying at promotion time (evidence/promotion-reverification.json, EV-SRC).
PROMOTION_URL_MOVES = {
    "https://platform.claude.com/docs/en/about-claude/models/overview": (
        "https://platform.claude.com/docs/en/models/overview",
        "URL changed at promotion: the old path 307-redirects here; target returned 200 on 2026-09-26 (EV-SRC-01).",
    ),
}
for old_url, (new_url, why) in PROMOTION_URL_MOVES.items():
    holder = by_url.get(norm(old_url))
    if holder is None:
        raise SystemExit(f"URL move target missing: {old_url}")
    if norm(new_url) in by_url:
        raise SystemExit(f"URL move would collide: {new_url}")
    entries[holder]["url"] = new_url
    by_url[norm(new_url)] = by_url.pop(norm(old_url))
    append_note(entries[holder], "2026-09-26", why)
    log.append({"action": "promotion-url-move", "id": holder, "from": old_url, "to": new_url})

sources = [entries[i] for i in order]
ids = [s["id"] for s in sources]
urls = [norm(s["url"]) for s in sources]
problems = []
if len(ids) != len(set(ids)):
    problems.append("duplicate ids")
if len(urls) != len(set(urls)):
    dups = {u: [s["id"] for s in sources if norm(s["url"]) == u] for u in urls if urls.count(u) > 1}
    problems.append(f"duplicate normalized urls {dups}")
for s in sources:
    missing = [k for k in ("id", "title", "url", "type", "tier", "status", "last_checked") if s.get(k) in (None, "")]
    if missing:
        problems.append(f"{s['id']} missing {missing}")
    if s["status"] != "retired" and not s.get("next_check"):
        problems.append(f"{s['id']} active without next_check")
if problems:
    raise SystemExit("VALIDATION FAILED: " + "; ".join(problems))

now = datetime.now(timezone(timedelta(hours=2))).replace(microsecond=0).isoformat()


def line(d):
    return "{ " + ", ".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in d.items()) + " }"


body = "{\n"
body += '  "schema_version": 1,\n'
body += f'  "updated_at": "{now}",\n'
body += f'  "recheck_policy_days": {line(registry["recheck_policy_days"])},\n'
body += '  "sources": [\n' + ",\n".join("    " + line({k: s[k] for k in FIELDS if k in s}) for s in sources) + "\n  ]\n}\n"
json.loads(body)

out = HERE / "payload" / "Research" / "sources" / "registry.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + body.encode("utf-8"))

today = datetime.now().date().isoformat()
summary = {
    "schema_version": 1,
    "built_at": now,
    "base_sources": len(registry["sources"]),
    "result_sources": len(sources),
    "result_by_status": {st: sum(1 for s in sources if s["status"] == st) for st in sorted({s["status"] for s in sources})},
    "overdue_active_as_of_build": sum(1 for s in sources if s["status"] == "active" and s.get("next_check") and s["next_check"] < today),
    "actions": {a: sum(1 for x in log if x["action"] == a) for a in sorted({x["action"] for x in log})},
    "log": log,
}
(HERE / "registry-merge-report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items() if k != "log"}, indent=2))
