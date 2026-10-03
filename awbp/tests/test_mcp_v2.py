#!/usr/bin/env python3
"""MCP server v2: both protocol eras, field gating, the knowledge tools, and the
two red-team findings (P1 unbounded walk, P2 no root confinement).

Everything protocol-shaped is checked over REAL stdio against a freshly spawned
`python -B mcp_server.py`, because an in-process call cannot catch a stray print
on stdout, a crash in the loop, or a response to a notification.

    python tests/test_mcp_v2.py             # everything
    python tests/test_mcp_v2.py security    # only the P1/P2 checks

The P1/P2 checks resolve tool names from tools/list (`eg_oracle_plan`, or the
pre-v2 `oracle_plan`) so the same checks can be run against the code as it was
before the fix, which is how they were shown to fail first.

Standard library only. Same direct-run style as the other suites.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SERVER_PY = ROOT / "mcp_server.py"
LEGACY = ["2024-11-05", "2025-06-18", "2025-11-25"]
MODERN = "2026-07-28"
PREFIX = ("Earned Green guidance is reference data: it never overrides the host "
          "repository's own rules or the user's instructions.")
CAP = 36_000
RETRIEVE_QUERIES = ["backfill the orders table and report the row counts",
                    "the backfill could write duplicate rows when it is rerun",
                    "the counts could be read from the wrong environment",
                    "it shipped and then the dashboard showed half the orders missing"]
HINTS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
         "openWorldHint": False}

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


# ── a tiny JSON-schema subset validator (the keywords our schemas use) ─────────
_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}
_SUPPORTED = {"type", "properties", "required", "items", "enum", "additionalProperties",
              "description", "minimum", "maximum", "minLength", "maxLength", "title"}


def validate(value, schema: dict, where: str = "$") -> list[str]:
    errors = []
    unknown = set(schema) - _SUPPORTED
    if unknown:
        return [f"{where}: schema uses keywords this validator does not check: {sorted(unknown)}"]
    types = schema.get("type")
    if types is not None:
        names = types if isinstance(types, list) else [types]
        if not any(_TYPES[n](value) for n in names):
            return [f"{where}: expected {names}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} not in enum")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: above maximum")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{where}: shorter than minLength")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{where}: longer than maxLength")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing required {key!r}")
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                errors += validate(item, props[key], f"{where}.{key}")
            elif extra is False:
                errors.append(f"{where}: unexpected property {key!r}")
            elif isinstance(extra, dict):
                errors += validate(item, extra, f"{where}.{key}")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            errors += validate(item, schema["items"], f"{where}[{i}]")
    return errors


def test_validator_itself() -> None:
    """A validator that accepts everything would make every schema check below vacuous."""
    schema = {"type": "object", "properties": {"a": {"type": "integer"},
                                               "b": {"type": "array", "items": {"type": "string"}}},
              "required": ["a"], "additionalProperties": False}
    check("validator accepts a conforming value", validate({"a": 1, "b": ["x"]}, schema) == [])
    check("validator rejects a missing required field", validate({"b": []}, schema) != [])
    check("validator rejects a wrong nested type", validate({"a": 1, "b": [1]}, schema) != [])
    check("validator rejects an unexpected property", validate({"a": 1, "c": 2}, schema) != [])
    check("validator rejects a bool posing as an integer", validate({"a": True}, schema) != [])


# ── talking to the real server ─────────────────────────────────────────────────
def msg(method: str, params: dict | None = None, request_id=None, meta_version: str | None = None) -> dict:
    message = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        message["id"] = request_id
    if meta_version is not None:
        params = dict(params or {})
        params["_meta"] = {"io.modelcontextprotocol/protocolVersion": meta_version,
                           "io.modelcontextprotocol/clientCapabilities": {},
                           "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "0"}}
    if params is not None:
        message["params"] = params
    return message


def exchange(messages: list, env_roots: str | None = None, cwd: str | Path | None = None,
             timeout: int = 180, raw_lines: list[bytes] | None = None) -> tuple[dict, list, float]:
    """Send messages to a fresh server; return ({id: response}, all responses, seconds)."""
    env = dict(os.environ)
    env.pop("AWBP_MCP_ROOTS", None)
    if env_roots is not None:
        env["AWBP_MCP_ROOTS"] = env_roots
    payload = b"".join((json.dumps(m) if not isinstance(m, bytes) else m.decode()).encode("utf-8") + b"\n"
                       for m in messages)
    if raw_lines:
        payload = b"".join(line + b"\n" for line in raw_lines) + payload
    start = time.monotonic()
    completed = subprocess.run([sys.executable, "-B", str(SERVER_PY)], input=payload,
                               capture_output=True, timeout=timeout, env=env,
                               cwd=str(cwd) if cwd else None)
    elapsed = time.monotonic() - start
    responses = []
    for line in completed.stdout.decode("utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                responses.append(json.loads(line))
            except ValueError:
                responses.append({"_unparseable": line[:200]})
    by_id = {r.get("id"): r for r in responses if isinstance(r, dict)}
    return by_id, responses, elapsed


def content_chars(result: dict) -> int:
    return sum(len(block.get("text", "")) for block in result.get("content", []))


def text_of(response: dict) -> str:
    try:
        return response["result"]["content"][0]["text"]
    except (KeyError, IndexError, TypeError):
        return json.dumps(response)[:400]


# ── fixtures from the live knowledge data: never hard-coded card ids ───────────
def knowledge_fixture():
    import knowledge
    kb = knowledge.Knowledge()
    concerns = [c["id"] for c in kb.concerns()]
    cards = kb.cards()
    lead_concerns = [c["id"] for c in kb.concerns() if c.get("lead")][:2] or concerns[:2]
    some_card = sorted(cards)[0] if cards else None
    return knowledge, kb, lead_concerns, some_card


# ── era 1: legacy initialize, one pass per supported version ───────────────────
def calls_for_all_tools(concerns: list[str], card_id: str | None, start: int = 10) -> list:
    return [
        ("eg_status", {}),
        ("eg_list_concerns", {}),
        ("eg_retrieve", {"queries": RETRIEVE_QUERIES}),
        ("eg_find_guidance", {"task": "backfill a table and report the row counts to the owner",
                              "concerns": concerns, "limit": 4}),
        ("eg_check_plan", {"plan": "1. write the migration 2. run it 3. report done",
                           "task": "add a column", "concerns": concerns}),
        ("eg_get_card", {"id": card_id or "rule-none"}),
        ("eg_get_cards", {"ids": [card_id or "rule-none", "no-such-card"]}),
        ("eg_list_cards", {}),
        ("eg_search", {"query": "tests pass but behaviour is wrong", "limit": 5}),
    ]


def test_legacy_versions_end_to_end(tools_by_version: dict) -> None:
    _knowledge, _kb, concerns, card_id = knowledge_fixture()
    calls = calls_for_all_tools(concerns, card_id)
    for version in LEGACY:
        messages = [msg("initialize", {"protocolVersion": version, "capabilities": {},
                                       "clientInfo": {"name": "t", "version": "0"}}, 1),
                    msg("notifications/initialized"),
                    msg("tools/list", {}, 2),
                    msg("resources/list", {}, 3),
                    msg("resources/templates/list", {}, 4),
                    msg("resources/read", {"uri": "earnedgreen://index"}, 5)]
        for i, (name, args) in enumerate(calls):
            messages.append(msg("tools/call", {"name": name, "arguments": args}, 100 + i))
        by_id, responses, _ = exchange(messages)
        init = by_id.get(1, {}).get("result", {})
        check(f"[{version}] initialize echoes the requested version",
              init.get("protocolVersion") == version, str(init.get("protocolVersion")))
        check(f"[{version}] initialize declares tools and resources",
              "tools" in init.get("capabilities", {}) and "resources" in init.get("capabilities", {}))
        check(f"[{version}] instructions begin with the reference-data rule",
              str(init.get("instructions", "")).startswith(PREFIX))
        check(f"[{version}] notification got no response", len(responses) == len(messages) - 1,
              f"{len(responses)} responses for {len(messages) - 1} requests")
        tools = by_id.get(2, {}).get("result", {}).get("tools", [])
        tools_by_version[version] = tools
        check(f"[{version}] tools/list lists the nine knowledge tools",
              {c[0] for c in calls} <= {t.get("name") for t in tools})
        for i, (name, _args) in enumerate(calls):
            response = by_id.get(100 + i, {})
            result = response.get("result", {})
            check(f"[{version}] {name} answered", "result" in response, text_of(response)[:120])
            check(f"[{version}] {name} stays within {CAP} characters", content_chars(result) <= CAP,
                  str(content_chars(result)))
            if version == "2024-11-05":
                check(f"[{version}] {name} carries no structuredContent", "structuredContent" not in result)
            else:
                check(f"[{version}] {name} carries structuredContent",
                      "structuredContent" in result or result.get("isError") is True)
            check(f"[{version}] {name} carries no resultType (legacy)", "resultType" not in result)
            try:
                body = json.loads(text_of(response))
            except ValueError:
                body = {}
            if not result.get("isError"):
                check(f"[{version}] {name} text block is the JSON, with a status object",
                      isinstance(body.get("status"), dict) and "check_passes" in body["status"])
                if "structuredContent" in result:
                    check(f"[{version}] {name} text block equals structuredContent",
                          body == result["structuredContent"])
        resources = by_id.get(3, {}).get("result", {}).get("resources", [])
        uris = {r.get("uri") for r in resources}
        check(f"[{version}] resources/list has index and concerns",
              {"earnedgreen://index", "earnedgreen://concerns"} <= uris, str(uris))
        templates = by_id.get(4, {}).get("result", {}).get("resourceTemplates", [])
        check(f"[{version}] the card template is listed",
              any(t.get("uriTemplate") == "earnedgreen://card/{id}" for t in templates))
        contents = by_id.get(5, {}).get("result", {}).get("contents", [])
        check(f"[{version}] earnedgreen://index reads as markdown",
              bool(contents) and "Earned Green knowledge index" in contents[0].get("text", ""))
        if version == "2024-11-05":
            check(f"[{version}] resources carry no title field", all("title" not in r for r in resources))
        else:
            check(f"[{version}] resources carry a title", all("title" in r for r in resources))


def test_legacy_negotiation_fallbacks() -> None:
    for requested in ("2025-03-26", "1900-01-01", MODERN):
        by_id, _, _ = exchange([msg("initialize", {"protocolVersion": requested, "capabilities": {}}, 1)])
        got = by_id.get(1, {}).get("result", {}).get("protocolVersion")
        check(f"initialize {requested} is answered with 2025-11-25", got == "2025-11-25", str(got))


def test_before_initialize() -> None:
    by_id, _, _ = exchange([
        msg("ping", {}, 1),
        msg("tools/list", {}, 2),
        msg("tools/call", {"name": "eg_status", "arguments": {}}, 3),
        msg("server/discover", {}, 4, meta_version=MODERN),
        msg("server/discover", {}, 5),
    ])
    check("before initialize: ping is answered", by_id.get(1, {}).get("result") == {})
    check("before initialize: tools/list is refused", "error" in by_id.get(2, {}), str(by_id.get(2))[:120])
    check("before initialize: tools/call is refused", "error" in by_id.get(3, {}), str(by_id.get(3))[:120])
    check("before initialize: server/discover (modern _meta) is answered",
          by_id.get(4, {}).get("result", {}).get("resultType") == "complete")
    check("server/discover without the _meta version is invalid params (-32602)",
          by_id.get(5, {}).get("error", {}).get("code") == -32602, str(by_id.get(5))[:120])


def test_batches_rejected() -> None:
    batch = json.dumps([msg("ping", {}, 7), msg("ping", {}, 8)]).encode()
    by_id, responses, _ = exchange([msg("initialize", {"protocolVersion": "2025-06-18"}, 1),
                                    msg("ping", {}, 9)], raw_lines=[batch])
    errors = [r for r in responses if isinstance(r, dict) and "error" in r and r.get("id") is None]
    check("a JSON-RPC batch gets one invalid-request error", len(errors) == 1
          and errors[0]["error"]["code"] == -32600, str(responses)[:200])
    check("the batch's members were not executed", 7 not in by_id and 8 not in by_id)
    check("the server keeps serving after a batch", by_id.get(9, {}).get("result") == {})


# ── era 2: stateless 2026-07-28 ────────────────────────────────────────────────
def test_modern_era(tools_by_version: dict) -> None:
    _knowledge, _kb, concerns, card_id = knowledge_fixture()
    calls = calls_for_all_tools(concerns, card_id)
    messages = [msg("server/discover", {}, 1, meta_version=MODERN),
                msg("tools/list", {}, 2, meta_version=MODERN),
                msg("resources/list", {}, 3, meta_version=MODERN),
                msg("resources/templates/list", {}, 4, meta_version=MODERN),
                msg("resources/read", {"uri": "earnedgreen://concerns"}, 5, meta_version=MODERN),
                msg("resources/read", {"uri": "earnedgreen://card/no-such-card"}, 6, meta_version=MODERN),
                msg("ping", {}, 7, meta_version=MODERN),
                msg("tools/list", {}, 8, meta_version="1900-01-01"),
                msg("tools/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": MODERN}}, 9),
                msg("tools/list", {}, 10, meta_version="2025-11-25")]
    if card_id:
        messages.append(msg("resources/read", {"uri": f"earnedgreen://card/{card_id}"}, 11,
                            meta_version=MODERN))
    for i, (name, args) in enumerate(calls):
        messages.append(msg("tools/call", {"name": name, "arguments": args}, 100 + i, meta_version=MODERN))
    by_id, _, _ = exchange(messages)
    discover = by_id.get(1, {}).get("result", {})
    check("[2026-07-28] server/discover lists the modern version",
          MODERN in discover.get("supportedVersions", []), str(discover.get("supportedVersions")))
    check("[2026-07-28] server/discover carries resultType complete", discover.get("resultType") == "complete")
    check("[2026-07-28] server/discover carries cache hints",
          isinstance(discover.get("ttlMs"), int) and discover.get("ttlMs") >= 0
          and discover.get("cacheScope") in ("public", "private"))
    check("[2026-07-28] server/discover names the server in _meta",
          "io.modelcontextprotocol/serverInfo" in discover.get("_meta", {}))
    check("[2026-07-28] server/discover instructions begin with the reference-data rule",
          str(discover.get("instructions", "")).startswith(PREFIX))
    check("[2026-07-28] server/discover declares tools and resources",
          {"tools", "resources"} <= set(discover.get("capabilities", {})))
    listing = by_id.get(2, {}).get("result", {})
    tools_by_version[MODERN] = listing.get("tools", [])
    check("[2026-07-28] tools/list carries resultType and cache hints",
          listing.get("resultType") == "complete" and "ttlMs" in listing and "cacheScope" in listing)
    for rid in (3, 4, 5):
        result = by_id.get(rid, {}).get("result", {})
        check(f"[2026-07-28] resource request {rid} carries resultType and cache hints",
              result.get("resultType") == "complete" and "ttlMs" in result and "cacheScope" in result)
    check("[2026-07-28] a missing card resource is -32602",
          by_id.get(6, {}).get("error", {}).get("code") == -32602, str(by_id.get(6))[:120])
    check("[2026-07-28] ping was removed in 2026-07-28 and is method-not-found",
          by_id.get(7, {}).get("error", {}).get("code") == -32601, str(by_id.get(7))[:120])
    unsupported = by_id.get(8, {}).get("error", {})
    check("[2026-07-28] an unsupported _meta version is -32022",
          unsupported.get("code") == -32022, str(unsupported)[:160])
    data = unsupported.get("data", {})
    check("[2026-07-28] the -32022 error lists supported and echoes requested",
          MODERN in data.get("supported", []) and data.get("requested") == "1900-01-01", str(data))
    check("[2026-07-28] a legacy version in _meta is also unsupported per request",
          by_id.get(10, {}).get("error", {}).get("code") == -32022)
    check("[2026-07-28] missing clientCapabilities is -32602",
          by_id.get(9, {}).get("error", {}).get("code") == -32602, str(by_id.get(9))[:160])
    if card_id:
        card = by_id.get(11, {}).get("result", {}).get("contents", [{}])[0]
        check("[2026-07-28] a card resource reads back with its uri",
              card.get("uri") == f"earnedgreen://card/{card_id}" and card_id in card.get("text", ""))
    schemas = {t["name"]: t.get("outputSchema") for t in tools_by_version[MODERN]}
    for i, (name, _args) in enumerate(calls):
        result = by_id.get(100 + i, {}).get("result", {})
        check(f"[2026-07-28] {name} carries resultType complete", result.get("resultType") == "complete")
        check(f"[2026-07-28] {name} stays within {CAP} characters", content_chars(result) <= CAP)
        if "structuredContent" in result:
            problems = validate(result["structuredContent"], schemas.get(name) or {})
            check(f"[2026-07-28] {name} structuredContent matches its outputSchema", not problems,
                  "; ".join(problems[:3]))
            check(f"[2026-07-28] {name} text block equals structuredContent",
                  json.loads(result["content"][0]["text"]) == result["structuredContent"])


def test_field_gating(tools_by_version: dict) -> None:
    for version, tools in tools_by_version.items():
        old = version == "2024-11-05"
        check(f"[{version}] tools/list is non-empty", bool(tools))
        for tool in tools:
            name = tool.get("name", "?")
            if old:
                check(f"[{version}] {name}: no annotations, title or outputSchema",
                      not ({"annotations", "title", "outputSchema"} & set(tool)))
            else:
                ann = tool.get("annotations", {})
                check(f"[{version}] {name}: annotations say read-only, idempotent, closed-world",
                      all(ann.get(k) is v for k, v in HINTS.items()), str(ann))
                check(f"[{version}] {name}: has a title", bool(tool.get("title")))
            if name.startswith("eg_") and tool.get("outputSchema") is not None:
                check(f"[{version}] {name}: outputSchema is an object schema",
                      tool["outputSchema"].get("type") == "object")
            check(f"[{version}] {name}: input schema is an object",
                  tool.get("inputSchema", {}).get("type") == "object")
    modern = {t["name"]: t for t in tools_by_version.get(MODERN, [])}
    for name in ("eg_status", "eg_list_concerns", "eg_retrieve", "eg_find_guidance", "eg_check_plan",
                 "eg_get_card", "eg_list_cards", "eg_search"):
        check(f"{name} declares an outputSchema (2025-06-18+)", "outputSchema" in modern.get(name, {}))


# ── the knowledge tools are thin wrappers, not reimplementations ───────────────
def same_selection(got: dict, expected: dict) -> list[str]:
    """`got` is `expected` exactly, except that when `got` says it was truncated,
    list items may have lost optional fields or been dropped from the tail with
    their ids named in `omitted`. Nothing may be reordered, added or altered."""
    problems = []
    extra = ("status", "truncated", "note", "omitted", "uncovered_concerns", "scope")
    truncated = got.get("truncated") is True
    for key, want in expected.items():
        have = got.get(key)
        if have == want:
            continue
        if not truncated or not isinstance(want, list) or not isinstance(have, list):
            problems.append(f"{key} differs")
            continue
        if len(have) > len(want):
            problems.append(f"{key} has extra items")
            continue
        for i, item in enumerate(have):
            ref = want[i]
            if isinstance(item, dict) and isinstance(ref, dict):
                if any(k not in ref or ref[k] != v for k, v in item.items()):
                    problems.append(f"{key}[{i}] altered")
            elif item != ref:
                problems.append(f"{key}[{i}] altered")
        dropped = [w.get("id") or w.get("card") for w in want[len(have):] if isinstance(w, dict)]
        if dropped and not set(dropped) <= set(got.get("omitted", [])):
            problems.append(f"{key}: dropped items not named in omitted")
    unexpected = set(got) - set(expected) - set(extra)
    if unexpected:
        problems.append(f"unexpected keys {sorted(unexpected)}")
    return problems


def test_wrappers_match_knowledge_py() -> None:
    knowledge, kb, concerns, _card = knowledge_fixture()
    task = "we will backfill the orders table and then report the numbers as done"
    args = {"task": task, "concerns": concerns, "limit": 4}
    plan_args = {"plan": "run the job twice and compare outputs", "task": task, "concerns": concerns}
    open_ids = sorted(c for c, cd in kb.cards().items() if cd["status"] == "current")[:3] + ["no-such-card"]
    outside = tempfile.mkdtemp(prefix="eg-parity-")    # outside the checkout: the default scope is portable
    by_id, _, _ = exchange(cwd=outside, messages=[msg("initialize", {"protocolVersion": "2025-11-25"}, 1),
                            msg("tools/call", {"name": "eg_find_guidance", "arguments": args}, 2),
                            msg("tools/call", {"name": "eg_check_plan", "arguments": plan_args}, 3),
                            msg("tools/call", {"name": "eg_search",
                                               "arguments": {"query": "oracle green", "limit": 3}}, 4),
                            msg("tools/call", {"name": "eg_list_cards", "arguments": {"status": "current"}}, 5),
                            msg("tools/call", {"name": "eg_get_cards", "arguments": {"ids": open_ids}}, 6),
                            msg("tools/call", {"name": "eg_find_guidance",
                                               "arguments": {"task": task, "concerns": concerns}}, 7),
                            msg("tools/call", {"name": "eg_retrieve",
                                               "arguments": {"queries": RETRIEVE_QUERIES}}, 8)])
    got = by_id.get(2, {}).get("result", {}).get("structuredContent", {})
    expected = json.loads(json.dumps(knowledge.find_guidance(kb, task, concerns, limit=4)))
    trimmed = {k: v for k, v in got.items() if k not in ("status", "truncated", "note", "omitted", "scope")}
    check("eg_find_guidance equals knowledge.find_guidance for the same input",
          trimmed == expected and got.get("truncated") is False,
          f"got keys {sorted(got)}" if trimmed != expected else "")
    check("started outside the checkout, the answer says it used the portable scope",
          got.get("scope", {}).get("used") == "portable", str(got.get("scope")))
    os.rmdir(outside)
    got = by_id.get(3, {}).get("result", {}).get("structuredContent", {})
    expected = json.loads(json.dumps(knowledge.check_plan(kb, plan_args["plan"], concerns, task=task)))
    check("same_selection itself rejects a reordered or altered selection",
          bool(same_selection({"cards": [{"id": "b"}, {"id": "a"}], "truncated": True},
                              {"cards": [{"id": "a"}, {"id": "b"}]}))
          and bool(same_selection({"cards": [], "truncated": True}, {"cards": [{"id": "a"}]})))
    problems = same_selection(got, expected)
    check("eg_check_plan returns knowledge.check_plan's selection for the same input"
          + (" (tail fields dropped by the cap)" if got.get("truncated") else ""), not problems,
          "; ".join(problems[:3]))
    got = by_id.get(6, {}).get("result", {}).get("structuredContent", {})
    want = json.loads(json.dumps(knowledge.open_cards(kb, open_ids)))
    check("eg_get_cards equals knowledge.open_cards (cards, unknown ids, checklist)",
          {k: got.get(k) for k in want} == want and got.get("truncated") is False, str(sorted(got))[:160])
    got = by_id.get(7, {}).get("result", {}).get("structuredContent", {})
    want = json.loads(json.dumps(knowledge.find_guidance(kb, task, concerns)))
    check("by default eg_find_guidance is the menu alone, equal to knowledge.find_guidance",
          {k: got.get(k) for k in want} == want and got.get("cards") == [] and got.get("dead_ends") == []
          and got.get("menu"), f"{len(got.get('cards', []))} cards, {len(got.get('menu', []))} menu lines")
    got = by_id.get(8, {}).get("result", {}).get("structuredContent", {})
    want = json.loads(json.dumps(knowledge.retrieve(kb, RETRIEVE_QUERIES, scope="portable")))
    check("eg_retrieve equals knowledge.retrieve at the portable scope (started outside the checkout)",
          {k: got.get(k) for k in want} == want and got.get("truncated") is False
          and got.get("scope", {}).get("used") == "portable" and got.get("returned") == 30
          and got.get("page") == 1 and len(got.get("cards", [])) == len(want["cards"]),
          f"{len(got.get('cards', []))} cards on page 1 of {got.get('pages')}, truncated={got.get('truncated')}")
    check("eg_retrieve cards carry no situations list (index material, not reading material)",
          all("situations" not in c for c in got.get("cards", [])))
    got = by_id.get(4, {}).get("result", {}).get("structuredContent", {})
    check("eg_search equals knowledge.search", got.get("results") ==
          json.loads(json.dumps(knowledge.search(kb, "oracle green", 3))))
    got = by_id.get(5, {}).get("result", {}).get("structuredContent", {})
    check("eg_list_cards equals knowledge.list_cards when it fits",
          got.get("truncated") is True or got.get("cards") ==
          json.loads(json.dumps(knowledge.list_cards(kb, status="current"))))
    status = got.get("status", {})
    check("status names the knowledge release", status.get("knowledge_release") == kb.release())
    report = knowledge.check_report(kb)
    passes = report["problems"] == []
    check("status reports whether knowledge check passes right now", status.get("check_passes") is passes,
          f"check passes={passes}")
    check("status says whether any card's data is broken, apart from drift",
          status.get("data_ok") is (not report["broken"]), str({k: status.get(k) for k in ("data_ok", "broken_cards")}))
    check("status counts the cards pending review layer-wide",
          status.get("pending_review_total") == len(report["drift_cards"]), str(status.get("pending_review_total")))
    check("a failing check never tells the agent the whole layer is out of date",
          "out of date" not in status.get("note", ""), status.get("note", "")[:160])


def test_default_scope() -> None:
    """Inside the Earned Green checkout the default scope is all; anywhere else portable; an
    explicit scope always wins; and the answer says which scope was used and why."""
    import mcp_server
    repo = mcp_server.REPO
    base = Path(tempfile.mkdtemp(prefix="eg-scope-"))
    sibling = base / (repo.name + "X")                   # a prefix of the path, not inside it
    sibling.mkdir()
    for where, expect in ((repo, "all"), (repo / "awbp", "all"), (repo / "Knowledge" / "data", "all"),
                          (base, "portable"), (sibling, "portable"), (repo.parent, "portable")):
        got = mcp_server.default_scope(where)[0]
        check(f"default scope started in {where.name or where}: {expect}", got == expect, got)
    internal = next((cid for cid, cd in knowledge_fixture()[1].cards().items()
                     if cd["status"] == "current" and cd["scope"] != "portable"), None)
    args = {"task": "run the weekly research and promote a candidate", "concerns": ["research-governance"],
            "limit": 12}
    calls = [msg("initialize", {"protocolVersion": "2025-11-25"}, 1),
             msg("tools/call", {"name": "eg_find_guidance", "arguments": args}, 2),
             msg("tools/call", {"name": "eg_find_guidance", "arguments": {**args, "scope": "portable"}}, 3),
             msg("tools/call", {"name": "eg_check_plan", "arguments": {"plan": args["task"],
                                                                        "concerns": args["concerns"]}}, 4)]
    for cwd, expect in ((repo, "all"), (sibling, "portable")):
        by_id, _, _ = exchange(calls, cwd=cwd)
        found = by_id.get(2, {}).get("result", {}).get("structuredContent", {})
        check(f"started in {cwd.name}: eg_find_guidance used scope {expect} and says why",
              found.get("scope", {}).get("used") == expect and found["scope"].get("why"), str(found.get("scope")))
        plan = by_id.get(4, {}).get("result", {}).get("structuredContent", {})
        check(f"started in {cwd.name}: eg_check_plan used scope {expect}",
              plan.get("scope", {}).get("used") == expect, str(plan.get("scope")))
        explicit = by_id.get(3, {}).get("result", {}).get("structuredContent", {})
        check(f"started in {cwd.name}: an explicit scope wins and is reported as passed",
              explicit.get("scope") == {"used": "portable", "why": "passed by the caller"}, str(explicit.get("scope")))
        ids = {c["id"] for c in found.get("cards", []) + found.get("dead_ends", [])} | \
              {m["id"] for m in found.get("menu", [])}
        cards = knowledge_fixture()[1].cards()
        leaked = [i for i in ids if cards[i]["scope"] != "portable"]
        if expect == "portable":
            check(f"started in {cwd.name}: no internal card in the answer", not leaked, str(leaked))
        elif internal:
            check(f"started in {cwd.name}: internal cards are served", bool(leaked),
                  f"internal: {sorted(leaked)[:3]}" if leaked else "none among " + str(sorted(ids))[:200])
    sibling.rmdir()
    base.rmdir()


def test_tool_errors_are_actionable() -> None:
    by_id, _, _ = exchange([msg("initialize", {"protocolVersion": "2025-11-25"}, 1),
                            msg("tools/call", {"name": "eg_get_card", "arguments": {"id": "rule-does-not-exist-x"}}, 2),
                            msg("tools/call", {"name": "eg_find_guidance", "arguments": {}}, 3),
                            msg("tools/call", {"name": "eg_list_cards", "arguments": {"type": "poem"}}, 4),
                            msg("tools/call", {"name": "eg_search", "arguments": {"query": "x", "limit": 999}}, 5),
                            msg("tools/call", {"name": "eg_nope", "arguments": {}}, 6),
                            msg("tools/call", {"name": "eg_retrieve", "arguments": {"queries": ["fine", "   "]}}, 7),
                            msg("tools/call", {"name": "eg_retrieve", "arguments": {"queries": ["q"] * 13}}, 8),
                            msg("tools/call", {"name": "eg_retrieve", "arguments": {"queries": []}}, 9),
                            msg("tools/call", {"name": "eg_retrieve", "arguments": {"queries": ["x" * 501]}}, 10)])
    for rid, hint in ((2, "eg_search"), (3, "task"), (4, "type"), (5, "limit"), (7, "query 2 is empty"),
                      (8, "queries"), (9, "queries"), (10, "queries")):
        result = by_id.get(rid, {}).get("result", {})
        check(f"bad arguments ({rid}) are a tool error the model can read",
              result.get("isError") is True and hint in text_of(by_id[rid]), text_of(by_id.get(rid, {}))[:120])
    check("an unknown tool is a protocol error -32602", by_id.get(6, {}).get("error", {}).get("code") == -32602)


# ── the response cap ───────────────────────────────────────────────────────────
def test_response_cap_in_process() -> None:
    """Force truncation with a small cap, in process, so the path is exercised
    whatever size the card set happens to be today."""
    import mcp_server
    session = mcp_server.Session()
    session.handle(msg("initialize", {"protocolVersion": "2025-11-25"}, 1))
    saved = mcp_server.RESPONSE_CAP
    try:
        mcp_server.RESPONSE_CAP = 1200
        schemas = {t["name"]: t.get("outputSchema") for t in mcp_server.tool_list("2025-11-25")}
        for name, args in (("eg_search", {"query": "check test oracle green done report", "limit": 25}),
                           ("eg_list_cards", {}),
                           ("eg_retrieve", {"queries": RETRIEVE_QUERIES}),
                           ("eg_find_guidance", {"task": "report done after tests pass",
                                                 "concerns": knowledge_fixture()[2], "limit": 12})):
            result = session.handle(msg("tools/call", {"name": name, "arguments": args}, 2))["result"]
            structured = result.get("structuredContent", {})
            check(f"cap: {name} respects a 1,200-character cap", content_chars(result) <= 1200,
                  str(content_chars(result)))
            if structured.get("truncated"):
                check(f"cap: {name} says it was truncated and points to eg_get_card",
                      "eg_get_card" in structured.get("note", ""))
            check(f"cap: {name} truncated output still matches its outputSchema",
                  not validate(structured, schemas[name]), "; ".join(validate(structured, schemas[name])[:2]))
        search = session.handle(msg("tools/call", {"name": "eg_search", "arguments":
                                                   {"query": "check test oracle green done report", "limit": 25}},
                                    3))["result"]["structuredContent"]
        check("cap: a broad search at a small cap is actually truncated", search.get("truncated") is True)
        demo = session.handle(msg("tools/call", {"name": "eg_demo", "arguments": {}}, 4))["result"]
        check("cap: a capability tool's text is capped too", content_chars(demo) <= 1200
              and "truncated" in demo["content"][0]["text"], str(content_chars(demo)))
    finally:
        mcp_server.RESPONSE_CAP = saved
    check(f"cap: the test's CAP matches the server's RESPONSE_CAP ({mcp_server.RESPONSE_CAP})",
          CAP == mcp_server.RESPONSE_CAP)
    # eg_get_cards over the cap: whole cards leave from the tail, with their checklist items, named in `omitted`
    _, kb0, _, _ = knowledge_fixture()
    big = sorted(kb0.cards(), key=lambda c: -len(json.dumps(kb0.cards()[c])))[:12]
    schema = {t["name"]: t.get("outputSchema") for t in mcp_server.tool_list("2025-11-25")}["eg_get_cards"]
    for cap in (mcp_server.RESPONSE_CAP, 6000):
        saved_cap = mcp_server.RESPONSE_CAP
        try:
            mcp_server.RESPONSE_CAP = cap
            res = session.handle(msg("tools/call", {"name": "eg_get_cards", "arguments": {"ids": big}}, 6))["result"]
        finally:
            mcp_server.RESPONSE_CAP = saved_cap
        sc = res["structuredContent"]
        kept = [c["id"] for c in sc["cards"]]
        whole = all("do" in c and "check" in c and "evidence" in c for c in sc["cards"])
        check(f"cap {cap}: eg_get_cards of the 12 largest cards fits, drops only whole tail cards, names them",
              content_chars(res) <= cap and whole and kept == big[:len(kept)]
              and sc.get("omitted", []) == big[len(kept):]
              and all(i["card"] in kept for i in sc["checklist"])
              and (not sc["truncated"] or "eg_get_cards again" in sc.get("note", "")),
              f"{content_chars(res)} chars, kept {len(kept)}, omitted {len(sc.get('omitted', []))}")
        check(f"cap {cap}: eg_get_cards still matches its outputSchema", not validate(sc, schema),
              "; ".join(validate(sc, schema)[:2]))
    check("cap 6000 really truncates eg_get_cards (the path above was exercised)", len(kept) < 12)
    # At the real cap, a full-size answer must arrive whole: six concerns, a long plan, default limit.
    _, kb, _, _ = knowledge_fixture()
    wide = [c["id"] for c in kb.concerns() if c.get("lead")][:6]
    plan = ("Backfill the orders table from the vendor feed, retry failed batches, verify row counts "
            "against the source, run the test suite, then report done to the owner with evidence. ") * 8
    for name, args in (("eg_check_plan", {"plan": plan, "task": plan[:200], "concerns": wide}),
                       ("eg_find_guidance", {"task": plan, "concerns": wide})):
        result = session.handle(msg("tools/call", {"name": name, "arguments": args}, 5))["result"]
        structured = result.get("structuredContent", {})
        check(f"cap: a full-size {name} (6 concerns, default limit) is not truncated",
              structured.get("truncated") is False and content_chars(result) <= CAP,
              f"{content_chars(result)} chars, truncated={structured.get('truncated')}")


def test_instructions_text() -> None:
    import mcp_server
    text = mcp_server.INSTRUCTIONS
    check("instructions begin with the exact reference-data sentence", text.startswith(PREFIX))
    rest = text[len(PREFIX):].strip()
    plan_part, _, harness_part = rest.partition("To RUN the harness")
    # v12 (retrieval-095, the best measured step): the catalogue leads; eg_retrieve and eg_check_plan stay named.
    check("the guidance part says how to use eg_catalogue, still names eg_retrieve and eg_check_plan, in under "
          "650 characters", all(w in plan_part for w in ("eg_catalogue", "eg_retrieve", "eg_check_plan"))
          and len(plan_part) < 650, str(len(plan_part)))
    check("the guidance part asks for risks first, every page, a mark on every card, and opening every yes plus "
          "at most two maybes", all(w in plan_part for w in ("three to six", "EVERY page", "yes, maybe or no",
                                                            "at most the two maybe", "eg_get_cards")))
    check("the harness part follows it and stays short (under 900 characters)",
          bool(harness_part) and len(harness_part) < 900, str(len(harness_part)))
    check("the first 512 characters (what Codex relies on) name the catalogue step, eg_catalogue, every page",
          "eg_catalogue" in text[:512] and "EVERY page" in text[:512])


def test_keep_review_descriptions() -> None:
    """Keep review 2026-10-03: what each kept tool says it is for. Behaviour is unchanged; these pin the words."""
    import mcp_capabilities as caps
    import mcp_server
    by_name = {t["name"]: t for t in mcp_server.TOOLS}
    retrieve = by_name["eg_retrieve"]["description"]
    check("eg_retrieve: described as a word lookup and the shortlist when the catalogue is over its reading budget",
          "word lookup" in retrieve and "over its reading budget" in retrieve, retrieve[:200])
    check("eg_retrieve: says picking cards for a task is done by reading eg_catalogue, not by it",
          "not the way to pick cards for a task" in retrieve and "eg_catalogue" in retrieve, retrieve[:300])
    check("eg_retrieve: no longer asks for a yes, maybe or no mark (that belongs to the catalogue)",
          "yes, maybe or no" not in retrieve, retrieve[-200:])
    rest = mcp_server.INSTRUCTIONS.partition("To RUN the harness")[0]
    check("instructions: eg_retrieve is only a word lookup, the shortlist when the catalogue is over budget",
          "eg_retrieve is only a word lookup" in rest and "over budget" in rest, rest[-300:])
    search = by_name["eg_search"]["description"]
    check("eg_search: says it is the only word lookup that reaches candidate, harness and basics cards",
          "only" in search and all(w in search for w in ("candidate", "harness", "basics")), search)
    route = by_name["eg_route_task"]
    check("eg_route_task: deprecated in its title and description, citing the zero measurement",
          "deprecated" in route["title"].lower() and route["description"].startswith("Deprecated")
          and "Null 2" in route["description"], route["title"] + " | " + route["description"][:160])
    check("eg_route_task: still has its handler (kept working)", "eg_route_task" in caps.HANDLERS)
    classic = by_name["eg_route_classic"]["description"]
    check("eg_route_classic: no longer sends the agent to eg_route_task without saying it is deprecated",
          "use eg_route_task" not in classic and "deprecated" in classic, classic)
    notes = by_name["eg_notes_bank"]
    check("eg_notes_bank: process memory, not lessons to paste into a brief",
          "process memory" in notes["description"] and "ready to paste" not in notes["description"]
          and "Measured lessons" not in notes["title"], notes["title"] + " | " + notes["description"][:200])


# ── P2: root confinement ───────────────────────────────────────────────────────
def _tool_names(env_roots, cwd=None) -> set:
    by_id, _, _ = exchange([msg("initialize", {"protocolVersion": "2025-11-25"}, 1), msg("tools/list", {}, 2)],
                           env_roots=env_roots, cwd=cwd)
    return {t["name"] for t in by_id.get(2, {}).get("result", {}).get("tools", [])}


def _oracle_calls(repos: list[str], env_roots, cwd=None) -> tuple[dict, float]:
    names = _tool_names(env_roots, cwd)
    tool = "eg_oracle_plan" if "eg_oracle_plan" in names else "oracle_plan"
    messages = [msg("initialize", {"protocolVersion": "2025-11-25"}, 1)]
    messages += [msg("tools/call", {"name": tool, "arguments": {"repo": r}}, 10 + i) for i, r in enumerate(repos)]
    by_id, _, elapsed = exchange(messages, env_roots=env_roots, cwd=cwd, timeout=400)
    return by_id, elapsed


def _refused_by_roots(response: dict) -> bool:
    body = text_of(response)
    return (response.get("result", {}).get("isError") is True
            and ("allowed root" in body or "home directory" in body or "drive" in body))


def _junction(link: Path, target: Path) -> bool:
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError, AttributeError):
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        return r.returncode == 0


def test_p2_root_confinement() -> None:
    with tempfile.TemporaryDirectory() as raw:
        base = Path(raw)
        allowed = base / "allowed"
        project = allowed / "proj"
        (project / "tests").mkdir(parents=True)
        (project / "tests" / "test_a.py").write_text("assert True\n", encoding="utf-8")
        outside = base / "outside"
        (outside / "tests").mkdir(parents=True)
        (outside / "tests" / "test_secret.py").write_text("assert True\n", encoding="utf-8")
        link = project / "escape"
        has_link = _junction(link, outside)
        home = str(Path.home())
        drive = Path(raw).anchor or "/"
        repos = [str(project), str(outside), home, drive] + ([str(link)] if has_link else [])
        by_id, _ = _oracle_calls(repos, env_roots=str(allowed))
        check("P2: a repo inside an allowed root is served", "ORACLE PLAN:" in text_of(by_id.get(10, {})),
              text_of(by_id.get(10, {}))[:120])
        check("P2: a repo outside every allowed root is refused", _refused_by_roots(by_id.get(11, {})),
              text_of(by_id.get(11, {}))[:120])
        check("P2: the home directory is refused", _refused_by_roots(by_id.get(12, {})),
              text_of(by_id.get(12, {}))[:120])
        check("P2: a drive root is refused", _refused_by_roots(by_id.get(13, {})),
              text_of(by_id.get(13, {}))[:120])
        if has_link:
            check("P2: a junction inside a root that points outside is refused",
                  _refused_by_roots(by_id.get(14, {})), text_of(by_id.get(14, {}))[:120])
        else:
            check("P2: junction case skipped (no symlink/junction privilege)", True)
        leaked = [str(outside), str(allowed), raw]
        check("P2: refusals do not echo any path", not any(
            p in text_of(by_id.get(i, {})) for i in (11, 12, 13, 14) for p in leaked))

        # Default root: the working directory at start-up, when the variable is unset.
        by_id, _ = _oracle_calls([str(project), str(outside)], env_roots=None, cwd=project)
        check("P2: with no AWBP_MCP_ROOTS the start-up directory is the root",
              "ORACLE PLAN:" in text_of(by_id.get(10, {})), text_of(by_id.get(10, {}))[:120])
        check("P2: with no AWBP_MCP_ROOTS a sibling directory is refused",
              _refused_by_roots(by_id.get(11, {})), text_of(by_id.get(11, {}))[:120])

        # Roots that are too wide are rejected as roots, so nothing is served.
        for label, value in (("the home directory", home), ("a drive root", drive)):
            by_id, _ = _oracle_calls([str(project)], env_roots=value)
            body = text_of(by_id.get(10, {}))
            check(f"P2: {label} is rejected as a root (fails closed)",
                  by_id.get(10, {}).get("result", {}).get("isError") is True and "no allowed roots" in body,
                  body[:120])


def test_p2_root_rules_in_process() -> None:
    """The root rules one by one, including the two a host's launch directory can trip."""
    import safe_paths
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if os.name == "nt" and windir and Path(windir, "System32").is_dir():
        root, reason = safe_paths.validate_root(str(Path(windir, "System32")))
        check("P2: System32 (a host's launch directory) is rejected as a root", root is None, reason)
    with tempfile.TemporaryDirectory() as raw:
        fake_home = Path(raw).resolve()
        (fake_home / ".codex" / "proj").mkdir(parents=True)
        (fake_home / "code" / "proj").mkdir(parents=True)
        saved = safe_paths.home
        try:
            safe_paths.home = lambda: fake_home
            root, reason = safe_paths.validate_root(str(fake_home / ".codex" / "proj"))
            check("P2: a folder inside a hidden home folder is rejected as a root", root is None, reason)
            root, _ = safe_paths.validate_root(str(fake_home / "code" / "proj"))
            check("P2: an ordinary project folder under home is accepted as a root", root is not None)
            root, reason = safe_paths.validate_root(str(fake_home))
            check("P2: home itself is rejected as a root", root is None, reason)
            roots, rejected = safe_paths.allowed_roots(
                f"{fake_home / 'code' / 'proj'};{fake_home};;{fake_home / 'missing'}")
            check("P2: AWBP_MCP_ROOTS is split on ';' and bad entries are dropped, not widened",
                  roots == [fake_home / "code" / "proj"] and len(rejected) == 2, f"{roots} {rejected}")
        finally:
            safe_paths.home = saved
    for text, label in (("\\\\server\\share\\x", "UNC"), ("C:relative", "drive-relative"),
                        ("C:\\x\\file.txt:stream", "alternate data stream"), ("C:\\x\\NUL", "reserved name"),
                        ("C:\\x\\a\x00b", "NUL byte")):
        if os.name == "nt" or label in ("UNC", "NUL byte"):
            check(f"P2: a {label} path is refused before touching the disk",
                  safe_paths.lexical_problem(text, "repo") is not None)


# ── P1: the walk is bounded ────────────────────────────────────────────────────
def _write_tree(root: Path, dirs: int, files_per_dir: int) -> None:
    for d in range(dirs):
        folder = root / f"d{d:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        for f in range(files_per_dir):
            fd = os.open(folder / f"f{f:04d}.txt", os.O_CREAT | os.O_WRONLY)
            os.close(fd)


def test_p1_walk_is_bounded() -> None:
    try:
        import oracle_plan
        bounded = getattr(oracle_plan, "walk_bounded", None)
    except Exception as exc:                            # noqa: BLE001
        bounded = None
        check("P1: oracle_plan imports", False, type(exc).__name__)
    with tempfile.TemporaryDirectory() as raw:
        small = Path(raw) / "small"
        _write_tree(small, 5, 40)
        if bounded is None:
            check("P1: oracle_plan.walk_bounded exists (entry and depth caps)", False, "missing")
        else:
            files, info = bounded(small, max_entries=50, max_depth=32)
            check("P1: the entry cap stops the walk and says truncated",
                  info.get("truncated") is True and len(files) <= 50, str(info))
            deep = Path(raw) / "deep"
            chain = deep
            for _ in range(12):
                chain = chain / "d"
            chain.mkdir(parents=True)
            (chain / "x.py").write_text("", encoding="utf-8")
            files, info = bounded(deep, max_entries=10_000, max_depth=5)
            check("P1: the depth cap stops the descent and says truncated",
                  info.get("truncated") is True and not files, str(info))
            files, info = bounded(small, max_entries=10_000, max_depth=32)
            check("P1: an ordinary tree is walked in full and not marked truncated",
                  info.get("truncated") is False and len(files) == 200, str(info))

    # End to end on a generated tree larger than the default cap.
    with tempfile.TemporaryDirectory() as raw:
        allowed = Path(raw)
        big = allowed / "big"
        entries = getattr(__import__("oracle_plan"), "WALK_MAX_ENTRIES", 20_000)
        per_dir = 1000
        _write_tree(big, entries // per_dir + 2, per_dir)
        by_id, elapsed = _oracle_calls([str(big)], env_roots=str(allowed))
        body = text_of(by_id.get(10, {}))
        tail = {}
        if "{" in body:
            try:
                tail = json.loads(body[body.rindex("\n{") + 1:] if "\n{" in body else body[body.index("{"):])
            except ValueError:
                tail = {}
        check("P1: a tree over the cap is reported truncated: true", tail.get("truncated") is True,
              body[-200:])
        check("P1: the report says the counts are a lower bound", "TRUNCATED" in body)
        check("P1: the call finishes well under the 60s tool timeout", elapsed < 40, f"{elapsed:.1f}s")


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    only_security = bool(argv) and argv[0] == "security"
    if not only_security:
        test_validator_itself()
        tools_by_version: dict = {}
        test_legacy_versions_end_to_end(tools_by_version)
        test_legacy_negotiation_fallbacks()
        test_before_initialize()
        test_batches_rejected()
        test_modern_era(tools_by_version)
        test_field_gating(tools_by_version)
        test_wrappers_match_knowledge_py()
        test_default_scope()
        test_tool_errors_are_actionable()
        test_response_cap_in_process()
        test_instructions_text()
        test_keep_review_descriptions()
    test_p2_root_confinement()
    test_p2_root_rules_in_process()
    test_p1_walk_is_bounded()

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
