import sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import test_ci_templates as t
names = sys.argv[2:]
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
    for n in names:
        d = Path(raw) / n; d.mkdir()
        getattr(t, n)(d)
for r in t.FAIL: print("FAIL", r)
for r in t.SKIPS: print("SKIP", r)
print(len(t.PASS), "passed", len(t.FAIL), "failed")
