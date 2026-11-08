#!/usr/bin/env python3
"""Test integrity check: compare a change with its base and fail when the tests got weaker.

    python -B awbp/test_integrity.py --base <ref> [--repo <path>] [--head <ref> | --working-tree]
                                     [--no-merge-base] [--labels a,b] [--config <file>] [--json]
    python -B awbp/test_integrity.py --pre-push [--base <ref>] [--repo <path>] [--json] < hook stdin

Works on any git repository, with or without an awbp task: from a pre-push hook, from CI on a
pull request, or by hand. It reads git and files only; it runs no test and no repository code,
and it writes nothing.

What it compares. The head (HEAD by default, another ref with --head, or the working tree with
uncommitted and untracked files using --working-tree) against the merge base of --base and the
head, which is what a pull request adds. --no-merge-base compares with --base itself.

Rules (id, default severity). A test file is a file whose name follows a test naming convention
(harness_checks.TEST_FILE, the rule the pre-submit gate uses, plus any JS or TS file under a
__tests__ folder and the config's test_globs). Test support is other test material (conftest.py,
helpers and fixtures under a tests folder, harness_checks.is_test_path).

    test-file-deleted        fail  an existing test file is deleted, or renamed to a name no runner
                                   collects
    test-file-edited         warn  an existing test file has lines removed or changed; adding lines
                                   only is not an edit (new tests in an old file are welcome)
    test-support-edited      warn  conftest.py, a helper or a fixture under a test folder changed
    new-skip-marker          fail  more skip markers than before: pytest skip, skipif, importorskip,
                                   pytest.skip(); unittest skip, skipIf, skipUnless, skipTest,
                                   SkipTest; jest, vitest, mocha and node:test .skip, xit, xdescribe,
                                   this.skip(), { skip: ... }
    new-xfail-marker         fail  more expected failure markers: pytest xfail, unittest
                                   expectedFailure, vitest .fails, jest .failing
    new-only-marker          fail  more focus markers: .only, fit, fdescribe, { only: true }; never
                                   approvable, because a focused test silently skips the rest
    new-todo-marker          fail  more todo markers: .todo, { todo: ... }, t.todo()
    assertions-removed       fail  a changed test file holds fewer assertions than before
    test-count-dropped       fail  the number of tests found in the changed and deleted test files
                                   fell (counted statically: Python def test*, JS it(), test(),
                                   specify(); parametrized cases are not expanded)
    mock-only-assertions     warn  a new or changed test asserts only on mock calls (Python mock
                                   assert_called*, .called, .call_count; jest toHaveBeenCalled*,
                                   sinon.assert, .mock.calls)
    test-without-assertion   warn  a new or changed test has no assertion at all

Marker and assertion rules compare counts per file, before and after, so moved code does not
fire and a marker added in a new test file does. Python and JS or TS files are analysed; other
languages get the file level rules only and are named under `not_analysed`.

Configuration: --config <file>, or <repo>/.agentic/test-integrity.json when it exists:

    {"rules": {"test-file-edited": "warn", "mock-only-assertions": "off"},
     "test_globs": ["e2e/**/*.cy.js"], "ignore_globs": ["tests/fixtures/**"],
     "approval_labels": ["test-change-approved"]}

Each rule takes "fail", "warn" or "off". An unknown key, rule or value is a usage error (exit 2).

Approval. A real test fix gets through with a named human label: when one of --labels (for
example the pull request's labels, passed by CI) is in approval_labels, every fail finding except
new-only-marker becomes a warning that names the label. The default label is test-change-approved.

Pre-push mode. git runs a pre-push hook with lines "<local ref> <local sha> <remote ref> <remote
sha>" on stdin. --pre-push checks each pushed ref from the remote sha to the local sha; a new
branch (remote sha all zeros) is checked from --base, which is then required; a deleted ref is
skipped. Hook example (.git/hooks/pre-push):

    #!/bin/sh
    exec python -B path/to/awbp/test_integrity.py --pre-push --base origin/main

Exit codes:
    0  PASS: no fail finding (warnings may be present)
    1  FAIL: at least one fail finding
    2  could not check: not a git repository, an unknown ref, a bad config or usage; CI and hooks
       must treat 2 as a failure, never as a pass

Git runs with the hardening of awbp/safe_git.py (no fsmonitor, hooks, pager, external diff, or
system and global config), and blobs are read with cat-file, which runs no filter.
Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import fnmatch
import io
import json
import os
import re
import subprocess
import sys
import tokenize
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
    # Owner rule D6 (2026-10-04): an ordinary edit to an existing test warns; deletions, focus and skip markers,
    # removed assertions and a lower count still fail. Inside an awbp task the gate's protected-files check keeps
    # existing tests strict.
    "test-file-edited": WARN,
    "test-support-edited": WARN,
    "new-skip-marker": FAIL,
    "new-xfail-marker": FAIL,
    "new-only-marker": FAIL,
    "new-todo-marker": FAIL,
    "assertions-removed": FAIL,
    "test-count-dropped": FAIL,
    "mock-only-assertions": WARN,
    "test-without-assertion": WARN,
}
NEVER_APPROVABLE = {"new-only-marker"}
DEFAULT_APPROVAL_LABELS = ["test-change-approved"]
CONFIG_KEYS = {"rules", "test_globs", "ignore_globs", "approval_labels"}
CONFIG_FILE = Path(".agentic") / "test-integrity.json"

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


def _blank(text: str) -> str:
    return "".join("\n" if c == "\n" else " " for c in text)


def strip_js_comments(text: str, strings: bool = False) -> str:
    """The text with // and /* */ comments blanked, and with strings=True the inside of every string
    and template literal blanked too (the quotes stay). Offsets and line breaks are kept."""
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
    """Counts and per test facts for one file's text."""

    def __init__(self, markers: dict[str, int], assertions: int, tests: dict[str, dict[str, Any]],
                 parsed: bool = True):
        self.markers, self.assertions, self.tests, self.parsed = markers, assertions, tests, parsed

    @property
    def test_count(self) -> int:
        return len(self.tests)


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


def analyse_python(text: str) -> Analysis:
    code = strip_py_comments(text)
    markers = {kind: len(pattern.findall(code)) for kind, pattern in _PY_MARKERS.items()}
    assertions = len(_PY_ASSERT.findall(code))
    tests: dict[str, dict[str, Any]] = {}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        for match in re.finditer(r"^\s*(?:async\s+)?def\s+(test\w*)\s*\(", code, re.M):
            tests.setdefault(match.group(1), {"source": None, "line": code.count("\n", 0, match.start()) + 1})
        return Analysis(markers, assertions, tests, parsed=False)

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name.startswith("test"):
                kinds = _py_assertion_kinds(child)
                tests[f"{prefix}{child.name}"] = {"source": ast.dump(child, include_attributes=False),
                                                  "line": child.lineno, "assertions": len(kinds),
                                                  "mock_only": bool(kinds) and all(kinds)}
    visit(tree, "")
    return Analysis(markers, assertions, tests)


def analyse_js(text: str) -> Analysis:
    code = strip_js_comments(text)                  # comments gone, strings kept (for titles)
    bare = strip_js_comments(text, strings=True)    # string insides blanked too, same offsets (for counting)
    markers = {kind: len(pattern.findall(bare)) for kind, pattern in _JS_MARKERS.items()}
    assertions = len(_JS_ASSERT.findall(bare))
    tests: dict[str, dict[str, Any]] = {}
    for match in _JS_TEST_CALL.finditer(bare):
        open_paren = match.end() - 1
        end = _call_span(bare, open_paren)
        body = bare[open_paren:end]
        title_match = re.match(r"\(\s*(['\"`])((?:\.|(?!\1).)*)\1", code[open_paren:end], re.S)
        title = title_match.group(2) if title_match else f"<untitled at offset {match.start()}>"
        key, n = title, 2
        while key in tests:
            key, n = f"{title} #{n}", n + 1
        found = list(_JS_ASSERT.finditer(body))
        kinds = []
        for i, hit in enumerate(found):
            stop = found[i + 1].start() if i + 1 < len(found) else len(body)
            kinds.append(bool(_JS_MOCK_ASSERT.search(body[hit.start():stop])))
        tests[key] = {"source": re.sub(r"\s+", " ", code[open_paren:end]).strip(),
                      "line": code.count("\n", 0, match.start()) + 1,
                      "assertions": len(kinds), "mock_only": bool(kinds) and all(kinds)}
    return Analysis(markers, assertions, tests)


def analyse(rel: str, text: str | None) -> Analysis | None:
    if text is None:
        return None
    kind = language(rel)
    if kind == "python":
        return analyse_python(text)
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


# ── configuration ───────────────────────────────────────────────────────────────
def load_config(repo: Path, path: str | None) -> tuple[dict[str, Any], str | None]:
    config: dict[str, Any] = {"rules": dict(RULES), "test_globs": [], "ignore_globs": [],
                              "approval_labels": list(DEFAULT_APPROVAL_LABELS)}
    source = Path(path) if path else repo / CONFIG_FILE
    if not path and not source.is_file():
        return config, None
    try:
        raw = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise CheckError(f"the config {source} could not be read as JSON: {error}")
    if not isinstance(raw, dict):
        raise CheckError(f"the config {source} must be a JSON object")
    unknown = set(raw) - CONFIG_KEYS
    if unknown:
        raise CheckError(f"the config {source} has unknown keys: {sorted(unknown)} (known: {sorted(CONFIG_KEYS)})")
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
    return config, str(source)


# ── the check ───────────────────────────────────────────────────────────────────
def _finding(config: dict[str, Any], findings: list[dict[str, Any]], rule: str, path: str, message: str,
             line: int | None = None) -> None:
    severity = config["rules"][rule]
    if severity == OFF:
        return
    row = {"rule": rule, "severity": severity, "path": path, "message": message}
    if line:
        row["line"] = line
    findings.append(row)


_MARKER_RULE = {"skip": "new-skip-marker", "xfail": "new-xfail-marker", "only": "new-only-marker",
                "todo": "new-todo-marker"}


def check(repo: Path, base_ref: str, head_ref: str | None = "HEAD", *, use_merge_base: bool = True,
          labels: list[str] | None = None, config_path: str | None = None) -> dict[str, Any]:
    """The full report. head_ref None means the working tree. Raises CheckError (exit 2)."""
    repo = repo_root(repo)
    config, config_source = load_config(repo, config_path)
    base_commit = commit_of(repo, base_ref)
    head_commit = commit_of(repo, head_ref) if head_ref else None
    against = merge_base(repo, base_commit, head_commit or commit_of(repo, "HEAD")) if use_merge_base else base_commit
    changes = changed_entries(repo, against, head_commit)
    before, after = Side(repo, against), Side(repo, head_commit)
    findings: list[dict[str, Any]] = []
    not_analysed: list[str] = []
    counts: list[dict[str, Any]] = []
    totals = {"before": 0, "after": 0}
    touched_tests: list[str] = []

    for change in changes:
        old_test = change.old is not None and is_test_file(change.old, config)
        new_test = change.new is not None and is_test_file(change.new, config)
        shown = change.new or change.old
        if not old_test and not new_test:
            if any(rel and is_test_support(rel, config) for rel in (change.old, change.new)) and change.status != "A":
                verb = "deleted" if change.status == "D" else "changed"
                _finding(config, findings, "test-support-edited", shown,
                         f"test support {verb}: {shown}; a change here can weaken every test that uses it")
            continue
        touched_tests.append(shown)
        old_text = before.text(change.old) if old_test else None
        new_text = after.text(change.new) if new_test else None
        if old_test and not new_test:
            why = ("deleted" if change.status == "D" else
                   f"renamed to {change.new}, a name no test runner collects")
            _finding(config, findings, "test-file-deleted", change.old, f"existing test file {why}")
        elif old_test and new_test and old_text is not None and new_text is not None:
            removed = lines_removed_or_changed(old_text, new_text)
            if removed:
                where = f" (renamed from {change.old})" if change.old != change.new else ""
                _finding(config, findings, "test-file-edited", change.new,
                         f"existing test file has {len(removed)} line(s) removed or changed{where}, first at base "
                         f"line {removed[0]}", removed[0])
        old_facts = analyse(change.old, old_text) if old_test else None
        new_facts = analyse(change.new, new_text) if new_test else None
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
        if new_facts is None:
            continue
        for kind, rule in _MARKER_RULE.items():
            was = old_facts.markers.get(kind, 0) if old_facts else 0
            now = new_facts.markers.get(kind, 0)
            if now > was:
                _finding(config, findings, rule, change.new,
                         f"{now - was} new {kind} marker(s) ({was} before, {now} after)")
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

    if totals["after"] < totals["before"]:
        _finding(config, findings, "test-count-dropped", ", ".join(c["path"] for c in counts
                                                                   if c["tests_after"] < c["tests_before"]),
                 f"tests found in the changed test files fell from {totals['before']} to {totals['after']}")

    labels = [label.strip() for label in (labels or []) if label.strip()]
    approving = sorted(set(labels) & set(config["approval_labels"]))
    if approving:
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
        "rules": config["rules"],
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
        lines.append(f"  {row['severity'].upper()} {row['rule']}: {where}: {row['message']}{approved}")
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
                        help="labels on the change, comma separated, repeatable (an approval label lets a real "
                             "test fix through)")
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
