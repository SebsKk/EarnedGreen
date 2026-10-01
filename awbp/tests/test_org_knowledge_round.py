#!/usr/bin/env python3
"""`knowledge round`: the work list and the briefs of a card maintenance round.

Card rounds 1 to 4 (2026-09-27/28) were planned by hand: a script that grouped the
`knowledge check` lines per card, a keyword list typed from the change logs, slices
cut by type, and a brief copied from the last round. Each re-audit then found the same
defects again (commands that did not run as written, quotes gone after an edit, cards
stating old behaviour). This suite pins what the command must do, on a fixture
repository only (never the real cards):

  * every `knowledge check` line lands in exactly one place: a card (broken, drift or
    warn), the coverage list, or the lead's list;
  * the behaviour review names the cards whose text names a changed symbol, flag or
    file (from a git ref, a previous round's snapshot, or --keywords), and only those;
  * slices are disjoint, cover every card with work, follow card type order and are
    balanced by weight;
  * each fixer and re-auditor brief carries the checklist and the hard rules, and
    names only its own slice's cards;
  * nothing is written under Knowledge/, and a previous round's folder is never reused.
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))
import knowledge as K  # noqa: E402

PASS, FAIL = [], []
SCRATCH = Path(tempfile.mkdtemp(prefix="kround-"))


def check(label, cond, detail=""):
    (PASS if cond else FAIL).append(label)
    print(("ok   " if cond else "FAIL ") + label + ("" if cond or not detail else f"  [{str(detail)[:400]}]"))


# ---------------------------------------------------------------- fixture

MANIFEST = {"release": "9.9.9", "notes": "Only the minimal Core is stable in this fixture repository.",
            "release_9_9_9_delta": "GUARDS: run the capture twice and treat instability as a finding."}
RUNTIME = """# Stable Runtime Core

1. **Verify final state.** Record what ran and what it proved.

## Startup

Run the repository's doctor before substantive work.

## New section

A section no card cites yet, so coverage reports it.
"""
BENCH = "# Benchmarks\n\n## The nulls\n\nSelf-authored checks bought zero lift over well-configured vanilla.\n"
TOOL_PY = '''"""Fixture tool."""
import argparse

EXIT_CODES = {"ok": 0, "red": 1}


def run_probe(x):
    return x + 1


def unchanged_helper(y):
    return y * 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--finish", action="store_true")
    return ap
'''
TOOL_PY_CHANGED = TOOL_PY.replace("return x + 1", "return x + 2").replace(
    '    return ap\n', '    ap.add_argument("--archive-anyway", action="store_true")\n    return ap\n')
TOOL_PS1 = """param([string]$TargetRepo)
function Get-Thing {
    param($a)
    "thing $a"
}
function Get-Other {
    "other"
}
Write-Output (Get-Thing 1)
"""
CONCERNS = {"schema_version": 3, "concerns": [
    {"id": "false-completion", "name": "Declaring done without proof", "problem": "Done without proof.",
     "when": "you will say it is done", "signals": ["definition of done"], "related": [], "lead": [], "maps_from": []}]}
EXCLUSIONS = {"exclusions": [
    {"path": "Runtime/stable/manifest.json", "locator": "notes", "reason": "fixture"},
    {"path": "Runtime/stable/manifest.json", "locator": "release_9_9_9_delta", "reason": "fixture"},
    {"path": "BENCHMARKS.md", "locator": "Benchmarks", "reason": "fixture"}]}
ISSUES = {"issues": [
    {"id": "issue-tool-flag", "title": "Defect: fixture tool flag", "detail": "d", "sources": ["awbp/tool.py"]},
    {"id": "issue-bench-wording", "title": "Contradiction: fixture", "detail": "d", "sources": ["BENCHMARKS.md"]}]}

STRENGTH = {"rule": "stable-rule", "finding": "unmeasured", "dead-end": "operational-lesson", "lesson": "operational-lesson",
            "procedure": "mechanism", "tool": "mechanism", "definition": "stable-rule"}


def claim(repo, path, locator, quote, text="Fixture claim."):
    return {"text": text, "source": {"path": path, "locator": locator, "quote": quote},
            "section_hash": K.hash_for(K.Knowledge(repo), path, locator)}


def card(repo, cid, do, claims=None, **extra):
    t = next(t for t, p in K.PREFIX.items() if cid.startswith(p))
    c = {"id": cid, "type": t, "title": f"Fixture card {cid}", "summary": "A fixture card for the round tests.",
         "status": "current", "evidence": {"strength": STRENGTH[t], "detail": "fixture"}, "tier": "supporting",
         "scope": "portable", "applies_when": "the fixture applies", "concerns": ["false-completion"],
         "phases": ["verify"], "do": do, "check": [], "limits": [],
         "claims": claims or [claim(repo, "Core/runtime.md", "Stable Runtime Core", "Record what ran and what it proved.")],
         "related": [], "superseded_by": None, "covers": [], "tool": None}
    if t == "tool":
        c["tool"] = {"cli": "the fixture tool", "read_only": "true"}
    c.update(extra)
    return c


def fixture_cards(repo):
    bench = claim(repo, "BENCHMARKS.md", "The nulls", "Self-authored checks bought zero lift over well-configured vanilla.")
    startup = claim(repo, "Core/runtime.md", "Startup", "Run the repository's doctor before substantive work.")
    cards = [
        card(repo, "rule-clean", ["Record the command and its result."], [startup]),
        card(repo, "rule-broken", ["Record the command."],
             [claim(repo, "Core/runtime.md", "Stable Runtime Core", "Record what ran and what it proved.")]),
        card(repo, "rule-drift", ["Run the doctor first."], [dict(startup, section_hash="0000000000000000")]),
        card(repo, "tool-wholefile", ["Read the exit codes before relying on them."],
             [claim(repo, "awbp/tool.py", "", 'EXIT_CODES = {"ok": 0, "red": 1}')]),
        card(repo, "lesson-behaviour", ["Call run_probe after the change and pass --finish when done."], [bench],
             limits=["The flag is affected by issue-tool-flag."]),
        card(repo, "lesson-unchanged", ["unchanged_helper doubles its input, nothing more."], [bench]),
        card(repo, "procedure-ps-noep", ["Run powershell -File <earned-green>/tools/x.ps1 -TargetRepo <repo> first."]),
        card(repo, "procedure-ps-ep", ["Run powershell -NoProfile -ExecutionPolicy Bypass -File "
                                       "<earned-green>/tools/x.ps1 -TargetRepo <repo> first."]),
        card(repo, "rule-python-nob", ["Run python <earned-green>/awbp/tool.py to see the table."]),
        card(repo, "rule-python-rel", ["Run python -B awbp/tool.py to see the table."]),
        card(repo, "rule-bare-python", ["Give the capture as --capture {python} capture.py, last on the line."]),
        card(repo, "rule-python-prose", ["Quote the interpreter placeholder."],
             limits=["In prose, {python} and powershell -File tools/x.ps1 are only named, not run."]),
        card(repo, "rule-local-file", ["Read Evals/local/status.json after the run."]),
        card(repo, "tool-dup-claims", ["Read the table."], [bench, dict(bench)]),
        card(repo, "definition-new", ["Use the new term."]),
        card(repo, "definition-old", ["Use the old term."], status="superseded", superseded_by="definition-new"),
        card(repo, "rule-links-old", ["See the old term."], related=["definition-old"]),
        card(repo, "rule-covers-a", ["State the shared idea."], covers=["guidance-shared"]),
        card(repo, "rule-covers-b", ["State the shared idea again."], covers=["guidance-shared"]),
        card(repo, "rule-covers-c", ["State a linked idea."], covers=["guidance-linked"], related=["rule-covers-d"]),
        card(repo, "rule-covers-d", ["State a linked idea again."], covers=["guidance-linked"]),
        card(repo, "finding-plain", ["Record the finding and its scope."], [bench]),
        card(repo, "deadend-plain", ["Do not rely on self-authored checks for correctness."], [bench]),
    ]
    by_id = {c["id"]: c for c in cards}
    # a quote that is not in its section: broken
    by_id["rule-broken"]["claims"][0]["source"]["quote"] = "This sentence is not in the source at all, anywhere."
    return cards


def make_repo(name="repo") -> Path:
    repo = SCRATCH / name
    for sub in ("Runtime/stable", "Core/policies", "Core/knowledge-modules", "awbp", "tools", "Evals/local",
                "Knowledge/data/cards"):
        (repo / sub).mkdir(parents=True, exist_ok=True)
    (repo / "Runtime/stable/manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    (repo / "Core/runtime.md").write_text(RUNTIME, encoding="utf-8")
    (repo / "BENCHMARKS.md").write_text(BENCH, encoding="utf-8")
    (repo / "awbp/tool.py").write_text(TOOL_PY, encoding="utf-8")
    (repo / "tools/x.ps1").write_text(TOOL_PS1, encoding="utf-8")
    (repo / "Evals/local/status.json").write_text("{}", encoding="utf-8")
    data = repo / "Knowledge/data"
    (data / "concerns.json").write_text(json.dumps(CONCERNS), encoding="utf-8")
    (data / "exclusions.json").write_text(json.dumps(EXCLUSIONS), encoding="utf-8")
    (data / "issues.json").write_text(json.dumps(ISSUES), encoding="utf-8")
    (data / "skill.template.md").write_text("# skill\n\n{{CONCERNS}}\n", encoding="utf-8")
    for c in fixture_cards(repo):
        (data / "cards" / f"{c['id']}.json").write_text(K.fmt_card(c), encoding="utf-8")
    return repo


def run_main(repo, *argv) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = K.main(list(argv), repo=repo)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, buf.getvalue()


def run_round(repo, out, *extra) -> tuple[int, str, dict]:
    code, text = run_main(repo, "round", "--out", str(out), *extra)
    wl = out / "worklist.json"
    data = json.loads(wl.read_text(encoding="utf-8")) if wl.exists() else {}
    return code, text, data


def tree(path: Path) -> dict:
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in sorted(path.rglob("*")) if p.is_file()}


def check_lines(repo) -> list[str]:
    _code, text = run_main(repo, "check")
    return [line for line in text.splitlines() if line.startswith(("FAIL ", "WARN "))]


# ---------------------------------------------------------------- tests

def test_round_writes_the_work_list_and_groups_every_check_line():
    repo = make_repo("group")
    before = tree(repo / "Knowledge")
    out = SCRATCH / "out-group"
    code, text, wl = run_round(repo, out, "--since", "none")
    check("round exits 0 and writes worklist.json", code == 0 and bool(wl), text[-600:])
    if not wl:
        return
    cards = wl.get("cards", {})
    check("a broken card lists its FAIL line under broken, none under drift",
          any("quote not found" in x for x in cards.get("rule-broken", {}).get("broken", []))
          and not cards.get("rule-broken", {}).get("drift"), cards.get("rule-broken"))
    check("a drifted card lists its line under drift, none under broken",
          any("source section changed" in x for x in cards.get("rule-drift", {}).get("drift", []))
          and not cards.get("rule-drift", {}).get("broken"), cards.get("rule-drift"))
    check("a whole-file code claim is listed under warn",
          any("hashes the whole of awbp/tool.py" in x for x in cards.get("tool-wholefile", {}).get("warn", [])),
          cards.get("tool-wholefile"))
    check("a card with no work is not in the work list", "rule-clean" not in cards, sorted(cards))
    expected = check_lines(repo)
    placed = [ln for c in cards.values() for ln in c.get("lines", [])]
    placed += [x["line"] for x in wl.get("coverage", [])] + wl.get("lead_only", [])
    check("every knowledge check line is placed exactly once (card, coverage or lead)",
          sorted(expected) == sorted(placed), {"missing": sorted(set(expected) - set(placed)),
                                               "extra": sorted(set(placed) - set(expected))})
    check("each card's lines are exactly the check lines naming it",
          all(sorted(c.get("lines", [])) == sorted(x for x in expected if x.split(" ", 1)[1].startswith(cid + ": "))
              for cid, c in cards.items()))
    cov = wl.get("coverage", [])
    check("a coverage gap is its own item with a slice, not a card line",
          any(x.get("line") == "FAIL uncovered: Core/runtime.md > New section" for x in cov)
          and all(x.get("slice") in {s["name"] for s in wl.get("slices", [])} for x in cov), cov)
    check("the check summary is recorded", wl.get("check", {}).get("summary", "").endswith("problems"), wl.get("check"))
    check("nothing under Knowledge/ changed", tree(repo / "Knowledge") == before)
    check("the output names where the files are", str(out / "worklist.json") in text and "fixer" in text, text[-600:])


def test_lead_only_lines():
    repo = make_repo("lead")
    (repo / "Knowledge/data/cards/rule-broken.json").unlink()        # no broken data: generated lines appear
    out = SCRATCH / "out-lead"
    code, text, wl = run_round(repo, out)
    lead = wl.get("lead_only", [])
    check("generated-file lines go to the lead's list (the lead builds, fixers never do)",
          code == 0 and any("generated file out of date" in x for x in lead)
          and not any("generated file" in ln for c in wl.get("cards", {}).values() for ln in c.get("lines", [])), lead[:3])
    check("ROUND.md lists the lead-only lines", any(x in (out / "ROUND.md").read_text(encoding="utf-8") for x in lead[:1])
          if (out / "ROUND.md").exists() else False)


def test_hints():
    repo = make_repo("hints")
    out = SCRATCH / "out-hints"
    code, text, wl = run_round(repo, out)
    cards = wl.get("cards", {})

    def hints(cid):
        return " | ".join(cards.get(cid, {}).get("hints", []))
    check("H1: powershell -File without -ExecutionPolicy Bypass is hinted", "H1" in hints("procedure-ps-noep"), hints("procedure-ps-noep"))
    check("H1 is not raised when -ExecutionPolicy Bypass is there", "H1" not in hints("procedure-ps-ep"), hints("procedure-ps-ep"))
    check("H2: python running a script without -B is hinted", "H2" in hints("rule-python-nob"), hints("rule-python-nob"))
    check("H3: a bare {python} is hinted", "H3" in hints("rule-bare-python"), hints("rule-bare-python"))
    check("H1-H4 look only where commands live (do, check, tool): prose in limits is not hinted",
          not hints("rule-python-prose"), hints("rule-python-prose"))
    check("H4: a checkout-relative script path is hinted", "H4" in hints("rule-python-rel"), hints("rule-python-rel"))
    check("H5: a duplicate claim in one card is hinted", "H5" in hints("tool-dup-claims"), hints("tool-dup-claims"))
    check("H6: related pointing at a superseded card is hinted", "H6" in hints("rule-links-old"), hints("rule-links-old"))
    check("H7: two cards sharing a covers entry without a related link are both hinted",
          "H7" in hints("rule-covers-a") and "H7" in hints("rule-covers-b"), (hints("rule-covers-a"), hints("rule-covers-b")))
    check("H7 is not raised when the cards link each other",
          "H7" not in hints("rule-covers-c") and "H7" not in hints("rule-covers-d"))
    check("H9: a file under Evals/local/ is hinted", "H9" in hints("rule-local-file"), hints("rule-local-file"))
    check("a superseded card gets no hints (it is history)", not cards.get("definition-old", {}).get("hints"))
    check("every hint names the checklist item it belongs to",
          all(any(f"(C{n})" in h for n in range(1, 20)) for c in cards.values() for h in c.get("hints", [])))


def test_keywords_given():
    repo = make_repo("kw")
    out = SCRATCH / "out-kw"
    code, text, wl = run_round(repo, out, "--since", "none", "--keywords", "run_probe,--finish")
    cards = wl.get("cards", {})
    check("--keywords: a card naming them is in the behaviour review with the matched words",
          set(cards.get("lesson-behaviour", {}).get("behaviour_review", [])) == {"run_probe", "--finish"},
          cards.get("lesson-behaviour"))
    check("--keywords: a card naming none of them is not reviewed", "lesson-unchanged" not in cards
          or not cards["lesson-unchanged"].get("behaviour_review"))
    code, text, wl = run_round(repo, SCRATCH / "out-kw-none", "--since", "none")
    check("--since none and no keywords: no behaviour review at all",
          not any(c.get("behaviour_review") for c in wl.get("cards", {}).values()))


def test_snapshot_since():
    repo = make_repo("snap")
    first = SCRATCH / "out-snap-1"
    code, _text, _wl = run_round(repo, first, "--since", "none")
    check("every round writes sources-snapshot.json", code == 0 and (first / "sources-snapshot.json").exists())
    (repo / "awbp/tool.py").write_text(TOOL_PY_CHANGED, encoding="utf-8")
    (repo / "tools/x.ps1").write_text(TOOL_PS1.replace('"other"', '"other thing"'), encoding="utf-8")
    (repo / "awbp/new_module.py").write_text("def fresh_symbol():\n    return 1\n", encoding="utf-8")
    code, text, wl = run_round(repo, SCRATCH / "out-snap-2", "--since", str(first))
    derived = wl.get("keywords", {}).get("derived", {})
    tool_words = derived.get("awbp/tool.py", [])
    check("snapshot: a changed function is a keyword", "run_probe" in tool_words, derived)
    check("snapshot: an added flag is a keyword", "--archive-anyway" in tool_words, tool_words)
    check("snapshot: an unchanged function is not", "unchanged_helper" not in tool_words, tool_words)
    check("snapshot: a changed .ps1 function is a keyword, an unchanged one is not",
          "Get-Other" in derived.get("tools/x.ps1", []) and "Get-Thing" not in derived.get("tools/x.ps1", []), derived)
    check("snapshot: a new file contributes its name", "new_module.py" in derived.get("awbp/new_module.py", []), derived)
    cards = wl.get("cards", {})
    check("snapshot: the card naming the changed function is reviewed",
          "run_probe" in cards.get("lesson-behaviour", {}).get("behaviour_review", []), cards.get("lesson-behaviour"))
    check("snapshot: the card naming only an unchanged function is not",
          not cards.get("lesson-unchanged", {}).get("behaviour_review"))
    issues = {i["id"]: i for i in wl.get("issues", [])}
    check("an issue whose source changed is flagged, with the cards that cite it",
          issues.get("issue-tool-flag", {}).get("changed_sources") == ["awbp/tool.py"]
          and "lesson-behaviour" in issues.get("issue-tool-flag", {}).get("cited_by", []), issues)
    check("an issue whose sources did not change is not flagged",
          not issues.get("issue-bench-wording", {}).get("changed_sources"), issues)


def _git(repo, *args):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(SCRATCH / "empty.gitconfig"))
    (SCRATCH / "empty.gitconfig").write_text("", encoding="utf-8")
    return subprocess.run(["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *args],
                          cwd=repo, capture_output=True, text=True, env=env, timeout=60)


def test_git_since():
    if shutil.which("git") is None:
        print("SKIP: git is not installed; the --since <git ref> path was not exercised")
        return
    repo = make_repo("git")
    errors = []
    for args in (("init", "-q"), ("config", "core.longpaths", "true"), ("add", "-A"), ("commit", "-q", "-m", "fixture")):
        done = _git(repo, *args)
        if done.returncode != 0:
            errors.append(f"git {' '.join(args)}: exit {done.returncode}: {done.stderr.strip()[:300]}")
            break
    too_deep = os.name == "nt" and len(str(repo)) + 60 > 250 and any(
        x in e for e in errors for x in ("Filename too long", "Invalid argument", "unable to write"))
    if too_deep:                   # CONTRIBUTING.md: git in a deep TEMP hits Windows' 260-character limit
        print(f"SKIP: git cannot write the fixture's objects {len(str(repo))} characters deep (Windows path "
              "limit); run with a shorter TEMP to exercise --since <git ref>")
        return
    check("fixture git repository created", not errors, errors)
    if errors:
        return
    (repo / "awbp/tool.py").write_text(TOOL_PY_CHANGED, encoding="utf-8")
    (repo / "extra").mkdir()
    (repo / "extra/deep_tool.py").write_text("def deep_symbol():\n    return 2\n", encoding="utf-8")
    code, text, wl = run_round(repo, SCRATCH / "out-git", "--since", "HEAD")
    derived = wl.get("keywords", {}).get("derived", {})
    check("git: a changed function since the ref is a keyword", code == 0 and "run_probe" in derived.get("awbp/tool.py", []),
          (code, text[-400:], derived))
    check("git: an unchanged function is not", "unchanged_helper" not in derived.get("awbp/tool.py", []), derived)
    check("git: a file in an untracked folder contributes its name", "deep_tool.py" in derived.get("extra/deep_tool.py", []),
          derived)
    check("git: the card naming the changed function is reviewed",
          "run_probe" in wl.get("cards", {}).get("lesson-behaviour", {}).get("behaviour_review", []))
    code, text, _wl = run_round(repo, SCRATCH / "out-git-bad", "--since", "no-such-ref-anywhere")
    check("git: an unknown ref is a usage error (exit 2) and writes no work list",
          code == 2 and not (SCRATCH / "out-git-bad" / "worklist.json").exists(), (code, text[-300:]))


def test_slices():
    items = [(f"rule-r{i:02d}", "rule", 1 + i % 3) for i in range(9)] + [(f"tool-t{i}", "tool", 2) for i in range(5)] \
        + [(f"lesson-l{i}", "lesson", 1) for i in range(4)] + [("finding-f0", "finding", 5)]
    order = [x[0] for x in sorted(items, key=lambda x: (K.TYPE_ORDER[x[1]], x[0]))]
    weight = {x[0]: x[2] for x in items}
    for n in (1, 2, 3, 5, 8, 19, 40):
        groups = K.plan_slices(items, n)
        flat = [cid for g in groups for cid in g]
        check(f"slices n={n}: disjoint and cover every card", sorted(flat) == sorted(order) and len(flat) == len(set(flat)))
        check(f"slices n={n}: exactly min(n, cards) non-empty slices", len(groups) == min(n, len(items))
              and all(groups), [len(g) for g in groups])
        check(f"slices n={n}: follow card type order (types stay together)", flat == order)
        loads = [sum(weight[c] for c in g) for g in groups]
        bound = sum(weight.values()) / len(groups) + max(weight.values())
        check(f"slices n={n}: balanced (heaviest slice <= mean + heaviest card)", max(loads) <= bound, loads)
    check("slices: no cards, no slices", K.plan_slices([], 4) == [])


def test_cli_slices_and_briefs():
    repo = make_repo("briefs")
    out = SCRATCH / "out-briefs"
    code, text, wl = run_round(repo, out, "--slices", "3", "--keywords", "run_probe")
    slices = wl.get("slices", [])
    names = [s["name"] for s in slices]
    work = set(wl.get("cards", {}))
    in_slices = [cid for s in slices for cid in s["cards"]]
    check("--slices 3 makes three slices", code == 0 and len(slices) == 3, names)
    check("CLI slices are disjoint and cover every card with work",
          sorted(in_slices) == sorted(work) and len(in_slices) == len(set(in_slices)))
    check("each card records its slice", all(wl["cards"][cid]["slice"] == s["name"] for s in slices for cid in s["cards"]))
    for s in slices:
        fixer = out / s["fixer_brief"]
        audit = out / s["reauditor_brief"]
        ft = fixer.read_text(encoding="utf-8") if fixer.exists() else ""
        at = audit.read_text(encoding="utf-8") if audit.exists() else ""
        others = [cid for o in slices if o is not s for cid in o["cards"]]
        check(f"{s['name']}: both briefs exist", bool(ft) and bool(at))
        check(f"{s['name']}: the fixer brief names each of its cards and no other slice's card",
              all(f"`{cid}`" in ft for cid in s["cards"]) and not any(f"`{cid}`" in ft for cid in others))
        check(f"{s['name']}: the re-auditor brief names each of its cards and no other slice's card",
              all(f"`{cid}`" in at for cid in s["cards"]) and not any(f"`{cid}`" in at for cid in others))
        for rule in ("Edit ONLY the card files listed", "Never run `knowledge build`", "`knowledge fmt`",
                     "`knowledge install-skill`", "No git", "-B", "Run what you state", "AWBP_ANCHOR_DIR",
                     "Knowledge/AUTHORING.md"):
            check(f"{s['name']}: the fixer brief carries the rule {rule!r}", rule in ft)
        for rule in ("Read-only", "not_audited", "A mechanical check alone is never a pass", "No git",
                     "exactly as written", "AWBP_ANCHOR_DIR", "never edit"):
            check(f"{s['name']}: the re-auditor brief carries the rule {rule!r}", rule.lower() in at.lower())
        for cid_, title, _how in K.CARD_CHECKLIST:
            check(f"{s['name']}: both briefs carry checklist {cid_}", f"{cid_}. {title}" in ft and f"{cid_}. {title}" in at)
        # The briefs name paths in portable forms (<temp>/..., test_org_machine_agnostic.py), not out's own path.
        check(f"{s['name']}: the briefs name the log and result files in the round folder",
              f"/{out.name}/{s['name']}-fixer-log.json" in ft
              and f"/{out.name}/{s['name']}-reaudit.json" in at)
    check("ROUND.md exists", (out / "ROUND.md").exists())


def test_out_guards():
    repo = make_repo("guards")
    before = tree(repo / "Knowledge")
    inside = repo / "Knowledge" / "round-here"
    code, text, _wl = run_round(repo, inside)
    check("--out inside Knowledge/ is refused with exit 2 and nothing is created",
          code == 2 and not inside.exists() and tree(repo / "Knowledge") == before, (code, text[-300:]))
    out = SCRATCH / "out-guards"
    code, _t, _wl = run_round(repo, out)
    first = (out / "worklist.json").read_bytes() if (out / "worklist.json").exists() else b""
    code2, text2, _wl = run_round(repo, out)
    check("a folder that already holds a round is refused (exit 2) and left as it was",
          code == 0 and code2 == 2 and (out / "worklist.json").read_bytes() == first, (code, code2, text2[-300:]))
    code, text, _wl = run_round(repo, SCRATCH / "out-neg", "--slices", "-1")
    check("--slices below 0 is a usage error", code == 2, (code, text[-200:]))


def test_no_work():
    repo = make_repo("clean")
    for p in (repo / "Knowledge/data/cards").glob("*.json"):
        if p.stem != "rule-clean":
            p.unlink()
    (repo / "Knowledge/data/issues.json").write_text(json.dumps({"issues": []}), encoding="utf-8")
    ex = json.loads((repo / "Knowledge/data/exclusions.json").read_text(encoding="utf-8"))
    ex["exclusions"] += [{"path": "Core/runtime.md", "locator": x, "reason": "fixture"}
                         for x in ("Stable Runtime Core", "New section")]
    ex["exclusions"] += [{"path": "BENCHMARKS.md", "locator": "The nulls", "reason": "fixture"}]
    (repo / "Knowledge/data/exclusions.json").write_text(json.dumps(ex), encoding="utf-8")
    K.build(K.Knowledge(repo))
    code, text, wl = run_round(repo, SCRATCH / "out-clean")
    check("a clean layer: exit 0, no cards, no slices, and the output says so",
          code == 0 and wl.get("cards") == {} and wl.get("slices") == [] and "no card work" in text.lower(),
          (code, text[-400:], wl.get("cards")))


def test_symbol_keywords_unit():
    old = K.source_symbols("awbp/tool.py", TOOL_PY)
    new = K.source_symbols("awbp/tool.py", TOOL_PY_CHANGED)
    words = K.changed_keywords("awbp/tool.py", old, new)
    check("unit: changed .py symbol and added flag are keywords, generic names are not",
          "run_probe" in words and "--archive-anyway" in words and "main" not in words
          and "unchanged_helper" not in words, words)
    gone = K.changed_keywords("awbp/tool.py", old, None)
    check("unit: a deleted file contributes its name and its symbols",
          "tool.py" in gone and "run_probe" in gone and "EXIT_CODES" in gone, gone)
    same = K.changed_keywords("awbp/tool.py", old, K.source_symbols("awbp/tool.py", TOOL_PY.replace("\n", "\r\n")))
    check("unit: line endings alone change nothing", same == [], same)


def test_cli_routes_and_docs():
    done = subprocess.run([sys.executable, "-B", str(AWBP / "awbp.py"), "knowledge", "round", "--help"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("awbp.py knowledge round --help exits 0 and shows --since, --slices, --out, --keywords",
          done.returncode == 0 and all(x in done.stdout for x in ("--since", "--slices", "--out", "--keywords")),
          (done.returncode, done.stdout[-400:], done.stderr[-300:]))
    done = subprocess.run([sys.executable, "-B", str(AWBP / "knowledge.py"), "--help"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("knowledge --help lists round", any(line.split()[:1] == ["round"] for line in done.stdout.splitlines()),
          done.stdout[-500:])
    authoring = ROOT / "Knowledge" / "AUTHORING.md"
    text = authoring.read_text(encoding="utf-8") if authoring.exists() else ""
    check("Knowledge/AUTHORING.md exists", bool(text))
    for cid_, title, _how in K.CARD_CHECKLIST:
        check(f"AUTHORING.md carries checklist {cid_} with the briefs' title", f"{cid_}. {title}" in text)
    for code_ in K.HINT_RULES:
        check(f"AUTHORING.md explains hint {code_}", f"{code_} " in text or f"{code_}:" in text)
    for word in ("candidate", "current", "superseded_by", "withdrawn", "never delete", "issues.json",
                 "knowledge round", "re-audit"):
        check(f"AUTHORING.md covers {word!r}", word.lower() in text.lower())
    check("Knowledge/README.md links AUTHORING.md", "AUTHORING.md" in (ROOT / "Knowledge/README.md").read_text(encoding="utf-8"))
    check("CONTRIBUTING.md links Knowledge/AUTHORING.md",
          "Knowledge/AUTHORING.md" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8"))
    check("the weekly hygiene command runs the round as its card step",
          "knowledge round" in (ROOT / "Claude/commands/weekly-hygiene.md").read_text(encoding="utf-8"))


def main() -> int:
    tests = [test_round_writes_the_work_list_and_groups_every_check_line, test_lead_only_lines, test_hints,
             test_keywords_given, test_snapshot_since, test_git_since, test_slices, test_cli_slices_and_briefs,
             test_out_guards, test_no_work, test_symbol_keywords_unit, test_cli_routes_and_docs]
    for t in tests:
        try:
            t()
        except Exception as exc:  # a crash is a failure of that test, not of the run
            check(f"{t.__name__} ran without crashing", False, f"{type(exc).__name__}: {exc}")
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
