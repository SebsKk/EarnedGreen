#!/usr/bin/env python3
"""Admit a proposed check only if it demonstrably discriminates.

The verification loop is worth exactly the quality of its checks, and the known
failure mode of agent-authored checks is vacuity: `assert True`, or asserting
the behaviour that already exists. This gate settles that mechanically, with
zero model calls, by running each proposed check against the PRE-CHANGE
baseline snapshot the harness already takes:

  red-before-green-after  (a new-behaviour check)  MUST FAIL on the baseline
  green-before-green-after (a regression guard)    MUST PASS on the baseline

A check that passes before the feature exists proves nothing about the feature.

THE SUBTLETY THAT MAKES THIS REAL: the baseline failure must be an ASSERTION
failure, not an import/collection error. `import new_module` -> ImportError ->
red; the agent then creates an empty module -> green. That check is vacuous and
would sail through a naive gate. So a red caused by an error rather than an
assertion is `suspicious-red`: not admitted on its own, and routed to the
adversarial reviewer or back to the author.

Exit codes: 0 all proposed checks admitted | 1 at least one rejected.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
sys.dont_write_bytecode = True   # entry points write no __pycache__ into the checkout, with or without -B
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import harness_checks

RED_BEFORE = "red-before-green-after"
GREEN_BEFORE = "green-before-green-after"
_EXPECTATIONS = {RED_BEFORE, GREEN_BEFORE}

# Markers that mean "this never got as far as asserting anything".
_ERROR_MARKERS = (
    "ModuleNotFoundError", "ImportError", "SyntaxError", "IndentationError",
    "NameError", "collection error", "ERRORS", "unable to import",
    "Traceback (most recent call last)",
)
# ERR_ASSERTION is node's native assert vocabulary: without it, every JS
# assertion failure classifies as "unknown" and a valid check is refused as
# suspicious-red (observed live 2026-07-19: 5 genuine assertion checks refused).
_ASSERTION_MARKERS = ("AssertionError", "ERR_ASSERTION", "FAILED", "FAIL:", "assert ")


def errors_only(output: str) -> bool:
    """Whether the runner's own summary counts errors and no failures (unittest "FAILED (errors=1)", pytest
    "1 error" without "failed"): the test raised something other than an assertion (an ImportError inside a
    test method, for one), which the word FAILED alone would make look like an assertion."""
    unittest_summary = re.findall(r"FAILED \(([^)]*)\)", output)
    if unittest_summary:
        return all("failures=" not in summary for summary in unittest_summary)
    # pytest's count line: "===== 1 error in 0.1s =====", or bare with -q ("1 error in 0.1s").
    pytest_summary = _PYTEST_COUNT.findall(output)
    if pytest_summary:
        last = pytest_summary[-1]
        return bool(re.search(r"\d+ errors?\b", last)) and not re.search(r"\d+ failed\b", last)
    return False


_PYTEST_COUNT = re.compile(r"^=*\s*((?:\d+ [a-z]+(?:, )?)+ in [\d.]+s)(?: \([^)]*\))?\s*=*\s*$", re.M)
# What really failed, which the word FAILED (printed for every failure) and an echoed "assert" source line cannot
# say. pytest names each failure's type in its short summary ("FAILED path::test - Type: message", printed in every
# --tb style) and, in the default style, at the end of the traceback ("path:line: Type"). node's test runner prints
# the error's "name: 'Type'".
# A test id may hold spaces (a parametrize id such as test_s[three minus one]), so the id runs to the first " - ".
_PYTEST_SUMMARY = re.compile(r"^(?:FAILED|ERROR) .+? - (.*)$", re.M)
# A doctest failure lists each failed example with either the output it got ("Got:", a wrong answer: an assertion)
# or "Exception raised:" (the example errored). unittest and pytest wrap both in an AssertionError, so the wrapper
# says nothing.
_DOCTEST_GOT = re.compile(r"^Got:", re.M)
_DOCTEST_RAISED = re.compile(r"^Exception raised:", re.M)
_PYTEST_RAISED = re.compile(r"^[^\s:][^:\n]*:\d+: ([A-Za-z_][\w.]*)\s*$", re.M)
_NODE_NAME = re.compile(r"^\s*name: '([A-Za-z_]\w*)'\s*$", re.M)
_TYPE_HEAD = re.compile(r"([A-Za-z_][\w.]*)(?::|$)")
# pytest.raises without a raise ("DID NOT RAISE") and pytest.fail report the type Failed: an assertion about
# behaviour, not an error.
ASSERTION_TYPES = {"AssertionError", "Failed"}


def raised_types(output: str) -> list[str]:
    """The exception type of every failure the runner names (pytest summary and traceback lines, node's name
    field). An "assert ..." summary message is an AssertionError."""
    types = []
    for message in _PYTEST_SUMMARY.findall(output):
        message = message.strip()
        if message.startswith("assert "):
            types.append("AssertionError")
        elif (head := _TYPE_HEAD.match(message)) and head.group(1)[:1].isupper():
            types.append(head.group(1))
    types += _PYTEST_RAISED.findall(output) + _NODE_NAME.findall(output)
    return [name.rsplit(".", 1)[-1] for name in types]


def pytest_raised(output: str) -> list[str]:
    """Kept for callers of the first version: the same as raised_types."""
    return raised_types(output)


def classify_failure(output: str) -> str:
    """assertion | error | unknown - from a test runner's own vocabulary.

    The runner's own account decides first: a unittest summary with errors and no
    failures is an error, and the failure types the runner names (raised_types:
    pytest's summary and traceback lines, node's name field) decide next, an
    assertion type (ASSERTION_TYPES) among them making it an assertion and any other
    type an error, because the runners print FAILED for an error too. Without those,
    an assertion marker wins over an error marker: pytest prints a traceback for a
    plain AssertionError too, so the presence of a traceback alone must not demote
    a genuine assertion failure.
    """
    if errors_only(output):
        return "error"
    if "Failed example:" in output:
        if _DOCTEST_GOT.search(output):
            return "assertion"
        if _DOCTEST_RAISED.search(output):
            return "error"
    raised = raised_types(output)
    if raised:
        return "assertion" if ASSERTION_TYPES & set(raised) else "error"
    if any(marker in output for marker in _ASSERTION_MARKERS):
        return "assertion"
    if any(marker in output for marker in _ERROR_MARKERS):
        return "error"
    return "unknown"


def _run_on(check: dict[str, Any], workspace: Path) -> tuple[bool, str]:
    """Run one check in a workspace. Returns (passed, combined_output)."""
    suite = {"schema_version": 1, "config": {}, "checks": [dict(check, authored_by="harness")]}
    suite["harness_freeze_sha256"] = harness_checks.harness_freeze_sha256(suite)
    report = harness_checks.run_suite(suite, workspace)
    row = report["checks"][0]
    output = " ".join(
        str(failure.get("output_tail", "")) + " " + str(failure.get("reason", ""))
        for failure in row["failures"]
    )
    return row["verdict"] == "PASS", output


def admit(proposed: list[dict[str, Any]], baseline_dir: Path) -> dict[str, Any]:
    """Classify every proposed check against the pre-change baseline."""
    baseline_dir = Path(baseline_dir)
    rows: list[dict[str, Any]] = []
    for check in proposed:
        expectation = check.get("expectation")
        verdict: str
        reason: str
        if expectation not in _EXPECTATIONS:
            rows.append({"id": check.get("id"), "verdict": "rejected",
                         "reason": f"check declares no valid expectation (got {expectation!r}; "
                                   f"expected one of {sorted(_EXPECTATIONS)})"})
            continue
        if not str(check.get("requirement_ref", "")).strip():
            rows.append({"id": check.get("id"), "verdict": "rejected",
                         "reason": "check names no requirement_ref: a check that maps to no requirement "
                                   "cannot be reviewed and cannot prove a requirement is met"})
            continue
        passed, output = _run_on(check, baseline_dir)
        failure_kind = None if passed else classify_failure(output)
        if expectation == RED_BEFORE:
            if passed:
                verdict, reason = "rejected", ("VACUOUS: the check passes on the pre-change code, so it cannot be "
                                               "evidence that the new behaviour was implemented")
            elif failure_kind == "assertion":
                verdict, reason = "admitted", "fails on the baseline with an assertion: it discriminates"
            else:
                verdict, reason = "suspicious-red", (
                    f"fails on the baseline but not via an assertion ({failure_kind}). An import/collection error goes "
                    "green as soon as the symbol merely exists, which would make this check vacuous. Restructure it so "
                    "the assertion is what fails, or send it to adversarial review.")
        else:  # GREEN_BEFORE
            if passed:
                verdict, reason = "admitted", "passes on the baseline: a valid regression guard"
            else:
                verdict, reason = "rejected", ("asserts something already broken on the pre-change code: it would be red "
                                               "for a reason the agent did not cause")
        rows.append({"id": check.get("id"), "expectation": expectation,
                     "requirement_ref": check.get("requirement_ref"),
                     "baseline_passed": passed, "baseline_failure_kind": failure_kind,
                     "verdict": verdict, "reason": reason})
    admitted = [row for row in rows if row["verdict"] == "admitted"]
    return {
        "schema_version": 1,
        "verdict": "PASS" if len(admitted) == len(rows) and rows else "FAIL",
        "proposed": len(rows),
        "admitted": len(admitted),
        "rejected": [row for row in rows if row["verdict"] == "rejected"],
        "suspicious": [row for row in rows if row["verdict"] == "suspicious-red"],
        "checks": rows,
        "rule": ("a check is admitted only if it demonstrably discriminates on the pre-change code; "
                 "vacuous and error-red checks never become evidence"),
    }


def requirement_coverage(admitted: list[dict[str, Any]], ledger: dict[str, Any]) -> dict[str, Any]:
    """Which compiled requirements have at least one admitted check?

    This is where the requirement ledger stops being prose the agent reads and
    becomes the index of what must be provably true.
    """
    covered = {row.get("requirement_ref") for row in admitted}
    requirements = [row["id"] for row in ledger.get("requirements", [])]
    uncovered = [row for row in requirements if row not in covered]
    return {
        "requirements": len(requirements),
        "covered": len(requirements) - len(uncovered),
        "uncovered_requirement_ids": uncovered,
        "complete": not uncovered,
    }


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--proposed", type=Path, required=True, help="JSON with a `checks` array")
    parser.add_argument("--baseline", type=Path, required=True, help="pre-change baseline workspace")
    parser.add_argument("--ledger", type=Path, help="objective ledger, to report requirement coverage")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    proposed = json.loads(args.proposed.read_text(encoding="utf-8-sig")).get("checks", [])
    result = admit(proposed, args.baseline)
    if args.ledger:
        ledger = json.loads(args.ledger.read_text(encoding="utf-8-sig"))
        admitted = [row for row in result["checks"] if row["verdict"] == "admitted"]
        result["requirement_coverage"] = requirement_coverage(admitted, ledger)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["verdict"] == "PASS" else 1)


if __name__ == "__main__":
    main()
