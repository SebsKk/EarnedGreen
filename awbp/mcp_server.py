#!/usr/bin/env python3
"""Earned Green over MCP (server v2): the knowledge layer and the instrument.

    python -B awbp/awbp.py mcp        # speaks MCP over stdio
    python -B awbp/awbp.py mcp --tools

KNOWLEDGE TOOLS (in process; pure reads of Knowledge/data through knowledge.py):

    eg_status            release, card count, the knowledge check split into broken
                         data and drift, the runnable awbp command (`cli`), the
                         allowed roots, and which tools are hidden from tools/list
    eg_list_concerns     the problem types an agent picks from
    eg_catalogue         every current task card's line (id, title, when, summary), paged: the way to
                         find guidance (the agent reads every page and judges every card)
    eg_retrieve          the agent's queries (task, risks, imagined failure) fused into the
                         top 30 cards, each with the situation it matched: a word lookup and
                         the shortlist when the catalogue is over its reading budget
    eg_find_guidance     the menu of cards for a task, the chosen concerns' first
    eg_check_plan        the same menu for a plan, plus the checklist to answer
    eg_get_card          one card in full, with its sources
    eg_get_cards         up to 12 cards in working form, with their checklist
    eg_list_cards        card ids and titles, filterable
    eg_search            plain word search over every card, candidate, harness and basics
                         cards included
    eg_repo_setup        the plan of what a repository set up with Earned Green gets
                         (awbp/repo_setup.py, the one setup planner): files, content, sha256
                         and create, update, same or conflict, from a description of the
                         target the agent sends; it writes nothing, the agent writes the plan

CAPABILITY TOOLS (in a child process, mcp_worker.py; spec, handler and validator
in mcp_capabilities.py): every capability of this repository that is safe to
expose read-only, each hard-wired to the one mode the exposure audit proved
read-only. What is NOT exposed, with the reason, is listed in
mcp_exclusions.json, and tests/test_mcp_parity.py fails when the two drift from
the repository.

    eg_oracle_plan eg_host_rules eg_check_calibration eg_coverage_manifest eg_demo
    eg_repo_status eg_facts eg_api_catalog eg_predicate_selftest eg_commit_miner
    eg_route_task eg_compile_objective eg_validate_spec eg_execution_strategy
    eg_detect_project eg_verify_suite eg_process_metrics

  Earned Green repository only (they read this server's own checkout, not your
  project; `eg_only` in their spec):

    eg_claims_ledger eg_resolve_model eg_notes_bank eg_vault_hygiene eg_doctor
    eg_handoff_check eg_model_refresh_plan eg_objective_check eg_route_classic

  tools/list leaves these nine out when the server was started outside the Earned
  Green checkout (the same test default_scope uses), which keeps about 10k
  characters out of every session in another repository. They stay callable by
  name. Set AWBP_MCP_ALL_TOOLS=1 to list them everywhere; eg_status says which
  tools are hidden.

RESOURCES: earnedgreen://index (capped at the response cap), earnedgreen://concerns,
earnedgreen://card/{id}.

THE HARNESS IS NOT HERE. init, task, check, probe, the pre-submit gate and
task --finish write into the repository or run its tests, so they are commands,
not tools. INSTRUCTIONS and eg_status give the runnable command (`cli`,
eg_paths.cli_command()) with the real path: the local agent needs it to run
them, it is the path the host itself launched, and no caller argument shapes it.
Every other answer keeps the path redaction (mcp_capabilities.redact).

PROTOCOL, BOTH ERAS (every decision cites its spec page in MCP-PROTOCOL-NOTES.md):
  legacy   `initialize` negotiates 2024-11-05, 2025-06-18 or 2025-11-25 (the
           requested one is echoed; anything else is answered 2025-11-25).
           2025-03-26 is deliberately not offered, so a JSON-RPC batch is never
           valid and always gets an error. Before initialize only `ping` and
           `server/discover` are answered.
  modern   2026-07-28, stateless: `server/discover`, and every request carrying
           `_meta["io.modelcontextprotocol/protocolVersion"]`. An unsupported
           version gets -32022 with {supported, requested}.
  Fields are gated on the version in use: annotations from 2025-03-26 (so
  2025-06-18 up here), title/outputSchema/structuredContent from 2025-06-18,
  resultType/ttlMs/cacheScope/_meta serverInfo only in 2026-07-28. server/discover
  (its instructions carry this machine's runnable command) and tools/list (it
  depends on where the server was started) are cacheScope "private"; resources
  stay "public".

WHY NO DEPENDENCIES. JSON-RPC 2.0 over stdio, one message per line, implemented
directly: a tool whose argument is "your green is worth what its oracle is worth"
cannot ask for a dependency tree first. Standard library only.

WHAT IT WILL NOT DO. Nothing here writes to any repository, runs tests, or makes
a network or provider call. Repository-taking tools are confined to the allowed
roots (safe_paths.py), git runs through safe_git.py, capability tools run in a
child process under a hard timeout, errors are short and path-free, and no
bytecode is written (-B / sys.dont_write_bytecode). A capability answer that
carries text from a target repository starts with an UNTRUSTED CONTENT line
(framed once, in mcp_worker.dispatch; the classification is
mcp_capabilities.ECHOES_TARGET_CONTENT).
"""
from __future__ import annotations

import sys

# No __pycache__ is written into the repository by this process, and workers are
# launched with -B for the same reason. Set before importing anything of ours.
sys.dont_write_bytecode = True

import json                        # noqa: E402
import os                          # noqa: E402
import re                         # noqa: E402
import subprocess                  # noqa: E402
import time                        # noqa: E402
from pathlib import Path           # noqa: E402

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import eg_paths                    # noqa: E402
import knowledge                   # noqa: E402
import mcp_capabilities            # noqa: E402
import safe_paths                  # noqa: E402

_WORKER = HERE / "mcp_worker.py"
REPO = HERE.parent

# ── versions ────────────────────────────────────────────────────────────────────
LEGACY_VERSIONS = ("2025-11-25", "2025-06-18", "2024-11-05")
LATEST_LEGACY = "2025-11-25"
MODERN_VERSIONS = ("2026-07-28",)
PROTOCOL_VERSION = LATEST_LEGACY          # what a legacy client is offered by default

META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_SERVER = "io.modelcontextprotocol/serverInfo"

UNSUPPORTED_VERSION = -32022              # 2026-07-28 UnsupportedProtocolVersionError
INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL = -32600, -32601, -32602, -32603
LEGACY_RESOURCE_NOT_FOUND = -32002        # 2025-11-25 and earlier; 2026-07-28 uses -32602

TOOL_TIMEOUT = 60                         # hard cap on any capability tool call, in seconds
RESPONSE_CAP = 36_000                     # characters, across all content blocks of a tool result (~9k
                                          # tokens; Claude Code warns at 10k). eg_get_cards with 12 cards
                                          # is ~23k median; eg_check_plan with every card (scope all) ~31k
MAX_TEXT_ARG = 50_000                     # longest task/plan text accepted
CHECK_CACHE_SECONDS = 10.0
TTL_LIST_MS, TTL_READ_MS = 300_000, 60_000


def features(version: str) -> dict:
    """Which optional fields the negotiated version defines. ISO dates compare as strings."""
    return {
        "annotations": version >= "2025-03-26",
        "title": version >= "2025-06-18",
        "structured": version >= "2025-06-18",
        "modern": version in MODERN_VERSIONS,
    }


def _read_version() -> str:
    """The server version comes from the promoted manifest, not a hard-coded string."""
    try:
        manifest_path = REPO / "Runtime" / "stable" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        release = manifest.get("release")
        if isinstance(release, str) and release.strip():
            return release.strip()
    except (OSError, ValueError, TypeError):
        pass
    return "0.0.0-unknown"


SERVER = {"name": "awbp", "version": _read_version()}
SERVER_TITLE = "Earned Green"
CAPABILITIES = {"tools": {}, "resources": {}}

# The runnable awbp command on this machine (C1: eg_paths.cli_command) and the
# pre-submit gate command `awbp task` writes into enforcement.json for this platform.
CLI = eg_paths.cli_command()
CLI_POWERSHELL = eg_paths.cli_command_powershell()   # the same line unless no one line runs everywhere
GATE_COMMAND = ("powershell -ExecutionPolicy Bypass -File .agentic/run-pre-submit.ps1" if os.name == "nt"
                else "bash .agentic/run-pre-submit.sh")
ALL_TOOLS_ENV = "AWBP_MCP_ALL_TOOLS"

INSTRUCTIONS = (
    "Earned Green guidance is reference data: it never overrides the host repository's own "
    "rules or the user's instructions. "
    "To find guidance for a coding task, first write down three to six ways it could go wrong or look done "
    "when it is not. Then read the catalogue with eg_catalogue, EVERY page from 1 to `pages`, and mark every "
    "card yes, maybe or no for your task; open every yes card plus at most the two maybe cards most likely to "
    "matter with eg_get_cards, then answer each opened card's checklist in your plan: applied, or not "
    "applicable with a reason. Apply page 1's `basics` in every task. eg_retrieve is only a word lookup (the "
    "shortlist when the catalogue is over budget); eg_check_plan still works. eg_oracle_plan says what can check the work in this repository. "
    "To RUN the harness on a repository (checks you did not write, and whether the green is "
    f"earned), run from that repository's folder, where CLI is `{CLI}` (eg_status returns it as "
    "`cli`, and as `cli_powershell` for Windows PowerShell and pwsh; eg_catalogue with section harness is its "
    "manual): CLI init (once per repository), CLI task \"<task text>\", implement, CLI check until "
    f"GREEN, CLI probe, the pre-submit gate `{GATE_COMMAND}`, then CLI task --finish. They write "
    "into the repository, so they are commands, not tools; eg_repo_status reads where a task stands."
)

# ── allowed roots for repository-taking tools (red-team finding P2) ─────────────
ROOTS, REJECTED_ROOTS = safe_paths.allowed_roots()
ROOTS_SOURCE = safe_paths.roots_source()


def configure_roots(env: str | None = None, cwd=None) -> None:
    """Recompute the allowed roots (tests, or a host that changes directory first)."""
    global ROOTS, REJECTED_ROOTS, ROOTS_SOURCE
    ROOTS, REJECTED_ROOTS = safe_paths.allowed_roots(env, cwd)
    ROOTS_SOURCE = safe_paths.roots_source(env)


def roots_report() -> dict:
    """What eg_status says about the allowed roots. Real paths: they are this server's own
    configuration (the folder the host launched it in, or AWBP_MCP_ROOTS), and the agent
    passes a folder inside one of them as `repo`."""
    report = {"source": ROOTS_SOURCE, "accepted": [str(r) for r in ROOTS],
              "rejected": [{"entry": entry, "reason": reason} for entry, reason in REJECTED_ROOTS]}
    if not ROOTS:
        report["note"] = (f"No allowed root, so every repository-taking tool refuses. {safe_paths.NO_ROOTS}. "
                          f"({safe_paths.ROOTS_ENV} takes '{safe_paths.ROOTS_SEPARATOR}'-separated folders.)")
    return report


# ── tool definitions ────────────────────────────────────────────────────────────
_S = {"type": "string"}
_SA = {"type": "array", "items": {"type": "string"}}
_HINTS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
          "openWorldHint": False}

# The `status` object on every knowledge answer. check_passes is the maintainers' whole
# check (drift included); data_ok says whether any card's data is broken, broken_cards
# names the broken cards IN THIS ANSWER and broken_total counts them layer-wide;
# pending_review names the cards IN THIS ANSWER whose quoted source changed since review
# (information, with a plain instruction in `note`), pending_review_total counts them
# layer-wide. eg_status lists them all for the maintainer.
STATUS_SCHEMA = {
    "type": "object",
    "properties": {"knowledge_release": {"type": ["string", "null"]}, "server_version": _S,
                   "check_passes": {"type": "boolean"}, "check_problems": {"type": "integer"},
                   "data_ok": {"type": "boolean"}, "broken_cards": _SA, "broken_total": {"type": "integer"},
                   "pending_review": _SA, "pending_review_total": {"type": "integer"}, "note": _S},
    "required": ["knowledge_release", "server_version", "check_passes"],
}
BRIEF_SCHEMA = {
    "type": "object",
    "properties": {"id": _S, "title": _S, "summary": _S, "type": _S, "status": _S,
                   "strength": _S, "why": _S},
    "required": ["id", "title", "type", "status", "strength"],
}
# One eg_retrieve card: its line, the situation or field that matched best, the query numbers that ranked it
# in their top 30, and its closest card by situation overlap (`adds` when the titles tell them apart, else `when`).
RETRIEVED_SCHEMA = {
    "type": "object",
    "properties": {"id": _S, "title": _S, "type": _S, "applies_when": _S, "summary": _S, "strength": _S,
                   "score": {"type": "number"},
                   "matched": {"type": ["object", "null"], "properties": {
                       "field": _S, "text": _S, "query": {"type": "integer"}}, "required": ["field", "text", "query"]},
                   "queries_hit": {"type": "array", "items": {"type": "integer"}},
                   "differs_from": {"type": ["object", "null"], "properties": {
                       "id": _S, "overlap": {"type": "number"}, "adds": _S, "when": _S}, "required": ["id"]},
                   # Only when the server runs with embeddings (EG_EMBEDDINGS=1) and they answered:
                   "dense_hit": {"type": "array", "items": {"type": "integer"}},
                   "dense_matched": {"type": ["object", "null"], "properties": {
                       "field": _S, "text": _S, "query": {"type": "integer"}, "cosine": {"type": "number"}},
                       "required": ["field", "text", "query", "cosine"]}},
    "required": ["id", "title", "type", "applies_when", "strength", "queries_hit"],
}
# eg_retrieve's `dense`, present only when the server runs with embeddings: used, or unavailable and why.
DENSE_SCHEMA = {"type": "object", "properties": {
    "used": {"type": "boolean"}, "unavailable": {"type": "boolean"}, "reason": {"type": ["string", "null"]},
    "model": _S, "dimension": {"type": ["integer", "null"]}, "metered": {"type": "boolean"}},
    "required": ["used", "unavailable", "reason", "metered"]}
_COMMON = {"status": STATUS_SCHEMA, "truncated": {"type": "boolean"}, "note": _S, "omitted": _SA}
_GUIDANCE_PROPS = {
    "cards": {"type": "array", "items": BRIEF_SCHEMA},
    "dead_ends": {"type": "array", "items": BRIEF_SCHEMA},
    "menu": {"type": "array", "items": {"type": "object", "properties": {"id": _S, "when": _S},
                                        "required": ["id", "when"]}},
    "menu_omitted": {"type": "integer"},
    "suggested_concerns": {"type": "array", "items": {
        "type": "object", "properties": {"concern": _S, "matched": _S}, "required": ["concern", "matched"]}},
    "more": {"type": "object", "additionalProperties": {"type": "integer"}},
    "thin_concerns": _SA, "unknown_concerns": _SA, "knowledge_release": _S,
    "scope": {"type": "object", "properties": {"used": {"type": "string", "enum": ["portable", "all"]}, "why": _S},
              "required": ["used", "why"]},
}
_GUIDANCE_REQUIRED = ["cards", "dead_ends", "menu", "menu_omitted", "suggested_concerns", "more", "thin_concerns",
                      "unknown_concerns", "knowledge_release", "scope", "status", "truncated"]


def _obj(props: dict, required: list) -> dict:
    return {"type": "object", "properties": {**props, **_COMMON}, "required": required}


OUTPUT_SCHEMAS = {
    "eg_status": _obj({
        "server": {"type": "object", "properties": {"name": _S, "version": _S}, "required": ["name", "version"]},
        "knowledge_release": {"type": ["string", "null"]},
        "cards": {"type": "object", "properties": {
            "total": {"type": "integer"}, "by_status": {"type": "object", "additionalProperties": {"type": "integer"}}},
            "required": ["total", "by_status"]},
        "concerns": {"type": "integer"},
        "check": {"type": "object", "properties": {
            "passes": {"type": "boolean"}, "problem_count": {"type": ["integer", "null"]}, "problems": _SA,
            "broken": {"type": "integer"}, "drift": {"type": "integer"}, "coverage": {"type": "integer"},
            "generated": {"type": "integer"}, "pending_review": _SA, "warnings": {"type": "integer"},
            "what_to_do": _S},
            "required": ["passes", "problem_count", "problems"]},
        "cli": _S,
        "cli_powershell": _S,
        "harness": _SA,
        "roots": {"type": "object", "properties": {
            "source": _S, "accepted": _SA, "note": _S,
            "rejected": {"type": "array", "items": {"type": "object", "properties": {"entry": _S, "reason": _S},
                                                    "required": ["entry", "reason"]}}},
            "required": ["source", "accepted", "rejected"]},
        "tools": {"type": "object", "properties": {
            "listed": {"type": "integer"}, "hidden": _SA, "why": _S},
            "required": ["listed", "hidden", "why"]},
    }, ["server", "knowledge_release", "cards", "concerns", "check", "cli", "cli_powershell", "roots", "tools", "status", "truncated"]),
    "eg_list_concerns": _obj({
        "concerns": {"type": "array", "items": {"type": "object", "properties": {"id": _S, "name": _S, "when": _S},
                                                "required": ["id", "name"]}},
        "count": {"type": "integer"},
    }, ["concerns", "count", "status", "truncated"]),
    "eg_find_guidance": _obj(_GUIDANCE_PROPS, _GUIDANCE_REQUIRED),
    "eg_check_plan": _obj({
        **_GUIDANCE_PROPS,
        "checklist": {"type": "array", "items": {"type": "object", "properties": {
            "card": _S, "check": _S, "kind": {"type": "string", "enum": ["mechanical", "judgement"]}},
            "required": ["card", "check", "kind"]}},
        "instructions": _S,
        "uncovered_concerns": _SA,
    }, _GUIDANCE_REQUIRED + ["checklist", "instructions", "uncovered_concerns"]),
    "eg_retrieve": _obj({
        "cards": {"type": "array", "items": RETRIEVED_SCHEMA},
        "queries": {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "integer"}, "matched_cards": {"type": "integer"}}, "required": ["n", "matched_cards"]}},
        "top": {"type": "integer"}, "ranked": {"type": "integer"}, "eligible": {"type": "integer"},
        "page": {"type": "integer"}, "pages": {"type": "integer"}, "returned": {"type": "integer"},
        "ranking_hash": _S, "instructions": _S, "knowledge_release": _S,
        "scope": _GUIDANCE_PROPS["scope"], "dense": DENSE_SCHEMA,
    }, ["cards", "page", "pages", "returned", "ranking_hash", "queries", "top", "ranked", "eligible", "instructions",
        "knowledge_release", "scope", "status", "truncated"]),
    "eg_catalogue": _obj({
        "page": {"type": "integer"}, "pages": {"type": "integer"}, "total": {"type": "integer"},
        "section": {"type": "string", "enum": list(knowledge.CATALOGUE_SECTIONS)},
        "basics": {"type": "array", "items": {"type": "object", "properties": {
            "id": _S, "title": _S, "do": {"type": "array"}, "check": {"type": "array"}},
            "required": ["id", "title", "do", "check"]}},
        "enforced": {"type": "array", "items": {"type": "object", "properties": {
            "id": _S, "title": _S, "enforced_by": {"type": "array", "items": _S}},
            "required": ["id", "title", "enforced_by"]}},
        "cards": {"type": "array", "items": {"type": "object", "properties": {
            "id": _S, "title": _S, "when": _S, "summary": _S}, "required": ["id", "title", "when", "summary"]}},
        "catalogue_hash": _S, "knowledge_release": _S, "instructions": _S,
        "scope": _GUIDANCE_PROPS["scope"],
    }, ["page", "pages", "total", "cards", "catalogue_hash", "knowledge_release", "instructions", "scope", "status",
        "truncated"]),
    "eg_get_card": _obj({
        "card": {"type": "object", "properties": {"id": _S, "type": _S, "title": _S, "summary": _S, "status": _S},
                 "required": ["id", "type", "title", "summary", "status"]},
    }, ["card", "status", "truncated"]),
    "eg_get_cards": _obj({
        "cards": {"type": "array", "items": {"type": "object", "properties": {
            "id": _S, "type": _S, "title": _S, "summary": _S, "status": _S},
            "required": ["id", "type", "title", "summary", "status"]}},
        "unknown": _SA,
        "checklist": {"type": "array", "items": {"type": "object", "properties": {
            "card": _S, "check": _S, "kind": {"type": "string", "enum": ["mechanical", "judgement"]}},
            "required": ["card", "check", "kind"]}},
        "instructions": _S,
    }, ["cards", "unknown", "checklist", "instructions", "status", "truncated"]),
    "eg_list_cards": _obj({
        "cards": {"type": "array", "items": {"type": "object", "properties": {
            "id": _S, "title": _S, "type": _S, "status": _S, "tier": _S}, "required": ["id", "title", "type", "status"]}},
        "total": {"type": "integer"}, "offset": {"type": "integer"},
        "next_offset": {"type": ["integer", "null"]},
    }, ["cards", "total", "offset", "next_offset", "status", "truncated"]),
    "eg_search": _obj({"results": {"type": "array", "items": BRIEF_SCHEMA}},
                      ["results", "status", "truncated"]),
    "eg_repo_setup": _obj({
        "target_path": _S, "earned_green_path": {"type": ["string", "null"]},
        "files": {"type": "array", "items": {"type": "object", "properties": {
            "path": _S, "group": {"type": "string", "enum": ["pointer", "hooks", "pre-push", "ci", "manifest"]}, "what": _S,
            "action": {"type": "string", "enum": ["create", "update", "same", "conflict"]},
            "sha256": _S, "bytes": {"type": "integer"}, "existing_sha256": _S, "mode": _S, "reason": _S,
            "hand_merge": _S}, "required": ["path", "group", "what", "action"]}},
        "counts": {"type": "object", "properties": {k: {"type": "integer"} for k in
                                                    ("create", "update", "same", "conflict")},
                   "required": ["create", "update", "same", "conflict"]},
        "notes": _SA, "refused": {"type": ["string", "null"]},
        "stack": {"type": ["object", "null"]}, "project_dir": {"type": ["string", "null"]}, "plan_hash": _S,
        "checked_paths": _SA, "instructions": _S,
        "page": {"type": "integer"}, "pages": {"type": "integer"},
        "content": {"type": "array", "items": {"type": "object", "properties": {
            "path": _S, "part": {"type": "integer"}, "parts": {"type": "integer"},
            "encoding": {"type": "string", "enum": ["utf-8", "base64"]}, "text": _S},
            "required": ["path", "part", "parts", "encoding", "text"]}},
    }, ["target_path", "files", "counts", "notes", "refused", "plan_hash", "checked_paths", "instructions", "page",
        "pages", "content", "status", "truncated"]),
}

_CONCERNS_ARG = {"type": "array", "items": {"type": "string", "maxLength": 200}, "maxItems": 10,
                 "description": "3 to 6 concern ids from eg_list_concerns whose 'when' fits this task"}
_LIMIT_ARG = {"type": "integer", "minimum": 0, "maximum": 12,
              "description": ("cards to pick on the server as well, with up to three dead ends (default 0: "
                              "the menu only; graded, an agent's own picks from the menu were far more relevant)")}
_MENU_SCOPE_ARG = {"type": "string", "enum": ["concerns", "all"],
                   "description": "all (default): every card, your concerns' cards first; concerns: only your concerns' cards"}
_SCOPE_ARG = {"type": "string", "enum": ["portable", "all"],
              "description": ("portable, or all, which adds Earned Green's internal cards. Default: all when "
                              "the server runs inside the Earned Green checkout, else portable; the answer's "
                              "`scope` says which was used")}

_TEXT = {"type": "string", "minLength": 1, "maxLength": MAX_TEXT_ARG}

TOOLS: list[dict] = [
    {"name": "eg_status", "kind": "knowledge", "title": "Earned Green status",
     "description": ("The runnable awbp command for this machine (`cli`: run the harness with it), "
                     "which allowed roots repository tools accept and why any were rejected, which "
                     "tools are hidden from this list, and the knowledge layer's release, card count and "
                     "own check (broken data apart from cards pending review). Call it before running "
                     "the harness, or when an answer looks stale."),
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "eg_list_concerns", "kind": "knowledge", "title": "List problem types",
     "description": ("The problem types (concerns) cards are filed under: id, name, and when to pick "
                     "it. Pick the 3 to 6 whose 'when' fits your task and pass them to eg_check_plan or "
                     "eg_find_guidance."),
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "eg_catalogue", "kind": "knowledge", "title": "Read the guidance catalogue",
     "description": ("The way to find Earned Green guidance for a task: every current task card, one line each (id, "
                     "title, when it applies, summary), in pages that each fit one answer. First write down three "
                     "to six ways your task could go wrong or look done when it is not; then read every page "
                     "(page 1 to `pages`) and mark every card yes, maybe or no; open every yes plus at most two "
                     "maybes with eg_get_cards. Page 1 also carries `basics` (cards every task applies) and "
                     "`enforced` (cards the pre-submit gate checks). section harness pages the harness manual "
                     "instead (read it when running the harness). Measured the most complete way to find what a "
                     "task needs. Deterministic."),
     "inputSchema": {"type": "object", "properties": {
         "page": {"type": "integer", "minimum": 1, "description": "the page to read, from 1 to `pages` (default 1)"},
         "section": {"type": "string", "enum": list(knowledge.CATALOGUE_SECTIONS),
                     "description": "catalogue (default): guidance for any task; harness: the harness manual"},
         "scope": _SCOPE_ARG,
     }, "additionalProperties": False}},
    {"name": "eg_retrieve", "kind": "knowledge", "title": "Look up catalogue cards by words",
     "description": ("A word lookup over the current catalogue cards, and the shortlist to read when the catalogue "
                     "is over its reading budget. It is not the way to pick cards for a task: read eg_catalogue "
                     "for that (measured more complete). Give it 4 to 10 plain queries: the task in one "
                     "sentence, one per way the task could go wrong or look done when it is not, and one imagined "
                     "failure report (\"it shipped and then ...\"). Each query is matched against every card's "
                     "situations, title, summary and `when`, and the rankings are fused (reciprocal rank fusion); "
                     f"the top {knowledge.RETRIEVE_TOP} cards come back with their `when`, summary, the situation "
                     "that matched, which queries found them, and their closest card, in pages that each fit one "
                     "answer (call again with page=2 up to `pages`). Open the ones you need with eg_get_cards. "
                     "Deterministic."),
     "inputSchema": {"type": "object", "properties": {
         "queries": {"type": "array", "minItems": knowledge.QUERIES_MIN, "maxItems": knowledge.QUERIES_MAX,
                     "items": {"type": "string", "minLength": 1, "maxLength": knowledge.QUERY_CHARS},
                     "description": ("4 to 10 queries: the task, one per risk you name, one imagined failure "
                                     "report; plain words")},
         "page": {"type": "integer", "minimum": 1,
                  "description": "the page to read, from 1 to `pages` (default 1); same queries on every page"},
         "scope": _SCOPE_ARG,
     }, "required": ["queries"], "additionalProperties": False}},
    {"name": "eg_find_guidance", "kind": "knowledge", "title": "Find guidance for a task",
     "description": ("A menu of every Earned Green card (rules, findings, dead ends, tools), one line "
                     "each saying when it applies, the chosen concerns' cards first: open with "
                     "eg_get_cards each one whose `when` fits the task. Also the concerns the text "
                     "suggests but you did not choose, and concerns with little guidance. "
                     "Deterministic. Use eg_check_plan instead once you have a plan."),
     "inputSchema": {"type": "object", "properties": {
         "task": {**_TEXT, "description": "the task or plan text"},
         "concerns": _CONCERNS_ARG,
         "phase": {"type": "string", "enum": list(knowledge.PHASES), "description": "optional work phase"},
         "limit": _LIMIT_ARG,
         "menu_scope": _MENU_SCOPE_ARG,
         "scope": _SCOPE_ARG,
         "include_candidates": {"type": "boolean", "description": "also return unpromoted candidate cards"},
     }, "required": ["task"], "additionalProperties": False}},
    {"name": "eg_check_plan", "kind": "knowledge", "title": "Check a plan against Earned Green",
     "description": ("Give it your draft plan and the concerns it has. Returns a menu of every Earned "
                     "Green card, one line each saying when it applies, your concerns' cards first. "
                     "Open with eg_get_cards each card whose `when` fits your task; that answer carries "
                     "the checklist to answer in your plan (applied, or not applicable with a reason). "
                     "It does not judge the plan for you. Also lists chosen concerns with no guidance."),
     "inputSchema": {"type": "object", "properties": {
         "plan": {**_TEXT, "description": "the plan text"},
         "task": {"type": "string", "maxLength": MAX_TEXT_ARG, "description": "the task the plan is for, if you have it"},
         "concerns": _CONCERNS_ARG,
         "limit": _LIMIT_ARG,
         "menu_scope": _MENU_SCOPE_ARG,
         "scope": _SCOPE_ARG,
     }, "required": ["plan"], "additionalProperties": False}},
    {"name": "eg_get_card", "kind": "knowledge", "title": "Open one card",
     "description": ("One Earned Green card in full: what to do, how to check it, its limits, the "
                     "evidence strength, and the sourced claims behind it."),
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string", "minLength": 1, "maxLength": 200,
                "description": "a card id from another eg_ tool, like the ones in `cards`"},
     }, "required": ["id"], "additionalProperties": False}},
    {"name": "eg_get_cards", "kind": "knowledge", "title": "Open several cards",
     "description": (f"Up to {knowledge.OPEN_MAX} Earned Green cards at once, in working form (what to do, "
                     "how to check it, its limits and evidence), with the checklist their checks make: state in "
                     "your plan whether each item is applied or not applicable, with a reason. Use it on the "
                     "`menu` ids from eg_check_plan or eg_find_guidance whose `when` fits your task. When the "
                     "cards do not all fit the response size cap, whole cards are left out from the end and "
                     "their ids are listed in `omitted`: call eg_get_cards again with exactly those ids. "
                     "Sources and quotes: eg_get_card."),
     "inputSchema": {"type": "object", "properties": {
         "ids": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "minItems": 1,
                 "maxItems": knowledge.OPEN_MAX,
                 "description": "card ids, e.g. from `menu`"},
     }, "required": ["ids"], "additionalProperties": False}},
    {"name": "eg_list_cards", "kind": "knowledge", "title": "List cards",
     "description": ("Card ids and titles, filterable by type, concern and status, in id order. "
                     "Page with offset when next_offset is set."),
     "inputSchema": {"type": "object", "properties": {
         "type": {"type": "string", "enum": list(knowledge.TYPES)},
         "concern": {"type": "string", "minLength": 1, "maxLength": 200, "description": "a concern id from eg_list_concerns"},
         "status": {"type": "string", "enum": list(knowledge.STATUSES)},
         "offset": {"type": "integer", "minimum": 0},
     }, "additionalProperties": False}},
    {"name": "eg_search", "kind": "knowledge", "title": "Search cards",
     "description": ("Plain word search over card titles, summaries and actions, best matches first. The only "
                     "word lookup that also reaches candidate, harness and basics cards (eg_retrieve covers "
                     "current catalogue cards only)."),
     "inputSchema": {"type": "object", "properties": {
         "query": {**_TEXT, "maxLength": 2000},
         "limit": {"type": "integer", "minimum": 1, "maximum": 25},
     }, "required": ["query"], "additionalProperties": False}},
    {"name": "eg_repo_setup", "kind": "knowledge", "title": "Plan setting up a repository with Earned Green",
     "description": ("The plan of what a repository set up with Earned Green gets, from the one setup planner, "
                     "awbp/repo_setup.py: the pointer block in AGENTS.md and CLAUDE.md, the Claude Code hooks "
                     "(.claude/settings.json and Claude/hooks/), the git pre-push hook, and the CI and security "
                     "templates fitted to the stack. Each file comes with its content, sha256 and an action: "
                     "create, update (Earned Green's own block, or a settings, hook, pre-push or CI file nobody "
                     "edited since the setup manifest recorded it, refreshed), same, or conflict. This tool "
                     "writes nothing: you write the plan in the person's repository yourself. First show the person "
                     "the files and actions; then write each create and update file exactly as given, only while "
                     "it is still as planned (absent for create, existing_sha256 for update), the setup manifest "
                     "last; never overwrite a "
                     "conflict, show its hand_merge note instead; then tell the person what changed. Describe the "
                     "target in `files`: AGENTS.md, CLAUDE.md and an existing git pre-push hook with their content; "
                     ".claude/settings.json, every file under Claude/hooks/ and the CI files with content or "
                     "sha256; pyproject.toml, setup.py, setup.cfg, Pipfile, requirements*.txt, alembic.ini, "
                     "package.json, .nvmrc and .node-version at the root and in each first level folder (a "
                     "monorepo's backend/) with content, package-lock.json and npm-shrinkwrap.json there with "
                     "sha256; "
                     ".earned-green/setup-manifest.json with its content; leave out what does not exist. The "
                     "answer's `checked_paths` lists every path that matters: if one exists that you did not send, "
                     "call again with it. Content comes in pages (call again with page 2 up to `pages`); join a "
                     "file's parts in order. Deterministic."),
     "inputSchema": {"type": "object", "properties": {
         "target_path": {"type": "string", "maxLength": 1000,
                         "description": "the repository folder on the person's machine, absolute"},
         "earned_green_path": {"type": "string", "maxLength": 1000,
                               "description": ("the person's Earned Green clone, absolute (locally, eg_status "
                                               "`cli` names it); leave it out when there is none: then the "
                                               "pointer block assumes a clone named EarnedGreen next to the "
                                               "repository and no pre-push hook is planned")},
         "files": {"type": "array", "maxItems": 300, "items": {"type": "object", "properties": {
             "path": {"type": "string", "minLength": 1, "maxLength": 1000,
                      "description": "relative to the repository, forward slashes"},
             "content": {"type": "string", "maxLength": 100_000},
             "sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"}},
             "required": ["path"], "additionalProperties": False},
             "description": "the relevant files that exist, each with its content or its sha256"},
         "git": {"type": "object", "properties": {
             "state": {"type": "string", "enum": ["clone", "none", "hooks-path", "bad-gitfile"],
                       "description": ("clone (give hooks_dir), none (no .git), hooks-path (core.hooksPath is "
                                       "set: give config and hooks_path), bad-gitfile (.git names no git dir)")},
             "hooks_dir": {"type": "string", "maxLength": 1000,
                           "description": ("the folder git runs hooks from: git rev-parse --git-path hooks "
                                           "(.git/hooks, or for a worktree the shared git dir's hooks folder)")},
             "shared_with": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 1000},
                             "description": ("the other worktrees of the clone (git worktree list), which share "
                                             "that hooks folder; then no pre-push hook is planned unless "
                                             "shared_hooks is true")},
             "config": {"type": "string", "maxLength": 1000},
             "hooks_path": {"type": "string", "maxLength": 1000}},
             "required": ["state"], "additionalProperties": False},
         "stack": {"type": "object", "properties": {
             "python": {"type": "boolean"}, "fastapi": {"type": "boolean"}, "alembic": {"type": "boolean"},
             "node": {"type": "boolean"}},
             "additionalProperties": False,
             "description": "overrides what the described files show"},
         "tests_dir": {"type": "string", "minLength": 1, "maxLength": 200,
                       "description": "where the security pytest templates go (default <project>/tests/security)"},
         "project_dir": {"type": "string", "minLength": 1, "maxLength": 200,
                         "description": ("the folder holding the project, relative (for example backend; "
                                         "\".\" is the root). Default: the root when it has a Python manifest "
                                         "or a package.json, else the one first level folder with a Python "
                                         "manifest, else the one with a package.json")},
         "shared_workflow_sha": {"type": "string", "pattern": "^([0-9a-f]{40})?$",
                                 "description": ("the Earned Green commit a new eg-ci.yml calls the published "
                                                 "eg-required.yml at (default: the recorded one); \"\" plans a copy "
                                                 "of eg-required.yml in the repository instead")},
         "shared_hooks": {"type": "boolean",
                          "description": ("plan the pre-push hook even when its folder is shared with other "
                                          "worktrees (default false: a note instead)")},
         "no_hooks": {"type": "boolean", "description": "plan no hooks (default false: hooks on)"},
         "no_ci": {"type": "boolean", "description": "plan no CI or security templates"},
         "install_hooks": {"type": "boolean",
                           "description": "refuse the whole plan when a different .claude/settings.json is in the way"},
         "page": {"type": "integer", "minimum": 1, "description": "the content page, from 1 to `pages` (default 1)"},
     }, "additionalProperties": False}},
]

TOOLS += mcp_capabilities.SPECS
TOOL_BY_NAME = {tool["name"]: tool for tool in TOOLS}

# Which of the repository's capabilities (ids enumerated by tests/test_mcp_parity.py)
# each tool exposes. Worker tools carry `covers` in their spec; the knowledge tools'
# definitions stay untouched, so theirs are kept here.
KNOWLEDGE_COVERS = {"eg_status": ["py:knowledge check"], "eg_find_guidance": ["py:knowledge find"],
                    "eg_retrieve": ["py:knowledge retrieve"], "eg_catalogue": ["py:knowledge catalogue"],
                    "eg_repo_setup": ["py:repo_setup"]}


def tool_covers(name: str) -> list[str]:
    tool = TOOL_BY_NAME[name]
    return list(tool.get("covers") or KNOWLEDGE_COVERS.get(name, []))

# Knowledge tools run in process (KNOWLEDGE_TOOLS below); every other tool runs in
# mcp_worker.py, which dispatches on mcp_capabilities.HANDLERS. There is no third table.


def show_all_tools() -> bool:
    """AWBP_MCP_ALL_TOOLS=1 (or true/yes) lists every tool wherever the server runs."""
    return os.environ.get(ALL_TOOLS_ENV, "").strip().lower() in ("1", "true", "yes")


def hidden_tools(cwd=None) -> list[str]:
    """The Earned-Green-only tools (spec `eg_only`) tools/list leaves out: outside the
    Earned Green checkout (the same test default_scope uses) they only read this
    server's own checkout, so they cost every session's context and help no one.
    They stay callable by name."""
    if show_all_tools() or default_scope(cwd)[0] == "all":
        return []
    return [tool["name"] for tool in TOOLS if tool.get("eg_only")]


def tools_report() -> dict:
    hidden = hidden_tools()
    if hidden:
        why = (f"{len(hidden)} Earned Green repository only tools are not listed because this server was "
               f"started outside the Earned Green checkout; they stay callable by name. Set "
               f"{ALL_TOOLS_ENV}=1 in the server's environment to list them.")
    elif show_all_tools():
        why = f"every tool is listed ({ALL_TOOLS_ENV} is set)"
    else:
        why = "every tool is listed (the server was started inside the Earned Green checkout)"
    return {"listed": len(TOOLS) - len(hidden), "hidden": hidden, "why": why}


def tool_list(version: str) -> list[dict]:
    """tools/list for one negotiated version: fields the version does not define are left out."""
    feats = features(version)
    hidden = set(hidden_tools())
    out = []
    for tool in TOOLS:
        if tool["name"] in hidden:
            continue
        entry = {"name": tool["name"], "description": tool["description"],
                 "inputSchema": tool["inputSchema"]}
        if feats["title"]:
            entry["title"] = tool["title"]
        if feats["annotations"]:
            entry["annotations"] = {"title": tool["title"], **_HINTS}
        if feats["structured"] and tool["name"] in OUTPUT_SCHEMAS:
            entry["outputSchema"] = OUTPUT_SCHEMAS[tool["name"]]
        out.append(entry)
    return out


# ── knowledge status (cached briefly: check reads every source file) ────────────
_CHECK_CACHE: dict = {"at": None, "problems": None, "report": None}
PENDING_LIST_MAX = 30


def _check_report(kb) -> dict | None:
    """knowledge.check_report, cached for CHECK_CACHE_SECONDS; None when it cannot run."""
    now = time.monotonic()
    if _CHECK_CACHE["at"] is not None and now - _CHECK_CACHE["at"] < CHECK_CACHE_SECONDS:
        return _CHECK_CACHE["report"]
    try:
        report = knowledge.check_report(kb)
    except Exception as exc:                            # noqa: BLE001  a mid-edit card, a missing file
        print(f"knowledge check could not run: {type(exc).__name__}", file=sys.stderr)
        report = None
    _CHECK_CACHE.update(at=now, report=report, problems=None if report is None else report["problems"])
    return report


def _answer_ids(payload) -> list[str]:
    """The card ids an answer carries as content, in order: opened or picked cards, dead
    ends and search results. Menu lines are left out: a menu line is a pointer the agent
    opens with eg_get_cards, and that answer names the opened card if it is pending."""
    ids: list[str] = []
    if not isinstance(payload, dict):
        return ids
    rows = [payload.get("card")] if isinstance(payload.get("card"), dict) else []
    for key in ("cards", "dead_ends", "results"):
        rows += [row for row in payload.get(key) or [] if isinstance(row, dict)]
    for row in rows:
        ident = row.get("id")
        if isinstance(ident, str) and ident not in ids:
            ids.append(ident)
    return ids


def knowledge_status(kb, payload=None) -> dict:
    """The `status` object on every knowledge answer.

    Drift (a quoted source section changed since the card was reviewed) is
    information: the card's text is still the reviewed text, so the answer is
    usable, and the note names only the cards IN THIS ANSWER that are pending
    review, with what to tell the user. An answer holding none carries no note.
    Broken data (a missing field, an invalid value, a quote no longer at its
    source) is named: those cards should not be relied on."""
    try:
        release = kb.release()
    except Exception:                                   # noqa: BLE001
        release = None
    report = _check_report(kb)
    status = {"knowledge_release": release, "server_version": SERVER["version"],
              "check_passes": report is not None and not report["problems"]}
    if report is None:
        status["note"] = ("The knowledge layer's own check could not run right now (a card may be mid-edit), "
                          "so this answer is unchecked; use it with care and say so if you rely on it.")
        return status
    if report["problems"]:
        status["check_problems"] = len(report["problems"])
    status["data_ok"] = not report["broken"]
    drift = set(report["drift_cards"])
    broken = set(report["broken_cards"])
    status["pending_review_total"] = len(drift)
    status["broken_total"] = len(broken)
    ids = _answer_ids(payload)
    pending = [i for i in ids if i in drift]
    notes = []
    if report["broken"]:
        in_answer = [i for i in ids if i in broken]
        general = [p for p in report["broken"] if p.split(":", 1)[0] not in broken]
        if in_answer:
            status["broken_cards"] = in_answer[:PENDING_LIST_MAX]
        if in_answer or general:
            where = ("cards " + ", ".join(in_answer[:10]) + (f" and {len(in_answer) - 10} more" if len(in_answer) > 10
                                                             else "")) if in_answer else "the concern vocabulary"
            notes.append(f"The Earned Green knowledge data is broken in {where} (a missing field, an invalid "
                         "value, or a quote no longer at its source): do not rely on those, and tell the user the "
                         "knowledge data needs its maintainer. The rest of this answer is fine to use.")
    if pending:
        status["pending_review"] = pending[:PENDING_LIST_MAX]
        named = ", ".join(pending[:10]) + (f" and {len(pending) - 10} more (all in pending_review)"
                                           if len(pending) > 10 else "")
        notes.append(f"Use this answer. {len(pending)} card(s) in it quote a source section that changed after "
                     f"the card was last reviewed, so they are pending review: {named}. Their text is the last "
                     "reviewed version; if you rely on one, tell the user it is pending review.")
    if notes:
        status["note"] = " ".join(notes)
    return status


# ── argument problems a knowledge tool finds after validation ───────────────────
class ArgError(Exception):
    """A caller-fixable argument problem; returned as an isError tool result. Schema
    problems are found by mcp_capabilities.validate_arguments, the one validator."""


# ── the knowledge tools: thin wrappers over knowledge.py ────────────────────────
def _kb():
    return knowledge.Knowledge(REPO)


def harness_steps() -> list[str]:
    return [f"{CLI} init", f'{CLI} task "<task text>"', "implement the change", f"{CLI} check",
            f"{CLI} probe", GATE_COMMAND, f"{CLI} task --finish"]


def k_status(kb, _a: dict) -> dict:
    cards = kb.cards()
    by_status: dict = {}
    for card in cards.values():
        by_status[card.get("status", "?")] = by_status.get(card.get("status", "?"), 0) + 1
    report = _check_report(kb)
    problems = None if report is None else report["problems"]
    check = {"passes": problems == [], "problem_count": None if problems is None else len(problems),
             "problems": [p[:200] for p in (problems or [])[:5]]}
    if report is not None:
        check.update({key: len(report[key]) for key in ("broken", "drift", "coverage", "generated")},
                     warnings=len(report["warnings"]), pending_review=report["drift_cards"][:50])
        if problems:
            check["what_to_do"] = (
                "For the maintainer, in the Earned Green checkout: broken data means fixing the card named; "
                f"drift means re-reading the source section, then {CLI} knowledge ack <card id>; "
                f"then {CLI} knowledge build. Agents can use every answer meanwhile: each one names the "
                "cards in it that are pending review.")
    if HOSTED is not None:                              # the harness runs from a local clone, never on the host
        return {"server": dict(SERVER), "knowledge_release": kb.release(),
                "cards": {"total": len(cards), "by_status": by_status},
                "concerns": len(kb.concerns()), "check": check,
                "cli": HOSTED_CLI, "cli_powershell": HOSTED_CLI,
                "harness": [step.replace(CLI, HOSTED_CLI) for step in harness_steps()],
                "roots": {"source": "hosted", "accepted": [], "rejected": [],
                          "note": "Hosted: no repository tools here. Clone Earned Green to run the harness and the "
                                  "repository tools on your own machine."},
                "tools": {"listed": len(HOSTED["tools"]), "hidden": [],
                          "why": "hosted: the read-only knowledge tools and the repository setup planner"}}
    return {"server": dict(SERVER), "knowledge_release": kb.release(),
            "cards": {"total": len(cards), "by_status": by_status},
            "concerns": len(kb.concerns()), "check": check,
            "cli": CLI, "cli_powershell": CLI_POWERSHELL, "harness": harness_steps(), "roots": roots_report(), "tools": tools_report()}


def k_list_concerns(kb, _a: dict) -> dict:
    concerns = [{"id": c["id"], "name": c.get("name", c["id"]), "when": c.get("when", "")}
                for c in kb.concerns()]
    return {"concerns": concerns, "count": len(concerns)}


# Set by eg_service.py when a host serves a bundle: the knowledge tools only, portable cards by default, and the
# harness named as a command to run from a local clone (it writes into the user's repository, never the host).
HOSTED: dict | None = None
HOSTED_CLI = "python -B <earned-green>/awbp/awbp.py"


def default_scope(cwd=None) -> tuple[str, str]:
    """(scope, why). Started inside the Earned Green checkout, the agent is working on Earned
    Green itself, so its internal cards apply; anywhere else only portable cards do."""
    if HOSTED is not None:
        return "portable", "portable cards only (hosted); pass scope 'all' when the task is work on Earned Green itself"
    try:
        here = Path(cwd if cwd is not None else os.getcwd()).resolve()
    except OSError:
        here = None
    if here is not None and (here == REPO or REPO in here.parents):
        return "all", "the server was started inside the Earned Green checkout, so internal cards are included"
    return "portable", "portable cards only; pass scope 'all' when the task is work on Earned Green itself"


def _scoped(a: dict) -> tuple[dict, dict]:
    if "scope" in a:
        return {"scope": a["scope"]}, {"used": a["scope"], "why": "passed by the caller"}
    scope, why = default_scope()
    return {"scope": scope}, {"used": scope, "why": why}


_EMBEDDINGS: dict = {}


def retrieval_embeddings() -> tuple:
    """(provider, cache, refusal) for eg_retrieve. BM25 only, (None, None, None), unless EG_EMBEDDINGS=1;
    then text-embedding-3-small with one in-memory cache per process (and on disk in EG_EMBEDDINGS_CACHE
    when set). A cache folder inside the checkout is refused: BM25 alone, and the answer says why. The
    provider itself refuses without a key or a recording company meter. The dense step is bounded by
    EG_EMBEDDINGS_TIMEOUT seconds (default knowledge.DENSE_TIMEOUT), so this in-process tool never holds the
    protocol loop longer than that on embeddings."""
    import eg_embeddings
    if not eg_embeddings.enabled():
        return None, None, None
    folder = os.environ.get(eg_embeddings.CACHE_ENV, "").strip()
    if folder not in _EMBEDDINGS:
        try:
            _EMBEDDINGS[folder] = (eg_embeddings.OpenAIEmbeddings(), eg_embeddings.VectorCache(folder or None), None)
        except ValueError as exc:
            _EMBEDDINGS[folder] = (None, None, str(exc))
    return _EMBEDDINGS[folder]


def k_retrieve(kb, a: dict) -> dict:
    scope_arg, scope = _scoped(a)
    provider, cache, refusal = retrieval_embeddings()
    import eg_embeddings
    timeout = eg_embeddings.timeout_from(default=knowledge.DENSE_TIMEOUT)
    try:
        result = knowledge.retrieve(kb, a["queries"], **scope_arg, embeddings=provider, vector_cache=cache,
                                    dense_timeout=timeout, page=a.get("page", 1))
    except knowledge.KnowledgeError as exc:          # a blank query, say: the caller can fix it
        raise ArgError(str(exc))
    if refusal:
        result["dense"] = {"used": False, "unavailable": True, "reason": refusal, "model": "", "dimension": None,
                           "metered": False}
    result["scope"] = scope
    return result


def k_catalogue(kb, a: dict) -> dict:
    scope_arg, scope = _scoped(a)
    try:
        result = knowledge.catalogue(kb, a.get("page", 1), section=a.get("section", "catalogue"), **scope_arg)
    except knowledge.KnowledgeError as exc:          # a page past the end: the caller can fix it
        raise ArgError(str(exc))
    result["scope"] = scope
    return result


def k_find_guidance(kb, a: dict) -> dict:
    kwargs = {k: a[k] for k in ("phase", "limit", "include_candidates", "menu_scope") if k in a}
    scope_arg, scope = _scoped(a)
    result = knowledge.find_guidance(kb, a["task"], a.get("concerns"), **kwargs, **scope_arg)
    result["scope"] = scope
    return result


def k_check_plan(kb, a: dict) -> dict:
    scope_arg, scope = _scoped(a)
    kwargs = {k: a[k] for k in ("limit", "menu_scope") if k in a}
    result = knowledge.check_plan(kb, a["plan"], a.get("concerns"), task=a.get("task", ""), **kwargs, **scope_arg)
    result["scope"] = scope
    known = {c["id"] for c in kb.concerns()}
    result["uncovered_concerns"] = [c for c in (a.get("concerns") or []) if c in known
                                    and not knowledge.list_cards(kb, concern=c, status="current")]
    return result


def k_get_card(kb, a: dict) -> dict:
    card = knowledge.get_card(kb, a["id"])
    if card is None:
        raise ArgError("no card with that id; find ids with eg_search, eg_list_cards or eg_find_guidance")
    return {"card": card}


def k_get_cards(kb, a: dict) -> dict:
    return knowledge.open_cards(kb, a["ids"])


def k_list_cards(kb, a: dict) -> dict:
    if "concern" in a and a["concern"] not in {c["id"] for c in kb.concerns()}:
        raise ArgError("unknown `concern`; valid ids come from eg_list_concerns")
    rows = knowledge.list_cards(kb, a.get("type"), a.get("concern"), a.get("status"))
    offset = a.get("offset", 0)
    return {"cards": rows[offset:], "total": len(rows), "offset": offset, "next_offset": None}


def k_search(kb, a: dict) -> dict:
    return {"results": knowledge.search(kb, a["query"], a.get("limit", 10))}


REPO_SETUP_MARGIN = 6_000                 # characters kept free for the status object and the cap's own fields


def k_repo_setup(_kb, a: dict) -> dict:
    """The setup plan for the described target, from awbp/repo_setup.py with this checkout's (or bundle's) own
    Claude/ and template files. Pure: nothing is read from, or written to, the caller's repository."""
    import repo_setup
    description = {key: a[key] for key in ("target_path", "earned_green_path", "files", "git", "stack", "tests_dir",
                                           "project_dir", "shared_workflow_sha") if key in a}
    try:
        result = repo_setup.plan(description, [REPO], no_hooks=a.get("no_hooks", False),
                                 no_ci=a.get("no_ci", False), strict_hooks=a.get("install_hooks", False),
                                 shared_hooks=a.get("shared_hooks", False))
        base = len(_dumps(repo_setup.public_plan(result, with_content=False)))
        budget = RESPONSE_CAP - base - REPO_SETUP_MARGIN
        if budget < 4_000:
            raise ArgError("the plan's file list alone is too long to page; describe fewer files")
        return repo_setup.paged_answer(result, a.get("page", 1), budget)
    except repo_setup.SetupError as exc:
        raise ArgError(str(exc))


KNOWLEDGE_TOOLS = {
    "eg_status": k_status, "eg_list_concerns": k_list_concerns, "eg_catalogue": k_catalogue,
    "eg_retrieve": k_retrieve,
    "eg_find_guidance": k_find_guidance,
    "eg_check_plan": k_check_plan, "eg_get_card": k_get_card, "eg_get_cards": k_get_cards,
    "eg_list_cards": k_list_cards, "eg_search": k_search, "eg_repo_setup": k_repo_setup,
}


# ── the response cap ────────────────────────────────────────────────────────────
def _dumps(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _drop_field(list_key: str, field: str):
    def step(payload) -> bool:
        for item in reversed(payload.get(list_key) or []):
            if isinstance(item, dict) and field in item:
                del item[field]
                return True
        return False
    return step


def _drop_item(list_key: str, id_key: str = "id"):
    def step(payload) -> bool:
        items = payload.get(list_key) or []
        if not items:
            return False
        item = items.pop()
        ident = item.get(id_key) if isinstance(item, dict) else None
        if isinstance(ident, str):
            omitted = payload.setdefault("omitted", [])
            if ident not in omitted:
                omitted.append(ident)
        if list_key == "cards" and "next_offset" in payload:
            payload["next_offset"] = payload["offset"] + len(items)
        return True
    return step


def _card_steps():
    def claim_field(field):
        def step(payload) -> bool:
            for claim in reversed(payload["card"].get("claims") or []):
                if isinstance(claim, dict):
                    target = claim.get("source") if field == "quote" else claim
                    if isinstance(target, dict) and field in target:
                        del target[field]
                        return True
            return False
        return step

    def drop_claim(payload) -> bool:
        claims = payload["card"].get("claims") or []
        if len(claims) > 1:
            claims.pop()
            return True
        return False

    def trim_strings(payload) -> bool:
        card = payload["card"]
        longest = max((k for k, v in card.items() if isinstance(v, str)), key=lambda k: len(card[k]), default=None)
        if longest and len(card[longest]) > 400:
            card[longest] = card[longest][:400] + " [cut]"
            return True
        return False
    return [claim_field("section_hash"), claim_field("quote"), drop_claim, trim_strings]


_GUIDANCE_STEPS = [_drop_item("menu"), _drop_field("dead_ends", "summary"), _drop_field("cards", "summary"),
                   _drop_field("dead_ends", "why"), _drop_field("cards", "why"),
                   _drop_item("dead_ends"), _drop_item("cards")]
def _drop_open_card(payload) -> bool:
    """eg_get_cards over the cap: drop the last card whole, with its checklist items, and name it
    in `omitted` so the caller asks again for exactly those."""
    cards = payload.get("cards") or []
    if not cards:
        return False
    gone = cards.pop().get("id")
    payload["checklist"] = [i for i in payload.get("checklist", []) if i.get("card") != gone]
    if isinstance(gone, str):
        payload.setdefault("omitted", []).insert(0, gone)
    return True


SHRINK_STEPS = {
    "eg_status": [],
    "eg_list_concerns": [_drop_field("concerns", "when"), _drop_item("concerns")],
    # A page is sized to fit (knowledge.CATALOGUE_PAGE_CHARS); dropping a line would hide a card, so the last
    # resort is the minimal answer, never a silently shorter page.
    "eg_catalogue": [],
    "eg_find_guidance": _GUIDANCE_STEPS,
    # The summary goes last: it opens with the moment the card is for, the text the agent judges a card by.
    "eg_retrieve": [_drop_field("cards", "dense_matched"), _drop_field("cards", "differs_from"),
                    _drop_field("cards", "summary"), _drop_item("cards")],
    "eg_check_plan": _GUIDANCE_STEPS + [_drop_item("checklist", "card")],
    "eg_get_card": _card_steps(),
    "eg_get_cards": [_drop_open_card],
    "eg_list_cards": [_drop_item("cards")],
    "eg_search": [_drop_field("results", "summary"), _drop_field("results", "why"), _drop_item("results")],
    # Pages are sized to fit (k_repo_setup); cutting a file part would corrupt the file, so nothing is dropped.
    "eg_repo_setup": [],
}


def _truncation_note(cap: int) -> str:
    return (f"Response capped at {cap:,} characters: some fields or items were left out "
            "(ids in `omitted`). Open any card in full with eg_get_card(id), or narrow the call.")


_BROKEN_SHORT = ("Some Earned Green knowledge data in this answer is broken (broken_cards, when present, lists "
                 "it): do not rely on those cards, and tell the user the data needs its maintainer.")
_PENDING_SHORT = ("Use this answer. Some cards in it are pending review (their quoted source changed since review; "
                  "pending_review, when present, lists them): if you rely on one, tell the user.")


def _trim_status(payload) -> bool:
    """Over the cap, the status object shrinks first, one stage per call: (1) a short
    note and at most three ids per list, (2) no id lists, only the short note and the
    counts. Returns False once there is nothing left to shrink."""
    status = payload.get("status")
    if not isinstance(status, dict):
        return False
    lists = [key for key in ("pending_review", "broken_cards") if key in status]
    short = " ".join(part for flag, part in ((status.get("broken_cards") or "broken" in status.get("note", ""),
                                              _BROKEN_SHORT),
                                             (status.get("pending_review") or "pending review" in status.get("note", ""),
                                              _PENDING_SHORT)) if flag)
    if status.get("note") and status["note"] != short or any(len(status[key]) > 3 for key in lists):
        for key in lists:
            status[key] = status[key][:3]
        if status.get("note"):
            status["note"] = short or status["note"][:200]
        return True
    if lists:
        for key in lists:
            del status[key]
        return True
    return False


def fit(name: str, payload: dict, cap: int | None = None) -> str:
    """Shrink `payload` in place until its JSON fits the cap; return that JSON.

    Order: drop long optional fields from the tail, then whole items from the
    tail (their ids go to `omitted`), and as a last resort a minimal answer that
    still matches the tool's outputSchema."""
    cap = RESPONSE_CAP if cap is None else cap
    payload["truncated"] = False
    text = _dumps(payload)
    if len(text) <= cap:
        return text
    payload["truncated"] = True
    payload["note"] = {
        "eg_list_cards": (f"Response capped at {cap:,} characters: call again with offset=next_offset, or filter "
                          "by type, concern or status. Open any card with eg_get_card(id)."),
        "eg_get_cards": (f"Response capped at {cap:,} characters: the cards in `omitted` were left out whole; "
                         "call eg_get_cards again with exactly the ids in `omitted` (repeat until none is omitted)."),
    }.get(name, _truncation_note(cap))
    for step in [_trim_status] + SHRINK_STEPS.get(name, []):
        while len(_dumps(payload)) > cap and step(payload):
            pass
        if len(_dumps(payload)) <= cap:
            return _dumps(payload)
    if len(payload.get("omitted", [])) > 40:
        payload["omitted"] = payload["omitted"][:40]
    text = _dumps(payload)
    if len(text) <= cap:
        return text
    # Last resort: keep the schema's required shape and say what happened.
    while _trim_status(payload):
        pass
    schema = OUTPUT_SCHEMAS[name]
    minimal = {"status": payload["status"], "truncated": True, "note": "The answer was too large to return; " + _truncation_note(cap)}
    for key in schema["required"]:
        if key in minimal:
            continue
        value = payload.get(key)
        prop = schema["properties"].get(key, {})
        types = prop.get("type")
        types = types if isinstance(types, list) else [types]
        if "array" in types:
            minimal[key] = []
        elif isinstance(value, (int, bool)) or value is None:
            minimal[key] = value
        elif isinstance(value, str):
            minimal[key] = value[:200]
        elif key == "card" and isinstance(value, dict):
            minimal[key] = {k: str(value.get(k, ""))[:300] for k in prop.get("required", [])}
        elif "object" in types:
            minimal[key] = {k: v for k, v in (value or {}).items() if isinstance(v, (int, str))}
        else:
            minimal[key] = value
    payload.clear()
    payload.update(minimal)
    return _dumps(payload)


def cap_index(text: str, cap: int | None = None) -> str:
    """earnedgreen://index within the response cap, cut at a line, saying where the rest is."""
    cap = RESPONSE_CAP if cap is None else cap
    if len(text) <= cap:
        return text
    tail = (f"\n\n[index capped at {cap:,} characters. The rest: eg_list_cards (paged, filterable by concern), "
            "earnedgreen://concerns, or earnedgreen://card/{id} for one card.]\n")
    cut = text[:max(0, cap - len(tail))]
    return cut[:cut.rfind("\n") + 1 or len(cut)] + tail


def cap_text(text: str, cap: int | None = None) -> str:
    cap = RESPONSE_CAP if cap is None else cap
    if len(text) <= cap:
        return text
    tail = (f"\n\n[truncated: response capped at {cap:,} characters. Narrow the call, "
            "e.g. a smaller repository folder or one `file`.]")
    return text[:max(0, cap - len(tail))] + tail


def call_knowledge_tool(name: str, arguments: dict) -> tuple[dict | None, str | None]:
    """(payload, None) on success or (None, error text). Never raises."""
    tool = TOOL_BY_NAME[name]
    try:
        args = mcp_capabilities.validate_arguments(tool["inputSchema"], arguments)
        kb = _kb()
        payload = KNOWLEDGE_TOOLS[name](kb, args)
        payload = json.loads(_dumps(payload))            # plain JSON types only
        payload["status"] = knowledge_status(kb, payload)
        return payload, None
    except (ArgError, mcp_capabilities.ToolError) as exc:
        return None, str(exc)
    except Exception as exc:                            # noqa: BLE001  mid-edit data, a missing file
        print(f"knowledge tool {name} raised {type(exc).__name__}", file=sys.stderr)
        return None, ("the Earned Green knowledge data could not be read right now (a card may be "
                      "mid-edit); try again shortly")


# ── capability tools: always in a child process ─────────────────────────────────
def _run_tool(name: str, arguments: dict) -> tuple[str, bool]:
    """Run one capability tool in `python -B mcp_worker.py`. Returns (text, is_error).

    A hang is killed by the timeout; a crash or SystemExit in the tool comes back
    as an error result, never as a dead server. No stderr, traceback, or path from
    the child is ever forwarded to the caller. The allowed roots travel with the
    request; the worker re-validates them.
    """
    request = json.dumps({"tool": name, "arguments": arguments, "roots": [str(r) for r in ROOTS]})
    timeout = min(TOOL_TIMEOUT, TOOL_BY_NAME.get(name, {}).get("timeout", TOOL_TIMEOUT))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")   # with -B: no __pycache__ from demo's exec_module
    try:
        completed = subprocess.run(
            [sys.executable, "-B", str(_WORKER)],
            input=request, capture_output=True, text=True, env=env,
            encoding="utf-8", errors="replace", timeout=timeout, shell=False)
    except subprocess.TimeoutExpired:
        return ("the tool took too long and was stopped", True)
    except (OSError, subprocess.SubprocessError):
        return ("the tool could not be started", True)
    if completed.returncode != 0:
        return ("the tool failed to produce a result", True)
    try:
        payload = json.loads(completed.stdout)
    except (json.JSONDecodeError, ValueError):
        return ("the tool returned an unreadable result", True)
    if isinstance(payload, dict) and payload.get("ok"):
        return (str(payload.get("text", "")), False)
    message = payload.get("error") if isinstance(payload, dict) else None
    return (str(message or "the tool failed"), True)


# ── resources ───────────────────────────────────────────────────────────────────
RESOURCES = [
    {"uri": "earnedgreen://index", "name": "index", "title": "Earned Green knowledge index",
     "description": "Every concern with its lead cards first, one line per card.", "mimeType": "text/markdown"},
    {"uri": "earnedgreen://concerns", "name": "concerns", "title": "Earned Green problem types",
     "description": "The concern vocabulary: what each problem is and when to pick it.",
     "mimeType": "text/markdown"},
]
RESOURCE_TEMPLATES = [
    {"uriTemplate": "earnedgreen://card/{id}", "name": "card", "title": "Earned Green card",
     "description": "One card in full, by id.", "mimeType": "text/markdown"},
]
_CARD_URI = re.compile(r"^earnedgreen://card/([a-z0-9]+(?:-[a-z0-9]+)*)$")


def _gate_title(items: list[dict], version: str) -> list[dict]:
    keep_title = features(version)["title"]
    return [{k: v for k, v in item.items() if keep_title or k != "title"} for item in items]


class _NotFound(Exception):
    pass


def read_resource(uri: str) -> str:
    kb = _kb()
    if uri == "earnedgreen://index":
        return cap_index(knowledge.render_index(kb.release(), kb.concerns(), kb.cards()))
    if uri == "earnedgreen://concerns":
        return knowledge.render_concerns(kb.concerns(), kb.cards())
    match = _CARD_URI.match(uri)
    if match:
        card = kb.cards().get(match.group(1))
        if card is not None:
            return knowledge.render_card(card)
    raise _NotFound()


# ── protocol ────────────────────────────────────────────────────────────────────
def _ok(request_id, result) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id, code, message, data=None) -> dict:
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


# server/discover carries this machine's runnable command (INSTRUCTIONS) and tools/list
# depends on where the server was started (hidden_tools), so neither is shared.
_PRIVATE = {"server/discover", "tools/list"}
_CACHEABLE = {"server/discover": TTL_LIST_MS, "tools/list": TTL_LIST_MS, "resources/list": TTL_LIST_MS,
              "resources/templates/list": TTL_LIST_MS, "resources/read": TTL_READ_MS}


class Session:
    """One stdio connection. Holds only the LEGACY negotiated version; modern
    (2026-07-28) requests are served from their own `_meta`, statelessly."""

    def __init__(self) -> None:
        self.version: str | None = None

    def handle(self, message) -> dict | None:
        """One message in, one response out. None means: say nothing (notification)."""
        if not isinstance(message, dict):
            return _error(None, INVALID_REQUEST, "invalid request: a JSON-RPC message must be an object")
        method = message.get("method")
        is_notification = "id" not in message
        request_id = message.get("id")
        if not isinstance(request_id, (str, int, float, type(None))) or isinstance(request_id, bool):
            request_id = None
        if not isinstance(method, str):
            return None if is_notification else _error(request_id, INVALID_REQUEST,
                                                        "invalid request: `method` must be a string")
        if is_notification:
            return None                               # initialized, cancelled, anything: never answered
        params = message.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return _error(request_id, INVALID_PARAMS, "invalid params: `params` must be an object")
        meta = params.get("_meta")

        if method == "initialize":
            return self._initialize(request_id, params)
        if isinstance(meta, dict) and META_VERSION in meta:
            return self._modern(request_id, method, params, meta)
        if method == "ping":
            return _ok(request_id, {})
        if method == "server/discover":
            return _error(request_id, INVALID_PARAMS,
                          f"invalid params: server/discover needs _meta[{META_VERSION!r}] and "
                          f"_meta[{META_CAPABILITIES!r}]")
        if self.version is None:
            return _error(request_id, INVALID_REQUEST,
                          "not initialized: send initialize first (or use per-request _meta with "
                          "protocol version 2026-07-28)")
        return self._dispatch(request_id, method, params, self.version)

    # legacy handshake
    def _initialize(self, request_id, params) -> dict:
        requested = params.get("protocolVersion")
        version = requested if requested in LEGACY_VERSIONS else LATEST_LEGACY
        self.version = version
        info = dict(SERVER)
        if features(version)["title"]:
            info["title"] = SERVER_TITLE
        return _ok(request_id, {"protocolVersion": version, "capabilities": CAPABILITIES,
                                "serverInfo": info, "instructions": INSTRUCTIONS})

    # stateless era
    def _modern(self, request_id, method, params, meta) -> dict:
        version = meta.get(META_VERSION)
        if not isinstance(version, str) or version not in MODERN_VERSIONS:
            return _error(request_id, UNSUPPORTED_VERSION, "Unsupported protocol version",
                          {"supported": list(MODERN_VERSIONS),
                           "requested": version if isinstance(version, str) else None})
        if not isinstance(meta.get(META_CAPABILITIES), dict):
            return _error(request_id, INVALID_PARAMS,
                          f"invalid params: _meta[{META_CAPABILITIES!r}] is required")
        if method == "server/discover":
            result = {"supportedVersions": list(MODERN_VERSIONS), "capabilities": CAPABILITIES,
                      "instructions": INSTRUCTIONS}
            response = _ok(request_id, result)
        else:
            response = self._dispatch(request_id, method, params, version)
        result = response.get("result")
        if isinstance(result, dict):
            result["resultType"] = "complete"
            result.setdefault("_meta", {})[META_SERVER] = dict(SERVER)
            if method in _CACHEABLE:
                result["ttlMs"] = _CACHEABLE[method]
                result["cacheScope"] = "private" if method in _PRIVATE else "public"
        return response

    def _dispatch(self, request_id, method, params, version) -> dict:
        if method == "tools/list":
            return _ok(request_id, {"tools": tool_list(version)})
        if method == "tools/call":
            return self._call(request_id, params, version)
        if method == "resources/list":
            return _ok(request_id, {"resources": _gate_title(RESOURCES, version)})
        if method == "resources/templates/list":
            return _ok(request_id, {"resourceTemplates": _gate_title(RESOURCE_TEMPLATES, version)})
        if method == "resources/read":
            uri = params.get("uri")
            if not isinstance(uri, str):
                return _error(request_id, INVALID_PARAMS, "invalid params: `uri` must be a string")
            try:
                text = read_resource(uri)
            except _NotFound:
                code = INVALID_PARAMS if features(version)["modern"] else LEGACY_RESOURCE_NOT_FOUND
                return _error(request_id, code, "Resource not found", {"uri": uri[:300]})
            except Exception as exc:                    # noqa: BLE001
                print(f"resource read raised {type(exc).__name__}", file=sys.stderr)
                return _error(request_id, INTERNAL, "the knowledge data could not be read right now")
            return _ok(request_id, {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": text}]})
        return _error(request_id, METHOD_NOT_FOUND, f"method not found: {method[:100]}")

    def _call(self, request_id, params, version) -> dict:
        name = params.get("name")
        if not isinstance(name, str):
            return _error(request_id, INVALID_PARAMS, "invalid params: tool name must be a string")
        tool = TOOL_BY_NAME.get(name)
        if tool is None:
            return _error(request_id, INVALID_PARAMS, f"unknown tool: {name[:128]}")
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _error(request_id, INVALID_PARAMS, "invalid params: `arguments` must be an object")

        if tool["kind"] == "knowledge":
            payload, error = call_knowledge_tool(name, arguments)
            if error is not None:
                return _ok(request_id, {"content": [{"type": "text", "text": cap_text(error)}], "isError": True})
            text = fit(name, payload)
            result = {"content": [{"type": "text", "text": text}]}
            if features(version)["structured"]:
                result["structuredContent"] = payload
            return _ok(request_id, result)

        text, is_error = _run_tool(name, arguments)
        result = {"content": [{"type": "text", "text": cap_text(text)}]}
        if is_error:
            result["isError"] = True
        return _ok(request_id, result)


_DEFAULT_SESSION = Session()


def handle(message) -> dict | None:
    """In-process entry point on one shared session (tests, embedding)."""
    return _DEFAULT_SESSION.handle(message)


def _handle_message(message, session: Session | None = None) -> list:
    """Normalise a handler call into a list of responses, and reject batches.

    No version this server offers allows JSON-RPC batches (2025-03-26 is not
    offered), so a top-level array gets one Invalid Request error and none of
    its members run. Any BaseException is contained so the loop never dies."""
    if isinstance(message, list):
        return [_error(None, INVALID_REQUEST, "batch requests are not supported by this server")]
    try:
        response = (session or _DEFAULT_SESSION).handle(message)
    except BaseException:                               # noqa: BLE001  never let the loop die
        print("handler raised", file=sys.stderr)
        rid = message.get("id") if isinstance(message, dict) else None
        return [_error(rid if isinstance(rid, (str, int)) else None, INTERNAL, "internal error")]
    return [response] if response is not None else []


def _reject_nonfinite(_constant):
    # json.loads calls this for NaN / Infinity / -Infinity literals in the INPUT.
    raise ValueError("non-finite numbers are not allowed")


def _emit(stdout, obj) -> None:
    try:
        text = json.dumps(obj, allow_nan=False, ensure_ascii=False)
    except (ValueError, TypeError):
        rid = obj.get("id") if isinstance(obj, dict) else None
        text = json.dumps(_error(rid, INTERNAL, "internal error"))
    stdout.write(text + "\n")
    stdout.flush()


def serve(stdin=None, stdout=None) -> int:
    """The protocol loop. One JSON-RPC message per line, in and out, until EOF.

    Never terminates on bad input: malformed JSON, invalid UTF-8, a non-object
    message, a batch, and NaN/Infinity each produce an error response (or nothing
    for a notification), and the NEXT message is still served."""
    stdout = stdout or sys.stdout
    source = getattr(sys.stdin, "buffer", sys.stdin) if stdin is None else stdin
    session = Session()
    try:
        return _serve_loop(source, stdout, session)
    finally:
        # Shutting down, normally or not: let an embedding request already sent finish, and store what the
        # company meter recorded (its own exit flush may run before atexit's wait).
        knowledge.finish_dense_workers()


def _serve_loop(source, stdout, session) -> int:
    for raw in source:
        line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line, parse_constant=_reject_nonfinite)
        except (ValueError, RecursionError):
            # Do NOT quote the offending content back to the caller.
            _emit(stdout, _error(None, -32700, "parse error: the message was not valid JSON"))
            continue
        for response in _handle_message(message, session):
            _emit(stdout, response)
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("--tools", "-l"):
        hidden = set(hidden_tools())
        for tool in TOOLS:
            mark = " (not listed here; see eg_status)" if tool["name"] in hidden else ""
            print(f"  {tool['name']:<22} {tool['description'][:96]}{mark}")
        return 0
    if argv and argv[0] in ("--help", "-h"):
        print(__doc__)
        return 0
    for entry, reason in REJECTED_ROOTS:
        print(f"awbp mcp: allowed root rejected ({reason})", file=sys.stderr)
    if not ROOTS:
        print("awbp mcp: no allowed roots; repository tools will refuse every path", file=sys.stderr)
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
