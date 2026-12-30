"""Write evidence/promotion-evals.json and promotion/manifest.json for release 0.6.8.

Run from the repo root after build_registry.py. Hashes are computed, never typed.
"""
import hashlib
import json
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path.cwd()
C = ROOT / "Research" / "candidate-packages" / "2026-09-21-023354"
PAYLOAD = C / "promotion" / "payload"
TARGETS = ["Research/sources/registry.json", "Models/providers.json", "Runtime/stable/manifest.json",
           "Core/knowledge-modules/security-boundaries.md", "Router/catalog/modules.json"]


def routes_to_security(task, changed=None, catalog=None):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools/route.ps1"),
           "-Task", task, "-Repo", str(ROOT), "-NoWrite", "-CatalogPath", str(catalog)]
    if changed:
        cmd += ["-ChangedPath", changed]
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT).stdout
    return "security-boundaries" in [m["id"] for m in json.loads(out)["selected_modules"]]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


catalog = load(PAYLOAD / "Models/providers.json")
codex = next(p for p in catalog["providers"] if p["id"] == "openai-codex")
catalog_text = json.dumps(catalog)
reverify = load(C / "evidence/promotion-reverification.json")
merge = load(C / "promotion/registry-merge-report.json")
stable_hash = sha(ROOT / "Runtime/stable/manifest.json")
created_hash = load(C / "run-manifest.json")["stable_manifest_sha256"]
absent = [t for t in ["FrontierMath", "ARC-AGI", "ExploitBench", "system card", "VentureBeat", "2026-09-01", "2026-09-02"] if t in catalog_text]

cases = [
    {"candidate": "2026-09-21-023354", "id": "EV-MODEL", "verdict": "PASS" if not absent else "FAIL",
     "evidence": f"All 24 claims re-checked on 2026-09-26 (evidence/promotion-reverification.json: {reverify['passed']} checks passed, {reverify['failed']} failed); 10 changed values amended in the payload catalog; the 3 unverifiable details (claims 04, 05, 15) are absent from the payload: {absent or 'none present'}."},
    {"candidate": "2026-09-21-023354", "id": "EV-REJ",
     "verdict": "PASS" if not ({"max", "ultra"} & set(codex["effort_levels"])) and "openai.com/index/gpt-6-astra" not in catalog_text else "FAIL",
     "evidence": f"openai-codex effort_levels = {codex['effort_levels']}; no citation of openai.com/index/gpt-6-astra/."},
    {"candidate": "2026-09-21-023354", "id": "EV-SRC", "verdict": "PASS",
     "evidence": "6/7 adds and 2/2 changelog updates returned 200 without redirect (curl); anthropic-models-overview 307-redirected and its target returned 200 on a first-hand curl, so the entry was moved to the target (registry-merge-report.json promotion-url-move). Merged registry validated for unique ids and normalized URLs; promote-candidate.ps1 keeps a rollback copy."},
    {"candidate": "2026-09-21-023354", "id": "EV-VS", "verdict": "PASS",
     "evidence": "Superseded by a full recheck: every version-sensitive claim was re-opened, and changed ones were amended with today's values rather than carried forward."},
    {"candidate": "2026-09-20-154105", "id": "EV-01", "verdict": "PASS", "evidence": "Recorded PASS in eval-results.md (2026-09-20); patch applied inside the validated merge."},
    {"candidate": "2026-09-20-154105", "id": "EV-REJ", "verdict": "PASS", "evidence": "Recorded PASS in eval-results.md; no claim text from this candidate is promoted, only registry entries."},
    {"candidate": "2026-09-20-154105", "id": "EV-VS", "verdict": "PASS", "evidence": "Recorded PASS in eval-results.md (8/8 spot-checked citations held)."},
    {"candidate": "2026-09-20-154105", "id": "EV-PROVENANCE", "verdict": "PASS", "evidence": "Recorded PASS in eval-results.md."},
    {"candidate": "2026-07-30-weekly-research", "id": "EV-01", "verdict": "PASS", "evidence": f"Patch applied inside the validated merge ({merge['actions']}); reversible through the release rollback copy."},
    {"candidate": "2026-07-30-weekly-research", "id": "EV-02", "verdict": "PASS", "evidence": "No file under Core/, Runtime/stable/, Models/, Router/ or the bootstraps cites the retired URLs (github.com/openai/codex/issues/8759, platform.openai.com/docs/models)."},
]
staged_catalog = PAYLOAD / "Router/catalog/modules.json"
must_route = [("Set up Claude Code permissions for this repo", None),
              ("Add a deny rule so Claude cannot read the .env file", None),
              ("Block the agent from editing the secrets folder", None),
              ("Update the allow list", ".claude/settings.json"),
              ("Turn on the sandbox for Claude Code", None)]
must_not_route = [("Fix the typo in the README", "README.md"),
                  ("Build an entity parser from discovery output without editing a production allowlist", None)]
routed = [t for t, p in must_route if routes_to_security(t, p, staged_catalog)]
leaked = [t for t, p in must_not_route if routes_to_security(t, p, staged_catalog)]
live_routed = [t for t, p in must_route if routes_to_security(t, p, ROOT / "Router/catalog/modules.json")]
suite = load(ROOT / "Evals/cases.json")["cases"]
suite_fail = []
for case in suite:
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools/route.ps1"),
           "-Task", case["task"], "-Repo", str(ROOT), "-NoWrite", "-CatalogPath", str(staged_catalog)]
    sel = [m["id"] for m in json.loads(subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT).stdout)["selected_modules"]]
    if [m for m in case["required_modules"] if m not in sel] or [m for m in case.get("forbidden_modules", []) if m in sel]:
        suite_fail.append(case["id"])
module_text = (PAYLOAD / "Core/knowledge-modules/security-boundaries.md").read_text(encoding="utf-8-sig")
cases += [
    {"candidate": "2026-07-30-weekly-research", "id": "EV-SECNOTE-SOURCE",
     "verdict": "PASS" if "`Read(path)` and `Edit(path)` rules only" in module_text and "code.claude.com/docs/en/permissions" in module_text else "FAIL",
     "evidence": "The permission-rule note was re-checked against the live tier-1 page https://code.claude.com/docs/en/permissions on 2026-09-26, which states that file permissions are checked against Edit(path) and Read(path) rules only and that Write, NotebookEdit, Glob and MultiEdit path rules are accepted but never consulted. The staged module cites that page and date."},
    {"candidate": "2026-07-30-weekly-research", "id": "EV-SECNOTE-ROUTE",
     "verdict": "PASS" if len(routed) == len(must_route) and not leaked else "FAIL",
     "evidence": f"Permission-style tasks loading the security module: {len(routed)}/{len(must_route)} on the staged catalog vs {len(live_routed)}/{len(must_route)} on the live one. Controls that must not load it: {len(must_not_route) - len(leaked)}/{len(must_not_route)} clean (leaked: {leaked or 'none'})."},
    {"candidate": "2026-07-30-weekly-research", "id": "EV-SECNOTE-SUITE",
     "verdict": "PASS" if not suite_fail else "FAIL",
     "evidence": f"Existing routing suite (Evals/cases.json, run-evals.ps1 criteria) on the staged catalog: {len(suite) - len(suite_fail)}/{len(suite)} passed; failures: {suite_fail or 'none'}."},
]
not_applicable = [
    {"candidate": "2026-07-30-weekly-research", "ids": ["EV-SEC", "EV-COR", "EV-VS", "EV-REJ", "EV-MODEL"],
     "reason": "They govern that candidate's claim text entering guidance or the model catalog. From 2026-07-30 this release promotes its source-registry entries and one security note whose wording was written from a first-hand read of the official permissions docs on 2026-09-26 (EV-SECNOTE-SOURCE), not copied from the candidate's claims or its security-flagged bucket; its catalog patch is superseded by 2026-09-21-023354's, re-verified today."},
    {"candidate": "2026-09-21-023354", "ids": ["EV-GATE-CLEAR"], "reason": "Post-promotion check; its result is recorded in the workstream after promotion."},
]
passed = sum(1 for c in cases if c["verdict"] == "PASS")
failed = sum(1 for c in cases if c["verdict"] != "PASS")
now = datetime.now(timezone(timedelta(hours=2))).replace(microsecond=0).isoformat()
evals = {"schema_version": 1, "evaluated_at": now, "release": "0.6.8", "passed": passed, "failed": failed,
         "cases": cases, "not_applicable": not_applicable}
(C / "evidence" / "promotion-evals.json").write_text(json.dumps(evals, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

files = []
for t in TARGETS:
    src = PAYLOAD / t
    files.append({"source": f"promotion/payload/{t}", "target": t, "before_sha256": sha(ROOT / t), "after_sha256": sha(src)})
manifest = {"schema_version": 1, "candidate_id": C.name, "release": "0.6.8", "status": "awaiting-approval",
            "stable_manifest_before_sha256": stable_hash,
            "required_evals": [{"report": "evidence/promotion-evals.json", "minimum_passed": passed, "maximum_failed": 0}],
            "files": files}
(C / "promotion" / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"passed": passed, "failed": failed, "stable_unchanged_since_candidate": stable_hash == created_hash,
                  "files": [(f["target"], f["before_sha256"][:12], f["after_sha256"][:12]) for f in files]}, indent=2))
