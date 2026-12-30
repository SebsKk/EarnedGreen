#!/usr/bin/env python3
"""Parity: the MCP server stays in line with the repository it serves.

Enumerates this repository's capabilities MECHANICALLY, from the code, not from
a list someone keeps:

    cli:awbp <sub>        every subcommand of awbp.py's argparse parser
    py:<module>           every awbp/*.py with a __main__ entry (awbp.py aside:
    py:<module> <sub>     its CLI is enumerated above), one id per argparse
                          subcommand found in its source when it has any
    ps1:<dir>/<name>.ps1  every tools/*.ps1 and awbp/*.ps1

and fails when any of them is neither covered by a tool (the tool's `covers`)
nor listed in awbp/mcp_exclusions.json with a reason. It also fails when the
registry, a tool's `covers`, or a `read_only_form` names something that no
longer exists, when an id is both exposed and excluded, when a tool the server
lists has no worker handler, and when an enumeration copied into a tool schema
drifts from the module it was copied from.

The checker is a pure function, and `test_checker_goes_red` proves it fails on
each kind of drift, so a green here is not a checker that cannot fire.

    python tests/test_mcp_parity.py
    python tests/test_mcp_parity.py --list      # print the capability table

Standard library only. Same direct-run style as the other suites.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]           # awbp/
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

REGISTRY = ROOT / "mcp_exclusions.json"
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


# ── the repository's capabilities, enumerated from the code ─────────────────────
_MAIN = re.compile(r"^if __name__ == [\"']__main__[\"']", re.M)
_SUBPARSER = re.compile(r"\.add_parser\(\s*[\"']([\w-]+)[\"']")


def cli_subcommands(awbp_dir: Path) -> list[str]:
    spec = importlib.util.spec_from_file_location("awbp_cli_parity", awbp_dir / "awbp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for action in module.build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return sorted(action.choices)
    return []


def enumerate_capabilities(awbp_dir: Path = ROOT) -> list[str]:
    repo = awbp_dir.parent
    ids = [f"cli:awbp {name}" for name in cli_subcommands(awbp_dir)]
    for path in sorted(awbp_dir.glob("*.py")):
        if path.name == "awbp.py":
            continue
        source = path.read_text(encoding="utf-8", errors="replace")
        if not _MAIN.search(source):
            continue
        subs = _SUBPARSER.findall(source)
        ids += [f"py:{path.stem} {sub}" for sub in subs] if subs else [f"py:{path.stem}"]
    for folder in ("tools", "awbp"):
        ids += [f"ps1:{folder}/{p.name}" for p in sorted((repo / folder).glob("*.ps1"))]
    return ids


def function_exists(awbp_dir: Path, ident: str) -> bool:
    """`fn:module.function`: the module file exists and defines that function."""
    match = re.fullmatch(r"fn:(\w+)\.(\w+)", ident)
    if not match:
        return False
    path = awbp_dir / f"{match.group(1)}.py"
    return path.is_file() and re.search(rf"^def {match.group(2)}\(", path.read_text(encoding="utf-8"), re.M) is not None


# ── the checker ─────────────────────────────────────────────────────────────────
def parity_problems(enumerated: list[str], registry: dict, covers: dict[str, list[str]],
                    worker_tools: set[str], awbp_dir: Path = ROOT) -> list[str]:
    """Everything that is out of line, as sentences. [] means in line."""
    problems: list[str] = []
    known = set(enumerated)
    categories = set((registry.get("categories") or {}).keys())
    excluded: dict[str, dict] = {}
    for entry in registry.get("excluded", []):
        ident = entry.get("id")
        if not isinstance(ident, str):
            problems.append(f"registry entry without an id: {entry!r:.80}")
            continue
        if ident in excluded:
            problems.append(f"registry lists {ident!r} twice")
        excluded[ident] = entry
        if ident not in known:
            problems.append(f"registry excludes {ident!r}, which no longer exists in the repository")
        if entry.get("category") not in categories:
            problems.append(f"registry entry {ident!r} has an unknown category {entry.get('category')!r}")
        if not str(entry.get("reason") or "").strip():
            problems.append(f"registry entry {ident!r} gives no reason")
        form = entry.get("read_only_form")
        for one in (form if isinstance(form, list) else [] if form is None else [form]):
            if one not in covers:
                problems.append(f"registry entry {ident!r} names read_only_form {one!r}, which is not a tool")

    exposed: dict[str, str] = {}
    for tool, ids in covers.items():
        for ident in ids:
            if ident.startswith("fn:"):
                if not function_exists(awbp_dir, ident):
                    problems.append(f"tool {tool} covers {ident!r}, which no longer exists")
                continue
            if ident not in known:
                problems.append(f"tool {tool} covers {ident!r}, which no longer exists in the repository")
            exposed.setdefault(ident, tool)
    for ident in sorted(set(exposed) & set(excluded)):
        problems.append(f"{ident!r} is both exposed (by {exposed[ident]}) and excluded")
    for ident in enumerated:
        if ident not in exposed and ident not in excluded:
            problems.append(f"capability {ident!r} is neither exposed as a tool nor listed in "
                            f"mcp_exclusions.json: expose it read-only or record why not")
    for tool in sorted(set(covers) - worker_tools):
        problems.append(f"tool {tool} is listed by the server but has no handler")
    for tool in sorted(worker_tools - set(covers)):
        problems.append(f"handler {tool} exists but the server does not list it")
    return problems


def live_inputs():
    import mcp_server
    import mcp_worker
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    covers = {tool["name"]: mcp_server.tool_covers(tool["name"]) for tool in mcp_server.TOOLS}
    handled = set(mcp_worker.HANDLERS) | set(mcp_server.KNOWLEDGE_TOOLS)
    return enumerate_capabilities(ROOT), registry, covers, handled, mcp_server


# ── tests ───────────────────────────────────────────────────────────────────────
def test_enumeration_is_real() -> None:
    ids = enumerate_capabilities(ROOT)
    check("enumeration finds the awbp CLI subcommands",
          {"cli:awbp status", "cli:awbp init", "cli:awbp mcp"} <= set(ids))
    check("enumeration finds module subcommands", {"py:spec_synthesis validate", "py:spec_synthesis compile"} <= set(ids))
    check("enumeration finds tools/*.ps1", "ps1:tools/doctor.ps1" in ids and "ps1:tools/route.ps1" in ids)
    check("enumeration has no duplicates", len(ids) == len(set(ids)))
    check("enumeration is not trivially small", len(ids) >= 60, str(len(ids)))


def test_server_is_in_line_with_the_repository() -> None:
    enumerated, registry, covers, handled, _server = live_inputs()
    problems = parity_problems(enumerated, registry, covers, handled)
    check("every capability is exposed or excluded, and nothing stale is named", not problems,
          "; ".join(problems[:6]))
    worker_tools = [t["name"] for t in _server.TOOLS if t["kind"] == "worker"]
    check("every capability tool says which repository capability it covers",
          all(covers[name] for name in worker_tools),
          str([n for n in worker_tools if not covers[n]]))


def test_checker_goes_red() -> None:
    """The red proof, in memory: each kind of drift is caught."""
    enumerated, registry, covers, handled, _server = live_inputs()
    base = parity_problems(enumerated, registry, covers, handled)

    dropped = copy.deepcopy(registry)
    victim = dropped["excluded"].pop(0)["id"]
    found = parity_problems(enumerated, dropped, covers, handled)
    check("RED: removing a registry entry is caught", any(victim in p for p in found) and len(found) > len(base),
          victim)

    found = parity_problems(enumerated + ["ps1:tools/brand-new.ps1"], registry, covers, handled)
    check("RED: a new capability nobody decided about is caught",
          any("brand-new" in p for p in found))

    stale = copy.deepcopy(registry)
    stale["excluded"].append({"id": "py:gone_module", "category": "writes-files", "reason": "x"})
    check("RED: a registry entry for something deleted is caught",
          any("gone_module" in p for p in parity_problems(enumerated, stale, covers, handled)))

    bad = copy.deepcopy(covers)
    bad["eg_repo_status"] = bad["eg_repo_status"] + ["py:vanished", "fn:project_detect.vanished"]
    found = parity_problems(enumerated, registry, bad, handled)
    check("RED: a tool covering something deleted is caught",
          any("py:vanished" in p for p in found) and any("fn:project_detect.vanished" in p for p in found))

    both = copy.deepcopy(covers)
    both["eg_doctor"] = both["eg_doctor"] + [registry["excluded"][-1]["id"]]
    check("RED: an id both exposed and excluded is caught",
          any("both exposed" in p for p in parity_problems(enumerated, registry, both, handled)))

    form = copy.deepcopy(registry)
    form["excluded"][0]["read_only_form"] = "eg_no_such_tool"
    check("RED: a read_only_form naming a missing tool is caught",
          any("eg_no_such_tool" in p for p in parity_problems(enumerated, form, covers, handled)))

    check("RED: a listed tool without a handler is caught",
          any("no handler" in p for p in parity_problems(enumerated, registry, covers, handled - {"eg_facts"})))


def test_schema_enumerations_match_the_modules() -> None:
    """Enums copied into input schemas: fail when the source moves on."""
    import adaptive_router
    import execution_strategy
    import mcp_capabilities as caps
    import notes_bank
    import oracle_plan
    check("strategy enum matches execution_strategy.STRATEGIES",
          caps.STRATEGY_NAMES == sorted(execution_strategy.STRATEGIES), str(sorted(execution_strategy.STRATEGIES)))
    check("force_mode enum matches adaptive_router.MODE_RANK",
          caps.ROUTE_MODES == sorted(adaptive_router.MODE_RANK), str(sorted(adaptive_router.MODE_RANK)))
    check("oracle source enum matches oracle_plan.RANK",
          caps.ORACLE_SOURCES == sorted(oracle_plan.RANK), str(sorted(oracle_plan.RANK)))
    verdicts = sorted(set(re.findall(r'verdict = "([A-Z]+)"', (ROOT / "oracle_plan.py").read_text(encoding="utf-8"))))
    check("oracle verdict enum matches the verdicts oracle_plan emits", caps.ORACLE_VERDICTS == verdicts, str(verdicts))
    check("audience enum matches notes_bank._AUDIENCES",
          caps.NOTE_AUDIENCES == sorted(notes_bank._AUDIENCES), str(sorted(notes_bank._AUDIENCES)))
    models = json.loads((REPO / "Models" / "profiles.json").read_text(encoding="utf-8-sig"))
    check("profile enum is read live from Models/profiles.json",
          caps.PROFILE_IDS == sorted(p["id"] for p in models["profiles"]))
    import coverage_manifest
    import knowledge
    import resolve_capability_profile
    # Compares the copy the schemas really use (caps.RISK_LEVELS), not a literal kept in this test.
    check("risk enum matches resolve_capability_profile.RISK",
          sorted(caps.RISK_LEVELS) == sorted(resolve_capability_profile.RISK), str(sorted(resolve_capability_profile.RISK)))
    used = {spec["name"]: spec["inputSchema"]["properties"]["risk"]["enum"] for spec in caps.SPECS
            if "risk" in spec["inputSchema"]["properties"]}
    check("every risk argument uses RISK_LEVELS", used and all(v == caps.RISK_LEVELS for v in used.values()), str(used))
    check("oracle source enum matches coverage_manifest.VALID_PROVENANCE",
          caps.ORACLE_SOURCES == sorted(coverage_manifest.VALID_PROVENANCE), str(sorted(coverage_manifest.VALID_PROVENANCE)))
    ladder = re.search(r"\(([^)]*=\d[^)]*)\)", caps.SPEC_BY_NAME["eg_oracle_plan"]["description"]).group(1)
    ranks = {}
    for group in ladder.split(","):
        names, _, rank = group.strip().partition("=")
        for name in names.split("/"):
            ranks["authored" if name == "agent-authored" else name] = int(rank)
    check("the ladder eg_oracle_plan's description prints matches coverage_manifest.PROVENANCE_RANK",
          all(coverage_manifest.PROVENANCE_RANK.get(name) == rank for name, rank in ranks.items()) and len(ranks) >= 4,
          str(ranks))
    check("knowledge.AWBP_SUBCOMMANDS (the runnable-command rule for cards) matches the awbp CLI",
          sorted(knowledge.AWBP_SUBCOMMANDS.split("|")) == cli_subcommands(ROOT),
          str(sorted(set(knowledge.AWBP_SUBCOMMANDS.split("|")) ^ set(cli_subcommands(ROOT)))))


def test_descriptions_say_what_they_are() -> None:
    import mcp_capabilities as caps
    for spec in caps.SPECS:
        name, text = spec["name"], spec["description"]
        check(f"{name}: description says it is read-only", "Read-only" in text)
        check(f"{name}: input schema is strict", spec["inputSchema"].get("additionalProperties") is False)
        if spec.get("powershell"):
            check(f"{name}: says what happens without PowerShell", "NOT AVAILABLE ON THIS PLATFORM" in text)
            script = next((c for c in spec["covers"] if c.startswith("ps1:")), None)
            check(f"{name}: its script exists", bool(script) and (REPO / script[4:]).is_file(), str(script))
        check(f"{name}: no em dash in the description", "—" not in text)
    eg_only = {"eg_claims_ledger", "eg_resolve_model", "eg_notes_bank", "eg_vault_hygiene", "eg_doctor",
               "eg_handoff_check", "eg_model_refresh_plan", "eg_objective_check", "eg_route_classic"}
    for name in sorted(eg_only):
        check(f"{name}: says it is Earned Green repository only",
              "Earned Green repository only" in caps.SPEC_BY_NAME[name]["description"])


def test_every_capability_tool_is_classified_for_target_content() -> None:
    """Red-team round 2, F1: every capability (worker) tool is classified as
    echoing target-repository content or not, so none can forget the frame.
    test_mcp_capabilities.py proves the True ones are framed and the False ones not."""
    import mcp_capabilities as caps
    import mcp_server
    table = getattr(caps, "ECHOES_TARGET_CONTENT", None)
    check("F1: mcp_capabilities has an echoes-target-content classification", isinstance(table, dict))
    table = table if isinstance(table, dict) else {}
    worker_tools = {t["name"] for t in mcp_server.TOOLS if t["kind"] == "worker"}
    missing = sorted(worker_tools - set(table))
    stale = sorted(set(table) - worker_tools)
    check("F1: every capability tool is classified (echoes target content: yes/no)", not missing, str(missing))
    check("F1: the classification names no tool that is gone", not stale, str(stale))
    check("F1: every classification is a plain yes/no", all(isinstance(v, bool) for v in table.values()))
    knowledge = {t["name"] for t in mcp_server.TOOLS if t["kind"] == "knowledge"}
    check("F1: knowledge tools (Earned Green's own cards) are out of scope", not (knowledge & set(table)))
    default = getattr(caps, "echoes_target_content", None)
    check("F1 RED: an unclassified tool is framed by default, not passed through",
          callable(default) and default("eg_brand_new_tool") is True)
    for name in ("eg_host_rules", "eg_facts", "eg_repo_status", "eg_commit_miner", "eg_api_catalog",
                 "eg_detect_project", "eg_validate_spec"):
        check(f"F1: {name} is classified as echoing target content", table.get(name) is True)


def print_table() -> None:
    enumerated, registry, covers, _handled, _server = live_inputs()
    by_id = {e["id"]: e for e in registry["excluded"]}
    exposed = {i: t for t, ids in covers.items() for i in ids}
    for ident in enumerated:
        if ident in exposed:
            print(f"  EXPOSED   {ident:<40} {exposed[ident]}")
        elif ident in by_id:
            print(f"  excluded  {ident:<40} {by_id[ident]['category']}: {by_id[ident]['reason'][:70]}")
        else:
            print(f"  MISSING   {ident}")


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if argv and argv[0] == "--list":
        print_table()
        return 0
    test_enumeration_is_real()
    test_server_is_in_line_with_the_repository()
    test_checker_goes_red()
    test_schema_enumerations_match_the_modules()
    test_descriptions_say_what_they_are()
    test_every_capability_tool_is_classified_for_target_content()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
