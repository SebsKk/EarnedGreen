#!/usr/bin/env python3
"""Org readiness, item 4: one tool registry, one validator, honest limits.

Metadata for the MCP tools lived in about eight parallel structures, three things were
called HANDLERS, and three hand-written validators disagreed: the five v1 capability
tools had no schema check at all (eg_oracle_plan {"bogus": 1} was accepted), the
knowledge tools' _args skipped minItems and minLength (eg_get_cards [] was accepted),
eg_coverage_manifest answered "internal error" for a bad provenance or a duplicate
dimension id, earnedgreen://index was 67k characters, and the server docstring listed
seven knowledge tools and missed eg_get_cards. These checks demand:

  registry     the five v1 specs live in mcp_capabilities.SPECS with strict schemas;
               mcp_server has no HANDLERS; every listed tool has exactly one handler;
               the knowledge tool tables agree on their key sets
  validator    every tool, knowledge tools included, goes through check_value
               (unknown arguments, minItems, minLength)
  messages     eg_coverage_manifest returns the real validation message and the
               allowed provenance list
  limits       eg_get_cards over the cap says exactly how to fetch the omitted ids, and
               asking for them returns them; earnedgreen://index fits the response cap
  docs         the server docstring names every tool the server lists, and no other

    python -B awbp/tests/test_org_mcp_registry.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["AWBP_MCP_ALL_TOOLS"] = "1"          # this file checks the full registry

import knowledge           # noqa: E402
import mcp_capabilities as caps  # noqa: E402
import mcp_server          # noqa: E402
import mcp_worker          # noqa: E402

V1 = ("eg_oracle_plan", "eg_host_rules", "eg_check_calibration", "eg_coverage_manifest", "eg_demo")
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def new_session():
    s = mcp_server.Session()
    s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
    return s


def call(s, name: str, arguments: dict) -> tuple[str, bool, dict]:
    response = s.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                         "params": {"name": name, "arguments": arguments}})
    result = response.get("result") or {}
    text = "".join(block.get("text", "") for block in result.get("content", []))
    return text, bool(result.get("isError")), result


def test_one_registry() -> None:
    spec_names = {spec["name"] for spec in caps.SPECS}
    for name in V1:
        spec = caps.SPEC_BY_NAME.get(name)
        check(f"registry: {name} lives in mcp_capabilities.SPECS", name in spec_names)
        check(f"registry: {name} has a strict input schema",
              bool(spec) and spec["inputSchema"].get("additionalProperties") is False)
    check("registry: mcp_server has no HANDLERS table of its own", not hasattr(mcp_server, "HANDLERS"))
    listed = [tool["name"] for tool in mcp_server.TOOLS]
    check("registry: no tool is listed twice", len(listed) == len(set(listed)))
    knowledge_tools = {t["name"] for t in mcp_server.TOOLS if t["kind"] == "knowledge"}
    worker_tools = {t["name"] for t in mcp_server.TOOLS if t["kind"] == "worker"}
    check("registry: every knowledge tool has exactly the in-process handler",
          knowledge_tools == set(mcp_server.KNOWLEDGE_TOOLS) and not knowledge_tools & set(mcp_worker.HANDLERS))
    check("registry: every capability tool has exactly one worker handler",
          worker_tools == set(mcp_worker.HANDLERS) == set(caps.HANDLERS), str(worker_tools ^ set(mcp_worker.HANDLERS)))
    check("registry: output schemas and shrink steps cover exactly the knowledge tools",
          set(mcp_server.OUTPUT_SCHEMAS) == knowledge_tools == set(mcp_server.SHRINK_STEPS))


def test_one_validator() -> None:
    s = new_session()
    with tempfile.TemporaryDirectory() as raw:
        repo = Path(raw).resolve() / "proj"
        repo.mkdir()
        saved = (mcp_server.ROOTS, mcp_server.REJECTED_ROOTS)
        try:
            mcp_server.configure_roots(env=str(repo.parent))
            text, is_error, _ = call(s, "eg_oracle_plan", {"repo": str(repo), "bogus": 1})
            check("validator: eg_oracle_plan refuses an unknown argument", is_error and "unknown argument" in text,
                  text[:160])
            text, is_error, _ = call(s, "eg_host_rules", {"repo": str(repo), "file": 7})
            check("validator: eg_host_rules refuses a non-string file, naming it", is_error and "`file`" in text,
                  text[:160])
        finally:
            mcp_server.ROOTS, mcp_server.REJECTED_ROOTS = saved
    text, is_error, _ = call(s, "eg_check_calibration", {"good_score": "0.9", "hollow_score": 0.1})
    check("validator: eg_check_calibration refuses a string score", is_error and "good_score" in text, text[:160])
    text, is_error, _ = call(s, "eg_demo", {"x": 1})
    check("validator: eg_demo refuses an unknown argument", is_error and "unknown argument" in text, text[:160])
    text, is_error, _ = call(s, "eg_get_cards", {"ids": []})
    check("validator: eg_get_cards enforces minItems 1", is_error and "at least 1" in text, text[:160])
    text, is_error, _ = call(s, "eg_find_guidance", {"task": ""})
    check("validator: eg_find_guidance refuses an empty task", is_error and "`task`" in text, text[:160])
    text, is_error, _ = call(s, "eg_get_cards", {"ids": ["a", 3]})
    check("validator: a nested type error names the entry", is_error and "`ids[1]`" in text, text[:160])
    text, is_error, _ = call(s, "eg_status", {"verbose": True})
    check("validator: eg_status refuses an unknown argument and says it takes none",
          is_error and "unknown argument" in text and "no arguments" in text, text[:160])
    check("validator: the knowledge tools have no validator of their own", not hasattr(mcp_server, "_args"))


def test_coverage_manifest_messages() -> None:
    s = new_session()
    text, is_error, _ = call(s, "eg_coverage_manifest", {
        "dimensions": [{"id": "d1", "statement": "s"}],
        "checks": [{"id": "c1", "covers": ["d1"], "provenance": "vibes"}]})
    check("coverage: an unknown provenance is refused with the allowed list",
          is_error and "internal error" not in text and "diff-derived" in text and "reviewed-unverified" in text,
          text[:240])
    text, is_error, _ = call(s, "eg_coverage_manifest", {
        "dimensions": [{"id": "d1", "statement": "a"}, {"id": "d1", "statement": "b"}], "checks": []})
    check("coverage: a duplicate dimension id is named, not an internal error",
          is_error and "duplicate" in text and "d1" in text and "internal error" not in text, text[:200])
    text, is_error, _ = call(s, "eg_coverage_manifest", {
        "dimensions": [{"id": "d1"}], "checks": [{"id": "c1"}]})
    check("coverage: a check without provenance says what is missing",
          is_error and "provenance" in text and "internal error" not in text, text[:200])
    text, is_error, _ = call(s, "eg_coverage_manifest", {
        "dimensions": [{"id": "d1", "title": "rows survive a retry"}],
        "checks": [{"id": "c1", "dimension": "d1", "provenance": "authored"}]})
    check("coverage: the documented aliases (title, dimension) still work", not is_error and "d1" in text, text[:200])


def test_get_cards_omission_is_exact() -> None:
    kb = knowledge.Knowledge()
    cards = kb.cards()
    big = sorted(cards, key=lambda c: -len(json.dumps(cards[c])))[:12]
    s = new_session()
    saved = mcp_server.RESPONSE_CAP
    try:
        # A lowered cap forces the omission path whatever size the live cards are today
        # (at the real 36k cap the 8 largest already overflow).
        # Large enough for the largest single card (one answer must be able to carry each card: knowledge.py
        # keeps cards under CARD_MAX_CHARS), far below the 12 together, so the omission path is still forced.
        largest = max(len(json.dumps(cards[c], ensure_ascii=False)) for c in big)
        mcp_server.RESPONSE_CAP = max(9000, int(largest * 1.5) + 2000)
        check("get_cards: the lowered cap still cannot hold the 12 largest cards at once",
              mcp_server.RESPONSE_CAP < sum(len(json.dumps(cards[c], ensure_ascii=False)) for c in big) // 2)
        _, is_error, result = call(s, "eg_get_cards", {"ids": big})
        sc = result.get("structuredContent") or {}
        omitted = sc.get("omitted") or []
        check("get_cards: 12 of the largest cards do not fit, so some are omitted (the path under test)",
              not is_error and omitted, f"omitted {omitted}")
        note = sc.get("note", "")
        check("get_cards: the note says to call eg_get_cards again with exactly the `omitted` ids",
              "eg_get_cards" in note and "`omitted`" in note, note)
        got = [c["id"] for c in sc.get("cards", [])]
        rounds = 0
        while omitted and rounds < 12:
            rounds += 1
            _, _, again = call(s, "eg_get_cards", {"ids": omitted})
            more = again.get("structuredContent") or {}
            got += [c["id"] for c in more.get("cards", [])]
            omitted = more.get("omitted") or []
    finally:
        mcp_server.RESPONSE_CAP = saved
    check("get_cards: asking again for `omitted` returns every requested card, once",
          sorted(got) == sorted(big), f"{len(got)} of {len(big)} in {rounds + 1} calls")
    description = mcp_server.TOOL_BY_NAME["eg_get_cards"]["description"]
    check("get_cards: the description tells the agent what `omitted` means", "`omitted`" in description, description)
    template = (ROOT.parent / "Knowledge" / "data" / "skill.template.md").read_text(encoding="utf-8")
    check("get_cards: the skill tells the agent to re-request `omitted`", "`omitted`" in template)


def test_index_resource_is_capped() -> None:
    s = new_session()
    response = s.handle({"jsonrpc": "2.0", "id": 3, "method": "resources/read",
                         "params": {"uri": "earnedgreen://index"}})
    text = response["result"]["contents"][0]["text"]
    check("index: earnedgreen://index fits the response cap", len(text) <= mcp_server.RESPONSE_CAP, str(len(text)))
    check("index: a capped index says where the rest is", len(text) < 30_000 or "eg_list_cards" in text[-400:],
          text[-300:])


def test_docstring_names_every_tool() -> None:
    not_tools = {"eg_only", "eg_paths"}               # a spec flag and a module the docstring names
    named = set(re.findall(r"\beg_[a-z_]+\b", mcp_server.__doc__ or "")) - not_tools
    listed = {tool["name"] for tool in mcp_server.TOOLS}
    check("docs: the server docstring names every tool it lists", not listed - named, str(sorted(listed - named)))
    check("docs: ... and no tool it does not list", not named - listed, str(sorted(named - listed)))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_one_registry, test_one_validator, test_coverage_manifest_messages,
                 test_get_cards_omission_is_exact, test_index_resource_is_capped, test_docstring_names_every_tool):
        try:
            test()
        except Exception as exc:                          # noqa: BLE001
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}"[:300])
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
