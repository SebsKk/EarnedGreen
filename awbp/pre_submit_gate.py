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
    a silent PASS.
Any missing, mismatched, or failing re-execution turns the verdict into FAIL.

Requirements are CAPABILITY-driven (evidence.capabilities), not mode-rank
driven: the mode string is informational.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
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
        for probe in (candidate, workspace / candidate):
            if probe.is_file():
                resolved_task = probe
                break
    declared_sha = ledger.get("task_sha256")
    if resolved_task and resolved_task.is_file():
        actual_sha = task_text_sha256(resolved_task)
        if declared_sha and actual_sha != declared_sha:
            failures.append({"id": "task-sha256", "reason": f"ledger task_sha256 does not match {resolved_task}"})
    elif task_path is not None:
        failures.append({"id": "task-sha256", "reason": f"task file not found for verification: {task_path}"})
    else:
        warnings.append({"id": "task-sha256", "reason": "task file not resolvable; sha256 not independently verified"})
    return failures, warnings, resolved_task


def _requirement_row(req: dict[str, Any], row: dict[str, Any] | None, workspace: Path,
                     cache: dict[Any, tuple], reexecute: bool) -> list[Finding]:
    """One requirement's agent-recorded evidence row: verified with evidence the gate
    can re-run, or not_applicable with a reason."""
    failures: list[Finding] = []
    if not row:
        failures.append({"id": req["id"], "reason": "missing evidence row"})
        return failures
    status = row.get("status")
    if status == "not_applicable":
        if not str(row.get("reason", "")).strip():
            failures.append({"id": req["id"], "reason": "not_applicable without reason"})
        return failures
    if status != "verified":
        failures.append({"id": req["id"], "reason": f"status is {status or 'missing'}, not verified"})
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
        failures.append({"id": req["id"], "reason": "missing evidence kinds: " + ", ".join(missing)})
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
            failures.append({"id": ambiguity["id"], "reason": "material ambiguity lacks an authoritative resolution"})
    return failures


def _verification_runs(evidence: dict[str, Any], workspace: Path, cache: dict[Any, tuple],
                       reexecute: bool, lean: bool) -> list[Finding]:
    """(a)+(b) Verification runs must be present, claim success, and re-execute
    successfully. In lean mode the suite re-run replaces them (guarded in
    _verification_loop: a suite with no executable checks re-requires them)."""
    failures: list[Finding] = []
    runs = evidence.get("verification_runs", [])
    if not runs and not lean:
        failures.append({"id": "verification-runs", "reason": "no verification command recorded"})
    for run in runs:
        _verify_command_entry(run, "verification-runs", workspace, cache, failures, reexecute)
    return failures


def _protected_files(baseline: dict[str, Any] | None, workspace: Path) -> list[Finding]:
    """Files baseline.json pinned at task time (the task text, the repo's tests) are unchanged."""
    failures: list[Finding] = []
    if baseline:
        for protected in baseline.get("protected_files", []):
            target = workspace / protected["path"]
            if not target.exists() or sha256(target) != protected["sha256"]:
                failures.append({"id": "protected-files", "reason": f"protected file changed: {protected['path']}"})
    return failures


def _completion_claim(evidence: dict[str, Any], lean: bool) -> list[Finding]:
    """Agent-recorded evidence ends with a completion claim marked ready."""
    claim = evidence.get("completion_claim", {})
    if not lean and claim.get("status") != "ready":
        return [{"id": "completion-claim", "reason": "completion_claim.status must be ready"}]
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
                              "admitted checks deleted together with their re-freeze record")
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
                executable_kinds = {"acceptance", "differential", "property", "finding"}
                if lean and not any(row.get("kind") in executable_kinds for row in check_suite.get("checks", [])):
                    # Lean evidence stands on the suite; a suite with nothing
                    # executable proves nothing, so the classic requirement
                    # returns: the agent must record at least one runnable
                    # verification.
                    if not evidence.get("verification_runs"):
                        failures.append({"id": "verification-runs", "reason": "lean evidence requires an executable check in the suite or at least one recorded verification command"})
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
            return [{"id": "scope-approval", "reason": "critical mode requires recorded human scope approval"}]
    return []


def _independent_verifier(capabilities: set[str], evidence: dict[str, Any],
                          check_suite: dict[str, Any] | None) -> list[Finding]:
    """Critical mode: an independent verifier PASSed, and its findings reached the suite."""
    failures: list[Finding] = []
    if "independent-verifier" in capabilities:
        verifier = evidence.get("independent_verification", {})
        if verifier.get("status") != "PASS" or not str(verifier.get("verifier_profile", "")).strip():
            failures.append({"id": "independent-verification", "reason": "critical mode requires an independent PASS with verifier profile"})
        # Inert-verdict fix: verifier findings must be ingested into the check
        # suite (where they stay blocking until resolved with re-executable
        # proof). A findings file that never reached the suite is a FAIL.
        findings_path = HERE / "verifier-findings.json"
        if findings_path.is_file():
            finding_ids = {f"finding:{row.get('id')}" for row in load(findings_path).get("findings", [])}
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
    "a check that exercises it and names it (\"requirement_ref\": \"{rid}\"), admitted with awbp author "
    "then awbp admit or appended to .agentic/check-suite.json (never with \"authored_by\": \"harness\": "
    "that changes the frozen digest and fails the gate for integrity); or an entry in evidence.json \"requirements\": "
    "{{\"requirement_id\": \"{rid}\", \"status\": \"verified\", \"evidence\": [{{\"kind\": \"test\", "
    "\"command\": \"<a command that fails without it>\", \"exit_code\": 0}}]}} (the gate re-runs the "
    "command); or {{\"requirement_id\": \"{rid}\", \"status\": \"not_applicable\", \"reason\": \"<why>\"}}. "
    "The requirement: {statement}")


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
                    "Freeze a check that does with awbp author then awbp admit (its vacuity gate), or record "
                    "a verified row whose test command fails on the code before the change")})
            continue
        row = rows.get(rid)
        if row is None:
            statement = str(req.get("statement", req.get("text", "")))
            failures.append({"id": rid, "reason": UNPROVEN.format(
                rid=rid, statement=statement if len(statement) <= 160 else statement[:157] + "...")})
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
        return f"awbp {' '.join(args)} (python -B <Earned Green checkout>/awbp/awbp.py {' '.join(args)})"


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


def validate(ledger: dict[str, Any], evidence: dict[str, Any], workspace: Path,
             baseline: dict[str, Any] | None = None, task_path: Path | None = None,
             schema: dict[str, Any] | None = None, reexecute: bool = True,
             check_suite: dict[str, Any] | None = None,
             checkpoint: dict[str, Any] | None = None,
             handoff: dict[str, Any] | None = None,
             spec: dict[str, Any] | None = None,
             spec_freeze: dict[str, Any] | None = None) -> dict[str, Any]:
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
    failures += _requirement_evidence(ledger, evidence, workspace, cache, reexecute, lean)
    failures += _ambiguities(ledger, evidence)
    failures += _verification_runs(evidence, workspace, cache, reexecute, lean)
    failures += _protected_files(baseline, workspace)
    failures += _completion_claim(evidence, lean)

    loop = _verification_loop(capabilities, lean, evidence, check_suite, workspace, reexecute, failures)
    failures += loop["failures"]
    warnings += loop["warnings"]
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
    if _harness_checks() is None and any(_names_python3(key) for key in cache):
        warnings.append({"id": "gate-tooling", "reason": (
            "harness_checks.py is not beside this gate, so recorded python3 commands ran as written; on a "
            "host without python3 (Windows) they fail. The task pack should carry harness_checks.py.")})
    extra: dict[str, Any] = {"requirement_proof": proof, "necessity": necessity}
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
    result = _unreadable_evidence(load(args.ledger), problems) if problems else validate(
        load(args.ledger),
        evidence,
        args.workspace,
        load(args.baseline) if args.baseline else None,
        task_path=args.task,
        reexecute=not args.no_reexecute,
        check_suite=load(args.check_suite) if args.check_suite else None,
        checkpoint=load(args.checkpoint) if args.checkpoint else None,
        handoff=load(args.handoff) if args.handoff else None,
        spec=load(args.spec) if args.spec else None,
        spec_freeze=load(args.spec_freeze) if args.spec_freeze else None,
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["completion_allowed"] else 1)


if __name__ == "__main__":
    main()
