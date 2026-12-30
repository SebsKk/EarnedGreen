#!/usr/bin/env python3
"""awbp/red_on_base.py (synthesis item G5) on real throwaway git repositories.

Each case builds a git repository in a private temp folder (main holds the base, branch work the
change), runs the command, and looks at the outcome per test file: red on the base by assertion or
by a name the change adds, green on the base (proves nothing), could not run (never red); bug fix
mode by flag, label, title and commit subject; --fail-on-green; the cap; unittest, pytest and the
node test runner; the working tree and --head; that the repository's git state is untouched; that
the node_modules link is removed without touching its target; and that the outcome rules are the
gate's own, imported and not copied.

Sandboxed: HOME, USERPROFILE, TEMP, TMP, APPDATA, LOCALAPPDATA and AWBP_ANCHOR_DIR are private
folders, the environment is an allowlist, nothing touches the network, and every repository is a
temp folder this suite creates and removes.

    python -B awbp/tests/test_red_on_base.py
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
CLI = AWBP / "red_on_base.py"
PASS: list[str] = []
FAIL: list[str] = []
SKIP: list[str] = []
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def sandbox(root: Path) -> Path:
    private = {}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        private[name] = str(folder)
    kept = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    kept["PYTHONUSERBASE"] = os.environ.get("PYTHONUSERBASE") or site.getuserbase()
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(private)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    tempfile.tempdir = private["TEMP"]
    return Path(private["TEMP"])


def sh(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false",
                           "-c", "init.defaultBranch=main", *args], cwd=repo, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout


def write(repo: Path, files: dict[str, str | None]) -> None:
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def make_repo(root: Path, name: str, base: dict[str, str], head: dict[str, str | None] | None = None,
              message: str = "change", commit_head: bool = True) -> Path:
    repo = root / name
    repo.mkdir(parents=True)
    sh(repo, "init", "-q")
    sh(repo, "config", "core.autocrlf", "false")
    write(repo, base)
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "base")
    sh(repo, "checkout", "-q", "-b", "work")
    if head:
        write(repo, head)
        if commit_head:
            sh(repo, "add", "-A")
            sh(repo, "commit", "-q", "-m", message)
    return repo


def cli(repo: Path, *args: str) -> tuple[int, str, str]:
    done = subprocess.run([sys.executable, "-B", str(CLI), "--repo", str(repo), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout, done.stderr


def outcomes(report: dict) -> dict[str, str]:
    return {row["path"]: row["outcome"] for row in report["tests"]}


def git_state(repo: Path) -> dict:
    index = repo / ".git" / "index"
    return {"worktrees": sh(repo, "worktree", "list", "--porcelain"), "refs": sh(repo, "for-each-ref"),
            "status": sh(repo, "status", "--porcelain", "--untracked-files=all"),
            "index": hashlib.sha256(index.read_bytes()).hexdigest() if index.exists() else None,
            "git_entries": sorted(p.name for p in (repo / ".git").iterdir())}


UT = "import unittest\nfrom calc import {name}\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        {body}\n"
PY_BASE = {"calc.py": "def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n",
           "tests/test_mul.py": UT.format(name="mul", body="self.assertEqual(mul(2, 3), 6)")}
FIXED = {"calc.py": "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n"}
RED_TEST = {"tests/test_add.py": UT.format(name="add", body="self.assertEqual(add(1, 2), 3)")}
GREEN_TEST = {"tests/test_mul_more.py": UT.format(name="mul", body="self.assertEqual(mul(3, 3), 9)")}


def rob_pkg_test() -> str:
    """A test file that cannot run anywhere: it imports a package that does not exist."""
    return ("import unittest\nimport no_such_package_xyz\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
            "        self.assertTrue(no_such_package_xyz)\n")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-red-on-base-suite-"))
    private_temp = sandbox(root)
    sys.path.insert(0, str(AWBP))
    import red_on_base as rob
    try:
        run_cases(root, private_temp, rob)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in SKIP:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


def run_cases(root: Path, private_temp: Path, rob) -> None:
    RED, GREEN, NOT_RUN = rob.RED, rob.GREEN, rob.NOT_RUN

    # R1. A fix with a test that fails on the base by assertion: red, PASS, also as a required bug fix.
    repo = make_repo(root, "r1", PY_BASE, dict(FIXED, **RED_TEST))
    before = git_state(repo)
    report = rob.run(repo, "main")
    check("R1: the new test is red on the base by assertion", outcomes(report) == {"tests/test_add.py": RED}
          and "assertion" in report["tests"][0]["why"], report["tests"])
    check("R1: PASS and exit 0", report["verdict"] == "PASS" and report["exit_code"] == 0, report["findings"])
    code, out, _err = cli(repo, "--base", "main", "--require-red")
    check("R1: --require-red passes when a test is red", code == 0 and "red on old code: tests/test_add.py" in out,
          (code, out))
    after = git_state(repo)
    check("R1: the repository's worktrees, refs, status, index and .git entries are unchanged", before == after,
          {k: (before[k], after[k]) for k in before if before[k] != after[k]})
    check("R1: the temporary checkout is removed", not list(private_temp.glob("awbp-red-on-base-*")),
          list(private_temp.iterdir()))

    # R2. A test that passes on the base: a warning by default, a failure for a bug fix or --fail-on-green.
    repo = make_repo(root, "r2", PY_BASE, dict(FIXED, **GREEN_TEST))
    report = rob.run(repo, "main")
    check("R2: a test green on the base is reported green", outcomes(report) == {"tests/test_mul_more.py": GREEN},
          report["tests"])
    check("R2: by default it is a warning and the verdict is PASS", report["verdict"] == "PASS" and [
        (r["rule"], r["severity"]) for r in report["findings"]] == [("green-on-base", "warn")], report["findings"])
    code, out, _err = cli(repo, "--base", "main", "--require-red")
    check("R2: a required bug fix with only a green test fails, exit 1", code == 1 and "no-test-red-on-base" in out,
          (code, out))
    code, out, _err = cli(repo, "--base", "main", "--fail-on-green")
    check("R2: --fail-on-green fails, exit 1", code == 1 and "FAIL green-on-base" in out, (code, out))

    # R3. Bug fix mode from labels, a title and commit subjects; other words do not turn it on.
    repo = make_repo(root, "r3", PY_BASE, dict(FIXED, **GREEN_TEST), message="fix(calc): add adds")
    for label, kwargs, wanted in (
            ("label bug", {"labels": ["enhancement", "bug"]}, True),
            ("label regression", {"labels": ["Regression"]}, True),
            ("title fix:", {"title": "fix: add adds"}, True),
            ("title Fix word", {"title": "Fix the adder"}, True),
            ("title hotfix(scope):", {"title": "hotfix(api): x"}, True),
            ("commit subject", {"from_commits": True}, True),
            ("title feature", {"title": "feat: prefix fixtures"}, False),
            ("title fixture", {"title": "fixtures for later"}, False),
            ("label docs", {"labels": ["docs"]}, False),
            ("nothing", {}, False)):
        report = rob.run(repo, "main", **kwargs)
        check(f"R3: {label} {'turns on' if wanted else 'does not turn on'} bug fix mode",
              report["bug_fix"]["required"] is wanted and (report["verdict"] == "FAIL") is wanted, report["bug_fix"])
    code, out, _err = cli(repo, "--base", "main", "--labels", "x,bug")
    check("R3: the CLI's --labels turns it on", code == 1 and "bug label" in out, (code, out))
    code, out, _err = cli(repo, "--base", "main", "--commits")
    check("R3: the CLI's --commits turns it on", code == 1 and "fix(calc)" in out, (code, out))

    # R4. A bug fix with no test change at all fails; without bug fix mode nothing runs and it passes.
    repo = make_repo(root, "r4", PY_BASE, FIXED)
    report = rob.run(repo, "main", require_red=True)
    check("R4: a bug fix with no new or changed test fails", report["verdict"] == "FAIL"
          and "adds or modifies no test file" in json.dumps(report["findings"]), report["findings"])
    report = rob.run(repo, "main")
    check("R4: without bug fix mode, no test change passes with a note", report["verdict"] == "PASS"
          and "nothing ran" in report.get("note", ""), report)

    # R5. Red because a function the change adds is missing on the base (the gate's rule).
    repo = make_repo(root, "r5", PY_BASE, {
        "calc.py": PY_BASE["calc.py"] + "\n\ndef sub(a, b):\n    return a - b\n",
        "tests/test_sub.py": UT.format(name="sub", body="self.assertEqual(sub(3, 1), 2)")})
    report = rob.run(repo, "main", require_red=True)
    check("R5: a missing name the change adds counts as red", outcomes(report) == {"tests/test_sub.py": RED}
          and "sub, which the change adds" in report["tests"][0]["why"] and report["verdict"] == "PASS",
          report["tests"])

    # R6. A missing package the change does not add is could not run, never red; a bug fix then fails.
    repo = make_repo(root, "r6", PY_BASE, dict(FIXED, **{"tests/test_pkg.py": (
        "import unittest\nimport no_such_package_xyz\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
        "        self.assertTrue(no_such_package_xyz)\n")}))
    report = rob.run(repo, "main", require_red=True)
    check("R6: a missing package is could not run", outcomes(report) == {"tests/test_pkg.py": NOT_RUN},
          report["tests"])
    check("R6: could not run is neither red nor the author's failure: the bug fix is NOT CHECKED, exit 3",
          report["verdict"] == "NOT CHECKED" and report["exit_code"] == 3
          and "could-not-run" in [r["rule"] for r in report["findings"]]
          and "no-test-red-on-base" not in [r["rule"] for r in report["findings"]], report["findings"])

    # R17 (F-142, release 0.7.8). Test files to run and none could run on the base: NOT CHECKED, exit 3, never PASS.
    # One file that ran (red or green) decides as before; a bug fix is NOT CHECKED in that state too (R6).
    report = rob.run(repo, "main")
    check("R17: no test file could run on the base: verdict NOT CHECKED, exit 3, never PASS",
          report["verdict"] == "NOT CHECKED" and report["exit_code"] == 3 and rob.EXIT_NOT_CHECKED == 3
          and "NOT CHECKED" in report.get("note", ""), (report["verdict"], report["exit_code"], report.get("note")))
    code, out, _err = cli(repo, "--base", "main")
    first = out.splitlines()[0] if out else ""
    check("R17: the CLI exits 3 and its summary line says NOT CHECKED, not PASS",
          code == 3 and first.startswith("red on base: NOT CHECKED") and "PASS" not in first, (code, out))
    code, out, _err = cli(repo, "--base", "main", "--json")
    data = json.loads(out) if out.strip().startswith("{") else {}
    check("R17: the JSON report says NOT CHECKED with exit_code 3",
          code == 3 and data.get("verdict") == "NOT CHECKED" and data.get("exit_code") == 3, (code, out[-300:]))
    pkg_test = {"tests/test_pkg.py": rob_pkg_test()}
    report = rob.run(make_repo(root, "r17red", PY_BASE, dict(FIXED, **RED_TEST, **pkg_test)), "main")
    check("R17: one red file and one that could not run: PASS, exit 0",
          report["verdict"] == "PASS" and report["exit_code"] == 0 and report["counts"]["red"] == 1, report["counts"])
    report = rob.run(make_repo(root, "r17green", PY_BASE, dict(FIXED, **GREEN_TEST, **pkg_test)), "main")
    check("R17: one green file and one that could not run: PASS with the green warning, exit 0",
          report["verdict"] == "PASS" and report["exit_code"] == 0 and report["counts"]["green"] == 1, report["counts"])
    report = rob.run(make_repo(root, "r17none", PY_BASE, FIXED), "main")
    check("R17: no test file at all stays PASS with the nothing ran note (nothing to check is not NOT CHECKED)",
          report["verdict"] == "PASS" and report["exit_code"] == 0, report)

    # R18 (findings 67 and 71). The runner describes the repository; the file's language decides how it runs. Real
    # shapes: one prototype's *.test.js made the runner node--test for a Python repository, and a repository with no
    # recognised stack left it unset. Both turned every Python test into could not run on every change.
    node_base = {**PY_BASE, "prototype/app.test.js": "test('x', () => {})\n"}
    repo = make_repo(root, "r18a", node_base, {**FIXED, **RED_TEST})
    project = rob.project_for(repo)
    report = rob.run(repo, "main")
    check("R18: runner node--test (a prototype's *.test.js): a unittest file still runs and is red on the base",
          project["test"]["runner"] == "node--test" and outcomes(report) == {"tests/test_add.py": RED}
          and report["exit_code"] == 0, (project["test"], report["tests"]))
    repo = make_repo(root, "r18b", {"brand/calc.py": PY_BASE["calc.py"], "readme.txt": "x\n"},
                     {"brand/calc.py": FIXED["calc.py"],
                      "brand/tests/test_add.py": "import sys\nimport unittest\nsys.path.insert(0, 'brand')\n"
                                                 + RED_TEST["tests/test_add.py"]})
    project = rob.project_for(repo)
    report = rob.run(repo, "main")
    check("R18: runner unset (no recognised stack): a Python test file still runs and is red on the base",
          project["test"]["runner"] is None and outcomes(report) == {"brand/tests/test_add.py": RED}
          and report["exit_code"] == 0, (project["test"], report["tests"]))
    plain = root / "r18-plain.py"
    plain.write_text("def test_x():\n    assert False\n\n\nif __name__ == '__main__':\n    pass\n", encoding="utf-8")
    command = rob.pre_submit_gate._test_command(rob.project_detect, {"test": {"runner": "node--test"}}, plain.name, root)
    check("R18: with a runner that is not Python a __main__ block never turns the file into a plain script",
          command == ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", plain.name], command)
    try:
        command = rob.pre_submit_gate._test_command(rob.project_detect, {"test": {"runner": None}}, "app.test.ts", root)
    except rob.project_detect.UnrunnableCheck:
        command = "refused"
    check("R18: a file with no known way to run is still refused, never guessed", command == "refused", command)
    jest = root / "r18-jest"
    jest.mkdir()
    (jest / "package.json").write_text(json.dumps({"scripts": {"test": "jest --ci"}}), encoding="utf-8")
    command = rob.npx_command({"test": {"runner": "pytest"}}, jest, "web/app.test.ts")
    check("R18: a TypeScript test takes package.json's jest even when the repository's runner is pytest",
          bool(command) and command[1:] == ["--no-install", "jest", "web/app.test.ts"], command)
    check("R18: a Python test never goes to npx", rob.npx_command({"test": {"runner": "npm"}}, jest, "t/test_a.py") is None)

    # R19. A bug fix with one green file and one that could not run: the file that could not run may be the red one.
    repo = make_repo(root, "r19", {**PY_BASE}, {**GREEN_TEST, "tests/test_gap.py": "import no_such_package_eg\n"})
    report = rob.run(repo, "main", require_red=True)
    check("R19: a bug fix, one green and one that could not run: NOT CHECKED, exit 3, the note says why",
          report["verdict"] == "NOT CHECKED" and report["exit_code"] == 3 and "could not run" in report.get("note", ""),
          (report["verdict"], report.get("note")))
    repo = make_repo(root, "r19b", {**PY_BASE}, {**GREEN_TEST})
    report = rob.run(repo, "main", require_red=True)
    check("R19: a bug fix whose every test ran and passed on the base still fails, exit 1",
          report["verdict"] == "FAIL" and report["exit_code"] == 1, report["findings"])

    # R7. pytest: a plain pytest function test, through the repository's pytest.ini.
    # Probe: pytest must actually run a test in a child process under this sandbox (run_all's private
    # APPDATA can hide pytest's own dependencies even when `import pytest` works).
    probe = root / "pytest-probe"
    probe.mkdir()
    (probe / "test_probe.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    ran = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_probe.py"],
                         cwd=probe, capture_output=True, text=True, encoding="utf-8", errors="replace")
    has_pytest = ran.returncode == 0 and "1 passed" in ran.stdout
    if has_pytest:
        base = {"pytest.ini": "[pytest]\n", "calc.py": PY_BASE["calc.py"]}
        repo = make_repo(root, "r7", base, dict(FIXED, **{
            "tests/test_add.py": "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
            "tests/test_mul.py": "from calc import mul\n\n\ndef test_mul():\n    assert mul(1, 2) == 2\n"}))
        report = rob.run(repo, "main")
        check("R7: pytest: the fix test is red and the unchanged behaviour test green",
              outcomes(report) == {"tests/test_add.py": RED, "tests/test_mul.py": GREEN}, report["tests"])
        check("R7: pytest ran through python -m pytest", "pytest" in " ".join(report["tests"][0]["command"]),
              report["tests"][0].get("command"))
    else:
        SKIP.append("R7: pytest cannot run a test under this interpreter here, so the pytest case did not run "
                    f"({(ran.stdout + ran.stderr).strip()[-120:]})")

    # R8. JS with node's built-in test runner (no package.json).
    if shutil.which("node"):
        base = {"sum.js": "exports.sum = (a, b) => a - b;\nexports.neg = (a) => -a;\n",
                "neg.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\n"
                               "const { neg } = require('./sum');\ntest('neg', () => { assert.strictEqual(neg(1), -1); });\n"}
        repo = make_repo(root, "r8", base, {
            "sum.js": "exports.sum = (a, b) => a + b;\nexports.neg = (a) => -a;\n",
            "sum.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\n"
                           "const { sum } = require('./sum');\ntest('sum', () => { assert.strictEqual(sum(1, 2), 3); });\n",
            "neg.test.js": base["neg.test.js"] + "test('neg 0', () => { assert.strictEqual(neg(0), -0); });\n"})
        report = rob.run(repo, "main")
        check("R8: node --test: the fix test is red, the added behaviour-neutral test is green",
              outcomes(report) == {"sum.test.js": RED, "neg.test.js": GREEN}, report["tests"])
    else:
        SKIP.append("R8: node is not on PATH, so the JS case did not run")

    # R9. Working tree mode takes uncommitted and untracked tests; --head takes that commit's tests.
    repo = make_repo(root, "r9", PY_BASE, dict(FIXED, **RED_TEST), commit_head=False)
    report = rob.run(repo, "main", None)
    check("R9: --working-tree runs the untracked test", outcomes(report) == {"tests/test_add.py": RED}, report["tests"])
    report = rob.run(repo, "main", "HEAD")
    check("R9: HEAD mode does not see the uncommitted test", report["tests"] == [], report["tests"])
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "fix")
    # the working copy now holds a version that passes on the base (add(2, 2) is 0 there)
    write(repo, {"tests/test_add.py": UT.format(name="add", body="self.assertEqual(add(2, 2), 0)")})
    report = rob.run(repo, "main", "HEAD")
    check("R9: --head runs the committed version (red), not the working copy",
          outcomes(report) == {"tests/test_add.py": RED}, report["tests"])
    report = rob.run(repo, "main", None)
    check("R9: --working-tree runs the working copy (green)", outcomes(report) == {"tests/test_add.py": GREEN},
          report["tests"])

    # R10. The cap: only --max-files files run, the rest are named.
    repo = make_repo(root, "r10", PY_BASE, dict(FIXED, **RED_TEST, **GREEN_TEST))
    report = rob.run(repo, "main", max_files=1)
    check("R10: one file runs, the other is over the cap and warned", len(report["tests"]) == 1
          and len(report["over_cap"]) == 1 and "over-cap" in [r["rule"] for r in report["findings"]], report)

    # R11. Errors are exit 2.
    code, out, err = cli(repo, "--base", "no-such-ref")
    check("R11: an unknown base is exit 2", code == 2 and "unknown ref" in err, (code, err))
    plain = root / "plain"
    plain.mkdir()
    code, out, err = cli(plain, "--base", "main", "--json")
    check("R11: not a repository is exit 2 with a JSON error", code == 2 and json.loads(out)["verdict"] == "ERROR",
          (code, out))

    # R12. JSON output carries the documented fields.
    code, out, _err = cli(make_repo(root, "r12", PY_BASE, dict(FIXED, **RED_TEST)), "--base", "main", "--json")
    data = json.loads(out)
    check("R12: JSON has verdict, exit_code, bug_fix, tests, findings, counts", code == 0 and {
        "verdict", "exit_code", "bug_fix", "tests", "findings", "counts", "compared_with", "reused_from"} <= set(data)
          and data["counts"] == {"red": 1, "green": 0, "could_not_run": 0}, data)

    # R13. The node_modules link is removed without touching its target.
    source, target = root / "nm-src", root / "nm-dst"
    (source / "node_modules" / "pkg").mkdir(parents=True)
    (source / "node_modules" / "pkg" / "keep.txt").write_text("keep", encoding="utf-8")
    target.mkdir()
    link = rob.link_node_modules(source, target)
    if link is None:
        SKIP.append("R13: neither a symlink nor a junction could be made here")
    else:
        check("R13: the link shows the real folder", (target / "node_modules" / "pkg" / "keep.txt").is_file())
        rob.unlink_node_modules(link)
        shutil.rmtree(target)
        check("R13: after unlink and removing the scratch folder, the real node_modules is intact",
              (source / "node_modules" / "pkg" / "keep.txt").is_file() and not target.exists())
    # The symlink branch, where this machine allows a directory symlink.
    target = root / "nm-symlink"
    target.mkdir()
    try:
        os.symlink(source / "node_modules", target / "node_modules", target_is_directory=True)
    except OSError as error:
        SKIP.append(f"R13: no directory symlink could be made here ({error.__class__.__name__}), so the symlink "
                    "branch of unlink_node_modules did not run")
    else:
        rob.unlink_node_modules(target / "node_modules")
        check("R13: a symlink is removed as a link", not os.path.lexists(target / "node_modules"))
        check("R13: and the folder it pointed at is intact", (source / "node_modules" / "pkg" / "keep.txt").is_file())
    if sys.platform == "win32":
        # The junction branch (what link_node_modules falls back to without symlink rights).
        target = root / "nm-junction"
        target.mkdir()
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(target / "node_modules"), str(source / "node_modules")],
                              capture_output=True, text=True)
        if made.returncode != 0:
            SKIP.append(f"R13: no junction could be made here: {made.stderr.strip()[:100]}")
        else:
            rob.unlink_node_modules(target / "node_modules")
            check("R13: a junction is removed as a link", not os.path.lexists(target / "node_modules"))
            check("R13: and its target is intact", (source / "node_modules" / "pkg" / "keep.txt").is_file())

    # R15. Runner choice for package.json test scripts (the command only; jest, vitest and mocha are not run here).
    for script, wanted in (("jest --ci", ["jest"]), ("vitest", ["vitest", "run"]), ("mocha 'test/**/*.js'", ["mocha"]),
                           ("node --test", None)):
        folder = root / f"r15-{wanted[0] if wanted else 'none'}"
        folder.mkdir()
        (folder / "package.json").write_text(json.dumps({"scripts": {"test": script}}), encoding="utf-8")
        project = rob.project_detect.detect(folder)
        command = rob.npx_command(project, folder, "src/a.test.js")
        check(f"R15: test script {script!r} runs a file with {wanted or 'the gate command'}",
              (command is None) if wanted is None else (command[1:] == ["--no-install", *wanted, "src/a.test.js"]),
              command)
    check("R15: a Python file in a jest repository is not sent to npx",
          rob.npx_command({"test": {"runner": "npm"}}, root / "r15-jest", "tests/test_a.py") is None)

    # R16. A monorepo (ci-first-run-prep finding 9): the root is a Node package, the Python project is backend/,
    # whose tests import its modules from backend/. From the root the runner is npm and the test cannot run;
    # with --project-dir backend it runs from backend/ and is red on the base.
    mono_base = {"package.json": json.dumps({"name": "mono", "scripts": {"test": "jest"}}),
                 "backend/requirements.txt": "fastapi\n",
                 "backend/calc.py": PY_BASE["calc.py"],
                 "backend/tests/test_mul.py": PY_BASE["tests/test_mul.py"]}
    mono_head = {"backend/calc.py": FIXED["calc.py"], "backend/tests/test_add.py": RED_TEST["tests/test_add.py"]}
    repo = make_repo(root, "r16", mono_base, mono_head)
    report = rob.run(repo, "main", require_red=True)
    check("R16: from the root the backend test cannot run (its imports are from backend/), never red and never a "
          "failure of the author", outcomes(report) == {"backend/tests/test_add.py": NOT_RUN}
          and report["verdict"] == "NOT CHECKED", report["tests"])
    report = rob.run(repo, "main", require_red=True, project_dir="backend")
    check("R16: with project_dir backend the test runs from backend/ and is red on the base by assertion",
          outcomes(report) == {"backend/tests/test_add.py": RED} and report["verdict"] == "PASS"
          and report["tests"][0].get("cwd") == "backend" and report["project_dir"] == "backend", report["tests"])
    code, out, _err = cli(repo, "--base", "main", "--require-red", "--project-dir", "backend")
    check("R16: the CLI's --project-dir does the same (exit 0)", code == 0
          and "red on old code: backend/tests/test_add.py" in out, (code, out))
    code, _out, err = cli(repo, "--base", "main", "--project-dir", "../elsewhere")
    check("R16: a --project-dir outside the repository cannot be checked (exit 2)", code == 2 and "project-dir" in err,
          (code, err))
    code, _out, err = cli(repo, "--base", "main", "--project-dir", "nothere")
    check("R16: a --project-dir that is not a folder cannot be checked (exit 2)", code == 2 and "nothere" in err,
          (code, err))
    report = rob.run(make_repo(root, "r16b", PY_BASE, dict(FIXED, **RED_TEST)), "main", project_dir=".")
    check("R16: project_dir . is the root, as without it", outcomes(report) == {"tests/test_add.py": RED}
          and "cwd" not in report["tests"][0], report["tests"])

    # R14. The outcome rules are the gate's own, imported and not copied.
    import pre_submit_gate
    source_text = CLI.read_text(encoding="utf-8")
    check("R14: red_on_base uses the gate module itself", rob.pre_submit_gate is pre_submit_gate
          and rob.RED == pre_submit_gate.RED and rob.NOT_RUN == pre_submit_gate.NOT_RUN)
    check("R14: red_on_base defines no outcome rules of its own",
          "def _old_code_outcome" not in source_text and "_MISSING_NAME" not in source_text
          and "pre_submit_gate._old_code_outcome(" in source_text and "pre_submit_gate._test_command(" in source_text)
    original = pre_submit_gate._old_code_outcome
    try:
        pre_submit_gate._old_code_outcome = lambda *a, **k: (GREEN, "patched")
        report = rob.run(make_repo(root, "r14", PY_BASE, dict(FIXED, **RED_TEST)), "main")
        check("R14: patching the gate's function changes red_on_base's outcome (one implementation)",
              outcomes(report) == {"tests/test_add.py": GREEN}, report["tests"])
    finally:
        pre_submit_gate._old_code_outcome = original


if __name__ == "__main__":
    raise SystemExit(main())
