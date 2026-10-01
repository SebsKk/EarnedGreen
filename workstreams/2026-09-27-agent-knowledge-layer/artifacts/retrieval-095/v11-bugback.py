"""v11: put each bug back in a scratch copy of knowledge.py (in the temp folder) and show the new
test_knowledge checks go red; the control run must be green.   python -B v11-bugback.py"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parents[4] / "awbp"
SCR = Path(tempfile.mkdtemp(prefix="eg-v11-bugback-")) / "awbp"
BUGS = [
    ("RRF off by one (rank from 0)", "Fraction(1, RRF_K + rank)", "Fraction(1, RRF_K + rank - 1)"),
    ("RRF k = 0", "RRF_K = 60\n", "RRF_K = 0\n"),
    ("ties broken by reverse id", "key=lambda cid: (-fused[cid], cid))[:top]",
     "key=lambda cid: (-fused[cid], [-ord(ch) for ch in cid]))[:top]"),
    ("no top cut", "key=lambda cid: (-fused[cid], cid))[:top]", "key=lambda cid: (-fused[cid], cid))"),
    ("withdrawn and candidate cards eligible",
     'return cd.get("status") == "current" and (scope == "all" or cd.get("scope") == "portable")',
     'return cd.get("status") != "superseded" and (scope == "all" or cd.get("scope") == "portable")'),
    ("scope ignored", 'return cd.get("status") == "current" and (scope == "all" or cd.get("scope") == "portable")',
     'return cd.get("status") == "current"'),
    ("blank queries accepted", "        if not q.strip():\n            raise", "        if not q:\n            raise"),
    ("13 queries accepted", "QUERIES_MIN, QUERIES_MAX, QUERY_CHARS = 1, 12, 500", "QUERIES_MIN, QUERIES_MAX, QUERY_CHARS = 1, 13, 500"),
    ("situations counted in the size limit",
     'if k not in ("_file", "situations")}, ensure_ascii=False))', 'if k != "_file"}, ensure_ascii=False))'),
    ("situation length unchecked", "        if not (lo <= len(s) <= hi):", "        if False:"),
    ("situation count unchecked", "    if not (SITUATIONS_MIN <= len(situations) <= SITUATIONS_MAX):", "    if False:"),
    ("get_card serves situations", 'if k not in ("_file", "situations")}   # situations', 'if k != "_file"}   # situations'),
    ("queries_hit ignores top", "            if rank <= top:", "            if True:"),
    ("float fusion summed in query order", "fused.get(cid, Fraction(0)) + Fraction(1, RRF_K + rank)",
     "float(fused.get(cid, 0)) + 1 / (RRF_K + rank) + (1e-12 if n == 1 else 0)"),
]
RUNNER = """
import sys
sys.path.insert(0, r'{tests}')
import test_knowledge as T
T.test_situations_validation()
T.test_retrieve()
print(len(T.PASS), 'passed', len(T.FAIL), 'failed')
for f in T.FAIL[:2]:
    print('   ', f[:150])
"""


def main():
    (SCR / "tests").mkdir(parents=True, exist_ok=True)
    for f in SRC.glob("*.py"):
        shutil.copy(f, SCR / f.name)
    shutil.copy(SRC / "tests" / "test_knowledge.py", SCR / "tests" / "test_knowledge.py")
    original = (SRC / "knowledge.py").read_text(encoding="utf-8")
    runner = SCR / "run.py"
    runner.write_text(RUNNER.format(tests=SCR / "tests"), encoding="utf-8")
    for label, old, new in [("none (control)", "", "")] + BUGS:
        if old:
            assert original.count(old) == 1, label
        (SCR / "knowledge.py").write_text(original.replace(old, new) if old else original, encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", str(runner)], capture_output=True, text=True)
        tail = (done.stdout + done.stderr).strip().splitlines()
        print(f"{label}: {tail[-3:] if tail else '?'}")
    shutil.rmtree(SCR.parent)


main()
