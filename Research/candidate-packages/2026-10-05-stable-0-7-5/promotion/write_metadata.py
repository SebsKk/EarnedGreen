"""Write the candidate's metadata files (run-manifest, claims, rejected claims, source registry patch, eval plan).

    python -B promotion/write_metadata.py

Writes only inside this candidate package. The numbers in claims.json reasons are the measured ones of this run
(evidence/promotion-evals.json); rerun after a new evaluation if they change.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
C = Path(__file__).resolve().parent.parent
W = "workstreams/2026-10-03-review-and-security"


def dump(name, obj):
    (C / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def src(title, url, d="2026-10-05"):
    return {"title": title, "url": url, "tier": "first-hand", "accessed_at": d}


dump("run-manifest.json", {
    "schema_version": 1, "run_id": C.name, "status": "awaiting-approval", "created_at": "2026-10-05",
    "topics": ["pre-push-g3-g11-warn-only", "init-project-dir-shared-hooks", "init-setup-manifest-help",
               "sources-page-header", "core-hooks-line-d6", "secret-hygiene-value-check", "review-command-in-core"],
    "stable_manifest_sha256": "see promotion/manifest.json stable_manifest_before_sha256",
    "stable_paths_writable": False, "direct_commit_or_push_allowed": False,
    "source_registries": ["Research/sources/registry.json"],
    "drafts": f"promotion/drafts/ (seven Stable files, written for this package) and {W}/stable-drafts/Evals/tools/check-secret-hygiene.ps1",
    "required_artifacts": ["run-manifest.json", "claims.json", "rejected-claims.json", "source-registry.patch.json",
                           "proposed-changes.md", "eval-plan.json", "report.md", "report.pdf", "promotion/manifest.json"],
    "tool_versions": {"harness": "Claude Code (Claude Agent SDK), subagent", "model": "claude-opus-5-5",
                      "platform": "win32 (Windows 11 Pro)", "shell": "PowerShell 5.1 / Python 3.11 / Git for Windows sh"},
    "coverage": {"payload_files": 10, "nonstable_edits": 1, "blocking_evals": 13, "evals_suites": 5,
                 "init_parity_variants": 12, "hook_mutants": 5},
    "provider_calls": 0})

dump("claims.json", [
    {"id": "stable-075-01", "bucket": "pre-push-g3-g11",
     "statement": "The git pre-push hook that init and awbp/repo_setup.py install runs the client identifier check (G3, with --mode warn) and the dependency name check (G11) after the secret scan and test integrity; their findings and their errors warn and the push goes on (D6); only the secret scan stops a push.",
     "applicability": "Repositories set up with Earned Green, after they rerun init (or eg_repo_setup) on 0.7.5.",
     "version_sensitive": False,
     "candidate_guidance": "Payload: Claude/templates/pre-push (from artifacts/build-G3-G11/pre-push.next, checked against the CLIs as they are on 2026-10-05) and Evals/test-security-hooks.ps1 (3 new cases). Non-Stable: awbp/tests/test_pre_push_hook.py, the test G-001-12 asks for.",
     "sources": [src("GPT review RQ-001, finding G-001-12", f"{W}/reviews/gpt/findings/RQ-001.md"),
                 src("G3 and G11 build", f"{W}/artifacts/build-G3-G11.md"),
                 src("owner rule D6", "Runtime/stable/release-notes/0.7.4.md")],
     "verdict": "confirmed", "confidence": "high",
     "reason": "EV-PRE-PUSH-HOOK (the suite passes on the payload copy and fails on the base copy; every hook mutant caught) and EV-EVALS (the three new security hook cases pass)."},
    {"id": "stable-075-02", "bucket": "init-options",
     "statement": "tools/init.ps1 passes -ProjectDir and -SharedHooks through to awbp/repo_setup.py (--project-dir, --shared-hooks), refuses them with -Global (and -SharedHooks with -NoHooks), and its help states the setup manifest rule.",
     "applicability": "New at 0.7.5.", "version_sensitive": False,
     "candidate_guidance": "Payload: tools/init.ps1. The help text is the text PLAN.md (2026-10-04) and artifacts/fix-refresh-and-cards.md kept after it was reverted from the live file.",
     "sources": [src("PLAN.md change log 2026-10-04 and 2026-10-05", f"{W}/PLAN.md"),
                 src("proposed init help text", f"{W}/artifacts/fix-refresh-and-cards.md", "2026-10-04")],
     "verdict": "confirmed", "confidence": "high",
     "reason": "EV-INIT-PARITY (init, the planner and eg_repo_setup agree on 12 variants; the options change the plan as described) and EV-TEXT-EDITS (the code adds exactly the parameters, refusals and pass throughs)."},
    {"id": "stable-075-03", "bucket": "text-corrections",
     "statement": "Setup/review-and-security-sources.md no longer calls itself an unpromoted draft, and Core/knowledge-modules/security-boundaries.md states owner rule D6 (fail open on their own errors except where a hook guards secrets) instead of 'hooks must fail closed'.",
     "applicability": "Text only.", "version_sensitive": False,
     "candidate_guidance": "One line each. The security module change breaks one card claim (rule-enforce-hard-boundaries-mechanically claim 1) on purpose: that card states the old rule and is rewritten after promotion.",
     "sources": [src("PLAN.md change log 2026-10-04", f"{W}/PLAN.md", "2026-10-04")],
     "verdict": "confirmed", "confidence": "high", "reason": "EV-TEXT-EDITS and EV-KNOWLEDGE."},
    {"id": "stable-075-04", "bucket": "secret-hygiene",
     "statement": "Evals/tools/check-secret-hygiene.ps1 applies value_check as awbp/secret_scan.py does, so on the same files its findings equal the Python scan's.",
     "applicability": "Evals.", "version_sensitive": False,
     "candidate_guidance": "Payload: the workstream draft byte for byte (findings-ledger F-080).",
     "sources": [src("findings ledger F-080", f"{W}/findings-ledger.md")],
     "verdict": "confirmed", "confidence": "high",
     "reason": "EV-SECRET-HYGIENE: the payload script's findings equal secret_scan.py's on the same copy; the 0.7.4 script adds over reports. Not claimed: a clean scan; the remaining findings are the pattern list's."},
    {"id": "stable-075-05", "bucket": "review-command",
     "statement": "Core/runtime.md (Completion) and Claude/OPERATING_CONTRACT.md (review panel) point at awbp/review.py: brief, record (bound to the diff hash), check (warns only, O5).",
     "applicability": "Text only; awbp/review.py must be committed before promotion.", "version_sensitive": False,
     "candidate_guidance": "One sentence added to each, nothing removed except the contract's old example lens list, which the shipped lenses replace.",
     "sources": [src("findings G6-1", f"{W}/artifacts/findings-G6.md"), src("awbp/review.py docstring", "awbp/review.py")],
     "verdict": "confirmed", "confidence": "high",
     "reason": "EV-TEXT-EDITS (the review command's --help names brief, record and check; the four lenses exist)."},
])

dump("rejected-claims.json", [
    {"id": "stable-075-rej-01", "bucket": "pre-push-enforcement",
     "statement": "Let a client registry set to enforcement block stop a push in the pre-push hook.",
     "applicability": "Claude/templates/pre-push.", "version_sensitive": False,
     "candidate_guidance": "Rejected: the task and D6 make both new checks warn only in the hook, so the hook passes --mode warn. CI and the pre-submit gate still honour block. The awbp/client_identifiers.py docstring and the card rule-no-client-identifiers-in-code say a registry's block applies in pre-push; both need a wording change after promotion (non-Stable).",
     "sources": [src("owner rule D6", "Runtime/stable/release-notes/0.7.4.md")], "verdict": "rejected",
     "confidence": "high", "reason": "D6: a person can always push; only the secret scan fails closed."},
    {"id": "stable-075-rej-02", "bucket": "secret-allowlist",
     "statement": "Extend Evals/tools/secret-allowlist.json so the secret hygiene eval is clean on this tree.",
     "applicability": "Evals/tools/secret-allowlist.json.", "version_sensitive": False,
     "candidate_guidance": "Rejected: the remaining findings are one pattern's (secret-name-assignment: fix_authored_at timestamps in Evals fixtures, digests in a knowledge layer snapshot) and every scanner reading awbp/secret-patterns.json reports them; the fix belongs to the pattern list (non-Stable, GPT RQ-002 pending), not to hundreds of allowlist rows.",
     "sources": [src("findings ledger", f"{W}/findings-ledger.md")], "verdict": "rejected", "confidence": "high",
     "reason": "Out of scope for item 5, which is parity with secret_scan.py (measured)."},
    {"id": "stable-075-rej-03", "bucket": "secret-hygiene-header",
     "statement": "Drop the '# DRAFT for Evals/tools/check-secret-hygiene.ps1' comment from the promoted script.",
     "applicability": "Evals/tools/check-secret-hygiene.ps1.", "version_sensitive": False,
     "candidate_guidance": "Not done: the task asks to promote the draft as it is, and the promoted 0.7.4 script already carries the same comment. A one line follow up for a later release.",
     "sources": [src("the draft", f"{W}/stable-drafts/Evals/tools/check-secret-hygiene.ps1")], "verdict": "deferred",
     "confidence": "high", "reason": "Byte for byte promotion of the workstream draft."},
])

dump("source-registry.patch.json", {
    "add": [], "update": [], "retire": [],
    "note": "No outside source is added, updated or retired in Research/sources/registry.json by this candidate. Every claim is first hand: PLAN.md, the findings ledger, GPT RQ-001, the G3/G11 and G6 build notes, and tool runs on two scratch copies of this repository."})

checks = [
    ("EV-PAYLOAD-FILES", "Payload files are exactly build_payload.TARGETS, none under a forbidden prefix; each draft byte for byte; the notes this package's text in CRLF; no BOM; each file keeps its live line ending; JSON parses; the promotion manifest's hashes equal the base copy; applied byte for byte to the payload copy; over the whole tree the copies differ in exactly the targets and the non-Stable file."),
    ("EV-MANIFEST-SHAPE", "Same keys in the same order; only release, promoted_at, promoted_by and release_notes differ; release_notes is 0.7.5 then the live map; older notes byte identical; live serialisation kept."),
    ("EV-NONSTABLE-EDITS", "One create entry (awbp/tests/test_pre_push_hook.py): content hashes to its sha256, equals the package source, absent on the base copy, byte for byte on the payload copy, not a Stable path."),
    ("EV-NOTES-TEXT", "One paragraph, CRLF, ASCII, no dash as punctuation; items (1) to (7) say what changed and why; names G-001-12, the new suite, --mode warn, both options, the setup manifest, D6, F-080, the review command, O5, G6-1; AFTER PROMOTION names the broken claim's card and every card with a section changed claim; VERIFIED count equals the run; no machine path."),
    ("EV-TEXT-EDITS", "Exact changed lines: the sources header (line 3), the security module (line 7, D6, the old fail closed sentence gone), Core/runtime.md (line 29, old sentence kept, review command added), the contract (line 160); awbp/review.py --help names brief, record and check; the four lenses exist; init.ps1 code adds exactly the two parameters, two refusals and two pass throughs, its help carries the setup manifest paragraph and both options and drops the two sentences the manifest made wrong."),
    ("EV-KNOWLEDGE", "knowledge check on both copies: base clean; on the payload only the expected broken claim (rule-enforce-hard-boundaries-mechanically claim 1), section changed claims whose source this payload changes and whose quote is still there, the new notes uncovered, and index lines."),
    ("EV-AWBP-SUITES", "Every awbp suite on both copies through the copy's run_all.py in 4 shards; the payload adds only the new suite (PASS); every other suite identical or explained (knowledge gated, flaky with green re-runs on both copies)."),
    ("EV-EVALS", "run-evals, run-model-routing, test-runtime-controls, test-security-hooks and check-platform-portability on both copies; the payload loses and regresses nothing, fails and skips nothing, and adds exactly the three pre-push cases."),
    ("EV-DOCTOR", "tools/doctor.ps1 on both copies: passed, same status except knowledge-layer; payload reads release 0.7.5."),
    ("EV-PRE-PUSH-HOOK", "test_pre_push_hook.py passes on the payload copy and fails on the base copy; 5 hook mutants each turn it red; the hook's command lines use only options each script's --help lists."),
    ("EV-INIT-PARITY", "init, repo_setup.py and eg_repo_setup give the same plan on 7 fixtures in 12 variants; -ProjectDir and -SharedHooks change the plan as documented; init refuses the contradictory combinations."),
    ("EV-SECRET-HYGIENE", "The 0.7.5 script's findings equal secret_scan.py's on the payload copy and are a strict subset of the 0.7.4 script's on the base copy; findings carry no value."),
    ("EV-NO-MACHINE-PATHS", "No home folder, user name or absolute user folder in any text file of the package; test_org_machine_agnostic on the live repository finds nothing in this package."),
]
dump("eval-plan.json", {
    "schema_version": 1, "run_id": C.name, "status": "executed", "results": "evidence/promotion-evals.json",
    "provider_spend_required": False,
    "rationale": "Release 0.7.5 adds the G3 and G11 checks to the pre-push hook (warn only), two init options and help text, and four text corrections, and promotes the secret hygiene twin. No measurement is claimed. Zero provider checks suffice: byte properties of the payload, exact line diffs, a real hook run through git on scratch clones, put back wrong five ways, a plan comparison between init, the planner and the MCP tool, a findings comparison between the PowerShell and Python secret scans, and a before/after comparison of every deterministic suite and Eval on two scratch copies taken at the same moment.",
    "method": "promotion/build_payload.py, promotion/build_manifest.py, promotion/take_copies.py, promotion/apply_payload.py and promotion/apply_nonstable.py (payload copy only), promotion/run_battery.sh (run_verify.py on both copies, sandboxed), promotion/init_parity.py, promotion/secret_hygiene.py, promotion/hook_mutations.py, promotion/rerun_suite.py for a differing suite, promotion/release_evals.py.",
    "cases": [{"id": i, "blocking": True, "method": m} for i, m in checks]})
print("ok")
