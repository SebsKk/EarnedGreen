#!/usr/bin/env python3
"""Independent, harness-authored verification checks (the forcing functions).

The objective/evidence ledgers are AGENT-authored: the pre-submit gate can only
re-execute what the agent chose to record, so it can never catch a requirement
the agent never enumerated (demonstrated: medi-ny paren-wrap missed by every
arm; therapeutic_class regression stochastic). This module is the other half:
a check suite authored by the HARNESS at prepare time and (re)run by the
harness itself, independent of the agent's claims.

Check kinds:
  acceptance    a command that must exit 0 (frozen spec acceptance tests,
                public test suites, owner-provided commands)
  differential  run the same command in the baseline snapshot and in the
                current workspace; any output difference not matched by an
                expected_change_patterns regex fails with a line/field diff
                (catches silent behavioral regressions deterministically)
  symbol-sweep  deterministic repo-wide reference sweep over symbols defined
                in changed files; referencing files the agent neither changed
                nor recorded as inspected fail the check (F-2026-07-12-013)
  property      a property/invariant script over data samples must exit 0
                (catches requirements that live in the DATA, not the task text)
  finding       an ingested independent-verifier finding; fails until a
                resolution names re-executable proof (F-2026-07-12-011)
  derived       mechanically derived predicates (diff projections from git
                history, or relation pins mined from the implementation) —
                the only check source measured to discriminate where
                mind-derived predicates failed

Tamper resistance: harness-authored checks carry a freeze digest recorded at
prepare time. The gate recomputes the digest over `authored_by == "harness"`
entries; removal or weakening fails closed. Agents may only ADD checks.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CHECK_TIMEOUT = 180
# Raised from 50 MB after a real repository came in at 78.7 MB of workspace files
# and silently lost its differential checks and its necessity probe. 50 MB is not
# a large repository in 2026; a cap that fires on ordinary work is not a safety
# valve, it is a capability that switches itself off. Override per task with
# `awbp task --max-baseline-bytes N`.
BASELINE_MAX_BYTES = 512 * 1024 * 1024
_TEXT_SUFFIXES = {".py", ".md", ".txt", ".json", ".toml", ".cfg", ".ini", ".yaml", ".yml",
                  ".ps1", ".sh", ".sql", ".csv", ".tsv", ".xml", ".html", ".js", ".ts", ".rst"}
# Tool and cache folders no snapshot, probe or scratch copy ever holds. One set:
# the baseline snapshot and the necessity probe must select exactly the same
# files, or every file one of them skips looks like a change to the other.
EXCLUDED_DIRS = {".agentic", ".git", "__pycache__", ".pytest_cache", "node_modules"}
# Files the probe and the gate never diff line by line: binary or derived.
SKIP_SUFFIXES = {".pyc", ".pdf", ".png"}
_PY_SYMBOL = re.compile(r"^\s*(?:def|class)\s+([A-Za-z_]\w*)", re.M)
_PRIVATE_OK = re.compile(r"^__\w+__$")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def load(path: Path) -> dict[str, Any]:
    return json.loads(_read_text(path))


# evidence.json is the one file in .agentic an agent writes by hand, so its mistakes
# must come back as a message: a trailing comma or a string where a list belongs used
# to kill check and the gate with a traceback, and the gate then wrote no result. The
# keys below are the ones check and the gate read; each message shows the right shape.
_EVIDENCE_LISTS = {
    "consumer_inspections": '{"path": "<file>", "note": "<what you checked in it>"}',
    "requirements": '{"requirement_id": "<id>", "status": "verified", "evidence": [...]}',
    "ambiguity_resolutions": '{"ambiguity_id": "<id>", "resolution": "<what was decided>", "authority": "<who>"}',
    "verification_runs": '{"command": "<command>", "exit_code": 0}',
}
_EVIDENCE_OBJECTS = ("completion_claim", "scope_approval", "independent_verification")
_EVIDENCE_ITEM = '{"kind": "test", "command": "<a command that fails without the change>", "exit_code": 0}'


def _json_kind(value: Any) -> str:
    """A value's type in JSON's words, for a message about a hand-written file."""
    if isinstance(value, bool):
        return "true/false"
    return {dict: "object", list: "list", str: "string", int: "number", float: "number",
            type(None): "null"}.get(type(value), type(value).__name__)


def load_evidence(path: Path) -> tuple[Any, list[str]]:
    """(evidence.json parsed, its problems). The problems name what is wrong and the
    right shape; an unparseable file comes back as (None, [why])."""
    try:
        evidence = load(path)
    except json.JSONDecodeError as error:
        return None, [f"not valid JSON ({error.msg}, line {error.lineno} column {error.colno}); a trailing comma "
                      "or a missing quote is the usual cause"]
    return evidence, evidence_shape_problems(evidence)


def evidence_shape_problems(evidence: Any) -> list[str]:
    """What is wrong with the shape of a parsed evidence.json, one line each; [] when
    every key check and the gate read has the shape they read it as."""
    if not isinstance(evidence, dict):
        return [f"the file must be one JSON object {{...}}, not a {_json_kind(evidence)}"]
    problems = []
    for key, shape in _EVIDENCE_LISTS.items():
        rows = evidence.get(key)
        if rows is None:
            continue
        if not isinstance(rows, list):
            problems.append(f"{key} must be a list of objects like {shape}, not a {_json_kind(rows)}")
            continue
        problems += [f"{key}[{i}] must be an object like {shape}, not a {_json_kind(row)}"
                     for i, row in enumerate(rows) if not isinstance(row, dict)]
    requirements = evidence.get("requirements")
    for i, row in enumerate(requirements if isinstance(requirements, list) else []):
        items = row.get("evidence") if isinstance(row, dict) else None
        if items is None:
            continue
        if not isinstance(items, list):
            problems.append(f"requirements[{i}].evidence must be a list of objects like [{_EVIDENCE_ITEM}], "
                            f"not a {_json_kind(items)}")
            continue
        problems += [f"requirements[{i}].evidence[{j}] must be an object like {_EVIDENCE_ITEM}, "
                     f"not a {_json_kind(item)}" for j, item in enumerate(items) if not isinstance(item, dict)]
    capabilities = evidence.get("capabilities")
    if capabilities is not None and not (isinstance(capabilities, list)
                                         and all(isinstance(name, str) for name in capabilities)):
        problems.append('capabilities must be a list of strings as awbp task wrote it, e.g. ["harness-evidence"]')
    problems += [f"{key} must be an object {{...}}, not a {_json_kind(evidence[key])}"
                 for key in _EVIDENCE_OBJECTS if key in evidence and not isinstance(evidence[key], dict)]
    return problems


def sha256_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def harness_freeze_sha256(suite: dict[str, Any]) -> str:
    """Digest over the harness-authored checks and the loop budgets.

    Budgets are inside the freeze so an agent cannot buy itself iterations or
    disable no-progress termination by editing config.
    """
    rows = [row for row in suite.get("checks", []) if row.get("authored_by") == "harness"]
    rows.sort(key=lambda row: str(row.get("id")))
    return hashlib.sha256(canonical({"checks": rows, "config": suite.get("config", {})}).encode("utf-8")).hexdigest().upper()


def verify_refreeze(suite: dict[str, Any], expected: str | None) -> list[str]:
    """Accept a suite re-frozen by the HARNESS after an addition; refuse a hand-edit.

    `awbp admit` (check_authoring.merge) and `verification_loop ingest-findings`
    legitimately ADD harness-authored checks after `awbp task` recorded the
    freeze digest in enforcement.json. Each such re-freeze appends a record to
    suite["refreezes"] naming the ids it added. The record is not trusted: the
    digest is recomputed from the suite itself with the added checks taken
    away, step by step, and must land exactly on the digest recorded at task
    time. Any change to an originally frozen check or to the budgets breaks
    that, and a removed or rewritten added check breaks the chain's end.
    """
    current = str(suite.get("harness_freeze_sha256") or "").upper()
    expected = str(expected or "").upper()
    chain = suite.get("refreezes")
    if not expected:
        return []
    if not chain and current == expected:
        return []
    mismatch = "suite freeze digest does not match the enforcement record"
    # A chain is verified even when the digest is back at the recorded one:
    # that is exactly what removing every admitted check and re-digesting does.
    if not isinstance(chain, list) or not chain:
        return [mismatch]
    harness_ids = {str(row.get("id")) for row in suite.get("checks", []) if row.get("authored_by") == "harness"}

    def digest_without(ids: set[str]) -> str:
        rows = [row for row in suite.get("checks", []) if str(row.get("id")) not in ids]
        return harness_freeze_sha256({"checks": rows, "config": suite.get("config", {})})

    later: set[str] = set()
    for step in reversed(chain):
        added = {str(item) for item in (step.get("added") or [])} if isinstance(step, dict) else set()
        if not added or not added <= harness_ids or added & later:
            return [mismatch + " (a re-freeze record names checks that are missing, duplicated or not harness-authored)"]
        if digest_without(later) != str(step.get("to") or "").upper():
            return [mismatch + " (a re-frozen check was changed or removed after its re-freeze)"]
        later |= added
        if digest_without(later) != str(step.get("from") or "").upper():
            return [mismatch + " (the originally frozen checks or budgets were modified)"]
    if str(chain[0].get("from") or "").upper() != expected:
        return [mismatch + " (the re-freeze chain does not start at the recorded freeze)"]
    if str(chain[-1].get("to") or "").upper() != current:
        return [mismatch + " (the re-freeze chain does not end at the current digest)"]
    return []


def record_refreeze(suite: dict[str, Any], added: list[str], by: str) -> dict[str, Any]:
    """Re-freeze after a harness-side addition and record it for verify_refreeze.

    The step is recorded twice: in the suite, and in the external anchor the
    suite points at (see start_anchor). The in-suite copy lives where the agent
    works; the external one is what the gate holds it to.
    """
    previous = str(suite.get("harness_freeze_sha256") or "").upper()
    suite["harness_freeze_sha256"] = harness_freeze_sha256(suite)
    if added and previous and previous != suite["harness_freeze_sha256"]:
        step = {"from": previous, "to": suite["harness_freeze_sha256"], "by": by, "added": sorted(added)}
        suite.setdefault("refreezes", []).append(step)
        problem = _append_anchor_step(suite, step)
        if problem:
            print(f"WARNING: {problem}", file=sys.stderr, flush=True)
    return suite


# --- the external freeze anchor ----------------------------------------------------
#
# The task-time digest (.agentic/enforcement.json) and the re-freeze chain (inside
# check-suite.json) both live in the workspace the agent edits. Deleting every
# admitted check together with the in-suite chain lands the suite back on the
# task-time digest, and the gate passed it (issue-refreeze-anchor-in-agentic). So
# `awbp task` also writes the digest OUTSIDE the workspace, every harness re-freeze
# appends its step there, and the gate holds the suite to that record.

ANCHOR_ENV = "AWBP_ANCHOR_DIR"
ANCHOR_FILE = "anchor.json"
_ANCHOR_KEY = re.compile(r"^[0-9a-f]{16}$")
ANCHOR_MISMATCH = "suite freeze digest does not match the external anchor"


def anchor_root() -> Path:
    """<home>/.earned-green/anchors, or AWBP_ANCHOR_DIR when set (tests must set it)."""
    override = os.environ.get(ANCHOR_ENV, "").strip()
    return Path(override) if override else Path.home() / ".earned-green" / "anchors"


def anchor_key(workspace: Path) -> str:
    """Short hash of the resolved workspace path (case-folded where the OS is)."""
    resolved = os.path.normcase(str(Path(workspace).resolve()))
    return hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]


def anchor_path(workspace: Path) -> Path:
    return anchor_root() / anchor_key(workspace) / ANCHOR_FILE


def anchor_display(path: Path) -> str:
    """The anchor's path for messages, with the home folder shown as ~."""
    try:
        return "~/" + Path(path).relative_to(Path.home()).as_posix()
    except ValueError:
        return str(path)


def _write_json_atomic(path: Path, value: Any) -> None:
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def start_anchor(workspace: Path, freeze_sha256: str | None) -> dict[str, Any] | None:
    """Start a fresh external anchor record for this workspace (called by `awbp task`).

    A previous record for the same workspace is kept alongside as
    anchor-<utc time>.json, never deleted. With no frozen suite (a lite task) the
    previous record is still retired, so it can never be matched against this
    task, and no new record is written. Returns the pointer the suite carries,
    or None when no record was written.
    """
    key = anchor_key(workspace)
    folder = anchor_root() / key
    current = folder / ANCHOR_FILE
    now = time.gmtime()
    if current.is_file():
        stamp = time.strftime("%Y%m%dT%H%M%SZ", now)
        target = folder / f"anchor-{stamp}.json"
        serial = 1
        while target.exists():
            target = folder / f"anchor-{stamp}-{serial}.json"
            serial += 1
        os.replace(current, target)
    if not freeze_sha256:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "schema_version": 1,
        "purpose": ("external copy of one awbp task's check-suite freeze; the pre-submit gate "
                    "requires the suite's re-freeze chain to match this record"),
        "id": hashlib.sha256(f"{key}:{time.time_ns()}:{os.getpid()}".encode("utf-8")).hexdigest()[:12],
        "key": key,
        "workspace": str(Path(workspace).resolve()),
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", now),
        "freeze_sha256": str(freeze_sha256).upper(),
        "refreezes": [],
    }
    _write_json_atomic(current, record)
    return {"key": key, "id": record["id"]}


def _append_anchor_step(suite: dict[str, Any], step: dict[str, Any]) -> str | None:
    """Append a harness re-freeze step to the external record the suite points at.

    The pointer is only a key into the anchor folder (validated, so it can never
    name a path elsewhere) plus the record id, so a suite from an earlier task
    never writes into the current task's record. Returns a problem, or None.
    """
    pointer = suite.get("anchor")
    if not isinstance(pointer, dict):
        return None     # a suite frozen before anchoring existed: nothing to extend
    key = str(pointer.get("key") or "")
    if not _ANCHOR_KEY.match(key):
        return "the suite's anchor pointer is malformed; the external freeze anchor was not updated"
    path = anchor_root() / key / ANCHOR_FILE
    if not path.is_file():
        return (f"no external freeze anchor at {anchor_display(path)}; this re-freeze was recorded "
                "in the suite only")
    try:
        record = load(path)
    except (OSError, ValueError) as error:
        return f"external freeze anchor unreadable at {anchor_display(path)} ({error}); not updated"
    if str(record.get("id") or "") != str(pointer.get("id") or ""):
        return (f"the suite belongs to another awbp task than the anchor at {anchor_display(path)}; "
                "the external record was not updated")
    record.setdefault("refreezes", []).append(dict(step))
    _write_json_atomic(path, record)
    return None


def _chain_steps(rows: Any) -> list[tuple[str, str, tuple[str, ...]]]:
    steps = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            steps.append(("?", "?", ()))
            continue
        steps.append((str(row.get("from") or "").upper(), str(row.get("to") or "").upper(),
                      tuple(sorted(str(item) for item in (row.get("added") or [])))))
    return steps


def verify_external_anchor(suite: dict[str, Any], expected: str | None,
                           workspace: Path) -> tuple[list[str], dict[str, Any]]:
    """Hold the suite to the anchor kept outside the workspace.

    Returns (problems, info). info["status"] is "verified", "mismatch",
    "unreadable" or "missing"; "missing" means the caller falls back to the
    in-workspace record and must say so. When present, info["freeze_sha256"] is
    the anchored task-time digest, which the caller verifies the suite's own
    chain against instead of the (workspace-side) enforcement record.
    """
    path = anchor_path(workspace)
    info: dict[str, Any] = {"path": anchor_display(path), "key": anchor_key(workspace)}
    if not path.is_file():
        info["status"] = "missing"
        pointer = suite.get("anchor")
        if isinstance(pointer, dict) and pointer.get("id"):
            info["suite_names_record"] = str(pointer.get("id"))
        return [], info
    try:
        record = load(path)
    except (OSError, ValueError) as error:
        info["status"] = "unreadable"
        return [f"{ANCHOR_MISMATCH} (the anchor at {info['path']} is unreadable: {error})"], info
    info.update(id=record.get("id"), created=record.get("created"))
    anchored = str(record.get("freeze_sha256") or "").upper()
    if not anchored:
        info["status"] = "mismatch"
        return [f"{ANCHOR_MISMATCH} (the anchor at {info['path']} records no freeze digest)"], info
    info["freeze_sha256"] = anchored
    problems: list[str] = []
    if str(expected or "").upper() != anchored:
        problems.append(f"{ANCHOR_MISMATCH} (.agentic/enforcement.json records a different task-time "
                        "digest than the anchor)")
    chain = record.get("refreezes") if isinstance(record.get("refreezes"), list) else []
    end = anchored
    for step in _chain_steps(chain):
        if step[0] != end:
            problems.append(f"{ANCHOR_MISMATCH} (the anchored re-freeze chain is broken)")
            break
        end = step[1]
    if _chain_steps(suite.get("refreezes")) != _chain_steps(chain):
        pointer = suite.get("anchor") if isinstance(suite.get("anchor"), dict) else {}
        hint = (" The suite names another anchor record: a newer awbp task started a fresh one."
                if pointer.get("id") and pointer.get("id") != record.get("id") else "")
        problems.append(f"{ANCHOR_MISMATCH} (the suite's re-freeze record differs from the anchored one: "
                        f"re-frozen checks were removed or steps were added outside the harness).{hint}")
    if str(suite.get("harness_freeze_sha256") or "").upper() != end:
        problems.append(f"{ANCHOR_MISMATCH} (the suite's digest is not the last anchored one)")
    info["status"] = "mismatch" if problems else "verified"
    return problems, info


# Secrets never enter the snapshot, whether or not git ignores them. Templates
# (.env.example and friends) are documentation, and code may read them.
_SECRET_NAME = re.compile(r"^\.env(\..+)?$", re.I)
_SECRET_TEMPLATES = {".env.example", ".env.sample", ".env.template", ".env.dist"}


def is_secret_file(name: str) -> bool:
    return bool(_SECRET_NAME.match(name)) and name.lower() not in _SECRET_TEMPLATES


def _git(workspace: Path, *arguments: str, stdin: str | None = None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(workspace), *arguments], input=stdin, text=True,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None


def _git_ignored(workspace: Path, relative: list[str]) -> set[str] | None:
    """The given workspace-relative paths that git ignores; None when git cannot say.

    None (not a work tree, no git, or the workspace itself sits inside an ignored
    directory of an outer repository) means the workspace is not governed by a
    .gitignore, so nothing is excluded on git's account.
    """
    inside = _git(workspace, "rev-parse", "--is-inside-work-tree")
    if inside is None or inside.returncode != 0 or inside.stdout.strip() != "true":
        return None
    itself = _git(workspace, "check-ignore", "-q", ".")
    if itself is None or itself.returncode != 1:
        return None
    if not relative:
        return set()
    result = _git(workspace, "check-ignore", "--stdin", "-z", stdin="\0".join(relative) + "\0")
    if result is None or result.returncode not in (0, 1):
        return None
    return {item.replace("\\", "/") for item in result.stdout.split("\0") if item}


def _workspace_selection(workspace: Path) -> tuple[list[Path], dict[str, Any]]:
    """Workspace files the harness reads and snapshots, and how they were chosen."""
    rows = []
    secrets = 0
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.relative_to(workspace).parts):
            continue
        if is_secret_file(path.name):
            secrets += 1
            continue
        rows.append(path)
    ignored = _git_ignored(workspace, [path.relative_to(workspace).as_posix() for path in rows])
    if ignored:
        rows = [path for path in rows if path.relative_to(workspace).as_posix() not in ignored]
    selection = {
        "git_ignore_applied": ignored is not None,
        "git_ignored_files_excluded": len(ignored or ()),
        "env_files_excluded": secrets,
        "description": (("workspace files git does not ignore (tracked and untracked)" if ignored is not None
                         else "every workspace file (not a git work tree, so no .gitignore applies)")
                        + ", minus .env files and tool/cache folders"),
    }
    return rows, selection


def workspace_files(workspace: Path) -> list[Path]:
    """The workspace files the snapshot copies and every later comparison reads."""
    return _workspace_selection(workspace)[0]


def place_secrets(source: Path, target: Path) -> list[Path]:
    """Copy the source workspace's .env-style files into a secret-free copy, where missing.

    Snapshots and scratch copies never keep .env files (a copy under .agentic can
    be committed), but code run inside them may need that configuration. Callers
    place the files for the run only and pass the returned list to remove_placed.
    """
    placed: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(source):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]
        for name in filenames:
            if not is_secret_file(name):
                continue
            dest = target / Path(dirpath, name).relative_to(source)
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Path(dirpath, name), dest)
                placed.append(dest)
    return placed


def remove_placed(paths: list[Path]) -> None:
    for path in paths:
        try:
            path.unlink()
        except OSError:
            pass


def snapshot_baseline(workspace: Path, destination: Path, max_bytes: int = BASELINE_MAX_BYTES) -> dict[str, Any]:
    """Copy the pre-change workspace and record its inventory.

    What is copied: in a git work tree, every file git does not ignore (tracked
    and untracked); elsewhere, every file. In both cases .env-style files and
    tool/cache folders are left out, so a secret never lands in .agentic.
    `record["selection"]` says which rule applied.

    The snapshot powers differential checks (run the BEFORE code on the same
    input) and the symbol sweep (what changed, which symbols existed before).
    Oversized workspaces record `snapshot: skipped` explicitly so a differential
    check later fails closed with a reason instead of silently not running.
    """
    files, selection = _workspace_selection(workspace)
    total = sum(path.stat().st_size for path in files)
    inventory = {path.relative_to(workspace).as_posix(): sha256_bytes(path) for path in files}
    record: dict[str, Any] = {
        "schema_version": 1,
        "total_bytes": total,
        "inventory": inventory,
        "selection": selection,
    }
    what = ("files git does not ignore" if selection["git_ignore_applied"]
            else "workspace files (no .gitignore applies here)")
    if total > max_bytes:
        record["snapshot"] = "skipped-size-cap"
        record["max_bytes"] = max_bytes
        record["lost"] = ("differential checks and the necessity probe both need the "
                          "pre-change tree. Without it they cannot run at all, so a green "
                          "from here is a smaller claim than it looks.")
        record["remedy"] = (f"re-run with  awbp task --max-baseline-bytes {total + (total // 10)}  "
                            f"(this workspace is {total / 1048576:.1f} MB of {what}, .env files excluded)")
        # The remedy is also RECORDED AS A FACT whose consumer is `awbp task`
        # itself: the next task in this repo applies the raised cap without a
        # human retyping it. This is the store's whole argument - the knowledge
        # acts, instead of waiting to be read.
        try:
            import facts_store
            from datetime import datetime, timezone
            facts_store.store_for(workspace).record(
                "baseline-exceeds-default-cap", "repo-fact",
                f"the snapshot would copy {total / 1048576:.1f} MB of {what}, above the default cap",
                source="harness_checks.snapshot_baseline",
                now=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                enforced_by="awbp task (auto-raises the cap from this fact)",
                data={"recommended_bytes": total + (total // 10)})
        except ImportError:
            pass
        return record
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    for path in files:
        target = destination / path.relative_to(workspace)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    record["snapshot"] = "complete"
    record["path"] = destination.name
    return record


# --- what the change is, hunk by hunk ------------------------------------------------
#
# The necessity probe (awbp probe) and the pre-submit gate both need to know what
# the agent changed against the baseline snapshot, and they must count it the same
# way: the gate reports how many substantive hunks there are, the probe judges
# each one, and a gate that counted differently would contradict the probe's report
# about the same change. This module is the one place both can reach (the task pack
# copies it beside the gate), so the counting lives here.

# One definition of "this is a test file", shared with oracle_plan's test detector
# and host_rules (both import it from here). Test file patterns are conventions,
# not guesses; oracle_plan adds what a repository declares in its own config and
# reports near misses on top of this.
TEST_FILE = re.compile(
    r"""(?ix)
    ^ (?: test_.+ \. (?: py|rb|lua )                     # pytest, minitest
        | .+ _test \. (?: py|go|rb|dart|ex|exs|rs|lua|ts|js )
        | test .+ \. (?: js|jsx|ts|tsx|mjs|cjs )         # testFoo.ts
        | .+ [._-] (?: test|spec|tests|specs )
              \. (?: js|jsx|ts|tsx|mjs|cjs|py|rb|php|dart )
        | .+ _spec \. (?: rb|lua )
        | .+ Test \. (?: java|kt|kts|cs|php|scala|groovy )
        | .+ Tests \. (?: cs|swift|java|kt )
        | .+ Spec \. (?: java|kt|kts|scala|groovy )
        | .+ \. (?: t|feature )                           # perl, cucumber
      ) $""")

# The directory names project_detect looks in for a repository's tests. Kept to
# these four on purpose: a hunk in test material is not probed, so a wider list
# (oracle_plan's discovery list also has e2e, testing, acceptance, ...) would let
# product code in a folder that happens to carry such a name escape the probe.
TEST_DIR_NAMES = ("tests", "test", "spec", "__tests__")

# A hunk of only these is never load-bearing for behaviour, so never flagged.
COMMENT_PREFIXES = ("#", "//", "/*", "*", "*/", "--", '"""', "'''")
_DEF_START = re.compile(r"^(\s*)(?:def|class)\s+[A-Za-z_]\w*")


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig", errors="replace").splitlines()


def is_substantive(lines: list[str]) -> bool:
    """Does this block contain anything that can change behaviour?"""
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(COMMENT_PREFIXES):
            continue
        # An import-only hunk is wiring, not behaviour; it is covered
        # transitively by whatever uses it.
        if re.match(r"^(import|from)\s+\w", stripped):
            continue
        return True
    return False


def detected_test_dirs(workspace: Path) -> list[str]:
    """The test directory `awbp init` detected (.agentic/project.json `test_dir`), if any."""
    project = Path(workspace) / ".agentic" / "project.json"
    try:
        name = load(project).get("test_dir") if project.is_file() else None
    except (OSError, ValueError, AttributeError):
        name = None
    return [str(name).strip("/\\").replace("\\", "/")] if isinstance(name, str) and name.strip("/\\") else []


def is_test_path(rel: str, test_dirs: list[str] | tuple[str, ...] = ()) -> bool:
    """Is this workspace-relative file test material (a check, not product code)?

    Yes when its name follows a test-file convention (TEST_FILE), when a folder
    on its path is one of TEST_DIR_NAMES, or when it lies inside a test directory
    `awbp init` detected."""
    parts = rel.replace("\\", "/").split("/")
    if TEST_FILE.match(parts[-1]):
        return True
    if any(part.lower() in TEST_DIR_NAMES for part in parts[:-1]):
        return True
    posix = "/".join(parts)
    return any(posix.startswith(folder.rstrip("/") + "/") for folder in test_dirs if folder)


def suite_owned_paths(suite: dict[str, Any], workspace: Path) -> set[str]:
    """Files that belong to the CHECK SUITE, not to the agent's change.

    Check scripts are part of the measuring instrument. Probing them would ask
    "is this check necessary for a check to pass", which is meaningless and, on
    a suite whose scripts sit inside the workspace, would silently inflate the
    uncovered count. Production keeps them in .agentic/ (already excluded); this
    covers every other placement.
    """
    owned: set[str] = set()
    for check in suite.get("checks", []):
        for row in check.get("files", []):
            # A pinned file outside the workspace (a derived check's pins, which
            # prepare_context pins by absolute path) is not workspace material, and
            # an absolute path joined to another folder is itself again: the
            # adversary's install step copied such a file onto itself. A file
            # inside the workspace named by an absolute path counts, relative.
            raw = str(row.get("path", ""))
            if raw and Path(raw).is_absolute():
                try:
                    raw = Path(raw).resolve().relative_to(Path(workspace).resolve()).as_posix()
                except (ValueError, OSError):
                    continue
            owned.add(raw.replace("\\", "/"))
        command = check.get("command")
        parts = command if isinstance(command, list) else str(command or "").split()
        for part in parts:
            candidate = Path(str(part))
            # Only WORKSPACE-RELATIVE files can be owned by the suite. `workspace /
            # <absolute>` yields the absolute path back, so a command naming an
            # absolute interpreter (which is how the detected runner is pinned on
            # Windows) would claim python.exe as a check script.
            if candidate.is_absolute() or ".." in candidate.parts:
                continue
            if candidate.suffix and (workspace / candidate).is_file():
                owned.add(candidate.as_posix())
    return {path for path in owned if path}


def changed_files(baseline_dir: Path, workspace: Path, exclude: set[str] | None = None) -> list[str]:
    """Workspace files whose lines differ from the baseline snapshot, or that it lacks."""
    exclude = exclude or set()
    rows: list[str] = []
    # The same selection the baseline snapshot uses (git-ignored and .env files are
    # not in it), or every ignored file would look like one the change added.
    for path in workspace_files(workspace):
        if not path.is_file() or any(part in EXCLUDED_DIRS for part in path.relative_to(workspace).parts):
            continue
        if path.suffix in SKIP_SUFFIXES:
            continue
        rel = path.relative_to(workspace).as_posix()
        if rel in exclude:
            continue
        base = baseline_dir / rel
        if not base.is_file():
            rows.append(rel)  # added file: every hunk is new
        else:
            try:
                if read_lines(base) != read_lines(path):
                    rows.append(rel)
            except (OSError, UnicodeDecodeError):
                continue
    return rows


def deleted_files(baseline_dir: Path, workspace: Path, exclude: set[str] | None = None) -> list[str]:
    """Baseline files the workspace no longer has. The probe cannot revert these hunk by
    hunk, so they are reported, never judged; they still make a change non-empty."""
    exclude = exclude or set()
    baseline_dir = Path(baseline_dir)
    if not baseline_dir.is_dir():
        return []
    rows: list[str] = []
    for path in sorted(baseline_dir.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(baseline_dir).parts
        if any(part in EXCLUDED_DIRS for part in rel_parts) or path.suffix in SKIP_SUFFIXES:
            continue
        rel = "/".join(rel_parts)
        if rel not in exclude and not (Path(workspace) / rel).exists():
            rows.append(rel)
    return rows


def _split_points(lines: list[str], offset: int) -> list[int]:
    """Absolute indices where a new definition begins inside an inserted block."""
    starts = [offset + index for index, line in enumerate(lines) if _DEF_START.match(line)]
    return [start for start in starts if start > offset]


def hunks_for(baseline_dir: Path, workspace: Path, rel: str,
              test_dirs: list[str] | tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Line-level hunks between the baseline and current version of one file.

    Pure insertions are SPLIT at definition boundaries. difflib merges adjacent
    added lines into one opcode, so appending `discount()` and `apply_coupon()`
    together yields a single hunk: reverting it removes both, the test for
    `discount` fails, and the untested `apply_coupon` is scored "necessary" -
    hiding inside its tested neighbour. That is precisely the code the probe
    exists to surface, so the granularity must follow definitions, not diff
    adjacency. Replacements are left whole: which baseline lines correspond to
    which sub-range is ambiguous, and a wrong split would fabricate findings.

    A hunk in test material (is_test_path) is a CHECK ADDITION, not product
    code: `check_addition` is true and `substantive` false. Counting it as code
    made a test the agent added to cover its change a hunk no check needs, so
    the probe could never report EARNED once the agent followed its own advice.
    """
    base = baseline_dir / rel
    current = workspace / rel
    before = read_lines(base) if base.is_file() else []
    after = read_lines(current)
    check_addition = is_test_path(rel, test_dirs)
    matcher = difflib.SequenceMatcher(None, before, after)
    rows: list[dict[str, Any]] = []
    for index, (tag, i1, i2, j1, j2) in enumerate(matcher.get_opcodes()):
        if tag == "equal":
            continue
        segments: list[tuple[int, int]] = [(j1, j2)]
        if tag == "insert" or i1 == i2:
            boundaries = _split_points(after[j1:j2], j1)
            if boundaries:
                edges = [j1, *boundaries, j2]
                segments = [(edges[k], edges[k + 1]) for k in range(len(edges) - 1) if edges[k] < edges[k + 1]]
        for part, (s1, s2) in enumerate(segments):
            substantive = is_substantive(after[s1:s2]) or (len(segments) == 1 and is_substantive(before[i1:i2]))
            rows.append({
                "hunk_id": f"{rel}#{index}" + (f".{part}" if len(segments) > 1 else ""),
                "path": rel,
                "tag": tag,
                "baseline_span": [i1, i2] if len(segments) == 1 else [i1, i1],
                "current_span": [s1, s2],
                "current_lines": after[s1:s2],
                "baseline_lines": before[i1:i2] if len(segments) == 1 else [],
                "substantive": substantive and not check_addition,
                "check_addition": check_addition,
            })
    return rows


def change_fingerprint(workspace: Path, files: list[str], deleted: list[str] = ()) -> str:
    """A digest of the change's current content. A report carrying another is stale."""
    rows = [[rel, sha256_bytes(Path(workspace) / rel)] for rel in sorted(files)]
    rows += [[rel, "deleted"] for rel in sorted(deleted)]
    return hashlib.sha256(canonical(rows).encode("utf-8")).hexdigest().upper()


def baseline_dir_of(workspace: Path) -> Path | None:
    """The complete baseline snapshot `awbp task` took for this workspace, or None."""
    agentic = Path(workspace) / ".agentic"
    record_path = agentic / "baseline-record.json"
    try:
        record = load(record_path) if record_path.is_file() else None
    except (OSError, ValueError):
        record = None
    if not isinstance(record, dict) or record.get("snapshot") != "complete":
        return None
    folder = agentic / str(record.get("path") or "baseline-workspace")
    return folder if folder.is_dir() else None


def measure_change(baseline_dir: Path, workspace: Path, suite: dict[str, Any] | None = None,
                   test_dirs: list[str] | None = None) -> dict[str, Any]:
    """What the agent changed against the baseline, counted the way the probe counts it.

    Files the check suite owns are left out, as the probe leaves them out.
    `empty` is true only when no hunk and no deleted file remains; a change of
    only comments, imports or test material is not empty, it just has no
    substantive hunk."""
    baseline_dir, workspace = Path(baseline_dir), Path(workspace)
    owned = suite_owned_paths(suite or {}, workspace)
    folders = detected_test_dirs(workspace) if test_dirs is None else list(test_dirs)
    files = changed_files(baseline_dir, workspace, exclude=owned)
    hunks = [hunk for rel in files for hunk in hunks_for(baseline_dir, workspace, rel, folders)]
    deleted = deleted_files(baseline_dir, workspace, exclude=owned)
    return {
        "empty": not hunks and not deleted,
        "files": files,
        "deleted_files": deleted,
        "hunks": hunks,
        "hunks_total": len(hunks),
        "substantive_hunks": sum(1 for hunk in hunks if hunk["substantive"]),
        "check_addition_hunks": [hunk["hunk_id"] for hunk in hunks if hunk["check_addition"]],
        "test_dirs": folders,
        "fingerprint": change_fingerprint(workspace, files, deleted),
    }


_LEADING_PYTHON3 = re.compile(r"^\s*python3(?=\s|$)")


def portable_command(command: Any, *, everywhere: bool = False) -> Any:
    """Run a command written as `python3 ...` under the interpreter running this code.

    The one implementation: the check runner, the pre-submit gate, check
    authoring, the adversary and project detection all call it.

    By default the rewrite happens only where no usable python3 exists, and only
    for the LEADING token (a list's first element, or a string's first word), so
    the rest of the command stays as written. Evidence is commonly recorded inside
    Linux as `python3 ...` while the gate runs on Windows, where only the pinned
    interpreter may exist; and Windows may expose a python3 alias that `which`
    can see but that exits 9009 when run, so on Windows the pinned interpreter is
    always used: presence alone is not proof that the alias is executable.

    everywhere=True rewrites on every platform, and in a list every element that
    is exactly `python3`. That is project_detect's rule for the baseline test run,
    which must run the repository's tests under the interpreter awbp runs on,
    whatever python3 on PATH happens to be. A string gets its leading word replaced.
    """
    if everywhere:
        if isinstance(command, list):
            return [sys.executable if part == "python3" else part for part in command]
    elif sys.platform != "win32" and shutil.which("python3"):
        return command
    elif isinstance(command, list) and command and command[0] == "python3":
        return [sys.executable, *command[1:]]
    if isinstance(command, str) and _LEADING_PYTHON3.match(command):
        executable = subprocess.list2cmdline([sys.executable])
        return _LEADING_PYTHON3.sub(lambda _: executable, command, count=1)
    return command


def run(command: Any, cwd: Path, extra_env: dict[str, str] | None = None) -> tuple[int | None, str, str]:
    """Run one check command in `cwd`: (exit code or None, stdout, stderr), never raising."""
    executable_command = portable_command(command)
    try:
        completed = subprocess.run(
            executable_command, cwd=cwd, shell=isinstance(executable_command, str),
            text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=CHECK_TIMEOUT,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(extra_env or {})})
        return completed.returncode, completed.stdout or "", completed.stderr or ""
    except subprocess.TimeoutExpired:
        return None, "", f"timed out after {CHECK_TIMEOUT}s"
    except (FileNotFoundError, OSError) as exc:
        return None, "", f"{type(exc).__name__}: {exc}"


def _purge_bytecode(workspace: Path) -> None:
    """Delete cached bytecode before executing checks.

    A source file rewritten within the same second with the same size passes
    CPython's (mtime-seconds, size) .pyc validation, so a stale compile can
    silently mask a RED check as green (observed live: VALUE=1 -> VALUE=2).
    Bytecode is a derived artifact; purging it is always safe.
    """
    for directory in list(workspace.rglob("__pycache__")):
        shutil.rmtree(directory, ignore_errors=True)
    for stray in list(workspace.rglob("*.pyc")):
        try:
            stray.unlink()
        except OSError:
            pass


# --- check runners ----------------------------------------------------------------


def _check_acceptance(check: dict[str, Any], workspace: Path) -> list[dict[str, str]]:
    command = check.get("command")
    if not command:
        return [{"reason": "acceptance check names no command"}]
    exit_code, stdout, stderr = run(command, workspace)
    if exit_code != 0:
        tail = (stdout + "\n" + stderr).strip()[-2000:]
        return [{"reason": f"command exited {exit_code}", "command": str(command), "output_tail": tail}]
    return []


def _normalize_output(text: str) -> list[str]:
    """Parse JSON when possible so key order never counts as a difference."""
    stripped = text.strip()
    if stripped.startswith(("{", "[")):
        try:
            parsed = json.loads(stripped)
            return json.dumps(parsed, ensure_ascii=False, sort_keys=True, indent=0).splitlines()
        except json.JSONDecodeError:
            pass
    return stripped.splitlines()


def _check_differential(check: dict[str, Any], workspace: Path, baseline_dir: Path | None,
                        baseline_record: dict[str, Any] | None) -> list[dict[str, str]]:
    command = check.get("command")
    if not command:
        return [{"reason": "differential check names no command"}]
    if baseline_dir is None or not baseline_dir.is_dir():
        state = (baseline_record or {}).get("snapshot", "missing")
        return [{"reason": f"baseline workspace unavailable ({state}); differential cannot run and fails closed"}]
    if isinstance(command, list):
        # HARNESS scripts live outside the baseline snapshot (.agentic is
        # excluded), so a workspace-relative script path would not resolve in
        # the baseline directory: absolutize those - and ONLY those. Product
        # files exist in both directories and must stay relative, so each side
        # runs its own version (that difference is the point of the check).
        command = [
            str((workspace / part).resolve())
            if isinstance(part, str) and (workspace / part).is_file() and not (baseline_dir / part).is_file()
            else part
            for part in command
        ]
    placed = place_secrets(workspace, baseline_dir)   # the baseline copy keeps no .env; the run may need it
    try:
        base_exit, base_out, base_err = run(command, baseline_dir)
    finally:
        remove_placed(placed)
    if base_exit is None:
        return [{"reason": f"baseline execution error: {base_err}"}]
    cur_exit, cur_out, cur_err = run(command, workspace)
    if cur_exit is None:
        return [{"reason": f"current execution error: {cur_err}"}]
    if cur_exit != 0 and base_exit == 0:
        return [{"reason": f"command passes on baseline but exits {cur_exit} on current workspace",
                 "output_tail": (cur_out + "\n" + cur_err).strip()[-2000:]}]
    expected = [re.compile(pattern) for pattern in check.get("expected_change_patterns", [])]
    diff_lines = [
        line for line in difflib.unified_diff(_normalize_output(base_out), _normalize_output(cur_out), lineterm="")
        if line[:1] in {"+", "-"} and line[:3] not in {"+++", "---"}
    ]
    unexpected = [line for line in diff_lines if not any(p.search(line) for p in expected)]
    if unexpected:
        return [{"reason": "output changed beyond the declared expected changes",
                 "unexpected_diff": "\n".join(unexpected[:80])}]
    return []


def _changed_paths(workspace: Path, baseline_inventory: dict[str, str]) -> dict[str, str]:
    """path -> one of changed|added|deleted, against the baseline inventory."""
    current = {path.relative_to(workspace).as_posix(): sha256_bytes(path) for path in workspace_files(workspace)}
    states: dict[str, str] = {}
    for path, digest in current.items():
        if path not in baseline_inventory:
            states[path] = "added"
        elif baseline_inventory[path] != digest:
            states[path] = "changed"
    for path in baseline_inventory:
        if path not in current:
            states[path] = "deleted"
    return states


def _symbols_in(text: str) -> set[str]:
    return {name for name in _PY_SYMBOL.findall(text) if not _PRIVATE_OK.match(name)}


def _definition_spans(lines: list[str]) -> list[tuple[str, int, int]]:
    """(symbol, start, end) for each top-level-or-nested def/class block.

    A block runs from its `def`/`class` line to the next non-blank line indented
    at or above its own level.
    """
    spans: list[tuple[str, int, int]] = []
    for index, line in enumerate(lines):
        match = re.match(r"^(\s*)(?:def|class)\s+([A-Za-z_]\w*)", line)
        if not match:
            continue
        indent, name = len(match.group(1)), match.group(2)
        end = len(lines)
        for probe in range(index + 1, len(lines)):
            candidate = lines[probe]
            if not candidate.strip():
                continue
            if len(candidate) - len(candidate.lstrip()) <= indent:
                end = probe
                break
        # Trim trailing blank lines: a block ends at its last real statement.
        # Without this, the blank separators before the NEXT definition count as
        # part of this one, so inserting a new function below would flag the
        # untouched function above it.
        while end > index + 1 and not lines[end - 1].strip():
            end -= 1
        spans.append((name, index, end))
    return spans


def _touched_symbols(before: str, after: str) -> set[str]:
    """Symbols whose DEFINITION actually changed between two versions.

    Not "every symbol in a file the agent touched": adding `discount()` to a
    module does not change `total()`, so flagging every consumer of `total` is
    noise, and noise trains people to ignore the sweep. A symbol counts only
    when a changed line falls inside its definition block.
    """
    before_lines, after_lines = before.splitlines(), after.splitlines()
    matcher = difflib.SequenceMatcher(None, before_lines, after_lines)
    changed_after: set[int] = set()
    changed_before: set[int] = set()
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        # Blank-line churn changes no behaviour and must not touch a symbol.
        changed_after.update(line for line in range(j1, j2) if after_lines[line].strip())
        changed_before.update(line for line in range(i1, i2) if before_lines[line].strip())
    touched: set[str] = set()
    for name, start, end in _definition_spans(after_lines):
        if not _PRIVATE_OK.match(name) and any(start <= line < end for line in changed_after):
            touched.add(name)
    for name, start, end in _definition_spans(before_lines):
        if not _PRIVATE_OK.match(name) and any(start <= line < end for line in changed_before):
            touched.add(name)
    return touched


def _check_symbol_sweep(check: dict[str, Any], workspace: Path, baseline_dir: Path | None,
                        baseline_record: dict[str, Any] | None, evidence: dict[str, Any] | None,
                        evidence_problems: list[str] | None = None) -> list[dict[str, str]]:
    inventory = (baseline_record or {}).get("inventory")
    if not inventory:
        return [{"reason": "no baseline inventory recorded; symbol sweep cannot run and fails closed"}]
    states = _changed_paths(workspace, inventory)
    touched = set(states)
    symbols: set[str] = set()
    for path, state in states.items():
        if not path.endswith(".py"):
            continue
        has_baseline = baseline_dir is not None and (baseline_dir / path).is_file()
        if state == "changed" and has_baseline:
            # Only symbols whose definition actually changed - not every symbol
            # that happens to live in a file the agent edited.
            symbols |= _touched_symbols(_read_text(baseline_dir / path), _read_text(workspace / path))
        elif state == "added":
            symbols |= _symbols_in(_read_text(workspace / path))
        elif state == "deleted" and has_baseline:
            symbols |= _symbols_in(_read_text(baseline_dir / path))
        elif state == "changed":
            symbols |= _symbols_in(_read_text(workspace / path))
    if not symbols:
        return []
    if evidence_problems:
        # the consumer inspections it records cannot be trusted, so none counts
        return [{"reason": (".agentic/evidence.json cannot be read, so no consumer inspection it records counts: "
                            + "; ".join(evidence_problems) + ". Fix the file, then run check again.")}]
    inspected = {row.get("path") for row in (evidence or {}).get("consumer_inspections", [])
                 if isinstance(row, dict) and str(row.get("note", "")).strip()}
    failures: list[dict[str, str]] = []
    pattern = re.compile(r"\b(" + "|".join(re.escape(name) for name in sorted(symbols)) + r")\b")
    for path in workspace_files(workspace):
        rel = path.relative_to(workspace).as_posix()
        if rel in touched or rel in inspected or path.suffix.lower() not in _TEXT_SUFFIXES:
            continue
        hits = sorted(set(pattern.findall(_read_text(path))))
        if hits:
            failures.append({
                "reason": (f"consumer file references touched symbols but was neither changed nor recorded as "
                           f"inspected: {rel}. {CONSUMER_REMEDY.format(path=rel)}"),
                "path": rel,
                "symbols": ", ".join(hits),
            })
    return failures


# The way out of a symbol-sweep failure, in the failure itself: the only other
# place it was written down was the agent's prompt appendix.
CONSUMER_REMEDY = ('Read it. If it needs the change too, change it. If it still works as it is, '
                   'record that in .agentic/evidence.json under "consumer_inspections" as '
                   '{{"path": "{path}", "note": "<what you checked in it>"}}; an empty note does not count.')


def _check_property(check: dict[str, Any], workspace: Path) -> list[dict[str, str]]:
    command = check.get("command")
    if not command:
        return [{"reason": "property check names no command"}]
    exit_code, stdout, stderr = run(command, workspace)
    if exit_code != 0:
        tail = (stdout + "\n" + stderr).strip()[-2000:]
        return [{"reason": f"property violated (exit {exit_code})", "command": str(command), "output_tail": tail}]
    return []


E2E_BOOT_TIMEOUT = 60
E2E_POLL_SECONDS = 0.25


def _wait_until_ready(url: str, deadline: float, process: subprocess.Popen) -> str | None:
    """Poll until the app answers, it dies, or we run out of patience.

    Returns None when ready, else why not. Polling a real readiness URL rather
    than sleeping a fixed number of seconds is the difference between a check
    that fails on a slow machine and one that means something.
    """
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return f"the app exited with {process.returncode} before it was ready"
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if 200 <= response.status < 400:
                    return None
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(E2E_POLL_SECONDS)
    return f"the app was not ready at {url} within {E2E_BOOT_TIMEOUT}s"


def _terminate(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


def _check_e2e(check: dict[str, Any], workspace: Path) -> list[dict[str, str]]:
    """Boot the app, drive it, tear it down.

    DELIBERATELY NOT COUPLED TO PLAYWRIGHT. The harness's job is boot -> ready ->
    run -> teardown; the `command` is whatever drives the app, and Playwright is
    simply the most likely one. That keeps this kind runnable (and tested) with
    no browser toolchain installed, and keeps a UI stack's choices out of the
    harness. The command must run WITHOUT a model: a check a model has to
    interpret is not a check.

    The app is always torn down, including when the drive command explodes -- a
    leaked server poisons every subsequent check with a port conflict and the
    failure looks like the agent's fault.
    """
    start = check.get("start")
    command = check.get("command")
    if not start:
        return [{"reason": "e2e check names no `start` command for the app under test"}]
    if not command:
        return [{"reason": "e2e check names no `command` to drive the app"}]
    ready_url = check.get("ready_url")
    if not ready_url:
        return [{"reason": "e2e check names no `ready_url`: without one the harness cannot know the "
                          "app is up, and a fixed sleep is a flake generator, not a check"}]

    started = portable_command(start)
    try:
        process = subprocess.Popen(
            started, cwd=workspace, shell=isinstance(started, str),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(workspace)})
    except (FileNotFoundError, OSError) as error:
        return [{"reason": f"the app could not be started: {type(error).__name__}: {error}",
                 "command": str(start)}]
    try:
        timeout = int(check.get("boot_timeout") or E2E_BOOT_TIMEOUT)
        problem = _wait_until_ready(ready_url, time.monotonic() + timeout, process)
        if problem:
            return [{"reason": problem, "command": str(start),
                     "output_tail": _drain(process)[-2000:]}]
        exit_code, stdout, stderr = run(command, workspace, extra_env={"PYTHONPATH": str(workspace)})
        if exit_code != 0:
            return [{"reason": f"the app did not behave as required (exit {exit_code})",
                     "command": str(command),
                     "output_tail": (stdout + "\n" + stderr).strip()[-2000:]}]
        return []
    finally:
        _terminate(process)


def _drain(process: subprocess.Popen) -> str:
    try:
        return process.communicate(timeout=5)[0] or ""
    except (subprocess.TimeoutExpired, ValueError):
        return ""


RELATION_CORPUS_UNSHIPPED = (
    "a derived check of layer relation with a corpus needs relation_oracle, which this awbp release does not "
    "ship (it exists only in an unpromoted candidate package), so the check fails closed rather than passing "
    "vacuously; self-describing pins (oracle_cli derive --relational, or guards) run under either layer")


_QUOTED = re.compile(r"'([^'\r\n]+)'|\"([^\"\r\n]+)\"")
_MODULE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")


def _unquote(text: str) -> str:
    text = text.strip()
    return text[1:-1] if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"" else text


def _command_tokens(command: Any) -> list[str]:
    """The arguments of a capture command, an argv list or one string. A string is split
    twice, POSIX style (quotes, backslash escapes) and Windows style (quotes, backslashes
    kept, as in C:\\path\\capture.py), and both readings are kept: only a token that is a
    real file counts later, so a reading that does not apply finds nothing."""
    if isinstance(command, (list, tuple)):
        return [str(part) for part in command if part is not None]
    text = str(command or "")
    tokens: list[str] = []
    for posix in (True, False):
        try:
            tokens += [_unquote(token) for token in shlex.split(text, posix=posix)]
        except ValueError:          # an unclosed quote: whitespace is the only reading left
            tokens += [_unquote(token) for token in text.split()]
    return tokens


def _capture_candidates(command: Any) -> list[tuple[str, bool]]:
    """(text, is_module) for everything a capture command could name as a file: each
    argument, the value of --flag=value, every quoted string inside an argument (inline
    code such as runpy.run_path('capture.py')), and the module after -m (joined, -mname,
    too). The interpreter placeholder {python} names nothing."""
    tokens = _command_tokens(command)
    rows: list[tuple[str, bool]] = []
    for index, token in enumerate(tokens):
        if not token or token == "{python}":
            continue
        rows.append((token, False))
        if "=" in token:
            rows.append((_unquote(token.split("=", 1)[1]), False))
        rows += [(match.group(1) or match.group(2), False) for match in _QUOTED.finditer(token)]
        if token == "-m" and index + 1 < len(tokens):
            rows.append((tokens[index + 1], True))
        elif token.startswith("-m") and not token.startswith("--") and len(token) > 2:
            rows.append((token[2:], True))
    return rows


def _inside(path: Path, root: Path) -> str | None:
    """`path` relative to `root` as a posix path, or None when it lies outside."""
    try:
        rel = os.path.relpath(path, root)
    except ValueError:              # another drive (Windows)
        return None
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        return None
    return Path(rel).as_posix()


def capture_command_files(command: Any, workspace: Path) -> list[str]:
    """Every existing file inside `workspace` that a derived check's capture command names.

    The capture runs with the workspace as its current directory, so a relative
    argument is read from there. What counts: a script path (relative or absolute,
    quoted, with spaces), a module run with -m (name.py, or a package's __main__.py
    and __init__.py), a file named by --flag=value, and a file named in a quoted
    string inside an argument. Returned as the `files` entry paths the freeze pins:
    workspace-relative posix, or absolute for a path that lies outside the workspace
    but resolves (a link) into it. A file outside the workspace is left out: an agent
    working inside it cannot edit it. So is a folder, a missing file, and anything the
    capture reaches only through its own imports or reads, or through a runner (npm
    run, make): the command does not name it."""
    root = Path(os.path.abspath(workspace))
    found: dict[str, str] = {}
    for text, is_module in _capture_candidates(command):
        if is_module:
            if not _MODULE.fullmatch(text):
                continue
            base = Path(*text.split("."))
            names = [base.with_suffix(".py"), base / "__main__.py", base / "__init__.py"]
        else:
            names = [Path(text)]
        for name in names:
            try:
                lexical = Path(os.path.abspath(name if name.is_absolute() else root / name))
                if not lexical.is_file():
                    continue
                real = lexical.resolve()
            except (OSError, ValueError):
                continue
            rel = _inside(lexical, root)
            if rel is None and _inside(real, root.resolve()) is None:
                continue
            found.setdefault(os.path.normcase(str(lexical)), rel if rel is not None else str(lexical))
    return sorted(found.values())


def _check_derived(check: dict[str, Any], workspace: Path) -> list[dict[str, str]]:
    """Mechanically derived predicates (layer 1: diff projections; layer 2:
    relation pins) as a first-class check kind.

    The pins and corpus are HOST-side files (absolute paths, sha-pinned via the
    check's `files` list like every other frozen artifact): the agent can no
    more weaken a derived predicate than any other harness check. A frozen
    check gets that entry at freeze time (prepare_context._pin_derived_inputs),
    whatever its declaration names, and one more for every existing workspace
    file its capture_command names (capture_command_files, role "capture"): a
    capture kept in the working copy could otherwise be rewritten to print the
    frozen expectations while the pins stay intact. Lazy import, fail closed: a workspace-side
    scaffold copy of this module without the oracle modules must refuse rather
    than vacuously pass.

    Only diff_oracle is imported: it runs self-describing pins (what oracle_cli
    writes, relational predicates included) under either layer, where the layer
    names the provenance, and it runs the diff layer's corpus form. The relation
    layer used to import relation_oracle first, a module no awbp release ships,
    so a relation check with oracle_cli pins failed closed in every task pack
    (issue-awbp-derived-check-fails-in-pack). The pack's modules are computed
    from the imports here (prepare_context.derived_check_modules).
    """
    layer = check.get("layer")
    pins_path, corpus_path = check.get("pins"), check.get("corpus")
    if layer not in ("diff", "relation") or not pins_path:
        return [{"reason": "derived check must name layer (diff|relation) and pins"}]
    try:
        import diff_oracle
    except ImportError as error:
        return [{"reason": f"oracle modules unavailable here; a derived check cannot run and fails "
                           f"closed rather than passing vacuously ({error})"}]
    try:
        pins = load(Path(pins_path))
        if pins.get("capture_command"):
            # Self-describing pins: the file names how to CAPTURE this repo's
            # observable stream (any language, any driver), and the predicates
            # are plain projection expectations evaluated right here. This is
            # what decouples the derived kind from any one fixture's runtime.
            command = [sys.executable if part == "{python}" else part
                       for part in pins["capture_command"]]
            exit_code, stdout, stderr = run(command, workspace)
            if exit_code != 0:
                return [{"reason": f"derived capture command exited {exit_code}: {(stderr or stdout)[-300:]}"}]
            streams = json.loads(stdout)
            outcome = diff_oracle.evaluate(pins["predicates"], streams)
            red = outcome["red_predicate_ids"]
        elif not corpus_path:
            return [{"reason": "derived check must name a corpus, or its pins must carry a capture_command"}]
        elif layer == "diff":
            streams = diff_oracle.capture(workspace, Path(corpus_path))
            outcome = diff_oracle.evaluate(pins["admitted"], streams)
            red = outcome["red_predicate_ids"]
        else:
            return [{"reason": RELATION_CORPUS_UNSHIPPED}]
    except (RuntimeError, KeyError, OSError, json.JSONDecodeError) as error:
        return [{"reason": f"derived-check execution error (fails closed): {type(error).__name__}: {error}"}]
    failures = [{"reason": f"derived predicate violated: {pid}", "predicate": pid} for pid in red]
    failures += [{"reason": f"derived predicate errored: {row}"} for row in outcome.get("errors", [])]
    return failures


def _check_finding(check: dict[str, Any], workspace: Path, resolutions: dict[str, Any]) -> list[dict[str, str]]:
    """A verifier finding stays failing until its resolution re-executes green.

    A resolution must name a command proving the finding is addressed (or an
    explicit owner waiver). Prose alone never resolves a finding: that would
    reintroduce self-attestation through the back door.
    """
    finding_id = str(check.get("id"))
    row = resolutions.get(finding_id)
    if not row:
        return [{"reason": f"unresolved independent-verifier finding: {check.get('claim', finding_id)}"}]
    if str(row.get("waived_by", "")).strip() and str(row.get("reason", "")).strip():
        return []
    command = row.get("command")
    if not command:
        return [{"reason": f"finding resolution has neither a proving command nor an owner waiver: {finding_id}"}]
    exit_code, stdout, stderr = run(command, workspace)
    if exit_code != 0:
        return [{"reason": f"finding resolution command exited {exit_code}: {finding_id}",
                 "output_tail": (stdout + "\n" + stderr).strip()[-2000:]}]
    return []


def _verify_check_files(check: dict[str, Any], workspace: Path) -> list[dict[str, str]]:
    """Pin declared check scripts by sha256: a rewritten script fails closed.

    An entry of role "capture" (a workspace file a derived check's capture command
    names, pinned at freeze time) says so: its change or deletion is tampering with
    what the derived check observes."""
    failures = []
    for row in check.get("files", []):
        declared = Path(str(row.get("path", "")))
        target = declared if declared.is_absolute() else workspace / declared
        capture = row.get("role") == "capture"
        if not target.is_file():
            failures.append({"reason": f"check script missing: {row.get('path')}"
                                       + (" (the capture this derived check runs was deleted after freeze: "
                                          "tampering)" if capture else "")})
        elif sha256_bytes(target) != str(row.get("sha256", "")).upper():
            failures.append({"reason": f"check script was modified after freeze: {row.get('path')}"
                                       + (" (the capture this derived check runs: tampering)" if capture else "")})
    return failures


def run_suite(suite: dict[str, Any], workspace: Path, evidence: dict[str, Any] | None = None,
              baseline_record: dict[str, Any] | None = None, baseline_dir: Path | None = None,
              resolutions: dict[str, Any] | None = None) -> dict[str, Any]:
    workspace = Path(workspace)
    agentic = workspace / ".agentic"
    if baseline_record is None:
        candidate = agentic / "baseline-record.json"
        baseline_record = load(candidate) if candidate.is_file() else None
    if baseline_dir is None:
        name = (baseline_record or {}).get("path")
        candidate_dir = agentic / name if name else agentic / "baseline-workspace"
        baseline_dir = candidate_dir if candidate_dir.is_dir() else None
    evidence_problems: list[str] = []
    if evidence is None:
        candidate = agentic / "evidence.json"
        if candidate.is_file():
            evidence, evidence_problems = load_evidence(candidate)
    else:
        evidence_problems = evidence_shape_problems(evidence)
    if evidence_problems:
        evidence = None
    if resolutions is None:
        candidate = agentic / "finding-resolutions.json"
        resolutions = load(candidate).get("resolutions", {}) if candidate.is_file() else {}

    _purge_bytecode(workspace)
    results = []
    for check in suite.get("checks", []):
        kind = check.get("kind")
        integrity = _verify_check_files(check, workspace)
        if integrity:
            results.append({
                "id": check.get("id"), "kind": kind,
                "authored_by": check.get("authored_by", "harness"),
                "verdict": "FAIL", "failures": integrity,
            })
            continue
        if kind == "acceptance":
            failures = _check_acceptance(check, workspace)
        elif kind == "differential":
            failures = _check_differential(check, workspace, baseline_dir, baseline_record)
        elif kind == "symbol-sweep":
            failures = _check_symbol_sweep(check, workspace, baseline_dir, baseline_record, evidence,
                                           evidence_problems)
        elif kind == "property":
            failures = _check_property(check, workspace)
        elif kind == "e2e":
            failures = _check_e2e(check, workspace)
        elif kind == "derived":
            failures = _check_derived(check, workspace)
        elif kind == "finding":
            failures = _check_finding(check, workspace, resolutions)
        else:
            failures = [{"reason": f"unknown check kind: {kind!r}"}]
        row = {
            "id": check.get("id"),
            "kind": kind,
            "authored_by": check.get("authored_by", "harness"),
            "verdict": "PASS" if not failures else "FAIL",
            "failures": failures,
        }
        # Knowledge attaches to FAILURES, not to the prompt: a failing check
        # carries its harness-authored guidance (conventions excerpt, fix
        # direction) so the loop's feedback teaches exactly what is broken.
        if failures and check.get("guidance"):
            row["guidance"] = check["guidance"]
        results.append(row)
    failing = [row for row in results if row["verdict"] != "PASS"]
    fingerprint = hashlib.sha256(canonical(
        [{"id": row["id"], "failures": [f.get("reason") for f in row["failures"]]} for row in failing]
    ).encode("utf-8")).hexdigest().upper()
    return {
        "schema_version": 1,
        "green": not failing,
        "checks": results,
        "failing_check_ids": [row["id"] for row in failing],
        "failure_fingerprint": fingerprint,
    }


def verify_suite_integrity(suite: dict[str, Any]) -> list[str]:
    """Structural + tamper checks the gate runs before trusting the suite."""
    problems: list[str] = []
    if not isinstance(suite.get("checks"), list) or not suite["checks"]:
        problems.append("check suite is empty")
        return problems
    seen: set[str] = set()
    for row in suite["checks"]:
        check_id = str(row.get("id") or "")
        if not check_id:
            problems.append("a check has no id")
        elif check_id in seen:
            problems.append(f"duplicate check id: {check_id}")
        seen.add(check_id)
    recorded = str(suite.get("harness_freeze_sha256") or "")
    if not recorded:
        problems.append("suite has no harness_freeze_sha256 (harness-authored checks are not frozen)")
    elif harness_freeze_sha256(suite) != recorded:
        problems.append("harness-authored checks or budgets were modified after freeze (digest mismatch)")
    if not any(row.get("authored_by") == "harness" for row in suite["checks"]):
        problems.append("suite contains no harness-authored checks")
    return problems


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    snap = sub.add_parser("baseline", help="snapshot the pre-change workspace")
    snap.add_argument("--workspace", type=Path, required=True)
    snap.add_argument("--output-dir", type=Path, required=True, help=".agentic directory")
    once = sub.add_parser("run", help="run the check suite once")
    once.add_argument("--suite", type=Path, required=True)
    once.add_argument("--workspace", type=Path, required=True)
    once.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "baseline":
        record = snapshot_baseline(args.workspace.resolve(), args.output_dir / "baseline-workspace")
        (args.output_dir / "baseline-record.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"snapshot": record["snapshot"], "files": len(record["inventory"])}, indent=2))
        return
    suite = load(args.suite)
    problems = verify_suite_integrity(suite)
    if problems:
        print(json.dumps({"green": False, "integrity_failures": problems}, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    report = run_suite(suite, args.workspace.resolve())
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if report["green"] else 1)


if __name__ == "__main__":
    main()
