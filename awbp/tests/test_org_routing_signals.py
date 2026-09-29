#!/usr/bin/env python3
"""One file holds the task-risk vocabularies: awbp/risk-signals.json.

Before it, three routers carried their own phrase lists in code: tools/route.ps1,
awbp/adaptive_router.py (analyze) and awbp/execution_strategy.py (propose). The
security list was kept equal only by a regex scrape of two source files, and the
strategy lists by nothing. This suite checks that both Python routers READ the file
(a phrase added there changes their decision), fail loudly when it is missing or
malformed, keep no literal copy, and that the file's consumers map is truthful.
tools/route.ps1 is checked for parity: it either reads the file or its literal
lists equal the classic vocabularies.

    python -B awbp/tests/test_org_routing_signals.py
"""
from __future__ import annotations

import ast
import importlib
import json
import re
import sys
import tempfile
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))
sys.dont_write_bytecode = True

SIGNALS = AWBP / "risk-signals.json"
ROUTE_PS1 = ROOT / "tools" / "route.ps1"
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def with_signals(document: dict | None, fn):
    """Point eg_paths at a temporary risk-signals file (None = missing), reload the routers, run fn."""
    import eg_paths
    original = eg_paths.RISK_SIGNALS
    with tempfile.TemporaryDirectory(prefix="risk-signals-") as tmp:
        path = Path(tmp) / "risk-signals.json"
        if document is not None:
            path.write_text(json.dumps(document), encoding="utf-8")
        eg_paths.RISK_SIGNALS = path
        try:
            return fn()
        finally:
            eg_paths.RISK_SIGNALS = original
            for name in ("adaptive_router", "execution_strategy"):
                if name in sys.modules:
                    importlib.reload(sys.modules[name])


def reload_error(module: str) -> str | None:
    try:
        importlib.reload(sys.modules[module]) if module in sys.modules else importlib.import_module(module)
    except RuntimeError as error:
        return str(error)
    return None


def main() -> int:
    live = json.loads(SIGNALS.read_text(encoding="utf-8-sig"))
    vocab, consumers = live["vocabularies"], live["consumers"]
    try:
        import eg_paths
        eg_paths.risk_vocabularies(*vocab)
        check("awbp/risk-signals.json validates", True)
    except Exception as error:  # noqa: BLE001
        check("awbp/risk-signals.json validates", False, f"{type(error).__name__}: {error}")
        return report()
    import adaptive_router
    import execution_strategy

    # --- the routers read the file ------------------------------------------------
    marker = "zqxv"
    plain = adaptive_router.analyze(f"tidy the {marker} module", [])
    check("baseline: the marker word carries no adaptive risk", plain["risk"] == "low", plain["risk"])
    patched = json.loads(json.dumps(live))
    patched["vocabularies"]["security"].append(marker)
    patched["vocabularies"]["strategy.consequence"].append(marker)
    patched["vocabularies"]["strategy.mechanical"].remove("rename")

    def probe():
        import adaptive_router as ar
        import execution_strategy as es
        ar, es = importlib.reload(ar), importlib.reload(es)
        return (ar.analyze(f"tidy the {marker} module", []),
                es.propose(f"tidy the {marker} module", oracle_verdict="STRONG", available_sources=["repo-tests"]),
                es.propose("rename the helper", oracle_verdict="STRONG", available_sources=["repo-tests"]))
    risky, proposal, renamed = with_signals(patched, probe)
    check("adaptive_router reads 'security' from the file (a phrase added there raises risk to high)",
          risky["risk"] == "high" and marker in risky["matched_signals"].get("security", []), json.dumps(risky["matched_signals"]))
    check("execution_strategy reads 'strategy.consequence' from the file",
          proposal["floor"]["applies"] and marker in proposal["floor"]["because"], json.dumps(proposal["floor"]))
    check("execution_strategy reads 'strategy.mechanical' from the file (a phrase removed there stops matching)",
          not any("looks mechanical" in s for s in renamed["signals"]), json.dumps(renamed["signals"]))

    # --- fail loudly ----------------------------------------------------------------
    def broken(doc):
        return with_signals(doc, lambda: {m: reload_error(m) for m in ("adaptive_router", "execution_strategy")})
    cases = {
        "the file is missing": None,
        "schema_version is not 1": dict(live, schema_version=2),
        "a vocabulary each router needs is absent": dict(
            live, vocabularies={k: v for k, v in vocab.items() if k not in ("security", "strategy.consequence")},
            consumers={k: v for k, v in consumers.items() if k not in ("security", "strategy.consequence")}),
        "a phrase is upper-case": dict(live, vocabularies=dict(vocab, **{"strategy.mechanical": ["Rename"]})),
        "a vocabulary is empty": dict(live, vocabularies=dict(vocab, **{"adaptive.research": []})),
        "a vocabulary has no consumers entry": dict(live, consumers={k: v for k, v in consumers.items() if k != "strategy.consequence"}),
    }
    for label, doc in cases.items():
        errors = broken(doc)
        loud = all(e and "risk-signals.json" in e for e in errors.values())
        check(f"both routers refuse to import when {label}", loud, json.dumps(errors)[:300])

    # --- no literal copies left ---------------------------------------------------------
    tree = ast.parse((AWBP / "adaptive_router.py").read_text(encoding="utf-8"))
    analyze = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "analyze")
    literal_tables = [n for n in ast.walk(analyze) if isinstance(n, ast.Dict)
                      and any(isinstance(v, ast.List) and len(v.elts) > 2 for v in n.values)]
    check("adaptive_router.analyze() holds no literal phrase table", not literal_tables)
    tree = ast.parse((AWBP / "execution_strategy.py").read_text(encoding="utf-8"))
    literal = [t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
               if isinstance(t, ast.Name) and t.id in ("_CONSEQUENCE", "_MECHANICAL") and isinstance(n.value, (ast.Tuple, ast.List))]
    check("execution_strategy holds no literal _CONSEQUENCE/_MECHANICAL", not literal, str(literal))

    # --- the consumers map is truthful -------------------------------------------------
    read = {"awbp/adaptive_router.py": set(getattr(adaptive_router, "SIGNAL_VOCABULARIES", {}).values()),
            "awbp/execution_strategy.py": set(getattr(execution_strategy, "RISK_VOCABULARIES", ()))}
    for path, names in read.items():
        listed = {name for name, files in consumers.items() if path in files}
        check(f"consumers lists exactly the vocabularies {path} reads", listed == names,
              f"listed only: {sorted(listed - names)}; read only: {sorted(names - listed)}")
    check("'security' is one vocabulary shared by both routers",
          set(consumers.get("security", [])) >= {"tools/route.ps1", "awbp/adaptive_router.py"})
    check("every consumer file exists", all((ROOT / f).is_file() for files in consumers.values() for f in files),
          str(sorted({f for files in consumers.values() for f in files if not (ROOT / f).is_file()})))

    # --- tools/route.ps1: reads the file, or holds identical lists -------------------------
    classic = {name for name, files in consumers.items() if "tools/route.ps1" in files}
    ps = ROUTE_PS1.read_text(encoding="utf-8-sig")
    if "risk-signals.json" in ps:
        missing = sorted(name for name in classic if name not in ps)
        check("route.ps1 reads risk-signals.json and names every vocabulary listed for it", not missing, str(missing))
    else:
        found: dict[str, list[str]] = {}
        block = re.search(r"\$riskMap = \[ordered\]@\{(.*?)\n\}", ps, re.S)
        for key, inner in re.findall(r'^\s*"([^"]+)"\s*=\s*@\(([^)]*)\)', block.group(1) if block else "", re.M):
            found["security" if key == "security" else f"classic.{key}"] = re.findall(r'"([^"]+)"', inner)
        for inner, kind in re.findall(r'Test-Any \$text @\(([^)]*)\)\) \{ "([a-z-]+)" \}', ps):
            found[f"classic.task-type.{kind}"] = re.findall(r'"([^"]+)"', inner)
        mech = re.search(r'\$mechanicalLowRisk = .*?Test-Any \$text @\(([^)]*)\)', ps)
        if mech:
            found["classic.mechanical-low-risk"] = re.findall(r'"([^"]+)"', mech.group(1))
        differ = sorted(name for name in classic if found.get(name) != vocab.get(name))
        check("route.ps1's literal lists equal the classic vocabularies (until it reads the file)", not differ,
              f"differ: {differ}")
    return report()


def report() -> int:
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
