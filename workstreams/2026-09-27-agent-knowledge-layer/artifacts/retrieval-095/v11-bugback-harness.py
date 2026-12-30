"""v11: put harness bugs back in a scratch copy of eval_graded.py (in the temp folder) and show
test_eval_v11.py goes red; the control run must be green.   python -B v11-bugback-harness.py"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BUGS = [
    ("retrieve8 runs scope all", 'r = K.retrieve(kb, qs, scope="portable")', 'r = K.retrieve(kb, qs, scope="all")'),
    ("caller8 leaks the must items", 'pk = [{"task": t["id"], "task_text": t["task_text"]} for t in tasks]',
     'pk = [{"task": t["id"], "task_text": t["task_text"], "must": t["must_surface"]} for t in tasks]'),
    ("retrieve8 writes despite problems", '    if problems:\n        print("FAIL retrieve8', '    if False:\n        print("FAIL retrieve8'),
    ("recall counts every retrieved item as opened", "            if set(covering) & mine:", "            if covering:"),
    ("recall ignores covers", 'covering = [c for c in menu if m in (cards.get(c, {}).get("covers") or [])]',
     "covering = list(menu)"),
]


def main():
    root = Path(tempfile.mkdtemp(prefix="eg-v11-harness-bugback-"))
    repo = root / "repo"
    shutil.copytree(REPO / "awbp", repo / "awbp", ignore=shutil.ignore_patterns("__pycache__", "fixtures"))
    for rel in ("Knowledge/data/skill.template.md", "Runtime/stable/manifest.json"):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, repo / rel)
    art = repo / HERE.parent.relative_to(REPO)
    (art / "retrieval-095").mkdir(parents=True)
    shutil.copy(HERE / "test_eval_v11.py", art / "retrieval-095" / "test_eval_v11.py")
    original = (HERE.parent / "eval_graded.py").read_text(encoding="utf-8")
    try:
        for label, old, new in [("none (control)", "", "")] + BUGS:
            if old:
                assert original.count(old) == 1, label
            (art / "eval_graded.py").write_text(original.replace(old, new) if old else original, encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", str(art / "retrieval-095" / "test_eval_v11.py")],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            lines = (done.stdout + done.stderr).strip().splitlines()
            fails = [ln.strip()[:110] for ln in lines if ln.startswith("  FAIL")]
            print(f"{label}: {lines[-1] if lines else '?'} {fails[:1]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


main()
