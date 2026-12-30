#!/usr/bin/env python3
"""The pre-submit gate runs each new or changed test file on a copy of the code before the change.

Card lesson-check-must-be-seen-red (check sketch in
workstreams/2026-09-27-agent-knowledge-layer/artifacts/retrieval-095/gate-classification.json):

  * a test file the change adds or modifies runs inside a COPY of the baseline snapshot with only the
    change's test files applied (never the working tree, never the snapshot itself), with the per file
    command project_detect.check_command gives and check_admission.classify_failure;
  * outcomes: red on old code (an assertion, or only because a symbol or module the change adds is
    missing), green on old code, could not run (a syntax error in the test, a missing package, a
    timeout, no test in the file, no runner) which never counts as red;
  * green on old code FAILS the gate when a requirement's proof cites the test, and is a warning
    otherwise; the cap on files and the time limit are named constants, and the cap is reported.

Sandboxed: every folder is a temp folder this suite creates, HOME, USERPROFILE, TEMP, TMP, APPDATA,
LOCALAPPDATA and the anchor folder are private, the environment is an allowlist, nothing touches the
network, and awbp/ is byte-identical before and after (files another agent edits concurrently are
left out of that comparison, see CONCURRENT_EDITS).

    python -B awbp/tests/test_gate_new_tests_red.py
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
PASS: list[str] = []
FAIL: list[str] = []
SKIP: list[str] = []
CONCURRENT_EDITS = re.compile(r"^(knowledge\.py|mcp_server\.py|tests/test_catalogue\.py|tests/test_knowledge\w*\.py"
                              r"|tests/test_mcp\w*\.py)$")
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail != '' and not condition else ''}")


def tree_hashes(folder: Path, skip: re.Pattern | None = None, skip_dirs: tuple[str, ...] = ("__pycache__",)) -> dict:
    rows = {}
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder).as_posix()
        if path.is_file() and not any(part in skip_dirs for part in path.relative_to(folder).parts) \
                and not (skip and skip.match(rel)):
            rows[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return rows


def sandbox(root: Path) -> Path:
    """Private folders and an allowlisted environment for this process and every child; the private TEMP."""
    private = {}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        private[name] = str(folder)
    kept = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    # The private APPDATA hides the user's site-packages (where pytest's own dependencies may be
    # installed), so the user base is named explicitly: it is read, never written.
    kept["PYTHONUSERBASE"] = os.environ.get("PYTHONUSERBASE") or site.getuserbase()
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(private)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    tempfile.tempdir = private["TEMP"]
    return Path(private["TEMP"])


PROJECT = {"test": {"runner": "unittest", "command": ["python3", "-m", "unittest", "discover", "-s", "tests"]},
           "test_dir": "tests"}
LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "discount(x) returns 90 percent of x.", "source_line": 1,
                            "status": "pending", "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
NOT_APPLICABLE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
                  "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
                  "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a test fixture"}]}
HEAD = "import sys, pathlib, unittest\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"


def unit(body: str, imports: str = "import pricing\n") -> str:
    return HEAD + imports + "\n\nclass T(unittest.TestCase):\n" + body


DISCOUNT_TEST = unit("    def test_discount(self):\n        self.assertEqual(pricing.discount(100), 90)\n")
NAME_TEST = unit("    def test_name(self):\n        self.assertEqual(pricing.name(), 'p')\n")


def workspace(root: Path, name: str, before: dict[str, str], after: dict[str, str], project: bool = True,
              baseline: bool = True) -> Path:
    ws = root / name
    for rel, text in before.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text(text, encoding="utf-8")
    agentic = ws / ".agentic"
    agentic.mkdir(parents=True)
    if baseline:
        shutil.copytree(ws, agentic / "baseline-workspace", ignore=shutil.ignore_patterns(".agentic"))
        (agentic / "baseline-record.json").write_text(json.dumps(
            {"schema_version": 1, "snapshot": "complete", "path": "baseline-workspace", "inventory": {}}),
            encoding="utf-8")
    if project:
        (agentic / "project.json").write_text(json.dumps(PROJECT), encoding="utf-8")
    for rel, text in after.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text(text, encoding="utf-8")
    return ws


BASE = {"pricing.py": "def name():\n    return 'p'\n", "tests/test_base.py": NAME_TEST}


def gate(ws: Path, evidence: dict | None = None, reexecute: bool = True) -> tuple[dict, str]:
    import pre_submit_gate
    with contextlib.redirect_stderr(io.StringIO()) as err:
        result = pre_submit_gate.validate(LEDGER, evidence or NOT_APPLICABLE, ws, reexecute=reexecute)
    return result, err.getvalue()


def ids(rows) -> list[str]:
    return [row.get("id") for row in rows or []]


def reasons(rows, wanted: str) -> str:
    return " | ".join(row.get("reason", "") for row in rows or [] if row.get("id") == wanted)


def outcomes(result: dict) -> dict[str, str]:
    return {row["path"]: row["outcome"] for row in (result.get("new_tests_red") or {}).get("tests") or []}


def why(result: dict, path: str) -> str:
    return next((row.get("why", "") for row in (result.get("new_tests_red") or {}).get("tests") or []
                 if row["path"] == path), "")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    before_repo = tree_hashes(AWBP, CONCURRENT_EDITS)
    root = Path(tempfile.mkdtemp(prefix="awbp-gate-red-"))
    private_temp = sandbox(root)
    sys.path.insert(0, str(AWBP))
    import pre_submit_gate  # noqa: E402
    RED, GREEN, NOT_RUN = pre_submit_gate.RED, pre_submit_gate.GREEN, pre_submit_gate.NOT_RUN
    try:
        # N1. Red by assertion: the old discount() is wrong, the test catches it. The good path.
        ws = workspace(root, "n1-red-assert", dict(BASE, **{"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x\n"}),
                       {"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x * 9 // 10\n",
                        "tests/test_discount.py": DISCOUNT_TEST})
        old_tree = tree_hashes(ws / ".agentic" / "baseline-workspace", skip_dirs=())
        work_tree = tree_hashes(ws, skip_dirs=(".agentic",))
        result, err = gate(ws)
        section = result.get("new_tests_red") or {}
        check("N1: a test that fails by assertion on the old code is red on old code",
              outcomes(result) == {"tests/test_discount.py": RED} and "assertion" in why(result, "tests/test_discount.py"),
              section)
        check("N1: the section says it ran, with the time limit and the cap",
              section.get("status") == "ran" and section.get("timeout_seconds") == pre_submit_gate.NEW_TEST_TIMEOUT
              and section.get("cap") == pre_submit_gate.NEW_TEST_MAX_FILES, section)
        check("N1: no new-test finding and the verdict is PASS",
              not [i for i in ids(result.get("failures")) + ids(result.get("warnings")) if str(i).startswith("new-test")]
              and result.get("verdict") == "PASS", {"failures": result.get("failures"), "warnings": ids(result.get("warnings"))})
        # N11. The old code ran on a copy: the snapshot and the working tree are untouched, the scratch is gone.
        check("N11: the baseline snapshot is byte-identical after the run (the test file was never put in it)",
              tree_hashes(ws / ".agentic" / "baseline-workspace", skip_dirs=()) == old_tree, "snapshot changed")
        check("N11: the working tree is byte-identical after the run",
              tree_hashes(ws, skip_dirs=(".agentic",)) == work_tree, "working tree changed")
        check("N11: the gate's scratch copy is deleted", not list(private_temp.glob("awbp-gate-old-code-*")),
              list(private_temp.iterdir()))

        # N2. Red only because the symbol the change adds is missing; and a module the change adds.
        ws = workspace(root, "n2-red-missing", BASE,
                       {"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x * 9 // 10\n",
                        "coupons.py": "def code():\n    return 'X'\n",
                        "tests/test_discount.py": DISCOUNT_TEST,
                        "tests/test_coupons.py": unit("    def test_code(self):\n        self.assertEqual(coupons.code(), 'X')\n",
                                                      imports="import coupons\n")})
        result, err = gate(ws)
        check("N2: a missing function the change adds counts as red",
              outcomes(result).get("tests/test_discount.py") == RED
              and "discount, which the change adds" in why(result, "tests/test_discount.py"), result.get("new_tests_red"))
        check("N2: a missing module the change adds counts as red",
              outcomes(result).get("tests/test_coupons.py") == RED
              and "coupons, which the change adds" in why(result, "tests/test_coupons.py"), result.get("new_tests_red"))

        # N3. Green on old code, cited by no proof: a warning, stating the rule.
        ws = workspace(root, "n3-green-warn", BASE,
                       {"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x * 9 // 10\n",
                        "tests/test_green.py": NAME_TEST})
        result, err = gate(ws)
        text = reasons(result.get("warnings"), "new-test-green-on-old-code")
        check("N3: a test green on the old code is green on old code",
              outcomes(result) == {"tests/test_green.py": GREEN}, result.get("new_tests_red"))
        check("N3: not cited, it is a warning (not a failure) whose reason states the rule",
              "tests/test_green.py" in text and "warning otherwise" in text
              and "new-test-green-on-old-code" not in ids(result.get("failures")), result.get("warnings"))

        # N4. Green on old code, cited by a requirement's proof: a failure naming the requirement.
        cited = dict(NOT_APPLICABLE, requirements=[{"requirement_id": "REQ-1", "status": "verified", "evidence": [
            {"kind": "test", "command": [sys.executable, "-B", "-m", "unittest", "tests/test_green.py"], "exit_code": 0}]}])
        result, err = gate(ws, evidence=cited)
        text = reasons(result.get("failures"), "new-test-green-on-old-code")
        check("N4: a green test the proof of REQ-1 cites fails the gate, naming REQ-1 and the rule",
              result.get("verdict") == "FAIL" and "REQ-1" in text and "FAILS the gate when a requirement's proof cites" in text,
              {"failures": result.get("failures"), "section": result.get("new_tests_red")})
        check("N4: the section records who cites it",
              any(row.get("cited_by") == ["REQ-1"] for row in (result.get("new_tests_red") or {}).get("tests") or []),
              result.get("new_tests_red"))

        # N5. A syntax error in the test itself: could not run, never red.
        ws = workspace(root, "n5-syntax", BASE, {"tests/test_broken.py": HEAD + "def broken(:\n    pass\n"})
        result, err = gate(ws)
        check("N5: a test that does not parse could not run, and is not red",
              outcomes(result) == {"tests/test_broken.py": NOT_RUN} and "does not parse" in why(result, "tests/test_broken.py"),
              result.get("new_tests_red"))
        check("N5: it is a new-test-could-not-run warning, not a failure",
              "tests/test_broken.py" in reasons(result.get("warnings"), "new-test-could-not-run")
              and not [i for i in ids(result.get("failures")) if str(i).startswith("new-test")], result.get("warnings"))

        # N6. A package the change does not add is missing: could not run.
        ws = workspace(root, "n6-missing-package", BASE,
                       {"tests/test_needs_pkg.py": unit("    def test_x(self):\n        self.assertTrue(True)\n",
                                                        imports="import awbp_no_such_package_zz\n")})
        result, err = gate(ws)
        check("N6: a missing package the change does not add could not run (not red)",
              outcomes(result) == {"tests/test_needs_pkg.py": NOT_RUN}
              and "awbp_no_such_package_zz" in why(result, "tests/test_needs_pkg.py"), result.get("new_tests_red"))

        # N7. A run past the time limit could not run.
        ws = workspace(root, "n7-timeout", BASE,
                       {"tests/test_slow.py": unit("    def test_slow(self):\n        import time\n        time.sleep(30)\n")})
        saved = pre_submit_gate.NEW_TEST_TIMEOUT
        pre_submit_gate.NEW_TEST_TIMEOUT = 3
        try:
            result, err = gate(ws)
        finally:
            pre_submit_gate.NEW_TEST_TIMEOUT = saved
        check("N7: a run over NEW_TEST_TIMEOUT could not run, saying it did not finish",
              outcomes(result) == {"tests/test_slow.py": NOT_RUN} and "did not finish" in why(result, "tests/test_slow.py"),
              result.get("new_tests_red"))

        # N8. No runner known (no project.json): could not run, as a warning naming the files.
        ws = workspace(root, "n8-no-runner", BASE, {"tests/test_green.py": NAME_TEST}, project=False)
        result, err = gate(ws)
        text = reasons(result.get("warnings"), "new-test-could-not-run")
        check("N8: no test runner is a new-test-could-not-run warning naming why and the file",
              "no test runner" in text and "tests/test_green.py" in text
              and (result.get("new_tests_red") or {}).get("status") == "not run", result.get("warnings"))

        # N9. The cap: only NEW_TEST_MAX_FILES files run, the rest are named.
        ws = workspace(root, "n9-cap", BASE, {"tests/test_a.py": NAME_TEST, "tests/test_b.py": NAME_TEST})
        saved = pre_submit_gate.NEW_TEST_MAX_FILES
        pre_submit_gate.NEW_TEST_MAX_FILES = 1
        try:
            result, err = gate(ws)
        finally:
            pre_submit_gate.NEW_TEST_MAX_FILES = saved
        section = result.get("new_tests_red") or {}
        check("N9: with the cap at 1, one file runs and the other is listed over the cap",
              len(section.get("tests") or []) == 1 and section.get("over_cap") == ["tests/test_b.py"], section)
        check("N9: hitting the cap is a new-tests-cap warning naming the file not run",
              "tests/test_b.py" in reasons(result.get("warnings"), "new-tests-cap"), result.get("warnings"))

        # N10. No baseline snapshot: the check says it could not run, never a silent pass.
        ws = workspace(root, "n10-no-baseline", BASE, {"tests/test_green.py": NAME_TEST}, baseline=False)
        result, err = gate(ws)
        section = result.get("new_tests_red") or {}
        check("N10: no baseline is status not run with the reason",
              section.get("status") == "not run" and "baseline snapshot" in str(section.get("reason")), section)

        # N12. A helper in the test folder is applied with the tests, listed as applied but not run.
        ws = workspace(root, "n12-helper", dict(BASE, **{"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x\n"}),
                       {"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x * 9 // 10\n",
                        "tests/helpers.py": "EXPECTED = 90\n",
                        "tests/test_helped.py": unit("    def test_d(self):\n        self.assertEqual(pricing.discount(100), helpers.EXPECTED)\n",
                                                     imports="import pricing\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))\nimport helpers\n")})
        result, err = gate(ws)
        section = result.get("new_tests_red") or {}
        check("N12: the helper is applied (the test reaches its assertion, so red) and listed as not run",
              outcomes(result) == {"tests/test_helped.py": RED} and section.get("applied_not_run") == ["tests/helpers.py"],
              section)

        # N13. --no-reexecute runs nothing and says so.
        ws = workspace(root, "n13-no-reexecute", BASE, {"tests/test_green.py": NAME_TEST})
        result, err = gate(ws, reexecute=False)
        check("N13: --no-reexecute is status not run with the reason",
              (result.get("new_tests_red") or {}).get("status") == "not run"
              and "no-reexecute" in str((result.get("new_tests_red") or {}).get("reason")), result.get("new_tests_red"))

        # N14. A gate without the admission modules beside it (a task pack's copy) says so.
        saved_tools = pre_submit_gate._admission_tools
        pre_submit_gate._admission_tools = lambda: (None, None, "the modules awbp admit runs checks on the old code "
                                                                "with are not beside the gate (check_admission.py)")
        try:
            result, err = gate(ws)
        finally:
            pre_submit_gate._admission_tools = saved_tools
        check("N14: missing admission modules are a new-test-could-not-run warning naming them",
              "check_admission.py" in reasons(result.get("warnings"), "new-test-could-not-run"), result.get("warnings"))

        # N15. A test file with no test in it ran nothing: could not run, not green.
        ws = workspace(root, "n15-empty", BASE, {"tests/test_empty.py": HEAD + "import pricing\n"})
        result, err = gate(ws)
        check("N15: a file the runner finds no test in could not run (not green)",
              outcomes(result) == {"tests/test_empty.py": NOT_RUN} and "no test" in why(result, "tests/test_empty.py"),
              result.get("new_tests_red"))

        # N17. The pytest runner: a collection error for a module the change adds is red, an
        # assertion is red, an empty file (pytest exits 5) could not run.
        usable = subprocess.run([sys.executable, "-B", "-m", "pytest", "--version"], capture_output=True, timeout=120)
        if importlib.util.find_spec("pytest") is None or usable.returncode != 0:
            SKIP.append("N17: pytest cannot run under this interpreter here, so the pytest runner cases did not run")
        else:
            ws = workspace(root, "n17-pytest", dict(BASE, **{"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x\n"}),
                           {"pricing.py": BASE["pricing.py"] + "\n\ndef discount(x):\n    return x * 9 // 10\n",
                            "coupons.py": "def code():\n    return 'X'\n",
                            "tests/test_p_coupons.py": HEAD + "import coupons\n\n\ndef test_code():\n    assert coupons.code() == 'X'\n",
                            "tests/test_p_discount.py": HEAD + "import pricing\n\n\ndef test_d():\n    assert pricing.discount(100) == 90\n",
                            "tests/test_p_empty.py": HEAD + "import pricing\n"})
            (ws / ".agentic" / "project.json").write_text(json.dumps(
                {"test": {"runner": "pytest", "command": ["python3", "-m", "pytest", "-q"]}, "test_dir": "tests"}),
                encoding="utf-8")
            result, err = gate(ws)
            check("N17: pytest, a collection error for a module the change adds is red",
                  outcomes(result).get("tests/test_p_coupons.py") == RED
                  and "coupons, which the change adds" in why(result, "tests/test_p_coupons.py"), result.get("new_tests_red"))
            check("N17: pytest, an assertion on the old code is red",
                  outcomes(result).get("tests/test_p_discount.py") == RED, result.get("new_tests_red"))
            check("N17: pytest, a file with no test could not run",
                  outcomes(result).get("tests/test_p_empty.py") == NOT_RUN
                  and "no test" in why(result, "tests/test_p_empty.py"), result.get("new_tests_red"))

        # N16. No test file in the change: nothing to run, no finding.
        ws = workspace(root, "n16-no-tests", BASE, {"pricing.py": BASE["pricing.py"] + "# note\n"})
        result, err = gate(ws)
        check("N16: a change with no test file runs nothing and says why",
              (result.get("new_tests_red") or {}).get("reason") == "the change adds or modifies no test file"
              and not [i for i in ids(result.get("warnings")) if str(i).startswith("new-test")], result.get("new_tests_red"))

        # N18. A test that raises something other than an assertion on the old code (unittest "FAILED (errors=1)",
        # pytest "1 error") could not run as a test of the change: it is never counted red.
        import check_admission
        for label, output in (
                ("unittest RuntimeError", "E\n" + "=" * 20 + "\nERROR: test_x\nTraceback (most recent call last):\n"
                 "RuntimeError: boom\n\nRan 1 test\n\nFAILED (errors=1)\n"),
                ("pytest connection error", "E   ConnectionError: refused\n" + "=" * 8 + " 1 error in 0.10s " + "=" * 8 + "\n")):
            outcome, reason = pre_submit_gate._old_code_outcome(
                "tests/test_x.py", output, 1, root, root, [], check_admission.classify_failure)
            check(f"N18: {label} on the old code is could not run, not red", outcome == pre_submit_gate.NOT_RUN,
                  (outcome, reason))
        outcome, _r = pre_submit_gate._old_code_outcome(
            "tests/test_x.py", "FAIL: test_x\nAssertionError: 1 != 2\n\nFAILED (failures=1)\n", 1, root, root, [],
            check_admission.classify_failure)
        check("N18: a real assertion failure on the old code is still red", outcome == pre_submit_gate.RED, outcome)

        # N19. A requirement's proof cites a test only by its whole path or module: tests.test_pricing_extra does
        # not cite tests/test_pricing.py.
        ledger = {"requirements": [{"id": "REQ-1"}]}
        def cites(command):
            evidence = {"requirements": [{"requirement_id": "REQ-1", "status": "verified",
                                          "evidence": [{"command": command}]}]}
            return pre_submit_gate._cited_tests(["tests/test_pricing.py"], ledger, evidence, None, None)
        check("N19: a longer module name does not cite the test",
              cites("python -m unittest tests.test_pricing_extra") == {}, cites("python -m unittest tests.test_pricing_extra"))
        check("N19: the module itself cites it", cites("python -m unittest tests.test_pricing") == {"tests/test_pricing.py": ["REQ-1"]})
        check("N19: the path cites it, also after ./", cites("python ./tests/test_pricing.py") == {"tests/test_pricing.py": ["REQ-1"]})
    finally:
        shutil.rmtree(root, ignore_errors=True)
    changed = sorted(set(before_repo.items()) ^ set(tree_hashes(AWBP, CONCURRENT_EDITS).items()))
    check("awbp/ is byte-identical before and after this suite", not changed, [row[0] for row in changed][:10])
    for line in SKIP:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
