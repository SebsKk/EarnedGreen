#!/usr/bin/env python3
"""Fail-closed task completion gate using objective and evidence ledgers.

The gate does not trust recorded outcomes. It:
  * rejects an empty or schema-invalid objective ledger;
  * verifies the ledger's ``task_sha256`` against the real task file;
  * requires every ``verification_runs`` entry and every ``test``/``migration``
    evidence item to name a command AND record ``exit_code == 0``;
  * actually re-executes each recorded command via subprocess and compares the
    observed exit code (and, when recorded, an output hash) against the claim;
  * when the verification-loop capability is active, verifies the frozen check
    suite's integrity and RE-RUNS the whole independent suite itself - a green
    loop report written by the agent is never evidence, only the re-execution;
  * holds the suite's freeze and re-freeze chain to the anchor `awbp task`
    wrote outside the workspace, and prints a WARNING when there is none;
  * fails every ledger requirement nothing proves: no admitted check covers it
    and no evidence row does (Core objective-integrity; see _requirement_proof);
  * measures the change against the baseline snapshot (result `change`) and
    reports the necessity probe's verdict on it (result `necessity`): an empty
    change, a missing or stale probe and NOT EARNED are named warnings, never
    a silent PASS;
  * scans the files the change adds or modifies and the run's records in
    .agentic for secret shaped values (result `secret_scan`): a match fails as
    secret-in-change, naming path, line, pattern and a masked fingerprint, never
    the value; .agentic/secret-allowlist.json can allow a known fake, with a reason.
    The patterns are the one list in awbp/secret-patterns.json, read through
    secret_scan.py beside this gate; without them the gate fails as
    secret-scan-unavailable rather than scan with a guessed list. In the same walk
    the changed files are scanned for personal data (result `personal_data`): a
    checksum valid PESEL, IBAN or codice fiscale, or a real domain email, in test
    data fails as personal-data-in-change; any other shape is a warning;
  * runs each new or changed test file on a copy of the code before the change
    (result `new_tests_red`): green there fails as new-test-green-on-old-code when
    a requirement's proof cites the test, and is a warning otherwise; a test that
    could not run is a warning and never counts as red;
  * reads the review record (.agentic/review/record.json, written by review.py beside
    this gate; result `review_record`): a missing record for a non empty change, a
    record for another diff hash (also after a rebind, until a fresh review covers
    the files changed since), an unreadable record and a kept P0 or P1 finding
    not addressed are named warnings, never failures (owner ruling O5);
  * parses each changed production file and reads what the change adds for client
    facts (client_identifiers.py beside this gate; result `client_identifiers`):
    a value from the repository's client inventory, alone or as the operand of a
    branch, fails as client-identifier-in-change;
    a UUID literal or a listed value in a comment warns as client-identifier-shape;
    a changed file with no parser is client-identifier-not-read and an empty,
    unsourced or stale inventory is client-identifier-inventory, both warnings;
    no client inventory at all is a NOTE line and the section's notes, every run;
  * looks up each package the change adds to requirements*.txt, pyproject.toml or
    package.json in its public registry (dependency_names.py beside this gate;
    result `dependency_names`): a package the registry does not have fails as
    dependency-not-in-registry (a name whose source moves to the registry counts as
    added); a package first published under 7 days ago and a name one or two edits
    from a measured popular package or an existing dependency are
    dependency-name-warning; a registry that could not be asked (offline,
    --no-reexecute, the lookup cap, a failed uv source lookup) and a manifest that
    could not be read are dependency-not-checked, a warning and never a pass.
Any missing, mismatched, or failing re-execution turns the verdict into FAIL.

Requirements are CAPABILITY-driven (evidence.capabilities), not mode-rank
driven: the mode string is informational.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

HERE = Path(__file__).resolve().parent
REEXEC_TIMEOUT = 120
_RUN_KINDS = {"test", "migration"}
LEDGER_SCHEMA = "objective-ledger.schema.json"


def _harness_checks():
    """harness_checks from beside this gate (awbp/, or the task pack's copy), or None.

    The gate takes the python3 rule (portable_command) and the change measurement
    from it rather than keeping copies of its own."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        import harness_checks
    except ImportError:
        return None
    return harness_checks


def _portable_command(command: Any) -> Any:
    """harness_checks.portable_command: `python3` evidence recorded inside Linux still
    re-runs on a Windows host, where only the pinned interpreter may exist.

    A task pack with no harness_checks.py beside the gate runs the command as
    written, and validate() says so in a `gate-tooling` warning."""
    module = _harness_checks()
    if module is None or not hasattr(module, "portable_command"):
        return command
    return module.portable_command(command)


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    """Digest raw bytes (used for protected-file baselines)."""
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def task_text_sha256(path: Path) -> str:
    """Digest the decoded task text the same way objective_compiler does."""
    return hashlib.sha256(path.read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest().upper()


def _facts_summary(workspace: Path) -> dict[str, Any] | None:
    """The repo's paid-for knowledge, surfaced on every completion without being asked.

    The store's weak point is the fact only an agent's insight can produce: no
    hook can force "I just realised X" into existence. What CAN be automatic is
    the reminder at the moment it matters - completion - of what the store holds,
    what gaps are open, and how often this repo's knowledge has been re-paid for.
    """
    store_path = workspace / ".agentic" / "facts.jsonl"
    if not store_path.exists():
        return None
    try:
        import facts_store
        report = facts_store.FactsStore(store_path).report()
        return {"facts": report["facts"], "open_gaps": report["open_gaps"],
                "advisory_unconsumed": report["advisory_unconsumed"],
                "rediscoveries_total": report["rediscoveries_total"]}
    except (ImportError, OSError, ValueError) as error:
        return {"unavailable": f"{type(error).__name__}: {error}"}


def find_ledger_schema() -> dict[str, Any] | None:
    """The objective-ledger schema shipped WITH this gate: awbp/schemas/ beside the live
    gate, or a copy beside a task pack's gate. None means the minimal built-in check.

    Only beside the gate. The lookup used to walk up from here into any ancestor's
    schemas/ folder, so a task pack's gate validated the ledger against whatever
    schema happened to sit above the repository (a leftover of the old
    candidate-package layout)."""
    for candidate in (HERE / "schemas" / LEDGER_SCHEMA, HERE / LEDGER_SCHEMA):
        if candidate.is_file():
            return json.loads(candidate.read_text(encoding="utf-8-sig"))
    return None
_JSON_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
}


def _schema_errors(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Minimal JSON-Schema subset validator (type/required/const/enum/pattern/minimum/items/properties)."""
    errors: list[str] = []
    expected = schema.get("type")
    if expected:
        if expected == "integer" and isinstance(instance, bool):
            errors.append(f"{path}: expected integer, got boolean")
        elif not isinstance(instance, _JSON_TYPES[expected]) or (expected == "number" and isinstance(instance, bool)):
            errors.append(f"{path}: expected {expected}")
            return errors
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in {schema['enum']}")
    if "pattern" in schema and isinstance(instance, str) and not re.search(schema["pattern"], instance):
        errors.append(f"{path}: does not match {schema['pattern']}")
    if "minimum" in schema and isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}.{key}: required property missing")
        for key, subschema in schema.get("properties", {}).items():
            if key in instance:
                errors.extend(_schema_errors(instance[key], subschema, f"{path}.{key}"))
    if isinstance(instance, list) and "items" in schema:
        for index, element in enumerate(instance):
            errors.extend(_schema_errors(element, schema["items"], f"{path}[{index}]"))
    return errors


def _reexecute(command: Any, workspace: Path, cache: dict[Any, tuple]) -> tuple[int | None, str | None, str | None]:
    """Run a recorded command in the workspace. Returns (exit_code, output_sha256, error)."""
    key = tuple(command) if isinstance(command, list) else command
    if key in cache:
        return cache[key]
    executable_command = _portable_command(command)
    try:
        if isinstance(executable_command, list):
            completed = subprocess.run(executable_command, cwd=workspace, text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=REEXEC_TIMEOUT)
        else:
            completed = subprocess.run(executable_command, cwd=workspace, shell=True, text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=REEXEC_TIMEOUT)
        digest = hashlib.sha256(((completed.stdout or "") + (completed.stderr or "")).encode("utf-8", "replace")).hexdigest().upper()
        result = (completed.returncode, digest, None)
    except subprocess.TimeoutExpired:
        result = (None, None, f"timed out after {REEXEC_TIMEOUT}s")
    except FileNotFoundError as exc:
        result = (None, None, f"command not found: {exc}")
    except OSError as exc:
        result = (None, None, f"{type(exc).__name__}: {exc}")
    cache[key] = result
    return result


def _verify_command_entry(entry: dict[str, Any], scope_id: str, workspace: Path, cache: dict[Any, tuple],
                          failures: list[dict[str, str]], reexecute: bool) -> None:
    command = entry.get("command")
    if not command:
        failures.append({"id": scope_id, "reason": "evidence/verification entry names no re-executable command"})
        return
    if "exit_code" not in entry:
        failures.append({"id": scope_id, "reason": f"recorded run omits exit_code: {command}"})
        return
    if entry["exit_code"] != 0:
        failures.append({"id": scope_id, "reason": f"recorded exit_code {entry['exit_code']} != 0: {command}"})
        return
    if not reexecute:
        return
    actual_exit, actual_hash, error = _reexecute(command, workspace, cache)
    if error is not None:
        failures.append({"id": scope_id, "reason": f"re-execution error for '{command}': {error}"})
        return
    if actual_exit != 0:
        failures.append({"id": scope_id, "reason": f"re-execution failed (observed exit {actual_exit}): {command}"})
        return
    if actual_exit != entry["exit_code"]:
        failures.append({"id": scope_id, "reason": f"re-execution exit {actual_exit} != recorded {entry['exit_code']}: {command}"})
        return
    recorded_hash = entry.get("output_sha256")
    if recorded_hash and str(recorded_hash).upper() != actual_hash:
        failures.append({"id": scope_id, "reason": f"re-execution output hash mismatch: {command}"})


def _spec_first_checks(spec: dict[str, Any], spec_freeze: dict[str, Any] | None,
                       evidence: dict[str, Any], workspace: Path, resolved_task: Path | None,
                       failures: list[dict[str, str]], cache: dict[Any, tuple], reexecute: bool) -> None:
    """Spec-first completion controls: validated spec, intact ledger freeze
    (anti-scope-shrink), and re-executed acceptance tests."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        import spec_synthesis
    except ImportError:
        failures.append({"id": "spec-synthesis", "reason": "spec.json present but the spec_synthesis module is unavailable to the gate"})
        return
    task_text = resolved_task.read_text(encoding="utf-8-sig") if resolved_task and resolved_task.is_file() else None
    outcome = spec_synthesis.validate_spec(spec, Path(workspace), task_text)
    for failure in outcome["failures"]:
        failures.append({"id": f"spec:{failure['id']}", "reason": failure["reason"]})

    # (b) Ledger freeze: recompute the freeze hash and compare against the record
    # made at spec time. Any removal, rewrite or downgrade of a frozen requirement
    # without an explicit owner_scope_change entry fails; additions are allowed.
    if spec_freeze is None:
        failures.append({"id": "spec-freeze", "reason": "no spec-freeze record: the frozen ledger was never recorded (run spec_synthesis validate --freeze)"})
    else:
        recorded = str(spec_freeze.get("spec_sha256") or "")
        if spec_synthesis.spec_freeze_sha256(spec) != recorded:
            # The hash may legitimately differ on additions; the row-level check
            # below is authoritative for shrink/downgrade.
            for violation in spec_synthesis.freeze_violations(spec, spec_freeze):
                failures.append({"id": "spec-freeze", "reason": violation})
        frozen_ids = {row.get("id") for row in spec_freeze.get("requirements", [])}
        approved = {
            row.get("requirement_id")
            for row in spec.get("frozen_ledger", {}).get("owner_scope_changes", [])
            if str(row.get("approved_by", "")).strip() and str(row.get("reason", "")).strip()
        }
        for row in evidence.get("requirements", []):
            requirement_id = row.get("requirement_id")
            if requirement_id in frozen_ids and row.get("status") in {"not_applicable", "rejected"} and requirement_id not in approved:
                failures.append({"id": requirement_id, "reason": f"frozen requirement downgraded to {row.get('status')!r} in evidence without an owner_scope_change entry"})

    # (c) Every acceptance test is re-executed by the gate and must pass.
    for test in spec.get("acceptance_tests", []):
        entry = {"command": test.get("command"), "exit_code": 0}
        _verify_command_entry(entry, f"acceptance:{test.get('id', '<missing-id>')}", Path(workspace), cache, failures, reexecute)


# ── the gate, one function per capability block ───────────────────────────────
#
# validate() below only calls these in order and concatenates what they return.
# Each block returns its own failures (and, where it has any, warnings and the
# section it adds to the result). The order of the calls is the order failures
# are reported in, so it is part of the output and must not be shuffled.

Finding = dict[str, str]


def _ledger_structure(ledger: dict[str, Any], schema: dict[str, Any] | None) -> list[Finding]:
    """(d) Ledger must be non-empty and structurally valid before anything is trusted."""
    failures: list[Finding] = []
    schema = schema if schema is not None else find_ledger_schema()
    if schema is not None:
        for error in _schema_errors(ledger, schema):
            failures.append({"id": "ledger-schema", "reason": error})
    else:
        if ledger.get("schema_version") != 2 or not isinstance(ledger.get("task_sha256"), str):
            failures.append({"id": "ledger-schema", "reason": "ledger missing schema_version==2 or task_sha256"})
    if not ledger.get("requirements"):
        failures.append({"id": "ledger-requirements", "reason": "objective ledger has no requirements"})
    return failures


def _shown_path(path: Path, workspace: Path) -> str:
    """A path for a message with no machine in it: relative to the workspace when inside it,
    otherwise in portable form (portable.portable_text: <temp>, ~), or its name alone."""
    try:
        return Path(path).resolve().relative_to(Path(workspace).resolve()).as_posix()
    except (ValueError, OSError):
        pass
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        from portable import portable_text
        return portable_text(str(path))
    except ImportError:
        return Path(path).name


def _task_hash(ledger: dict[str, Any], workspace: Path,
               task_path: Path | None) -> tuple[list[Finding], list[Finding], Path | None]:
    """(e) Verify the ledger's task_sha256 against the real task file.

    Returns (failures, warnings, the task file it resolved or None)."""
    failures: list[Finding] = []
    warnings: list[Finding] = []
    resolved_task: Path | None = None
    if task_path is not None:
        resolved_task = Path(task_path)
    elif ledger.get("source"):
        candidate = Path(ledger["source"])
        probes = [candidate, workspace / candidate]
        # Split the way the path was written: a Windows path read on Linux is one part.
        source = str(ledger["source"])
        parts = (PureWindowsPath(source) if "\\" in source or re.match(r"^[A-Za-z]:", source)
                 else PurePosixPath(source)).parts
        if ".agentic" in parts:
            # The task file awbp task wrote into .agentic: this workspace's own copy, never the
            # folder it was first written in (a copied workspace read the original's).
            at = len(parts) - 1 - parts[::-1].index(".agentic")
            probes.insert(0, workspace / Path(*parts[at:]))
        for probe in probes:
            if probe.is_file():
                resolved_task = probe
                break
    declared_sha = ledger.get("task_sha256")
    if resolved_task and resolved_task.is_file():
        actual_sha = task_text_sha256(resolved_task)
        if declared_sha and actual_sha != declared_sha:
            failures.append({"id": "task-sha256", "reason": f"ledger task_sha256 does not match "
                             f"{_shown_path(resolved_task, workspace)}"})
    elif task_path is not None:
        failures.append({"id": "task-sha256", "reason": f"task file not found for verification: "
                         f"{_shown_path(Path(task_path), workspace)}"})
    else:
        warnings.append({"id": "task-sha256", "reason": "task file not resolvable; sha256 not independently verified"})
    return failures, warnings, resolved_task


def _requirement_row(req: dict[str, Any], row: dict[str, Any] | None, workspace: Path,
                     cache: dict[Any, tuple], reexecute: bool) -> list[Finding]:
    """One requirement's agent-recorded evidence row: verified with evidence the gate
    can re-run, or not_applicable with a reason."""
    failures: list[Finding] = []
    if not row:
        failures.append({"id": req["id"], "reason": "missing evidence row; record it: "
                         + _awbp_hint("evidence", "requirement", str(req["id"]), "--command", "<command>")})
        return failures
    status = row.get("status")
    if status == "not_applicable":
        if not str(row.get("reason", "")).strip():
            failures.append({"id": req["id"], "reason": "not_applicable without reason; record it: "
                             + _awbp_hint("evidence", "requirement", str(req["id"]), "--not-applicable", "<why>")})
        return failures
    if status != "verified":
        failures.append({"id": req["id"], "reason": f"status is {status or 'missing'}, not verified; record it: "
                         + _awbp_hint("evidence", "requirement", str(req["id"]), "--command", "<command>")
                         + " (or --not-applicable \"<why>\")"})
        return failures
    items = row.get("evidence", [])
    if not items:
        failures.append({"id": req["id"], "reason": "verified without evidence"})
        return failures
    observed_kinds = set()
    for item in items:
        kind = item.get("kind")
        observed_kinds.add(kind)
        if "exit_code" in item and item["exit_code"] != 0:
            failures.append({"id": req["id"], "reason": f"evidence command failed: {item.get('command','unknown')}"})
        # (c) test/migration evidence must name a command the gate re-executes.
        if kind in _RUN_KINDS:
            _verify_command_entry(item, req["id"], workspace, cache, failures, reexecute)
        if item.get("path"):
            target = (workspace / item["path"]).resolve()
            try:
                target.relative_to(workspace.resolve())
            except ValueError:
                failures.append({"id": req["id"], "reason": f"evidence path escapes workspace: {item['path']}"})
                continue
            if not target.exists():
                failures.append({"id": req["id"], "reason": f"evidence path missing: {item['path']}"})
    required = set(req.get("evidence_required", [])) - {"behavior"}
    missing = sorted(required - observed_kinds)
    if missing:
        failures.append({"id": req["id"], "reason": "missing evidence kinds: " + ", ".join(missing) + "; record each: "
                         + "; ".join(_awbp_hint("evidence", "requirement", str(req["id"]), "--kind", kind,
                                                *(("--command", "<command>") if kind in _RUN_KINDS
                                                  else ("--path", "<file>"))) for kind in missing)})
    return failures


def _requirement_evidence(ledger: dict[str, Any], evidence: dict[str, Any], workspace: Path,
                          cache: dict[Any, tuple], reexecute: bool, lean: bool) -> list[Finding]:
    """Agent-recorded evidence rows, one per ledger requirement.

    LEAN evidence (schema 4.1): the harness re-executes the frozen check
    suite itself, so per-requirement agent evidence rows, verification_runs
    and the completion claim are NOT demanded - transcribing what the
    harness already executed would be bureaucracy, not verification. The
    gate instead records its own re-run as the evidence (harness_evidence
    in the result). Agent-owned duties remain: material ambiguities and
    consumer inspections.
    """
    failures: list[Finding] = []
    evidence_rows = {row.get("requirement_id"): row for row in evidence.get("requirements", [])}
    for req in [] if lean else ledger.get("requirements", []):
        failures += _requirement_row(req, evidence_rows.get(req["id"]), workspace, cache, reexecute)
    return failures


def _ambiguities(ledger: dict[str, Any], evidence: dict[str, Any]) -> list[Finding]:
    """Every material ambiguity carries a resolution and the authority for it."""
    failures: list[Finding] = []
    resolutions = {row.get("ambiguity_id"): row for row in evidence.get("ambiguity_resolutions", [])}
    for ambiguity in ledger.get("ambiguities", []):
        if not ambiguity.get("material"):
            continue
        resolution = resolutions.get(ambiguity["id"])
        if not resolution or not str(resolution.get("resolution", "")).strip() or not str(resolution.get("authority", "")).strip():
            failures.append({"id": ambiguity["id"], "reason": "material ambiguity lacks an authoritative resolution; "
                             "record it: " + _awbp_hint("evidence", "ambiguity", str(ambiguity["id"]), "--resolution",
                                                        "<what was decided>", "--authority", "<who decided it>")})
    return failures


def _verification_runs(evidence: dict[str, Any], workspace: Path, cache: dict[Any, tuple],
                       reexecute: bool, lean: bool) -> list[Finding]:
    """(b) Every recorded verification run must claim success and re-execute successfully.
    No run is demanded here (keep review 2026-10-03, command:evidence): an agent does not
    transcribe results by hand. A task without harness evidence (lite) is proven row by row
    (_requirement_evidence: every ledger requirement, and the ledger is never empty, needs a
    row whose command the gate re-runs, or a reason it does not apply). The one demand left
    is the fallback that never accepts nothing: a harness-evidence suite with no executable
    check (_lean_runs_missing). `lean` is kept for the callers."""
    failures: list[Finding] = []
    runs = evidence.get("verification_runs", [])
    for run in runs:
        _verify_command_entry(run, "verification-runs", workspace, cache, failures, reexecute)
    return failures


def _error_text(error: Exception) -> str:
    """An error for a message: an OSError as its type and reason only (its text can carry an
    absolute path); anything else (a JSON error) as its own text."""
    if isinstance(error, OSError):
        return f"{type(error).__name__}: {error.strerror or 'cannot be read'}"
    return str(error)


def _kind(value: Any) -> str:
    """A value's type in JSON's words, for a message about a malformed file."""
    return {dict: "object", list: "list", str: "string", int: "number", float: "number", bool: "true/false",
            type(None): "null"}.get(type(value), type(value).__name__)


_PROTECTED_ROW = '{"path": "<file>", "sha256": "<digest>"}'


def _protected_files(baseline: Any, workspace: Path) -> list[Finding]:
    """Files baseline.json pinned at task time (the task text, the files in the test folders)
    are unchanged. A malformed baseline.json is a FAIL naming the malformation, never a traceback."""
    failures: list[Finding] = []
    if baseline is None:
        return failures
    if not isinstance(baseline, dict):
        return [{"id": "protected-files", "reason": f".agentic/baseline.json must be one JSON object {{...}}, not a "
                 f"{_kind(baseline)}, so the protected files cannot be checked"}]
    rows = baseline.get("protected_files", [])
    if not isinstance(rows, list):
        return [{"id": "protected-files", "reason": f".agentic/baseline.json protected_files must be a list of objects "
                 f"like {_PROTECTED_ROW}, not a {_kind(rows)}, so the protected files cannot be checked"}]
    for index, protected in enumerate(rows):
        if not (isinstance(protected, dict) and isinstance(protected.get("path"), str)
                and isinstance(protected.get("sha256"), str)):
            failures.append({"id": "protected-files", "reason": f".agentic/baseline.json protected_files[{index}] must "
                             f"be an object like {_PROTECTED_ROW}, not {json.dumps(protected)[:80]}"})
            continue
        target = workspace / protected["path"]
        if not target.is_file() or sha256(target) != protected["sha256"].upper():
            failures.append({"id": "protected-files", "reason": f"protected file changed: {protected['path']}"})
    return failures


def _anchor_record(harness_checks: Any, workspace: Path) -> dict[str, Any] | None:
    """This workspace's current external anchor record, read by the gate itself; None when
    there is none, it cannot be read, or the pack's harness_checks cannot locate it."""
    if harness_checks is None or not hasattr(harness_checks, "anchor_path"):
        return None
    try:
        path = harness_checks.anchor_path(workspace)
        record = load(path) if path.is_file() else None
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def _protected_anchor(baseline: Any, workspace: Path,
                      baseline_problems: list[str] | None = None) -> tuple[list[Finding], list[Finding]]:
    """(failures, warnings) from the external anchor's protected files.

    baseline.json lives in the workspace; the external anchor (harness tasks) pins the
    protected files themselves, so an edited protected file, a rewritten pinned sha256 or a
    deleted baseline.json fails, naming the path. The anchor is unauthenticated, and the
    gate's own code lives in .agentic: harness_checks states what this cannot stop. A
    version 2 anchor that the pack's harness_checks cannot verify is a FAIL (renaming the
    verifier in the .agentic copy must not turn the check off); a version 1 record pins
    nothing and gets a WARNING when this pack writes version 2 records. Test files that
    changed without a commit since the previous task pinned them are a WARNING for a
    reviewer in every mode, never a FAIL. When loading baseline.json already failed
    (`baseline_problems`), its missing-baseline reason is not repeated."""
    harness_checks = _harness_checks()
    record = _anchor_record(harness_checks, workspace)
    failures: list[Finding] = []
    warnings: list[Finding] = []
    if harness_checks is not None and hasattr(harness_checks, "verify_protected_anchor"):
        missing = getattr(harness_checks, "BASELINE_MISSING", ".agentic/baseline.json is missing")
        failures += [{"id": "protected-files", "reason": problem}
                     for problem in harness_checks.verify_protected_anchor(baseline, workspace)
                     if not (baseline_problems and problem.startswith(missing))]
    elif record is not None and record.get("schema_version") not in (None, 1):
        failures.append({"id": "protected-files", "reason": (
            f"the pack's harness_checks cannot verify the anchored protected files: it has no "
            f"verify_protected_anchor, and the external anchor (schema_version {record.get('schema_version')}) "
            "pins them. Restore .agentic/harness_checks.py (awbp task writes it)")})
    if (record is not None and record.get("schema_version") in (None, 1)
            and "protected_files" not in record and "protected_sha256" not in record
            and getattr(harness_checks, "ANCHOR_SCHEMA", 1) >= 2):
        warnings.append(_warn("protected-files-anchor", (
            "the external anchor pins no protected files (schema_version 1), although this pack writes "
            "schema_version 2 records: it was written by an older awbp or edited, so the protected files "
            "were checked only against .agentic/baseline.json")))
    carried = (record or {}).get("changed_since_previous_pin")
    rows = [row for row in (carried if isinstance(carried, list) else []) if isinstance(row, dict)]
    known = [row for row in rows if row.get("commit_state") != "unknown"]
    for row in known[:NAMED_AT_MOST]:
        now = row.get("now")
        done = ("this task pinned it as it is now, so a reviewer should check it. To clear this, " + CARRY_ADVICE
                if row.get("pinned_now", True) else "this task no longer protects it, so a reviewer should check it")
        warnings.append(_warn("protected-files-carried", (
            f"{row.get('path')} changed after the previous awbp task pinned it and is not committed "
            f"({'now deleted' if now is None else 'sha256 ' + str(row.get('previous_sha256'))[:12] + ' then, ' + str(now)[:12] + ' now'}); "
            + done)))
    if len(known) > NAMED_AT_MOST:
        warnings.append(_warn("protected-files-carried", (
            f"and {len(known) - NAMED_AT_MOST} more test files changed after the previous awbp task pinned them "
            "and are not committed (the external anchor's changed_since_previous_pin lists every one)")))
    unknown = [row for row in rows if row.get("commit_state") == "unknown"]
    for repinned, rows_here in ((True, [row for row in unknown if row.get("pinned_now", True)]),
                                (False, [row for row in unknown if not row.get("pinned_now", True)])):
        if not rows_here:
            continue
        done = ("this task pinned them as they are now" if repinned else "this task no longer protects them")
        warnings.append(_warn("protected-files-carried", (
            f"the commit state could not be read when this task started ({rows_here[0].get('commit_state_reason')}); "
            f"these test files changed after the previous awbp task pinned them, and {done}, so a reviewer should "
            f"check them: {_named([str(row.get('path')) for row in rows_here])}. "
            + ("Without git this cannot clear: restore each file to what the earlier task pinned, or put the "
               "workspace under git and commit the change, then finish this task and start it again" if repinned
               else "Without git: restore it from your copy, or rerun the task if the change is intended"))))
    dropped = (record or {}).get("no_longer_protected")
    dropped = [str(path) for path in (dropped if isinstance(dropped, list) else [])]
    if dropped:
        warnings.append(_warn("protected-files-dropped", (
            "the previous awbp task pinned these test files and this task no longer protects them (the test "
            "folder in .agentic/project.json changed, or the file is no longer tracked or no longer counts as "
            f"test code): {_named(dropped)}. "
            "A reviewer should check why")))
    return failures, warnings


CARRY_ADVICE = ("finish this task (awbp task --finish), restore the file or have a person commit the change, "
                "then start the task again (awbp task)")
NAMED_AT_MOST = 20


def _named(paths: list[str]) -> str:
    """At most NAMED_AT_MOST paths, then "and N more"."""
    shown = ", ".join(paths[:NAMED_AT_MOST])
    return shown + (f" and {len(paths) - NAMED_AT_MOST} more" if len(paths) > NAMED_AT_MOST else "")


def _anchored_profile(evidence: dict[str, Any], workspace: Path) -> list[Finding]:
    """evidence.json's mode and capabilities equal the ones the external anchor pinned at task
    time. The gate takes its requirements from those capabilities (the check suite, the
    human approval, the independent verifier), and evidence.json lives in the workspace,
    so removing one there used to switch that requirement off with no finding."""
    record = _anchor_record(_harness_checks(), workspace)
    if record is None or "capabilities" not in record:
        return []     # no anchor (_unanchored_task warns), or a record from before this pin
    anchored = record.get("capabilities")
    if not isinstance(anchored, list):
        return [{"id": "evidence-capabilities", "reason": "the external anchor's capabilities list is malformed, "
                 "so .agentic/evidence.json's capabilities cannot be verified"}]
    recorded = evidence.get("capabilities") or []
    removed = sorted(set(map(str, anchored)) - set(map(str, recorded)))
    added = sorted(set(map(str, recorded)) - set(map(str, anchored)))
    failures: list[Finding] = []
    if removed or added:
        parts = ([f"removed {', '.join(removed)}"] if removed else []) + ([f"added {', '.join(added)}"] if added else [])
        failures.append({"id": "evidence-capabilities", "reason": (
            ".agentic/evidence.json's capabilities differ from the ones the external anchor pinned at task time: "
            + "; ".join(parts) + ". The gate's requirements come from them; restore the list awbp task wrote")})
    if "mode" in record and evidence.get("mode") != record.get("mode"):
        failures.append({"id": "evidence-capabilities", "reason": (
            f".agentic/evidence.json's mode is {evidence.get('mode')!r}, but the external anchor pinned "
            f"{record.get('mode')!r} at task time; restore the mode awbp task wrote")})
    return failures


def _unanchored_task(workspace: Path, freeze_anchor: dict[str, Any] | None) -> list[Finding]:
    """One WARNING when this pack is a harness task (it has a frozen check suite) but no
    external anchor record can be read for this folder, and the check suite's own
    check-suite-anchor warning did not already say so (evidence.json no longer lists the
    check suite). A copied or moved workspace, or a gate run under another home folder, has
    no anchor, and removing verification-loop from evidence.json used to silence every
    warning about that."""
    if (freeze_anchor or {}).get("status") == "missing":
        return []
    harness_checks = _harness_checks()
    if harness_checks is None or not hasattr(harness_checks, "anchor_path"):
        return []
    enforcement = HERE / "enforcement.json"
    try:
        frozen = (HERE / "check-suite.json").is_file() or (
            enforcement.is_file() and bool(load(enforcement).get("check_suite_freeze_sha256")))
    except (OSError, ValueError, AttributeError):
        frozen = True
    if not frozen or _anchor_record(harness_checks, workspace) is not None:
        return []
    return [_warn("external-anchor", (
        f"no readable external anchor for this folder at {harness_checks.anchor_display(harness_checks.anchor_path(workspace))}, "
        "so evidence.json's mode and capabilities, the check suite and the protected files were checked only "
        "against the copies inside the workspace (a workspace in a new folder, or a gate run under another "
        "home folder, has no anchor)"))]


def _unprotected_files(baseline: Any) -> list[Finding]:
    """One WARNING when baseline.json records files in the test folders that are not protected
    (awbp task said so on its own output; a reviewer reading the gate result sees it here)."""
    unprotected = baseline.get("unprotected") if isinstance(baseline, dict) else None
    if not isinstance(unprotected, dict):
        return []
    words = {"untracked": ("test file not tracked by git", "test files not tracked by git"),
             "ignored": ("file git ignores", "files git ignores"),
             "data": ("data file (fixtures, golden files, reports, outputs)",
                      "data files (fixtures, golden files, reports, outputs)")}
    parts = []
    for kind, (one, many) in words.items():
        row = unprotected.get(kind)
        if isinstance(row, dict) and isinstance(row.get("count"), int) and row["count"] > 0:
            paths = [str(path) for path in (row.get("paths") or [])][:NAMED_AT_MOST] if kind == "untracked" else []
            more = row["count"] - len(paths)
            listed = f" ({', '.join(paths)}{f' and {more} more' if more > 0 else ''})" if paths else ""
            parts.append(f"{row['count']} {one if row['count'] == 1 else many}{listed}")
    if not parts:
        return []
    return [_warn("protected-files-unprotected", "not protected in the test folders: " + "; ".join(parts))]


def _warn(finding_id: str, reason: str) -> Finding:
    """A warning finding, printed as its own WARNING line on stderr too."""
    reason = redact_secrets(reason)
    print(f"WARNING: {reason}", file=sys.stderr, flush=True)
    return {"id": finding_id, "reason": reason}


def _unanchored_protected(baseline: Any, freeze_anchor: dict[str, Any] | None) -> list[Finding]:
    """With no external anchor, name the protected files that were checked only against
    the copy inside the workspace (a harness task with a frozen suite; the suite's own
    check-suite-anchor warning says the same about the freeze)."""
    if (freeze_anchor or {}).get("status") != "missing" or not isinstance(baseline, dict):
        return []
    rows = baseline.get("protected_files")
    paths = [str(row.get("path")) for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict)]
    if not paths:
        return []
    named = ", ".join(paths[:10]) + (f" and {len(paths) - 10} more" if len(paths) > 10 else "")
    notice = (f"WARNING: no external anchor, so baseline.json's protected files ({named}) were checked only "
              "against the copy inside the workspace, .agentic/baseline.json, which cannot catch a protected file "
              "edited together with its pinned sha256 there")
    print(notice, file=sys.stderr, flush=True)
    return [{"id": "protected-files-anchor", "reason": notice}]


def _lean_runs_missing(evidence: dict[str, Any], check_suite: dict[str, Any]) -> list[Finding]:
    """Lean evidence stands on the suite; a suite with nothing executable proves nothing, so
    the classic requirement returns: at least one recorded verification run."""
    executable_kinds = {"acceptance", "differential", "property", "finding"}
    if any(row.get("kind") in executable_kinds for row in check_suite.get("checks", [])):
        return []
    if evidence.get("verification_runs"):
        return []
    return [{"id": "verification-runs", "reason": "lean evidence requires an executable check in the suite or at least "
             "one recorded verification command; record one: "
             + _awbp_hint("evidence", "run", "--command", "<the command that verifies the change>")}]


def recorded_evidence_findings(ledger: dict[str, Any], evidence: dict[str, Any], workspace: Path,
                               check_suite: dict[str, Any] | None, gate_dir: Path | None = None) -> list[Finding]:
    """What the gate would fail on in the evidence the agent records (a requirement row or
    proof, an ambiguity resolution, a verification run, the human scope approval, the
    independent verifier's result), from the gate's own rules and without re-running any
    command. `awbp evidence done` refuses on exactly these (owner request E1). `gate_dir` is the
    workspace's .agentic folder, where the gate reads verifier-findings.json; a caller that imports
    this module from the checkout passes it, since HERE is then the checkout, not the workspace."""
    capabilities = set(evidence.get("capabilities") or [])
    lean = "harness-evidence" in capabilities
    cache: dict[Any, tuple] = {}
    failures: list[Finding] = []
    failures += _requirement_evidence(ledger, evidence, workspace, cache, False, lean)
    failures += _ambiguities(ledger, evidence)
    failures += _verification_runs(evidence, workspace, cache, False, lean)
    if lean and "verification-loop" in capabilities and check_suite:
        failures += _lean_runs_missing(evidence, check_suite)
    failures += _scope_approval(capabilities, evidence)
    failures += _independent_verifier(capabilities, evidence, check_suite, gate_dir or HERE)
    _, coverage = _coverage(ledger, check_suite)
    found, _ = _requirement_proof(ledger, evidence, coverage, workspace, cache, False, lean, check_suite)
    return failures + found


def _completion_claim(evidence: dict[str, Any], lean: bool) -> list[Finding]:
    """The completion claim is no longer demanded (keep review 2026-10-03, command:evidence):
    the gate's own findings are the claim. `awbp evidence done` still records one, and still
    refuses while recorded_evidence_findings finds something, as a check before the gate."""
    return []


def _verification_loop(capabilities: set[str], lean: bool, evidence: dict[str, Any],
                       check_suite: dict[str, Any] | None, workspace: Path, reexecute: bool,
                       earlier_failures: list[Finding]) -> dict[str, Any]:
    """Verification loop (forcing functions): the gate verifies the frozen
    suite's integrity and RE-RUNS every independent check itself. A green
    loop report the agent wrote is not evidence; only this re-execution is.

    Returns {"failures", "warnings", "check_suite" (as loaded, for the blocks
    after this one), "harness_evidence", "freeze_anchor"}. `earlier_failures`
    is read only: a failure id beginning "check-suite" anywhere before this
    block also skips the re-run, exactly as when this was one function.
    """
    failures: list[Finding] = []
    warnings: list[Finding] = []
    harness_evidence: dict[str, Any] | None = None
    freeze_anchor: dict[str, Any] | None = None
    if "verification-loop" in capabilities:
        if check_suite is None:
            candidate = HERE / "check-suite.json"
            check_suite = load(candidate) if candidate.is_file() else None
        if check_suite is None:
            failures.append({"id": "check-suite", "reason": "verification-loop capability active but no check-suite.json found"})
        else:
            harness_checks = _harness_checks()
            if harness_checks is None:
                failures.append({"id": "check-suite", "reason": "check suite present but the harness_checks module is unavailable to the gate"})
            else:
                for problem in harness_checks.verify_suite_integrity(check_suite):
                    failures.append({"id": "check-suite-integrity", "reason": problem})
                expected_freeze = None
                enforcement_path = HERE / "enforcement.json"
                if enforcement_path.is_file():
                    expected_freeze = load(enforcement_path).get("check_suite_freeze_sha256")
                # enforcement.json and the suite's re-freeze chain both live in
                # the workspace, so on their own they cannot catch an agent that
                # deletes admitted checks together with that chain. The suite
                # is also held to the anchor `awbp task` wrote OUTSIDE the
                # workspace; when there is none, the gate falls back to the
                # in-workspace record and says so, never passing as if anchored.
                anchor_problems: list[str] = []
                if hasattr(harness_checks, "verify_external_anchor"):
                    anchor_problems, freeze_anchor = harness_checks.verify_external_anchor(
                        check_suite, expected_freeze, workspace)
                else:
                    freeze_anchor = {"status": "missing", "path": "(this gate's harness_checks predates anchoring)"}
                if freeze_anchor.get("status") == "missing":
                    named = (f" although the suite names anchor record {freeze_anchor['suite_names_record']}"
                             if freeze_anchor.get("suite_names_record") else "")
                    notice = (f"WARNING: no external freeze anchor at {freeze_anchor['path']}{named}; the check "
                              "suite was verified against .agentic/enforcement.json alone, which cannot catch "
                              "admitted checks deleted together with their refreeze record, and evidence.json's "
                              "mode and capabilities were not compared either")
                    print(notice, file=sys.stderr, flush=True)
                    warnings.append({"id": "check-suite-anchor", "reason": notice})
                # `awbp admit` and `ingest-findings` legitimately ADD harness
                # checks after the freeze was recorded; they leave a re-freeze
                # record that harness_checks verifies against the suite itself,
                # so an addition passes and a hand-edit still fails. With an
                # anchor, the chain must start at the ANCHORED digest.
                if hasattr(harness_checks, "verify_refreeze"):
                    anchored = freeze_anchor.get("freeze_sha256") or expected_freeze
                    for problem in harness_checks.verify_refreeze(check_suite, anchored):
                        failures.append({"id": "check-suite-integrity", "reason": problem})
                elif expected_freeze and str(check_suite.get("harness_freeze_sha256", "")).upper() != str(expected_freeze).upper():
                    failures.append({"id": "check-suite-integrity", "reason": "suite freeze digest does not match the enforcement record"})
                for problem in anchor_problems:
                    failures.append({"id": "check-suite-integrity", "reason": problem})
                integrity_broken = any(row["id"].startswith("check-suite") for row in [*earlier_failures, *failures])
                if lean:
                    failures += _lean_runs_missing(evidence, check_suite)
                if reexecute and not integrity_broken:
                    report = harness_checks.run_suite(check_suite, workspace, evidence=evidence)
                    harness_evidence = {
                        "source": "pre-submit-gate re-run of the frozen check suite",
                        "green": report["green"],
                        "checks": [{"id": row["id"], "kind": row["kind"], "verdict": row["verdict"]} for row in report["checks"]],
                    }
                    if not report["green"]:
                        for row in report["checks"]:
                            for failure in row["failures"]:
                                failures.append({"id": f"check:{row['id']}", "reason": failure.get("reason", "check failed")})
    return {"failures": failures, "warnings": warnings, "check_suite": check_suite,
            "harness_evidence": harness_evidence, "freeze_anchor": freeze_anchor}


def _continuity(capabilities: set[str], checkpoint: dict[str, Any] | None,
                handoff: dict[str, Any] | None) -> list[Finding]:
    """Durable checkpoint and session handoff, when the mode carries them."""
    failures: list[Finding] = []
    if "durable-checkpoints" in capabilities or "session-handoff-state" in capabilities:
        if checkpoint is None:
            candidate = HERE / "checkpoint.json"
            checkpoint = load(candidate) if candidate.is_file() else None
        if handoff is None:
            candidate = HERE / "session-handoff.json"
            handoff = load(candidate) if candidate.is_file() else None
        if not checkpoint or checkpoint.get("status") != "ready" or not checkpoint.get("evidence_refs") or not str(checkpoint.get("next_action", "")).strip():
            failures.append({"id": "durable-checkpoint", "reason": "required checkpoint is not ready, evidence-backed, and actionable"})
        if not handoff or handoff.get("status") != "ready" or not handoff.get("verified_state") or not str(handoff.get("next_action", "")).strip():
            failures.append({"id": "session-handoff", "reason": "required handoff is not ready, evidence-backed, and actionable"})
    return failures


def _spec_first(evidence: dict[str, Any], spec: dict[str, Any] | None, spec_freeze: dict[str, Any] | None,
                workspace: Path, resolved_task: Path | None, cache: dict[Any, tuple],
                reexecute: bool) -> list[Finding]:
    """Spec-first controls apply when the mode decision carried spec-synthesis
    (recorded in evidence capabilities) or a spec.json exists beside the gate."""
    failures: list[Finding] = []
    if spec is None:
        candidate = HERE / "spec.json"
        spec = load(candidate) if candidate.is_file() else None
    if spec_freeze is None:
        candidate = HERE / "spec-freeze.json"
        spec_freeze = load(candidate) if candidate.is_file() else None
    spec_required = spec is not None or "spec-synthesis" in (evidence.get("capabilities") or [])
    if spec_required:
        if spec is None:
            failures.append({"id": "spec-synthesis", "reason": "mode declares spec-synthesis but no spec.json was found"})
        else:
            _spec_first_checks(spec, spec_freeze, evidence, workspace, resolved_task, failures, cache, reexecute)
    return failures


def _scope_approval(capabilities: set[str], evidence: dict[str, Any]) -> list[Finding]:
    """Critical mode: a human approved the scope, by name."""
    if "human-approval-boundaries" in capabilities:
        scope = evidence.get("scope_approval", {})
        if scope.get("status") != "approved" or not str(scope.get("approved_by", "")).strip():
            return [{"id": "scope-approval", "reason": "critical mode requires recorded human scope approval; once a "
                     "person has approved it, record who and what (never an approval you do not have): "
                     + _awbp_hint("evidence", "approval", "--by", "<who approved>", "--scope", "<what they approved>")}]
    return []


def _independent_verifier(capabilities: set[str], evidence: dict[str, Any],
                          check_suite: dict[str, Any] | None, gate_dir: Path = HERE) -> list[Finding]:
    """Critical mode: an independent verifier PASSed, and its findings reached the suite."""
    failures: list[Finding] = []
    if "independent-verifier" in capabilities:
        verifier = evidence.get("independent_verification", {})
        if verifier.get("status") != "PASS" or not str(verifier.get("verifier_profile", "")).strip():
            failures.append({"id": "independent-verification", "reason": "critical mode requires an independent PASS with verifier profile; "
                             "once an independent verifier has passed the work, record its result as given (never a "
                             "verdict you do not have): " + _awbp_hint("evidence", "verification", "--by", "<verifier>",
                                                                        "--verdict", "PASS", "--report", "<report file>")})
        # Inert-verdict fix: verifier findings must be ingested into the check
        # suite (where they stay blocking until resolved with re-executable
        # proof). A findings file that never reached the suite is a FAIL.
        findings_path = gate_dir / "verifier-findings.json"
        if findings_path.is_file():
            # A malformed file is a refusal naming it, never a traceback (the gate and
            # `awbp evidence done` both read it).
            shape = '{"findings": [{"id": "<id>", ...}]}'
            try:
                document = load(findings_path)
            except (OSError, ValueError) as error:
                return failures + [{"id": "verifier-findings", "reason": (
                    f".agentic/verifier-findings.json is unreadable ({_error_text(error)}); it must be {shape}, "
                    "as the verifier wrote it")}]
            rows = document.get("findings", []) if isinstance(document, dict) else document
            if not isinstance(document, dict) or not isinstance(rows, list):
                return failures + [{"id": "verifier-findings", "reason": (
                    f".agentic/verifier-findings.json is malformed: it must be {shape}, but "
                    + (f"the file is a {_kind(document)}" if not isinstance(document, dict)
                       else f"findings is a {_kind(rows)}"))}]
            skipped = [index for index, row in enumerate(rows) if not isinstance(row, dict)]
            if skipped:
                failures.append({"id": "verifier-findings", "reason": (
                    ".agentic/verifier-findings.json is malformed: "
                    + ", ".join(f"findings[{index}]" for index in skipped)
                    + " must be objects like {\"id\": \"<id>\", ...}; those rows were skipped")})
            finding_ids = {f"finding:{row.get('id')}" for row in rows if isinstance(row, dict)}
            suite_ids = {str(row.get("id")) for row in (check_suite or {}).get("checks", [])}
            missing_ingest = sorted(finding_ids - suite_ids)
            if missing_ingest:
                failures.append({"id": "verifier-findings", "reason": "verifier findings not ingested into the check suite: " + ", ".join(missing_ingest)})
    return failures


# HOW WAS THIS EXECUTED, AND WAS THE INSTRUMENT EVER CALIBRATED?
#
# Two questions the gate never asked, both of which decide how much the verdict
# below is worth.
#
# 1. The execution strategy. Recorded so the choice can later be correlated with
#    the outcome. Absence is NAMED, never assumed to be "solo": an undeclared
#    task is one nobody can learn from.
# 2. Calibration. An instrument that cannot separate a known-good build from a
#    deliberately hollow one has no business producing a score, and it will not
#    announce that itself. Five instrument defects in a single day, three of them
#    producing entirely plausible numbers, is what this exists for.
def _execution_strategy() -> dict[str, Any]:
    """The strategy record beside the gate, as its own fields say (never a label assumed here)."""
    strategy_file = HERE / "execution-strategy.json"
    if strategy_file.is_file():
        try:
            record = load(strategy_file)
            # The record's OWN fields, never a label assumed here: an undeclared
            # record (owner decision #42) says declared false and provenance
            # "undeclared", and calling it "authored" would report a choice nobody made.
            execution = {"strategy": record.get("strategy"), "declared": record.get("declared"),
                         "provenance": record.get("provenance"), "reason": record.get("reason"),
                         "models": (record.get("models") or {}).get("roles")}
            if record.get("declared") is False:
                execution["note"] = ("no strategy was declared for this task: nothing was applied, "
                                     "so it must not be read as solo or as the proposal, and the "
                                     "choice cannot be correlated with the outcome")
            elif "declared" not in record:
                execution["note"] = ("written by an older awbp with no 'declared' field; that awbp "
                                     "applied its proposal in this same shape, so awbp treats it as "
                                     "undeclared")
        except (ValueError, OSError, AttributeError) as error:
            execution = {"unavailable": f"{type(error).__name__}: {error}"}
        return execution
    return {"strategy": None,
            "note": "no strategy was declared for this task; the choice of who "
                    "does the work and who checks it is unrecorded and cannot be "
                    "correlated with the outcome"}


def _instrument_hygiene(check_suite: dict[str, Any] | None) -> tuple[list[Finding], dict[str, Any] | None]:
    """EVERY FROZEN PREDICATE MUST PROVE IT CAN STILL GO RED.

    This repository has shipped a predicate whose word boundaries were written
    into the source as literal backspace bytes: it searched for a character no
    document contains, matched nothing, reported PASS for its whole life, and
    made everything it touched look checked. `instrument_hygiene` was built the
    day that was found and then nothing called it, which is the same failure
    one level up.

    What is selftested: only a frozen check that carries BOTH a regex `pattern`
    and an example it must match (`must_fire_on`, or its alias `red_on`). Each
    becomes an instrument_hygiene rule, and if any rule does not fire on its own
    example the gate FAILS (instrument-hygiene); a pattern that is not a valid
    regex makes the block "unavailable" instead. A check with no example, or no
    pattern, is skipped silently and is not named: most of the suite predates
    the field, and failing the gate on an absent example would turn a real
    improvement into an obstacle nobody could clear today. Only when NO check
    qualifies is that reported, as instrument_hygiene {"status": "no-examples"},
    which never fails the gate.
    """
    failures: list[Finding] = []
    hygiene = None
    if check_suite:
        try:
            import instrument_hygiene

            rules = []
            for check in check_suite.get("checks", []):
                example = check.get("must_fire_on") or check.get("red_on")
                if not example:
                    continue
                pattern = check.get("pattern")
                if not pattern:
                    continue
                rules.append(instrument_hygiene.rule_from_pattern(
                    check.get("id", "?"), pattern, example,
                    why=check.get("why", "")))
            if rules:
                health = instrument_hygiene.selftest(rules)
                hygiene = health
                if not health["usable"]:
                    failures.append({
                        "id": "instrument-hygiene",
                        "reason": ("predicate(s) that cannot go red: "
                                   + ", ".join(health["dead"])
                                   + ". A predicate that has never failed has never checked "
                                     "anything, and it makes the work look verified."),
                    })
            else:
                hygiene = {"status": "no-examples",
                           "note": ("no frozen check carries both a `pattern` and a `must_fire_on` "
                                    "example, so nothing here has shown it can fail. This is "
                                    "reported, not failed: the field is newer than most suites.")}
        except (ImportError, re.error, TypeError) as error:
            hygiene = {"unavailable": f"{type(error).__name__}: {error}"}
    return failures, hygiene


def _calibration() -> tuple[list[Finding], dict[str, Any]]:
    """A registered known-good / known-hollow pair the instrument must separate."""
    failures: list[Finding] = []
    calibration_file = HERE / "calibration.json"
    if calibration_file.is_file():
        try:
            import calibration_gate
            data = load(calibration_file)
            bands = {k: tuple(v) for k, v in (data.get("bands") or {}).items()} or None
            verdict = calibration_gate.CalibrationGate(
                bands, data.get("min_separation", calibration_gate.DEFAULT_MIN_SEPARATION)
            ).check(float(data["good"]), float(data["hollow"]))
            calibration = verdict.to_dict()
            if not verdict.may_grade:
                # A score from an uncalibrated instrument is not a weak score. It is
                # not a score. This blocks.
                failures.append({"id": "calibration",
                                 "reason": "the instrument failed its own calibration: "
                                           + "; ".join(verdict.failures)})
        except (ImportError, KeyError, ValueError, OSError) as error:
            calibration = {"unavailable": f"{type(error).__name__}: {error}"}
            failures.append({"id": "calibration",
                             "reason": f"calibration.json present but unusable: {error}"})
    else:
        calibration = {"status": "not-registered",
                       "note": "this task registered no known-good/known-hollow fixture "
                               "pair, so nothing has shown that its checks can tell real "
                               "work from a fake"}
    return failures, calibration


def _coverage(ledger: dict[str, Any], check_suite: dict[str, Any] | None) -> tuple[list[Finding], dict[str, Any] | None]:
    """THE TYPED VERDICT: what green means, and — louder — what it does not.

    Every silent defect this programme measured lived on a dimension nobody's
    check covered while the overall verdict said PASS. The manifest names the
    uncovered dimensions so green can never quietly claim them. The manifest
    itself only reports (a bookkeeping defect is its one failure); what blocks
    is Core's objective-integrity rule, applied in _requirement_proof, which
    takes the manifest's verified list as the harness-generated model's proof.
    """
    failures: list[Finding] = []
    coverage = None
    requirements = ledger.get("requirements", [])
    if requirements and check_suite:
        try:
            import coverage_manifest
            dimensions = [{"id": str(row.get("id")), "statement": str(row.get("statement", row.get("text", "")))}
                          for row in requirements if row.get("id")]
            manifest_checks = []
            for row in check_suite.get("checks", []):
                provenance = row.get("provenance")
                if provenance not in coverage_manifest.VALID_PROVENANCE:
                    if row.get("kind") == "derived":
                        provenance = "diff-derived" if row.get("layer") == "diff" else "relation"
                    elif row.get("id") == "public-tests":
                        provenance = "repo-tests"
                    else:
                        provenance = "authored"
                covers = row.get("covers") or ([row["requirement_ref"]] if row.get("requirement_ref") else [])
                manifest_checks.append({"id": str(row.get("id")), "covers": covers, "provenance": provenance})
            coverage = coverage_manifest.build(dimensions, manifest_checks)
            coverage["rendered"] = coverage_manifest.render(coverage)
        except ImportError as error:
            coverage = {"unavailable": f"{type(error).__name__}: {error}"}
        except ValueError as error:
            # build() raises ValueError ONLY on a bookkeeping defect it refuses to
            # absorb — a duplicate dimension id (two dimensions silently becoming
            # one, so one is "covered" by the other's check) or a check with no id.
            # Swallowing that into an informational "unavailable" field makes the
            # manifest disappear from the report exactly when it has found
            # something. It is a failure, and it says so.
            coverage = {"unavailable": f"{type(error).__name__}: {error}"}
            failures.append({"id": "coverage-manifest",
                             "reason": f"coverage bookkeeping defect: {error}"})
    return failures, coverage


# ── requirements need proof, whichever evidence model the task runs under ────────
#
# Core/knowledge-modules/objective-integrity.md: "Completion is blocked when an
# applicable requirement is pending, an ambiguity changes observable behavior, or
# claimed evidence cannot be reproduced. `not_applicable` requires a reason. Green
# tests cover only the requirements they actually exercise." Core/runtime.md rule
# 3: "Never claim completion while an applicable requirement lacks proof." The
# agent-recorded model enforces that row by row (_requirement_evidence). The
# harness-generated model demanded no rows, so a requirement no check exercised
# passed the gate with its ledger row still "pending": the gate's own coverage
# manifest listed it as unverified beside a PASS. Now a requirement in that model
# counts as proven when a certifying check in the frozen suite covers it (the
# coverage manifest's verified list: the suite re-run the gate just did is the
# proof), or when evidence.json carries a row for it that the agent-recorded rules
# accept (verified with evidence the gate re-runs, or not_applicable with a
# reason). Anything else fails, naming the requirement and the three ways out. A
# model's review (reviewed-unverified) never counts, as the manifest already rules.
UNPROVEN = (
    "{rid} has no proof: no check in the frozen suite covers it and .agentic/evidence.json records nothing "
    "for it, and the suite re-run proves only what its checks exercise. Prove it in one of three ways: "
    "a check that exercises it and names it (\"requirement_ref\": \"{rid}\"): a test that fails on the old "
    "code, added to the frozen suite with awbp admit (opt in) or appended to .agentic/check-suite.json "
    "(never with \"authored_by\": \"harness\": "
    "that changes the frozen digest and fails the gate for integrity); or record it verified by a command that "
    "fails without it, which runs now and which the gate re-runs:  {verify}  ; or record it not applicable:  "
    "{not_applicable}  . Never edit .agentic/evidence.json by hand. The requirement: {statement}")


def unproven_commands(rid: str) -> dict[str, str]:
    """UNPROVEN's two `awbp evidence requirement` commands for `rid` (owner request E1),
    runnable from awbp/, named with the checkout placeholder in a task pack's copy."""
    return {"verify": _awbp_hint("evidence", "requirement", rid, "--command", "<a command that fails without it>"),
            "not_applicable": _awbp_hint("evidence", "requirement", rid, "--not-applicable", "<why>")}


def _requirement_proof(ledger: dict[str, Any], evidence: dict[str, Any], coverage: dict[str, Any] | None,
                       workspace: Path, cache: dict[Any, tuple], reexecute: bool,
                       lean: bool, check_suite: dict[str, Any] | None = None
                       ) -> tuple[list[Finding], dict[str, Any] | None]:
    """Harness-generated evidence: every ledger requirement is proven by a covering
    check or by an evidence row (see the rule quoted above). Returns (failures, the
    `requirement_proof` section); the agent-recorded model returns ([], None).

    `weak` names the proofs that prove little (the verdict does not change; the policy
    is the owner's): a requirement whose only proving checks the agent appended itself
    (not authored_by harness, so admit's vacuity gate never showed them failing without
    the change), and a verified row with no evidence item the gate re-runs."""
    requirements = [row for row in ledger.get("requirements") or [] if isinstance(row, dict) and row.get("id")]
    if not lean or not requirements:
        return [], None
    verified = {str(row.get("id")) for row in (coverage or {}).get("verified") or []}
    rows = {row.get("requirement_id"): row for row in evidence.get("requirements") or [] if isinstance(row, dict)}
    failures: list[Finding] = []
    section: dict[str, Any] = {"by_check": [], "by_evidence_row": [], "unproven": [], "weak": [],
                               "rule": "Core objective-integrity: completion is blocked while an applicable "
                                       "requirement is pending; green tests cover only what they exercise"}
    proving = {str(row.get("id")): [str(c.get("check")) for c in row.get("checks") or []]
               for row in (coverage or {}).get("verified") or []}
    harness_checks_ids = {str(c.get("id")) for c in (check_suite or {}).get("checks") or []
                          if isinstance(c, dict) and c.get("authored_by") == "harness"}
    for req in requirements:
        rid = req["id"]
        if str(rid) in verified:
            section["by_check"].append(rid)
            if check_suite is not None and not set(proving.get(str(rid), [])) & harness_checks_ids:
                section["weak"].append({"id": rid, "by": "check", "why": (
                    "only checks the agent appended prove it; nothing showed they fail without the change. "
                    "Write the check as a test that fails on the old code and freeze it with awbp admit (its "
                    "vacuity gate), or record "
                    "a verified row whose test command fails on the code before the change")})
            continue
        row = rows.get(rid)
        if row is None:
            statement = str(req.get("statement", req.get("text", "")))
            failures.append({"id": rid, "reason": UNPROVEN.format(
                rid=rid, statement=statement if len(statement) <= 160 else statement[:157] + "...",
                **unproven_commands(str(rid)))})
            section["unproven"].append(rid)
            continue
        problems = _requirement_row(req, row, workspace, cache, reexecute)
        failures += problems
        section["unproven" if problems else "by_evidence_row"].append(rid)
        if (not problems and row.get("status") == "verified"
                and not any(isinstance(item, dict) and item.get("kind") in _RUN_KINDS
                            for item in row.get("evidence") or [])):
            section["weak"].append({"id": rid, "by": "evidence row", "why": (
                f"the verified row has no evidence item of a kind the gate re-runs ({', '.join(sorted(_RUN_KINDS))}), "
                "so nothing was executed: add a test command that fails without the change")})
    return failures, section


def _annotate_coverage(coverage: dict[str, Any] | None, proof: dict[str, Any] | None,
                       evidence: dict[str, Any]) -> None:
    """Say, in the coverage manifest, how the gate accepted each requirement it proved
    by an evidence row. Such a requirement stays in the manifest's unverified column
    (earned green counts only admitted checks), and a PASSing gate used to print
    "NOT MECHANICALLY COVERED" and "EARNED GREEN on: (nothing ...)" beside it with no
    word on why it passed: both stranger runs (2026-09-28) read that as the report
    contradicting its verdict. Adds `proven_by_gate` and renders the text again."""
    if not proof or not proof.get("by_evidence_row") or not isinstance(coverage, dict) \
            or "rendered" not in coverage:
        return
    try:
        import coverage_manifest
    except ImportError:
        return
    rows = {row.get("requirement_id"): row for row in evidence.get("requirements") or [] if isinstance(row, dict)}
    proven: dict[str, str] = {}
    for rid in proof["by_evidence_row"]:
        row = rows.get(rid) or {}
        if row.get("status") == "not_applicable":
            reason = str(row.get("reason") or "")
            proven[str(rid)] = f"a not_applicable row ({reason if len(reason) <= 80 else reason[:77] + '...'})"
        elif any(isinstance(item, dict) and item.get("kind") in _RUN_KINDS for item in row.get("evidence") or []):
            proven[str(rid)] = "a verified evidence row whose command it re-ran"
        else:
            proven[str(rid)] = "a verified evidence row with nothing it re-runs (see requirement-proof-weak)"
    coverage["proven_by_gate"] = proven
    coverage["rendered"] = coverage_manifest.render(coverage)


# ── what changed, and whether the checks need it (contract C3) ────────────────────
#
# `awbp task --finish` and the task lock read .agentic/pre-submit-result.json: a
# PASS finishes a task only when result["change"]["empty"] is false (awbp.py reads
# it; an absent `change` keeps the older rule). So the gate measures the change
# against the baseline snapshot, the way the necessity probe counts it (both call
# harness_checks.measure_change), and reports the probe's verdict beside its own.
NECESSITY_REPORT = "necessity-report.json"


def _awbp_hint(*args: str) -> str:
    """`awbp <args>` as a runnable command when the gate runs from awbp/; a task
    pack's copy cannot know where the Earned Green checkout is, so it names it."""
    try:
        import eg_paths
        return eg_paths.cli_command(*args)
    except (ImportError, AttributeError, RuntimeError):
        words = " ".join(arg if re.fullmatch(r"[A-Za-z0-9_./:=+-]+", arg) else f'"{arg}"' for arg in args)
        return f"awbp {words} (python -B <Earned Green checkout>/awbp/awbp.py {words})"


def _change(workspace: Path, check_suite: dict[str, Any] | None
            ) -> tuple[list[Finding], dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """What the agent changed against the baseline snapshot.

    Returns (warnings, the `change` section or None, the full measurement for
    _necessity or None, why it could not be measured or None)."""
    if not (workspace / ".agentic" / "baseline-record.json").is_file():
        return [], None, None, ("this task has no baseline snapshot (its mode has no verification loop), so "
                                "the gate cannot tell what changed")
    harness = _harness_checks()
    if harness is None or not hasattr(harness, "measure_change"):
        return [], None, None, "harness_checks.py (which measures the change) is not beside the gate"
    baseline_dir = harness.baseline_dir_of(workspace)
    if baseline_dir is None:
        return [], None, None, ("the baseline snapshot is incomplete (skipped over its size cap, or its folder "
                                "is gone), so the gate cannot tell what changed")
    measured = harness.measure_change(baseline_dir, workspace, check_suite)
    change = {"empty": measured["empty"], "substantive_hunks": measured["substantive_hunks"],
              "hunks": measured["hunks_total"], "check_addition_hunks": len(measured["check_addition_hunks"]),
              "files": measured["files"], "deleted_files": measured["deleted_files"]}
    warnings: list[Finding] = []
    if measured["empty"]:
        warnings.append({"id": "change-empty", "reason": (
            "NOTHING WAS CHANGED: no file differs from the baseline snapshot awbp task took (the gate looks "
            "outside .agentic and the check suite's own files). Whatever the verdict, this gate run says "
            "nothing about the task and does not finish it.")})
    elif not measured["substantive_hunks"]:
        warnings.append({"id": "change-not-substantive", "reason": (
            f"the change has no substantive hunk: its {measured['hunks_total']} hunk(s) hold only blank, "
            f"comment or import lines or test material ({len(measured['check_addition_hunks'])} in test "
            f"files){', and it deletes files' if measured['deleted_files'] else ''}. If the task asked for "
            "code, it is not in the change.")})
    return warnings, change, measured, None


def _necessity(workspace: Path, measured: dict[str, Any] | None,
               unmeasured: str | None) -> tuple[list[Finding], dict[str, Any]]:
    """The necessity probe's verdict on THIS change: EARNED, NOT EARNED or NOTHING TO
    PROBE from .agentic/necessity-report.json; `missing` when no probe ran; `stale`
    when the report predates the last change. NOT EARNED, missing and stale are
    warnings that name what to do."""
    path = workspace / ".agentic" / NECESSITY_REPORT
    shown = f".agentic/{NECESSITY_REPORT}"
    if measured is None:
        return [], {"verdict": "missing", "applicable": False, "report": shown,
                    "reason": f"the probe cannot run here: {unmeasured}"}
    report = None
    if path.is_file():
        try:
            report = load(path)
        except (OSError, ValueError):
            report = None
    if not isinstance(report, dict):
        necessity = {"verdict": "missing", "applicable": True, "report": shown,
                     "reason": ("no necessity report" if not path.is_file() else "the necessity report is unreadable")}
        if measured["empty"]:
            return [], necessity
        return [{"id": "necessity", "reason": (
            f"{necessity['reason']}: nothing has shown that the checks need each hunk of this change. Run the "
            f"probe, which reverts each hunk and names any no check notices: {_awbp_hint('probe')}")}], necessity
    recorded = report.get("change_fingerprint")
    if recorded:
        stale = str(recorded) != measured["fingerprint"]
        why = "the change differs from the one the probe judged"
    else:
        # A report from a probe that predates fingerprints: go by time instead.
        written = path.stat().st_mtime
        stale = any((workspace / rel).stat().st_mtime > written for rel in measured["files"]
                    if (workspace / rel).is_file())
        why = "a changed file was modified after the report was written"
    base = {"applicable": True, "report": shown, "summary": report.get("summary"),
            "hunks_substantive": report.get("hunks_substantive"), "necessary": report.get("necessary"),
            "uncovered_hunks": [row.get("hunk_id") for row in report.get("uncovered_hunks") or []
                                if isinstance(row, dict)],
            "check_addition_hunks": report.get("check_addition_hunks") or []}
    if stale:
        return [{"id": "necessity", "reason": (
            f"the necessity report is stale ({why}), so it says nothing about the change as it is now. "
            f"Probe again: {_awbp_hint('probe')}")}], {"verdict": "stale", **base, "reason": why}
    if report.get("earned"):
        necessity = {"verdict": "EARNED", **base}
        if report.get("truncated"):
            necessity["truncated"] = True
            probed, total = report.get("hunks_probed"), report.get("hunks_substantive")
            return [{"id": "necessity", "reason": (
                f"EARNED FOR THE PROBED HUNKS ONLY: {probed} of {total} substantive hunks were probed; the rest "
                f"are unproven. Probe them all: {_awbp_hint('probe', '--max-hunks', str(total))}")}], necessity
        return [], necessity
    if report.get("nothing_to_probe"):
        return [], {"verdict": "NOTHING TO PROBE", **base, "reason": report.get("reason")}
    necessity = {"verdict": "NOT EARNED", **base}
    if report.get("problem"):
        necessity["problem"] = report["problem"]
        detail = f"the probe could not judge any hunk: {report['problem']}"
    elif base["uncovered_hunks"]:
        spans = []
        for row in (report.get("uncovered_hunks") or [])[:10]:
            first, last = (row.get("current_span") or [0, 0])[:2]
            spans.append(f"{row.get('hunk_id')} (lines {first + 1}-{last})" if last > first
                         else f"{row.get('hunk_id')} (a removal)")
        more = len(base["uncovered_hunks"]) - len(spans)
        detail = (f"{len(base['uncovered_hunks'])} hunk(s) no check needs: {'; '.join(spans)}"
                  f"{f' and {more} more' if more > 0 else ''}")
    else:
        detail = "no hunk was shown necessary (every probed revert left its file unparseable)"
    return [{"id": "necessity", "reason": (
        f"NOT EARNED: {detail}. Each is unneeded or untested code: remove it, or add a check that fails "
        f"without it (a test the frozen public-tests check runs counts), or say in your report why it "
        f"needs none. See {shown}.")}], necessity


# ── no secret in the change or in the run's records ───────────────────────────────
#
# Cards rule-never-expose-secrets and lesson-run-artifacts-can-leak-credentials
# (gate-classification.json sketch): scan the files the change adds or modifies
# and the run artifacts in .agentic for credential shapes, and fail naming the
# path, line, pattern and a masked fingerprint. The value itself is never
# printed, logged or stored: secret_fingerprint is the only form it leaves in.
#
# The patterns are not here. They are the one list in awbp/secret-patterns.json
# (synthesis item G1, workstreams/2026-10-03-review-and-security), which every
# secret scan reads: secret_scan.py beside this gate (also a CLI for a pre-push
# hook and CI) and Evals/tools/check-secret-hygiene.ps1. The high entropy rule
# is code, secret_scan.shannon_entropy. A pack without secret_scan.py or the
# pattern file fails the scan as secret-scan-unavailable: a safety check never
# falls back to a guessed list.


def _secret_scan_tools() -> tuple[Any, Any, str | None]:
    """(the secret_scan module, its loaded patterns, None), or (None, None, why not)."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    # Imported when the gate loads, even for --help: no bytecode beside the gate (awbp/ or .agentic), -B or not.
    sys.dont_write_bytecode = True
    try:
        import secret_scan
    except ImportError as error:
        return None, None, f"secret_scan.py is not beside this gate ({error})"
    try:
        return secret_scan, secret_scan.load_patterns(), None
    except RuntimeError as error:
        return None, None, f"the secret pattern file is unusable: {error}"


_SCAN, _PATTERNS, SECRET_SCAN_PROBLEM = _secret_scan_tools()
# Each row: (name, regex, where it came from), read from awbp/secret-patterns.json; empty without it.
SECRET_PATTERNS: tuple[tuple[str, str, str], ...] = tuple(
    (row.name, row.regex.pattern, row.source) for row in (_PATTERNS.secrets if _PATTERNS else ()))
# The allowlist for known fake keys: entries {"path", "fingerprint", "reason"}.
SECRET_ALLOWLIST = ".agentic/secret-allowlist.json"
# Bytes read per file; a larger file is scanned up to here and named as truncated.
SECRET_SCAN_MAX_BYTES = 4 * 1024 * 1024
# Folders in .agentic the scan skips: copies of the repository as it was before the
# change (a secret there predates the change and is not the run's), and documents and
# schemas awbp copies from its own checkout. Top level *.py and run-pre-submit.* are
# the pack's code, also copied from the checkout.
SECRET_SCAN_AGENTIC_SKIP = {"baseline-workspace", "author-scratch", "adversary-scratch", "modules", "schemas",
                            "__pycache__"}
# Run workspaces a subagent wrote into (awbp author, awbp adversary): copies of the repository with the
# subagent's files applied. The scan reads only the files the subagent wrote there, those the same path
# in the pre-change copy and in the workspace does not hold byte for byte, so a secret the repository
# already had is not blamed on the run, and a secret the subagent wrote is caught.
# Folder -> how many leading folders inside it precede a repository copy: awbp author copies the baseline
# straight into author-scratch; awbp adversary writes adversary-scratch/adversary and .../candidate.
SECRET_SCAN_SCRATCH = {"author-scratch": 0, "adversary-scratch": 1}


def _scratch_written(path: Path, rel: Path, baseline_dir: Path | None, workspace: Path) -> bool:
    """Whether a scratch file differs from the same relative path in the pre-change copy and in the
    workspace (absent from both counts as written)."""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    for root in (baseline_dir, workspace):
        if root is None:
            continue
        other = root / rel
        try:
            if other.is_file() and other.read_bytes() == data:
                return False
        except OSError:
            continue
    return True


def secret_fingerprint(value: str) -> str:
    """The only form a secret leaves the scan in: secret_scan.secret_fingerprint (its first 4 characters,
    its length and the first 12 hex digits of its sha256). Without secret_scan only the length is shown."""
    if _SCAN is None:
        return f"len={len(value)}"
    return _SCAN.secret_fingerprint(value)


def redact_secrets(value: Any) -> Any:
    """`value` with every SECRET_PATTERNS match inside its strings replaced by its fingerprint. The gate's own
    output (stdout and --output) goes through it: a recorded command or a check's output it quotes back can
    carry a secret the scan finds elsewhere, and the result file is itself a run record."""
    if isinstance(value, str):
        return _SCAN.redact(value, _PATTERNS) if _SCAN is not None else value
    if isinstance(value, dict):
        return {key: redact_secrets(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def _secret_matches(text: str, path: str = "", entropy: bool = True,
                    coverage: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Every secret in `text` (secret_scan.find_secrets: the pattern file's list, and the high entropy rule
    unless entropy is False): line, pattern name and fingerprint."""
    if _SCAN is None:
        return []
    return _SCAN.find_secrets(text, path, entropy=entropy, patterns=_PATTERNS, coverage=coverage)


def _read_capped(path: Path) -> tuple[str, bool]:
    """(the file's text up to SECRET_SCAN_MAX_BYTES, whether it was cut there). CRLF line ends
    are read as LF, so a fingerprint (and an allowlist entry) is the same in a CRLF checkout."""
    with open(path, "rb") as handle:
        data = handle.read(SECRET_SCAN_MAX_BYTES + 1)
    text = data[:SECRET_SCAN_MAX_BYTES].decode("utf-8", "replace").replace("\r\n", "\n")
    return text, len(data) > SECRET_SCAN_MAX_BYTES


def _agentic_artifacts(workspace: Path) -> list[str]:
    """The run's records in .agentic, workspace relative: command output (loop reports and
    feedback, probe, admission and adversary reports, the previous gate result), prompts
    and briefs, and what the agent wrote (evidence, checkpoints, handoffs, verifier
    findings). Everything there except SECRET_SCAN_AGENTIC_SKIP and the pack's code."""
    agentic = Path(workspace) / ".agentic"
    if not agentic.is_dir():
        return []
    skip = set(SECRET_SCAN_AGENTIC_SKIP)
    record: Any = None
    try:
        record = load(agentic / "baseline-record.json")
        if isinstance(record, dict) and record.get("path"):
            skip.add(str(record["path"]))
    except (OSError, ValueError):
        pass
    baseline_dir = agentic / str(record["path"]) if isinstance(record, dict) and record.get("path") else None
    rows: list[str] = []
    for path in sorted(agentic.rglob("*")):
        parts = path.relative_to(agentic).parts
        if parts and parts[0] in SECRET_SCAN_SCRATCH and path.is_file() and "__pycache__" not in parts:
            inner = parts[1 + SECRET_SCAN_SCRATCH[parts[0]]:]
            if not inner or _scratch_written(path, Path(*inner), baseline_dir, Path(workspace)):
                rows.append(".agentic/" + "/".join(parts))
            continue
        if not path.is_file() or parts[0] in skip or any(part == "__pycache__" for part in parts):
            continue
        if len(parts) == 1 and (path.suffix == ".py" or path.name.startswith("run-pre-submit.")):
            continue
        rows.append(".agentic/" + "/".join(parts))
    return rows


def _secret_allowlist(workspace: Path) -> tuple[list[Finding], Any]:
    """(failures, the secret_scan.Allowlist) from SECRET_ALLOWLIST. An entry without a reason, or a malformed
    file, is a failure and allowlists nothing."""
    allowlist = _SCAN.load_allowlist(workspace, patterns=_PATTERNS)
    return [{"id": "secret-allowlist", "reason": problem} for problem in allowlist.problems], allowlist


def _named_rows(rows: list[dict[str, Any]]) -> str:
    return "; ".join(f"{row['path']} line {row['line']} {row['pattern']} {row['fingerprint']}"
                     + (f" ({row['reason']})" if row.get("reason") else "") for row in rows[:NAMED_AT_MOST]) + (
        f" and {len(rows) - NAMED_AT_MOST} more" if len(rows) > NAMED_AT_MOST else "")


def _digest_metadata_warning(row: dict[str, Any], coverage: list[dict[str, Any]]) -> bool:
    """Exact scanner metadata classification warns only with paired UNVERIFIED coverage.

    This dispatch does not establish security clearance. Protected rules and missing
    or malformed metadata retain the original blocking behaviour.
    """
    if not isinstance(row, dict) or not isinstance(coverage, (list, tuple)):
        return False
    if (row.get("pattern") != "secret-name-assignment"
            or row.get("classification") != "digest-metadata"
            or row.get("status") != "UNVERIFIED"
            or not isinstance(row.get("path"), str) or not row.get("path")
            or type(row.get("line")) is not int or row["line"] < 1
            or not isinstance(row.get("fingerprint"), str) or not row.get("fingerprint")):
        return False
    return any(isinstance(limit, dict)
               and limit.get("path") == row["path"]
               and type(limit.get("line")) is int and limit["line"] == row["line"]
               and isinstance(limit.get("reason"), str)
               and limit["reason"].startswith("UNVERIFIED digest metadata:")
               for limit in coverage)


def _secret_scan(workspace: Path, unmeasured: str | None
                 ) -> tuple[list[Finding], list[Finding], dict[str, Any]]:
    """(failures, warnings, the `secret_scan` section, which carries the `personal_data` section).

    Scans the files the change adds or modifies against the baseline snapshot (the
    probe's selection, check suite files included: a secret in a check script is still
    in the change) and the run's records in .agentic. With no baseline snapshot the
    records are still scanned and a warning says why the change was not.

    One walk, two scans (secret_scan.py): every file for the secret patterns; the changed
    files (not the run's records, which are machine output full of digests and ids) for the
    high entropy rule and for personal data. A personal data value of a block kind in test
    data fails as personal-data-in-change; any other is a personal-data-shape warning."""
    workspace = Path(workspace)
    if _SCAN is None:
        reason = (f"{SECRET_SCAN_PROBLEM}. The task pack must carry secret_scan.py and secret-patterns.json "
                  "beside the gate (prepare_context PACK_MODULES); a safety check does not fall back to a "
                  "guessed list, so nothing counts as scanned")
        return ([{"id": "secret-scan-unavailable", "reason": reason}], [],
                {"status": "unavailable", "reason": reason, "findings": [], "allowlisted": [], "coverage_limits": [],
                 "personal_data": {"status": "unavailable", "reason": reason, "findings": [], "warnings": []}})
    harness = _harness_checks()
    changed: list[str] | None = None
    if unmeasured is None and harness is not None and hasattr(harness, "changed_files"):
        baseline_dir = harness.baseline_dir_of(workspace)
        if baseline_dir is not None:
            changed = harness.changed_files(baseline_dir, workspace)
    artifacts = _agentic_artifacts(workspace)
    allow_failures, allowlist = _secret_allowlist(workspace)
    config = _SCAN.load_repo_config(workspace, patterns=_PATTERNS)
    failures: list[Finding] = list(allow_failures)
    warnings: list[Finding] = []
    found: list[dict[str, Any]] = []
    personal: list[dict[str, Any]] = []
    truncated: list[str] = []
    coverage: list[dict[str, Any]] = []
    for rel in [*(changed or []), *artifacts]:
        target = workspace / rel
        try:
            text, cut = _read_capped(target)
        except OSError:
            continue
        if cut:
            truncated.append(rel)
        record = rel.startswith(".agentic/")
        binary = _SCAN.is_binary(rel, text, _PATTERNS)
        rows = _secret_matches(text, rel, entropy=not record and not binary, coverage=coverage)
        if _PATTERNS.credential_file_names.search(rel):
            rows.insert(0, {"line": 0, "pattern": "credential-file-name", "fingerprint": secret_fingerprint(text)})
        found += [{"path": rel, "where": "run record" if record else "change", **row} for row in rows]
        if not record and not binary:
            personal += [{"path": rel, **row}
                         for row in _SCAN.find_personal_data(text, rel, patterns=_PATTERNS, config=config)]
    blocking, allowlisted, metadata_warnings = [], [], []
    for row in found:
        reason = allowlist.reason(row["path"], row["pattern"], row["fingerprint"])
        if reason is not None:
            allowlisted.append(dict(row, reason=reason))
        elif _digest_metadata_warning(row, coverage):
            metadata_warnings.append(dict(row, kind="secret", severity="warn"))
        else:
            blocking.append(row)
    for row in blocking[:NAMED_AT_MOST]:
        where = "the file is a credential store by its name" if row["pattern"] == "credential-file-name" \
            else f"line {row['line']} matches {row['pattern']}"
        failures.append({"id": "secret-in-change", "reason": (
            f"{row['path']}: {where} (fingerprint {row['fingerprint']}; the value is not shown). Remove the "
            f"secret and rotate it if it was real. If it is a known fake, add an entry with path, fingerprint "
            f"and a reason to {SECRET_ALLOWLIST}")})
    if len(blocking) > NAMED_AT_MOST:
        failures.append({"id": "secret-in-change", "reason": (
            f"and {len(blocking) - NAMED_AT_MOST} more secret shaped values (secret_scan.findings lists every one)")})
    if metadata_warnings:
        warnings.append(_warn("secret-digest-metadata", (
            "UNVERIFIED digest metadata in explicit artifact fields; credential ambiguity remains. "
            "Confirm the artifact relationship; this warning does not establish security clearance: "
            + _named_rows(metadata_warnings))))
    if allowlisted:
        warnings.append(_warn("secret-allowlisted", "allowlisted as fakes by " + SECRET_ALLOWLIST + ", so a reviewer "
                              "should confirm each: " + _named_rows(allowlisted)))
    personal_block, personal_warn, personal_allowed = [], [], []
    for row in personal:
        reason = allowlist.reason(row["path"], row["pattern"], row["fingerprint"])
        if reason is not None:
            personal_allowed.append(dict(row, reason=reason))
        else:
            (personal_block if row["severity"] == "block" else personal_warn).append(row)
    for row in personal_block[:NAMED_AT_MOST]:
        failures.append({"id": "personal-data-in-change", "reason": (
            f"{row['path']}: line {row['line']} holds a real looking {row['pattern']} in test data (fingerprint "
            f"{row['fingerprint']}; the value is not shown). Fixtures and seeds are synthetic, never copied from "
            f"production rows: replace it with a generated value (an example.com address, a published test "
            f"number). If it is already a fake, add an entry with path, fingerprint and a reason to "
            f"{SECRET_ALLOWLIST}")})
    if len(personal_block) > NAMED_AT_MOST:
        failures.append({"id": "personal-data-in-change", "reason": (
            f"and {len(personal_block) - NAMED_AT_MOST} more personal data values in test data "
            "(personal_data.findings lists every one)")})
    if personal_warn:
        warnings.append(_warn("personal-data-shape", (
            "personal data shapes in the change, outside test data or of a kind that only warns; confirm each is "
            "not a real person's or client's data: " + _named_rows(personal_warn))))
    if personal_allowed:
        warnings.append(_warn("personal-data-allowlisted", "allowlisted as fakes by " + SECRET_ALLOWLIST
                              + ", so a reviewer should confirm each: " + _named_rows(personal_allowed)))
    for problem in config.problems:
        warnings.append(_warn("personal-data-config", problem))
    section: dict[str, Any] = {
        "status": "scanned" if changed is not None else "records only",
        "files_scanned": len(changed or []), "records_scanned": len(artifacts),
        "findings": blocking, "warnings": metadata_warnings, "allowlisted": allowlisted, "truncated": truncated,
        "coverage_limits": coverage,
        "allowlist": SECRET_ALLOWLIST, "patterns": _PATTERNS.secret_names,
        "pattern_file": "awbp/secret-patterns.json",
        "rule": "credential findings block; explicitly classified digest metadata warns with UNVERIFIED "
                "coverage and cannot establish security clearance. Only a fingerprint is shown, and an allowlist "
                "entry needs a reason",
        "personal_data": {
            "status": "scanned" if changed is not None else "not scanned",
            "files_scanned": len(changed or []), "findings": personal_block, "warnings": personal_warn,
            "allowlisted": personal_allowed, "kinds": _PATTERNS.personal_kinds,
            "client_registry": config.registry_path,
            "rule": "a checksum valid PESEL, IBAN or codice fiscale, or a real domain email, in test data fails; "
                    "every other personal data shape warns; only a fingerprint is ever shown"}}
    if changed is None:
        why = unmeasured or "harness_checks.py (which lists the changed files) is not beside the gate"
        section["reason"] = why
        section["personal_data"]["reason"] = why
        warnings.append(_warn("secret-scan-unmeasured", (
            f"the changed files were not scanned for secrets: {why}. Only the run's records in .agentic were "
            "scanned, so a secret in the change itself would not be caught here")))
    # Coverage limits are a standing state, not a warning (F-150): the run's own records in .agentic (.md and
    # .txt, no parser) give one on every gate run, so a WARNING here would teach people to skip warnings. They
    # are told as a NOTE line and in the section's notes, as the secret scan command line does, and every path
    # and reason stays in secret_scan.coverage_limits.
    if coverage:
        note = redact_secrets("secret scan coverage: parsed secret coverage is unverified for "
                              + _SCAN.coverage_note(coverage)
                              + ". See secret_scan.coverage_limits for every path and reason.")
        print(f"NOTE: {note}", file=sys.stderr, flush=True)
        section["notes"] = [note]
    if truncated:
        warnings.append(_warn("secret-scan-truncated", (
            f"scanned only the first {SECRET_SCAN_MAX_BYTES} bytes of: {_named(truncated)}")))
    return failures, warnings, section


# ── a new test must fail on the old code (card lesson-check-must-be-seen-red) ───────
#
# Each test file the change adds or modifies (harness_checks.is_test_path, the rule
# that makes a hunk a check addition, with a test file name) runs inside a COPY of the
# baseline snapshot that has only the change's test files applied, through the same
# pieces `awbp admit` runs a proposed check on the old code with: the scratch copy,
# project_detect.check_command for the per file command, harness_checks.run, and
# check_admission.classify_failure. Never in the working tree or the snapshot itself.
NEW_TEST_TIMEOUT = 60       # seconds per test file run on the old code
NEW_TEST_MAX_FILES = 10     # test files run per gate run; the rest are named, not run
RED, GREEN, NOT_RUN = "red on old code", "green on old code", "could not run"
NEW_TEST_RULE = ("a new or changed test must fail on the code before the change, or it does not show the change "
                 "works. Green on the old code FAILS the gate when a requirement's proof cites the test, and is a "
                 "warning otherwise (a refactor or a characterisation test is meant to pass on both). Could not "
                 "run is never counted as red.")
_MISSING_NAME = (
    re.compile(r"No module named '?([A-Za-z_][\w.]*)'?"),
    re.compile(r"cannot import name '(\w+)'"),
    re.compile(r"has no attribute '(\w+)'"),
    re.compile(r"name '(\w+)' is not defined"),
    re.compile(r"Cannot find module '([^']+)'"),
    re.compile(r"does not provide an export named '(\w+)'"),
)
_NO_TEST_RAN = re.compile(r"Ran 0 tests|collected 0 items|no tests ran|^# tests 0\b|^\S* tests 0\b", re.M | re.I)


def _admission_tools() -> tuple[Any, Any, str | None]:
    """(check_admission, project_detect, why they are missing or None), from beside the gate."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        import check_admission
        import project_detect
    except ImportError as error:
        return None, None, (f"the modules awbp admit runs checks on the old code with are not beside the gate "
                            f"({error.name or error}.py)")
    return check_admission, project_detect, None


def _defined_by_change(name: str, workspace: Path, baseline_dir: Path, product: list[str]) -> bool:
    """Does the change add `name`: a module file, or a definition in a non test file that
    the baseline copy of that file lacks?"""
    parts = [part for part in re.split(r"[./\\]", name) if part]
    if not parts:
        return False
    last = parts[-1]
    tail = "/".join(parts)
    definition = re.compile(rf"(?m)^\s*(?:async\s+)?(?:def|class)\s+{re.escape(last)}\b|^\s*{re.escape(last)}\s*[:=]"
                            rf"|\bfunction\s+{re.escape(last)}\b|\b(?:const|let|var)\s+{re.escape(last)}\b")
    for rel in product:
        stem = rel.rsplit(".", 1)[0]
        if (stem == tail or stem.endswith("/" + tail) or stem.endswith("/" + tail + "/__init__")
                or stem == tail + "/__init__") and not (baseline_dir / rel).is_file():
            return True
        try:
            now = (workspace / rel).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        if definition.search(now):
            before = baseline_dir / rel
            try:
                if not before.is_file() or not definition.search(before.read_text(encoding="utf-8-sig", errors="replace")):
                    return True
            except OSError:
                return True
    return False


def _errors_only(output: str) -> bool:
    """Whether the runner's own summary counts errors and no failures (unittest "FAILED (errors=1)", pytest
    "1 error" without "failed"): the test raised something other than an assertion, which admit's marker list
    would read as an assertion because of the word FAILED. One implementation, check_admission.errors_only."""
    import check_admission
    return check_admission.errors_only(output)


def _old_code_outcome(rel: str, output: str, code: int | None, workspace: Path, baseline_dir: Path,
                      product: list[str], classify: Any) -> tuple[str, str]:
    """(outcome, why) for one test file's run on the old code."""
    if code is None:
        return NOT_RUN, f"the run did not finish: {redact_secrets(output).strip()[-200:]}"
    no_test = (NOT_RUN, "the runner found no test in the file, so nothing ran")
    if code == 0:
        return no_test if _NO_TEST_RAN.search(output) else (GREEN, "every test in it passes on the code before the change")
    missing = [match.group(1) for pattern in _MISSING_NAME for match in pattern.finditer(output)]
    if missing:
        ours = [name for name in missing if _defined_by_change(name, workspace, baseline_dir, product)]
        if ours:
            return RED, f"fails because {ours[0]}, which the change adds, does not exist on the old code"
        return NOT_RUN, (f"fails because {missing[0]} is missing, and the change does not add it (a missing "
                         "package, runner or helper, not the code under test)")
    if re.search(r"\bSyntaxError\b", output) and Path(rel).name in output:
        return NOT_RUN, "the test file itself does not parse"
    if _NO_TEST_RAN.search(output):
        return no_test      # Python 3.12 unittest and pytest exit 5 when no test ran; 3.11 unittest exits 0
    kind = "error" if _errors_only(output) else classify(output)
    if kind == "assertion":
        return RED, "fails by assertion on the old code"
    return NOT_RUN, f"failed without an assertion ({kind}): {redact_secrets(output).strip()[-200:]}"


def _test_command(project_detect: Any, project: dict[str, Any], rel: str, workspace: Path) -> Any:
    """project_detect.check_command for `rel`, except that a Python file with no
    `__main__` block run as a plain script would run nothing and exit 0, which would read
    as green. The file's own style decides, not the detected runner (a repository with
    tests/test_*.py and no pytest config is detected as unittest even when its files are
    plain pytest functions): a file that imports unittest goes through `python3 -m unittest
    <path>`, and any other through `python3 -m pytest -q <path>` (a missing pytest then fails
    as could not run, never as green)."""
    command = project_detect.check_command(project, rel)
    if command == ["python3", rel]:
        text = (workspace / rel).read_text(encoding="utf-8-sig", errors="replace")
        if "__main__" not in text:
            if (re.search(r"^\s*(?:import\s[^\n]*\bunittest\b|from\s+unittest\b)", text, re.M)
                    or "unittest.TestCase" in text):
                return ["python3", "-m", "unittest", rel]
            return ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", rel]
    return command


def _cited_tests(paths: list[str], ledger: dict[str, Any], evidence: dict[str, Any],
                 coverage: dict[str, Any] | None, check_suite: dict[str, Any] | None) -> dict[str, list[str]]:
    """{test path: requirement ids whose proof cites it}. A proof cites a test file when
    the path (either slash, or as a dotted module) is in the command or path of a verified
    evidence row's item, or in the command or pinned files of a check that proves the
    requirement in the coverage manifest."""
    texts: dict[str, list[str]] = {}
    rids = {str(row.get("id")) for row in ledger.get("requirements") or [] if isinstance(row, dict)}
    for row in evidence.get("requirements") or []:
        if not isinstance(row, dict) or str(row.get("requirement_id")) not in rids or row.get("status") != "verified":
            continue
        for item in row.get("evidence") or []:
            if isinstance(item, dict):
                command = item.get("command")
                texts.setdefault(str(row["requirement_id"]), []).append(
                    " ".join(map(str, command)) if isinstance(command, list) else str(command or ""))
                texts[str(row["requirement_id"])].append(str(item.get("path") or ""))
    checks = {str(c.get("id")): c for c in (check_suite or {}).get("checks") or [] if isinstance(c, dict)}
    for row in (coverage or {}).get("verified") or []:
        for proving in row.get("checks") or []:
            check = checks.get(str(proving.get("check"))) or {}
            command = check.get("command")
            texts.setdefault(str(row.get("id")), []).append(
                " ".join(map(str, command)) if isinstance(command, list) else str(command or ""))
            texts[str(row.get("id"))] += [str(f.get("path")) for f in check.get("files") or [] if isinstance(f, dict)]
    cited: dict[str, list[str]] = {}
    for rel in paths:
        forms = {rel, rel.replace("/", "\\"), rel.rsplit(".", 1)[0].replace("/", ".")}
        # a whole token only: tests/test_pricing.py is not cited by tests.test_pricing_extra
        bounded = [re.compile(r"(?<![\w-])" + re.escape(form) + r"(?![\w-])") for form in forms if form]
        for rid, rows in texts.items():
            if any(pattern.search(text) for text in rows for pattern in bounded):
                cited.setdefault(rel, []).append(rid)
    return cited


def _new_tests_red(workspace: Path, measured: dict[str, Any] | None, unmeasured: str | None,
                   ledger: dict[str, Any], evidence: dict[str, Any], coverage: dict[str, Any] | None,
                   check_suite: dict[str, Any] | None, reexecute: bool
                   ) -> tuple[list[Finding], list[Finding], dict[str, Any]]:
    """(failures, warnings, the `new_tests_red` section). See NEW_TEST_RULE."""
    workspace = Path(workspace)
    section: dict[str, Any] = {"status": "not run", "tests": [], "timeout_seconds": NEW_TEST_TIMEOUT,
                               "cap": NEW_TEST_MAX_FILES, "rule": NEW_TEST_RULE}
    if measured is None:
        section["reason"] = f"the change could not be measured: {unmeasured}"
        return [], [], section
    harness = _harness_checks()
    folders = measured.get("test_dirs") or []
    test_material = [rel for rel in measured["files"] if harness.is_test_path(rel, folders)]
    runnable = [rel for rel in test_material if harness.TEST_FILE.match(rel.rsplit("/", 1)[-1])]
    section["applied_not_run"] = [rel for rel in test_material if rel not in runnable]
    if not runnable:
        section["reason"] = "the change adds or modifies no test file"
        return [], [], section
    if not reexecute:
        section["reason"] = "--no-reexecute: no command runs in this diagnostics mode"
        return [], [], section
    check_admission, project_detect, missing = _admission_tools()
    project_path = workspace / ".agentic" / "project.json"
    try:
        project = load(project_path) if project_path.is_file() else None
    except (OSError, ValueError):
        project = None
    baseline_dir = harness.baseline_dir_of(workspace)
    why = (missing or (None if isinstance(project, dict) and project_detect.test_command(project) else
                       "no test runner is known for this repository (.agentic/project.json from awbp init names none)")
           or (None if baseline_dir is not None else "the baseline snapshot is gone"))
    if why:
        section["reason"] = why
        return [], [_warn("new-test-could-not-run", (
            f"the new or changed test files were not run on the old code: {why}. Nothing shows they fail without "
            f"the change: {_named(runnable)}"))], section
    to_run, over_cap = runnable[:NEW_TEST_MAX_FILES], runnable[NEW_TEST_MAX_FILES:]
    product = [rel for rel in measured["files"] if not harness.is_test_path(rel, folders)]
    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="awbp-gate-old-code-") as scratch_root:
        scratch = Path(scratch_root) / "old-code"
        shutil.copytree(baseline_dir, scratch)
        for rel in test_material:
            target = scratch / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(workspace / rel, target)
        placed = harness.place_secrets(workspace, scratch) if hasattr(harness, "place_secrets") else []
        try:
            for rel in to_run:
                if rel.endswith(".py"):
                    try:
                        compile((workspace / rel).read_text(encoding="utf-8-sig", errors="replace"), rel, "exec")
                    except SyntaxError as error:
                        rows.append({"path": rel, "outcome": NOT_RUN,
                                     "why": f"the test file itself does not parse (SyntaxError, line {error.lineno})"})
                        continue
                try:
                    command = _test_command(project_detect, project, rel, workspace)
                except project_detect.UnrunnableCheck as error:
                    rows.append({"path": rel, "outcome": NOT_RUN, "why": str(error)})
                    continue
                code, stdout, stderr = harness.run(command, scratch, timeout=NEW_TEST_TIMEOUT)
                outcome, reason = _old_code_outcome(rel, stdout + "\n" + stderr, code, workspace, baseline_dir,
                                                    product, check_admission.classify_failure)
                rows.append({"path": rel, "outcome": outcome, "why": reason})
        finally:
            if hasattr(harness, "remove_placed"):
                harness.remove_placed(placed)
    cited = _cited_tests([row["path"] for row in rows], ledger, evidence, coverage, check_suite)
    for row in rows:
        if row["path"] in cited:
            row["cited_by"] = cited[row["path"]]
    section.update({"status": "ran", "tests": rows, "over_cap": over_cap})
    failures: list[Finding] = []
    warnings: list[Finding] = []
    for row in (r for r in rows if r["outcome"] == GREEN):
        text = (f"{row['path']} is green on the code before the change, so it does not show the change works. "
                + NEW_TEST_RULE)
        if row.get("cited_by"):
            failures.append({"id": "new-test-green-on-old-code", "reason": (
                f"{text} The proof of {', '.join(row['cited_by'])} cites it: make it fail without the change, or "
                "prove the requirement another way")})
        else:
            warnings.append(_warn("new-test-green-on-old-code", text))
    not_run = [row for row in rows if row["outcome"] == NOT_RUN]
    if not_run:
        warnings.append(_warn("new-test-could-not-run", (
            "these test files could not be run on the old code, so nothing shows they fail without the change "
            "(never counted as red): " + "; ".join(f"{row['path']} ({row['why']})" for row in not_run))))
    if over_cap:
        warnings.append(_warn("new-tests-cap", (
            f"only the first {NEW_TEST_MAX_FILES} test files (NEW_TEST_MAX_FILES) were run on the old code; "
            f"not run: {_named(over_cap)}")))
    return failures, warnings, section


# Synthesis item G6, owner ruling O5: the review record is advisory. These ids are only ever warnings; nothing
# here can add a failure, and any error reading the record or the repository leaves the section "unchecked".
REVIEW_WARNINGS = ("review-record-missing", "review-record-stale", "review-covers-older-diff",
                   "review-record-unreadable", "review-high-unaddressed")


def _review_record(workspace: Path) -> tuple[list[Finding], dict[str, Any]]:
    """The review record check from review.py beside this gate: (warnings, section). Never a failure (O5)."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        import review as review_module
    except Exception as error:  # noqa: BLE001  (a pack without review.py: report, never fail)
        return [], {"checked": False, "why": f"review.py is not beside the gate ({_error_text(error)})"}
    try:
        report = review_module.check_record(workspace)
    except Exception as error:  # noqa: BLE001  (not a git repository, no default branch: report, never fail)
        return [], {"checked": False, "why": _error_text(error)}
    warnings = [_warn(row["id"], row["reason"]) for row in report.get("warnings", [])
                if row.get("id") in REVIEW_WARNINGS]
    section = {"checked": True, "verdict": report.get("verdict"), "diff_sha256": report.get("diff_sha256"),
               "base_ref": report.get("base_ref"), "files": report.get("files"), "record": report.get("record"),
               "notes": report.get("notes", []), "advisory": "owner ruling O5: warnings only, never a failure"}
    return warnings, section


# ── client identifiers (synthesis item G3) and dependency names (G11) ──────────────
#
# Both read only what the change adds against the baseline snapshot, through the modules beside this gate
# that the pre-push hook and CI run too. A module missing from the pack is a named warning, never a guessed
# pass. Client identifiers: an identifier from the repository's own client registry in production code
# fails (clients live in configuration or the database); a branch on a client value and a UUID literal
# warn. Dependency names: a package the change adds that its registry does not have fails; a brand new
# package, a lookalike name and a registry that could not be asked warn. Registry calls are free public
# GETs with a timeout; --no-reexecute (diagnostics) asks no registry, so every package is "not checked".
DEPENDENCY_GATE_LOOKUPS = 20        # registry calls per gate run; the rest are "not checked"


def _beside_gate(name: str) -> tuple[Any, str | None]:
    """(the module `name` from beside this gate, None) or (None, why it is missing)."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    sys.dont_write_bytecode = True
    try:
        return __import__(name), None
    except ImportError as error:
        return None, f"{name}.py is not beside this gate ({error})"


def _changed_pairs(workspace: Path, unmeasured: str | None) -> tuple[list[tuple[str, str | None, str]] | None, str]:
    """([(path, its text in the baseline snapshot or None when new, its text now)] for each changed file outside
    .agentic, ""), or (None, why the change could not be read)."""
    harness = _harness_checks()
    if unmeasured is not None:
        return None, unmeasured
    if harness is None or not hasattr(harness, "changed_files"):
        return None, "harness_checks.py (which lists the changed files) is not beside the gate"
    baseline_dir = harness.baseline_dir_of(workspace)
    if baseline_dir is None:
        return None, "there is no complete baseline snapshot of the code before the change"
    rows: list[tuple[str, str | None, str]] = []
    for rel in harness.changed_files(baseline_dir, workspace):
        if rel.startswith(".agentic/"):
            continue
        try:
            after, _cut = _read_capped(workspace / rel)
            before = _read_capped(baseline_dir / rel)[0] if (baseline_dir / rel).is_file() else None
        except OSError:
            continue
        if _SCAN is not None and _SCAN.is_binary(rel, after, _PATTERNS):
            continue
        rows.append((rel, before, after))
    return rows, ""


def _client_identifiers(workspace: Path, unmeasured: str | None
                        ) -> tuple[list[Finding], list[Finding], dict[str, Any]]:
    """(failures, warnings, the `client_identifiers` section). See client_identifiers.py."""
    workspace = Path(workspace)
    module, missing = _beside_gate("client_identifiers")
    if module is None:
        return [], [_warn("client-identifier-check-unavailable", (
            f"{missing}; the change was not checked for client identifiers (the task pack should carry it)"))], {
            "status": "unavailable", "reason": missing}
    pairs, why = _changed_pairs(workspace, unmeasured)
    if pairs is None:
        return [], [_warn("client-identifier-unmeasured", f"the change was not checked for client identifiers: {why}")], {
            "status": "not run", "reason": why, "rule": module.RULE}
    registry = module.load_registry(workspace)
    # The client inventory is read from the Agent Hub (or its dated cache); an older pack's module has no reader.
    if hasattr(module, "attach_inventory"):
        registry = module.attach_inventory(registry, module.load_inventory())
    # The whole file is parsed (so formatting cannot hide a construct); only what the change added or changed counts.
    result = module.check_texts([(rel, after, module.added_line_numbers(before, after)) for rel, before, after in pairs],
                                registry, gate=True)
    failures: list[Finding] = []
    warnings: list[Finding] = []
    for row in result.blocking[:NAMED_AT_MOST]:
        failures.append({"id": "client-identifier-in-change", "reason": (
            f"{row['path']} line {row['line']}: {row['kind']} {row['value']}: {row['why']}. If this literal truly "
            f"belongs in this code, add the comment eg-allow-client: <why> on the line, or an allow entry with a "
            f"reason to {result.registry}")})
    if len(result.blocking) > NAMED_AT_MOST:
        failures.append({"id": "client-identifier-in-change", "reason": (
            f"and {len(result.blocking) - NAMED_AT_MOST} more (client_identifiers.findings lists every one)")})
    # The findings client_identifiers.severity only warns on: a UUID literal or a listed value in a comment.
    if result.warnings:
        warnings.append(_warn("client-identifier-shape", (
            "client facts may be hard coded in production code (warnings; a reviewer should confirm each is not one "
            "client's id, name or special case): " + "; ".join(
                f"{row['path']} line {row['line']} {row['kind']} {row['value']}"
                for row in result.warnings[:NAMED_AT_MOST]) + (
                f" and {len(result.warnings) - NAMED_AT_MOST} more" if len(result.warnings) > NAMED_AT_MOST else ""))))
    if result.allowed:
        warnings.append(_warn("client-identifier-allowed", "allowed with a reason, so a reviewer should confirm each: "
                              + "; ".join(f"{row['path']} line {row['line']} {row['value']} ({row['allowed']})"
                                          for row in result.allowed[:NAMED_AT_MOST])))
    for problem in result.problems:
        warnings.append(_warn("client-identifier-config", problem))
    # A repository with no client inventory has not opted in (it may serve one client, or be a library): it is told
    # on every run, as a NOTE line and in the section's notes, but that standing state is not a warning, or every
    # gate run there would carry the same warning and teach people to skip warnings. An empty, unsourced or stale
    # inventory is a repository that did opt in and is not being kept: a warning (client-identifier-inventory).
    # With the Agent Hub inventory attached, the standing state is no inventory configured here (no token or address):
    # a note (result.notes); unreachable, refused, stale, incomplete and a deprecated registry list are warnings.
    if getattr(registry, "inventory", None) is not None:
        notes = list(result.notes)
        warn_states = list(result.states)
    else:
        notes = list(result.states) if registry.path is None else []
        warn_states = [] if notes else list(result.states)
    for state in notes:
        print(f"NOTE: {redact_secrets(state)}", file=sys.stderr, flush=True)
    for state in warn_states:
        warnings.append(_warn("client-identifier-inventory", state))
    if result.not_read or result.unparsed:
        warnings.append(_warn("client-identifier-not-read", (
            "changed files this check could not read, so client identifiers there are NOT checked: "
            + module.not_read_text(result) + ("; " + "; ".join(result.unparsed[:NAMED_AT_MOST]) if result.unparsed
                                               else ""))))
    return failures, warnings, {
        "status": "checked", "registry": result.registry, "enforcement": result.mode,
        "identifiers": result.identifiers, "files_checked": result.files_checked,
        "files_left_out": result.files_skipped, "not_read": result.not_read, "unparsed": result.unparsed,
        "inventory": result.states, "notes": notes, "findings": result.blocking, "warnings": result.warnings,
        "allowed": result.allowed, "client_inventory": getattr(result, "inventory", None),
        "verdict": getattr(result, "verdict", None), "rule": module.RULE}


def _dependency_names(workspace: Path, unmeasured: str | None, reexecute: bool
                      ) -> tuple[list[Finding], list[Finding], dict[str, Any]]:
    """(failures, warnings, the `dependency_names` section). See dependency_names.py."""
    workspace = Path(workspace)
    module, missing = _beside_gate("dependency_names")
    if module is None:
        return [], [_warn("dependency-names-unavailable", (
            f"{missing}; new dependencies were not looked up (the task pack should carry it)"))], {
            "status": "unavailable", "reason": missing}
    pairs, why = _changed_pairs(workspace, unmeasured)
    if pairs is None:
        return [], [], {"status": "not run", "reason": why, "rule": module.RULE}
    manifests = [row for row in pairs if module.manifest_kind(row[0])]
    if not manifests:
        return [], [], {"status": "no manifest changed", "rule": module.RULE}
    try:
        registry = module.default_registry(offline=not reexecute)
        popular = module.load_popular()
    except module.CheckError as error:
        return [], [_warn("dependency-not-checked", f"new dependencies were not looked up: {error}")], {
            "status": "not run", "reason": str(error), "rule": module.RULE}
    result = module.check_manifests(manifests, registry=registry, settings=module.load_settings(workspace),
                                    popular=popular, max_lookups=DEPENDENCY_GATE_LOOKUPS)
    failures = [{"id": "dependency-not-in-registry", "reason": (
        f"{row['path']} line {row['line']}: {row['ecosystem']} package {row['name']}: {row['why']}")}
        for row in result.blocking]
    warnings: list[Finding] = []
    unchecked = [row for row in result.warnings if row["outcome"] == "not checked"]
    other = [row for row in result.warnings if row["outcome"] != "not checked"]
    if unchecked or result.not_checked:
        warnings.append(_warn("dependency-not-checked", (
            "these new packages or manifests were NOT checked, so nothing shows the packages exist (never counted as "
            "checked): " + "; ".join([f"{row['path']} {row['name']} ({row['why']})" for row in unchecked[:NAMED_AT_MOST]]
                                     + list(result.not_checked[:NAMED_AT_MOST])))))
    if other:
        warnings.append(_warn("dependency-name-warning", "; ".join(
            f"{row['path']} line {row['line']} {row['name']}: {row['outcome']}: {row['why']}"
            for row in other[:NAMED_AT_MOST])))
    for problem in result.problems:
        warnings.append(_warn("dependency-names-config", problem))
    return failures, warnings, {
        "status": "checked" if not (unchecked or result.not_checked) else "not all checked", "verdict": result.verdict,
        "manifests": result.manifests, "findings": result.findings, "not_checked": result.not_checked,
        "coverage": module.COVERAGE, "cooldown_days": module.COOLDOWN_DAYS, "rule": module.RULE}


def validate(ledger: dict[str, Any], evidence: dict[str, Any], workspace: Path,
             baseline: dict[str, Any] | None = None, task_path: Path | None = None,
             schema: dict[str, Any] | None = None, reexecute: bool = True,
             check_suite: dict[str, Any] | None = None,
             checkpoint: dict[str, Any] | None = None,
             handoff: dict[str, Any] | None = None,
             spec: dict[str, Any] | None = None,
             spec_freeze: dict[str, Any] | None = None,
             baseline_problems: list[str] | None = None) -> dict[str, Any]:
    """The gate's verdict. `baseline_problems` are protected-files failures found while
    loading baseline.json (missing, unreadable); main() passes them."""
    workspace = Path(workspace)
    problems = _evidence_problems(evidence)
    if problems:
        return _unreadable_evidence(ledger, problems)
    cache: dict[Any, tuple] = {}
    failures: list[Finding] = []
    warnings: list[Finding] = []

    failures += _ledger_structure(ledger, schema)
    found, noted, resolved_task = _task_hash(ledger, workspace, task_path)
    failures += found
    warnings += noted

    capabilities = set(evidence.get("capabilities") or [])
    lean = "harness-evidence" in capabilities
    failures += _anchored_profile(evidence, workspace)
    failures += _requirement_evidence(ledger, evidence, workspace, cache, reexecute, lean)
    failures += _ambiguities(ledger, evidence)
    failures += _verification_runs(evidence, workspace, cache, reexecute, lean)
    failures += [{"id": "protected-files", "reason": problem} for problem in baseline_problems or []]
    found, noted = _protected_anchor(baseline, workspace, baseline_problems)
    # One reason per problem: a file the anchor already failed is not failed again on
    # baseline.json's copy of its pin.
    anchored = {row["reason"] for row in found}
    failures += [row for row in _protected_files(baseline, workspace)
                 if f"{row['reason']} (pinned by the external anchor)" not in anchored]
    failures += found
    warnings += noted
    failures += _completion_claim(evidence, lean)

    loop = _verification_loop(capabilities, lean, evidence, check_suite, workspace, reexecute, failures)
    failures += loop["failures"]
    warnings += loop["warnings"]
    warnings += _unanchored_protected(baseline, loop["freeze_anchor"])
    warnings += _unanchored_task(workspace, loop["freeze_anchor"])
    warnings += _unprotected_files(baseline)
    check_suite = loop["check_suite"]

    failures += _continuity(capabilities, checkpoint, handoff)
    failures += _spec_first(evidence, spec, spec_freeze, workspace, resolved_task, cache, reexecute)
    failures += _scope_approval(capabilities, evidence)
    failures += _independent_verifier(capabilities, evidence, check_suite)
    execution = _execution_strategy()
    found, hygiene = _instrument_hygiene(check_suite)
    failures += found
    found, calibration = _calibration()
    failures += found
    found, coverage = _coverage(ledger, check_suite)
    failures += found
    found, proof = _requirement_proof(ledger, evidence, coverage, workspace, cache, reexecute, lean, check_suite)
    failures += found
    _annotate_coverage(coverage, proof, evidence)
    if proof and proof.get("weak"):
        warnings.append({"id": "requirement-proof-weak", "reason": "; ".join(
            f"{row['id']} ({row['by']}): {row['why']}" for row in proof["weak"])})
    noted, change, measured, unmeasured = _change(workspace, check_suite)
    warnings += noted
    noted, necessity = _necessity(workspace, measured, unmeasured)
    warnings += noted
    found, noted, secret_scan = _secret_scan(workspace, unmeasured)
    failures += found
    warnings += noted
    found, noted, new_tests = _new_tests_red(workspace, measured, unmeasured, ledger, evidence, coverage,
                                             check_suite, reexecute)
    failures += found
    warnings += noted
    found, noted, client_ids = _client_identifiers(workspace, unmeasured)
    failures += found
    warnings += noted
    found, noted, dependency_names = _dependency_names(workspace, unmeasured, reexecute)
    failures += found
    warnings += noted
    noted, review_record = _review_record(workspace)
    warnings += noted
    if _harness_checks() is None and any(_names_python3(key) for key in cache):
        warnings.append({"id": "gate-tooling", "reason": (
            "harness_checks.py is not beside this gate, so recorded python3 commands ran as written; on a "
            "host without python3 (Windows) they fail. The task pack should carry harness_checks.py.")})
    personal_data = secret_scan.pop("personal_data", None)
    extra: dict[str, Any] = {"requirement_proof": proof, "necessity": necessity, "secret_scan": secret_scan,
                             "personal_data": personal_data, "new_tests_red": new_tests,
                             "review_record": review_record, "client_identifiers": client_ids,
                             "dependency_names": dependency_names}
    if change is not None:
        extra["change"] = change
    else:
        extra["change_unmeasured"] = unmeasured
    return {
        "schema_version": 3,
        "verdict": "PASS" if not failures else "FAIL",
        "requirements": len(ledger.get("requirements", [])),
        "reexecuted_commands": len(cache),
        "failures": failures,
        "warnings": warnings,
        "completion_allowed": not failures,
        "mode": evidence.get("mode"),
        "capabilities": sorted(capabilities),
        "evidence_model": "harness-generated" if lean else "agent-recorded",
        "harness_evidence": loop["harness_evidence"],
        "freeze_anchor": loop["freeze_anchor"],
        "coverage_manifest": coverage,
        "execution_strategy": execution,
        "calibration": calibration,
        "instrument_hygiene": hygiene,
        "facts": _facts_summary(workspace),
        **extra,
    }


def _evidence_problems(evidence: Any) -> list[str]:
    """harness_checks.evidence_shape_problems when it is beside the gate (it is in every
    pack awbp writes); otherwise only the top level is checked."""
    harness = _harness_checks()
    if harness is not None and hasattr(harness, "evidence_shape_problems"):
        return harness.evidence_shape_problems(evidence)
    return [] if isinstance(evidence, dict) else ["the file must be one JSON object {...}"]


def _read_evidence(path: Path) -> tuple[Any, list[str]]:
    """(evidence.json parsed, its problems): an agent writes this file by hand, so a
    mistake in it is a FAIL that says what to fix, never a traceback and no result."""
    try:
        return load(path), []
    except json.JSONDecodeError as error:
        return None, [f"not valid JSON ({error.msg}, line {error.lineno} column {error.colno}); a trailing comma "
                      "or a missing quote is the usual cause"]


def _unreadable_evidence(ledger: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    """The result for an evidence.json the gate cannot read: FAIL, one failure naming
    every problem, and nothing else judged (a guess at what the file meant would be)."""
    return {
        "schema_version": 3,
        "verdict": "FAIL",
        "requirements": len(ledger.get("requirements", [])) if isinstance(ledger, dict) else 0,
        "reexecuted_commands": 0,
        "failures": [{"id": "evidence-json", "reason": (
            ".agentic/evidence.json cannot be read as evidence: " + "; ".join(problems)
            + ". Fix the file and run the gate again; nothing else was judged in this run.")}],
        "warnings": [],
        "completion_allowed": False,
        "evidence_model": "unreadable",
    }


def _load_baseline(path: Path | None) -> tuple[Any, list[str]]:
    """(baseline.json parsed, the problems loading it). A missing or unparseable file is
    (None, [why]): a protected-files FAIL in every mode, never a traceback and no result.
    Its shape is judged by _protected_files."""
    if path is None:
        return None, []
    if not path.is_file():
        return None, ["baseline.json is missing: awbp task writes it into .agentic, and without it the "
                      "protected files (the task file and the files in the test folders) cannot be checked"]
    try:
        return load(path), []
    except (OSError, ValueError) as error:
        return None, [f"baseline.json is unreadable ({_error_text(error)}), so the protected files (the task "
                      "file and the files in the test folders) cannot be checked"]


def _names_python3(command: Any) -> bool:
    first = command[0] if isinstance(command, tuple) and command else command
    return isinstance(first, str) and first.strip().split(" ", 1)[0] == "python3"


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--check-suite", type=Path, help="frozen independent check suite (defaults to check-suite.json beside the gate)")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--task", type=Path, help="task file to verify task_sha256 against")
    parser.add_argument("--spec", type=Path, help="filled spec.json (defaults to spec.json beside the gate)")
    parser.add_argument("--spec-freeze", type=Path, help="freeze record written by spec_synthesis validate --freeze")
    parser.add_argument("--no-reexecute", action="store_true", help="skip subprocess re-execution (diagnostics only)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    evidence, problems = _read_evidence(args.evidence)
    baseline, baseline_problems = _load_baseline(args.baseline)
    result = _unreadable_evidence(load(args.ledger), problems) if problems else validate(
        load(args.ledger),
        evidence,
        args.workspace,
        baseline,
        baseline_problems=baseline_problems,
        task_path=args.task,
        reexecute=not args.no_reexecute,
        check_suite=load(args.check_suite) if args.check_suite else None,
        checkpoint=load(args.checkpoint) if args.checkpoint else None,
        handoff=load(args.handoff) if args.handoff else None,
        spec=load(args.spec) if args.spec else None,
        spec_freeze=load(args.spec_freeze) if args.spec_freeze else None,
    )
    rendered = json.dumps(redact_secrets(result), ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["completion_allowed"] else 1)


if __name__ == "__main__":
    main()
