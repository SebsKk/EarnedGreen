#!/usr/bin/env python3
"""The strategy proposal's caveat and council note say what was measured; the enumerations are exported.

Found by the agent-access audit: under "The environment proposes solo" the caveat said
"the arm it proposed, `reviewed`, won nothing", and the council note said the support
stack "has never been run" while STRATEGIES['full']['measured'] records its benchmark
run. The maintainability audit: strategies, modes and risk levels were re-typed in 3 to
6 places, and adaptive_router still carried a dead LEGACY_MODE_RANK with a comment
claiming analyzers use it.

    python -B awbp/tests/test_org_routing_strategy.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))
sys.dont_write_bytecode = True

import adaptive_router  # noqa: E402
import execution_strategy as es  # noqa: E402
import resolve_capability_profile as rcp  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def main() -> int:
    # --- the caveat is a fact about the benchmark, true whatever is proposed ----------------
    solo = es.propose("rename the helper and fix the failing test", oracle_verdict="STRONG", risk="low",
                      available_sources=["repo-tests", "diff-derived"])
    check("control: this task proposes solo", solo["proposed"] == "solo", solo["proposed"])
    caveat = solo["caveat"]
    check("the caveat does not call `reviewed` the arm this proposal proposed",
          "arm it proposed" not in caveat and "it proposed" not in caveat, caveat)
    check("the caveat says the benchmark's proposal picked reviewed, which won nothing",
          "picked `reviewed`" in caveat and "won nothing" in caveat and "execution-strategy benchmark" in caveat, caveat)
    check("the caveat keeps 'heuristic' and 'unmeasured' (tests/test_owner_strategy_archive.py reads them)",
          "heuristic" in caveat and "unmeasured" in caveat, caveat)

    # --- the council note agrees with STRATEGIES['full']['measured'] ---------------------------
    note = solo["council_note"]
    full_ran = "trials" in es.STRATEGIES["full"]["measured"]
    check("control: STRATEGIES['full']['measured'] records a benchmark run", full_ran)
    check("the council note does not say the support stack never ran",
          "support stack has never been run" not in note and "never executed" not in note, note)
    check("the council note says council never ran and full ran once",
          "`council`" in note and "never been run" in note and "ran once" in note, note)
    check("the council note keeps the external evidence (17.2x)", "17.2x" in note, note)
    src = (AWBP / "execution_strategy.py").read_text(encoding="utf-8")
    check("no comment still says full was never run", "never yet run" not in src and "It has NEVER been run" not in src)

    # --- public enumerations ---------------------------------------------------------------
    ranked = tuple(sorted(es.STRATEGIES, key=lambda n: es.STRATEGIES[n]["rank"]))
    check("execution_strategy.STRATEGY_NAMES is the strategies in rank order",
          getattr(es, "STRATEGY_NAMES", None) == ranked, str(getattr(es, "STRATEGY_NAMES", None)))
    check("adaptive_router.MODES is the modes in rank order",
          getattr(adaptive_router, "MODES", None) == ("lite", "standard", "critical"), str(getattr(adaptive_router, "MODES", None)))
    check("resolve_capability_profile.RISK_LEVELS is the risk levels in rank order",
          getattr(rcp, "RISK_LEVELS", None) == ("low", "medium", "high", "critical"), str(getattr(rcp, "RISK_LEVELS", None)))
    record = es.undeclared(solo)
    check("undeclared() names the strategies from STRATEGY_NAMES",
          "<" + "|".join(ranked) + ">" in record["note"], record["note"])
    tree = ast.parse(src)
    literal_risk = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, (ast.List, ast.Tuple))
                    and [getattr(e, "value", None) for e in n.elts] == ["low", "medium", "high", "critical"]]
    check("execution_strategy re-types no risk list (its CLI uses RISK_LEVELS)", not literal_risk, str(literal_risk))

    # --- dead code and stale comments ---------------------------------------------------------
    router_src = (AWBP / "adaptive_router.py").read_text(encoding="utf-8")
    check("adaptive_router: LEGACY_MODE_RANK and its stale comment are gone",
          "LEGACY_MODE_RANK" not in router_src and "map them through this table" not in router_src)
    import fixture_admission
    check("fixture_admission: the old implementation/ fixture lookup (local_fixture_dir) is gone",
          not hasattr(fixture_admission, "local_fixture_dir") and not hasattr(fixture_admission, "CANDIDATE_FIXTURE_DIRS"))
    check("fixture_admission: admission_status is declared API (__all__), not an unexplained leftover",
          "admission_status" in getattr(fixture_admission, "__all__", ()))
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
