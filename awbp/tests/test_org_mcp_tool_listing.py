#!/usr/bin/env python3
"""Org readiness, item 5: tools/list does not load tools that are useless where the server runs.

Nine capability tools read only this server's own Earned Green checkout (their
descriptions say "Earned Green repository only"). tools/list sent all 34 tools, about
45k characters, into every session in every repository. These checks demand, over real
stdio against a freshly spawned server:

  outside the checkout   the nine are not listed by default (the same test
                         default_scope uses), and the list is smaller for it
  AWBP_MCP_ALL_TOOLS=1   lists them all
  inside the checkout    lists them all
  eg_status              says which tools are hidden and how to list them
  the flag               every tool whose description says "Earned Green repository
                         only" carries eg_only, and no other

    python -B awbp/tests/test_org_mcp_tool_listing.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

import mcp_capabilities as caps    # noqa: E402

SERVER = ROOT / "mcp_server.py"
ENV_ALL = "AWBP_MCP_ALL_TOOLS"
EG_ONLY = {"eg_claims_ledger", "eg_resolve_model", "eg_notes_bank", "eg_vault_hygiene", "eg_doctor",
           "eg_handoff_check", "eg_model_refresh_plan", "eg_objective_check", "eg_route_classic"}
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def exchange(cwd: Path, show_all: str | None, extra: list[dict] | None = None) -> dict:
    env = dict(os.environ)
    env.pop(ENV_ALL, None)
    env.pop("AWBP_MCP_ROOTS", None)
    if show_all is not None:
        env[ENV_ALL] = show_all
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}] + (extra or [])
    payload = "".join(json.dumps(m) + "\n" for m in messages).encode("utf-8")
    done = subprocess.run([sys.executable, "-B", str(SERVER)], input=payload, capture_output=True, env=env,
                          cwd=str(cwd), timeout=300)
    out = {}
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        if line.strip():
            message = json.loads(line)
            out[message.get("id")] = message
    return out


def names(by_id: dict) -> list[str]:
    return [t["name"] for t in by_id.get(2, {}).get("result", {}).get("tools", [])]


def size(by_id: dict) -> int:
    return len(json.dumps(by_id.get(2, {}).get("result", {})))


def test_flag_matches_descriptions() -> None:
    flagged = {spec["name"] for spec in caps.SPECS if spec.get("eg_only")}
    worded = {spec["name"] for spec in caps.SPECS if caps.EG_ONLY in spec["description"]}
    check("flag: eg_only is set on exactly the tools whose description says so", flagged == worded,
          str(flagged ^ worded))
    check("flag: they are the nine the audit named", flagged == EG_ONLY, str(flagged ^ EG_ONLY))


def test_listing_by_place_and_variable() -> None:
    status_call = [{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "eg_status", "arguments": {}}},
                   {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                    "params": {"name": "eg_claims_ledger", "arguments": {}}}]
    with tempfile.TemporaryDirectory() as raw:
        outside = Path(raw).resolve()
        default = exchange(outside, None, status_call)
        listed = set(names(default))
        check("outside: tools/list answered", bool(listed), str(default.get(2))[:200])
        check("outside: none of the nine Earned-Green-only tools is listed by default", not listed & EG_ONLY,
              str(sorted(listed & EG_ONLY)))
        check("outside: every other tool is still listed", len(listed) >= 25 and "eg_oracle_plan" in listed
              and "eg_check_plan" in listed, str(len(listed)))
        everything = exchange(outside, "1")
        check(f"outside with {ENV_ALL}=1: all of them are listed", EG_ONLY <= set(names(everything)),
              str(sorted(EG_ONLY - set(names(everything)))))
        check("outside: the default list is smaller than the full one", size(default) < size(everything),
              f"{size(default)} vs {size(everything)}")
        off = exchange(outside, "0")
        check(f"outside with {ENV_ALL}=0: still hidden", not set(names(off)) & EG_ONLY)
        status = default.get(3, {}).get("result", {}).get("structuredContent", {})
        tools = status.get("tools") or {}
        check("eg_status: says which tools are hidden", set(tools.get("hidden") or []) == EG_ONLY, str(tools)[:300])
        check("eg_status: says how to list them", ENV_ALL in json.dumps(tools), str(tools)[:300])
        ledger = default.get(4, {}).get("result", {})
        check("outside: a hidden tool can still be called by name (a list cached elsewhere keeps working)",
              "content" in ledger, str(default.get(4))[:200])
    inside = exchange(REPO, None)
    check("inside the checkout: all of them are listed by default", EG_ONLY <= set(names(inside)),
          str(sorted(EG_ONLY - set(names(inside)))))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_flag_matches_descriptions, test_listing_by_place_and_variable):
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
