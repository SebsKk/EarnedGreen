#!/usr/bin/env python3
"""The advice for an unproven requirement must be advice that works.

Since the 2026-09-28 org-readiness round (owner decision: keep the stricter gate) a
requirement nothing proves fails the pre-submit gate, and the failure names the ways
out. Run for real on a lean task (scratchpad gate-proof-exp): a check the agent appends
to .agentic/check-suite.json with "requirement_ref" proves it, and so does a verified
evidence row; but an appended check carrying "authored_by": "harness" (copied from an
existing check) changes the frozen digest and fails the gate for integrity. So the advice
must warn against that field, and the pack's own instructions must say what the gate
says: the harness generates the suite evidence, and each requirement still needs a proof.

    python -B tests/test_org_gate_proof_advice.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import harness_checks  # noqa: E402
import pre_submit_gate  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def main() -> int:
    advice = pre_submit_gate.UNPROVEN.format(rid="REQ-1", statement="the total is rounded half up",
                                             **pre_submit_gate.unproven_commands("REQ-1"))
    check("the advice names the three proofs: a check naming the requirement (a test that fails on the old code, "
          "frozen with awbp admit), or an evidence row recorded with awbp evidence requirement (E1: never by hand)",
          "requirement_ref" in advice and "fails on the old code" in advice and "awbp admit" in advice
          and "evidence requirement REQ-1 --command" in advice and "--not-applicable" in advice, advice)
    check("the advice no longer sends the agent to the deprecated awbp author (keep review 2026-10-03)",
          "awbp author" not in advice, advice)
    source = (HERE / "prepare_context.py").read_text(encoding="utf-8")
    check("the pack appendix no longer sends the agent to awbp author", "awbp author" not in source)
    check("the pack appendix no longer demands a verification run and a completion claim in a lite task",
          "record at least one verification run" not in source and "mark the completion claim ready" not in source)
    check("the advice warns that an appended check must not carry \"authored_by\": \"harness\"",
          '"authored_by": "harness"' in advice, advice)

    # the premise of that warning, on the real digest functions
    suite = {"checks": [{"id": "public-tests", "kind": "acceptance", "authored_by": "harness", "command": ["x"]}],
             "config": {}}
    frozen = harness_checks.harness_freeze_sha256(suite)
    mine = {"id": "mine", "kind": "acceptance", "requirement_ref": "REQ-1", "command": ["y"]}
    check("premise: an appended check without a harness author leaves the frozen digest unchanged",
          harness_checks.harness_freeze_sha256({**suite, "checks": suite["checks"] + [mine]}) == frozen)
    check("premise: the same check marked authored_by harness changes it",
          harness_checks.harness_freeze_sha256(
              {**suite, "checks": suite["checks"] + [{**mine, "authored_by": "harness"}]}) != frozen)

    source = (HERE / "prepare_context.py").read_text(encoding="utf-8")
    check("the pack appendix no longer tells a lean task only 'Do NOT transcribe evidence rows'",
          "Do NOT transcribe evidence rows - " not in source)
    check("the pack appendix says the gate fails while a requirement has no proof, and how to prove it",
          "no proof" in source and "requirement_ref" in source and "not_applicable" in source)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
