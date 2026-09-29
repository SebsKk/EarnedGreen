"""Blocking evaluations for release 0.7.0, on two scratch copies of the repository.

    python -B promotion/release_evals.py --base <copy> --payload <copy> --battery <dir> [--out evidence]

<base> and <payload> are two copies of the whole repository taken at the same moment; the
payload files have been applied to <payload> only (apply_payload.py). <battery> holds the
outputs of run_verify.py for both copies (labels base and payload): every awbp suite,
Evals/run-evals.ps1, run-model-routing.ps1, test-runtime-controls.ps1,
test-security-hooks.ps1, Evals/tools/check-platform-portability.ps1, tools/doctor.ps1 and
awbp knowledge check. This script adds the release-specific checks and writes
evidence/promotion-evals.json. It never touches the live repository: every child process
runs inside a copy, with the sandboxed home, TEMP, LOCALAPPDATA, APPDATA and anchor folder that
run_verify.py uses (B3_SCRATCH). B3c (refresh on the final org-readiness code) added the
delta item (9) facts to EV-DELTA-FACTS and reads the suites as awbp/tests/run_all.py judged them.
B3d (final re-verification) extended the item (9) facts to what landed after B3c's snapshot.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import site
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
C = HERE.parent
PAYLOAD_DIR = HERE / "payload"
REL = "0.7.0"
CANDIDATE = C.name
ENTRY_FILES = ["AGENTS.md", "CLAUDE.md", "Claude/BOOTSTRAP.md", "Codex/BOOTSTRAP.md"]
BEGIN, END = "<!-- AGENTIC-WORK:BEGIN -->", "<!-- AGENTIC-WORK:END -->"
sys.path.insert(0, str(HERE))
import build_payload  # noqa: E402  (TARGETS and the B3 rule-10 text; importing it builds nothing)
sys.path.pop(0)
WORKSTREAM = "workstreams/2026-09-27-agent-knowledge-layer"
DECISIONS = WORKSTREAM + "/artifacts/owner-decisions"

CASES: list[dict] = []
# Numbers other cases measure, for the delta's VERIFIED and AFTER PROMOTION paragraphs (finalize_delta_numbers).
MEASURED: dict = {}


def case(cid: str, passed: bool, evidence: str, blocking: bool = True) -> None:
    CASES.append({"candidate": CANDIDATE, "id": cid, "verdict": "PASS" if passed else "FAIL",
                  "blocking": blocking, "evidence": evidence})


def text(p: Path) -> str:
    return p.read_bytes().decode("utf-8").replace("\r\n", "\n")


def js(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


def section(md: str, heading: str) -> str:
    m = re.search(r"(?m)^#{1,6}\s+" + re.escape(heading) + r"\s*$", md)
    if not m:
        return ""
    nxt = re.search(r"(?m)^#{1,6}\s+", md[m.end():])
    return md[m.start(): m.end() + (nxt.start() if nxt else len(md) - m.end())]


def env_for(label: str) -> dict:
    """The sandbox run_verify.py uses: home, TEMP, LOCALAPPDATA, APPDATA and AWBP_ANCHOR_DIR inside
    B3_SCRATCH; PYTHONUSERBASE stays the real user site (read only)."""
    scratch = Path(os.environ.get("B3_SCRATCH", ""))
    e = dict(os.environ)
    if scratch.is_dir():
        key = {"base": "b", "payload": "p"}.get(label, label)     # the short folders run_verify.py uses
        home, tmp, anchors = scratch / f"h{key}", scratch / f"t{key}", scratch / f"a{key}"
        local, roaming = home / "AppData" / "Local", home / "AppData" / "Roaming"
        for d in (home, tmp, anchors, local, roaming):
            d.mkdir(parents=True, exist_ok=True)
        e.update({"USERPROFILE": str(home), "HOME": str(home), "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp),
                  "LOCALAPPDATA": str(local), "APPDATA": str(roaming),
                  "PYTHONUSERBASE": os.environ.get("PYTHONUSERBASE") or site.getuserbase(),
                  "HOMEDRIVE": str(home)[:2], "HOMEPATH": str(home)[2:],
                  "AWBP_ANCHOR_DIR": str(anchors), "PYTHONDONTWRITEBYTECODE": "1"})
    return e


def run(cmd, cwd, label, stdin=None, timeout=600):
    p = subprocess.run(cmd, cwd=cwd, env=env_for(label), input=stdin, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, p.stdout, p.stderr


# ---------------------------------------------------------------- static checks on the payload

def eol(raw: bytes) -> str:
    """'CRLF' or 'LF' when one convention holds throughout, else 'mixed'."""
    if b"\r\n" in raw:
        rest = raw.replace(b"\r\n", b"")
        return "mixed" if (b"\n" in rest or b"\r" in rest) else "CRLF"
    return "LF" if b"\n" in raw and b"\r" not in raw else "mixed"


def check_payload_files(base: Path, payload: Path) -> None:
    pm = js(HERE / "manifest.json") if (HERE / "manifest.json").exists() else None
    bad, styles = [], {}
    files = sorted(f for f in PAYLOAD_DIR.rglob("*") if f.is_file())
    rels = [f.relative_to(PAYLOAD_DIR).as_posix() for f in files]
    if sorted(rels) != sorted(build_payload.TARGETS):
        bad.append(f"payload files {sorted(set(rels) ^ set(build_payload.TARGETS))} differ from build_payload.TARGETS")
    for f, rel in zip(files, rels):
        raw = f.read_bytes()
        style, live = eol(raw), eol((base / rel).read_bytes())
        styles[style] = styles.get(style, 0) + 1
        if raw.startswith(b"\xef\xbb\xbf") or style == "mixed" or style != live:
            bad.append(f"{rel}: encoding or line endings ({style}, live file {live})")
        if rel.endswith(".json"):
            try:
                json.loads(raw.decode("utf-8"))
            except ValueError as ex:
                bad.append(f"{rel}: {ex}")
        if sha(f) != sha(payload / rel):
            bad.append(f"{rel}: not applied to the payload copy")
    if pm is not None and sorted(x["target"] for x in pm["files"]) != sorted(rels):
        bad.append("the promotion manifest does not list exactly the payload files")
    MEASURED["payload_files"] = len(files)
    case("EV-PAYLOAD-FILES", not bad and len(files) == len(build_payload.TARGETS),
         f"{len(files)} payload files, exactly build_payload.TARGETS: UTF-8 without BOM, each with the live file's own "
         f"line endings throughout ({', '.join(f'{v} {k}' for k, v in sorted(styles.items()))}), JSON parses, each "
         "byte-identical in the payload copy" + (f"; problems: {bad}" if bad else "") +
         ("" if pm is None else f"; promotion manifest lists {len(pm['files'])} files"))


def check_manifest(base: Path, payload: Path) -> dict:
    live, new = js(base / "Runtime/stable/manifest.json"), js(payload / "Runtime/stable/manifest.json")
    changed = sorted(k for k in set(live) | set(new) if live.get(k) != new.get(k))
    expected = sorted(["release", "promoted_at", "promoted_by", "release_0_7_0_delta"])
    older = [k for k in live if re.fullmatch(r"release_\d+_\d+_\d+_delta", k)]
    older_same = all(live[k] == new.get(k) for k in older)
    keys_live, keys_new = list(live), [k for k in new if k != "release_0_7_0_delta"]
    first_delta = next(k for k in new if k.endswith("_delta"))
    ok = (changed == expected and older_same and keys_live == keys_new and new["release"] == REL
          and first_delta == "release_0_7_0_delta" and REL in new["promoted_at"] and REL in new["promoted_by"])
    case("EV-MANIFEST-DELTA", ok, f"changed keys {changed} (expected {expected}); the {len(older)} older deltas and "
         f"the notes are byte-identical after parsing; key order kept with the new delta first; release {new['release']}")
    return new


def between(d: str, start: str, end: str) -> str:
    i = d.find(start)
    j = d.find(end, i + 1) if i >= 0 else -1
    return d[i:j] if i >= 0 and j > i else ""


def run_suite_kinds(base: Path) -> list[str]:
    """The check kinds awbp/harness_checks.py run_suite dispatches, in order."""
    src = text(base / "awbp/harness_checks.py")
    body = src[src.index("def run_suite("):]
    body = body[: body.index("\ndef ", 1)] if "\ndef " in body[1:] else body
    return re.findall(r'kind == "([\w-]+)"', body)


def function_source(src: str, name: str) -> str:
    body = src[src.index(f"def {name}("):]
    return body[: body.index("\ndef ", 1)] if "\ndef " in body[1:] else body


def check_kind_bullets(md: str) -> list[tuple[str, str]]:
    sect = md.split("Check kinds you will meet:", 1)[1] if "Check kinds you will meet:" in md else ""
    return re.findall(r"(?m)^- \*\*([\w-]+)\*\* — (.*)$", sect)


def item8_facts(base: Path, d: str, dirp: Path, problems: list) -> dict:
    """Delta item (8): every test named exists and passes on the payload copy, every log named exists and
    records its test red before the change, and the code states what the item says."""
    item = between(d, "(8) OWNER DECISIONS OF 2026-09-28 THAT LANDED IN CODE, NOT IN STABLE FILES",
                   " " + ITEM9_HEAD if ITEM9_HEAD in d else " CLARIFICATIONS of older deltas")
    if not item:
        problems.append("item (8) missing or not before item (9) and the clarifications")
        return {}
    for n in range(1, 8):
        if f"(8.{n})" not in item:
            problems.append(f"item (8.{n}) missing")
    for phrase in ["none claims a correctness lift", "None is a correctness measurement", "this payload does not carry them"]:
        if phrase not in d:
            problems.append(f"no-claim wording missing: {phrase}")
    # tests: named, present, green on the payload copy
    tests = sorted(set(re.findall(r"awbp/tests/(test_\w+\.py)", item)))
    want_tests = {"test_owner_router_signals.py", "test_owner_repo_tests_baseline.py", "test_owner_external_anchor.py",
                  "test_owner_strategy_archive.py", "test_fix_batch2_followups.py", "test_fix_claim_pid_reuse.py",
                  "test_owner_model_advice.py"}
    if not want_tests <= set(tests):
        problems.append(f"item (8) does not name {sorted(want_tests - set(tests))}")
    suites = js(dirp / "payload-awbp-suites.json")["results"]
    test_rows = {}
    for t in tests:
        r = suites.get(t)
        test_rows[t] = None if r is None else f"{r['passed']}/{r['failed']} exit {r['exit']}"
        if not (base / "awbp/tests" / t).is_file():
            problems.append(f"named test missing: awbp/tests/{t}")
        if not r or r["exit"] != 0 or r["failed"] != 0 or not r["passed"]:
            problems.append(f"named test not green on the payload copy: {t} {test_rows[t]}")
    # logs: named, present, each recording its test red before the change
    logs = sorted(set(re.findall(r"\b([A-Z]\d[a-z]?-[\w-]+\.json)", item)))
    want_logs = {"W2a-repo-tests-baseline.json", "W2b-external-anchor.json", "B1-strategy-and-archive.json",
                 "B2-model-advice.json", "F5-batch2-followups.json"}
    if set(logs) != want_logs:
        problems.append(f"item (8) logs {logs} != {sorted(want_logs)}")
    red = {}
    for name in logs:
        p = base / DECISIONS / name
        if not p.is_file():
            problems.append(f"named log missing: {DECISIONS}/{name}")
            continue
        j = js(p)
        red[name] = (j.get("red_before") or (j.get("tests") or {}).get("seen_failing_first")
                     or (j.get("evidence") or {}).get("failing_first") or (j.get("evidence") or {}).get("red_before_items_1_7"))
        if not red[name]:
            problems.append(f"{name} records no red-before run")
    readme = text(base / WORKSTREAM / "README.md")
    entry = next((ln for ln in readme.splitlines() if "RELEASE 0.6.9 PROMOTED" in ln), "")
    if not ("RELEASE 0.6.9 PROMOTED" in item and "test_owner_router_signals.py" in entry and "6 red before" in entry
            and "one security vocabulary in both routers" in entry and "plural-tolerant anchors" in entry):
        problems.append("README entry RELEASE 0.6.9 PROMOTED does not record the router-signal fix and its red-before run")
    # F5 items cited in (8.4) to (8.7) exist, and item 14 has its own red-before run
    if (base / DECISIONS / "F5-batch2-followups.json").is_file():
        f5 = js(base / DECISIONS / "F5-batch2-followups.json")
        numbers = {i["n"]: i for i in f5["items"]}
        cited = {"8.4": [10, 11], "8.5": [8, 9, 12, 14], "8.6": [6, 13], "8.7": [1, 2, 3]}
        for sub, ns in cited.items():
            if any(n not in numbers for n in ns):
                problems.append(f"({sub}) cites F5 items {ns}; the log has {sorted(numbers)}")
        if not (numbers.get(14, {}).get("red_before") and f5["evidence"].get("red_before_items_8_13")):
            problems.append("F5 items 8 to 14 record no red-before run")
        if f5.get("test_file") != "awbp/tests/test_fix_batch2_followups.py":
            problems.append("F5's test file is not test_fix_batch2_followups.py")
    # the code says what the item says
    aw = text(base / "awbp/awbp.py")
    ar_src = text(base / "awbp/adaptive_router.py")
    # Since the org-readiness round both routers read ONE list, the "security" vocabulary of
    # awbp/risk-signals.json (route.ps1 through Get-Vocabulary, adaptive_router through
    # eg_paths.risk_vocabularies), so the check is that both read that key and that it holds
    # the words the 0.6.9 fix added; there are no longer two copies to compare.
    route_src = text(base / "tools/route.ps1")
    signals = js(base / "awbp/risk-signals.json")
    security = set((signals.get("vocabularies") or {}).get("security") or [])
    code = {
        "8.1 one security vocabulary": ({"password", "login"} <= security
                                        and set((signals.get("consumers") or {}).get("security") or [])
                                        >= {"tools/route.ps1", "awbp/adaptive_router.py"}
                                        and 'Get-Vocabulary "security"' in route_src
                                        and "awbp/risk-signals.json" in route_src
                                        and '"security": "security"' in ar_src and "risk_vocabularies" in ar_src),
        "8.1 plural rule": '(?:s|es)?' in ar_src and '"ies"' in ar_src and "Other inflections are not claimed" in ar_src,
        "8.2 counts_as_oracle": '"counts_as_oracle"' in text(base / "awbp/oracle_plan.py"),
        "8.3 anchor root": ('ANCHOR_ENV = "AWBP_ANCHOR_DIR"' in text(base / "awbp/harness_checks.py")
                            and '".earned-green" / "anchors"' in text(base / "awbp/harness_checks.py")),
        "8.4 undeclared": 'UNDECLARED = "undeclared"' in text(base / "awbp/execution_strategy.py")
                          and "won nothing" in text(base / "awbp/execution_strategy.py"),
        "8.5 lock, claim, archive": all(s in aw for s in ['TASK_LOCK = "task.lock"', 'CLAIM = "task.claim"',
                                                           'ARCHIVE_DIR = "archive"', "os.O_EXCL", "git worktree add",
                                                           '"--archive-anyway"', '"--finish"',
                                                           'IDLE_ENV = "AWBP_TASK_IDLE_HOURS"', "DEFAULT_IDLE_HOURS = 4.0",
                                                           "CLAIM_STALE_AFTER = timedelta(minutes=10)"]),
        "8.6 automation off by default": ("blocked = [] if allow_automation else [UNMEASURED_SWITCHING]"
                                          in text(base / "awbp/resolve_capability_profile.py")
                                          and '"automation_allowed": False' in text(base / "awbp/prepare_context.py")),
    }
    for k, ok in code.items():
        if not ok:
            problems.append(f"code does not show: {k}")
    return {"tests": test_rows, "logs": logs, "red_before": red}


# ---------------------------------------------------------------- delta item (9), added by B3c
ITEM9_HEAD = "(9) ORGANISATION READINESS, CODE AND DOCUMENTS, NOT STABLE FILES"
# Each sub-item and the regression tests it must name (from the O1-O7, P1-P3, Q and Q2 logs and the
# README entries of 2026-09-28). A test named in the wrong sub-item, or not at all, fails the case.
# B3d (final re-verification) added what landed after B3c's snapshot: the R, K, S and R2 rounds, the
# lead's fixes from the README entry R-ROUND on, and the stranger-run fixes (README entry STRANGER
# RUNS DONE); (9.11) and (9.12) are new, the others gained tests where a change refines them.
ITEM9_TESTS = {
    "9.1": ["test_org_cli_runnable.py", "test_org_cli2_shells.py", "test_org_mcp_harness_access.py",
            "test_org_status_cli_forms.py", "test_org_harness_messages.py", "test_org_readme_mcp_example.py"],
    "9.2": ["test_org_cli_json.py", "test_org_strategy_cli_errors.py"],
    "9.3": ["test_org_harness_gate_change.py", "test_org_gate_weak_proof.py", "test_org_gate_manifest_wording.py",
            "test_org_evidence_shape_errors.py"],
    "9.4": ["test_org_harness_probe_test_hunks.py", "test_org_probe_test_only_message.py"],
    "9.5": ["test_org_pack_derived.py"],
    "9.6": ["test_org_platform_hooks.py", "test_org_platform_hook_failclosed.py"],
    "9.7": ["test_org_platform_tools.py", "test_org_platform_wslpath.py", "test_org_platform_r_small_fixes.py",
            "test_org_platform_r2_setup.py", "test_org_preflight_target.py"],
    "9.8": ["test_org_tests_runner.py", "test_org_platform_r2_hygiene.py"],
    "9.9": ["test_org_tests_portability.py", "test_mcp_capabilities.py", "test_org_mcp_posix.py", "test_org_cli2_shells.py"],
    "9.10": ["test_mcp_capabilities.py", "test_org_mcp_posix.py"],
    "9.11": ["test_org_knowledge_round.py", "test_knowledge.py"],
    "9.12": ["test_org_state_lives_in_live.py"],
}
ITEM9_LOGS = {"O1-cli.json", "O2-mcp.json", "O3-harness.json", "O4-routing.json", "O5-platform.json", "O6-tests.json",
              "O7-docs.json", "P1-platform.json", "P2-cli.json", "P3-tests.json", "Q-pack-derived.json",
              "Q2-capture-pin.json", "R-small-fixes.json", "K-card-workflow.json", "S-posix-mcp.json",
              "R2-setup-hygiene.json"}
ORG_READINESS = WORKSTREAM + "/artifacts/org-readiness"
ITEM9_STRANGER_LOGS = ["stranger-windows.json", "stranger-linux.json"]      # in ORG_READINESS (B3d)
ITEM9_DOCS = ["README.md", "START-HERE.md", "CAPABILITIES.md", "BENCHMARKS.md", "CONTRIBUTING.md", "Setup/"]


def suite_passes(r: dict | None) -> bool:
    """PASS on the payload copy: exit 0, no failure, some checks, and (run_all rows) status PASS, not SKIP."""
    return (bool(r) and r.get("exit") == 0 and r.get("failed") == 0 and bool(r.get("passed"))
            and r.get("status", "PASS") == "PASS")


def item9_facts(base: Path, d: str, dirp: Path, problems: list) -> dict:
    """Delta item (9): each sub-item names its regression tests, every test named exists and PASSES on
    the payload copy (a SKIP is not a pass here), every log named exists, and the code, the README and
    the logs show what the item states."""
    item = between(d, ITEM9_HEAD, " CLARIFICATIONS of older deltas")
    head8 = "(8) OWNER DECISIONS OF 2026-09-28 THAT LANDED IN CODE, NOT IN STABLE FILES"
    if not item or head8 not in d or d.index(ITEM9_HEAD) < d.index(head8):
        problems.append("item (9) missing, or not between (8) and the clarifications")
        return {}
    keys = list(ITEM9_TESTS)
    subs = {}
    for n, k in enumerate(keys):
        start = item.find(f"({k}) ")
        if start < 0:
            problems.append(f"item ({k}) missing")
            continue
        nxt = item.find(f"({keys[n + 1]}) ", start) if n + 1 < len(keys) else item.find("Documents:", start)
        subs[k] = item[start: nxt if nxt > start else len(item)]
    for k, want in ITEM9_TESTS.items():
        named = set(re.findall(r"awbp/tests/(test_\w+\.py)", subs.get(k, "")))
        if not set(want) <= named:
            problems.append(f"({k}) does not name {sorted(set(want) - named)}")
    tests = sorted(set(re.findall(r"awbp/tests/(test_\w+\.py)", item)))
    suites = js(dirp / "payload-awbp-suites.json")["results"]
    rows = {}
    for t in tests:
        r = suites.get(t)
        rows[t] = None if r is None else f"{r.get('status', 'exit ' + str(r.get('exit')))} {r.get('passed')}/{r.get('failed')}"
        if not (base / "awbp/tests" / t).is_file():
            problems.append(f"named test missing: awbp/tests/{t}")
        if not suite_passes(r):
            problems.append(f"named test does not pass on the payload copy: {t} {rows[t]}")
    logs = set(re.findall(r"\b([A-Z]\d?-[\w-]+\.json)", item))
    if logs != ITEM9_LOGS:
        problems.append(f"item (9) logs {sorted(logs)} != {sorted(ITEM9_LOGS)}")
    for name in sorted(logs):
        if not (base / DECISIONS / name).is_file():
            problems.append(f"named log missing: {DECISIONS}/{name}")
    # the stranger runs (B3d): named in the item, present, and each completed end to end
    for name in ITEM9_STRANGER_LOGS:
        p = base / ORG_READINESS / name
        if name not in item or "artifacts/org-readiness/" not in item:
            problems.append(f"item (9) does not name {ORG_READINESS}/{name}")
        elif not p.is_file():
            problems.append(f"named log missing: {ORG_READINESS}/{name}")
        elif js(p).get("completed") is not True:
            problems.append(f"{name} does not record a completed run")
    for phrase in ["NOT CLAIMED: any correctness lift", "Untested: pwsh on macOS and Linux",
                   "every test named here passes on the payload copy"]:
        if phrase not in item:
            problems.append(f"item (9) lacks: {phrase}")
    if "this payload does not carry them" not in d or "(9)" not in d[: d.index("(1) ONE SOURCE OF TRUTH")]:
        problems.append("the headline does not name (9) as carried by the repository, not by this payload")
    readme = text(base / WORKSTREAM / "README.md")
    for entry in ["ORG-READINESS CODE ROUND LANDED", "ROUND P COMPLETE", "Q-ROUND LANDED", "Q2 LANDED",
                  "test_org_status_cli_forms", "test_org_gate_weak_proof",
                  "eg_host_rules discovery read a host file hard-linked to one outside the roots",
                  # B3d: the entries after B3c's snapshot
                  "R-ROUND (`owner-decisions/R-small-fixes.json`", "test_org_strategy_cli_errors",
                  "test_org_probe_test_only_message", "CARD WORKFLOW BUILT", "S-ROUND LANDED", "R2 LANDED",
                  "STRANGER RUNS DONE", "test_org_state_lives_in_live", "test_org_gate_manifest_wording",
                  "test_org_evidence_shape_errors", "test_org_readme_mcp_example"]:
        if entry not in readme:
            problems.append(f"README of 2026-09-28 lacks: {entry}")
    # (9.7) states the rule R and R2 made: two gate checks are left out of core_ready, and stay blocking in the gate
    for phrase in ["except its wsl-isolation and knowledge-check checks", "the release gate keeps both blocking"]:
        if phrase not in subs.get("9.7", ""):
            problems.append(f"(9.7) lacks: {phrase}")
    # (9.3) awbp check reads evidence.json only in its symbol sweep, which returns nothing when no Python symbol
    # changed (coordinator's finding on B3d's first text): the clause must say so, and the code must still order it so
    sweep = function_source(text(base / "awbp/harness_checks.py"), "_check_symbol_sweep")
    no_symbols = re.search(r"if not symbols:\s*\n\s*return \[\]", sweep)
    if not (no_symbols and "if evidence_problems:" in sweep and no_symbols.start() < sweep.index("if evidence_problems:")):
        problems.append("code does not show: 9.3 the symbol sweep returns nothing before it reads evidence problems")
    if ("when the change touches a Python symbol awbp check's symbol sweep fails" not in subs.get("9.3", "")
            or "turns awbp check red" in subs.get("9.3", "")):
        problems.append("(9.3) does not limit awbp check's evidence.json failure to a change that touches a Python symbol")
    # (9.3) the owner decision's numbers are the README's
    m = re.search(r"(\d+) of (\d+) corpus states PASS -> FAIL; owner: keep it", readme)
    if not m or f"{m.group(1)} of {m.group(2)} corpus states went from PASS to FAIL and the owner kept it" not in subs.get("9.3", ""):
        problems.append(f"(9.3) corpus numbers: README {m.groups() if m else None}")
    # (9.2) the exit-code table is awbp.py's
    aw = text(base / "awbp/awbp.py")
    mt = re.search(r"(?m)^EXIT_OK, EXIT_RED, EXIT_USAGE, EXIT_REFUSED, EXIT_INTEGRITY, EXIT_STOPPED = ([\d, ]+)$", aw)
    table = ("(" + ", ".join(f"{c.strip()} {w}" for c, w in zip(mt.group(1).split(","), ["ok", "red", "usage", "refused",
                                                                                       "integrity", "stopped"])) + ")") if mt else None
    # documents named exist and are O7's
    o7 = js(base / DECISIONS / "O7-docs.json") if (base / DECISIONS / "O7-docs.json").is_file() else {"changes": []}
    o7_files = [c.get("file", "") for c in o7.get("changes", [])]
    for doc in ITEM9_DOCS:
        if doc not in item or not (base / doc).exists() or not any(f.startswith(doc) for f in o7_files):
            problems.append(f"document {doc}: not named, missing, or not in O7-docs.json")
    # (9.11) and Documents (B3d): Knowledge/AUTHORING.md is K's new file
    k_log = js(base / DECISIONS / "K-card-workflow.json") if (base / DECISIONS / "K-card-workflow.json").is_file() else {}
    if ("Knowledge/AUTHORING.md is new" not in item or not (base / "Knowledge/AUTHORING.md").is_file()
            or "Knowledge/AUTHORING.md (new)" not in (k_log.get("built") or {})):
        problems.append("document Knowledge/AUTHORING.md: not named as new, missing, or not built by K-card-workflow.json")
    mcp, gate, hc = text(base / "awbp/mcp_server.py"), text(base / "awbp/pre_submit_gate.py"), text(base / "awbp/harness_checks.py")
    caps, pc, ra = text(base / "awbp/mcp_capabilities.py"), text(base / "awbp/prepare_context.py"), text(base / "awbp/tests/run_all.py")
    settings, setup = text(base / ".claude/settings.json"), text(base / "Setup/bootstrap/setup.ps1")
    gate_ps, init_ps = text(base / "tools/release-gate.ps1"), text(base / "tools/init.ps1")
    preflight, route = text(base / "tools/preflight.ps1"), text(base / "tools/route.ps1")
    kn, tmc = text(base / "awbp/knowledge.py"), text(base / "awbp/tests/test_mcp_capabilities.py")
    code = {
        "9.1 eg_status cli and cli_powershell": ('"cli_powershell": _S' in mcp and '"cli", "cli_powershell"' in mcp
                                                 and "def cli_command_powershell(" in text(base / "awbp/eg_paths.py")),
        "9.2 exit-code table": table is not None and table in subs.get("9.2", ""),
        "9.3 unproven fails, weak named": ("UNPROVEN = (" in gate and '"id": "requirement-proof-weak"' in gate
                                           and '"weak": []' in gate),
        "9.4 test hunks are check additions": '"substantive": substantive and not check_addition' in hc,
        "9.5 pins, corpus and capture pinned": ("def capture_command_files(" in hc and "def _pin_derived_inputs(" in pc
                                                and "tampering" in hc),
        "9.6 one fail-closed launcher": (all((base / p).is_file() for p in ["Claude/hooks/run-hook.sh", "Claude/hooks/run-hook.cmd",
                                                                          "Codex/templates/run-hook.sh", "Codex/templates/run-hook.cmd"])
                                         and "trap" in settings and "exit 2" in settings),
        "9.7 optional capabilities": "optional_failed" in setup and "core_ready" in setup,
        "9.8 one runner": ((base / "awbp/tests/conftest.py").is_file()
                           and "awbp/tests/run_all.py" in text(base / "tools/release-gate.ps1")),
        "9.9 portability options": '"--portability-copy"' in ra and '"--hide-pytest"' in ra,
        "9.10 discovery skips hard links": 'reason = "a hard link"' in caps and "not read)" in caps,
        # B3d: the clauses and sub-items added after B3c's snapshot
        "9.1 derive keeps {python} quoted; README stdio script": (
            "keep {{python}} in double quotes" in text(base / "awbp/oracle_plan.py")
            and "#### Try the server without a host" in text(base / "README.md")),
        "9.2 a bad strategy declaration is exit 2": ("A bad declaration is a usage error (exit 2" in text(base / "awbp/execution_strategy.py")
                                                     and "raise SystemExit(2)" in text(base / "awbp/execution_strategy.py")),
        "9.3 proven_by_gate and the evidence shape check": ('coverage["proven_by_gate"] = proven' in gate
                                                            and "def evidence_shape_problems(" in hc and '"evidence-json"' in gate),
        "9.4 a test-only change reported as that": "counted as check additions, and no product code." in aw,
        "9.7 core rows leave out wsl-isolation and knowledge-check, the gate keeps both": (
            "$_.id -notin @('wsl-isolation', 'knowledge-check')" in setup and "Add-OptionalFailure 'codex-install'" in setup
            and "Run-JsonTest 'wsl-isolation'" in gate_ps and "id='knowledge-check'" in gate_ps),
        "9.7 init reads an empty file; preflight relative target and provider field; route any case": (
            "function Read-TextOrEmpty(" in init_ps and "[char]92, [char]47" in preflight and "has no expires_at field" in preflight
            and "$ForceMode.ToLowerInvariant()" in route),
        "9.8 checkout top-level guard in run_all and the gate": ('CHECKOUT_ROW = "checkout top level"' in ra
                                                                 and "id='checkout-unchanged'" in gate_ps
                                                                 and "PSModuleAnalysisCachePath" in ra
                                                                 and "function Protect-EGModuleAnalysisCache" in text(base / "tools/_python.ps1")),
        "9.9 PowerShell-backed MCP checks SKIP without PowerShell": ("def powershell_missing(" in tmc
                                                                     and 'print(f"SKIP: {reason}")' in tmc),
        "9.10 the temp folder redacted as <temp>": "def _temp_folders(" in caps and '"<temp>"' in caps,
        "9.11 knowledge round and ack of a new claim": ('sub.add_parser("round"' in kn and "has no section_hash yet" in kn
                                                        and (base / "Knowledge/AUTHORING.md").is_file()
                                                        and "## Independent re-audit" in text(base / "Knowledge/AUTHORING.md")),
        "9.12 state for the live task": "def record_state_current(" in aw and "Touches only state.json" in aw,
    }
    for k, ok in code.items():
        if not ok:
            problems.append(f"code does not show: {k}")
    return {"tests": rows, "logs": sorted(logs), "exit_table": table}


def clarification_facts(base: Path, d: str, problems: list) -> None:
    """(g), (h), (i) in the delta describe the old Stable text and the code correctly."""
    g = between(d, "(g) CHECK KINDS.", "(h) ONE VERDICT TOKEN.")
    h = between(d, "(h) ONE VERDICT TOKEN.", "(i) DESIGN REFERENCES")
    i = between(d, "(i) DESIGN REFERENCES", "NOT CLAIMED:")
    if not (g and h and i) or d.index("(f) silent_defect_rate") > d.index("(g) CHECK KINDS."):
        problems.append("clarifications (g) to (i) missing or not after (f)")
        return
    kinds = run_suite_kinds(base)
    old = [k for k, _ in check_kind_bullets(text(base / "Core/knowledge-modules/verification-loop.md"))]
    words = {5: "five", 7: "seven"}
    listed = re.search(r"listed (\w+) check kinds, ([\w, -]+?), while", g)
    if not listed or words.get(len(old)) != listed.group(1) or [x.strip() for x in re.split(r",| and ", listed.group(2)) if x.strip()] != old:
        problems.append(f"(g) old list: module lists {old}")
    if f"runs {words.get(len(kinds), len(kinds))}" not in g or sorted(set(kinds) - set(old)) != ["derived", "e2e"]:
        problems.append(f"(g) run_suite kinds {kinds}")
    if not ("NOT APPLICABLE" in text(base / "Core/runtime.md") and "`NOT_APPLICABLE`" in text(base / "Core/knowledge-modules/verification-evidence.md")
            and "`not_applicable` requires a reason" in text(base / "Core/knowledge-modules/objective-integrity.md")):
        problems.append("(h) the three spellings are not where it says")
    for need in ["PASS, FAIL, BLOCKED or NOT_APPLICABLE", "tools/objective-check.ps1", "empty notes", "empty reason",
                 "awbp/pre_submit_gate.py"]:
        if need not in h:
            problems.append(f"(h) lacks {need}")
    wl = text(base / "Core/policies/workstream-logging.md")
    if not ("design references) kept WITH the log" in wl and "they belong with the tool or component that consumes them, not in the workstream log" in wl):
        problems.append("(i) the contradiction is not in the live policy as described")
    if "#17 link where it informs a decision" not in text(base / WORKSTREAM / "README.md") or "#17" not in i:
        problems.append("(i) owner decision #17 is not recorded as described")


def delta_facts(base: Path, new: dict, dirp: Path) -> None:
    d = new["release_0_7_0_delta"]
    m = js(base / "Runtime/stable/manifest.json")
    problems = []
    # every owner decision and clarification is present
    for marker in ["#7", "#16", "#18", "#35", "#36", "#40", "#43", "(a) PATHS", "(b) PROVENANCE LADDER",
                   "(c) LOOP FLOOR", "(d) INSTRUMENT-DEFECT COUNTS", "(e) ENVELOPE NUMBER", "(f) silent_defect_rate",
                   "REQ-EVAL-003", "NOT CLAIMED", "NOT SHOWN", "#41", "#42", "#17",
                   "(8) OWNER DECISIONS OF 2026-09-28 THAT LANDED IN CODE, NOT IN STABLE FILES", "(g) CHECK KINDS",
                   "(h) ONE VERDICT TOKEN", "(i) DESIGN REFERENCES", "NINE CLARIFICATIONS", "NO NEW STABLE MECHANISM"]:
        if marker not in d:
            problems.append(f"missing {marker}")
    if "NO NEW MECHANISM" in d or "SIX CLARIFICATIONS" in d:
        problems.append("the headline still says NO NEW MECHANISM or SIX CLARIFICATIONS")
    b3b = item8_facts(base, d, dirp, problems)
    MEASURED["item9"] = item9_facts(base, d, dirp, problems)
    clarification_facts(base, d, problems)
    # VERIFIED: the suite and Evals numbers are the battery's (run_all rows: green = PASS or SKIP,
    # and the SKIP rows, each with its stated reason, are counted in the sentence too)
    bp = js(dirp / "payload-awbp-suites.json")
    mv = re.search(r"\((\d+) of (\d+) green(?: through awbp/tests/run_all\.py)?, ([\d,]+) checks"
                   r"(?:, (\w+) suites? skipping a part with a stated reason)?\)", d)
    skips = sorted(k for k, v in bp["results"].items() if v.get("status") == "SKIP")
    words = {"no": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
    stated = 0 if not mv or not mv.group(4) else (int(mv.group(4)) if mv.group(4).isdigit() else words.get(mv.group(4), -1))
    if not mv or (int(mv.group(1)), int(mv.group(2)), int(mv.group(3).replace(",", ""))) != (len(bp["green"]), bp["suites"], bp["checks_passed"]):
        problems.append(f"VERIFIED suites: delta {mv.groups() if mv else None}, battery {len(bp['green'])}/{bp['suites']}, {bp['checks_passed']} checks")
    if stated != len(skips):
        problems.append(f"VERIFIED suites: delta states {stated} skipping, battery has {len(skips)} SKIP rows {skips}")
    labels = [("Evals routing", "run-evals"), ("model routing", "run-model-routing"), ("runtime controls", "test-runtime-controls"),
              ("security hooks", "test-security-hooks"), ("platform portability", "check-platform-portability")]
    for label, name in labels:
        r = js(dirp / f"payload-{name}.json")
        if f"{label} {r['passed']} of {r['passed'] + r['failed']}" not in d:
            problems.append(f"VERIFIED {label}: battery {r['passed']} of {r['passed'] + r['failed']}")
    MEASURED["item8"] = b3b
    if any(ord(ch) > 127 for ch in d):
        problems.append("non-ASCII in delta")
    # (a) paths: every awbp path named exists; the tools/adaptive names are the ones the older deltas use
    for p in re.findall(r"awbp/[\w./]+\.(?:py|json)", d):
        if not (base / p).exists():
            problems.append(f"named path missing: {p}")
    for old in ["tools/adaptive/{diff_oracle.py,oracle_cli.py}", "tools/adaptive/tests/test_independence_and_calibration.py"]:
        if old not in d or not any(old in v for v in m.values() if isinstance(v, str)):
            problems.append(f"old path not quoted from an older delta: {old}")
    # (b) ladder equals the code
    src = text(base / "awbp/coverage_manifest.py")
    rank = ast.literal_eval(re.search(r"PROVENANCE_RANK = (\{.*?\n\})", src, re.S).group(1))
    # oracle_plan kept its own RANK dict until the org-readiness round (O3), which made it an import of
    # coverage_manifest.PROVENANCE_RANK: then the two are one ladder by construction.
    op = text(base / "awbp/oracle_plan.py")
    own = re.search(r"^RANK = (\{.*?\})", op, re.S | re.M)
    plan = (ast.literal_eval(own.group(1)) if own
            else rank if re.search(r"(?m)^from coverage_manifest import PROVENANCE_RANK as RANK\s*$", op) else None)
    ladder = re.search(r"encode it: (.*?); the independence floor is 3", d).group(1)
    stated = {}
    for part in ladder.split("; "):
        r, names = part.split(" ", 1)
        for n in names.split(", "):
            stated[n.strip()] = int(r)
    if stated != rank or rank != plan:
        problems.append(f"ladder {stated} != PROVENANCE_RANK {rank} / RANK {plan}")
    if "INDEPENDENCE_FLOOR = 3" not in src:
        problems.append("independence floor is not 3 in coverage_manifest.py")
    if "model-review=0" not in m["release_0_6_3_delta"] or "host/relation/acceptance (3)" not in m["release_0_6_4_delta"]:
        problems.append("the ladder wordings the clarification corrects are not where it says")
    # (c) loop floor numbers
    fam3 = js(base / "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/portal-family3-observed.json")["results"]
    if not (fam3["vanilla-configured"]["trials"] == [29, 71, 29] and fam3["oracle-loop"]["trials"] == [71, 86, 57]
            and fam3["bare-vanilla-canary"] == 57 and "29, 71 and 29" in d and "71, 86 and 57" in d
            and "configured 29/29 vs bare 57 here" in m["release_0_6_2_delta"]):
        problems.append("loop-floor numbers do not match portal-family3-observed.json")
    # (d) counts quoted from the older deltas and BENCHMARKS.md
    bench = text(base / "BENCHMARKS.md")
    if not ("five instrument defects in one day" in m["release_0_6_3_delta"] and "THIRTEEN" in m["release_0_6_4_delta"]
            and "five defects found in instruments during this release" in m["release_0_6_5_delta"]
            and "Eight defects surfaced" in m["release_0_6_6_delta"] and "RUNNING TALLY: 28" in m["release_0_6_6_delta"]
            and "instrument defect #30" in bench and "2026-07-20/21" in text(base / "Research/candidate-packages/2026-07-21-family4-instrument-lessons/proposed-changes.md")):
        problems.append("instrument-defect counts are not what the older deltas and BENCHMARKS.md say")
    # (e) envelope numbers
    env = js(base / "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json")["arms"]
    if not (env["standard-loop"]["silent_defect_rate_per_trial"] == [0.0, 0.0, 0.0]
            and env["vanilla"]["silent_defect_rate_per_trial"] == [0.25, 0.25, 0.25]
            and env["vanilla-loop"]["silent_defect_rate_per_trial"] == [0.125, 0.0, 0.0]
            and "silent_defect_rate 0.0 vs 0.25" in m["notes"] and "11/11" in m["notes"]):
        problems.append("envelope numbers do not match the v4-lean evidence file or the notes")
    runs = js(base / "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json")["runs"]
    if not all(r["run_id"].startswith("20260716") for r in runs):
        problems.append("envelope campaign date is not 2026-07-16")
    # (f) definition matches the evidence rule and the demo's computation
    rule = js(base / "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/silent-defect-rate-loop-campaign-medi-ny-v4-lean.json")["rule"]
    if "own evidence said done" not in rule or "len(broken) / total" not in text(base / "awbp/demo.py"):
        problems.append("silent_defect_rate definition sources moved")
    # (7) strategy benchmark numbers equal BENCHMARKS.md's table
    sect = section(bench, "The execution-strategy benchmark (first half)")
    rows = {}
    for line in sect.splitlines():
        cells = [c.strip().replace("**", "") for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[0] in ("frontier solo", "cheap solo", "cheap + reviewer", "cheap + reviewer + council"):
            rows[cells[0]] = cells[1:]
    want = {"frontier solo": "Frontier solo 18.7, 4.3 (2.3), 14, 1.0x", "cheap solo": "Cheap solo 9.3, 0.0 (0.0), 84, 1.0x",
            "cheap + reviewer": "Cheap + reviewer 6.0, 6.3 (3.3), 71, 2.8x",
            "cheap + reviewer + council": "Cheap + reviewer + council 13.7, 2.0 (0.7), 74, 3.5x"}
    for arm, phrase in want.items():
        if arm not in rows or phrase not in d or ", ".join(rows[arm]) != phrase.split(" ", len(arm.split(" ")))[-1]:
            problems.append(f"strategy arm {arm}: table {rows.get(arm)} vs delta '{phrase}'")
    for quote in ["three were falsified", "the proposal picked the reviewer arm", "seventeen", "remains pre-registered and unrun",
                  "instrument defect #30", "in-session subagents"]:
        if quote not in sect:
            problems.append(f"BENCHMARKS.md section lacks: {quote}")
    # (4) MCP mapping equals the server's tool list
    sys.path.insert(0, str(base / "awbp"))
    try:
        import mcp_server  # noqa: E402
        names = [t["name"] for t in mcp_server.TOOLS]
    finally:
        sys.path.pop(0)
    v1 = re.search(r"Five READ-ONLY tools - ([a-z_, ]+) - and", m["release_0_6_6_delta"]).group(1).replace(" and ", ", ").split(", ")
    for old in v1:
        if f"{old} -> eg_{old}" not in d or f"eg_{old}" not in names or old in names:
            problems.append(f"MCP mapping {old}: not eg_{old} in the server")
    if f"lists {len(names)} tools" not in d or not all(n.startswith("eg_") for n in names):
        problems.append(f"MCP tool count: server lists {len(names)}")
    if f"lists {len(names)} eg_ tools" not in d:
        problems.append(f"VERIFIED MCP count: server lists {len(names)}")
    item8 = MEASURED.get("item8") or {}
    case("EV-DELTA-FACTS", not problems, "every number and name in release_0_7_0_delta checked against its source: "
         "older deltas, BENCHMARKS.md's execution-strategy table (4 arms), portal-family3-observed.json, "
         "silent-defect-rate-loop-campaign-medi-ny-v4-lean.json (2026-07-16), coverage_manifest.PROVENANCE_RANK and "
         f"oracle_plan.RANK, the MCP server's {len(names)} tools and the 5 v1 names of release_0_6_6_delta; "
         f"item (8): {len(item8.get('tests', {}))} named tests present and green on the payload copy "
         f"({', '.join(f'{k} {v}' for k, v in (item8.get('tests') or {}).items())}), {len(item8.get('logs', []))} named "
         f"logs present ({', '.join(item8.get('logs', []))}) each with a red-before run, the README entry RELEASE 0.6.9 "
         "PROMOTED, the F5 items cited, and the code facts it states (one security vocabulary, the plural rule, "
         "counts_as_oracle, the anchor root, undeclared, task.lock/task.claim/archive/O_EXCL/10 minutes/4 hours, "
         "automation off by default); item (9): "
         f"{len((MEASURED.get('item9') or {}).get('tests', {}))} named tests present and PASS (not SKIP) on the payload copy "
         f"({', '.join(f'{k} {v}' for k, v in ((MEASURED.get('item9') or {}).get('tests') or {}).items())}), each in its "
         f"sub-item, {len((MEASURED.get('item9') or {}).get('logs', []))} named logs present and the "
         f"{len(ITEM9_STRANGER_LOGS)} stranger runs completed, the README entries of "
         "2026-09-28, the owner decision's 12 of 42 corpus states, the exit-code table "
         f"{(MEASURED.get('item9') or {}).get('exit_table')} from awbp.py, the documents O7 changed and K's "
         "Knowledge/AUTHORING.md, (9.7)'s two gate checks left out of core_ready, and the code "
         "facts (eg_status cli_powershell, UNPROVEN and requirement-proof-weak, check_addition, capture_command_files "
         "and _pin_derived_inputs, the fail-closed launchers, optional_failed, run_all.py in the release gate, "
         "--portability-copy and --hide-pytest, discovery skipping a hard link; since B3c: the quoted {python} in the "
         "derive command and README's stdio script, the strategy usage error, proven_by_gate and the evidence shape "
         "check, the test-only probe line, setup's core rows and codex-install, init's empty-file read, preflight's "
         "relative target and provider field, route's -ForceMode case, the checkout top-level guards, the PowerShell "
         "SKIP of test_mcp_capabilities, the <temp> redaction, knowledge round and ack, the live-task state answer); "
         "(g) to (i): the old lists and spellings as the live files have them, "
         "run_suite's kinds, owner decision #17 in the workstream log; VERIFIED and AFTER PROMOTION numbers equal the "
         "battery and the cases" + (f"; problems: {problems}" if problems else ""))


def split_managed(md: str) -> tuple[str, str]:
    if BEGIN in md:
        a, rest = md.split(BEGIN, 1)
        block, b = rest.split(END, 1)
        return a + b, BEGIN + block + END
    return md, ""


def check_pointers(base: Path, payload: Path) -> None:
    problems, notes = [], []
    step_words = ["preflight", "doctor", "setup.ps1", "-Mode benchmark", "objective-check", "workstreams/current.json",
                  "route.ps1", "fingerprint"]
    for rel in ENTRY_FILES:
        own, managed = split_managed(text(payload / rel))
        lines = [ln for ln in own.splitlines() if ln.strip() and not ln.startswith("# ")]
        if len(lines) > 2:
            problems.append(f"{rel}: {len(lines)} content lines outside the managed block")
        if any(re.match(r"\s*\d+[.)]\s", ln) for ln in lines):
            problems.append(f"{rel}: numbered steps")
        found = [w for w in step_words if w.lower() in own.lower()]
        if found:
            problems.append(f"{rel}: restates steps ({found})")
        if "Core/runtime.md" not in own or "Startup" not in own:
            problems.append(f"{rel}: does not point at Core/runtime.md > Startup")
        notes.append(f"{rel}: {len(lines)} lines" + (" + the tools/init.ps1 block" if managed else ""))
    claude = text(payload / "CLAUDE.md")
    if not re.search(r"(?m)^\s*@AGENTS\.md\s*$", claude) or "@Claude/BOOTSTRAP.md" not in claude:
        problems.append("CLAUDE.md lost an import Claude Code needs")
    case("EV-POINTERS", not problems, "AGENTS.md, CLAUDE.md and both bootstraps: at most two content lines outside the "
         "tools/init.ps1 managed block, no numbered steps, none of " + ", ".join(step_words) + ", each points at "
         "Core/runtime.md > Startup; CLAUDE.md keeps @AGENTS.md on its own line and @Claude/BOOTSTRAP.md; "
         + "; ".join(notes) + (f"; problems: {problems}" if problems else ""))

    # every instruction the old entry files carried survives in Core's Startup
    startup = section(text(payload / "Core/runtime.md"), "Startup")
    concepts = {
        "read the manifest (AGENTS 1)": "Runtime/stable/manifest.json",
        "read Core (AGENTS 2, bootstraps 1)": "this file",
        "platform bootstrap via platform_adapters (AGENTS, managed block)": "platform_adapters",
        "manifest read once, not re-read (bootstraps 1 vs AGENTS 1)": "each once",
        "preflight -Mode core -TargetRepo (bootstraps 3)": "tools/preflight.ps1 -Mode core -TargetRepo <current-repo>",
        "run it yourself, do not ask the user to repeat setup (bootstraps 3)": "do not ask the user to repeat setup",
        "workstreams/current.json when continuing (bootstraps 3)": "workstreams/current.json",
        "doctor for diagnosis (AGENTS 6, bootstraps 6, old Core)": "tools/doctor.ps1",
        "objective check (AGENTS 6, old Core)": "tools/objective-check.ps1",
        "Context Pack from tools/route.ps1, selected modules only (AGENTS 4, bootstraps 4)": "Context Pack with `tools/route.ps1`",
        "task fingerprint (bootstraps 4)": "fingerprint",
        "preflight -Mode benchmark before provider runs (bootstraps 5)": "tools/preflight.ps1 -Mode benchmark",
        "setup.ps1 only on setup_required (bootstraps 5)": "setup_required",
        "reboot/new session needs no reinstall (bootstraps 5)": "no reinstall or login",
        "long OPERATING_CONTRACT.md and Shared/ are reference (AGENTS, bootstraps 7)": "OPERATING_CONTRACT.md",
        "research writes candidates only (AGENTS)": "research writes candidate packages only",
        "follow the repository's own commands (old Core)": "repository's commands and conventions",
    }
    missing = [k for k, v in concepts.items() if v not in startup]
    elsewhere = {"instruction precedence (AGENTS 3, bootstraps 2)": ("Core/runtime.md", "Honor instruction precedence"),
                 "objective IDs and evidence (AGENTS 5)": ("Core/runtime.md", "per-task requirement ledger"),
                 "platform mechanisms only when installed (bootstraps 7)": ("Claude/BOOTSTRAP.md", "installed version confirms")}
    missing += [k for k, (f, s) in elsewhere.items() if s not in text(payload / f)]
    old_core = section(text(base / "Core/runtime.md"), "Startup")
    case("EV-STARTUP-SINGLE-SOURCE", not missing and "doctor" in old_core,
         f"all {len(concepts) + len(elsewhere)} instructions the old AGENTS.md, bootstraps and Core Startup carried are "
         "present once: in Core/runtime.md > Startup, rule 1 or Completion, or (the platform note) in each bootstrap"
         + (f"; missing: {missing}" if missing else ""))


def check_chain(payload: Path, label: str) -> None:
    m = js(payload / "Runtime/stable/manifest.json")
    problems = []
    for rel in [m["core"], *m["platform_adapters"].values(), m["router_catalog"], m["adaptive_modes"], m["adaptive_router_catalog"], m["objective"]]:
        if not (payload / rel).exists():
            problems.append(f"missing {rel}")
    startup = section(text(payload / m["core"]), "Startup")
    for need in ["Runtime/stable/manifest.json", "platform_adapters", "tools/route.ps1"]:
        if need not in startup:
            problems.append(f"Core Startup lacks {need}")
    for rel in m["platform_adapters"].values():
        if "Core/runtime.md" not in text(payload / rel):
            problems.append(f"{rel} does not lead back to Core")
    code, out, err = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          str(payload / "tools/preflight.ps1"), "-Mode", "core", "-TargetRepo", str(payload), "-Json", "-NoWrite"],
                         payload, label, timeout=300)
    try:
        pf = json.loads(out)
        sr = next(c for c in pf["checks"] if c["id"] == "stable-runtime")
        pf_ok = sr["status"] == "PASS" and f"release={REL}" in sr["message"]
        pf_note = f"preflight stable-runtime {sr['status']}: {sr['message']}"
    except (ValueError, StopIteration, KeyError):
        pf_ok, pf_note = False, f"preflight output unreadable (exit {code}): {err[-300:]}"
    code, out, err = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(payload / "tools/route.ps1"),
                          "-Task", "Add a retry policy with backoff to the poller", "-Repo", str(payload), "-NoWrite"], payload, label)
    try:
        rt_ok = json.loads(out)["core"] == "Core/runtime.md"
    except ValueError:
        rt_ok = False
    case("EV-CHAIN", not problems and pf_ok and rt_ok, "payload copy: every manifest target exists; Core Startup names the "
         "manifest, platform_adapters and tools/route.ps1; both bootstraps lead back to Core/runtime.md; " + pf_note +
         f"; tools/route.ps1 returns a Context Pack whose core is Core/runtime.md: {rt_ok}" + (f"; problems: {problems}" if problems else ""))


def check_init_idempotent(payload: Path) -> None:
    before = {f: sha(payload / f) for f in ("AGENTS.md", "CLAUDE.md")}
    code, out, err = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(payload / "tools/init.ps1"),
                          "-TargetRepo", str(payload)], payload, "payload")
    after = {f: sha(payload / f) for f in ("AGENTS.md", "CLAUDE.md")}
    live_payload = {f: sha(PAYLOAD_DIR / f) for f in ("AGENTS.md", "CLAUDE.md")}
    case("EV-INIT-IDEMPOTENT", code == 0 and before == after == live_payload,
         f"tools/init.ps1 -TargetRepo <payload copy> (what setup.ps1 runs) exit {code}; AGENTS.md and CLAUDE.md unchanged "
         f"by it: {before == after}; still equal to the payload: {after == live_payload}. A promoted AGENTS.md is not "
         "re-stamped by the next setup, and CLAUDE.md gets no second block because it imports @AGENTS.md")


def check_objective_scope(base: Path, payload: Path) -> None:
    rt, oi, ag = text(payload / "Core/runtime.md"), text(payload / "Core/knowledge-modules/objective-integrity.md"), text(payload / "AGENTS.md")
    comp = section(rt, "Completion")
    ok = all([
        "per-task requirement ledger" in comp and "applies only where a repository has one" in comp,
        "per-task requirement ledger applies to every substantive task" in oi and "applies only in a repository that has one" in oi,
        "per-task requirement ledger" in ag and "applies only where a repository has one" in ag,
        "Preserve all applicable objective requirement IDs" not in ag,
        "not applicable" not in comp,
        "Preserve all applicable objective requirement IDs" in text(base / "AGENTS.md"),
    ])
    case("EV-OBJECTIVE-SCOPE", ok, "Core/runtime.md > Completion, objective-integrity.md and the AGENTS.md pointer all say: "
         "repository-level objective ledger only where a repository has one; a per-task requirement ledger everywhere; "
         "the unconditional AGENTS.md step 5 and Completion's 'not applicable' are gone")


def check_loop_scope(base: Path, payload: Path) -> None:
    m = js(base / "Runtime/stable/manifest.json")
    d62 = m["release_0_6_2_delta"]
    facts = ["88.7 vs 33.3", "71.3 vs 43.0", "vextrum-era-v3-gen4", "portal-insights-era-v1"]
    recorded = (all(x in d62 for x in ["88.7 vs 33.3", "71.3", "43.0", "vextrum-era-v3-gen4", "portal-insights-era-v1"])
                and "(88.7 vs 33.3, 71.3 vs 43.0)" in m["release_0_6_3_delta"])
    vl, lc = text(payload / "Core/knowledge-modules/verification-loop.md"), text(payload / "Core/knowledge-modules/loop-control.md")
    ok = (recorded and all(f in vl for f in facts) and "Release 0.6.0 retracted" in vl
          and "Release 0.6.0 retracted" in lc and "0.6.2" in lc and "not a correctness claim" in lc
          and "RETRACTION" not in text(base / "Core/knowledge-modules/verification-loop.md").upper())
    case("EV-RETRACTION-SCOPE", ok, "verification-loop.md and loop-control.md state the 0.6.0 retraction and the 0.6.2 "
         f"exception; the families and numbers ({', '.join(facts)}) are the ones release_0_6_2_delta records (pairs as "
         "release_0_6_3_delta quotes them)")


def check_weakening(payload: Path) -> None:
    rt, vl = text(payload / "Core/runtime.md"), text(payload / "Core/knowledge-modules/verification-loop.md")
    rule10 = next(ln for ln in rt.splitlines() if ln.startswith("10. "))
    parts = ["is not weakening a test when all three hold", "named in the report", "owner or requester approved it",
             "independent source", "never from the new code's own output", "Do not weaken tests"]
    ok = all(p in rule10 for p in parts) and "(`Core/runtime.md` rule 10)" in vl and "never widen the expectations yourself" in vl
    case("EV-WEAKENING-RULE", ok, "Core/runtime.md rule 10 keeps 'Do not weaken tests' and defines the one legitimate "
         "expected-output update (named, approved, independently sourced, never the new code's own output); the "
         "differential check in verification-loop.md keeps 'never widen the expectations yourself' and points to rule 10")


def check_kinds(base: Path, payload: Path) -> None:
    """(g) verification-loop.md lists exactly the kinds run_suite dispatches, and each new bullet says what the
    code does."""
    problems = []
    kinds = run_suite_kinds(base)
    src = text(base / "awbp/harness_checks.py")
    bullets = check_kind_bullets(text(payload / "Core/knowledge-modules/verification-loop.md"))
    names = [k for k, _ in bullets]
    if sorted(names) != sorted(kinds) or len(names) != len(set(names)):
        problems.append(f"module lists {names}, run_suite dispatches {kinds}")
    if names[-3:] != ["finding", "e2e", "derived"]:
        problems.append(f"e2e and derived are not the two bullets after finding: {names}")
    old = dict(check_kind_bullets(text(base / "Core/knowledge-modules/verification-loop.md")))
    for k in ("acceptance", "symbol-sweep", "property", "finding"):
        if dict(bullets).get(k) != old.get(k):
            problems.append(f"the {k} bullet changed")
    e2e, derived = dict(bullets).get("e2e", ""), dict(bullets).get("derived", "")
    fe, fd = function_source(src, "_check_e2e"), function_source(src, "_check_derived")
    rs = function_source(src, "run_suite")
    oc = text(base / "awbp/oracle_cli.py")
    vf = function_source(src, "_verify_check_files")
    # each clause: (the code shows it, the bullet says it)
    clauses = {
        "e2e starts the app (`start`)": ('check.get("start")' in fe and "subprocess.Popen" in fe, "starts the app (`start`)" in e2e),
        "e2e waits for its `ready_url`": ('check.get("ready_url")' in fe and "_wait_until_ready(" in fe, "waits for its `ready_url`" in e2e),
        # harness_checks' own runner is `run` since the org-readiness round (O3 made `_run` public), so
        # either name counts; subprocess.run and other attribute calls do not.
        "e2e runs the `command` that drives it": ('check.get("command")' in fe and re.search(r"(?<![\w.])_?run\(command\b", fe) is not None,
                                                  "runs the `command` that drives it" in e2e),
        "e2e always tears it down": (re.search(r"finally:\s*\n\s*_terminate\(process\)", fe) is not None, "always tears it down" in e2e),
        "e2e command must run without a model": ("The command must run WITHOUT a model" in fe, "the command must run without a model" in e2e),
        "derived self-describing pins oracle_cli writes": (
            'pins.get("capture_command")' in fd and "SELF-DESCRIBING" in oc and oc.count('"capture_command": args.capture') == 2,
            "mechanically derived predicates, such as the self-describing pins `oracle_cli` writes" in derived),
        "derived sha-pinned through the check's files list": (
            "_verify_check_files(check, workspace)" in rs and rs.index("_verify_check_files(") < rs.index('kind == "derived"')
            and 'check.get("files"' in vf and "sha256" in vf, "sha-pinned through the check's `files` list" in derived),
        "derived zero authoring calls": ("Zero provider calls anywhere in this file." in oc, "with zero authoring calls" in derived),
    }
    for k, (code_ok, text_ok) in clauses.items():
        if not code_ok:
            problems.append(f"code no longer shows: {k}")
        if not text_ok:
            problems.append(f"bullet does not say: {k}")
    case("EV-CHECK-KINDS", not problems, f"clarification (g): verification-loop.md lists {len(names)} check kinds "
         f"({', '.join(names)}), exactly the {len(kinds)} that run_suite in awbp/harness_checks.py dispatches, with e2e "
         "and derived after finding and the other bullets unchanged; each clause of the two new bullets is shown by the "
         "code (_check_e2e: start, ready_url, command, _terminate in finally, 'must run WITHOUT a model'; _check_derived "
         "reads the capture_command that oracle_cli derive and guards write; run_suite verifies every check's files by "
         "sha256 before dispatch; oracle_cli: zero provider calls)" + (f"; problems: {problems}" if problems else ""))


def check_verdict_token(base: Path, payload: Path) -> None:
    """(h) one verdict token: NOT_APPLICABLE in rule 10 and verification-evidence.md, the ledger value
    not_applicable, and the sentence names the field each tool checks."""
    problems = []
    rt = text(payload / "Core/runtime.md")
    rule10 = next((ln for ln in rt.splitlines() if ln.startswith("10. ")), "")
    want10 = build_payload.RULE10_NEW.replace(build_payload.VERDICT_TOKEN_OLD, build_payload.VERDICT_TOKEN_NEW)
    if rule10 + "\n" != want10 or "PASS, FAIL, BLOCKED or NOT_APPLICABLE with evidence" not in rule10:
        problems.append(f"rule 10 is not B3's text with only the token changed: {rule10[:120]!r}")
    stable_md = [p for p in (payload / "Core").rglob("*.md")] + [payload / f for f in ENTRY_FILES]
    spaced = sorted(p.relative_to(payload).as_posix() for p in stable_md if re.search(r"NOT APPLICABLE", text(p)))
    if spaced:
        problems.append(f"'NOT APPLICABLE' still in {spaced}")
    ve = text(payload / "Core/knowledge-modules/verification-evidence.md")
    verdict = "Verdicts are `PASS`, `FAIL`, `BLOCKED` or `NOT_APPLICABLE`. `PASS` requires evidence."
    after = ve.split(verdict + "\n", 1)[1].strip() if verdict + "\n" in ve else ""
    sentence = after.split("\n\n")[0]
    oc = text(base / "tools/objective-check.ps1")
    moc = re.search(r'\$req\.status -eq "not_applicable".*IsNullOrWhiteSpace\(\$req\.(\w+)\).*\n.*without a reason', oc)
    gate = text(base / "awbp/pre_submit_gate.py")
    mg = re.search(r'if status == "not_applicable":\s*\n\s*if not str\(row\.get\("(\w+)"', gate)
    if not moc or not mg or '"not_applicable without reason"' not in gate:
        problems.append("the tools no longer check not_applicable as the sentence says")
    else:
        pattern = (r"^In a ledger file the same verdict is the status value `not_applicable`, and it requires a reason: "
                   r"`tools/objective-check\.ps1` [^;]*that status and empty `" + moc.group(1) + r"`, and the pre-submit "
                   r"gate \(`awbp/pre_submit_gate\.py`\) [^.]*that status and an empty `" + mg.group(1) + r"`\.$")
        if not re.match(pattern, sentence):
            problems.append(f"the ledger sentence does not pair objective-check.ps1 with `{moc.group(1)}` and the gate "
                            f"with `{mg.group(1)}`: {sentence[:200]!r}")
    if "`not_applicable` requires a reason" not in text(payload / "Core/knowledge-modules/objective-integrity.md"):
        problems.append("objective-integrity.md no longer says `not_applicable` requires a reason")
    outside = sorted(p for p in ["Setup/quickstart.md", "README.md", "START-HERE.md", "CAPABILITIES.md"]
                     if (payload / p).is_file() and "NOT APPLICABLE" in text(payload / p))
    case("EV-VERDICT-TOKEN", not problems, "clarification (h): rule 10 is B3's rule 10 (with #40) with only NOT APPLICABLE "
         "-> NOT_APPLICABLE; no Stable Markdown file in the payload copy (Core/**, entry files) writes NOT APPLICABLE; "
         "verification-evidence.md keeps its verdict line and adds the ledger sentence, which pairs "
         f"tools/objective-check.ps1 with `{moc.group(1) if moc else '?'}` (line: not_applicable without a reason is an "
         f"error) and awbp/pre_submit_gate.py with `{mg.group(1) if mg else '?'}` ('not_applicable without reason'); "
         "objective-integrity.md keeps `not_applicable` requires a reason. Outside Stable and not in this payload, "
         f"still spelled NOT APPLICABLE: {outside or 'none'}" + (f"; problems: {problems}" if problems else ""))


def check_design_references(base: Path, payload: Path) -> None:
    """(i) design references: linked from the log where they inform a decision, kept with their consumer;
    no sentence keeps them WITH the log."""
    problems = []
    wl, old = text(payload / "Core/policies/workstream-logging.md"), text(base / "Core/policies/workstream-logging.md")
    art = next((ln for ln in wl.splitlines() if ln.startswith("- its artifacts")), "")
    listed = re.match(r"- its artifacts \(([^)]*)\) kept WITH the log", art)
    if not listed or "design" in listed.group(1).lower():
        problems.append(f"the artifacts kept WITH the log still include design references: {art!r}")
    if "design references are linked from the log where they inform a decision, not copied into it" not in art:
        problems.append("the artifacts line does not say design references are linked where they inform a decision")
    para = next((ln for ln in wl.splitlines() if "Design references (mocks, specs) are a separate concern" in ln), "")
    for need in ["they belong with the tool or component that consumes them", "the log links to them where they inform a decision"]:
        if need not in para:
            problems.append(f"the design-reference sentence lacks: {need}")
    keeps = [s for s in re.split(r"(?<=[.;])\s+", wl) if re.search(r"design references?\b", s, re.I)
             and re.search(r"kept WITH the log|copied into the log|store[ds]? in the log", s)]
    if keeps:
        problems.append(f"a sentence still keeps design references with the log: {keeps}")
    changed = [(a, b) for a, b in zip(old.splitlines(), wl.splitlines()) if a != b]
    if len(old.splitlines()) != len(wl.splitlines()) or len(changed) != 2:
        problems.append(f"expected exactly the two lines changed, got {len(changed)}")
    rel = "Core/policies/workstream-logging.md"
    if eol((payload / rel).read_bytes()) != eol((base / rel).read_bytes()):
        problems.append("line endings differ from the live file")
    ruling = "#17 link where it informs a decision" in text(base / WORKSTREAM / "README.md")
    if not ruling:
        problems.append("owner decision #17 not found in the workstream log")
    case("EV-DESIGN-REFERENCES", not problems, "clarification (i), owner decision #17 ('link where it informs a "
         f"decision', {WORKSTREAM}/README.md): {ruling}; Core/policies/workstream-logging.md no longer lists design "
         "references among the artifacts kept WITH the log, says they are linked from the log where they inform a "
         "decision and not copied into it, and keeps that they belong with the tool or component that consumes them; "
         "no sentence keeps them with the log; exactly two lines changed, LF kept" + (f"; problems: {problems}" if problems else ""))


def check_adaptive_status(base: Path, payload: Path) -> None:
    problems = []
    for rel in ("Runtime/adaptive-modes.json", "Router/catalog/adaptive-modules.json"):
        a, b = js(base / rel), js(payload / rel)
        if a.get("status") != "candidate" or b.get("status") != "stable":
            problems.append(f"{rel}: status {a.get('status')} -> {b.get('status')}")
        if "no correctness claim" not in b.get("stable_scope", "") or "operational routing" not in b.get("stable_scope", "").lower():
            problems.append(f"{rel}: stable_scope missing its claim boundary")
        if {k: v for k, v in a.items() if k != "status"} != {k: v for k, v in b.items() if k not in ("status", "stable_scope")}:
            problems.append(f"{rel}: other content changed")
    routers = ["awbp/adaptive_router.py", "awbp/prepare_context.py", "awbp/prepare_or_route.py", "tools/route.ps1"]
    readers = [r for r in routers if (base / r).exists()
               and re.search(r"\[[\"']status[\"']\]|\.get\([\"']status[\"']|\.status", text(base / r))]
    cand_only = "CANDIDATE_ONLY_SOURCES" in text(base / "awbp/knowledge.py")
    case("EV-ADAPTIVE-STATUS", not problems, "both adaptive files: status candidate -> stable plus a stable_scope that "
         "says operational routing only and no correctness claim; every other key identical to live; router code "
         f"({', '.join(routers)}) that reads a status field: {readers or 'none'}. Follow-up outside Stable: "
         f"awbp/knowledge.py still lists both files in CANDIDATE_ONLY_SOURCES: {cand_only}"
         + (f"; problems: {problems}" if problems else ""))
    if readers:
        problems.append(f"router code reads status: {readers}")
    CASES[-1]["verdict"] = "PASS" if not problems else "FAIL"


def routing_identity(base: Path, payload: Path) -> None:
    src = text(base / "Research/candidate-packages/2026-09-27-router-reachability/promotion/router_evals.py")
    tree = ast.parse(src)
    lists = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("POSITIVE", "CONTROLS", "SECURITY_KEEP", "SECURITY_MIXED", "SECURITY_BUDGET_PRESSURE", "FRONTEND_NO_SECURITY"):
                lists[name] = ast.literal_eval(node.value)
    tasks = [t for v in lists["POSITIVE"].values() for t in v]
    for k in ("CONTROLS", "SECURITY_KEEP", "SECURITY_MIXED", "SECURITY_BUDGET_PRESSURE", "FRONTEND_NO_SECURITY"):
        tasks += lists[k]
    tasks += [c["task"] for c in js(base / "Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/implementation/tests/mode-cases.json")["cases"]]
    tasks += [c["task"] for c in js(base / "Evals/cases.json")["cases"]]
    tasks += [c["task"] for c in js(base / "Evals/model-routing-cases.json")["cases"] if c.get("task")]
    tasks = list(dict.fromkeys(tasks))
    prog = ("import json,sys\nsys.dont_write_bytecode=True\nsys.path.insert(0,'awbp')\nimport adaptive_router as r\n"
            "tasks=json.loads(sys.stdin.read())\nout=[]\n"
            "for t in tasks:\n  for m in [None,'lite','standard','critical']:\n"
            "    d=r.route(t, forced_mode=m)\n"
            "    out.append([t,m,d['mode'],[x['id'] for x in d['selected_modules']],d['capabilities'],d['context_budget'],"
            "json.dumps(d.get('model_routing'),sort_keys=True)])\nprint(json.dumps(out))\n")
    res = {}
    for label, root in (("base", base), ("payload", payload)):
        code, out, err = run([sys.executable, "-B", "-c", prog], root, label, stdin=json.dumps(tasks), timeout=900)
        res[label] = json.loads(out) if code == 0 else err[-500:]
    same = isinstance(res["base"], list) and res["base"] == res["payload"]
    MEASURED["routing"] = {"tasks": len(tasks), "decisions": len(tasks) * 4}
    diffs = [] if same or not isinstance(res["base"], list) else [a for a, b in zip(res["base"], res["payload"]) if a != b][:5]
    case("EV-ROUTING-IDENTICAL", same, f"adaptive_router.route on {len(tasks)} tasks (the 0.6.9 reachability probes, "
         "controls and security tasks, the 18 mode cases, Evals/cases.json and the model-routing tasks) x 4 mode "
         f"settings = {len(tasks) * 4} decisions; base and payload identical in mode, selected modules, capabilities, "
         f"budget and model routing: {same}" + (f"; first differences: {diffs}" if diffs else ""))
    (C / "evidence" / "routing-identity.json").write_text(json.dumps(
        {"tasks": len(tasks), "decisions": len(tasks) * 4, "identical": same,
         "sample": res["payload"][:8] if isinstance(res["payload"], list) else res["payload"]}, indent=1), encoding="utf-8")


def mcp_names(payload: Path) -> None:
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "b3-eval", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    old = ["oracle_plan", "host_rules", "check_calibration", "coverage_manifest", "demo"]
    msgs += [{"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": n, "arguments": {}}} for i, n in enumerate(old)]
    code, out, err = run([sys.executable, "-B", "awbp/awbp.py", "mcp"], payload, "payload",
                         stdin="\n".join(json.dumps(x) for x in msgs) + "\n", timeout=120)
    replies = {}
    for line in out.splitlines():
        try:
            r = json.loads(line)
            replies[r.get("id")] = r
        except ValueError:
            pass
    names = [t["name"] for t in replies.get(2, {}).get("result", {}).get("tools", [])]
    old_errors = [replies.get(10 + i, {}).get("error", {}) for i in range(len(old))]
    ok = (all(f"eg_{n}" in names for n in old) and not any(n in names for n in old) and all(n.startswith("eg_") for n in names)
          and all(e.get("code") == -32602 and "unknown tool" in e.get("message", "") for e in old_errors))
    case("EV-MCP-NAMES", ok, f"live stdio session on the payload copy (python -B awbp/awbp.py mcp): tools/list returns "
         f"{len(names)} tools, all eg_, including eg_oracle_plan, eg_host_rules, eg_check_calibration, "
         f"eg_coverage_manifest, eg_demo; tools/call with each v1 name answers {[e.get('code') for e in old_errors]} "
         f"'{old_errors[0].get('message', '') if old_errors else ''}'")
    (C / "evidence" / "mcp-names.json").write_text(json.dumps({"tools": names, "v1_calls": dict(zip(old, old_errors))}, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- the battery (run_verify.py outputs)

def battery(dirp: Path) -> None:
    b, p = js(dirp / "base-awbp-suites.json"), js(dirp / "payload-awbp-suites.json")
    per = {k: (v.get("status"), v["exit"], v["passed"], v["failed"]) for k, v in b["results"].items()}
    per_p = {k: (v.get("status"), v["exit"], v["passed"], v["failed"]) for k, v in p["results"].items()}
    changed = {k: (per.get(k), per_p.get(k)) for k in set(per) | set(per_p) if per.get(k) != per_p.get(k)}
    skips = {k: v.get("reason", "") for k, v in p["results"].items() if v.get("status") == "SKIP"}
    case("EV-AWBP-SUITES", not changed and p["suites"] == b["suites"],
         f"every awbp/tests suite on both copies ({p.get('runner', 'file by file')}): base {len(b['green'])}/{b['suites']} "
         f"green ({b['checks_passed']} checks passed, {b['checks_failed']} failed), payload {len(p['green'])}/{p['suites']} "
         f"green ({p['checks_passed']} passed, {p['checks_failed']} failed); red on both: {b['red']}; SKIP with a stated "
         f"reason: {skips or 'none'}; per-suite status, exit and counts identical: {not changed}"
         + (f"; differences: {changed}" if changed else ""))
    rows = []
    ok = True
    for name in ("run-evals", "run-model-routing", "test-runtime-controls", "test-security-hooks", "check-platform-portability"):
        rb, rp = js(dirp / f"base-{name}.json"), js(dirp / f"payload-{name}.json")
        good = rp["failed"] == 0 and rp["passed"] == rb["passed"] and rb["failed"] == 0
        ok &= good
        rows.append(f"{name} {rp['passed']}/{rp['passed'] + rp['failed']} (base {rb['passed']}/{rb['passed'] + rb['failed']})")
    case("EV-EVALS", ok, "Evals on the payload copy, base in brackets: " + "; ".join(rows))
    def doctor(label):
        raw = (dirp / f"{label}-doctor.stdout.txt").read_text(encoding="utf-8").split("--- stderr ---")[0]
        return {c["id"]: (c["status"], c["message"]) for c in json.loads(raw)["checks"]}
    db, dp = doctor("base"), doctor("payload")
    diff = {k: (db.get(k, ("-",))[0], dp.get(k, ("-",))[0]) for k in set(db) | set(dp)
            if db.get(k, ("-",))[0] != dp.get(k, ("-",))[0] and k != "knowledge-layer"}
    sm = dp.get("stable-manifest", ("?", ""))
    case("EV-DOCTOR", not diff and sm[0] == "PASS" and f"release={REL}" in sm[1],
         f"tools/doctor.ps1 on both copies: every check has the same status except knowledge-layer (see EV-KNOWLEDGE); "
         f"payload stable-manifest {sm[0]} '{sm[1]}'; failing on both only because the scratch home has no global "
         f"pointers: {sorted(k for k, v in dp.items() if v[0] == 'FAIL')}" + (f"; differences: {diff}" if diff else ""))
    def kproblems(label):
        lines = (dirp / f"{label}-knowledge-check.txt").read_text(encoding="utf-8").splitlines()
        return [ln.strip() for ln in lines if ln.strip().startswith(("FAIL ", "uncovered"))]
    kb, kp = set(kproblems("base")), kproblems("payload")
    new = [ln for ln in kp if ln not in kb]
    stale_cards = sorted({re.match(r"FAIL ([\w-]+):", ln).group(1) for ln in new
                          if re.match(r"FAIL ([\w-]+):", ln) and not re.match(r"FAIL uncovered:", ln)})
    uncovered = [ln for ln in new if "uncovered:" in ln]
    reread = [ln for ln in new if "source section changed since it was reviewed" in ln]
    quote_gone = [ln for ln in new if ": quote not found at " in ln]
    other = [ln for ln in new if ln not in reread and ln not in quote_gone and ln not in uncovered]
    where = {}
    for ln in quote_gone:
        f = re.search(r"quote not found at (.+?) > ", ln)
        where[f.group(1) if f else "?"] = where.get(f.group(1) if f else "?", 0) + 1
    MEASURED["knowledge"] = {"cards": len(stale_cards), "reread": len(reread), "quote_gone": len(quote_gone),
                             "quote_gone_where": where, "uncovered": len(uncovered), "other": len(other), "new": len(new)}
    case("EV-KNOWLEDGE", True, f"informational, not blocking: python -B awbp/awbp.py knowledge check on the payload copy "
         f"reports {len(new)} problems the base copy does not ({len(kb)} already on base, from concurrent work): "
         f"{len(stale_cards)} cards cite a section the payload changed and must be re-read and acked after promotion "
         f"({len(reread)} claims to re-read and ack, {len(quote_gone)} claims whose quote is gone, {len(other)} other), "
         f"and {len(uncovered)} new or renamed stable units are uncovered; "
         "list in evidence/knowledge-stale-cards.json", blocking=False)
    (C / "evidence" / "knowledge-stale-cards.json").write_text(json.dumps(
        {"base_problems": sorted(kb), "new_on_payload": new, "cards_to_resync": stale_cards, "uncovered_units": uncovered,
         "counts": MEASURED["knowledge"]}, indent=1), encoding="utf-8")


def finalize_delta_numbers(new: dict) -> None:
    """The delta's own counts that only the finished run knows: blocking checks, routing decisions and the
    knowledge cards. A mismatch fails EV-DELTA-FACTS."""
    d = new["release_0_7_0_delta"]
    problems = []
    blocking = [c for c in CASES if c["blocking"]]
    mb = re.search(r"\(evidence/promotion-evals\.json, (\d+) of (\d+) blocking checks\)", d)
    passed = sum(c["verdict"] == "PASS" for c in blocking)
    if not mb or (int(mb.group(1)), int(mb.group(2))) != (passed, len(blocking)):
        problems.append(f"VERIFIED blocking checks: delta {mb.groups() if mb else None}, run {passed} of {len(blocking)}")
    r = MEASURED.get("routing", {})
    mr = re.search(r"(\d+) adaptive routing decisions \((\d+) tasks", d)
    if not mr or (int(mr.group(1)), int(mr.group(2))) != (r.get("decisions"), r.get("tasks")):
        problems.append(f"VERIFIED routing: delta {mr.groups() if mr else None}, run {r}")
    k = MEASURED.get("knowledge", {})
    mk = re.search(r"AFTER PROMOTION: (\d+) knowledge cards cite a section this release changed; re-read and ack them, "
                   r"rewriting the (\d+) claims whose quoted text no longer exists \(mostly the old AGENTS\.md and bootstrap steps", d)
    entry_share = sum(v for f, v in k.get("quote_gone_where", {}).items() if f == "AGENTS.md" or f.endswith("BOOTSTRAP.md"))
    if not mk or (int(mk.group(1)), int(mk.group(2))) != (k.get("cards"), k.get("quote_gone")) or entry_share * 2 <= k.get("quote_gone", 0):
        problems.append(f"AFTER PROMOTION: delta {mk.groups() if mk else None}, run {k.get('cards')} cards, "
                        f"{k.get('quote_gone')} quotes gone ({entry_share} in AGENTS.md or a bootstrap)")
    row = next(c for c in CASES if c["id"] == "EV-DELTA-FACTS")
    row["evidence"] += (f"; delta counts equal the run: {passed} of {len(blocking)} blocking checks, "
                        f"{r.get('decisions')} routing decisions ({r.get('tasks')} tasks), {k.get('cards')} cards to "
                        f"re-sync, {k.get('quote_gone')} quotes gone ({entry_share} in AGENTS.md or a bootstrap)")
    if problems:
        row["verdict"] = "FAIL"
        row["evidence"] += f"; problems: {problems}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--payload", required=True)
    ap.add_argument("--battery", required=True)
    a = ap.parse_args()
    base, payload = Path(a.base), Path(a.payload)
    check_payload_files(base, payload)
    new = check_manifest(base, payload)
    delta_facts(base, new, Path(a.battery))
    check_pointers(base, payload)
    check_chain(payload, "payload")
    check_objective_scope(base, payload)
    check_loop_scope(base, payload)
    check_weakening(payload)
    check_kinds(base, payload)
    check_verdict_token(base, payload)
    check_design_references(base, payload)
    check_adaptive_status(base, payload)
    routing_identity(base, payload)
    mcp_names(payload)
    battery(Path(a.battery))
    check_init_idempotent(payload)          # last: it runs init.ps1 inside the payload copy
    finalize_delta_numbers(new)             # the delta's counts that only the finished run knows
    blocking = [c for c in CASES if c["blocking"]]
    report = {"schema_version": 1, "evaluated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
              "release": REL, "candidate": CANDIDATE,
              "passed": sum(c["verdict"] == "PASS" for c in blocking), "failed": sum(c["verdict"] == "FAIL" for c in blocking),
              "informational": [c for c in CASES if not c["blocking"]], "cases": blocking}
    (C / "evidence" / "promotion-evals.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for c in CASES:
        print(f"{c['verdict']:5} {c['id']}: {c['evidence'][:260]}")
    print(f"\n{report['passed']} passed, {report['failed']} failed (blocking)")
    sys.exit(1 if report["failed"] else 0)
