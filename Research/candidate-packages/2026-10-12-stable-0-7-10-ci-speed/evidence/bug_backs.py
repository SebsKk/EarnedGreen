"""Bug backs for the Stable 0.7.10 candidate (after review RQ-0710), on a scratch copy only: put each bug back, run the tests that cover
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


SELECTOR = "awbp/test_select.py"
DOCS_IF = "        if: steps.select.outputs.docs_only != 'true'\n"
EXIT5 = ("def pytest_sessionfinish(session, exitstatus):\n"
         "    state = getattr(session.config, _KEY, None)\n"
         "    if state and state['selected'] is not None and state['dropped'] and not state['kept'] and int(exitstatus) == 5:\n"
         "        session.exitstatus = 0\n\n\n")
MUTATIONS = [
    ("D1 the Verdict passes a skipped check without the docs only condition", "speed",
     lambda: mutate(WF, 'if [ "$outcome" = "skipped" ] && [ "${DOCS_ONLY:-}" = "true" ]; then',
                    'if [ "$outcome" = "skipped" ]; then')),
    ("D2 gitleaks may be skipped on a docs only change (SECRETS in the Verdict's skip list)", "speed",
     lambda: mutate(WF, 'case " INSTALL TESTS TYPES LINT DEPS SAST MIGRATIONS " in',
                    'case " INSTALL TESTS TYPES LINT SECRETS DEPS SAST MIGRATIONS " in')),
    ("D3 a doc or image file below the top of the folder counts as docs (a prompt inside a package, R-0710-03)", "speed",
     lambda: mutate(SELECTOR, "    return len(parts) == 1 and suffix in DOC_SUFFIXES", "    return suffix in DOC_SUFFIXES")),
    ("D4 a push takes the docs only fast path", "speed",
     lambda: mutate(WF, 'elif [ "$pr" != true ] && [ "$EVENT" != merge_group ]; then say "$EVENT: everything runs"',
                    'elif false; then say "$EVENT: everything runs"')),
    ("D5 the gitleaks step is skipped on docs only", "speed",
     lambda: mutate(WF, "        id: secrets\n        continue-on-error: true\n",
                    "        id: secrets\n" + DOCS_IF + "        continue-on-error: true\n")),
    ("D6 an empty change counts as docs only", "speed",
     lambda: mutate(SELECTOR, "    if not changes:", "    if False:")),
    ("D7 a rename lists only its new path (R-0710-01)", "speed",
     lambda: mutate(SELECTOR, "        for i, rel_top in enumerate(paths):",
                    "        for i, rel_top in list(enumerate(paths))[-1:]:")),
    ("D8 any file under docs/ counts as docs (docs/conf.py, R-0710-03)", "speed",
     lambda: mutate(SELECTOR, "        return suffix in DOCS_DIR_SUFFIXES", "        return True")),
    ("O1 the reasons, with file names, go into GITHUB_OUTPUT (R-0710-02)", "speed",
     lambda: mutate(WF, '{ echo "mode=$mode"; echo "docs_only=$docs"; echo "count=$count"; echo "file=$picked"; } >> "$GITHUB_OUTPUT"',
                    '{ echo "mode=$mode"; echo "docs_only=$docs"; echo "count=$count"; echo "file=$picked"; cat "$reasons"; } >> "$GITHUB_OUTPUT"')),
    ("O2 file names echoed to the log without stop-commands (R-0710-08)", "speed",
     lambda: mutate(WF, '          echo "::stop-commands::$stop"\n', '')),
    ("C1 the cache is saved only on success (no always())", "speed",
     lambda: mutate(WF, "if: always() && steps.depcache.outcome == 'success'", "if: steps.depcache.outcome == 'success'")),
    ("C2 the cache key leaves out the caller workflow (the install command)", "speed",
     lambda: mutate(WF, ", '.github/workflows/*.yml') }}", ") }}")),
    ("C3 the cache restore is not gated on the dependency-cache input", "speed",
     lambda: mutate(WF, "if: inputs.dependency-cache && steps.select.outputs.docs_only != 'true'",
                    "if: steps.select.outputs.docs_only != 'true'")),
    ("S1 the merge queue narrows the tests too", "speed",
     lambda: mutate(WF, 'want_sel=false; [ "${ENABLED:-true}" = true ] && [ "$pr" = true ] && want_sel=true',
                    'want_sel=false; [ "${ENABLED:-true}" = true ] && want_sel=true')),
    ("S2 a failing test_select.py is read as NONE", "speed",
     lambda: mutate(WF, 'then say "test_select.py failed (exit $code): everything runs"',
                    'then decision=NONE; say "test_select.py failed (exit $code): everything runs"')),
    ("S3 the early Earned Green checkout stays in the tree during install and tests", "speed",
     lambda: mutate(WF, "            rm -rf .eg-select\n", "            true\n")),
    ("S4 the tests step does not load the selection plugin", "speed",
     lambda: mutate(WF, '}-p eg_test_selection"', '}"')),
    ("S5 mode none still runs the tests", "speed",
     lambda: mutate(WF, '          if [ "${SELECT_MODE:-}" = none ]; then', '          if false; then')),
    ("S6 the plugin turns exit 5 (no test left) into a pass (R-0710-04)", "findings",
     lambda: mutate(PLUGIN, "def pytest_terminal_summary(", EXIT5 + "def pytest_terminal_summary(")),
    ("S7 the plugin keeps every test (deselects nothing)", "findings",
     lambda: mutate(PLUGIN, "    if drop:\n", "    if False:\n")),
    ("S8 a failing or empty selected run is not rerun in full (R-0710-04)", "speed",
     lambda: mutate(WF, "                 all_tests ); then", "                 all_tests ) || true; then")),
    ("S9 test files outside the project folder do not stop the selection (R-0710-04)", "speed",
     lambda: mutate(WF, '            if [ "${outside:-0}" -gt 0 ]; then', '            if false; then')),
    ("S10 the scans reuse the early checkout path (R-0710-05)", "speed",
     lambda: mutate(WF, "          path: .eg-select\n", "          path: .eg\n")),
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
    ("I8 the secret scan's own line format is not read (R-0710-06)", "findings",
     lambda: mutate(FINDINGS, ": line (\\d+)): (.*)$", ": line (\\d+)(?!)): (.*)$")),
    ("I9 file names printed raw past the annotation cap (R-0710-08)", "findings",
     lambda: mutate(FINDINGS, "{_escape(row['path'])}:{row['line']}", "{row['path']}:{row['line']}")),
    ("W1 the shared copy differs from the template by one byte", "shared",
     lambda: mutate(SHARED, "name: eg-required\n\non:\n", "name: eg-required \n\non:\n", both=False)),
    ("W2 a new behaviour off by default in the shared workflow", "shared",
     lambda: mutate(WF, "      inline-results:\n        type: boolean\n        default: true\n",
                    "      inline-results:\n        type: boolean\n        default: false\n")),
    ("W3 test selection on by default again (it is opt in: the trial showed no gain)", "shared",
     lambda: mutate(WF, "      test-selection:\n        type: boolean\n        default: false\n",
                    "      test-selection:\n        type: boolean\n        default: true\n")),
    ("W4 with selection off the tests step still loads the plugin and sets EG_TEST_SELECTION", "speed",
     lambda: mutate(WF, "          # Selection off (the default) or every test chosen: the 0.7.9 test step, line for line.\n",
                    '          export EG_TEST_SELECTION=1 PYTEST_ADDOPTS="-p eg_test_selection"\n')),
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
