"""Seen failing: run each new blocking case of release_evals.py on deliberately wrong payloads.

    python -B promotion/new_case_mutations.py <base-copy> <payload-copy> <battery-dir|none> <out.json> <scratch-dir>

Builds small wrong trees under <scratch-dir> (never the live repository, never this
package), runs the new case functions of release_evals.py on them, and records the
verdicts. A control run on the real payload copy must PASS; every mutation must FAIL.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PKG = Path(__file__).resolve().parent
sys.path.insert(0, str(PKG))
import release_evals as ev  # noqa: E402

base, payload = Path(sys.argv[1]), Path(sys.argv[2])
battery = None if sys.argv[3] == "none" else Path(sys.argv[3])
out = Path(sys.argv[4])
WORK = Path(sys.argv[5]).resolve() / "mut"
REPO = PKG.parents[3].resolve()
if WORK == REPO or REPO in WORK.parents:
    raise SystemExit("refusing to build wrong trees inside the repository")
if WORK.exists():
    shutil.rmtree(WORK)

STABLE = ["Core", "AGENTS.md", "CLAUDE.md", "Claude", "Codex", "Setup/quickstart.md"]


def tree(name: str) -> Path:
    root = WORK / name
    for rel in STABLE:
        src = payload / rel
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.is_file():
            shutil.copyfile(src, dst)
    return root


def edit(root: Path, rel: str, old: str, new: str, count_expected: int = 1) -> None:
    p = root / rel
    raw = p.read_bytes().decode("utf-8")
    n = raw.count(old)
    if n != count_expected:
        raise SystemExit(f"mutation anchor in {rel} found {n} times: {old[:60]!r}")
    p.write_bytes(raw.replace(old, new).encode("utf-8"))


def verdict(fn, root: Path) -> dict:
    ev.CASES.clear()
    fn(base, root)
    c = ev.CASES[-1]
    return {"id": c["id"], "verdict": c["verdict"], "evidence_tail": c["evidence"][-400:]}


results = []


def record(label: str, fn, root: Path, expect: str) -> None:
    v = verdict(fn, root)
    v.update({"label": label, "expected": expect, "as_expected": v["verdict"] == expect})
    results.append(v)


VL = "Core/knowledge-modules/verification-loop.md"
VE = "Core/knowledge-modules/verification-evidence.md"
RT = "Core/runtime.md"
WL = "Core/policies/workstream-logging.md"

# controls: the real payload copy
record("control: payload copy", ev.check_kinds, payload, "PASS")
record("control: payload copy", ev.check_verdict_token, payload, "PASS")
record("control: payload copy", ev.check_design_references, payload, "PASS")

# (g) check kinds
t = tree("k1-no-derived")
vl = (t / VL).read_bytes().decode("utf-8")
line = next(ln for ln in vl.splitlines(keepends=True) if ln.startswith("- **derived**"))
edit(t, VL, line, "")
record("(g) derived bullet removed", ev.check_kinds, t, "FAIL")
t = tree("k2-no-always")
edit(t, VL, "and always tears it down", "and tears it down")
record("(g) e2e bullet drops 'always'", ev.check_kinds, t, "FAIL")
t = tree("k3-live-module")
shutil.copyfile(base / VL, t / VL)
record("(g) live module (five kinds)", ev.check_kinds, t, "FAIL")
t = tree("k4-not-sha-pinned")
edit(t, VL, "sha-pinned through the check's `files` list, ", "")
record("(g) derived bullet drops sha-pinned", ev.check_kinds, t, "FAIL")

# (h) verdict token
t = tree("v1-rule10-spaced")
edit(t, RT, "BLOCKED or NOT_APPLICABLE with evidence", "BLOCKED or NOT APPLICABLE with evidence")
record("(h) rule 10 keeps NOT APPLICABLE", ev.check_verdict_token, t, "FAIL")
t = tree("v2-fields-swapped")
edit(t, VE, "empty `notes`", "empty `REASONX`")
edit(t, VE, "empty `reason`", "empty `notes`")
edit(t, VE, "empty `REASONX`", "empty `reason`")
record("(h) sentence swaps notes and reason", ev.check_verdict_token, t, "FAIL")
t = tree("v3-no-sentence")
shutil.copyfile(base / VE, t / VE)
record("(h) live verification-evidence.md (no ledger sentence)", ev.check_verdict_token, t, "FAIL")
t = tree("v4-rule10-40-text-lost")
edit(t, RT, " Updating an expected output for an intended behaviour change is not weakening a test", " Updating an expected output is fine")
record("(h) rule 10 loses B3's #40 text", ev.check_verdict_token, t, "FAIL")

# (i) design references
t = tree("d1-live-policy")
shutil.copyfile(base / WL, t / WL)
record("(i) live workstream-logging.md", ev.check_design_references, t, "FAIL")
t = tree("d2-listed-again")
edit(t, WL, "(scripts, generated data, reports) kept WITH the log", "(scripts, generated data, reports, design references) kept WITH the log")
record("(i) design references listed with the artifacts again", ev.check_design_references, t, "FAIL")
t = tree("d3-crlf")
p = t / WL
p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
record("(i) policy rewritten with CRLF", ev.check_design_references, t, "FAIL")
t = tree("d4-no-link")
edit(t, WL, "; the log links to them where they inform a decision.", ".")
record("(i) later sentence without the link", ev.check_design_references, t, "FAIL")

# EV-DELTA-FACTS item (8) and (g)-(i) facts, on the real delta and on wrong deltas
delta = json.loads((payload / "Runtime/stable/manifest.json").read_text(encoding="utf-8"))["release_0_7_0_delta"]


def facts(label: str, d: str, bat: Path, expect_problems: bool) -> None:
    problems: list = []
    ev.item8_facts(base, d, bat, problems)
    ev.item9_facts(base, d, bat, problems)
    ev.clarification_facts(base, d, problems)
    results.append({"id": "EV-DELTA-FACTS (items 8 and 9, g-i part)", "label": label,
                    "verdict": "FAIL" if problems else "PASS", "expected": "FAIL" if expect_problems else "PASS",
                    "as_expected": bool(problems) == expect_problems, "evidence_tail": str(problems)[-400:]})


fake = WORK / "battery-fake"
fake.mkdir(parents=True, exist_ok=True)
names = ["test_owner_router_signals.py", "test_owner_repo_tests_baseline.py", "test_owner_external_anchor.py",
         "test_owner_strategy_archive.py", "test_fix_batch2_followups.py", "test_fix_claim_pid_reuse.py",
         "test_owner_model_advice.py"] + [t for ts in ev.ITEM9_TESTS.values() for t in ts]
green = {n: {"exit": 0, "passed": 5, "failed": 0, "status": "PASS"} for n in names}
(fake / "payload-awbp-suites.json").write_text(json.dumps({"results": green}), encoding="utf-8")
bat = battery or fake
facts("control: real delta" + ("" if battery else " (fake all-green battery)"), delta, bat, False)
red = dict(green)
red["test_fix_claim_pid_reuse.py"] = {"exit": 1, "passed": 3, "failed": 5}
redbat = WORK / "battery-red"
redbat.mkdir(parents=True, exist_ok=True)
(redbat / "payload-awbp-suites.json").write_text(json.dumps({"results": red}), encoding="utf-8")
facts("(8) a named test red on the payload copy", delta, redbat, True)
facts("(8) a named test dropped from the delta", delta.replace("awbp/tests/test_fix_claim_pid_reuse.py", "the claim test"), bat, True)
facts("(8) a log that does not exist", delta.replace("W2b-external-anchor.json", "W2c-external-anchor.json"), bat, True)
facts("(8) a test file that does not exist", delta.replace("awbp/tests/test_owner_model_advice.py", "awbp/tests/test_owner_model_advise.py"), bat, True)
facts("(8) sub-item (8.3) missing", delta.replace("(8.3)", "(8.x)"), bat, True)
facts("(g) wrong old count", delta.replace("listed five check kinds", "listed six check kinds"), bat, True)
facts("(g) wrong run_suite count", delta.replace("runs seven", "runs eight"), bat, True)
facts("(h) sentence field names dropped", delta.replace("empty notes", "no notes"), bat, True)
facts("(i) #17 dropped", delta.replace("(owner decision #17: link where it informs a decision)", "(owner decision)"), bat, True)


# ---------------------------------------------------------------- item (9), added by B3c
def item9(label: str, d: str, bat: Path, expect_problems: bool, root: Path | None = None) -> None:
    problems: list = []
    ev.item9_facts(root or base, d, bat, problems)
    results.append({"id": "EV-DELTA-FACTS (item 9 part)", "label": label,
                    "verdict": "FAIL" if problems else "PASS", "expected": "FAIL" if expect_problems else "PASS",
                    "as_expected": bool(problems) == expect_problems, "evidence_tail": str(problems)[-400:]})


def battery_with(name: str, test: str, row: dict) -> Path:
    rows = json.loads((bat / "payload-awbp-suites.json").read_text(encoding="utf-8"))["results"]
    rows = dict(rows)
    rows[test] = row
    folder = WORK / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "payload-awbp-suites.json").write_text(json.dumps({"results": rows}), encoding="utf-8")
    return folder


def once(d: str, old: str, new: str) -> str:
    if d.count(old) != 1:
        raise SystemExit(f"item (9) mutation anchor found {d.count(old)} times: {old[:60]!r}")
    return d.replace(old, new)


item9("(9) control: real delta" + ("" if battery else " (fake all-green battery)"), delta, bat, False)
item9("(9) a named test red on the payload copy", delta,
      battery_with("battery-9-red", "test_org_pack_derived.py", {"exit": 1, "passed": 60, "failed": 10, "status": "FAIL"}), True)
item9("(9) a named test only SKIP on the payload copy", delta,
      battery_with("battery-9-skip", "test_org_platform_hooks.py", {"exit": 0, "passed": 36, "failed": 0, "status": "SKIP"}), True)
item9("(9) a named test missing from the battery", delta,
      battery_with("battery-9-none", "test_org_tests_runner.py", None), True)
# B3d: (9.10) now names two tests and test_mcp_capabilities.py is also named in (9.9), so the drop is from (9.10)
item9("(9) a named test dropped from the delta",
      once(delta, "Tests: awbp/tests/test_mcp_capabilities.py, awbp/tests/test_org_mcp_posix.py. (9.11)",
           "Tests: the capabilities suite, awbp/tests/test_org_mcp_posix.py. (9.11)"), bat, True)
item9("(9) a named test file that does not exist",
      once(delta, "awbp/tests/test_org_tests_portability.py", "awbp/tests/test_org_tests_portable.py"), bat, True)
moved = once(delta, " Tests: awbp/tests/test_org_harness_probe_test_hunks.py, awbp/tests/test_org_probe_test_only_message.py. (9.5)",
             " Test: awbp/tests/test_org_probe_test_only_message.py. (9.5)")
moved = once(moved, "Test: awbp/tests/test_org_pack_derived.py.",
             "Tests: awbp/tests/test_org_pack_derived.py, awbp/tests/test_org_harness_probe_test_hunks.py.")
item9("(9) a test named under the wrong sub-item", moved, bat, True)
item9("(9) sub-item (9.6) missing", once(delta, "(9.6)", "(9.x)"), bat, True)
item9("(9) a log that does not exist", once(delta, "P2-cli.json", "P4-cli.json"), bat, True)
item9("(9) a log dropped", once(delta, ", Q2-capture-pin.json, R-small-fixes.json,", ", R-small-fixes.json,"), bat, True)
item9("(9) NOT CLAIMED dropped", once(delta, "NOT CLAIMED: any correctness lift. Untested:", "Untested:"), bat, True)
item9("(9) pwsh caveat dropped", once(delta, " Untested: pwsh on macOS and Linux", " Tested: pwsh on macOS and Linux"), bat, True)
item9("(9.2) exit-code table wrong", once(delta, "4 integrity, 5 stopped", "4 stopped, 5 integrity"), bat, True)
item9("(9.3) corpus count wrong", once(delta, "12 of 42 corpus states", "13 of 42 corpus states"), bat, True)
item9("(9) headline does not name (9)", once(delta, ", and its organisation-readiness changes in (9),", ","), bat, True)
item9("(9) a document O7 changed not named", once(delta, "CAPABILITIES.md and BENCHMARKS.md were", "BENCHMARKS.md was"), bat, True)

# ---------------------------------------------------------------- item (9) after B3c's snapshot, added by B3d
# The R, K, S and R2 rounds, the lead's fixes and the stranger-run fixes: new sub-items (9.11) and (9.12),
# new tests in (9.1) to (9.4) and (9.7) to (9.10), four new logs and the two stranger runs.
item9("(9) B3d control: real delta, the battery as run", delta, bat, False)
item9("(9.12) a wrong delta naming a test that does not exist",
      once(delta, "awbp/tests/test_org_state_lives_in_live.py", "awbp/tests/test_org_state_lives_in_later.py"), bat, True)
item9("(9.11) a named test red on the payload copy", delta,
      battery_with("battery-9-red-k", "test_org_knowledge_round.py", {"exit": 1, "passed": 200, "failed": 20, "status": "FAIL"}), True)
item9("(9.8) a named test that only SKIPs on the payload copy", delta,
      battery_with("battery-9-skip-r2", "test_org_platform_r2_hygiene.py", {"exit": 0, "passed": 12, "failed": 0, "status": "SKIP"}), True)
item9("(9.9) a named test that only SKIPs on the payload copy", delta,
      battery_with("battery-9-skip-posix", "test_org_mcp_posix.py", {"exit": 0, "passed": 40, "failed": 0, "status": "SKIP"}), True)
item9("(9.3) a named test missing from the battery", delta,
      battery_with("battery-9-none-ev", "test_org_evidence_shape_errors.py", None), True)
item9("(9.7) a new test dropped from its sub-item",
      once(delta, ", awbp/tests/test_org_platform_r2_setup.py,", ","), bat, True)
item9("(9.7) B3c's wording: core-ready on the whole infrastructure gate",
      once(delta, " and the infrastructure gate except its wsl-isolation and knowledge-check checks, which setup reports in rows "
                  "of their own (the release gate keeps both blocking);", " and the infrastructure gate;"), bat, True)
item9("(9) a new log that does not exist", once(delta, "R2-setup-hygiene.json", "R3-setup-hygiene.json"), bat, True)
item9("(9) a stranger run not named", once(delta, "stranger-linux.json", "stranger-macos.json"), bat, True)
item9("(9) sub-item (9.12) missing", once(delta, "(9.12)", "(9.x)"), bat, True)
item9("(9) Knowledge/AUTHORING.md not named as new", once(delta, "; Knowledge/AUTHORING.md is new, and", "; and"), bat, True)
# B3d second pass: B3d's first (9.3) text claimed awbp check always turns red on a malformed evidence.json; the
# symbol sweep returns nothing when no Python symbol changed (coordinator's finding)
item9("(9.3) B3d's first wording: awbp check always red on a malformed evidence.json",
      once(delta, "with a message naming the fix, and when the change touches a Python symbol awbp check's symbol sweep "
                  "fails naming the same problems; neither prints a traceback.",
           "and turns awbp check red with a message naming the fix, never a traceback."), bat, True)


def mini_base(name: str) -> Path:
    """A small copy of the base holding what item9_facts reads, so code facts can be broken safely."""
    root = WORK / name
    for rel in (["awbp", "Core", "Claude", "Codex", "Setup", "tools", ".claude", ev.DECISIONS, ev.WORKSTREAM + "/README.md",
                 "README.md", "START-HERE.md", "CAPABILITIES.md", "BENCHMARKS.md", "CONTRIBUTING.md", "Knowledge/AUTHORING.md"]
                + [f"{ev.ORG_READINESS}/{n}" for n in ev.ITEM9_STRANGER_LOGS]):
        src, dst = base / rel, root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"))
        else:
            shutil.copyfile(src, dst)
    return root


item9("(9) control: small copy of the base", delta, bat, False, mini_base("b9-control"))
t = mini_base("b9-hardlink")
edit(t, "awbp/mcp_capabilities.py", 'reason = "a hard link" if', 'reason = "not allowed" if')
item9("(9.10) discovery fence removed from the code", delta, bat, True, t)
t = mini_base("b9-exit")
edit(t, "awbp/awbp.py", "EXIT_INTEGRITY, EXIT_STOPPED = 0, 1, 2, 3, 4, 5", "EXIT_INTEGRITY, EXIT_STOPPED = 0, 1, 2, 3, 5, 4")
item9("(9.2) exit-code table changed in the code", delta, bat, True, t)
t = mini_base("b9-weak")
edit(t, "awbp/pre_submit_gate.py", '"id": "requirement-proof-weak"', '"id": "requirement-proof"')
item9("(9.3) weak-proof warning gone from the code", delta, bat, True, t)
# B3d: code copies that break what the new clauses state
t = mini_base("b9-core-knowledge")
edit(t, "Setup/bootstrap/setup.ps1", "$_.id -notin @('wsl-isolation', 'knowledge-check')", "$_.id -notin @('wsl-isolation')")
item9("(9.7) setup counts knowledge-check in core_ready again", delta, bat, True, t)
t = mini_base("b9-no-checkout-row")
edit(t, "awbp/tests/run_all.py", 'CHECKOUT_ROW = "checkout top level"', "CHECKOUT_ROW = None")
item9("(9.8) run_all without the checkout top-level row", delta, bat, True, t)
t = mini_base("b9-no-temp")
edit(t, "awbp/mcp_capabilities.py", '"<temp>"', '"~"')
item9("(9.10) the temp folder no longer redacted as <temp>", delta, bat, True, t)
t = mini_base("b9-no-live-state")
edit(t, "awbp/awbp.py", "def record_state_current(", "def record_state_later(")
item9("(9.12) the live-task state answer gone from the code", delta, bat, True, t)
t = mini_base("b9-sweep-order")
edit(t, "awbp/harness_checks.py", "if not symbols:", "if not symbols and not evidence_problems:")
item9("(9.3) the symbol sweep reads evidence problems even when no symbol changed", delta, bat, True, t)


# EV-CHECK-KINDS reads harness_checks' runner as `run` or `_run` since O3 made it public (B3c); the clause
# must still fail when _check_e2e no longer runs the command at all.
def kinds_on(label: str, code_root: Path, expect: str) -> None:
    ev.CASES.clear()
    ev.check_kinds(code_root, payload)
    c = ev.CASES[-1]
    results.append({"id": c["id"], "label": label, "verdict": c["verdict"], "expected": expect,
                    "as_expected": c["verdict"] == expect, "evidence_tail": c["evidence"][-400:]})


kinds_on("(g) control: small copy of the base", WORK / "b9-control", "PASS")


# EV-DELTA-FACTS (b): oracle_plan.RANK is an import of coverage_manifest.PROVENANCE_RANK since O3 (B3c); a second
# ladder that disagrees, or none, must still fail. Needs the real battery (the VERIFIED numbers are checked too).
def delta_on(label: str, code_root: Path, expect: str) -> None:
    ev.CASES.clear()
    ev.MEASURED.clear()
    ev.delta_facts(code_root, json.loads((payload / "Runtime/stable/manifest.json").read_text(encoding="utf-8")), bat)
    c = ev.CASES[-1]
    results.append({"id": c["id"], "label": label, "verdict": c["verdict"], "expected": expect,
                    "as_expected": c["verdict"] == expect, "evidence_tail": c["evidence"][-400:]})


def full_base(name: str) -> Path:
    root = mini_base(name)
    for rel in ["Runtime/stable/manifest.json",
                "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/portal-family3-observed.json",
                "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json",
                "Research/candidate-packages/2026-07-21-family4-instrument-lessons/proposed-changes.md"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / rel, root / rel)
    return root


if battery:
    delta_on("(b) control: small copy of the base, real battery", full_base("l0-control"), "PASS")
    t = full_base("l1-second-ladder")
    edit(t, "awbp/oracle_plan.py", "from coverage_manifest import PROVENANCE_RANK as RANK",
         'RANK = {"diff-derived": 4, "data": 4, "repo-tests": 4, "host": 3, "relation": 3, "acceptance": 3, "finding": 2, '
         '"spec": 2, "authored": 1, "council": 1, "reviewed-unverified": 0}')
    delta_on("(b) oracle_plan keeps a second ladder that disagrees", t, "FAIL")
    t = full_base("l2-no-ladder")
    edit(t, "awbp/oracle_plan.py", "from coverage_manifest import PROVENANCE_RANK as RANK", "RANK = None")
    delta_on("(b) oracle_plan has no ladder", t, "FAIL")
t = mini_base("k5-e2e-never-runs")
edit(t, "awbp/harness_checks.py", 'exit_code, stdout, stderr = run(command, workspace, extra_env={"PYTHONPATH": str(workspace)})',
     'exit_code, stdout, stderr = 0, "", ""')
kinds_on("(g) _check_e2e never runs the command", t, "FAIL")

out.write_text(json.dumps({"base": str(base), "payload": str(payload), "battery": str(bat), "results": results}, indent=1),
               encoding="utf-8")
for r in results:
    print(f"{'ok ' if r['as_expected'] else 'BAD'} {r['verdict']:4} (expected {r['expected']}) {r['id']}: {r['label']}")
print(f"\n{sum(r['as_expected'] for r in results)} of {len(results)} as expected")
sys.exit(0 if all(r["as_expected"] for r in results) else 1)
