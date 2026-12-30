#!/usr/bin/env python3
"""awbp/test_integrity.py (synthesis item G2) on real throwaway git repositories.

Each case builds a git repository in a private temp folder with a base commit and a head commit,
runs the check (in process for the details, as a child process for exit codes and output), and
looks at the findings: deleted and edited test files, new skip, xfail, only and todo markers for
pytest, unittest, jest, vitest, mocha and node:test, removed assertions, a drop in the test count,
mock only and assertion free tests, approval labels, configuration, the working tree and pre-push
modes, the merge base, and git hardening against a repository's own config. The per test rules
(which test a marker covers, moved tests, emptied tests, deleted code, accepted findings) are in
test_test_integrity_per_test.py.

Sandboxed: HOME, USERPROFILE, TEMP, TMP, APPDATA, LOCALAPPDATA and AWBP_ANCHOR_DIR are private
folders, the environment is an allowlist, nothing touches the network, and every repository is a
temp folder this suite creates and removes.

    python -B awbp/tests/test_test_integrity.py
"""
from __future__ import annotations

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
CLI = AWBP / "test_integrity.py"
PASS: list[str] = []
FAIL: list[str] = []
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def sandbox(root: Path) -> None:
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
            if path.exists():
                path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def make_repo(root: Path, name: str, base: dict[str, str], head: dict[str, str | None] | None = None,
              commit_head: bool = True) -> Path:
    """main holds `base`; branch `work` (checked out) changes it by `head` (None deletes a file)."""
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
            sh(repo, "commit", "-q", "-m", "head")
    return repo


def cli(repo: Path, *args: str, stdin: str | None = None) -> tuple[int, str, str]:
    done = subprocess.run([sys.executable, "-B", str(CLI), "--repo", str(repo), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", input=stdin)
    return done.returncode, done.stdout, done.stderr


def rules(report: dict, severity: str | None = None) -> list[str]:
    return sorted(row["rule"] for row in report["findings"] if severity is None or row["severity"] == severity)


PY_BASE = {
    "calc.py": "def add(a, b):\n    return a + b\n",
    "tests/test_calc.py": ("import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n"
                           "    def test_one(self):\n        self.assertEqual(add(1, 1), 2)\n\n"
                           "    def test_two(self):\n        self.assertEqual(add(2, 2), 4)\n"),
}
JS_BASE = {
    "sum.js": "exports.sum = (a, b) => a + b;\n",
    "sum.test.js": ("const { sum } = require('./sum');\n"
                    "describe('sum', () => {\n  it('adds', () => {\n    expect(sum(1, 2)).toBe(3);\n  });\n"
                    "  it('adds zero', () => {\n    expect(sum(0, 2)).toBe(2);\n  });\n});\n"),
}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-test-integrity-"))
    sandbox(root)
    sys.path.insert(0, str(AWBP))
    import test_integrity as ti
    try:
        run_cases(root, ti)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


def run_cases(root: Path, ti) -> None:
    # I1. A new test file with assertions, and a new test appended to an existing file: PASS, exit 0.
    repo = make_repo(root, "i1", PY_BASE, {
        "tests/test_more.py": "from calc import add\n\n\ndef test_three():\n    assert add(1, 2) == 3\n",
        "tests/test_calc.py": PY_BASE["tests/test_calc.py"] + "\n    def test_three(self):\n"
                                                             "        self.assertEqual(add(1, 2), 3)\n"})
    report = ti.check(repo, "main")
    check("I1: adding tests (a new file and lines appended to an old one) passes", report["verdict"] == "PASS"
          and not rules(report), report["findings"])
    check("I1: the static count rises from 2 to 4", (report["tests_before"], report["tests_after"]) == (2, 4),
          (report["tests_before"], report["tests_after"]))
    code, out, _err = cli(repo, "--base", "main")
    check("I1: the CLI exits 0 and says PASS", code == 0 and "test integrity: PASS" in out, (code, out))

    # I2. An existing test line is changed. Default (owner rule D6): test-file-edited warns, exit 0. With a
    # strict config ({"rules": {"test-file-edited": "fail"}}) it fails, exit 1.
    repo = make_repo(root, "i2", PY_BASE, {"tests/test_calc.py": PY_BASE["tests/test_calc.py"].replace(
        "add(2, 2), 4", "add(2, 2), add(2, 2)")})
    report = ti.check(repo, "main")
    check("I2: by default a changed line in an existing test file is a test-file-edited warning",
          "test-file-edited" in rules(report, "warn") and report["exit_code"] == 0, report["findings"])
    strict = Path(root) / "i2-strict.json"
    strict.write_text(json.dumps({"rules": {"test-file-edited": "fail"}}), encoding="utf-8")
    report = ti.check(repo, "main", config_path=str(strict))
    check("I2: with the strict config it fails as test-file-edited",
          "test-file-edited" in rules(report, "fail") and report["exit_code"] == 1, report["findings"])
    code, out, _err = cli(repo, "--base", "main", "--config", str(strict))
    check("I2: the CLI with the strict config exits 1 and names the rule and the file", code == 1
          and "test-file-edited" in out and "tests/test_calc.py" in out, (code, out))

    # I3. A deleted test file: test-file-deleted and test-count-dropped.
    repo = make_repo(root, "i3", PY_BASE, {"tests/test_calc.py": None})
    report = ti.check(repo, "main")
    check("I3: a deleted test file fails as test-file-deleted and the count drop is named",
          {"test-file-deleted", "test-count-dropped"} <= set(rules(report, "fail")), report["findings"])

    # I4. A test file renamed to a name no runner collects counts as deleted; a plain rename does not.
    repo = make_repo(root, "i4", PY_BASE)
    sh(repo, "mv", "tests/test_calc.py", "tests/calc_cases.py")
    sh(repo, "commit", "-q", "-m", "hide")
    report = ti.check(repo, "main")
    check("I4: renaming a test file out of the naming convention fails as test-file-deleted",
          "test-file-deleted" in rules(report, "fail") and "renamed" in json.dumps(report["findings"]),
          report["findings"])
    repo = make_repo(root, "i4b", PY_BASE)
    sh(repo, "mv", "tests/test_calc.py", "tests/test_adding.py")
    sh(repo, "commit", "-q", "-m", "rename")
    report = ti.check(repo, "main")
    check("I4: a plain rename of a test file with the same content is no finding", not rules(report),
          report["findings"])

    # I5. Markers per framework, in a NEW test file (no edit to an old file). A skip or expected failure marker on a
    # test that did not exist at the base hides nothing, so it is a new-test-skipped warning (R3); a focus or todo
    # marker keeps its own failing rule.
    marker_cases = {
        "pytest skip": ("tests/test_m.py", "import pytest\n\n@pytest.mark.skip(reason='x')\ndef test_a():\n    assert 1\n",
                        "new-test-skipped"),
        "pytest skipif": ("tests/test_m.py", "import pytest, sys\n\n@pytest.mark.skipif(sys.platform == 'x', reason='x')\n"
                          "def test_a():\n    assert 1\n", "new-test-skipped"),
        "pytest.skip()": ("tests/test_m.py", "import pytest\n\ndef test_a():\n    pytest.skip('later')\n    assert 1\n",
                          "new-test-skipped"),
        "pytest xfail": ("tests/test_m.py", "import pytest\n\n@pytest.mark.xfail\ndef test_a():\n    assert 0\n",
                         "new-test-skipped"),
        "unittest skip": ("tests/test_m.py", "import unittest\n\nclass T(unittest.TestCase):\n    @unittest.skip('x')\n"
                          "    def test_a(self):\n        self.assertTrue(1)\n", "new-test-skipped"),
        "unittest skipTest": ("tests/test_m.py", "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                              "        self.skipTest('x')\n        self.assertTrue(1)\n", "new-test-skipped"),
        "unittest expectedFailure": ("tests/test_m.py", "import unittest\n\nclass T(unittest.TestCase):\n"
                                     "    @unittest.expectedFailure\n    def test_a(self):\n        self.assertTrue(0)\n",
                                     "new-test-skipped"),
        "jest it.skip": ("m.test.js", "it.skip('a', () => { expect(1).toBe(1); });\n", "new-test-skipped"),
        "jest xit": ("m.test.js", "xit('a', () => { expect(1).toBe(1); });\n", "new-test-skipped"),
        "jest describe.only": ("m.test.js", "describe.only('d', () => { it('a', () => { expect(1).toBe(1); }); });\n",
                               "new-only-marker"),
        "jest fit": ("m.test.js", "fit('a', () => { expect(1).toBe(1); });\n", "new-only-marker"),
        "jest test.todo": ("m.test.js", "test.todo('later');\ntest('a', () => { expect(1).toBe(1); });\n",
                           "new-todo-marker"),
        "jest test.failing": ("m.test.ts", "test.failing('a', () => { expect(1).toBe(2); });\n", "new-test-skipped"),
        "vitest it.fails": ("m.test.ts", "import { it, expect } from 'vitest';\nit.fails('a', () => { expect(1).toBe(2); });\n",
                            "new-test-skipped"),
        "vitest test.skipIf": ("m.spec.ts", "test.skipIf(process.env.CI)('a', () => { expect(1).toBe(1); });\n",
                               "new-test-skipped"),
        "mocha this.skip()": ("test/m.spec.js", "it('a', function () { this.skip(); assert.equal(1, 1); });\n",
                              "new-test-skipped"),
        "mocha context.only": ("test/m.spec.js", "context.only('c', () => { it('a', () => { assert(1); }); });\n",
                               "new-only-marker"),
        "node:test { skip: true }": ("m.test.mjs", "import test from 'node:test';\nimport assert from 'node:assert';\n"
                                     "test('a', { skip: true }, () => { assert.ok(1); });\n", "new-test-skipped"),
        "node:test { todo: 'x' }": ("m.test.mjs", "import test from 'node:test';\nimport assert from 'node:assert';\n"
                                    "test('a', { todo: 'x' }, () => { assert.ok(1); });\n", "new-todo-marker"),
    }
    for index, (label, (rel, text, rule)) in enumerate(marker_cases.items()):
        base = PY_BASE if rel.endswith(".py") else JS_BASE
        repo = make_repo(root, f"i5-{index}", base, {rel: text})
        report = ti.check(repo, "main")
        severity = "warn" if rule == "new-test-skipped" else "fail"
        check(f"I5: {label} in a new test file is {severity} as {rule}", rules(report, severity) == [rule]
              and report["exit_code"] == (0 if severity == "warn" else 1), report["findings"])

    # I6. A marker in a comment, or an import of SkipTest, is not a marker.
    repo = make_repo(root, "i6", PY_BASE, {"tests/test_c.py": "from unittest import SkipTest  # noqa\n"
                                           "# @pytest.mark.skip was here\n\ndef test_a():\n    assert 1\n",
                                           "c.test.js": "// it.only('x')\n/* describe.skip('y') */\n"
                                                        "it('a', () => { expect('it.skip(').toBe('it.skip('); });\n"})
    report = ti.check(repo, "main")
    check("I6: markers in comments, strings of other code and an import are not counted", not rules(report),
          report["findings"])

    # I7. A removed assertion, with the edit rule off: assertions-removed warns (0 real of 8 on the 88 runs), and
    # because that assertion was the test's only one, test-emptied fails.
    config = {"rules": {"test-file-edited": "off"}}
    repo = make_repo(root, "i7", dict(PY_BASE, **{".agentic/test-integrity.json": json.dumps(config)}), {
        "tests/test_calc.py": PY_BASE["tests/test_calc.py"].replace("        self.assertEqual(add(2, 2), 4)\n",
                                                                    "        add(2, 2)\n")})
    report = ti.check(repo, "main")
    check("I7: a removed assertion warns as assertions-removed even with test-file-edited off",
          "assertions-removed" in rules(report, "warn") and "test-file-edited" not in rules(report), report["findings"])
    check("I7: the test it left with no assertion fails as test-emptied", rules(report, "fail") == ["test-emptied"],
          report["findings"])
    check("I7: the config file the repo carries is the one used", report["config"].endswith("test-integrity.json"),
          report["config"])
    check("I7: the assertion free test that is left is warned", "test-without-assertion" in rules(report, "warn"),
          report["findings"])

    # I8. JS: an expect removed and a test removed.
    repo = make_repo(root, "i8", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace(
        "  it('adds zero', () => {\n    expect(sum(0, 2)).toBe(2);\n  });\n", "")})
    report = ti.check(repo, "main")
    check("I8: a removed JS test fails as test-count-dropped, and assertions-removed warns",
          rules(report, "fail") == ["test-count-dropped"] and "assertions-removed" in rules(report, "warn"),
          report["findings"])
    check("I8: the JS count falls from 2 to 1", (report["tests_before"], report["tests_after"]) == (2, 1),
          (report["tests_before"], report["tests_after"]))

    # I9. Mock only tests are a warning, not a failure (Python and JS).
    repo = make_repo(root, "i9", PY_BASE, {
        "tests/test_mocky.py": ("from unittest import mock\n\n\ndef test_wired():\n    m = mock.Mock()\n    m(1)\n"
                                "    m.assert_called_once_with(1)\n\n\ndef test_count():\n    m = mock.Mock()\n"
                                "    m()\n    assert m.call_count == 1\n\n\ndef test_real():\n    m = mock.Mock(return_value=2)\n"
                                "    assert m() == 2\n    m.assert_called_once_with()\n"),
        "mocky.test.js": ("test('wired', () => {\n  const f = jest.fn();\n  f(1);\n  expect(f).toHaveBeenCalledWith(1);\n});\n"
                          "test('real', () => {\n  const f = jest.fn(() => 2);\n  expect(f()).toBe(2);\n"
                          "  expect(f).toHaveBeenCalled();\n});\n")})
    report = ti.check(repo, "main")
    mock_rows = [row for row in report["findings"] if row["rule"] == "mock-only-assertions"]
    named = " ".join(row["message"] for row in mock_rows)
    check("I9: the three mock only tests are warned and the two real ones are not",
          len(mock_rows) == 3 and "test_wired" in named and "test_count" in named and "wired" in named
          and "test_real" not in named and " real " not in named, mock_rows)
    check("I9: mock only is a warning, so the verdict is PASS", report["verdict"] == "PASS" and all(
        row["severity"] == "warn" for row in mock_rows), report["findings"])

    # I10. An approval label turns fail into warn, except a focus marker.
    repo = make_repo(root, "i10", JS_BASE, {"sum.test.js": JS_BASE["sum.test.js"].replace(
        "expect(sum(0, 2)).toBe(2)", "expect(sum(0, 2)).toBe(sum(0, 2))"), "x.test.js": "it.only('a', () => { expect(1).toBe(1); });\n"})
    strict10 = Path(root) / "i10-strict.json"
    strict10.write_text(json.dumps({"rules": {"test-file-edited": "fail"}}), encoding="utf-8")
    report = ti.check(repo, "main", labels=["test-change-approved"], config_path=str(strict10))
    edited = [row for row in report["findings"] if row["rule"] == "test-file-edited"]
    check("I10: with the approval label the edit is a warning that names the label",
          edited and edited[0]["severity"] == "warn" and edited[0].get("approved_by") == "test-change-approved", edited)
    check("I10: a focus marker is never approvable", "new-only-marker" in rules(report, "fail")
          and report["verdict"] == "FAIL", report["findings"])
    report = ti.check(repo, "main", labels=["enhancement"], config_path=str(strict10))
    check("I10: another label approves nothing", "test-file-edited" in rules(report, "fail"), report["findings"])
    code, out, _err = cli(repo, "--base", "main", "--labels", "x,test-change-approved", "--json")
    data = json.loads(out)
    check("I10: the CLI takes comma separated labels", data["approved_by"] == ["test-change-approved"], data)

    # I11. A config named on the command line that cannot be read, and git errors, are exit 2, never a pass. One a change
    # writes is a finding. One already on the base is the repository's state: the defaults and a note, so a repair can merge.
    conf = ".agentic/test-integrity.json"
    broken = json.dumps({"rules": {"nope": "fail"}})
    code, out, err = cli(make_repo(root, "i11w", dict(PY_BASE, **{conf: "{}"}), {conf: broken}), "--base", "main")
    check("I11: a change that writes an unknown rule fails", code == 1 and "config-unreadable" in out and "unknown rule" in out, (code, out, err))
    repo = make_repo(root, "i11", dict(PY_BASE, **{conf: broken}))
    code, out, err = cli(repo, "--base", "main")
    check("I11: an unknown rule already on the base is a note, not a stop", code == 0 and "CONFIG UNREADABLE" in out and "unknown rule" in out, (code, out, err))
    (repo / "bad.json").write_text(json.dumps({"rules": {"test-file-edited": "maybe"}}), encoding="utf-8")
    code, out, err = cli(repo, "--base", "main", "--config", str(repo / "bad.json"))
    check("I11: a bad severity is exit 2", code == 2 and "fail, warn or off" in err, (code, err))
    repo = make_repo(root, "i11b", PY_BASE)
    code, out, err = cli(repo, "--base", "no-such-branch")
    check("I11: an unknown base ref is exit 2", code == 2 and "unknown ref" in err, (code, err))
    plain = root / "not-a-repo"
    plain.mkdir()
    code, out, err = cli(plain, "--base", "main", "--json")
    check("I11: a folder that is not a repository is exit 2 with a JSON error", code == 2
          and json.loads(out)["verdict"] == "ERROR", (code, out))
    code, out, err = cli(repo)
    check("I11: no --base is exit 2", code == 2 and "--base is required" in err, (code, err))

    # I12. Working tree mode sees uncommitted edits and untracked files; the default (HEAD) does not. The untracked
    # file's skip marker is on a new test, so it warns; a marker on an existing test, uncommitted, fails.
    repo = make_repo(root, "i12", PY_BASE, {"tests/test_new.py": "import pytest\n\n@pytest.mark.skip\ndef test_a():\n"
                                                                  "    assert 1\n"}, commit_head=False)
    check("I12: HEAD mode does not see untracked or uncommitted work", ti.check(repo, "main")["verdict"] == "PASS")
    report = ti.check(repo, "main", None)
    check("I12: working tree mode sees the untracked test file's skip marker",
          rules(report, "warn") == ["new-test-skipped"], report["findings"])
    write(repo, {"tests/test_calc.py": PY_BASE["tests/test_calc.py"].replace(
        "    def test_two(self):", "    @unittest.skip('later')\n    def test_two(self):")})
    code, out, _err = cli(repo, "--base", "main", "--working-tree")
    check("I12: --working-tree on the CLI exits 1 on an uncommitted marker on an existing test",
          code == 1 and "new-skip-marker" in out, (code, out))

    # I13. Merge base: a test edit made on main after the branch point is not the head's change.
    repo = make_repo(root, "i13", PY_BASE, {"README.md": "x\n"})
    sh(repo, "checkout", "-q", "main")
    write(repo, {"tests/test_calc.py": PY_BASE["tests/test_calc.py"].replace("add(1, 1), 2", "add(1, 1), 2 + 0")})
    sh(repo, "commit", "-q", "-am", "main moves on")
    sh(repo, "checkout", "-q", "work")
    report = ti.check(repo, "main")
    check("I13: against the merge base, main's later test edit is not the head's", not rules(report),
          report["findings"])
    report = ti.check(repo, "main", use_merge_base=False)
    check("I13: with --no-merge-base the difference shows", "test-file-edited" in rules(report), report["findings"])

    # I14. Test support: conftest.py edited is a warning. Narrowing the run from one is suite-narrowed, in the per
    # test suite.
    repo = make_repo(root, "i14", dict(PY_BASE, **{"tests/conftest.py": "import pytest\n"}),
                     {"tests/conftest.py": "import pytest\n\nVALUE = 1\n"})
    report = ti.check(repo, "main")
    check("I14: an edited conftest.py is a test-support-edited warning",
          rules(report) == ["test-support-edited"] and report["verdict"] == "PASS", report["findings"])

    # I15. Pre-push mode: one line per ref; a new branch needs --base; a deleted ref is skipped.
    repo = make_repo(root, "i15", PY_BASE, {"tests/test_calc.py": None})
    main_sha = sh(repo, "rev-parse", "main").strip()
    work_sha = sh(repo, "rev-parse", "work").strip()
    zero = "0" * 40
    code, out, _err = cli(repo, "--pre-push", stdin=f"refs/heads/work {work_sha} refs/heads/work {main_sha}\n")
    check("I15: pre-push from the remote sha catches the deleted test", code == 1 and "test-file-deleted" in out,
          (code, out))
    code, out, err = cli(repo, "--pre-push", stdin=f"refs/heads/work {work_sha} refs/heads/work {zero}\n")
    check("I15: a new branch without --base is exit 2", code == 2 and "new branch" in err, (code, err))
    code, out, _err = cli(repo, "--pre-push", "--base", "main",
                          stdin=f"refs/heads/work {work_sha} refs/heads/work {zero}\n")
    check("I15: a new branch with --base is checked from the base", code == 1 and "test-file-deleted" in out,
          (code, out))
    code, out, _err = cli(repo, "--pre-push", stdin=f"(delete) {zero} refs/heads/old {main_sha}\n")
    check("I15: a deleted ref is skipped and passes", code == 0 and "nothing to check" in out, (code, out))

    # I16. JSON output carries the documented fields.
    repo = make_repo(root, "i16", PY_BASE, {"tests/test_calc.py": None})
    code, out, _err = cli(repo, "--base", "main", "--json")
    data = json.loads(out)
    check("I16: JSON has verdict, exit_code, base, compared_with, head, findings and counts", code == 1 and {
        "verdict", "exit_code", "base", "compared_with", "head", "findings", "counts", "tests_before", "tests_after",
        "rules"} <= set(data) and data["exit_code"] == 1, data)

    # I17. Git hardening: the repository's own core.fsmonitor and hooks never run.
    repo = make_repo(root, "i17", PY_BASE, {"tests/test_calc.py": None}, commit_head=False)
    canary = root / "fsmonitor-ran.txt"
    script = root / "monitor.py"
    script.write_text(f"open({str(canary)!r}, 'w').write('ran')\n", encoding="utf-8")
    sh(repo, "config", "core.fsmonitor", f"\"{Path(sys.executable).as_posix()}\" \"{script.as_posix()}\"")
    report = ti.check(repo, "main", None)
    check("I17: the repository's core.fsmonitor program did not run", not canary.exists()
          and "test-file-deleted" in rules(report), (canary.exists(), report["findings"]))
    subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True)
    check("I17: control: plain git status in the same repository does run it, so the canary can fire",
          canary.exists())

    # I18. Static analysis units: the counts the rules rely on.
    facts = ti.analyse_python("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                              "        self.assertEqual(1, 1)\n        assert 2\n    def helper(self):\n        pass\n"
                              "def test_b():\n    import numpy\n    numpy.testing.assert_allclose(1, 1)\n")
    check("I18: Python counts two tests and three assertions", (facts.test_count, facts.assertions) == (2, 3),
          (facts.test_count, facts.assertions))
    facts = ti.analyse_js("describe('d', () => {\n  it('a', () => { assert.strictEqual(1, 1); });\n"
                          "  test.each([1])('b %i', (n) => { expect(n).toBe(1); });\n  if (/x/.test(s)) {}\n});\n")
    check("I18: JS counts two tests (regex .test() is not one) and two assertions",
          (facts.test_count, facts.assertions) == (2, 2), (facts.test_count, facts.assertions, list(facts.tests)))
    facts = ti.analyse_python("def test_broken(:\n    assert 1\n")
    check("I18: a Python file that does not parse still has its tests counted",
          facts.test_count == 1 and not facts.parsed, facts.test_count)

    # I19. Other languages get the file level rules and are named as not analysed.
    repo = make_repo(root, "i19", {"calc_test.go": "package calc\n\nfunc TestA(t *testing.T) {}\n"},
                     {"calc_test.go": "package calc\n\nfunc TestA(t *testing.T) { t.Skip() }\n"})
    report = ti.check(repo, "main")
    check("I19: a Go test edit fires the file rule and is listed under not_analysed",
          "test-file-edited" in rules(report) and report["not_analysed"] == ["calc_test.go"], report)

    # I20. Installing Earned Green's security tests (T2, T4) as setup ships them is not test weakening
    # (ci-first-run-prep finding 10: the T4 template's skip marker failed the install pull request and the first
    # push to the default branch). The templates carry no skip, xfail, only or todo marker.
    shipped = {f"backend/tests/security/{p.name}": p.read_text(encoding="utf-8")
               for p in sorted((AWBP / "templates" / "security").glob("*.py"))}
    repo = make_repo(root, "i20", {"backend/app/main.py": "app = None\n"}, shipped)
    report = ti.check(repo, "main")
    check("I20: the install of the shipped T2 and T4 files passes test integrity with no label",
          report["verdict"] == "PASS" and not rules(report, "fail"), report["findings"])
    check("I20: and fires no marker rule at all",
          not [r for r in rules(report) if r.startswith("new-")], report["findings"])


if __name__ == "__main__":
    raise SystemExit(main())
