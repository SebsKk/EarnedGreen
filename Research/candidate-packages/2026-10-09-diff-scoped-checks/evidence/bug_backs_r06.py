"""Bug backs for R-078-06 and F-168 on the scratch copy: take each fix out, run its tests, restore."""
import json, re, shutil, subprocess, sys
from pathlib import Path

COPY = Path(sys.argv[1])
HERE = Path(__file__).parent
results = []


def run(args):
    done = subprocess.run([sys.executable, "-B", *args], cwd=COPY, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800)
    fails = [l.strip() for l in done.stdout.splitlines() if l.strip().startswith("FAIL")]
    tail = [l for l in done.stdout.splitlines() if re.search(r"\d+ passed", l)]
    return fails, (tail[-1] if tail else done.stdout[-300:] + done.stderr[-300:])


def mutate(rel, old, new):
    path = COPY / rel
    keep = path.read_bytes()
    text = keep.decode("utf-8")
    assert text.count(old) == 1, (rel, old)
    path.write_bytes(text.replace(old, new).encode("utf-8"))
    return lambda: path.write_bytes(keep)


CASES = [
    ("R6a ci_templates: CRLF not read as LF before filling in", "awbp/ci_templates.py",
     '    text = text.replace("\\r\\n", "\\n")\n', "", ["HERE/run_subset.py", "awbp/tests", "test_crlf_checkout"]),
    ("R6b ci_templates: line ends compared byte for byte again", "awbp/ci_templates.py",
     "same = dest.is_file() and same_text(dest.read_bytes(), render(item, project_dir))",
     "same = dest.is_file() and dest.read_bytes() == render(item, project_dir)",
     ["HERE/run_subset.py", "awbp/tests", "test_crlf_checkout"]),
    ("F168a repo_setup: existing files hashed byte for byte again", "awbp/repo_setup.py",
     '    return sha256(data.replace(b"\\r\\n", b"\\n"))', "    return sha256(data)", ["awbp/tests/test_repo_setup.py"]),
    ("F168b repo_setup: records written before F-168 (exact bytes) no longer match", "awbp/repo_setup.py",
     'return recorded is not None and recorded in (existing["sha256"], existing.get("raw"))',
     'return recorded is not None and recorded == existing["sha256"]', ["awbp/tests/test_repo_setup.py"]),
]
for name, rel, old, new, cmd in CASES:
    undo = mutate(rel, old, new)
    try:
        fails, summary = run([str(HERE / c[5:]) if c.startswith("HERE/") else c for c in cmd])
    finally:
        undo()
    results.append({"mutation": name, "failed_checks": fails, "summary": summary, "turned_red": bool(fails)})
    print(name, "->", len(fails), "red", flush=True)
(HERE / "bugbacks-r06.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print("all red:", all(r["turned_red"] for r in results))
