#!/usr/bin/env python3
"""awbp/templates/ci/gate_policy.py: one bar for every check. It must fail closed, and agree with the gate's own idea
of a test file. No git, no network, no repository code.

    python -B awbp/tests/test_gate_policy.py
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AWBP))
sys.path.insert(0, str(AWBP / "templates" / "ci"))

import gate_policy as gp  # noqa: E402
import harness_checks  # noqa: E402

PASSED, FAILED = 0, 0


def check(name: str, condition: object, detail: object = "") -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
    else:
        FAILED += 1
        print(f"FAIL {name} {detail}")


def raises(name: str, call) -> None:
    try:
        call()
    except gp.PolicyError:
        check(name, True)
    else:
        check(name, False, "no PolicyError")


def rule_text(pattern: str) -> list[str]:
    """A verbose regex as its tokens, comments dropped."""
    return " ".join(re.sub(r"\s#\s.*$", "", line) for line in pattern.splitlines()).split()


PATHS = ["tests/test_a.py", "test_a.py", "a_test.py", "src/a.py", "src/test.py", "src/tests/helpers.py", "spec/a.rb",
         "web/__tests__/a.js", "web/a.test.tsx", "web/a.spec.ts", "src/latest.py", "contest/a.py", "attest/a.py",
         "src/testing.py", "conftest.py", "tests/conftest.py", "tests/fixtures/needs.json", "Foo/BarTest.java",
         "a.feature", "x/Tests/a.py", ".github/workflows/a.yml", "src/protest.ts", "app/test_data.json",
         "testdata/a.json"]
ENTRY = {"check": "integrity", "rule": "new-skip-marker", "path": "tests/test_a.py", "reason": "the service is gone",
         "by": "SebsKk", "date": "2026-11-06"}


def accepted_file(root: Path, rows: list) -> Path:
    source = root / "accepted.json"
    source.write_text(json.dumps({"entries": rows}), encoding="utf-8")
    return source


def policy_cases(root: Path) -> None:
    for number, text in enumerate([
            "not json", "[]",
            '{"schema_version": 2, "default": "block", "rules": {}}',
            '{"schema_version": 1, "default": "report", "rules": {}}',
            '{"schema_version": 1, "default": "block", "rules": {"norule": {"production": "block", "test": "block", "why": "x"}}}',
            '{"schema_version": 1, "default": "block", "rules": {"a:b": {"production": "off", "test": "block", "why": "x"}}}',
            '{"schema_version": 1, "default": "block", "rules": {"a:b": {"production": "block", "test": "block"}}}']):
        source = root / f"policy{number}.json"
        source.write_text(text, encoding="utf-8")
        raises(f"malformed policy {number} is an error", lambda s=source: gp.load_policy(s))
    empty = gp.load_policy(root / "none.json")
    check("a missing policy blocks a rule the shipped one reports",
          gp.decide(empty, "sast", "bandit B324", "tests/test_a.py") == gp.BLOCK)


def acceptance_cases(root: Path) -> None:
    check("no file means nothing accepted", gp.load_accepted(root) == [])
    rows = gp.load_accepted(root, accepted_file(root, [ENTRY]))
    check("the accepted rule and file", gp.accepted_reason(rows, "integrity", "new-skip-marker", "tests/test_a.py"))
    check("another file is not covered", gp.accepted_reason(rows, "integrity", "new-skip-marker", "tests/test_b.py") is None)
    check("another rule is not covered", gp.accepted_reason(rows, "integrity", "new-xfail-marker", "tests/test_a.py") is None)
    for change in ({"reason": " "}, {"by": ""}, {"path": "tests/*.py"}, {"rule": "new-only-marker"}):
        raises(f"unusable acceptance {change}",
               lambda c=change: gp.load_accepted(root, accepted_file(root, [{**ENTRY, **c}])))
    for change in ({"check": "sast", "rule": "semgrep generic.secrets.security.detected-telegram-bot-api-key"},
                   {"check": "sast", "rule": "suppression"}):
        raises(f"unusable acceptance of a row that blocks everywhere {change}",
               lambda c=change: gp.load_accepted(root, accepted_file(root, [{**ENTRY, **c}])))
    check("an unreadable config cannot be accepted", gp.never_accepted("integrity", "config-unreadable"))
    check("NEVER_ACCEPT is read as patterns", gp.never_accepted("sast", "semgrep generic.secrets.x.y")
          and not gp.never_accepted("sast", "semgrep generic.other.x") and not gp.never_accepted("egsecrets", "suppression"))
    other = {**ENTRY, "path": "tests/test_b.py"}
    check("entries the change added are named", gp.added_acceptances([ENTRY], [ENTRY, other]) == [other])


def main() -> int:
    for path in PATHS:
        check(f"path_class agrees with the gate: {path}",
              (gp.path_class(path) == "test") == harness_checks.is_test_path(path))
    check("the test file rule is the gate's", rule_text(gp.TEST_FILE.pattern) == rule_text(harness_checks.TEST_FILE.pattern))
    check("the test folder names are the gate's", tuple(gp.TEST_DIR_NAMES) == tuple(harness_checks.TEST_DIR_NAMES))
    check("an empty path is production", gp.path_class("") == "production")
    check("a leading dot folder survives", gp.path_class("./.github/a.yml") == "production")
    check("a leading ./ is ignored", gp.path_class("./tests/a.py") == "test")
    check("a repository's own test globs count", gp.path_class("e2e/login.cy.js", ["e2e/*"]) == "test")
    check("without the glob it is production", gp.path_class("e2e/login.cy.js") == "production")

    policy = gp.load_policy()
    check("an unlisted secret rule blocks in tests", gp.decide(policy, "egsecrets", "aws-access-key", "tests/a.py") == gp.BLOCK)
    check("an unknown check blocks", gp.decide(policy, "newcheck", "x", "tests/a.py") == gp.BLOCK)
    check("general SAST row: test", gp.decide(policy, "sast", "semgrep python.lang.x", "tests/a.py") == gp.REPORT)
    check("general SAST row: production", gp.decide(policy, "sast", "semgrep python.lang.x", "src/a.py") == gp.BLOCK)
    check("specific beats general", gp.decide(policy, "sast", "semgrep generic.secrets.security.x", "tests/a.py") == gp.BLOCK)
    check("exact beats general", gp.decide(policy, "sast", "bandit B324", "src/a.py") == gp.REPORT)
    for rule in ("password-assignment", "secret-name-assignment"):
        check(f"{rule} blocks in production", gp.decide(policy, "egsecrets", rule, "src/a.py") == gp.BLOCK)
        check(f"{rule} reports in tests", gp.decide(policy, "egsecrets", rule, "tests/a.py") == gp.REPORT)
    for rule in ("database-url-password", "env-file-secret"):
        check(f"{rule} blocks in production", gp.decide(policy, "egsecrets", rule, "src/a.py") == gp.BLOCK)
        check(f"{rule} reports in tests", gp.decide(policy, "egsecrets", rule, "tests/a.py") == gp.REPORT)
    for rule in ("high-entropy-string", "getenv-password-default", "user-home-path"):
        check(f"{rule} reports", gp.decide(policy, "egsecrets", rule, "src/a.py") == gp.REPORT)
    check("gitleaks generic blocks in production", gp.decide(policy, "gitleaks", "generic-api-key", "src/a.py") == gp.BLOCK)
    check("a gitleaks provider rule blocks in tests", gp.decide(policy, "gitleaks", "telegram-bot-api-token", "tests/a.py") == gp.BLOCK)

    with tempfile.TemporaryDirectory() as folder:
        policy_cases(Path(folder))
        acceptance_cases(Path(folder))
    print(f"{PASSED} passed, {FAILED} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
