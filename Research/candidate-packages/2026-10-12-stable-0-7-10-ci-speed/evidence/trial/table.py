"""The per repository trial table from facts/*.json (written by run_facts.py)."""
import glob
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
REPOS = ("VextrumBackend", "HermesPortal", "HermesAirflow", "ArtificialIntelligence", "VextrumDataFlow",
         "VextrumFrontend", "KairosProposalAgent")
SELECTED_FILES = {}
for repo in REPOS:
    log = HERE.parent / "trials" / f"sel-{repo}.log"
    text = log.read_text(encoding="utf-8") if log.exists() else ""
    m = re.search(r"selected (\d+) of (\d+) test files", text)
    SELECTED_FILES[repo] = f"{m.group(1)} of {m.group(2)} files" if m else ("ALL: " + text.split(":", 1)[1].split("(")[0].split(";")[0].strip().rstrip(".") if ":" in text else "")
# The selector's own reason in short (the full paragraph is in selector/<repo>.log).
SELECTED_FILES.update({
    "HermesPortal": "ALL: no test under the project folder src imports the changed module (the tests live outside src)",
    "VextrumFrontend": "ALL: a Node project",
    "KairosProposalAgent": "ALL: every test file selected (its tests do not run in eg)"})


def load(repo, kind):
    files = sorted(glob.glob(str(HERE / "facts" / f"{repo}-*-{kind}.json")))
    return json.loads(Path(files[-1]).read_text(encoding="utf-8")) if files else None


rows = []
for repo in REPOS:
    control, cold, warm, sel, docs = (load(repo, k) for k in ("control", "code", "code2", "select", "docs"))
    pr1, pr1w = load(repo, "pr1"), load(repo, "pr1-warm")
    v_control = control["jobs"][0]["verdict"]
    v_sel = sel["jobs"][0]["verdict"]
    flips = [k for k in v_control if v_control[k] != "success" and v_sel.get(k) == "success"]
    differ = [k for k in v_control if v_control[k] != v_sel.get(k)]
    tests_line = next((s for s in sel["jobs"][0]["selection"] if s.startswith("eg test selection")), "")
    m = re.findall(r"(\d+) test\(s\) run from the selected files, (\d+) deselected", " ".join(
        s for s in sel["jobs"][0]["selection"] if s.startswith("eg test selection")))
    ran = sum(int(a) for a, _ in m)
    total = sum(int(a) + int(b) for a, b in m)
    ann = [a for a in warm["jobs"][0]["annotations"] if a["path"] != ".github"]
    rows.append({
        "repo": repo,
        "before_0_7_9": {"wall_s": control["wall_s"], "billed_min": control["billed_min"], "url": control["url"]},
        "pr1_cold": {"wall_s": pr1["wall_s"], "billed_min": pr1["billed_min"], "url": pr1["url"]},
        "pr1_warm": {"wall_s": pr1w["wall_s"], "billed_min": pr1w["billed_min"], "url": pr1w["url"] + "/attempts/2"},
        "code_cold": {"wall_s": cold["wall_s"], "billed_min": cold["billed_min"], "url": cold["url"]},
        "code_warm": {"wall_s": warm["wall_s"], "billed_min": warm["billed_min"], "url": warm["url"]},
        "code_selected": {"wall_s": sel["wall_s"], "billed_min": sel["billed_min"], "url": sel["url"],
                          "selection": sel["jobs"][0]["selection"][0] if sel["jobs"][0]["selection"] else "",
                          "tests_run": ran, "tests_collected": total},
        "docs_only": {"wall_s": docs["wall_s"], "billed_min": docs["billed_min"], "url": docs["url"]},
        "selected_files": SELECTED_FILES[repo],
        "verdict_equal_to_0_7_9": not differ, "rows_differing": differ, "fail_to_pass": flips,
        "inline_annotations_on_code_change": [(a["level"], a["path"], a["line"]) for a in ann
                                              if (a.get("title") or "").startswith("Earned Green")],
    })
(HERE / "facts" / "trial-table.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print("| repo | 0.7.9, same change | 0.7.10 cold | 0.7.10 warm | 0.7.10 with selection | docs only | tests selected | verdict |")
print("|---|---|---|---|---|---|---|---|")
for r in rows:
    def cell(k):
        return f"[{r[k]['wall_s']} s, {r[k]['billed_min']} min]({r[k]['url']})"
    sel = r["code_selected"]
    tests = (f"{r['selected_files']}; {sel['tests_run']} of {sel['tests_collected']} tests" if sel["tests_collected"]
             else r["selected_files"])
    verdict = "same 13 rows" if r["verdict_equal_to_0_7_9"] else f"differs: {r['rows_differing']}"
    print(f"| {r['repo']} | {cell('before_0_7_9')} | {cell('code_cold')} | {cell('code_warm')} | {cell('code_selected')} | "
          f"{cell('docs_only')} | {tests} | {verdict} |")
print()
for r in rows:
    print(r["repo"], "PR1 cold", r["pr1_cold"]["wall_s"], "warm", r["pr1_warm"]["wall_s"], "annotations",
          r["inline_annotations_on_code_change"], "flips", r["fail_to_pass"])
