#!/usr/bin/env python3
"""Org readiness O1, item 7 (maintainability finding 14): argparse choices come from the single sources.

awbp.py kept its own copies of the strategies, modes, risk levels and executor
profiles (3 of the 8 profiles in Models/profiles.json), and prepare_context kept its
own mode list. Adding a strategy, mode, risk level or profile needed 3 to 6 hand
edits, and a missed one left argparse silently rejecting the value. Now:

  --strategy    execution_strategy.STRATEGIES, in rank order
  --force-mode  adaptive_router.MODE_RANK, in rank order (and prepare_context.FORCEABLE_MODES)
  --risk        resolve_capability_profile.RISK, in rank order
  --executor    every profile id in Models/profiles.json

Each is also proven DERIVED, not merely equal today: an entry added to the source
at run time appears in the parser.

    python -B awbp/tests/test_org_cli_choices.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-choices-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

import adaptive_router             # noqa: E402
import awbp as cli                 # noqa: E402
import execution_strategy          # noqa: E402
import prepare_context             # noqa: E402
import resolve_capability_profile  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def choices(option: str) -> list:
    parser = cli.build_parser()
    sub = next(action for action in parser._actions if action.__class__.__name__ == "_SubParsersAction")
    task = sub.choices["task"]
    return list(next(action.choices or [] for action in task._actions if option in action.option_strings))


def ranked(table: dict) -> list[str]:
    return sorted(table, key=lambda k: table[k]["rank"] if isinstance(table[k], dict) else table[k])


def test_equal_to_the_sources() -> None:
    profiles = json.loads((AWBP_DIR.parent / "Models" / "profiles.json").read_text(encoding="utf-8-sig"))
    ids = [row["id"] for row in profiles["profiles"]]
    for option, expected in (("--strategy", ranked(execution_strategy.STRATEGIES)),
                             ("--force-mode", ranked(adaptive_router.MODE_RANK)),
                             ("--risk", ranked(resolve_capability_profile.RISK)),
                             ("--executor", ids)):
        got = choices(option)
        check(f"item 7: task {option} choices are the source's, in order", got == expected, f"{got} vs {expected}")
    check("item 7: prepare_context.FORCEABLE_MODES is MODE_RANK in rank order",
          list(prepare_context.FORCEABLE_MODES) == ranked(adaptive_router.MODE_RANK), prepare_context.FORCEABLE_MODES)
    check("item 7: the printed strategy list comes from STRATEGIES too",
          cli.strategy_choices() == "<" + "|".join(ranked(execution_strategy.STRATEGIES)) + ">"
          if hasattr(cli, "strategy_choices") else False)


def test_derived_not_copied() -> None:
    saved = (dict(execution_strategy.STRATEGIES), dict(adaptive_router.MODE_RANK),
             dict(resolve_capability_profile.RISK))
    try:
        execution_strategy.STRATEGIES["o1-probe"] = {**execution_strategy.STRATEGIES["full"], "rank": 99}
        adaptive_router.MODE_RANK["o1-probe"] = 99
        resolve_capability_profile.RISK["o1-probe"] = 99
        for option in ("--strategy", "--force-mode", "--risk"):
            check(f"item 7: a value added to {option}'s source appears in the parser", "o1-probe" in choices(option))
    finally:
        execution_strategy.STRATEGIES.clear()
        execution_strategy.STRATEGIES.update(saved[0])
        adaptive_router.MODE_RANK.clear()
        adaptive_router.MODE_RANK.update(saved[1])
        resolve_capability_profile.RISK.clear()
        resolve_capability_profile.RISK.update(saved[2])
    parser = cli.build_parser()
    for argv in (["task", "x", "--executor", "deep-implementation"], ["task", "x", "--executor", "creative-design"]):
        try:
            parser.parse_args(argv)
            accepted = True
        except SystemExit:
            accepted = False
        check(f"item 7: --executor accepts {argv[-1]} (a Models/profiles.json profile the old copy rejected)", accepted)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    for test in (test_equal_to_the_sources, test_derived_not_copied):
        try:
            test()
        except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
            check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed ({time.time() - started:.0f} s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
