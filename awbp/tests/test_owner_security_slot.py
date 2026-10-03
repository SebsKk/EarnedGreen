#!/usr/bin/env python3
"""Owner decision 2026-09-28: security-boundaries keeps a RESERVED SLOT in both routers.

Whenever the task carries a security signal, security-boundaries is selected, in
every adaptive mode (lite, standard, critical, policy-selected or forced) and in
the classic tools/route.ps1 router, displacing the lowest-scored non-always
module when the module budget is full. With no security signal nothing changes.

"Security signal" is each router's OWN vocabulary and risk detection, never a
new list:
- adaptive (awbp/adaptive_router.py): the security phrases analyze() detects
  (the ones that raise consequence to high), or the security-boundaries catalog
  entry passing the router's own relevance rule (a strong phrase, or two
  topical anchors without a negative phrase).
- classic (tools/route.ps1): security-boundaries scoring above zero, i.e. one of
  its catalog keywords or path patterns, or the security/payments/data-loss
  risk-factor recall the router already applies.

Measured before the fix (candidate 2026-09-27-router-reachability,
evidence/security-slot-reproduction.json): with the candidate's payload
catalogs, adaptive standard mode gave its single topical slot to
frontend-runtime on 8 of 8 frontend-heavy tasks with one security phrase, and
the classic router dropped security on 2 of 2 budget-pressure tasks.

Adaptive checks run adaptive_router.route in process with its catalog lookup
pointed at a temporary fixture catalog (the security-boundaries entry is copied
from the live adaptive catalog, so the vocabulary is the router's own). Classic
checks run the real tools/route.ps1 -NoWrite -CatalogPath <fixture>. End-to-end
checks run route.ps1 -Adaptive -NoWrite and prepare_or_route.py on the live
catalogs. Every temporary file is deleted.

    python -B awbp/tests/test_owner_security_slot.py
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

HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))

import adaptive_router  # noqa: E402
from adaptive_router import MODE_RANK, contains  # noqa: E402
from mcp_capabilities import powershell_executable  # noqa: E402

ROUTE = ROOT / "tools" / "route.ps1"
# The interpreter the MCP server uses (Windows PowerShell or pwsh on Windows, pwsh elsewhere);
# None where neither exists: the route.ps1 checks are then skipped with a SKIP line and the
# in-process adaptive checks and the prepare_or_route pack still run.
POWERSHELL = powershell_executable()
SEC = "security-boundaries"
ALWAYS_STANDARD = {"verification-evidence", "objective-integrity", "verification-loop"}

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' | ' + detail if detail and not condition else ''}")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def ids(rows) -> list[str]:
    if isinstance(rows, dict):
        rows = [rows]
    return [row["id"] for row in rows or []]


# --- fixtures -----------------------------------------------------------------

def adaptive_fixture() -> dict:
    live = load(ROOT / "Router/catalog/adaptive-modules.json")
    # Release 0.7.3 made security-boundaries always on in the Stable catalog. The reserved slot still exists in the
    # router for a catalog that does not, so the fixture keeps the live vocabulary with the entry not always on.
    security = {k: v for k, v in next(m for m in live["modules"] if m["id"] == SEC).items() if k != "always_from_mode"}
    security["minimum_mode"] = "standard"

    def entry(mid, path, positives=(), anchors=(), always=None):
        row = {"id": mid, "path": path, "minimum_mode": "lite" if always == "lite" else "standard",
               "positive_phrases": list(positives), "topical_anchors": list(anchors),
               "negative_phrases": [], "outcome_markers": []}
        if always:
            row["always_from_mode"] = always
        return row

    return {
        "schema_version": 3, "status": "test-fixture",
        "context_budget_by_mode": {"lite": {"max_modules": 1, "max_characters": 3500},
                                   "standard": {"max_modules": 4, "max_characters": 14000},
                                   "critical": {"max_modules": 6, "max_characters": 20000}},
        "modules": [
            entry("verification-evidence", "Core/knowledge-modules/verification-evidence.md", always="lite"),
            entry("objective-integrity", "Core/knowledge-modules/objective-integrity.md", always="standard"),
            entry("verification-loop", "Core/knowledge-modules/verification-loop.md", always="standard"),
            security,
            entry("fx-frontend", "Core/knowledge-modules/frontend-runtime.md",
                  ["responsive", "css", "browser", "screenshots", "dark mode", "accessibility"], ["page", "form", "layout"]),
            entry("fx-api", "Core/policies/change-impact.md", ["public api", "response schema"]),
            entry("fx-reliability", "Core/knowledge-modules/reliability-contract.md", ["retry policy", "timeout budget"]),
        ],
    }


def classic_fixture(max_modules: int = 3, hard_limit: int = 28000, big_path: str | None = None) -> dict:
    live = load(ROOT / "Router/catalog/modules.json")
    # Same as the adaptive fixture: the live vocabulary, with the entry not always on (release 0.7.3 made it so).
    security = dict(next(m for m in live["modules"] if m["id"] == SEC), always=False)
    return {
        "schema_version": 1,
        "context_budget": {"max_modules": max_modules, "target_characters": 18000, "hard_limit_characters": hard_limit},
        "modules": [
            {"id": "verification-evidence", "title": "fixture", "path": "Core/knowledge-modules/verification-evidence.md",
             "always": True, "priority": 100, "risk": "all", "keywords": [], "path_patterns": []},
            security,
            {"id": "fx-frontend", "title": "fixture", "path": big_path or "Core/knowledge-modules/frontend-runtime.md",
             "always": False, "priority": 60, "risk": "medium",
             "keywords": ["react", "component", "layout", "css", "responsive", "browser"], "path_patterns": []},
            {"id": "fx-api", "title": "fixture", "path": "Core/policies/change-impact.md",
             "always": False, "priority": 85, "risk": "medium",
             "keywords": ["public api", "response schema", "signature", "contract", "consumer"], "path_patterns": []},
        ],
    }


# --- routers under test -------------------------------------------------------

def adaptive(task: str, catalog_file: Path, force: str | None = None) -> dict:
    original = adaptive_router.policy_path

    def patched(local_name: str, stable_name: str) -> Path:
        return catalog_file if local_name == "router-catalog.json" else original(local_name, stable_name)

    adaptive_router.policy_path = patched
    try:
        return adaptive_router.route(task, [], force)
    finally:
        adaptive_router.policy_path = original


def reference_adaptive(task: str, catalog: dict, mode: str) -> tuple[list[str], list[str]]:
    """The pre-decision selection rule, written out: score, floor, sort, truncate. Oracle for 'nothing changes'."""
    text = task.lower()
    chosen, rejected = [], []
    for module in catalog["modules"]:
        if MODE_RANK[mode] < MODE_RANK[module["minimum_mode"]]:
            rejected.append(module["id"])
            continue
        always = bool(module.get("always_from_mode")) and MODE_RANK[mode] >= MODE_RANK[module["always_from_mode"]]
        pos = contains(text, module.get("positive_phrases", []))
        anc = contains(text, module.get("topical_anchors", []))
        neg = contains(text, module.get("negative_phrases", []))
        score = (100 if always else 0) + 6 * len(pos) + 2 * len(anc) - 8 * len(neg)
        if (always or pos or (len(anc) >= 2 and not neg)) and score > 0:
            chosen.append((score, module["id"]))
        else:
            rejected.append(module["id"])
    chosen.sort(key=lambda item: (-item[0], item[1]))
    return [mid for _, mid in chosen[: catalog["context_budget_by_mode"][mode]["max_modules"]]], rejected


def classic(task: str, catalog_file: Path, repo: Path) -> dict:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROUTE),
                           "-Task", task, "-Repo", str(repo), "-NoWrite", "-CatalogPath", str(catalog_file)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=180)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:400])
    return json.loads(done.stdout)


def adaptive_cli(task: str, repo: Path, *extra: str) -> dict:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROUTE),
                           "-Adaptive", "-Task", task, "-Repo", str(repo), "-NoWrite", *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=180)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:400])
    return json.loads(done.stdout)


def reserved_reason(rows, module_id: str = SEC) -> bool:
    row = next((r for r in (rows if isinstance(rows, list) else [rows]) if r["id"] == module_id), None)
    return bool(row) and any("reserved security slot" in reason for reason in row.get("reasons", []))


# --- adaptive router -------------------------------------------------------------

def test_adaptive(tmp: Path) -> None:
    catalog = adaptive_fixture()
    cat = tmp / "adaptive-fixture.json"
    cat.write_text(json.dumps(catalog, indent=2), encoding="utf-8")

    # A1 standard: the single topical slot goes to security, the frontend competitor is displaced.
    task = "Fix the responsive CSS of the login form so authorization errors show correctly in the browser."
    out = adaptive(task, cat)
    sel = ids(out["selected_modules"])
    check("A1 standard mode is selected for the frontend-heavy authorization task", out["mode"] == "standard", out["mode"])
    check("A1 standard: security-boundaries selected on a frontend-heavy task with one security phrase", SEC in sel, str(sel))
    check("A1 standard: the three always-on modules are kept", ALWAYS_STANDARD <= set(sel), str(sel))
    check("A1 standard: the lowest-scored non-always module (fx-frontend) is displaced", "fx-frontend" not in sel, str(sel))
    check("A1 standard: the module budget is respected", len(sel) == 4, str(sel))
    check("A1 standard: the displaced module is recorded as rejected by the reserved slot",
          any(r["id"] == "fx-frontend" and "reserved security slot" in r["reason"] for r in out["rejected_modules"]),
          str(out["rejected_modules"]))
    check("A1 standard: the security record names the reserved slot and its signal", reserved_reason(out["selected_modules"]),
          str(out["selected_modules"]))

    # A2 critical with a full budget: only the LOWEST-scored non-always module makes room.
    task = ("Publish the release: fix the responsive CSS in the browser, add a retry policy with a timeout budget, "
            "keep the public api response schema, and check the authorization header.")
    out = adaptive(task, cat)
    sel = ids(out["selected_modules"])
    check("A2 critical mode is selected (publish the)", out["mode"] == "critical", out["mode"])
    check("A2 critical: security-boundaries selected with a full six-module budget", SEC in sel, str(sel))
    check("A2 critical: only the lowest-scored non-always module (fx-reliability) is displaced",
          "fx-reliability" not in sel and {"fx-frontend", "fx-api"} <= set(sel), str(sel))
    check("A2 critical: the module budget is respected", len(sel) == 6, str(sel))

    # A3 lite (policy-selected): every budgeted slot holds an always-on module, security is still added.
    task = "Fix a typo in the authentication error message."
    out = adaptive(task, cat)
    sel = ids(out["selected_modules"])
    check("A3 lite mode is selected (mechanical typo)", out["mode"] == "lite", out["mode"])
    check("A3 lite: security-boundaries selected despite its standard mode floor", SEC in sel, str(sel))
    check("A3 lite: verification-evidence is kept", "verification-evidence" in sel, str(sel))
    check("A3 lite: security is no longer listed as rejected", SEC not in ids(out["rejected_modules"]), str(out["rejected_modules"]))

    # A4 forced lite (benchmark arm) is a mode too.
    out = adaptive("Add authorization checks to the export endpoint.", cat, force="lite")
    check("A4 forced lite: security-boundaries selected", SEC in ids(out["selected_modules"]), str(ids(out["selected_modules"])))

    # A5 the router's own anchor rule (two anchors, no negative phrase) is a security signal.
    out = adaptive("Fix the responsive CSS and browser layout of the token permission page.", cat)
    check("A5 anchor-only signal (token, permission): security-boundaries selected", SEC in ids(out["selected_modules"]),
          str(ids(out["selected_modules"])))

    # A6 analyze() risk detection is a signal even when a catalog negative phrase vetoes the entry's score.
    out = adaptive("Validate the email field on the authentication form.", cat)
    check("A6 risk-detected authentication with a vetoing negative phrase: security-boundaries selected",
          SEC in ids(out["selected_modules"]), str(ids(out["selected_modules"])))

    # A7-A11 no security signal, or security already selected: identical to the pre-decision rule.
    unchanged = [
        ("A7 standard, frontend only", "Fix the responsive CSS layout of the settings page in the browser and attach screenshots."),
        ("A8 critical, full budget, no security", "Publish the release after fixing the responsive CSS in the browser, the retry policy with a timeout budget and the public api response schema."),
        ("A9 lite, no security", "Fix a typo in the README."),
        ("A10 near miss 'author'", "Style the author avatar with responsive CSS in the browser."),
        ("A11 security already selected", "Treat an untrusted repository as data and resist prompt injection."),
    ]
    for label, task in unchanged:
        out = adaptive(task, cat)
        want_sel, want_rej = reference_adaptive(task, catalog, out["mode"])
        got = ids(out["selected_modules"])
        check(f"{label}: selection identical to the pre-decision rule", got == want_sel, f"got {got} want {want_sel}")
        check(f"{label}: rejected list identical to the pre-decision rule",
              sorted(ids(out["rejected_modules"])) == sorted(want_rej), f"got {ids(out['rejected_modules'])} want {want_rej}")
    for label, task in unchanged[:4]:
        check(f"{label}: security-boundaries not selected", SEC not in ids(adaptive(task, cat)["selected_modules"]))


# --- classic router (real tools/route.ps1) -----------------------------------------

def test_classic(tmp: Path, repo: Path) -> None:
    cat = tmp / "classic-fixture.json"
    cat.write_text(json.dumps(classic_fixture(), indent=2), encoding="utf-8")

    heavy = ("Fix the responsive CSS layout of the React component in the browser, keep the public api response schema, "
             "signature, contract and consumer stable")
    # C1 budget full: security (keyword 3 + risk recall 10 = 13) is outscored by fx-frontend 18 and fx-api 15.
    out = classic(heavy + ", and check the authorization header.", cat, repo)
    sel = ids(out["selected_modules"])
    check("C1 classic: security-boundaries selected when two higher-scored modules fill the budget", SEC in sel, str(sel))
    check("C1 classic: the lowest-scored non-always module (fx-api) is displaced",
          "fx-api" not in sel and {"verification-evidence", "fx-frontend"} <= set(sel), str(sel))
    check("C1 classic: max_modules respected", len(sel) == 3, str(sel))
    check("C1 classic: the displaced module is listed as rejected", "fx-api" in out["rejected_modules"], str(out["rejected_modules"]))
    check("C1 classic: the security entry names the reserved slot", reserved_reason(out["selected_modules"]), str(out["selected_modules"]))

    # C5 the router's own risk detection ('password' is a risk-map term, not a module keyword) is a signal.
    out = classic(heavy + ", and hide the password field.", cat, repo)
    check("C5 classic: risk-factor recall (password) reserves the slot", SEC in ids(out["selected_modules"]),
          str(ids(out["selected_modules"])))

    # C3/C4 no security signal: exactly the pre-decision selection.
    out = classic(heavy + ".", cat, repo)
    check("C3 classic, no signal: selection unchanged (verification-evidence, fx-frontend, fx-api)",
          ids(out["selected_modules"]) == ["verification-evidence", "fx-frontend", "fx-api"], str(ids(out["selected_modules"])))
    out = classic("Style the author avatar React component with responsive CSS layout in the browser.", cat, repo)
    check("C4 classic near miss 'author': selection unchanged (verification-evidence, fx-frontend)",
          ids(out["selected_modules"]) == ["verification-evidence", "fx-frontend"], str(ids(out["selected_modules"])))

    # C6 security already inside the budget: nothing is displaced.
    out = classic("Check the authorization header and fix the css.", cat, repo)
    check("C6 classic, security already selected: selection unchanged",
          ids(out["selected_modules"]) == ["verification-evidence", SEC, "fx-frontend"], str(ids(out["selected_modules"])))

    # C2 character hard limit: a larger module fits first and the limit then stops security.
    ve = (ROOT / "Core/knowledge-modules/verification-evidence.md").stat().st_size
    big_rel = "Core/knowledge-modules/risk-discovery.md"
    big = (ROOT / big_rel).stat().st_size
    sec_size = (ROOT / "Core/knowledge-modules/security-boundaries.md").stat().st_size
    hard = ve + big + sec_size // 2
    check("C2 fixture precondition: big module fits, security does not fit beside it, security fits alone",
          ve + big <= hard < ve + big + sec_size and ve + sec_size <= hard, f"ve={ve} big={big} sec={sec_size} hard={hard}")
    cat2 = tmp / "classic-fixture-hardlimit.json"
    cat2.write_text(json.dumps(classic_fixture(max_modules=6, hard_limit=hard, big_path=big_rel), indent=2), encoding="utf-8")
    out = classic("Fix the responsive CSS layout of the React component in the browser and check the authorization header.", cat2, repo)
    sel = ids(out["selected_modules"])
    check("C2 classic hard limit: security-boundaries selected", SEC in sel, str(sel))
    check("C2 classic hard limit: the displaced module is the non-always one that filled the limit", "fx-frontend" not in sel, str(sel))
    check("C2 classic hard limit: selected characters stay within the hard limit",
          int(out["selected_characters"]) <= hard, f"{out['selected_characters']} > {hard}")


# --- end to end on the live catalogs -----------------------------------------------

def test_end_to_end(tmp: Path, repo: Path) -> None:
    budget_pressure = ("Refactor the React component layout and CSS for the responsive UI, rename the schema contract for every "
                       "downstream consumer, add retry with backoff, timeout and idempotent resume after an interrupted run, parse "
                       "and extract each entity with a regex pattern mapping, log the feature and product process in the workstream "
                       "journal, and check the authorization header.")
    for force in ("", "lite", "standard", "critical") if POWERSHELL is not None else ():
        extra = ("-ForceMode", force) if force else ()
        out = adaptive_cli(budget_pressure, repo, *extra)
        check(f"E1 route.ps1 -Adaptive {('-ForceMode ' + force) if force else '(policy mode)'}: security-boundaries selected "
              "on a multi-topic task with one security phrase", SEC in ids(out["selected_modules"]),
              f"mode={out['mode']} {ids(out['selected_modules'])}")
    if POWERSHELL is not None:
        # Release 0.7.3: the live catalog marks security-boundaries always on, so with no signal it is still
        # selected, as always on and not through the reserved slot.
        out = adaptive_cli("Fix a typo in the README.", repo)
        sec = [m for m in out["selected_modules"] if m["id"] == SEC]
        check("E2 route.ps1 -Adaptive, no signal: security-boundaries selected as always on, not by the reserved slot",
              len(sec) == 1 and not any("reserved security slot" in str(r) for r in sec[0].get("reasons", [])),
              str(ids(out["selected_modules"])))

    # The lite pack must still compile inside its character budget with the reserved slot.
    ws = tmp / "ws"
    ws.mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-B", str(AWBP / "prepare_or_route.py"), "--task",
                           "Fix a typo in the authentication error message.", "--workspace", str(ws),
                           "--output-dir", str(ws / ".agentic")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=300)
    summary = {}
    try:
        summary = json.loads(done.stdout)
    except ValueError:
        pass
    check("E3 prepare_or_route lite pack compiles with the reserved security slot", done.returncode == 0,
          f"exit={done.returncode} {done.stderr.strip()[-300:]}")
    check("E3 prepare_or_route lite pack is lite and contains security-boundaries",
          summary.get("mode") == "lite" and (ws / ".agentic/modules/security-boundaries.md").is_file(),
          f"mode={summary.get('mode')}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    tmp = Path(tempfile.mkdtemp(prefix="eg-owner-secslot-"))
    try:
        repo = tmp / "repo"
        repo.mkdir()
        for name, fn in (("adaptive", lambda: test_adaptive(tmp)), ("classic", lambda: test_classic(tmp, repo)),
                         ("end-to-end", lambda: test_end_to_end(tmp, repo))):
            if name == "classic" and POWERSHELL is None:
                continue
            try:
                fn()
            except Exception as exc:  # a crash is a failure, never a silent skip
                check(f"{name} section ran without error", False, f"{type(exc).__name__}: {exc}")
        check("route-only runs wrote nothing into the target repo", not any(repo.iterdir()))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check("temporary fixtures deleted", not tmp.exists())

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    if POWERSHELL is None:
        print("SKIP: the classic router checks (C1-C6) and the route.ps1 -Adaptive checks (E1, E2) did not run: neither "
              "Windows PowerShell nor pwsh was found (mcp_capabilities.powershell_executable()); the adaptive "
              "checks and the E3 pack ran")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
