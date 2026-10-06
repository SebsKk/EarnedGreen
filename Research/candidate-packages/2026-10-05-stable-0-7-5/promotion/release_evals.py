"""Blocking evaluations for release 0.7.5, on two scratch copies of the repository (the 0.7.4 approach, adapted).

    python -B promotion/release_evals.py --base <copy> --payload <copy> --battery <dir>

<base> and <payload> are two copies of the whole repository taken at the same moment by take_copies.py (without
.git and the sealed and graded sets); the payload (apply_payload.py) and the non-Stable edit (apply_nonstable.py)
have been applied to <payload> only. <battery> holds the outputs, for both copies, of run_verify.py (labels base and
payload: every awbp suite through the copy's own run_all.py in 4 shards, the Evals, tools/doctor.ps1 and awbp
knowledge check), init_parity.py (init-parity.json), secret_hygiene.py (secret-hygiene-summary.json) and
hook_mutations.py (pre-push-hook.json). Every child process runs sandboxed (sandbox.env_for, B4_SCRATCH). Writes
evidence/promotion-evals.json and evidence/knowledge-check-diff.json; never touches the live repository except to
run awbp/tests/test_org_machine_agnostic.py there (read only, sandboxed), after the evidence is written.

Where a check compares old and new behaviour it reads both copies, so each change is seen differing from the shipped
file in the same run. Evidence names no machine: copy roots are written as <base> and <payload>, and every text taken
from a run passes through scrub().
"""
from __future__ import annotations

import argparse
import getpass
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
LIVE = HERE.parents[3]
REL = "0.7.5"
CANDIDATE = C.name
sys.path.insert(0, str(HERE))
import build_payload as bp  # noqa: E402  (importing it builds nothing)
import sandbox  # noqa: E402

CASES: list[dict] = []
MEASURED: dict = {}
FORBIDDEN = (".git", ".claude/commands", "Research/candidate-packages", "Runtime/releases")
MACHINE_PATH = re.compile(r"[A-Za-z]:[\\/]|\\\\|/Users/|/home/|/mnt/[a-z]/|AppData|scratchpad", re.I)
# The one claim whose quote this release removes: the Core line that said hooks must fail closed (item 4).
EXPECTED_BROKEN = {"rule-enforce-hard-boundaries-mechanically": [1]}
EXPECTED_UNCOVERED = {bp.NOTES}
NEW_SECURITY_HOOK_CASES = {"pre-push-client-identifiers-only-warns", "pre-push-dependency-names-only-warns",
                           "pre-push-new-check-error-fails-open"}
NEW_SUITES = {Path(f).name for f in bp.NONSTABLE_FILES}
ROOTS: dict[str, str] = {}


def scrub(text: str) -> str:
    out = str(text)
    for real, tag in sorted(ROOTS.items(), key=lambda kv: -len(kv[0])):
        for form in (real, real.replace("\\", "/"), real.replace("\\", "\\\\")):
            out = out.replace(form, tag)
    home = str(Path.home())
    for form in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
        out = out.replace(form, "~")
    user = getpass.getuser()
    if user:
        out = re.sub(re.escape(user), "<user>", out, flags=re.I)
    return out


def case(cid: str, passed: bool, evidence: str, blocking: bool = True) -> None:
    CASES.append({"candidate": CANDIDATE, "id": cid, "verdict": "PASS" if passed else "FAIL",
                  "blocking": blocking, "evidence": scrub(evidence)})


def js(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest().upper() if p.is_file() else None


def run(cmd, cwd, key, timeout=900, extra=None, stdin=None):
    env = sandbox.env_for(key, extra)
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr


def lines_of(root: Path, rel: str) -> list[str]:
    return root.joinpath(rel).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")


def changed_lines(base: Path, payload: Path, rel: str) -> tuple[list[int], list[str], list[str]]:
    """1-based line numbers that differ (same length files only), and the old and new texts of those lines."""
    old, new = lines_of(base, rel), lines_of(payload, rel)
    if len(old) != len(new):
        return [-1], old, new
    idx = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    return [i + 1 for i in idx], [old[i] for i in idx], [new[i] for i in idx]


# ---------------------------------------------------------------- the payload itself

def check_payload_files(base: Path, payload: Path) -> None:
    bad, styles = [], {}
    pdir = HERE / "payload"
    files = sorted(f for f in pdir.rglob("*") if f.is_file())
    rels = [f.relative_to(pdir).as_posix() for f in files]
    if sorted(rels) != sorted(bp.TARGETS):
        bad.append(f"payload files differ from the targets: {sorted(set(rels) ^ set(bp.TARGETS))}")
    for rel in rels:
        if any(rel.lower() == p.lower() or rel.lower().startswith(p.lower() + "/") for p in FORBIDDEN):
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
            if x["before_sha256"] != sha(base / x["target"]):
                bad.append(f"{x['target']}: before_sha256 is not the base copy's file")
            if x["source"] != f"promotion/payload/{x['target']}" or x["after_sha256"] != sha(pdir / x["target"]):
                bad.append(f"{x['target']}: source or after_sha256 does not match the payload file")
    new = sorted(r for r in rels if not (base / r).exists())
    for f, rel in zip(files, rels):
        raw = f.read_bytes()
        style = bp.eol(raw)
        styles[style] = styles.get(style, 0) + 1
        if style == "mixed":
            bad.append(f"{rel}: mixed line endings")
        if (base / rel).exists() and style != bp.eol((base / rel).read_bytes()):
            bad.append(f"{rel}: line endings {style}, live {bp.eol((base / rel).read_bytes())}")
        if raw.startswith(b"\xef\xbb\xbf"):
            bad.append(f"{rel}: BOM")
        try:
            raw.decode("utf-8")
            if rel.endswith(".json"):
                json.loads(raw.decode("utf-8"))
        except ValueError as ex:
            bad.append(f"{rel}: {ex}")
        if sha(f) != sha(payload / rel):
            bad.append(f"{rel}: not applied to the payload copy")
        if rel in bp.DRAFTS and sha(f) != sha(LIVE / bp.DRAFTS[rel]):   # the drafts as they are now (the copies hold older package bytes)
            bad.append(f"{rel}: not byte for byte its draft {bp.DRAFTS[rel]}")
        if rel == bp.NOTES and raw != (HERE / bp.NOTES_SOURCE).read_bytes().replace(b"\n", b"\r\n"):
            bad.append(f"{rel}: not this package's notes text in CRLF")
    if new != bp.NEW_FILES:
        bad.append(f"new files {new}, expected {bp.NEW_FILES}")
    volatile = (".agentic/", "Evals/local/", "Evals/reports/", "Runtime/session/", ".pytest_cache/")

    def tree(root: Path) -> dict[str, str]:
        out = {}
        for p in root.rglob("*"):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                if not rel.startswith(volatile) and "/__pycache__/" not in f"/{rel}":
                    out[rel] = sha(p)
        return out
    tb, tp = tree(base), tree(payload)
    differ = sorted(k for k in set(tb) | set(tp) if tb.get(k) != tp.get(k))
    want = sorted(bp.TARGETS + bp.NONSTABLE_FILES)
    if differ != want:
        bad.append(f"the copies differ in {sorted(set(differ) ^ set(want))} beyond (or short of) the targets and the "
                   "non-Stable files")
    MEASURED["payload_files"] = {"count": len(rels), "new": new, "line_endings": styles,
                                 "tree_files_compared": len(tb), "differing": len(differ)}
    case("EV-PAYLOAD-FILES", not bad,
         f"{len(rels)} payload files, exactly build_payload.TARGETS (the stable manifest, the {len(bp.DRAFTS)} drafts and "
         f"the notes); new files {new} (before_sha256 null); none under a forbidden prefix; UTF-8 without BOM, each "
         f"with its live file's line ending ({styles}); JSON parses; every draft copied byte for byte (seven from "
         "promotion/drafts/, the secret hygiene script from the workstream's stable-drafts/), the notes are this "
         "package's text in CRLF; each applied byte for byte to the payload copy; the promotion manifest's before hashes "
         f"and stable_manifest_before_sha256 are the base copy's; over the whole tree ({len(tb)} files compared) the "
         f"copies differ in exactly the {len(rels)} targets and the {len(bp.NONSTABLE_FILES)} non-Stable file"
         + (f"; problems: {bad}" if bad else ""))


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
        bad.append(f"release fields do not name {REL}")
    rn, rl = new.get("release_notes") or {}, live.get("release_notes") or {}
    if list(rn.items()) != [(REL, bp.notes_path(REL))] + list(rl.items()):
        bad.append(f"release_notes is not {REL} then the live map unchanged: {list(rn)}")
    for ver, path in rl.items():
        if sha(base / path) != sha(payload / path):
            bad.append(f"{path}: an older release's notes changed")
    if bp.dump(new) != raw_new:
        bad.append("the payload manifest is not in the live file's serialisation (indent 2, CRLF)")
    case("EV-MANIFEST-SHAPE", not bad,
         f"payload manifest {len(raw_new):,} bytes (live {len(raw_live):,}): same keys in the same order; only release, "
         f"promoted_at, promoted_by and release_notes differ; release_notes is {REL} first, then the live map unchanged; "
         f"the {len(rl)} older notes files are byte identical on both copies; live serialisation kept"
         + (f"; problems: {bad}" if bad else ""))


def check_nonstable(base: Path, payload: Path) -> None:
    doc = js(HERE / "nonstable-edits.json")
    bad, rows = [], []
    for e in doc["edits"]:
        rel = e["file"]
        if rel not in bp.NONSTABLE_FILES or not e.get("create"):
            bad.append(f"{rel}: not the listed create entry")
            continue
        raw = e["content"].encode("utf-8")
        src = (HERE / bp.NONSTABLE_CREATE[rel]).read_bytes()
        ok = (hashlib.sha256(raw).hexdigest().upper() == e["sha256"] and raw == src and not (base / rel).exists()
              and (payload / rel).read_bytes() == raw)
        if any(rel.startswith(p) for p in ("Core/", "Router/", "Models/", "Runtime/", "Research/sources/")) or \
                rel in ("AGENTS.md", "CLAUDE.md"):
            bad.append(f"{rel}: a Stable path")
        rows.append(f"{rel}: create, {len(raw):,} bytes, sha256 {e['sha256'][:12]}, equal to "
                    f"promotion/{bp.NONSTABLE_CREATE[rel]}, absent on the base copy and byte for byte on the payload "
                    f"copy ({'yes' if ok else 'NO'})")
        if not ok:
            bad.append(rows[-1])
    case("EV-NONSTABLE-EDITS", not bad and len(doc["edits"]) == 1,
         f"promotion/nonstable-edits.json ({len(doc['edits'])} entry, applied by the lead after promotion, not by this "
         "candidate): " + "; ".join(rows) + "; whether it passes only with the new hook is EV-PRE-PUSH-HOOK"
         + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- the notes text

NOTES_NEEDS = ("NOT CLAIMED:", "VERIFIED", "AFTER PROMOTION:", "G-001-12", "awbp/tests/test_pre_push_hook.py",
               "--mode warn", "-ProjectDir", "-SharedHooks", ".earned-green/setup-manifest.json",
               "Setup/review-and-security-sources.md", "Core/knowledge-modules/security-boundaries.md", "D6", "F-080",
               "awbp/review.py", "O5", "G6-1", "rule-enforce-hard-boundaries-mechanically", "knowledge ack")


def check_notes_text(base: Path, payload: Path) -> None:
    raw = (payload / bp.NOTES).read_bytes()
    bad = []
    head = f"# Release {REL}\r\n\r\n".encode()
    if not raw.startswith(head) or not raw.endswith(b"\r\n") or raw[len(head):-2].count(b"\n"):
        bad.append(f"not '# Release {REL}', a blank line and one paragraph, CRLF")
    t = raw[len(head):].decode("utf-8").strip()
    if any(ord(c) > 127 for c in t):
        bad.append("not ASCII")
    if " -- " in t or re.search(r"\s-\s", t):
        bad.append("a dash used as punctuation")
    for need in NOTES_NEEDS:
        if need not in t:
            bad.append(f"does not say {need!r}")
    starts = [f"({i}) " for i in range(1, 8)] + ["NOT CLAIMED"]
    for a, b in zip(starts, starts[1:]):
        i = t.find(a)
        j = t.find(b, i + len(a)) if i >= 0 else -1
        seg = t[i:j] if i >= 0 and j > i else ""
        if "What changed" not in seg or "Why" not in seg:
            bad.append(f"item {a.strip()} does not say what changed and why")
    stale_cards = MEASURED.get("knowledge", {}).get("section_changed_cards", [])
    for card in stale_cards + list(EXPECTED_BROKEN):
        if card not in t:
            bad.append(f"AFTER PROMOTION does not name {card}")
    if MACHINE_PATH.search(t):
        bad.append(f"a machine path: {MACHINE_PATH.search(t).group(0)!r}")
    MEASURED["notes_characters"] = len(t)
    case("EV-NOTES-TEXT", not bad,
         f"the {REL} notes ({len(t):,} characters): '# Release {REL}', a blank line and one paragraph, CRLF; ASCII; no "
         "dash as punctuation; items (1) to (7) each with what changed and why; names the finding it closes, the new "
         "suite, the options, the setup manifest, D6, F-080, the review command and O5; NOT CLAIMED, VERIFIED and AFTER "
         f"PROMOTION, which names the broken claim's card and every card with a section changed claim "
         f"({len(stale_cards)} cards, EV-KNOWLEDGE); no machine path" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- the text edits

def check_text_edits(base: Path, payload: Path) -> None:
    bad, rows = [], []

    def one(rel: str, want_lines: list[int], must_have: tuple, must_drop: tuple, label: str) -> None:
        nums, old, new = changed_lines(base, payload, rel)
        joined_new, joined_old = " ".join(new), " ".join(old)
        problems = []
        if nums != want_lines:
            problems.append(f"changed lines {nums}, expected {want_lines}")
        problems += [f"new text lacks {s!r}" for s in must_have if s not in joined_new]
        problems += [f"new text still has {s!r}" for s in must_drop if s in joined_new]
        problems += [f"old text lacked {s!r}" for s in must_drop if s not in joined_old]
        rows.append(f"{rel}: {label}, lines {nums}" + (f" ({problems})" if problems else ""))
        bad.extend(f"{rel}: {p}" for p in problems)

    one("Setup/review-and-security-sources.md", [3], ("Promoted in release 0.7.4",), ("Not promoted", "Draft for Stable"),
        "the stale draft header replaced by the release that promoted the page")
    one("Core/knowledge-modules/security-boundaries.md", [7], ("D6", "fails open on its own errors", "secret scan",
                                                               "fails closed", "malformed payloads and bypass variants"),
        ("Hooks must fail closed",), "the fail closed line reworded to owner rule D6")
    one("Core/runtime.md", [29], ("final diff reviewed", "awbp/review.py", "`brief`", "`record`", "`check`",
                                  "proves which diff was reviewed", "warning only", "O5"), (),
        "the completion line points at the review command")
    one("Claude/OPERATING_CONTRACT.md", [160], ("python -B awbp/review.py brief", "`record`", "`check`",
                                                "proves which diff was reviewed", "never blocks", "O5"), (),
        "the review panel line points at the review command")
    old_runtime = lines_of(base, "Core/runtime.md")[28]
    if not lines_of(payload, "Core/runtime.md")[28].startswith(old_runtime):
        bad.append("Core/runtime.md line 29 does not keep the old completion sentence word for word")
    # the review command does have the subcommands the Core now names
    code, so, se = run([sys.executable, "-B", str(payload / "awbp" / "review.py"), "--help"], payload, "rv")
    subs = {s for s in ("brief", "record", "check") if re.search(rf"\b{s}\b", so)}
    if code != 0 or subs != {"brief", "record", "check"}:
        bad.append(f"awbp/review.py --help exit {code}, names {sorted(subs)}")
    lens_dir = payload / "awbp" / "review-lenses"
    lenses = sorted(p.stem for p in lens_dir.glob("*.md") if p.stem not in ("README", "common"))
    if lenses != ["correctness", "generality", "security", "tests"]:
        bad.append(f"the contract names lenses correctness, security, tests, generality; awbp/review-lenses has {lenses}")
    # init: the two options pass through, help carries the setup manifest, nothing else in the code changed
    init_old, init_new = lines_of(base, "tools/init.ps1"), lines_of(payload, "tools/init.ps1")
    help_end = lambda ls: ls.index("#>")
    code_old, code_new = init_old[help_end(init_old) + 1:], init_new[help_end(init_new) + 1:]
    added = [ln for ln in code_new if ln not in code_old]
    removed = [ln for ln in code_old if ln not in code_new]
    want_added = {"    [string]$ProjectDir,", "    [switch]$SharedHooks,",
                  "if ($Global -and ($ProjectDir -or $SharedHooks)) { throw \"-ProjectDir and -SharedHooks set up a repository; they cannot be used with -Global.\" }",
                  "if ($SharedHooks -and $NoHooks) { throw \"-SharedHooks installs the pre-push hook and -NoHooks installs none; name one.\" }",
                  "    if ($SharedHooks) { $plannerArgs += '--shared-hooks' }",
                  "    if ($ProjectDir) { $plannerArgs += @('--project-dir', $ProjectDir) }"}
    if set(added) != want_added or removed:
        bad.append(f"tools/init.ps1 code: added {added}, removed {removed}")
    help_new = " ".join(" ".join(init_new[:help_end(init_new)]).split())
    for need in (".earned-green/setup-manifest.json", "refreshed only while it still hashes to its record",
                 "move it aside and run init again", ".PARAMETER ProjectDir", ".PARAMETER SharedHooks",
                 "unless it is Earned Green's own copy that nobody edited", "-SharedHooks is named"):
        if need not in help_new:
            bad.append(f"tools/init.ps1 help lacks {need!r}")
    if "An existing file is never overwritten." in help_new or "is never overwritten (the hand merge rule)" in help_new:
        bad.append("tools/init.ps1 help keeps a sentence the setup manifest made wrong")
    rows.append(f"tools/init.ps1: code adds exactly the two parameters, two refusals and two pass throughs "
                f"({len(added)} lines, none removed); the help says the setup manifest rule and documents both options")
    rows.append(f"awbp/review.py --help names brief, record and check; awbp/review-lenses holds {lenses}")
    case("EV-TEXT-EDITS", not bad, "; ".join(rows) + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- knowledge

def kproblems(dirp: Path, label: str):
    raw = (dirp / f"{label}-knowledge-check.txt").read_text(encoding="utf-8")
    m = re.match(r"exit=(\S+)", raw)
    lines = [ln.strip() for ln in raw.split("--- stderr ---")[0].splitlines()[1:]
             if ln.strip().startswith(("FAIL ", "uncovered", "DRIFT ", "WARN "))]
    return (m.group(1) if m else "?"), lines, raw


STALE = re.compile(r"FAIL (\S+): claims\[(\d+)\]: source section changed since it was reviewed")
BROKEN = re.compile(r"FAIL (\S+): claims\[(\d+)\]: (quote not found at |no function )")
UNCOVERED = re.compile(r"FAIL uncovered: (.+?) > ")
AFTER_PROMOTION = (re.compile(r"FAIL index\.json was built for another release; run build"),
                   re.compile(r"FAIL generated file out of date: Knowledge/(INDEX\.md|MENU\.md|index\.json); run build"))


def stale_ok(payload: Path, line: str) -> str | None:
    m = STALE.match(line)
    try:
        card = js(payload / "Knowledge/data/cards" / f"{m.group(1)}.json")
        source = card["claims"][int(m.group(2))]["source"]
    except (OSError, ValueError, KeyError, IndexError, AttributeError) as ex:
        return f"claim not found: {ex!r}"
    path = source.get("path")
    if path not in bp.TARGETS + bp.NONSTABLE_FILES:
        return f"cites {path}, which neither this payload nor the non-Stable edit changes"
    text = (payload / path).read_bytes().decode("utf-8")
    if " ".join(str(source.get("quote", "")).split()) not in " ".join(text.split()):
        return "its quote is no longer in the file"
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
    broken = sorted({(m.group(1), int(m.group(2))) for ln in new if (m := BROKEN.match(ln))})
    want_broken = sorted((c, i) for c, ix in EXPECTED_BROKEN.items() for i in ix)
    if broken != want_broken:
        bad.append(f"broken claims differ from the expected list: extra {sorted(set(broken) - set(want_broken))}, "
                   f"missing {sorted(set(want_broken) - set(broken))}")
    uncovered = [ln for ln in new if UNCOVERED.match(ln)]
    wrong_unc = [ln for ln in uncovered if UNCOVERED.match(ln).group(1) not in EXPECTED_UNCOVERED]
    if wrong_unc:
        bad.append(f"uncovered sections other than the new notes: {wrong_unc}")
    stale = [ln for ln in new if STALE.match(ln)]
    stale_bad = [f"{ln} ({stale_ok(payload, ln)})" for ln in stale if stale_ok(payload, ln) is not None]
    if stale_bad:
        bad.append(f"section changed claims that are not a plain re-read: {stale_bad[:10]}")
    index = [ln for ln in new if any(rx.match(ln) for rx in AFTER_PROMOTION)]
    other = [ln for ln in new if ln not in set(uncovered + stale + index) and not BROKEN.match(ln)]
    if other:
        bad.append(f"other new lines: {other}")
    if eb != "0" or lb:
        bad.append(f"the base copy's knowledge check is not clean (exit {eb}, {len(lb)} lines)")
    stale_claims: dict[str, list[int]] = {}
    for ln in stale:
        m = STALE.match(ln)
        stale_claims.setdefault(m.group(1), []).append(int(m.group(2)))
    by_source: dict[str, list[str]] = {}
    for card, ix in stale_claims.items():
        doc = js(payload / "Knowledge/data/cards" / f"{card}.json")
        for i in ix:
            by_source.setdefault(doc["claims"][i]["source"]["path"], []).append(f"{card}[{i}]")
    MEASURED["knowledge"] = {"base_exit": eb, "payload_exit": ep, "new_lines": len(new), "gone_lines": gone,
                             "broken_claims_to_requote": EXPECTED_BROKEN,
                             "broken_lines": [ln for ln in new if BROKEN.match(ln)],
                             "section_changed_claims_to_ack": len(stale),
                             "section_changed_cards": sorted(stale_claims),
                             "section_changed_claims": stale_claims, "section_changed_by_source": by_source,
                             "section_changed_lines": stale,
                             "uncovered": [ln[len("FAIL uncovered: "):] for ln in uncovered],
                             "index_rebuild_lines": index,
                             "payload_summary": [ln for ln in rawp.splitlines() if re.match(r"\d+ cards", ln)]}
    (C / "evidence" / "knowledge-check-diff.json").write_text(scrub(json.dumps(MEASURED["knowledge"], indent=1)) + "\n",
                                                             encoding="utf-8")
    case("EV-KNOWLEDGE", not bad,
         f"python -B awbp/awbp.py knowledge check on both copies (base exit {eb} with no problem, payload exit {ep}); new "
         f"lines on the payload copy: {len(new)}, all expected after promotion: {len(broken)} claim whose quote this "
         "release removes (rule-enforce-hard-boundaries-mechanically claim 1 quoted the Core line saying hooks must fail "
         f"closed; re-quote it and rewrite the card's summary and do[1] to D6); {len(stale)} claims in "
         f"{len(stale_claims)} cards whose source section this payload changes and whose quote is still in it "
         f"({ {k: v for k, v in by_source.items()} }; re-read and ack); {len(uncovered)} uncovered section "
         f"({', '.join(ln[len('FAIL uncovered: '):] for ln in uncovered)}); {len(index)} index rebuild lines; lines "
         f"gone: {len(gone)}; list in evidence/knowledge-check-diff.json" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- the battery (run_verify.py)

def merged_suites(dirp: Path, label: str) -> dict:
    results, seen = {}, []
    for s in sorted(dirp.glob(f"{label}-awbp-suites-*.json")):
        d = js(s)
        seen.append(d.get("shard"))
        results.update(d["results"])
    return {"shards": seen, "results": results}


def only_expected_broken(tail: str) -> bool:
    fails = [ln for ln in tail.splitlines() if re.match(r"\s*FAIL\s{2}", ln)]
    if len(fails) != 1:
        return False
    named = re.findall(r"([a-z0-9-]+): claims\[(\d+)\]", "\n".join(fails))
    return bool(named) and all(int(i) in EXPECTED_BROKEN.get(c, []) for c, i in named)


def check_battery(dirp: Path) -> None:
    b, p = merged_suites(dirp, "base"), merged_suites(dirp, "payload")
    per = {k: (v.get("status"), v["passed"], v["failed"]) for k, v in b["results"].items()}
    per_p = {k: (v.get("status"), v["passed"], v["failed"]) for k, v in p["results"].items()}
    added = {k: per_p[k] for k in set(per_p) - set(per)}
    changed = {k: (per.get(k), per_p.get(k)) for k in set(per) & set(per_p) if per.get(k) != per_p.get(k)}
    reruns_path = C / "evidence" / "suite-reruns.jsonl"
    reruns = [json.loads(ln) for ln in reruns_path.read_text(encoding="utf-8").splitlines() if ln.strip()] \
        if reruns_path.exists() else []
    knowledge_expected = any(c["id"] == "EV-KNOWLEDGE" and c["verdict"] == "PASS" for c in CASES)
    flaky, gated, broken_gated, rerun_ok, unskipped, unexplained = {}, {}, {}, {}, {}, {}
    for k, (vb, vp) in sorted(changed.items()):
        source = LIVE / "awbp" / "tests" / k
        skips_on_knowledge = source.is_file() and "knowledge check has problems right now" in source.read_text(encoding="utf-8")
        if vb and vp and vb[0] == "PASS" and vp[0] == "SKIP" and skips_on_knowledge and knowledge_expected:
            gated[k] = (vb, vp)
            continue
        if vb and vp and vb[0] == "PASS" and vp[0] == "FAIL" and vp[2] == 1 and knowledge_expected and \
                only_expected_broken(p["results"][k].get("tail") or ""):
            broken_gated[k] = {"battery": (vb, vp), "failing_check": scrub(next(
                ln.strip()[:300] for ln in p["results"][k]["tail"].splitlines() if re.match(r"\s*FAIL\s{2}", ln)))}
            continue
        if vb and vp and vb[0] == "SKIP" and vp[0] == "PASS" and vb[1:] == vp[1:] and \
                "check-secret-hygiene.ps1" in (b["results"][k].get("reason") or ""):
            # the suite skipped its parity part only because the Stable script lacked value_check (item 5)
            unskipped[k] = {"battery": (vb, vp), "base_skip_reason": b["results"][k].get("reason")}
            continue
        rb = [r for r in reruns if r["suite"] == k and r["copy"] == "cb"]
        rp = [r for r in reruns if r["suite"] == k and r["copy"] == "cp"]
        if vb and vp and {vb[0], vp[0]} <= {"PASS", "FAIL"} and rb and rp and any(r["exit"] == 0 for r in rb) \
                and any(r["exit"] == 0 for r in rp):
            flaky[k] = {"battery": (vb, vp), "reruns": {c: [r["summary"] for r in reruns if r["suite"] == k and r["copy"] == c]
                                                        for c in ("cb", "cp")}}
            continue
        if vb and vp and vb[0] == vp[0] == "PASS" and rp and all(r["exit"] == 0 for r in rp):
            # only the count of checks differs, both green; the re-runs on the payload copy pass
            rerun_ok[k] = {"battery": (vb, vp), "payload_reruns": [r["summary"] for r in rp]}
            continue
        unexplained[k] = (vb, vp)
    red_both = sorted(k for k in per if per[k][0] not in ("PASS", "SKIP") and per_p.get(k, ("",))[0] not in ("PASS", "SKIP"))
    red_both_same = all(per[k] == per_p.get(k) for k in red_both)
    nb, np_ = len(per), len(per_p)
    gb = sum(v[0] in ("PASS", "SKIP") for v in per.values())
    gp = sum(v[0] in ("PASS", "SKIP") for v in per_p.values())
    MEASURED["suites"] = {"base": {"suites": nb, "green_or_skip": gb,
                                   "red": sorted(k for k, v in per.items() if v[0] not in ("PASS", "SKIP")),
                                   "checks_passed": sum(v[1] or 0 for v in per.values()),
                                   "checks_failed": sum(v[2] or 0 for v in per.values())},
                          "payload": {"suites": np_, "green_or_skip": gp,
                                      "red": sorted(k for k, v in per_p.items() if v[0] not in ("PASS", "SKIP")),
                                      "checks_passed": sum(v[1] or 0 for v in per_p.values()),
                                      "checks_failed": sum(v[2] or 0 for v in per_p.values())},
                          "shards": {"base": b["shards"], "payload": p["shards"]}, "added_on_payload": added,
                          "flaky": flaky, "knowledge_gated_skip": gated, "knowledge_gated_fail": broken_gated,
                          "count_differs_reruns_green": rerun_ok, "unskipped_by_payload": unskipped, "red_on_both": red_both, "unexplained": unexplained}
    ok = not unexplained and set(added) == NEW_SUITES and all(v[0] == "PASS" for v in added.values()) \
        and set(per) <= set(per_p) and red_both_same and len(b["shards"]) == 4 and sorted(b["shards"]) == sorted(p["shards"])
    case("EV-AWBP-SUITES", ok,
         f"every awbp/tests suite on both copies through the copy's own run_all.py (run_command, judge, fresh sandbox per "
         f"suite; 4 shards by name): base {gb}/{nb} PASS or SKIP ({MEASURED['suites']['base']['checks_passed']} checks "
         f"passed, {MEASURED['suites']['base']['checks_failed']} failed), payload {gp}/{np_} "
         f"({MEASURED['suites']['payload']['checks_passed']} passed, {MEASURED['suites']['payload']['checks_failed']} failed); "
         f"the payload copy adds {added} (the non-Stable suite); red on both copies with the same counts (not this "
         f"payload's): {red_both}; every other suite identical in status and counts, apart from these"
         + (f"; skipped on the payload copy only because its knowledge check lists the expected after promotion lines "
            f"(EV-KNOWLEDGE): {gated}" if gated else "")
         + (f"; failing on the payload copy only in a check that names exactly the expected broken claim: {broken_gated}"
            if broken_gated else "")
         + (f"; differing in one battery run and passing on both copies in sandboxed re-runs (flaky, "
            f"evidence/suite-reruns.jsonl): {flaky}" if flaky else "")
         + (f"; green on both with a different check count, green again in payload re-runs: {rerun_ok}" if rerun_ok else "")
         + (f"; skipped on the base copy only because the 0.7.4 secret hygiene script lacks value_check, and run in "
            f"full on the payload copy with the same counts (item 5): {unskipped}" if unskipped else "")
         + (f"; unexplained differences: {unexplained}" if unexplained else ""))
    # Evals
    rows, ok = [], True
    for name in ("run-evals", "run-model-routing", "test-runtime-controls", "test-security-hooks"):
        rb, rp = js(dirp / f"base-{name}.json"), js(dirp / f"payload-{name}.json")
        ib = {r["id"]: bool(r.get("passed")) for r in rb["results"]}
        ip = {r["id"]: bool(r.get("passed")) for r in rp["results"]}
        lost = sorted(k for k in ib if k not in ip)
        regressed = sorted(k for k in ib if ib[k] and k in ip and not ip[k])
        added_ids = sorted(k for k in ip if k not in ib)
        want_added = sorted(NEW_SECURITY_HOOK_CASES) if name == "test-security-hooks" else []
        good = not lost and not regressed and rp["failed"] == 0 and not rp.get("skipped") \
            and all(ip[k] for k in added_ids) and added_ids == want_added
        ok &= good
        rows.append(f"{name} {rp['passed']}/{rp['passed'] + rp['failed']} (base {rb['passed']}/{rb['passed'] + rb['failed']}"
                    f"{'; added and passing: ' + str(added_ids) if added_ids else ''}"
                    f"{'; LOST ' + str(lost) if lost else ''}{'; REGRESSED ' + str(regressed) if regressed else ''})")
    pb, pp = js(dirp / "base-check-platform-portability.json"), js(dirp / "payload-check-platform-portability.json")
    good = pp["failed"] == pb["failed"] == 0 and pp["passed"] == pb["passed"] and len(pp["findings"]) == len(pb["findings"]) == 0
    ok &= good
    rows.append(f"check-platform-portability {pp['passed']}/{pp['passed'] + pp['failed']} (base {pb['passed']}/"
                f"{pb['passed'] + pb['failed']}), findings {len(pp['findings'])} and {len(pb['findings'])}")
    MEASURED["evals"] = rows
    case("EV-EVALS", ok, "Evals on both copies, sandboxed, payload then base in brackets; the payload copy never loses "
                         "or regresses a case, fails none, skips none, and adds exactly the three pre-push cases for G3 "
                         "and G11: " + "; ".join(rows))

    def doctor(label):
        raw = (dirp / f"{label}-doctor.stdout.txt").read_text(encoding="utf-8").split("--- stderr ---")[0]
        d = json.loads(raw)
        return d, {c["id"]: (c["status"], c["message"]) for c in d["checks"]}
    (dbh, db), (dph, dp) = doctor("base"), doctor("payload")
    diff = {k: (db.get(k, ("-",))[0], dp.get(k, ("-",))[0]) for k in set(db) | set(dp)
            if db.get(k, ("-",))[0] != dp.get(k, ("-",))[0] and k != "knowledge-layer"}
    sm = dp.get("stable-manifest", ("?", ""))
    kl = (db.get("knowledge-layer", ("?",))[0], dp.get("knowledge-layer", ("?",))[0])
    ok = not diff and sm[0] == "PASS" and f"release={REL}" in sm[1] and dbh["passed"] and dph["passed"] \
        and dbh["failures"] == dph["failures"] == 0
    MEASURED["doctor"] = {"base": {"failures": dbh["failures"], "warnings": dbh["warnings"]},
                          "payload": {"failures": dph["failures"], "warnings": dph["warnings"]},
                          "knowledge_layer": kl, "stable_manifest": sm}
    case("EV-DOCTOR", ok,
         f"tools/doctor.ps1 on both copies, sandboxed: passed on both, failures {dbh['failures']} and {dph['failures']}, "
         f"warnings {dbh['warnings']} and {dph['warnings']}; same status for every check except knowledge-layer "
         f"({kl[0]} then {kl[1]}, the expected after promotion lines of EV-KNOWLEDGE); payload stable-manifest {sm[0]} "
         f"'{sm[1]}'" + (f"; differences: {diff}" if diff else ""))


# ---------------------------------------------------------------- the pre-push hook (item 1, G-001-12)

def cli_flags(copy: Path, script: str, key: str) -> set[str]:
    code, so, se = run([sys.executable, "-B", str(copy / "awbp" / script), "--help"], copy, key)
    return set(re.findall(r"(--[a-z][a-z-]*)", so)) if code == 0 else set()


def check_pre_push(base: Path, payload: Path, dirp: Path) -> None:
    bad = []
    hook = (payload / "Claude/templates/pre-push").read_bytes().decode("utf-8")
    calls = re.findall(r'"\$py" -B "\$script" ([^<\n]*)<', hook)
    used = {"client_identifiers.py": {"--root", "--diff", "--head", "--mode"}, "dependency_names.py": {"--root", "--diff", "--head"},
            "secret_scan.py": {"--root", "--diff", "--head"}, "test_integrity.py": {"--repo", "--base", "--head"}}
    flags = {s: cli_flags(payload, s, f"cf{i}") for i, s in enumerate(used)}
    for script, need in used.items():
        if not need <= flags[script]:
            bad.append(f"{script} --help lacks {sorted(need - flags[script])}")
    if "--mode warn" not in hook or "client_identifiers dependency_names; do" not in hook:
        bad.append("the hook does not run both checks, or not the client check with --mode warn")
    if not re.search(r"(?m)^# earned-green-pre-push v2$", hook) or "\r" in hook:
        bad.append("the hook is not marked v2 or is not LF")
    rep = js(dirp / "pre-push-hook.json")
    pay, bas = rep["payload"], rep["base"]
    if pay["exit"] != 0 or not pay["summary"].endswith(" 0 failed"):
        bad.append(f"the suite on the payload copy: {pay}")
    if bas["exit"] == 0:
        bad.append(f"the suite passes on the base copy too, so it does not see the change: {bas}")
    missed = [k for k, v in rep["mutants"].items() if not v.get("caught")]
    if missed or rep["caught"] != rep["mutant_count"]:
        bad.append(f"mutants not caught: {missed}")
    MEASURED["pre_push_hook"] = {"payload": pay["summary"], "base": bas["summary"], "base_fails": bas["fails"],
                                 "mutants": {k: v.get("summary") for k, v in rep["mutants"].items()},
                                 "caught": f"{rep['caught']} of {rep['mutant_count']}", "command_lines": calls}
    case("EV-PRE-PUSH-HOOK", not bad,
         "awbp/tests/test_pre_push_hook.py (the non-Stable suite) runs the hook awbp/repo_setup.py --apply installs from "
         "the copy's own Claude/templates/pre-push into a scratch clone, and git runs it on real pushes to a local bare "
         f"remote: on the payload copy {pay['summary']}; the same suite against the base copy {bas['summary']} (the "
         "0.7.4 hook runs neither check), so it is seen red before green; mutants of the payload hook caught "
         f"{rep['caught']} of {rep['mutant_count']} ({ {k: v.get('summary') for k, v in rep['mutants'].items()} }); the "
         "hook's command lines use only options each script's --help lists, and the client check runs with --mode warn"
         + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- init parity and secret hygiene

def check_init_parity(dirp: Path) -> None:
    rep = js(dirp / "init-parity.json")
    variants = rep["variants"]
    bad = list(rep["problems"])
    if len(variants) != 12:
        bad.append(f"{len(variants)} variants, expected 12")
    refused = [v["variant"] for v in variants if v["refused"]]
    if refused != ["different-settings -InstallHooks"]:
        bad.append(f"refused variants {refused}")
    eff = rep.get("new_option_effects", {})
    MEASURED["init_parity"] = {"variants": [{k: v[k] for k in ("variant", "plan_hash", "counts", "refused", "tool_pages")}
                                            for v in variants],
                               "new_option_effects": {k: (len(v) if isinstance(v, list) else v) for k, v in eff.items()},
                               "refusals": {k: v["exit"] for k, v in rep.get("refusals", {}).items()}}
    case("EV-INIT-PARITY", not bad,
         "on the payload copy, sandboxed, for 7 fixture repositories (the 0.7.4 five, a monorepo with two FastAPI "
         "projects, a real git worktree whose hooks folder is shared) in 12 variants: tools/init.ps1 -PlanJson, "
         "awbp/repo_setup.py --plan-json and the MCP tool eg_repo_setup (stdio, every page) give the same plan_hash, rows, "
         f"notes, refusal and content; init applied for real on the 5 original fixtures writes as planned; -ProjectDir "
         f"backend chooses backend (default: {eff.get('project_dir_default')!r}); a shared hooks folder gets a warning and "
         f"no pre-push row by default and one row with -SharedHooks; init refuses -Global with either option and "
         f"-SharedHooks with -NoHooks before the planner runs ({MEASURED['init_parity']['refusals']})"
         + (f"; problems: {bad}" if bad else ""))


def check_secret_hygiene(dirp: Path) -> None:
    s = js(dirp / "secret-hygiene-summary.json")
    runs = s["runs"]
    bad = []
    if not s["payload_equals_python"]:
        bad.append(f"payload findings differ from secret_scan.py: only ps {s['payload_only'][:3]}, only py {s['python_only'][:3]}")
    if not s["payload_subset_of_base"] or s["base_only_over_reports"] < 1:
        bad.append("the new script does not report a strict subset of the old one")
    if runs["payload"].get("schema_version") != 2 or runs["payload"].get("pattern_file") != "awbp/secret-patterns.json":
        bad.append("the payload report is not schema_version 2 on awbp/secret-patterns.json")
    if set(s["finding_keys_payload"]) - {"path", "reason", "pattern", "line", "fingerprint"}:
        bad.append(f"a finding carries more than path, reason, pattern, line and fingerprint: {s['finding_keys_payload']}")
    MEASURED["secret_hygiene"] = {k: s[k] for k in ("payload_findings", "base_findings", "python_findings",
                                                    "base_only_by_pattern", "remaining_by_pattern")}
    MEASURED["secret_hygiene"]["remaining_files"] = len(s["remaining_by_file"])
    MEASURED["secret_hygiene"]["exits"] = {k: v.get("exit") for k, v in runs.items()}
    case("EV-SECRET-HYGIENE", not bad,
         "Evals/tools/check-secret-hygiene.ps1 with the shipped allowlist, sandboxed, git listing each copy through an "
         f"empty repository outside it: the 0.7.5 script on the payload copy reports {s['payload_findings']} findings, "
         f"exactly the {s['python_findings']} that awbp/secret_scan.py --files --only secrets reports on the same copy "
         f"(path, line, pattern, fingerprint); the 0.7.4 script on the base copy reports {s['base_findings']}, the same "
         f"{s['payload_findings']} plus {s['base_only_over_reports']} over reports ({s['base_only_by_pattern']}), the value "
         "check it did not read (F-080); findings carry path, line, pattern, reason and a masked fingerprint only. Not "
         f"claimed: a clean scan. Both scripts and the Python scan still exit 1 on this tree ({runs['payload'].get('exit')}, "
         f"{runs['base'].get('exit')}, {runs['python'].get('exit')}): the remaining findings ({s['remaining_by_pattern']} in "
         f"{len(s['remaining_by_file'])} files) are the pattern list's own (non-Stable awbp/secret-patterns.json), shared "
         "with every scanner that reads it" + (f"; problems: {bad}" if bad else ""))


# ---------------------------------------------------------------- no machine paths

def home_forms() -> list[str]:
    home = str(Path.home())
    forms = {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}
    if len(home) > 2 and home[1] == ":":
        forms.add("/" + home[0].lower() + home[2:].replace("\\", "/"))
        forms.add("/mnt/" + home[0].lower() + home[2:].replace("\\", "/"))
    return sorted(f for f in forms if f)


def scan_package() -> list[str]:
    user = getpass.getuser().lower()
    forms = [f.lower() for f in home_forms()]
    generic = re.compile(r"[A-Za-z]:\\{1,2}Us" + r"ers\\{1,2}|/ho" + r"me/[a-z]|/Us" + r"ers/[A-Za-z]")
    hits = []
    for p in sorted(C.rglob("*")):
        if not p.is_file() or p.suffix.lower() == ".pdf":
            continue
        rel = p.relative_to(C).as_posix()
        text = p.read_bytes().decode("utf-8", errors="replace")
        low = text.lower()
        if any(f in low for f in forms) or (user and re.search(r"\b" + re.escape(user) + r"\b", low)) or generic.search(text):
            hits.append(rel)
    return hits


def check_machine_paths() -> None:
    hits = scan_package()
    code, so, se = run([sys.executable, "-B", "awbp/tests/test_org_machine_agnostic.py"], LIVE, "ma", 900)
    m = re.findall(r"(\d+) passed, (\d+) failed", so)
    summary = f"{m[-1][0]} passed, {m[-1][1]} failed" if m else "no summary"
    fails = [scrub(ln.strip()[:300]) for ln in so.splitlines() if ln.strip().startswith("FAIL")][:5]
    # A live failure outside this package is recorded, not this candidate's: the check is that the package adds none.
    ours = [f for f in fails if "candidate-packages/2026-10-05-stable-0-7-5" in f or "2026-10-05-stable-0-7-5" in f]
    ok = not hits and bool(m) and not ours
    MEASURED["machine_agnostic_live"] = {"exit": code, "summary": summary, "fails": fails}
    case("EV-NO-MACHINE-PATHS", ok,
         "every text file in this candidate package (scripts, evidence, payload, drafts, reports; the PDF is checked as "
         "its markdown source) names no home folder of this machine in any form, no user name and no absolute user "
         f"folder{': hits ' + str(hits) if hits else ''}; awbp/tests/test_org_machine_agnostic.py on the live "
         f"repository, sandboxed, after this evidence was written: exit {code}, {summary}"
         + (f"; its failures, none in this package: {fails}" if fails and not ours else "")
         + (f"; failures in this package: {ours}" if ours else ""))


ORDER = ["EV-PAYLOAD-FILES", "EV-MANIFEST-SHAPE", "EV-NONSTABLE-EDITS", "EV-NOTES-TEXT", "EV-TEXT-EDITS",
         "EV-KNOWLEDGE", "EV-AWBP-SUITES", "EV-EVALS", "EV-DOCTOR", "EV-PRE-PUSH-HOOK", "EV-INIT-PARITY",
         "EV-SECRET-HYGIENE", "EV-NO-MACHINE-PATHS"]


def finalize_notes_numbers() -> None:
    blocking = [c for c in CASES if c["blocking"]]
    passed = sum(c["verdict"] == "PASS" for c in blocking)
    notes = (HERE / "payload" / bp.NOTES).read_text(encoding="utf-8")
    m = re.search(r"\(evidence/promotion-evals\.json, (\d+) of (\d+) blocking checks\)", notes)
    row = next(c for c in CASES if c["id"] == "EV-NOTES-TEXT")
    row["evidence"] = row["evidence"].split("; the notes' VERIFIED count")[0]
    row["evidence"] += f"; the notes' VERIFIED count equals the run: {passed} of {len(blocking)} blocking checks"
    if not m or (int(m.group(1)), int(m.group(2))) != (passed, len(blocking)):
        row["verdict"] = "FAIL"
        row["evidence"] += f"; problems: notes say {m.groups() if m else None}"


def write_report() -> dict:
    blocking = [c for c in CASES if c["blocking"]]
    report = {"schema_version": 1, "evaluated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
              "release": REL, "candidate": CANDIDATE,
              "passed": sum(c["verdict"] == "PASS" for c in blocking), "failed": sum(c["verdict"] == "FAIL" for c in blocking),
              "measured": json.loads(scrub(json.dumps(MEASURED))), "informational": [c for c in CASES if not c["blocking"]],
              "cases": blocking}
    (C / "evidence" / "promotion-evals.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--payload", required=True)
    ap.add_argument("--battery", required=True)
    a = ap.parse_args()
    base, payload, dirp = Path(a.base).resolve(), Path(a.payload).resolve(), Path(a.battery).resolve()
    for r in (base, payload):
        if r == LIVE.resolve():
            raise SystemExit("refusing the live repository")
    ROOTS.update({str(base): "<base>", str(payload): "<payload>", str(dirp): "<battery>", str(base.parent): "<scratch>"})
    (C / "evidence").mkdir(exist_ok=True)
    check_payload_files(base, payload)
    check_manifest_shape(base, payload)
    check_nonstable(base, payload)
    check_text_edits(base, payload)
    check_knowledge(dirp, payload)
    check_notes_text(base, payload)
    check_battery(dirp)
    check_pre_push(base, payload, dirp)
    check_init_parity(dirp)
    check_secret_hygiene(dirp)
    case("EV-NO-MACHINE-PATHS", True, "placeholder until the live scan runs")
    CASES.sort(key=lambda c: ORDER.index(c["id"]) if c["id"] in ORDER else 99)
    finalize_notes_numbers()
    write_report()                      # written first, so the live scan sees the evidence it vouches for
    CASES[:] = [c for c in CASES if c["id"] != "EV-NO-MACHINE-PATHS"]
    check_machine_paths()
    CASES.sort(key=lambda c: ORDER.index(c["id"]) if c["id"] in ORDER else 99)
    finalize_notes_numbers()
    report = write_report()
    for c in CASES:
        print(f"{c['verdict']:5} {c['id']}: {c['evidence'][:300]}")
    print(f"\n{report['passed']} passed, {report['failed']} failed (blocking)")
    sys.exit(1 if report["failed"] else 0)
