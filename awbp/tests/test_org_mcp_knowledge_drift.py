#!/usr/bin/env python3
"""Org readiness, item 2: knowledge-layer staleness an agent can act on.

Before this round every MCP answer carried check_passes false with ~160 problems, almost
all "source section changed since it was reviewed", and a note an agent could do nothing
with. A warning on every call trains agents to ignore it. These checks demand:

  split          broken data (a missing field, a quote no longer at its source, a symbol
                 that is gone) apart from drift (the quoted section changed since review)
  answers        drift is information with a plain instruction (use the answer; tell the
                 user which cards in it are pending review), never "out of date" on every
                 call; broken data is named
  code claims    a .py claim locates a def, class or assignment and hashes only that node
                 (ast); a .ps1 claim locates a function block; an edit elsewhere in the
                 file is not drift. An empty locator keeps the old whole-file hash with a
                 WARN that lists it (existing cards keep validating; nobody edits cards here)
  the CLI        the installed-skill comparison is opt-in (--installed-skills), and
                 `knowledge ack` exits 1 when the card or its quote is missing

Every fixture is a temporary copy built by test_knowledge.make_repo; the real
Knowledge data is only ever read.

    python -B awbp/tests/test_org_mcp_knowledge_drift.py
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
ROOT = HERE.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import knowledge as K          # noqa: E402
import mcp_server              # noqa: E402
import test_knowledge as TK    # noqa: E402

PASS, FAIL = [], []

PY_SOURCE = '''"""a module"""
RATE = 3  # the rate every price uses


def compute(x):
    """Double the input and add the rate."""
    return 2 * x + RATE  # doubled, then the rate


class Pricer:
    def quote(self, amount):
        return amount * RATE

    def other(self):
        return 0


def unrelated():
    return "untouched"
'''

PS1_SOURCE = '''param([string]$Name)

function Get-Thing {
    param([string]$Id)
    if ($Id) { "thing $Id" }  # a comment with a { brace
    else { "no thing" }
}

function Set-Other {
    "other"
}

Get-Thing -Id $Name
'''


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def fixture() -> Path:
    repo = TK.make_repo()
    (repo / "tools").mkdir(exist_ok=True)
    (repo / "awbp").mkdir(exist_ok=True)
    (repo / "awbp" / "calc.py").write_text(PY_SOURCE, encoding="utf-8")
    (repo / "tools" / "thing.ps1").write_text(PS1_SOURCE, encoding="utf-8")
    return repo


def add_claim(repo: Path, card_id: str, path: str, locator: str, quote: str) -> None:
    card = TK.load_card(repo, card_id)
    card["claims"].append({"text": "Code.", "source": {"path": path, "locator": locator, "quote": quote},
                           "section_hash": K.hash_for(K.Knowledge(repo), path, locator)})
    TK.write_card(repo, card)


def edit(repo: Path, rel: str, old: str, new: str) -> None:
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def report(repo: Path, coverage: bool = False) -> dict:
    return K.check_report(K.Knowledge(repo), coverage=coverage)


def cards_in(entries: list[str]) -> set[str]:
    return {e.split(":", 1)[0] for e in entries}


# ── broken data versus drift ───────────────────────────────────────────────────
def test_drift_is_split_from_broken_data() -> None:
    repo = fixture()
    try:
        K.build(K.Knowledge(repo))
        edit(repo, "Core/runtime.md", "A claim or green status is not evidence by itself.",
             "A claim or green status is not evidence by itself. Record the commands.")
        r = report(repo)
        check("split: a changed section around a still-present quote is drift",
              cards_in(r.get("drift", [])) == {"rule-review-by-other", "rule-verify-final-state"}, str(r)[:300])
        check("split: drift alone is not broken data", r.get("broken") == [], str(r.get("broken"))[:200])
        check("split: check() still reports drift as a problem (maintainers' gate unchanged)",
              any("source section changed" in p for p in K.check(K.Knowledge(repo), coverage=False)))
        edit(repo, "Core/runtime.md", "Record what ran and what it proved.", "Record what ran.")
        r = report(repo)
        check("split: a quote that is gone from its section is broken data, not drift",
              "rule-verify-final-state" in cards_in(r.get("broken", [])), str(r.get("broken"))[:300])
        card = TK.load_card(repo, "rule-loop-budget")
        del card["summary"]
        TK.write_card(repo, card)
        check("split: a missing field is broken data", "rule-loop-budget" in cards_in(report(repo).get("broken", [])))
    finally:
        shutil.rmtree(repo, ignore_errors=True)


# ── code claims: ast node and function block ───────────────────────────────────
def test_python_claims_hash_their_node() -> None:
    repo = fixture()
    try:
        add_claim(repo, "rule-retry-transient", "awbp/calc.py", "compute", "return 2 * x + RATE  # doubled, then the rate")
        add_claim(repo, "rule-loop-budget", "awbp/calc.py", "Pricer.quote", "return amount * RATE")
        add_claim(repo, "rule-review-by-other", "awbp/calc.py", "RATE", "RATE = 3  # the rate every price uses")
        K.build(K.Knowledge(repo))
        r = report(repo)
        check("py: claims located at a def, a method and an assignment validate",
              not r.get("broken") and not r.get("drift"), str(r)[:300])
        section = K.located_section(repo, "awbp/calc.py", "compute")
        check("py: the located section is the function itself",
              section.startswith("def compute") and "unrelated" not in section and "class Pricer" not in section,
              section[:120])
        edit(repo, "awbp/calc.py", 'return "untouched"', 'return "touched elsewhere"')
        edit(repo, "awbp/calc.py", "def other(self):\n        return 0", "def other(self):\n        return 1")
        r = report(repo)
        check("py: an edit in another function of the same file is NOT drift",
              not r.get("drift") and not r.get("broken"), str(r)[:300])
        edit(repo, "awbp/calc.py", '"""Double the input and add the rate."""', '"""Triple it now."""')
        r = report(repo)
        check("py: an edit inside the located function IS drift",
              cards_in(r.get("drift", [])) == {"rule-retry-transient"}, str(r.get("drift"))[:300])
        card = TK.load_card(repo, "rule-loop-budget")
        card["claims"][-1]["source"]["locator"] = "Pricer.gone"
        TK.write_card(repo, card)
        r = report(repo)
        check("py: a locator naming no def, class or assignment is broken data, and says so",
              any("rule-loop-budget" in e and "Pricer.gone" in e for e in r.get("broken", [])), str(r.get("broken"))[:300])
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_powershell_claims_hash_their_function() -> None:
    repo = fixture()
    try:
        add_claim(repo, "rule-retry-transient", "tools/thing.ps1", "Get-Thing", 'if ($Id) { "thing $Id" }')
        K.build(K.Knowledge(repo))
        section = K.located_section(repo, "tools/thing.ps1", "Get-Thing")
        check("ps1: the located section is the whole function block and nothing after it",
              section.startswith("function Get-Thing") and section.rstrip().endswith("}")
              and "Set-Other" not in section and '"no thing"' in section, section[-160:])
        check("ps1: `function Name` is accepted as the same locator",
              K.located_section(repo, "tools/thing.ps1", "function Get-Thing") == section)
        edit(repo, "tools/thing.ps1", '"other"', '"changed other"')
        edit(repo, "tools/thing.ps1", "Get-Thing -Id $Name", "Get-Thing -Id $Name -Verbose")
        check("ps1: an edit outside the function is NOT drift", not report(repo).get("drift"), str(report(repo))[:200])
        edit(repo, "tools/thing.ps1", '"no thing"', '"nothing at all"')
        check("ps1: an edit inside the function IS drift",
              cards_in(report(repo).get("drift", [])) == {"rule-retry-transient"})
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_legacy_whole_file_claims_warn() -> None:
    repo = fixture()
    try:
        add_claim(repo, "rule-retry-transient", "awbp/calc.py", "", "return 2 * x + RATE  # doubled, then the rate")
        K.build(K.Knowledge(repo))
        r = report(repo)
        check("legacy: an empty locator on a code file still validates (existing cards untouched)",
              not r.get("broken") and not r.get("drift"), str(r)[:300])
        warns = r.get("warnings", [])
        check("legacy: it is listed in a WARN naming the card and the file",
              any("rule-retry-transient" in w and "awbp/calc.py" in w for w in warns), str(warns)[:300])
        edit(repo, "awbp/calc.py", 'return "untouched"', 'return "touched"')
        check("legacy: a whole-file claim still drifts on any edit (the reason it is flagged)",
              cards_in(report(repo).get("drift", [])) == {"rule-retry-transient"})
        out = run_main(["check", "--no-coverage"], repo)
        check("legacy: `knowledge check` prints the WARN lines", "WARN" in out[1] and "awbp/calc.py" in out[1],
              out[1][-300:])
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_real_cards_keep_validating() -> None:
    """The new locator rule must not change how any existing code claim is hashed: every
    one has an empty locator, so it keeps the whole-file section it was reviewed against
    (its stored hash stays valid), and it is flagged with a WARN, never made broken data.
    Read-only on the real Knowledge data; independent of whether other edits have left
    some quote stale today."""
    kb = K.Knowledge(REPO)
    code = [(cid, i, cl["source"]) for cid, card in kb.cards().items()
            for i, cl in enumerate(card.get("claims", []))
            if isinstance(cl, dict) and isinstance(cl.get("source"), dict)
            and cl["source"].get("path", "").endswith((".py", ".ps1"))]
    check("real cards: there are existing code claims to protect", len(code) >= 10, str(len(code)))
    changed = []
    for cid, i, src in code:
        path = REPO / src["path"]
        if not path.is_file():
            continue
        legacy = K._norm_text(path.read_bytes().decode("utf-8-sig"))
        try:
            now = K.located_section(REPO, src["path"], src["locator"])
        except K.KnowledgeError as exc:
            now = f"ERROR {exc}"
        if src["locator"].strip() == "" and now != legacy:
            changed.append(f"{cid} claims[{i}]")
    check("real cards: every empty-locator code claim still hashes its whole file, as reviewed",
          not changed, str(changed[:4]))
    r = K.check_report(kb, coverage=False)
    by_rule = [e for e in r.get("broken", []) if "no def, class or assignment" in e or "no function" in e]
    check("real cards: the locator rule itself makes no existing claim broken", not by_rule, str(by_rule[:3]))
    whole = {f"{cid}: claims[{i}]" for cid, i, src in code if src["locator"].strip() == ""}
    warned = {w.split(" hashes the whole")[0] for w in r.get("warnings", [])}
    stale = {e.split(": quote not found")[0] for e in r.get("broken", []) if "quote not found" in e}
    # Live data: card round 4 converted every whole-file code claim to a symbol locator, so there
    # may be none left to warn about; the WARN mechanism itself is proven on a fixture by
    # test_legacy_whole_file_claims_warn. Require a WARN for each whole-file claim that remains.
    check("real cards: each whole-file code claim whose quote is present is listed as a WARN",
          whole - stale <= warned and (bool(warned) or not (whole - stale)), str(sorted(whole - stale - warned))[:300])


# ── what an agent reads over MCP ───────────────────────────────────────────────
def with_kb(repo: Path):
    saved = mcp_server._kb
    mcp_server._kb = lambda: K.Knowledge(repo)
    mcp_server._CHECK_CACHE.update(at=None, problems=None, report=None)
    return saved


def test_answers_carry_drift_as_information() -> None:
    repo = fixture()
    saved = with_kb(repo)
    try:
        K.build(K.Knowledge(repo))
        edit(repo, "Core/runtime.md", "A claim or green status is not evidence by itself.",
             "A claim or green status is not evidence by itself. Record the commands.")
        mcp_server._CHECK_CACHE.update(at=None)
        payload, error = mcp_server.call_knowledge_tool("eg_get_cards", {"ids": ["rule-verify-final-state"]})
        status = (payload or {}).get("status", {})
        note = status.get("note", "")
        check("MCP: a drifted card is named in pending_review", status.get("pending_review") == ["rule-verify-final-state"],
              str(status)[:300])
        check("MCP: drift does not say the layer is out of date", "out of date" not in note, note)
        check("MCP: the note tells the agent to use the answer and tell the user",
              "use" in note.lower() and "tell the user" in note.lower() and "rule-verify-final-state" in note, note)
        check("MCP: drift is not broken data", status.get("data_ok") is True, str(status)[:200])
        mcp_server._CHECK_CACHE.update(at=None)
        payload, _ = mcp_server.call_knowledge_tool("eg_get_cards", {"ids": ["rule-loop-budget"]})
        status = (payload or {}).get("status", {})
        check("MCP: an answer holding no drifted card carries no note at all",
              "note" not in status and status.get("pending_review") in (None, []), str(status)[:300])
        check("MCP: the layer-wide drift count is still there, as information",
              status.get("pending_review_total") == 2, str(status)[:300])
        edit(repo, "Core/runtime.md", "Record what ran and what it proved.", "Record what ran.")
        mcp_server._CHECK_CACHE.update(at=None)
        payload, _ = mcp_server.call_knowledge_tool("eg_get_cards", {"ids": ["rule-verify-final-state",
                                                                            "rule-loop-budget"]})
        status = (payload or {}).get("status", {})
        check("MCP: a broken card in the answer is named, with what to do",
              status.get("data_ok") is False and status.get("broken_cards") == ["rule-verify-final-state"]
              and "do not rely" in status.get("note", "") and "rule-verify-final-state" in status.get("note", ""),
              str(status)[:300])
        payload, _ = mcp_server.call_knowledge_tool("eg_get_cards", {"ids": ["rule-loop-budget"]})
        status = (payload or {}).get("status", {})
        check("MCP: broken data elsewhere is a count, not a list or a note on every answer",
              status.get("data_ok") is False and status.get("broken_total") == 1 and "broken_cards" not in status
              and "note" not in status, str(status)[:300])
        payload, _ = mcp_server.call_knowledge_tool("eg_status", {})
        detail = (payload or {}).get("check", {})
        check("MCP: eg_status splits the problems (broken, drift) for the maintainer",
              detail.get("broken", 0) >= 1 and detail.get("drift", 0) >= 1, str(detail)[:300])
    finally:
        mcp_server._kb = saved
        mcp_server._CHECK_CACHE.update(at=None)
        shutil.rmtree(repo, ignore_errors=True)


# ── the CLI ────────────────────────────────────────────────────────────────────
def run_main(argv: list[str], repo: Path) -> tuple[int, str]:
    import contextlib
    import io
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        try:
            code = K.main(argv, repo=repo)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return code, buffer.getvalue()


def child_env(home: Path) -> dict:
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1")
    return env


def test_installed_skill_comparison_is_opt_in() -> None:
    with tempfile.TemporaryDirectory() as raw:
        home = Path(raw)
        skill = home / ".agents" / "skills" / "earned-green" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("an old, hand-edited skill\n", encoding="utf-8")
        base = [sys.executable, "-B", str(ROOT / "knowledge.py"), "check", "--no-coverage"]
        plain = subprocess.run(base, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=child_env(home), timeout=300)
        check("CLI: plain `knowledge check` does not compare the machine's installed skills",
              "installed skill out of date" not in plain.stdout, plain.stdout[-300:])
        opted = subprocess.run(base + ["--installed-skills"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=child_env(home), timeout=300)
        check("CLI: `knowledge check --installed-skills` does compare them",
              "installed skill out of date" in opted.stdout and opted.returncode == 1, opted.stdout[-300:])


def test_ack_fails_loudly() -> None:
    with tempfile.TemporaryDirectory() as raw:
        done = subprocess.run([sys.executable, "-B", str(ROOT / "knowledge.py"), "ack", "rule-no-such-card-o2"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=child_env(Path(raw)), timeout=120)
        check("CLI: `knowledge ack` of a missing card exits 1", done.returncode == 1,
              f"exit {done.returncode}: {done.stdout[-200:]}")
    repo = fixture()
    try:
        K.build(K.Knowledge(repo))
        before = (repo / "Knowledge/data/cards/rule-verify-final-state.json").read_text(encoding="utf-8")
        edit(repo, "Core/runtime.md", "Record what ran and what it proved.", "Record what ran.")
        code, out = run_main(["ack", "rule-verify-final-state"], repo)
        check("CLI: `knowledge ack` exits 1 when the quote is gone", code == 1, f"exit {code}: {out[-200:]}")
        check("CLI: ... and says to rewrite the claim", "rewrite the claim" in out, out[-200:])
        after = (repo / "Knowledge/data/cards/rule-verify-final-state.json").read_text(encoding="utf-8")
        check("CLI: ... and writes nothing", before == after)
        edit(repo, "Core/runtime.md", "Record what ran.", "Record what ran and what it proved. Always.")
        code, out = run_main(["ack", "rule-verify-final-state"], repo)
        check("CLI: `knowledge ack` of a drifted card still exits 0 and clears it",
              code == 0 and "rule-verify-final-state" not in cards_in(report(repo).get("drift", [])), out[-200:])
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_drift_is_split_from_broken_data, test_python_claims_hash_their_node,
                 test_powershell_claims_hash_their_function, test_legacy_whole_file_claims_warn,
                 test_real_cards_keep_validating, test_answers_carry_drift_as_information,
                 test_installed_skill_comparison_is_opt_in, test_ack_fails_loudly):
        try:
            test()
        except Exception as exc:                          # noqa: BLE001  a crash is a failure, not a skip
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}"[:300])
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
