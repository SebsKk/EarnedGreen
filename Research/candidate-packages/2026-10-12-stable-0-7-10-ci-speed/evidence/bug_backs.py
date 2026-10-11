"""Bug backs for the Stable 0.7.10 candidate, on a scratch copy only: put each bug back, run the tests that cover
it, record which named checks turn red, then restore the payload file. Never touches the Earned Green working tree.

    python -B bug_backs.py <scratch copy with the payload installed> <output json>
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

COPY = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
PKG = Path(__file__).resolve().parents[1]
PAYLOAD = PKG / "promotion" / "payload"
WF = "awbp/templates/ci/eg-required.yml"
SHARED = ".github/workflows/eg-required.yml"
FINDINGS = "awbp/ci_findings.py"
PLUGIN = "awbp/eg_test_selection.py"
FILES = [p.relative_to(PAYLOAD).as_posix() for p in PAYLOAD.rglob("*") if p.is_file()]

SPEED = """import sys, tempfile
from pathlib import Path
sys.path.insert(0, "awbp/tests")
import test_ci_templates as t
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
    (Path(raw) / "rt").mkdir()
    t.ENV["RUNNER_TEMP"] = (Path(raw) / "rt").as_posix()
    try:
        t.test_speed(Path(raw))
    except Exception as exc:
        t.check("speed area ran without crashing", False, repr(exc))
for r in t.FAIL: print("FAIL", r)
print(len(t.PASS), "passed", len(t.FAIL), "failed")
"""
FINDINGS_SUITE = "import runpy, sys\nsys.argv = ['x']\nrunpy.run_path('awbp/tests/test_ci_findings.py', run_name='__main__')\n"
SHARED_SUITE = "import runpy, sys\nsys.argv = ['x']\nrunpy.run_path('awbp/tests/test_shared_workflow.py', run_name='__main__')\n"
SUITES = {"speed": SPEED, "findings": FINDINGS_SUITE, "shared": SHARED_SUITE}


def restore():
    for rel in FILES:
        shutil.copyfile(PAYLOAD / rel, COPY / rel)


def run(code):
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=COPY, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=1800)
    return done.stdout + done.stderr[-2000:]


def mutate(rel, old, new, count=1, both=True):
    for target in ([rel, SHARED] if both and rel == WF else [rel]):
        path = COPY / target
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == count, (target, old[:80], text.count(old))
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def summarise(out):
    fails = [re.sub(r"^\s*FAIL\s+", "", line).split(" - ")[0] for line in out.splitlines()
             if re.match(r"^\s*FAIL\s", line)]
    tail = [line for line in out.splitlines() if re.search(r"\d+ passed", line)]
    return {"failed_checks": fails, "summary": tail[-1] if tail else out[-600:]}


DOCS_IF = "        if: steps.ctx.outputs.docs_only != 'true'\n"
MUTATIONS = [
    ("D1 the Verdict passes a skipped check without the docs only condition", "speed",
     lambda: mutate(WF, 'if [ "$outcome" = "skipped" ] && [ "${DOCS_ONLY:-}" = "true" ]; then',
                    'if [ "$outcome" = "skipped" ]; then')),
    ("D2 gitleaks may be skipped on a docs only change (SECRETS in the Verdict's skip list)", "speed",
     lambda: mutate(WF, 'case " INSTALL TESTS TYPES LINT DEPS SAST MIGRATIONS " in',
                    'case " INSTALL TESTS TYPES LINT SECRETS DEPS SAST MIGRATIONS " in')),
    ("D3 any .txt file counts as docs (requirements.txt)", "speed",
     lambda: mutate(WF, "*.md|*.markdown|*.rst|docs/*|", "*.md|*.markdown|*.rst|*.txt|docs/*|")),
    ("D4 a push takes the docs only fast path", "speed",
     lambda: mutate(WF, 'elif [ "$EVENT" = push ] || [ -z "$base" ]; then', 'elif [ -z "$base" ]; then')),
    ("D5 the gitleaks step is skipped on docs only", "speed",
     lambda: mutate(WF, "        id: secrets\n        continue-on-error: true\n",
                    "        id: secrets\n" + DOCS_IF + "        continue-on-error: true\n")),
    ("D6 an empty change counts as docs only", "speed",
     lambda: mutate(WF, 'if [ "${#changed[@]}" -eq 0 ]; then why="the change touches no file"',
                    'if false; then why="the change touches no file"')),
    ("C1 the cache is saved only on success (no always())", "speed",
     lambda: mutate(WF, "if: always() && steps.depcache.outcome == 'success'", "if: steps.depcache.outcome == 'success'")),
    ("C2 the cache key leaves out the caller workflow (the install command)", "speed",
     lambda: mutate(WF, ", '.github/workflows/*.yml') }}", ") }}")),
    ("C3 the cache restore is not gated on the dependency-cache input", "speed",
     lambda: mutate(WF, "if: inputs.dependency-cache && steps.ctx.outputs.docs_only != 'true'",
                    "if: steps.ctx.outputs.docs_only != 'true'")),
    ("S1 a push asks test_select.py (selection outside pull requests)", "speed",
     lambda: mutate(WF, 'elif [ "$EVENT" != pull_request ] && [ "$EVENT" != pull_request_target ]; then',
                    'elif false; then')),
    ("S2 a failing test_select.py is read as NONE", "speed",
     lambda: mutate(WF, 'elif [ "$code" -ne 0 ] || [ ! -s "$out" ]; then reason="test_select.py failed (exit $code): every test"',
                    'elif [ "$code" -ne 0 ] || [ ! -s "$out" ]; then mode=none; reason="test_select.py failed (exit $code): every test"')),
    ("S3 Earned Green stays in the tree during tests and scans", "speed",
     lambda: mutate(WF, 'if [ -d .eg ]; then rm -rf "$tmp/eg"; mv .eg "$tmp/eg"; fi',
                    'if [ -d .eg ]; then rm -rf "$tmp/eg"; cp -r .eg "$tmp/eg"; fi')),
    ("S4 the tests step does not load the selection plugin", "speed",
     lambda: mutate(WF, '              export PYTEST_ADDOPTS="${PYTEST_ADDOPTS:+$PYTEST_ADDOPTS }-p eg_test_selection"\n', '')),
    ("S5 mode none still runs the tests", "speed",
     lambda: mutate(WF, '          if [ "${SELECT_MODE:-}" = none ]; then', '          if false; then')),
    ("S6 the plugin keeps exit 5 when the selection leaves no test", "findings",
     lambda: mutate(PLUGIN, "        session.exitstatus = 0\n", "        pass\n")),
    ("S7 the plugin keeps every test (deselects nothing)", "findings",
     lambda: mutate(PLUGIN, "    if drop:\n", "    if False:\n")),
    ("I1 the annotation cap raised to 50 per level", "findings",
     lambda: mutate(FINDINGS, "CAP = 10\n", "CAP = 50\n")),
    ("I2 Semgrep and Bandit findings annotated on lines the change did not add", "findings",
     lambda: mutate(FINDINGS, 'and r.get("on_change", True)]', ']')),
    ("I3 the SAST gate's own annotations repeated", "findings",
     lambda: mutate(FINDINGS, 'row["annotated"] = (row["path"], row["line"], row["tool"], row["rule"]) in gate_blocks',
                    'row["annotated"] = False')),
    ("I4 the annotation text not escaped", "findings",
     lambda: mutate(FINDINGS, '    text = text.replace("%", "%25").replace("\\r", "%0D").replace("\\n", "%0A")\n', '')),
    ("I5 the inline results step can fail the job (continue-on-error removed)", "speed",
     lambda: mutate(WF, "        if: always() && inputs.inline-results\n        continue-on-error: true\n        shell: bash\n",
                    "        if: always() && inputs.inline-results\n        shell: bash\n")),
    ("I6 the Earned Green secret scan keeps no log for the inline results", "speed",
     lambda: mutate(WF, 'python -B .eg/awbp/secret_scan.py --diff "$EG_BASE" | tee "$log"',
                    'python -B .eg/awbp/secret_scan.py --diff "$EG_BASE"')),
    ("I7 gitleaks writes no JSON report", "speed",
     lambda: mutate(WF, '--exit-code 1 --report-format json --report-path "$report" .', '--exit-code 1 .')),
    ("W1 the shared copy differs from the template by one byte", "shared",
     lambda: mutate(SHARED, "name: eg-required\n\non:\n", "name: eg-required \n\non:\n", both=False)),
    ("W2 a new behaviour off by default in the shared workflow", "shared",
     lambda: mutate(WF, "      test-selection:\n        type: boolean\n        default: true\n",
                    "      test-selection:\n        type: boolean\n        default: false\n")),
]


def main():
    results = []
    restore()
    base = {name: summarise(run(code)) for name, code in SUITES.items()}
    results.append({"mutation": "none (payload as built)", **{k: v for k, v in base.items()}})
    print("baseline", {k: v["summary"] for k, v in base.items()}, flush=True)
    for name, suite, apply in MUTATIONS:
        restore()
        apply()
        out = summarise(run(SUITES[suite]))
        results.append({"mutation": name, "suite": suite, **out, "turned_red": bool(out["failed_checks"])})
        print(name, "->", len(out["failed_checks"]), "red", flush=True)
    restore()
    OUT.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"mutations": len(MUTATIONS), "all_red": all(r.get("turned_red") for r in results[1:])}))


if __name__ == "__main__":
    main()
