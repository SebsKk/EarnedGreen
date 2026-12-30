#!/usr/bin/env python3
"""Bug-backs for the five CI first run fixes (fix-ci-prep-findings.md): each case puts one bug back on a COPY of
awbp (with the Claude/, Knowledge/ and Runtime/stable/manifest.json the suites read beside it), runs the suite
that guards it, and must see the named check fail. The checkout is never written.

    python -B workstreams/2026-10-03-review-and-security/artifacts/fix-ci-prep-bugback.py
"""
from __future__ import annotations

import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SETUP, CI, ROB, TI = ("tests/test_repo_setup.py", "tests/test_ci_templates.py", "tests/test_red_on_base.py",
                      "tests/test_test_integrity.py")
WF = "templates/ci/eg-required.yml"
T4 = "templates/security/test_cross_tenant.py"
OLD_FORGE = '''@pytest.mark.parametrize("res", FORGE_CASES or [None], ids=lambda r: r["name"] if r else "none")
def test_forged_tenant_in_body_is_ignored(ctx, res):
    if res is None:
        pytest.skip("no resource defines forge; add one for each create that accepts a body")
'''
NEW_FORGE = '''@pytest.mark.parametrize("res", FORGE_CASES, ids=lambda r: r["name"])
def test_forged_tenant_in_body_is_ignored(ctx, res):
'''
# (defect, what is put back, file under awbp/, [(old, new)], suite, a check that must FAIL)
CASES = [
    ("1 monorepo", "the stack read from the root only (no project folder chosen)", "repo_setup.py",
     [('    project, project_notes = choose_project(files, project_dir_of(description.get("project_dir")))',
       '    project, project_notes = "", []')],
     SETUP, "T2, T3 and T4 are planned, the security tests in backend/tests/security"),
    ("1 monorepo", "describe reads root manifests only", "repo_setup.py",
     [("    for folder in folders:\n", "    for folder in [\"\"]:\n")],
     SETUP, "describe reads first level manifests"),
    ("1 monorepo", "eg_repo_setup drops project_dir", "mcp_server.py",
     [('"tests_dir",\n                                           "project_dir") if key in a}', '"tests_dir") if key in a}')],
     SETUP, "eg_repo_setup takes project_dir"),
    ("2 worktree hooks", "a shared hooks folder written silently", "repo_setup.py",
     [("    if shared and not shared_hooks:", "    if False:")],
     SETUP, "a shared hooks folder: no pre-push hook planned"),
    ("2 worktree hooks", "the hooks folder found from files only (git not asked)", "repo_setup.py",
     [("    asked = _read_git_cli(target)\n", "    asked = None\n")],
     SETUP, "core.hooksPath from the user's global config is honoured too"),
    ("3 pointer", "a machine path in the committed pointer block", "repo_setup.py",
     [('eg_root, portable=True)', 'eg_root, portable=False)')],
     SETUP, "a target that is not a sibling gets a portable block"),
    ("4 workflow", "stack detection at the root only", WF,
     [('if ls "$wd"/requirements*.txt >/dev/null 2>&1 || [ -f "$wd/pyproject.toml" ] || [ -f "$wd/setup.py" ]',
       'if ls requirements*.txt >/dev/null 2>&1 || [ -f pyproject.toml ] || [ -f setup.py ]')],
     CI, "monorepo, working-directory backend: python from backend/"),
    ("4 workflow", "the dependency audit at the root only", WF,
     [('          cd "${WD:-.}"\n          ran=false\n          if [ "$PY" = true ]; then\n            python -m pip install "pip-audit',
       '          ran=false\n          if [ "$PY" = true ]; then\n            python -m pip install "pip-audit')],
     CI, "the dependency audit runs pip-audit in backend/"),
    ("4 workflow", "red on base not told the project folder", WF,
     [(' ${EG_PROJECT_DIR:+--project-dir \\"$EG_PROJECT_DIR\\"}"', '"')],
     CI, "red on base with working-directory backend passes --project-dir"),
    ("4 workflow", "red_on_base.py runs every test from the root", "red_on_base.py",
     [("    if prefix and rel.startswith(prefix):", "    if False:")],
     ROB, "R16: with project_dir backend the test runs from backend/"),
    ("4 workflow", "setup does not fill working-directory into eg-ci.yml", "ci_templates.py",
     [('    if not project or project == "." or item.source.name != "eg-ci.yml":',
       '    if True:')],
     SETUP, "eg-ci.yml is planned with working-directory backend"),
    ("5 T4 skip", "the T4 template's skip marker", T4,
     [(NEW_FORGE, OLD_FORGE), ("if not FORGE_CASES:\n", "if False:\n")],
     TI, "I20: the install of the shipped T2 and T4 files passes test integrity with no label"),
    ("5 T4 skip", "no forge case passes silently (no stated reason needed)", T4,
     [("    assert stated, (", "    assert True or stated, (")],
     CI, "no forge case and no reason: T4 fails"),
]


def one(case):
    defect, name, rel, pairs, suite, needle = case
    tmp = Path(tempfile.mkdtemp(prefix="eg-ciprep-bb-"))
    try:
        for folder in ("awbp", "Claude", "Knowledge"):
            shutil.copytree(REPO / folder, tmp / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (tmp / "Runtime" / "stable").mkdir(parents=True)
        shutil.copy2(REPO / "Runtime/stable/manifest.json", tmp / "Runtime/stable/manifest.json")
        target = tmp / "awbp" / rel
        text = target.read_bytes().decode("utf-8")
        missing = [old for old, _new in pairs if text.count(old) != 1]
        if missing:
            return defect, name, "ANCHOR MISSING", []
        for old, new in pairs:
            text = text.replace(old, new)
        target.write_bytes(text.encode("utf-8"))
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, "-B", str(tmp / "awbp" / suite)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, cwd=str(tmp), timeout=1800)
        fails = [line.strip() for line in r.stdout.splitlines() if line.lstrip().startswith("FAIL")]
        hit = [f for f in fails if needle in f]
        return defect, name, ("CAUGHT" if hit and r.returncode != 0 else "MISSED"), fails
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    caught = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for defect, name, verdict, fails in pool.map(one, CASES):
            caught += verdict == "CAUGHT"
            print(f"{verdict:14} [{defect}] {name}: {len(fails)} check(s) failed")
            for line in fails[:3]:
                print(f"                 {line[:160]}")
    print(f"\n{caught}/{len(CASES)} bug-backs caught")
    return 0 if caught == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
