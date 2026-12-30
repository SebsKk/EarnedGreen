"""Write the payload stable manifest, evidence/promotion-evals.json and promotion/manifest.json for release 0.6.9.

Run after router_evals.py reproduce and router_evals.py evaluate. Hashes are computed, never typed.
Reads the live Stable files; writes only inside this candidate package.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
C = HERE.parent
ROOT = C.parents[2]
PAYLOAD = HERE / "payload"
RELEASE = "0.6.9"
TARGETS = ["Router/catalog/modules.json", "Router/catalog/adaptive-modules.json", "Runtime/stable/manifest.json"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def dump_crlf(obj, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes((json.dumps(obj, indent=2, ensure_ascii=False) + "\n").replace("\n", "\r\n").encode("utf-8"))


repro = load(C / "evidence/reproduction-live.json")
evals = load(C / "evidence/payload-routing-evals.json")
slot_repro = load(C / "evidence/security-slot-reproduction.json")
slot = evals["security_slot"]
sr = slot_repro["summary"]


def frac(value):
    """'8/8' -> '8 of 8' (the numbers come from the evidence files, never typed)."""
    return value.replace("/", " of ")


diff = slot["differential"]
SLOT_TEXT = (
    "RESERVED SECURITY SLOT (owner decision 2026-09-28; router code edited in place under that decision, not part of this "
    "payload): awbp/adaptive_router.py and tools/route.ps1 now always select security-boundaries when the task carries a "
    "security signal, in every adaptive mode (policy selected or forced) and in the classic router, displacing the lowest "
    "scored non-always module when the module budget or the classic character limit is full; with no security signal nothing "
    "changes. The signal is each router's own vocabulary: adaptive, the security phrases analyze() detects or the "
    "security-boundaries entry passing the normal relevance rule; classic, security-boundaries scoring above zero (its "
    "keywords, path patterns or the security/payments/data-loss risk recall). Measured on the pre-change code with these "
    "payload catalogs (evidence/security-slot-reproduction.json): adaptive standard mode loaded security on "
    f"{frac(sr['mixed_frontend_one_security_phrase']['security_loaded_payload']['adaptive_policy'])} frontend heavy tasks with "
    "one security phrase (the live catalogs: "
    f"{frac(sr['mixed_frontend_one_security_phrase']['security_loaded_live']['adaptive_policy'])}), and the classic router on "
    f"{frac(sr['budget_pressure']['security_loaded_payload']['classic'])} budget pressure tasks (live "
    f"{frac(sr['budget_pressure']['security_loaded_live']['classic'])}). With the slot: {frac(slot['reserved']['classic'])} on "
    f"the classic router and {frac(slot['reserved']['adaptive_lite'])}, {frac(slot['reserved']['adaptive_standard'])} and "
    f"{frac(slot['reserved']['adaptive_critical'])} in forced lite, standard and critical; frontend tasks without a signal load "
    f"it on {frac(slot['frontend_no_signal']['classic'])} classic and {frac(slot['frontend_no_signal']['adaptive_policy'])} "
    f"adaptive routes. A differential of {sum(diff.values())} routing decisions against the pre-change code "
    f"(evidence/pre-slot-reference) found {diff['identical']} identical, {diff['reserved-slot']} changed only by the slot and "
    f"{diff['other']} other differences. The residual recorded on 2026-09-27 is closed. The negative phrases on the two new "
    "adaptive entries are kept; the slot makes them redundant for security."
)

DELTA = (
    "ROUTER REACHABILITY FIX; NO MODULE TEXT CHANGES. Defect issue-modules-unreachable-by-router: "
    "six Core modules existed but one of the two routers could never select them. Router/catalog/modules.json (the classic "
    "tools/route.ps1 path) had no entry for objective-integrity, reliability-contract, verification-loop or risk-discovery; "
    "Router/catalog/adaptive-modules.json (tools/route.ps1 -Adaptive) had none for workstream-logging or frontend-runtime; "
    "risk-discovery.md was in no catalog at all. Reproduced on the live catalogs before any change: 0 of 22 realistic tasks "
    "that need these modules loaded them (candidate 2026-09-27-router-reachability, evidence/reproduction-live.json). "
    "(1) modules.json adds four entries with phrase level triggers, for example 'acceptance criteria' and 'requirement ledger'; "
    "'retry policy', 'idempotent', 'stale data' and 'times out'; 'check suite', 'differential check' and 'symbol sweep'; "
    "'risk register', 'failure modes', 'pre-mortem' and 'known-answer tests'. Bare words such as requirement, cache, loop or "
    "check were left out on purpose because they match unrelated work. (2) adaptive-modules.json adds two entries at minimum "
    "mode standard. Both take the security-boundaries strong phrases as negative phrases: standard mode has one topical slot "
    "after its three always-on modules, and the first measurement showed frontend-runtime taking that slot from "
    "security-boundaries on an authentication task. With the negatives, security keeps its slot on 6 of 6 mixed tasks. "
    "Measured on the payload before promotion (evidence/promotion-evals.json): 22 of 22 positive probes load their module "
    "(0 of 22 on the live catalogs); 11 of 11 controls load none of the six, including near miss wording such as "
    "requirements.txt, a for loop over a ledger and a service that must react to events; Evals/cases.json passes 12 of 12 "
    "(baseline 12 of 12) and no module is dropped from any case; the 18 adaptive mode cases lose no module; every existing "
    "catalog entry and budget is unchanged. " + SLOT_TEXT + " After promotion, rebuild the knowledge index "
    "(python awbp/knowledge.py build), because it records the release."
)

# Payload stable manifest: live manifest, release bumped, new delta first, nothing else touched.
live_manifest = load(ROOT / "Runtime/stable/manifest.json")
out = {}
for key, value in live_manifest.items():
    if key == "release":
        out[key] = RELEASE
    elif key == "promoted_at":
        out[key] = f"see Runtime/releases/{RELEASE}/promotion-record.json"
    elif key == "promoted_by":
        out[key] = f"owner approval through tools/promote-candidate.ps1 -Approve; approver and time in Runtime/releases/{RELEASE}/promotion-record.json"
    elif key == "release_0_6_8_delta":
        out["release_0_6_9_delta"] = DELTA
        out[key] = value
    else:
        out[key] = value
assert "release_0_6_9_delta" in out
dump_crlf(out, PAYLOAD / "Runtime/stable/manifest.json")

changed_keys = sorted(k for k in out if out.get(k) != live_manifest.get(k))
cand = C.name
cases = [
    {"candidate": cand, "id": "EV-REPRO", "verdict": "PASS" if repro["defect_reproduced"] and not repro["risk_discovery_in_any_catalog"] else "FAIL",
     "evidence": f"Defect reproduced on the live catalogs with tools/route.ps1 -NoWrite and -Adaptive -NoWrite ({repro['run_at']}): "
                 + "; ".join(f"{m} {s}" for m, s in repro["summary"].items())
                 + f"; risk-discovery in any live catalog: {repro['risk_discovery_in_any_catalog']} (evidence/reproduction-live.json)."},
]
for case in evals["cases"]:
    cases.append({"candidate": cand, "id": case["id"], "verdict": case["verdict"], "evidence": case["evidence"]})
cases.append({"candidate": cand, "id": "EV-MANIFEST-DELTA",
              "verdict": "PASS" if changed_keys == ["promoted_at", "promoted_by", "release", "release_0_6_9_delta"] else "FAIL",
              "evidence": f"Payload Runtime/stable/manifest.json differs from the live one only in {changed_keys}; every earlier delta, entry point and pointer is unchanged."})

passed = sum(1 for c in cases if c["verdict"] == "PASS")
failed = len(cases) - passed
now = datetime.now(timezone(timedelta(hours=2))).replace(microsecond=0).isoformat()
report = {"schema_version": 1, "evaluated_at": now, "release": RELEASE, "passed": passed, "failed": failed,
          "positive_probes": evals["positive_probes"], "controls": evals["controls"], "cases": cases,
          "security_slot": {"owner_decision": "2026-09-28", "reproduction": "evidence/security-slot-reproduction.json",
                            "pre_slot_reference": "evidence/pre-slot-reference/",
                            "router_code_sha256": evals["router_code_sha256"], **slot},
          "informational": [{"id": "RESIDUAL-SECURITY-SLOT", "not_a_gate": True, "status": "closed",
                             "note": "Recorded 2026-09-27: adaptive standard mode's single topical slot could go to frontend-runtime on a "
                                     "frontend-heavy task with one security phrase. Closed by the reserved security slot "
                                     "(owner decision 2026-09-28); gated by EV-SECURITY-SLOT-REPRO, EV-SECURITY-RESERVED-SLOT, "
                                     "EV-FRONTEND-NO-SECURITY and EV-SLOT-ONLY-DIFFERENCE."}],
          "not_applicable": [
              {"candidate": cand, "ids": ["EV-MODEL", "EV-SRC", "EV-VS", "EV-REJ"],
               "reason": "No external source, model catalog entry or claim text is promoted; the payload is two router catalogs and the release manifest, all derived from files in this repository."},
              {"candidate": cand, "ids": ["EV-KNOWLEDGE-REBUILD"],
               "reason": "Post-promotion step: awbp/knowledge.py build regenerates the knowledge index for the new release number."}]}
(C / "evidence" / "promotion-evals.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

files = [{"source": f"promotion/payload/{t}", "target": t, "before_sha256": sha(ROOT / t), "after_sha256": sha(PAYLOAD / t)} for t in TARGETS]
manifest = {"schema_version": 1, "candidate_id": cand, "release": RELEASE, "status": "awaiting-approval",
            "stable_manifest_before_sha256": sha(ROOT / "Runtime/stable/manifest.json"),
            "required_evals": [{"report": "evidence/promotion-evals.json", "minimum_passed": passed, "maximum_failed": 0}],
            "files": files}
(HERE / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"passed": passed, "failed": failed, "manifest_changed_keys": changed_keys,
                  "files": [(f["target"], f["before_sha256"][:12], f["after_sha256"][:12]) for f in files]}, indent=2))
