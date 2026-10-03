#!/usr/bin/env python3
"""`awbp evidence`: an agent records its evidence with a command, never by hand-editing
.agentic/evidence.json.

Owner request E1 (2026-09-29). Every message that sent an agent to evidence.json (the
symbol sweep's remedy, the gate's advice for an unproven requirement, the pack appendix,
START-HERE steps 4 and 6) made it hand-write JSON, and hand-written JSON is where the
mistakes were (a bare path, a trailing comma, a duplicated row). Now:

  * `awbp evidence inspected <path> --note "<text>"` records a consumer inspection. The
    path must exist in the workspace and the note must not be empty.
  * `awbp evidence requirement <id> --command "<command>"` runs the command now; only when
    it exits 0 is the requirement recorded verified, with kind test (or --kind migration)
    so the gate re-runs it. `--not-applicable "<reason>"` records it not applicable. The id
    must be in .agentic/objective-ledger.json.
  * `awbp evidence list` prints what is recorded.
  * Writes are atomic, keep every other key, replace the row for the same path or id, and
    the file passes evidence_shape_problems. Exit codes from the one table, --json, a
    runnable Next line. A write is refused (exit 2) when no task here is live.

End to end on a real standard task in a sandbox: check RED on the symbol sweep, record the
inspections with the command, check GREEN; gate FAIL on the unproven requirement, record it
with the command, gate PASS; then the refusals.

    python -B awbp/tests/test_org_evidence_command.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
REPO = AWBP_DIR.parent
AWBP_PY = AWBP_DIR / "awbp.py"
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="e1-evidence-"))
for name in ("HOME", "USERPROFILE"):
    os.environ[name] = str(SANDBOX / "home")
for name in ("TEMP", "TMP", "TMPDIR"):
    os.environ[name] = str(SANDBOX / "tmp")
(SANDBOX / "home").mkdir()
(SANDBOX / "tmp").mkdir()
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")

import harness_checks  # noqa: E402
import pre_submit_gate  # noqa: E402

PASS, FAIL = [], []
APPENDIX: list[str] = []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail != '' and not condition else ''}")


def env() -> dict:
    values = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE", "AWBP_TASK_IDLE_HOURS")}
    values["NO_COLOR"] = "1"
    return values


def awbp(ws: Path, *args: str) -> tuple[int, str, str]:
    done = subprocess.run([sys.executable, "-B", str(AWBP_PY), *args], cwd=ws, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env(), timeout=600)
    return done.returncode, done.stdout, done.stderr


def gate(ws: Path) -> tuple[int, dict]:
    command = ([shutil.which("powershell") or "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                str(ws / ".agentic" / "run-pre-submit.ps1")] if os.name == "nt"
               else ["bash", str(ws / ".agentic" / "run-pre-submit.sh")])
    done = subprocess.run(command, cwd=ws, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env(), timeout=900)
    result_path = ws / ".agentic" / "pre-submit-result.json"
    result = json.loads(result_path.read_text(encoding="utf-8-sig")) if result_path.exists() else {}
    return done.returncode, result


def evidence(ws: Path) -> dict:
    return json.loads((ws / ".agentic" / "evidence.json").read_text(encoding="utf-8-sig"))


def repo(name: str) -> Path:
    ws = SANDBOX / name
    (ws / "tests").mkdir(parents=True)
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / "use.py").write_text("from mod import value\nprint(value())\n", encoding="utf-8")
    (ws / "tests" / "test_a.py").write_text(
        "import unittest\nimport mod\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        self.assertIn(mod.value(), (1, 2))\n", encoding="utf-8")
    return ws


def one_object(label: str, code: int, stdout: str) -> dict:
    try:
        answer = json.loads(stdout)
    except ValueError:
        answer = None
    check(f"--json: {label}: stdout is exactly one JSON object",
          isinstance(answer, dict) and stdout.strip().count("\n") == 0, stdout[:400])
    answer = answer if isinstance(answer, dict) else {}
    check(f"--json: {label}: it carries verdict, exit, next_command and files, exit = the process exit",
          {"verdict", "exit", "next_command", "files"} <= set(answer) and answer.get("exit") == code, answer)
    return answer


def end_to_end() -> None:
    ws = repo("flow")
    awbp(ws, "init")
    code, out, err = awbp(ws, "task", "Change value() in mod.py so it returns 2.", "--force-mode", "standard",
                          "--state-lives-in", "none")
    check("setup: a standard task is prepared", code == 0, out[-400:] + err[-400:])
    appendix = ws / ".agentic" / "agent_prompt_appendix.txt"
    APPENDIX.append(appendix.read_text(encoding="utf-8") if appendix.exists() else "")
    rid = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8-sig"))["requirements"][0]["id"]
    before_keys = set(evidence(ws))
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")

    code, out, err = awbp(ws, "check")
    feedback = (ws / ".agentic" / "loop-feedback.json").read_text(encoding="utf-8-sig")
    check("check is RED on the symbol sweep before anything is recorded",
          code == 1 and "symbol-sweep" in out and "use.py" in feedback, out[-600:])
    check("the sweep's remedy names the evidence command, not a hand edit",
          "evidence inspected" in out and '{"path":' not in out, out[-600:])

    code, out, err = awbp(ws, "evidence", "inspected", "use.py", "--note", "prints value(); 2 is fine")
    check("evidence inspected use.py: exit 0", code == 0, out + err)
    check("evidence inspected: prints a runnable Next line (awbp check)",
          "Next:" in out and str(AWBP_PY) in out and " check" in out, out)
    code, out, err = awbp(ws, "evidence", "inspected", "tests/test_a.py", "--note", "accepts 1 or 2")
    check("evidence inspected tests/test_a.py: exit 0", code == 0, out + err)
    code, out, err = awbp(ws, "evidence", "inspected", "use.py", "--note", "prints value(); 2 still prints",
                          "--json")
    answer = one_object("inspected", code, out)
    check("--json: inspected: verdict recorded, next_command is the check",
          answer.get("verdict") == "recorded" and " check" in str(answer.get("next_command")), answer)
    rows = evidence(ws).get("consumer_inspections", [])
    check("recording the same path again replaces its row, never duplicates it",
          [r["path"] for r in rows].count("use.py") == 1
          and any(r["path"] == "use.py" and r["note"] == "prints value(); 2 still prints" for r in rows), rows)
    check("every other key of evidence.json is kept", before_keys <= set(evidence(ws)),
          sorted(before_keys - set(evidence(ws))))
    check("the written file passes evidence_shape_problems", harness_checks.evidence_shape_problems(evidence(ws)) == [],
          harness_checks.evidence_shape_problems(evidence(ws)))
    check("the write is atomic: no temporary file is left in .agentic",
          not [p.name for p in (ws / ".agentic").iterdir() if "evidence" in p.name and p.name != "evidence.json"],
          [p.name for p in (ws / ".agentic").iterdir()])

    code, out, err = awbp(ws, "check")
    check("check is GREEN once the inspections are recorded with the command", code == 0, out[-600:])

    code, result = gate(ws)
    reasons = " ".join(str(f.get("reason")) for f in result.get("failures", []))
    check("the gate FAILs on the unproven requirement", code == 1 and rid in reasons, reasons[:600])
    check("the task pack's gate copy quotes the placeholder so the remedy is a copyable argument",
          '--command "<a command that fails without it>"' in reasons and '--not-applicable "<why>"' in reasons,
          reasons[:900])
    check("the gate's advice names the evidence command, not JSON to hand-write",
          "evidence requirement" in reasons and '"status": "verified"' not in reasons, reasons[:800])

    # refusals, while the task is live
    code, out, err = awbp(ws, "evidence", "requirement", "REQ-NOPE", "--command", "python3 -c pass")
    check("refused: an unknown requirement id (exit 2)", code == 2 and "REQ-NOPE" in out + err, out + err)
    code, out, err = awbp(ws, "evidence", "inspected", "no_such_file.py", "--note", "x")
    check("refused: a path that is not in the workspace (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "inspected", "../outside.py", "--note", "x")
    check("refused: a path outside the workspace (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "inspected", "use.py", "--note", "   ")
    check("refused: an empty note (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "requirement", rid, "--command",
                          "python3 -c \"import sys; sys.exit(3)\"")
    check("refused: a command that fails now (exit 1), and it says the exit code", code == 1 and "3" in out + err,
          out + err)
    check("... and nothing is recorded for it", not [r for r in evidence(ws).get("requirements") or []
                                                     if r.get("requirement_id") == rid], evidence(ws).get("requirements"))
    code, out, err = awbp(ws, "evidence", "requirement", rid, "--not-applicable", "  ")
    check("refused: not applicable with an empty reason (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "requirement", rid, "--command", "python3 -m unittest tests.test_a",
                          "--json")
    answer = one_object("requirement", code, out)
    check("evidence requirement --command: exit 0 and the next_command is the gate",
          code == 0 and "run-pre-submit" in str(answer.get("next_command")), answer)
    rows = [r for r in evidence(ws).get("requirements") or [] if r.get("requirement_id") == rid]
    check("the row is verified with a test item, its command and exit code 0 (the gate re-runs it)",
          len(rows) == 1 and rows[0].get("status") == "verified"
          and rows[0].get("evidence") == [{"kind": "test", "command": "python3 -m unittest tests.test_a", "exit_code": 0}],
          rows)
    code, out, err = awbp(ws, "evidence", "requirement", rid, "--not-applicable", "not applicable for the test")
    rows = [r for r in evidence(ws).get("requirements") or [] if r.get("requirement_id") == rid]
    check("not applicable replaces the row for the same id", code == 0 and len(rows) == 1
          and rows[0].get("status") == "not_applicable" and rows[0].get("reason"), rows)
    awbp(ws, "evidence", "requirement", rid, "--command", "python3 -m unittest tests.test_a")
    code, out, err = awbp(ws, "evidence", "list")
    check("evidence list: exit 0, names the inspections and the requirement",
          code == 0 and "use.py" in out and "tests/test_a.py" in out and rid in out, out)
    code, out, err = awbp(ws, "evidence", "list", "--json")
    answer = one_object("list", code, out)
    check("--json: list carries the rows in detail",
          rid in json.dumps(answer.get("detail")) and "use.py" in json.dumps(answer.get("detail")), answer)
    check("the file still passes evidence_shape_problems",
          harness_checks.evidence_shape_problems(evidence(ws)) == [], evidence(ws))

    code, result = gate(ws)
    check("the gate PASSes once the requirement is recorded with the command",
          code == 0 and result.get("verdict") == "PASS", json.dumps(result.get("failures"))[:600])

    # the gate PASS finished the task: a write is refused now
    code, out, err = awbp(ws, "evidence", "inspected", "use.py", "--note", "late")
    check("refused: no live task (the gate PASS finished it), exit 2", code == 2 and "live" in (out + err).lower(),
          out + err)
    code, out, err = awbp(ws, "evidence", "inspected", "use.py", "--note", "late", "--json")
    answer = one_object("no live task", code, out)
    check("--json: the refusal is a missing prerequisite whose next_command starts a task",
          answer.get("verdict") == "missing-prerequisite" and " task" in str(answer.get("next_command")), answer)

    bare = repo("bare")
    awbp(bare, "init")
    code, out, err = awbp(bare, "evidence", "inspected", "use.py", "--note", "x")
    check("refused: no task at all here (exit 2)", code == 2, out + err)


def messages() -> None:
    import awbp as awbp_module
    fallback = awbp_module.sweep_remedy(None, "use.py") if hasattr(awbp_module, "sweep_remedy") else str(
        getattr(awbp_module, "SWEEP_REMEDY", ""))
    check("awbp check's fallback sweep remedy names the runnable evidence inspected command, not a hand edit",
          "evidence inspected use.py --note" in fallback and str(AWBP_PY) in fallback
          and "consumer_inspections" not in fallback, fallback)
    remedy = harness_checks.CONSUMER_REMEDY.format(path="use.py")
    check("CONSUMER_REMEDY names the evidence command for this path", "evidence inspected" in remedy
          and "use.py" in remedy and "--note" in remedy, remedy)
    commands = getattr(pre_submit_gate, "unproven_commands", lambda rid: {})("REQ-1")
    try:
        advice = pre_submit_gate.UNPROVEN.format(rid="REQ-1", statement="s", **commands)
    except KeyError as error:
        advice = f"UNPROVEN could not be formatted: {error!r}"
    check("UNPROVEN names the evidence command for verified and for not applicable",
          "evidence requirement" in advice and "--command" in advice and "--not-applicable" in advice, advice)
    check("the pack appendix names the evidence command, runnably, for an inspection and a requirement",
          "evidence inspected" in APPENDIX[0] and "evidence requirement" in APPENDIX[0]
          and "--not-applicable" in APPENDIX[0] and str(AWBP_PY) in APPENDIX[0], APPENDIX[0][-1500:])
    start = (REPO / "START-HERE.md").read_text(encoding="utf-8")
    step4 = start.split("## 4.")[1].split("## 5.")[0]
    step6 = start.split("## 6.")[1].split("## 7.")[0]
    check("START-HERE step 4 records an inspection with the command", "evidence inspected" in step4, step4[:300])
    check("START-HERE step 6 records a requirement with the command",
          "evidence requirement" in step6 and "--not-applicable" in step6, step6[:300])
    lite = step6.split("**lite**")[1] if "**lite**" in step6 else ""
    check("START-HERE's critical route records the approval and the verifier's result with the command",
          "evidence approval" in step6 and "evidence verification" in step6 and "critical" in step6, step6[-900:])
    # Keep review 2026-10-03 (release 0.7.3): the gate no longer demands a run or a claim for a lite task;
    # START-HERE's lite route records ambiguities with the command and says runs and the claim are not demanded.
    check("START-HERE's lite route records ambiguities with the command, says a run and a claim are not demanded, not JSON",
          "evidence ambiguity" in lite and "does not demand" in lite
          and '"completion_claim"' not in lite and '"verification_runs"' not in lite, lite[:600])
    code, out, err = awbp(SANDBOX, "--help")
    check("awbp --help lists evidence", code == 0 and "awbp evidence" in out, out[:300])
    code, out, err = awbp(SANDBOX, "evidence", "--help")
    check("awbp evidence --help lists every subcommand",
          code == 0 and all(word in out for word in ("inspected", "requirement", "ambiguity", "run", "done", "approval",
                                                   "verification", "list")),
          out[:500])
    code, out, err = awbp(SANDBOX, "evidence", "requirement", "--help")
    check("awbp evidence requirement --help names --path and --kind", code == 0 and "--path" in out and "--kind" in out,
          out[-800:])


LITE_TASK = ("The function value() in mod.py must return 2.\n"
             "The change must be documented in docs/notes.md.\n")


def lite_end_to_end() -> None:
    """A lite task (agent-recorded evidence) reaches gate PASS with only the evidence command:
    requirement rows (one needing documentation evidence, proven by a path) and the material
    ambiguity. Since the keep review of 2026-10-03 (command:evidence) the gate demands no
    verification run and no completion claim in a lite task: the rows it re-runs are the proof.
    A run, once recorded, is still re-run by the gate, and done still records the claim."""
    ws = repo("lite")
    awbp(ws, "init")
    code, out, err = awbp(ws, "task", "--task-file", str(SANDBOX / "lite-task.md"), "--force-mode", "lite",
                          "--state-lives-in", "none")
    check("lite setup: a lite task is prepared", code == 0, out[-400:] + err[-400:])
    ledger = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8-sig"))
    requirements = {row["id"]: row for row in ledger["requirements"]}
    doc = next((rid for rid, row in requirements.items() if "documentation" in row.get("evidence_required", [])), None)
    tested = next((rid for rid, row in requirements.items() if "test" in row.get("evidence_required", [])), None)
    check("lite setup: the ledger holds a requirement needing test evidence and one needing documentation",
          doc is not None and tested is not None and doc != tested, requirements)
    ambiguities = [row["id"] for row in ledger.get("ambiguities", []) if row.get("material")]
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    (ws / "docs").mkdir()
    (ws / "docs" / "notes.md").write_text("value() now returns 2.\n", encoding="utf-8")

    code, result = gate(ws)
    reasons = " ".join(f"{f.get('id')}: {f.get('reason')}" for f in result.get("failures", []))
    check("lite: the gate FAILs before anything is recorded", code == 1, reasons[:400])
    for needle, what in (("evidence ambiguity", "the material ambiguity"), ("evidence requirement", "a pending row")):
        check(f"lite: the gate's failure for {what} names the command ({needle})", needle in reasons, reasons[:1500])
    failed_ids = [f.get("id") for f in result.get("failures", [])]
    check("lite: the gate demands no verification run and no completion claim (keep review, command:evidence)",
          "verification-runs" not in failed_ids and "completion-claim" not in failed_ids
          and "evidence run" not in reasons and "evidence done" not in reasons, failed_ids)

    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2, documented")
    check("refused: done while requirement rows are missing (exit 2), and it names them",
          code == 2 and (tested or "?") in out + err, out + err)
    if tested:
        code, out, err = awbp(ws, "evidence", "requirement", tested, "--command", "python3 -m unittest tests.test_a")
        check("lite: the tested requirement is recorded with its command", code == 0, out + err)
    if doc:
        code, out, err = awbp(ws, "evidence", "requirement", doc, "--kind", "documentation", "--path", "docs/none.md")
        check("refused: an evidence path that is not in the workspace (exit 2)", code == 2, out + err)
        code, out, err = awbp(ws, "evidence", "requirement", doc, "--kind", "test", "--path", "docs/notes.md")
        check("refused: a path for a kind the gate re-runs as a command (exit 2)", code == 2, out + err)
        code, out, err = awbp(ws, "evidence", "requirement", doc, "--command", "python3 -m unittest tests.test_a")
        check("lite: the documentation requirement's test item is recorded", code == 0, out + err)
        code, out, err = awbp(ws, "evidence", "requirement", doc, "--kind", "documentation", "--path", "docs/notes.md")
        check("lite: the documentation item is recorded with its path", code == 0, out + err)
        rows = [r for r in evidence(ws)["requirements"] if r["requirement_id"] == doc]
        kinds = sorted(item.get("kind") for item in rows[0].get("evidence", [])) if rows else []
        check("a second record for the same requirement adds its kind and keeps the other (one row, two items)",
              len(rows) == 1 and kinds == ["documentation", "test"]
              and any(item.get("path") == "docs/notes.md" for item in rows[0]["evidence"]), rows)
    for amb in ambiguities:
        code, out, err = awbp(ws, "evidence", "ambiguity", amb, "--resolution", "equivalent wording is accepted",
                              "--authority", "the task text")
        check(f"lite: ambiguity {amb} is resolved with the command", code == 0, out + err)
    code, out, err = awbp(ws, "evidence", "ambiguity", "AMB-NOPE", "--resolution", "x", "--authority", "y")
    check("refused: an unknown ambiguity id (exit 2)", code == 2, out + err)
    code, result = gate(ws)
    check("lite: the gate PASSes on requirement rows and resolved ambiguities alone, with no run and no claim",
          code == 0 and result.get("verdict") == "PASS" and not evidence(ws).get("verification_runs")
          and evidence(ws).get("completion_claim", {}).get("status") != "ready",
          json.dumps(result.get("failures"))[:900])
    code, out, err = awbp(ws, "evidence", "run", "--command", "python3 -c \"import sys; sys.exit(4)\"")
    check("refused: a verification run that fails now (exit 1), nothing recorded",
          code == 1 and not evidence(ws).get("verification_runs"), out + err)
    code, out, err = awbp(ws, "evidence", "run", "--command", "python3 -m unittest discover -s tests")
    check("lite: a verification run is recorded", code == 0, out + err)
    awbp(ws, "evidence", "run", "--command", "python3 -m unittest discover -s tests")
    check("the same run recorded twice is one row", len(evidence(ws).get("verification_runs") or []) == 1,
          evidence(ws).get("verification_runs"))
    code, out, err = awbp(ws, "evidence", "done", "--summary", "  ")
    check("refused: done with an empty summary (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2, documented", "--json")
    answer = one_object("done", code, out)
    check("lite: done records the completion claim ready, next_command is the gate",
          code == 0 and evidence(ws).get("completion_claim", {}).get("status") == "ready"
          and "run-pre-submit" in str(answer.get("next_command")), answer)
    check("lite: the file passes evidence_shape_problems", harness_checks.evidence_shape_problems(evidence(ws)) == [],
          evidence(ws))
    code, result = gate(ws)
    check("lite: the gate PASSes on evidence recorded only with the command",
          code == 0 and result.get("verdict") == "PASS", json.dumps(result.get("failures"))[:900])


def critical_end_to_end() -> None:
    """A critical task reaches gate PASS with no hand edit: the human scope approval and the
    independent verifier's result are RECORDED by the command (who and what), never decided."""
    ws = repo("critical")
    awbp(ws, "init")
    code, out, err = awbp(ws, "task", "The function value() in mod.py must return 2.", "--force-mode", "critical",
                          "--state-lives-in", "none")
    check("critical setup: a critical task is prepared", code == 0, out[-400:] + err[-400:])
    ledger = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8-sig"))
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    for path in ("use.py", "tests/test_a.py"):
        awbp(ws, "evidence", "inspected", path, "--note", "still works with 2")
    for row in ledger["requirements"]:
        awbp(ws, "evidence", "requirement", row["id"], "--command", "python3 -m unittest tests.test_a")
    code, result = gate(ws)
    reasons = " ".join(f"{f.get('id')}: {f.get('reason')}" for f in result.get("failures", []))
    check("critical: the gate FAILs without the approval and the verifier's result", code == 1, reasons[:400])
    check("critical: the gate's failures name evidence approval and evidence verification",
          "evidence approval" in reasons and "evidence verification" in reasons, reasons[:1500])
    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2")
    check("critical: done is refused and names the approval and the verification",
          code == 2 and "evidence approval" in out + err and "evidence verification" in out + err, out + err)
    code, out, err = awbp(ws, "evidence", "approval", "--by", "  ", "--scope", "value() returns 2")
    check("refused: an approval with no approver (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "approval", "--by", "the product owner", "--scope", " ")
    check("refused: an approval with no scope (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "approval", "--by", "the product owner (in chat)",
                          "--scope", "change value() in mod.py to return 2")
    check("critical: the approval is recorded, and the printed line says it records a person's approval",
          code == 0 and "approv" in out.lower() and "record" in out.lower(), out + err)
    approval = evidence(ws).get("scope_approval") or {}
    check("the approval row is status approved with who and what",
          approval.get("status") == "approved" and approval.get("approved_by") == "the product owner (in chat)"
          and approval.get("scope") == "change value() in mod.py to return 2", approval)
    (ws / "review.md").write_text("Independent review: value() returns 2; no finding.\n", encoding="utf-8")
    code, out, err = awbp(ws, "evidence", "verification", "--by", "a clean-context reviewer", "--verdict", "PASS",
                          "--report", "no-such-report.md")
    check("refused: a verifier report that is not in the workspace (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "verification", "--by", " ", "--verdict", "PASS", "--report", "review.md")
    check("refused: a verification with no verifier (exit 2)", code == 2, out + err)
    code, out, err = awbp(ws, "evidence", "verification", "--by", "a clean-context reviewer", "--verdict", "PASS",
                          "--report", "review.md", "--json")
    answer = one_object("verification", code, out)
    verification = evidence(ws).get("independent_verification") or {}
    check("critical: the verifier's result is recorded with the verdict, who, the report and the pack's profile",
          code == 0 and verification.get("status") == "PASS" and verification.get("verified_by") == "a clean-context reviewer"
          and verification.get("verifier_profile") == "adversarial-review"
          and any(item.get("path") == "review.md" for item in verification.get("evidence") or []), verification)
    check("--json: verification next_command is the gate", "run-pre-submit" in str(answer.get("next_command")), answer)
    code, out, err = awbp(ws, "evidence", "approval", "--help")
    check("approval --help says it records a person's approval the agent must actually have",
          code == 0 and "human" in out.lower() and "never" in out.lower(), out[-600:])
    code, out, err = awbp(ws, "evidence", "verification", "--help")
    check("verification --help says it records an independent verifier's result the agent must actually have",
          code == 0 and "independent" in out.lower() and "never" in out.lower(), out[-600:])
    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2")
    check("critical: done records the claim once the approval and the verification are there", code == 0, out + err)
    check("critical: the file passes evidence_shape_problems", harness_checks.evidence_shape_problems(evidence(ws)) == [],
          evidence(ws))
    code, result = gate(ws)
    check("critical: the gate PASSes on evidence recorded only with the command",
          code == 0 and result.get("verdict") == "PASS", json.dumps(result.get("failures"))[:900])
    # A verifier finding that never reached the suite: the gate (run from .agentic) FAILs on it,
    # and done must see the same file, although it imports the gate from the checkout.
    findings = ws / ".agentic" / "verifier-findings.json"
    findings.write_text(json.dumps({"findings": [{"id": "VF-1", "summary": "value() misses 3"}]}), encoding="utf-8")
    code, result = gate(ws)
    check("critical: the gate FAILs on a verifier finding not ingested into the suite",
          code == 1 and "verifier-findings" in [f.get("id") for f in result.get("failures", [])],
          json.dumps(result.get("failures"))[:600])
    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2")
    check("critical: done is refused on the same uningested verifier finding (exit 2)",
          code == 2 and "verifier-findings" in out + err and "finding:VF-1" in out + err, out + err)
    # A malformed verifier-findings.json (review round6c, finding A): both the gate and done
    # refuse cleanly, naming the file, never with a traceback.
    for label, text in (("invalid JSON", '{"findings": [ '), ("string rows", '{"findings": ["VF-1"]}'),
                        ("a top-level list", '[{"id": "VF-1"}]'), ("findings not a list", '{"findings": "VF-1"}')):
        findings.write_text(text, encoding="utf-8")
        code, result = gate(ws)
        named = [f.get("reason", "") for f in result.get("failures", []) if f.get("id") == "verifier-findings"]
        check(f"critical: verifier-findings.json with {label}: the gate FAILs naming the file",
              code == 1 and result.get("verdict") == "FAIL" and any("verifier-findings.json" in r for r in named),
              json.dumps(result.get("failures"))[:600])
        code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2")
        check(f"critical: verifier-findings.json with {label}: done is refused (exit 2) naming it, no traceback",
              code == 2 and "verifier-findings.json" in out + err and "Traceback" not in out + err, out + err)
    findings.unlink()


def no_executable_check() -> None:
    """A harness-evidence task whose frozen suite has nothing it can execute (no test command):
    the gate re-requires a verification run there, so `evidence done` must refuse without one
    (the rule is the gate's own, shared, not a second copy)."""
    ws = SANDBOX / "no-tests"
    ws.mkdir()
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    awbp(ws, "init")
    code, out, err = awbp(ws, "task", "The function value() in mod.py must return 2.", "--force-mode", "standard",
                          "--state-lives-in", "none")
    check("no-exec setup: a standard task is prepared", code == 0, out[-400:] + err[-400:])
    suite = json.loads((ws / ".agentic" / "check-suite.json").read_text(encoding="utf-8-sig"))
    check("no-exec setup: the frozen suite has no executable check",
          not any(row.get("kind") in ("acceptance", "differential", "property", "finding") for row in suite["checks"]),
          [row.get("kind") for row in suite["checks"]])
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    ledger = json.loads((ws / ".agentic" / "objective-ledger.json").read_text(encoding="utf-8-sig"))
    proof = "python3 -c \"import mod; assert mod.value() == 2\""
    for row in ledger["requirements"]:
        awbp(ws, "evidence", "requirement", row["id"], "--command", proof)
    code, result = gate(ws)
    check("no-exec: the gate FAILs on verification-runs", code == 1 and "verification-runs" in
          [f.get("id") for f in result.get("failures", [])], json.dumps(result.get("failures"))[:600])
    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2")
    check("no-exec: done is refused while the gate would fail on the missing run (exit 2), naming evidence run",
          code == 2 and "evidence run" in out + err, out + err)
    awbp(ws, "evidence", "run", "--command", proof)
    code, out, err = awbp(ws, "evidence", "done", "--summary", "value() returns 2")
    check("no-exec: done records once the run is there", code == 0, out + err)
    code, result = gate(ws)
    check("no-exec: the gate PASSes", code == 0 and result.get("verdict") == "PASS",
          json.dumps(result.get("failures"))[:600])


def main() -> int:
    (SANDBOX / "lite-task.md").write_text(LITE_TASK, encoding="utf-8")
    try:
        end_to_end()
        lite_end_to_end()
        critical_end_to_end()
        no_executable_check()
        messages()
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
