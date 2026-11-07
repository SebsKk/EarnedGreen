#!/usr/bin/env python3
"""Red on base: run the new and changed test files against the base commit and report which pass there.

    python -B awbp/red_on_base.py --base <ref> [--repo <path>] [--head <ref> | --working-tree]
                                  [--no-merge-base] [--require-red] [--labels bug,...] [--title "<PR title>"]
                                  [--commits] [--fail-on-green] [--timeout 60] [--max-files 10] [--json]
                                  [--project-dir <folder>]

A test written to prove a change must fail on the code before the change. A proof test that is
green on the base proves nothing about the change. This command checks that outside an awbp
task, from a hook or from CI:

  1. it takes the test files the head adds or modifies against the merge base of --base and the
     head (--no-merge-base: against --base itself);
  2. it checks out the base commit into a temporary folder through a private index file (the
     repository's index, worktree list and refs are never touched, so a crash leaves nothing in
     .git), and copies the head's version of every changed test file and test support file into it;
  3. it runs each test file there, one at a time, with the pre-submit gate's own per file command
     and outcome rules (imported from awbp/pre_submit_gate.py: _test_command and _old_code_outcome,
     with check_admission.classify_failure), and reports each as
        red on old code     fails by assertion, or only because a name the change adds is missing
        green on old code   passes on the base, so it proves nothing about the change
        could not run       a syntax error, a missing package, no test in the file, a timeout or no
                            known runner; never counted as red
  4. the runner comes from <head>/.agentic/project.json when awbp init wrote one, else from
     project_detect.detect on the head. That answer describes the whole repository, so each file's
     own language has the last word: a Python test file runs under pytest or unittest whatever the
     repository's runner is (pre_submit_gate._test_command), and a JavaScript or TypeScript test
     file, when package.json's test script runs jest, vitest or mocha, runs through
     `npx --no-install <runner>`.
  5. --project-dir <folder> (a monorepo's backend): a test file inside that folder takes its runner
     from the folder (its .agentic/project.json, else project_detect.detect on it) and runs from the
     folder with its path relative to it, as the project's own tests run; a test file outside it
     runs as above, from the root.

Bug fix mode. The change counts as a bug fix when --require-red is passed, when one of --labels is
a bug label (bug, bugfix, fix, regression, defect), when --title starts like a fix ("fix:",
"fix(scope):", "bugfix", "hotfix", "Fix ..."), or, with --commits, when a commit subject between the
compared commit and the head does. A bug fix must carry at least one test file that is red on the
base; otherwise the verdict is FAIL, unless a file could not run: that file might have been the red
one, so nothing was proved either way and the verdict is NOT CHECKED. Without bug fix mode a green
file is a warning (a refactor or a characterisation test is meant to pass on both), unless
--fail-on-green makes it a failure.

Exit codes:
    0  PASS: the rule for this mode holds (warnings may be present)
    1  FAIL: a bug fix with no test red on the base, a bug fix with no new or changed test file,
       or a green file under --fail-on-green
    2  could not check: not a git repository, an unknown ref, or usage; CI and hooks must treat 2
       as a failure
    3  NOT CHECKED: the change has test files to run, but none of them could run on the base copy
       (a missing fixture, a missing package, a timeout), so nothing was proved either way (F-142);
       also a bug fix with no red file where at least one file could not run. Never PASS, and never
       the author's failure, since a file that could not run counts neither as red nor as green.
       eg-required shows it as NOT CHECKED, a warning.

This command RUNS the repository's tests (repository code) on a copy of the base commit. Untracked
.env style files are copied into that copy for the run and removed after it; node_modules is
linked into it only for the npx runners and unlinked before the folder is removed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import check_admission  # noqa: E402
import harness_checks  # noqa: E402
import pre_submit_gate  # noqa: E402  (the gate's new-tests-red pieces, reused, never copied)
import project_detect  # noqa: E402
import test_integrity  # noqa: E402  (hardened git, change listing)
from test_integrity import CheckError, EXIT_ERROR, EXIT_FAIL, EXIT_PASS  # noqa: E402

EXIT_NOT_CHECKED = 3

RED, GREEN, NOT_RUN = pre_submit_gate.RED, pre_submit_gate.GREEN, pre_submit_gate.NOT_RUN
NO_TEST_WHY = pre_submit_gate.NO_TEST_WHY
DEFAULT_TIMEOUT = pre_submit_gate.NEW_TEST_TIMEOUT
DEFAULT_MAX_FILES = pre_submit_gate.NEW_TEST_MAX_FILES
BUG_LABELS = {"bug", "bugfix", "bug-fix", "fix", "regression", "defect", "type: bug", "kind/bug"}
FIX_TITLE = re.compile(r"^\s*(?:\[?(?:fix|bugfix|bug|hotfix)\]?(?:\([^)]*\))?!?\s*[:\]-]|fix(?:es|ed)?\s)", re.I)
NPX_RUNNERS = (("vitest", ["vitest", "run"]), ("jest", ["jest"]), ("mocha", ["mocha"]))


def checkout(repo: Path, commit: str, scratch: Path, name: str) -> Path:
    """The tree of `commit` written to scratch/name through a private index file."""
    dest = scratch / name
    dest.mkdir(parents=True)
    env = {"GIT_INDEX_FILE": str(scratch / f"{name}.index")}
    for args in (("read-tree", commit), ("checkout-index", "-a", "-f", f"--prefix={dest.as_posix()}/")):
        done = test_integrity.git(repo, *args, env=env)
        if done.returncode != 0:
            raise CheckError(f"could not check out {commit[:12]}: {(done.stderr or '').strip()[:300]}")
    return dest


def link_node_modules(source: Path, target: Path) -> Path | None:
    """Link source/node_modules into target (symlink, else a Windows junction). The link or None."""
    real, link = source / "node_modules", target / "node_modules"
    if not real.is_dir() or link.exists():
        return None
    try:
        os.symlink(real, link, target_is_directory=True)
        return link
    except OSError:
        pass
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], capture_output=True, text=True)
        if done.returncode == 0:
            return link
    return None


def unlink_node_modules(link: Path | None) -> None:
    """Remove the link itself, never what it points at. Runs before the scratch folder is removed, so
    the cleanup never depends on how a given Python's rmtree treats a symlink or a junction."""
    if link is None:
        return
    try:
        if link.is_symlink():
            link.unlink()
        else:
            os.rmdir(link)              # a junction: rmdir removes the link, not the target
    except OSError:
        pass


def project_for(head_dir: Path) -> dict[str, Any]:
    recorded = head_dir / ".agentic" / "project.json"
    if recorded.is_file():
        try:
            value = json.loads(recorded.read_text(encoding="utf-8-sig"))
            if isinstance(value, dict):
                return value
        except (OSError, ValueError):
            pass
    return project_detect.detect(head_dir)


def npx_command(project: dict[str, Any], head_dir: Path, rel: str) -> list[str] | None:
    """`npx --no-install <runner> <file>` when package.json's test script runs jest, vitest or mocha."""
    if Path(rel).suffix.lower() not in test_integrity.JS_SUFFIXES:
        return None
    script = project_detect._npm_test_script(head_dir) or ""
    for word, runner in NPX_RUNNERS:
        if re.search(rf"\b{word}\b", script):
            npx = shutil.which("npx") or "npx"
            return [npx, "--no-install", *runner, rel]
    return None


def bug_fix_reason(require_red: bool, labels: list[str], title: str | None, subjects: list[str]) -> str | None:
    if require_red:
        return "--require-red was passed"
    hit = sorted({label for label in labels if label.strip().lower() in BUG_LABELS})
    if hit:
        return f"the change carries the bug label {hit[0]!r}"
    if title and FIX_TITLE.search(title):
        return f"the title {title.strip()[:80]!r} names a fix"
    for subject in subjects:
        if FIX_TITLE.search(subject):
            return f"the commit {subject.strip()[:80]!r} names a fix"
    return None


def project_dir_of(value: str | None) -> str:
    """--project-dir as a relative folder with forward slashes, "" for the root. Raises CheckError when it is not a
    plain relative folder."""
    text = (value or "").replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    text = text.strip("/") if text not in ("", ".") else ""
    if text and (re.match(r"^[A-Za-z]:", text) or any(part in ("", ".", "..") for part in text.split("/"))):
        raise CheckError(f"--project-dir must be a relative folder inside the repository, not {value!r}")
    return text


def run(repo: Path, base_ref: str, head_ref: str | None = "HEAD", *, use_merge_base: bool = True,
        require_red: bool = False, labels: list[str] | None = None, title: str | None = None,
        from_commits: bool = False, fail_on_green: bool = False, timeout: int = DEFAULT_TIMEOUT,
        max_files: int = DEFAULT_MAX_FILES, project_dir: str | None = None) -> dict[str, Any]:
    """The full report. head_ref None means the working tree. Raises CheckError (exit 2)."""
    project_dir = project_dir_of(project_dir)
    repo = test_integrity.repo_root(repo)
    base_commit = test_integrity.commit_of(repo, base_ref)
    head_commit = test_integrity.commit_of(repo, head_ref) if head_ref else None
    tip = head_commit or test_integrity.commit_of(repo, "HEAD")
    against = test_integrity.merge_base(repo, base_commit, tip) if use_merge_base else base_commit
    subjects = (test_integrity.git_out(repo, "log", "--format=%s", f"{against}..{tip}").splitlines()
                if from_commits else [])
    labels = [label.strip() for label in (labels or []) if label.strip()]
    bug_fix = bug_fix_reason(require_red, labels, title, subjects)
    changes = test_integrity.changed_entries(repo, against, head_commit)
    present = [c.new for c in changes if c.new is not None]
    report: dict[str, Any] = {
        "tool": "red_on_base", "schema_version": 1, "repo": str(repo),
        "base": {"ref": base_ref, "commit": base_commit},
        "compared_with": {"commit": against, "how": "merge base" if use_merge_base else "base itself"},
        "head": {"ref": head_ref or "working tree", "commit": head_commit},
        "bug_fix": {"required": bug_fix is not None, "why": bug_fix}, "fail_on_green": fail_on_green,
        "timeout_seconds": timeout, "cap": max_files, "tests": [], "over_cap": [], "findings": [],
        "project_dir": project_dir or ".",
        "reused_from": "pre_submit_gate._test_command, pre_submit_gate._old_code_outcome, "
                       "check_admission.classify_failure",
    }
    with tempfile.TemporaryDirectory(prefix="awbp-red-on-base-", ignore_cleanup_errors=True) as scratch_root:
        scratch = Path(scratch_root)
        head_dir = repo if head_commit is None else checkout(repo, head_commit, scratch, "head")
        if project_dir and not (head_dir / project_dir).is_dir():
            raise CheckError(f"--project-dir {project_dir} is not a folder in the head")
        folders = harness_checks.detected_test_dirs(head_dir)
        if project_dir:
            folders += [f"{project_dir}/{d}" for d in harness_checks.detected_test_dirs(head_dir / project_dir)]
        material = [rel for rel in present if harness_checks.is_test_path(rel, folders) and (head_dir / rel).is_file()]
        runnable = [rel for rel in material if harness_checks.TEST_FILE.match(rel.rsplit("/", 1)[-1])]
        product = [rel for rel in present if rel not in material]
        report["test_material"] = material
        if runnable:
            base_dir = checkout(repo, against, scratch, "base")
            report["tests"], report["over_cap"] = _run_files(head_dir, base_dir, material, runnable, product,
                                                             timeout, max_files, project_dir)
    return _verdict(report)


def _where(rel: str, project_dir: str, head_dir: Path, base_dir: Path, product: list[str]
           ) -> tuple[str, Path, Path, list[str]]:
    """(the path as the runner sees it, head folder, base folder, product paths as the runner sees them): inside
    --project-dir everything is relative to that folder, elsewhere to the repository root."""
    prefix = f"{project_dir}/" if project_dir else ""
    if prefix and rel.startswith(prefix):
        local = [p[len(prefix):] for p in product if p.startswith(prefix)]
        return rel[len(prefix):], head_dir / project_dir, base_dir / project_dir, local
    return rel, head_dir, base_dir, product


def _run_files(head_dir: Path, base_dir: Path, material: list[str], runnable: list[str], product: list[str],
               timeout: int, max_files: int, project_dir: str = "") -> tuple[list[dict[str, Any]], list[str]]:
    for rel in material:
        target = base_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(head_dir / rel, target)
    projects: dict[str, dict[str, Any]] = {}
    placed = harness_checks.place_secrets(head_dir, base_dir)
    links: dict[str, Path | None] = {}
    rows: list[dict[str, Any]] = []
    try:
        for full in runnable[:max_files]:
            rel, head_here, base_here, product_here = _where(full, project_dir, head_dir, base_dir, product)
            key = str(head_here)
            if key not in projects:
                projects[key] = project_for(head_here)
            project = projects[key]
            text = (head_here / rel).read_text(encoding="utf-8-sig", errors="replace")
            if rel.endswith(".py"):
                try:
                    compile(text, rel, "exec")
                except SyntaxError as error:
                    rows.append({"path": full, "outcome": NOT_RUN,
                                 "why": f"the test file itself does not parse (SyntaxError, line {error.lineno})"})
                    continue
            command = npx_command(project, head_here, rel)
            if command is not None and key not in links:
                links[key] = link_node_modules(head_here, base_here)
            if command is None:
                try:
                    command = pre_submit_gate._test_command(project_detect, project, rel, head_here)
                except project_detect.UnrunnableCheck as error:
                    rows.append({"path": full, "outcome": NOT_RUN, "why": str(error)})
                    continue
            code, stdout, stderr = harness_checks.run(command, base_here, timeout=timeout)
            outcome, why = pre_submit_gate._old_code_outcome(rel, stdout + "\n" + stderr, code, head_here, base_here,
                                                             product_here, check_admission.classify_failure)
            row = {"path": full, "outcome": outcome, "why": why,
                   "command": [str(part) for part in command] if isinstance(command, list) else str(command)}
            if head_here != head_dir:
                row["cwd"] = project_dir
            rows.append(row)
    finally:
        for link in links.values():
            unlink_node_modules(link)
        harness_checks.remove_placed(placed)
    return rows, runnable[max_files:]


def _verdict(report: dict[str, Any]) -> dict[str, Any]:
    rows = report["tests"]
    findings = report["findings"]
    green = [row for row in rows if row["outcome"] == GREEN]
    red = [row for row in rows if row["outcome"] == RED]
    for row in green:
        findings.append({"rule": "green-on-base", "severity": "fail" if report["fail_on_green"] else "warn",
                         "path": row["path"], "message": "passes on the base commit, so it proves nothing about "
                                                         "the change"})
    for row in rows:
        if row["outcome"] == NOT_RUN:
            findings.append({"rule": "could-not-run", "severity": "warn", "path": row["path"],
                             "message": f"not run on the base, never counted as red: {row['why']}"})
    if report["over_cap"]:
        findings.append({"rule": "over-cap", "severity": "warn", "path": ", ".join(report["over_cap"]),
                         "message": f"only the first {report['cap']} test files ran (--max-files)"})
    # A file the runner ran and found empty is not a test that might be the red one: a placeholder cannot leave the
    # answer open. Only a file that may hold a test and could not start does that.
    could_not_run = [row for row in rows if row["outcome"] == NOT_RUN and row.get("why") != NO_TEST_WHY]
    if report["bug_fix"]["required"] and not red and not could_not_run:
        if not rows:
            message = ("a bug fix must carry a test that fails on the base, and the change adds or modifies no "
                       "test file")
        else:
            message = (f"a bug fix must carry a test that fails on the base by assertion; none of the "
                       f"{len(rows)} test file(s) run does ({len(green)} green, {len(rows) - len(green)} could not "
                       "run)")
        findings.append({"rule": "no-test-red-on-base", "severity": "fail", "path": "", "message": message})
    if not rows and not report["bug_fix"]["required"]:
        report["note"] = "the change adds or modifies no runnable test file, so nothing ran"
    failed = any(row["severity"] == "fail" for row in findings)
    # F-142: test files to run and not one of them ran on the base (all could not run) proves nothing either way,
    # so the verdict is NOT CHECKED, never PASS. A FAIL above still wins. A bug fix needs a red file, so there any file
    # that could not run leaves the answer open: it may be the red one, and that is not the author's failure.
    not_checked = not failed and bool(rows) and not red and (not green or (
        report["bug_fix"]["required"] and bool(could_not_run)))
    if not_checked and report["bug_fix"]["required"]:
        report["note"] = (f"a bug fix needs a test that fails on the base; {len(could_not_run)} of the {len(rows)} test "
                          "file(s) could not run there, so the change is NOT CHECKED: fix what stops them")
    elif not_checked:
        report["note"] = (f"none of the {len(rows)} test file(s) could run on the base copy, so the change is NOT "
                          "CHECKED: fix what stops them there (for example a fixture or a package the base lacks)")
    report["verdict"] = "FAIL" if failed else ("NOT CHECKED" if not_checked else "PASS")
    report["exit_code"] = EXIT_FAIL if failed else (EXIT_NOT_CHECKED if not_checked else EXIT_PASS)
    report["counts"] = {"red": len(red), "green": len(green), "could_not_run": len(rows) - len(red) - len(green)}
    return report


def human(report: dict[str, Any]) -> str:
    lines = [f"red on base: {report['verdict']}  head {report['head']['ref']} against "
             f"{report['compared_with']['how']} {report['compared_with']['commit'][:12]} of {report['base']['ref']}"]
    if report["bug_fix"]["required"]:
        lines.append(f"  bug fix: {report['bug_fix']['why']}, so at least one test must fail on the base")
    for row in report["tests"]:
        lines.append(f"  {row['outcome']}: {row['path']}: {row['why']}")
    for row in report["findings"]:
        where = f"{row['path']}: " if row["path"] else ""
        lines.append(f"  {row['severity'].upper()} {row['rule']}: {where}{row['message']}")
    if report.get("note"):
        lines.append(f"  {report['note']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run new and changed tests on the base commit (see the docstring).")
    parser.add_argument("--base", required=True, help="the ref to compare with, for example origin/main")
    parser.add_argument("--repo", default=".", help="the repository (default: the current folder)")
    head = parser.add_mutually_exclusive_group()
    head.add_argument("--head", default="HEAD", help="the ref whose tests run (default HEAD)")
    head.add_argument("--working-tree", action="store_true", help="take the tests from the working tree")
    parser.add_argument("--no-merge-base", action="store_true", help="compare with --base itself, not the merge base")
    parser.add_argument("--require-red", action="store_true", help="the change is a bug fix: one test must be red")
    parser.add_argument("--labels", action="append", default=[], help="labels on the change, comma separated")
    parser.add_argument("--title", help="the pull request title; a fix title turns on bug fix mode")
    parser.add_argument("--commits", action="store_true", help="a fix commit subject turns on bug fix mode")
    parser.add_argument("--fail-on-green", action="store_true", help="a test green on the base fails the run")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="seconds per test file")
    parser.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES, help="test files run at most")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--project-dir", default=None,
                        help="the folder holding the project (a monorepo's backend); its test files run from there")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    labels = [part for value in args.labels for part in value.split(",")]
    try:
        if args.timeout < 1 or args.max_files < 1:
            raise CheckError("--timeout and --max-files must be at least 1")
        report = run(Path(args.repo), args.base, None if args.working_tree else args.head,
                     use_merge_base=not args.no_merge_base, require_red=args.require_red, labels=labels,
                     title=args.title, from_commits=args.commits, fail_on_green=args.fail_on_green,
                     timeout=args.timeout, max_files=args.max_files, project_dir=args.project_dir)
    except CheckError as error:
        if args.json:
            print(json.dumps({"tool": "red_on_base", "verdict": "ERROR", "exit_code": EXIT_ERROR,
                              "error": str(error)}, indent=2))
        else:
            print(f"red on base: could not check: {error}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(report, indent=2) if args.json else human(report))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
