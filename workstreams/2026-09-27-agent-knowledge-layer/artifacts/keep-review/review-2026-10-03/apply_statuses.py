"""Apply the keep review's status verdicts after the fixers: merged cards become superseded by their receiver,
retired cards become retired, and every link to them is repointed (superseded) or dropped (retired).

Run from the Earned Green checkout root: python -B <this file> [--dry-run]. Card texts are the fixers' work;
this script changes only status, superseded_by, last_review, evidence.detail (one sentence), related and the
concern lead lists.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "awbp"))
import knowledge as K  # noqa: E402

DATE = "2026-10-03"
DRY = "--dry-run" in sys.argv
plan = json.loads((HERE / "apply-plan.json").read_text(encoding="utf-8"))
decisions = {d["id"][5:]: d for d in json.loads((HERE / "card-decisions.json").read_text(encoding="utf-8"))}
merge, retire = plan["merge"], plan["retire"]
cards_dir = ROOT / "Knowledge/data/cards"


def first_sentence(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    m = re.match(r"(.{20,240}?[.;])(\s|$)", text)
    return (m.group(1) if m else text[:240]).rstrip(".;")


def load(cid):
    return json.loads((cards_dir / f"{cid}.json").read_text(encoding="utf-8"))


def save(card):
    if not DRY:
        (cards_dir / f"{card['id']}.json").write_text(K.fmt_card(card), encoding="utf-8", newline="\n")


changed = []
for cid, receiver in merge.items():
    c = load(cid)
    assert c["status"] == "current", (cid, c["status"])
    assert load(receiver)["status"] == "current", receiver
    c["status"], c["superseded_by"], c["last_review"] = "superseded", receiver, DATE
    c["evidence"]["detail"] = c["evidence"]["detail"].rstrip() + (
        f" Superseded {DATE} by {receiver}: merged in the keep review (review-2026-10-03).")
    c.pop("placement", None) if c.get("placement") == "basics" else None
    save(c)
    changed.append(f"superseded {cid} -> {receiver}")
for cid in retire:
    c = load(cid)
    assert c["status"] == "current", (cid, c["status"])
    d = decisions[cid]
    why = first_sentence(d.get("checker_reason") or d.get("drafter_action") or "")
    c["status"], c["last_review"] = "retired", DATE
    c["evidence"]["detail"] = c["evidence"]["detail"].rstrip() + f" Retired {DATE}: {why} (keep review review-2026-10-03)."
    save(c)
    changed.append(f"retired {cid}")

gone = set(merge) | set(retire)
for p in sorted(cards_dir.glob("*.json")):
    c = json.loads(p.read_text(encoding="utf-8"))
    if c["id"] in gone or not c.get("related"):
        continue
    new = []
    for r in c["related"]:
        r2 = merge.get(r, None if r in retire else r)
        if r2 and r2 != c["id"] and r2 not in new:
            new.append(r2)
    if new != c["related"]:
        changed.append(f"related {c['id']}: {sorted(set(c['related']) - set(new))} -> {sorted(set(new) - set(c['related']))}")
        c["related"] = new
        save(c)

cpath = ROOT / "Knowledge/data/concerns.json"
concerns = json.loads(cpath.read_text(encoding="utf-8"))
items = concerns["concerns"] if isinstance(concerns, dict) else concerns
for con in items:
    lead = con.get("lead") or []
    new = []
    for r in lead:
        r2 = merge.get(r, None if r in retire else r)
        if r2 and r2 not in new:
            new.append(r2)
    if new != lead:
        changed.append(f"concern {con['id']} lead: {lead} -> {new}")
        con["lead"] = new
if not DRY:
    cpath.write_text(json.dumps(concerns, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("\n".join(changed))
print(f"{len(changed)} changes{' (dry run, nothing written)' if DRY else ''}")
