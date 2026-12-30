"""Seen failing: run each blocking case of release_evals.py on deliberately wrong inputs.

    python -B promotion/new_case_mutations.py <base-copy> <payload-copy> <battery-dir> <out.json> <scratch-dir>

Builds wrong payload folders, wrong trees and wrong battery folders under <scratch-dir>/mut (never
the live repository, never this package), runs the case functions of release_evals.py on them and
records each verdict. A control run on the real inputs must PASS; every mutation must FAIL. Every
child process is sandboxed (sandbox.env_for, B4_SCRATCH).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from dataclasses import replace
from pathlib import Path

sys.dont_write_bytecode = True
PKG = Path(__file__).resolve().parent
sys.path.insert(0, str(PKG))
import release_evals as ev  # noqa: E402

base, payload, battery = (Path(a).resolve() for a in sys.argv[1:4])
out = Path(sys.argv[4])
WORK = Path(sys.argv[5]).resolve() / "mut"
REPO = PKG.parents[3].resolve()
if WORK == REPO or REPO in WORK.parents or payload == REPO or base == REPO:
    raise SystemExit("refusing to work inside the live repository")
if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)
REAL = ev.Pkg()
ev.EVIDENCE = WORK                 # the knowledge case's list goes to scratch, never to the package
results: list[dict] = []
bp = ev.bp


def record(label: str, cid: str, fn, expect: str) -> None:
    ev.CASES.clear()
    try:
        fn()
        row = next(c for c in reversed(ev.CASES) if c["id"] == cid)
        v = {"id": cid, "verdict": row["verdict"], "evidence_tail": row["evidence"][-500:]}
    except Exception as ex:  # a case that crashes on a wrong input is recorded as FAIL with the error
        v = {"id": cid, "verdict": "FAIL", "evidence_tail": f"crashed: {ex!r}"}
    v.update({"label": label, "expected": expect, "as_expected": v["verdict"] == expect})
    results.append(v)
    print(f"{'ok ' if v['as_expected'] else 'BAD'} {v['verdict']:4} {cid}: {label}", flush=True)


def pkg_copy(name: str) -> ev.Pkg:
    d = WORK / name
    shutil.copytree(REAL.payload_dir, d / "payload")
    shutil.copyfile(REAL.promotion_manifest, d / "manifest.json")
    return ev.Pkg(payload_dir=d / "payload", promotion_manifest=d / "manifest.json", notes_text=REAL.notes_text)


def tree(name: str, parts=("Runtime", "awbp", "Router", "Core", "Knowledge", "BENCHMARKS.md")) -> Path:
    """A partial copy of the payload copy (enough for the static cases)."""
    root = WORK / name
    for rel in parts:
        src, dst = payload / rel, root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if src.is_dir() else shutil.copyfile)(src, dst)
    return root


def full(name: str) -> Path:
    root = WORK / name
    shutil.copytree(payload, root)
    return root


def edit(p: Path, old: str, new: str) -> None:
    raw = p.read_bytes().decode("utf-8")
    if "\r\n" in raw:                  # anchors are written with LF; match the file's own line ends
        old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
    if raw.count(old) != 1:
        raise SystemExit(f"mutation anchor in {p.name} found {raw.count(old)} times: {old[:60]!r}")
    p.write_bytes(raw.replace(old, new).encode("utf-8"))


def set_manifest(root: Path, fn) -> None:
    p = root / bp.MANIFEST
    m = json.loads(p.read_text(encoding="utf-8"))
    m = fn(m) or m
    p.write_bytes(bp.dump(m))


def mirror(pkg: ev.Pkg, name: str) -> Path:
    """A payload tree matching a mutated payload folder: the partial tree with the pkg's files over it."""
    root = tree(name, ("Runtime",))
    for f in pkg.payload_dir.rglob("*"):
        if f.is_file():
            dst = root / f.relative_to(pkg.payload_dir)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dst)
    return root


# ---------------------------------------------------------------- controls
record("control: real payload", "EV-PAYLOAD-FILES", lambda: ev.check_payload_files(base, payload, REAL), "PASS")
record("control: real payload", "EV-NOTES-VERBATIM", lambda: ev.check_notes_verbatim(base, payload, REAL), "PASS")
record("control: real payload", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, payload, REAL), "PASS")
record("control: real payload", "EV-MODES-WORDING", lambda: ev.check_modes_wording(base, payload, REAL), "PASS")
record("control: real payload", "EV-ROUTER-CONTINUITY", lambda: ev.check_router(base, payload, REAL), "PASS")
record("control: real payload (static facts)", "EV-J-FACTS", lambda: ev.check_j(base, payload, REAL, run_dynamic=False), "PASS")
record("control: real notes", "EV-NOTES-TEXT", lambda: ev.check_notes_text(base, payload, REAL), "PASS")
record("control: real payload", "EV-COVERAGE-CODE", lambda: ev.check_coverage_code(base, payload, REAL), "PASS")
record("control: real battery", "EV-KNOWLEDGE", lambda: ev.check_knowledge(base, payload, REAL, battery), "PASS")
for cid in ("EV-AWBP-SUITES", "EV-EVALS", "EV-DOCTOR"):
    record("control: real battery", cid, lambda: ev.check_battery(battery), "PASS")

# ---------------------------------------------------------------- EV-PAYLOAD-FILES
k = pkg_copy("pf-extra"); (k.payload_dir / "Runtime/stable/release-notes/0.5.0.md").write_bytes(b"# Release 0.5.0\r\n\r\nx\r\n")
record("a stray file in the payload", "EV-PAYLOAD-FILES", lambda: ev.check_payload_files(base, mirror(k, "pf-extra-t"), k), "FAIL")
k = pkg_copy("pf-missing"); (k.payload_dir / "Runtime/stable/release-notes/0.6.5.md").unlink()
record("a notes file missing from the payload", "EV-PAYLOAD-FILES", lambda: ev.check_payload_files(base, payload, k), "FAIL")
k = pkg_copy("pf-before")
pm = json.loads(k.promotion_manifest.read_text(encoding="utf-8"))
next(f for f in pm["files"] if f["target"].endswith("0.6.1.md"))["before_sha256"] = "0" * 64
k.promotion_manifest.write_text(json.dumps(pm, indent=2), encoding="utf-8")
record("a new file given a before hash", "EV-PAYLOAD-FILES", lambda: ev.check_payload_files(base, payload, k), "FAIL")
k = pkg_copy("pf-lf"); p = k.payload_dir / "Runtime/stable/release-notes/0.6.2.md"; p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
record("a notes file with LF line ends", "EV-PAYLOAD-FILES", lambda: ev.check_payload_files(base, mirror(k, "pf-lf-t"), k), "FAIL")

# ---------------------------------------------------------------- EV-NOTES-VERBATIM
t = tree("nv-char", ("Runtime",)); p = t / "Runtime/stable/release-notes/0.6.3.md"
p.write_bytes(p.read_bytes().replace("\u2014".encode("utf-8"), b"-", 1))
record("one character of the 0.6.3 notes normalised (em dash to hyphen)", "EV-NOTES-VERBATIM",
       lambda: ev.check_notes_verbatim(base, t, REAL), "FAIL")
t2 = tree("nv-space", ("Runtime",)); p = t2 / "Runtime/stable/release-notes/0.7.0.md"
p.write_bytes(p.read_bytes()[:-2] + b" \r\n")
record("a trailing space after the 0.7.0 paragraph", "EV-NOTES-VERBATIM", lambda: ev.check_notes_verbatim(base, t2, REAL), "FAIL")
t3 = tree("nv-twolines", ("Runtime",)); p = t3 / "Runtime/stable/release-notes/0.6.9.md"
raw = p.read_bytes(); i = raw.find(b". ", 40); p.write_bytes(raw[:i + 1] + b"\r\n" + raw[i + 2:])
record("the 0.6.9 paragraph split into two lines", "EV-NOTES-VERBATIM", lambda: ev.check_notes_verbatim(base, t3, REAL), "FAIL")
record("the 0.7.1 file does not hold the package's notes", "EV-NOTES-VERBATIM",
       lambda: ev.check_notes_verbatim(base, payload, replace(REAL, notes_text=REAL.notes_text + " Extra.")), "FAIL")

# ---------------------------------------------------------------- EV-MANIFEST-SHAPE
t = tree("ms-left", ("Runtime",)); live = json.loads((base / bp.MANIFEST).read_text(encoding="utf-8"))
set_manifest(t, lambda m: m.update(release_0_6_1_delta=live["release_0_6_1_delta"]))
record("a release_*_delta key left in the manifest", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")
t = tree("ms-map", ("Runtime",)); set_manifest(t, lambda m: m["release_notes"].pop("0.6.5"))
record("the map misses release 0.6.5", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")
t = tree("ms-releases", ("Runtime",))
set_manifest(t, lambda m: m["release_notes"].update({"0.6.8": "Runtime/releases/0.6.8/notes.md"}))
record("a map entry under Runtime/releases/", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")
t = tree("ms-notes", ("Runtime",)); set_manifest(t, lambda m: m.update(notes=m["notes"] + " "))
record("the notes key changed by one space", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")
t = tree("ms-order", ("Runtime",))
set_manifest(t, lambda m: {**{k: v for k, v in m.items() if k != "release_notes"}, "release_notes": m["release_notes"]})
record("the map moved to the end", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")
t = tree("ms-missingfile", ("Runtime",)); (t / "Runtime/stable/release-notes/0.6.7.md").unlink()
record("a map entry whose file does not exist", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")
t = tree("ms-lf", ("Runtime",)); p = t / bp.MANIFEST; p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
record("the manifest serialised with LF", "EV-MANIFEST-SHAPE", lambda: ev.check_manifest_shape(base, t, REAL), "FAIL")

# ---------------------------------------------------------------- EV-MODES-WORDING
t = tree("mw-old", ("Runtime",)); shutil.copyfile(base / bp.MODES, t / bp.MODES)
record("adaptive-modes.json left with the old wording", "EV-MODES-WORDING", lambda: ev.check_modes_wording(base, t, REAL), "FAIL")
t = tree("mw-json", ("Runtime",)); p = t / bp.MODES; p.write_bytes(p.read_bytes().replace(b'"continuity": {', b'"continuity": {,', 1))
record("adaptive-modes.json that does not parse", "EV-MODES-WORDING", lambda: ev.check_modes_wording(base, t, REAL), "FAIL")
t = tree("mw-cond", ("Runtime",))
edit(t / bp.MODES, '"durable-checkpoints", "axis": "continuity", "condition": "multi-session AND mode rank >= standard"',
     '"durable-checkpoints", "axis": "continuity", "condition": "multi-session"')
record("the durable-checkpoints condition without the rank", "EV-MODES-WORDING", lambda: ev.check_modes_wording(base, t, REAL), "FAIL")
t = tree("mw-extra", ("Runtime",))
edit(t / bp.MODES, "they never change the mode.\"", "they never change the mode, in any mode.\"")
record("another field changed too (selection_policy)", "EV-MODES-WORDING", lambda: ev.check_modes_wording(base, t, REAL), "FAIL")
t = tree("mw-sb", ("Runtime",))
edit(t / bp.MODES, "in lite, add neither", "in lite, add both")
record("the session-boundary rule says lite gets both", "EV-MODES-WORDING", lambda: ev.check_modes_wording(base, t, REAL), "FAIL")

# ---------------------------------------------------------------- EV-ROUTER-CONTINUITY
t = tree("rt-code")
edit(t / "awbp/adaptive_router.py",
     'if analysis["axes"].get("continuity") == "multi-session" and MODE_RANK[analysis["mode"]] >= 1:',
     'if analysis["axes"].get("continuity") == "multi-session":')
record("router code that gives lite the continuity capabilities", "EV-ROUTER-CONTINUITY",
       lambda: ev.check_router(base, t, REAL, key="rm1"), "FAIL")
t = tree("rt-none")
edit(t / "awbp/adaptive_router.py",
     'capabilities += ["durable-checkpoints", "session-handoff-state"]', 'pass')
record("router code that never adds them", "EV-ROUTER-CONTINUITY", lambda: ev.check_router(base, t, REAL, key="rm2"), "FAIL")

# ---------------------------------------------------------------- EV-J-FACTS
old_wording = REAL.notes_text.replace(" and it also refreshes the task's activity time (last_activity) in .agentic/task.lock", "")
record("(j) without the task.lock fact", "EV-J-FACTS",
       lambda: ev.check_j(base, payload, replace(REAL, notes_text=old_wording), run_dynamic=False), "FAIL")
record("(j) without the refusal (exit 2)", "EV-J-FACTS",
       lambda: ev.check_j(base, payload, replace(REAL, notes_text=REAL.notes_text.replace("gets exit 2 and is left unchanged", "is answered")), run_dynamic=False), "FAIL")
t = tree("j-static", ("awbp",))
edit(t / "awbp/verification_loop.py", 'if not isinstance(lock, dict) or lock.get("finished_at"):', 'if not isinstance(lock, dict):')
record("code where a finished lock is refreshed", "EV-J-FACTS", lambda: ev.check_j(base, t, REAL, run_dynamic=False), "FAIL")
jf = full("jfull")
edit(jf / "awbp/awbp.py", """    if not _answer_for_live_task(context, start):
        return EXIT_USAGE
    answer = (args.state_lives_in or "").strip()""", """    answer = (args.state_lives_in or "").strip()""")
record("code that answers for a finished or abandoned task (named test and probe run)", "EV-J-FACTS",
       lambda: ev.check_j(base, jf, REAL, run_dynamic=True), "FAIL")

# ---------------------------------------------------------------- EV-NOTES-TEXT
for label, text in [
    ("an em dash in the notes", REAL.notes_text.replace("; NO NEW STABLE MECHANISM", " \u2014 NO NEW STABLE MECHANISM")),
    ("a machine path in the notes", REAL.notes_text.replace("awbp/knowledge.py coverage_units", "Q:" + "/fictional/eg/awbp/knowledge.py coverage_units")),
    ("another headline", REAL.notes_text.replace("CLARIFICATIONS AND ONE RELOCATION", "ONE RELOCATION")),
    ("no NOT CLAIMED line", REAL.notes_text.replace("NOT CLAIMED: any correctness lift.", "")),
    ("item (2) without why", re.sub(r"Why: one rule stated two ways.*?follows the code\. ", "", REAL.notes_text)),
    ("two paragraphs", REAL.notes_text.replace(" (2) ONE DEFINITION", "\n(2) ONE DEFINITION")),
]:
    record(label, "EV-NOTES-TEXT", lambda text=text: ev.check_notes_text(base, payload, replace(REAL, notes_text=text)), "FAIL")


def numbers(text: str) -> None:
    ev.MEASURED.clear()
    ev.check_manifest_shape(base, payload, REAL)
    ev.check_knowledge(base, payload, REAL, battery)
    ev.CASES[:] = [c for c in ev.CASES if c["verdict"] == "PASS"]
    ev.CASES.extend({"id": f"DUMMY-{i}", "verdict": "PASS", "blocking": True, "evidence": ""} for i in range(9))
    ev.check_notes_text(base, payload, replace(REAL, notes_text=text))
    ev.finalize_notes_numbers(replace(REAL, notes_text=text))


record("control: the notes' numbers against a 12-case run", "EV-NOTES-TEXT", lambda: numbers(REAL.notes_text), "PASS")
record("a wrong count of claims to re-point", "EV-NOTES-TEXT",
       lambda: numbers(REAL.notes_text.replace("AFTER PROMOTION: 228 knowledge", "AFTER PROMOTION: 227 knowledge")), "FAIL")
record("a wrong manifest size", "EV-NOTES-TEXT",
       lambda: numbers(re.sub(r"The manifest is now [\d,]+ bytes", "The manifest is now 4,000 bytes", REAL.notes_text)), "FAIL")

# ---------------------------------------------------------------- EV-COVERAGE-CODE
t = tree("cov-old", ("Runtime", "awbp", "Core", "BENCHMARKS.md"))
kn = t / "awbp/knowledge.py"
src = kn.read_text(encoding="utf-8")
m = re.search(r"(?ms)^def coverage_units\(repo: Path\).*?^    return units\n", src)
old_fn = '''def coverage_units(repo: Path) -> list[tuple[str, str]]:
    units = []
    manifest = json.loads((repo / "Runtime/stable/manifest.json").read_text(encoding="utf-8-sig"))
    for k in manifest:
        if k == "notes" or re.fullmatch(r"release_\\d+_\\d+_\\d+_delta", k):
            units.append(("Runtime/stable/manifest.json", k))
    md = ["Core/runtime.md", "BENCHMARKS.md"] + sorted(
        str(p.relative_to(repo)).replace("\\\\", "/") for d in ("Core/policies", "Core/knowledge-modules")
        for p in (repo / d).glob("*.md"))
    for path in md:
        if (repo / path).exists():
            for title, level, _ in md_sections((repo / path).read_text(encoding="utf-8-sig")):
                if 1 <= level <= 3:
                    units.append((path, title))
    return units
'''
kn.write_text(src[:m.start()] + old_fn + src[m.end():], encoding="utf-8")
record("knowledge.py coverage code before this change (reads only the old keys)", "EV-COVERAGE-CODE",
       lambda: ev.check_coverage_code(base, t, REAL), "FAIL")

# ---------------------------------------------------------------- battery cases


def bat(name: str) -> Path:
    d = WORK / name
    shutil.copytree(battery, d)
    return d


d = bat("kn-crash"); (d / "payload-knowledge-check.txt").write_text("exit=2\nTraceback (most recent call last):\n  boom\n--- stderr ---\n", encoding="utf-8")
record("knowledge check crashes on the payload copy", "EV-KNOWLEDGE", lambda: ev.check_knowledge(base, payload, REAL, d), "FAIL")
d = bat("kn-nomap"); p = d / "payload-knowledge-check.txt"
p.write_text("\n".join(ln for ln in p.read_text(encoding="utf-8").splitlines() if "release-notes" not in ln), encoding="utf-8")
record("knowledge check that never sees the notes files", "EV-KNOWLEDGE", lambda: ev.check_knowledge(base, payload, REAL, d), "FAIL")
d = bat("su-red"); p = d / "payload-awbp-suites.json"; s = json.loads(p.read_text(encoding="utf-8"))
name = s["green"][0]; s["results"][name].update(status="FAIL", exit=1, failed=1); s["green"].remove(name); s["red"].append(name)
p.write_text(json.dumps(s), encoding="utf-8")
record("one suite red on the payload copy", "EV-AWBP-SUITES", lambda: ev.check_battery(d), "FAIL")
d = bat("ev-red"); p = d / "payload-run-evals.json"; s = json.loads(p.read_text(encoding="utf-8-sig")); s["failed"] = 1; s["passed"] -= 1
p.write_text(json.dumps(s), encoding="utf-8")
record("one eval failing on the payload copy", "EV-EVALS", lambda: ev.check_battery(d), "FAIL")
d = bat("dr-red"); p = d / "payload-doctor.stdout.txt"; raw = p.read_text(encoding="utf-8")
p.write_text(raw.replace("release=0.7.1", "release=0.7.0"), encoding="utf-8")
record("doctor reads another release on the payload copy", "EV-DOCTOR", lambda: ev.check_battery(d), "FAIL")

summary = {"controls": sum(r["label"].startswith("control") for r in results),
           "mutations": sum(not r["label"].startswith("control") for r in results),
           "as_expected": sum(r["as_expected"] for r in results), "total": len(results),
           "cases_with_a_failing_mutation": sorted({r["id"] for r in results if not r["label"].startswith("control")
                                                    and r["verdict"] == "FAIL"}),
           "results": results}
out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=1))
sys.exit(0 if summary["as_expected"] == summary["total"] else 1)
