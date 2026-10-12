"""The trial table on the fixed candidate commit 9fbcad4 (after review RQ-0710). Reads the run ids from the retrial
logs, collects each run's facts through run_facts.py, and compares with the 0.7.9 control runs (same change)."""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import run_facts  # noqa: E402

REPOS = ("VextrumBackend", "HermesPortal", "HermesAirflow", "ArtificialIntelligence", "VextrumDataFlow",
         "VextrumFrontend", "KairosProposalAgent")
CONTROL = {"VextrumBackend": 38181914840, "HermesPortal": 38181925038, "HermesAirflow": 38181935266,
           "ArtificialIntelligence": 38181948738, "VextrumDataFlow": 38181958602, "VextrumFrontend": 38181969598,
           "KairosProposalAgent": 38181984301}
CANDIDATE = "9fbcad4"
out_dir = HERE / "facts2"
out_dir.mkdir(exist_ok=True)
rows = []
for repo in REPOS:
    log = (HERE.parent / "trials" / f"retrial-{repo}.log").read_text(encoding="utf-8")
    ids = {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(r"^\S+ (pin|docs|code|warm) (\d+) (\w+)", log, re.M)}
    facts = {}
    for kind, attempt in (("pin", None), ("docs", None), ("code", 1), ("warm", 2)):
        rid, head = ids[kind]
        f = run_facts.facts(repo, rid, attempt)
        f["trial_head"] = head
        facts[kind] = f
        (out_dir / f"{repo}-{rid}-{kind}.json").write_text(json.dumps(f, indent=2) + "\n", encoding="utf-8", newline="\n")
    control = json.loads(next((HERE / "facts").glob(f"{repo}-{CONTROL[repo]}-control.json")).read_text(encoding="utf-8"))
    v0, v1 = control["jobs"][0]["verdict"], facts["warm"]["jobs"][0]["verdict"]
    sel = " ".join(facts["code"]["jobs"][0]["selection"])
    m = re.search(r"mode (\w+), docs only (\w+), (\d+) selected", sel)
    ran = re.findall(r"(\d+) test\(s\) run from the selected files, (\d+) deselected", sel)
    fallback = "every test runs now" in subprocess.run(
        ["gh", "api", "--allow-escape-sequences",
         f"repos/Hermes-Intelligence/{repo}/actions/jobs/{facts['code']['jobs'][0].get('id', 0)}/logs"],
        capture_output=True, text=True, encoding="utf-8", errors="replace").stdout if False else None
    rows.append({"repo": repo, "candidate": CANDIDATE, "control": control, "facts": facts,
                 "mode": m.group(1) if m else "?", "files": int(m.group(3)) if m else 0,
                 "tests_run": sum(int(a) for a, _ in ran), "tests_collected": sum(int(a) + int(b) for a, b in ran),
                 "differ": [k for k in v0 if v0[k] != v1.get(k)],
                 "flips": [k for k in v0 if v0[k] != "success" and v1.get(k) == "success"],
                 "annotation": [(a["level"], a["path"], a["line"]) for a in facts["warm"]["jobs"][0]["annotations"]
                                if (a.get("title") or "").startswith("Earned Green")]})


def cell(f, suffix=""):
    return f"[{f['wall_s']} s, {f['billed_min']} min]({f['url']}{suffix})"


print(f"All 0.7.10 runs below used EarnedGreen commit {CANDIDATE}; the 0.7.9 control ran the same change on cac87e6.\n")
print("| repo | 0.7.9, same change | 0.7.10 docs only | 0.7.10 code change | 0.7.10 warm rerun | selection | verdict |")
print("|---|---|---|---|---|---|---|")
for r in rows:
    f = r["facts"]
    sel = r["mode"] if r["mode"] != "files" else f"files: {r['files']} file(s), {r['tests_run']} of {r['tests_collected']} tests"
    verdict = "same 13 rows" if not r["differ"] else f"differs: {r['differ']}"
    print(f"| {r['repo']} | {cell(r['control'])} | {cell(f['docs'])} | {cell(f['code'])} | {cell(f['warm'], '/attempts/2')} | "
          f"{sel} | {verdict} |")
print()
for r in rows:
    print(r["repo"], "pin run", r["facts"]["pin"]["url"], r["facts"]["pin"]["wall_s"], "flips", r["flips"],
          "annotations", r["annotation"])
summary = [{k: v for k, v in r.items() if k not in ("control", "facts")} | {
    "runs": {k: {"url": v["url"], "wall_s": v["wall_s"], "billed_min": v["billed_min"], "head": v["trial_head"],
                 "attempt": v["attempt"]} for k, v in r["facts"].items()},
    "control_run": {"url": r["control"]["url"], "wall_s": r["control"]["wall_s"], "billed_min": r["control"]["billed_min"]}}
    for r in rows]
(out_dir / "trial-table-9fbcad4.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
