#!/usr/bin/env python3
"""The check suite's freeze anchor has a second copy OUTSIDE the workspace.

Owner decision (issue-refreeze-anchor-in-agentic): the pre-submit gate verified
the suite against the digest in .agentic/enforcement.json plus the chain of
harness re-freezes stored in the suite itself. Both live where the agent works,
so an agent that deleted every admitted check together with the in-suite
`refreezes` record landed back on the task-time digest and passed.

Required now:
  * `awbp task` (prepare_context) writes the freeze digest to
    <AWBP_ANCHOR_DIR or ~/.earned-green/anchors>/<key>/anchor.json, where <key>
    is a short hash of the resolved workspace path;
  * every harness re-freeze (awbp admit, ingest-findings) appends its step there;
  * the gate requires the suite's chain to match that external record, so the
    deletion above FAILS, legitimate additions PASS, hand edits still FAIL;
  * no external anchor: fall back to today's check with one plain WARNING line;
  * a new awbp task for the same workspace starts a fresh record and keeps the
    previous one alongside.

The anchor also pins baseline.json's protected files (review round6c): a version 2
record stores the list itself, the gate checks each anchored file and names it, a
version 2 record missing its fields or a pack that cannot verify it FAILs, a missing
or malformed baseline.json is a clean FAIL, a missing anchor is a named WARNING, and a
second awbp task carries a test changed without a commit since the previous pin
(a WARNING in every mode, owner ruling T1; a committed edit, a test deleted in a commit
and a changed task text are not flagged). The test folder awbp init detects (test/ here)
is protected like tests/. Round 3: in a git repository only tracked test files are pinned
and caches never; evidence.json's mode and capabilities are held to the anchor; the carry
follows the previous record's own paths; git status decides what is committed (CRLF,
non-ASCII names, a subfolder workspace, a submodule); warnings are capped at 20 names.
Round 4: a warning when no anchor can be read even with verification-loop removed; an
empty tracked set falls back to what git does not ignore and awbp task says what is left
out; tool state is never pinned; schema 2 without mode and capabilities FAILs.

Every fixture writes its anchors under AWBP_ANCHOR_DIR in a temp folder, with HOME,
USERPROFILE, TEMP and TMP there too; the test also proves nothing landed under the
real home for its workspaces.

    python -B tests/test_owner_external_anchor.py
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import check_authoring      # noqa: E402
import harness_checks       # noqa: E402
import prepare_context      # noqa: E402
import pre_submit_gate      # noqa: E402
import project_detect       # noqa: E402

PASS, FAIL = [], []
REAL_HOME_ANCHORS = Path.home() / ".earned-green" / "anchors"
DETECTED = {"test": {"command": ["python3", "-m", "unittest"], "runner": "unittest"}}


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def key_for(ws: Path) -> str:
    """The owner's rule, stated independently of the implementation."""
    return hashlib.sha256(os.path.normcase(str(ws.resolve())).encode("utf-8")).hexdigest()[:16]


WORKSPACES: list[Path] = []


def workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text(
        "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
        encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    task = ws / ".agentic" / "task.md"
    task.parent.mkdir(parents=True)
    task.write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
    prepare(ws)
    WORKSPACES.append(ws)
    return ws


def prepare(ws: Path) -> dict:
    return prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode="standard")


def anchor_file(anchors: Path, ws: Path) -> Path:
    return anchors / key_for(ws) / "anchor.json"


def gate(ws: Path) -> tuple[list[str], dict, str]:
    """(check-suite integrity failures, full result, stderr) from the pack's own gate."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    completed = subprocess.run(
        [sys.executable, "-B", str(ws / ".agentic" / "pre_submit_gate.py"),
         "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
         "--evidence", str(ws / ".agentic" / "evidence.json"),
         "--workspace", str(ws), "--no-reexecute"],
        cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return [f"gate produced no JSON: {completed.stderr[-300:]}"], {}, completed.stderr
    problems = [row["reason"] for row in result["failures"] if row["id"].startswith("check-suite")]
    return problems, result, completed.stderr


def protected(ws: Path) -> list[str]:
    """protected-files failures from the pack's own gate, run with the baseline as the launcher does."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    completed = subprocess.run(
        [sys.executable, "-B", str(ws / ".agentic" / "pre_submit_gate.py"),
         "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
         "--evidence", str(ws / ".agentic" / "evidence.json"),
         "--baseline", str(ws / ".agentic" / "baseline.json"),
         "--workspace", str(ws), "--no-reexecute"],
        cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return [f"gate produced no JSON: {completed.stderr[-300:]}"]
    return [row["reason"] for row in result["failures"] if row["id"] == "protected-files"]


def admission_result() -> dict:
    return {
        "checks": [{"id": "value-is-two", "kind": "acceptance", "script": "checks/test_value.py",
                    "requirement_ref": "REQ-1", "expectation": "red-before-green-after"}],
        "files": {"checks/test_value.py": "import mod\nassert mod.value() == 2\n"},
    }


def admit(ws: Path) -> None:
    """What `awbp admit` does once a check is admitted: merge, materialize, dump."""
    suite_path = ws / ".agentic" / "check-suite.json"
    result = admission_result()
    merged = check_authoring.merge(load(suite_path), result, DETECTED)
    check_authoring.materialize(result, ws)
    dump(suite_path, merged)


def ingest(ws: Path) -> int:
    findings = ws.parent / "findings.json"
    dump(findings, {"findings": [{"id": "F1", "claim": "an edge case is unhandled"}]})
    return subprocess.run(
        [sys.executable, "-B", str(ws / ".agentic" / "verification_loop.py"), "ingest-findings",
         "--suite", str(ws / ".agentic" / "check-suite.json"), "--findings", str(findings)],
        cwd=ws, capture_output=True, text=True).returncode


def rehash(suite: dict) -> dict:
    suite["harness_freeze_sha256"] = harness_checks.harness_freeze_sha256(suite)
    return suite


def refused(problems: list[str]) -> bool:
    """A real freeze refusal, never a crashed gate counted as one."""
    return any("suite freeze digest does not match" in p for p in problems) and not any(
        p.startswith("gate produced no JSON") for p in problems)


def warning_lines(stderr: str) -> list[str]:
    return [line for line in stderr.splitlines() if line.startswith("WARNING")]


SANDBOXED = ("AWBP_ANCHOR_DIR", "HOME", "USERPROFILE", "TEMP", "TMP")
ANCHORED_CHANGE = "protected file changed: {} (pinned by the external anchor)"


def run_gate(ws: Path, baseline: bool = True) -> tuple[int, dict, str]:
    """(exit code, result, stderr) from the pack's own gate, with the baseline as the launcher passes it."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    command = [sys.executable, "-B", str(ws / ".agentic" / "pre_submit_gate.py"),
               "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
               "--evidence", str(ws / ".agentic" / "evidence.json"),
               "--workspace", str(ws), "--no-reexecute"]
    if baseline:
        command += ["--baseline", str(ws / ".agentic" / "baseline.json")]
    completed = subprocess.run(command, cwd=ws, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=env)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        result = {}
    return completed.returncode, result, completed.stderr


def reasons(result: dict, finding_id: str, key: str = "failures") -> list[str]:
    return [row["reason"] for row in result.get(key, []) if row.get("id") == finding_id]


def clean_fail(code: int, result: dict, stderr: str) -> bool:
    """A FAIL the gate reported as a result, never a traceback."""
    return code == 1 and result.get("verdict") == "FAIL" and "Traceback" not in stderr


def writable_then_retry(function, path, _info) -> None:
    """rmtree's onerror: git writes its objects read-only, which Windows will not delete."""
    os.chmod(path, 0o700)
    function(path)


def git(ws: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(ws), *args], capture_output=True, text=True, check=True)


def git_repo(ws: Path, tests: str = "tests") -> None:
    """Make the workspace a git repository with its source and tests committed (config set locally only)."""
    git(ws, "init", "-q")
    git(ws, "config", "user.email", "fixture@example.invalid")
    git(ws, "config", "user.name", "fixture")
    git(ws, "config", "core.autocrlf", "false")
    git(ws, "add", "mod.py", tests)
    git(ws, "commit", "-q", "-m", "fixture")


def weaken(ws: Path) -> None:
    test_file = ws / "tests" / "test_a.py"
    test_file.write_text(test_file.read_text(encoding="utf-8").replace("assertTrue(True)", "assertTrue(1)"),
                         encoding="utf-8")


def retask(ws: Path, mode: str = "standard") -> tuple[int, str, str]:
    """A second `awbp task` here, through prepare_context's own command line (what awbp task runs)."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    completed = subprocess.run(
        [sys.executable, "-B", str(HERE / "prepare_context.py"), "--task-file", str(ws / ".agentic" / "task.md"),
         "--workspace", str(ws), "--force-mode", mode],
        cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return completed.returncode, completed.stdout, completed.stderr


def protected_anchor_cases(root: Path, anchors: Path) -> None:
    """Items 1 to 6 and 9 of the protected-files hardening (review round6c)."""
    # 1. the anchor stores the protected list itself, schema 2, both fields always
    ws = workspace(root / "v2-record")
    record = load(anchor_file(anchors, ws))
    rows = harness_checks.protected_rows(load(ws / ".agentic" / "baseline.json"))
    check("the anchor record is schema_version 3", record.get("schema_version") == 3, str(record)[:200])
    check("the anchor stores the protected list as sorted [path, SHA256] pairs",
          record.get("protected_files") == rows == sorted(rows) and ["tests/test_a.py", prepare_context.digest(
              ws / "tests" / "test_a.py")] in rows and [".agentic/task.md", prepare_context.digest(
              ws / ".agentic" / "task.md")] in rows, str(record.get("protected_files")))
    check("the anchor keeps protected_sha256, the digest of that list",
          record.get("protected_sha256") == harness_checks.protected_digest(load(ws / ".agentic" / "baseline.json")),
          str(record)[:300])
    bare = root / "bare"
    bare.mkdir()
    harness_checks.start_anchor(bare, "ABC", [])
    empty = load(anchor_file(anchors, bare))
    check("an empty protected list still writes both fields",
          empty.get("protected_files") == [] and empty.get("protected_sha256") == harness_checks.protected_digest({})
          and empty.get("schema_version") == 3, str(empty)[:300])

    # 2. each anchored file is checked directly and named; the lists must agree
    ws = workspace(root / "file-named")
    (ws / "tests" / "test_a.py").unlink()
    found = protected(ws)
    check("a deleted protected file fails on the anchor, naming it",
          ANCHORED_CHANGE.format("tests/test_a.py") in found, str(found))
    ws = workspace(root / "row-added")
    baseline_path = ws / ".agentic" / "baseline.json"
    baseline = load(baseline_path)
    baseline["protected_files"].append({"path": "mod.py", "sha256": prepare_context.digest(ws / "mod.py")})
    dump(baseline_path, baseline)
    found = protected(ws)
    check("a row added to baseline.json fails, naming the added path",
          any("pinned at task time" in p and "added mod.py" in p for p in found), str(found))

    # 3. a version 3 record without its fields is a FAIL; only version 1 is old
    for field in ("protected_sha256", "protected_files", "capabilities", "mode"):
        ws = workspace(root / f"v3-no-{field}")
        record_path = anchor_file(anchors, ws)
        record = load(record_path)
        record.pop(field, None)
        dump(record_path, record)
        found = protected(ws)
        check(f"{field} removed from a version 3 record: gate FAILS",
              any("schema_version 3" in p and field in p for p in found), str(found))
    ws = workspace(root / "v1-old")
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    for field in ("protected_sha256", "protected_files"):
        record.pop(field, None)
    record["schema_version"] = 1
    dump(record_path, record)
    check("a version 1 record with neither field (written before the pin): no protected-files finding",
          protected(ws) == [], str(protected(ws)))
    warned = reasons(run_gate(ws)[1], "protected-files-anchor", "warnings")
    check("a version 1 record paired with this pack: a WARNING that it pins no protected files (downgrade)",
          any("schema_version 1" in w and "pins no protected files" in w for w in warned), str(warned))
    ws = workspace(root / "v1-digest-only")
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    record.pop("protected_files", None)
    record["schema_version"] = 1
    dump(record_path, record)
    check("a version 1 record with only the digest: a clean workspace passes", protected(ws) == [], str(protected(ws)))
    weaken(ws)
    baseline_path = ws / ".agentic" / "baseline.json"
    baseline = load(baseline_path)
    for row in baseline["protected_files"]:
        if row["path"] == "tests/test_a.py":
            row["sha256"] = prepare_context.digest(ws / "tests" / "test_a.py")
    dump(baseline_path, baseline)
    found = protected(ws)
    check("a version 1 digest-only record: an edited test relabelled in baseline.json FAILs on the digest",
          any("pinned at task time" in p for p in found), str(found))
    ws = workspace(root / "unreadable")
    anchor_file(anchors, ws).write_text("{not json", encoding="utf-8")
    code, result, stderr = run_gate(ws)
    check("an unreadable anchor: handled as before (the suite check fails it), no traceback",
          any("unreadable" in p for p in reasons(result, "check-suite-integrity")) and "Traceback" not in stderr,
          str(result.get("failures"))[:400] + stderr[-300:])

    # 4. no anchor: the warning names the protected files checked only in the workspace
    ws = workspace(root / "anchor-deleted")
    shutil.rmtree(anchors / key_for(ws))
    code, result, stderr = run_gate(ws)
    named = reasons(result, "protected-files-anchor", "warnings")
    check("whole anchor deleted: a protected-files-anchor warning names the protected files",
          len(named) == 1 and "tests/test_a.py" in named[0] and ".agentic/task.md" in named[0]
          and "inside the workspace" in named[0], str(result.get("warnings"))[:600])
    check("whole anchor deleted: the warning is printed as a WARNING line",
          any(line.startswith("WARNING: no external anchor, so baseline.json") for line in stderr.splitlines()),
          stderr[-400:])

    # 5. a pack harness_checks that cannot verify a version 2 record is a FAIL
    ws = workspace(root / "verifier-renamed")
    pack = ws / ".agentic" / "harness_checks.py"
    pack.write_text(pack.read_text(encoding="utf-8").replace("def verify_protected_anchor(", "def _renamed_away("),
                    encoding="utf-8")
    found = protected(ws)
    check("verify_protected_anchor renamed in the .agentic copy: gate FAILS",
          any("cannot verify the anchored protected files" in p for p in found), str(found))
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    for field in ("protected_sha256", "protected_files"):
        record.pop(field, None)
    record["schema_version"] = 1
    dump(record_path, record)
    check("verifier renamed, version 1 record: still the quiet skip", protected(ws) == [], str(protected(ws)))

    # 6. a missing or malformed baseline.json is a clean FAIL, never a traceback
    for mode in ("standard", "lite"):
        ws = root / f"baseline-gone-{mode}"
        ws_made = workspace(ws) if mode == "standard" else lite_workspace(ws)
        (ws_made / ".agentic" / "baseline.json").unlink()
        code, result, stderr = run_gate(ws_made)
        check(f"{mode}: baseline.json deleted: a clean FAIL naming it, no traceback",
              clean_fail(code, result, stderr)
              and any("baseline.json is missing" in p for p in reasons(result, "protected-files")),
              f"exit {code}; {str(result.get('failures'))[:300]}; {stderr[-300:]}")
    ws = workspace(root / "baseline-malformed")
    baseline_path = ws / ".agentic" / "baseline.json"
    good = load(baseline_path)
    cases = [({"protected_files": 5}, "must be a list"), ([1, 2], "must be one JSON object"),
             ({"protected_files": ["tests/test_a.py", *good["protected_files"]]}, "protected_files[0]")]
    for value, expected in cases:
        dump(baseline_path, value)
        code, result, stderr = run_gate(ws)
        check(f"malformed baseline.json {json.dumps(value)[:40]}: one clean FAIL naming the malformation",
              clean_fail(code, result, stderr) and len(reasons(result, "protected-files")) == 1
              and any(expected in p for p in reasons(result, "protected-files")),
              f"exit {code}; {str(result.get('failures'))[:300]}; {stderr[-300:]}")
    baseline_path.write_text("{not json", encoding="utf-8")
    code, result, stderr = run_gate(ws)
    found = reasons(result, "protected-files")
    check("unparseable baseline.json: a clean FAIL that says unreadable, not missing", clean_fail(code, result, stderr)
          and any("baseline.json is unreadable" in p for p in found) and not any("missing" in p for p in found),
          f"exit {code}; {found}; {stderr[-300:]}")
    (ws / ".agentic" / "baseline.json").unlink()
    found = reasons(run_gate(ws)[1], "protected-files")
    check("baseline.json deleted in an anchored task: 'missing' is said once",
          sum("missing" in p for p in found) == 1, str(found))

    # 9. messages name the anchor by $AWBP_ANCHOR_DIR, never by a machine path
    ws = workspace(root / "display")
    shown = harness_checks.anchor_display(anchor_file(anchors, ws))
    check("an anchor under AWBP_ANCHOR_DIR is shown as $AWBP_ANCHOR_DIR/<key>/anchor.json",
          shown == f"$AWBP_ANCHOR_DIR/{key_for(ws)}/anchor.json", shown)
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    record.pop("protected_files", None)
    dump(record_path, record)
    found = protected(ws)
    check("a gate message names the anchor as $AWBP_ANCHOR_DIR/..., with no machine path in it",
          any("$AWBP_ANCHOR_DIR/" in p for p in found) and not any(str(anchors) in p for p in found), str(found))


def lite_workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text("import unittest\n", encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    task = ws / ".agentic" / "task.md"
    task.parent.mkdir(parents=True)
    task.write_text("Fix a typo in mod.py.", encoding="utf-8")
    prepare_context.prepare(task, ws, ws / ".agentic", [], forced_mode="lite")
    WORKSPACES.append(ws)
    return ws


def carried_cases(root: Path, anchors: Path) -> None:
    """Item 7, with owner ruling T1: a second awbp task never re-pins an uncommitted test edit
    silently; the change is carried as a WARNING for a reviewer in every mode, never a FAIL."""
    ws = workspace(root / "carry-standard")
    git_repo(ws)
    weaken(ws)
    code, out, err = retask(ws)
    record = load(anchor_file(anchors, ws))
    rows = record.get("changed_since_previous_pin") or []
    check("re-task after an uncommitted test edit: the new record lists it",
          code == 0 and len(rows) == 1 and rows[0].get("path") == "tests/test_a.py"
          and rows[0].get("now") == prepare_context.digest(ws / "tests" / "test_a.py")
          and rows[0].get("commit_state") == "not committed"
          and rows[0].get("previous_sha256") not in (None, rows[0].get("now")), f"exit {code}; {rows}; {err[-300:]}")
    check("re-task after an uncommitted test edit: awbp task prints a WARNING naming it, saying to finish the task first",
          any(line.startswith("WARNING") and "tests/test_a.py" in line and "not committed" in line
              and "awbp task --finish" in line for line in err.splitlines()), err[-500:])
    code, result, stderr = run_gate(ws)
    carried = reasons(result, "protected-files-carried", "warnings")
    check("standard: the gate reports the carried file as a WARNING naming it",
          len(carried) == 1 and "tests/test_a.py" in carried[0] and "not committed" in carried[0]
          and reasons(result, "protected-files-carried") == [], str(result.get("warnings"))[:500])
    code, out, err = retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("a third task still carries it (the carried row is checked against its original pin)",
          [row.get("path") for row in rows] == ["tests/test_a.py"], str(rows))
    git(ws, "checkout", "--", "tests/test_a.py")
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("restored to HEAD: the carried row is dropped", rows == [], str(rows))

    ws = workspace(root / "carry-critical")
    prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode="critical")
    git_repo(ws)
    weaken(ws)
    retask(ws, "critical")
    code, result, stderr = run_gate(ws)
    check("critical: the carried file is a WARNING naming it, never a FAIL",
          reasons(result, "protected-files-carried") == []
          and any("tests/test_a.py" in r for r in reasons(result, "protected-files-carried", "warnings")),
          str(result.get("failures"))[:400] + str(result.get("warnings"))[:400])

    ws = workspace(root / "carry-committed")
    git_repo(ws)
    weaken(ws)
    git(ws, "commit", "-q", "-am", "a person changed the test")
    code, out, err = retask(ws)
    record = load(anchor_file(anchors, ws))
    code, result, stderr = run_gate(ws)
    check("re-task after a committed test edit: nothing carried, no warning, no gate finding",
          record.get("changed_since_previous_pin") == [] and "not committed" not in err
          and not reasons(result, "protected-files-carried", "warnings")
          and not reasons(result, "protected-files-carried"), f"{record.get('changed_since_previous_pin')}; {err[-300:]}")

    ws = workspace(root / "carry-no-git")
    (ws / "tests" / "test_c.py").write_text("import unittest\n", encoding="utf-8")
    retask(ws)
    weaken(ws)
    (ws / "tests" / "test_c.py").write_text("import unittest  # changed\n", encoding="utf-8")
    code, out, err = retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("no git repository: changed tests are carried with commit_state unknown",
          sorted(row.get("path") for row in rows) == ["tests/test_a.py", "tests/test_c.py"]
          and all(row.get("commit_state") == "unknown" for row in rows), str(rows))
    lines = [line for line in err.splitlines() if line.startswith("WARNING")]
    check("no git repository: ONE warning that the commit state could not be read, no per-file 'not committed'",
          len(lines) == 1 and "commit state could not be read" in lines[0] and "not committed" not in err
          and "cannot clear" in lines[0],
          str(lines))
    code, result, stderr = run_gate(ws)
    carried = reasons(result, "protected-files-carried", "warnings")
    check("no git repository: the gate gives one warning naming both files",
          len(carried) == 1 and "tests/test_a.py" in carried[0] and "tests/test_c.py" in carried[0]
          and "not committed" not in carried[0], str(carried))

    ws = workspace(root / "carry-deleted")
    git_repo(ws)
    (ws / "tests" / "test_a.py").unlink()
    (ws / "tests" / "test_b.py").write_text("import unittest\n", encoding="utf-8")
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("an uncommitted deletion is carried with now = null",
          [(row.get("path"), row.get("now")) for row in rows] == [("tests/test_a.py", None)], str(rows))

    ws = workspace(root / "carry-deleted-committed")
    git_repo(ws)
    git(ws, "rm", "-q", "tests/test_a.py")
    (ws / "tests").mkdir(exist_ok=True)
    (ws / "tests" / "test_b.py").write_text("import unittest\n", encoding="utf-8")
    git(ws, "add", "tests/test_b.py")
    git(ws, "commit", "-q", "-m", "a person replaced the test")
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("a test deleted in a commit is committed: nothing carried", rows == [], str(rows))

    # A lite task in between does not drop the carry: the next harness task compares with
    # the newest retired record.
    ws = workspace(root / "carry-through-lite")
    git_repo(ws)
    weaken(ws)
    code, out, err = retask(ws, "lite")
    check("a lite task prints the carry WARNING too", "tests/test_a.py" in err and "WARNING" in err, err[-400:])
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("harness task, uncommitted edit, lite task, harness task: the carry is still there",
          [row.get("path") for row in rows] == ["tests/test_a.py"], str(rows))

    # Tests that live in test/ (the folder awbp init detects) are protected and carried.
    ws = root / "test-folder" / "ws"
    (ws / "test").mkdir(parents=True)
    (ws / "test" / "test_a.py").write_text(
        "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
        encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    dump(ws / ".agentic" / "project.json", project_detect.detect(ws))
    (ws / ".agentic" / "task.md").write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
    prepare(ws)
    WORKSPACES.append(ws)
    baseline = load(ws / ".agentic" / "baseline.json")
    check("init detected test/, and baseline.json protects test/test_a.py",
          load(ws / ".agentic" / "project.json").get("test_dir") == "test"
          and "test/test_a.py" in [row["path"] for row in baseline["protected_files"]], str(baseline))
    record = load(anchor_file(anchors, ws))
    check("the anchor pins test/test_a.py", any(row[0] == "test/test_a.py" for row in record["protected_files"]),
          str(record.get("protected_files")))
    git_repo(ws, "test")
    test_file = ws / "test" / "test_a.py"
    test_file.write_text(test_file.read_text(encoding="utf-8").replace("assertTrue(True)", "assertTrue(1)"),
                         encoding="utf-8")
    found = protected(ws)
    check("an edited test in test/ fails, named once",
          found == [ANCHORED_CHANGE.format("test/test_a.py")], str(found))
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("an uncommitted edit in test/ is carried to the next task",
          [row.get("path") for row in rows] == ["test/test_a.py"], str(rows))

    # A changed task text is not a test: re-tasking with new text carries nothing.
    ws = workspace(root / "carry-task-text")
    git_repo(ws)
    (ws / ".agentic" / "task.md").write_text("Change value() in mod.py so it returns 3.", encoding="utf-8")
    code, out, err = retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("re-task with a different task text: .agentic/task.md is not carried", rows == [] and "pinned them" not in err,
          f"{rows}; {err[-300:]}")

    # A carried row whose path climbs out of the workspace is ignored.
    ws = workspace(root / "carry-dotdot")
    git_repo(ws)
    (ws.parent / "outside.py").write_text("x = 1\n", encoding="utf-8")
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    record["changed_since_previous_pin"] = [{"path": "tests/../../outside.py", "previous_sha256": "0" * 64,
                                             "now": None, "commit_state": "not committed"}]
    dump(record_path, record)
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("a carried row whose path contains '..' is ignored", rows == [], str(rows))

    # Two git calls for the whole set, and a git failure is one 'could not tell', never 'not committed'.
    ws = workspace(root / "carry-batch")
    git_repo(ws)
    for index in range(40):
        (ws / "tests" / f"test_{index:02d}.py").write_text("import unittest\n", encoding="utf-8")
    git(ws, "add", "tests")
    git(ws, "commit", "-q", "-m", "more tests")
    retask(ws)
    previous = load(anchor_file(anchors, ws))
    for index in range(40):
        (ws / "tests" / f"test_{index:02d}.py").write_text("import unittest  # edited\n", encoding="utf-8")
    calls: list[tuple] = []
    real_git = harness_checks._git

    def counting(workspace_path, *arguments, stdin=None):
        calls.append(arguments)
        return real_git(workspace_path, *arguments, stdin=stdin)

    harness_checks._git = counting
    try:
        rows = harness_checks.changed_since_previous_pin(ws, previous)
    finally:
        harness_checks._git = real_git
    check("40 changed tests: at most two git calls for the whole set",
          len(calls) <= 2 and len(rows) == 40 and all(row["commit_state"] == "not committed" for row in rows),
          f"{len(calls)} calls, {len(rows)} rows")
    harness_checks._git = lambda *args, **kwargs: None
    try:
        rows = harness_checks.changed_since_previous_pin(ws, previous)
    finally:
        harness_checks._git = real_git
    check("git timing out: every changed file is 'unknown' with one reason, none 'not committed'",
          len(rows) == 40 and all(row["commit_state"] == "unknown" for row in rows)
          and len({row.get("commit_state_reason") for row in rows}) == 1, str(rows[:2]))
    warning = prepare_context._carried_warning(rows)
    check("git timing out: awbp task's warning is one line", warning is not None and len(warning.splitlines()) == 1
          and "commit state could not be read" in warning, str(warning)[:300])


def fresh_repo(ws: Path, files: dict[str, bytes], task: str = "Change value() in mod.py so it returns 2.") -> Path:
    """A workspace with these files, made a git repository and committed, then an awbp task."""
    for rel, data in files.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_bytes(data)
    git(ws, "init", "-q")
    git(ws, "config", "user.email", "fixture@example.invalid")
    git(ws, "config", "user.name", "fixture")
    git(ws, "config", "core.autocrlf", "false")
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", "fixture")
    (ws / ".agentic").mkdir(exist_ok=True)
    (ws / ".agentic" / "task.md").write_text(task, encoding="utf-8")
    prepare(ws)
    WORKSPACES.append(ws)
    return ws


TEST_A = b"import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n"


def round3_cases(root: Path, anchors: Path) -> None:
    """Review round 3 (code-review-anchor-3.json)."""
    # 1. only files git tracks are pinned, and caches never: a test run's cache is not a change
    ws = fresh_repo(root / "pytest-cache" / "ws", {
        "mod.py": b"def value():\n    return 1\n", "tests/test_a.py": TEST_A, "tests/pytest.ini": b"[pytest]\n",
        ".gitignore": b".pytest_cache/\ntests/generated.txt\n", "tests/.pytest_cache/v/cache/nodeids": b"[]\n",
        "tests/generated.txt": b"output of a run\n"})
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("git repo: the tracked tests are pinned, the ignored pytest cache is not",
          "tests/test_a.py" in pinned and "tests/pytest.ini" in pinned
          and not any(".pytest_cache" in path for path in pinned), str(pinned))
    check("git repo: an ignored generated file in tests/ is not pinned", "tests/generated.txt" not in pinned, str(pinned))
    (ws / "tests" / "test_new.py").write_text("import unittest\n", encoding="utf-8")
    (ws / "tests" / ".pytest_cache" / "v" / "cache" / "nodeids").write_text('["tests/test_new.py"]\n', encoding="utf-8")
    check("a new test and a test run rewriting tests/.pytest_cache: no protected-files failure",
          protected(ws) == [], str(protected(ws)))
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("re-task after the cache changed: nothing carried", rows == [], str(rows))
    ws = root / "no-git-cache" / "ws"
    (ws / "tests" / ".pytest_cache").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_bytes(TEST_A)
    (ws / "tests" / ".pytest_cache" / "lastfailed").write_text("{}\n", encoding="utf-8")
    (ws / "tests" / "__pycache__").mkdir()
    (ws / "tests" / "__pycache__" / "x.cpython-311.pyc").write_bytes(b"\0")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "task.md").write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
    prepare(ws)
    WORKSPACES.append(ws)
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("no git: every test file is pinned except the caches",
          "tests/test_a.py" in pinned and not any("cache" in path for path in pinned), str(pinned))

    # 2. evidence.json's mode and capabilities are held to the anchor
    ws = workspace(root / "caps-standard")
    code, result, _ = run_gate(ws)
    check("clean evidence.json: no evidence-capabilities failure", reasons(result, "evidence-capabilities") == [],
          str(reasons(result, "evidence-capabilities")))
    evidence_path = ws / ".agentic" / "evidence.json"
    evidence = load(evidence_path)
    evidence["capabilities"] = [name for name in evidence["capabilities"] if name != "verification-loop"]
    dump(evidence_path, evidence)
    found = reasons(run_gate(ws)[1], "evidence-capabilities")
    check("standard: verification-loop removed from evidence.json: gate FAILS naming it",
          any("removed verification-loop" in p for p in found), str(found))
    evidence["mode"] = "lite"
    dump(evidence_path, evidence)
    found = reasons(run_gate(ws)[1], "evidence-capabilities")
    check("evidence.json's mode changed: gate FAILS naming both modes",
          any("'lite'" in p and "'standard'" in p for p in found), str(found))
    ws = workspace(root / "caps-critical")
    prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode="critical")
    evidence_path = ws / ".agentic" / "evidence.json"
    evidence = load(evidence_path)
    evidence["capabilities"] = [name for name in evidence["capabilities"]
                                if name not in ("human-approval-boundaries", "independent-verifier")]
    dump(evidence_path, evidence)
    code, result, _ = run_gate(ws)
    found = reasons(result, "evidence-capabilities")
    check("critical: the approval capabilities removed: gate FAILS naming both",
          code == 1 and any("human-approval-boundaries" in p and "independent-verifier" in p for p in found), str(found))

    # 3. editing project.json's test_dir drops neither a carried change nor a pin silently
    ws = root / "test-dir-edit" / "ws"
    fresh_repo(ws, {"mod.py": b"def value():\n    return 1\n", "test/test_a.py": TEST_A})
    dump(ws / ".agentic" / "project.json", project_detect.detect(ws))
    retask(ws)
    test_file = ws / "test" / "test_a.py"
    test_file.write_bytes(test_file.read_bytes().replace(b"assertTrue(True)", b"assertTrue(1)"))
    project = load(ws / ".agentic" / "project.json")
    project["test_dir"] = None
    dump(ws / ".agentic" / "project.json", project)
    code, out, err = retask(ws)
    record = load(anchor_file(anchors, ws))
    rows = record.get("changed_since_previous_pin") or []
    check("test_dir set to null: the weakened test/test_a.py is still carried",
          [row.get("path") for row in rows] == ["test/test_a.py"], str(rows))
    check("test_dir set to null: the pins no longer protected are named in awbp task's WARNING and the record",
          record.get("no_longer_protected") == ["test/test_a.py"]
          and any("no longer protects" in line and "test/test_a.py" in line for line in err.splitlines()),
          f"{record.get('no_longer_protected')}; {err[-400:]}")
    warned = reasons(run_gate(ws)[1], "protected-files-dropped", "warnings")
    check("test_dir set to null: the gate warns about the dropped pin", any("test/test_a.py" in w for w in warned),
          str(warned))

    # 4. git decides committed or not: a CRLF file committed with core.autocrlf true is committed
    ws = root / "crlf" / "ws"
    fresh_repo(ws, {"mod.py": b"def value():\r\n    return 1\r\n", "tests/test_a.py": TEST_A.replace(b"\n", b"\r\n")})
    git(ws, "config", "core.autocrlf", "true")
    retask(ws)
    test_file = ws / "tests" / "test_a.py"
    test_file.write_bytes(test_file.read_bytes() + b"# a person's edit\r\n")
    git(ws, "commit", "-q", "-am", "a person changed the test")
    code, out, err = retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("CRLF in HEAD, core.autocrlf true, edit committed: nothing carried", rows == [] and "not committed" not in err,
          f"{rows}; {err[-300:]}")

    # 5. a non-ASCII test name in a workspace that is a subfolder of the repository
    repo_root = root / "mono"
    ws = repo_root / "pkg ü"
    for rel, data in {"pkg ü/mod.py": b"def value():\n    return 1\n",
                      "pkg ü/tests/test żł.py": TEST_A}.items():
        (repo_root / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo_root / rel).write_bytes(data)
    git(repo_root, "init", "-q")
    git(repo_root, "config", "user.email", "fixture@example.invalid")
    git(repo_root, "config", "user.name", "fixture")
    git(repo_root, "config", "core.autocrlf", "false")
    git(repo_root, "add", "-A")
    git(repo_root, "commit", "-q", "-m", "fixture")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "task.md").write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
    prepare(ws)
    WORKSPACES.append(ws)
    name = "tests/test żł.py"
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("subfolder workspace: the non-ASCII test is pinned by its name", name in pinned, str(pinned))
    (ws / name).write_bytes(TEST_A + b"# a person's edit\n")
    git(repo_root, "commit", "-q", "-am", "a person changed the test")
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("subfolder workspace, non-ASCII test edited and committed: nothing carried, git state read", rows == [],
          str(rows))
    (ws / name).write_bytes(TEST_A + b"# weakened\n")
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("subfolder workspace, non-ASCII test edited, not committed: carried as not committed",
          [(row.get("path"), row.get("commit_state")) for row in rows] == [(name, "not committed")], str(rows))

    # 6. messages: capped warnings; git's own failure; non-string rows
    ws = root / "many" / "ws"
    fresh_repo(ws, {"mod.py": b"def value():\n    return 1\n",
                    **{f"tests/test_{index:02d}.py": b"import unittest\n" for index in range(25)}})
    for index in range(25):
        (ws / "tests" / f"test_{index:02d}.py").write_text("import unittest  # edited\n", encoding="utf-8")
    code, out, err = retask(ws)
    warned = reasons(run_gate(ws)[1], "protected-files-carried", "warnings")
    check("25 carried files: at most 20 per-file warnings plus one 'and 5 more'",
          len(warned) == 21 and "and 5 more" in warned[-1], f"{len(warned)}: {warned[-1:]}")
    task_line = next((line for line in err.splitlines() if "not committed" in line), "")
    check("25 carried files: awbp task names 20 and says 'and 5 more'",
          "and 5 more" in task_line and task_line.count("tests/test_") == 20, task_line[:300])
    real_git = harness_checks._git
    try:
        harness_checks._git = lambda *args, **kwargs: subprocess.CompletedProcess(args, 128, "", "fatal: bad config line 1")
        state = harness_checks._commit_state(ws, ["tests/test_00.py"])
        harness_checks._git = lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 128, "", "fatal: not a git repository (or any of the parent directories): .git")
        state_no_repo = harness_checks._commit_state(ws, ["tests/test_00.py"])
    finally:
        harness_checks._git = real_git
    check("git erroring: the reason is git's failure, not 'not a git repository'",
          state == (None, "git failed (exit 128)"), str(state))
    check("not a repository: the reason says so", state_no_repo == (None, "the workspace is not in a git repository"),
          str(state_no_repo))
    check("protected_rows leaves out rows whose path or sha256 is not a string",
          harness_checks.protected_rows({"protected_files": [{"path": 3, "sha256": "a"}, {"path": "x", "sha256": 5},
                                                             {"path": "t", "sha256": "b"}]}) == [["t", "B"]])
    ws = workspace(root / "row-not-string")
    baseline_path = ws / ".agentic" / "baseline.json"
    baseline = load(baseline_path)
    baseline["protected_files"].append({"path": 3, "sha256": "0" * 64})
    dump(baseline_path, baseline)
    found = protected(ws)
    check("a baseline row with a number for its path: one failure naming the row, no 'added 3'",
          len(found) == 1 and "protected_files[" in found[0] and not any("added 3" in p for p in found), str(found))

    # 7. a file inside a git submodule is never counted as not committed on that account
    sub = root / "submodule-src"
    fresh_sub = {"test_s.py": b"import unittest\n"}
    sub.mkdir()
    for rel, data in fresh_sub.items():
        (sub / rel).write_bytes(data)
    git(sub, "init", "-q")
    git(sub, "config", "user.email", "fixture@example.invalid")
    git(sub, "config", "user.name", "fixture")
    git(sub, "add", "-A")
    git(sub, "commit", "-q", "-m", "sub")
    ws = root / "submodule" / "ws"
    fresh_repo(ws, {"mod.py": b"def value():\n    return 1\n", "tests/test_a.py": TEST_A})
    git(ws, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "tests/sub")
    git(ws, "commit", "-q", "-m", "add the submodule")
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    record["protected_files"] = sorted(record["protected_files"] + [
        ["tests/sub/test_s.py", prepare_context.digest(ws / "tests" / "sub" / "test_s.py")]])
    dump(record_path, record)
    (ws / "tests" / "sub" / "test_s.py").write_text("import unittest  # edited in the submodule\n", encoding="utf-8")
    retask(ws)
    rows = load(anchor_file(anchors, ws)).get("changed_since_previous_pin") or []
    check("an uncommitted edit inside a git submodule is not carried (a stated exception)",
          not any(str(row.get("path")).startswith("tests/sub/") for row in rows), str(rows))


def plain_files(ws: Path, files: dict[str, bytes], task: str = "Change value() in mod.py so it returns 2.") -> Path:
    """A workspace with these files and a task file, nothing else (the caller adds git or not)."""
    for rel, data in files.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_bytes(data)
    (ws / ".agentic").mkdir(parents=True, exist_ok=True)
    (ws / ".agentic" / "task.md").write_text(task, encoding="utf-8")
    WORKSPACES.append(ws)
    return ws


def git_init(folder: Path) -> None:
    git(folder, "init", "-q")
    git(folder, "config", "user.email", "fixture@example.invalid")
    git(folder, "config", "user.name", "fixture")
    git(folder, "config", "core.autocrlf", "false")


def round4_cases(root: Path, anchors: Path) -> None:
    """Review round 4 (code-review-anchor-4.json)."""
    source = {"mod.py": b"def value():\n    return 1\n", "tests/test_a.py": TEST_A}

    # 1. no anchor for this folder: a warning even after verification-loop is removed
    ws = workspace(root / "copied-src")
    copy = root / "copied-dst" / "ws"
    shutil.copytree(ws, copy)
    WORKSPACES.append(copy)
    code, result, stderr = run_gate(copy)
    named = reasons(result, "check-suite-anchor", "warnings")
    check("copied workspace, honest evidence.json: the no-anchor warning says mode and capabilities were not compared",
          any("mode and capabilities were not compared" in w for w in named), str(named))
    evidence_path = copy / ".agentic" / "evidence.json"
    evidence = load(evidence_path)
    evidence["capabilities"] = [name for name in evidence["capabilities"] if name != "verification-loop"]
    evidence["mode"] = "lite"
    dump(evidence_path, evidence)
    code, result, stderr = run_gate(copy)
    named = reasons(result, "external-anchor", "warnings")
    check("copied workspace, verification-loop removed: one warning that nothing was compared with an anchor",
          len(named) == 1 and "mode and capabilities" in named[0] and "protected files" in named[0]
          and "inside the workspace" in named[0], str(result.get("warnings"))[:600])
    code, result, stderr = run_gate(ws)
    check("anchored workspace: no external-anchor warning", reasons(result, "external-anchor", "warnings") == [],
          str(result.get("warnings"))[:300])

    # 2. an empty tracked set falls back to what git does not ignore, and says what is left out
    ws = plain_files(root / "new-repo" / "ws", source)
    git_init(ws)
    code, out, err = retask(ws)
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("a new repository with nothing added: the test files are still pinned", "tests/test_a.py" in pinned, str(pinned))
    weaken(ws)
    check("a new repository with nothing added: a weakened test FAILs", protected(ws) != [], str(protected(ws)))
    parent = root / "parent-repo"
    plain_files(parent, {"README.md": b"parent\n"})
    git_init(parent)
    git(parent, "add", "README.md")
    git(parent, "commit", "-q", "-m", "parent")
    ws = plain_files(parent / "ws", source)
    retask(ws)
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("a workspace untracked inside a parent repository: the test files are still pinned",
          "tests/test_a.py" in pinned, str(pinned))
    ws = plain_files(root / "ignored-tests" / "ws", {**source, ".gitignore": b"tests/\n"})
    git_init(ws)
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", "fixture")
    code, out, err = retask(ws)
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("a gitignored test folder: awbp task says how many files git ignores, so not protected, and exits 0",
          code == 0 and "tests/test_a.py" not in pinned
          and any("1 file" in line and "ignored by git" in line and "not protected" in line
                  for line in err.splitlines()), err[-400:])
    ws = plain_files(root / "partly-tracked" / "ws", {**source, "tests/test_new.py": b"import unittest\n"})
    git_init(ws)
    git(ws, "add", "mod.py", "tests/test_a.py")
    git(ws, "commit", "-q", "-m", "fixture")
    code, out, err = retask(ws)
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("one untracked test beside tracked ones: it is named as not protected, the tracked one is pinned",
          "tests/test_a.py" in pinned and "tests/test_new.py" not in pinned
          and any("tests/test_new.py" in line and "not protected" in line for line in err.splitlines()), err[-400:])

    # 3. tool state is never pinned, with or without git
    ws = plain_files(root / "tool-state" / "ws", {**source, "tests/.hypothesis/examples/db": b"x\n",
                                                  "tests/.mypy_cache/3.11/x.json": b"{}\n",
                                                  "tests/.ruff_cache/x": b"x\n"})
    prepare(ws)
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check("no git: .hypothesis, .mypy_cache and .ruff_cache under tests/ are not pinned",
          "tests/test_a.py" in pinned and not any("cache" in path or "hypothesis" in path for path in pinned), str(pinned))
    (ws / "tests" / ".hypothesis" / "examples" / "db").write_text("y\n", encoding="utf-8")
    check("no git: a test run rewriting tests/.hypothesis: no protected-files failure", protected(ws) == [],
          str(protected(ws)))

    # 4. the carried and the dropped warnings agree about a file this task no longer protects
    ws = root / "test-dir-words" / "ws"
    fresh_repo(ws, {"mod.py": b"def value():\n    return 1\n", "test/test_a.py": TEST_A})
    dump(ws / ".agentic" / "project.json", project_detect.detect(ws))
    retask(ws)
    test_file = ws / "test" / "test_a.py"
    test_file.write_bytes(test_file.read_bytes().replace(b"assertTrue(True)", b"assertTrue(1)"))
    project = load(ws / ".agentic" / "project.json")
    project["test_dir"] = None
    dump(ws / ".agentic" / "project.json", project)
    code, out, err = retask(ws)
    lines = [line for line in err.splitlines() if "test/test_a.py" in line]
    check("a carried file this task no longer protects: awbp task never says it pinned it",
          lines and not any("pinned them as they are now" in line for line in lines)
          and any("no longer protects them" in line for line in lines), str(lines))
    warned = reasons(run_gate(ws)[1], "protected-files-carried", "warnings")
    check("a carried file this task no longer protects: the gate says so, not 'pinned it as it is now'",
          warned and all("no longer protects it" in w and "pinned it as it is now" not in w for w in warned), str(warned))

    # 5. a version 2 label with mode and capabilities deleted is a FAIL
    ws = workspace(root / "v2-no-profile")
    record_path = anchor_file(anchors, ws)
    record = load(record_path)
    record["schema_version"] = 2
    record.pop("mode")
    record.pop("capabilities")
    dump(record_path, record)
    found = protected(ws)
    check("schema_version set to 2 with mode and capabilities deleted: gate FAILS naming them",
          any("mode and capabilities" in p for p in found), str(found))

    # 6. START-HERE step 3 says exactly what fails
    text = (HERE.parent / "START-HERE.md").read_text(encoding="utf-8")
    step = text[text.index("## 3. Implement"):text.index("## 4.")]
    check("START-HERE step 3: the task file is protected, adding checks is allowed, no anchor and an empty set are named",
          "The task file" in step and "adding checks is allowed" in step and "has no anchor either" in step
          and "none is protected" in step and "when there is no git" in " ".join(step.split())
          and "git rm --cached" in step and "only test code is protected" in " ".join(step.split())
          and "An edit to any of them fails" not in step and "re-freeze" not in step,
          step[:300])


WRITER_TEST = (b"import pathlib\nimport time\nimport unittest\n\nimport mod\n\n\nclass T(unittest.TestCase):\n"
               b"    def test_value(self):\n        self.assertIn(mod.value(), (1, 2))\n"
               b"        out = pathlib.Path(__file__).parent / 'reports' / 'last_run.txt'\n"
               b"        out.parent.mkdir(exist_ok=True)\n        out.write_text(str(time.time_ns()))\n")


def awbp_cli(ws: Path, *args: str) -> tuple[int, str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS")}
    env["NO_COLOR"] = "1"
    done = subprocess.run([sys.executable, "-B", str(HERE / "awbp.py"), *args], cwd=ws, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=600)
    return done.returncode, done.stdout, done.stderr


def launcher_gate(ws: Path) -> tuple[int, dict]:
    """The pack's own launcher, as an agent runs it (it re-executes the suite)."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}
    command = ([shutil.which("powershell") or "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                str(ws / ".agentic" / "run-pre-submit.ps1")] if os.name == "nt"
               else ["bash", str(ws / ".agentic" / "run-pre-submit.sh")])
    done = subprocess.run(command, cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=900)
    result_path = ws / ".agentic" / "pre-submit-result.json"
    return done.returncode, (json.loads(result_path.read_text(encoding="utf-8-sig")) if result_path.exists() else {})


def writer_flow(ws: Path, label: str, git_first: bool) -> None:
    """The review's reproduction: a test that writes tests/reports/last_run.txt on every run."""
    ws.mkdir(parents=True)
    (ws / "tests").mkdir()
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / "tests" / "test_w.py").write_bytes(WRITER_TEST)
    if git_first:
        git_init(ws)
    WORKSPACES.append(ws)
    awbp_cli(ws, "init")
    code, out, err = awbp_cli(ws, "task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard",
                              "--state-lives-in", "none")
    pinned = [row["path"] for row in load(ws / ".agentic" / "baseline.json")["protected_files"]]
    check(f"{label}: the test is pinned, the report it writes is not",
          code == 0 and "tests/test_w.py" in pinned and "tests/reports/last_run.txt" not in pinned,
          f"exit {code}; {pinned}; {err[-300:]}")
    check(f"{label}: awbp task counts the report as a data file, not protected",
          any("1 data file in the test folders" in line and "not protected" in line for line in err.splitlines()),
          err[-500:])
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    awbp_cli(ws, "evidence", "inspected", "tests/test_w.py", "--note", "accepts 1 or 2")
    code, out, err = awbp_cli(ws, "check")
    check(f"{label}: check is GREEN", code == 0, out[-600:])
    ledger = load(ws / ".agentic" / "objective-ledger.json")
    for row in ledger["requirements"]:
        awbp_cli(ws, "evidence", "requirement", row["id"], "--command", "python3 -c \"import mod; assert mod.value() == 2\"")
    awbp_cli(ws, "evidence", "run", "--command", "python3 -c \"import mod; assert mod.value() == 2\"")
    awbp_cli(ws, "evidence", "done", "--summary", "value() returns 2")
    code, result = launcher_gate(ws)
    check(f"{label}: the gate PASSes although the test rewrote tests/reports/last_run.txt",
          code == 0 and result.get("verdict") == "PASS", json.dumps(result.get("failures"))[:700])
    warned = reasons(result, "protected-files-unprotected", "warnings")
    check(f"{label}: the gate result names the unprotected report for a reviewer",
          any("1 data file (" in w and "1 data files" not in w and "last_run.txt" not in w for w in warned),
          str(warned))


def round5_cases(root: Path, anchors: Path) -> None:
    """Review round 5 (code-review-anchor-5.json)."""
    # 1. the fallback pins only test material
    writer_flow(root / "writer-no-git" / "ws", "no git", git_first=False)
    writer_flow(root / "writer-new-repo" / "ws", "git init, nothing added", git_first=True)
    check("is_test_material: test code and helpers yes, data and outputs no",
          all(harness_checks.is_test_material(p) for p in (
              "tests/test_a.py", "tests/a_test.py", "tests/a_test.go", "tests/a.test.ts", "tests/a.spec.js",
              "tests/conftest.py", "tests/__init__.py", "tests/FooTest.java", "tests/TestFoo.java", "spec/a_spec.rb",
              "tests/integration.rs", "tests/common/mod.rs", "test/foo.js", "__tests__/sum.js", "tests/foo.test.mts",
              "tests/foo.test.cts", "src/test/java/com/x/FooIT.java", "spec/spec_helper.rb", "spec/rails_helper.rb",
              "spec/support/matchers.rb", "test/test_helper.exs", "tests/helpers.py", "tests/utils/factories.py"))
          and not any(harness_checks.is_test_material(p) for p in (
              "tests/reports/last_run.txt", "tests/data.json", "tests/out.log", "tests/.coverage",
              "tests/fixtures/expected.json", "tests/test-results.xml", "tests/__snapshots__/a.snap")))

    # 2. the cost grows about linearly: 20,000 files take less than 25 times 2,000
    timings = {}
    for count in (2000, 20000):
        ws = root / f"many-files-{count}" / "ws"
        for folder in range(count // 100):
            target = ws / "tests" / "data" / f"d{folder:03d}"
            target.mkdir(parents=True)
            for index in range(100):
                (target / f"test_{index:03d}.py").write_bytes(b"x")
        WORKSPACES.append(ws)
        started = time.perf_counter()
        pinned, _ = harness_checks.protected_test_selection(ws)
        timings[count] = (max(time.perf_counter() - started, 0.001), len(pinned))
    ratio = timings[20000][0] / timings[2000][0]
    check("20,000 test files cost less than 25 times 2,000 (no quadratic step), and never hang",
          ratio < 25 and timings[20000][0] < 120 and timings[20000][1] == 20000,
          f"ratio {ratio:.1f}; {timings}")

    # 3. ignored files are not called test files, and a submodule's .git file is never listed
    ws = plain_files(root / "ignored-output" / "ws", {
        "mod.py": b"def value():\n    return 1\n", "tests/test_a.py": TEST_A,
        ".gitignore": b"tests/output/\n*.log\n", "tests/output/run1.log": b"x\n", "tests/run.log": b"x\n",
        "tests/test_untracked.py": b"import unittest\n"})
    git_init(ws)
    git(ws, "add", "mod.py", "tests/test_a.py", ".gitignore")
    git(ws, "commit", "-q", "-m", "fixture")
    code, out, err = retask(ws)
    lines = [line for line in err.splitlines() if "not protected" in line]
    ignored_line = next((line for line in lines if "ignored by git" in line), "")
    untracked_line = next((line for line in lines if "not tracked by git" in line), "")
    check("ignored files: a count only, not called test files, not listed",
          "2 files in the test folders are ignored by git" in ignored_line and "run.log" not in ignored_line
          and "test file" not in ignored_line, str(lines))
    check("an untracked test file is counted as untracked, with the advice to commit it",
          "tests/test_untracked.py" in untracked_line and "Commit" in untracked_line
          and "run.log" not in untracked_line, str(lines))
    unprotected = load(ws / ".agentic" / "baseline.json").get("unprotected") or {}
    check("baseline.json records the unprotected files by reason, with counts",
          unprotected.get("ignored", {}).get("count") == 2 and unprotected.get("untracked", {}).get("count") == 1,
          str(unprotected))
    sub = root / "sub-src5"
    plain_files(sub, {"test_s.py": b"import unittest\n"})
    git_init(sub)
    git(sub, "add", "test_s.py")
    git(sub, "commit", "-q", "-m", "sub")
    ws = root / "submodule5" / "ws"
    fresh_repo(ws, {"mod.py": b"def value():\n    return 1\n", "tests/test_a.py": TEST_A})
    git(ws, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "tests/sub")
    git(ws, "commit", "-q", "-m", "add the submodule")
    code, out, err = retask(ws)
    check("a submodule in tests/: its .git file and its files are never listed as unprotected",
          "tests/sub/.git" not in err and "tests/sub/" not in err, err[-400:])

    # 4. without git, carried and dropped agree about a file this task no longer protects
    ws = plain_files(root / "no-git-words" / "ws", {"mod.py": b"def value():\n    return 1\n", "test/test_a.py": TEST_A})
    dump(ws / ".agentic" / "project.json", project_detect.detect(ws))
    prepare(ws)
    test_file = ws / "test" / "test_a.py"
    test_file.write_bytes(test_file.read_bytes().replace(b"assertTrue(True)", b"assertTrue(1)"))
    project = load(ws / ".agentic" / "project.json")
    project["test_dir"] = None
    dump(ws / ".agentic" / "project.json", project)
    retask(ws)
    warned = [w for w in reasons(run_gate(ws)[1], "protected-files-carried", "warnings") if "test/test_a.py" in w]
    check("no git, test_dir changed: the carried warning says this task no longer protects the file",
          warned and all("no longer protects them" in w and "pinned them as they are now" not in w for w in warned),
          str(warned))

    # 7. a copied workspace verifies its own .agentic/task.md, and names no machine path
    ws = workspace(root / "task-copy-src")
    copy = root / "task-copy-dst" / "ws"
    shutil.copytree(ws, copy)
    WORKSPACES.append(copy)
    (copy / ".agentic" / "task.md").write_text("A different task.", encoding="utf-8")
    code, result, _ = run_gate(copy)
    found = reasons(result, "task-sha256")
    check("a copied workspace: the gate reads its own .agentic/task.md, and the message names no machine path",
          found and all(".agentic/task.md" in p and str(root) not in p and ":\\\\" not in p and ":/" not in p
                        for p in found), str(found))
    code, result, _ = run_gate(ws)
    check("the original workspace still verifies against its own task file", reasons(result, "task-sha256") == [],
          str(reasons(result, "task-sha256")))


def round6_cases(root: Path, anchors: Path) -> None:
    """Review round 6 (code-review-anchor-6.json)."""
    # 1. real test layouts are protected in the fallback; fixture data is counted as data
    layouts = [
        ("rust", None, {"Cargo.toml": b"[package]\nname = 'x'\n", "tests/integration.rs": b"#[test]\nfn t() {}\n",
                        "tests/common/mod.rs": b"pub fn h() {}\n"}, ["tests/integration.rs", "tests/common/mod.rs"]),
        ("mocha", "test", {"test/sum.js": b"it('x', () => {});\n"}, ["test/sum.js"]),
        ("jest", "__tests__", {"__tests__/sum.js": b"test('x', () => {});\n"}, ["__tests__/sum.js"]),
        ("rspec", "spec", {"spec/spec_helper.rb": b"# helper\n", "spec/support/m.rb": b"# support\n"},
         ["spec/spec_helper.rb", "spec/support/m.rb"]),
        ("python helpers", None, {"tests/test_a.py": TEST_A, "tests/helpers.py": b"def h():\n    return 1\n",
                                  "tests/fixtures/expected.json": b"{}\n"}, ["tests/test_a.py", "tests/helpers.py"]),
    ]
    for label, test_dir, files, expected in layouts:
        ws = plain_files(root / f"layout-{label.replace(' ', '-')}" / "ws", {"mod.py": b"x = 1\n", **files})
        if test_dir:
            dump(ws / ".agentic" / "project.json", {"schema_version": 1, "test_dir": test_dir})
        pinned, groups = harness_checks.protected_test_selection(ws)
        check(f"fallback, {label}: the test code is pinned", all(path in pinned for path in expected),
              f"{pinned}; {groups}")
    check("fallback, python helpers: tests/fixtures/expected.json is counted as data, not pinned",
          "tests/fixtures/expected.json" in groups["data"] and "tests/fixtures/expected.json" not in pinned, str(groups))

    # 3. a tracked Tests/ folder on a case-insensitive file system is matched with git
    ws = root / "case-folder" / "ws"
    (ws / "Tests" / "data").mkdir(parents=True)
    (ws / "Tests" / "test_a.py").write_bytes(TEST_A)
    (ws / "Tests" / "data" / "golden.json").write_bytes(b"{}\n")
    (ws / "mod.py").write_bytes(b"x = 1\n")
    git_init(ws)
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", "fixture")
    (ws / "Tests" / "untracked_test.py").write_bytes(b"import unittest\n")
    WORKSPACES.append(ws)
    if (ws / "tests").is_dir():     # a case-insensitive file system (Windows, macOS)
        pinned, groups = harness_checks.protected_test_selection(ws)
        check("case-insensitive file system: a tracked Tests/ folder keeps git's tracked set",
              pinned == ["Tests/data/golden.json", "Tests/test_a.py"] and groups["untracked"] == ["Tests/untracked_test.py"],
              f"{pinned}; {groups}")
    else:
        check("case-sensitive file system: tests/ and Tests/ are different folders (nothing to match)", True)

    # 4. without git, the advice for a file no longer protected works without git
    ws = plain_files(root / "no-git-advice" / "ws", {"mod.py": b"x = 1\n", "test/test_a.py": TEST_A})
    dump(ws / ".agentic" / "project.json", project_detect.detect(ws))
    prepare(ws)
    test_file = ws / "test" / "test_a.py"
    test_file.write_bytes(test_file.read_bytes() + b"# edited\n")
    project = load(ws / ".agentic" / "project.json")
    project["test_dir"] = None
    dump(ws / ".agentic" / "project.json", project)
    retask(ws)
    warned = [w for w in reasons(run_gate(ws)[1], "protected-files-carried", "warnings") if "test/test_a.py" in w]
    check("no git, a file no longer protected: restore it from your copy, or rerun the task",
          warned and all("restore it from your copy" in w and "commit the change" not in w for w in warned), str(warned))

    # the task-sha256 check splits a Windows path the way it was written, on any system
    ws = workspace(root / "windows-source")
    ledger = load(ws / ".agentic" / "objective-ledger.json")
    ledger["source"] = "C:\\x\\ws\\.agentic\\task.md"
    failures, warnings, resolved = pre_submit_gate._task_hash(ledger, ws, None)
    check("a ledger source written on Windows resolves to this workspace's .agentic/task.md",
          resolved is not None and Path(resolved) == ws / ".agentic" / "task.md" and failures == [], str(resolved))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-owner-anchor-"))
    anchors = root / "anchors"
    saved = {name: os.environ.get(name) for name in SANDBOXED}
    os.environ["AWBP_ANCHOR_DIR"] = str(anchors)
    for name in ("HOME", "USERPROFILE"):
        os.environ[name] = str(root / "home")
    for name in ("TEMP", "TMP"):
        os.environ[name] = str(root / "tmp")
    (root / "home").mkdir()
    (root / "tmp").mkdir()
    try:
        # --- awbp task writes the external anchor --------------------------------
        ws = workspace(root / "fresh")
        enforcement = load(ws / ".agentic" / "enforcement.json")
        anchor = anchor_file(anchors, ws)
        check("awbp task writes <AWBP_ANCHOR_DIR>/<key>/anchor.json", anchor.is_file(), str(anchor))
        record = load(anchor) if anchor.is_file() else {}
        check("the anchor holds the task-time freeze digest",
              bool(record) and str(record.get("freeze_sha256")).upper()
              == str(enforcement.get("check_suite_freeze_sha256")).upper(), str(record)[:200])
        check("the anchor starts with an empty re-freeze record", record.get("refreezes") == [], str(record)[:200])
        check("anchor_key is a short hash of the resolved workspace path",
              getattr(harness_checks, "anchor_key", lambda _p: None)(ws) == key_for(ws))
        problems, result, stderr = gate(ws)
        check("fresh anchored suite: gate reports no integrity failure", problems == [], str(problems))
        check("fresh anchored suite: the result says the anchor was verified",
              (result.get("freeze_anchor") or {}).get("status") == "verified", str(result.get("freeze_anchor")))
        check("fresh anchored suite: no WARNING line", warning_lines(stderr) == [], stderr[-300:])

        # --- legitimate re-freezes pass and are anchored ---------------------------
        ws = workspace(root / "admit")
        admit(ws)
        external = load(anchor_file(anchors, ws)) if anchor_file(anchors, ws).is_file() else {}
        suite = load(ws / ".agentic" / "check-suite.json")
        check("awbp admit appends its step to the external record",
              len(external.get("refreezes") or []) == 1
              and external["refreezes"][0].get("to") == suite.get("harness_freeze_sha256"), str(external)[:300])
        problems, result, _ = gate(ws)
        check("after awbp admit: gate passes against the external anchor", problems == [], str(problems))

        ws = workspace(root / "ingest")
        code = ingest(ws)
        check("ingest-findings ran", code == 0, f"exit {code}")
        external = load(anchor_file(anchors, ws)) if anchor_file(anchors, ws).is_file() else {}
        check("ingest-findings appends its step to the external record",
              len(external.get("refreezes") or []) == 1, str(external)[:300])
        problems, _, _ = gate(ws)
        check("after ingest-findings: gate passes against the external anchor", problems == [], str(problems))

        ws = workspace(root / "both")
        admit(ws)
        ingest(ws)
        external = load(anchor_file(anchors, ws)) if anchor_file(anchors, ws).is_file() else {}
        check("admit then ingest: two anchored steps", len(external.get("refreezes") or []) == 2, str(external)[:300])
        problems, _, _ = gate(ws)
        check("admit then ingest: gate passes", problems == [], str(problems))

        # --- THE HOLE: delete admitted checks together with the in-suite record ----
        ws = workspace(root / "drop-admit-and-record")
        admit(ws)
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["checks"] = [row for row in suite["checks"] if row["id"] != "value-is-two"]
        suite.pop("refreezes", None)
        dump(suite_path, rehash(suite))
        problems, _, _ = gate(ws)
        check("admitted checks removed with the in-suite refreezes record: gate FAILS", refused(problems), str(problems))

        ws = workspace(root / "drop-finding-and-record")
        ingest(ws)
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["checks"] = [row for row in suite["checks"] if not str(row["id"]).startswith("finding:")]
        suite.pop("refreezes", None)
        dump(suite_path, rehash(suite))
        problems, _, _ = gate(ws)
        check("ingested finding removed with the in-suite refreezes record: gate FAILS", refused(problems), str(problems))

        # --- the enforcement record is in the workspace too -------------------------
        ws = workspace(root / "rewrite-enforcement")
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["config"]["max_iterations"] = 99
        dump(suite_path, rehash(suite))
        enforcement_path = ws / ".agentic" / "enforcement.json"
        enforcement = load(enforcement_path)
        enforcement["check_suite_freeze_sha256"] = suite["harness_freeze_sha256"]
        dump(enforcement_path, enforcement)
        problems, _, _ = gate(ws)
        check("budget raised and enforcement.json rewritten to match: gate FAILS", refused(problems), str(problems))

        ws = workspace(root / "blank-enforcement")
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["config"]["max_iterations"] = 99
        dump(suite_path, rehash(suite))
        enforcement_path = ws / ".agentic" / "enforcement.json"
        enforcement = load(enforcement_path)
        enforcement["check_suite_freeze_sha256"] = None
        dump(enforcement_path, enforcement)
        problems, _, _ = gate(ws)
        check("budget raised and the enforcement digest blanked: gate FAILS", refused(problems), str(problems))

        # --- a hand edit still fails as today ---------------------------------------
        ws = workspace(root / "hand-edit")
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["config"]["max_iterations"] = 99
        dump(suite_path, rehash(suite))
        problems, _, _ = gate(ws)
        check("hand-edited budget, re-digested: gate FAILS", refused(problems), str(problems))

        # --- baseline.json is in the workspace too: the anchor pins its protected files ---
        ws = workspace(root / "protected")
        record = load(anchor_file(anchors, ws)) if anchor_file(anchors, ws).is_file() else {}
        baseline_path = ws / ".agentic" / "baseline.json"
        check("the anchor pins baseline.json's protected-file list",
              str(record.get("protected_sha256", "")).upper()
              == harness_checks.protected_digest(load(baseline_path)), str(record)[:300])
        check("clean workspace: no protected-files failure", protected(ws) == [], str(protected(ws)))
        test_file = ws / "tests" / "test_a.py"
        test_file.write_text(test_file.read_text(encoding="utf-8") + "# weakened\n", encoding="utf-8")
        check("an edited test fails on its pinned sha256", any("protected file changed" in p for p in protected(ws)),
              str(protected(ws)))
        check("one edited test gives exactly one reason",
              protected(ws) == [ANCHORED_CHANGE.format("tests/test_a.py")], str(protected(ws)))
        baseline = load(baseline_path)
        for row in baseline["protected_files"]:
            if row["path"] == "tests/test_a.py":
                row["sha256"] = prepare_context.digest(test_file)
        dump(baseline_path, baseline)
        found = protected(ws)
        check("edited test with its sha256 rewritten in baseline.json: the anchor fails the file, by name",
              ANCHORED_CHANGE.format("tests/test_a.py") in found, str(found))
        check("edited test with its sha256 rewritten in baseline.json: the list drift names the rewritten path",
              any("pinned at task time" in p and "rewritten for tests/test_a.py" in p for p in found), str(found))
        baseline["protected_files"] = [row for row in baseline["protected_files"] if row["path"] != "tests/test_a.py"]
        dump(baseline_path, baseline)
        found = protected(ws)
        check("edited test dropped from baseline.json: gate FAILS on the anchor, naming the dropped path",
              any("pinned at task time" in p and "dropped tests/test_a.py" in p for p in found)
              and ANCHORED_CHANGE.format("tests/test_a.py") in found, str(found))
        protected_anchor_cases(root, anchors)
        carried_cases(root, anchors)
        round3_cases(root, anchors)
        round4_cases(root, anchors)
        round5_cases(root, anchors)
        round6_cases(root, anchors)

        # --- no external anchor: today's check plus one plain WARNING line -----------
        ws = workspace(root / "no-anchor")
        shutil.rmtree(anchors / key_for(ws), ignore_errors=True)
        problems, result, stderr = gate(ws)
        check("anchor absent, clean suite: falls back to today's check and passes", problems == [], str(problems))
        lines = warning_lines(stderr)
        check("anchor absent: exactly one WARNING line on stderr", len(lines) == 1, stderr[-400:])
        check("anchor absent: the WARNING names the missing anchor",
              bool(lines) and "anchor.json" in lines[0] and key_for(ws) in lines[0], str(lines))
        check("anchor absent: the result records the anchor as missing, never as verified",
              (result.get("freeze_anchor") or {}).get("status") == "missing", str(result.get("freeze_anchor")))
        check("anchor absent: the gate's warnings list carries it",
              any(row.get("id") == "check-suite-anchor" for row in result.get("warnings", [])),
              str(result.get("warnings")))
        suite_path = ws / ".agentic" / "check-suite.json"
        suite = load(suite_path)
        suite["config"]["max_iterations"] = 99
        dump(suite_path, rehash(suite))
        problems, _, _ = gate(ws)
        check("anchor absent, hand-edited budget: today's check still FAILS", refused(problems), str(problems))

        # --- a new awbp task starts a fresh record and keeps the previous one ---------
        ws = workspace(root / "second-task")
        admit(ws)
        first = load(anchor_file(anchors, ws)) if anchor_file(anchors, ws).is_file() else {}
        prepare(ws)
        folder = anchors / key_for(ws)
        current = load(folder / "anchor.json") if (folder / "anchor.json").is_file() else {}
        kept = sorted(p for p in folder.glob("anchor*.json") if p.name != "anchor.json") if folder.is_dir() else []
        check("second awbp task: a fresh record with no re-freezes",
              bool(current) and current.get("refreezes") == [] and current.get("id") != first.get("id"),
              str(current)[:200])
        check("second awbp task: the previous record is kept alongside, intact",
              len(kept) == 1 and load(kept[0]).get("refreezes") == first.get("refreezes")
              and bool(first.get("refreezes")), str([p.name for p in kept]))
        problems, _, _ = gate(ws)
        check("second awbp task: gate passes on the fresh suite", problems == [], str(problems))

        # --- the suite's anchor pointer cannot steer a write anywhere else -------------
        before = sorted(str(p) for p in root.rglob("*") if p.is_file() and "escaped" in str(p))
        suite = load(ws / ".agentic" / "check-suite.json")
        suite["anchor"] = {"key": "../../escaped", "id": (suite.get("anchor") or {}).get("id")}
        check_authoring.merge(suite, admission_result(), DETECTED)
        after = sorted(str(p) for p in root.rglob("*") if "escaped" in str(p))
        check("a tampered anchor key never writes outside the anchor folder", before == after == [], str(after))
        suite = load(ws / ".agentic" / "check-suite.json")
        if isinstance(suite.get("anchor"), dict):
            suite["anchor"]["id"] = "not-the-current-record"
        check_authoring.merge(suite, admission_result(), DETECTED)
        current = load(folder / "anchor.json") if (folder / "anchor.json").is_file() else {}
        check("a suite from another task never appends to the current record",
              current.get("refreezes") == [], str(current)[:200])

        # --- default location, without writing there ---------------------------------
        os.environ.pop("AWBP_ANCHOR_DIR", None)
        default = getattr(harness_checks, "anchor_root", lambda: None)()
        shown = harness_checks.anchor_display(Path.home() / ".earned-green" / "anchors" / "k" / "anchor.json")
        os.environ["AWBP_ANCHOR_DIR"] = str(anchors)
        check("default anchor root is <home>/.earned-green/anchors (the sandboxed home here)",
              default == Path.home() / ".earned-green" / "anchors" and Path.home() == root / "home", str(default))
        check("an anchor under the home folder is shown as ~/...", shown == "~/.earned-green/anchors/k/anchor.json", shown)
        leaked = [str(REAL_HOME_ANCHORS / key_for(w)) for w in WORKSPACES if (REAL_HOME_ANCHORS / key_for(w)).exists()]
        check("no fixture wrote an anchor under the real home", leaked == [], str(leaked))
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        shutil.rmtree(root, onerror=writable_then_retry)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
