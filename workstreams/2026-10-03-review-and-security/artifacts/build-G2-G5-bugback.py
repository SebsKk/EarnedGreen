#!/usr/bin/env python3
"""Bug-backs for G2 (awbp/test_integrity.py) and G5 (awbp/red_on_base.py).

Each mutation puts one bug back into a COPY of awbp/ in a temp folder (never the real one), runs
the copy's own suite, and records whether the suite went red and which checks failed. A mutation
the suite does not catch is printed as MISSED and the exit code is 1.

    python -B workstreams/2026-10-03-review-and-security/artifacts/build-G2-G5-bugback.py [--json PATH]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
AWBP = REPO / "awbp"
G2 = "tests/test_test_integrity.py"
G5 = "tests/test_red_on_base.py"

# (id, file, old text, new text, suite, what the bug is)
MUTATIONS = [
    ("B1", "test_integrity.py", 'if tag in ("delete", "replace"):', 'if tag in ("delete",) and False:', G2,
     "an edited existing test line is not seen"),
    ("B2", "test_integrity.py", r'"only": re.compile(_JS_CALLEE + r"\.only\b|', r'"only": re.compile(r"(?!x)x|', G2,
     "jest and mocha .only markers are not counted"),
    ("B3", "test_integrity.py", "markers = {kind: len(pattern.findall(bare)) for kind, pattern in _JS_MARKERS.items()}",
     "markers = {kind: len(pattern.findall(code)) for kind, pattern in _JS_MARKERS.items()}", G2,
     "JS markers inside strings count"),
    ("B4", "test_integrity.py", "if old_facts is not None and new_facts.assertions < old_facts.assertions:",
     "if False:", G2, "removed assertions are not reported"),
    ("B5", "test_integrity.py", 'if totals["after"] < totals["before"]:', 'if totals["after"] > totals["before"]:', G2,
     "a drop in the test count is not reported"),
    ("B6", "test_integrity.py",
     'against = merge_base(repo, base_commit, head_commit or commit_of(repo, "HEAD")) if use_merge_base else base_commit',
     "against = base_commit", G2, "the merge base is ignored"),
    ("B7", "test_integrity.py", 'command = ["git", *safe_git._HARDENING, *args]', 'command = ["git", *args]', G2,
     "git runs without the hardening flags"),
    ("B8", "test_integrity.py", 'NEVER_APPROVABLE = {"new-only-marker"}', "NEVER_APPROVABLE = set()", G2,
     "an approval label also lets a focus marker through"),
    ("B9", "test_integrity.py", "    if head is None:\n        others", "    if head is None and False:\n        others", G2,
     "untracked files are missed in working tree mode"),
    ("B10", "test_integrity.py", '"mock_only": bool(kinds) and all(kinds)}\n    visit',
     '"mock_only": bool(kinds) and any(kinds)}\n    visit', G2, "a Python test with one real assertion counts as mock only"),
    ("B11", "test_integrity.py", "new_test = change.new is not None and is_test_file(change.new, config)",
     "new_test = (change.new is not None and is_test_file(change.new, config)) or old_test", G2,
     "a test file renamed out of the naming convention is not seen as deleted"),
    ("B12", "test_integrity.py", "if ZERO_SHA.match(remote_sha):", "if False:", G2,
     "pre-push compares a new branch with the zero sha"),
    ("C1", "red_on_base.py", 'if report["bug_fix"]["required"] and not red:', 'if report["bug_fix"]["required"] and not rows:',
     G5, "a bug fix with only green tests passes"),
    ("C2", "red_on_base.py", 'red = [row for row in rows if row["outcome"] == RED]',
     'red = [row for row in rows if row["outcome"] != GREEN]', G5, "could not run counts as red"),
    ("C3", "red_on_base.py", "    for rel in material:\n        target = base_dir / rel",
     "    for rel in []:\n        target = base_dir / rel", G5, "the head's test files are not placed in the base checkout"),
    ("C4", "red_on_base.py", 'env = {"GIT_INDEX_FILE": str(scratch / f"{name}.index")}', "env = {}", G5,
     "the base is checked out through the repository's own index"),
    ("C5", "red_on_base.py", "            os.rmdir(link)              # a junction", "            pass  # os.rmdir(link)  a junction",
     G5, "a junction link to node_modules is never removed"),
    ("C10", "red_on_base.py", "            link.unlink()", "            shutil.rmtree(link.resolve())", G5,
     "unlinking a symlinked node_modules deletes the real folder"),
    ("C11", "red_on_base.py", 'NPX_RUNNERS = (("vitest", ["vitest", "run"]),', 'NPX_RUNNERS = (("vitest", ["vitest"]),', G5,
     "vitest starts in watch mode instead of one run"),
    ("C6", "red_on_base.py", r'FIX_TITLE = re.compile(r"^\s*(?:', r'FIX_TITLE = re.compile(r"fix|(?:', G5,
     "any title containing fix (fixtures) turns on bug fix mode"),
    ("C7", "red_on_base.py", "head_dir = repo if head_commit is None else checkout(repo, head_commit, scratch, \"head\")",
     "head_dir = repo", G5, "--head is ignored and the working tree is used"),
    ("C8", "red_on_base.py", "for rel in runnable[:max_files]:", "for rel in runnable:", G5, "the cap is ignored"),
    ("C9", "red_on_base.py", "import pre_submit_gate  # noqa: E402  (the gate's new-tests-red pieces, reused, never copied)",
     "import pre_submit_gate  # noqa: E402\n_frozen_outcome = pre_submit_gate._old_code_outcome", G5,
     "a frozen copy of the gate's outcome rule instead of the gate's own (paired with the call below)"),
]
# C9 needs a second replacement: the call site uses the frozen binding.
# A mutation whose catching check is skipped on this machine, with the SKIP text that says so.
NEEDS = {"C10": "symlink branch of unlink_node_modules did not run"}
EXTRA = {"C9": ("red_on_base.py", "outcome, why = pre_submit_gate._old_code_outcome(", "outcome, why = _frozen_outcome(")}


def one(mutation: tuple, root: Path) -> dict:
    ident, rel, old, new, suite, what = mutation
    copy = root / ident / "awbp"
    shutil.copytree(AWBP, copy, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
    edits = [(rel, old, new)] + ([EXTRA[ident]] if ident in EXTRA else [])
    for path_rel, before, after in edits:
        path = copy / path_rel
        text = path.read_text(encoding="utf-8")
        if text.count(before) != 1:
            return {"id": ident, "what": what, "status": "BAD-MUTATION", "detail": f"{before[:60]!r} found "
                                                                                    f"{text.count(before)} times"}
        path.write_text(text.replace(before, after), encoding="utf-8", newline="\n")
    done = subprocess.run([sys.executable, "-B", str(copy / suite)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, cwd=root / ident)
    failed = [line[6:] for line in done.stdout.splitlines() if line.startswith("FAIL: ")]
    summary = (done.stdout.strip().splitlines() or ["(no output)"])[-1]
    caught = done.returncode != 0 and bool(failed)
    status = "CAUGHT" if caught else "MISSED"
    if not caught and ident in NEEDS and NEEDS[ident] in done.stdout:
        status = "NOT-HERE"
    return {"id": ident, "what": what, "suite": suite, "status": status,
            "summary": summary, "failed_checks": [f[:160] for f in failed][:6],
            "stderr": done.stderr.strip()[-400:] if not failed else ""}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    chosen = [m for m in MUTATIONS if not args.only or m[0] in args.only]
    root = Path(tempfile.mkdtemp(prefix="awbp-g2g5-bugback-"))
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            rows = list(pool.map(lambda m: one(m, root), chosen))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for row in rows:
        print(f"{row['status']:12} {row['id']:4} {row['what']}  [{row.get('summary', row.get('detail'))}]")
        for name in row.get("failed_checks", [])[:3]:
            print(f"               {name}")
        if row.get("stderr"):
            print(f"               stderr: {row['stderr']}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    missed = [row for row in rows if row["status"] not in ("CAUGHT", "NOT-HERE")]
    absent = [row["id"] for row in rows if row["status"] == "NOT-HERE"]
    print(f"{sum(r['status'] == 'CAUGHT' for r in rows)} caught, {len(missed)} not caught, "
          f"{len(absent)} not testable on this machine {absent}")
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())
