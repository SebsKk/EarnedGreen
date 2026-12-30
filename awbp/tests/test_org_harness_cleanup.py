#!/usr/bin/env python3
"""What the three org-readiness audits listed in the harness files, beyond items 1-5.

Org-readiness O3 item 6:

  * the gate reads its ledger schema from beside itself only, never from an
    ancestor folder's schemas/ (audit-maintainability rank 8, find_ledger_schema);
  * dead code the audit named is gone (check_authoring.to_suite, host_rules.js_fields,
    check_adversary.WITNESS_TIMEOUT; audit-maintainability rank 22);
  * awbp init's summary calls the arguments it hides "arguments", not "paths"
    (audit-agent-access low finding (5): '-s tests' shown as '+2 more paths');
  * the probe's policy text no longer claims a gate behaviour that does not exist
    ("critical: an uncovered substantive hunk fails the gate").

    python -B awbp/tests/test_org_harness_cleanup.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

import check_adversary  # noqa: E402
import check_authoring  # noqa: E402
import host_rules  # noqa: E402
import necessity_probe  # noqa: E402
import pre_submit_gate  # noqa: E402

PASS, FAIL = [], []
SCHEMA = "objective-ledger.schema.json"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:400] if detail != '' else ''}")


def schema_lookup(root: Path) -> None:
    outer = root / "outer"
    (outer / "schemas").mkdir(parents=True)
    (outer / "schemas" / SCHEMA).write_text(json.dumps({"title": "SOMEONE ELSE'S"}), encoding="utf-8")
    pack = outer / "ws" / ".agentic"
    pack.mkdir(parents=True)
    original = pre_submit_gate.HERE
    try:
        pre_submit_gate.HERE = pack
        found = pre_submit_gate.find_ledger_schema()
        check("schema: an ancestor's schemas/ folder is not the gate's schema", found is None, found)
        (pack / SCHEMA).write_text(json.dumps({"title": "BESIDE THE GATE"}), encoding="utf-8")
        found = pre_submit_gate.find_ledger_schema()
        check("schema: a copy beside a pack's gate is used", (found or {}).get("title") == "BESIDE THE GATE", found)
        pre_submit_gate.HERE = original
        found = pre_submit_gate.find_ledger_schema()
        check("schema: the live gate still finds awbp/schemas", bool(found) and "properties" in found,
              list((found or {}).keys()))
    finally:
        pre_submit_gate.HERE = original


def dead_code() -> None:
    check("dead code: check_authoring.to_suite is gone", not hasattr(check_authoring, "to_suite"))
    check("dead code: host_rules.js_fields is gone", not hasattr(host_rules, "js_fields"))
    check("dead code: check_adversary.WITNESS_TIMEOUT is gone (the witness runs under the check timeout)",
          not hasattr(check_adversary, "WITNESS_TIMEOUT"))
    brief = check_adversary.build_brief("task", {"checks": []}, {}, {})
    check("adversary: the brief's witness example uses python3, which the harness maps, not a bare python",
          '"python3",' in brief and '"python",' not in brief, brief[-400:])


def init_summary(root: Path) -> None:
    repo = root / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_a.py").write_text("import unittest\n", encoding="utf-8")
    completed = subprocess.run([sys.executable, "-B", str(HERE / "project_detect.py"), "--workspace", str(repo),
                                "--no-verify"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    line = next((row for row in completed.stdout.splitlines() if row.startswith("test command")), "")
    check("init: hidden arguments are called arguments, not paths",
          "more arguments" in line and "more paths" not in line, line)


def probe_policy() -> None:
    source = Path(necessity_probe.__file__).read_text(encoding="utf-8")
    check("probe: the policy text claims no gate failure the gate does not have",
          "uncovered substantive hunk fails the gate" not in source)
    check("probe: the policy text says where the gate reports uncovered hunks", "`necessity` section" in source)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-org-cleanup-"))
    try:
        for step, needs_root in ((schema_lookup, True), (dead_code, False), (init_summary, True), (probe_policy, False)):
            try:
                step(root / step.__name__) if needs_root else step()
            except Exception as error:  # noqa: BLE001  a crash is a failed check, not a crashed file
                check(f"{step.__name__}: ran", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
