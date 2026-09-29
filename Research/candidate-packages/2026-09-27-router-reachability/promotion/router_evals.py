"""Reproduce the unreachable-module defect on the LIVE catalogs and evaluate the PAYLOAD catalogs.

Nothing under Router/, Core/, Runtime/ or Models/ is written. The classic router is run through the real
tools/route.ps1 (-NoWrite, and -CatalogPath for the payload). tools/route.ps1 -Adaptive has no catalog
switch, so the payload adaptive catalog is evaluated by importing awbp/adaptive_router.py in-process and
pointing its catalog lookup at the payload file; the same in-process path is first checked against
route.ps1 -Adaptive -NoWrite on the live catalog so the substitution is shown to be faithful.

Owner decision 2026-09-28 (reserved security slot): security-boundaries must be selected whenever the task
carries a security signal, in every adaptive mode and in the classic router. The pre-change router code is
kept in evidence/pre-slot-reference/ so the loss can be reproduced and every other routing decision can be
diffed against it:
    python -B .../promotion/router_evals.py reproduce-security-slot   (run on the pre-change code)

Usage (from the repo root):
    python -B Research/candidate-packages/2026-09-27-router-reachability/promotion/router_evals.py reproduce
    python -B Research/candidate-packages/2026-09-27-router-reachability/promotion/router_evals.py evaluate
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # never leave __pycache__ in the candidate package or awbp/

HERE = Path(__file__).resolve().parent
C = HERE.parent
ROOT = C.parents[2]
PAYLOAD = HERE / "payload"
LIVE_CLASSIC = ROOT / "Router/catalog/modules.json"
LIVE_ADAPTIVE = ROOT / "Router/catalog/adaptive-modules.json"
PAY_CLASSIC = PAYLOAD / "Router/catalog/modules.json"
PAY_ADAPTIVE = PAYLOAD / "Router/catalog/adaptive-modules.json"
ROUTE = ROOT / "tools/route.ps1"
ADAPTIVE_CODE = ROOT / "awbp/adaptive_router.py"
PRE_SLOT = C / "evidence/pre-slot-reference"
PRE_SLOT_ROUTE = PRE_SLOT / "tools/route.ps1"
PRE_SLOT_ADAPTIVE = PRE_SLOT / "awbp/adaptive_router.py"
SEC = "security-boundaries"

sys.path.insert(0, str(ROOT / "awbp"))
import adaptive_router  # noqa: E402


def _load_pre_slot_router():
    spec = importlib.util.spec_from_file_location("adaptive_router_pre_slot", PRE_SLOT_ADAPTIVE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

# Which router could not reach which module (issue-modules-unreachable-by-router).
TARGETS = {
    "objective-integrity": "classic",
    "reliability-contract": "classic",
    "verification-loop": "classic",
    "risk-discovery": "classic",
    "workstream-logging": "adaptive",
    "frontend-runtime": "adaptive",
}

POSITIVE = {
    "objective-integrity": [
        "Implement a feature with twelve acceptance requirements, track every requirement ID and refuse completion if any lack evidence.",
        "Implement the CSV export against its acceptance criteria and keep a requirement ledger so the task is not marked done while any requirement lacks evidence.",
        "The spec lists fourteen acceptance requirements across three documents; map every requirement to its evidence before declaring the work complete.",
        "Before closing the ticket confirm all requirements from the PRD are covered, and record a reason for any requirement marked not applicable.",
    ],
    "reliability-contract": [
        "Add a retry policy with exponential backoff to the shipment-status poller so temporary failures are retried and unexpected errors propagate.",
        "Fix the product cache so stale data is never served after the TTL expires and cached entries stay isolated per tenant.",
        "Make the nightly import idempotent so an interrupted run can resume after failure without duplicating rows.",
        "Stop the scraper from reporting success when the upstream API times out; timeouts must fail the run instead of producing a misleading green.",
    ],
    "verification-loop": [
        "Run the verification loop against .agentic/check-suite.json and fix each failure listed in loop-feedback.json until every independent check passes.",
        "The differential check shows an unexpected output diff after my refactor; iterate to green without widening the declared expected changes.",
        "Resolve the open verifier finding by naming a proving command in finding-resolutions.json, and finish the symbol sweep for consumers I did not change.",
    ],
    "risk-discovery": [
        "Build a new ingestion pipeline for the state filings feed; fill the surface inventory and risk register before writing code, including how each fetch can fail silently.",
        "Before implementing the new adapter, list the failure modes that really happened on similar builds and derive the risks from the real surfaces of this codebase.",
        "Run a pre-mortem for the new document parser: measure the input format distribution first and validate the validator with known-answer tests.",
    ],
    "workstream-logging": [
        "Develop the invoice export feature across the API and portal repositories and keep its workstream log current as each step lands.",
        "Record what is done, in progress and left for the pricing engine in its workstream, with the decisions made and the files touched per repo.",
        "Start a workstream for the new onboarding process so another agent can pick it up: log decisions, open questions and artifacts as they happen.",
        "Keep a progress log for the billing feature across repositories: what shipped, what is in progress, decisions and open questions.",
    ],
    "frontend-runtime": [
        "Build a responsive React component connected to the real API and verify loading, empty, error, keyboard and production-build behavior.",
        "Fix the settings page layout that breaks on mobile widths and check it in the browser at 375px.",
        "Add dark mode to the dashboard CSS and confirm contrast and keyboard focus with screenshots.",
        "Improve accessibility of the signup form: labels, focus order and screen reader announcements.",
    ],
}

# Controls: unrelated tasks, several chosen to share surface words with the new triggers
# (requirements.txt, a for loop over a ledger, react to events, log each one, failure of a build).
CONTROLS = [
    "Fix a typo in the README installation section.",
    "Rename a private local variable in the date helper for clarity.",
    "Add an index on orders.customer_id with a database migration and a rollback script.",
    "Explain what the compute_invoice_total function returns; do not change any code.",
    "Upgrade the requests dependency to the latest patch release and run the unit tests.",
    "Implement a backend endpoint that returns the list of active users as JSON.",
    "Summarize the product roadmap document for the leadership meeting.",
    "Update requirements.txt to pin numpy to the current minor version.",
    "Write a for loop that sums the check amounts in the ledger module.",
    "The billing service must react to refund events and log each one.",
    "Document the failure of the build server last night in the team notes.",
]

# Security must keep its slot when a task also mentions a newly routed topic (the adaptive
# standard mode has one free slot after its three always-on modules).
SECURITY_KEEP = [
    "Add authentication to the React component that shows account settings.",
    "Fix prompt injection handling in the workstream importer.",
    "Rotate credentials, isolate secrets and prevent leaked tokens.",
    "Add a retry policy to the credential handling client without logging secrets.",
    "Fix the CSS on the login form so authorization errors are visible on mobile.",
    "Record in the workstream how the authentication flow was changed across repositories.",
]

# Owner decision 2026-09-28, reserved security slot. Frontend-heavy tasks with ONE security phrase that
# both routers' own vocabularies recognise (authentication, authorization, prompt injection, credential
# handling, secret handling). Before the slot, adaptive standard mode gave its single topical slot to
# frontend-runtime on every one of them (the first is the residual the candidate recorded on 2026-09-27).
SECURITY_MIXED = [
    "Fix the responsive CSS of the login form so authorization errors show correctly in the browser.",
    "Make the settings page responsive, fix the CSS for dark mode, check it in the browser with screenshots, and keep the authentication banner visible.",
    "Improve accessibility of the React component: keyboard focus, screen reader labels and a responsive layout, and keep the prompt injection warning text intact.",
    "Rebuild the frontend dashboard with responsive CSS, dark mode and visual regression screenshots, including the panel that shows credential handling status.",
    "Polish the user interface of the admin page: responsive CSS grid, browser checks, screenshots and accessibility labels next to the secret handling toggle.",
    "Fix the front-end modal: CSS overflow on mobile, keyboard focus trap, screen reader announcement and the authentication error message.",
    "Add dark mode to the React app, make the sidebar responsive, check it in the browser and attach a screenshot of the authorization settings page.",
    "Fix the CSS of the account page in the browser: responsive breakpoints, accessibility contrast and keyboard focus for the authentication dialog.",
]
# Budget pressure: five other topics outscore security on the classic router (security scores 13 there:
# one keyword plus the risk-factor recall), so its six slots fill before security. The payload's new classic
# entries add competitors (reliability-contract here); forced critical adaptive mode loses security too.
SECURITY_BUDGET_PRESSURE = [
    "Refactor the React component layout and CSS for the responsive UI, rename the schema contract for every downstream consumer, add retry with backoff, timeout and idempotent resume after an interrupted run, parse and extract each entity with a regex pattern mapping, log the feature and product process in the workstream journal, and check the authorization header.",
    "Rework the responsive CSS layout of the React component UI, refactor the serialization contract and schema for each downstream consumer, add retry with backoff, a timeout and a circuit breaker for the idempotent sync, parse and classify each entity with a regex mapping, keep a journal log of the feature and product process in the workstream, and review the authentication flow.",
]
# Frontend tasks with no security signal; security must not load. Includes near-miss words: author
# (contains auth) and design token (token is a security anchor, one anchor alone is not relevance).
FRONTEND_NO_SECURITY = [
    "Build a responsive React component connected to the real API and verify loading, empty, error, keyboard and production-build behavior.",
    "Fix the settings page layout that breaks on mobile widths and check it in the browser at 375px.",
    "Add dark mode to the dashboard CSS and confirm contrast and keyboard focus with screenshots.",
    "Improve accessibility of the signup form: labels, focus order and screen reader announcements.",
    "Make the pricing page responsive, fix the CSS grid in the browser and attach screenshots of each breakpoint.",
    "Style the author avatar component with responsive CSS and check the layout in the browser.",
    "Update the CSS design token for spacing in the responsive layout and verify it in the browser.",
]
# None = the mode the adaptive policy selects; the others are forced, so "every mode" is measured.
ADAPTIVE_MODES = [None, "lite", "standard", "critical"]


def ids(rows):
    if isinstance(rows, dict):
        rows = [rows]
    return [r["id"] for r in rows or []]


def classic_rows(task: str, catalog: Path | None = None, route_ps: Path = ROUTE) -> list[dict]:
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(route_ps),
           "-Task", task, "-Repo", str(ROOT), "-NoWrite"]
    if catalog:
        cmd += ["-CatalogPath", str(catalog)]
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, encoding="utf-8")
    if out.returncode:
        raise RuntimeError(out.stderr)
    rows = json.loads(out.stdout)["selected_modules"]
    return [rows] if isinstance(rows, dict) else list(rows or [])


def classic(task: str, catalog: Path | None = None, route_ps: Path = ROUTE) -> list[str]:
    return ids(classic_rows(task, catalog, route_ps))


def adaptive_ps(task: str) -> dict:
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROUTE),
           "-Adaptive", "-Task", task, "-Repo", str(ROOT), "-NoWrite"]
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, encoding="utf-8")
    if out.returncode:
        raise RuntimeError(out.stderr)
    data = json.loads(out.stdout)
    return {"mode": data["mode"], "selected": ids(data["selected_modules"])}


def adaptive_inproc(task: str, catalog: Path, changed=None, force=None, router=None) -> dict:
    router = router or adaptive_router
    original = router.policy_path

    def patched(local_name, stable_name):
        if local_name == "router-catalog.json":
            return catalog
        return original(local_name, stable_name)

    router.policy_path = patched
    try:
        data = router.route(task, changed or [], force)
    finally:
        router.policy_path = original
    sec = next((m for m in data["selected_modules"] if m["id"] == SEC), None)
    return {"mode": data["mode"], "selected": ids(data["selected_modules"]),
            "security_reasons": sec["reasons"] if sec else []}


def security_matrix(tasks: list[str], catalog_a: Path, catalog_c: Path, router=None, route_ps: Path = ROUTE) -> list[dict]:
    """Per task: classic selection, and adaptive selection in the policy mode and each forced mode."""
    classic_sel = pmap(lambda t: classic(t, catalog_c, route_ps), tasks)
    rows = []
    for t, c in zip(tasks, classic_sel):
        row = {"task": t, "classic": c, "classic_security": SEC in c, "adaptive": {}}
        for force in ADAPTIVE_MODES:
            a = adaptive_inproc(t, catalog_a, force=force, router=router)
            row["adaptive"][force or "policy"] = {"mode": a["mode"], "selected": a["selected"], "security": SEC in a["selected"]}
        rows.append(row)
    return rows


def security_counts(rows: list[dict]) -> dict:
    out = {"classic": f"{sum(r['classic_security'] for r in rows)}/{len(rows)}"}
    for force in ADAPTIVE_MODES:
        key = force or "policy"
        out[f"adaptive_{key}"] = f"{sum(r['adaptive'][key]['security'] for r in rows)}/{len(rows)}"
    return out


def pmap(fn, items):
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(fn, items))


def now():
    return datetime.now(timezone(timedelta(hours=2))).replace(microsecond=0).isoformat()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def reproduce() -> dict:
    rows = []
    for module, router in TARGETS.items():
        tasks = POSITIVE[module]
        cls = pmap(classic, tasks)
        ada = pmap(adaptive_ps, tasks)
        for t, c, a in zip(tasks, cls, ada):
            rows.append({"module": module, "defective_router": router, "task": t,
                         "classic_selected": c, "adaptive_mode": a["mode"], "adaptive_selected": a["selected"],
                         "loaded_by_defective_router": module in (c if router == "classic" else a["selected"])})
    in_catalog = {
        "classic": sorted(m["id"] for m in load(LIVE_CLASSIC)["modules"]),
        "adaptive": sorted(m["id"] for m in load(LIVE_ADAPTIVE)["modules"]),
    }
    reproduced = all(not r["loaded_by_defective_router"] for r in rows)
    return {"schema_version": 1, "run_at": now(), "catalogs": "live",
            "commands": ["tools/route.ps1 -Task <t> -Repo <root> -NoWrite",
                         "tools/route.ps1 -Adaptive -Task <t> -Repo <root> -NoWrite"],
            "defect_reproduced": reproduced,
            "summary": {m: f"{sum(1 for r in rows if r['module'] == m and r['loaded_by_defective_router'])}/"
                           f"{len(POSITIVE[m])} loaded by the {TARGETS[m]} router" for m in TARGETS},
            "risk_discovery_in_any_catalog": "risk-discovery" in in_catalog["classic"] + in_catalog["adaptive"],
            "catalog_ids": in_catalog, "probes": rows}


def reproduce_security_slot() -> dict:
    """Measure the security-slot loss with the router code as it is NOW (run before the fix).

    Records the hashes of the router code it ran, so the evidence shows which code lost the slot.
    """
    code = {"awbp/adaptive_router.py": sha(ADAPTIVE_CODE), "tools/route.ps1": sha(ROUTE)}
    reference = {"awbp/adaptive_router.py": sha(PRE_SLOT_ADAPTIVE), "tools/route.ps1": sha(PRE_SLOT_ROUTE)}
    mixed_pay = security_matrix(SECURITY_MIXED, PAY_ADAPTIVE, PAY_CLASSIC)
    mixed_live = security_matrix(SECURITY_MIXED, LIVE_ADAPTIVE, LIVE_CLASSIC)
    bp_pay = security_matrix(SECURITY_BUDGET_PRESSURE, PAY_ADAPTIVE, PAY_CLASSIC)
    bp_live = security_matrix(SECURITY_BUDGET_PRESSURE, LIVE_ADAPTIVE, LIVE_CLASSIC)
    fe_pay = security_matrix(FRONTEND_NO_SECURITY, PAY_ADAPTIVE, PAY_CLASSIC)
    policy_lost = sum(not r["adaptive"]["policy"]["security"] for r in mixed_pay)
    classic_bp_lost = sum(not r["classic_security"] for r in bp_pay)
    return {"schema_version": 1, "run_at": now(), "catalogs": "payload (and live for comparison)",
            "router_code_sha256": code, "pre_slot_reference_sha256": reference,
            "ran_pre_slot_code": code == reference,
            "commands": ["tools/route.ps1 -Task <t> -Repo <root> -NoWrite -CatalogPath promotion/payload/Router/catalog/modules.json",
                         "adaptive_router.route(<t>, [], <force>) in process with its catalog lookup pointed at promotion/payload/Router/catalog/adaptive-modules.json"],
            "loss_reproduced": code == reference and policy_lost == len(SECURITY_MIXED) and classic_bp_lost >= 1,
            "summary": {
                "mixed_frontend_one_security_phrase": {"tasks": len(SECURITY_MIXED),
                                                        "security_loaded_payload": security_counts(mixed_pay),
                                                        "security_loaded_live": security_counts(mixed_live)},
                "budget_pressure": {"tasks": len(SECURITY_BUDGET_PRESSURE),
                                    "security_loaded_payload": security_counts(bp_pay),
                                    "security_loaded_live": security_counts(bp_live)},
                "frontend_no_security_signal": {"tasks": len(FRONTEND_NO_SECURITY),
                                                "security_loaded_payload": security_counts(fe_pay)},
            },
            "rows": {"mixed_payload": mixed_pay, "mixed_live": mixed_live, "budget_pressure_payload": bp_pay,
                     "budget_pressure_live": bp_live, "frontend_no_security_payload": fe_pay}}


def catalog_delta(live: Path, payload: Path, added: list[str]) -> dict:
    a, b = load(live), load(payload)
    kept = [m for m in b["modules"] if m["id"] not in added]
    same = kept == a["modules"] and {k: v for k, v in a.items() if k != "modules"} == {k: v for k, v in b.items() if k != "modules"}
    return {"only_additions": same, "added": [m["id"] for m in b["modules"] if m["id"] in added],
            "added_paths_exist": all((ROOT / m["path"]).exists() for m in b["modules"] if m["id"] in added)}


def evaluate() -> dict:
    cases = []

    def add(cid, ok, evidence, detail=None):
        cases.append({"id": cid, "verdict": "PASS" if ok else "FAIL", "evidence": evidence, **({"detail": detail} if detail else {})})

    # 0. Faithfulness of the in-process adaptive path (live catalog) against route.ps1 -Adaptive.
    adaptive_tasks = ([t for m, r in TARGETS.items() if r == "adaptive" for t in POSITIVE[m]] + CONTROLS + SECURITY_KEEP
                      + SECURITY_MIXED + SECURITY_BUDGET_PRESSURE + FRONTEND_NO_SECURITY)
    via_ps = pmap(adaptive_ps, adaptive_tasks)
    via_py = [adaptive_inproc(t, LIVE_ADAPTIVE) for t in adaptive_tasks]
    mism = [t for t, a, b in zip(adaptive_tasks, via_ps, via_py) if (a["mode"], a["selected"]) != (b["mode"], b["selected"])]
    add("EV-ADAPTIVE-HARNESS", not mism,
        f"In-process adaptive_router.route with the live catalog equals route.ps1 -Adaptive -NoWrite on {len(adaptive_tasks) - len(mism)}/{len(adaptive_tasks)} tasks (mode and selected modules); mismatches: {mism or 'none'}.")

    # 1. Structural: payload = live + the new entries, nothing else.
    d1 = catalog_delta(LIVE_CLASSIC, PAY_CLASSIC, ["objective-integrity", "reliability-contract", "verification-loop", "risk-discovery"])
    d2 = catalog_delta(LIVE_ADAPTIVE, PAY_ADAPTIVE, ["workstream-logging", "frontend-runtime"])
    add("EV-CATALOG-DELTA", d1["only_additions"] and d2["only_additions"] and d1["added_paths_exist"] and d2["added_paths_exist"]
        and len(d1["added"]) == 4 and len(d2["added"]) == 2,
        f"Payload modules.json = live + {d1['added']}; payload adaptive-modules.json = live + {d2['added']}; every existing entry, budget and field is byte-for-byte equal after parsing; added module paths exist.")
    core_files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "Core").rglob("*.md") if p.name != "runtime.md")
    cataloged = {m["path"] for m in load(PAY_CLASSIC)["modules"]} | {m["path"] for m in load(PAY_ADAPTIVE)["modules"]}
    uncataloged = [p for p in core_files if p not in cataloged]
    add("EV-NO-ORPHAN-MODULE", uncataloged == ["Core/policies/instruction-precedence.md"],
        f"Core modules in no payload catalog: {uncataloged} (instruction-precedence is loaded by explicit reference from AGENTS.md and Core/runtime.md, as the issue records; risk-discovery is now cataloged).")

    # 2. Positive probes on the payload, per router the module was unreachable from.
    probe_rows = []
    for module, router in TARGETS.items():
        tasks = POSITIVE[module]
        if router == "classic":
            live_sel = pmap(classic, tasks)
            pay_sel = pmap(lambda t: classic(t, PAY_CLASSIC), tasks)
        else:
            live_sel = [adaptive_inproc(t, LIVE_ADAPTIVE)["selected"] for t in tasks]
            pay_sel = [adaptive_inproc(t, PAY_ADAPTIVE)["selected"] for t in tasks]
        rows = [{"task": t, "live_selected": l, "payload_selected": p, "loaded": module in p} for t, l, p in zip(tasks, live_sel, pay_sel)]
        probe_rows.append({"module": module, "router": router, "rows": rows})
        n = sum(r["loaded"] for r in rows)
        live_n = sum(module in r["live_selected"] for r in rows)
        add(f"EV-REACH-{module}", n == len(rows) and len(rows) >= 3,
            f"{router} router loads {module} on {n}/{len(rows)} positive probes with the payload catalog vs {live_n}/{len(rows)} with the live one.",
            rows)

    # 3. Controls on both routers against the payload: none of the six may load where newly routed.
    classic_new = [m for m, r in TARGETS.items() if r == "classic"]
    adaptive_new = [m for m, r in TARGETS.items() if r == "adaptive"]
    c_sel = pmap(lambda t: classic(t, PAY_CLASSIC), CONTROLS)
    a_sel = [adaptive_inproc(t, PAY_ADAPTIVE)["selected"] for t in CONTROLS]
    leaks = []
    control_rows = []
    for t, c, a in zip(CONTROLS, c_sel, a_sel):
        leak = [m for m in classic_new if m in c] + [m for m in adaptive_new if m in a]
        control_rows.append({"task": t, "classic_selected": c, "adaptive_selected": a, "leaked": leak})
        if leak:
            leaks.append({"task": t, "leaked": leak})
    add("EV-CONTROLS", not leaks and len(CONTROLS) >= 4,
        f"Controls that must not load a newly routed module: {len(CONTROLS) - len(leaks)}/{len(CONTROLS)} clean on both payload catalogs (classic checked for {classic_new}, adaptive for {adaptive_new}); leaked: {leaks or 'none'}.",
        control_rows)

    # 4. Existing suite, run-evals.ps1 criteria, on the live and payload classic catalogs.
    suite = load(ROOT / "Evals/cases.json")["cases"]

    def grade(catalog):
        sel = pmap(lambda c: classic(c["task"], catalog), suite)
        fails, rows = [], []
        for case, s in zip(suite, sel):
            missing = [m for m in case["required_modules"] if m not in s]
            forbidden = [m for m in case.get("forbidden_modules", []) if m in s]
            rows.append({"id": case["id"], "selected": s, "missing": missing, "forbidden_selected": forbidden})
            if missing or forbidden:
                fails.append(case["id"])
        return fails, rows

    base_fail, base_rows = grade(None)
    pay_fail, pay_rows = grade(PAY_CLASSIC)
    dropped = [{"id": b["id"], "dropped": [m for m in b["selected"] if m not in p["selected"]]}
               for b, p in zip(base_rows, pay_rows) if [m for m in b["selected"] if m not in p["selected"]]]
    add("EV-SUITE", not pay_fail and not base_fail,
        f"Evals/cases.json with run-evals.ps1 criteria: baseline (live catalog) {len(suite) - len(base_fail)}/{len(suite)}, payload catalog {len(suite) - len(pay_fail)}/{len(suite)}; failures: {pay_fail or 'none'}.",
        pay_rows)
    add("EV-SUITE-NO-DISPLACEMENT", not dropped,
        f"No module selected on the live catalog is dropped on the payload catalog in any suite case (additions only); dropped: {dropped or 'none'}.",
        [{"id": b["id"], "live": b["selected"], "payload": p["selected"]} for b, p in zip(base_rows, pay_rows)])

    # 5. Adaptive regression: the 18 mode cases (2026-07-14 candidate), live vs payload.
    mode_cases = load(ROOT / "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/implementation/tests/mode-cases.json")["cases"]
    mrows, mdrop, mbreak = [], [], []
    for case in mode_cases:
        lv = adaptive_inproc(case["task"], LIVE_ADAPTIVE, case.get("changed_paths"))
        pv = adaptive_inproc(case["task"], PAY_ADAPTIVE, case.get("changed_paths"))
        drop = [m for m in lv["selected"] if m not in pv["selected"]]
        req_live_ok = not [m for m in case.get("required", []) if m not in lv["selected"]] and not [m for m in case.get("forbidden", []) if m in lv["selected"]]
        req_pay_ok = not [m for m in case.get("required", []) if m not in pv["selected"]] and not [m for m in case.get("forbidden", []) if m in pv["selected"]]
        mrows.append({"id": case["id"], "mode": pv["mode"], "live": lv["selected"], "payload": pv["selected"], "dropped": drop,
                      "module_expectations_live": req_live_ok, "module_expectations_payload": req_pay_ok})
        if drop:
            mdrop.append({"id": case["id"], "dropped": drop})
        if req_live_ok and not req_pay_ok:
            mbreak.append(case["id"])
    add("EV-ADAPTIVE-NO-REGRESSION", not mdrop and not mbreak,
        f"18 adaptive mode cases (2026-07-14 candidate tests/mode-cases.json): no module selected on the live adaptive catalog is dropped on the payload ({mdrop or 'none'}); required/forbidden module expectations that held on live still hold ({len(mode_cases) - len(mbreak)}/{len(mode_cases)}; newly broken: {mbreak or 'none'}).",
        mrows)

    # 6. Security keeps its slot beside newly routed topics, on both payload routers.
    srows, smiss = [], []
    for t in SECURITY_KEEP:
        c = classic(t, PAY_CLASSIC)
        a = adaptive_inproc(t, PAY_ADAPTIVE)
        srows.append({"task": t, "classic": c, "adaptive_mode": a["mode"], "adaptive": a["selected"]})
        if "security-boundaries" not in c or "security-boundaries" not in a["selected"]:
            smiss.append(t)
    add("EV-SECURITY-KEEPS-SLOT", not smiss,
        f"Security tasks that also mention a newly routed topic still load security-boundaries on both payload routers: {len(SECURITY_KEEP) - len(smiss)}/{len(SECURITY_KEEP)} (includes Evals/test-runtime-controls.ps1 router-plural-security-terms task); missing: {smiss or 'none'}.",
        srows)

    # 7. Owner decision 2026-09-28, reserved security slot.
    # 7a. The loss, measured on the pre-change router code before the fix (evidence/security-slot-reproduction.json).
    repro_path = C / "evidence/security-slot-reproduction.json"
    repro = load(repro_path) if repro_path.exists() else {}
    rs = repro.get("summary", {})
    add("EV-SECURITY-SLOT-REPRO", bool(repro.get("loss_reproduced")) and bool(repro.get("ran_pre_slot_code")),
        f"Loss reproduced on the pre-change router code (hashes equal evidence/pre-slot-reference: {repro.get('ran_pre_slot_code')}; "
        f"{repro.get('run_at')}) with the payload catalogs: security-boundaries loaded on frontend-heavy one-security-phrase tasks "
        f"{rs.get('mixed_frontend_one_security_phrase', {}).get('security_loaded_payload')} (live catalogs "
        f"{rs.get('mixed_frontend_one_security_phrase', {}).get('security_loaded_live')}); budget-pressure tasks "
        f"{rs.get('budget_pressure', {}).get('security_loaded_payload')} (live {rs.get('budget_pressure', {}).get('security_loaded_live')}).")

    # 7b. With the slot: every mixed and budget-pressure task loads security on both payload routers, in every mode.
    slot_rows = security_matrix(SECURITY_MIXED + SECURITY_BUDGET_PRESSURE, PAY_ADAPTIVE, PAY_CLASSIC)
    slot_miss = [{"task": r["task"], "classic": r["classic_security"],
                  **{k: v["security"] for k, v in r["adaptive"].items()}}
                 for r in slot_rows if not (r["classic_security"] and all(v["security"] for v in r["adaptive"].values()))]
    add("EV-SECURITY-RESERVED-SLOT", not slot_miss and len(SECURITY_MIXED) >= 6,
        f"{len(SECURITY_MIXED)} frontend-heavy tasks with one security phrase plus {len(SECURITY_BUDGET_PRESSURE)} budget-pressure tasks "
        f"load security-boundaries on the payload catalogs: {security_counts(slot_rows)} (adaptive in its policy mode and forced "
        f"lite, standard and critical; classic through route.ps1 -CatalogPath); missing: {slot_miss or 'none'}.", slot_rows)

    # 7c. No security signal: security never loads, and the frontend module still does.
    fe_rows = security_matrix(FRONTEND_NO_SECURITY, PAY_ADAPTIVE, PAY_CLASSIC)
    fe_bad = [r["task"] for r in fe_rows if r["classic_security"] or any(v["security"] for v in r["adaptive"].values())
              or "frontend-runtime" not in r["adaptive"]["policy"]["selected"] or "frontend-runtime" not in r["classic"]]
    add("EV-FRONTEND-NO-SECURITY", not fe_bad and len(FRONTEND_NO_SECURITY) >= 4,
        f"{len(FRONTEND_NO_SECURITY)} frontend tasks with no security signal (near misses: author, design token) load security-boundaries "
        f"on no payload router or mode (security loaded: {security_counts(fe_rows)}), and frontend-runtime still loads in the adaptive "
        f"policy mode and the classic router; failures: {fe_bad or 'none'}.", fe_rows)

    # 7d. Differential against the pre-change code: the ONLY difference anywhere is the reserved slot itself.
    pre = _load_pre_slot_router()
    all_tasks = list(dict.fromkeys([t for m in POSITIVE for t in POSITIVE[m]] + CONTROLS + SECURITY_KEEP + SECURITY_MIXED
                                   + SECURITY_BUDGET_PRESSURE + FRONTEND_NO_SECURITY + [c["task"] for c in suite]))
    adaptive_inputs = [(t, None) for t in all_tasks] + [(c["task"], c.get("changed_paths")) for c in mode_cases]

    def compare(old, new, sec_reasons):
        if old == new:
            return "identical"
        added = [m for m in new if m not in old]
        removed = [m for m in old if m not in new]
        if added == [SEC] and len(removed) <= 1 and any("reserved security slot" in r for r in sec_reasons):
            return "reserved-slot"
        return "other"

    diff_rows, tally = [], {"identical": 0, "reserved-slot": 0, "other": 0}
    for cat_name, cat in (("payload", PAY_ADAPTIVE), ("live", LIVE_ADAPTIVE)):
        for task, changed in adaptive_inputs:
            for force in ADAPTIVE_MODES:
                old = adaptive_inproc(task, cat, changed, force, router=pre)
                new = adaptive_inproc(task, cat, changed, force)
                verdict = compare(old["selected"], new["selected"], new["security_reasons"])
                if old["mode"] != new["mode"]:
                    verdict = "other"
                tally[verdict] += 1
                if verdict != "identical":
                    diff_rows.append({"router": "adaptive", "catalog": cat_name, "mode": new["mode"], "forced": force, "task": task,
                                      "pre_slot": old["selected"], "now": new["selected"], "verdict": verdict})
    for cat_name, cat in (("payload", PAY_CLASSIC), ("live", LIVE_CLASSIC)):
        olds = pmap(lambda t: classic(t, cat, PRE_SLOT_ROUTE), all_tasks)
        news = pmap(lambda t: classic_rows(t, cat), all_tasks)
        for task, old, new_rows in zip(all_tasks, olds, news):
            sec_row = next((r for r in new_rows if r["id"] == SEC), None)
            verdict = compare(old, ids(new_rows), sec_row["reasons"] if sec_row else [])
            tally[verdict] += 1
            if verdict != "identical":
                diff_rows.append({"router": "classic", "catalog": cat_name, "task": task, "pre_slot": old, "now": ids(new_rows),
                                  "verdict": verdict})
    add("EV-SLOT-ONLY-DIFFERENCE", tally["other"] == 0 and tally["reserved-slot"] > 0,
        f"Every routing decision in this evaluation re-run on the pre-change router code (evidence/pre-slot-reference) and diffed: "
        f"{sum(tally.values())} comparisons (adaptive: {len(adaptive_inputs)} inputs x 4 mode settings x 2 catalogs; classic: "
        f"{len(all_tasks)} tasks x 2 catalogs); {tally['identical']} identical, {tally['reserved-slot']} differ only by the reserved "
        f"slot (security-boundaries added with its reserved-slot reason, at most one non-always module displaced), {tally['other']} "
        f"other differences. With no security signal nothing changed.", diff_rows)

    passed = sum(c["verdict"] == "PASS" for c in cases)
    return {"schema_version": 1, "run_at": now(), "passed": passed, "failed": len(cases) - passed,
            "router_code_sha256": {"awbp/adaptive_router.py": sha(ADAPTIVE_CODE), "tools/route.ps1": sha(ROUTE)},
            "security_slot": {"reserved": security_counts(slot_rows), "frontend_no_signal": security_counts(fe_rows),
                              "differential": tally},
            "positive_probes": {p["module"]: f"{sum(r['loaded'] for r in p['rows'])}/{len(p['rows'])}" for p in probe_rows},
            "controls": f"{len(CONTROLS) - len(leaks)}/{len(CONTROLS)}", "cases": cases}


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "evaluate"
    out_dir = C / "evidence"
    out_dir.mkdir(exist_ok=True)
    if mode == "reproduce":
        result = reproduce()
        (out_dir / "reproduction-live.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({k: result[k] for k in ("defect_reproduced", "summary", "risk_discovery_in_any_catalog")}, indent=2))
    elif mode == "reproduce-security-slot":
        result = reproduce_security_slot()
        (out_dir / "security-slot-reproduction.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({k: result[k] for k in ("ran_pre_slot_code", "loss_reproduced", "summary")}, indent=2))
    else:
        result = evaluate()
        (out_dir / "payload-routing-evals.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({"passed": result["passed"], "failed": result["failed"], "positive_probes": result["positive_probes"],
                          "controls": result["controls"],
                          "cases": [(c["id"], c["verdict"], c["evidence"]) for c in result["cases"]]}, indent=2))
