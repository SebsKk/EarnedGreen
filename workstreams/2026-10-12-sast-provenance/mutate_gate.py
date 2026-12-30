"""Bug-backs for the SAST gate's merge and provenance rules (owner ruling 2026-10-12): each mutant puts one weakness
back into a copy of the gate (never the checkout) and awbp/tests/test_sast_provenance.py must fail. The unmutated
copy must pass first.

    python -B workstreams/2026-10-12-sast-provenance/mutate_gate.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
GATE = "awbp/templates/ci/sast_gate.py"
SUITE = "awbp/tests/test_sast_provenance.py"
MUTANTS = [
    ('INJECTION_CWES = {"CWE-77", "CWE-78", "CWE-89", "CWE-94", "CWE-95"}',
     'INJECTION_CWES = {"CWE-77", "CWE-78", "CWE-89", "CWE-94", "CWE-95", "CWE-327"}', "a non-injection weakness can be proved away"),
    ('or not f["path"].endswith(".py"):', ':', "another language is read as Python"),
    ('        return False  # attributes, calls, subscripts, comprehensions: not proved',
     '        return True', "an attribute or a call counts as constant"),
    ('            if any(isinstance(n, (ast.Global, ast.Nonlocal)) and node.id in n.names for n in ast.walk(scope)):\n                return False\n',
     '', "a global statement inside the function is ignored"),
    ("        if len(binds) != 1 or not isinstance(binds[0], (ast.Assign, ast.AnnAssign)):",
     "        if not binds:", "an imported name or a name set twice counts as constant"),
    ("            return False  # some function rebinds it", "            pass", "a module name rebound by global counts"),
    ("            if not self.const(value, other, depth + 1, seen):\n                        return False\n",
     "", "a caller's value is not checked"),
    ("                        return False  # used as a value (a callback, a mapping): its callers are unknown",
     "                        continue", "a function used as a value is ignored"),
    ("                    if any(isinstance(a, ast.Starred) for a in parent.args) or any(k.arg is None for k in parent.keywords):\n                        return False\n",
     "", "a *args caller is ignored"),
    ("                    return False  # module.fn(...): not followed, so not proved", "                    continue",
     "a module.function() caller is ignored"),
    ("                                return False  # imported under another name: not followed",
     "                                pass", "an aliased import is ignored"),
    ("        return calls > 0", "        return True", "a parameter nobody calls counts as constant"),
    ("isinstance(getattr(fn, \"_eg_parent\", None), ast.ClassDef):", "False:", "a method's parameter is followed"),
    ("                and not self.mutated(where, node.id):", ":", "a collection changed in place counts as literal"),
    ("            if len(keys) != len(coll.keys):\n                return False\n", "", "a dict with ** unpacking counts"),
    ("            elif isinstance(n, (ast.For, ast.AsyncFor)) and name in _targets(n.target):",
     "            elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)) and name in _targets(n.target):",
     "a comprehension's variable counts as a binding of the function"),
    ("        if f[\"high\"] and not into[\"high\"]:\n            into[\"message\"] = f[\"message\"]  # the line reads as its most severe finding\n",
     "", "a merged line keeps the message of its first finding"),
    ("        into[\"high\"] = into[\"high\"] or f[\"high\"]", "        pass", "a merged finding loses its high severity"),
    ("into = next((g for g in out if ids and g[\"path\"] == f[\"path\"] and ids & cwe_ids(g[\"cwe\"])",
     "into = next((g for g in out if g[\"path\"] == f[\"path\"]", "findings of different weaknesses merge"),
    ("and f[\"start\"] <= g[\"end\"] and g[\"start\"] <= f[\"end\"]), None)", "), None)",
     "the same weakness on separate lines merges"),
    ("    for f in merge(findings):", "    for f in [{**x, 'rules': [x['tool'] + ' ' + x['rule']]} for x in findings]:",
     "findings are not merged"),
    ("        proved = constants_only(f, repo) if f[\"high\"] and new and have_base else None",
     "        proved = None", "nothing is ever proved"),
    ("            found = [n.args[0] for n in ast.walk(stmt) if isinstance(n, ast.Call) and n.args\n                     and isinstance(n.args[0], ast.Name)]",
     "            found = []", "a query held in a name is not followed"),
]


def run(tmp: pathlib.Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(tmp / SUITE)], cwd=tmp, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=1800)


def copy() -> pathlib.Path:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="eg-mut-gate-"))
    for rel in (GATE, SUITE):
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp / rel)
    return tmp


def main() -> int:
    tmp = copy()
    base = run(tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    if base.returncode != 0:
        print("BASELINE FAILS: fix the suite first\n" + base.stdout[-2000:])
        return 2
    print("baseline: " + base.stdout.strip().splitlines()[-1])
    killed = 0
    for old, new, what in MUTANTS:
        tmp = copy()
        f = tmp / GATE
        text = f.read_text(encoding="utf-8")
        if text.count(old) != 1:
            print(f"NOT APPLIED ({text.count(old)} matches): {what}")
            shutil.rmtree(tmp, ignore_errors=True)
            continue
        f.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        out = run(tmp)
        ok = out.returncode != 0
        killed += ok
        print(("killed   " if ok else "SURVIVED ") + what)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"gate bug-backs: {killed} of {len(MUTANTS)} killed")
    return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
