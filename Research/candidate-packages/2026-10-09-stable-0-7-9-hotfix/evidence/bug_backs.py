"""Bug backs for the 0.7.9 hotfix candidate, on a scratch copy only: put each fix back out, run the tests, record
which named checks turn red, then restore the payload file. Never touches the Earned Green working tree.

    python -B bug_backs.py <scratch copy with the payload installed> <output json>

The 0.7.8 files (the tree before promotion) are read from the copy's git HEAD."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

COPY = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
PKG = Path(__file__).resolve().parents[1]
PAYLOAD = PKG / "promotion" / "payload"
WF = "awbp/templates/ci/eg-required.yml"
SCAN = "awbp/secret_scan.py"
GATE = "awbp/pre_submit_gate.py"
FILES = (WF, ".github/workflows/eg-required.yml", SCAN, GATE, "awbp/tests/test_ci_templates.py",
         "awbp/tests/test_secret_scan.py")

CI_SUBSET = """import sys, tempfile
from pathlib import Path
sys.path.insert(0, "awbp/tests")
import test_ci_templates as t
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
    t.test_diff_scoped(Path(raw))
for r in t.FAIL: print("FAIL", r)
print(len(t.PASS), "passed", len(t.FAIL), "failed")
"""
SCAN_SUBSET = """import sys, tempfile
from pathlib import Path
sys.path.insert(0, "awbp/tests"); sys.path.insert(0, "awbp")
import test_secret_scan as t
import secret_scan
root = Path(tempfile.mkdtemp(prefix="eg-bugback-")); t.sandbox(root)
for area in (t.test_setup_manifest, t.test_home_paths):
    try:
        area(secret_scan, root)
    except Exception as exc:        # a crash is a failure of that area, never a silent stop
        t.check(f"{area.__name__} ran without crashing", False, repr(exc))
for r in t.FAIL: print("FAIL", r)
print(len(t.PASS), "passed", len(t.FAIL), "failed")
"""


def restore():
    for rel in FILES:
        shutil.copyfile(PAYLOAD / rel, COPY / rel)


def head(rel):
    return subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=COPY, capture_output=True, check=True).stdout


def run(code):
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=COPY, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=1800)
    return done.stdout + done.stderr[-2000:]


def mutate_text(rel, old, new, count=1):
    path = COPY / rel
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == count, (rel, old[:80], text.count(old))
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def summarise(out):
    fails = [line[5:].split(" - ")[0] for line in out.splitlines() if line.startswith("FAIL")]
    tail = [line for line in out.splitlines() if re.search(r"\d+ passed", line)]
    return {"failed_checks": fails, "summary": tail[-1] if tail else out[-600:]}


FIX = ('          set +e\n          bash -c "$CMD" | tee "$out"\n          code=${PIPESTATUS[0]}\n          set -e\n')
OLD = '          bash -c "$CMD" | tee "$out"\n          code=${PIPESTATUS[0]}\n'


def old_lines_in(step_marker):
    """Put the 0.7.8 lines back in the one step whose note grep follows the pipeline."""
    path = COPY / WF
    text = path.read_text(encoding="utf-8")
    at = text.index(step_marker)
    start = text.rindex(FIX, 0, at)
    path.write_text(text[:start] + OLD + text[start + len(FIX):], encoding="utf-8", newline="\n")


MUTATIONS = [
    ("C1 red on base step: the 0.7.8 lines back (no set +e around the pipeline)", "ci",
     lambda: old_lines_in("note=$(grep -E '^red on base: '")),
    ("C2 client identifiers step: the 0.7.8 lines back", "ci",
     lambda: old_lines_in("note=$(grep -E '^client identifiers \\('")),
    ("C3 dependency names step: the 0.7.8 lines back", "ci",
     lambda: old_lines_in("note=$(grep -E '^dependency names \\('")),
    ("C4 the whole 0.7.8 template back", "ci",
     lambda: (COPY / WF).write_bytes(head(WF))),
    ("C5 stale base: the context step keeps pull_request.base.sha (no first parent of the merge commit)", "ci",
     lambda: mutate_text(WF, '                base="$first"\n', '')),
    ("C6 installed environment: a caller workflow new in the change is judged like any input", "ci",
     lambda: mutate_text(WF, "                  if CALLER in head_all and CALLER not in base_all:\n",
                         "                  if False:\n")),
    ("C7 no comparable base shown as NOT CHECKED, not report only", "ci",
     lambda: mutate_text(WF, 'report_only = note.startswith(("no base commit", "no comparable base"))',
                         'report_only = note.startswith("no base commit")')),
    ("H1 no home path rule (find_home_paths finds nothing)", "scan",
     lambda: mutate_text(SCAN, "    for match in HOME_PATH.finditer(text):\n", "    for match in []:\n")),
    ("H2 placeholders and example names not filtered", "scan",
     lambda: mutate_text(SCAN, "        if name.strip().lower() in HOME_PATH_PLACEHOLDERS or not name.strip(\" .\"):\n",
                         "        if False:\n")),
    ("H3 block in every file type (docs and logs block too)", "scan",
     lambda: mutate_text(SCAN, '    block = mode == "block" and home_path_blocks_in(path)\n', '    block = mode == "block"\n')),
    ("H4 the CLI blocks by default (the pre-push hook would stop a push, against D6)", "scan",
     lambda: mutate_text(SCAN, 'or os.environ.get("EG_HOME_PATHS") or "warn")', 'or os.environ.get("EG_HOME_PATHS") or "block")')),
    ("H5 the CI step does not set EG_HOME_PATHS: block", "scan",
     lambda: mutate_text(WF, "          EG_HOME_PATHS: block\n", "")),
    ("H6 the gate does not run the home path rule", "scan",
     lambda: mutate_text(GATE, 'if hasattr(_SCAN, "find_home_paths"):', 'if False:')),
    ("S1 the 0.7.8 secret_scan.py back", "scan",
     lambda: (COPY / SCAN).write_bytes(head(SCAN))),
    ("S2 diff alignment off: a manifest row in a diff is never matched to its value", "scan",
     lambda: mutate_text(SCAN, "    if text is None or '_start' not in row:\n        return None\n",
                         "    return None\n")),
    ("S3 the setup manifest treatment at any path (path check removed)", "scan",
     lambda: mutate_text(SCAN, "if fmt != 'json' or tuple(PurePosixPath(path.replace('\\\\', '/')).parts[-2:]) != _SETUP_MANIFEST_PARTS:",
                         "if fmt != 'json':")),
    ("S4 extra top level keys allowed (the exact schema check loosened)", "scan",
     lambda: mutate_text(SCAN, "if (len(top) != len(root.keys) or not set(top) <= _SETUP_MANIFEST_KEYS\n",
                         "if (len(top) != len(root.keys) or False\n")),
    ("S5 any files value accepted (no 64 hex check on every entry)", "scan",
     lambda: mutate_text(SCAN, "if not all(path_key(key) and isinstance(constant(value), str) and _DIGEST_HEX64.fullmatch(constant(value))\n                   for key, value in zip(keys, files.values)):",
                         "if not all(path_key(key) for key in keys):")),
]


def main():
    results = []
    restore()
    results.append({"mutation": "none (payload as built)", "ci": summarise(run(CI_SUBSET)),
                    "scan": summarise(run(SCAN_SUBSET))})
    print("baseline", results[0]["ci"]["summary"], "|", results[0]["scan"]["summary"], flush=True)
    for name, kind, apply in MUTATIONS:
        restore()
        apply()
        out = summarise(run(CI_SUBSET if kind == "ci" else SCAN_SUBSET))
        results.append({"mutation": name, "suite": "test_ci_templates diff-scoped area" if kind == "ci"
                        else "test_secret_scan setup manifest cases", **out, "turned_red": bool(out["failed_checks"])})
        print(name, "->", len(out["failed_checks"]), "red", flush=True)
    restore()
    OUT.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"all_red": all(r.get("turned_red") for r in results[1:])}))


if __name__ == "__main__":
    main()
