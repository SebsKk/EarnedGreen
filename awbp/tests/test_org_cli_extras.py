#!/usr/bin/env python3
"""Org readiness O1, item 9: the other audit findings in awbp.py and prepare_context.py.

  * the pack carries the objective-ledger schema beside its gate: the gate now looks
    only there (pre_submit_gate.find_ledger_schema), so without the copy a pack's gate
    fell back to its minimal built-in check;
  * the generated run-pre-submit scripts run from any folder (they move to the
    workspace first), and the .sh is written with LF line endings: written with CRLF
    on Windows, bash stopped at `set: pipefail\\r: invalid option name`;
  * the providers advised on besides the primary come from Models/providers.json
    (maintainability finding 14), not a hand copy;
  * a truncated test command says "(+N more arguments)", not "more paths" ("-s tests"
    is not a path);
  * a declared strategy's model line says the models are advice only.

    python -B awbp/tests/test_org_cli_extras.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-extras-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

import awbp as cli          # noqa: E402
import prepare_context      # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def workspace(name: str) -> Path:
    ws = SANDBOX / name
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text("import unittest\n\nclass T(unittest.TestCase):\n"
                                            "    def test_a(self):\n        self.assertTrue(True)\n", encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "task.md").write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
    return ws


def test_pack_files() -> None:
    ws = workspace("pack")
    (ws / "tests" / "__pycache__").mkdir()
    (ws / "tests" / "__pycache__" / "test_a.cpython-311.pyc").write_bytes(b"\x00bytecode the runner rewrites")
    prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode="standard")
    agentic = ws / ".agentic"
    protected = [row["path"] for row in json.loads((agentic / "baseline.json").read_text(encoding="utf-8"))
                 ["protected_files"]]
    check("item 9: bytecode under tests/__pycache__ is not a protected input (a re-run rewrote it and failed "
          "the gate)", "tests/test_a.py" in protected and not any("__pycache__" in p for p in protected), protected)
    copy = agentic / "schemas" / "objective-ledger.schema.json"
    check("item 9: the pack carries the ledger schema beside its gate",
          copy.is_file() and copy.read_bytes() == (AWBP_DIR / "schemas" / "objective-ledger.schema.json").read_bytes())
    gate = subprocess.run([sys.executable, "-B", str(agentic / "pre_submit_gate.py"), "--ledger",
                           str(agentic / "objective-ledger.json"), "--evidence", str(agentic / "evidence.json"),
                           "--workspace", str(ws), "--no-reexecute"], cwd=ws, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300,
                          env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
    try:
        result = json.loads(gate.stdout)
    except ValueError:
        result = {}
    schema_failures = [row for row in result.get("failures", []) if "schema" in str(row).lower()]
    check("item 9: the pack's gate validates the compiled ledger against it without a schema failure",
          bool(result) and not schema_failures, schema_failures or gate.stdout[-300:] + gate.stderr[-300:])
    sh = (agentic / "run-pre-submit.sh").read_bytes()
    check("item 9: run-pre-submit.sh has LF line endings (bash rejects CRLF)", b"\r\n" not in sh, sh[:120])
    check("item 9: run-pre-submit.sh moves to the workspace first", b'cd "$(dirname "$0")/.."' in sh, sh[:200])
    ps1 = (agentic / "run-pre-submit.ps1").read_text(encoding="utf-8")
    check("item 9: run-pre-submit.ps1 moves to the workspace first", "Set-Location" in ps1 and "$PSScriptRoot" in ps1,
          ps1[:200])
    enforcement = json.loads((agentic / "enforcement.json").read_text(encoding="utf-8"))
    catalog = json.loads((AWBP_DIR.parent / "Models" / "providers.json").read_text(encoding="utf-8-sig"))
    others = [row["id"] for row in catalog["providers"] if row["id"] != prepare_context.PRIMARY_MODEL_PROVIDER]
    check("item 9: the other providers advised on are the catalogue's",
          sorted(enforcement["model_selection"]["other_providers"]) == sorted(others),
          enforcement["model_selection"].get("other_providers"))
    import resolve_capability_profile as rcp
    fake_root = SANDBOX / "fake-root"
    shutil.copytree(AWBP_DIR.parent / "Models", fake_root / "Models")
    catalog["providers"].append({"id": "o1-new-provider", "selectors": []})
    (fake_root / "Models" / "providers.json").write_text(json.dumps(catalog), encoding="utf-8")
    real_repo, rcp.REPO = rcp.REPO, fake_root
    try:
        advice = prepare_context.resolve_models({"primary_profile": "balanced-daily", "verifier_profile": None},
                                                "medium")
    finally:
        rcp.REPO = real_repo
    check("item 9: a provider added to the catalogue is advised on (derived, not copied)",
          "o1-new-provider" in (advice.get("other_providers") or {}), sorted(advice.get("other_providers") or {}))


def test_wording() -> None:
    line = cli._short_command(["python3", "-m", "unittest", "discover", "-s", "tests"])
    check("item 9: a truncated test command says 'more arguments', not 'more paths'",
          "more arguments" in line and "more paths" not in line, line)
    import execution_strategy
    record = execution_strategy.declare("solo", "a narrow mechanical rename that the repository's own tests pin")
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        cli._say_strategy(record, {})
    first = buffer.getvalue().strip().splitlines()[0]
    check("item 9: the declared strategy's model line says the models are advice only", "advice only" in first, first)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_pack_files, test_wording):
            try:
                test()
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed ({time.time() - started:.0f} s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
