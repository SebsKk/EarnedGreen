"""Blocking evaluations for release 0.7.1, on two scratch copies of the repository.

    python -B promotion/release_evals.py --base <copy> --payload <copy> --battery <dir>

<base> and <payload> are two copies of the whole repository taken at the same moment (without
.git and the sealed and graded sets); the payload has been applied to <payload> only
(apply_payload.py). <battery> holds run_verify.py's outputs for both copies (labels base and
payload): every awbp suite through the copy's own run_all.py, the Evals, tools/doctor.ps1 and
awbp knowledge check. Every child process runs sandboxed (sandbox.env_for: home, TEMP,
LOCALAPPDATA, APPDATA and AWBP_ANCHOR_DIR under B4_SCRATCH). Writes evidence/promotion-evals.json;
never touches the live repository.

Each case function takes the roots it reads and a Pkg (the payload folder, the promotion manifest
and the 0.7.1 notes text), so new_case_mutations.py can run it on deliberately wrong inputs.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
C = HERE.parent
REL = "0.7.1"
CANDIDATE = C.name
sys.path.insert(0, str(HERE))
import build_payload as bp  # noqa: E402  (importing it builds nothing)
import sandbox  # noqa: E402

CASES: list[dict] = []
MEASURED: dict = {}
EVIDENCE = C / "evidence"          # new_case_mutations.py points this at its scratch folder
DELTA_KEY = re.compile(r"release_\d+_\d+_\d+_delta")
FORBIDDEN = (".git", ".claude/commands", "Research/candidate-packages", "Runtime/releases")
HEADLINE = "CLARIFICATIONS AND ONE RELOCATION; NO NEW STABLE MECHANISM"
MACHINE_PATH = re.compile(r"[A-Za-z]:[\\/]|\\\\|/Users/|/home/|/mnt/[a-z]/|AppData|scratchpad", re.I)


@dataclass
class Pkg:
    payload_dir: Path = HERE / "payload"
    promotion_manifest: Path = HERE / "manifest.json"
    notes_text: str = field(default_factory=lambda: bp.read_notes())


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


def run(cmd, cwd, key, timeout=900, extra=None):
    p = subprocess.run(cmd, cwd=cwd, env=sandbox.env_for(key, extra), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr


def version_of(key: str) -> str:
    return ".".join(key.split("_")[1:4])


# ---------------------------------------------------------------- the payload itself

def check_payload_files(base: Path, payload: Path, pkg: Pkg) -> None:
    bad, styles = [], {}
    files = sorted(f for f in pkg.payload_dir.rglob("*") if f.is_file())
    rels = [f.relative_to(pkg.payload_dir).as_posix() for f in files]
    if sorted(rels) != sorted(bp.TARGETS):
        bad.append(f"payload files differ from the targets: {sorted(set(rels) ^ set(bp.TARGETS))}")
    for rel in rels:
        if any(rel == p or rel.startswith(p + "/") for p in FORBIDDEN):
            bad.append(f"{rel}: a target promote-candidate forbids")
    pm = js(pkg.promotion_manifest) if pkg.promotion_manifest.exists() else None
    if pm is None:
        bad.append("no promotion manifest")
    else:
        if sorted(x["target"] for x in pm["files"]) != sorted(rels):
            bad.append("the promotion manifest does not list exactly the payload files")
        for x in pm["files"]:
            want_before = sha(base / x["target"])
            if x["before_sha256"] != want_before:
                bad.append(f"{x['target']}: before_sha256 {x['before_sha256']} but the base copy has {want_before}")
            if x["source"] != f"promotion/payload/{x['target']}" or (
                    (pkg.payload_dir / x["target"]).is_file() and x["after_sha256"] != sha(pkg.payload_dir / x["target"])):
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
    MEASURED["payload_files"] = len(rels)
    case("EV-PAYLOAD-FILES", not bad,
         f"{len(rels)} payload files, exactly build_payload.TARGETS (the manifest, adaptive-modes.json and "
         f"{len(new)} new notes files, before_sha256 null for exactly those); none under a forbidden prefix; "
         f"UTF-8 without BOM, line endings {styles}; JSON parses; each applied byte for byte to the payload copy; "
         "the promotion manifest's before hashes are the base copy's" + (f"; problems: {bad}" if bad else ""))


def check_notes_verbatim(base: Path, payload: Path, pkg: Pkg) -> None:
    live = js(base / bp.MANIFEST)
    bad, n = [], 0
    for k, v in live.items():
        if not DELTA_KEY.fullmatch(k):
            continue
        ver = version_of(k)
        p = payload / bp.notes_path(ver)
        if not p.is_file():
            bad.append(f"{ver}: no notes file")
            continue
        raw = p.read_bytes()
        head = f"# Release {ver}\r\n\r\n".encode("utf-8")
        para = raw[len(head):-2] if raw.startswith(head) and raw.endswith(b"\r\n") else None
        if para is None or para != v.encode("utf-8") or b"\n" in para:
            bad.append(f"{ver}: the paragraph is not byte-identical to the live manifest's {k}")
        n += 1
    own = payload / bp.notes_path(REL)
    own_raw = own.read_bytes() if own.is_file() else b""
    if own_raw != f"# Release {REL}\r\n\r\n{pkg.notes_text}\r\n".encode("utf-8"):
        bad.append(f"{REL}: the notes file is not the package's notes text")
    MEASURED["relocated"] = n
    case("EV-NOTES-VERBATIM", not bad and n == len(bp.OLDER),
         f"{n} relocated notes files (expected {len(bp.OLDER)}): each is '# Release <version>', a blank line, then a "
         "paragraph whose UTF-8 bytes equal the live manifest's release_X_Y_Z_delta string exactly, then CRLF; the "
         f"{REL} file holds promotion/release_notes_0_7_1.txt" + (f"; problems: {bad}" if bad else ""))


def check_manifest_shape(base: Path, payload: Path, pkg: Pkg) -> None:
    raw_live, raw_new = (base / bp.MANIFEST).read_bytes(), (payload / bp.MANIFEST).read_bytes()
    live, new = json.loads(raw_live.decode("utf-8")), json.loads(raw_new.decode("utf-8"))
    bad = []
    left = [k for k in new if DELTA_KEY.fullmatch(k) or re.fullmatch(r"release_.*_delta", k)]
    if left:
        bad.append(f"release delta keys left: {left}")
    rn = new.get("release_notes")
    live_versions = [version_of(k) for k in live if DELTA_KEY.fullmatch(k)]
    if not isinstance(rn, dict):
        bad.append("no release_notes map")
        rn = {}
    if list(rn) != [REL] + live_versions:
        bad.append(f"release_notes versions {list(rn)}, expected {[REL] + live_versions}")
    for ver, path in rn.items():
        p = payload / str(path)
        if path != bp.notes_path(ver) or not p.is_file() or not p.read_bytes().startswith(f"# Release {ver}\r\n".encode()):
            bad.append(f"release_notes {ver} -> {path}: not an existing notes file of that release in the payload copy")
        if str(path).startswith("Runtime/releases/"):
            bad.append(f"{path}: under Runtime/releases/")
    expected_order, placed = [], False
    for k in live:
        if DELTA_KEY.fullmatch(k):
            if not placed:
                expected_order.append("release_notes")
                placed = True
        else:
            expected_order.append(k)
    if list(new) != expected_order:
        bad.append(f"key order {list(new)} differs from {expected_order}")
    changed = sorted(k for k in new if k != "release_notes" and
                     json.dumps(new.get(k), ensure_ascii=False) != json.dumps(live.get(k), ensure_ascii=False))
    if changed != ["promoted_at", "promoted_by", "release"]:
        bad.append(f"changed keys {changed}, expected only release, promoted_at and promoted_by")
    if new.get("release") != REL or REL not in str(new.get("promoted_at")) or REL not in str(new.get("promoted_by")):
        bad.append("release fields do not name 0.7.1")
    if bp.dump(new) != raw_new:
        bad.append("the payload manifest is not in the live file's serialisation (indent 2, CRLF)")
    MEASURED["manifest_bytes"] = (len(raw_live), len(raw_new))
    case("EV-MANIFEST-SHAPE", not bad,
         f"payload manifest {len(raw_new):,} bytes (live {len(raw_live):,}): no release_*_delta key; release_notes "
         f"names {len(rn)} versions, newest first, each an existing payload notes file with its heading, none under "
         "Runtime/releases/; the map sits where the first delta key was and every other key keeps its order; every "
         "other value serialises byte-identically except release, promoted_at and promoted_by (notes included)"
         + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- durable checkpoints

MODES_CHANGED = {("axes", "continuity", "description"), ("axes", "clarity", "description"),
                 ("conditional_capabilities", "durable-checkpoints", "condition"),
                 ("conditional_capabilities", "session-handoff-state", "condition"),
                 ("escalation_triggers", "session-boundary", "action")}


def flat(obj, path=()):
    """{path: leaf}; list items with an id are keyed by that id."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out.update(flat(v, path + (k,)))
        return out
    if isinstance(obj, list) and all(isinstance(x, dict) and "id" in x for x in obj) and obj:
        out = {}
        for x in obj:
            out.update(flat({k: v for k, v in x.items() if k != "id"}, path + (x["id"],)))
        return out
    return {path: obj}


def check_modes_wording(base: Path, payload: Path, pkg: Pkg) -> None:
    bad = []
    raw_b, raw_p = (base / bp.MODES).read_bytes(), (payload / bp.MODES).read_bytes()
    try:
        m = json.loads(raw_p.decode("utf-8"))
    except ValueError as ex:
        case("EV-MODES-WORDING", False, f"payload adaptive-modes.json does not parse: {ex}")
        return
    fb, fp = flat(json.loads(raw_b.decode("utf-8"))), flat(m)
    changed = {k for k in set(fb) | set(fp) if fb.get(k) != fp.get(k)}
    if changed != MODES_CHANGED:
        bad.append(f"changed fields {sorted(changed)}, expected exactly {sorted(MODES_CHANGED)}")
    if raw_b.count(b"\r\n") != raw_p.count(b"\r\n") or eol(raw_p) != "CRLF":
        bad.append("line structure changed")
    cont = fp.get(("axes", "continuity", "description"), "")
    clar = fp.get(("axes", "clarity", "description"), "")
    spec_cond = fp.get(("conditional_capabilities", "spec-synthesis", "condition"), "")
    dur = fp.get(("conditional_capabilities", "durable-checkpoints", "condition"), "")
    hand = fp.get(("conditional_capabilities", "session-handoff-state", "condition"), "")
    sb = fp.get(("escalation_triggers", "session-boundary", "action"), "")
    rank = "AND mode rank >= standard"
    if not spec_cond.endswith(rank) or dur != "multi-session " + rank or hand != "multi-session " + rank:
        bad.append(f"conditions do not state the rank the same way: spec {spec_cond!r}, durable {dur!r}, handoff {hand!r}")
    if not all(w in cont for w in ("routed standard or critical", "routed lite receives neither", "rule 8")):
        bad.append("continuity description does not state the lite exclusion and rule 8")
    if not all(w in clar for w in ("routed standard or critical", "lite", "receives none")):
        bad.append("clarity description does not state spec-synthesis's lite exclusion")
    if not ("in standard or critical, activate durable-checkpoints and session-handoff-state" in sb
            and "in lite, add neither" in sb and "rule 8" in sb and "the mode does not change" in sb):
        bad.append("session-boundary action does not state the lite exclusion")
    if re.search(r"multi-session work receives the durable-checkpoints", json.dumps(m), re.I):
        bad.append("the old every-mode wording is still present")
    case("EV-MODES-WORDING", not bad,
         "payload Runtime/adaptive-modes.json parses; exactly five fields changed (continuity and clarity "
         "descriptions, both continuity capability conditions, the session-boundary action), same CRLF line "
         f"structure; both conditions read {rank!r} as spec-synthesis's does; the continuity text, the clarity text "
         "and the session-boundary rule each state that lite gets none and name Core rule 8 where it applies"
         + (f"; problems: {bad}" if bad else ""))


ROUTE_TASKS = [
    ("lite multi-session", "Fix a typo in README.md; continue tomorrow in a fresh session.", ["README.md"], None,
     "lite", []),
    ("standard multi-session", "Add a retry with backoff to the fetch function in client.py; this is multi-session "
     "work, continue tomorrow.", ["client.py"], None, "standard", ["durable-checkpoints", "session-handoff-state"]),
    ("critical multi-session", "Publish the package to PyPI; this is multi-session work.", [], None, "critical",
     ["durable-checkpoints", "session-handoff-state"]),
    ("forced lite, underspecified multi-session", "Build a new adapter like the existing one; continue tomorrow",
     [], "lite", "lite", []),
    ("standard, underspecified multi-session", "Build a new adapter like the existing one; continue tomorrow",
     [], None, "standard", ["spec-synthesis", "durable-checkpoints", "session-handoff-state"]),
]
CONDITIONAL = {"spec-synthesis", "durable-checkpoints", "session-handoff-state"}


def check_router(base: Path, payload: Path, pkg: Pkg, key: str = "rt") -> None:
    bad, rows = [], []
    modes = js(payload / bp.MODES)
    served_sb = next((t["action"] for t in modes["escalation_triggers"] if t["id"] == "session-boundary"), None)
    for label, task, paths, force, want_mode, want_caps in ROUTE_TASKS:
        cmd = [sys.executable, "-B", "awbp/adaptive_router.py", "--task", task]
        for p in paths:
            cmd += ["--changed-path", p]
        if force:
            cmd += ["--force-mode", force]
        code, so, se = run(cmd, payload, key, timeout=300)
        try:
            d = json.loads(so)
        except ValueError:
            bad.append(f"{label}: router exit {code}, no JSON ({se[-300:]})")
            continue
        caps = [c for c in d["capabilities"] if c in CONDITIONAL]
        cont = d["analysis"]["axes"]["continuity"]
        sb = next((t["action"] for t in d["escalation_triggers"] if t["id"] == "session-boundary"), None)
        rows.append(f"{label}: {d['mode']} {cont} {caps}")
        if d["mode"] != want_mode or cont != "multi-session" or caps != want_caps:
            bad.append(f"{label}: mode {d['mode']}, continuity {cont}, capabilities {caps}; expected {want_mode}, "
                       f"multi-session, {want_caps}")
        if sb != served_sb:
            bad.append(f"{label}: the router serves a session-boundary action other than the payload file's")
    case("EV-ROUTER-CONTINUITY", not bad and len(rows) == len(ROUTE_TASKS),
         "awbp/adaptive_router.py on the payload copy (sandboxed): " + "; ".join(rows) +
         "; the escalation triggers it serves carry the payload's session-boundary text"
         + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- clarification (j)

def function_source(src: str, name: str) -> str:
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(src, node) or ""
    return ""


def j_static(code_root: Path, notes: str) -> list[str]:
    problems = []
    awbp = (code_root / "awbp/awbp.py").read_text(encoding="utf-8")
    vl = (code_root / "awbp/verification_loop.py").read_text(encoding="utf-8")
    rsc = function_source(awbp, "record_state_current")
    i_live, i_write, i_touch = rsc.find("_answer_for_live_task("), rsc.find("_write_state("), rsc.find("touch_task(")
    if not (0 <= i_live < i_write < i_touch) or "return EXIT_USAGE" not in rsc[i_live:i_write]:
        problems.append("record_state_current does not refuse (EXIT_USAGE) for a task that is not live before writing "
                        "state.json and refreshing the lock")
    if not re.search(r"EXIT_OK, EXIT_RED, EXIT_USAGE[^\n]*= 0, 1, 2", awbp):
        problems.append("EXIT_USAGE is not 2")
    ws = function_source(awbp, "_write_state")
    if 'context.agentic / "state.json"' not in ws or ws.count("write_text") != 1:
        problems.append("_write_state does not write only .agentic/state.json")
    if "verification_loop.touch_task_lock" not in function_source(awbp, "touch_task"):
        problems.append("touch_task does not go through verification_loop.touch_task_lock")
    ttl = function_source(vl, "touch_task_lock")
    if 'lock["last_activity"] =' not in ttl or 'lock.get("finished_at")' not in ttl:
        problems.append("touch_task_lock does not set only last_activity and skip a finished lock")
    alt = function_source(awbp, "_answer_for_live_task")
    if 'previous is None or previous["state"] == "live"' not in alt:
        problems.append("_answer_for_live_task does not answer only for no task or a live task")
    pt = function_source(awbp, "previous_task")
    for needle in ('lock.get("finished_at")', "_gate_passed(", 'state="abandoned"', "idle_hours()"):
        if needle not in pt:
            problems.append(f"previous_task lacks {needle}")
    j = notes[notes.find("(3) CLARIFICATION (j)"):notes.find("NOT CLAIMED")]
    for needle in ("writes only .agentic/state.json", "refreshes the task's activity time (last_activity) in "
                   ".agentic/task.lock", "only for a LIVE task", "awbp task --finish", "pre-submit gate PASS",
                   "AWBP_TASK_IDLE_HOURS", "gets exit 2 and is left unchanged", "record_state_current",
                   "_answer_for_live_task", "awbp/tests/test_org_state_lives_in_live.py",
                   "issue-state-lives-in-wording-0-7-0"):
        if needle not in j:
            problems.append(f"(j) does not say {needle!r}")
    return problems


def check_j(base: Path, payload: Path, pkg: Pkg, run_dynamic: bool = True) -> None:
    problems = j_static(payload, pkg.notes_text)
    test_row = probe_row = "not run"
    if run_dynamic:
        code, so, se = run([sys.executable, "-B", "awbp/tests/test_org_state_lives_in_live.py"], payload, "jt")
        m = re.findall(r"(\d+)\s+passed,\s+(\d+)\s+failed", so)
        test_row = f"exit {code}, {m[-1][0]} passed, {m[-1][1]} failed" if m else f"exit {code}, no summary"
        if code != 0 or not m or m[-1][1] != "0":
            problems.append(f"the named test: {test_row} {(so + se)[-600:]}")
        MEASURED["j_test"] = test_row
        import probe_state_answer as probe
        try:
            r = probe.probe(payload, "jp")
            judged = probe.judge(r)
        except (Exception, SystemExit) as ex:   # a broken code copy may crash the probe: that is a failure
            judged = [f"probe crashed: {ex!r}"]
        probe_row = "all facts hold" if not judged else f"problems {judged}"
        problems += [f"probe: {x}" for x in judged]
    case("EV-J-FACTS", not problems,
         "clarification (j) against the payload copy's code: record_state_current refuses with EXIT_USAGE (2) through "
         "_answer_for_live_task before _write_state (only .agentic/state.json) and touch_task "
         "(verification_loop.touch_task_lock: only last_activity, never a finished lock); previous_task gives "
         "finished (finished_at or a gate PASS) and abandoned (idle past idle_hours); each fact is in the notes; "
         f"awbp/tests/test_org_state_lives_in_live.py: {test_row}; probe (live, gate PASS, task --finish, abandoned): "
         f"{probe_row}" + (f"; problems: {problems}" if problems else ""))


# ---------------------------------------------------------------- the notes text

def check_notes_text(base: Path, payload: Path, pkg: Pkg) -> None:
    t = pkg.notes_text
    bad = []
    if any(ord(c) > 127 for c in t):
        bad.append("not ASCII")
    if "—" in t or "–" in t or " -- " in t:
        bad.append("a dash used as punctuation")
    if not t.startswith(HEADLINE + "."):
        bad.append("headline is not the owner's")
    if "NOT CLAIMED: any correctness lift" not in t:
        bad.append("no NOT CLAIMED line")
    for item in ("(1) RELEASE NOTES OUT OF THE MANIFEST", "(2) ONE DEFINITION OF DURABLE CHECKPOINTS",
                 "(3) CLARIFICATION (j)"):
        i = t.find(item)
        seg = t[i:t.find("(", i + 4)] if i >= 0 else ""
        if i < 0:
            bad.append(f"missing {item}")
    for n in ("(1)", "(2)", "(3)"):
        i = t.find(n + " ")
        nxt = min([x for x in (t.find(m + " ", i + 3) for m in ("(1)", "(2)", "(3)", "NOT CLAIMED")) if x > i] or [len(t)])
        seg = t[i:nxt]
        if "What changed" not in seg or "Why" not in seg:
            bad.append(f"item {n} does not say what changed and why")
    if MACHINE_PATH.search(t):
        bad.append(f"a machine path: {MACHINE_PATH.search(t).group(0)!r}")
    if "\n" in t or "\r" in t:
        bad.append("more than one paragraph")
    case("EV-NOTES-TEXT", not bad,
         f"the {REL} notes ({len(t):,} characters): ASCII, one paragraph, no dash as punctuation, the owner's "
         "headline, items (1) to (3) each with what changed and why, NOT CLAIMED: any correctness lift, no machine "
         "path" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- knowledge and code support

def load_knowledge(root: Path):
    spec = importlib.util.spec_from_file_location("kn_" + hashlib.md5(str(root).encode()).hexdigest()[:8],
                                                  root / "awbp" / "knowledge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(root / "awbp"))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod


def repoint_counts(root: Path) -> dict:
    claims, cards, measured_only = 0, set(), []
    for f in sorted((root / "Knowledge/data/cards").glob("*.json")):
        c = js(f)
        man = [x for x in c.get("claims", []) if x.get("source", {}).get("path") == bp.MANIFEST]
        d = [x for x in man if DELTA_KEY.fullmatch(x["source"].get("locator") or "")]
        claims += len(d)
        if d:
            cards.add(c["id"])
        if d and len(d) == len(man) and c.get("evidence", {}).get("strength") in (
                "measured-positive", "measured-null", "inconclusive", "retracted-claim"):
            measured_only.append(c["id"])
    return {"claims": claims, "cards": len(cards), "measured_only": len(measured_only),
            "measured_only_ids": measured_only}


def check_coverage_code(base: Path, payload: Path, pkg: Pkg) -> None:
    bad = []
    kb, kp = load_knowledge(base), load_knowledge(payload)
    ub, up = kb.coverage_units(base), kp.coverage_units(payload)
    old_keys = sorted(loc for p, loc in ub if p == bp.MANIFEST and DELTA_KEY.fullmatch(loc))
    notes_units = sorted(p for p, loc in up if p.startswith(bp.NOTES_DIR + "/") and loc == f"Release {Path(p).stem}")
    if len(old_keys) != len(bp.OLDER):
        bad.append(f"base (old layout): {len(old_keys)} manifest delta units, expected {len(bp.OLDER)}")
    if notes_units != sorted(bp.notes_path(v) for v in bp.VERSIONS):
        bad.append(f"payload (new layout): notes units {notes_units}")
    if any(p == bp.MANIFEST and loc.startswith("release_") for p, loc in up):
        bad.append("payload: a manifest release key is still a unit")
    if (bp.MANIFEST, "notes") not in up:
        bad.append("payload: the manifest notes are no longer a unit")
    case("EV-COVERAGE-CODE", not bad,
         f"awbp/knowledge.py coverage_units: on the base copy (old layout) {len(old_keys)} manifest release keys are "
         f"units; on the payload copy (release_notes map) the {len(notes_units)} notes files are units under their "
         "'Release <version>' heading, no manifest release key is, the manifest notes still are"
         + (f"; problems: {bad}" if bad else ""))


def kproblems(dirp: Path, label: str) -> tuple[int | str, list[str], str]:
    raw = (dirp / f"{label}-knowledge-check.txt").read_text(encoding="utf-8")
    m = re.match(r"exit=(\S+)", raw)
    lines = [ln.strip() for ln in raw.split("--- stderr ---")[0].splitlines()[1:]
             if ln.strip().startswith(("FAIL ", "uncovered", "DRIFT ", "WARN "))]
    return (m.group(1) if m else "?"), lines, raw


def check_knowledge(base: Path, payload: Path, pkg: Pkg, dirp: Path) -> None:
    bad = []
    eb, lb, rawb = kproblems(dirp, "base")
    ep, lp, rawp = kproblems(dirp, "payload")
    for label, e, raw in (("base", eb, rawb), ("payload", ep, rawp)):
        if e not in ("0", "1") or "Traceback" in raw:
            bad.append(f"{label}: knowledge check did not run to a verdict (exit {e})")
    new = [ln for ln in lp if ln not in set(lb)]
    delta_refs = [ln for ln in new if re.search(r"release_\d+_\d+_\d+_delta", ln)]
    uncovered_notes = [ln for ln in new if "uncovered" in ln and bp.NOTES_DIR in ln]
    other = [ln for ln in new if ln not in delta_refs and ln not in uncovered_notes]
    counts = repoint_counts(payload)
    MEASURED["knowledge"] = {**counts, "new_problems": len(new), "delta_ref_problems": len(delta_refs),
                             "uncovered_notes": len(uncovered_notes), "other": len(other)}
    if counts["claims"] and not delta_refs:
        bad.append("claims cite removed manifest keys but check reports none of them")
    if len(uncovered_notes) != len(bp.VERSIONS):
        bad.append(f"{len(uncovered_notes)} notes files reported uncovered, expected {len(bp.VERSIONS)}")
    (EVIDENCE / "knowledge-repoint.json").write_text(json.dumps(
        {"counts": MEASURED["knowledge"], "base_exit": eb, "payload_exit": ep, "base_problems": lb,
         "new_on_payload": new, "other_new": other}, indent=1), encoding="utf-8")
    case("EV-KNOWLEDGE", not bad,
         f"python -B awbp/awbp.py knowledge check runs to a verdict on both copies (base exit {eb}, payload exit "
         f"{ep}); on the payload copy {counts['claims']} card claims in {counts['cards']} cards cite a "
         f"release_X_Y_Z_delta key that no longer exists ({len(delta_refs)} check lines name one), "
         f"{counts['measured_only']} of those cards record a measured result and cite no other manifest key, and "
         f"the {len(uncovered_notes)} notes files are reported uncovered; {len(other)} other new lines; list in "
         "evidence/knowledge-repoint.json" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- the battery (run_verify.py)

def check_battery(dirp: Path) -> None:
    b, p = js(dirp / "base-awbp-suites.json"), js(dirp / "payload-awbp-suites.json")
    per = {k: (v.get("status"), v["exit"], v["passed"], v["failed"]) for k, v in b["results"].items()}
    per_p = {k: (v.get("status"), v["exit"], v["passed"], v["failed"]) for k, v in p["results"].items()}
    changed = {k: (per.get(k), per_p.get(k)) for k in set(per) | set(per_p) if per.get(k) != per_p.get(k)}
    MEASURED["suites"] = {"base": (len(b["green"]), b["suites"], b["checks_passed"], b["checks_failed"], b["red"]),
                          "payload": (len(p["green"]), p["suites"], p["checks_passed"], p["checks_failed"], p["red"])}
    # Other agents change the repository today, so a suite may be red on both copies for their work in
    # progress; the release is judged by the difference the payload makes (as for 0.7.0).
    case("EV-AWBP-SUITES", not changed and p["suites"] == b["suites"],
         f"every awbp/tests suite on both copies through the copy's own run_all.py: base {len(b['green'])}/{b['suites']} "
         f"green ({b['checks_passed']} checks passed, {b['checks_failed']} failed), payload {len(p['green'])}/"
         f"{p['suites']} ({p['checks_passed']} passed, {p['checks_failed']} failed); red on both copies (not this "
         f"payload's, see the per-suite rows): {p['red']}; "
         f"per-suite status and counts identical: {not changed}" + (f"; differences: {changed}" if changed else ""))
    rows, ok = [], True
    for name in ("run-evals", "run-model-routing", "test-runtime-controls", "test-security-hooks",
                 "check-platform-portability"):
        rb, rp = js(dirp / f"base-{name}.json"), js(dirp / f"payload-{name}.json")
        good = rp["failed"] == 0 and rb["failed"] == 0 and rp["passed"] == rb["passed"]
        ok &= good
        rows.append(f"{name} {rp['passed']}/{rp['passed'] + rp['failed']} (base {rb['passed']}/{rb['passed'] + rb['failed']})")
    MEASURED["evals"] = rows
    case("EV-EVALS", ok, "Evals on the payload copy, base in brackets: " + "; ".join(rows))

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


def finalize_notes_numbers(pkg: Pkg) -> None:
    """The notes' own numbers that only the finished run knows; a mismatch fails EV-NOTES-TEXT."""
    t = pkg.notes_text
    problems = []
    blocking = [c for c in CASES if c["blocking"]]
    passed = sum(c["verdict"] == "PASS" for c in blocking)
    m = re.search(r"\(evidence/promotion-evals\.json, (\d+) of (\d+) blocking checks\)", t)
    if not m or (int(m.group(1)), int(m.group(2))) != (passed, len(blocking)):
        problems.append(f"VERIFIED: notes {m.groups() if m else None}, run {passed} of {len(blocking)}")
    size = MEASURED.get("manifest_bytes", (0, 0))[1]
    if f"The manifest is now {size:,} bytes" not in t:
        problems.append(f"manifest size: run {size:,} bytes")
    k = MEASURED.get("knowledge", {})
    m = re.search(r"AFTER PROMOTION: (\d+) knowledge card claims in (\d+) cards", t)
    if not m or (int(m.group(1)), int(m.group(2))) != (k.get("claims"), k.get("cards")):
        problems.append(f"AFTER PROMOTION claims/cards: notes {m.groups() if m else None}, run {k.get('claims')}/{k.get('cards')}")
    m = re.search(r"(\d+) of those cards record a measured result and cite no other manifest key", t)
    if not m or int(m.group(1)) != k.get("measured_only"):
        problems.append(f"measured-only cards: notes {m.group(1) if m else None}, run {k.get('measured_only')}")
    row = next(c for c in CASES if c["id"] == "EV-NOTES-TEXT")
    row["evidence"] += (f"; the notes' numbers equal the run: {passed} of {len(blocking)} blocking checks, manifest "
                        f"{size:,} bytes, {k.get('claims')} claims in {k.get('cards')} cards to re-point, "
                        f"{k.get('measured_only')} measured cards citing no other manifest key")
    if problems:
        row["verdict"] = "FAIL"
        row["evidence"] += f"; problems: {problems}"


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
    pkg = Pkg()
    check_payload_files(base, payload, pkg)
    check_notes_verbatim(base, payload, pkg)
    check_manifest_shape(base, payload, pkg)
    check_modes_wording(base, payload, pkg)
    check_router(base, payload, pkg)
    check_j(base, payload, pkg)
    check_notes_text(base, payload, pkg)
    check_coverage_code(base, payload, pkg)
    check_knowledge(base, payload, pkg, dirp)
    check_battery(dirp)
    finalize_notes_numbers(pkg)
    blocking = [c for c in CASES if c["blocking"]]
    report = {"schema_version": 1, "evaluated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
              "release": REL, "candidate": CANDIDATE,
              "passed": sum(c["verdict"] == "PASS" for c in blocking), "failed": sum(c["verdict"] == "FAIL" for c in blocking),
              "measured": MEASURED, "informational": [c for c in CASES if not c["blocking"]], "cases": blocking}
    (C / "evidence" / "promotion-evals.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for c in CASES:
        print(f"{c['verdict']:5} {c['id']}: {c['evidence'][:300]}")
    print(f"\n{report['passed']} passed, {report['failed']} failed (blocking)")
    sys.exit(1 if report["failed"] else 0)
