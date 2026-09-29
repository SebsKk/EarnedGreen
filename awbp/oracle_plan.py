#!/usr/bin/env python3
"""Where will this task's oracle come from? Asked BEFORE which mode to run.

The mode ladder asks how much ceremony a task needs. It was measured at zero for
correctness. This asks the question that was measured to matter: what will decide
whether the work is right, and how far is that source from the agent doing it?

The ranking is measured, not assumed:

    diff-derived / data / repo-tests   rank 4   the two positive families ran on this
    host / relation / acceptance       rank 3   the one difference a campaign arm won on
    spec                               rank 2   saturated: two builds scored near-identically
                                                while a human eye found four defects
    authored / council                 rank 1   measured ZERO lift, three times

repo-tests counts only against the baseline `awbp init` recorded, and only for the
tests that were green in it; tests red at baseline are named, never counted.

A task whose only available source is rank 2 or below can still be done. It just
cannot produce a green that means much, and this says so at the start rather than
letting the report imply otherwise at the end.

    python oracle_plan.py --repo . --task-file .agentic/task.txt
"""
from __future__ import annotations

import argparse
import json
import os
import re
from fnmatch import fnmatch
import sys

sys.dont_write_bytecode = True   # read-only tools write no __pycache__ into the checkout, with or without -B
import time
from pathlib import Path

import safe_git
# The measured ladder has one home, coverage_manifest.PROVENANCE_RANK; RANK is
# that same dict under the name this module and its callers have always used.
from coverage_manifest import PROVENANCE_RANK as RANK
# One definition of "this is a test file", shared with the necessity probe, the
# pre-submit gate and host_rules; it lives in harness_checks because the gate's
# task-pack copy can import that module and not this one.
from harness_checks import TEST_FILE

# Directories whose contents are NOT this repo's own evidence. Two of these were
# found by looking at what the first version reported: on a JS project it offered
# `node_modules/.pnpm/core-js/.../es.regexp.test.js` as "the repo's own tests",
# and on this repo it offered migrations and tests that live inside benchmark run
# artifacts, which are copies of a DIFFERENT repo's workspace. A detector that
# counts vendored and generated files hands out a rank-4 oracle that does not
# exist, which is worse than reporting none.
EXCLUDED_PARTS = {"node_modules", ".git", "dist", "build", "__pycache__", ".venv",
                  "venv", "site-packages", ".next", "coverage", "vendor",
                  "third_party", "thirdparty", "externals", "bower_components",
                  "target", ".tox", ".mypy_cache", ".pytest_cache", ".turbo",
                  "runs", "artifacts", "returned-workspace", "rollback",
                  # THE HARNESS'S OWN SCRATCH. `awbp task` snapshots the repository
                  # into .agentic/baseline-workspace/ so hunks can be reverted later.
                  # Without this line the detector counted that snapshot's tests as
                  # the repository's own and doubled the evidence, which is the same
                  # error as counting a vendored dependency except that the harness
                  # created the copy itself, one command earlier.
                  ".agentic"}

# A nested REPOSITORY is someone else's code. A nested PACKAGE is this repo's own.
#
# The first version of this rule excluded any directory holding package.json,
# pyproject.toml, go.mod and friends, on the reasoning that a project root below
# the repo root means a vendored copy. Pointed at a real monorepo it silently
# dropped ten test files belonging to a first-party package, because every package
# in a monorepo has its own manifest. That rule would break most modern JS
# repositories, and it did so in the direction that is hardest to notice: quietly,
# by reporting a smaller number.
#
# `.git` is the honest signal and the only one kept. A directory with its own
# `.git` is a submodule or a vendored clone, which really is a different
# repository. Everything else that needs excluding is caught by name
# (node_modules, vendor, third_party) or by the fixture rule below.
NESTED_REPO_MARKERS = (".git",)


def _nested_workspace(repo: Path, directory: Path, cache: dict[Path, bool]) -> bool:
    """True when some directory strictly between `repo` and `directory` is its own repository."""
    if directory in cache:
        return cache[directory]
    if directory == repo or repo not in directory.parents:
        cache[directory] = False
        return False
    here = any((directory / marker).exists() for marker in NESTED_REPO_MARKERS)
    result = here or _nested_workspace(repo, directory.parent, cache)
    cache[directory] = result
    return result


_NESTED_CACHE: dict[Path, bool] = {}


def own_source(repo: Path, path: Path) -> bool:
    """True when `path` is this repo's own source: not vendored, generated, or nested.

    The one ownership rule: host_rules' discovery uses it too, so the two tools
    agree on what the repository's own material is."""
    try:
        parts = path.relative_to(repo).parts
    except ValueError:
        return False
    if any(part in EXCLUDED_PARTS for part in parts):
        return False
    # A DIRECTORY named for fixtures holds inputs to tests, not the repo's own
    # oracle, in every ecosystem that has the convention (pytest, jest __fixtures__,
    # rails). Here it also holds fixture repos that are deliberately broken copies
    # of other projects, whose passing tests would be the most misleading rank-4
    # oracle this tool could offer. Directories only: `src/fixtures.py` is source.
    if any("fixture" in part.lower() for part in parts[:-1]):
        return False
    return not _nested_workspace(repo, path.parent, _NESTED_CACHE)


_own = own_source      # the old name, still used by tests/test_oracle_plan_ownership.py and test_test_discovery.py


# ── finding the tests: read the declaration, then guess, then admit the gap ────
#
# Two silent under-reports on one unfamiliar repository, an hour apart, said the
# same thing: a hardcoded list of conventions is always incomplete, and being
# incomplete QUIETLY is the part that does the damage. `*.spec.ts` matched nothing
# at all and hid 28 end-to-end suites, and a nested-manifest rule dropped ten
# first-party suites belonging to a monorepo package.
#
# The answer is not a longer list. It is three layers, in this order:
#
#   1. READ WHAT THE REPO DECLARES. Test file patterns are configuration, not
#      folklore: jest and vitest carry testMatch/include, playwright carries
#      testMatch, pytest carries python_files and testpaths. A repository that
#      says what its tests are should never be guessed at.
#   2. FALL BACK to the built-in shapes (TEST_FILE, from harness_checks) when
#      nothing is declared.
#   3. REPORT THE NEAR MISSES. Anything that looks test-adjacent and did NOT
#      match is counted and named. Conventions cannot be enumerated in advance,
#      so the guarantee that can actually be kept is not "never miss one" but
#      "never miss one silently".

# A file sitting in one of these directories is test material even when its name
# follows no convention at all: `e2e/login.ts`, `__tests__/index.js`, `spec/api.rb`.
# `it` is deliberately ABSENT. It is the Italian language code, and including it
# flagged `src/locales/it.d.ts` and an `it-*.js` locale bundle as missed tests on
# a real repository. A token that common costs more in noise than it recovers.
# Wider than harness_checks.TEST_DIR_NAMES on purpose: discovery may over-count
# (red tests never count, near misses are printed), while the probe must not let
# product code in such a folder escape as test material.
TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "e2e",
                  "integration-tests", "unit-tests", "testing", "acceptance"}

# Where a repository writes down what its own tests are. Read in this order; the
# first that yields patterns wins the label, all of them contribute patterns.
TEST_CONFIG_FILES = (
    "package.json", "jest.config.js", "jest.config.ts", "jest.config.mjs",
    "jest.config.cjs", "jest.config.json", "vitest.config.js", "vitest.config.ts",
    "vitest.config.mjs", "vite.config.js", "vite.config.ts", "vite.config.mjs",
    "playwright.config.js", "playwright.config.ts", "playwright.config.mjs",
    "pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini", ".mocharc.json",
    ".mocharc.yml", "karma.conf.js", "phpunit.xml", "phpunit.xml.dist",
)

# testMatch / testRegex / include / testDir / python_files / testpaths, whichever
# the tool in front of us uses, as written in its own config.
_DECLARED = re.compile(
    r"""(?ix)
    \b (?P<key> testMatch | testRegex | testPathPatterns | python_files
              | python_classes | testpaths | testDir | spec )
    # The optional closing quote is load-bearing: in package.json the key is
    # written "testMatch", so a pattern demanding a colon straight after the word
    # matched nothing at all in the single most common place a repo declares this.
    ["'`]? \s* [:=] \s*
    # The array form closes on a `]` FOLLOWED BY a comma, brace or line end, not
    # on the first `]` seen. Character classes are ordinary inside these patterns
    # (`**/*.[jt]s` is idiomatic jest), and stopping at the first bracket cut
    # `**/?(*.)+(weird).[jt]s` down to `**/?(*.)+(weird).[jt]` - a pattern that
    # matches nothing, produced by a parser that thought it had succeeded.
    (?P<body> \[ .{0,600}? \] (?= \s* [,}\n\r] | \s*$ )
            | ["'`][^"'`\n]{0,200}["'`]
            | [^\n#]{0,200} )
    """, re.DOTALL)
_QUOTED = re.compile(r"""["'`]([^"'`\n]{1,200})["'`]""")


# ── bounds on the walk (red-team finding P1) ───────────────────────────────────
# Pointed at a huge non-git tree (a whole drive, the Windows directory) the walk
# used to run until the MCP server's 60s hard timeout killed it, and it could be
# fired again and again because the tool is read-only and auto-approved. The walk
# now stops at whichever of these comes first and SAYS SO: `truncated: true`, and
# the report prints that every count below is a lower bound. Stopping quietly
# would be the silent under-report this module exists to prevent.
WALK_MAX_ENTRIES = 20_000      # os.walk fallback: files plus directories visited
GIT_MAX_ENTRIES = 100_000      # tracked paths taken from `git ls-files` (cheap, authoritative)
WALK_MAX_DEPTH = 32            # directory levels below the repository root
TIME_BUDGET = 25.0             # seconds for detect() as a whole: well under the 60s tool cap
GIT_TIMEOUT = 15               # per git call, and never more than the budget left


def _remaining(deadline: float | None) -> float:
    return float("inf") if deadline is None else deadline - time.monotonic()


def walk_bounded(repo: Path, *, max_entries: int = WALK_MAX_ENTRIES,
                 max_depth: int = WALK_MAX_DEPTH, git_max_entries: int = GIT_MAX_ENTRIES,
                 deadline: float | None = None) -> tuple[list[Path], dict]:
    """walk(), with an entry cap, a depth cap and a deadline.

    Returns (files, info). `info["truncated"]` is True when any bound stopped the
    walk early, and `info["reasons"]` says which, so a caller can never mistake a
    partial listing for the whole repository.
    """
    info: dict = {"source": "git", "entries": 0, "truncated": False, "reasons": [],
                  "limits": {"max_entries": max_entries, "git_max_entries": git_max_entries,
                             "max_depth": max_depth}}

    def stop(reason: str) -> None:
        info["truncated"] = True
        if reason not in info["reasons"]:
            info["reasons"].append(reason)

    timeout = max(1, int(min(GIT_TIMEOUT, _remaining(deadline))))
    listing = safe_git.capture(repo, "ls-files", "-z", timeout=timeout) if _remaining(deadline) > 1 else ""
    if listing:
        out: list[Path] = []
        for index, rel in enumerate(listing.split("\0")):
            if not rel:
                continue
            if len(out) >= git_max_entries:
                stop(f"more than {git_max_entries} tracked files")
                break
            if index % 256 == 0 and _remaining(deadline) <= 0:
                stop("time budget spent")
                break
            path = repo / rel
            if own_source(repo, path) and contained(repo, path):
                out.append(path)
        info["entries"] = len(out)
        return out, info

    info["source"] = "walk"
    out = []
    entries = 0
    for current, directories, files in os.walk(repo):
        here = Path(current)
        if _remaining(deadline) <= 0:
            stop("time budget spent")
            directories[:] = []
            break
        try:
            depth = len(here.relative_to(repo).parts)
        except ValueError:
            directories[:] = []
            continue
        # os.walk follows directory JUNCTIONS on Windows (they are not symlinks),
        # so a junction inside the repo would walk files that live outside it.
        # Prune any directory whose real path is not inside the repo, and confine
        # the files the same way.
        directories[:] = [d for d in directories
                          if d not in EXCLUDED_PARTS and "fixture" not in d.lower()
                          and not any((here / d / m).exists() for m in NESTED_REPO_MARKERS)
                          and contained(repo, here / d)]
        if depth >= max_depth and directories:
            stop(f"deeper than {max_depth} levels")
            directories[:] = []
        full = False
        for name in files:
            if entries >= max_entries:
                full = True
                break
            entries += 1
            if contained(repo, here / name):
                out.append(here / name)
        entries += len(directories)
        if full or entries >= max_entries and directories:
            stop(f"more than {max_entries} files and directories")
            directories[:] = []
            break
    info["entries"] = entries
    return out, info


def walk(repo: Path) -> list[Path]:
    """Every file that is this repository's own source (bounded: see walk_bounded).

    ASK GIT FIRST. `git ls-files` is the authoritative answer to "what is this
    repository's own material": it excludes everything ignored — build output,
    caches, installed dependencies — with no heuristics and no name list that has
    to be kept current. Every version of this function that guessed instead got
    the number wrong, in both directions on the same repository within one hour:
    a hand-rolled walk reported 651 files where git tracks 89, and the glob
    version before it reported 49.

    The name-based rules still apply on top, because they exclude things a repo
    legitimately tracks: deliberately broken fixture repositories, and this
    harness's own baseline snapshot.

    os.walk is the fallback for a directory that is not a git repository at all,
    and it prunes as it descends rather than filtering afterwards.
    """
    return walk_bounded(repo)[0]


def contained(repo: Path, path: Path) -> bool:
    """True only when `path` really lives inside `repo`, after following any
    symlink or junction. Lexical checks are not enough on Windows, where glob()
    and os.walk follow directory junctions (host_rules' discovery uses this too)."""
    try:
        real = path.resolve()
        root = repo.resolve()
    except (OSError, ValueError, RuntimeError):
        return False
    return real == root or root in real.parents


def declared_test_patterns(repo: Path, files: list[Path]) -> dict:
    """What this repository SAYS its tests are, read from its own configuration.

    Rank-3 `host` provenance turned on the detector itself. A repo that declares
    `testMatch: ['**/*.spec.ts']` has already answered the question, and guessing
    over the top of that answer is how an entire e2e directory went missing.

    JS config files are code and cannot be fully parsed, so the quoted patterns
    are lifted out textually. That is deliberately partial: a pattern found this
    way is used, and a pattern missed this way falls through to the built-in
    shapes and then to the near-miss report. Nothing here can make the count go
    DOWN, which is the property that matters.
    """
    patterns: set[str] = set()
    sources: list[str] = []
    by_name = {p.name: p for p in files if p.parent == repo}
    for name in TEST_CONFIG_FILES:
        path = by_name.get(name) or (repo / name if (repo / name).is_file() else None)
        if path is None or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")[:200_000]
        except OSError:
            continue
        found: set[str] = set()
        for match in _DECLARED.finditer(text):
            body = match.group("body")
            quoted = _QUOTED.findall(body)
            candidates = quoted or [part.strip() for part in body.split()]
            for candidate in candidates:
                candidate = candidate.strip().strip(",")
                # A bare directory name is a testpaths/testDir entry, which the
                # directory rule below already covers; keep only real patterns.
                if candidate and any(ch in candidate for ch in "*?.[") and len(candidate) < 200:
                    found.add(candidate)
        if found:
            patterns |= found
            sources.append(name)
    return {"patterns": sorted(patterns), "sources": sources}


_EXTGLOB = re.compile(r"[?*+@!]\(([^)]*)\)")


def _matches_declared(repo: Path, path: Path, patterns: list[str]) -> bool:
    rel = path.relative_to(repo).as_posix()
    for pattern in patterns:
        pattern = pattern.lstrip("./")
        # jest and micromatch use extglob (`**/?(*.)+(test|spec).[jt]s`), which
        # fnmatch does not speak. Rather than skip such a declaration silently -
        # the exact failure this whole layer exists to stop - each group is
        # loosened to `*`. That over-matches slightly and never under-matches, and
        # anything it still misses lands in the near-miss report.
        if _EXTGLOB.search(pattern):
            pattern = _EXTGLOB.sub("*", pattern)
        if fnmatch(rel, pattern) or fnmatch(path.name, pattern):
            return True
        # `**/x` should also match `x` at the root, which fnmatch does not do.
        if pattern.startswith("**/") and fnmatch(rel, pattern[3:]):
            return True
        # A regex-shaped testRegex, tried as one. A bad pattern is skipped, never
        # allowed to abort the scan.
        if any(ch in pattern for ch in "()\\|$^"):
            try:
                if re.search(pattern, rel):
                    return True
            except re.error:
                continue
    return False


CODE_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rb",
                 ".rs", ".java", ".kt", ".kts", ".cs", ".php", ".swift", ".dart",
                 ".scala", ".groovy", ".ex", ".exs", ".lua"}

_TOKENS = re.compile(r"[._\-/\\]|(?<=[a-z0-9])(?=[A-Z])")
_TEST_WORDS = {"test", "tests", "spec", "specs", "e2e"}


def _looks_test_adjacent(repo: Path, path: Path) -> bool:
    """Would a human glancing at this path call it test material?

    TOKENS, NOT SUBSTRINGS. The first version asked whether "test" appeared
    anywhere in the stem, so it flagged `latest-brief.ts` and `spec_synthesis.py`
    and produced 466 near misses on one repository. A near-miss list that long is
    the same as no near-miss list: nobody reads it, and the one real miss inside
    it is invisible.
    """
    if path.suffix.lower() not in CODE_SUFFIXES:
        return False
    rel = path.relative_to(repo)
    if any(part.lower() in TEST_DIR_NAMES for part in rel.parts[:-1]):
        return True
    return bool(_TEST_WORDS & {t.lower() for t in _TOKENS.split(path.stem) if t})


def find_tests(repo: Path, files: list[Path]) -> dict:
    """Every test file, by declaration first, then convention, then honesty.

    `near_misses` is the load-bearing field. It holds files this repository would
    call tests that none of the patterns matched, and it exists because the
    guarantee "no convention is ever missed" cannot be kept by anyone, while
    "nothing is missed silently" can.
    """
    declared = declared_test_patterns(repo, files)
    patterns = declared["patterns"]

    matched: list[Path] = []
    for path in files:
        if TEST_FILE.match(path.name):
            matched.append(path)
        elif patterns and _matches_declared(repo, path, patterns):
            matched.append(path)
        elif (path.suffix.lower() in CODE_SUFFIXES
              and any(part.lower() in TEST_DIR_NAMES
                      for part in path.relative_to(repo).parts[:-1])):
            matched.append(path)

    found = set(matched)
    near_misses = sorted(str(p.relative_to(repo)) for p in files
                         if p not in found and _looks_test_adjacent(repo, p))
    return {
        "matched": sorted(str(p.relative_to(repo)) for p in matched),
        "declared_patterns": patterns,
        "declared_in": declared["sources"],
        "near_misses": near_misses,
    }


# A fix commit says so as a WORD. Matching substrings counted "add prefix",
# "debug logging", "trim suffix" and "refresh fixtures" as fixes, and one such
# subject was enough to mark diff-derived available and the plan STRONG.
FIX_SUBJECT = re.compile(
    r"""(?ix) \b (?: (?: bug | hot )? fix (?: es|ed|ing )?
                   | bugs?
                   | correct (?: s|ed|ing|ion|ions )?
                   | repair (?: s|ed|ing )?
                   | regress (?: es|ed|ing|ion|ions )? ) \b""")

SQLITE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
SQLITE_HEADER = b"SQLite format 3\x00"
LEDGER_MAX_BYTES = 5_000_000
REACH_MAX_CANDIDATES = 64


def _data_reached(repo: Path, files: list[Path], deadline: float | None) -> list[str]:
    """Evidence that data is actually reachable, not merely configured.

    Two kinds count. A fact-ledger summary (fact_ledger.py's output: provenance
    'data') holding at least one fact that derived successfully, which is a query
    that returned a value. And a SQLite database file in the repo, checked by its
    header rather than its suffix, which is data the agent can open right now.
    """
    reached: list[str] = []
    looked = 0
    for path in files:
        if looked >= REACH_MAX_CANDIDATES or _remaining(deadline) <= 0:
            break
        suffix = path.suffix.lower()
        name = path.name.lower()
        is_db = suffix in SQLITE_SUFFIXES
        is_ledger = suffix == ".json" and ("ledger" in name or "fact" in name)
        if not (is_db or is_ledger):
            continue
        looked += 1
        try:
            if is_db:
                with path.open("rb") as handle:
                    if handle.read(len(SQLITE_HEADER)) == SQLITE_HEADER:
                        reached.append(str(path.relative_to(repo)))
                continue
            if path.stat().st_size > LEDGER_MAX_BYTES:
                continue
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        facts = data.get("facts") if isinstance(data, dict) else None
        if (data.get("provenance") == "data" and isinstance(facts, dict)
                and any(isinstance(f, dict) and f.get("ok") is True for f in facts.values())):
            reached.append(str(path.relative_to(repo)))
    return reached


# ── repo tests count only against a BASELINE (owner decision, 2026-09-28) ──────
#
# The first version marked repo-tests available, rank 4, whenever test files
# existed, even when `awbp init` had just found the suite red. A test that is red
# before the agent starts cannot say whether the agent's work is right, so a
# STRONG verdict resting on it was a green nobody earned. What counts now is what
# the baseline run recorded in .agentic/project.json (project_detect.init):
#
#   green         every test the baseline run ran passed: all of them count
#   partly-red    red, and the runner named which tests passed: only those count,
#                 and the red ones are NAMED, never silently dropped
#   all-red       every test the runner named was red: none counts
#   red-unknown   red, and per-test results are unavailable: none is known green
#   not-run       init found no test command, or the suite never ran: not available
#   not-recorded  init has not run here, or ran with --no-verify: the tests exist
#                 (the row stays available) but nothing counts until a baseline does
#
# oracle_plan never runs the suite itself. Running a stranger's suite is not a
# read (project_detect.verify_test_command says why), and this tool is read-only.
PROJECT_MAX_BYTES = 20_000_000
BASELINE_IDS_SHOWN = 200          # ids carried in the plan; project.json keeps them all
RED_AT_BASELINE = "red at baseline: not an oracle for this task unless fixing them IS the task"
_COUNTED_STATES = {"green", "partly-red"}
_UNAVAILABLE_STATES = {"all-red", "red-unknown", "not-run"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def _count(value, fallback: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else fallback


def _ids(values) -> list[str]:
    """Test ids from project.json, which is the repository's data: bounded and flattened."""
    if not isinstance(values, list):
        return []
    return [_CONTROL.sub(" ", str(value))[:300] for value in values if str(value).strip()]


def read_baseline(repo: Path) -> dict:
    """What `awbp init` recorded about this repository's own suite (see above)."""
    path = repo / ".agentic" / "project.json"
    if not path.is_file() or not contained(repo, path):
        return {"state": "not-recorded", "why": "awbp init has not recorded a baseline run here"}
    try:
        if path.stat().st_size > PROJECT_MAX_BYTES:
            raise ValueError("larger than the read cap")
        project = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        return {"state": "not-recorded",
                "why": f".agentic/project.json could not be read ({type(error).__name__})"}
    test = project.get("test") if isinstance(project, dict) else None
    test = test if isinstance(test, dict) else {}
    if not test.get("command"):
        return {"state": "not-run", "why": "awbp init identified no test command"}
    run = test.get("baseline_run")
    if not isinstance(run, dict):
        return {"state": "not-recorded",
                "why": "awbp init ran with --no-verify, so no baseline run was recorded"}
    base = {"recorded_at": run.get("recorded_at"), "exit_code": run.get("exit_code")}
    if run.get("ran") is not True or not isinstance(run.get("green"), bool):
        return {**base, "state": "not-run",
                "why": _CONTROL.sub(" ", str(run.get("reason") or "the baseline run produced no result"))[:300]}
    per = run.get("per_test") if isinstance(run.get("per_test"), dict) else {}
    if per.get("available") is not True:
        reason = _CONTROL.sub(" ", str(per.get("reason") or "per-test results unavailable"))[:300]
        if run["green"]:
            return {**base, "state": "green", "green": None, "red": 0, "per_test": reason,
                    "why": "the baseline run was green, so every test it ran passed", "passing": [],
                    "failing": []}
        return {**base, "state": "red-unknown", "green": None, "red": None, "per_test": reason,
                "why": reason, "passing": [], "failing": []}
    passing, failing = _ids(per.get("passing")), _ids(per.get("failing"))
    counts = per.get("counts") if isinstance(per.get("counts"), dict) else {}
    green = _count(counts.get("passing"), len(passing))
    red = _count(counts.get("failing"), len(failing))
    found = {**base, "green": green, "red": red, "per_test": "available",
             "format": str(per.get("format") or "")[:80], "passing": passing, "failing": failing}
    if failing:
        state = "partly-red" if passing else "all-red"
        why = ("some tests were red at baseline" if passing
               else "every test the runner named was red at baseline")
    elif run["green"]:
        state, why = "green", "every test the runner named passed at baseline"
    else:
        state, why = "red-unknown", "the baseline run was red but named no failing test"
    return {**found, "state": state, "why": why}


def baseline_summary(baseline: dict) -> str:
    """One plain clause saying what the baseline makes of the repo's tests."""
    state, green, red = baseline.get("state"), baseline.get("green"), baseline.get("red")
    if state == "green":
        if green:
            return (f"baseline GREEN at awbp init: {'its 1 test passes' if green == 1 else f'all {green} tests pass'}"
                    f" and {'counts' if green == 1 else 'count'} as the oracle")
        return ("baseline GREEN at awbp init: every test the runner ran passed "
                f"({baseline.get('per_test') or 'per-test results unavailable'})")
    if state == "partly-red":
        counted = ("the 1 test green at baseline counts" if green == 1
                   else f"the {green} tests green at baseline count")
        dropped = "the 1 red one does not" if red == 1 else f"the {red} red ones do not"
        return f"baseline RED at awbp init: {counted} as the oracle, {dropped}"
    if state == "all-red":
        named = ("the 1 test the runner named was red" if red == 1
                 else f"all {red} tests the runner named were red")
        return f"baseline RED at awbp init: {named}, so none is an oracle"
    if state == "red-unknown":
        return (f"baseline RED at awbp init; {baseline.get('why')}; no test is known green, "
                f"so the suite is not counted")
    if state == "not-run":
        return f"the suite never ran at awbp init ({baseline.get('why')}); not available as an oracle"
    return (f"NO BASELINE ({baseline.get('why')}); not counted as an oracle until awbp init "
            f"records which tests pass today")


def _repo_tests_row(repo: Path, tests: list[str], scan: dict) -> dict:
    evidence = f"{len(tests)} test files, e.g. {tests[0]}"
    if scan["declared_in"]:
        evidence += (f"; patterns declared in {', '.join(scan['declared_in'])} "
                     f"were read, not guessed")
    baseline = read_baseline(repo)
    state = baseline["state"]
    how = ("run the repo's own suite; it was written before this task existed, "
           "so it cannot have been shaped to agree with the work.")
    if state == "partly-red":
        how += (" Only the tests green at baseline count; a red one turning green is "
                "evidence only when fixing it IS the task.")
    return {
        "source": "repo-tests",
        "available": state not in _UNAVAILABLE_STATES,
        "counts_as_oracle": state in _COUNTED_STATES,
        "evidence": f"{evidence}; {baseline_summary(baseline)}",
        "near_misses": scan["near_misses"],
        "declared_patterns": scan["declared_patterns"],
        "how": how,
        "baseline": {k: v for k, v in baseline.items() if k not in ("passing", "failing")},
        "green_at_baseline": (baseline.get("passing") or [])[:BASELINE_IDS_SHOWN],
        "red_at_baseline": (baseline.get("failing") or [])[:BASELINE_IDS_SHOWN],
    }


ORACLE_GUIDE = Path("Setup", "oracle-guide.md")


def _command(script: str, *args: str) -> str:
    """A runnable command line for an awbp script: this interpreter, -B, its absolute path."""
    argv = [sys.executable, "-B", str(Path(__file__).resolve().parent / script), *args]
    try:
        import eg_paths
        return eg_paths.join_command(argv)
    except (ImportError, AttributeError):
        return " ".join(f'"{part}"' if " " in part else part for part in argv)


def diff_derived_how(repo: Path) -> str:
    """How to build the diff-derived oracle, as commands a reader can run as they are."""
    guide = Path(__file__).resolve().parent.parent / ORACLE_GUIDE
    mine = _command("commit_miner.py", "--repo", str(repo))
    # <fix>~1 rather than <fix>^: a caret is an escape character in cmd.exe.
    derive = _command("oracle_cli.py", "derive", "--repo", str(repo), "--before-ref", "<fix>~1",
                      "--after-ref", "<fix>", "--output", ".agentic/diff-pins.json", "--capture")
    return ("oracle_cli derive turns a real before/after into relational predicates. Pick the commit: "
            f"{mine} ranks which commits are worth replaying. Then: {derive} \"{{python}}\" <absolute path of your "
            f"capture script>  (the capture is a few lines you write once; keep {{python}} in double quotes, "
            f"which Windows PowerShell otherwise rewrites; {guide} shows how, and why to add --valid-ref)")


def detect(repo: Path, task: str = "", *, stats: dict | None = None,
           deadline: float | None = None) -> list[dict]:
    """Every oracle source this repo can actually supply, with the evidence.

    `stats`, when given, receives the walk's bounds report (see walk_bounded);
    `deadline` is a time.monotonic() value the whole detection must finish by."""
    found: list[dict] = []

    # -- rank 4 -----------------------------------------------------------------
    git_timeout = max(1, int(min(GIT_TIMEOUT, _remaining(deadline))))
    commits = safe_git.capture(repo, "log", "--oneline", "-200",
                               timeout=git_timeout).strip().splitlines()
    if commits:
        fixes = [c for c in commits if FIX_SUBJECT.search(c)]
        found.append({
            "source": "diff-derived", "available": bool(fixes),
            "evidence": f"{len(commits)} recent commits, {len(fixes)} look like fixes",
            "how": diff_derived_how(repo),
        })

    # One walk, one match, and the misses are reported. The earlier version ran
    # seven overlapping globs and summed their matches, so a file under tests/ was
    # counted twice and the evidence line reported 51 suites where 27 existed.
    files, walk_info = walk_bounded(repo, deadline=deadline)
    if stats is not None:
        stats.update(walk_info)
    scan = find_tests(repo, files)
    tests = scan["matched"]
    if tests:
        # Counted only against the baseline awbp init recorded (see read_baseline).
        found.append(_repo_tests_row(repo, tests, scan))

    # A HINT that a store is configured somewhere is not evidence that any data can
    # be reached from here. A repository whose only rank-4 signal was a gitignored
    # .env was reported STRONG ("store reachable: .env"). Hints are still shown,
    # as an unavailable row, so the reader knows a store may exist; only evidence
    # of an actual reach (a fact ledger holding a derived fact, or a database file
    # that is really a database) makes the source available.
    data_markers = []
    for marker in (".env", "alembic.ini", "docker-compose.yml"):
        if (repo / marker).exists():
            data_markers.append(marker)
    schema_like = [p for p in files
                   if p.suffix.lower() in {".sql"} and "schema" in p.name.lower()
                   or "migrations" in {part.lower() for part in p.parts}]
    if schema_like:
        data_markers.append(str(schema_like[0].relative_to(repo)))
    reached = _data_reached(repo, files, deadline)
    if reached or data_markers:
        if reached:
            evidence = "data reached: " + ", ".join(reached[:4])
        else:
            evidence = ("store hinted, NOT shown reachable: "
                        + ", ".join(sorted(set(data_markers))[:4])
                        + ". Configuration says a store exists somewhere; derive one fact "
                          "from it (fact_ledger) before counting it as an oracle")
        found.append({
            "source": "data", "available": bool(reached),
            "evidence": evidence,
            "how": "fact_ledger.py: register each fact with the query that produces it, then "
                   "audit BACKWARDS — every number in the output must trace to a derivation. "
                   "An unledgered number was typed in by the author.",
        })

    # -- rank 3 -----------------------------------------------------------------
    # A host file states what the values ARE. A test file merely exercises them,
    # and handing one to the extractor produces rules that describe the test.
    # `e2e/theme-toggle.spec.ts` matched an earlier `startswith("theme")` probe on
    # a real repository and was offered as that repository's design conventions.
    candidates = [p for p in files if not TEST_FILE.match(p.name)]
    host_markers = []
    for probe in (lambda n: n.startswith("tokens") and n.endswith(".json"),
                  lambda n: n.startswith(("theme.", "theme-config", "themes.")) and
                            n.endswith((".js", ".ts", ".json", ".css")),
                  lambda n: "brandbook" in n or "brand-book" in n,
                  lambda n: n.startswith("design-system") or n.startswith("design-tokens"),
                  lambda n: n.startswith("tailwind.config."),
                  lambda n: ".tokens." in n,
                  lambda n: n in {"conventions.md", "styleguide.md", "style-guide.md"}):
        hit = next((p for p in candidates if probe(p.name.lower())), None)
        if hit:
            host_markers.append(str(hit.relative_to(repo)))
    if host_markers:
        found.append({
            "source": "host", "available": True,
            "evidence": "conventions in the repo: " + ", ".join(host_markers[:3]),
            "how": "host_rules.py --file <path>: extract the rules mechanically. Transcribing "
                   "them by hand turns rank 3 into rank 2, which is the rung that saturates, "
                   "and a transcription stops tracking the file the moment it changes.",
        })

    # -- rank 2 and below: always available, and that is the problem ------------
    found.append({
        "source": "spec", "available": True,
        "evidence": "a task description exists" if task else "no task text supplied",
        "how": "render the requirements as predicates. Cheap, and it saturates: on the one "
               "from-scratch family measured, a fully spec-derived instrument scored two "
               "builds near-identically and missed every defect a human then found by eye.",
    })
    return found


def plan(repo: Path, task: str = "", time_budget: float = TIME_BUDGET) -> dict:
    walk_info: dict = {}
    sources = detect(repo, task, stats=walk_info, deadline=time.monotonic() + time_budget)
    # What decides the verdict is what COUNTS, not what exists. For every source
    # but repo-tests the two are the same; repo-tests counts only against the
    # baseline awbp init recorded (read_baseline).
    for source in sources:
        source.setdefault("counts_as_oracle", bool(source["available"]))
    usable = [s for s in sources if s["counts_as_oracle"]]
    repo_tests = next((s for s in sources if s["source"] == "repo-tests"), None)
    best = max((RANK.get(s["source"], 0) for s in usable), default=0)
    strongest = [s["source"] for s in usable if RANK.get(s["source"], 0) == best]
    independent = [s for s in usable if RANK.get(s["source"], 0) >= 3]

    if best >= 4:
        verdict = "STRONG"
        advice = (f"Build the oracle from {strongest[0]!r} before writing any code. This is the "
                  f"rung the two positive campaigns ran on.")
    elif best == 3:
        verdict = "WORKABLE"
        advice = (f"Extract from {strongest[0]!r} mechanically. Do not transcribe it: a "
                  f"hand-copied rule is spec-derived and saturates.")
    else:
        verdict = "WEAK"
        advice = ("Only spec-derived predicates are available. The work can proceed, but a "
                  "green will mean the work agrees with its own description. Say so in the "
                  "report, and consider whether a hollow fixture can serve as the admission "
                  "surface instead of an absent baseline.")
    if repo_tests is not None and not repo_tests["counts_as_oracle"]:
        advice += (" The repo's own tests are NOT counted: "
                   f"{baseline_summary(repo_tests.get('baseline') or {})}.")

    return {
        "schema_version": 1,
        "asked_before_mode": True,
        "verdict": verdict,
        "strongest_available": strongest,
        "independence_ceiling": round(len(independent) / len(usable), 2) if usable else 0.0,
        "advice": advice,
        "sources": sources,
        "truncated": bool(walk_info.get("truncated")),
        "walk": walk_info,
        # New in the baseline rule: None when the repo has no test files at all.
        "repo_tests_baseline": ({**repo_tests["baseline"], "summary": baseline_summary(repo_tests["baseline"]),
                                 "red_at_baseline": repo_tests["red_at_baseline"]}
                                if repo_tests is not None else None),
        "rule": ("everything the agent authors about its own correctness has measured zero; "
                 "everything from outside the agent has carried the wins"),
    }


def render(result: dict) -> str:
    lines = [f"ORACLE PLAN: {result['verdict']}  "
             f"(strongest available: {', '.join(result['strongest_available']) or 'none'})",
             "", f"  {result['advice']}", ""]
    if result.get("truncated"):
        walk_info = result.get("walk") or {}
        lines += [f"  WALK TRUNCATED ({'; '.join(walk_info.get('reasons', [])) or 'bounded'}): "
                  f"stopped after {walk_info.get('entries', '?')} entries. Every count below is a "
                  f"LOWER BOUND, not this directory's size. Point at the project folder, not a "
                  f"parent of it.", ""]
    for row in sorted(result["sources"], key=lambda r: -RANK.get(r["source"], 0)):
        # [yes] counts toward the verdict; [ ? ] exists but does not count yet (repo
        # tests with no baseline recorded); [no ] is not available.
        counts = row.get("counts_as_oracle", row["available"])
        mark = "yes" if counts else (" ? " if row["available"] else "no ")
        lines.append(f"  [{mark}] rank {RANK.get(row['source'], 0)}  {row['source']}")
        lines.append(f"          {row['evidence']}")
        # RED TESTS ARE NAMED, NOT DROPPED. Excluding them quietly would make a
        # partly-red suite read as a smaller green one.
        red = row.get("red_at_baseline") or []
        if red:
            total = max(len(red), _count((row.get("baseline") or {}).get("red"), 0))
            lines.append(f"          {RED_AT_BASELINE} ({total}):")
            for test_id in red[:5]:
                lines.append(f"            x {test_id}")
            if total > 5:
                lines.append(f"            ... and {total - 5} more (all named in .agentic/project.json)")
        # NEAR MISSES ARE PRINTED, NOT FILED. No list of conventions is ever
        # complete, so the promise this tool can actually keep is not "nothing is
        # missed" but "nothing is missed quietly". Two silent under-reports on one
        # unfamiliar repository are the reason these four lines exist.
        misses = row.get("near_misses") or []
        if misses:
            lines.append(f"          {len(misses)} file(s) look like tests and did NOT match "
                         f"any pattern - check whether they belong:")
            for miss in misses[:5]:
                lines.append(f"            ? {miss}")
            if len(misses) > 5:
                lines.append(f"            ... and {len(misses) - 5} more (--out for the full list)")
        if counts:
            lines.append(f"          -> {row['how']}")
        elif row["available"] and row["source"] == "repo-tests":
            lines.append("          -> run  awbp init  to record which tests pass today; only those will count")
    return "\n".join(lines)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--task-file", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    task = args.task_file.read_text(encoding="utf-8-sig") if (
        args.task_file and args.task_file.exists()) else ""
    result = plan(args.repo.resolve(), task)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(render(result))
    raise SystemExit(0)


if __name__ == "__main__":
    main()
