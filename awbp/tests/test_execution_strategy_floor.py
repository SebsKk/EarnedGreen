#!/usr/bin/env python3
"""The irreversible-work floor lives in declare (keep review 2026-10-03).

The propose mode was dropped from eg_execution_strategy. The proposal's one kept
rule, that irreversible or outward-facing work (or risk high or critical) is
never below `reviewed`, moved into `declare`: a declaration below it is still
accepted (the agent's choice stands, owner decision #42) but carries
`below_floor` True and a `floor_warning` sentence.

    python tests/test_execution_strategy_floor.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import execution_strategy as es          # noqa: E402

PASS, FAIL = [], []
REASON = "the change touches billing data in production and nothing can be rolled back afterwards"


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' : ' + detail if detail else ''}")


def test_floor_check_alone() -> None:
    hit = es.floor_check("Deploy the billing migration to production", "medium")
    check("floor_check: consequence words trip the floor", hit["applies"] and "deploy" in hit["because"], str(hit))
    check("floor_check: the minimum is reviewed", hit["minimum"] == "reviewed")
    check("floor_check: risk high alone trips it", es.floor_check("", "high")["because"] == ["risk high"])
    check("floor_check: ordinary medium work does not", es.floor_check("rename a helper", "medium")["applies"] is False)
    check("floor_check: whole words only (deployable is not deploy)",
          es.floor_check("make the widget deployable later", "low")["applies"] is False)


def test_declare_below_the_floor_warns() -> None:
    record = es.declare("solo", REASON, "medium", task="Deploy the billing migration to production")
    check("declare: solo on irreversible work is accepted", record["declared"] is True and record["strategy"] == "solo")
    check("declare: ... and recorded below_floor", record.get("below_floor") is True, str(record.get("floor")))
    check("declare: ... with a warning naming the rule and the trigger",
          es.FLOOR_RULE in record.get("floor_warning", "") and "deploy" in record.get("floor_warning", ""),
          record.get("floor_warning", ""))
    critical = es.declare("solo", REASON, "critical")
    check("declare: risk critical with no task text is below the floor too", critical.get("below_floor") is True)


def test_declare_at_or_above_the_floor_is_clean() -> None:
    for strategy in ("reviewed", "council", "full"):
        record = es.declare(strategy, REASON, "critical", task="Deploy the billing migration to production")
        check(f"declare: {strategy} meets the floor", record.get("below_floor") is False
              and "floor_warning" not in record, str(record.get("floor")))
    plain = es.declare("solo", REASON, "low", task="rename a helper in the parser")
    check("declare: solo on ordinary low-risk work is not below the floor",
          plain.get("below_floor") is False and plain["floor"]["applies"] is False)


def test_propose_keeps_the_same_floor() -> None:
    task = "Deploy the billing migration to production"
    proposal = es.propose(task, risk="medium")
    check("propose: its floor is the same floor_check", proposal["floor"] == es.floor_check(task, "medium"),
          str(proposal["floor"]))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_floor_check_alone()
    test_declare_below_the_floor_warns()
    test_declare_at_or_above_the_floor_is_clean()
    test_propose_keeps_the_same_floor()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
