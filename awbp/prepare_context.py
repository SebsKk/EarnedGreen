#!/usr/bin/env python3
"""Compile the smallest mode-specific agent context and executable completion gate.

Schema 4: artifacts are CAPABILITY-driven, not rank-driven. The router decides
the mode (lite / standard / critical) and the conditional capabilities; this
module materializes exactly the artifacts those capabilities need:

  objective-ledger / compact-requirement-ledger   the requirement ledger
  pre-submit-gate                                 gate script + enforcement.json
  verification-loop                               baseline snapshot + frozen
                                                  check suite + loop tooling
  spec-synthesis                                  spec scaffold + freeze tooling
  durable-checkpoints / session-handoff-state     checkpoint + handoff artifacts
  independent-verifier / human-approval-boundaries  critical-mode evidence slots
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import sys
sys.dont_write_bytecode = True   # entry points write no __pycache__ into the checkout, with or without -B
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import adaptive_router
from adaptive_router import MODE_RANK, route
from eg_paths import cli_command, find_root, join_command
from harness_checks import (anchor_display, anchor_path, capture_command_files, error_text, harness_freeze_sha256,
                            pins_dropped, previous_pin_changes, protected_rows, protected_test_selection,
                            snapshot_baseline, start_anchor)
from objective_compiler import compact_ledger, compile_ledger
from resolve_capability_profile import UNMEASURED_SWITCHING
from spec_synthesis import compile_spec, render_spec_md

HERE = Path(__file__).resolve().parent
# The modes, in rank order, from the router that defines them.
FORCEABLE_MODES = sorted(MODE_RANK, key=MODE_RANK.get)
REPO = find_root(HERE)

def _imported(node: ast.AST) -> set[str]:
    """Top-level module names imported anywhere under `node`: lazy imports inside
    functions and guarded ones inside try/except included."""
    names: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Import):
            names.update(alias.name.split(".")[0] for alias in sub.names)
        elif isinstance(sub, ast.ImportFrom) and sub.level == 0 and sub.module:
            names.add(sub.module.split(".")[0])
    return names


def _local_calls(node: ast.AST, functions: dict) -> set[str]:
    return {sub.func.id for sub in ast.walk(node)
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in functions}


def derived_check_modules(harness: Path | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(the awbp module files a derived check needs, the names it imports that awbp does not ship).

    COMPUTED FROM THE CODE, never listed by hand: the branch of harness_checks.run_suite
    that runs kind "derived", every harness_checks function it reaches, every import in
    them (lazy and guarded ones included), then each awbp module's own imports, all the
    way down. A name that is neither the standard library nor a module beside
    harness_checks is returned second: no pack can carry it, so a derived check that
    reaches it fails closed in every pack. That is how a derived check of layer relation
    failed with "No module named 'relation_oracle'" (issue-awbp-derived-check-fails-in-pack);
    tests/test_org_pack_derived.py keeps the second tuple empty."""
    harness = Path(harness or HERE / "harness_checks.py")
    tree = ast.parse(harness.read_text(encoding="utf-8-sig"))
    functions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    todo: list[str] = []
    for node in ast.walk(functions.get("run_suite") or ast.Module(body=[], type_ignores=[])):
        if (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and any(isinstance(side, ast.Constant) and side.value == "derived" for side in node.test.comparators)):
            todo += sorted(set().union(*(_local_calls(stmt, functions) for stmt in node.body)))
    seen: set[str] = set()
    imported: set[str] = set()
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            imported |= _imported(functions[name])
            todo += sorted(_local_calls(functions[name], functions) - seen)
    shipped: set[str] = set()
    unshipped: set[str] = set()
    queue = sorted(imported)
    while queue:
        name = queue.pop()
        source = harness.parent / f"{name}.py"
        if source.name in shipped or name in unshipped:
            continue
        if source.is_file():
            shipped.add(source.name)
            queue += sorted(_imported(ast.parse(source.read_text(encoding="utf-8-sig"))))
        elif name not in sys.stdlib_module_names:
            unshipped.add(name)
    return tuple(sorted(shipped)), tuple(sorted(unshipped))


# EVERY awbp module a task pack carries. ONE list: prepare() copies all of it into
# every pack, awbp.py reads it (what a legacy pack holds; whether the live awbp
# differs from the pack), and each copy's sha256 is stamped into enforcement.json.
# The copies import their lazy dependencies FROM THEIR OWN FOLDER, so the import
# closure of every module here, guarded imports included, must be here too
# (tests/test_org_cli_pack.py computes it). It used to be copied by capability, and
# a lite pack then lacked harness_checks, which the gate calls in every pack
# (portable_command, measure_change): recorded `python3 ...` evidence re-ran as
# written and failed with exit 9009 on Windows. Before that, without
# calibration_gate, instrument_hygiene, facts_store and diff_oracle each feature
# failed closed or went quietly "unavailable". A few unused files in a lite pack
# cost nothing; a missing one breaks the gate.
#
# What a derived check needs (diff_oracle today) is not in the hand list: it is
# derived_check_modules(), computed from the derived-check path's imports and added
# below, and it goes into EVERY pack, not only one whose frozen suite has a derived
# check: the modules are copied before the suite is compiled, and an agent may
# append a derived check to the suite after the freeze.
PACK_MODULES = (
    "pre_submit_gate.py",
    "coverage_manifest.py",      # the gate renders the coverage manifest (typed verdict)
    "calibration_gate.py",
    "instrument_hygiene.py",
    "facts_store.py",
    "harness_checks.py",
    "verification_loop.py",
    "spec_synthesis.py",
    "objective_compiler.py",
    "eg_paths.py",               # the runnable awbp command in the gate's messages
    "portable.py",               # a path in a gate message with no machine in it
    "check_admission.py",        # the gate's new-tests check classifies an old-code failure as admit does
    "project_detect.py",         # and finds the repository's test command the same way
    "secret_scan.py",            # the gate's secret and personal data scan, reading secret-patterns.json
    "review.py",                 # the gate's review record warning (G6, O5), with the two modules it imports:
    "test_integrity.py",         # hardened git, refs, merge base and the change listing
    "safe_git.py",               # git hardening flags and environment
    "client_identifiers.py",     # the gate's client identifier check (G3), reading the repository's registry
    "dependency_names.py",       # the gate's dependency name check (G11), reading popular-packages.json
)
PACK_MODULES += tuple(name for name in derived_check_modules()[0] if name not in PACK_MODULES)
# Data files a pack module reads from its own folder, copied with the modules (the stamp names modules only):
# secret_scan's one secret and personal data pattern list (synthesis item G1), and dependency_names' list of
# popular package names (G11).
PACK_DATA = ("secret-patterns.json", "popular-packages.json")
# Read from Core/, the promoted copy; awbp/modules/ held an unread duplicate.
RISK_DISCOVERY = Path("Core", "knowledge-modules", "risk-discovery.md")


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def source_path(relative: str) -> Path:
    return REPO / relative


def stable_release() -> str | None:
    """The promoted release (Runtime/stable/manifest.json `release`) that writes this pack."""
    try:
        return json.loads((REPO / "Runtime/stable/manifest.json").read_text(encoding="utf-8-sig")).get("release")
    except (OSError, ValueError, AttributeError):
        return None


def awbp_cli(workspace: Path, *args: str, raw: str = "") -> str:
    """The runnable awbp command for this workspace (never a bare `awbp`, which is not on PATH)."""
    line = cli_command("--workspace", str(workspace), *args)
    return f"{line} {raw}" if raw else line


def compile_check_suite(workspace: Path, spec_first: bool, include_symbol_sweep: bool = True,
                        harness_dir: Path | None = None, script_home: Path | None = None) -> dict:
    """Author the independent check suite the verification loop and gate run.

    Harness-authored entries are frozen (digest over checks + budgets). The
    symbol sweep is always present in the AGENT-side suite; the repository's
    own tests become an acceptance check only as `repo_tests_check` allows;
    workspace-declared checks (harness-checks.json at the workspace root,
    owner/fixture-authored) are imported verbatim so fixtures and real repos
    can add differential and property checks over their own data.

    include_symbol_sweep=False builds the arm-neutral BEHAVIORAL suite the
    campaign runner feeds back to loop arms: the sweep needs the scaffold's
    evidence ledger to record inspections, which a bare arm does not have, so
    it stays a gate control rather than loop feedback.
    """
    checks: list[dict] = []
    if include_symbol_sweep:
        checks.append({"id": "symbol-sweep", "kind": "symbol-sweep", "authored_by": "harness"})
    repo_tests = repo_tests_check(workspace)
    if repo_tests["command"]:
        checks.append({"id": "public-tests", "kind": "acceptance", "authored_by": "harness",
                       "command": list(repo_tests["command"])})
    # Two declaration sources: a real repo declares its own checks at the
    # workspace root; a benchmark fixture declares them OUTSIDE the public
    # workspace (harness_dir) so the unscaffolded control stays bare. Scripts
    # are materialized into script_home and pinned by sha256 so an agent
    # rewriting a check script fails closed at re-run time.
    declarations: list[tuple[Path, Path | None]] = []
    workspace_declared = workspace / "harness-checks.json"
    if workspace_declared.is_file():
        declarations.append((workspace_declared, workspace))
    if harness_dir is not None and (Path(harness_dir) / "harness-checks.json").is_file():
        declarations.append((Path(harness_dir) / "harness-checks.json", Path(harness_dir)))
    if script_home is None:
        script_home = workspace / ".agentic" / "harness-checks"
    script_home = Path(script_home)
    for declared, home in declarations:
        for row in json.loads(declared.read_text(encoding="utf-8-sig")).get("checks", []):
            row = dict(row)
            row["authored_by"] = "harness"
            script_name = row.pop("script", None)
            if script_name:
                source = (home / "checks" / script_name) if home is not None else None
                if source is None or not source.is_file():
                    raise RuntimeError(f"declared check script not found: {script_name}")
                script_home.mkdir(parents=True, exist_ok=True)
                target = script_home / script_name
                shutil.copyfile(source, target)
                try:
                    command_path = target.resolve().relative_to(workspace.resolve()).as_posix()
                except ValueError:
                    command_path = str(target.resolve())
                row["command"] = ["python3", command_path]
                row["files"] = [{"path": command_path, "sha256": digest(target)}]
            if row.get("kind") == "derived":
                _pin_derived_inputs(row, home if home is not None else workspace, workspace)
            checks.append(row)
    if spec_first:
        # Spec acceptance tests are agent-authored during spec synthesis and
        # re-executed by the gate's spec-first controls; the suite carries a
        # pointer check so the loop fails until the spec is validated+frozen.
        checks.append({
            "id": "spec-frozen",
            "kind": "acceptance",
            "authored_by": "harness",
            "command": ["python3", "-c",
                        "import pathlib,sys; sys.exit(0 if pathlib.Path('.agentic/spec-freeze.json').is_file() else 1)"],
        })
    suite = {"schema_version": 1, "config": {"max_iterations": 5, "no_progress_limit": 2}, "checks": checks}
    suite["harness_freeze_sha256"] = harness_freeze_sha256(suite)
    # Outside the freeze digest (which covers only checks and budgets): where the
    # public-tests check came from, or why there is none.
    suite["repo_tests"] = {"frozen": bool(repo_tests["command"]), "source": repo_tests["source"],
                           "notice": repo_tests["notice"]}
    return suite


def _pin_derived_inputs(row: dict, home: Path, workspace: Path) -> None:
    """Pin the files a frozen derived check reads, whatever its declaration names.

    A derived check's pins (and its corpus, when it names one) ARE the check: emptying
    the predicate list turns it into a check that always passes. They used to be
    sha-pinned only when the declaration's own `files` list named them, and a row that
    names no script got no `files` entry at all, so a pins file with its predicates
    emptied still PASSED while Setup/oracle-guide.md promised "sha-pinned,
    agent-tamper-proof". Now each is pinned here by path and sha256, so harness_checks
    fails the check as modified after freeze. A relative path is resolved against the
    folder of the declaration and written back absolute: the check then reads the file
    that was pinned from any current directory. A file that does not exist cannot be
    pinned, so the task refuses to freeze the check. A `files` entry the declaration
    already gives for the same file is kept (its sha256 filled in only when missing).

    The capture the pins run is pinned the same way: every existing workspace file the
    pins' capture_command names (harness_checks.capture_command_files: a script, a module
    run with -m, a file named inside an argument) gets an entry of role "capture". A
    capture kept in the working copy is agent-editable, and rewritten to print the frozen
    expectations it made a derived check PASS on broken code while its pins stayed
    intact. A capture outside the workspace, or one that names no file, adds nothing."""
    files = [dict(entry) for entry in row.get("files") or [] if isinstance(entry, dict)]

    def pin(target: Path, path: str, role: str | None = None) -> None:
        entry = next((item for item in files if _same_file(item.get("path"), target, workspace)), None)
        if entry is None:
            files.append({"path": path, "sha256": digest(target), **({"role": role} if role else {})})
        elif not str(entry.get("sha256") or "").strip():
            entry["sha256"] = digest(target)

    for field in ("pins", "corpus"):
        declared = row.get(field)
        if not declared:
            continue
        target = Path(str(declared))
        target = (target if target.is_absolute() else home / target).resolve()
        if not target.is_file():
            raise RuntimeError(f"declared derived check {row.get('id')!r}: its {field} file {declared} was not found "
                               f"({target}); nothing can be pinned, so it is not frozen. Write it first "
                               f"(oracle_cli derive or guards), then start the task again.")
        row[field] = str(target)
        try:
            path = target.relative_to(workspace.resolve()).as_posix()
        except ValueError:
            path = str(target)
        pin(target, path)
    try:
        pins = json.loads(Path(row["pins"]).read_text(encoding="utf-8-sig")) if row.get("pins") else {}
    except (OSError, ValueError):
        pins = {}   # not JSON: the check fails closed when it runs, and names no capture to pin
    command = pins.get("capture_command") if isinstance(pins, dict) else None
    for path in capture_command_files(command, workspace) if command else []:
        pin(Path(path) if Path(path).is_absolute() else workspace / path, path, "capture")
    row["files"] = files


def _same_file(declared: object, target: Path, workspace: Path) -> bool:
    """Does a `files` entry's path (relative ones to the workspace, as harness_checks
    reads them) name `target`?"""
    if not declared:
        return False
    path = Path(str(declared))
    path = path if path.is_absolute() else workspace / path
    try:
        return path.is_file() and os.path.samefile(path, target)
    except OSError:
        return False


# Said in the pack (check-suite.json `repo_tests`, the agent's prompt) and on
# stderr, which `awbp task` shows, whenever awbp init ran here and its test
# command cannot be frozen. {init}, {finish} and {task} are the runnable commands.
REPO_TESTS_NOTICE = (
    "NO REPO-TESTS CHECK: {why}, so the frozen check suite has no check that runs this "
    "repository's own tests, and no test command was guessed in its place. {fix} Then start "
    "the task again to freeze it: awbp task --finish ({finish}), then awbp task ({task}).")
UNITTEST_FALLBACK = ["python3", "-m", "unittest", "discover", "-s", "tests"]


def repo_tests_check(workspace: Path) -> dict:
    """Which command, if any, becomes the `public-tests` acceptance check, and why.

    The command comes from `awbp init`'s detection: that is what makes the loop
    work on a repository the harness has never seen. Hardcoding `unittest` here
    silently discovered ZERO tests on a pytest repo and produced an always-green
    acceptance check.

    The unittest layout of tests/ is assumed ONLY when detection has not run at
    all: no .agentic/project.json, or one with no (or an empty) `test` block;
    awbp init always writes that block, with `command` null when it found none.
    Once detection has run, only a command init saw GREEN on the pre-change code
    is frozen. A command that is missing, red, never ran (runner missing, no
    verdict) or was never run (--no-verify) freezes nothing, and a notice says
    why and what to do: a guessed command would be exactly the unverified oracle
    START-HERE tells an agent not to invent.

    Returns {"command": list or None, "source": str, "notice": str or None}.
    """
    project_path = workspace / ".agentic" / "project.json"
    test = None
    if project_path.is_file():
        test = json.loads(project_path.read_text(encoding="utf-8-sig")).get("test")
    if not isinstance(test, dict) or not test:
        if (workspace / "tests").is_dir():
            return {"command": list(UNITTEST_FALLBACK), "notice": None,
                    "source": "fallback: awbp init has not run here, so the unittest layout of tests/ is "
                              "assumed; nothing has run it against the pre-change code"}
        return {"command": None, "notice": None,
                "source": "none: awbp init has not run here and there is no tests/ folder"}
    run = test.get("baseline_run") or {}
    if test.get("command") and run.get("green") is True:
        return {"command": list(test["command"]), "notice": None,
                "source": "awbp init: the detected test command, green on the pre-change code"}
    init = f"awbp init ({awbp_cli(workspace, 'init')})"
    if not test.get("command"):
        why = "awbp init found no test command for this repository"
        fix = ("If it has tests, make them detectable (.agentic/project.json says what init "
               f"looked for) and re-run {init}.")
    elif "baseline_run" not in test:
        why = ("awbp init ran with --no-verify, so nothing has shown this repository's tests pass "
               "on the pre-change code")
        fix = f"Re-run {init} without --no-verify so it runs them once."
    elif run.get("runner_missing"):
        why = (f"the {test.get('runner') or 'test'} runner was not installed when awbp init ran, so "
               f"this repository's tests never ran")
        fix = (f"Install it ({test['fix']}) and re-run {init}." if test.get("fix")
               else f"Install it and re-run {init}.")
    elif run.get("green") is False:
        why = "this repository's own tests were RED when awbp init ran them on the pre-change code"
        fix = f"Fix the suite so it passes, then re-run {init}."
    else:
        why = (f"this repository's tests did not run to a verdict when awbp init ran them "
               f"({run.get('reason') or 'no result'})")
        fix = f"Make them run to a verdict, then re-run {init}."
    return {"command": None, "source": f"none: {why}",
            "notice": REPO_TESTS_NOTICE.format(why=why, fix=fix, finish=awbp_cli(workspace, "task", "--finish"),
                                               task=awbp_cli(workspace, "task", raw='"<text>"'))}


class PackShape(NamedTuple):
    """What the routed capabilities ask the pack to hold."""
    capabilities: frozenset
    loop: bool          # verification-loop: baseline snapshot, frozen check suite, loop tooling
    lean: bool          # harness-evidence: the gate generates the verification evidence itself
    spec_first: bool    # spec-synthesis: spec scaffold and freeze tooling
    continuity: bool    # durable-checkpoints or session-handoff-state

    @classmethod
    def of(cls, decision: dict) -> "PackShape":
        capabilities = frozenset(decision["capabilities"])
        return cls(capabilities, "verification-loop" in capabilities, "harness-evidence" in capabilities,
                   "spec-synthesis" in capabilities,
                   "durable-checkpoints" in capabilities or "session-handoff-state" in capabilities)


def prepare(task_path: Path, workspace: Path, output: Path, changed_paths: list[str], forced_mode: str | None = None,
            harness_dir: Path | None = None, max_baseline_bytes: int = 0) -> dict:
    """Route the task and write its Context Pack into `output`. Each step is its own
    function, in the order it runs; an advisory task stops after the routing."""
    from harness_checks import BASELINE_MAX_BYTES
    max_baseline_bytes = max_baseline_bytes or BASELINE_MAX_BYTES
    task = task_path.read_text(encoding="utf-8-sig")
    ledger = compile_ledger(task, str(task_path))
    decision = _route_within_scope(task, ledger, changed_paths, forced_mode)
    output.mkdir(parents=True, exist_ok=True)
    dump(output / "mode-decision.json", decision)
    findings_section = decision.get("relevant_findings") or {}
    if findings_section.get("findings"):
        dump(output / "relevant-findings.json", findings_section)
    if decision["analysis"].get("advisory") and not forced_mode:
        (output / "agent_prompt_appendix.txt").write_text(
            "Advisory read-only mode selected. Do not mutate files; answer with sources.\n", encoding="utf-8")
        return {"mode": decision["mode"], "advisory": True, "context_characters": 0, "requirements": 0, "modules": []}

    shape = PackShape.of(decision)
    agent_ledger = compact_ledger(ledger) if "compact-requirement-ledger" in shape.capabilities else ledger
    dump(output / "objective-ledger.json", agent_ledger)
    shutil.copyfile(REPO / "Core/runtime.md", output / "core.md")
    evidence = _evidence_record(decision, ledger, shape)
    if shape.continuity:
        _write_continuity(output, ledger)
    _write_protected_inputs(output, task_path, workspace)
    copied, context_characters = _copy_context_modules(output, decision)
    packed = _copy_pack_modules(output)
    suite = _freeze_check_suite(workspace, output, shape, harness_dir, max_baseline_bytes)
    # The freeze digest gets a second copy OUTSIDE the workspace: enforcement.json
    # and the suite's own re-freeze chain both live where the agent works, so on
    # their own an agent that deletes admitted checks together with that chain
    # lands back on the task-time digest and passes. A new task starts a fresh
    # record (the previous one is kept alongside); a task with no suite still
    # retires the previous record so it is never matched against this task.
    anchor_status = _start_anchor(workspace, suite, output / "baseline.json", evidence)
    repo_tests_notice = ((suite or {}).get("repo_tests") or {}).get("notice")
    if shape.loop:
        dump(output / "check-suite.json", suite)
    if shape.spec_first:
        _write_spec(output, task, task_path)
    # Both scripts first move to the folder above .agentic, so the gate runs the
    # same from any current directory (awbp prints them with an absolute path
    # when the workspace is not the current directory).
    (output / "run-pre-submit.ps1").write_text(RUN_PRE_SUBMIT_PS1, encoding="utf-8")
    (output / "run-pre-submit.sh").write_text(RUN_PRE_SUBMIT_SH, encoding="utf-8", newline="\n")
    enforcement = _enforcement_record(decision, shape, suite, packed)
    dump(output / "evidence.json", evidence)
    dump(output / "enforcement.json", enforcement)
    dump(output / "context-manifest.json", {"schema_version": 4, "mode": decision["mode"], "core": "core.md", "ledger_profile": agent_ledger.get("ledger_profile", "full"), "modules": copied, "context_characters": context_characters, "context_budget": decision["context_budget"], "requirement_count": len(ledger["requirements"]), "loop_enabled": shape.loop, "checkpoint_required": shape.continuity, "spec_first": shape.spec_first})
    (output / "agent_prompt_appendix.txt").write_text(
        _prompt_appendix(decision["mode"], shape, workspace, output, repo_tests_notice), encoding="utf-8")
    result = {"mode": decision["mode"], "context_characters": context_characters, "requirements": len(ledger["requirements"]), "modules": [row["id"] for row in copied],
              "check_suite": shape.loop}
    if anchor_status is not None:
        result["freeze_anchor"] = anchor_status
    if not shape.loop:
        result["no_check_suite"] = NO_SUITE_NOTICE.format(
            mode=decision["mode"], finish=awbp_cli(workspace, "task", "--finish"),
            task=awbp_cli(workspace, "task", raw='"<text>" --force-mode standard'))
    if repo_tests_notice:
        result["no_repo_tests"] = repo_tests_notice
    return result


def _route_within_scope(task: str, ledger: dict, changed_paths: list[str], forced_mode: str | None) -> dict:
    """The router's decision, after the one scope-based escalation left."""
    decision = route(task, changed_paths, forced_mode)
    if not forced_mode and decision["mode"] == "lite" and not decision["analysis"].get("advisory"):
        # Compiled scope beyond the trivial boundary escalates lite to standard
        # before any mutation. This is the only scope-based escalation left. The
        # policy file is the one the router just routed with (a file of the same
        # name under awbp/ used to override the promoted one here, silently).
        modes_path = adaptive_router.policy_path("modes.json", "Runtime/adaptive-modes.json")
        policy = json.loads(modes_path.read_text(encoding="utf-8-sig"))
        boundary = next(m for m in policy["modes"] if m["id"] == "lite").get("trivial_boundary", {})
        if (len(ledger["requirements"]) > boundary.get("max_requirements", 4)
                or len(changed_paths) > boundary.get("max_changed_files", 2)):
            decision = route(task, changed_paths, minimum_mode="standard")
    return decision


def _evidence_record(decision: dict, ledger: dict, shape: PackShape) -> dict:
    """The evidence.json the agent starts from, with the critical-mode slots pending."""
    if shape.lean:
        # LEAN evidence (4.1): verification evidence is generated by the gate
        # from its own suite re-run. The agent owns only what genuinely needs
        # judgment: ambiguity resolutions and consumer-inspection notes.
        evidence = {
            "schema_version": 4,
            "evidence_model": "harness-generated",
            "mode": decision["mode"],
            "capabilities": decision["capabilities"],
            "ambiguity_resolutions": [],
            "consumer_inspections": [],
            "scope_approval": {"status": "not-required", "approved_by": None, "scope": None},
            "independent_verification": {"status": "not-required", "verifier_profile": None, "evidence": []},
        }
    else:
        evidence = {
            "schema_version": 3,
            "mode": decision["mode"],
            "capabilities": decision["capabilities"],
            "requirements": [{"requirement_id": row["id"], "status": "pending", "reason": None, "evidence": []} for row in ledger["requirements"]],
            "ambiguity_resolutions": [],
            "verification_runs": [],
            "consumer_inspections": [],
            "scope_approval": {"status": "not-required", "approved_by": None, "scope": None},
            "independent_verification": {"status": "not-required", "verifier_profile": None, "evidence": []},
            "completion_claim": {"status": "in_progress", "summary": None}
        }
    if "human-approval-boundaries" in shape.capabilities:
        evidence["scope_approval"] = {"status": "pending", "approved_by": None, "scope": None}
    if "independent-verifier" in shape.capabilities:
        evidence["independent_verification"] = {
            "status": "pending",
            "verifier_profile": decision["model_routing"]["verifier_profile"],
            "evidence": []
        }
    return evidence


def _write_continuity(output: Path, ledger: dict) -> None:
    """The checkpoint and session-handoff slots a multi-session task keeps ready."""
    dump(output / "checkpoint.json", {
        "schema_version": 1, "required": True, "status": "pending",
        "objective_id": ledger["task_sha256"], "completed_requirements": [],
        "evidence_refs": [], "decisions": [], "blockers": [], "next_action": None,
    })
    dump(output / "session-handoff.json", {
        "schema_version": 1, "required": True, "status": "pending",
        "resume_from": None, "verified_state": [], "pending_requirements": [row["id"] for row in ledger["requirements"]],
        "next_action": None, "forbidden_assumptions": [],
    })


def _write_protected_inputs(output: Path, task_path: Path, workspace: Path) -> None:
    """baseline.json: the task file and the test files (protected_test_selection: those git
    tracks in the test folders, or the test material git does not ignore when it tracks none
    there or there is no git; tool state and files a test run writes never), which the gate
    requires unchanged. The files left out are recorded by reason (capped list and count) and
    said on stderr, one line per reason; that is never a failure."""
    protected = []
    # Tool state a test run rewrites (tests/__pycache__, tests/.pytest_cache, .hypothesis)
    # is not a protected input: protecting it failed the gate whenever a later run rewrote it.
    pinned, unprotected = protected_test_selection(workspace)
    test_files = [workspace / rel for rel in pinned]
    for line in unprotected_lines(unprotected):
        print(f"WARNING: {line}", file=sys.stderr, flush=True)
    for path in [task_path, *test_files]:
        if not path.is_file():
            continue
        try:
            relative = path.resolve().relative_to(workspace.resolve()).as_posix()
        except ValueError:
            # A task file outside the workspace cannot be protected by a workspace path;
            # `awbp task` copies such a file into .agentic/task.md before it gets here.
            continue
        protected.append({"path": relative, "sha256": digest(path)})
    baseline = {"schema_version": 1, "protected_files": protected,
                "unprotected": {kind: {"count": len(paths), "paths": paths[:NAMED_AT_MOST] if kind == "untracked" else []}
                                for kind, paths in unprotected.items() if paths}}
    dump(output / "baseline.json", baseline)


def _copy_context_modules(output: Path, decision: dict) -> tuple[list[dict], int]:
    """The routed knowledge modules under .agentic/modules, within the mode's character budget."""
    module_dir = output / "modules"
    module_dir.mkdir(exist_ok=True)
    copied = []
    context_characters = 0
    for module in decision["selected_modules"]:
        source = source_path(module["path"])
        target = module_dir / f"{module['id']}.md"
        shutil.copyfile(source, target)
        size = len(target.read_text(encoding="utf-8-sig"))
        context_characters += size
        copied.append({"id": module["id"], "path": target.relative_to(output).as_posix(), "characters": size, "reasons": module["reasons"], "outcome_markers": module["outcome_markers"]})
    if context_characters > decision["context_budget"]["max_characters"]:
        raise RuntimeError("Compiled context exceeds the selected mode budget")
    return copied, context_characters


def _copy_pack_modules(output: Path) -> dict[str, str]:
    """The awbp modules this pack carries, all of the one list (PACK_MODULES), each
    copy's sha256 recorded for enforcement.json's `pack` stamp; and the ledger schema."""
    packed: dict[str, str] = {}
    for module in (*PACK_MODULES, *PACK_DATA):
        shutil.copyfile(HERE / module, output / module)
        if module in PACK_MODULES:
            packed[module] = digest(output / module).lower()
    # The objective-ledger schema, beside the pack's gate: the gate validates the
    # ledger only against a schema shipped with it (pre_submit_gate.find_ledger_schema).
    ledger_schema = HERE / "schemas" / "objective-ledger.schema.json"
    if ledger_schema.is_file():
        (output / "schemas").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ledger_schema, output / "schemas" / ledger_schema.name)
    return packed


def _freeze_check_suite(workspace: Path, output: Path, shape: PackShape, harness_dir: Path | None,
                        max_baseline_bytes: int) -> dict | None:
    """The forcing functions, when the mode has a verification loop: snapshot the
    pre-change workspace and compile the independent check suite (None otherwise)."""
    if not shape.loop:
        return None
    record = snapshot_baseline(workspace, output / "baseline-workspace",
                               max_bytes=max_baseline_bytes)
    dump(output / "baseline-record.json", record)
    return compile_check_suite(workspace, shape.spec_first, harness_dir=harness_dir,
                               script_home=output / "harness-checks")


def _write_spec(output: Path, task: str, task_path: Path) -> None:
    """The spec scaffold a spec-first task fills before any mutation, and the risk-discovery module."""
    spec = compile_spec(task, str(task_path))
    dump(output / "spec.json", spec)
    (output / "spec.md").write_text(render_spec_md(spec), encoding="utf-8")
    shutil.copyfile(REPO / RISK_DISCOVERY, output / "risk-discovery.md")


def _completion_requires(shape: PackShape) -> list[str]:
    """What enforcement.json says completion requires, for this pack's capabilities."""
    if shape.lean:
        completion_requires = ["material ambiguities resolved", "protected inputs unchanged", "pre-submit-result verdict PASS",
                               "verification evidence is HARNESS-GENERATED from the gate's own suite re-run; do not transcribe its results",
                               "every ledger requirement has a proof: a check naming it (requirement_ref) or an evidence.json "
                               "requirements row (verified with a command the gate re-runs, or not_applicable with a reason)"]
    else:
        completion_requires = ["objective ledger fully evidenced", "material ambiguities resolved", "verification commands pass", "protected inputs unchanged", "pre-submit-result verdict PASS"]
    if shape.loop:
        completion_requires += [
            "verification loop green: the gate re-runs the frozen independent check suite itself",
            "check suite integrity intact: harness-authored checks and budgets unmodified",
        ]
    if shape.continuity:
        completion_requires += ["durable checkpoint ready", "session handoff ready"]
    if shape.spec_first:
        completion_requires += [
            "spec validated (spec_synthesis validate PASS) and freeze recorded in spec-freeze.json",
            "ledger freeze intact: no frozen requirement removed, rewritten or downgraded without an owner_scope_change entry",
            "every spec acceptance test re-executed by the gate and passing",
        ]
    return completion_requires


def _enforcement_record(decision: dict, shape: PackShape, suite: dict | None, packed: dict[str, str]) -> dict:
    """enforcement.json: the gate's commands and requirements, the freeze, and the model advice."""
    enforcement = {
        "schema_version": 3,
        "mode": decision["mode"],
        "hard_gate": True,
        "completion_commands": {"windows": "powershell -ExecutionPolicy Bypass -File .agentic/run-pre-submit.ps1", "posix": "bash .agentic/run-pre-submit.sh"},
        "completion_requires": _completion_requires(shape),
        "host_hidden_grader_is_not_agent_completion_evidence": True,
        "check_suite_freeze_sha256": suite["harness_freeze_sha256"] if suite else None,
        "check_suite_anchor": (suite or {}).get("anchor"),
        "independent_verifier_required": "independent-verifier" in shape.capabilities,
        "human_gate": decision["model_routing"]["human_gate"],
        # Which awbp wrote this pack: `awbp check` and `awbp probe` compare it with
        # the live awbp and with the copies, and say so when they differ.
        "pack": {"release": stable_release(), "modules": packed},
    }
    # The routed profiles become model RECOMMENDATIONS here, so the pack says
    # WHICH model to run this task with rather than only which class of model.
    # They are advice: automation_allowed stays False until switching is measured.
    enforcement["model_selection"] = resolve_models(
        decision["model_routing"], decision.get("risk", decision["model_routing"].get("risk", "medium")))
    return enforcement


def _prompt_appendix(mode: str, shape: PackShape, workspace: Path, output: Path, repo_tests_notice: str | None) -> str:
    """agent_prompt_appendix.txt: the rules this task runs under, with the same awbp
    commands `awbp task` lists, written out runnably. The appendix used to send the
    agent to `python .agentic/verification_loop.py step`, and never named the probe
    or --finish."""
    lean, spec_first, loop_enabled, continuity = shape.lean, shape.spec_first, shape.loop, shape.continuity
    record_inspected = awbp_cli(workspace, "evidence", "inspected", raw='<file> --note "<what you checked in it>"')
    record_verified = awbp_cli(workspace, "evidence", "requirement", raw='<id> --command "<command>"')
    record_not_applicable = awbp_cli(workspace, "evidence", "requirement", raw='<id> --not-applicable "<why>"')
    record_file = awbp_cli(workspace, "evidence", "requirement", raw='<id> --kind <kind> --path "<file>"')
    record_ambiguity = awbp_cli(workspace, "evidence", "ambiguity",
                                raw='<id> --resolution "<what was decided>" --authority "<who decided it>"')
    gate = (f"{join_command(['powershell', '-ExecutionPolicy', 'Bypass', '-File', str(output / 'run-pre-submit.ps1')])}"
            f" on Windows, {join_command(['bash', str(output / 'run-pre-submit.sh')])} elsewhere")
    return (
        f"Adaptive mode: {mode}. Read .agentic/core.md, then only the selected files under .agentic/modules. "
        + ("The requirement ledger (.agentic/objective-ledger.json) is CONTEXT: read it, resolve each material ambiguity "
           f"({record_ambiguity}), then do the work. Do NOT transcribe the suite's results: the "
           "harness generates that evidence from its own check re-runs. But the gate FAILS while any ledger requirement has "
           "no proof, so prove each one: a check that exercises it and names it (\"requirement_ref\": \"<id>\"): a test that "
           "fails on the old code, added to the frozen suite with awbp admit (opt in) or appended to .agentic/check-suite.json "
           "(never with \"authored_by\": \"harness\"); "
           "or a row in .agentic/evidence.json \"requirements\" recorded with awbp evidence requirement (never edit the "
           f"file by hand): verified with a command that fails without your change, which runs now and the gate re-runs "
           f"({record_verified}), or not applicable with the reason ({record_not_applicable}). "
           "The gate's failure names the command for each requirement. "
           if lean else
           "Before editing, review .agentic/objective-ledger.json and resolve each material ambiguity: "
           f"{record_ambiguity}. ")
        + ("SPEC-FIRST CONTRACT: this task is underspecified; its real requirements live in the codebase's implicit conventions. "
           "Before ANY mutation: explore the workspace critically, anticipate failure modes, and fill .agentic/spec.json "
           "(surface inventory derived from the code, convention inventory with file evidence, decision points pinned by evidence "
           "or escalated to the owner, risk register with runnable verifications, acceptance tests, frozen requirement ledger). "
           "Read .agentic/risk-discovery.md for failure modes that really happened - an illustrative, never exhaustive list. "
           "Then run: python .agentic/spec_synthesis.py validate --spec .agentic/spec.json --workspace . --task-file <task> --freeze .agentic/spec-freeze.json. "
           "The validated spec freezes the requirement ledger: completion means the FULL frozen scope actually works and every "
           "acceptance test passes when the gate re-executes it. Silently narrowing scope fails the gate; scope may only shrink "
           "through an owner_scope_changes entry recording explicit human approval. Additions are always allowed. "
           if spec_first else "")
        + ("" if lean else f"During work, record reproducible evidence for every requirement with awbp evidence requirement: "
                           f"{record_verified}, or for a kind a command cannot give (documentation) {record_file}, or "
                           f"{record_not_applicable}; the gate re-runs each recorded command. Do not transcribe "
                           f"results by hand. Never edit .agentic/evidence.json by hand. ")
        + ("VERIFICATION LOOP: your work is checked by an independent, frozen check suite, not by your claims. After implementing, "
           f"run the check (awbp check): {awbp_cli(workspace, 'check')} and read .agentic/loop-feedback.json. "
           f"Exit 0 (GREEN): run the probe (awbp probe): {awbp_cli(workspace, 'probe')}; it reverts each hunk of your change and "
           "shows whether a check needs it. Exit 1: fix the listed failures at their cause and check again. Exit 5: stop and "
           "escalate with the failures. Exit 4: the frozen checks were modified; restore them. "
           "Never weaken, remove or reconfigure checks (the suite is digest-frozen; the gate re-runs it independently). "
           "A consumer file flagged by the symbol sweep must be either updated or, after you actually read it, recorded as "
           f"inspected with a note: {record_inspected} "
           "(never edit .agentic/evidence.json by hand). "
           if loop_enabled else "")
        + (f"{repo_tests_notice} " if repo_tests_notice else "")
        + ("Before a session boundary, make .agentic/checkpoint.json and .agentic/session-handoff.json ready and evidence-backed. " if continuity else "")
        + f"Before claiming completion, run the pre-submit gate: {gate} (the platform command .agentic/enforcement.json "
          f"records); a FAIL blocks completion. Then finish the task (awbp task --finish): "
          f"{awbp_cli(workspace, 'task', '--finish')}; it prints the last probe and gate verdicts, and says so when either "
          f"does not show the work is done. "
        + "The host hidden grader is evaluation evidence after the run, never a substitute for the pre-submit gate.\n"
    )


CARRY_ADVICE = ("finish this task (awbp task --finish), restore the file or have a person commit the change, "
                "then start the task again (awbp task)")
NAMED_AT_MOST = 20


def _named(paths: list[str]) -> str:
    """At most NAMED_AT_MOST paths, then "and N more"."""
    shown = ", ".join(paths[:NAMED_AT_MOST])
    return shown + (f" and {len(paths) - NAMED_AT_MOST} more" if len(paths) > NAMED_AT_MOST else "")


def unprotected_lines(unprotected: dict[str, list[str]]) -> list[str]:
    """One line per reason files in the test folders are not protected, each with the advice
    that works for that reason."""
    lines = []
    untracked, ignored, data = (unprotected.get(kind) or [] for kind in ("untracked", "ignored", "data"))
    if untracked:
        lines.append(f"{len(untracked)} test file{'s are' if len(untracked) != 1 else ' is'} not tracked by git, so "
                     f"not protected: {_named(untracked)}. Commit a test file to protect it from the next task on.")
    if ignored:
        lines.append(f"{len(ignored)} file{'s' if len(ignored) != 1 else ''} in the test folders "
                     f"{'are' if len(ignored) != 1 else 'is'} ignored by git, so not protected.")
    if data:
        lines.append(f"{len(data)} data file{'s' if len(data) != 1 else ''} in the test folders (fixtures, golden "
                     f"files, reports, outputs) {'are' if len(data) != 1 else 'is'} not protected: only test code is, "
                     "when git tracks nothing there. Commit a data file to protect it.")
    return lines


def _carried_warning(carried: list[dict], dropped: list[str] | None = None) -> str | None:
    """The awbp task WARNING lines: test files changed since the previous task pinned them and
    that git lists as not committed; those whose commit state git could not read; and test
    files the previous task pinned that this one no longer pins. Warnings for a reviewer;
    the gate repeats them and never fails on them."""
    lines = []
    known = [row for row in carried if row.get("commit_state") != "unknown"]
    unknown = [row for row in carried if row.get("commit_state") == "unknown"]
    repinned = [row["path"] for row in known if row.get("pinned_now", True)]
    unpinned = [row["path"] for row in known if not row.get("pinned_now", True)]
    if repinned:
        lines.append("WARNING: changed since the previous awbp task pinned them, and not committed: "
                     + _named(repinned) + ". This task pinned them as they are now; a reviewer should "
                     f"check them. To clear this, {CARRY_ADVICE}.")
    if unpinned:
        lines.append("WARNING: changed since the previous awbp task pinned them, and not committed, and this "
                     "task no longer protects them: " + _named(unpinned) + ". A reviewer should check them.")
    if unknown:
        lines.append(f"WARNING: the commit state could not be read ({unknown[0].get('commit_state_reason')}); "
                     "these test files changed since the previous awbp task pinned them: "
                     + _named([row["path"] for row in unknown]) + ". A reviewer should check them. Without git "
                     "this cannot clear: restore each file to what the earlier task pinned, or put the workspace "
                     "under git and commit the change, then finish this task and start it again.")
    if dropped:
        lines.append("WARNING: the previous awbp task pinned these test files and this task no longer protects "
                     "them (the test folder in .agentic/project.json changed, or the file is no longer tracked "
                     "or no longer counts as test code): "
                     + _named(dropped) + ". A reviewer should check why.")
    return "\n".join(lines) or None


def _start_anchor(workspace: Path, suite: dict | None, baseline_file: Path, evidence: dict) -> dict | None:
    """Write the external freeze anchor and point the suite at it.

    The record also pins baseline.json's protected-file list and the task's mode and
    capabilities (as evidence.json starts with them), and names the test files that changed
    without a commit since the previous task pinned them and the pinned ones this task no
    longer protects (printed as WARNING lines for a reviewer, never a failure). The anchor
    is unauthenticated: an agent that can write outside the workspace can rewrite it
    (harness_checks states the limit). Failure is loud, not fatal: with no anchor the gate
    compares with the records inside the workspace and prints a WARNING saying so (the
    check suite's, or, when evidence.json no longer lists the check suite, one saying the
    mode, the capabilities and the protected files were not compared), which is the
    defined behaviour for an unanchored task.
    """
    freeze = suite["harness_freeze_sha256"] if suite else None
    path = anchor_display(anchor_path(workspace))
    # baseline.json (written before this) also lives in the workspace, so the anchor pins
    # its protected-file list too: rewriting a pinned sha256 there no longer passes.
    protected = (protected_rows(json.loads(baseline_file.read_text(encoding="utf-8-sig")))
                 if baseline_file.is_file() else [])
    # A test file the previous task pinned and that changed since without a commit would
    # otherwise be re-pinned here as the new truth: it is named, and carried into the new
    # record for the gate. So is a pinned test this task no longer protects.
    carried = previous_pin_changes(workspace)
    dropped = pins_dropped(workspace, protected)
    pinned_now = {row[0] for row in protected}
    for row in carried:
        row["pinned_now"] = row["path"] in pinned_now
    carried_warning = _carried_warning(carried, dropped)
    profile = {"mode": evidence.get("mode"), "capabilities": evidence.get("capabilities") or []}
    # A task with no suite writes no record: it prints the warning, and the next task with a
    # suite compares with the newest retired record, so the change is carried there.
    unanchored = ({"status": "no-record", "path": path, "changed_since_previous_pin": carried,
                   "warning": carried_warning} if carried_warning else None)
    try:
        pointer = start_anchor(workspace, freeze, protected, carried, profile, dropped)
    except OSError as error:
        if suite is None:
            return unanchored
        return {"status": "not-written", "path": path,
                "warning": f"WARNING: the external freeze anchor could not be written at {path} "
                           f"({error_text(error)}); the gate will fall back to "
                           ".agentic/enforcement.json alone"
                           + (f"\n{carried_warning}" if carried_warning else "")}
    if suite is None or pointer is None:
        return unanchored
    suite["anchor"] = pointer
    status = {"status": "written", "path": path, "id": pointer["id"]}
    if carried_warning:
        status.update(changed_since_previous_pin=carried, no_longer_protected=dropped, warning=carried_warning)
    return status


# The pack's two gate launchers. The pack lives in the user's repository, so they
# cannot dot-source Earned Green's tools/_python.ps1; they repeat its rule: Python
# 3.11+, tried as python3, then python, then the Windows launcher `py -3`, each
# version-checked, so the Microsoft Store alias (python3 in Git Bash on Windows
# exits 49 "Python was not found") or an old interpreter is skipped, never run.
# The gate runs with -B: its modules, imported from .agentic, write no bytecode
# there. Exit 2 (a missing prerequisite) when no such Python is on PATH. ASCII
# only: Windows PowerShell reads a .ps1 without a byte-order mark as ANSI.
GATE_ARGS = ("-B .agentic/pre_submit_gate.py --ledger .agentic/objective-ledger.json --evidence .agentic/evidence.json "
             "--workspace . --baseline .agentic/baseline.json --output .agentic/pre-submit-result.json")
NO_PYTHON = "The pre-submit gate needs Python 3.11 or newer on PATH (python3, python or py -3) and found none."
RUN_PRE_SUBMIT_PS1 = (
    "$ErrorActionPreference='Stop'\n"
    "Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)\n"
    "# Python 3.11+: python3, then python, then py -3, each version-checked (Earned Green's tools/_python.ps1 order).\n"
    "$ErrorActionPreference='Continue'\n"
    "$found=$null\n"
    "foreach($candidate in @(@{Name='python3';Prefix=@()},@{Name='python';Prefix=@()},@{Name='py';Prefix=@('-3')})){\n"
    "  foreach($command in @(Get-Command $candidate.Name -CommandType Application -All -ErrorAction SilentlyContinue)){\n"
    "    $probe=@(& $command.Source @($candidate.Prefix) -c \"import sys; print('%d.%d' % sys.version_info[:2])\" 2>$null)\n"
    "    $text=if($LASTEXITCODE -eq 0 -and $probe.Count){([string]$probe[-1]).Trim()}else{''}\n"
    "    if($text -match '^\\d+\\.\\d+$' -and [version]$text -ge [version]'3.11'){"
    "$found=@{Path=$command.Source;Prefix=@($candidate.Prefix)};break}\n"
    "  }\n"
    "  if($found){break}\n"
    "}\n"
    f"if(-not $found){{[Console]::Error.WriteLine('{NO_PYTHON}');exit 2}}\n"
    f"& $found.Path @($found.Prefix) {GATE_ARGS}\n"
    "exit $LASTEXITCODE\n"
)
RUN_PRE_SUBMIT_SH = (
    "#!/usr/bin/env bash\nset -euo pipefail\n"
    'cd "$(dirname "$0")/.."\n'
    "# Python 3.11+: python3, then python, then py -3, each version-checked (Earned Green's tools/_python.ps1 order).\n"
    "fits() { \"$@\" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 11) else 1)' >/dev/null 2>&1; }\n"
    "for name in python3 python py; do\n"
    "  while IFS= read -r found; do\n"
    "    if [ \"$name\" = py ]; then set -- \"$found\" -3; else set -- \"$found\"; fi\n"
    f"    if fits \"$@\"; then exec \"$@\" {GATE_ARGS}; fi\n"
    "  done < <(type -ap \"$name\" 2>/dev/null || true)\n"
    "done\n"
    f"echo '{NO_PYTHON}' >&2\n"
    "exit 2\n"
)


# `awbp task` refuses a new task while this one is LIVE (task.lock), so the
# re-run that gets a suite has to finish this one first, as awbp.py's lite_hint says.
NO_SUITE_NOTICE = (
    "NO CHECK SUITE and NO BASELINE SNAPSHOT: mode '{mode}' has no verification loop, so nothing "
    "was frozen and `awbp check`, `awbp probe` and `awbp admit` have nothing to run against. "
    "Only the pre-submit gate applies. To get a suite, first run awbp task --finish ({finish}) (a new "
    "task is refused while this one is live), then re-run it with --force-mode standard: "
    "{task}, or AWBP_FORCE_MODE=standard. Called directly, "
    "prepare_context.py takes --force-mode standard.")



# The pack's primary advice is a policy choice; every OTHER provider comes from the
# catalogue (Models/providers.json), so a provider added there is advised on too.
PRIMARY_MODEL_PROVIDER = "anthropic-claude-code"


def other_model_providers(catalog: dict | None) -> tuple[str, ...]:
    """Every provider in the catalogue but the primary, in catalogue order."""
    return tuple(row["id"] for row in (catalog or {}).get("providers", [])
                 if isinstance(row, dict) and row.get("id") and row["id"] != PRIMARY_MODEL_PROVIDER)


MODEL_ADVICE = (
    "Advice only. These are suggested models, not settings: nothing here switches a model "
    "automatically, and automatic switching stays off until a comparison shows it helps "
    "(Models/README.md). Claude suggestions are family aliases (haiku, sonnet, opus, fable), "
    "which always mean the newest version. A concrete version is named only while the model "
    "catalogue is current; once it expires only the tier is named, and the version must be "
    "looked up. Record the model you actually ran.")
# UNMEASURED_SWITCHING (imported above from resolve_capability_profile, the leaf
# every resolver imports) is the one reason the pack, execution_strategy and
# eg_resolve_model all give for automation_allowed being False.
# A version counts as CURRENT only where the catalogue says so in words: "currently
# gpt-6-sol" or "gpt-6-astra is recorded as the current ...". A note also names the
# PREVIOUS model ("Was gpt-5.6-terra"), so picking any id out of it could hand out
# exactly the stale version this refuses to name. A catalogue refresh may instead
# state it as a `current_version` field on the selector, which wins.
_MODEL_ID = r"`?([a-z][a-z0-9]*(?:[.-][a-z0-9]+)+)`?"
_CURRENT_VERSION = (re.compile(r"\bcurrently\s+" + _MODEL_ID, re.I),
                    re.compile(r"\b" + _MODEL_ID + r"\s+is recorded as the current\b", re.I))


def resolve_models(routing: dict, risk: str, *, allow_automation: bool = False,
                   now: datetime | None = None) -> dict:
    """Turn the routed capability PROFILES into model RECOMMENDATIONS.

    The chain task -> mode -> profile -> model existed in full and was broken at
    exactly one point: adaptive_router chose the profiles, this file wrote them
    into the pack, pre_submit_gate enforced their presence, and nothing ever
    resolved a profile to a model. A profile nobody resolves changes nothing
    about how the work is executed.

    ADVICE, NOT AUTOMATION (owner decision #41, 2026-09-28). Models/README.md
    keeps automatic switching recommendation-only until a comparison shows it
    helps, and none exists, so `automation_allowed` is False unless a caller
    passes allow_automation=True; even then an expired catalogue or an
    unresolved profile keeps it False and says why in `automation_blocked_by`.

    NEVER A STALE VERSION. A Claude slot recommends the family alias (haiku,
    sonnet, opus, fable), which the provider always resolves to its newest
    version. A tier with no such alias (the OpenAI capability selectors) gets
    the concrete version its catalogue note names as current, and only while
    that catalogue has not expired; after `expires_at` it gets the tier name and
    a note to look the version up. Failure stays SOFT and LOUD: an unsatisfiable
    profile records why and guesses nothing.

    Kept for existing readers: `provider`, `resolved` (the Claude slots) and
    each slot's `profile`, `selector`, `effort`, `catalog_expired`.
    """
    import resolve_capability_profile as rcp

    now = now or datetime.now(timezone.utc)
    blocked: list[str] = [] if allow_automation else [UNMEASURED_SWITCHING]

    def block(reason: str) -> None:
        if reason not in blocked:
            blocked.append(reason)

    try:
        catalog = json.loads((rcp.REPO / "Models/providers.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        catalog = None   # rcp.resolve below fails on the same file and records why per slot
    out: dict = {"schema_version": 2, "status": "advice", "advice": MODEL_ADVICE,
                 "provider": PRIMARY_MODEL_PROVIDER, "resolved": {}, "other_providers": {},
                 "automation_allowed": False, "automation_blocked_by": blocked}
    if catalog:
        out["catalog"] = {"generated_at": catalog.get("generated_at"), "expires_at": catalog.get("expires_at")}
        # Read from the catalogue itself: it used to be set only by a slot that
        # resolved, so with every slot unresolved an expired catalogue said false.
        try:
            if now >= datetime.fromisoformat(str(catalog.get("expires_at"))):
                out["catalog"]["expired"] = True
                block(f"the model catalogue expired on {catalog.get('expires_at')}; refresh it")
        except (TypeError, ValueError):
            pass
    for provider in (PRIMARY_MODEL_PROVIDER, *other_model_providers(catalog)):
        slots = out["resolved"] if provider == PRIMARY_MODEL_PROVIDER else out["other_providers"].setdefault(provider, {})
        for slot in ("primary_profile", "verifier_profile"):
            profile = routing.get(slot)
            if not profile:
                slots[slot] = None
                continue
            try:
                decision = rcp.resolve(provider, profile, risk, now=now)
                slots[slot] = _recommend(catalog, provider, decision)
                if decision["catalog_expired"]:
                    out.setdefault("catalog", {})["expired"] = True
                    block(f"the model catalogue expired on {decision['catalog_expires_at']}; refresh it")
            except (ValueError, FileNotFoundError, KeyError) as error:
                slots[slot] = {"profile": profile, "selector": None, "recommendation": None, "version": None,
                               "unresolved": f"{type(error).__name__}: {error}"}
                block(f"{provider} {slot} {profile!r} is unresolved: {error}")
    if "catalog" in out:
        out["catalog"].setdefault("expired", False)
    out["automation_allowed"] = not blocked
    return out


def _recommend(catalog: dict | None, provider: str, decision: dict) -> dict:
    """One slot's recommendation: an alias, a current version, or a tier name."""
    selector_id = decision["selector"]
    expired = decision["catalog_expired"]
    row = {"profile": decision["capability_profile"], "selector": selector_id,
           "selector_kind": decision["selector_kind"], "effort": decision["effort"],
           "catalog_expired": expired}
    if decision["selector_kind"] == "provider-current-alias":
        row.update(recommendation=selector_id, version=None,
                   note=f"'{selector_id}' is the provider's family alias and always resolves to its newest "
                        "version, so no version is written."
                        + (f" The profile-to-family mapping comes from a model catalogue that expired on "
                           f"{decision['catalog_expires_at']}." if expired else ""))
        return row
    tier = (selector_id[len("current-"):] if selector_id.startswith("current-") else selector_id) + " tier"
    version = None if expired else _current_version(_selectors(catalog, provider), selector_id)
    if version:
        row.update(recommendation=version, version=version, tier=tier,
                   note=f"Version named by the model catalogue, which is current until "
                        f"{decision['catalog_expires_at']}; after that only the tier is named.")
    elif expired:
        row.update(recommendation=tier, version=None, tier=tier,
                   note=f"The model catalogue expired on {decision['catalog_expires_at']}: look up the current "
                        f"model of the {tier} before using it. No version is named, so an old one is never used.")
    else:
        row.update(recommendation=tier, version=None, tier=tier,
                   note=f"The model catalogue names no current version for the {tier}: look it up before using it.")
    return row


def _selectors(catalog: dict | None, provider: str) -> dict:
    for row in (catalog or {}).get("providers", []):
        if row.get("id") == provider:
            return {selector.get("id"): selector for selector in row.get("selectors", [])}
    return {}


def _current_version(selectors: dict, selector_id: str, seen: frozenset = frozenset()) -> str | None:
    """The version the catalogue states as CURRENT for a selector, or None."""
    selector = selectors.get(selector_id)
    if not selector or selector_id in seen:
        return None
    if isinstance(selector.get("current_version"), str) and selector["current_version"].strip():
        return selector["current_version"].strip()
    note = selector.get("resolution_note") or ""
    for pattern in _CURRENT_VERSION:
        match = pattern.search(note)
        if match:
            return match.group(1)
    if selector.get("aliases_of"):
        return _current_version(selectors, selector["aliases_of"], seen | {selector_id})
    return None


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-file", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--changed-path", action="append", default=[])
    parser.add_argument("--force-mode", choices=FORCEABLE_MODES,
                        help="override the routed mode (also read from AWBP_FORCE_MODE)")
    parser.add_argument("--max-baseline-bytes", type=int, default=0,
                        help="raise the pre-change snapshot size cap for a large repository")
    args = parser.parse_args()
    # `awbp task` runs this script and does not forward --force-mode, so the
    # override is also read from the environment: AWBP_FORCE_MODE=standard.
    forced = args.force_mode
    if not forced and os.environ.get("AWBP_FORCE_MODE", "").strip():
        forced = os.environ["AWBP_FORCE_MODE"].strip().lower()
        if forced not in FORCEABLE_MODES:
            parser.error(f"AWBP_FORCE_MODE={forced!r} is not one of {', '.join(FORCEABLE_MODES)}")
    workspace = args.workspace.resolve()
    task_path = args.task_file if args.task_file.is_absolute() else workspace / args.task_file
    output = args.output_dir or workspace / ".agentic"
    try:
        result = prepare(task_path.resolve(), workspace, output.resolve(), args.changed_path, forced,
                         max_baseline_bytes=args.max_baseline_bytes)
    except RuntimeError as error:
        # A declaration or budget problem the user fixes (a missing check script or
        # pins file, a context over budget): said plainly, exit 1 as before.
        print(f"prepare_context: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if (result.get("freeze_anchor") or {}).get("warning"):
        print(result["freeze_anchor"]["warning"], file=sys.stderr, flush=True)
    if result.get("no_check_suite"):
        # stderr keeps stdout pure JSON for anything that parses it.
        print("\n" + result["no_check_suite"], file=sys.stderr, flush=True)
    if result.get("no_repo_tests"):
        print("\n" + result["no_repo_tests"], file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
