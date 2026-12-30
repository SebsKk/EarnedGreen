#!/usr/bin/env python3
"""One checkout lookup (eg_paths.find_root) and no file under awbp/ silently overriding a promoted one.

Before: adaptive_router, resolve_capability_profile, claims_ledger, vault_hygiene and
fixture_admission each carried a copy of repo_root() raising "AgenticWorkBestPractices
root not found"; and adaptive_router, vault_hygiene and claims_ledger read
awbp/<name> INSTEAD of the promoted Runtime/, Router/ or Research/ file whenever such
a file existed (modes.json, router-catalog.json, findings-index.json,
claims-rules-map.json), a leftover of the old candidate-package layout.

This suite builds a throwaway checkout, plants unreadable decoys under awbp/ and
checks every module still reads the promoted files; then runs each module outside
any checkout and checks the error names what is missing.

    python -B awbp/tests/test_org_routing_roots.py
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))
sys.dont_write_bytecode = True

MODULES = ("adaptive_router", "resolve_capability_profile", "claims_ledger", "vault_hygiene", "fixture_admission")
PROMOTED = ("Runtime/stable/manifest.json", "Runtime/adaptive-modes.json", "Router/catalog/adaptive-modules.json",
            "Router/catalog/modules.json", "Research/knowledge-base/findings-index.json",
            "Research/claims/claims-rules-map.json", "Models/profiles.json", "Models/providers.json")
DECOYS = ("modes.json", "router-catalog.json", "findings-index.json", "claims-rules-map.json")
NEW_ERROR = "Earned Green checkout (Runtime/stable/manifest.json) not found above"
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def copy_awbp(target: Path) -> None:
    target.mkdir(parents=True)
    for path in AWBP.iterdir():
        if path.is_file() and path.suffix in (".py", ".json"):
            shutil.copy2(path, target / path.name)


def py(cwd: Path, code: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-B", "-c", code], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=300)


def main() -> int:
    # --- one lookup, in source ---------------------------------------------------------------
    for name in MODULES:
        src = (AWBP / f"{name}.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        walks = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                 and any(isinstance(x, ast.For) and "parents" in ast.unparse(x.iter) for x in ast.walk(n))
                 and "manifest.json" in ast.unparse(n)]
        imports = any(isinstance(n, ast.ImportFrom) and n.module == "eg_paths" for n in ast.walk(tree))
        check(f"{name}: no copied checkout walk, imports eg_paths", not walks and imports, f"walks={walks} imports={imports}")
        check(f"{name}: the old project name is gone", "AgenticWorkBestPractices" not in src)

    # --- consumers of the old names keep working ------------------------------------------------
    import eg_paths
    import claims_ledger
    import resolve_capability_profile as rcp
    check("claims_ledger.repo_root() (read by mcp_capabilities) is the checkout", claims_ledger.repo_root() == eg_paths.find_root())
    check("resolve_capability_profile.REPO (read by prepare_context and tests) is the checkout", rcp.REPO == eg_paths.find_root())

    with tempfile.TemporaryDirectory(prefix="eg-roots-") as tmp:
        # --- decoys under awbp/ never override the promoted files ------------------------------
        checkout = Path(tmp) / "checkout"
        for rel in PROMOTED:
            (checkout / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, checkout / rel)
        copy_awbp(checkout / "awbp")
        for name in DECOYS:
            (checkout / "awbp" / name).write_text("{ decoy: not json", encoding="utf-8")
        done = py(checkout / "awbp", (
            "import json, adaptive_router as r\n"
            "d = r.route('Design the benchmark ablation for the mode ladder architecture', [])\n"
            "print(json.dumps({'mode': d['mode'], 'index': d['relevant_findings'].get('index'),\n"
            "                  'findings': len(d['relevant_findings'].get('findings', []))}))\n"))
        out = json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else {}
        check("adaptive_router reads Runtime/ and Router/ files, not awbp/modes.json or awbp/router-catalog.json",
              done.returncode == 0 and out.get("mode") in ("lite", "standard", "critical"), done.stderr[-300:])
        check("adaptive_router reads Research/knowledge-base/findings-index.json, not awbp/findings-index.json",
              out.get("findings", 0) > 0, str(out))
        done = py(checkout / "awbp", "import claims_ledger, sys; sys.argv=['claims_ledger.py']; claims_ledger.main()")
        report = json.loads(done.stdout) if done.stdout.strip().startswith("{") else {}
        check("claims_ledger defaults to Research/claims/claims-rules-map.json, not awbp/claims-rules-map.json",
              Path(report.get("map", "")).as_posix().endswith("Research/claims/claims-rules-map.json")
              and not any("unreadable" in e for e in report.get("errors", [])), (done.stdout + done.stderr)[-300:])
        done = py(checkout / "awbp", ("import claims_ledger, eg_paths\n"
                                      "m = eg_paths.find_root() / 'Research/claims/claims-rules-map.json'\n"
                                      "print(claims_ledger.validate(m)['verdict'])\n"))
        check("claims_ledger reads the promoted findings index, not awbp/findings-index.json",
              done.returncode == 0 and done.stdout.strip() in ("PASS", "FAIL", "WARN"), done.stderr[-300:])
        # A map that pins no candidate ledger no longer reads an implicit <checkout>/claims.json.
        (checkout / "claims.json").write_text("{ decoy: not json", encoding="utf-8")
        bare_map = Path(tmp) / "bare-map.json"
        data = json.loads((ROOT / "Research/claims/claims-rules-map.json").read_text(encoding="utf-8-sig"))
        data.pop("candidate_claims_ledger", None)
        bare_map.write_text(json.dumps(data), encoding="utf-8")
        done = py(checkout / "awbp", ("import json, pathlib, claims_ledger\n"
                                      f"r = claims_ledger.validate(pathlib.Path(r'{bare_map}'))\n"
                                      "print(json.dumps(r['warnings']))\n"))
        warned = json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else []
        check("claims_ledger: a map with no candidate_claims_ledger skips the cross-check, reads no sibling claims.json",
              any("declares no candidate_claims_ledger" in w for w in warned), (done.stdout + done.stderr)[-300:])

        done = py(checkout / "awbp", ("import json, eg_paths, vault_hygiene as v\n"
                                      "print(json.dumps(v.check_orphans(eg_paths.find_root())['orphan_count']))\n"))
        check("vault_hygiene reads the promoted catalog, index and map, not the awbp/ decoys",
              done.returncode == 0 and done.stdout.strip().isdigit(), done.stderr[-300:])

        # --- run as scripts without -B, importing eg_paths writes no __pycache__ ------------------
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPATH")}
        for name in (*MODULES, "execution_strategy"):
            subprocess.run([sys.executable, str(checkout / "awbp" / f"{name}.py"), "--help"], cwd=checkout,
                           capture_output=True, text=True, env=env, timeout=120)
            left = sorted(p.name for p in (checkout / "awbp").rglob("*.pyc"))
            check(f"{name}.py --help without -B writes no bytecode into awbp/", not left, str(left[:3]))
            for cache in (checkout / "awbp").rglob("__pycache__"):
                shutil.rmtree(cache, ignore_errors=True)

        # --- outside any checkout: one error that names what is missing -------------------------
        lone = Path(tmp) / "no-checkout" / "awbp"
        copy_awbp(lone)
        calls = {
            "adaptive_router": "import adaptive_router",
            "resolve_capability_profile": "import resolve_capability_profile",
            "claims_ledger": "import claims_ledger, pathlib; claims_ledger.validate(pathlib.Path('m.json'))",
            "vault_hygiene": "import vault_hygiene, datetime; vault_hygiene.run_scan(datetime.date.today(), 7)",
            "fixture_admission": "import fixture_admission, pathlib; fixture_admission.Gate(pathlib.Path('.'))",
        }
        for name, code in calls.items():
            done = py(lone, code)
            check(f"{name} outside a checkout: '{NEW_ERROR} ...'",
                  done.returncode != 0 and NEW_ERROR in done.stderr and "AgenticWorkBestPractices" not in done.stderr,
                  done.stderr.strip().splitlines()[-1][:200] if done.stderr.strip() else f"exit={done.returncode}")
    return report_results()


def report_results() -> int:
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
