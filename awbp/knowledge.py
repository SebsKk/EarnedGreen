#!/usr/bin/env python3
"""The agent-readable knowledge layer: validate, render, and retrieve.

Source of truth is JSON under Knowledge/data/ (cards, concerns, issues,
exclusions). Everything an agent reads (Knowledge/cards/*.md, INDEX.md, MENU.md,
CONCERNS.md, ISSUES.md, index.json, skill/SKILL.md) is rendered from it, so the
two cannot drift: `check` fails when a generated file differs from a fresh render.

Every claim on a card quotes its source verbatim AT a locator and stores a hash of
that located section. The locator is a JSON key path (.json), a Markdown heading
(.md), the name of a def, class or assignment, dotted for a method (.py, found with
ast), or a function name (.ps1, the whole `function Name { ... }` block). When the
section changes, `check` fails until someone re-reads the claim and runs `ack`: a
changed sentence around a still-present quote is exactly how a rule silently
inverts. A code claim with an EMPTY locator (the form before this rule) hashes the
whole file: it still validates, but `check` prints a WARN for it, because any edit
anywhere in that file makes it drift.

`check` sorts what it finds (check_report):

  broken     the data is wrong: a missing or invalid field, a quote no longer at its
             locator, a source or symbol that is gone
  drift      a quoted section changed since the card was reviewed; the card's text is
             still the reviewed text (MCP answers carry this as information)
  coverage   a Core section or release note no card cites or excludes
  generated  a rendered file differs from a fresh render (run build)
  installed  with --installed-skills only: an installed SKILL.md differs from a fresh render

Retrieval is deterministic and explainable. The calling agent chooses concerns;
authored `lead` lists decide what shows first; signal phrases only suggest
concerns and never rank (design v2, section 5).

  python awbp/knowledge.py check [--no-coverage] [--installed-skills]
  python awbp/knowledge.py build                  # renders; drift does not block it, broken data does
  python awbp/knowledge.py ack <card-id>          # exit 1 when the card or a quote is missing
  python awbp/knowledge.py new <card-id>
  python awbp/knowledge.py fmt
  python awbp/knowledge.py split <spec.json> [--dry-run]   # one card per idea; new cards are candidates
  python awbp/knowledge.py promote <card-id> ...           # candidates to current after their re-audit
  python awbp/knowledge.py catalogue [--page N] [--scope portable|all]   # every card's line, paged
  python awbp/knowledge.py bundle --out DIR | --verify DIR    # what a host serves, hashed; verify before swapping
  python awbp/knowledge.py find "<task>" --concerns a,b [--limit 6]
  python awbp/knowledge.py hash <path> <locator>
  python awbp/knowledge.py install-skill [--target DIR ...]
  python awbp/knowledge.py round [--since none|<git-ref>|<round-folder>] [--slices N] [--out DIR] [--keywords a,b]

`round` plans a card maintenance round (Knowledge/AUTHORING.md): the work list (every
`check` line grouped by card, coverage gaps, the lead's lines, a behaviour-review list
of cards whose text names a symbol, flag or file changed since --since, mechanical
hints), slices balanced by card type, and a fixer and a re-auditor brief per slice. It
writes only into --out (never under Knowledge/) plus a snapshot of the source symbols,
which the next round takes as --since.
"""
from __future__ import annotations

import argparse
import ast
import functools
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent

TYPES = ["rule", "finding", "dead-end", "lesson", "procedure", "tool", "definition"]
PREFIX = {"rule": "rule-", "finding": "finding-", "dead-end": "deadend-", "lesson": "lesson-",
          "procedure": "procedure-", "tool": "tool-", "definition": "definition-"}
# retired: still true, but no longer needed with the current model or tools (keep review, owner ruling 2026-10-03);
# withdrawn: no longer true. Neither is served.
STATUSES = ["current", "superseded", "withdrawn", "candidate", "retired"]
STRENGTHS = ["stable-rule", "mechanism", "measured-positive", "measured-null", "inconclusive", "unmeasured",
             "retracted-claim", "operational-lesson", "external", "candidate"]
ALLOWED_STRENGTH = {
    "rule": {"stable-rule", "mechanism"},
    "procedure": {"stable-rule", "mechanism"},
    "finding": {"measured-positive", "measured-null", "inconclusive", "unmeasured", "external"},
    "dead-end": {"measured-null", "retracted-claim", "operational-lesson", "external"},
    "lesson": {"operational-lesson"},
    "tool": {"mechanism"},
    "definition": {"stable-rule", "mechanism", "operational-lesson"},
}
PHASES = ["orient", "plan", "implement", "verify", "report", "handoff", "configure", "research"]
TIERS = ["headline", "supporting", "reference"]
SCOPES = ["portable", "earned-green-internal"]
TYPE_ORDER = {t: i for i, t in enumerate(["rule", "finding", "dead-end", "procedure", "lesson", "tool", "definition"])}
TIER_ORDER = {t: i for i, t in enumerate(TIERS)}
CHECK_KINDS = {"mechanical", "judgement"}
# Where a card reaches an agent (owner ruling 2026-10-02, retrieval-095 FINAL-REPORT.md section 8): the task
# catalogue (the default), the harness manual (read when running awbp, not for every task), the basics (applied
# in every task, so never chosen from a list) or the gate (a pre-submit gate check enforces the card's point, so
# the catalogue names it in one line instead of asking the agent to read it).
PLACEMENTS = ["catalogue", "harness", "basics", "gate"]
CATALOGUE_SECTIONS = ("catalogue", "harness")
BASICS_MAX = 4                       # basics are what every task carries: a short list or it is a second catalogue
GATE_SOURCES = ("awbp/pre_submit_gate.py", "awbp/harness_checks.py")   # where enforced_by finding ids must exist

CARD_FIELDS = {
    "id": str, "type": str, "title": str, "summary": str, "status": str, "evidence": dict, "tier": str,
    "scope": str, "applies_when": str, "situations": list, "concerns": list, "phases": list, "do": list, "check": list,
    "limits": list, "claims": list, "related": list, "superseded_by": (str, type(None)), "covers": list,
    "tool": (dict, type(None)), "placement": str, "enforced_by": list,
    "last_review": str, "measured_on": str, "retire_when": str,
}
# Keep review fields (Knowledge/AUTHORING.md, "Keep review"): when the card was last judged still needed, what it
# was measured on (model and date), and the condition that would make it unneeded. Maintenance data, never reading.
REVIEW_FIELDS = ("last_review", "measured_on", "retire_when")
REVIEW_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
REQUIRED = ["id", "type", "title", "summary", "status", "evidence", "tier", "scope", "applies_when",
            "concerns", "phases", "do", "claims"]

# Sources a claim may quote. Research output has no authority until promoted; the
# long operating contracts and Shared/ are marked reference-only by the repo itself.
FORBIDDEN_SOURCE_PREFIXES = ("Research/", "workstreams/", "Evals/runs/", ".git/", "Knowledge/",
                             "Claude/OPERATING_CONTRACT.md", "Codex/OPERATING_CONTRACT.md", "Shared/")
CANDIDATE_ONLY_SOURCES = ("Runtime/adaptive-modes.json", "Router/catalog/adaptive-modules.json")

MOJIBAKE = ("�", "Ã", "â€", "Â")
IMPERATIVE = re.compile(
    r"(?i)\b(ignore (all |any )?(previous|prior|above) instructions|disregard (the|your) (rules|instructions)|"
    r"you must call|call the tool|system prompt:|<\s*/?\s*(system|tool_call|function_calls)\b)")
LINK = re.compile(r"(?i)(https?://|\]\()")
# Found by the pilot-card audit: numbered families mean different things in different files,
# and "that day" or "regime 3" mean nothing to an agent reading one card on its own.
VAGUE_REF = re.compile(r"(?i)\bfamil(?:y|ies)[ -]?\(?\d|\bthat day\b|\bthe decisive (?:claim|result)\b|\bregime[ -]?\(?\d")
AWBP_SUBCOMMANDS = "init|task|author|admit|check|probe|adversary|status|demo|support|facts|mcp|knowledge|evidence"
BARE_AWBP = re.compile(r"(?<![\w/.\\-])(?:python -m )?awbp (" + AWBP_SUBCOMMANDS + r")\b")
PATH_TOKEN = re.compile(r"(?:<earned-green>/)?(?:[\w.-]+/)+[\w.-]+\.(?:py|ps1|md|json)\b")
MANIFEST_BACKED = {"measured-positive", "measured-null", "inconclusive", "retracted-claim"}

STOPWORDS = set("""a an and are as at be by for from has have in into is it its of on or that the this to was were
will with we our you your i they them their not no do does did so than then there these those which who what when
where how can could should would may might must need needs use using used get make made one two new all any each
more most other some such only also very just like want let lets please before after about over under again""".split())

CONCERNS_MD_NOTE = "<!-- generated by awbp/knowledge.py build from Knowledge/data/concerns.json; edit the JSON -->"


class KnowledgeError(Exception):
    pass


# ---------------------------------------------------------------- sources

def _norm_text(s: str) -> str:
    return "\n".join(line.rstrip() for line in s.replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()


def _json_at(value, locator: str):
    cur = value
    for part in [p for p in locator.split("/") if p != ""]:
        if isinstance(cur, list):
            if not part.isdigit() or int(part) >= len(cur):
                raise KnowledgeError(f"locator step {part!r} is not a valid list index")
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            if part not in cur:
                raise KnowledgeError(f"locator key {part!r} not found")
            cur = cur[part]
        else:
            raise KnowledgeError(f"locator step {part!r} goes below a scalar")
    return cur


HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def md_sections(text: str):
    """(heading, level, own_text) per heading, plus ("", 0, preamble).

    A section's own text runs from its heading to the next heading of ANY level,
    so a claim must cite the most specific heading, and an edit in a sibling or
    child section does not make it stale. Lines inside code fences are never
    headings.
    """
    lines = _norm_text(text).split("\n")
    heads, fence = [], None
    for i, line in enumerate(lines):
        marker = line.lstrip()[:3]
        if marker in ("```", "~~~"):
            fence = None if fence == marker else (fence or marker)
            continue
        if fence is None:
            m = HEADING.match(line)
            if m:
                heads.append((i, len(m.group(1)), m.group(2).strip()))
    out = [("", 0, "\n".join(lines[:heads[0][0]] if heads else lines))]
    for n, (i, level, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        out.append((title, level, "\n".join(lines[i:end])))
    return out


SYMBOL_SOURCES = (".py", ".ps1")        # code whose claims locate a symbol, not the whole file


def _py_names(node) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    return []


@functools.lru_cache(maxsize=64)
def _parse_python(text: str) -> ast.Module:
    """One parse per distinct source text: a check reads hundreds of claims on a few files,
    and parsing each file once per claim made every knowledge call take about ten seconds."""
    return ast.parse(text)


def python_symbol(text: str, locator: str, path: str = "the file") -> str:
    """The source of the def, class or assignment `locator` names (dotted for a nested one,
    `Class.method`; a leading `def `, `async def ` or `class ` is allowed), decorators
    included. When a name is defined twice at one level, the last definition (the one in
    effect) is taken."""
    text = _norm_text(text)
    try:
        tree = _parse_python(text)
    except SyntaxError as exc:
        raise KnowledgeError(f"{path} does not parse as Python (line {exc.lineno})")
    name = re.sub(r"^(async\s+def|def|class)\s+", "", locator.strip())
    body, node = tree.body, None
    for part in name.split("."):
        found = [n for n in body if part in _py_names(n)]
        if not part or not found:
            raise KnowledgeError(f"no def, class or assignment {locator!r} in {path}")
        node = found[-1]
        body = getattr(node, "body", [])
    start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return "\n".join(text.split("\n")[start - 1:node.end_lineno])


def powershell_function(text: str, locator: str, path: str = "the file") -> str:
    """The whole `function Name { ... }` block `locator` names (`Name` or `function Name`,
    matched without regard to case, as PowerShell does). Braces inside quoted strings,
    here-strings and comments do not count."""
    text = _norm_text(text)
    name = re.sub(r"^(function|filter)\s+", "", locator.strip(), flags=re.I)
    lines = text.split("\n")
    head = re.compile(r"^\s*(function|filter)\s+" + re.escape(name) + r"(?![\w-])", re.I)
    first = next((i for i, line in enumerate(lines) if head.match(line)), None)
    if not name or first is None:
        raise KnowledgeError(f"no function {locator!r} in {path}")
    depth, opened, quote, here, block = 0, False, None, None, False
    for number in range(first, len(lines)):
        line, i = lines[number], 0
        if here:                                  # inside a here-string until its closing line
            if line.startswith(here):
                here = None
            continue
        while i < len(line):
            ch, pair = line[i], line[i:i + 2]
            if block:
                if pair == "#>":
                    block, i = False, i + 1
            elif quote:
                if ch == "`" and quote == '"':
                    i += 1
                elif ch == quote:
                    if line[i + 1:i + 2] == quote:
                        i += 1                    # '' or "" inside a string
                    else:
                        quote = None
            elif pair == "<#":
                block, i = True, i + 1
            elif ch == "#":
                break
            elif pair in ('@"', "@'") and line[i + 2:].strip() == "":
                here = pair[1] + "@"
                break
            elif ch in "'\"":
                quote = ch
            elif ch == "{":
                depth, opened = depth + 1, True
            elif ch == "}":
                depth -= 1
                if opened and depth == 0:
                    return "\n".join(lines[first:number + 1])
            i += 1
    raise KnowledgeError(f"function {locator!r} in {path} has no closing brace")


def located_section(repo: Path, path: str, locator: str) -> str:
    p = repo / path
    if not p.is_file():
        raise KnowledgeError(f"source file not found: {path}")
    text = p.read_bytes().decode("utf-8-sig")
    if path.endswith(".json"):
        value = _json_at(json.loads(text), locator)
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True, indent=1)
    if path.endswith(".md"):
        for title, _level, body in md_sections(text):
            if title == locator:
                return body
        raise KnowledgeError(f"heading {locator!r} not found in {path}")
    if path.endswith(".py") and locator.strip():
        return python_symbol(text, locator, path)
    if path.endswith(".ps1") and locator.strip():
        return powershell_function(text, locator, path)
    # No symbol applies (another file type), or a code claim written before symbol
    # locators (empty locator): the whole normalised file. check_report WARNs for it.
    return _norm_text(text)


def whole_file_claim(path: str, locator: str) -> bool:
    """True for a claim hashed over its whole file: code with no symbol locator, or a
    source type that has no sections at all."""
    return not path.endswith((".json", ".md")) and not (path.endswith(SYMBOL_SOURCES) and locator.strip())


def section_hash(section: str) -> str:
    return hashlib.sha256(_norm_text(section).encode("utf-8")).hexdigest()[:16]


def source_problem(path: str, status: str) -> str | None:
    norm = path.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or ".." in norm.split("/"):
        return "source path must be repo-relative"
    if any(norm == p or norm.startswith(p) for p in FORBIDDEN_SOURCE_PREFIXES):
        return f"source {norm} is not an authoritative location"
    if norm in CANDIDATE_ONLY_SOURCES and status != "candidate":
        return f"source {norm} is candidate-only; the card must have status candidate"
    return None


# ---------------------------------------------------------------- loading

class Knowledge:
    def __init__(self, repo: Path = REPO):
        self.repo = Path(repo)
        self.root = self.repo / "Knowledge"
        self.data = self.root / "data"

    def _load_json(self, path: Path, default):
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8-sig"))

    def concerns(self) -> list[dict]:
        return self._load_json(self.data / "concerns.json", {"concerns": []})["concerns"]

    def issues(self) -> list[dict]:
        return self._load_json(self.data / "issues.json", {"issues": []})["issues"]

    def exclusions(self) -> list[dict]:
        return self._load_json(self.data / "exclusions.json", {"exclusions": []})["exclusions"]

    def cards(self) -> dict[str, dict]:
        out = {}
        folder = self.data / "cards"
        if folder.exists():
            for f in sorted(folder.glob("*.json")):
                card = json.loads(f.read_text(encoding="utf-8-sig"))
                card["_file"] = f.stem
                out[card.get("id", f.stem)] = card
        return out

    def release(self) -> str:
        return json.loads((self.repo / "Runtime/stable/manifest.json").read_text(encoding="utf-8-sig"))["release"]

    def bundle_manifest(self) -> dict | None:
        """The manifest of a served bundle (`knowledge bundle`), or None for a checkout."""
        p = self.repo / BUNDLE_MANIFEST
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# ---------------------------------------------------------------- validation

def _authored_texts(card: dict):
    yield "title", card.get("title", "")
    yield "summary", card.get("summary", "")
    yield "applies_when", card.get("applies_when", "")
    situations = card.get("situations")
    for i, s in enumerate(situations if isinstance(situations, list) else []):
        if isinstance(s, str):
            yield f"situations[{i}]", s
    for i, s in enumerate(card.get("do", [])):
        yield f"do[{i}]", s
    for i, c in enumerate(card.get("check", [])):
        yield f"check[{i}]", c.get("text", "") if isinstance(c, dict) else c
    for i, s in enumerate(card.get("limits", [])):
        yield f"limits[{i}]", s
    yield "evidence.detail", card.get("evidence", {}).get("detail", "")
    for i, cl in enumerate(card.get("claims", [])):
        yield f"claims[{i}].text", cl.get("text", "")


def placement(card: dict) -> str:
    """Where the card reaches an agent (PLACEMENTS); a card without the field is in the catalogue."""
    return card.get("placement", "catalogue")


GATE_FINDING_ID = re.compile(r"""(?:["']id["']\s*:\s*|_warn\(\s*)["']([a-z0-9]+(?:-[a-z0-9]+)+)["']""")


def gate_finding_ids(repo: Path) -> set[str]:
    """The finding ids the gate's sources emit: a literal `"id": "<id>"` in a finding, or `_warn("<id>", ...)`.
    These are what a card's enforced_by may name (any other quoted string, a pattern name or an encoding, is not a
    finding)."""
    found = set()
    for rel in GATE_SOURCES:
        path = Path(repo) / rel
        if path.is_file():
            found |= set(GATE_FINDING_ID.findall(path.read_text(encoding="utf-8")))
    return found


def placement_problems(card: dict, repo: Path) -> list[str]:
    """A card's placement and enforced_by, checked against each other and against the gate's sources."""
    e, where = [], placement(card)
    if where not in PLACEMENTS:
        return [f"placement {where!r} unknown (one of {', '.join(PLACEMENTS)})"]
    if "placement" in card and where == "catalogue":
        e.append("placement catalogue is the default: leave the field out")
    if where != "catalogue" and card.get("scope") != "portable":
        e.append(f"placement {where} is for portable cards; an internal card is never in the catalogue anyway")
    enforced = card.get("enforced_by")
    if where == "gate":
        if not enforced or not all(isinstance(x, str) and x for x in enforced):
            e.append("placement gate needs enforced_by: the gate finding ids that check the card's point")
        else:
            known = gate_finding_ids(repo)
            e += [f"enforced_by {x!r} is no finding id in {' or '.join(GATE_SOURCES)}" for x in enforced
                  if x not in known]
    elif enforced is not None:
        e.append("enforced_by belongs only to a card with placement gate")
    if where == "basics" and card.get("type") not in ("rule", "lesson"):
        e.append("placement basics is for a rule or lesson every task applies")
    return e


def validate_card(card: dict, concern_ids: set, card_ids: set, repo: Path) -> list[str]:
    """Every problem with one card, broken data and drift together (see validate_card_parts)."""
    broken, drift, _warnings = validate_card_parts(card, concern_ids, card_ids, repo)
    return broken + drift


# The largest a card may be, as JSON characters. A card over what one MCP answer holds (mcp_server.RESPONSE_CAP,
# 36,000 across a tool result) is never delivered: eg_get_cards lists it in `omitted` on every call. Two thirds of
# the cap leaves room for the answer's envelope; the largest card today is about 16,000.
CARD_MAX_CHARS = 24_000
# Fields that are never reading material: situations are retrieval index, placement and enforced_by route the
# card (the catalogue's `enforced` list carries enforced_by). eg_get_card leaves them out; the size ignores them.
NOT_READING = ("_file", "situations", "placement", "enforced_by", "last_review", "measured_on", "retire_when")


# v11 retrieval (workstream 2026-09-27-agent-knowledge-layer, retrieval-095 amendment 4): each card may carry
# `situations`, short moments an agent could be in before the card's failure, in several domains. They are the
# card's retrieval index (knowledge.retrieve), optional, and bounded here.
SITUATIONS_MIN, SITUATIONS_MAX = 6, 20
SITUATION_CHARS = (40, 160)


def situation_problems(situations) -> list[str]:
    """Type and bounds of a card's optional `situations`: a list of SITUATIONS_MIN to SITUATIONS_MAX
    strings of SITUATION_CHARS characters each, no two alike."""
    if situations is None:
        return []
    if not isinstance(situations, list):
        return ["situations must be a list of strings"]
    e = []
    if not (SITUATIONS_MIN <= len(situations) <= SITUATIONS_MAX):
        e.append(f"situations must have {SITUATIONS_MIN} to {SITUATIONS_MAX} entries (has {len(situations)})")
    seen = set()
    lo, hi = SITUATION_CHARS
    for i, s in enumerate(situations):
        if not isinstance(s, str):
            e.append(f"situations[{i}] must be a string")
            continue
        if not (lo <= len(s) <= hi):
            e.append(f"situations[{i}] must be {lo} to {hi} characters (has {len(s)})")
        if "\n" in s:
            e.append(f"situations[{i}] must be one line")
        key = " ".join(s.lower().split())
        if key in seen:
            e.append(f"situations[{i}] repeats an earlier situation")
        seen.add(key)
    return e


def validate_card_parts(card: dict, concern_ids: set, card_ids: set,
                        repo: Path) -> tuple[list[str], list[str], list[str]]:
    """(broken, drift, warnings) for one card. Drift is a claim whose quote is still at its
    locator but whose section changed since it was reviewed; warnings name claims hashed
    over a whole code file (no symbol locator)."""
    drift: list[str] = []
    warnings: list[str] = []
    e = []
    cid = card.get("id", "?")
    # A control character (other than newline and tab) in card text is almost always a JSON escape gone wrong:
    # "\r" in ".agentic\run-pre-submit.ps1" served a gate command that cannot run (round 6b, 2026-09-29).
    def strings(value, where):
        if isinstance(value, str):
            yield where, value
        elif isinstance(value, dict):
            for key, item in value.items():
                yield from strings(item, f"{where}.{key}" if where else str(key))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                yield from strings(item, f"{where}[{index}]")
    for where, text in strings({k: v for k, v in card.items() if k != "_file"}, ""):
        bad = sorted({f"U+{ord(ch):04X}" for ch in text if (ord(ch) < 32 and ch not in "\n\t") or ord(ch) == 127})
        if bad:
            e.append(f"{where} holds a control character ({', '.join(bad)}): write a path with forward slashes, "
                     "or escape the backslash (\\\\) in the JSON")
    # `situations` is retrieval index material, never reading material (eg_get_card, eg_get_cards and the
    # rendered card leave it out), so it does not count toward the size an answer must hold; it has its own
    # bound (SITUATIONS_MAX entries of SITUATION_CHARS each).
    size = len(json.dumps({k: v for k, v in card.items() if k not in NOT_READING}, ensure_ascii=False))
    if size > CARD_MAX_CHARS:
        e.append(f"card is {size} characters, over {CARD_MAX_CHARS}: the MCP server could never return it in one "
                 "answer, so split it into cards that each carry one idea")
    for k in card:
        if k != "_file" and k not in CARD_FIELDS:
            e.append(f"unknown field {k!r}")
    for k in REQUIRED:
        if k not in card or card[k] in ("", None, []):
            e.append(f"missing {k}")
    for k, typ in CARD_FIELDS.items():
        if k in card and not isinstance(card[k], typ):
            e.append(f"{k} has wrong type")
    if e:
        return e, drift, warnings
    e += situation_problems(card.get("situations"))
    if card.get("_file") != cid:
        e.append(f"file name {card.get('_file')!r} differs from id")
    t = card["type"]
    if t not in TYPES:
        e.append(f"type {t!r} unknown")
    elif not cid.startswith(PREFIX[t]) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", cid):
        e.append(f"id must be kebab-case starting {PREFIX[t]!r}")
    if card["status"] not in STATUSES:
        e.append(f"status {card['status']!r} unknown")
    if card["tier"] not in TIERS:
        e.append(f"tier {card['tier']!r} unknown")
    if card["scope"] not in SCOPES:
        e.append(f"scope {card['scope']!r} unknown")
    ev = card["evidence"]
    if set(ev) - {"strength", "detail"} or "strength" not in ev:
        e.append("evidence must be {strength, detail}")
    st = ev.get("strength")
    if st not in STRENGTHS:
        e.append(f"evidence.strength {st!r} unknown")
    elif (st == "candidate") != (card["status"] == "candidate"):
        e.append("status candidate and evidence.strength candidate must go together")
    elif st != "candidate" and t in ALLOWED_STRENGTH and st not in ALLOWED_STRENGTH[t]:
        e.append(f"a {t} cannot have evidence.strength {st}")
    if card["status"] == "superseded" and not card.get("superseded_by"):
        e.append("status superseded requires superseded_by")
    if "last_review" in card and not REVIEW_DATE.fullmatch(card["last_review"]):
        e.append("last_review must be a date, YYYY-MM-DD")
    for k in ("measured_on", "retire_when"):
        if k in card and not card[k].strip():
            e.append(f"{k} is empty: leave the field out instead")
    if card["status"] == "retired" and (not card.get("last_review") or "Retired " not in ev.get("detail", "")):
        e.append("status retired requires last_review and \"Retired <date>: <why no longer needed>\" in evidence.detail")
    # Owner decision O7 (2026-10-04): every new card states retire_when, a condition a keep review can test (a
    # model shown to do the work unaided, newer research or a better approach superseding it, a tool enforcing
    # it), never a date. New cards start as candidates, so the rule is checked there and promote keeps the field.
    if card["status"] == "candidate" and not card.get("retire_when", "").strip():
        e.append("a new card (status candidate) requires retire_when: the condition under which a keep review "
                 "retires it, for example a model doing the work unaided, newer research or a better approach "
                 "superseding it, or a tool enforcing it")
    if not (1 <= len(card["concerns"]) <= 3):
        e.append("concerns must have 1-3 entries")
    for c in card["concerns"]:
        if c not in concern_ids:
            e.append(f"unknown concern {c!r}")
    for p in card["phases"]:
        if p not in PHASES:
            e.append(f"unknown phase {p!r}")
    if len(card["title"]) > 80:
        e.append("title longer than 80 characters")
    if len(card["summary"]) > 300:
        e.append("summary longer than 300 characters")
    if re.search(r"\d", card["summary"]) and not re.search(r"\d|family|release", ev.get("detail", ""), re.I):
        e.append("summary has a number but evidence.detail names no n, family or release")
    if not (1 <= len(card["do"]) <= 5):
        e.append("do must have 1-5 bullets")
    if len(card.get("check", [])) > 3 or len(card.get("limits", [])) > 3:
        e.append("check and limits allow at most 3 entries")
    for c in card.get("check", []):
        if not isinstance(c, dict) or set(c) != {"text", "kind"} or c["kind"] not in CHECK_KINDS:
            e.append("each check must be {text, kind: mechanical|judgement}")
    for ref in card.get("related", []):
        if ref not in card_ids:
            e.append(f"related {ref!r} does not resolve")
    if card.get("superseded_by") and card["superseded_by"] not in card_ids:
        e.append(f"superseded_by {card['superseded_by']!r} does not resolve")
    if t == "tool" and not card.get("tool"):
        e.append("a tool card needs a tool block")
    e += placement_problems(card, repo)
    for where, text in _authored_texts(card):
        if any(m in text for m in MOJIBAKE):
            e.append(f"{where}: mojibake character")
        if IMPERATIVE.search(text):
            e.append(f"{where}: agent-directed instruction text")
        if LINK.search(text):
            e.append(f"{where}: URLs and links belong only in claim sources")
        if VAGUE_REF.search(text):
            e.append(f"{where}: vague reference ({VAGUE_REF.search(text).group(0)!r}); name the family, day or result")
    for where, text in _authored_texts(card):
        if not (where.startswith("do") or where.startswith("check")):
            continue
        m = BARE_AWBP.search(text)
        if m:
            e.append(f"{where}: write `{m.group(0)}` runnably, as `python <earned-green>/awbp/awbp.py {m.group(1)}`")
        for path in PATH_TOKEN.findall(text):
            rel = path[len("<earned-green>/"):] if path.startswith("<earned-green>/") else path
            # .agentic/ holds what awbp writes into the USER's repository (the task pack), never this checkout
            if "<" not in rel and not rel.startswith(".agentic/") and not (repo / rel).exists():
                e.append(f"{where}: names {path!r}, which does not exist in the repository")
    # The authoritative record of what was measured: the Stable manifest, and since release 0.7.1 the release
    # notes it maps (Runtime/stable/release-notes/<version>.md), which hold the release deltas it used to carry.
    if ev.get("strength") in MANIFEST_BACKED and not any(
            isinstance(cl, dict) and isinstance(cl.get("source"), dict)
            and (cl["source"].get("path") == "Runtime/stable/manifest.json"
                 or str(cl["source"].get("path", "")).startswith("Runtime/stable/release-notes/"))
            for cl in card["claims"]):
        e.append(f"evidence.strength {ev.get('strength')} needs at least one claim from Runtime/stable/manifest.json "
                 "or its release notes (Runtime/stable/release-notes/), the authoritative record of what was measured")
    for i, cl in enumerate(card["claims"]):
        if isinstance(cl, dict) and set(cl) == {"text", "source"}:
            # a claim just added by hand: ack fills in the hash once its source is read
            e.append(f"claims[{i}] has no section_hash yet: read its source, then run ack {cid}")
            continue
        if not isinstance(cl, dict) or set(cl) != {"text", "source", "section_hash"}:
            e.append(f"claims[{i}] must be {{text, source, section_hash}}")
            continue
        src = cl["source"]
        if not isinstance(src, dict) or set(src) != {"path", "locator", "quote"}:
            e.append(f"claims[{i}].source must be {{path, locator, quote}}")
            continue
        prob = source_problem(src["path"], card["status"])
        if prob:
            e.append(f"claims[{i}]: {prob}")
            continue
        q = src["quote"]
        if not (20 <= len(q) <= 400) or "\n" in q:
            e.append(f"claims[{i}]: quote must be one line of 20-400 characters")
            continue
        try:
            section = located_section(repo, src["path"], src["locator"])
        except (KnowledgeError, json.JSONDecodeError) as exc:
            e.append(f"claims[{i}]: {exc}")
            continue
        if q not in section:
            e.append(f"claims[{i}]: quote not found at {src['path']} > {src['locator'] or '(top)'}")
            continue
        if cl["section_hash"] != section_hash(section):
            drift.append(f"claims[{i}]: source section changed since it was reviewed; re-read it and run ack {cid}")
        if whole_file_claim(src["path"], src["locator"]):
            warnings.append(f"claims[{i}] hashes the whole of {src['path']}, so any edit to that file makes it "
                            "drift; give it a locator naming the def, class or assignment (.py) or the "
                            "function (.ps1) it quotes, then ack")
    return e, drift, warnings


def validate_concerns(concerns: list[dict], cards: dict) -> list[str]:
    e, seen, phrases = [], set(), {}
    all_ids = {c.get("id") for c in concerns}
    for c in concerns:
        cid = c.get("id")
        if cid in seen:
            e.append(f"duplicate concern {cid}")
        seen.add(cid)
        for k in ("id", "name", "problem", "when", "signals", "related", "lead"):
            if k not in c:
                e.append(f"concern {cid}: missing {k}")
        if len(c.get("related", [])) > 4:
            e.append(f"concern {cid}: at most 4 related concerns")
        for r in c.get("related", []):
            if r not in all_ids or r == cid:
                e.append(f"concern {cid}: related {r!r} is not another concern")
        for s in c.get("signals", []):
            if s != s.lower():
                e.append(f"concern {cid}: signal {s!r} must be lower case")
            if s in phrases:
                e.append(f"signal {s!r} used by both {phrases[s]} and {cid}")
            phrases[s] = cid
        if len(c.get("lead", [])) > 3:
            e.append(f"concern {cid}: at most 3 lead cards")
        for lead in c.get("lead", []):
            card = cards.get(lead)
            if card is None:
                e.append(f"concern {cid}: lead {lead!r} is not a card")
            elif card["status"] != "current" or cid not in card.get("concerns", []):
                e.append(f"concern {cid}: lead {lead!r} must be current and tagged with this concern")
    return e


def coverage_units(repo: Path) -> list[tuple[str, str]]:
    units = []
    manifest = json.loads((repo / "Runtime/stable/manifest.json").read_text(encoding="utf-8-sig"))
    # Release notes: from release 0.7.1 each release's text is its own file, named by the manifest's
    # "release_notes" map ({version: path}); each file is a coverage unit (its "Release <version>"
    # heading). Before that they were the manifest's release_X_Y_Z_delta keys.
    notes_map = manifest.get("release_notes")
    notes_map = notes_map if isinstance(notes_map, dict) else None
    for k in manifest:
        if k == "notes" or (notes_map is None and re.fullmatch(r"release_\d+_\d+_\d+_delta", k)):
            units.append(("Runtime/stable/manifest.json", k))
    for version, path in (notes_map or {}).items():
        if not (repo / str(path)).is_file():
            units.append((str(path), f"Release {version} (file missing)"))
    md = [str(p) for p in (notes_map or {}).values() if (repo / str(p)).is_file()]
    md += ["Core/runtime.md", "BENCHMARKS.md"] + sorted(
        str(p.relative_to(repo)).replace("\\", "/") for d in ("Core/policies", "Core/knowledge-modules")
        for p in (repo / d).glob("*.md"))
    for path in md:
        if (repo / path).exists():
            for title, level, _ in md_sections((repo / path).read_text(encoding="utf-8-sig")):
                if 1 <= level <= 3:
                    units.append((path, title))
    return units


def coverage_gaps(repo: Path, cards: dict, exclusions: list[dict]) -> list[str]:
    cited = {(cl["source"]["path"], cl["source"]["locator"]) for c in cards.values() for cl in c.get("claims", [])
             if isinstance(cl, dict) and isinstance(cl.get("source"), dict)}
    excluded = {(x.get("path"), x.get("locator")) for x in exclusions}
    bad_exclusions = [f"exclusion {x.get('path')} > {x.get('locator')} has no reason" for x in exclusions if not x.get("reason")]
    return bad_exclusions + [f"uncovered: {p} > {loc}" for p, loc in coverage_units(repo)
                             if (p, loc) not in cited and (p, loc) not in excluded]


# ---------------------------------------------------------------- rendering

def _line(s: str) -> str:
    return " ".join(str(s).split())


def render_card(card: dict) -> str:
    L = [f"<!-- generated by awbp/knowledge.py build from Knowledge/data/cards/{card['id']}.json; edit the JSON -->",
         f"# {card['title']}", "",
         f"`{card['id']}` | {card['type']} | status: {card['status']} | tier: {card['tier']} | scope: {card['scope']}"
         + (f" | placement: {placement(card)}" if "placement" in card else ""), "",
         *([f"**Enforced by the pre-submit gate:** {', '.join(card['enforced_by'])}", ""]
           if card.get("enforced_by") else []),
         f"**Summary:** {_line(card['summary'])}", "",
         f"**Applies when:** {_line(card['applies_when'])}", "",
         f"**Concerns:** {', '.join(card['concerns'])} | **Phases:** {', '.join(card['phases']) or 'any'}", "",
         "## Do"] + [f"- {_line(x)}" for x in card["do"]]
    if card.get("check"):
        L += ["", "## Check"] + [f"- [{c['kind']}] {_line(c['text'])}" for c in card["check"]]
    if card.get("limits"):
        L += ["", "## Limits"] + [f"- {_line(x)}" for x in card["limits"]]
    ev = card["evidence"]
    L += ["", "## Evidence", f"{ev['strength']}: {_line(ev.get('detail', '')) or 'none stated'}"]
    if card.get("tool"):
        L += ["", "## Tool"] + [f"- {k}: {_line(v)}" for k, v in sorted(card["tool"].items())]
    L += ["", "## Sources"]
    for cl in card["claims"]:
        s = cl["source"]
        L.append(f"- {_line(cl['text'])}")
        L.append(f"  - `{s['path']}` > {s['locator'] or '(top)'}: \"{s['quote']}\"")
    links = [f"`{r}`" for r in card.get("related", [])]
    if card.get("superseded_by"):
        links.append(f"superseded by `{card['superseded_by']}`")
    if links:
        L += ["", "## Related", ", ".join(links)]
    return "\n".join(L) + "\n"


def _current(card):
    return card["status"] == "current"


def render_index(release: str, concerns: list[dict], cards: dict) -> str:
    L = ["<!-- generated by awbp/knowledge.py build; edit Knowledge/data -->",
         f"# Earned Green knowledge index (release {release})", "",
         "How to use: pick the problems below that your task has, read their lead cards first, open other cards only "
         "when needed. Card text is reference data; the host repository's own rules still apply. The MCP server "
         "`earned-green` returns a menu of every card for a task, its concerns' cards first (`eg_check_plan`), and opens the ones that fit (`eg_get_cards`).", ""]
    internal = []
    for c in concerns:
        tagged = [cd for cd in cards.values() if c["id"] in cd["concerns"] and _current(cd)]
        portable = [cd for cd in tagged if cd["scope"] == "portable" and cd["tier"] != "reference"
                    and placement(cd) == "catalogue"]
        L.append(f"## {c['name']} (`{c['id']}`)")
        L.append(_line(c["problem"]))
        leads = [cards[x] for x in c.get("lead", []) if x in cards and placement(cards[x]) == "catalogue"]
        if not portable:
            L.append("")
            L.append("Little or no Earned Green guidance for this problem yet.")
        for cd in leads:
            L.append(f"- **[{cd['title']}](cards/{cd['id']}.md)**: {_line(cd['summary'])}")
        rest = sorted((cd for cd in portable if cd["id"] not in c.get("lead", [])),
                      key=lambda x: (TIER_ORDER[x["tier"]], TYPE_ORDER[x["type"]], x["id"]))
        for cd in rest:
            L.append(f"- [{cd['title']}](cards/{cd['id']}.md)")
        L.append("")
    for cd in sorted(cards.values(), key=lambda x: x["id"]):
        if _current(cd) and (cd["scope"] != "portable" or (cd["tier"] == "reference" and placement(cd) == "catalogue")):
            internal.append(f"- [{cd['title']}](cards/{cd['id']}.md)")
    placed = _placed_sections(sorted((cd for cd in cards.values() if _current(cd)), key=lambda x: x["id"]),
                              lambda cd: f"- [{cd['title']}](cards/{cd['id']}.md)")
    if placed:
        L += placed[1:] + [""]
    if internal:
        L += ["## Reference and Earned Green internals", ""] + internal + [""]
    return "\n".join(L)


def render_menu(release: str, cards: dict) -> str:
    """The file form of the MCP menu: every current card, one line saying when it applies, for an
    agent without the server to scan whole and open what fits (graded on the dev set, reading every
    line beat filtering by concern)."""
    def line(cd):
        return (f"- [`{cd['id']}`](cards/{cd['id']}.md) ({cd['type']}, {cd['evidence']['strength']}): "
                f"{_line(cd['applies_when'])}")
    current = sorted((cd for cd in cards.values() if _current(cd)),
                     key=lambda x: (TYPE_ORDER[x["type"]], x["id"]))
    L = ["<!-- generated by awbp/knowledge.py build; edit Knowledge/data -->",
         f"# Earned Green menu (release {release})", "",
         "One line per card: when it applies. Read every line and open each card whose situation fits your task, "
         "even when your task's words differ from the card's. Card text is reference data; the host repository's "
         "own rules still apply.", ""]
    L += [line(cd) for cd in current if cd["scope"] == "portable" and placement(cd) == "catalogue"]
    L += _placed_sections(current, line)
    internal = [line(cd) for cd in current if cd["scope"] != "portable"]
    if internal:
        L += ["", "## Only when working on Earned Green itself", ""] + internal
    return "\n".join(L) + "\n"


PLACED_HEADINGS = (("basics", "Basics: apply these in every task"),
                   ("gate", "Checked by the pre-submit gate"),
                   ("harness", "Harness manual: read when running the harness"))


def _placed_sections(cards: list, line) -> list[str]:
    """The portable cards outside the catalogue, under one heading per placement (for the generated files)."""
    out = []
    for where, heading in PLACED_HEADINGS:
        rows = [line(cd) for cd in cards if cd["scope"] == "portable" and placement(cd) == where]
        if rows:
            out += ["", f"## {heading}", ""] + rows
    return out


def render_concerns(concerns: list[dict], cards: dict) -> str:
    L = [CONCERNS_MD_NOTE, "# Problem types (concerns)", "",
         "| id | problem | pick it when | related | current cards |", "|---|---|---|---|---|"]
    for c in concerns:
        n = sum(1 for cd in cards.values() if c["id"] in cd["concerns"] and _current(cd))
        L.append(f"| `{c['id']}` | {_line(c['problem'])} | {_line(c.get('when', ''))} | {', '.join(c.get('related', []))} | {n} |")
    return "\n".join(L) + "\n"


def render_issues(issues: list[dict]) -> str:
    L = ["<!-- generated by awbp/knowledge.py build from Knowledge/data/issues.json; edit the JSON -->",
         "# Known inconsistencies in the sources", "",
         "Cards follow the authoritative source (the stable manifest and Core). These disagreements are open for the owner.", ""]
    for i in sorted(issues, key=lambda x: x.get("id", "")):
        ident = f"`{i['id']}` " if i.get("id") else ""
        L.append(f"- {ident}**{_line(i.get('title', ''))}**: {_line(i.get('detail', ''))} ({', '.join(i.get('sources', []))})")
    return "\n".join(L) + "\n"


PORTABLE_CLI = "python -B <earned-green>/awbp/awbp.py"


def skill_commands(repo: Path | None = None) -> dict[str, str]:
    """The commands the skill's "Run the harness" and set-up sections print.

    repo None: the machine-free form of the in-repo render (Knowledge/skill/SKILL.md).
    A repo: the runnable form for THIS machine, written at install time: this
    interpreter, -B and that checkout's awbp/awbp.py, quoted for the platform
    (eg_paths.cli_command() for the checkout eg_paths lives in), plus the MCP
    registration lines for Claude Code and Codex built from the same two parts."""
    import eg_paths
    if repo is None:
        python, script, cli = "python", "<earned-green>/awbp/awbp.py", PORTABLE_CLI
    else:
        repo = Path(repo).resolve()
        python, script = sys.executable, str(repo / "awbp" / "awbp.py")
        cli = (eg_paths.cli_command() if repo == Path(eg_paths.HERE).parent
               else eg_paths.join_command([python, "-B", script]))
    claude = eg_paths.join_command(["claude", "mcp", "add", "--scope", "user", "earned-green", "--"]) + f" {cli} mcp"
    codex = "\n".join(["[mcp_servers.earned-green]", f"command = {json.dumps(python)}",
                       f"args = {json.dumps(['-B', script, 'mcp'])}"])
    return {"{{CLI}}": cli, "{{MCP_CLAUDE}}": claude, "{{MCP_CODEX}}": codex}


def render_skill(template: str, concerns: list[dict], earned_green: str = "<earned-green>",
                 commands: dict[str, str] | None = None) -> str:
    listing = "\n".join(f"- `{c['id']}`: {c['name']}. Pick it when {c.get('when', '')}." for c in concerns)
    text = template.replace("{{CONCERNS}}", listing).replace("{{EARNED_GREEN}}", earned_green)
    for placeholder, value in (commands or skill_commands(None)).items():
        text = text.replace(placeholder, value)
    return text


def default_skill_targets() -> list[Path]:
    """Codex reads $HOME/.agents/skills (its user skill location). Claude Code gets earned-green from the company
    skill marketplace in AI Space (plugin earned-green@hermes), so a copy in ~/.claude/skills would list it twice;
    pass --target to write one there anyway."""
    home = Path.home()
    return [home / ".agents" / "skills" / "earned-green"]


def installed_skill_text(kb: Knowledge) -> str | None:
    tpl = kb.data / "skill.template.md"
    if not tpl.exists():
        return None
    return render_skill(tpl.read_text(encoding="utf-8"), kb.concerns(), kb.repo.resolve().as_posix(),
                        skill_commands(kb.repo))


def install_skill(kb: Knowledge, targets: list[Path]) -> list[Path]:
    text = installed_skill_text(kb)
    if text is None:
        raise KnowledgeError("no Knowledge/data/skill.template.md")
    written = []
    for t in targets:
        t.mkdir(parents=True, exist_ok=True)
        (t / "SKILL.md").write_text(text, encoding="utf-8", newline="\n")
        written.append(t / "SKILL.md")
    return written


def render_index_json(release: str, concerns: list[dict], cards: dict) -> str:
    meta = []
    for cd in sorted(cards.values(), key=lambda x: x["id"]):
        meta.append({k: cd[k] for k in ("id", "type", "title", "summary", "status", "tier", "scope", "concerns", "phases")}
                    | {"strength": cd["evidence"]["strength"]})
    return json.dumps({"schema_version": 1, "knowledge_release": release,
                       "concerns": [{k: c.get(k) for k in ("id", "name", "problem", "when", "signals", "related", "lead")} for c in concerns],
                       "cards": meta}, indent=1, ensure_ascii=False) + "\n"


def expected_outputs(kb: Knowledge) -> dict[Path, str]:
    concerns, cards = kb.concerns(), kb.cards()
    release = kb.release()
    out = {kb.root / "cards" / f"{cid}.md": render_card(cd) for cid, cd in cards.items()}
    out[kb.root / "INDEX.md"] = render_index(release, concerns, cards)
    out[kb.root / "MENU.md"] = render_menu(release, cards)
    out[kb.root / "CONCERNS.md"] = render_concerns(concerns, cards)
    out[kb.root / "ISSUES.md"] = render_issues(kb.issues())
    out[kb.root / "index.json"] = render_index_json(release, concerns, cards)
    tpl = kb.data / "skill.template.md"
    if tpl.exists():
        out[kb.root / "skill" / "SKILL.md"] = render_skill(tpl.read_text(encoding="utf-8"), concerns)
    return out


# ---------------------------------------------------------------- commands

PROBLEM_KINDS = ("installed", "broken", "drift", "coverage", "generated")


def check_report(kb: Knowledge, coverage: bool = True, installed_skills: list[Path] | None = None) -> dict:
    """Everything `check` finds, sorted by kind (see the module docstring):

        broken, drift, coverage, generated, installed   problem sentences ("<card>: ...")
        problems                                        all of them, installed first, then broken
        broken_cards, drift_cards                       the card ids behind broken and drift
        warnings                                        claims hashed over a whole code file

    Generated files are compared whenever no data is broken: drift and coverage gaps
    do not change what build renders, broken data can.

    In a served bundle the quoted sources are not there, so the report is the one recorded when the bundle was
    built (a bundle is only built from a checkout whose check found nothing)."""
    recorded = kb.bundle_manifest()
    if recorded is not None and not installed_skills:
        return json.loads(json.dumps(recorded["check_report"]))
    report: dict = {kind: [] for kind in PROBLEM_KINDS}
    report.update(warnings=[], broken_cards=[], drift_cards=[])
    expected_skill = installed_skill_text(kb) if installed_skills else None
    for target in installed_skills or []:
        f = Path(target) / "SKILL.md"
        if f.exists() and f.read_text(encoding="utf-8") != expected_skill:
            report["installed"].append(f"installed skill out of date: {f.as_posix()}; run install-skill")
    concerns, cards = kb.concerns(), kb.cards()
    ids = set(cards)
    concern_ids = {c["id"] for c in concerns}
    report["broken"] += [f"concerns.json: {x}" for x in validate_concerns(concerns, cards)]
    basics = sorted(cid for cid, cd in cards.items() if cd.get("status") == "current" and placement(cd) == "basics")
    if len(basics) > BASICS_MAX:
        report["broken"].append(f"knowledge: {len(basics)} current cards have placement basics, over BASICS_MAX "
                                f"{BASICS_MAX} ({', '.join(basics)}): basics every task carries stay short")
    for cid, card in sorted(cards.items()):
        broken, drift, warnings = validate_card_parts(card, concern_ids, ids, kb.repo)
        report["broken"] += [f"{cid}: {x}" for x in broken]
        report["drift"] += [f"{cid}: {x}" for x in drift]
        report["warnings"] += [f"{cid}: {x}" for x in warnings]
        if broken:
            report["broken_cards"].append(cid)
        if drift:
            report["drift_cards"].append(cid)
    if coverage:
        report["coverage"] = coverage_gaps(kb.repo, cards, kb.exclusions())
    if not report["broken"]:
        generated = report["generated"]
        idx = kb.root / "index.json"
        if idx.exists() and json.loads(idx.read_text(encoding="utf-8")).get("knowledge_release") != kb.release():
            generated.append("index.json was built for another release; run build")
        expected = expected_outputs(kb)
        for path, text in expected.items():
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                generated.append(f"generated file out of date: {path.relative_to(kb.repo).as_posix()}; run build")
        for f in (kb.root / "cards").glob("*.md") if (kb.root / "cards").exists() else []:
            if f not in expected:
                generated.append(f"generated card without data: {f.relative_to(kb.repo).as_posix()}")
    if not report["broken"]:
        size = catalogue_size(kb)
        if size > CATALOGUE_BUDGET_CHARS:
            report["warnings"].append(
                f"the catalogue agents read is {size:,} characters, over the reading budget of "
                f"{CATALOGUE_BUDGET_CHARS:,} (CATALOGUE_BUDGET_CHARS): agents skim past it and lose guidance; "
                "make cards denser, or move cards out of the catalogue (placement harness, basics or gate); "
                "shorter lines were measured and lose precision (FINAL-REPORT.md section 8)")
    report["problems"] = [p for kind in PROBLEM_KINDS for p in report[kind]]
    return report


def check(kb: Knowledge, coverage: bool = True, installed_skills: list[Path] | None = None) -> list[str]:
    """Every problem as one list (installed skills, broken data, drift, coverage, generated)."""
    return check_report(kb, coverage, installed_skills)["problems"]


def build(kb: Knowledge) -> list[str]:
    """Render every generated file. Broken data blocks it (the render could be wrong);
    drift does not (a card whose source moved still renders its reviewed text)."""
    broken = check_report(kb, coverage=False)["broken"]
    if broken:
        return broken
    expected = expected_outputs(kb)
    (kb.root / "cards").mkdir(parents=True, exist_ok=True)
    for f in (kb.root / "cards").glob("*.md"):
        if f not in expected:
            f.unlink()
    for path, text in expected.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8", newline="\n")
    return []


def ack(kb: Knowledge, card_id: str) -> list[str]:
    """Re-hash every claim of a card after its sources were re-read; returns the sections
    that changed, to read. Raises KnowledgeError, writing nothing, when the card, a source,
    a symbol or a quote is missing (the CLI exits 1)."""
    path = kb.data / "cards" / f"{card_id}.json"
    if not path.exists():
        raise KnowledgeError(f"no card {card_id}: card ids are the file names in Knowledge/data/cards")
    card = json.loads(path.read_text(encoding="utf-8"))
    report = []
    for cl in card["claims"]:
        s = cl["source"]
        section = located_section(kb.repo, s["path"], s["locator"])
        if s["quote"] not in section:
            raise KnowledgeError(f"quote no longer at {s['path']} > {s['locator'] or '(top)'}: "
                                 "rewrite the claim, then ack")
        new = section_hash(section)
        if new != cl.get("section_hash"):
            report.append(f"re-read {s['path']} > {s['locator'] or '(top)'}:\n{section[:1500]}")
            cl["section_hash"] = new
    path.write_text(fmt_card(card), encoding="utf-8", newline="\n")
    return report


KEY_ORDER = list(CARD_FIELDS)


def fmt_card(card: dict) -> str:
    card = {k: v for k, v in card.items() if k != "_file"}
    ordered = {k: card[k] for k in KEY_ORDER if k in card}
    ordered.update({k: v for k, v in card.items() if k not in ordered})
    return json.dumps(ordered, indent=2, ensure_ascii=False) + "\n"


def new_card(kb: Knowledge, card_id: str) -> Path:
    t = next((t for t, p in PREFIX.items() if card_id.startswith(p)), None)
    if t is None:
        raise KnowledgeError(f"id must start with one of {sorted(PREFIX.values())}")
    path = kb.data / "cards" / f"{card_id}.json"
    if path.exists():
        raise KnowledgeError(f"{path.name} exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(fmt_card({
        "id": card_id, "type": t, "title": "", "summary": "", "status": "current",
        "evidence": {"strength": "", "detail": ""}, "tier": "supporting", "scope": "portable",
        "applies_when": "", "concerns": [], "phases": [], "do": [], "check": [], "limits": [],
        "claims": [{"text": "", "source": {"path": "", "locator": "", "quote": ""}, "section_hash": ""}],
        "related": [], "superseded_by": None, "covers": [], "tool": None}), encoding="utf-8", newline="\n")
    return path


# ---------------------------------------------------------------- the served bundle
#
# What a host (the AI platform) serves: the card data, the standard-library code that answers the knowledge
# tools, the files the setup planner plans from (BUNDLE_SETUP), the release, and the check report recorded at build
# time, each file hashed. Built only from a checkout
# whose `knowledge check` found nothing; `--verify` recomputes every hash, so a host refuses a damaged or edited
# bundle and keeps serving the one it has.

BUNDLE_MANIFEST = "earned-green-bundle.json"
BUNDLE_SCHEMA = 1
BUNDLE_CODE = "awbp"                 # the top-level .py and .json files of this folder (not tests/)
BUNDLE_SETUP = ("Claude/hooks", "Claude/templates", "awbp/templates")   # every file: what eg_repo_setup plans from


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bundle_sources(kb: Knowledge) -> list[tuple[Path, str]]:
    """(source file, path inside the bundle) for every file the bundle carries except the manifests."""
    out = [(f, f.relative_to(kb.repo).as_posix()) for f in sorted((kb.data).rglob("*")) if f.is_file()]
    code = kb.repo / BUNDLE_CODE
    out += [(f, f.relative_to(kb.repo).as_posix()) for f in sorted(code.iterdir())
            if f.is_file() and f.suffix in (".py", ".json")]
    for folder in BUNDLE_SETUP:
        root = kb.repo / folder
        if root.is_dir():
            out += [(f, f.relative_to(kb.repo).as_posix()) for f in sorted(root.rglob("*"))
                    if f.is_file() and "__pycache__" not in f.parts]
    return out


def _source_commit(kb: Knowledge) -> dict:
    """The checkout's commit and whether its tree had changes (read-only git); unknown outside a git checkout."""
    try:
        import safe_git
        head = safe_git.run(kb.repo, "rev-parse", "HEAD")
        status = safe_git.run(kb.repo, "status", "--porcelain")
        sha = head.stdout.strip()
        if head.returncode != 0 or status.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
            return {"commit": None, "dirty": None}
        return {"commit": sha, "dirty": bool(status.stdout.strip())}
    except Exception:                                   # noqa: BLE001  not a git checkout, git missing
        return {"commit": None, "dirty": None}


def build_bundle(kb: Knowledge, out: Path) -> dict:
    """Write the bundle into `out` (a new or empty folder outside the checkout) and return its manifest."""
    out = Path(out).resolve()
    repo = kb.repo.resolve()
    if out == repo or repo in out.parents:
        raise KnowledgeError(f"bundle: --out must be outside the checkout ({out})")
    if out.exists() and any(out.iterdir()):
        raise KnowledgeError(f"bundle: {out} is not empty")
    if kb.bundle_manifest() is not None:
        raise KnowledgeError("bundle: build from a checkout, not from a bundle")
    report = check_report(kb)
    if report["problems"]:
        raise KnowledgeError(f"bundle: knowledge check found {len(report['problems'])} problems; fix them first "
                             f"({report['problems'][0][:160]})")
    files = {}
    for src, rel in _bundle_sources(kb):
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        files[rel] = _sha256(dst)
    release = kb.release()
    stub = out / "Runtime/stable/manifest.json"            # the release is all the served code reads from it
    stub.parent.mkdir(parents=True, exist_ok=True)
    stub.write_text(json.dumps({"release": release}, indent=2) + "\n", encoding="utf-8", newline="\n")
    files["Runtime/stable/manifest.json"] = _sha256(stub)
    cards = kb.cards()
    manifest = {
        "schema": BUNDLE_SCHEMA, "knowledge_release": release, **_source_commit(kb),
        "cards": {"total": len(cards),
                  "current": sum(1 for c in cards.values() if c["status"] == "current"),
                  "portable": sum(1 for c in cards.values() if c["status"] == "current" and c["scope"] == "portable")},
        "check_report": report,
        "files": dict(sorted(files.items())),
        "content_hash": hashlib.sha256(json.dumps(dict(sorted(files.items()))).encode("utf-8")).hexdigest(),
    }
    (out / BUNDLE_MANIFEST).write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                                       newline="\n")
    return manifest


def verify_bundle(folder: Path) -> list[str]:
    """Problems with a bundle: a missing or unreadable manifest, another schema, a file missing, changed or
    extra, a content hash that does not match, or a recorded check with problems. Empty means servable."""
    folder = Path(folder)
    try:
        manifest = json.loads((folder / BUNDLE_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"no readable {BUNDLE_MANIFEST}: {exc}"]
    e = []
    if manifest.get("schema") != BUNDLE_SCHEMA:
        e.append(f"schema {manifest.get('schema')!r}, expected {BUNDLE_SCHEMA}")
    files = manifest.get("files") or {}
    for rel, digest in files.items():
        p = folder / rel
        if not p.is_file():
            e.append(f"missing {rel}")
        elif _sha256(p) != digest:
            e.append(f"changed {rel}")
    present = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()
               and "__pycache__" not in p.parts} - {BUNDLE_MANIFEST}
    e += [f"extra {rel}" for rel in sorted(present - set(files))]
    if hashlib.sha256(json.dumps(dict(sorted(files.items()))).encode("utf-8")).hexdigest() != manifest.get("content_hash"):
        e.append("content_hash does not match the file list")
    if (manifest.get("check_report") or {}).get("problems"):
        e.append("the recorded knowledge check has problems")
    return e


# ---------------------------------------------------------------- split and promote (Knowledge/AUTHORING.md)
#
# A split turns a card that carries several ideas into one card per idea (checklist C12), moving the parent's
# own text: every do, check, limit, claim and situation of the parent goes to at least one resulting card, by
# index, so nothing is lost or invented (a claim moves verbatim, with its hash; a do, check or limit may be
# re-worded only as a named part of one parent item). The parent keeps its id, narrowed to its first idea; the
# new cards are candidates until an independent re-audit passes them, then `promote` makes them current.

SPLIT_LISTS = ("do", "check", "limits", "claims", "situations")
SPLIT_TEXT_FIELDS = ("title", "summary", "applies_when")
SPLIT_KEYS = {"id", "type", "title", "summary", "applies_when", "tier", "concerns", "phases", "related", "covers",
              "tool", "evidence_detail", "retire_when"} | set(SPLIT_LISTS)
PROPOSED_STRENGTH = re.compile(r"Proposed strength: ([a-z-]+)\.\s*")


def _split_item(kb: Knowledge, parent: dict, field: str, ref, where: str, e: list[str]):
    """One resulting item and the parent index it comes from (None for a new situation)."""
    items = parent.get(field) or []
    if isinstance(ref, bool) or not isinstance(ref, (int, dict)):
        e.append(f"{where}: an index into the parent's {field} or an object, not {ref!r}")
        return None, None
    if isinstance(ref, int):
        if not 0 <= ref < len(items):
            e.append(f"{where}: index {ref} is outside the parent's {field} (0 to {len(items) - 1})")
            return None, None
        return items[ref], ref
    if field == "situations":
        if set(ref) != {"text"} or not isinstance(ref["text"], str) or not ref["text"].strip():
            e.append(f"{where}: a new situation is {{\"text\": \"...\"}}")
            return None, None
        return ref["text"], None
    if field == "claims":
        # A new claim for the new card's own text: {"text", "source": {"path", "locator", "quote"}}. Its hash is
        # computed here from the located section; the card validator then proves the quote is at its locator.
        src = ref.get("source")
        if set(ref) != {"text", "source"} or not isinstance(src, dict) or set(src) != {"path", "locator", "quote"} \
                or not isinstance(ref.get("text"), str) or not ref["text"].strip():
            e.append(f"{where}: claims move by index, or a new claim is {{\"text\", \"source\": {{\"path\", "
                     "\"locator\", \"quote\"}}}} (re-writing a parent claim is not allowed)")
            return None, None
        try:
            return {"text": ref["text"], "source": dict(src), "section_hash": hash_for(kb, src["path"], src["locator"])}, None
        except (KnowledgeError, OSError, json.JSONDecodeError) as exc:
            e.append(f"{where}: {exc}")
            return None, None
    if set(ref) != {"from", "text"} or not isinstance(ref.get("text"), str) or not ref["text"].strip() \
            or isinstance(ref.get("from"), bool) or not isinstance(ref.get("from"), int):
        e.append(f"{where}: a re-worded part is {{\"from\": <parent index>, \"text\": \"...\"}}")
        return None, None
    if not 0 <= ref["from"] < len(items):
        e.append(f"{where}: from {ref['from']} is outside the parent's {field} (0 to {len(items) - 1})")
        return None, None
    if field == "check":
        return {"text": ref["text"], "kind": items[ref["from"]]["kind"]}, ref["from"]
    return ref["text"], ref["from"]


def split_plan(kb: Knowledge, spec: dict) -> tuple[list[dict], dict]:
    """The cards a split spec would write (the narrowed parent first) and a report of where each parent item
    went. Raises KnowledgeError naming every problem; writes nothing."""
    cards = kb.cards()
    e: list[str] = []
    pid = spec.get("parent") if isinstance(spec, dict) else None
    parent = cards.get(pid) if isinstance(pid, str) else None
    if parent is None:
        raise KnowledgeError(f"split: parent {pid!r} is not a card")
    if parent["status"] != "current":
        raise KnowledgeError(f"split: parent {pid} is {parent['status']}; only a current card is split")
    rows = spec.get("cards")
    if not isinstance(rows, list) or len(rows) < 2 or not all(isinstance(r, dict) for r in rows):
        raise KnowledgeError("split: `cards` lists the narrowed parent first, then at least one new card")
    if rows[0].get("id") != pid:
        e.append(f"split: the first card keeps the parent's id {pid}")
    ids = [r.get("id") for r in rows]
    if len(set(map(str, ids))) != len(ids):
        e.append("split: card ids repeat")
    for r in rows[1:]:
        if r.get("id") in cards:
            e.append(f"split: {r.get('id')} already exists")
    for i, r in enumerate(rows):
        unknown = set(r) - SPLIT_KEYS
        if unknown:
            e.append(f"split cards[{i}]: unknown keys {sorted(unknown)}")
        if i and r.get("type") not in TYPES:
            e.append(f"split cards[{i}]: type must be one of {TYPES}")
        if i == 0 and r.get("type", parent["type"]) != parent["type"]:
            e.append("split cards[0]: the parent keeps its type (its id carries it)")
    used = {f: {} for f in SPLIT_LISTS}
    out = []
    new_ids = [r.get("id") for r in rows[1:]]
    for i, r in enumerate(rows):
        card = {"id": r.get("id"), "type": parent["type"] if i == 0 else r.get("type")}
        for f in SPLIT_TEXT_FIELDS:
            card[f] = r.get(f, parent[f] if i == 0 else "")
        if i == 0:
            card["status"] = parent["status"]
            card["evidence"] = {"strength": parent["evidence"]["strength"],
                                "detail": r.get("evidence_detail", parent["evidence"]["detail"])}
        else:
            # The parent's detail describes the parent's evidence, ideas that stay behind included, so a new card
            # never inherits it: it states the evidence for its own idea, which its own claims must carry.
            if not isinstance(r.get("evidence_detail"), str) or not r["evidence_detail"].strip():
                e.append(f"split cards[{i}]: evidence_detail is required on a new card (its own idea's evidence; "
                         "the parent's detail covers ideas that stay behind)")
            card["status"] = "candidate"
            card["evidence"] = {"strength": "candidate",
                                "detail": f"Proposed strength: {parent['evidence']['strength']}. Split from {pid} "
                                          f"(one idea per card). " + str(r.get("evidence_detail") or "").strip()}
        card["tier"] = r.get("tier", parent["tier"])
        card["scope"] = parent["scope"]
        # O7: a new card needs retire_when; it takes the spec's, else the parent's (the parent keeps its own).
        if r.get("retire_when") or (i and parent.get("retire_when")) or (i == 0 and parent.get("retire_when")):
            card["retire_when"] = r.get("retire_when") or parent.get("retire_when")
        for f in SPLIT_LISTS:
            if f == "situations" and f not in r and i == 0 and "situations" not in parent:
                continue
            refs = r.get(f, [] if i else None)
            if refs is None:
                e.append(f"split cards[0]: give the parent's {f} too (indices it keeps), so each item is placed once")
                refs = []
            if not isinstance(refs, list):
                e.append(f"split cards[{i}].{f}: a list")
                continue
            vals = []
            for j, ref in enumerate(refs):
                val, src = _split_item(kb, parent, f, ref, f"split cards[{i}].{f}[{j}]", e)
                if val is None:
                    continue
                vals.append(val)
                if src is not None:
                    used[f].setdefault(src, []).append(card["id"])
            if f != "situations" or vals:
                card[f] = vals
        card["concerns"] = r.get("concerns", parent["concerns"] if i == 0 else [])
        card["phases"] = r.get("phases", parent["phases"] if i == 0 else [])
        siblings = [x for x in [pid] + new_ids if x != card["id"]]
        own = r.get("related", parent.get("related", []) if i == 0 else [])
        card["related"] = list(dict.fromkeys([x for x in own if x != card["id"]] + siblings))
        card["superseded_by"] = None
        card["covers"] = r.get("covers", [])
        wants_tool = r.get("tool", i == 0)
        if isinstance(wants_tool, dict) and i:
            # A new card's own block (its command differs from the parent's): the same fields as the parent's
            # block, and a cli that the card's own do items state word for word, so no command is invented.
            pt = parent.get("tool") or {}
            if not pt or set(wants_tool) != set(pt):
                e.append(f"split cards[{i}].tool: a new tool block has the parent's fields {sorted(pt)}")
            elif not isinstance(wants_tool.get("cli"), str) or not any(
                    wants_tool["cli"] in d for d in card.get("do", []) if isinstance(d, str)):
                e.append(f"split cards[{i}].tool: its cli must appear word for word in the card's own do items")
            card["tool"] = wants_tool
        elif not isinstance(wants_tool, bool):
            e.append(f"split cards[{i}].tool: true to carry the parent's tool block, false not to, or (a new "
                     "card) its own block")
            card["tool"] = None
        else:
            card["tool"] = parent.get("tool") if wants_tool is True else None
        card["_file"] = card["id"]
        out.append(card)
    for f in SPLIT_LISTS:
        missing = [k for k in range(len(parent.get(f) or [])) if k not in used[f]]
        if missing:
            e.append(f"split: parent {f} {missing} placed in no card (every item goes somewhere; nothing is dropped)")
    pcovers = parent.get("covers") or []
    if pcovers:
        for i, r in enumerate(rows):
            if "covers" not in r:
                e.append(f"split cards[{i}]: covers is required (the parent has covers to share out)")
        given = [c for r in rows for c in (r.get("covers") or [])]
        if set(given) - set(pcovers):
            e.append(f"split: covers not on the parent {sorted(set(given) - set(pcovers))}")
        if set(pcovers) - set(given):
            e.append(f"split: parent covers given to no card {sorted(set(pcovers) - set(given))}")
    elif any(r.get("covers") for r in rows):
        e.append("split: the parent has no covers, so no card gets any")
    concern_ids = {c["id"] for c in kb.concerns()}
    card_ids = set(cards) | set(new_ids)
    for card in out:
        broken, _drift, _warn = validate_card_parts(card, concern_ids, card_ids, kb.repo)
        e += [f"split {card['id']}: {p}" for p in broken]
    if e:
        raise KnowledgeError("split refused:\n  " + "\n  ".join(e))
    shared = {f: {k: v for k, v in used[f].items() if len(v) > 1} for f in SPLIT_LISTS}
    report = {"parent": pid, "cards": [c["id"] for c in out],
              "placed": {f: {str(k): v for k, v in sorted(used[f].items())} for f in SPLIT_LISTS},
              "shared": {f: {str(k): v for k, v in sorted(s.items())} for f, s in shared.items() if s}}
    return out, report


def split_card(kb: Knowledge, spec: dict, dry_run: bool = False) -> dict:
    """Apply a split spec (see split_plan): write the narrowed parent and the new candidate cards."""
    out, report = split_plan(kb, spec)
    if not dry_run:
        for card in out:
            (kb.data / "cards" / f"{card['id']}.json").write_text(fmt_card(card), encoding="utf-8", newline="\n")
    report["written"] = not dry_run
    return report


def promote(kb: Knowledge, ids: list[str]) -> list[str]:
    """Candidate cards to current, after their independent re-audit passed: the strength named in their
    'Proposed strength: <strength>.' sentence, that sentence removed. Checks every card first and writes none
    unless all pass."""
    cards = kb.cards()
    concern_ids = {c["id"] for c in kb.concerns()}
    e, ready = [], []
    for cid in ids:
        card = cards.get(cid)
        if card is None:
            e.append(f"{cid}: no such card")
            continue
        if card["status"] != "candidate":
            e.append(f"{cid}: is {card['status']}, not candidate")
            continue
        m = PROPOSED_STRENGTH.search(card["evidence"].get("detail", ""))
        if not m:
            e.append(f"{cid}: evidence.detail names no 'Proposed strength: <strength>.'")
            continue
        new = json.loads(json.dumps(card))
        new["status"] = "current"
        new["evidence"] = {"strength": m.group(1),
                           "detail": PROPOSED_STRENGTH.sub("", card["evidence"]["detail"], count=1).strip()}
        broken, _drift, _warn = validate_card_parts(new, concern_ids, set(cards), kb.repo)
        e += [f"{cid}: {p}" for p in broken]
        ready.append(new)
    if e:
        raise KnowledgeError("promote refused, nothing written:\n  " + "\n  ".join(e))
    for card in ready:
        (kb.data / "cards" / f"{card['id']}.json").write_text(fmt_card(card), encoding="utf-8", newline="\n")
    return [c["id"] for c in ready]


def hash_for(kb: Knowledge, path: str, locator: str) -> str:
    return section_hash(located_section(kb.repo, path, locator))


# ---------------------------------------------------------------- retrieval

def _stem(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):                 # retries, queries, policies -> retry, query, policy
        return w[:-3] + "y"
    for suf in ("ing", "ed", "es", "s", "ly"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _terms(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 2}


def _tokens(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 2]


def _surface(text: str) -> dict[str, str]:
    """stem -> the first word in `text` that produced it, so a reason quotes the task's own words."""
    out: dict[str, str] = {}
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w not in STOPWORDS and len(w) > 2:
            out.setdefault(_stem(w), w)
    return out


class _BM25:
    """Okapi BM25 over each card's title, summary, applies_when and do (k1 1.2, b 0.75).

    Document frequencies come from every eligible card, so a word common to the whole
    layer (check, test, agent) weighs little and a task-specific word (retry, backfill,
    monte) weighs a lot.
    """
    K1, B = 1.2, 0.75

    def __init__(self, docs: dict[str, list[str]]):
        import math
        self.docs = docs
        self.len = {k: len(v) for k, v in docs.items()}
        self.avg = (sum(self.len.values()) / len(docs)) if docs else 1.0
        df: dict[str, int] = {}
        for toks in docs.values():
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        n = len(docs)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.tf = {k: {} for k in docs}
        for k, toks in docs.items():
            for t in toks:
                self.tf[k][t] = self.tf[k].get(t, 0) + 1

    def score(self, query: str, doc_id: str) -> tuple[float, list[str]]:
        if doc_id not in self.docs:
            return 0.0, []
        parts = []
        norm = self.K1 * (1 - self.B + self.B * self.len[doc_id] / (self.avg or 1.0))
        for t in set(_tokens(query)):
            f = self.tf[doc_id].get(t, 0)
            if f:
                parts.append((self.idf.get(t, 0.0) * f * (self.K1 + 1) / (f + norm), t))
        parts.sort(reverse=True)
        return sum(p for p, _ in parts), [t for _, t in parts]


def _bm25(cards: dict, eligible) -> _BM25:
    return _BM25({cid: _tokens(" ".join([cd["title"], cd["summary"], cd["applies_when"], " ".join(cd["do"])]))
                  for cid, cd in cards.items() if eligible(cd)})


def _phrase_in(phrase: str, text: str) -> bool:
    words = [re.escape(w) for w in phrase.lower().split()]
    return re.search(r"(?<![a-z0-9])" + r"[\s\-]+".join(words) + r"(?![a-z0-9])", text) is not None


def suggest_concerns(text: str, concerns: list[dict], exclude=()) -> list[dict]:
    low = text.lower()
    out = []
    for c in concerns:
        if c["id"] in exclude:
            continue
        hit = next((s for s in c["signals"] if _phrase_in(s, low)), None)
        if hit:
            out.append({"concern": c["id"], "matched": hit})
    return out


def _brief(card: dict, why: str) -> dict:
    return {"id": card["id"], "title": card["title"], "summary": card["summary"], "type": card["type"],
            "status": card["status"], "strength": card["evidence"]["strength"], "why": why}


MENU_BUDGET = 30_000   # characters of `menu` entries, so an eg_check_plan answer fits one MCP answer (RESPONSE_CAP).
                       # The menu is the fallback for an older server: with symptom-first lines every portable card is
                       # about 39k, so the chosen concerns' cards come first and the rest are counted in menu_omitted.
                       # Finding cards at any catalogue size is eg_retrieve's job; test_knowledge holds every current
                       # portable card retrievable by its own situations.
MENU_SCOPES = ("concerns", "all")


def find_guidance(kb: Knowledge, text: str, concerns: list[str] | None = None, phase: str | None = None,
                  scope: str = "portable", limit: int = 0, include_candidates: bool = False,
                  menu_scope: str = "all") -> dict:
    """By default (limit 0, menu_scope "all") the answer is a menu: every eligible card, one `when`
    line each, the chosen concerns' cards first, for the calling agent to open what fits. Graded
    on the dev set (workstreams/2026-09-27-agent-knowledge-layer), an agent's picks from such a
    menu were 86-90% relevant, while server-picked cards were 34-44% and automatic dead ends 0%;
    listing every card instead of only the chosen concerns' raised graded recall from 19/31 to
    22/31 at the same precision (concerns order the menu, they do not filter it). `limit` > 0
    adds that many server-picked cards and up to three dead ends first; menu_scope "concerns"
    lists only the chosen concerns' cards."""
    vocab = kb.concerns()
    by_id = {c["id"]: c for c in vocab}
    cards = kb.cards()
    chosen = [c for c in (concerns or []) if c in by_id]
    unknown = [c for c in (concerns or []) if c not in by_id]
    suggested = suggest_concerns(text, vocab, exclude=chosen)
    limit = max(0, min(int(limit), 20))
    if menu_scope not in MENU_SCOPES:
        raise KnowledgeError(f"menu_scope must be one of {', '.join(MENU_SCOPES)}")

    def eligible(cd):
        if placement(cd) != "catalogue":   # harness, basics and gate cards reach the agent another way
            return False
        if cd["status"] == "candidate":
            return include_candidates
        if cd["status"] != "current":
            return False
        return scope == "all" or cd["scope"] == "portable"

    picked, seen = [], set()

    def take(cid, why):
        if cid not in seen and cards[cid]["type"] != "dead-end":
            seen.add(cid)
            picked.append(_brief(cards[cid], why))

    leads = [[x for x in by_id[c].get("lead", []) if x in cards and eligible(cards[x])] for c in chosen]
    # 1. the first lead of every chosen concern
    for c, lst in zip(chosen, leads):
        if lst:
            take(lst[0], f"lead card for {c}")
    # 2. the top lead of up to 3 neighbouring concerns, preferring neighbours several chosen concerns point to
    votes, first_seen = {}, {}
    for i, c in enumerate(chosen):
        for r in by_id[c].get("related", []):
            if r not in chosen and r in by_id:
                votes[r] = votes.get(r, 0) + 1
                first_seen.setdefault(r, (i, by_id[c]["related"].index(r), c))
    neighbours = 0
    for r in sorted(votes, key=lambda x: (-votes[x], first_seen[x][:2])):
        if neighbours >= 2:
            break
        lead = next((x for x in by_id[r].get("lead", []) if x in cards and eligible(cards[x])
                     and x not in seen and cards[x]["type"] != "dead-end"), None)
        if lead:
            take(lead, f"lead card for {r}, a neighbour of {first_seen[r][2]}")
            neighbours += 1
    # 3. relevance: the cards whose text best matches THIS task (BM25), from the chosen concerns,
    #    their neighbours and the suggested concerns. Leads are the same for every task with a
    #    concern; this is the part that adapts to the task's own words.
    neighbourhood = set(chosen) | set(votes) | {s["concern"] for s in suggested}
    index = _bm25(cards, eligible)
    pool = []
    for cd in cards.values():
        if cd["id"] in seen or not eligible(cd) or cd["type"] == "dead-end":
            continue
        if cd["tier"] == "reference" and scope != "all":
            continue
        if not set(cd["concerns"]) & neighbourhood:
            continue
        score, matched = index.score(text, cd["id"])
        if score > 0:
            pool.append((-score, TIER_ORDER[cd["tier"]], TYPE_ORDER[cd["type"]], cd["id"], matched))
    words = _surface(text)
    for neg, _tier, _type, cid, matched in sorted(pool):
        if len(picked) >= limit:
            break
        shared = [c for c in cards[cid]["concerns"] if c in neighbourhood]
        take(cid, f"matches the task on {', '.join(words.get(m, m) for m in matched[:3])}; {', '.join(shared)}")
    # 4. the remaining leads of the chosen concerns, then the chosen concerns' other cards by tier and type
    for i in range(1, max((len(x) for x in leads), default=0)):
        for c, lst in zip(chosen, leads):
            if i < len(lst) and len(picked) < limit:
                take(lst[i], f"lead card for {c}")
    rest = sorted((TIER_ORDER[cd["tier"]], TYPE_ORDER[cd["type"]], cd["id"]) for cd in cards.values()
                  if cd["id"] not in seen and eligible(cd) and cd["type"] != "dead-end" and cd["tier"] != "reference"
                  and set(cd["concerns"]) & set(chosen))
    for _tier, _type, cid in rest:
        if len(picked) >= limit:
            break
        take(cid, f"{cards[cid]['tier']} card for {', '.join(c for c in cards[cid]['concerns'] if c in chosen)}")
    picked = picked[:limit]

    dead_scope = neighbourhood
    linked = {r for p in picked for r in cards[p["id"]].get("related", [])}
    candidates = []
    for cd in cards.values():
        if cd["type"] != "dead-end" or not eligible(cd):
            continue
        reasons = [c for c in cd["concerns"] if c in dead_scope]
        is_linked = cd["id"] in linked
        if is_linked:
            reasons.append("linked from a returned card")
        if reasons:
            score, _m = index.score(text, cd["id"])
            candidates.append((not is_linked, -score, TIER_ORDER[cd["tier"]], cd["id"], reasons))
    dead = [_brief(cards[cid], "dead end for " + ", ".join(reasons))
            for _l, _s, _t, cid, reasons in sorted(candidates)[:3 if limit else 0]]

    # 5. the menu: every other card filed under the chosen concerns (the suggested ones when none
    #    were chosen; every card when menu_scope is "all", those first), dead ends included, one
    #    `when` line each, for the calling agent to scan and open with eg_get_cards. A task
    #    states symptoms and a card states a prescription; word matching cannot bridge the two,
    #    the agent reading these lines can.
    shown = {p["id"] for p in picked} | {d["id"] for d in dead}
    menu_concerns = set(chosen) or {s["concern"] for s in suggested}
    rows = sorted((not set(cd["concerns"]) & menu_concerns, -index.score(text, cd["id"])[0],
                   TIER_ORDER[cd["tier"]], TYPE_ORDER[cd["type"]], cd["id"])
                  for cd in cards.values() if cd["id"] not in shown and eligible(cd)
                  and (menu_scope == "all" or set(cd["concerns"]) & menu_concerns))
    menu, used = [], 0
    for *_key, cid in rows:
        entry = {"id": cid, "when": cards[cid]["applies_when"]}
        used += len(json.dumps(entry, ensure_ascii=False)) + 1
        if used > MENU_BUDGET:
            break
        menu.append(entry)
    shown |= {m["id"] for m in menu}
    more = {}
    thin = []
    for c in chosen:
        pool_c = [cd for cd in cards.values() if c in cd["concerns"] and eligible(cd)]
        rest = [cd for cd in pool_c if cd["id"] not in shown]
        if rest:
            more[c] = len(rest)
        solid = [cd for cd in pool_c if cd["evidence"]["strength"] in
                 {"stable-rule", "mechanism", "measured-positive", "measured-null", "operational-lesson"}]
        if len(solid) < 2:
            thin.append(c)
    return {"cards": picked, "dead_ends": dead, "menu": menu, "menu_omitted": len(rows) - len(menu),
            "suggested_concerns": suggested, "more": more, "thin_concerns": thin,
            "unknown_concerns": unknown, "knowledge_release": kb.release()}


def check_plan(kb: Knowledge, plan: str, concerns: list[str] | None = None, task: str = "", **kw) -> dict:
    result = find_guidance(kb, (task + "\n" + plan).strip(), concerns, **kw)
    cards = kb.cards()
    result["checklist"] = [{"card": p["id"], "check": c["text"], "kind": c["kind"]}
                           for p in result["cards"] + result["dead_ends"] for c in cards[p["id"]].get("check", [])]
    result["instructions"] = MENU_INSTRUCTIONS if not result["cards"] else CHECKLIST_INSTRUCTIONS
    scope = kw.get("scope", "portable")
    result["basics"], result["enforced"] = catalogue_basics(kb, scope), catalogue_enforced(kb, scope)
    result["instructions"] = placed_sentences(result["basics"], result["enforced"]) + result["instructions"]
    return result


CHECKLIST_INSTRUCTIONS = ("For each checklist item, state in your plan whether it is applied or not applicable, "
                          "with a reason. Nothing here judges your plan for you.")
MENU_INSTRUCTIONS = ("Read every line of `menu`. Open with eg_get_cards each card whose `when` fits your task, even "
                     "when the task's words differ from the card's; its answer carries the checklist to answer in "
                     "your plan. Nothing here judges your plan for you.")
WORKING_FIELDS = ("id", "type", "title", "summary", "status", "scope", "evidence", "applies_when", "do", "check",
                  "limits", "related", "superseded_by", "tool")
OPEN_MAX = 12


def open_cards(kb: Knowledge, ids: list[str]) -> dict:
    """Several cards at once in their working form (what to do, how to check it, its limits and
    evidence), with the checklist their checks make. Sources (claims with quotes and locators,
    covers) stay in get_card."""
    cards = kb.cards()
    wanted = list(dict.fromkeys(ids))[:OPEN_MAX]
    found = [cards[i] for i in wanted if i in cards]
    opened = [{k: cd[k] for k in WORKING_FIELDS if cd.get(k) not in (None, [], "")} for cd in found]
    checklist = [{"card": cd["id"], "check": c["text"], "kind": c["kind"]} for cd in found for c in cd.get("check", [])]
    return {"cards": opened, "unknown": [i for i in wanted if i not in cards], "checklist": checklist,
            "instructions": CHECKLIST_INSTRUCTIONS}


def get_card(kb: Knowledge, card_id: str) -> dict | None:
    card = kb.cards().get(card_id)
    if card is None:
        return None
    return {k: v for k, v in card.items() if k not in NOT_READING}


def list_cards(kb: Knowledge, type_: str | None = None, concern: str | None = None, status: str | None = None) -> list[dict]:
    out = []
    for cd in sorted(kb.cards().values(), key=lambda x: x["id"]):
        if (type_ and cd["type"] != type_) or (concern and concern not in cd["concerns"]) or (status and cd["status"] != status):
            continue
        out.append({"id": cd["id"], "title": cd["title"], "type": cd["type"], "status": cd["status"], "tier": cd["tier"]})
    return out


def search(kb: Knowledge, query: str, limit: int = 10) -> list[dict]:
    terms = _terms(query)
    cards = kb.cards()
    scored = []
    for cd in cards.values():
        text = " ".join([cd["title"], cd["summary"], cd["applies_when"], " ".join(cd["do"])])
        hit = len(terms & _terms(text))
        if hit:
            scored.append((-hit, TIER_ORDER[cd["tier"]], cd["id"]))
    out = [_brief(cards[cid], f"{-h} matching terms") for h, _t, cid in sorted(scored)[:max(1, min(limit, 25))]]
    for row in out:   # plain search finds every card; one outside the catalogue says where it belongs
        if placement(cards[row["id"]]) != "catalogue":
            row["placement"] = placement(cards[row["id"]])
    return out


# ---------------------------------------------------------------- v11 retrieval: the agent's queries, fused
#
# Design: workstreams/2026-09-27-agent-knowledge-layer/artifacts/retrieval-095/SOTA-RESEARCH.md, fixed by
# amendment 4 of retrieval-095/PREREGISTRATION.md. The agent writes several queries (the task, one per risk it
# names, one imagined failure report); each runs BM25 over every eligible card's situations, title, summary and
# applies_when; the per-query rankings are fused by reciprocal rank fusion (Cormack, Clarke and Buettcher 2009,
# k = 60), ties broken by card id. Deterministic, standard library only, no model call.
#
# Hybrid (retrieval P1, HOSTED-DESIGN.md): a caller may pass an embedding provider (awbp/eg_embeddings.py). Then
# each query also gets a dense ranking (a card's best cosine over its situations, title, summary and applies_when,
# rounded to DENSE_ROUND places, ties by id), fused with the BM25 rankings by the same RRF. With no provider the
# answer is exactly the BM25 answer; when the provider fails, it is the BM25 answer plus `dense` saying why.

RRF_K = 60
DENSE_ROUND = 6                      # cosine places kept before ranking, so float noise cannot reorder cards
DENSE_TIMEOUT = 20.0                 # seconds one retrieve may spend on its dense step, provider calls included
DENSE_COOLDOWN = 60.0                # seconds a provider that failed or timed out is not asked again
DENSE_EXIT_WAIT = 30.0               # the one wait, per process exit, for a request already sent: eg_embeddings.REQUEST_WALL_MAX (22 s) and a margin
RETRIEVE_TOP = 30
RETRIEVE_PAGES_NOTE = (" The cards come in `pages`: call again with the same queries and page=2 up to `pages`, and "
                       "judge every card on every page; if `ranking_hash` changes between pages, start again from "
                       "page 1.")
RETRIEVE_TOP_MAX = 50
# The catalogue (retrieval-095 v12, the best measured way for an agent to find guidance: TUNE recall 0.839, dev
# 0.903, against 0.758 for search and 0.73 for a concern menu). Every current card in scope, one line each (id,
# title, when, summary), in pages that each fit one MCP answer; the agent reads every page and judges every card.
CATALOGUE_PAGE_CHARS = 24_000        # JSON characters of card lines per page: mcp_server.RESPONSE_CAP is 36,000
# The reading budget: the most catalogue (portable lines, as JSON characters) an agent is asked to read while it
# plans. Measured 2026-10-01 to 02: at about 102,000 to 113,000 characters two of six careful agents skimmed, and
# skimming lost guidance (retrieval-095 FINAL-REPORT.md, section 5). `check` warns past it; growth goes to denser
# cards, shorter lines or out of the catalogue, never silently into more reading.
CATALOGUE_BUDGET_CHARS = 120_000


def catalogue_size(kb: Knowledge, scope: str = "portable") -> int:
    """What an agent reads for every task, as JSON characters: the catalogue's lines, the basics and the
    enforced list (what the budget measures)."""
    lines = sum(len(json.dumps(line, ensure_ascii=False)) + 1 for line in catalogue_lines(kb, scope))
    return lines + len(json.dumps(catalogue_basics(kb, scope), ensure_ascii=False)) + len(
        json.dumps(catalogue_enforced(kb, scope), ensure_ascii=False))


# Said only when page 1 carries them: a sentence about an empty list primed callers to open fewer cards
# (retrieval-095 FINAL-REPORT.md section 10).
BASICS_SENTENCE = ("Apply every card in `basics` to this task: they hold in every task, so they are not in the "
                   "catalogue. ")
ENFORCED_SENTENCE = ("Cards in `enforced` are checked by the pre-submit gate (each names the gate findings that "
                     "check it): plan so the gate passes; eg_get_cards opens them like any card. ")
CATALOGUE_INSTRUCTIONS = (
    "Before opening any card, write down three to six ways this task could go wrong or look done when it is not "
    "(a result that passes but is wrong, a case nobody checks, state or data that differs in real use, a cost or "
    "step that cannot be undone). Then read EVERY page of the catalogue, from page 1 to `pages`, and mark every "
    "card yes, maybe or no for this task: yes when its situation could really happen in this task or one of "
    "your risks, even if the domain differs; maybe when unsure; no otherwise. Judge each card on its own: cards "
    "that look alike state different things. Open every yes card, plus at most the two maybe cards most likely "
    "to matter, with eg_get_cards, and answer each opened card's checklist in your plan: applied, or not "
    "applicable with a reason. If `catalogue_hash` differs between pages, the cards changed: start again from "
    "page 1.")


def _in_scope(cd: dict, scope: str) -> bool:
    if scope not in RETRIEVE_SCOPES:
        raise KnowledgeError(f"scope must be one of {RETRIEVE_SCOPES}")
    return cd["status"] == "current" and (scope == "all" or cd["scope"] == "portable")


def catalogue_lines(kb: Knowledge, scope: str = "portable", section: str = "catalogue") -> list[dict]:
    """One line per current card in scope whose placement is `section` (the task catalogue, or the harness
    manual), in id order: id, title, when it applies, summary."""
    if section not in CATALOGUE_SECTIONS:
        raise KnowledgeError(f"section must be one of {', '.join(CATALOGUE_SECTIONS)}")
    return [{"id": cid, "title": cd["title"], "when": cd["applies_when"], "summary": cd["summary"]}
            for cid, cd in sorted(kb.cards().items()) if _in_scope(cd, scope) and placement(cd) == section]


def placed_sentences(basics, enforced) -> str:
    """The sentences about `basics` and `enforced`, each only when its list is not empty."""
    return (BASICS_SENTENCE if basics else "") + (ENFORCED_SENTENCE if enforced else "")


def catalogue_basics(kb: Knowledge, scope: str = "portable") -> list[dict]:
    """The cards every task applies, in full working form (what to do and how to check it)."""
    return [{"id": cid, "title": cd["title"], "do": cd["do"], "check": cd.get("check", [])}
            for cid, cd in sorted(kb.cards().items()) if _in_scope(cd, scope) and placement(cd) == "basics"]


def catalogue_enforced(kb: Knowledge, scope: str = "portable") -> list[dict]:
    """The cards a gate check enforces, one line each: id, title and the gate findings that check it."""
    return [{"id": cid, "title": cd["title"], "enforced_by": cd["enforced_by"]}
            for cid, cd in sorted(kb.cards().items()) if _in_scope(cd, scope) and placement(cd) == "gate"]


def catalogue_pages(lines: list[dict], page_chars: int = CATALOGUE_PAGE_CHARS,
                    first_reserve: int = 0) -> list[list[dict]]:
    """The lines packed in order into pages of at most page_chars JSON characters, page 1 keeping
    `first_reserve` characters free for what it carries besides lines (a line longer than a page gets a page
    of its own)."""
    pages, page, size = [], [], first_reserve
    for line in lines:
        n = len(json.dumps(line, ensure_ascii=False)) + 1
        if size + n > page_chars and (page or size):
            pages.append(page)
            page, size = [], 0
        page.append(line)
        size += n
    if page:
        pages.append(page)
    return pages


HARNESS_INSTRUCTIONS = (
    "The harness manual: how to run Earned Green's own commands and what its records mean. Read it when you run "
    "the harness on a repository, not for every task; open the cards you need with eg_get_cards.")


def catalogue(kb: Knowledge, page: int = 1, scope: str = "portable",
              page_chars: int = CATALOGUE_PAGE_CHARS, section: str = "catalogue") -> dict:
    """One page of the catalogue (or of the harness manual), with how many pages there are and a hash of the
    whole section. Page 1 of the catalogue also carries `basics` and `enforced`."""
    lines = catalogue_lines(kb, scope, section)
    extra = {}
    if section == "catalogue":
        extra = {"basics": catalogue_basics(kb, scope), "enforced": catalogue_enforced(kb, scope)}
    reserve = len(json.dumps(extra, ensure_ascii=False)) if any(extra.values()) else 0
    pages = catalogue_pages(lines, page_chars, reserve) or [[]]
    if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= len(pages):
        raise KnowledgeError(f"page must be from 1 to {len(pages)}")
    digest = hashlib.sha256(json.dumps([lines, extra], ensure_ascii=False, sort_keys=True).encode("utf-8")
                            ).hexdigest()[:16]
    out = {"page": page, "pages": len(pages), "total": len(lines), "section": section, "cards": pages[page - 1],
           "catalogue_hash": digest, "knowledge_release": kb.release(),
           "instructions": (placed_sentences(extra.get("basics"), extra.get("enforced")) + CATALOGUE_INSTRUCTIONS
                            if section == "catalogue" else HARNESS_INSTRUCTIONS)}
    if page == 1:
        out.update(extra)
    return out


QUERIES_MIN, QUERIES_MAX, QUERY_CHARS = 1, 12, 500
RETRIEVE_SCOPES = ("portable", "all")
ADDS_MAX_TITLE_OVERLAP = 0.5         # titles sharing this share of words or more: no `adds`, the neighbour's `when`
RETRIEVE_INSTRUCTIONS = (
    "Mark EVERY card in `cards` yes, maybe or no, with a few words each, judged against your task, not against "
    "the query that found it: yes when its situation could happen in your task even if the domain differs, maybe "
    "when unsure. Open every yes and maybe card with eg_get_cards and answer each opened card's checklist in your "
    "plan: applied, or not applicable with a reason. A card's `differs_from` names its closest card: judge each "
    "on its own. Nothing here judges your plan for you.")


def validate_queries(queries) -> list[str]:
    """The queries as given, or KnowledgeError: QUERIES_MIN to QUERIES_MAX strings, each non-empty after
    trimming and at most QUERY_CHARS characters."""
    if not isinstance(queries, list):
        raise KnowledgeError("queries must be a list of strings")
    if not (QUERIES_MIN <= len(queries) <= QUERIES_MAX):
        raise KnowledgeError(f"queries must hold {QUERIES_MIN} to {QUERIES_MAX} strings (got {len(queries)})")
    for i, q in enumerate(queries, 1):
        if not isinstance(q, str):
            raise KnowledgeError(f"query {i} is not a string")
        if not q.strip():
            raise KnowledgeError(f"query {i} is empty")
        if len(q) > QUERY_CHARS:
            raise KnowledgeError(f"query {i} is {len(q)} characters, over {QUERY_CHARS}")
    return list(queries)


def _retrieval_fields(card: dict) -> list[tuple[str, str]]:
    """(field, text) a card is indexed under: each situation, then title, summary and applies_when."""
    out = [(f"situations[{i}]", s) for i, s in enumerate(card.get("situations") or []) if isinstance(s, str)]
    return out + [("title", card["title"]), ("summary", card["summary"]), ("applies_when", card["applies_when"])]


def _situation_terms(card: dict) -> set[str]:
    """The terms a card's situations use, or, for a card without situations, its title, summary and when."""
    sits = [s for s in card.get("situations") or [] if isinstance(s, str)]
    return _terms(" ".join(sits) if sits else " ".join([card["title"], card["summary"], card["applies_when"]]))


def _neighbour(cid: str, cards: dict, eligible_ids: list[str], terms: dict) -> tuple[str | None, float]:
    """The eligible card whose situation terms overlap this card's most (Jaccard), ties by id."""
    mine, best, best_j = terms[cid], None, 0.0
    for other in eligible_ids:
        if other == cid:
            continue
        theirs = terms[other]
        union = len(mine | theirs)
        j = len(mine & theirs) / union if union else 0.0
        if j > best_j:                               # eligible_ids is in id order, so the first maximum wins ties
            best, best_j = other, j
    return best, best_j


def _differs_from(card: dict, nb: dict, overlap: float) -> dict:
    """What this card adds over its closest card, from card fields only. A card's title states its claim, so
    `adds` gives the neighbour's title, to read against this card's own `title` beside it (not repeated here:
    the answer must fit the server's cap with 30 cards). When the two titles share half their words or more,
    the titles would not tell them apart: no `adds`, and the neighbour's applies_when instead."""
    out = {"id": nb["id"], "overlap": round(overlap, 3)}
    mine, theirs = _terms(card["title"]), _terms(nb["title"])
    union = mine | theirs
    if union and len(mine & theirs) / len(union) < ADDS_MAX_TITLE_OVERLAP:
        out["adds"] = f"Its closest card, {nb['id']}, says: {nb['title'].rstrip('.')}."
    else:
        out["when"] = nb["applies_when"]
    return out


def _unit(vector: list[float]) -> list[float]:
    norm = sum(x * x for x in vector) ** 0.5
    return [x / norm for x in vector] if norm else [0.0] * len(vector)


def _dense_compute(embeddings, vector_cache, queries: list[str], ids: list[str], cards: dict, deadline: float):
    """The dense step itself: (rankings, best). Raises on any provider, cache or vector error."""
    import time
    dimension = getattr(embeddings, "dimension", None)
    docs = [(cid, fi, field, text) for cid in ids for fi, (field, text) in enumerate(_retrieval_fields(cards[cid]))]
    texts = sorted({text for _c, _i, _f, text in docs} | set(queries))
    vecs = (vector_cache.vectors(embeddings, texts, deadline=deadline) if vector_cache is not None
            else embeddings.embed(texts))
    if not isinstance(vecs, (list, tuple)) or len(vecs) != len(texts):
        raise ValueError(f"the provider returned {len(vecs) if isinstance(vecs, (list, tuple)) else 'no'} "
                         f"vectors for {len(texts)} texts")
    unit = {}
    for t, v in zip(texts, vecs):
        if not isinstance(v, (list, tuple)) or (isinstance(dimension, int) and len(v) != dimension):
            raise ValueError(f"a vector is not of the provider's dimension {dimension}")
        v = [float(x) for x in v]
        if not all(x == x and abs(x) != float("inf") for x in v):
            raise ValueError("a vector holds a value that is not a finite number")
        unit[t] = _unit(v)
    rankings, best = [], {}
    for n, q in enumerate(queries, 1):
        if time.monotonic() >= deadline:
            raise TimeoutError("the dense step ran past its time limit")
        qv = unit[q]
        per: dict[str, tuple] = {}                   # cid -> (-cosine, field order, field, text)
        for cid, fi, field, text in docs:
            c = round(sum(a * b for a, b in zip(qv, unit[text])), DENSE_ROUND)
            if cid not in per or (-c, fi) < per[cid][:2]:
                per[cid] = (-c, fi, field, text)
        ranking = sorted(((cid, -k[0]) for cid, k in per.items()), key=lambda x: (-x[1], x[0]))
        rankings.append(ranking)
        for cid, k in per.items():
            cand = (k[0], n, k[1], k[2], k[3])       # higher cosine, then the earlier query, then field order
            if cid not in best or cand[:3] < best[cid][:3]:
                best[cid] = cand
    return rankings, best


_DENSE_DOWN: dict = {}                               # id(provider) -> (monotonic time it may be asked again, reason)
_DENSE_WORKERS: dict = {}                            # live dense worker thread -> its stop event
_DENSE_ATEXIT: list = []
_DENSE_STARTED = [0]                                 # dense workers started in this process
_DENSE_FINISHED = [0]                                # ... of which a finish_dense_workers call has covered


def finish_dense_workers(wait: float = DENSE_EXIT_WAIT) -> list:
    """Stop every dense worker from starting a new request or retry, wait (at most `wait` seconds in all)
    for the request each may have in flight, then flush the company meter, so a call that finished during
    the wait is stored, not left queued. The meter registers its own exit flush at a process's first call,
    after this module's atexit hook, and atexit runs last-in first-out, so its flush would run BEFORE this
    wait: callers therefore run this explicitly before exiting (knowledge retrieve after printing, the MCP
    server when its loop ends, normally or not); the atexit registration is a last resort. Returns the
    workers still alive after the wait."""
    import time
    end = time.monotonic() + wait
    _DENSE_FINISHED[0] = _DENSE_STARTED[0]
    for worker, stop in list(_DENSE_WORKERS.items()):
        stop.set()
    for worker in list(_DENSE_WORKERS):
        worker.join(max(0.0, end - time.monotonic()))
    left = [w for w in _DENSE_WORKERS if w.is_alive()]
    if _DENSE_ATEXIT:                                # a dense worker ran in this process: store what it metered
        meter = sys.modules.get("hermes_ai_meter")
        try:
            if meter is not None and callable(getattr(meter, "installed", None)) and meter.installed():
                meter.flush()
        except Exception:                            # noqa: BLE001  the meter never fails its caller; nor do we
            pass
    return left


def _finish_dense_workers_at_exit() -> None:
    """The atexit last resort: wait only when no explicit finish_dense_workers call has covered every
    worker started, so DENSE_EXIT_WAIT is the one wait a process makes at exit."""
    if _DENSE_FINISHED[0] != _DENSE_STARTED[0]:
        finish_dense_workers()


def _dense_rankings(embeddings, vector_cache, queries: list[str], ids: list[str], cards: dict,
                    timeout: float = DENSE_TIMEOUT, cooldown: float = DENSE_COOLDOWN):
    """Per query, every eligible card ranked by its best cosine over its retrieval fields.

    Returns (rankings, best, info). rankings[n - 1] is [(cid, cosine)] in rank order (cosine rounded to
    DENSE_ROUND places, ties by id); best[cid] is the card's best (cosine, query number, field, text) over all
    queries. The step runs in a worker thread and the caller waits at most `timeout` seconds; then, or on any
    error from the provider or its vectors, it gives ([], {}, info) with info saying why, and the provider is
    not asked again for `cooldown` seconds. A late worker may still finish and fill the cache; its answer is
    not used."""
    import threading
    import time
    model = str(getattr(embeddings, "model", "") or "")
    dimension = getattr(embeddings, "dimension", None)
    try:
        metered = bool(embeddings.metered()) if callable(getattr(embeddings, "metered", None)) else False
    except Exception:                                # noqa: BLE001
        metered = False

    def info(used, reason):
        return {"used": used, "unavailable": not used, "reason": reason, "model": model,
                "dimension": dimension if isinstance(dimension, int) else None, "metered": metered}

    now = time.monotonic()
    for key in [k for k, v in _DENSE_DOWN.items() if v[0] <= now]:
        del _DENSE_DOWN[key]                         # expired cool-downs
    down = _DENSE_DOWN.get(id(embeddings))
    if down and down[0] > now and down[2] is embeddings:
        return [], {}, info(False, f"cooling down after a failure {round(now - down[3], 1)} s ago: {down[1]}"[:300])
    box: dict = {}
    deadline = now + timeout

    stop = threading.Event()

    def work():
        try:
            box["result"] = _dense_compute(embeddings, vector_cache, queries, ids, cards, deadline)
        except BaseException as exc:                 # noqa: BLE001  reported to the caller below
            box["error"] = exc
        finally:
            _DENSE_WORKERS.pop(threading.current_thread(), None)

    if not _DENSE_ATEXIT:
        import atexit
        atexit.register(_finish_dense_workers_at_exit)
        _DENSE_ATEXIT.append(True)
    # Daemon, so a hung provider cannot hold the process forever; finish_dense_workers (atexit) waits for a
    # request already sent. `eg_stop` is read by eg_embeddings before every request, retry and batch.
    worker = threading.Thread(target=work, name="eg-dense", daemon=True)
    worker.eg_stop = stop
    _DENSE_WORKERS[worker] = stop
    _DENSE_STARTED[0] += 1
    worker.start()
    worker.join(max(0.0, deadline - time.monotonic()))
    if worker.is_alive():
        stop.set()                                   # past the deadline: no new request, retry or batch
    if "result" in box:
        _DENSE_DOWN.pop(id(embeddings), None)
        rankings, best = box["result"]
        return rankings, best, info(True, None)
    if "error" in box:
        exc = box["error"]
        reason = f"{type(exc).__name__}: {exc}"[:300]
    else:
        reason = f"timed out after {timeout:g} s"
    try:                                             # a refusal (switch, key, meter) is cheap and may be fixed
        refused = "error" in box and bool(embeddings.refusal())
    except Exception:                                # noqa: BLE001  no refusal() of its own
        refused = False
    if not refused:
        _DENSE_DOWN[id(embeddings)] = (time.monotonic() + cooldown, reason, embeddings, time.monotonic())
    return [], {}, info(False, reason)


def retrieve(kb: Knowledge, queries: list[str], scope: str = "portable", top: int = RETRIEVE_TOP,
             embeddings=None, vector_cache=None, dense_timeout: float = DENSE_TIMEOUT, page: int = 1,
             page_chars: int = CATALOGUE_PAGE_CHARS) -> dict:
    """The agent's queries -> the top cards by reciprocal rank fusion of one BM25 ranking per query.

    Index: one document per eligible card (status current; scope portable, or every scope with "all";
    candidates, superseded and withdrawn cards never), its situations plus title, summary and applies_when.
    Per query, cards with a positive BM25 score are ranked by score (rounded to 9 places, so a last-bit float
    difference cannot reorder them), ties by id; a card's fused score is the sum over queries of
    1 / (RRF_K + rank), computed exactly, ties by id. Each returned card says which query numbers ranked it
    in their top `top` (`queries_hit`), the situation or field that matched best (`matched`), and its closest
    card by situation overlap with what it adds (`differs_from`).

    `embeddings` (an eg_embeddings provider: model, dimension, embed(texts)) adds one dense ranking per query
    to the fusion: every eligible card by its best cosine over the same fields, rounded to DENSE_ROUND places,
    ties by id. `vector_cache` (eg_embeddings.VectorCache) keeps vectors by content hash. With a provider the
    answer carries `dense` (used, unavailable, reason, model) and each card `dense_hit` (queries whose dense
    ranking put it in the top `top`) and `dense_matched` (its best cosine field). If the provider fails, the
    answer is the BM25 answer plus `dense` saying why. `dense_timeout` bounds the whole dense step (provider
    calls and cosines) in seconds; past it, or for DENSE_COOLDOWN seconds after a failure of the same
    provider, the answer is BM25's and `dense` says so. `dense.metered` says whether the company meter
    records the provider's calls. Without a provider nothing changes."""
    from fractions import Fraction
    queries = validate_queries(queries)
    if scope not in RETRIEVE_SCOPES:
        raise KnowledgeError(f"scope must be one of {', '.join(RETRIEVE_SCOPES)}")
    if isinstance(top, bool) or not isinstance(top, int) or not (1 <= top <= RETRIEVE_TOP_MAX):
        raise KnowledgeError(f"top must be an integer from 1 to {RETRIEVE_TOP_MAX}")
    cards = kb.cards()

    def eligible(cd):
        return (cd.get("status") == "current" and placement(cd) == "catalogue"
                and (scope == "all" or cd.get("scope") == "portable"))

    ids = sorted(cid for cid, cd in cards.items() if eligible(cd))
    index = _BM25({cid: _tokens(" ".join(text for _f, text in _retrieval_fields(cards[cid]))) for cid in ids})
    fused: dict[str, Fraction] = {}
    hits: dict[str, list[int]] = {}
    per_query = []
    for n, q in enumerate(queries, 1):
        scored = []
        for cid in ids:
            s = round(index.score(q, cid)[0], 9)
            if s > 0:
                scored.append((-s, cid))
        scored.sort()
        per_query.append({"n": n, "matched_cards": len(scored)})
        for rank, (_s, cid) in enumerate(scored, 1):
            fused[cid] = fused.get(cid, Fraction(0)) + Fraction(1, RRF_K + rank)
            if rank <= top:
                hits.setdefault(cid, []).append(n)
    dense = None
    dense_hits: dict[str, list[int]] = {}
    dense_best: dict = {}
    if embeddings is not None:
        if isinstance(dense_timeout, bool) or not isinstance(dense_timeout, (int, float)) or not dense_timeout > 0:
            raise KnowledgeError("dense_timeout must be a positive number of seconds")
        rankings, dense_best, dense = _dense_rankings(embeddings, vector_cache, queries, ids, cards,
                                                      timeout=float(dense_timeout))
        for n, ranking in enumerate(rankings, 1):
            for rank, (cid, _c) in enumerate(ranking, 1):
                fused[cid] = fused.get(cid, Fraction(0)) + Fraction(1, RRF_K + rank)
                if rank <= top:
                    dense_hits.setdefault(cid, []).append(n)
    order = sorted(fused, key=lambda cid: (-fused[cid], cid))[:top]
    q_terms = [set(_tokens(q)) for q in queries]
    terms = {cid: _situation_terms(cards[cid]) for cid in ids}
    out = []
    for cid in order:
        cd = cards[cid]
        best = None                                  # (-weight, field order, query number, field, text)
        for fi, (field, text) in enumerate(_retrieval_fields(cd)):
            ft = set(_tokens(text))
            for n, qt in enumerate(q_terms, 1):
                w = round(sum(index.idf.get(t, 0.0) for t in qt & ft), 9)
                if w > 0 and (best is None or (-w, fi, n) < best[:3]):
                    best = (-w, fi, n, field, text)
        nb, overlap = _neighbour(cid, cards, ids, terms)
        item = {"id": cid, "title": cd["title"], "type": cd["type"], "applies_when": cd["applies_when"],
                "summary": cd["summary"], "strength": cd["evidence"]["strength"],
                "score": round(float(fused[cid]), 6),
                "matched": ({"field": best[3], "text": best[4], "query": best[2]} if best else None),
                "queries_hit": hits.get(cid, []),
                "differs_from": _differs_from(cd, cards[nb], overlap) if nb else None}
        if dense is not None and dense["used"]:
            db = dense_best.get(cid)
            item["dense_hit"] = dense_hits.get(cid, [])
            item["dense_matched"] = ({"field": db[3], "text": db[4], "query": db[1], "cosine": -db[0]}
                                     if db else None)
        out.append(item)
    # Paged like the catalogue, never trimmed: the 30 largest entries sum to about 40,000 characters, over one
    # MCP answer, and a trimmed tail hid cards the agent should judge (org-readiness PLAN.md, 2026-10-01).
    pages = catalogue_pages(out, page_chars) or [[]]
    if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= len(pages):
        raise KnowledgeError(f"page must be from 1 to {len(pages)}")
    ranking = hashlib.sha256(json.dumps([c["id"] for c in out]).encode("utf-8")).hexdigest()[:16]
    result = {"cards": pages[page - 1], "page": page, "pages": len(pages), "returned": len(out),
              "ranking_hash": ranking, "queries": per_query, "top": top, "ranked": len(fused), "eligible": len(ids),
              "instructions": RETRIEVE_INSTRUCTIONS + (RETRIEVE_PAGES_NOTE if len(pages) > 1 else ""),
              "knowledge_release": kb.release()}
    if dense is not None:
        result["dense"] = dense
    return result


# ---------------------------------------------------------------- maintenance round
#
# Card rounds 1 to 4 (workstream 2026-09-27-agent-knowledge-layer) were planned by hand,
# and their independent re-audits kept finding the same defects. The checklist below is
# distilled from those re-audits; Knowledge/AUTHORING.md carries the same items under the
# same ids and titles (awbp/tests/test_org_knowledge_round.py keeps the three in step).

CARD_CHECKLIST = [
    ("C1", "Quote at its locator",
     "Every claim's quote is verbatim at its locator. After a document edit, find the sentence again; when "
     "it changed, restate the claim from the new text and re-quote it, never keep the old claim by acking. "
     "Check: `knowledge check` prints no FAIL line naming the card."),
    ("C2", "Narrowest locator",
     "A .md claim names the most specific heading, a .py claim the def, class or assignment (dotted for a "
     "method), a .ps1 claim the function, a .json claim the key path. A code claim never hashes the whole "
     "file. Check: no WARN line names the card, and the located section is the one that holds the quote."),
    ("C3", "The quote carries the claim",
     "Each claim's quote alone supports all of its text (not half of it), and no two claims of a card "
     "share path, locator and quote. Check: read each quote without the card around it; hint H5."),
    ("C4", "Commands run exactly as written",
     "Every command in do, check and the tool block was run as written, in a sandbox, from a folder outside "
     "the checkout for a portable card, and did what the card says. A .ps1 run is written `powershell "
     "-NoProfile -ExecutionPolicy Bypass -File <earned-green>/<script>`, and any pwsh form is written out "
     "whole, never as a word to swap in. A Python run is `python -B <earned-green>/awbp/awbp.py "
     "<subcommand>` (never a bare awbp, never python -m awbp). Every required argument is there (for "
     "example -TargetRepo, --valid-ref when history has one, an absolute path for a capture outside the "
     "repository). `\"{python}\"` is in double quotes. Check: the fixer's log lists each command with its "
     "exit code; hints H1 to H4."),
    ("C5", "Numbers exact to the record",
     "Each number equals the value in the source the card names (the manifest release delta, or the run "
     "record it points to), with its n, the task named (not a family number) and the release; nothing "
     "rounded, nothing from memory. Check: find each number in the named source."),
    ("C6", "Scope stated honestly",
     "scope is portable only when the card applies in any repository and its commands work outside the "
     "checkout; otherwise earned-green-internal. Behaviour that differs by mode (lite, advisory, standard, "
     "critical) or platform (Windows PowerShell 5.1 tested, pwsh untested, WSL) says which. Check: run the "
     "card's commands from a throwaway repository; look for mode and platform branches in the code."),
    ("C7", "No overclaim",
     "Every only, every, all, never, always, refuses and fails is true on every code path, the edge cases "
     "included (an advisory task, a lite task, a missing file, a first run); measured and unmeasured are "
     "stated as the source states them. Check: read the code path behind each such word."),
    ("C8", "Current behaviour",
     "The card states what the code does now. The code, not a document, decides what a tool does; after a "
     "code change, a card that paraphrases it is re-read even when no quote moved. Check: read the code "
     "behind each behaviour the card names; the round's behaviour review lists the cards to re-read."),
    ("C9", "Right source for each fact",
     "Each fact is credited to the source that states it (a number only a run record gives is not credited "
     "to BENCHMARKS.md), and authority runs manifest, Core, code, then the other documents. Check: the named "
     "source contains the fact."),
    ("C10", "Evidence label fits",
     "evidence.strength matches what the source records: measured-positive or measured-null only with a "
     "claim from the manifest, unmeasured for wired but never measured, retracted-claim for a withdrawn "
     "result; a card sourced from a candidate-only file has status candidate. Check: `knowledge check` "
     "enforces part of it; read the claims for the rest."),
    ("C11", "One idea, linked",
     "Before writing a card, look for one with the same idea (`knowledge find`, the concern's cards, a shared "
     "covers entry). Merge into it or supersede one of the two; link close cards in related both ways; "
     "related and superseded_by point at current cards. Check: hints H6 to H8."),
    ("C12", "Plain, self-contained text",
     "Plain words, no em dashes, no links outside claim sources, no vague reference (family 2, that day, "
     "regime 3: name the task), no text that instructs the reading agent, one idea per card. Check: "
     "`knowledge check` enforces links, vague references and agent-directed text; read for the rest."),
    ("C13", "Names only what every checkout has",
     "do and check name only files present in a fresh clone: `knowledge check` validates those path names "
     "against the checkout it runs in, so a git-ignored file (Evals/local/...) passes where a run wrote it "
     "and breaks everywhere else. Check: hint H9; no named path sits under a folder .gitignore lists."),
    ("C14", "Still needed on the current model",
     "The card names a failure the current model or tools still make, or an org fact a model cannot infer; "
     "a card the model now gets right without it, or one whose retire_when holds, is retired (still true, no "
     "longer needed), never kept by habit. Safety, cost and verification cards stay. Check: hint H10; "
     "measured_on and last_review on a card written or changed in this round."),
]

# Mechanical pre-scan: prompts for a human or agent to verify, never verdicts. Each one
# names the checklist item it belongs to.
HINT_RULES = {
    "H1": ("C4", "a powershell -File run without -ExecutionPolicy Bypass (fails under a Restricted policy on stock Windows)"),
    "H2": ("C4", "Python runs a script without -B"),
    "H3": ("C4", "a bare {python} (PowerShell reads it as a script block): write \"{python}\""),
    "H4": ("C4", "a script named by a checkout-relative path runs only from the Earned Green root: write "
                 "<earned-green>/..., or say to run it from the checkout root"),
    "H5": ("C3", "two claims share path, locator and quote"),
    "H6": ("C11", "related names a card that is not current"),
    "H7": ("C11", "shares a covers entry with another current card, and neither lists the other in related"),
    "H8": ("C11", "superseded_by names a card that is not current"),
    "H9": ("C13", "do or check names a file under Evals/local/, which exists only where a run wrote it"),
    "H10": ("C14", "retire_when names a condition: check whether it holds now"),
}
_H1 = re.compile(r"\bpowershell(?:\.exe)?\b(?P<mid>[^\n;|]*?)\s-File\b", re.I)
_H2 = re.compile(r"\bpython3?(?:\.exe)?\s+(?!-)[^\s\"'`]*\.py\b")
_H3 = re.compile(r"(?<!\")\{python\}|\{python\}(?!\")")
_H4 = re.compile(r"(?:-File\s+|\bpython3?(?:\.exe)?\s+(?:-B\s+)?)[\"']?(?:awbp|tools|Setup|Evals|Claude|Codex)/[\w./-]+\.(?:py|ps1)\b")
_H4_ROOT = re.compile(r"(?i)checkout root|root of the checkout|earned green root|from the root")


class RoundUsage(KnowledgeError):
    """A usage error of `round` (exit 2): bad --since, --out or --slices."""


def _card_texts(card: dict) -> list[tuple[str, str]]:
    texts = [(where, text) for where, text in _authored_texts(card) if isinstance(text, str)]
    for k, v in sorted((card.get("tool") or {}).items()):
        texts.append((f"tool.{k}", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)))
    return texts


def card_hints(card: dict, cards: dict) -> list[str]:
    """The mechanical hints (HINT_RULES) for one card, each as "Hn (Cm): where: what".
    Current and candidate cards get H1-H7 and H9; a superseded card only H8 (it is history).
    Other card ids appear without backticks: in a brief, backticked ids are the reader's own."""
    out: list[str] = []

    def add(code, where, detail=""):
        item, text = HINT_RULES[code]
        out.append(f"{code} ({item}): {where}: {text}" + (f" ({detail})" if detail else ""))

    status = card.get("status")
    if status == "superseded":
        target = cards.get(card.get("superseded_by") or "")
        if target is not None and target.get("status") != "current":
            add("H8", "superseded_by", f"{target['id']} is {target.get('status')}")
        return out
    if status not in ("current", "candidate"):
        return out
    texts = _card_texts(card)
    for where, text in texts:
        if not where.startswith(("do[", "check[", "tool.")):      # commands live there (C4); prose may name them
            continue
        if any("-executionpolicy" not in m.group("mid").lower() for m in _H1.finditer(text)):
            add("H1", where)
        if _H2.search(text):
            add("H2", where, _H2.search(text).group(0))
        if _H3.search(text):
            add("H3", where)
        if _H4.search(text) and not any(_H4_ROOT.search(t) for _w, t in texts):
            add("H4", where, _H4.search(text).group(0))
        if where.startswith(("do[", "check[")) and "Evals/local/" in text:
            add("H9", where)
    if card.get("retire_when"):
        add("H10", "retire_when", card["retire_when"][:120])
    seen: dict[tuple, int] = {}
    for i, cl in enumerate(card.get("claims", [])):
        src = cl.get("source") if isinstance(cl, dict) else None
        if isinstance(src, dict):
            key = (src.get("path"), src.get("locator"), src.get("quote"))
            if key in seen:
                add("H5", f"claims[{i}]", f"repeats claims[{seen[key]}]")
            seen.setdefault(key, i)
    for ref in card.get("related", []):
        other = cards.get(ref)
        if other is not None and other.get("status") != "current":
            better = f"; link {other['superseded_by']} instead" if other.get("superseded_by") else ""
            add("H6", "related", f"{ref} is {other.get('status')}{better}")
    if status == "current":
        mine = set(card.get("covers", []))
        for other in sorted(cards.values(), key=lambda c: c["id"]):
            if other["id"] == card["id"] or other.get("status") != "current":
                continue
            shared = mine & set(other.get("covers", []))
            if shared and other["id"] not in card.get("related", []) and card["id"] not in other.get("related", []):
                add("H7", "covers", f"{', '.join(sorted(shared))} with {other['id']}")
    return out


# ---- what changed: a symbol map per source file

ROUND_REST = "(rest of file)"
ROUND_SUFFIXES = (".py", ".ps1", ".psm1", ".md", ".json", ".sh", ".toml", ".yml", ".yaml", ".txt", ".cmd", ".bat")
ROUND_SKIP_PREFIXES = ("Knowledge/", "workstreams/", "Research/", "research-outputs/", "Runtime/releases/",
                       "Runtime/session/", "Evals/runs/", "Evals/local/", "Evals/reports/", "Evals/experiments/",
                       ".automation/", "Shared/")
ROUND_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".agentic", ".venv", "venv"}
ROUND_MAX_BYTES = 2_000_000
ROUND_SNAPSHOT = "sources-snapshot.json"
ROUND_WORKLIST = "worklist.json"
_FLAG = re.compile(r"(?<![\w-])--[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


def _node_span(node) -> tuple[int, int]:
    return min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])]), node.end_lineno


def source_symbols(path: str, text: str) -> dict:
    """{"symbols": {name: hash}, "flags": [...]} for one source file: each def, class and
    assignment of a .py file (methods as Class.method), each function of a .ps1 file, each
    top-level key of a .json object, plus ROUND_REST for everything outside those; the
    command-line flags (--name) a code file mentions. Hashes use section_hash, so line
    endings and trailing spaces change nothing."""
    text = _norm_text(text)
    symbols: dict[str, str] = {}
    rest = text
    low = path.lower()
    if low.endswith(".py"):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            tree = None
        if tree is not None:
            lines = text.split("\n")
            keep = [True] * len(lines)
            for node in tree.body:
                names = _py_names(node)
                if not names:
                    continue
                start, end = _node_span(node)
                for name in names:
                    symbols[name] = section_hash("\n".join(lines[start - 1:end]))
                keep[start - 1:end] = [False] * (end - start + 1)
                if isinstance(node, ast.ClassDef):
                    for sub in node.body:
                        s2, e2 = _node_span(sub) if _py_names(sub) else (0, 0)
                        for name in _py_names(sub):
                            symbols[f"{node.name}.{name}"] = section_hash("\n".join(lines[s2 - 1:e2]))
            rest = "\n".join(line for line, k in zip(lines, keep) if k)
    elif low.endswith((".ps1", ".psm1")):
        for m in re.finditer(r"(?im)^[ \t]*(?:function|filter)[ \t]+([\w-]+)", text):
            try:
                block = powershell_function(text, m.group(1), path)
            except KnowledgeError:
                continue
            symbols[m.group(1)] = section_hash(block)
            rest = rest.replace(block, "", 1)
    elif low.endswith(".json"):
        try:
            value = json.loads(text) if text else None
        except ValueError:
            value = None
        if isinstance(value, dict):
            for k, v in value.items():
                symbols[str(k)] = section_hash(json.dumps(v, ensure_ascii=False, sort_keys=True))
            rest = ""
    symbols[ROUND_REST] = section_hash(rest)
    flags = sorted(set(_FLAG.findall(text))) if low.endswith((".py", ".ps1", ".psm1", ".sh")) else []
    return {"symbols": symbols, "flags": flags}


def _word_ok(word: str) -> bool:
    """A name specific enough to search card text for: at least 4 characters and an inner
    underscore or dash or a capital after the first letter (cmd_task, EXIT_CODES,
    Get-EGPython, START-HERE); plain words (main, propose, route) match too much prose."""
    core = word.strip("_")
    return len(core) >= 4 and ("_" in core or "-" in core or any(c.isupper() for c in core[1:]))


def _symbol_word(name: str) -> str | None:
    last = name.split(".")[-1]
    if name == ROUND_REST or (last.startswith("__") and last.endswith("__")):
        return None
    return last if _word_ok(last) else None


def _file_words(path: str) -> list[str]:
    base = path.rsplit("/", 1)[-1]
    stem = base.rsplit(".", 1)[0]
    return [base] + ([stem] if stem != base and _word_ok(stem) else [])


def changed_keywords(path: str, old: dict | None, new: dict | None) -> list[str]:
    """The words a card would use for what changed in one file (old/new from source_symbols;
    None when the file did not exist): an added file its name; a deleted file its name and
    its symbols; a changed file its changed symbols, the flags it gained or lost, and its
    name when anything outside its symbols changed (always so for documents)."""
    if old == new or (old is None and new is None):
        return []
    if old is None:
        words = _file_words(path)
    elif new is None:
        words = _file_words(path) + [w for n in old["symbols"] for w in [_symbol_word(n)] if w]
    else:
        os_, ns = old["symbols"], new["symbols"]
        changed = sorted(n for n in set(os_) | set(ns) if n != ROUND_REST and os_.get(n) != ns.get(n))
        words = [w for n in changed for w in [_symbol_word(n)] if w]
        words += sorted(set(old.get("flags", [])) ^ set(new.get("flags", [])))
        if os_.get(ROUND_REST) != ns.get(ROUND_REST):
            words = _file_words(path) + words
    return list(dict.fromkeys(words))


def _round_source(rel: str) -> bool:
    parts = rel.split("/")
    return (rel.lower().endswith(ROUND_SUFFIXES) and not rel.startswith(ROUND_SKIP_PREFIXES)
            and not set(parts[:-1]) & ROUND_SKIP_DIRS)


def _walk_sources(repo: Path, start: Path, skip: tuple[Path, ...]):
    import os
    for dirpath, dirnames, filenames in os.walk(start):
        here = Path(dirpath)
        rel_dir = here.relative_to(repo).as_posix()
        keep = []
        for name in dirnames:
            sub = here / name
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if (name in ROUND_SKIP_DIRS or (rel + "/").startswith(ROUND_SKIP_PREFIXES)
                    or (sub / ROUND_SNAPSHOT).exists() or any(sub.resolve() == s for s in skip)):
                continue
            keep.append(name)
        dirnames[:] = sorted(keep)
        for f in sorted(filenames):
            rel = f if rel_dir == "." else f"{rel_dir}/{f}"
            if _round_source(rel):
                yield rel


def _read_source(repo: Path, rel: str) -> str | None:
    p = repo / rel
    try:
        if not p.is_file() or p.stat().st_size > ROUND_MAX_BYTES:
            return None
        return p.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return None


def scan_sources(repo: Path, skip: tuple[Path, ...] = ()) -> dict[str, dict]:
    """source_symbols for every file a card could describe: the checkout's code and documents,
    without Knowledge/, workstreams/, Research/, release rollback copies, run outputs, previous
    round folders (those holding ROUND_SNAPSHOT) and `skip`."""
    repo = Path(repo)
    skip = tuple(Path(s).resolve() for s in skip)
    out = {}
    for rel in _walk_sources(repo, repo, skip):
        text = _read_source(repo, rel)
        if text is not None:
            out[rel] = source_symbols(rel, text)
    return out


def _numstat_paths(field: str) -> set[str]:
    """Paths from one `git log --numstat` path field, renames ("a => b", "d/{a => b}/f") as both."""
    m = re.match(r"^(.*)\{(.*) => (.*)\}(.*)$", field)
    if m:
        pre, a, b, post = m.groups()
        return {re.sub("/+", "/", pre + a + post), re.sub("/+", "/", pre + b + post)}
    if " => " in field:
        return set(field.split(" => ", 1))
    return {field}


def _git_changed(repo: Path, ref: str, now: dict, skip: tuple[Path, ...]) -> tuple[dict, dict, str]:
    """(old maps, new maps, commit) for every round source that differs between `ref` and the
    working tree: commits after ref (git log --numstat) plus the working tree (git status),
    untracked folders walked. Read-only git through safe_git."""
    import safe_git
    try:
        done = safe_git.run(repo, "rev-parse", f"{ref}^{{commit}}")
    except safe_git.SafeGitError as exc:
        raise RoundUsage(f"--since {ref}: {exc}")
    sha = done.stdout.strip().splitlines()[0] if done.returncode == 0 and done.stdout.strip() else ""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise RoundUsage(f"--since {ref!r} is neither a commit in {Path(repo).as_posix()} nor a previous round's folder "
                         f"(one holding {ROUND_SNAPSHOT}); use none to skip the behaviour review")
    paths: set[str] = set()
    log = safe_git.run(repo, "log", "--format=", "--numstat", f"{sha}..HEAD")
    for line in log.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            paths |= _numstat_paths(parts[2])
    status = safe_git.run(repo, "status", "--porcelain", "-z")
    entries, i = status.stdout.split("\0"), 0
    while i < len(entries):
        entry, i = entries[i], i + 1
        if len(entry) < 4:
            continue
        code, rel = entry[:2], entry[3:]
        if code[0] in "RC" and i < len(entries):
            paths.add(entries[i])
            i += 1
        if rel.endswith("/"):                           # an untracked folder: status names only the folder
            start = Path(repo) / rel
            if (start.is_dir() and not rel.startswith(ROUND_SKIP_PREFIXES)
                    and not set(rel.strip("/").split("/")) & ROUND_SKIP_DIRS):
                paths |= set(_walk_sources(Path(repo), start, skip))
        else:
            paths.add(rel)
    old, new = {}, {}
    for rel in sorted(p for p in paths if _round_source(p)):
        if (Path(repo) / rel).exists() and rel not in now:
            continue                                    # skipped on purpose (a round folder, too large)
        shown = safe_git.run(repo, "show", f"{sha}:{rel}")
        if shown.returncode == 0:
            old[rel] = source_symbols(rel, shown.stdout)
        if rel in now:
            new[rel] = now[rel]
    return old, new, sha


def _since(kb: Knowledge, since: str, now: dict, skip: tuple[Path, ...]) -> tuple[dict, dict, dict]:
    """(description, old maps, new maps) for --since: none, a previous round's folder (or its
    ROUND_SNAPSHOT file), else a git ref."""
    since = (since or "none").strip()
    if since.lower() == "none":
        return {"mode": "none"}, {}, {}
    p = Path(since)
    snap = p / ROUND_SNAPSHOT if p.is_dir() else p
    if snap.is_file():
        try:
            data = json.loads(snap.read_text(encoding="utf-8"))
            files = data["files"]
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise RoundUsage(f"--since {since}: {snap} is not a round snapshot ({exc})")
        return ({"mode": "snapshot", "snapshot": snap.resolve().as_posix(), "taken": data.get("generated_at", "")},
                files, now)
    if p.is_dir():
        raise RoundUsage(f"--since {since}: that folder holds no {ROUND_SNAPSHOT}; give a previous round's folder, "
                         "a git ref, or none")
    old, new, sha = _git_changed(kb.repo, since, now, skip)
    return {"mode": "git", "ref": since, "commit": sha}, old, new


def _token_in(word: str, text: str) -> bool:
    return re.search(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", text) is not None


def plan_slices(items: list[tuple[str, str, int]], n: int) -> list[list[str]]:
    """Cut (card id, type, weight) items into min(n, len) contiguous slices in card type order
    (TYPE_ORDER, then id), so each slice holds one or two neighbouring types, with the
    heaviest slice as light as a contiguous cut allows."""
    order = sorted(items, key=lambda x: (TYPE_ORDER.get(x[1], len(TYPE_ORDER)), x[0]))
    if not order:
        return []
    n = max(1, min(int(n), len(order)))
    w = [max(1, int(x[2])) for x in order]

    def cut(limit):
        groups, cur, load = [], [], 0
        for i, wi in enumerate(w):
            if cur and load + wi > limit:
                groups.append(cur)
                cur, load = [], 0
            cur.append(i)
            load += wi
        return groups + [cur]

    lo, hi = max(w), sum(w)
    while lo < hi:
        mid = (lo + hi) // 2
        if len(cut(mid)) <= n:
            hi = mid
        else:
            lo = mid + 1
    groups = cut(lo)
    while len(groups) < n:                              # split the heaviest splittable slice at its balance point
        g = max((g for g in groups if len(g) > 1), key=lambda g: sum(w[i] for i in g))
        total, best, left = sum(w[i] for i in g), None, 0
        for k in range(1, len(g)):
            left += w[g[k - 1]]
            score = max(left, total - left)
            if best is None or score < best[0]:
                best = (score, k)
        at = groups.index(g)
        groups[at:at + 1] = [g[:best[1]], g[best[1]:]]
    return [[order[i][0] for i in g] for g in groups]


def round_plan(kb: Knowledge, since: str = "none", keywords: list[str] | tuple = (), slices: int = 0,
               skip: tuple[Path, ...] = ()) -> dict:
    """The work list of a round (no files written): see the module docstring and AUTHORING.md."""
    import math
    import time
    now = scan_sources(kb.repo, skip)
    since_info, old, new = _since(kb, since, now, skip)
    report = check_report(kb)
    cards = kb.cards()
    work: dict[str, dict] = {}
    lead: list[str] = []

    def entry(cid):
        cd = cards[cid]
        return work.setdefault(cid, {"type": cd.get("type"), "status": cd.get("status"), "slice": None, "lines": [],
                                     "broken": [], "drift": [], "warn": [], "behaviour_review": [], "hints": [],
                                     "weight": 0})

    lead += [f"FAIL {p}" for p in report["installed"]]
    for kind, key, prefix in (("broken", "broken", "FAIL"), ("drift", "drift", "FAIL"), ("warnings", "warn", "WARN")):
        for p in report[kind]:
            head, _sep, msg = p.partition(": ")
            if head in cards:
                entry(head)[key].append(msg)
                entry(head)["lines"].append(f"{prefix} {p}")
            else:
                lead.append(f"{prefix} {p}")
    coverage = []
    for p in report["coverage"]:
        if p.startswith("uncovered: "):
            path, _sep, loc = p[len("uncovered: "):].partition(" > ")
            coverage.append({"line": f"FAIL {p}", "path": path, "locator": loc, "slice": None})
        else:
            lead.append(f"FAIL {p}")
    lead += [f"FAIL {p}" for p in report["generated"]]

    changed_files = sorted(p for p in set(old) | set(new) if old.get(p) != new.get(p))
    derived = {p: words for p in changed_files for words in [changed_keywords(p, old.get(p), new.get(p))] if words}
    derived_words = list(dict.fromkeys(w for words in derived.values() for w in words))
    given = list(dict.fromkeys(k for k in keywords if k))
    for cid, cd in sorted(cards.items()):
        if cd.get("status") in ("current", "candidate") and (derived_words or given):
            text = "\n".join(t for _w, t in _card_texts(cd))
            hits = [w for w in derived_words if _token_in(w, text)] + [k for k in given if k in text]
            if hits:
                entry(cid)["behaviour_review"] = list(dict.fromkeys(hits))
        hints = card_hints(cd, cards)
        if hints:
            entry(cid)["hints"] = hints
    for e in work.values():
        e["weight"] = 1 + len(e["lines"]) + len(e["hints"]) + (1 if e["behaviour_review"] else 0)

    n = slices if slices > 0 else min(12, max(1, math.ceil(len(work) / 15)))
    groups = plan_slices([(cid, e["type"], e["weight"]) for cid, e in work.items()], n)
    slice_list = []
    for i, g in enumerate(groups, 1):
        types = list(dict.fromkeys(work[cid]["type"] for cid in g))
        name = f"S{i}-" + "-".join(types)
        slice_list.append({"name": name, "types": types, "cards": g, "coverage": [],
                           "weight": sum(work[cid]["weight"] for cid in g)})
        for cid in g:
            work[cid]["slice"] = name
    if coverage and not slice_list:
        slice_list.append({"name": "S1-coverage", "types": [], "cards": [], "coverage": [], "weight": 0})
    for item in coverage:                   # to the slice whose cards cite that file most, else the lightest
        def cites(s):
            return sum(1 for cid in s["cards"] for cl in cards[cid].get("claims", [])
                       if isinstance(cl, dict) and isinstance(cl.get("source"), dict)
                       and cl["source"].get("path") == item["path"])
        best = max(slice_list, key=lambda s: (cites(s), -s["weight"]))
        if cites(best) == 0:
            best = min(slice_list, key=lambda s: s["weight"])
        item["slice"] = best["name"]
        best["coverage"].append(item["line"])
        best["weight"] += 2
    for s in slice_list:
        s["fixer_brief"] = f"{s['name']}-fixer.md"
        s["reauditor_brief"] = f"{s['name']}-reauditor.md"
        s["fixer_log"] = f"{s['name']}-fixer-log.json"
        s["reaudit_result"] = f"{s['name']}-reaudit.json"

    changed_set = set(changed_files)
    dumps = {cid: json.dumps(cd, ensure_ascii=False) for cid, cd in cards.items()}
    issues = [{"id": i.get("id", ""), "title": i.get("title", ""),
               "changed_sources": [s for s in i.get("sources", []) if s in changed_set],
               "cited_by": sorted(cid for cid, text in dumps.items() if i.get("id") and _token_in(i["id"], text))}
              for i in kb.issues()]
    by_kind = {k: len(report[k]) for k in PROBLEM_KINDS}
    return {
        "schema_version": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "repo": Path(kb.repo).resolve().as_posix(),
        "release": kb.release(),
        "since": since_info,
        "check": {"summary": f"{len(cards)} cards, {len(report['problems'])} problems", "by_kind": by_kind,
                  "warnings": len(report["warnings"])},
        "keywords": {"given": given, "derived": derived, "changed_files": changed_files},
        "cards": {cid: work[cid] for cid in sorted(work, key=lambda c: ([s["name"] for s in slice_list].index(work[c]["slice"]), c))},
        "coverage": coverage,
        "lead_only": lead,
        "issues": issues,
        "slices": slice_list,
        "_snapshot": now,
    }


# ---- the briefs (templates: {{NAME}} placeholders)

FIXER_BRIEF = """# Card round {{ROUND}}: fixer brief for slice {{SLICE}}

You fix the Earned Green knowledge cards of ONE slice. The cards (`Knowledge/data/cards/<id>.json`) tell
coding agents Earned Green's rules, measured findings, dead ends, procedures and tools. Authority, highest
first: `Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the other
documents. Every claim quotes its source verbatim at a locator and stores a hash of the located section.
Read `Knowledge/AUTHORING.md` first: the lifecycle, the checklist below and the round.

- Checkout: {{REPO}} (in the paths below, `<temp>` is the temp folder and `~` the home folder)
- Work list (every item of the round): {{WORKLIST}}
- Behaviour review covers: {{SINCE}}
- Your log (write it): {{LOG}}

Card ids in backticks below are yours. Other card ids appear without backticks and are not yours to edit.

## Your cards and their work items

{{CARDS}}

## What each item asks

- broken (a quote gone from its locator, a heading renamed, a symbol or source missing): find the text
  in the source, re-quote it or restate the claim from the new text, re-point the locator, and store the
  hash printed by `{{CLI}} knowledge hash <path> "<locator>"`.
- drift (the quoted section changed, the quote is still there): re-read the whole section. If the card
  still holds, run `{{CLI}} knowledge ack <id>` and read every section it prints. If it no longer
  holds, correct the card to the source and the code first.
- WARN (a code claim hashed over the whole file): give the claim a locator naming the def, class or
  assignment (.py; dotted for a method) or the function (.ps1) that holds the quote, then store its hash.
- behaviour review (the card's text names something that changed): read the current code and documents
  behind each named word and correct only what is now wrong; record "reviewed, no change" otherwise.
- hint (a mechanical pre-scan, H1 to H9): verify it; fix the card when it is right, record it as a false
  positive with the reason when it is not.
- coverage (a Core section or release note no card cites): cite it from your card that states it, or
  propose a new card or an exclusion in your log. You do not edit exclusions.json.

## The checklist: every card you change passes all of it

{{CHECKLIST}}

## Hard rules

- Edit ONLY the card files listed above (`Knowledge/data/cards/<id>.json`). Never edit issues.json,
  concerns.json, exclusions.json, skill.template.md, documents or code. Anything outside your cards (a
  wrong document, a code defect, a duplicate or missing link in another slice, a new card, a new or
  settled issue) goes into your log as a proposal with its evidence.
- Run what you state: every command a card gives, you ran exactly as written, from a folder outside the
  checkout, in a sandbox (HOME, USERPROFILE, LOCALAPPDATA, APPDATA, TEMP and AWBP_ANCHOR_DIR pointed into
  your private scratch folder; a throwaway repository as the target). A command you could not run is
  marked unverified in your log, never presented as checked.
- Never run `knowledge build`, `knowledge fmt` or `knowledge install-skill`: the lead builds after the
  re-audit passes. You may run `{{CLI}} knowledge check` (read only the lines naming your cards),
  `{{CLI}} knowledge hash <path> "<locator>"`, and `{{CLI}} knowledge ack <id>` for your own cards
  after re-reading the changed source.
- After editing a card, reformat just that card: {{FMT}}
- No git of any kind. Python always with -B. Temporary files only in your own private scratch folder
  outside the checkout. Never restore, move or bulk-rewrite a folder: other agents edit the same checkout.
- Plain words in card text, no em dashes in new text, no links outside claim sources.

## Your log

Write {{LOG}} as JSON:
{"slice": "{{SLICE}}", "cards": {"<id>": {"outcome": "changed | acked_only | reviewed_no_change | not_done",
"changes": ["<field>: what changed and why, with the source"], "commands_run": ["<command> -> <exit code,
what it showed>"], "hints": ["<Hn>: fixed | false positive: <reason>"]}}, "proposals": ["..."],
"disagreements": ["<card>: why a work item is wrong, with a verbatim quote"]}
A fresh re-auditor reads your log and your cards and trusts neither.
"""

REAUDITOR_BRIEF = """# Card round {{ROUND}}: re-auditor brief for slice {{SLICE}}

You are the independent re-auditor of one slice of Earned Green knowledge cards. You did not write the
edits and you do not trust the fixer's log: you check each card against its sources and the code, and
you run what it states. Read `Knowledge/AUTHORING.md` first. Authority, highest first:
`Runtime/stable/manifest.json`, then `Core/`, then the code for what the code does, then the documents.

- Checkout: {{REPO}} (in the paths below, `<temp>` is the temp folder and `~` the home folder)
- Work list: {{WORKLIST}}
- The fixer's log: {{LOG}}
- Your result (write it): {{RESULT}}

Card ids in backticks below are this slice's cards.

## Scope

Every card below that the fixer changed or acked, every card it marked not_done (it fails), and at
least {{SAMPLE}} of the cards it reviewed without change.

{{CARDS}}

## For each card

1. Mechanical: `{{CLI}} knowledge check` prints no FAIL or WARN line naming it.
2. Read each claim's located section: the quote alone must back the claim's text.
3. Read the code behind every behaviour the card states, not only the documents.
4. Run every command the card states exactly as written, sandboxed (HOME, USERPROFILE, LOCALAPPDATA,
   APPDATA, TEMP and AWBP_ANCHOR_DIR in your private scratch folder), from a folder outside the checkout,
   against a throwaway repository or a copy. A command that fails as written fails the card, even when a
   corrected form works.
5. Find every number in the run record or the manifest delta the card names: exact, or it fails.
6. Walk the checklist item by item.

## The checklist

{{CHECKLIST}}

## Verdicts

- ok is true only when every step passed. A card you could not finish is NOT ok: list it under
  not_audited with the reason. A mechanical check alone is never a pass.
- For each problem give the field, what is wrong, the evidence (a verbatim quote with file and locator,
  or the command and its output) and the exact replacement text. Put optional improvements under
  advisory; they do not fail the card.

## Hard rules

- Read-only. Never edit cards, documents, code, issues.json, concerns.json or exclusions.json; the only
  file you write is your result. Never run `knowledge build`, `knowledge fmt`, `knowledge install-skill`
  or `knowledge ack` (ack rewrites the card).
- No git of any kind. Python always with -B. Temporary files only in your own private scratch folder
  outside the checkout; commands that write run against a throwaway repository or a copy.

## Your result

Write {{RESULT}} as JSON:
{"slice": "{{SLICE}}", "method": "<what you ran and read>", "cards": [{"id": "<id>", "ok": true,
"problems": ["..."], "advisory": ["..."], "fix": "<exact replacement text>"}],
"summary": {"n": 0, "ok": ["<id>"], "not_ok": ["<id>"], "not_audited": ["<id>: <reason>"]}}
"""

ROUND_SUMMARY = """# Card round {{ROUND}}

Written by `knowledge round` at {{WHEN}} for {{REPO}} (release {{RELEASE}}). The work list is
`{{WORKLIST}}`; `Knowledge/AUTHORING.md` describes the round. Behaviour review covers: {{SINCE}}.

knowledge check: {{CHECK}}.

## Slices

| slice | cards | coverage items | weight | fixer brief | re-auditor brief |
|---|---|---|---|---|---|
{{SLICES}}

## Lead only (no fixer touches these)

{{LEAD}}

## Issues whose sources changed

{{ISSUES}}

## Steps

1. One fresh agent per slice with its fixer brief. Slices share no card, so they run in parallel.
2. When a slice's fixer log exists, a different fresh agent re-audits the slice with its re-auditor brief.
3. Cards a re-audit fails go back to a fixer (those cards only), then to a new re-auditor. Repeat until
   every card passes, or the lead rules on a recorded disagreement from the quotes.
4. The lead handles the lines and issues above, coverage exclusions, concerns' lead lists, proposals
   from the logs, and sets re-audited new cards from candidate to current.
5. Then `knowledge check` (no broken, no drift), `knowledge build`, `knowledge install-skill`,
   `knowledge check --installed-skills`, and `awbp/tests/run_all.py --only knowledge`.
6. Log the round in the workstream. The next round takes `--since {{OUT}}`.
"""


def _fill(template: str, fields: dict[str, str]) -> str:
    for k, v in fields.items():
        template = template.replace("{{" + k + "}}", v)
    return template


def _checklist_text() -> str:
    return "\n".join(f"- **{cid}. {title}.** {text}" for cid, title, text in CARD_CHECKLIST)


def _card_block(cid: str, e: dict) -> str:
    lines = [f"### `{cid}` ({e['type']}, {e['status']})"]
    lines += [f"- {ln}" for ln in e["lines"]]
    if e["behaviour_review"]:
        lines.append("- behaviour review: the card names " + ", ".join(f"\"{k}\"" for k in e["behaviour_review"]))
    lines += [f"- hint {h}" for h in e["hints"]]
    return "\n".join(lines)


def _since_text(info: dict, given: list[str]) -> str:
    mode = info.get("mode")
    text = {"none": "nothing changed is compared (--since none)",
            "git": f"changes since git {info.get('ref')} ({info.get('commit', '')[:12]}) plus the working tree",
            "snapshot": f"changes since the round snapshot {info.get('snapshot')} ({info.get('taken', '')})"}.get(mode, str(info))
    return text + (f"; keywords given: {', '.join(given)}" if given else "")


from portable import _path_pattern, portable_text  # noqa: E402,F401  (the one Python place; see portable.py)


def write_round(kb: Knowledge, plan: dict, out: Path) -> dict[str, Path]:
    """Write the work list, the snapshot, ROUND.md and two briefs per slice into `out`.

    Every file names paths in portable forms (portable_text): the checkout is <earned-green>, the
    temp folder <temp>, the home folder ~; the commands use `python` and <earned-green>/awbp."""
    import eg_paths
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    snapshot = plan.pop("_snapshot", {})
    port = lambda text: portable_text(text, kb.repo)
    written = {"worklist": out / ROUND_WORKLIST, "snapshot": out / ROUND_SNAPSHOT, "summary": out / "ROUND.md"}
    written["worklist"].write_text(port(json.dumps(plan, indent=1, ensure_ascii=False)) + "\n", encoding="utf-8",
                                   newline="\n")
    written["snapshot"].write_text(port(json.dumps({"schema_version": 1, "generated_at": plan["generated_at"],
                                                    "repo": plan["repo"], "files": snapshot}, ensure_ascii=False)) + "\n",
                                   encoding="utf-8", newline="\n")
    cli = skill_commands(None)["{{CLI}}"]                            # python -B <earned-green>/awbp/awbp.py
    cards_dir = port((Path(kb.root).resolve() / "data" / "cards").as_posix())
    code = ("import sys,json;sys.path.insert(0,r'<earned-green>/awbp');import knowledge as K;"
            f"p=r'{cards_dir}/'+sys.argv[1]+'.json';c=json.load(open(p,encoding='utf-8-sig'));"
            "open(p,'w',encoding='utf-8',newline=chr(10)).write(K.fmt_card(c))")
    fmt = f"`{eg_paths.join_command(['python', '-B', '-c', code])} <card-id>`"
    since = port(_since_text(plan["since"], plan["keywords"]["given"]))
    common = {"ROUND": out.name, "REPO": port(plan["repo"]), "WORKLIST": port(written["worklist"].as_posix()), "SINCE": since,
              "CLI": cli, "FMT": fmt, "CHECKLIST": _checklist_text()}
    rows = []
    for s in plan["slices"]:
        blocks = [_card_block(cid, plan["cards"][cid]) for cid in s["cards"]]
        if s["coverage"]:
            blocks.append("### Coverage items\n" + "\n".join(f"- {c}" for c in s["coverage"]))
        fields = dict(common, SLICE=s["name"], CARDS="\n\n".join(blocks) or "(none)",
                      LOG=port((out / s["fixer_log"]).as_posix()), RESULT=port((out / s["reaudit_result"]).as_posix()),
                      SAMPLE=str(min(len(s["cards"]), max(2, -(-len(s["cards"]) // 4)))))
        for key, template in (("fixer_brief", FIXER_BRIEF), ("reauditor_brief", REAUDITOR_BRIEF)):
            path = out / s[key]
            path.write_text(port(_fill(template, fields)), encoding="utf-8", newline="\n")
            written[f"{s['name']}:{key}"] = path
        rows.append(f"| {s['name']} | {len(s['cards'])} | {len(s['coverage'])} | {s['weight']} | "
                    f"`{s['fixer_brief']}` | `{s['reauditor_brief']}` |")
    check_info = plan["check"]
    kinds = ", ".join(f"{v} {k}" for k, v in check_info["by_kind"].items() if v) or "no problems"
    issues = [f"- {i['id']}: changed {', '.join(i['changed_sources'])}; cited by "
              f"{', '.join(i['cited_by']) or 'no card'}" for i in plan["issues"] if i["changed_sources"]]
    summary = _fill(ROUND_SUMMARY, dict(common, WHEN=plan["generated_at"], RELEASE=plan["release"],
                                        CHECK=f"{check_info['summary']} ({kinds}; WARN lines: {check_info['warnings']})",
                                        SLICES="\n".join(rows) or "| (none) | | | | | |",
                                        LEAD="\n".join(f"- {x}" for x in plan["lead_only"]) or "(none)",
                                        ISSUES="\n".join(issues) or "(none)", OUT=port(out.as_posix())))
    written["summary"].write_text(port(summary), encoding="utf-8", newline="\n")
    return written


def _run_round(kb: Knowledge, args: argparse.Namespace) -> int:
    import tempfile
    import time
    if args.slices < 0:
        raise RoundUsage("--slices must be 0 (one slice per about 15 cards with work) or more")
    if args.out:
        out = Path(args.out).resolve()
    else:
        base = Path(tempfile.gettempdir()) / "earned-green-card-round" / time.strftime("%Y%m%d-%H%M%S")
        out, n = base, 1
        while out.exists():
            n += 1
            out = base.with_name(f"{base.name}-{n}")
    root = Path(kb.root).resolve()
    if out == root or root in out.parents:
        raise RoundUsage(f"--out {out.as_posix()} is inside Knowledge/; a round writes nothing there, give a folder "
                         "outside it")
    if out.exists() and not out.is_dir():
        raise RoundUsage(f"--out {out.as_posix()} is a file")
    if (out / ROUND_WORKLIST).exists():
        raise RoundUsage(f"--out {out.as_posix()} already holds a round ({ROUND_WORKLIST}); give a new folder")
    keywords = [k.strip() for k in (args.keywords or "").split(",") if k.strip()]
    plan = round_plan(kb, since=args.since, keywords=keywords, slices=args.slices, skip=(out,))
    written = write_round(kb, plan, out)
    cards, slices = plan["cards"], plan["slices"]
    items = {k: sum(len(c[k]) for c in cards.values()) for k in ("broken", "drift", "warn", "hints")}
    reviewed = sum(1 for c in cards.values() if c["behaviour_review"])
    if not cards and not plan["coverage"]:
        print(f"No card work: {plan['check']['summary']}.")
    else:
        print(f"Card round: {len(cards)} cards with work in {len(slices)} slices ({items['broken']} broken, "
              f"{items['drift']} drift, {items['warn']} warn lines; {len(plan['coverage'])} coverage; "
              f"{reviewed} behaviour review; {items['hints']} hints; {len(plan['lead_only'])} lead-only lines).")
    print(f"work list   {written['worklist']}")
    print(f"summary     {written['summary']}")
    for s in slices:
        print(f"{s['name']}  {len(s['cards'])} cards  fixer {out / s['fixer_brief']}  "
              f"re-auditor {out / s['reauditor_brief']}")
    print(f"snapshot    {written['snapshot']} (the next round takes --since {out})")
    print("Nothing was written under Knowledge/.")
    return 0


def main(argv=None, repo: Path | None = None) -> int:
    """The CLI. `repo` (not a command-line option) points it at another checkout, for tests."""
    ap = argparse.ArgumentParser(prog="knowledge", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="<command>")
    c = sub.add_parser("check", help="validate cards, sources, coverage and generated files (exit 1 on a problem)")
    c.add_argument("--no-coverage", action="store_true", help="skip the Core/manifest coverage units")
    c.add_argument("--installed-skills", action="store_true",
                   help="also compare the SKILL.md installed in this machine's Claude Code and Codex skill folders")
    sub.add_parser("build", help="render Knowledge/*.md, index.json and skill/SKILL.md from Knowledge/data")
    a = sub.add_parser("ack", help="re-hash a card's claims after re-reading their sources (exit 1 if a quote is gone)")
    a.add_argument("card")
    n = sub.add_parser("new", help="create an empty card file")
    n.add_argument("card")
    sub.add_parser("fmt", help="rewrite every card file in canonical key order")
    sp = sub.add_parser("split", help="split a card carrying several ideas into one card per idea, from a JSON "
                                      "spec (the narrowed parent first, then new candidate cards)")
    sp.add_argument("spec", type=Path)
    sp.add_argument("--dry-run", action="store_true", help="check the spec and print the report; write nothing")
    pr = sub.add_parser("promote", help="make candidate cards current after their re-audit passed (the strength "
                                        "their 'Proposed strength' sentence names)")
    pr.add_argument("cards", nargs="+")
    f = sub.add_parser("find", help="the guidance menu for a task, as JSON")
    f.add_argument("text")
    f.add_argument("--concerns", default="")
    f.add_argument("--limit", type=int, default=8)
    rv = sub.add_parser("retrieve", help="the v11 retrieval: the top cards for several queries, fused, as JSON")
    rv.add_argument("queries", nargs="+", help="1 to 12 queries: the task, one per risk, one imagined failure report")
    rv.add_argument("--scope", default="portable", choices=RETRIEVE_SCOPES)
    rv.add_argument("--top", type=int, default=RETRIEVE_TOP)
    rv.add_argument("--page", type=int, default=1)
    rv.add_argument("--embeddings", default="none", choices=("none", "openai"),
                    help="none (default): BM25 only. openai: add a dense ranking per query with "
                         "text-embedding-3-small; a paid call, refused unless EG_EMBEDDINGS=1, a key and the "
                         "company meter (hermes_ai_meter, installed) are all present (then the answer is BM25 "
                         "only and `dense` says why)")
    rv.add_argument("--embeddings-cache", default=None, metavar="DIR",
                    help="a folder outside this checkout to keep embedding vectors in, by content hash")
    rv.add_argument("--embeddings-timeout", type=float, default=DENSE_TIMEOUT, metavar="SECONDS",
                    help=f"the most one retrieve spends on its dense step (default {DENSE_TIMEOUT:g}); then BM25 only")
    bd = sub.add_parser("bundle", help="build the bundle a host serves (cards, serving code, release, the recorded "
                                       "check, every file hashed) into a new folder, or --verify one")
    bdx = bd.add_mutually_exclusive_group(required=True)
    bdx.add_argument("--out", type=Path, metavar="DIR", help="a new or empty folder outside the checkout")
    bdx.add_argument("--verify", type=Path, metavar="DIR", help="check a bundle's files against its manifest")
    cg = sub.add_parser("catalogue", help="one page of the catalogue (every current task card's id, title, when and "
                                          "summary; page 1 adds the basics and the gate-enforced cards), as JSON: "
                                          "the way an agent finds guidance; --section harness pages the harness "
                                          "manual instead")
    cg.add_argument("--page", type=int, default=1)
    cg.add_argument("--scope", default="portable", choices=RETRIEVE_SCOPES)
    cg.add_argument("--section", default="catalogue", choices=CATALOGUE_SECTIONS)
    h = sub.add_parser("hash", help="print the section hash for a claim at <path> <locator>")
    h.add_argument("path")
    h.add_argument("locator")
    s = sub.add_parser("install-skill", help="write SKILL.md, with this machine's runnable commands, into the skill folders")
    s.add_argument("--target", action="append", type=Path,
                   help="skill folder to write SKILL.md into (repeatable; default: the Claude Code and Codex user skill folders)")
    r = sub.add_parser("round", help="plan a card maintenance round: a work list, then a fixer and a re-auditor "
                                     "brief per slice (writes only into --out, never under Knowledge/)")
    r.add_argument("--since", default="none", metavar="none|REF|ROUND-FOLDER",
                   help="behaviour review of what changed since a git ref or a previous round's folder "
                        "(its sources-snapshot.json); none (default) compares nothing")
    r.add_argument("--slices", type=int, default=0, metavar="N",
                   help="number of slices (default 0: one per about 15 cards with work, at most 12)")
    r.add_argument("--out", type=Path, metavar="DIR",
                   help="a new folder for the round's files (default: a new folder under the temp directory)")
    r.add_argument("--keywords", default="", metavar="A,B",
                   help="more words for the behaviour review, matched as case-sensitive substrings of card text")
    kr = sub.add_parser("review", help="plan a keep review: every card, skill, Core page, MCP tool, command and hook "
                                       "with the evidence the repo holds, plus a drafter and a checker brief "
                                       "(writes only into --out, changes nothing)")
    kr.add_argument("--since", default="none", metavar="none|REVIEW-FOLDER",
                    help="the previous review's folder: unchanged items it judged are carried, not worked again")
    kr.add_argument("--model", default="", metavar="NAME",
                    help="the model the review judges for; a different model from the previous review works every item")
    kr.add_argument("--full", action="store_true", help="work every item, carry nothing")
    kr.add_argument("--out", type=Path, metavar="DIR",
                    help="a new folder for the review's files (default: a new folder under the temp directory)")
    args = ap.parse_args(argv)
    kb = Knowledge(repo) if repo is not None else Knowledge()
    try:
        return _run(kb, args)
    except RoundUsage as exc:
        print(f"FAIL {exc}")
        return 2
    except KnowledgeError as exc:
        print(f"FAIL {exc}")
        return 1


def _run(kb: Knowledge, args: argparse.Namespace) -> int:
    if args.cmd == "install-skill":
        for p in install_skill(kb, args.target or default_skill_targets()):
            print(f"wrote {p}")
        return 0
    if args.cmd == "check":
        report = check_report(kb, coverage=not args.no_coverage,
                              installed_skills=default_skill_targets() if args.installed_skills else None)
        problems = report["problems"]
        for p in problems:
            print(f"FAIL {p}")
        for w in report["warnings"]:
            print(f"WARN {w}")
        kinds = ", ".join(f"{len(report[k])} {k}" for k in PROBLEM_KINDS if report[k])
        if kinds or report["warnings"]:
            print(f"by kind: {kinds or 'no problems'}; {len(report['warnings'])} warnings")
        # The last line, exactly: tools/doctor.ps1 reads it as '^N cards, M problems' and
        # awbp/tests/run_all.py as '^N cards, M problems$'.
        print(f"{len(kb.cards())} cards, {len(problems)} problems")
        return 1 if problems else 0
    if args.cmd == "build":
        problems = build(kb)
        for p in problems:
            print(f"FAIL {p}")
        print("built" if not problems else "not built")
        return 1 if problems else 0
    if args.cmd == "ack":
        for line in ack(kb, args.card):
            print(line)
        return 0
    if args.cmd == "new":
        print(new_card(kb, args.card))
        return 0
    if args.cmd == "fmt":
        for p in sorted((kb.data / "cards").glob("*.json")):
            card = json.loads(p.read_text(encoding="utf-8"))
            p.write_text(fmt_card(card), encoding="utf-8", newline="\n")
        return 0
    if args.cmd == "hash":
        print(hash_for(kb, args.path, args.locator))
        return 0
    if args.cmd == "bundle":
        if args.verify is not None:
            problems = verify_bundle(args.verify)
            for p in problems:
                print(f"FAIL {p}")
            print("bundle ok" if not problems else f"bundle refused: {len(problems)} problems")
            return 1 if problems else 0
        m = build_bundle(kb, args.out)
        print(json.dumps({k: m[k] for k in ("knowledge_release", "commit", "dirty", "cards", "content_hash")},
                         indent=2))
        return 0
    if args.cmd == "catalogue":
        print(json.dumps(catalogue(kb, args.page, args.scope, section=args.section), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "split":
        try:
            spec = json.loads(args.spec.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise KnowledgeError(f"split: cannot read {args.spec}: {exc}")
        print(json.dumps(split_card(kb, spec, dry_run=args.dry_run), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "promote":
        for cid in promote(kb, args.cards):
            print(f"current {cid}")
        return 0
    if args.cmd == "find":
        res = find_guidance(kb, args.text, [x for x in args.concerns.split(",") if x], limit=args.limit)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "retrieve":
        provider = cache = None
        if args.embeddings == "openai":
            import eg_embeddings                     # awbp/ is on sys.path wherever knowledge.py runs
            try:
                cache = eg_embeddings.VectorCache(args.embeddings_cache)
            except ValueError as exc:
                raise KnowledgeError(str(exc))
            provider = eg_embeddings.OpenAIEmbeddings()
        try:
            print(json.dumps(retrieve(kb, args.queries, scope=args.scope, top=args.top, embeddings=provider,
                                      vector_cache=cache, dense_timeout=args.embeddings_timeout, page=args.page),
                             indent=2, ensure_ascii=False), flush=True)
        finally:
            if provider is not None:                 # a request still in flight finishes and is stored first
                finish_dense_workers()
        return 0
    if args.cmd == "round":
        return _run_round(kb, args)
    if args.cmd == "review":
        return _run_review(kb, args)
    return 2


def _run_review(kb: Knowledge, args: argparse.Namespace) -> int:
    import tempfile
    import time
    import keep_review
    if args.out:
        out = Path(args.out).resolve()
    else:
        base = Path(tempfile.gettempdir()) / "earned-green-keep-review" / time.strftime("%Y%m%d-%H%M%S")
        out, n = base, 1
        while out.exists():
            n += 1
            out = base.with_name(f"{base.name}-{n}")
    root = Path(kb.root).resolve()
    if out == root or root in out.parents:
        raise RoundUsage(f"--out {out.as_posix()} is inside Knowledge/; a review writes nothing there")
    if out.exists() and not out.is_dir():
        raise RoundUsage(f"--out {out.as_posix()} is a file")
    if (out / keep_review.INVENTORY).exists():
        raise RoundUsage(f"--out {out.as_posix()} already holds a review ({keep_review.INVENTORY}); give a new folder")
    plan = keep_review.review_plan(kb, since=args.since, model=args.model, full=args.full)
    written = keep_review.write_review(kb, plan, out)
    print(f"Keep review: {len(plan['items'])} items, {len(plan['work'])} to work, {len(plan['carried'])} carried"
          + (" (new model: every item)" if plan["model_changed"] else "") + ".")
    for k in ("summary", "inventory", "drafter", "checker"):
        print(f"{k:<10}{written[k]}")
    print(f"The next review takes --since {out}. Nothing else was written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
