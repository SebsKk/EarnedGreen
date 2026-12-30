"""Blocking evaluations for release 0.7.2, on two scratch copies of the repository (the 0.7.1 approach).

    python -B promotion/release_evals.py --base <copy> --payload <copy> --battery <dir>

<base> and <payload> are two copies of the whole repository taken at the same moment (without .git and
the sealed and graded sets); the payload has been applied to <payload> only (apply_payload.py). <battery>
holds run_verify.py's outputs for both copies (labels base and payload): every awbp suite through the
copy's own run_all.py, the Evals, tools/doctor.ps1 and awbp knowledge check. Every child process runs
sandboxed (sandbox.env_for, B4_SCRATCH). Writes evidence/promotion-evals.json; never touches the live
repository.

Every wording case runs one predicate of what the code does (says_measured_rule) on the corrected text
AND on the old text: the case passes only when the new text passes and the old text fails, so each case
is seen failing on the old wording in the same run.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
C = HERE.parent
REL = "0.7.2"
CANDIDATE = C.name
sys.path.insert(0, str(HERE))
import build_payload as bp  # noqa: E402  (importing it builds nothing)
import sandbox  # noqa: E402

CASES: list[dict] = []
MEASURED: dict = {}
FORBIDDEN = (".git", ".claude/commands", "Research/candidate-packages", "Runtime/releases")
HEADLINE = "ONE WORDING CORRECTION AND ONE SOURCED PRACTICE; NO NEW STABLE MECHANISM AND NO CODE CHANGE"
MACHINE_PATH = re.compile(r"[A-Za-z]:[\\/]|\\\\|/Users/|/home/|/mnt/[a-z]/|AppData|scratchpad", re.I)
NOTES_TEXT = bp.read_notes()
NAMED_TESTS = ["awbp/tests/test_org_cli_finish.py", "awbp/tests/test_org_harness_gate_change.py"]


def case(cid: str, passed: bool, evidence: str, blocking: bool = True) -> None:
    CASES.append({"candidate": CANDIDATE, "id": cid, "verdict": "PASS" if passed else "FAIL",
                  "blocking": blocking, "evidence": evidence})


def js(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest().upper() if p.is_file() else None


def eol(raw: bytes) -> str:
    if b"\r\n" in raw:
        rest = raw.replace(b"\r\n", b"")
        return "mixed" if (b"\n" in rest or b"\r" in rest) else "CRLF"
    return "LF" if b"\n" in raw and b"\r" not in raw else "mixed"


def run(cmd, cwd, key, timeout=900):
    p = subprocess.run(cmd, cwd=cwd, env=sandbox.env_for(key), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr


def function_source(src: str, name: str) -> str:
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(src, node) or ""
    return ""


def norm(text: str) -> str:
    return " ".join(text.replace("`", "").split()).lower()


def says_measured_rule(text: str) -> list[str]:
    """What the code does (gate_change_known_nonempty): a PASS finishes a task only on a change the gate
    MEASURED as not empty, and a lite task (no snapshot) is never finished by its PASS. [] when the text
    says all of it, else what it misses."""
    t = norm(text)
    missing = []
    if not re.search(r"measured[^.;]{0,80}not empty|measured as not empty", t):
        missing.append("the gate must have MEASURED the change as not empty")
    if "lite" not in t:
        missing.append("names the lite task")
    if not re.search(r"never (ends|finishes)", t):
        missing.append("says a lite PASS never ends or finishes the task")
    return missing


def item(notes: str, start: str, end: str) -> str:
    i = notes.find(start)
    j = notes.find(end, i + len(start)) if i >= 0 else -1
    return notes[i:j] if i >= 0 and j > i else ""


# ---------------------------------------------------------------- the payload itself

def check_payload_files(base: Path, payload: Path) -> None:
    bad, styles = [], {}
    pdir = HERE / "payload"
    files = sorted(f for f in pdir.rglob("*") if f.is_file())
    rels = [f.relative_to(pdir).as_posix() for f in files]
    if sorted(rels) != sorted(bp.TARGETS):
        bad.append(f"payload files differ from the targets: {sorted(set(rels) ^ set(bp.TARGETS))}")
    for rel in rels:
        if any(rel == p or rel.startswith(p + "/") for p in FORBIDDEN):
            bad.append(f"{rel}: a target promote-candidate forbids")
    pm_path = HERE / "manifest.json"
    pm = js(pm_path) if pm_path.exists() else None
    if pm is None:
        bad.append("no promotion manifest")
    else:
        if sorted(x["target"] for x in pm["files"]) != sorted(rels):
            bad.append("the promotion manifest does not list exactly the payload files")
        if pm.get("stable_manifest_before_sha256") != sha(base / bp.MANIFEST):
            bad.append("stable_manifest_before_sha256 is not the base copy's manifest")
        for x in pm["files"]:
            want_before = sha(base / x["target"])
            if x["before_sha256"] != want_before:
                bad.append(f"{x['target']}: before_sha256 {x['before_sha256']} but the base copy has {want_before}")
            if x["source"] != f"promotion/payload/{x['target']}" or (
                    (pdir / x["target"]).is_file() and x["after_sha256"] != sha(pdir / x["target"])):
                bad.append(f"{x['target']}: source or after_sha256 does not match the payload file")
    new = [r for r in rels if not (base / r).exists()]
    for f, rel in zip(files, rels):
        raw = f.read_bytes()
        style = eol(raw)
        styles[style] = styles.get(style, 0) + 1
        live = eol((base / rel).read_bytes()) if (base / rel).exists() else "CRLF"
        if raw.startswith(b"\xef\xbb\xbf") or style != live:
            bad.append(f"{rel}: BOM or line endings ({style}, expected {live})")
        try:
            raw.decode("utf-8")
            if rel.endswith(".json"):
                json.loads(raw.decode("utf-8"))
        except ValueError as ex:
            bad.append(f"{rel}: {ex}")
        if sha(f) != sha(payload / rel):
            bad.append(f"{rel}: not applied to the payload copy")
    if new != [bp.notes_path(REL)]:
        bad.append(f"new files {new}, expected only {bp.notes_path(REL)}")
    MEASURED["payload_files"] = len(rels)
    case("EV-PAYLOAD-FILES", not bad,
         f"{len(rels)} payload files, exactly build_payload.TARGETS ({', '.join(bp.TARGETS)}); the only new file is "
         f"{bp.notes_path(REL)} (before_sha256 null); none under a forbidden prefix; UTF-8 without BOM, line endings "
         f"as the live files ({styles}); JSON parses; each applied byte for byte to the payload copy; the promotion "
         "manifest's before hashes and stable_manifest_before_sha256 are the base copy's (the payload applies to "
         "the current Stable)" + (f"; problems: {bad}" if bad else ""))


def check_manifest_shape(base: Path, payload: Path) -> None:
    raw_live, raw_new = (base / bp.MANIFEST).read_bytes(), (payload / bp.MANIFEST).read_bytes()
    live, new = json.loads(raw_live.decode("utf-8")), json.loads(raw_new.decode("utf-8"))
    bad = []
    if list(new) != list(live):
        bad.append("key order or key set changed")
    changed = sorted(k for k in new if json.dumps(new.get(k), ensure_ascii=False) != json.dumps(live.get(k), ensure_ascii=False))
    if changed != ["promoted_at", "promoted_by", "release", "release_notes"]:
        bad.append(f"changed keys {changed}")
    if new.get("release") != REL or REL not in str(new.get("promoted_at")) or REL not in str(new.get("promoted_by")):
        bad.append("release fields do not name 0.7.2")
    rn, rl = new.get("release_notes") or {}, live.get("release_notes") or {}
    if list(rn.items()) != [(REL, bp.notes_path(REL))] + list(rl.items()):
        bad.append(f"release_notes is not 0.7.2 then the live map unchanged: {list(rn)}")
    p = payload / bp.notes_path(REL)
    if not p.is_file() or p.read_bytes() != f"# Release {REL}\r\n\r\n{NOTES_TEXT}\r\n".encode("utf-8"):
        bad.append("the 0.7.2 notes file is not '# Release 0.7.2', a blank line and the package's notes text")
    for ver, path in rl.items():
        if sha(base / path) != sha(payload / path):
            bad.append(f"{path}: an older release's notes changed (history is not rewritten)")
    if bp.dump(new) != raw_new:
        bad.append("the payload manifest is not in the live file's serialisation (indent 2, CRLF)")
    MEASURED["manifest_bytes"] = (len(raw_live), len(raw_new))
    case("EV-MANIFEST-SHAPE", not bad,
         f"payload manifest {len(raw_new):,} bytes (live {len(raw_live):,}): same keys in the same order; only "
         "release, promoted_at, promoted_by and release_notes differ; release_notes is 0.7.2 first, then the live "
         f"map unchanged; the 0.7.2 file holds the notes; the {len(rl)} older notes files, 0.7.1.md included, are "
         "byte-identical on both copies; live serialisation kept" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- the corrected texts

def live_section(text: str) -> str:
    i = text.find("A task stops being live when")
    j = text.find("The next `awbp task`", i)
    return text[i:j] if i >= 0 and j > i else ""


def check_start_here(base: Path, payload: Path) -> None:
    old, new = (base / bp.START).read_text(encoding="utf-8"), (payload / bp.START).read_text(encoding="utf-8")
    bad = []
    ops = [op for op in difflib.SequenceMatcher(a=old.splitlines(), b=new.splitlines(), autojunk=False).get_opcodes()
           if op[0] != "equal"]
    want_old, want_new = bp.STEP2_OLD.rstrip("\n").split("\n"), bp.STEP2_NEW.rstrip("\n").split("\n")
    if len(ops) != 1 or ops[0][0] != "replace" or old.splitlines()[ops[0][1]:ops[0][2]] != want_old \
            or new.splitlines()[ops[0][3]:ops[0][4]] != want_new:
        bad.append(f"START-HERE differs in more than the step 2 bullet: {ops}")
    step2 = new.split("## 2.")[1].split("## 3.")[0] if "## 2." in new else ""
    if bp.STEP2_NEW not in step2:
        bad.append("the corrected bullet is not in step 2")
    new_miss, old_miss = says_measured_rule(live_section(new)), says_measured_rule(live_section(old))
    if new_miss:
        bad.append(f"the corrected list misses: {new_miss}")
    if not old_miss:
        bad.append("the predicate does not fail on the old wording")
    if "task --finish" not in live_section(new):
        bad.append("the list does not say how a lite task ends (task --finish)")
    step6_line = "awbp command ran after it. A lite PASS never finishes it, because nothing measured the change:"
    if step6_line not in new or step6_line not in old:
        bad.append("step 6's existing statement is not kept")
    long = [ln for ln in want_new if len(ln) > 100]
    if long:
        bad.append(f"lines over 100 characters: {long}")
    case("EV-START-HERE-WORDING", not bad,
         "START-HERE.md differs from the base copy in exactly one block, the step 2 bullet on the gate PASS (1 line "
         f"to {len(want_new)}); the 'stops being live' list passes says_measured_rule (measured as not empty, lite, "
         f"never ends) and names task --finish; on the base copy's old wording the same predicate FAILS ({old_miss}); "
         "step 6's lite sentence unchanged" + (f"; problems: {bad}" if bad else ""))


def check_notes_correction(base: Path, payload: Path) -> None:
    bad = []
    old071 = (payload / bp.notes_path("0.7.1")).read_text(encoding="utf-8")
    old_item = item(old071, "(3) CLARIFICATION (j)", "NOT CLAIMED")
    new_item = item(NOTES_TEXT, "(1) CORRECTION OF RELEASE 0.7.1 ITEM (3)", "(2) START-HERE STEP 2")
    if not old_item or "pre-submit gate PASS on a change after the task's last activity" not in old_item:
        bad.append("0.7.1 item (3) not found with the corrected phrase")
    new_miss, old_miss = says_measured_rule(new_item), says_measured_rule(old_item)
    if new_miss:
        bad.append(f"the 0.7.2 correction misses: {new_miss}")
    if not old_miss:
        bad.append("the predicate does not fail on 0.7.1 item (3)")
    for needle in ("gate_change_known_nonempty", "_gate_passed", "change_unmeasured", "_unfinishing_pass",
                   "awbp task --finish", "AWBP_TASK_IDLE_HOURS", "size cap", "neither field",
                   "test_gate_pass_needs_a_change", "G7"):
        if needle not in new_item:
            bad.append(f"item (1) does not say {needle!r}")
    for t in NAMED_TESTS:
        if t not in new_item or not (payload / t).is_file():
            bad.append(f"{t}: not named or not in the payload copy")
    two = item(NOTES_TEXT, "(2) START-HERE STEP 2", "NOT CLAIMED")
    if says_measured_rule(two) or "_answer_for_live_task" not in two or "README.md" not in two:
        bad.append("item (2) does not state the step 2 correction and name the non-Stable texts")
    case("EV-NOTES-CORRECTION", not bad,
         "0.7.2 item (1) passes says_measured_rule and names gate_change_known_nonempty, _gate_passed, "
         "change_unmeasured, _unfinishing_pass, the size cap, the field-less older gate, task --finish, the idle "
         f"limit and both named tests; 0.7.1 item (3) FAILS the same predicate ({old_miss}); item (2) states the "
         "step 2 correction and names the docstring and README.md as non-Stable" + (f"; problems: {bad}" if bad else ""))


def check_nonstable(base: Path, payload: Path) -> None:
    edits = js(HERE / "nonstable-edits.json")["edits"]
    bad, rows = [], []
    for e in edits:
        target = payload / e["file"]
        text = target.read_text(encoding="utf-8")
        n = text.count(e["old"])
        new_miss, old_miss = says_measured_rule(e["new"]), says_measured_rule(e["old"])
        rows.append(f"{e['file']} ({e['where']}): old found {n} time(s), old fails ({len(old_miss)} missing), "
                    f"new {'passes' if not new_miss else 'fails ' + str(new_miss)}")
        if n != 1 or new_miss or not old_miss:
            bad.append(rows[-1])
        if e["file"].endswith(".py"):
            patched = text.replace(e["old"], e["new"])
            try:
                ast.parse(patched)
            except SyntaxError as ex:
                bad.append(f"{e['file']}: the edit does not parse: {ex}")
            doc = ast.get_docstring(next(n for n in ast.walk(ast.parse(patched))
                                         if isinstance(n, ast.FunctionDef) and n.name == "_answer_for_live_task")) or ""
            for keep in ("task --finish", "abandoned", "refresh its activity time", "card round 5 re-audit"):
                if keep not in " ".join(doc.split()):
                    bad.append(f"the new docstring drops {keep!r}")
            if "def _answer_for_live_task" not in patched:
                bad.append("the function is gone after the edit")
    case("EV-NONSTABLE-PROPOSALS", not bad,
         "promotion/nonstable-edits.json, the lead's edits outside Stable (not applied here): " + "; ".join(rows) +
         "; the awbp.py edit parses and keeps the docstring's other facts" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- what the code does

def check_code_facts(base: Path, payload: Path) -> None:
    bad = []
    awbp = (payload / "awbp/awbp.py").read_text(encoding="utf-8")
    gate = (payload / "awbp/pre_submit_gate.py").read_text(encoding="utf-8")
    prep = (payload / "awbp/prepare_context.py").read_text(encoding="utf-8")
    g = function_source(awbp, "gate_change_known_nonempty")
    if 'return change.get("empty") is not True' not in g or 'return not result.get("change_unmeasured")' not in g:
        bad.append("gate_change_known_nonempty: not 'change.empty is not True', else 'not change_unmeasured'")
    gp = function_source(awbp, "_gate_passed")
    if "if not gate_change_known_nonempty(result):\n        return False" not in gp:
        bad.append("_gate_passed does not refuse a PASS whose change is not known non-empty")
    pt = function_source(awbp, "previous_task")
    if "_gate_passed(context, lock, entries, last)" not in pt or "_unfinishing_pass(context, entries)" not in pt:
        bad.append("previous_task does not use _gate_passed and _unfinishing_pass")
    up = function_source(awbp, "_unfinishing_pass")
    if "does not finish it" not in up or "change_unmeasured" not in up:
        bad.append("_unfinishing_pass does not say why the PASS did not finish the task")
    ch = function_source(gate, "_change")
    if '"baseline-record.json").is_file()' not in ch or "no baseline snapshot" not in ch \
            or "baseline_dir is None" not in ch:
        bad.append("pre_submit_gate._change does not report unmeasured without a snapshot or with a skipped one")
    if 'extra["change_unmeasured"] = unmeasured' not in gate:
        bad.append("the gate result does not carry change_unmeasured in place of change")
    fz = function_source(prep, "_freeze_check_suite")
    if "if not shape.loop:\n        return None" not in fz or "snapshot_baseline(" not in fz:
        bad.append("prepare_context._freeze_check_suite does not snapshot only when the mode has a loop")
    modes = js(payload / "Runtime/adaptive-modes.json")
    lite = next(m for m in modes["modes"] if m["id"] == "lite")
    if "verification-loop" in lite["capabilities"]:
        bad.append("the lite mode has a verification loop")
    case("EV-CODE-FACTS", not bad,
         "on the payload copy: gate_change_known_nonempty counts a PASS only when change.empty is not true, or, with "
         "no change, when change_unmeasured is absent; _gate_passed refuses otherwise; previous_task uses it and "
         "_unfinishing_pass for the reason; pre_submit_gate._change reports unmeasured with no baseline-record.json "
         "or a skipped snapshot, and the result then carries change_unmeasured; prepare_context snapshots only when "
         "the mode has a verification loop, and lite has none (Runtime/adaptive-modes.json)"
         + (f"; problems: {bad}" if bad else ""))


def check_named_tests(base: Path, payload: Path) -> None:
    rows, bad = [], []
    for t in NAMED_TESTS:
        code, so, se = run([sys.executable, "-B", t], payload, "nt" + str(len(rows)))
        m = re.findall(r"(\d+)\s+passed,\s+(\d+)\s+failed", so)
        row = f"{t}: exit {code}, " + (f"{m[-1][0]} passed, {m[-1][1]} failed" if m else "no summary")
        rows.append(row)
        if code != 0 or not m or m[-1][1] != "0":
            bad.append(row + " " + (so + se)[-500:])
    MEASURED["named_tests"] = rows
    case("EV-NAMED-TESTS", not bad, "sandboxed on the payload copy: " + "; ".join(rows)
         + (f"; problems: {bad}" if bad else ""))


def check_lite_probe(base: Path, payload: Path) -> None:
    import probe_lite_pass as probe
    try:
        r = probe.probe(payload, "lp")
        problems = probe.judge(r)
    except (Exception, SystemExit) as ex:
        r, problems = {}, [f"probe crashed: {ex!r}"]
    MEASURED["lite_probe"] = {k: (v if k != "code_root" else "<scratch>/payload") for k, v in r.items()
                              if k != "steps"}
    g = r.get("gate", {})
    case("EV-LITE-PROBE", not problems,
         f"promotion/probe_lite_pass.py on the payload copy (sandboxed): '{probe.TASK}' routed {r.get('mode')}, no "
         f"baseline-record.json; README fixed and the lite evidence recorded with the evidence command; the gate "
         f"exit {g.get('exit')} {g.get('verdict')}, no change field, change_unmeasured set; task.lock not finished; "
         f"awbp status says {r.get('status_says')}; a second awbp task exit {r.get('second_task_exit')} (still live); "
         f"task --finish exit {r.get('finish_exit')}, then finished" + (f"; problems: {problems}" if problems else ""))


# ---------------------------------------------------------------- the notes text

def check_notes_text(base: Path, payload: Path) -> None:
    t = NOTES_TEXT
    bad = []
    if any(ord(c) > 127 for c in t):
        bad.append("not ASCII")
    if "—" in t or "–" in t or " -- " in t or re.search(r"\s-\s", t):
        bad.append("a dash used as punctuation")
    if not t.startswith(HEADLINE + "."):
        bad.append("headline")
    if "NOT CLAIMED: any correctness lift" not in t:
        bad.append("no NOT CLAIMED line")
    for n, nxt in (("(1) ", "(2) "), ("(2) ", "(3) "), ("(3) ", "(4) "), ("(4) ", "(5) "), ("(5) ", "NOT CLAIMED")):
        seg = item(t, n, nxt)
        if "What changed" not in seg or "Why" not in seg:
            bad.append(f"item {n.strip()} does not say what changed and why")
    if MACHINE_PATH.search(t):
        bad.append(f"a machine path: {MACHINE_PATH.search(t).group(0)!r}")
    if "\n" in t or "\r" in t:
        bad.append("more than one paragraph")
    case("EV-NOTES-TEXT", not bad,
         f"the {REL} notes ({len(t):,} characters): ASCII, one paragraph, no dash as punctuation, the headline, items "
         "(1) to (5) each with what changed and why, NOT CLAIMED, no machine path" + (f"; problems: {bad}" if bad else ""))


def check_step_plan(base: Path, payload: Path) -> None:
    """Items (3) to (5): each Core file gains only the approved text, every quote of the post is short and present,
    the source line names the post and says it reports no measured result, the registry gains exactly one valid
    entry, and the router still finds the module."""
    import step_plan_texts as sp
    bad = []
    b = (base / bp.HANDOFF).read_text(encoding="utf-8").replace("\r\n", "\n")
    n = (payload / bp.HANDOFF).read_text(encoding="utf-8").replace("\r\n", "\n")
    if n != b.rstrip("\n") + "\n" + sp.HANDOFF_SECTION:
        bad.append("session-handoff.md is not the live text plus exactly the new section")
    sec = sp.HANDOFF_SECTION
    for q in sp.QUOTES:
        if len(q.split()) >= 15:
            bad.append(f"quote of {len(q.split())} words: {q!r}")
        if f'"{q}"' not in sec:
            bad.append(f"quote missing from the section: {q!r}")
    for need in (sp.SOURCE_URL, sp.SOURCE_TITLE, "on 2026-10-02", "reports no measured result", "not from a measurement"):
        if need not in sec:
            bad.append(f"the section does not say {need!r}")
    if "\u2014" in sec or "\u2013" in sec or " -- " in sec:
        bad.append("a dash used as punctuation in the section")
    if MACHINE_PATH.search(re.sub(r"https?://\S+", "", sec)):
        bad.append("a machine path in the section")
    bw = (base / bp.WORKSTREAM).read_text(encoding="utf-8").splitlines()
    nw = (payload / bp.WORKSTREAM).read_text(encoding="utf-8").splitlines()
    added = [ln[1:] for ln in difflib.ndiff(bw, nw) if ln.startswith("+ ")]
    removed = [ln for ln in difflib.ndiff(bw, nw) if ln.startswith("- ")]
    if removed or len(added) != 1 or "what would reopen it" not in added[0]:
        bad.append(f"workstream-logging.md: expected one added decision bullet, got +{len(added)} -{len(removed)}")
    br = (base / bp.REGISTRY).read_text(encoding="utf-8").splitlines()
    nr = (payload / bp.REGISTRY).read_text(encoding="utf-8").splitlines()
    changed = [i for i, (x, y) in enumerate(zip(br, nr)) if x != y]
    breg = json.loads((base / bp.REGISTRY).read_text(encoding="utf-8"))
    reg = json.loads((payload / bp.REGISTRY).read_text(encoding="utf-8"))
    ids = [x.get("id") for x in reg["sources"]]
    urls = [x.get("url") for x in reg["sources"]]
    old = next((x for x in breg["sources"] if x.get("id") == sp.SOURCE_ID), None)
    entry = next((x for x in reg["sources"] if x.get("id") == sp.SOURCE_ID), None)
    if len(br) != len(nr) or len(changed) != 1:
        bad.append(f"registry: expected exactly one changed line, got {len(changed)} (lines {len(br)} -> {len(nr)})")
    if len(ids) != len(set(ids)) or len(urls) != len(set(urls)):
        bad.append("registry: a duplicate id or url")
    if old is None or entry is None or set(entry) != set(old) or entry.get("url") != sp.SOURCE_URL \
            or entry.get("last_checked") != "2026-10-02" or not entry.get("notes", "").startswith(old.get("notes", "")):
        bad.append(f"registry: the existing entry is not updated in place as intended: {entry}")
    for cat in ("Router/catalog/modules.json", "Router/catalog/adaptive-modules.json"):
        if bp.HANDOFF not in (payload / cat).read_text(encoding="utf-8"):
            bad.append(f"{cat} no longer names {bp.HANDOFF}")
    case("EV-STEP-PLAN", not bad,
         f"session-handoff.md is the live text plus the Living step plan section ({len(sec):,} characters), which "
         f"names the post, its date checked and that it reports no measured result, with {len(sp.QUOTES)} quotes "
         "each under 15 words and present verbatim (rechecked against the live page on 2026-10-02); "
         "workstream-logging.md gains one decision bullet and nothing else; the registry's existing entry for the "
         f"post ({sp.SOURCE_ID}) is updated in place (checked date, topics, a note appended) and nothing else changes, "
         "ids and urls unique; both router catalogs still name the module"
         + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- the battery (run_verify.py)

def kproblems(dirp: Path, label: str):
    raw = (dirp / f"{label}-knowledge-check.txt").read_text(encoding="utf-8")
    m = re.match(r"exit=(\S+)", raw)
    lines = [ln.strip() for ln in raw.split("--- stderr ---")[0].splitlines()[1:]
             if ln.strip().startswith(("FAIL ", "uncovered", "DRIFT ", "WARN "))]
    return (m.group(1) if m else "?"), lines, raw


STALE = re.compile(r"FAIL (\S+): claims\[(\d+)\]: source section changed since it was reviewed")
# After promotion the lead rebuilds the index (the release changed) and covers the new notes and the new Core
# section with a card; until then knowledge check lists exactly these lines, and nothing else is expected.
AFTER_PROMOTION = (re.compile(r"FAIL index\.json was built for another release; run build"),
                   re.compile(r"FAIL generated file out of date: Knowledge/(INDEX\.md|MENU\.md|index\.json); run build"),
                   re.compile(r"FAIL uncovered: Core/knowledge-modules/session-handoff\.md > Living step plan"))


def after_promotion(line: str) -> bool:
    return any(rx.match(line) for rx in AFTER_PROMOTION)


def step2_stale(payload: Path, line: str) -> str | None:
    """None when a 'source section changed' line is the expected one: the claim cites START-HERE.md
    '2. Start the task' (the section this payload edits) and its quote is still in the new section, so a
    re-read and ack is all it needs. Otherwise why not."""
    m = STALE.match(line)
    if not m:
        return "not a section-changed line"
    try:
        card = js(payload / "Knowledge/data/cards" / f"{m.group(1)}.json")
        source = card["claims"][int(m.group(2))]["source"]
    except (OSError, ValueError, KeyError, IndexError) as ex:
        return f"claim not found: {ex!r}"
    if source.get("path") == bp.MANIFEST and source.get("locator") in ("release", "promoted_at", "promoted_by"):
        section = str(js(payload / bp.MANIFEST).get(source["locator"], ""))   # a release field every release changes
    elif source.get("path") in (bp.HANDOFF, bp.WORKSTREAM):
        section = (payload / source["path"]).read_text(encoding="utf-8")   # the file gains text; nothing is removed
    elif source.get("path") == bp.START and source.get("locator") == "2. Start the task":
        text = (payload / bp.START).read_text(encoding="utf-8")
        section = text.split("## 2. Start the task")[1].split("\n## ")[0] if "## 2. Start the task" in text else ""
    else:
        return f"cites {source.get('path')} > {source.get('locator')}"
    if " ".join(str(source.get("quote", "")).split()) not in " ".join(section.split()):
        return "its quote is no longer in the cited section"
    return None


def check_knowledge(dirp: Path, payload: Path) -> None:
    bad = []
    eb, lb, rawb = kproblems(dirp, "base")
    ep, lp, rawp = kproblems(dirp, "payload")
    for label, e, raw in (("base", eb, rawb), ("payload", ep, rawp)):
        if e not in ("0", "1") or "Traceback" in raw:
            bad.append(f"{label}: knowledge check did not run to a verdict (exit {e})")
    new = [ln for ln in lp if ln not in set(lb)]
    gone = [ln for ln in lb if ln not in set(lp)]
    expected = [ln for ln in new if ("uncovered" in ln and bp.notes_path(REL) in ln) or after_promotion(ln)]
    stale = [ln for ln in new if ln not in expected and step2_stale(payload, ln) is None]
    other = [f"{ln} ({step2_stale(payload, ln)})" for ln in new if ln not in expected and ln not in stale]
    cards = sorted({STALE.match(ln).group(1) for ln in stale})
    MEASURED["knowledge"] = {"base_exit": eb, "payload_exit": ep, "new": new, "gone": gone,
                             "step2_claims_to_ack": len(stale), "step2_cards_to_ack": cards}
    (C / "evidence" / "knowledge-check-diff.json").write_text(json.dumps(MEASURED["knowledge"], indent=1) + "\n",
                                                             encoding="utf-8")
    if other:
        bad.append(f"new problems other than the uncovered 0.7.2 notes and the expected re-reads: {other}")
    case("EV-KNOWLEDGE", not bad,
         f"python -B awbp/awbp.py knowledge check on both copies (base exit {eb}, payload exit {ep}); new lines on the "
         f"payload copy: {len(new)}: {len(expected)} expected until the after-promotion steps (the uncovered 0.7.2 notes "
         f"and Living step plan section, the index rebuild for the new release), and {len(stale)} claims in "
         f"{len(cards)} cards citing START-HERE.md > 2. Start the task, a manifest release field, session-handoff.md or "
         f"workstream-logging.md, whose section "
         f"hash changed and whose quotes are all still in the new section (re-read and ack after promotion: {', '.join(cards)}); lines gone: "
         f"{len(gone)}; list in evidence/knowledge-check-diff.json" + (f"; problems: {bad}" if bad else ""))


def check_battery(dirp: Path) -> None:
    b, p = js(dirp / "base-awbp-suites.json"), js(dirp / "payload-awbp-suites.json")
    per = {k: (v.get("status"), v["exit"], v["passed"], v["failed"]) for k, v in b["results"].items()}
    per_p = {k: (v.get("status"), v["exit"], v["passed"], v["failed"]) for k, v in p["results"].items()}
    changed = {k: (per.get(k), per_p.get(k)) for k in set(per) | set(per_p) if per.get(k) != per_p.get(k)}
    MEASURED["suites"] = {"base": (len(b["green"]), b["suites"], b["checks_passed"], b["checks_failed"], b["red"]),
                          "payload": (len(p["green"]), p["suites"], p["checks_passed"], p["checks_failed"], p["red"])}
    # A suite that differs counts as flaky, not as the payload's, only when the recorded sandboxed re-runs
    # (promotion/rerun_suite.py -> evidence/suite-reruns.jsonl) show it passing on the payload copy AND failing
    # the same way on the base copy, which this payload cannot have caused.
    reruns_path = C / "evidence" / "suite-reruns.jsonl"
    reruns = [json.loads(ln) for ln in reruns_path.read_text(encoding="utf-8").splitlines() if ln.strip()] \
        if reruns_path.exists() else []
    flaky, unexplained, gated = {}, {}, {}
    kn = MEASURED.get("knowledge", {})
    knowledge_expected = bool(kn) and not [ln for ln in kn.get("new", []) if not (
        ("uncovered" in ln and bp.notes_path(REL) in ln) or after_promotion(ln) or STALE.match(ln))]
    for k, (vb, vp) in changed.items():
        rb = [r for r in reruns if r["suite"] == k and r["copy"] == "base"]
        rp = [r for r in reruns if r["suite"] == k and r["copy"] == "payload"]
        first_fail = next((ln for ln in (p["results"].get(k, {}).get("tail") or "").splitlines()
                           if ln.strip().startswith("FAIL")), "")
        name = first_fail.strip()[:60]
        base_same = any(r["exit"] != 0 and any(f[:60] == name for f in r["fails"]) for r in rb)
        payload_passes = any(r["exit"] == 0 for r in rp)
        tail = (p["results"].get(k, {}).get("tail") or "")
        source = HERE.parents[3] / "awbp" / "tests" / k      # the suite's own skip rule, read from its source
        skips_on_knowledge = source.is_file() and "knowledge check has problems right now" in source.read_text(
            encoding="utf-8")
        if vp and vp[0] == "SKIP" and vb and vb[0] == "PASS" and skips_on_knowledge and knowledge_expected:
            gated[k] = (vb, vp)
            continue
        if name and base_same and payload_passes and vp and vp[0] == "FAIL":
            flaky[k] = {"battery": (vb, vp), "failing_check": name, "base_reruns": [r["summary"] for r in rb],
                        "payload_reruns": [r["summary"] for r in rp]}
        else:
            unexplained[k] = (vb, vp)
    MEASURED["suites"]["flaky"] = flaky
    MEASURED["suites"]["knowledge_gated"] = gated
    case("EV-AWBP-SUITES", not unexplained and p["suites"] == b["suites"],
         f"every awbp/tests suite on both copies through the copy's own run_all.py: base {len(b['green'])}/{b['suites']} "
         f"green ({b['checks_passed']} checks passed, {b['checks_failed']} failed), payload {len(p['green'])}/"
         f"{p['suites']} ({p['checks_passed']} passed, {p['checks_failed']} failed); red on both copies (not this "
         f"payload's): {sorted(set(p['red']) & set(b['red']))}; every other suite identical in status and counts"
         + (f"; differing but flaky (the same check fails in a sandboxed re-run of the BASE copy and the payload "
            f"copy passes its re-runs, evidence/suite-reruns.jsonl): {flaky}" if flaky else "")
         + (f"; skipped on the payload copy only because its knowledge check lists the expected re-reads "
            f"(EV-KNOWLEDGE; they pass once the claims are acked after promotion): {gated}" if gated else "")
         + (f"; unexplained differences: {unexplained}" if unexplained else ""))
    rows, ok = [], True
    for name in ("run-evals", "run-model-routing", "test-runtime-controls", "test-security-hooks",
                 "check-platform-portability"):
        rb, rp = js(dirp / f"base-{name}.json"), js(dirp / f"payload-{name}.json")
        good = rp["failed"] == rb["failed"] and rp["passed"] == rb["passed"]
        ok &= good
        rows.append(f"{name} {rp['passed']}/{rp['passed'] + rp['failed']} (base {rb['passed']}/{rb['passed'] + rb['failed']})")
    MEASURED["evals"] = rows
    case("EV-EVALS", ok, "Evals, payload copy then base in brackets, same counts on both: " + "; ".join(rows))

    def doctor(label):
        raw = (dirp / f"{label}-doctor.stdout.txt").read_text(encoding="utf-8").split("--- stderr ---")[0]
        return {c["id"]: (c["status"], c["message"]) for c in json.loads(raw)["checks"]}
    db, dp = doctor("base"), doctor("payload")
    diff = {k: (db.get(k, ("-",))[0], dp.get(k, ("-",))[0]) for k in set(db) | set(dp)
            if db.get(k, ("-",))[0] != dp.get(k, ("-",))[0] and k != "knowledge-layer"}
    sm = dp.get("stable-manifest", ("?", ""))
    case("EV-DOCTOR", not diff and sm[0] == "PASS" and f"release={REL}" in sm[1],
         f"tools/doctor.ps1 on both copies: same status for every check except knowledge-layer (EV-KNOWLEDGE); "
         f"payload stable-manifest {sm[0]} '{sm[1]}'; FAIL on both (the scratch home has no global pointers): "
         f"{sorted(k for k, v in dp.items() if v[0] == 'FAIL')}" + (f"; differences: {diff}" if diff else ""))


def finalize_notes_numbers() -> None:
    blocking = [c for c in CASES if c["blocking"]]
    passed = sum(c["verdict"] == "PASS" for c in blocking)
    m = re.search(r"\(evidence/promotion-evals\.json, (\d+) of (\d+) blocking checks\)", NOTES_TEXT)
    row = next(c for c in CASES if c["id"] == "EV-NOTES-TEXT")
    row["evidence"] += f"; the notes' VERIFIED count equals the run: {passed} of {len(blocking)} blocking checks"
    if not m or (int(m.group(1)), int(m.group(2))) != (passed, len(blocking)):
        row["verdict"] = "FAIL"
        row["evidence"] += f"; problems: notes say {m.groups() if m else None}"
    k = MEASURED.get("knowledge", {})
    m = re.search(r"ack the (\d+) knowledge card claims in (\d+) cards", NOTES_TEXT)
    want = (k.get("step2_claims_to_ack"), len(k.get("step2_cards_to_ack") or []))
    row["evidence"] += f"; the notes' ack counts equal the run: {want[0]} claims in {want[1]} cards"
    if not m or (int(m.group(1)), int(m.group(2))) != want:
        row["verdict"] = "FAIL"
        row["evidence"] += f"; problems: notes say {m.groups() if m else None}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--payload", required=True)
    ap.add_argument("--battery", required=True)
    a = ap.parse_args()
    base, payload, dirp = Path(a.base).resolve(), Path(a.payload).resolve(), Path(a.battery).resolve()
    for r in (base, payload):
        if r == HERE.parents[3].resolve():
            raise SystemExit("refusing the live repository")
    check_payload_files(base, payload)
    check_manifest_shape(base, payload)
    check_start_here(base, payload)
    check_notes_correction(base, payload)
    check_nonstable(base, payload)
    check_code_facts(base, payload)
    check_named_tests(base, payload)
    check_lite_probe(base, payload)
    check_notes_text(base, payload)
    check_step_plan(base, payload)
    check_knowledge(dirp, payload)
    check_battery(dirp)
    finalize_notes_numbers()
    blocking = [c for c in CASES if c["blocking"]]
    report = {"schema_version": 1, "evaluated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
              "release": REL, "candidate": CANDIDATE,
              "passed": sum(c["verdict"] == "PASS" for c in blocking), "failed": sum(c["verdict"] == "FAIL" for c in blocking),
              "measured": MEASURED, "informational": [c for c in CASES if not c["blocking"]], "cases": blocking}
    (C / "evidence" / "promotion-evals.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for c in CASES:
        print(f"{c['verdict']:5} {c['id']}: {c['evidence'][:400]}")
    print(f"\n{report['passed']} passed, {report['failed']} failed (blocking)")
    sys.exit(1 if report["failed"] else 0)
