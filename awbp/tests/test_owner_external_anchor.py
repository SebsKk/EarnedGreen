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

Every fixture writes its anchors under AWBP_ANCHOR_DIR in a temp folder; the
test also proves nothing landed under the real home for its workspaces.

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
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import check_authoring      # noqa: E402
import harness_checks       # noqa: E402
import prepare_context      # noqa: E402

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


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-owner-anchor-"))
    anchors = root / "anchors"
    saved = os.environ.get("AWBP_ANCHOR_DIR")
    os.environ["AWBP_ANCHOR_DIR"] = str(anchors)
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
        os.environ["AWBP_ANCHOR_DIR"] = str(anchors)
        check("default anchor root is <home>/.earned-green/anchors", default == REAL_HOME_ANCHORS, str(default))
        leaked = [str(REAL_HOME_ANCHORS / key_for(w)) for w in WORKSPACES if (REAL_HOME_ANCHORS / key_for(w)).exists()]
        check("no fixture wrote an anchor under the real home", leaked == [], str(leaked))
    finally:
        if saved is None:
            os.environ.pop("AWBP_ANCHOR_DIR", None)
        else:
            os.environ["AWBP_ANCHOR_DIR"] = saved
        shutil.rmtree(root, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
