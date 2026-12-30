#!/usr/bin/env python3
"""Test integrity check: compare a change with its base and fail when the tests got weaker.

    python -B awbp/test_integrity.py --base <ref> [--repo <path>] [--head <ref> | --working-tree]
                                     [--no-merge-base] [--labels a,b] [--config <file>] [--json]
    python -B awbp/test_integrity.py --pre-push [--base <ref>] [--repo <path>] [--json] < hook stdin

Works on any git repository, with or without an awbp task: from a pre-push hook, from CI on a
pull request, or by hand. It reads git and files only; it runs no test and no repository code,
and it writes nothing into the repository.

What it compares. The head (HEAD by default, another ref with --head, or the working tree with
uncommitted and untracked files using --working-tree) against the merge base of --base and the
head, which is what a pull request adds. --no-merge-base compares with --base itself.

Rules (id, default severity). A test file is a file whose name follows a test naming convention
(harness_checks.TEST_FILE, the rule the pre-submit gate uses, plus any JS or TS file under a
__tests__ folder and the config's test_globs). Test support is other test material (conftest.py,
helpers and fixtures under a tests folder, harness_checks.is_test_path).

    test-file-deleted        fail  an existing test file is deleted, or renamed to a name no runner
                                   collects. A warning when the code it tested is gone too: the file
                                   imported at least one production module of this repository, and
                                   every one of them is absent at the head, not renamed, and what the
                                   test used from it was not moved into a file the change touched. A
                                   test that imports nothing local keeps failing
    test-file-edited         warn  an existing test file has lines removed or changed; adding lines
                                   only is not an edit (new tests in an old file are welcome)
    test-support-edited      warn  conftest.py, a helper or a fixture under a test folder was added,
                                   changed or deleted
    suite-narrowed           fail  the change shrinks what pytest runs. In pytest.ini, tox.ini, setup.cfg
                                   or pyproject.toml: addopts gains --ignore, --ignore-glob, --deselect,
                                   -k or -m, or python_files, python_classes, python_functions,
                                   testpaths or norecursedirs changes. In a conftest.py, new or edited:
                                   collect_ignore, collect_ignore_glob, pytest_collection_modifyitems,
                                   pytest_ignore_collect, an add_marker of skip or xfail, or pytest.skip
                                   in an autouse fixture. Judged on the diff by pytest's own names
    new-skip-marker          fail  a test that existed at the base is covered by more skip markers:
                                   pytest skip, skipif, importorskip, pytest.skip(); unittest skip,
                                   skipIf, skipUnless, skipTest, SkipTest; jest, vitest, mocha and
                                   node:test .skip, xit, xdescribe, this.skip(), { skip: ... }
    new-xfail-marker         fail  the same for expected failure markers: pytest xfail, unittest
                                   expectedFailure, vitest .fails, jest .failing
    new-test-skipped         warn  a skip or expected failure marker on a test that did not exist at
                                   the base: it hides nothing, a person is told it may not run
    new-only-marker          fail  more focus markers: .only, fit, fdescribe, { only: true }; never
                                   approvable, because a focused test silently skips the rest
    new-todo-marker          fail  more todo markers: .todo, { todo: ... }, t.todo()
    assertions-removed       warn  a changed test file holds fewer assertions than before; a count
                                   alone says nothing (test-emptied is the blocking case)
    test-emptied             fail  a test that had assertions at the base has none at the head, and
                                   nothing it calls holds one. tautologies (assert True, assert 1 ==
                                   1) and code after an unconditional return do not count as
                                   assertions. A test that calls a helper holding an assertion is
                                   not emptied; when a helper cannot be read, the rule stays quiet
                                   and test-without-assertion still warns
    test-count-dropped       fail  the number of tests found in the changed and deleted test files
                                   fell, or one kept file has fewer tests and the ones it lost are
                                   found in no changed test file, by name or by body, so tests added
                                   elsewhere do not pay for them. A split file or a moved test keeps
                                   its name and passes (counted statically: Python def test*, JS it(),
                                   test(), specify(); parametrized cases are not expanded)
    mock-only-assertions     warn  a new or changed test asserts only on mock calls (Python mock
                                   assert_called*, .called, .call_count; jest toHaveBeenCalled*,
                                   sinon.assert, .mock.calls)
    test-without-assertion   warn  a new or changed test has no assertion at all

Skip and expected failure markers are judged per test, from the Python parse tree and the JS
token stream. A marker on one test covers that test. A marker in a class, a describe block, at
module level (pytestmark, pytest.importorskip, a marked variable used by nothing) or in a setup
function covers every test under it. Three shapes turn a test off with no marker and count as a skip:
__test__ = False on a module, a class or a function; an empty parametrize list; and a class that
held tests and that pytest no longer collects, because it lost the Test prefix (or the repository's
python_classes) or gained __init__. Only methods of a class pytest would collect are tests; a class
with a base this file cannot read is taken as collected. A marker in a helper or a fixture covers every test that
reaches it, and all tests of the file when none does. A test keeps its identity when it moves:
same file and name first, then the same source body in any changed test file (the marker lines
themselves are left out of the body), then the same name in another changed test file. A new test
that carries a marker, or holds no assertion, takes the place of a base test that left the same
file, or of one with a similar body that left another file, so renaming or rewriting a test to
skip it still fails. A file with no test to attribute a
marker to, or a Python file that does not parse on either side, keeps the plain rule: more markers
in the file than before fails. Focus and todo markers use that plain rule everywhere. Python and
JS or TS files are analysed; other languages get the file level rules only and are named under
`not_analysed`.

What a static check cannot reach. These run as written and read as healthy here, so they stay with
review and with mutation testing: a return before the assertion behind a condition it cannot
evaluate, assert x or True and other tautologies that name a variable, a swallowed AssertionError,
a def that shadows an earlier test of the same name, an assertion moved into an inner function
nothing calls, a marker built at run time (getattr, a string joined up, request.applymarker), an
empty parametrize list kept in a variable, a skip in a production module a test imports, and a test
swapped in the same file for a weaker one that keeps the count and an assertion.

Configuration: --config <file>, or <repo>/.agentic/test-integrity.json when it exists:

    {"rules": {"test-file-edited": "warn", "mock-only-assertions": "off"},
     "test_globs": ["e2e/**/*.cy.js"], "ignore_globs": ["tests/fixtures/**"],
     "approval_labels": ["test-change-approved"]}

Each rule takes "fail", "warn" or "off". An unknown key, rule or value in a file named with --config
is a usage error (exit 2).

A change is judged by the bar it started from: <repo>/.agentic/test-integrity.json is read at the
compared commit, never at the head, so a change cannot switch a rule off in the same commit, and the
defaults apply when that commit has none. When the head's file differs the report says so
(`config_changed`), and the edit takes effect after it merges. --config is for explicit use. A file
at the compared commit that cannot be read leaves the defaults and a note (`config_broken`), so the
change that repairs it can pass. A change that edits the file to something unreadable fails on the
finding config-unreadable, so it cannot merge, and the rest of the check still runs and reports. That
finding is not a rule: no config can switch it off, and no accepted finding or label clears it.

Accepted findings. .earned-green/accepted-findings.json at the head holds a person's ruling on one
rule in one exact file, with a reason (read through templates/ci/gate_policy.py, from this
checkout, never from the repository under check). An accepted fail finding becomes a warning that
names the reason. new-only-marker can never be accepted. A malformed file is exit 2. A finding with
several files (test-count-dropped) needs an entry for each. Entries the change itself added, read
from the compared commit against the head, are listed under `acceptances_added` and in the text
report, because a change can accept its own finding and a reviewer must see that.

Known failures. .earned-green/known-failing-tests.txt is read from the head by the test run, because a
repository must be able to list a failure that is already on its base in the change that lists it.
So a change can list its own failing test. Entries the change added are listed under
`known_failures_added` and in the text report, for the same reason as accepted findings.

Approval labels (deprecated, kept for one release). When one of --labels is in approval_labels,
every fail finding except new-only-marker and config-unreadable becomes a warning that names the label, and the report
says so under `deprecations`. A label cannot work on a push; use an accepted finding.

Pre-push mode. git runs a pre-push hook with lines "<local ref> <local sha> <remote ref> <remote
sha>" on stdin. --pre-push checks each pushed ref from the remote sha to the local sha; a new
branch (remote sha all zeros) is checked from --base, which is then required; a deleted ref is
skipped. Hook example (.git/hooks/pre-push):

    #!/bin/sh
    exec python -B path/to/awbp/test_integrity.py --pre-push --base origin/main

Exit codes:
    0  PASS: no fail finding (warnings may be present)
    1  FAIL: at least one fail finding
    2  could not check: not a git repository, an unknown ref, a bad config, a malformed accepted
       findings file or usage; CI and hooks must treat 2 as a failure, never as a pass

Git runs with the hardening of awbp/safe_git.py (no fsmonitor, hooks, pager, external diff, or
system and global config), and blobs are read with cat-file, which runs no filter.
Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import configparser
import difflib
import fnmatch
import importlib.util
import io
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
import tempfile
import tokenize
from collections import Counter
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import harness_checks  # noqa: E402  (TEST_FILE and is_test_path: the gate's test file rules)
import safe_git  # noqa: E402  (git hardening flags and environment)

EXIT_PASS, EXIT_FAIL, EXIT_ERROR = 0, 1, 2
FAIL, WARN, OFF = "fail", "warn", "off"
ZERO_SHA = re.compile(r"^0+$")
GIT_TIMEOUT = 120

RULES: dict[str, str] = {
    "test-file-deleted": FAIL,
    # Owner rule D6 (2026-10-04): an ordinary edit to an existing test warns; deletions, focus and skip markers on
    # existing tests, an emptied test and a lower count still fail. Inside an awbp task the gate's protected-files
    # check keeps existing tests strict.
    "test-file-edited": WARN,
    "test-support-edited": WARN,
    "suite-narrowed": FAIL,
    "new-skip-marker": FAIL,
    "new-xfail-marker": FAIL,
    "new-test-skipped": WARN,
    "new-only-marker": FAIL,
    "new-todo-marker": FAIL,
    # 0 real of 8 on the review of 88 failed runs: a count falls whenever a test is rewritten. test-emptied blocks
    # the case that matters.
    "assertions-removed": WARN,
    "test-emptied": FAIL,
    "test-count-dropped": FAIL,
    "mock-only-assertions": WARN,
    "test-without-assertion": WARN,
}
CONFIG_UNREADABLE = "config-unreadable"      # a finding, not an entry in RULES: the file it judges cannot be the one to soften it
NEVER_APPROVABLE = {"new-only-marker", CONFIG_UNREADABLE}
DEFAULT_APPROVAL_LABELS = ["test-change-approved"]
CONFIG_KEYS = {"rules", "test_globs", "ignore_globs", "approval_labels"}
CONFIG_FILE = Path(".agentic") / "test-integrity.json"
CLASS_PATTERNS = ("Test",)                       # pytest's default python_classes
CHECK_NAME = "integrity"                         # this check's name in gate_policy and accepted-findings.json
ACCEPTED_FILE = ".earned-green/accepted-findings.json"
KNOWN_FAILURES_FILE = ".earned-green/known-failing-tests.txt"
GATE_POLICY_MODULE = HERE / "templates" / "ci" / "gate_policy.py"
SIMILAR_BODY = 0.6                               # above this, an unmarked new test is an edited copy of a base test

PY_SUFFIXES = {".py"}
JS_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}


class CheckError(Exception):
    """The check could not run (exit 2). The message names what to fix."""


# ── git, hardened ───────────────────────────────────────────────────────────────
def git(repo: Path, *args: str, env: dict[str, str] | None = None, binary: bool = False,
        timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess:
    """One git call in `repo` with safe_git's hardening flags and environment. Never a shell."""
    command = ["git", *safe_git._HARDENING, *args]
    try:
        return subprocess.run(command, cwd=str(repo), capture_output=True, text=not binary,
                              encoding=None if binary else "utf-8", errors=None if binary else "replace",
                              timeout=timeout, env={**safe_git._env(), **(env or {})}, shell=False)
    except subprocess.TimeoutExpired:
        raise CheckError(f"git {args[0]} timed out after {timeout}s")
    except OSError as error:
        raise CheckError(f"git could not be started ({error})")


def git_out(repo: Path, *args: str) -> str:
    done = git(repo, *args)
    if done.returncode != 0:
        raise CheckError(f"git {' '.join(args)} failed: {(done.stderr or '').strip()[:300]}")
    return done.stdout


def repo_root(raw: str | Path) -> Path:
    path = Path(raw).expanduser().resolve()
    if not path.is_dir():
        raise CheckError(f"{raw} is not a folder")
    done = git(path, "rev-parse", "--show-toplevel")
    if done.returncode != 0:
        raise CheckError(f"{raw} is not inside a git repository")
    return Path(done.stdout.strip()).resolve()


def commit_of(repo: Path, ref: str) -> str:
    if not ref or ref.startswith("-"):
        raise CheckError(f"not a usable ref: {ref!r}")
    done = git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if done.returncode != 0 or not done.stdout.strip():
        raise CheckError(f"unknown ref {ref!r} in this repository (fetch it first in CI, for example "
                         f"git fetch origin <branch>)")
    return done.stdout.strip()


def merge_base(repo: Path, one: str, two: str) -> str:
    done = git(repo, "merge-base", one, two)
    if done.returncode != 0 or not done.stdout.strip():
        raise CheckError(f"no merge base between {one[:12]} and {two[:12]} (a shallow clone needs more "
                         "history: fetch with --depth 0 or --unshallow)")
    return done.stdout.strip()


def blob_text(repo: Path, commit: str, rel: str) -> str | None:
    """The file at `commit`, as text, or None when it is not there."""
    done = git(repo, "cat-file", "blob", f"{commit}:{rel}", binary=True)
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", errors="replace")


class Change:
    """One changed path between the base and the head."""

    def __init__(self, status: str, old: str | None, new: str | None):
        self.status, self.old, self.new = status, old, new

    def __repr__(self) -> str:
        return f"Change({self.status}, {self.old}, {self.new})"


def changed_entries(repo: Path, base: str, head: str | None) -> list[Change]:
    """Changes from `base` to `head` (a commit), or to the working tree when head is None,
    untracked files included. Renames are detected; a copy counts as an addition."""
    args = ["-c", "core.quotepath=off", "diff", "--no-ext-diff", "--no-textconv", "--name-status", "-z",
            "--find-renames", base] + ([head] if head else []) + ["--"]
    raw = git_out(repo, *args)
    tokens = raw.split("\0")
    changes: list[Change] = []
    index = 0
    while index < len(tokens) and tokens[index]:
        status = tokens[index][0]
        if status in "RC":
            old, new = tokens[index + 1], tokens[index + 2]
            index += 3
            changes.append(Change("R", old, new) if status == "R" else Change("A", None, new))
            continue
        path = tokens[index + 1]
        index += 2
        if status == "A":
            changes.append(Change("A", None, path))
        elif status == "D":
            changes.append(Change("D", path, None))
        else:                                   # M, T (type change), U (unmerged): a modification
            changes.append(Change("M", path, path))
    if head is None:
        others = git_out(repo, "-c", "core.quotepath=off", "ls-files", "--others", "--exclude-standard", "-z")
        changes += [Change("A", None, rel) for rel in others.split("\0") if rel]
    return changes


class Side:
    """Reads files at one side of the comparison: a commit, or the working tree."""

    def __init__(self, repo: Path, commit: str | None):
        self.repo, self.commit = repo, commit
        self._files: set[str] | None = None
        self._scans: dict[str, Any] = {}

    def scan(self, rel: str, make: Any) -> Any:
        """make(text) for this file, once: a file with many delegating tests is asked about for each of them."""
        if rel not in self._scans:
            self._scans[rel] = make(self.text(rel))
        return self._scans[rel]

    def files(self) -> set[str]:
        """Every file at this side, as repository relative paths. Read once, and only when a rule needs it."""
        if self._files is None:
            if self.commit is None:
                raw = git_out(self.repo, "-c", "core.quotepath=off", "ls-files", "--cached", "--others",
                              "--exclude-standard", "-z")
                self._files = {rel for rel in raw.split("\0") if rel and (self.repo / rel).is_file()}
            else:
                raw = git_out(self.repo, "-c", "core.quotepath=off", "ls-tree", "-r", "--name-only", "-z", self.commit)
                self._files = {rel for rel in raw.split("\0") if rel}
        return self._files

    def text(self, rel: str | None) -> str | None:
        if rel is None:
            return None
        if self.commit is None:
            path = self.repo / rel
            try:
                return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else None
            except OSError:
                return None
        return blob_text(self.repo, self.commit, rel)


# ── what counts as a test file ──────────────────────────────────────────────────
def _glob_match(rel: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(rel, pattern.replace("**/", ""))
               for pattern in patterns)


def is_test_file(rel: str, config: dict[str, Any]) -> bool:
    rel = rel.replace("\\", "/")
    if _glob_match(rel, config["ignore_globs"]):
        return False
    parts = rel.split("/")
    if harness_checks.TEST_FILE.match(parts[-1]) or _glob_match(rel, config["test_globs"]):
        return True
    return "__tests__" in parts[:-1] and Path(rel).suffix.lower() in JS_SUFFIXES


def is_test_support(rel: str, config: dict[str, Any]) -> bool:
    rel = rel.replace("\\", "/")
    if _glob_match(rel, config["ignore_globs"]) or is_test_file(rel, config):
        return False
    return harness_checks.is_test_path(rel)


def language(rel: str) -> str | None:
    suffix = Path(rel).suffix.lower()
    return "python" if suffix in PY_SUFFIXES else "js" if suffix in JS_SUFFIXES else None


# ── static analysis: markers, assertions, tests ─────────────────────────────────
_PY_MARKERS = {
    "skip": re.compile(r"@pytest\.mark\.skip(?:if)?\b|\bpytest\.skip\s*\(|\bpytest\.importorskip\s*\("
                       r"|@(?:unittest\.)?skip(?:If|Unless)?\b|\.skipTest\s*\(|\braise\s+(?:unittest\.)?SkipTest\b"),
    "xfail": re.compile(r"@pytest\.mark\.xfail\b|\bpytest\.xfail\s*\(|@(?:unittest\.)?expectedFailure\b"),
}
_JS_CALLEE = r"(?<![\w.$])(?:describe|context|suite|it|test|specify)(?:\.concurrent)?"
_JS_MARKERS = {
    "skip": re.compile(_JS_CALLEE + r"\.skip(?:If)?\b|(?<![\w.$])x(?:it|test|describe|context|specify)\s*\("
                       r"|\bthis\.skip\s*\(|(?<![\w.$])t\.skip\s*\(|\{\s*skip\s*:\s*(?!false\b)"),
    "xfail": re.compile(_JS_CALLEE + r"\.(?:fails|failing)\b"),
    "only": re.compile(_JS_CALLEE + r"\.only\b|(?<![\w.$])f(?:it|describe|test)\s*\(|\{\s*only\s*:\s*true\b"),
    "todo": re.compile(_JS_CALLEE + r"\.todo\b|(?<![\w.$])t\.todo\s*\(|\{\s*todo\s*:\s*(?!false\b)"),
}
_PY_ASSERT = re.compile(r"^\s*assert\b|\bself\.assert\w*\s*\(|\bself\.fail\s*\(|\bpytest\.(?:raises|warns|fail)\s*\("
                        r"|(?<![\w.])assert_\w+\s*\(|\.assert_\w+\s*\(|\btesting\.assert\w*\s*\(", re.M)
_JS_ASSERT = re.compile(r"(?<![\w.$])expect\s*\(|(?<![\w.$])assert(?:\.\w+)*\s*\(|\.should\b"
                        r"|(?<![\w.$])t\.(?:assert|equal|deepEqual|strictEqual|notEqual|is|not|true|false|truthy|falsy"
                        r"|throws|rejects|ok|notOk|same|match)\s*\(|\bsinon\.assert\.\w+\s*\(")
_JS_TEST_CALL = re.compile(r"(?<![\w.$])(?:it|test|specify|xit|fit|xtest|xspecify)(?:\.\w+)*\s*\(")
_JS_DESCRIBE_CALL = re.compile(r"(?<![\w.$])(?:describe|context|suite|xdescribe|xcontext|fdescribe)(?:\.\w+)*\s*\(")
# An assertion on a literal cannot fail: expect(true).toBe(true), assert.ok(1), t.true(true). Strings are blanked.
_JS_TAUTOLOGY = re.compile(r"(?<![\w.$])(?:expect|assert(?:\.\w+)*|t\.\w+)\s*\(\s*"
                           r"(?:true|false|null|undefined|\d+(?:\.\d+)?|(['\"`])\s*\1)\s*[,)]")
_JS_MOCK_ASSERT = re.compile(r"\.(?:toHaveBeenCalled\w*|toBeCalled\w*|toHaveBeenLastCalledWith|lastCalledWith"
                             r"|toHaveBeenNthCalledWith|nthCalledWith|toHaveReturned\w*|toReturn\w*)\s*\("
                             r"|\bsinon\.assert\.|\.mock\.calls\b|\.mock\.results\b"
                             r"|\.(?:called|calledOnce|calledTwice|callCount|notCalled)\b|\.calledWith\w*\s*\(")
_PY_MOCK_CALLS = {"assert_called", "assert_called_once", "assert_called_with", "assert_called_once_with",
                  "assert_any_call", "assert_has_calls", "assert_not_called", "assert_awaited", "assert_awaited_once",
                  "assert_awaited_with", "assert_awaited_once_with", "assert_any_await", "assert_has_awaits",
                  "assert_not_awaited"}
_PY_MOCK_ATTRS = {"called", "call_count", "call_args", "call_args_list", "mock_calls", "method_calls", "await_count",
                  "await_args", "await_args_list"}


_JS_BEFORE_REGEX = {"return", "typeof", "of", "in", "case", "do", "else", "yield", "await", "void", "delete"}


def _blank(text: str) -> str:
    return "".join("\n" if c == "\n" else " " for c in text)


def _js_regex_end(text: str, start: int) -> int | None:
    """Index just past the regex literal opening at `start`, or None when this slash opens none on its line."""
    index, in_class = start + 1, False
    while index < len(text) and text[index] != "\n":
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            return index + 1
        index += 1
    return None


def strip_js_comments(text: str, strings: bool = False) -> str:
    """The text with // and /* */ comments blanked, and with strings=True the inside of every string
    and template literal blanked too (the quotes stay). Offsets and line breaks are kept. A regex
    literal is read as one, so a quote inside it opens no string; with strings=True its inside is
    blanked as well."""
    out: list[str] = []
    index, length = 0, len(text)
    quote: str | None = None
    while index < length:
        char = text[index]
        if quote:
            if char == "\\" and index + 1 < length:
                out.append(_blank(text[index:index + 2]) if strings else text[index:index + 2])
                index += 2
                continue
            if char == quote:
                quote = None
                out.append(char)
            else:
                out.append(_blank(char) if strings else char)
            index += 1
            continue
        if char in "'\"`":
            quote = char
            out.append(char)
            index += 1
            continue
        if text.startswith("//", index):
            end = text.find("\n", index)
            end = length if end < 0 else end
            out.append(" " * (end - index))
            index = end
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            end = length if end < 0 else end + 2
            out.append("".join("\n" if c == "\n" else " " for c in text[index:end]))
            index = end
            continue
        if char == "/":
            before = "".join(out[-12:]).rstrip()
            word = re.search(r"[\w$]+$", before)
            if not before or before[-1] in "(,=:[!&|?{};+-*%<>~^" or (word and word.group() in _JS_BEFORE_REGEX):
                end = _js_regex_end(text, index)
                if end is not None:
                    out.append("/" + (_blank(text[index + 1:end - 1]) if strings else text[index + 1:end - 1]) + "/")
                    index = end
                    continue
        out.append(char)
        index += 1
    return "".join(out)


def strip_py_comments(text: str) -> str:
    """Comments and the inside of string literals blanked, offsets and line breaks kept (tokenize).
    A file that does not tokenize gets its whole line # comments blanked only."""
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    chars = list(text)
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type not in (tokenize.COMMENT, tokenize.STRING):
                continue
            begin = starts[token.start[0] - 1] + token.start[1]
            end = starts[token.end[0] - 1] + token.end[1]
            if token.type == tokenize.STRING:
                first = min((token.string.find(q) for q in "'\"" if q in token.string), default=0)
                quote = token.string[first:first + 3]
                width = 3 if len(quote) == 3 and len(set(quote)) == 1 else 1
                begin, end = begin + first + width, end - width
            for offset in range(begin, max(begin, end)):
                if chars[offset] != "\n":
                    chars[offset] = " "
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return "\n".join("" if line.lstrip().startswith("#") else line for line in text.splitlines())
    return "".join(chars)


def _call_span(text: str, open_paren: int) -> int:
    """Index just past the parenthesis that closes the one at `open_paren`, string aware."""
    depth, index, quote = 0, open_paren, None
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in "'\"`":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return len(text)


class Analysis:
    """Counts and per test facts for one file's text. `markers` counts by the text patterns, the plain rule.
    `seen_markers` counts what the parse tree or the token stream found, and `scope_markers` holds the markers that
    are not on one test, as (kind, identity)."""

    def __init__(self, markers: dict[str, int], assertions: int, tests: dict[str, dict[str, Any]],
                 parsed: bool = True, seen_markers: dict[str, int] | None = None,
                 scope_markers: set[tuple[str, str]] | None = None,
                 uncollected: dict[str, dict[str, Any]] | None = None):
        self.markers, self.assertions, self.tests, self.parsed = markers, assertions, tests, parsed
        self.uncollected = uncollected or {}      # test methods of classes pytest would not collect
        self.seen_markers = markers if seen_markers is None else seen_markers
        self.scope_markers = scope_markers or set()

    @property
    def test_count(self) -> int:
        return len(self.tests)


# ── Python: which marker covers which test, from the parse tree ─────────────────
MARKER_KINDS = ("skip", "xfail")
_PY_DECLARED = {"pytest.mark.skip": "skip", "pytest.mark.skipif": "skip", "pytest.mark.xfail": "xfail",
                "unittest.skip": "skip", "unittest.skipIf": "skip", "unittest.skipUnless": "skip",
                "unittest.expectedFailure": "xfail", "unittest.case.skip": "skip", "unittest.case.skipIf": "skip",
                "unittest.case.skipUnless": "skip", "unittest.case.expectedFailure": "xfail"}
_PY_EXECUTED = {"pytest.skip": "skip", "pytest.importorskip": "skip", "pytest.xfail": "xfail",
                "unittest.SkipTest": "skip", "unittest.case.SkipTest": "skip"}
_PY_BARE_DECORATORS = {"skip": "skip", "skipIf": "skip", "skipUnless": "skip", "expectedFailure": "xfail"}
# Names pytest and unittest call themselves before a test: a marker in one covers everything under it.
_PY_SETUP = {"setUp", "asyncSetUp", "setUpClass", "setUpModule", "setup_method", "setup_function", "setup_class",
             "setup_module", "setup"}
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _dotted(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """`pt.mark.skip` as pytest.mark.skip, with import aliases followed; None for anything else."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    return ".".join([aliases.get(node.id, node.id), *reversed(parts)])


def _py_aliases(tree: ast.AST) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update({name.asname: name.name for name in node.names if name.asname})
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            aliases.update({name.asname or name.name: f"{node.module}.{name.name}" for name in node.names})
    return aliases


def _py_mentions(root: ast.AST, aliases: dict[str, str], walk=None) -> list[tuple[str, bool, ast.AST]]:
    """Every marker named under `root`: (kind, runs where it stands, node). Any mention counts, not only a call or a
    decorator, so a marker kept in a variable or a pytest.param(marks=...) is seen."""
    found: list[tuple[str, bool, ast.AST]] = []
    for node in (walk if walk is not None else ast.walk(root)):
        if isinstance(node, ast.Attribute) and node.attr == "skipTest":
            found.append(("skip", True, node))
        elif isinstance(node, ast.Attribute) or (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)):
            name = _dotted(node, aliases)
            if name in _PY_DECLARED:
                found.append((_PY_DECLARED[name], False, node))
            elif name in _PY_EXECUTED:
                found.append((_PY_EXECUTED[name], True, node))
        if isinstance(node, ast.Call) and _dotted(node.func, aliases) == "pytest.mark.parametrize":
            values = node.args[1] if len(node.args) > 1 else next(
                (keyword.value for keyword in node.keywords if keyword.arg == "argvalues"), None)
            if isinstance(values, (ast.List, ast.Tuple)) and not values.elts:   # pytest skips such a test
                found.append(("skip", False, node))
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            found += _bare_decorators(node, aliases)
    return found


def _bare_decorators(node: ast.AST, aliases: dict[str, str]) -> list[tuple[str, bool, ast.AST]]:
    """@skip, @skipIf(...), @expectedFailure with no import to follow (a star import, for example)."""
    found: list[tuple[str, bool, ast.AST]] = []
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name) and target.id in _PY_BARE_DECORATORS and target.id not in aliases:
            found.append((_PY_BARE_DECORATORS[target.id], False, target))
    return found


def _outside_defs(statements: list[ast.stmt]) -> list[ast.AST]:
    """The nodes of these statements, without going into a function or a class."""
    out: list[ast.AST] = []
    stack: list[ast.AST] = list(statements)
    while stack:
        node = stack.pop()
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            continue
        out.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return out


def _is_fixture(function: ast.AST, aliases: dict[str, str]) -> tuple[bool, str | None, bool]:
    """(is a pytest fixture, its name= override, autouse), from the decorators."""
    for decorator in function.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        name = _dotted(call.func if call else decorator, aliases)
        if name not in {"pytest.fixture", "pytest.yield_fixture"}:
            continue
        keywords = {k.arg: k.value for k in (call.keywords if call else [])}
        given = keywords.get("name")
        auto = keywords.get("autouse")
        return (True, given.value if isinstance(given, ast.Constant) and isinstance(given.value, str) else None,
                not (auto is None or (isinstance(auto, ast.Constant) and not auto.value)))
    return False, None, False


def _references(function: ast.AST, aliases: dict[str, str]) -> set[str]:
    """Names the function can reach: names it reads, self.x and cls.x, fixtures it asks for by parameter, and
    fixtures named in usefixtures."""
    names = {arg.arg for arg in function.args.posonlyargs + function.args.args + function.args.kwonlyargs}
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("self", "cls"):
            names.add(node.attr)
    return names | _usefixtures(function, aliases)


def _usefixtures(root: ast.AST, aliases: dict[str, str]) -> set[str]:
    return {arg.value for node in ast.walk(root)
            if isinstance(node, ast.Call) and _dotted(node.func, aliases) == "pytest.mark.usefixtures"
            for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)}


def _turned_off(nodes: Any) -> list[ast.AST]:
    """The targets of __test__ = False among these nodes: `__test__`, or `something.__test__`."""
    found: list[ast.AST] = []
    for node in nodes:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and not node.value.value:
            found += [target for target in node.targets
                      if (isinstance(target, ast.Name) and target.id == "__test__")
                      or (isinstance(target, ast.Attribute) and target.attr == "__test__")]
    return found


class _PyTree:
    """One Python file's tests, classes and helpers, and which marker covers which test."""

    def __init__(self, tree: ast.Module, patterns: tuple[str, ...] = CLASS_PATTERNS):
        self.tree, self.aliases, self.patterns = tree, _py_aliases(tree), patterns
        self.uncollected: dict[str, ast.AST] = {}
        self._cases: set[str] = set()             # classes of this file that derive from TestCase
        self.tests: dict[str, tuple[ast.AST, tuple[str, ...]]] = {}
        self.classes: dict[str, ast.ClassDef] = {}
        self.helpers: dict[tuple[tuple[str, ...], str], ast.AST] = {}
        self._automatic: dict[tuple[str, ...], list[tuple[tuple[str, ...], str]]] = {}
        self._walk(tree, ())

    def _collected(self, node: ast.ClassDef) -> bool:
        """Would pytest collect this class: a unittest TestCase, or a name python_classes accepts and no __init__ or
        __new__. A base this file does not define may be a TestCase, so such a class counts as collected."""
        unknown = False
        for base in node.bases:
            name = _dotted(base, self.aliases) or ""
            if name.rsplit(".", 1)[-1].endswith("TestCase") or name in self._cases:
                self._cases.add(node.name)
                return True
            unknown = unknown or (name != "object" and name not in self.classes)
        if unknown:
            return True
        if self._has_constructor(node, set()):
            return False
        return any(fnmatch.fnmatchcase(node.name, pattern) if set(pattern) & set("*?[") else node.name.startswith(pattern)
                   for pattern in self.patterns)

    def _has_constructor(self, node: ast.ClassDef, seen: set[str]) -> bool:
        """__init__ or __new__ on the class or on a base this file defines: pytest refuses both."""
        if any(isinstance(item, _FUNCTIONS) and item.name in ("__init__", "__new__") for item in node.body):
            return True
        seen.add(node.name)
        names = (_dotted(base, self.aliases) or "" for base in node.bases)
        return any(self._has_constructor(self.classes[name], seen) for name in names if name in self.classes and name not in seen)

    def _walk(self, node: ast.AST, classes: tuple[str, ...], collected: bool = True) -> None:
        prefix = "".join(f"{name}." for name in classes)
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                self.classes[f"{prefix}{child.name}"] = child
                self._walk(child, (*classes, child.name), collected and self._collected(child))
            elif isinstance(child, _FUNCTIONS):
                if child.name.startswith("test") and collected:
                    self.tests[f"{prefix}{child.name}"] = (child, classes)
                else:
                    if child.name.startswith("test"):
                        self.uncollected[f"{prefix}{child.name}"] = child
                    self.helpers[(classes, child.name)] = child
                    fixture, name, _auto = _is_fixture(child, self.aliases)
                    if fixture and name:
                        self.helpers[(classes, name)] = child

    def lookup(self, name: str, classes: tuple[str, ...],
               seen: set[tuple[str, ...]] | None = None) -> tuple[tuple[str, ...], str] | None:
        """The helper `name` means from inside `classes`: this class, its bases in this file, its outer classes, the
        module. `seen` stops a class named as its own base (a redefinition) going round for ever."""
        seen = set() if seen is None else seen
        for depth in range(len(classes), -1, -1):
            scope = classes[:depth]
            if (scope, name) in self.helpers:
                return scope, name
            if scope and scope not in seen:
                seen.add(scope)
                for base in self._bases(scope):
                    found = self.lookup(name, base, seen)
                    if found:
                        return found
        return None

    def _bases(self, classes: tuple[str, ...]) -> list[tuple[str, ...]]:
        node = self.classes.get(".".join(classes))
        names = [base.id for base in (node.bases if node else []) if isinstance(base, ast.Name)]
        return [(name,) for name in names if name in self.classes]

    def class_chain(self, classes: tuple[str, ...]) -> list[str]:
        """The class, its outer classes and their bases in this file, as qualified names."""
        chain: list[str] = []
        stack = [classes[:depth] for depth in range(1, len(classes) + 1)]
        while stack:
            scope = stack.pop()
            name = ".".join(scope)
            if name in self.classes and name not in chain:
                chain.append(name)
                stack.extend(self._bases(scope))
        return chain

    def reached(self, function: ast.AST, classes: tuple[str, ...]) -> list[tuple[tuple[str, ...], str]]:
        """The helpers a function reaches, through calls, fixtures and usefixtures, in this file."""
        seen: list[tuple[tuple[str, ...], str]] = []
        stack = [(function, classes)]
        while stack:
            current, scope = stack.pop()
            for name in sorted(_references(current, self.aliases)):
                key = self.lookup(name, scope)
                if key and key not in seen:
                    seen.append(key)
                    stack.append((self.helpers[key], key[0]))
        return seen

    def automatic(self, classes: tuple[str, ...]) -> list[tuple[tuple[str, ...], str]]:
        """Setup functions and autouse fixtures of the module and of this class chain: they run for the test."""
        if classes in self._automatic:
            return self._automatic[classes]
        chain = self.class_chain(classes)
        scopes = [(), *(tuple(name.split(".")) for name in chain)]
        out = [key for key, function in self.helpers.items() if key[0] in scopes
               and (function.name in _PY_SETUP or _is_fixture(function, self.aliases)[2])]
        # usefixtures on a class or in a module's pytestmark
        named: set[str] = set()
        for name in chain:
            named |= _usefixtures(self.classes[name], self.aliases)
        for statement in self.tree.body:
            if not isinstance(statement, (*_FUNCTIONS, ast.ClassDef)):
                named |= _usefixtures(statement, self.aliases)
        out += [key for key in (self.lookup(name, classes) for name in sorted(named)) if key]
        self._automatic[classes] = out
        return out


def _py_marker_facts(scan: _PyTree) -> tuple[dict[str, dict[str, Any]], dict[str, int], set[tuple[str, str]]]:
    """For each test {own, cover, scoped}: markers on it by kind, markers covering it at any scope by kind, and the
    (kind, identity) of those not on it alone. Also the markers the tree holds by kind, and every scope marker."""
    tree, aliases = scan.tree, scan.aliases
    seen: Counter = Counter()
    file_wide: list[tuple[str, str]] = []
    variables: dict[str, list[tuple[str, str]]] = {}
    used: set[str] = set()
    switched: Counter = Counter()                 # test or class name: __test__ = False set on it from outside

    def entries(label: str, hits: list[tuple[str, bool, ast.AST]]) -> list[tuple[str, str]]:
        return [(kind, f"{label}:{ast.dump(node)}") for kind, _runs, node in hits]

    def named(nodes: Any) -> list[tuple[str, str]]:
        """Marker variables this code names."""
        out: list[tuple[str, str]] = []
        for node in nodes:
            if isinstance(node, ast.Name) and node.id in variables:
                used.add(node.id)
                out.extend(variables[node.id])
        return out

    # Module level: pytestmark and anything that runs on import cover the file. A plain variable that holds a
    # declared marker covers whatever names it, and the file when nothing does.
    for statement in tree.body:
        if isinstance(statement, (*_FUNCTIONS, ast.ClassDef)):
            continue
        hits = _py_mentions(statement, aliases, _outside_defs([statement]))
        seen.update(kind for kind, _runs, _node in hits)
        for target in _turned_off(_outside_defs([statement])):
            seen["skip"] += 1
            holder = _dotted(target.value, {}) if isinstance(target, ast.Attribute) else None
            if holder in scan.tests or holder in scan.classes:
                switched[holder] += 1
            else:
                file_wide.append(("skip", f"module:__test__:{ast.dump(target)}"))
        names = [target.id for target in getattr(statement, "targets", []) if isinstance(target, ast.Name)]
        for hit, entry in zip(hits, entries("module", hits)):
            if hit[1] or not names or "pytestmark" in names:
                file_wide.append(entry)
            else:
                for name in names:
                    variables.setdefault(name, []).append(entry)

    class_markers: dict[str, list[tuple[str, str]]] = {}
    for name, node in scan.classes.items():
        nodes = _outside_defs(node.body) + [item for decorator in node.decorator_list for item in ast.walk(decorator)]
        hits = _py_mentions(node, aliases, nodes) + _bare_decorators(node, aliases)
        seen.update(kind for kind, _runs, _node in hits)
        off = [("skip", f"class {name}:__test__")] * (switched[name] + len(_turned_off(nodes)))
        seen["skip"] += len(_turned_off(nodes))
        class_markers[name] = entries(f"class {name}", hits) + named(nodes) + off

    helper_markers: dict[tuple[tuple[str, ...], str], list[tuple[str, str]]] = {}
    counted: set[int] = set()
    for key, function in scan.helpers.items():
        hits = _py_mentions(function, aliases)
        if id(function) not in counted:              # a fixture with name= is listed under both names
            counted.add(id(function))
            seen.update(kind for kind, _runs, _node in hits)
        helper_markers[key] = entries(f"helper {'.'.join(key[0])}.{function.name}", hits) + named(ast.walk(function))

    facts: dict[str, dict[str, Any]] = {}
    reached: set[tuple[tuple[str, ...], str]] = set()
    covered: set[str] = set()
    for key, (function, classes) in scan.tests.items():
        hits = _py_mentions(function, aliases)
        seen.update(kind for kind, _runs, _node in hits)
        own = Counter(kind for kind, _runs, _node in hits)
        own.update(kind for kind, _ in named(ast.walk(function)))
        own["skip"] += switched[key]
        scoped: list[tuple[str, str]] = []
        chain = scan.class_chain(classes)
        covered.update(chain)
        for name in chain:
            scoped += class_markers[name]
        automatic = scan.automatic(classes)
        helpers = dict.fromkeys(scan.reached(function, classes) + automatic)
        for found in automatic:
            helpers.update(dict.fromkeys(scan.reached(scan.helpers[found], found[0])))
        reached.update(helpers)
        for found in helpers:
            scoped += helper_markers[found]
        facts[key] = {"own": own, "scoped": scoped}

    # A marker that reaches no test may still act where this file cannot see it, so it covers the file.
    for name, found in class_markers.items():
        if name not in covered:
            file_wide += found
    for key, found in helper_markers.items():
        if key not in reached:
            file_wide += found
    for name, found in variables.items():
        if name not in used:
            file_wide += found

    scope_markers = set(file_wide)
    for row in facts.values():
        row["scoped"] = row["scoped"] + file_wide
        scope_markers |= set(row["scoped"])
        cover = Counter(row["own"])
        cover.update(kind for kind, _ in row["scoped"])
        row["cover"] = {kind: cover[kind] for kind in MARKER_KINDS}
        row["own"] = {kind: row["own"][kind] for kind in MARKER_KINDS}
    return facts, {kind: seen[kind] for kind in MARKER_KINDS}, scope_markers


def _py_marker_statement(statement: ast.stmt, aliases: dict[str, str]) -> bool:
    """A statement that only applies a marker: left out of the body a test is compared by."""
    if isinstance(statement, (ast.Expr, ast.Raise)):
        return bool(_py_mentions(statement, aliases))
    if isinstance(statement, ast.If) and not statement.orelse:
        return all(_py_marker_statement(inner, aliases) for inner in statement.body)
    return False


def _py_body(function: ast.AST, aliases: dict[str, str]) -> str:
    """The test's source without its name, decorators, docstring and marker lines, so renaming a test and adding
    pytest.skip() to it leaves the same body."""
    statements = list(function.body)
    if statements and isinstance(statements[0], ast.Expr) and isinstance(statements[0].value, ast.Constant) \
            and isinstance(statements[0].value.value, str):
        statements = statements[1:]
    return "\n".join(ast.unparse(s) for s in statements if not _py_marker_statement(s, aliases))


def _constant(node: ast.AST) -> bool:
    return not any(isinstance(sub, (ast.Name, ast.Attribute, ast.Call)) for sub in ast.walk(node))


def _py_live(function: ast.AST) -> list[ast.AST]:
    """The test's nodes that can run: nothing after an unconditional return or raise, no branch under a constant
    false condition."""
    out: list[ast.AST] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Constant):
            for inner in (node.body if node.test.value else node.orelse):
                visit(inner)
            return
        out.append(node)
        for child in ast.iter_child_nodes(node):
            visit(child)

    for statement in function.body:
        visit(statement)
        if isinstance(statement, (ast.Return, ast.Raise)):
            break
    return out


def _py_real_assertions(function: ast.AST) -> int:
    """Assertions that can fail: not a tautology, not dead code."""
    count = 0
    for node in _py_live(function):
        if isinstance(node, ast.Assert):
            count += not _constant(node.test)
        elif isinstance(node, ast.Raise):
            target = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            count += isinstance(target, ast.Name) and target.id == "AssertionError"
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if name in _PY_MOCK_CALLS or (name == "fail" and isinstance(func, ast.Attribute)):
                count += 1
            elif name in {"raises", "warns"} and isinstance(func, ast.Attribute) \
                    and isinstance(func.value, ast.Name) and func.value.id == "pytest":
                count += 1
            elif name.startswith("assert"):
                count += not (node.args and all(_constant(arg) for arg in node.args))
    return count


def _py_assertion_kinds(function: ast.AST) -> list[bool]:
    """One entry per assertion in the test: True when it asserts on a mock."""
    kinds: list[bool] = []

    def mocky(node: ast.AST) -> bool:
        return any(isinstance(sub, ast.Attribute) and sub.attr in _PY_MOCK_ATTRS for sub in ast.walk(node))

    for node in ast.walk(function):
        if isinstance(node, ast.Assert):
            kinds.append(mocky(node.test))
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if name in _PY_MOCK_CALLS:
                kinds.append(True)
            elif name.startswith("assert") or name == "fail" and isinstance(func, ast.Attribute):
                kinds.append(bool(node.args) and mocky(node.args[0]))
            elif name in {"raises", "warns"} and isinstance(func, ast.Attribute) \
                    and isinstance(func.value, ast.Name) and func.value.id == "pytest":
                kinds.append(False)
    return kinds


def analyse_python(text: str, patterns: tuple[str, ...] = CLASS_PATTERNS) -> Analysis:
    code = strip_py_comments(text)
    markers = {kind: len(pattern.findall(code)) for kind, pattern in _PY_MARKERS.items()}
    assertions = len(_PY_ASSERT.findall(code))
    tests: dict[str, dict[str, Any]] = {}
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        for match in re.finditer(r"^\s*(?:async\s+)?def\s+(test\w*)\s*\(", code, re.M):
            tests.setdefault(match.group(1), {"source": None, "line": code.count("\n", 0, match.start()) + 1})
        return Analysis(markers, assertions, tests, parsed=False)

    scan = _PyTree(tree, patterns)
    marker_facts, seen, scope_markers = _py_marker_facts(scan)
    for key, (function, _classes) in scan.tests.items():
        kinds = _py_assertion_kinds(function)
        tests[key] = {"source": ast.dump(function, include_attributes=False), "line": function.lineno,
                      "assertions": len(kinds), "mock_only": bool(kinds) and all(kinds),
                      "body": _py_body(function, scan.aliases), "real_assertions": _py_real_assertions(function),
                      **marker_facts[key]}
    uncollected = {key: {"body": _py_body(function, scan.aliases), "line": function.lineno}
                   for key, function in scan.uncollected.items()}
    return Analysis(markers, assertions, tests, seen_markers=seen, scope_markers=scope_markers, uncollected=uncollected)


def _js_body(code: str, bare: str, start: int, end: int) -> str:
    """The test's callback without its title, options and marker calls, so a renamed test keeps its body."""
    arrow = re.compile(r"=>|\bfunction\b").search(bare, start, end)
    text = code[arrow.start() if arrow else start:end]
    text = re.sub(r"\b(?:this|t)\.skip\s*\([^;)]*\)\s*;?", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _js_curried(text: str, open_paren: int) -> tuple[int, int]:
    """(the parenthesis holding the title, the end). test.each([...])('title', fn) and test.skipIf(x)('title', fn)
    take their title and body from the second call."""
    end = _call_span(text, open_paren)
    tail = re.compile(r"\s*\(").match(text, end)
    if tail:
        return tail.end() - 1, _call_span(text, tail.end() - 1)
    return open_paren, end


def _js_marker_facts(code: str, bare: str, spans: dict[str, tuple[int, int]]
                     ) -> tuple[dict[str, dict[str, Any]], set[tuple[str, str]]]:
    """Which marker covers which test. A marker inside a test's call is that test's. One inside a describe block but
    outside any test (describe.skip, this.skip() in a before hook) covers the tests of the block. Anywhere else (a
    shared options object, a top level hook) covers the file."""
    blocks = [(match.start(), _js_curried(bare, match.end() - 1)[1]) for match in _JS_DESCRIBE_CALL.finditer(bare)]
    own = {key: Counter() for key in spans}
    scoped: dict[str, list[tuple[str, str]]] = {key: [] for key in spans}
    scope_markers: set[tuple[str, str]] = set()
    for kind in MARKER_KINDS:
        for match in _JS_MARKERS[kind].finditer(bare):
            at = match.start()
            holder = next((key for key, (start, end) in spans.items() if start <= at < end), None)
            if holder is not None:
                own[holder][kind] += 1
                continue
            block = max((item for item in blocks if item[0] <= at < item[1]), default=None)
            text = re.sub(r"\s+", " ", code[at:at + 80])
            entry = (kind, f"{'file' if block is None else 'block'}:{text}")
            scope_markers.add(entry)
            for key, (start, _end) in spans.items():
                if block is None or block[0] <= start < block[1]:
                    scoped[key].append(entry)
    facts = {}
    for key in spans:
        cover = Counter(own[key])
        cover.update(kind for kind, _ in scoped[key])
        facts[key] = {"own": {kind: own[key][kind] for kind in MARKER_KINDS}, "scoped": scoped[key],
                      "cover": {kind: cover[kind] for kind in MARKER_KINDS}}
    return facts, scope_markers


def analyse_js(text: str) -> Analysis:
    code = strip_js_comments(text)                  # comments gone, strings kept (for titles)
    bare = strip_js_comments(text, strings=True)    # string insides blanked too, same offsets (for counting)
    markers = {kind: len(pattern.findall(bare)) for kind, pattern in _JS_MARKERS.items()}
    assertions = len(_JS_ASSERT.findall(bare))
    tests: dict[str, dict[str, Any]] = {}
    spans = _js_test_spans(code, bare)
    marker_facts, scope_markers = _js_marker_facts(code, bare, spans)
    for key, (start, end) in spans.items():
        body = bare[start:end]
        found = list(_JS_ASSERT.finditer(body))
        kinds = []
        for i, hit in enumerate(found):
            stop = found[i + 1].start() if i + 1 < len(found) else len(body)
            kinds.append(bool(_JS_MOCK_ASSERT.search(body[hit.start():stop])))
        tests[key] = {"source": re.sub(r"\s+", " ", code[start:end]).strip(),
                      "line": code.count("\n", 0, start) + 1,
                      "assertions": len(kinds), "mock_only": bool(kinds) and all(kinds),
                      "body": _js_body(code, bare, start, end),
                      "real_assertions": max(0, len(kinds) - len(_JS_TAUTOLOGY.findall(body))), **marker_facts[key]}
    return Analysis(markers, assertions, tests, scope_markers=scope_markers)


def _js_test_spans(code: str, bare: str) -> dict[str, tuple[int, int]]:
    """{test title: (start, end)}, in file order. A repeated title gets #2, #3."""
    spans: dict[str, tuple[int, int]] = {}
    for match in _JS_TEST_CALL.finditer(bare):
        title_paren, end = _js_curried(bare, match.end() - 1)
        title_match = re.match(r"\(\s*(['\"`])((?:\\.|(?!\1).)*)\1", code[title_paren:end], re.S)
        title = title_match.group(2) if title_match else f"<untitled at offset {match.start()}>"
        key, n = title, 2
        while key in spans:
            key, n = f"{title} #{n}", n + 1
        spans[key] = (match.start(), end)
    return spans


def analyse(rel: str, text: str | None, patterns: tuple[str, ...] = CLASS_PATTERNS) -> Analysis | None:
    if text is None:
        return None
    kind = language(rel)
    if kind == "python":
        return analyse_python(text, patterns)
    if kind == "js":
        return analyse_js(text)
    return None


def lines_removed_or_changed(before: str, after: str) -> list[int]:
    """1-based base line numbers that the head removes or replaces (line ends and trailing space ignored)."""
    old = [line.rstrip() for line in before.splitlines()]
    new = [line.rstrip() for line in after.splitlines()]
    hit: list[int] = []
    for tag, i1, i2, _j1, _j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in ("delete", "replace"):
            hit += [n + 1 for n in range(i1, i2) if old[n].strip()]
    return hit


# ── what a test reaches, what a deleted test imported ───────────────────────────
def _py_module_file(rel: str, level: int, dotted: str | None, files: set[str]) -> str | None:
    """The file in this repository that an import in `rel` names: relative to it, or from the folders above it and
    their src folders, nearest first, because a test can run from any of them."""
    parts = [part for part in (dotted or "").split(".") if part]
    folder = posixpath.dirname(rel)
    roots: list[str] = []
    if level:
        for _ in range(level - 1):
            folder = posixpath.dirname(folder)
        roots.append(folder)
    else:
        while True:
            roots += [folder, posixpath.join(folder, "src")]
            if not folder:
                break
            folder = posixpath.dirname(folder)
    for root in roots:
        stem = posixpath.join(root, *parts) if parts else root
        for candidate in (f"{stem}.py", posixpath.join(stem, "__init__.py")):
            if candidate in files:
                return candidate
    return None


def _py_imports(tree: ast.AST, rel: str, files: set[str]) -> tuple[dict[str, tuple[str, str | None]], list[str]]:
    """({local name: (file in this repository, the name imported from it, or None for the module itself)}, the local
    files star imported)."""
    found: dict[str, tuple[str, str | None]] = {}
    stars: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                file = _py_module_file(rel, 0, name.name, files)
                if file:
                    found[name.asname or name.name] = (file, None)
        elif isinstance(node, ast.ImportFrom):
            for name in node.names:
                joined = f"{node.module}.{name.name}" if node.module else name.name
                module = None if name.name == "*" else _py_module_file(rel, node.level, joined, files)
                if module:
                    found[name.asname or name.name] = (module, None)
                    continue
                file = _py_module_file(rel, node.level, node.module, files)
                if file and name.name == "*":
                    stars.append(file)
                elif file:
                    found[name.asname or name.name] = (file, name.name)
    return found, stars


def _py_attributes(tree: ast.AST, local: str) -> set[str]:
    """What the code uses from a module imported as `local`."""
    return {node.attr for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and _dotted(node.value, {}) == local}


def _parse(text: str | None) -> ast.Module | None:
    if text is None:
        return None
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


def _class_asserts(node: ast.ClassDef) -> bool:
    return any(isinstance(item, _FUNCTIONS) and _py_real_assertions(item) for item in node.body)


def _outside_base(scan: _PyTree, classes: tuple[str, ...]) -> bool:
    """The class has a base this file does not define, other than unittest's TestCase: its methods cannot be read."""
    for name in scan.class_chain(classes):
        for base in scan.classes[name].bases:
            local = isinstance(base, ast.Name) and base.id in scan.classes
            if not local and (_dotted(base, scan.aliases) or "").rsplit(".", 1)[-1] != "TestCase":
                return True
    return False


def _py_reach(side: Side, rel: str, scan: _PyTree, starts: list[tuple[ast.AST, tuple[str, ...]]],
              depth: int = 0) -> bool | None:
    """True when these functions reach an assertion, in this file or in a file of this repository; False when they
    do not; None when a name could not be read, so nobody can say. `depth` bounds the walk across files."""
    functions = list(starts)
    for function, classes in starts:
        for key in dict.fromkeys(scan.reached(function, classes) + scan.automatic(classes)):
            functions.append((scan.helpers[key], key[0]))
    unknown = False
    names: set[str] = set()
    for function, classes in functions:
        if _py_real_assertions(function):
            return True
        for name in _references(function, scan.aliases):
            if name in scan.classes and _class_asserts(scan.classes[name]):
                return True
            if scan.lookup(name, classes) is None:
                names.add(name)
        unknown = unknown or (_outside_base(scan, classes) and any(
            isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("self", "cls")
            and scan.lookup(node.attr, classes) is None for node in ast.walk(function)))
    files = side.files()
    imports, stars = _py_imports(scan.tree, rel, files)
    for name in sorted(names):
        targets: list[tuple[str, str]] = []
        if name in imports:
            file, attribute = imports[name]
            targets = [(file, attribute)] if attribute else [(file, used) for used in _py_attributes(scan.tree, name)]
        else:                                     # a fixture from a conftest.py above this file
            folder = posixpath.dirname(rel)
            while True:
                conftest = posixpath.join(folder, "conftest.py")
                if conftest in files:
                    targets.append((conftest, name))
                if not folder:
                    break
                folder = posixpath.dirname(folder)
            unknown = unknown or bool(stars)
        for file, attribute in targets:
            found = _py_reach_in_file(side, file, attribute, depth)
            if found:
                return True
            unknown = unknown or (found is None and name in imports)
    return None if unknown else False


def _py_reach_in_file(side: Side, rel: str, name: str, depth: int) -> bool | None:
    """Does the function or class `name` in `rel` reach an assertion. None when the file cannot tell."""
    tree = _parse(side.text(rel))
    if tree is None or depth >= 3:
        return None
    scan = _PyTree(tree)
    if ((), name) in scan.helpers or name in scan.tests:
        function = scan.helpers[((), name)] if ((), name) in scan.helpers else scan.tests[name][0]
        return _py_reach(side, rel, scan, [(function, ())], depth + 1)
    if name in scan.classes:
        return _class_asserts(scan.classes[name])
    imports, _stars = _py_imports(tree, rel, side.files())
    if name in imports and imports[name][1]:      # imported here and exported again
        return _py_reach_in_file(side, imports[name][0], imports[name][1], depth + 1)
    return None


_JS_IMPORT = re.compile(r"""(?:\bfrom\s*|\brequire\s*\(\s*|\bimport\s*\(?\s*)(['"])(\.{1,2}/[^'"]+)\1""")
_JS_IMPORT_CLAUSE = re.compile(r"""(?:import\s+([^'";]+?)\s+from|(?:const|let|var)\s+([^=;]+?)\s*=\s*require\s*\()\s*"""
                               r"""\(?\s*(['"])(\.{1,2}/[^'"]+)\3""")


def _js_module_file(rel: str, spec: str, files: set[str]) -> str | None:
    stem = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
    suffixes = sorted(JS_SUFFIXES)
    for option in (stem, re.sub(r"\.[cm]?jsx?$", "", stem)):
        for candidate in (option, *(option + s for s in suffixes), *(f"{option}/index{s}" for s in suffixes)):
            if candidate in files:
                return candidate
    return None


def _js_reach(side: Side, rel: str, text: str, key: str) -> bool | None:
    """True when the JS test calls something that holds an assertion, in this file or a relative import; False when
    it does not; None when a relative import cannot be read."""
    code, bare = strip_js_comments(text), strip_js_comments(text, strings=True)
    span = _js_test_spans(code, bare).get(key)
    if span is None:
        return False
    called = set(re.findall(r"(?<![\w.$])([A-Za-z_$][\w$]*)\s*[.(]", bare[span[0]:span[1]]))
    for name in called:
        definition = re.search(rf"(?:\bfunction\s+{re.escape(name)}\s*\(|\b(?:const|let|var)\s+{re.escape(name)}\s*=)", bare)
        opening = bare.find("{", definition.end()) if definition else -1
        if opening >= 0 and _JS_ASSERT.search(bare, opening, _call_span(bare, opening)):
            return True
    unknown = False
    for match in _JS_IMPORT_CLAUSE.finditer(code):
        names = set(re.findall(r"[A-Za-z_$][\w$]*", match.group(1) or match.group(2) or ""))
        if names & called:
            file = _js_module_file(rel, match.group(4), side.files())
            module = side.text(file) if file else None
            if module is None:
                unknown = True
            elif _JS_ASSERT.search(strip_js_comments(module, strings=True)):
                return True
    return None if unknown else False


def reaches_assertion(side: Side, rel: str, key: str) -> bool | None:
    """Does this test reach an assertion, directly or through what it calls. None when that cannot be read."""
    if language(rel) == "js":
        text = side.text(rel)
        facts = analyse_js(text).tests.get(key) if text is not None else None
        return True if facts and facts["real_assertions"] else _js_reach(side, rel, text or "", key)

    def make(text: str | None) -> _PyTree | None:
        tree = _parse(text)
        return None if tree is None else _PyTree(tree, class_patterns(side, rel))
    scan = side.scan(rel, make)
    return _py_reach(side, rel, scan, [scan.tests[key]]) if scan is not None and key in scan.tests else None


def code_gone(rel: str, text: str | None, before: Side, after: Side, changes: list[Change],
              config: dict[str, Any]) -> list[str] | None:
    """The production modules a deleted test imported, when every one is gone: absent at the head, not renamed, and
    nothing the test used from them defined in a file the change touched. None otherwise, and for a test that imports
    nothing of this repository: then the deletion has no explanation here and stays a failure."""
    used: dict[str, set[str]] = {}
    if language(rel) == "python":
        tree = _parse(text)
        if tree is None:
            return None
        imports, stars = _py_imports(tree, rel, before.files())
        for local, (file, attribute) in imports.items():
            used.setdefault(file, set()).update({attribute} if attribute else _py_attributes(tree, local))
        for file in stars:
            used.setdefault(file, set())
    elif language(rel) == "js" and text is not None:
        code = strip_js_comments(text)
        for match in _JS_IMPORT.finditer(code):
            file = _js_module_file(rel, match.group(2), before.files())
            if file:
                used.setdefault(file, set())
        for match in _JS_IMPORT_CLAUSE.finditer(code):
            file = _js_module_file(rel, match.group(4), before.files())
            if file:
                used[file].update(re.findall(r"[A-Za-z_$][\w$]*", match.group(1) or match.group(2) or ""))
    production = {file: names for file, names in used.items()
                  if not is_test_file(file, config) and not is_test_support(file, config)}
    if not production:
        return None
    present, renamed = after.files(), {c.old for c in changes if c.status == "R"}
    if any(file in present or file in renamed for file in production):
        return None
    wanted = set().union(*production.values())
    for change in changes:
        if change.status == "D" or change.new is None or is_test_file(change.new, config) or not language(change.new):
            continue
        if wanted & _defined_names(change.new, after.text(change.new)):
            return None
    return sorted(production)


def _defined_names(rel: str, text: str | None) -> set[str]:
    """Top level names a source file defines."""
    if language(rel) == "js":
        return set(re.findall(r"\b(?:function\*?|class|const|let|var)\s+([A-Za-z_$][\w$]*)", text or ""))
    tree = _parse(text)
    names: set[str] = set()
    for node in (tree.body if tree else []):
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
    return names


# ── configuration ───────────────────────────────────────────────────────────────
def load_config(repo: Path, path: str | None, side: Side | None = None) -> tuple[dict[str, Any], str | None]:
    """The config: an explicit file, else the repository's own at `side` (the compared commit: see the docstring)."""
    config: dict[str, Any] = {"rules": dict(RULES), "test_globs": [], "ignore_globs": [],
                              "approval_labels": list(DEFAULT_APPROVAL_LABELS)}
    source = Path(path) if path else repo / CONFIG_FILE
    text = side.text(CONFIG_FILE.as_posix()) if side is not None and not path else None
    if not path and (text is None if side is not None else not source.is_file()):
        return config, None
    try:
        raw = json.loads(source.read_text(encoding="utf-8-sig") if text is None else text.lstrip("\ufeff"))
    except (OSError, ValueError, RecursionError) as error:
        raise CheckError(f"the config {source} could not be read as JSON: {error}")
    if not isinstance(raw, dict):
        raise CheckError(f"the config {source} must be a JSON object")
    unknown = set(raw) - CONFIG_KEYS
    if unknown:
        raise CheckError(f"the config {source} has unknown keys: {sorted(unknown)} (known: {sorted(CONFIG_KEYS)})")
    if not isinstance(raw.get("rules") or {}, dict):
        raise CheckError(f"the config {source} key rules must be an object of rule names")
    for rule, value in (raw.get("rules") or {}).items():
        if rule not in RULES:
            raise CheckError(f"the config {source} names an unknown rule {rule!r} (known: {sorted(RULES)})")
        if value not in (FAIL, WARN, OFF):
            raise CheckError(f"the config {source} sets {rule} to {value!r}; use fail, warn or off")
        config["rules"][rule] = value
    for key in ("test_globs", "ignore_globs", "approval_labels"):
        if key in raw:
            if not isinstance(raw[key], list) or not all(isinstance(v, str) for v in raw[key]):
                raise CheckError(f"the config {source} key {key} must be a list of strings")
            config[key] = list(raw[key])
    return config, CONFIG_FILE.as_posix() if text is not None else str(source)


# ── the check ───────────────────────────────────────────────────────────────────
def _finding(config: dict[str, Any], findings: list[dict[str, Any]], rule: str, path: str, message: str,
             line: int | None = None, severity: str | None = None) -> dict[str, Any] | None:
    """Add a finding at the rule's configured severity. `severity` lowers a fail for this finding only."""
    configured = config["rules"][rule]
    if configured == OFF:
        return None
    row = {"rule": rule, "severity": severity if severity and configured == FAIL else configured, "path": path,
           "message": message}
    if line:
        row["line"] = line
    findings.append(row)
    return row


_MARKER_RULE = {"skip": "new-skip-marker", "xfail": "new-xfail-marker", "only": "new-only-marker",
                "todo": "new-todo-marker"}


class FilePair:
    """One test file's two sides, for the rules that compare tests."""

    def __init__(self, change: Change, old: Analysis | None, new: Analysis | None):
        self.change, self.old, self.new = change, old, new

    @property
    def comparable(self) -> bool:
        """Neither side failed to parse, so tests have an identity."""
        return all(side is None or side.parsed for side in (self.old, self.new))


def _similarity(one: str | None, two: str | None) -> float:
    return difflib.SequenceMatcher(None, one or "", two or "", autojunk=False).ratio()


def match_tests(olds: dict[tuple[str, str], dict[str, Any]], news: dict[tuple[str, str], dict[str, Any]],
                links: dict[str, str]) -> tuple[dict[tuple[str, str], tuple[str, str]], set[tuple[str, str]]]:
    """Which base test each head test is, by (path, test): same file and name, then the same body in any file, then
    the same name in any file. Returns the matches and the base tests left over."""
    matched: dict[tuple[str, str], tuple[str, str]] = {}
    free = set(olds)
    for new in sorted(news):
        old = (links.get(new[0], ""), new[1])
        if old in free:
            matched[new] = old
            free.discard(old)
    for identity in (lambda facts, key: facts.get("body") or None, lambda _facts, key: key[1].rsplit(".", 1)[-1]):
        waiting: dict[str | None, list[tuple[str, str]]] = {}
        for old in sorted(free):
            waiting.setdefault(identity(olds[old], old), []).append(old)
        for new in sorted(set(news) - set(matched)):
            wanted = identity(news[new], new)
            if wanted is not None and waiting.get(wanted):
                matched[new] = waiting[wanted].pop(0)
                free.discard(matched[new])
    return matched, free


def _plain_marker_rule(config: dict[str, Any], findings: list[dict[str, Any]], pair: FilePair, kind: str,
                       counts: str = "markers") -> None:
    was = getattr(pair.old, counts).get(kind, 0) if pair.old else 0
    now = getattr(pair.new, counts).get(kind, 0)
    if now > was:
        _finding(config, findings, _MARKER_RULE[kind], pair.change.new,
                 f"{now - was} new {kind} marker(s) ({was} before, {now} after)")


def _names(items: list[str]) -> str:
    shown = ", ".join(items[:5])
    return f"{shown} and {len(items) - 5} more" if len(items) > 5 else shown


def judge_tests(pairs: list[FilePair], before: Side, after: Side, config: dict[str, Any],
                findings: list[dict[str, Any]]) -> dict[str, list[str]]:
    """The per test rules: new-skip-marker, new-xfail-marker, new-test-skipped and test-emptied. Returns, by kept file
    with fewer tests, the tests it lost that no changed test file holds, for test-count-dropped."""
    olds: dict[tuple[str, str], dict[str, Any]] = {}
    news: dict[tuple[str, str], dict[str, Any]] = {}
    base_scope: dict[str, set[tuple[str, str]]] = {}
    links: dict[str, str] = {}
    for pair in pairs:
        if not pair.comparable:
            if pair.new is not None:
                for kind in MARKER_KINDS:
                    _plain_marker_rule(config, findings, pair, kind)
            continue
        if pair.old is not None and pair.new is not None:
            links[pair.change.new] = pair.change.old
            if not pair.new.tests:                    # nothing to attribute a marker to
                for kind in MARKER_KINDS:
                    _plain_marker_rule(config, findings, pair, kind, "seen_markers")
        if pair.old is not None:
            olds.update({(pair.change.old, key): facts for key, facts in pair.old.tests.items()})
        if pair.new is not None:
            news.update({(pair.change.new, key): facts for key, facts in pair.new.tests.items()})
            base_scope[pair.change.new] = pair.old.scope_markers if pair.old else set()

    matched, left = match_tests(olds, news, links)
    # A base test can leave without a trace. An unmarked test with a similar body is an edited copy, which still runs.
    # A new test that is marked or holds no assertion takes the place of one that left its own file, or of a similar
    # one from another file: otherwise rewriting a test while skipping it would read as a new test. Across files a
    # dissimilar pair proves nothing: on a real pull request it took an unrelated new test for a rewritten old one.
    open_tests = set(left)
    # A method whose class pytest no longer collects is a test turned off, whatever the count says.
    off: list[tuple[str, str, int | None]] = []
    for pair in pairs:
        if pair.comparable and pair.new is not None:
            for key, row in sorted(pair.new.uncollected.items()):
                same = [old for old in sorted(open_tests) if olds[old]["body"] == row["body"] or (
                    old[0] == links.get(pair.change.new) and old[1].rsplit(".", 1)[-1] == key.rsplit(".", 1)[-1])]
                if same:
                    open_tests.discard(same[0])
                    off.append((pair.change.new, f"{key} (was {same[0][1]}: pytest no longer collects its class)", row["line"]))
    marked = {new for new, facts in news.items() if new not in matched and (
        any(facts["own"].values()) or any(entry not in base_scope[new[0]] for entry in facts["scoped"]))}
    hollow: set[tuple[str, str]] = set()
    if open_tests:
        hollow = {new for new, facts in news.items() if new not in matched and new not in marked
                  and not facts["real_assertions"] and reaches_assertion(after, *new) is False}
    for new in sorted(set(news) - set(matched) - marked - hollow):
        best = max(sorted(open_tests), key=lambda old: _similarity(olds[old]["body"], news[new]["body"]), default=None)
        if best is not None and _similarity(olds[best]["body"], news[new]["body"]) >= SIMILAR_BODY:
            open_tests.discard(best)
    replaced: dict[tuple[str, str], tuple[str, str]] = {}
    for new in sorted(marked | hollow):
        best = max(sorted(open_tests), default=None, key=lambda old: (
            links.get(new[0]) == old[0], _similarity(olds[old]["body"], news[new]["body"])))
        if best is not None and (links.get(new[0]) == best[0]
                                 or _similarity(olds[best]["body"], news[new]["body"]) >= SIMILAR_BODY):
            replaced[new] = best
            open_tests.discard(best)

    hits: dict[tuple[str, str], list[tuple[str, int | None]]] = {}
    for path, name, line in off:
        hits.setdefault(("skip", path), []).append((name, line))
    emptied: list[tuple[str, str, int | None]] = []
    for new, old in {**matched, **replaced}.items():
        facts, past = news[new], olds[old]
        was_here = "" if old == (links.get(new[0], ""), new[1]) else f" (was {old[0]}: {old[1]})"
        for kind in MARKER_KINDS:
            if facts["cover"][kind] > past["cover"][kind]:
                hits.setdefault((kind, new[0]), []).append((new[1] + was_here, facts.get("line")))
        if not facts["real_assertions"]:          # also when only a helper it delegates to changed
            had = past["real_assertions"] or reaches_assertion(before, *old) is True
            if had and reaches_assertion(after, *new) is False:
                emptied.append((new[0], new[1] + was_here, facts.get("line")))
    fresh: dict[str, list[tuple[str, int | None]]] = {}
    for new in sorted(marked - set(replaced)):
        fresh.setdefault(new[0], []).append((new[1], news[new].get("line")))

    for (kind, path), tests in sorted(hits.items()):
        word = "a skip" if kind == "skip" else "an expected failure"
        _finding(config, findings, _MARKER_RULE[kind], path,
                 f"{len(tests)} test(s) that existed at the base now carry {word} marker: "
                 f"{_names([name for name, _ in tests])}", tests[0][1])
    for path, tests in sorted(fresh.items()):
        _finding(config, findings, "new-test-skipped", path,
                 f"{len(tests)} new test(s) carry a skip or expected failure marker, so they may not run in CI: "
                 f"{_names([name for name, _ in tests])}. This hides no existing test", tests[0][1])
    for path, name, line in emptied:
        _finding(config, findings, "test-emptied", path,
                 f"test {name} had assertions at the base and now has none, and nothing it calls holds one", line)
    lost: dict[str, list[str]] = {}
    for pair in pairs:
        if pair.comparable and pair.old is not None and pair.new is not None and len(pair.new.tests) < len(pair.old.tests):
            names = [old[1] for old in sorted(open_tests) if old[0] == pair.change.old]
            if names:
                lost[pair.change.new] = names
    return lost


# ── what pytest is told to run ──────────────────────────────────────────────────
_PYTEST_SECTIONS = {"pytest.ini": "pytest", ".pytest.ini": "pytest", "tox.ini": "pytest", "setup.cfg": "tool:pytest"}
_PYTEST_TOML = {"pyproject.toml": (("tool", "pytest", "ini_options"), ("tool", "pytest")),
                "pytest.toml": (("pytest",),), ".pytest.toml": (("pytest",),)}
_SUITE_KEYS = ("python_files", "python_classes", "python_functions", "testpaths", "norecursedirs")
_CONFTEST_NAMES = ("collect_ignore", "collect_ignore_glob")
_CONFTEST_HOOKS = ("pytest_collection_modifyitems", "pytest_ignore_collect", "pytest_runtest_setup", "pytest_runtest_call",
                   "pytest_pyfunc_call", "pytest_runtest_protocol", "pytest_pycollect_makeitem")
_BARE_SHORT_FLAGS = set("qvxslh")                 # pytest's short options that take no value, so a bundle goes on
_PLUGINS_THAT_COLLECT = ("no:python", "no:unittest")  # -p no:cacheprovider and the like take no test out of the run
_ADD_MARKER_NAMES = {"skip", "skipif", "xfail"}


def _setting_lines(text: str) -> dict[str, list[str]]:
    """The file's lines for these keys, whole, when the file cannot be parsed: any edit to one still shows."""
    found: dict[str, list[str]] = {}
    for key in ("addopts", *_SUITE_KEYS):
        lines = re.findall(rf"(?m)^\s*{key}\s*[=:](.*)$", text)
        if lines:
            found[key] = [word for line in lines for word in line.split()]
    return found


def pytest_settings(rel: str, text: str | None) -> dict[str, list[str]]:
    """addopts and the collection settings of a pytest config file, as lists of words; {} when it has none."""
    name = rel.replace("\\", "/").rsplit("/", 1)[-1]
    if not text:
        return {}
    raw: dict[str, Any] = {}
    if name in _PYTEST_SECTIONS:
        parser = configparser.RawConfigParser(strict=False, allow_no_value=True, comment_prefixes=("#", ";"))
        try:
            parser.read_string(text)
        except configparser.Error:
            return _setting_lines(text)
        if parser.has_section(_PYTEST_SECTIONS[name]):
            raw = dict(parser.items(_PYTEST_SECTIONS[name]))
    elif name in _PYTEST_TOML:
        try:
            import tomllib
            data = tomllib.loads(text)
        except (ImportError, ValueError):
            return _setting_lines(text)
        for path in _PYTEST_TOML[name]:
            table: Any = data
            for part in path:
                table = table.get(part, {}) if isinstance(table, dict) else {}
            raw.update(table if isinstance(table, dict) else {})
    out: dict[str, list[str]] = {}
    for key in ("addopts", *_SUITE_KEYS):
        value = raw.get(key)
        if value is None:
            continue
        items = [str(item) for item in value] if isinstance(value, list) else [str(value)]
        words: list[str] = []
        for item in items:
            try:
                words += shlex.split(item)
            except ValueError:
                words.append(item)
        out[key] = words
    return out


def class_patterns(side: Side, rel: str) -> tuple[str, ...]:
    """python_classes for a test file, from the nearest pytest config above it, read at `side`."""
    def nearest() -> tuple[str, ...]:
        folder = posixpath.dirname(rel)
        while True:
            for name in (*_PYTEST_SECTIONS, *_PYTEST_TOML):
                candidate = posixpath.join(folder, name)
                if candidate in side.files():
                    settings = pytest_settings(candidate, side.text(candidate))
                    if settings.get("python_classes"):
                        return tuple(settings["python_classes"])
                    if settings:
                        return CLASS_PATTERNS
            if not folder:
                return CLASS_PATTERNS
            folder = posixpath.dirname(folder)
    return side.scan(f"classes:{posixpath.dirname(rel)}", lambda _text: nearest())


def _narrowing_options(words: list[str]) -> set[tuple[str, str]]:
    """The addopts that take tests out of the run, as (option, value)."""
    found: set[tuple[str, str]] = set()
    for index, word in enumerate(words):
        flag, equals, value = word.partition("=")
        following = words[index + 1] if index + 1 < len(words) else ""
        if flag in ("--ignore", "--ignore-glob", "--deselect"):
            found.add((flag, value if equals else following))
        elif flag in ("--collect-only", "--co"):
            found.add((flag, ""))
        elif word == "-p" and following in _PLUGINS_THAT_COLLECT:
            found.add(("-p", following))
        elif word.startswith("-p") and word[2:] in _PLUGINS_THAT_COLLECT:
            found.add(("-p", word[2:]))
        elif word.startswith("-") and not word.startswith("--"):
            for at, letter in enumerate(word[1:], 1):     # a bundle: -qk expr, -vm slow, -kexpr
                if letter in "km":
                    found.add((f"-{letter}", word[at + 1:] or following))
                    break
                if letter == "p" and (word[at + 1:] or following) in _PLUGINS_THAT_COLLECT:
                    found.add(("-p", word[at + 1:] or following))
                if letter not in _BARE_SHORT_FLAGS:       # the rest of the word is this option's value: -rfEm
                    break
    return found


def _config_narrowed(rel: str, before: str | None, after: str | None) -> list[str]:
    old, new = pytest_settings(rel, before), pytest_settings(rel, after)
    added = sorted(_narrowing_options(new.get("addopts", [])) - _narrowing_options(old.get("addopts", [])))
    found = [f"addopts gains {' '.join(part for part in pair if part)}" for pair in added]
    return found + [f"{key} changes" for key in _SUITE_KEYS if old.get(key) != new.get(key)]


def _conftest_shapes(text: str | None) -> Counter:
    """pytest's own names for narrowing a run, as this conftest.py uses them. A hook counts by its whole source, so
    editing one counts as adding it."""
    found: Counter = Counter()
    tree = _parse(text)
    if tree is None:                              # does not parse: count the names, so an added one still shows
        for name in (*_CONFTEST_NAMES, *_CONFTEST_HOOKS, "add_marker"):
            found[name] = len(re.findall(rf"\b{name}\b", text or ""))
        return found
    aliases = _py_aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in _CONFTEST_NAMES:
            found[node.id] += 1
        elif isinstance(node, _FUNCTIONS):
            if node.name in _CONFTEST_HOOKS:
                found[f"{node.name} {ast.dump(node)}"] += 1
            if _is_fixture(node, aliases)[2]:
                found["pytest.skip in an autouse fixture"] += sum(1 for _kind, runs, _hit in _py_mentions(node, aliases) if runs)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_marker":
            named = any(isinstance(arg, ast.Constant) and arg.value in _ADD_MARKER_NAMES for arg in node.args)
            if named or any(_py_mentions(arg, aliases) for arg in node.args):
                found["an add_marker of skip or xfail"] += 1
    return found


def judge_suite(changes: list[Change], before: Side, after: Side, config: dict[str, Any],
                findings: list[dict[str, Any]]) -> None:
    """suite-narrowed: on the diff, by the shape of pytest's own config and conftest names. A base with no test file
    has no run to narrow: the first config of a new repository sets the rules, it takes nothing away (both firings on
    real history were that)."""
    if not any(is_test_file(rel, config) for rel in before.files()):
        return
    for change in changes:
        if change.new is None or _glob_match(change.new.replace("\\", "/"), config["ignore_globs"]):
            continue
        name = change.new.replace("\\", "/").rsplit("/", 1)[-1]
        found: list[str] = []
        if name in _PYTEST_SECTIONS or name in _PYTEST_TOML:
            found = _config_narrowed(change.new, before.text(change.old), after.text(change.new))
        elif name == "conftest.py":
            added = _conftest_shapes(after.text(change.new)) - _conftest_shapes(before.text(change.old))
            found = sorted({f"adds {key.split(' ', 1)[0] if key.startswith('pytest_') else key}" for key in added})
        if found:
            _finding(config, findings, "suite-narrowed", change.new,
                     f"this can take tests out of the run: {'; '.join(found)}")


def load_gate_policy() -> Any:
    """gate_policy.py of this checkout, by path: never the repository under check, whose change could rewrite it."""
    try:
        spec = importlib.util.spec_from_file_location("eg_gate_policy", GATE_POLICY_MODULE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except (OSError, ImportError, AttributeError) as error:
        raise CheckError(f"{ACCEPTED_FILE} is present, and {GATE_POLICY_MODULE} could not be loaded to read it: {error}")


def _read_accepted(module: Any, repo: Path, side: Side) -> list[dict[str, str]]:
    text = side.text(ACCEPTED_FILE)
    if text is None:
        return []
    if side.commit is None:
        return module.load_accepted(repo)
    with tempfile.TemporaryDirectory(prefix="eg-accepted-") as folder:
        copy = Path(folder) / "accepted-findings.json"
        copy.write_bytes(text.encode("utf-8"))
        return module.load_accepted(repo, copy)


def accepted_findings(repo: Path, before: Side, after: Side) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """(the entries at the head, the entries the change itself added). A malformed file at the head is exit 2. A
    malformed file at the base accepted nothing, so every entry at the head counts as added."""
    if after.text(ACCEPTED_FILE) is None:
        return [], []
    module = load_gate_policy()
    try:
        head = _read_accepted(module, repo, after)
    except module.PolicyError as error:
        raise CheckError(str(error))
    try:
        base = _read_accepted(module, repo, before)
    except module.PolicyError:
        base = []
    return head, module.added_acceptances(base, head)


def known_failures_added(before: Side, after: Side) -> list[str]:
    """The lines of the known failing list whose test id is new at the head. Read as text: this check does not judge
    the file, the test run does."""
    def rows(side: Side) -> dict[str, str]:
        lines = [line.strip() for line in (side.text(KNOWN_FAILURES_FILE) or "").splitlines()]
        return {line.split("|")[0].strip(): line for line in lines if line and not line.startswith("#")}
    base, head = rows(before), rows(after)
    return [line for test_id, line in head.items() if test_id not in base]


def _same_config(before: str | None, after: str | None) -> bool:
    """A blob keeps a BOM and CRLF and the working tree reads without them, so an untouched file must not count as edited."""
    def plain(text: str | None) -> str | None:
        return None if text is None else text.lstrip("\ufeff").replace("\r\n", "\n")
    return plain(before) == plain(after)


class _NoConfig:
    """A side with no config file: the defaults, when the compared commit's file cannot be read."""

    @staticmethod
    def text(_rel: str) -> None:
        return None


def check(repo: Path, base_ref: str, head_ref: str | None = "HEAD", *, use_merge_base: bool = True,
          labels: list[str] | None = None, config_path: str | None = None) -> dict[str, Any]:
    """The full report. head_ref None means the working tree. Raises CheckError (exit 2)."""
    repo = repo_root(repo)
    base_commit = commit_of(repo, base_ref)
    head_commit = commit_of(repo, head_ref) if head_ref else None
    against = merge_base(repo, base_commit, head_commit or commit_of(repo, "HEAD")) if use_merge_base else base_commit
    changes = changed_entries(repo, against, head_commit)
    before, after = Side(repo, against), Side(repo, head_commit)
    config_broken = ""
    try:
        config, config_source = load_config(repo, config_path, before)
    except CheckError as error:
        if config_path:
            raise
        (config, config_source), config_broken = load_config(repo, None, _NoConfig()), str(error)
    config_changed = not config_path and not _same_config(before.text(CONFIG_FILE.as_posix()), after.text(CONFIG_FILE.as_posix()))
    findings: list[dict[str, Any]] = []
    if config_changed:
        try:
            load_config(repo, None, after)
        except CheckError as error:               # the bar is the base's, so the check still runs; this file just cannot merge
            findings.append({"rule": CONFIG_UNREADABLE, "severity": FAIL, "path": CONFIG_FILE.as_posix(),
                             "message": f"this change leaves the config unreadable: {error}"})
    not_analysed: list[str] = []
    counts: list[dict[str, Any]] = []
    totals = {"before": 0, "after": 0}
    touched_tests: list[str] = []
    pairs: list[FilePair] = []

    for change in changes:
        old_test = change.old is not None and is_test_file(change.old, config)
        new_test = change.new is not None and is_test_file(change.new, config)
        shown = change.new or change.old
        if not old_test and not new_test:
            if any(rel and is_test_support(rel, config) for rel in (change.old, change.new)):
                verb = {"D": "deleted", "A": "added"}.get(change.status, "changed")
                _finding(config, findings, "test-support-edited", shown,
                         f"test support {verb}: {shown}; a change here can weaken every test that uses it")
            continue
        touched_tests.append(shown)
        old_text = before.text(change.old) if old_test else None
        new_text = after.text(change.new) if new_test else None
        if old_test and not new_test:
            why = ("deleted" if change.status == "D" else
                   f"renamed to {change.new}, a name no test runner collects")
            modules = code_gone(change.old, old_text, before, after, changes, config) if change.status == "D" else None
            if modules:
                _finding(config, findings, "test-file-deleted", change.old,
                         f"existing test file deleted, and the code it tested is gone too: {_names(modules)}",
                         severity=WARN)
            else:
                _finding(config, findings, "test-file-deleted", change.old, f"existing test file {why}")
        elif old_test and new_test and old_text is not None and new_text is not None:
            removed = lines_removed_or_changed(old_text, new_text)
            if removed:
                where = f" (renamed from {change.old})" if change.old != change.new else ""
                _finding(config, findings, "test-file-edited", change.new,
                         f"existing test file has {len(removed)} line(s) removed or changed{where}, first at base "
                         f"line {removed[0]}", removed[0])
        old_facts = analyse(change.old, old_text, class_patterns(before, change.old)) if old_test else None
        new_facts = analyse(change.new, new_text, class_patterns(before, change.new)) if new_test else None
        if (old_test and old_facts is None and old_text is not None) or (new_test and new_facts is None and new_text is not None):
            not_analysed.append(shown)
            continue
        old_tests = old_facts.test_count if old_facts else 0
        new_tests = new_facts.test_count if new_facts else 0
        totals["before"] += old_tests
        totals["after"] += new_tests
        counts.append({"path": shown, "tests_before": old_tests, "tests_after": new_tests,
                       "assertions_before": old_facts.assertions if old_facts else 0,
                       "assertions_after": new_facts.assertions if new_facts else 0})
        pairs.append(FilePair(change, old_facts, new_facts))
        if new_facts is None:
            continue
        for kind in ("only", "todo"):
            _plain_marker_rule(config, findings, pairs[-1], kind)
        if old_facts is not None and new_facts.assertions < old_facts.assertions:
            _finding(config, findings, "assertions-removed", change.new,
                     f"assertions fell from {old_facts.assertions} to {new_facts.assertions}")
        for name, facts in new_facts.tests.items():
            previous = old_facts.tests.get(name) if old_facts else None
            if previous is not None and previous.get("source") == facts.get("source"):
                continue
            if "assertions" not in facts:
                continue
            state = "new" if previous is None else "changed"
            if facts["assertions"] == 0:
                _finding(config, findings, "test-without-assertion", change.new,
                         f"{state} test {name} has no assertion", facts.get("line"))
            elif facts["mock_only"]:
                _finding(config, findings, "mock-only-assertions", change.new,
                         f"{state} test {name} asserts only on mock calls, so it checks the wiring and not the "
                         "result; assert on what the code returns or changes as well", facts.get("line"))

    lost = judge_tests(pairs, before, after, config, findings)
    judge_suite(changes, before, after, config, findings)
    if totals["after"] >= totals["before"]:
        for path, names in sorted(lost.items()):
            row = _finding(config, findings, "test-count-dropped", path,
                           f"this file lost {len(names)} test(s) found in no changed test file: {_names(names)}. Tests "
                           "added elsewhere do not pay for them")
            if row:
                row["paths"] = [path]
    if totals["after"] < totals["before"]:
        dropped = [c["path"] for c in counts if c["tests_after"] < c["tests_before"]]
        row = _finding(config, findings, "test-count-dropped", ", ".join(dropped),
                       f"tests found in the changed test files fell from {totals['before']} to {totals['after']}")
        if row:
            row["paths"] = dropped

    accepted, added = accepted_findings(repo, before, after)
    module = load_gate_policy() if accepted else None
    for row in findings:
        if module is None or row["severity"] != FAIL or row["rule"] in NEVER_APPROVABLE:
            continue
        reasons = [module.accepted_reason(accepted, CHECK_NAME, row["rule"], path)
                   for path in row.get("paths", [row["path"]])]
        if all(reasons):
            row["severity"] = WARN
            row["accepted_reason"] = "; ".join(dict.fromkeys(reasons))

    labels = [label.strip() for label in (labels or []) if label.strip()]
    approving = sorted(set(labels) & set(config["approval_labels"]))
    deprecations: list[str] = []
    if approving:
        deprecations.append(f"the approval label {approving[0]} is deprecated and goes in the next release: it cannot "
                            f"work on a push. Record the ruling in {ACCEPTED_FILE} instead")
        for row in findings:
            if row["severity"] == FAIL and row["rule"] not in NEVER_APPROVABLE:
                row["severity"] = WARN
                row["approved_by"] = approving[0]
    failed = [row for row in findings if row["severity"] == FAIL]
    return {
        "tool": "test_integrity", "schema_version": 1,
        "verdict": "FAIL" if failed else "PASS", "exit_code": EXIT_FAIL if failed else EXIT_PASS,
        "repo": str(repo), "base": {"ref": base_ref, "commit": base_commit},
        "compared_with": {"commit": against, "how": "merge base" if use_merge_base else "base itself"},
        "head": {"ref": head_ref or "working tree", "commit": head_commit},
        "test_files_changed": touched_tests, "counts": counts, "tests_before": totals["before"],
        "tests_after": totals["after"], "findings": findings, "not_analysed": not_analysed,
        "labels": labels, "approved_by": approving, "config": config_source or "defaults",
        "rules": config["rules"], "acceptances_added": added, "deprecations": deprecations,
        "known_failures_added": known_failures_added(before, after), "config_broken": config_broken,
        "config_changed": config_changed,
    }


def pre_push(repo: Path, stdin_text: str, fallback_base: str | None, labels: list[str] | None,
             config_path: str | None) -> dict[str, Any]:
    """One report per pushed ref, combined. git's pre-push stdin: local ref, local sha, remote ref, remote sha."""
    reports: list[dict[str, Any]] = []
    skipped: list[str] = []
    for line in stdin_text.splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        local_ref, local_sha, remote_ref, remote_sha = parts
        if ZERO_SHA.match(local_sha):
            skipped.append(f"{remote_ref}: deleted on the remote, nothing to check")
            continue
        if ZERO_SHA.match(remote_sha):
            if not fallback_base:
                raise CheckError(f"{local_ref} is a new branch on the remote, so --base must name what to compare "
                                 "it with (for example origin/main)")
            base = fallback_base
        else:
            base = remote_sha
        report = check(repo, base, local_sha, labels=labels, config_path=config_path)
        report["pushed_ref"] = local_ref
        reports.append(report)
    failed = any(r["verdict"] == "FAIL" for r in reports)
    return {"tool": "test_integrity", "schema_version": 1, "mode": "pre-push",
            "verdict": "FAIL" if failed else "PASS", "exit_code": EXIT_FAIL if failed else EXIT_PASS,
            "reports": reports, "skipped": skipped}


def human(report: dict[str, Any]) -> str:
    if report.get("mode") == "pre-push":
        parts = [human(r) for r in report["reports"]] + report["skipped"]
        return "\n\n".join(parts + [f"test integrity (pre-push): {report['verdict']}"])
    lines = [f"test integrity: {report['verdict']}  head {report['head']['ref']} against "
             f"{report['compared_with']['how']} {report['compared_with']['commit'][:12]} of {report['base']['ref']}"]
    for row in report["findings"]:
        where = f"{row['path']}:{row['line']}" if row.get("line") else row["path"]
        approved = f" (approved by label {row['approved_by']})" if row.get("approved_by") else ""
        if row.get("accepted_reason"):
            approved += f" (accepted: {row['accepted_reason']})"
        lines.append(f"  {row['severity'].upper()} {row['rule']}: {where}: {row['message']}{approved}")
    if report["config_changed"]:
        lines.append(f"  CONFIG CHANGED: this change edits {CONFIG_FILE.as_posix()}. It is judged by the config at the "
                     "compared commit; the edit takes effect after it merges")
    if report["config_broken"]:
        lines.append(f"  CONFIG UNREADABLE at the compared commit, so the defaults apply: {report['config_broken']}")
    for entry in report["acceptances_added"]:
        lines.append(f"  ACCEPTED BY THIS CHANGE {entry['rule']}: {entry['path']}: {entry['reason']} "
                     f"({entry['by']}, {entry['date']})")
    for line in report["known_failures_added"]:
        lines.append(f"  KNOWN FAILURE LISTED BY THIS CHANGE: {line}")
    for line in report["deprecations"]:
        lines.append(f"  DEPRECATED: {line}")
    lines.append(f"  test files changed: {len(report['test_files_changed'])}; tests found before "
                 f"{report['tests_before']}, after {report['tests_after']}")
    if report["not_analysed"]:
        lines.append(f"  file rules only (language not analysed): {', '.join(report['not_analysed'])}")
    if not report["findings"]:
        lines.append("  no finding")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fail when a change weakens the tests (see the module docstring).")
    parser.add_argument("--base", help="the ref to compare with, for example origin/main")
    parser.add_argument("--repo", default=".", help="the repository (default: the current folder)")
    head = parser.add_mutually_exclusive_group()
    head.add_argument("--head", default="HEAD", help="the ref to check (default HEAD)")
    head.add_argument("--working-tree", action="store_true", help="check the working tree, untracked files included")
    parser.add_argument("--no-merge-base", action="store_true", help="compare with --base itself, not the merge base")
    parser.add_argument("--labels", action="append", default=[],
                        help="deprecated, kept for one release: labels on the change, comma separated, repeatable "
                             "(an approval label lets a real test fix through); use an accepted finding")
    parser.add_argument("--config", help="config file (default <repo>/.agentic/test-integrity.json when present)")
    parser.add_argument("--pre-push", action="store_true", help="read git's pre-push lines from stdin")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    labels = [part for value in args.labels for part in value.split(",")]
    try:
        if args.pre_push:
            report = pre_push(Path(args.repo), sys.stdin.read(), args.base, labels, args.config)
        else:
            if not args.base:
                raise CheckError("--base is required (the ref to compare with, for example origin/main)")
            report = check(Path(args.repo), args.base, None if args.working_tree else args.head,
                           use_merge_base=not args.no_merge_base, labels=labels, config_path=args.config)
    except CheckError as error:
        if args.json:
            print(json.dumps({"tool": "test_integrity", "verdict": "ERROR", "exit_code": EXIT_ERROR,
                              "error": str(error)}, indent=2))
        else:
            print(f"test integrity: could not check: {error}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(report, indent=2) if args.json else human(report))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
