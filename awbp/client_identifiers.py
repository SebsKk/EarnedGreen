#!/usr/bin/env python3
"""Client identifier check for Earned Green (synthesis item G3).

Production code must not hold client facts as literals: client names, client ids and slugs, client specific
domains and URLs, tenant ids, or branches per client such as `if client == "acme"`. Clients belong in
configuration or the database, so the same code works for every client ("everything that is likely to vary
between deploys" is config, Twelve-Factor, Setup/review-and-security-sources.md SRC-44).

Identity comes from data, never from names. The repository's client inventory (its registry file) is the
authority on which values are client facts; the check never guesses from a variable name whether a comparison is
about a client, and it never guesses from a folder name whether a file is configuration (owner rule 2026-10-05:
no closed hand written lists judging open content; RQ-001 G-001-03).

Each changed file is parsed with the parser for its language, so formatting cannot hide a finding:
  Python (.py, .pyi)                    the standard library tokenize and ast modules
  JavaScript and TypeScript (.js .jsx .mjs .cjs .ts .tsx .mts .cts)   the tokenizer secret_scan.lex_js (strings,
                                        template literals, comments, regular expression literals), shared with the
                                        secret scan's parsed contexts
  SQL (.sql)                            a tokenizer in this file (strings, comments)
  Svelte and Vue (.svelte, .vue)        the JavaScript tokenizer on the <script> blocks; the markup is searched as
                                        text for listed values (no branches, no comments read there)
That set is closed: it is the set of parsers this file has. A changed file in any other language or format is
never silently skipped: it is reported as not read, by file type, in the summary, the JSON and the gate.

Findings (only where the change adds or changes lines; a construct counts when its span touches a changed line):
  listed-client   a value from the inventory (name, id, slug, aliases, domains, URLs, tenant ids, identifiers), as
                  a whole word, case insensitive (- _ and space alike), in a string, a name or a comment. In a
                  comment or a docstring it only warns.
  client-branch   an inventory value as the literal operand of a comparison (== != === !== is), a membership test
                  (in, [..].includes(x), SQL IN), a mapping key or lookup, or a switch or match case, whatever the
                  variable is called and however the expression is wrapped over lines.
  uuid-literal    a UUID literal in a string in production code. Always a warning: it can be a schema id. Only the
                  nil and max UUIDs and the four RFC 4122 namespace ids are excepted (fixed by the RFC); any other
                  value needs an allow entry with a reason. No inference from how many distinct digits it has.

The client inventory is read, never kept by hand (owner decision 2026-10-06): the AI Space backend serves every
client and organisation name the company's databases hold (the Portal's ops.clients master list, webpage.organizations,
vextrum.clients, vextrum_v0.organizations) with generated short forms and its read time at GET /v0/space/clients
(staff only). This check fetches it with a staff bearer token (EG_AI_SPACE_TOKEN; in CI the repository secret of
that name) from the AI Space address (AI_SPACE_API_URL, else the AI Space agent client's AI_SPACE_URL or saved sign
in), uses every short form, and keeps a dated cache outside the repository (~/.earned-green/cache, or
EG_CLIENT_INVENTORY_CACHE) with its source and read time, refused when older than 24 hours
(EG_CLIENT_INVENTORY_MAX_AGE_HOURS, --inventory-max-age-hours). A one word name shorter than 8 characters and a
form shorter than 4 are not checked (a stated rule, no word list; both counted). The run says, every time:
  checked       the inventory was read (or a fresh cache), every source answered
  incomplete    a source failed at the AI Space (named with its reason): names held only there are not checked
  NOT CHECKED   no token or address (a standing note), unreachable, refused, a malformed answer, or only a stale
                cache: listed client and client branch findings were not looked for. The verdict is then NOT
                CHECKED (or INCOMPLETE), never PASS; it never fails the exit code by itself (D6).
The registry file keeps only this repository's own facts: enforcement, allow entries and exclude_paths, each with
its reason. A registry that still lists clients (with source, exported, max_age_days) is deprecated and told so on
every run; its values are still checked until they are removed.

Left out, by declared policy only: test, fixture, seed and mock files and vendored folders (the shared rules of
secret_scan.py), Earned Green's own folders (.earned-green, .agentic, .eg), and the registry's exclude_paths, each
of which needs a reason ({"path": "<glob>", "reason": "<why>"}; a bare glob excludes nothing).

Enforcement (owner rule D6): the installed pre-push hook forces --mode warn, even when registry enforcement
is block. CLI and CI findings warn by default; registry enforcement block or --mode block makes listed-client
and client-branch findings block there. Inside an awbp task the pre-submit gate blocks on both whatever the mode.

A finding can carry its own reason: the marker `eg-allow-client: <why>` inside a real comment of that language
(# for Python, // and /* */ for JavaScript and TypeScript, -- and /* */ for SQL) on a line of the finding. A marker
inside a string is text, not an exemption (RQ-001 G-001-01). The registry's "allow" list takes {"path": "<glob>",
"value": "<text matched, optional>", "line_pattern": "<regex the line must match, optional>", "reason": "<why>"};
an entry without a reason allows nothing.

    python -B awbp/client_identifiers.py --diff <base> [--head <rev>]   what the commits after <base> change
    python -B awbp/client_identifiers.py --staged                       what is staged for the next commit
    python -B awbp/client_identifiers.py --pre-push                     a git pre-push hook: refs on stdin
    python -B awbp/client_identifiers.py --files [PATH ...]             whole files (no PATH: every file git lists)

    options: --root DIR (default: the git top level of the current folder)
             --registry FILE (default: the first registry found, see registry_candidates)
             --mode warn|block (default: the registry's "enforcement", else warn)   --json
             --offline (the cached inventory only)   --refresh-inventory   --inventory-max-age-hours HOURS

Exit 0: nothing blocks (warnings are printed). Exit 1: a blocking finding, or a broken registry in block mode.
Exit 2: the check could not run (git failed). Standard library only; it imports secret_scan. The staff token is
never printed, logged, cached or sent anywhere but the AI Space address over https (plain http only to this
machine), and a redirect is refused.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import datetime as _dt
import difflib
import fnmatch
import io
import json
import os
import re
import sys
import tokenize
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Iterable
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import secret_scan  # noqa: E402  (git, diffs, test data paths and the registry paths: one implementation)

DEFAULT_REGISTRY = ".earned-green/client-registry.json"
PERSONAL_DATA_CONFIG = secret_scan.REPO_CONFIG
MODES = ("warn", "block")                       # our schema
# The parsers this file has (closed: our own support set). Any other changed file is reported as not read.
PARSERS = {".py": "python", ".pyi": "python", ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js",
           ".tsx": "js", ".mts": "js", ".cts": "js", ".sql": "sql", ".svelte": "markup", ".vue": "markup"}
OWN_FOLDERS = frozenset({".earned-green", ".agentic", ".eg"})   # Earned Green's own folders (closed: ours)
# Fixed by RFC 4122 / RFC 9562 (closed): the nil and max UUIDs and the four namespace ids.
RFC_UUIDS = frozenset({
    "00000000-0000-0000-0000-000000000000", "ffffffff-ffff-ffff-ffff-ffffffffffff",
    "6ba7b810-9dad-11d1-80b4-00c04fd430c8", "6ba7b811-9dad-11d1-80b4-00c04fd430c8",
    "6ba7b812-9dad-11d1-80b4-00c04fd430c8", "6ba7b814-9dad-11d1-80b4-00c04fd430c8"})
MIN_IDENTIFIER = 4                  # shorter registry identifiers are not checked: they match ordinary words
DEFAULT_MAX_AGE_DAYS = 90           # an inventory exported longer ago than this is reported stale
# The registry's own schema (closed: ours).
REGISTRY_KEYS = frozenset({"schema_version", "about", "how_to", "enforcement", "clients", "allow", "exclude_paths",
                           "ignore_values", "source", "exported", "max_age_days"})
CLIENT_SCALAR_KEYS = ("id", "name", "slug")
CLIENT_LIST_KEYS = ("aliases", "domains", "urls", "tenant_ids", "identifiers")
CLIENT_KEYS = frozenset(CLIENT_SCALAR_KEYS + CLIENT_LIST_KEYS + ("note",))
ALLOW_MARK = re.compile(r"eg-allow-client\s*:\s*(.*)$", re.I | re.S)
_UUID = re.compile(r"(?<![0-9A-Fa-f-])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}"
                   r"(?![0-9A-Fa-f-])")
WHY_LISTED = ("client facts belong in configuration or the database, so the code works for every client: read it "
              "from configuration, or make the difference a configured property any client can carry")
WHY_BRANCH = ("a branch on one client's value is special casing: make the difference a configured property (a "
              "feature switch, a threshold, a mapping) with a default for clients that do not set it")
WHY_UUID = ("a hard coded UUID in production code is often a tenant, client or record id: if it is one, read it from "
            "configuration or the database; if it is a fixed schema or namespace id, allow it with a reason")
RULE = ("only what a change adds, only production code, parsed by language; a value from the repository's client "
        "inventory is a finding (a client-branch when it is the operand of a comparison, membership test, mapping "
        "key or case), a UUID literal warns; files with no parser are reported as not read; on the command line "
        "and in CI findings warn unless the registry sets enforcement block, and the installed pre-push hook always "
        "warns (it runs the check with --mode warn); inside an awbp task the gate blocks on listed "
        "values and branches; the client inventory is read from the AI Space (GET /v0/space/clients), and when it "
        "cannot be read the listed detectors are NOT CHECKED, never PASS")


class CheckError(RuntimeError):
    """The check could not run (git failed)."""


# ── the registry (the client inventory) ──────────────────────────────────────────────

@dataclass
class Identifier:
    text: str
    where: str                      # e.g. clients[0].slug
    pattern: "re.Pattern[str]"


@dataclass
class Registry:
    path: str | None = None
    mode: str = "warn"
    identifiers: list[Identifier] = field(default_factory=list)
    allow: list[tuple[str, str, str, Any]] = field(default_factory=list)  # (path glob, value, reason, line regex)
    exclude_paths: tuple[tuple[str, str], ...] = ()                      # (glob, reason)
    source: str = ""
    exported: _dt.date | None = None
    max_age_days: int = DEFAULT_MAX_AGE_DAYS
    problems: list[str] = field(default_factory=list)
    too_short: int = 0
    legacy_names: int = 0           # client values the registry itself lists (deprecated: the inventory owns them)
    inventory: "Inventory | None" = None   # the client inventory read from the AI Space, when attached
    _combined: Any = None

    def finder(self) -> "re.Pattern[str] | None":
        """One pattern for every identifier, longest first, so a longer name wins over a shorter one inside it."""
        if self._combined is None and self.identifiers:
            bodies = sorted({i.pattern.pattern for i in self.identifiers}, key=len, reverse=True)
            self._combined = re.compile("|".join(f"(?:{b})" for b in bodies), re.I)
        return self._combined

    def which(self, text: str) -> Identifier | None:
        for ident in self.identifiers:
            if ident.pattern.fullmatch(text):
                return ident
        return None


def _identifier_pattern(text: str) -> "re.Pattern[str]":
    parts = [re.escape(p) for p in re.split(r"[-_\s]+", text.strip()) if p]
    body = r"[-_\s]?".join(parts)
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I)


def _scalar(value: Any) -> str | None:
    """A registry value as text: a string, or a whole number (tenant ids are often numbers); None otherwise."""
    if isinstance(value, str):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return None


def registry_candidates(root: Path) -> tuple[list[str], str | None]:
    """(registry paths to try in order, a problem). The file .agentic/personal-data.json names in client_registry
    comes first, then .earned-green/client-registry.json, then the personal data scan's default paths."""
    named: list[str] = []
    problem = None
    config = Path(root) / PERSONAL_DATA_CONFIG
    if config.is_file():
        try:
            data = json.loads(config.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("client_registry"), str):
                named.append(data["client_registry"])
        except (OSError, ValueError) as error:
            problem = f"{PERSONAL_DATA_CONFIG} is unreadable ({type(error).__name__}); its client_registry is ignored"
    try:
        defaults = list(secret_scan.load_patterns().registry_paths)
    except secret_scan.PatternsError:
        defaults = [".agentic/client-registry.json"]
    ordered: list[str] = []
    for item in [*named, DEFAULT_REGISTRY, *defaults]:
        if item not in ordered:
            ordered.append(item)
    return ordered, problem


def _parse_clients(clients: Any, label: str, problems: list[str]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    if not isinstance(clients, list):
        problems.append(f"{label}: clients must be a list, not {type(clients).__name__}; no client identifiers were "
                        "checked")
        return rows
    for index, row in enumerate(clients):
        if _scalar(row) is not None:
            rows.append((_scalar(row) or "", f"clients[{index}]"))
            continue
        if not isinstance(row, dict):
            problems.append(f"{label}: clients[{index}] must be a string or an object, not {type(row).__name__}; "
                            "it is not read")
            continue
        for key, value in row.items():
            where = f"clients[{index}].{key}"
            if key not in CLIENT_KEYS:
                problems.append(f"{label}: {where} is not a key this check reads ({', '.join(sorted(CLIENT_KEYS))})")
                continue
            if key == "note":
                continue
            if key in CLIENT_SCALAR_KEYS:
                text = _scalar(value)
                if text is None:
                    problems.append(f"{label}: {where} must be a string, not {type(value).__name__}; it is not read")
                else:
                    rows.append((text, where))
                continue
            values = [value] if _scalar(value) is not None else value
            if not isinstance(values, list):
                problems.append(f"{label}: {where} must be a list of strings, not {type(value).__name__}; it is not "
                                "read")
                continue
            for n, item in enumerate(values):
                text = _scalar(item)
                if text is None:
                    problems.append(f"{label}: {where}[{n}] must be a string, not {type(item).__name__}; it is not "
                                    "read")
                else:
                    rows.append((text, where))
    return rows


def _parse_allow(entries: Any, label: str, registry: Registry) -> None:
    if not isinstance(entries, list):
        registry.problems.append(f"{label}: allow must be a list of entries, not {type(entries).__name__}; it allows "
                                 "nothing")
        return
    for index, entry in enumerate(entries):
        if not (isinstance(entry, dict) and isinstance(entry.get("path"), str) and entry["path"].strip()):
            registry.problems.append(f"{label}: allow[{index}] needs a path glob; it allows nothing")
            continue
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            registry.problems.append(f"{label}: allow[{index}] ({entry['path']}) gives no reason, so it allows "
                                     "nothing: say why the literal belongs in that code")
            continue
        value = entry.get("value", "")
        if value is None:
            value = ""
        if _scalar(value) is None:
            registry.problems.append(f"{label}: allow[{index}] value must be a string, not {type(value).__name__}; "
                                     "it allows nothing")
            continue
        line_pattern = None
        raw_pattern = entry.get("line_pattern")
        if raw_pattern not in (None, ""):
            if not isinstance(raw_pattern, str):
                registry.problems.append(f"{label}: allow[{index}] line_pattern must be a string regex, not "
                                         f"{type(raw_pattern).__name__}; it allows nothing")
                continue
            try:
                line_pattern = re.compile(raw_pattern)
            except re.error as error:
                registry.problems.append(f"{label}: allow[{index}] line_pattern does not compile ({error}); it "
                                         "allows nothing")
                continue
        registry.allow.append((entry["path"].replace("\\", "/"), _scalar(value) or "", reason.strip(), line_pattern))


def _parse_excludes(entries: Any, label: str, registry: Registry) -> None:
    if not isinstance(entries, list):
        registry.problems.append(f"{label}: exclude_paths must be a list of {{path, reason}} entries, not "
                                 f"{type(entries).__name__}; it excludes nothing")
        return
    kept: list[tuple[str, str]] = []
    for index, entry in enumerate(entries):
        if isinstance(entry, str):
            registry.problems.append(f"{label}: exclude_paths[{index}] ({entry}) gives no reason, so it excludes "
                                     'nothing: write {"path": "<glob>", "reason": "<who owns these files and why '
                                     'they are not production code>"}')
            continue
        if not (isinstance(entry, dict) and isinstance(entry.get("path"), str) and entry["path"].strip()):
            registry.problems.append(f"{label}: exclude_paths[{index}] needs a path glob; it excludes nothing")
            continue
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            registry.problems.append(f"{label}: exclude_paths[{index}] ({entry['path']}) gives no reason, so it "
                                     "excludes nothing")
            continue
        kept.append((entry["path"].replace("\\", "/"), reason.strip()))
    registry.exclude_paths = tuple(kept)


def parse_registry(text: str, label: str) -> Registry:
    """A registry from its text: a JSON object {enforcement, clients, allow, exclude_paths, source, exported,
    max_age_days}, a JSON list of names, or a text file with one identifier a line (# starts a comment). Every
    field is validated: a wrong type is a named problem, never an exception (RQ-001 G-001-07)."""
    registry = Registry(path=label)
    if not label.lower().endswith(".json"):
        rows: list[tuple[str, str]] = [(line.strip(), f"line {n}") for n, line in enumerate(text.splitlines(), 1)
                                       if line.strip() and not line.lstrip().startswith("#")]
    else:
        try:
            data = json.loads(text) if text.strip() else {}
        except ValueError as error:
            registry.problems.append(f"{label} is not valid JSON ({error}); no client identifiers were checked")
            return registry
        if isinstance(data, list):
            rows = _parse_clients(data, label, registry.problems)
        elif not isinstance(data, dict):
            registry.problems.append(f"{label} must be a JSON object or a list of names, not {type(data).__name__}; "
                                     "no client identifiers were checked")
            return registry
        else:
            for key in data:
                if key not in REGISTRY_KEYS:
                    registry.problems.append(f"{label}: {key} is not a key this check reads "
                                             f"({', '.join(sorted(REGISTRY_KEYS))})")
            rows = _parse_clients(data.get("clients", []), label, registry.problems)
            mode = data.get("enforcement", "warn")
            if not isinstance(mode, str) or mode not in MODES:
                registry.problems.append(f"{label}: enforcement must be warn or block, not {mode!r}; warn is used")
                mode = "warn"
            registry.mode = mode
            if "allow" in data and data["allow"] is not None:
                _parse_allow(data["allow"], label, registry)
            if "exclude_paths" in data and data["exclude_paths"] is not None:
                _parse_excludes(data["exclude_paths"], label, registry)
            if data.get("ignore_values") not in (None, []):
                registry.problems.append(f"{label}: ignore_values is no longer read: the check judges only values in "
                                         "the client inventory, so no sentinel list is needed; remove it")
            source = data.get("source", "")
            if source is None:
                source = ""
            if not isinstance(source, str):
                registry.problems.append(f"{label}: source must be a string (where the clients came from), not "
                                         f"{type(source).__name__}")
            else:
                registry.source = source.strip()
            exported = data.get("exported", "")
            if exported not in (None, ""):
                try:
                    registry.exported = _dt.date.fromisoformat(exported) if isinstance(exported, str) else None
                except ValueError:
                    registry.exported = None
                if registry.exported is None:
                    registry.problems.append(f"{label}: exported must be a date YYYY-MM-DD, not {exported!r}")
            age = data.get("max_age_days", DEFAULT_MAX_AGE_DAYS)
            if isinstance(age, int) and not isinstance(age, bool) and age > 0:
                registry.max_age_days = age
            elif age is not None:
                registry.problems.append(f"{label}: max_age_days must be a whole number of days above 0, not {age!r}; "
                                         f"{DEFAULT_MAX_AGE_DAYS} is used")
    registry.legacy_names = len(rows)
    seen: set[str] = set()
    for text_value, where in rows:
        value = text_value.strip()
        if value.lower().startswith(("http://", "https://")):
            value = re.sub(r"^https?://", "", value, flags=re.I).rstrip("/")
        if len(value) < MIN_IDENTIFIER:
            registry.too_short += 1
            continue
        if value.lower() in seen:
            continue
        seen.add(value.lower())
        registry.identifiers.append(Identifier(value, where, _identifier_pattern(value)))
    return registry


def load_registry(root: Path, path: str | Path | None = None) -> Registry:
    """The repository's registry: `path`, else the first candidate present. None present is an empty registry
    (the UUID detector still runs, and the run says no inventory was found)."""
    root = Path(root)
    problem = None
    if path is not None:
        candidates = [str(path)]
    else:
        candidates, problem = registry_candidates(root)
    for candidate in candidates:
        target = Path(candidate) if Path(candidate).is_absolute() else root / candidate
        if target.is_file():
            try:
                text = target.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError) as error:
                registry = Registry(path=candidate, problems=[f"{candidate} is unreadable ({error})"])
            else:
                registry = parse_registry(text, candidate.replace("\\", "/"))
            if problem:
                registry.problems.insert(0, problem)
            return registry
        if path is not None:
            return Registry(problems=[f"registry {candidate} does not exist; no client identifiers were checked"])
    return Registry(problems=[problem] if problem else [])


def inventory_states(registry: Registry, today: _dt.date | None = None) -> list[str]:
    """What the run must say about the inventory itself: missing, empty, without provenance, or stale.

    With the AI Space inventory attached (attach_inventory): not checked (unless that is the standing state of no
    token, a note: inventory_notes), incomplete (a source failed), and a deprecation note for a registry that
    still lists client values."""
    inventory = registry.inventory
    if inventory is not None:
        states: list[str] = []
        if inventory.state == NOT_CHECKED and not inventory.standing:
            states.append(_not_checked_text(registry))
        elif inventory.state == INCOMPLETE:
            states.append(f"client inventory incomplete: {inventory.reason}; names held only there were not checked")
        if registry.legacy_names:
            states.append(f"{registry.path} lists {registry.legacy_names} client values (clients). Deprecated: the "
                          f"client inventory now comes from the AI Space ({INVENTORY_PATH}), so nobody keeps a copy "
                          "by hand; they are still checked for now. Remove clients, source, exported and "
                          "max_age_days from it; keep only enforcement, allow and exclude_paths")
        return states
    today = today or _dt.date.today()
    if registry.path is None:
        return [f"no client registry found ({DEFAULT_REGISTRY}): no listed client or client branch can be found, "
                "only UUID literals were checked"]
    if not registry.identifiers:
        return [f"the client inventory in {registry.path} is empty: no listed client or client branch can be found "
                f"until its clients are listed{' (source: ' + registry.source + ')' if registry.source else ''}"]
    states: list[str] = []
    if not registry.source or registry.exported is None:
        states.append(f"the client inventory in {registry.path} does not say where its clients came from (source) and "
                      "when (exported, YYYY-MM-DD), so nobody can tell whether it is complete")
    elif (today - registry.exported).days > registry.max_age_days:
        states.append(f"the client inventory in {registry.path} is stale: exported {registry.exported.isoformat()}, "
                      f"{(today - registry.exported).days} days ago, past max_age_days {registry.max_age_days}; "
                      f"refresh it from {registry.source}")
    return states


# ── the client inventory: read from the AI Space, never kept by hand ─────────────────
#
# Owner decision 2026-10-06: the client list is a fact the company's databases own (the Portal's ops.clients, the
# master list, plus webpage.organizations, vextrum.clients and vextrum_v0.organizations). The AI Space backend reads
# them and serves them, with generated short forms and its read time, at GET /v0/space/clients (staff only). This
# check reads that answer; it keeps no list of its own. Every value here is ours (a decision of this file), owned
# elsewhere and read from its source (the inventory, the AI Space address), or a dated cache refused when stale.

INVENTORY_PATH = "/v0/space/clients"     # the AI Space route (ArtificialIntelligence backend/app/routes/space.py)
TOKEN_ENV = "EG_AI_SPACE_TOKEN"          # a Hermes staff bearer token for the AI Space; never printed or stored
API_URL_ENV = "AI_SPACE_API_URL"         # the AI Space backend address, scheme and host (CI sets it)
MCP_URL_ENV = "AI_SPACE_URL"             # the AI Space agent client's own setting (its MCP address); its origin
CACHE_ENV = "EG_CLIENT_INVENTORY_CACHE"  # where the dated cache lives (default ~/.earned-green/cache/...)
MAX_AGE_ENV = "EG_CLIENT_INVENTORY_MAX_AGE_HOURS"
OFFLINE_ENV = "EG_OFFLINE"               # set (not 0): never fetch, the cache only (as dependency_names.py)
DEFAULT_INVENTORY_MAX_AGE_HOURS = 24     # ours: a cached inventory older than this is refused
INVENTORY_TIMEOUT = 25.0                 # the endpoint reads its four sources in parallel, 10 seconds each
# Ours, a stated rule (no word list): a client name of one word (letters and digits between separators) shorter
# than this many characters is not checked, because such names are ordinary words; every form shorter than
# MIN_IDENTIFIER characters is not checked either. Both counts are reported on every run.
ONE_WORD_MIN_LENGTH = 8
CHECKED, INCOMPLETE, NOT_CHECKED = "checked", "incomplete", "not checked"
CACHE_SCHEMA = 1
_NAME_WORD = re.compile(r"[^\W_]+")      # the word rule the endpoint's short_forms uses (letters and digits)
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})   # plain http is allowed only to this machine


class InventoryError(RuntimeError):
    """The inventory could not be read; the message is safe to print (it never carries the token)."""


@dataclass
class Inventory:
    state: str                                   # checked, incomplete or not checked
    reason: str = ""                             # why not checked or incomplete
    standing: bool = False                       # not checked because nothing is configured: a note, not a warning
    source: str = ""                             # the endpoint read (or the cache's recorded source)
    exported: str = ""                           # the AI Space's own read time (the answer's exported)
    read_at: str = ""                            # when Earned Green read the answer (UTC)
    from_cache: bool = False
    cache_path: str = ""
    master_source: str = ""
    sources_answered: list[str] = field(default_factory=list)
    sources_failed: list[dict[str, Any]] = field(default_factory=list)
    clients: list[dict[str, Any]] = field(default_factory=list)
    names_filtered: int = 0                      # one word names under ONE_WORD_MIN_LENGTH, not checked
    forms_too_short: int = 0                     # forms under MIN_IDENTIFIER, not checked
    notes: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        """What a report says about the inventory: never a client name, never the token."""
        return {"state": self.state, "reason": self.reason, "source": self.source, "exported": self.exported,
                "read_at": self.read_at, "from_cache": self.from_cache, "cache": self.cache_path,
                "master_source": self.master_source, "sources_answered": self.sources_answered,
                "sources_failed": self.sources_failed, "clients": len(self.clients),
                "names_not_checked_one_word": self.names_filtered, "forms_too_short": self.forms_too_short,
                "rule": (f"names from {INVENTORY_PATH}, every short form the AI Space generated; a one word name "
                         f"shorter than {ONE_WORD_MIN_LENGTH} characters and a form shorter than {MIN_IDENTIFIER} "
                         "are not checked"), "notes": self.notes}


def _now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def _stamp(moment: _dt.datetime) -> str:
    return moment.astimezone(_dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_stamp(value: Any) -> _dt.datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        moment = _dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=_dt.timezone.utc)


def _origin(url: str) -> str | None:
    """scheme://host[:port] of an http(s) address, or None."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}".rstrip("/")


def _agent_sign_in(home: Path) -> dict[str, Any] | None:
    """The AI Space agent client's saved sign in (ArtificialIntelligence scripts/agents/ai_space.py, stored in
    ~/.hermes/ai-space/credentials.json), or None. Read only: this check never renews or rewrites it."""
    try:
        data = json.loads((home / ".hermes" / "ai-space" / "credentials.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def ai_space_base(env: dict[str, str], home: Path) -> tuple[str | None, str]:
    """(the AI Space backend origin, where it came from): AI_SPACE_API_URL, else the agent client's AI_SPACE_URL,
    else the address of the agent client's saved sign in. None when nothing names it (no address is typed here)."""
    for name in (API_URL_ENV, MCP_URL_ENV):
        value = (env.get(name) or "").strip()
        if value:
            origin = _origin(value)
            return (origin, name) if origin else (None, f"{name} is not an http(s) address")
    saved = _agent_sign_in(home)
    if saved and isinstance(saved.get("url"), str) and _origin(saved["url"]):
        return _origin(saved["url"]), "the AI Space agent sign in"
    return None, ""


def staff_token(env: dict[str, str], home: Path, base: str | None, now: _dt.datetime) -> tuple[str | None, str]:
    """(a bearer token, its label): EG_AI_SPACE_TOKEN, else the agent client's access token when its sign in is for
    the same AI Space and not expired. The label never contains the token."""
    value = (env.get(TOKEN_ENV) or "").strip()
    if value:
        return value, TOKEN_ENV
    saved = _agent_sign_in(home)
    if (saved and base and isinstance(saved.get("access_token"), str) and saved["access_token"]
            and _origin(str(saved.get("url", ""))) == base
            and isinstance(saved.get("expires_at"), (int, float)) and saved["expires_at"] - 60 > now.timestamp()):
        return saved["access_token"], "the AI Space agent sign in"
    return None, ""


def cache_file(env: dict[str, str], home: Path) -> Path:
    value = (env.get(CACHE_ENV) or "").strip()
    return Path(value) if value else home / ".earned-green" / "cache" / "client-inventory.json"


def validate_inventory(data: Any) -> list[str]:
    """Why `data` is not the inventory document GET /v0/space/clients answers (empty when it is)."""
    if not isinstance(data, dict):
        return [f"the answer is a {type(data).__name__}, not an object"]
    problems = []
    if not isinstance(data.get("clients"), list):
        problems.append("clients is not a list")
    else:
        for index, row in enumerate(data["clients"]):
            if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                problems.append(f"clients[{index}] has no name")
                break
            forms = row.get("short_forms", [])
            if not isinstance(forms, list) or not all(isinstance(f, str) for f in forms):
                problems.append(f"clients[{index}].short_forms is not a list of strings")
                break
    if _parse_stamp(data.get("exported")) is None:
        problems.append("exported is not a date and time")
    failed = data.get("sources_failed", [])
    if not isinstance(failed, list) or not all(isinstance(f, dict) for f in failed):
        problems.append("sources_failed is not a list of objects")
    return problems


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is refused, so the bearer token never follows it to another address."""

    def redirect_request(self, *args, **kwargs):     # noqa: D401
        return None


def _open(request: Any, timeout: float) -> tuple[int, bytes]:
    """(HTTP status, body). Tests replace this (no network in the suite)."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as answer:
            return answer.status, answer.read(20_000_000)
    except urllib.error.HTTPError as error:
        return error.code, b""


def fetch_inventory(base: str, token: str, timeout: float = INVENTORY_TIMEOUT) -> dict[str, Any]:
    """The inventory document from `base` + /v0/space/clients. InventoryError says why not, never with the token."""
    host = urlsplit(base).hostname or ""
    if not base.startswith("https://") and host not in _LOCAL_HOSTS:
        raise InventoryError(f"{base} is not https, and the staff token is never sent over plain http")
    request = urllib.request.Request(base + INVENTORY_PATH, method="GET", headers={
        "Authorization": "Bearer " + token, "Accept": "application/json", "User-Agent": "earned-green-client-ids"})
    try:
        status, body = _open(request, timeout)
    except (TimeoutError, OSError, urllib.error.URLError) as error:
        reason = getattr(error, "reason", error)
        if isinstance(reason, TimeoutError) or isinstance(error, TimeoutError):
            raise InventoryError(f"{base} did not answer within {timeout:g} seconds") from None
        raise InventoryError(f"{base} is unreachable ({type(reason).__name__})") from None
    if status != 200:
        hint = {401: "the token was refused (the endpoint takes a Hermes staff bearer token)",
                403: "the token is not a Hermes staff token", 404: "this AI Space has no client inventory route"}
        raise InventoryError(f"{base}{INVENTORY_PATH} answered HTTP {status}"
                             + (f": {hint[status]}" if status in hint else ""))
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InventoryError(f"{base}{INVENTORY_PATH} did not answer JSON") from None
    problems = validate_inventory(data)
    if problems:
        raise InventoryError(f"{base}{INVENTORY_PATH} did not answer the client inventory ({'; '.join(problems)})")
    return data


def _read_cache(path: Path) -> tuple[dict[str, Any] | None, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError) as error:
        return None, f"the cache {path} is unreadable ({type(error).__name__})"
    if (not isinstance(data, dict) or data.get("schema_version") != CACHE_SCHEMA
            or _parse_stamp(data.get("read_at")) is None or validate_inventory(data.get("response"))):
        return None, f"the cache {path} is not a client inventory cache this check wrote"
    return data, ""


def _write_cache(path: Path, source: str, read_at: str, response: dict[str, Any]) -> str:
    """Write the dated cache (readable by this user only where the system allows); '' or why it was not written."""
    payload = {"schema_version": CACHE_SCHEMA,
               "about": ("Earned Green client identifier check: the AI Space client inventory as read at read_at from "
                         "source. Refused when older than the check's stated maximum age. Holds client names: keep it "
                         "out of every repository."),
               "source": source, "read_at": read_at, "response": response}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            json.dump(payload, file, ensure_ascii=False)
        os.replace(temporary, path)
    except OSError as error:
        return f"the cache {path} could not be written ({type(error).__name__})"
    return ""


def _age_hours(data: dict[str, Any], now: _dt.datetime) -> float:
    """Hours since the inventory's own read time (the answer's exported), else since Earned Green read it."""
    moment = _parse_stamp(data["response"].get("exported")) or _parse_stamp(data.get("read_at"))
    return (now - moment).total_seconds() / 3600 if moment else float("inf")


def _from_document(data: dict[str, Any], source: str, read_at: str, from_cache: bool, path: Path) -> Inventory:
    failed = [f for f in data.get("sources_failed", []) if isinstance(f, dict)]
    inventory = Inventory(state=INCOMPLETE if failed else CHECKED, source=source, exported=str(data["exported"]),
                          read_at=read_at, from_cache=from_cache, cache_path=str(path),
                          master_source=str(data.get("master_source") or ""),
                          sources_answered=[str(s) for s in data.get("sources_answered", []) if isinstance(s, str)],
                          sources_failed=[{"source": str(f.get("source", "")), "reason": str(f.get("reason", ""))}
                                          for f in failed],
                          clients=[row for row in data["clients"] if isinstance(row, dict)])
    if failed:
        inventory.reason = "sources failed at the AI Space: " + "; ".join(
            f"{f['source']} ({f['reason']})" for f in inventory.sources_failed)
    if not inventory.clients and not failed:
        inventory.state, inventory.reason = INCOMPLETE, f"{source} answered no clients at all"
    return inventory


def load_inventory(*, refresh: bool = False, offline: bool | None = None, max_age_hours: float | None = None,
                   env: dict[str, str] | None = None, home: Path | None = None,
                   now: _dt.datetime | None = None) -> Inventory:
    """The client inventory: the dated cache while it is younger than the maximum age (unless `refresh`), else a
    fresh read of GET /v0/space/clients with a staff token (then cached). Anything else is NOT CHECKED with the
    reason: no token or no address (standing, a note), unreachable, refused, a malformed answer, or a cache past
    its age (refused, never used). A failed source at the AI Space makes it incomplete. Never raises."""
    env = dict(os.environ) if env is None else env
    home = Path(home) if home is not None else Path.home()
    now = now or _now()
    if offline is None:
        offline = (env.get(OFFLINE_ENV) or "").strip() not in ("", "0")
    if max_age_hours is None:
        raw = (env.get(MAX_AGE_ENV) or "").strip()
        try:
            max_age_hours = float(raw) if raw else DEFAULT_INVENTORY_MAX_AGE_HOURS
        except ValueError:
            max_age_hours = DEFAULT_INVENTORY_MAX_AGE_HOURS
        if not max_age_hours > 0:
            max_age_hours = DEFAULT_INVENTORY_MAX_AGE_HOURS
    path = cache_file(env, home)
    base, base_from = ai_space_base(env, home)
    source = base + INVENTORY_PATH if base else ""
    cached, cache_problem = _read_cache(path)
    notes = [cache_problem] if cache_problem else []
    stale = ""
    if cached is not None and (not source or cached.get("source") == source):
        age = _age_hours(cached, now)
        if age < -1:
            stale = f"the cache {path} is dated in the future ({cached['read_at']}), so it is refused"
        elif age > max_age_hours:
            stale = (f"the cached inventory (read {cached['read_at']} from {cached.get('source')}) is {age:.0f} hours "
                     f"old, past the maximum age of {max_age_hours:g} hours, so it is refused")
        elif not refresh:
            inventory = _from_document(cached["response"], str(cached.get("source", "")), cached["read_at"], True, path)
            inventory.notes = notes
            return inventory

    def not_checked(reason: str, standing: bool = False) -> Inventory:
        return Inventory(state=NOT_CHECKED, reason="; ".join(filter(None, [reason, stale])), standing=standing,
                         source=source, cache_path=str(path), notes=notes)

    if offline:
        return not_checked(f"offline ({OFFLINE_ENV}), and there is no fresh cached inventory", standing=not stale)
    if not base:
        why = base_from or (f"no AI Space address: set {API_URL_ENV} (or {MCP_URL_ENV}, the AI Space agent client's "
                            "setting), or sign in with the AI Space agent client")
        return not_checked(why, standing=not stale and not base_from)
    token, token_from = staff_token(env, home, base, now)
    if not token:
        return not_checked(f"no AI Space staff token: set {TOKEN_ENV} (in CI, the repository secret {TOKEN_ENV})",
                           standing=not stale)
    try:
        data = fetch_inventory(base, token)
    except InventoryError as error:
        refused_agent = token_from != TOKEN_ENV and "HTTP 401" in str(error)
        if refused_agent:
            return not_checked(f"{error}; the AI Space agent sign in is not accepted by {INVENTORY_PATH} (it takes a "
                               f"staff login token): set {TOKEN_ENV}", standing=not stale)
        return not_checked(str(error))
    read_at = _stamp(now)
    problem = _write_cache(path, source, read_at, data)
    inventory = _from_document(data, source, read_at, False, path)
    inventory.notes = notes + ([problem] if problem else [])
    return inventory


def inventory_identifiers(inventory: Inventory) -> list[Identifier]:
    """Identifiers from the inventory by the stated rule: every short form the AI Space generated (the name itself
    when it sent none), except one word names under ONE_WORD_MIN_LENGTH characters and forms under MIN_IDENTIFIER.
    Counts what it left out on `inventory`."""
    out: list[Identifier] = []
    inventory.names_filtered = inventory.forms_too_short = 0
    for row in inventory.clients:
        name = " ".join(str(row.get("name", "")).split())
        if not name:
            continue
        if len(_NAME_WORD.findall(name)) <= 1 and len(name) < ONE_WORD_MIN_LENGTH:
            inventory.names_filtered += 1
            continue
        forms = [f for f in row.get("short_forms") or [] if isinstance(f, str) and f.strip()] or [name]
        where = f"the client inventory ({row.get('source') or 'AI Space'} id {row.get('id', '?')})"
        for form in forms:
            if len(form.strip()) < MIN_IDENTIFIER:
                inventory.forms_too_short += 1
                continue
            out.append(Identifier(form.strip(), where, _identifier_pattern(form)))
    return out


def attach_inventory(registry: Registry, inventory: Inventory) -> Registry:
    """The registry with the inventory's identifiers added (the registry's own deprecated names stay, a value is
    kept once). The registry keeps only allow entries, exclude_paths and enforcement as its own facts."""
    registry.inventory = inventory
    seen = {i.text.lower() for i in registry.identifiers}
    for ident in inventory_identifiers(inventory):
        if ident.text.lower() not in seen:
            seen.add(ident.text.lower())
            registry.identifiers.append(ident)
    registry._combined = None
    return registry


def _not_checked_text(registry: Registry) -> str:
    inventory = registry.inventory
    assert inventory is not None
    rest = (f"only the {registry.legacy_names} client values {registry.path} still lists (deprecated) were looked for"
            if registry.legacy_names else "no listed client or client branch was looked for (UUID literals were)")
    return f"client inventory NOT CHECKED: {inventory.reason}. {rest}"


def inventory_notes(registry: Registry) -> list[str]:
    """Standing states told on every run as a note, not a warning: the inventory is not configured here."""
    inventory = registry.inventory
    if inventory is not None and inventory.state == NOT_CHECKED and inventory.standing:
        return [_not_checked_text(registry)]
    return []


# ── what is read ─────────────────────────────────────────────────────────────────────

def classify(path: str, registry: Registry | None = None) -> str:
    """"code" (a file this check parses), or why it is not read: "test", "skipped folder", "excluded", "no parser"."""
    clean = path.replace("\\", "/")
    pure = PurePosixPath(clean.lower())
    folders = set(pure.parts[:-1])
    try:
        skip = {f.lower() for f in secret_scan.load_patterns().skip_folders} | OWN_FOLDERS
    except secret_scan.PatternsError:
        skip = set(OWN_FOLDERS)
    if folders & skip:
        return "skipped folder"
    if registry is not None:
        if registry.path and clean == registry.path:
            return "excluded"
        if any(fnmatch.fnmatchcase(clean, glob) for glob, _reason in registry.exclude_paths):
            return "excluded"
    try:
        if secret_scan.is_test_data(clean):
            return "test"
    except secret_scan.PatternsError:
        pass
    if pure.suffix not in PARSERS:
        return "no parser"
    return "code"


# ── lexing: pieces of source text ────────────────────────────────────────────────────

@dataclass
class Piece:
    kind: str           # "string", "number", "comment", "doc" or "code"
    start: int          # offsets into the text
    end: int


@dataclass
class Branch:
    start: int          # offsets of the literal operand
    end: int
    first_line: int     # the lines of the whole construct (a comparison, a case, a mapping entry)
    last_line: int
    form: str


class Lines:
    def __init__(self, text: str) -> None:
        self.text = text
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)

    def offset(self, line: int, col: int) -> int:
        return self.starts[line - 1] + col if 0 < line <= len(self.starts) else len(self.text)

    def offset_bytes(self, line: int, col_bytes: int) -> int:
        """ast reports columns in UTF-8 bytes."""
        if not 0 < line <= len(self.starts):
            return len(self.text)
        start = self.starts[line - 1]
        end = self.starts[line] if line < len(self.starts) else len(self.text)
        return start + len(self.text[start:end].encode("utf-8")[:col_bytes].decode("utf-8", "ignore"))

    def line_text(self, line: int) -> str:
        start = self.starts[line - 1]
        end = self.starts[line] - 1 if line < len(self.starts) else len(self.text)
        return self.text[start:end]


def _fill_code(pieces: list[Piece], length: int) -> list[Piece]:
    """The gaps between strings, numbers and comments are code."""
    out: list[Piece] = []
    at = 0
    for piece in sorted(pieces, key=lambda p: p.start):
        if piece.start > at:
            out.append(Piece("code", at, piece.start))
        if piece.start >= at:
            out.append(piece)
            at = piece.end
    if at < length:
        out.append(Piece("code", at, length))
    return out


def _lex_python(text: str, lines: Lines) -> tuple[list[Piece], list[Branch], str | None]:
    """Strings, numbers and comments from tokenize; docstrings and branch operands from ast. When ast cannot parse
    the file (syntax newer than this interpreter, PEP 695 generics on Python 3.11 say) the tokens still give strings,
    names and comments, so listed values are found and the note says branches were not told apart.
    tokenize.TokenError propagates: the file is reported as not read."""
    note = None
    try:
        tree: ast.AST = ast.parse(text)
    except SyntaxError as error:
        tree = ast.Module(body=[], type_ignores=[])
        note = (f"read as tokens only (Python syntax this interpreter cannot parse, line {error.lineno}): a branch "
                "there is reported as listed-client and a docstring as code")
    docs: set[tuple[int, int]] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                docs.add((first.value.lineno, first.value.col_offset))
    pieces: list[Piece] = []
    fstring_start: tuple[int, int] | None = None
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        name = tokenize.tok_name.get(tok.type, "")
        start = lines.offset(*tok.start)
        end = lines.offset(*tok.end)
        if tok.type == tokenize.STRING:
            byte_col = len(lines.line_text(tok.start[0])[:tok.start[1]].encode("utf-8"))
            pieces.append(Piece("doc" if (tok.start[0], byte_col) in docs else "string", start, end))
        elif name == "FSTRING_START":
            fstring_start = tok.start
        elif name == "FSTRING_END" and fstring_start is not None:
            pieces.append(Piece("string", lines.offset(*fstring_start), end))
            fstring_start = None
        elif tok.type == tokenize.COMMENT:
            pieces.append(Piece("comment", start, end))
        elif tok.type == tokenize.NUMBER and fstring_start is None:
            pieces.append(Piece("number", start, end))
    branches: list[Branch] = []

    def literal(node: ast.AST, first: int, last: int, form: str) -> None:
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)) and not isinstance(node.value, bool):
            branches.append(Branch(lines.offset_bytes(node.lineno, node.col_offset),
                                   lines.offset_bytes(node.end_lineno or node.lineno, node.end_col_offset or 0),
                                   first, last, form))
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            for item in node.elts:
                literal(item, first, last, form)

    for node in ast.walk(tree):
        first, last = getattr(node, "lineno", 0), getattr(node, "end_lineno", 0) or getattr(node, "lineno", 0)
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            for i, op in enumerate(node.ops):
                if isinstance(op, (ast.Eq, ast.NotEq, ast.Is, ast.IsNot)):
                    literal(operands[i], first, last, "comparison")
                    literal(operands[i + 1], first, last, "comparison")
                elif isinstance(op, (ast.In, ast.NotIn)):
                    literal(operands[i], first, last, "membership test")
                    literal(operands[i + 1], first, last, "membership test")
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if key is not None:
                    literal(key, key.lineno, getattr(value, "end_lineno", key.lineno) or key.lineno, "mapping key")
        elif isinstance(node, ast.Subscript):
            literal(node.slice, first, last, "mapping lookup")
        elif isinstance(node, ast.MatchValue):
            literal(node.value, first, last, "match case")
        elif isinstance(node, ast.MatchMapping):
            for key in node.keys:
                literal(key, first, last, "match case")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args \
                and node.func.attr in ("get", "pop", "setdefault"):
            literal(node.args[0], first, last, "mapping lookup")
    return pieces, branches, note


# The JavaScript and TypeScript tokenizer lives in secret_scan.py (one implementation, also read by the secret scan's
# parsed contexts, RQ-002 G-002-02).
_JS_REGEX_AFTER = secret_scan._JS_REGEX_AFTER
_JS_PUNCT = secret_scan._JS_PUNCT
_lex_js = secret_scan.lex_js


def _js_branches(text: str, tokens: list[tuple[str, int, int]], lines: Lines) -> list[Branch]:
    sig = [t for t in tokens if t[0] != "comment"]
    words = [text[a:b] for _k, a, b in sig]
    branches: list[Branch] = []
    compare = {"==", "===", "!=", "!=="}

    def line_of(index: int) -> int:
        return lines.line(sig[max(0, min(index, len(sig) - 1))][1])

    for i, (kind, start, end) in enumerate(sig):
        if kind not in ("string", "template", "number"):
            continue
        p = i - 1
        while p >= 0 and words[p] == "(":
            p -= 1
        q = i + 1
        while q < len(sig) and words[q] == ")":
            q += 1
        prev = words[p] if p >= 0 else ""
        nxt = words[q] if q < len(sig) else ""
        if prev in compare:
            branches.append(Branch(start, end, line_of(p - 1), lines.line(end), "comparison"))
            continue
        if nxt in compare:
            branches.append(Branch(start, end, lines.line(start), line_of(q + 1), "comparison"))
            continue
        if prev == "case" and nxt == ":":
            branches.append(Branch(start, end, line_of(p), lines.line(end), "switch case"))
            continue
        if kind != "number" and nxt == ":" and prev in ("{", ","):
            branches.append(Branch(start, end, lines.line(start), lines.line(end), "mapping key"))
            continue
        if prev == "[" and nxt == "]" and p >= 1 and (sig[p - 1][0] == "ident" or words[p - 1] in (")", "]")) \
                and words[p - 1] not in ("return", "case", "in", "of", "typeof"):
            branches.append(Branch(start, end, lines.line(start), lines.line(end), "mapping lookup"))
            continue
        # an array literal followed by .includes( / .indexOf( / .has( (directly or through new Set([...]))
        depth, k = 0, i - 1
        while k >= 0:
            if words[k] in ("]", ")", "}"):
                depth += 1
            elif words[k] in ("[", "(", "{"):
                if depth == 0:
                    break
                depth -= 1
            k -= 1
        if k < 0 or words[k] != "[":
            continue
        depth, m = 0, k + 1
        while m < len(sig):
            if words[m] in ("[", "(", "{"):
                depth += 1
            elif words[m] in ("]", ")", "}"):
                if depth == 0:
                    break
                depth -= 1
            m += 1
        after = words[m + 1:m + 4]
        if after[:1] == [")"]:
            after = after[1:]
        if len(after) >= 2 and after[0] in (".", "?.") and after[1] in ("includes", "indexOf", "has"):
            branches.append(Branch(start, end, line_of(k), line_of(m + 2), "membership test"))
    return branches


def _lex_sql(text: str, lines: Lines) -> tuple[list[Piece], list[Branch]]:
    pieces: list[Piece] = []
    sig: list[tuple[str, int, int]] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
            continue
        if text.startswith("--", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            pieces.append(Piece("comment", i, end))
            i = end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            pieces.append(Piece("comment", i, end))
            i = end
            continue
        if c == "'":
            j = i + 1
            while j < n:
                if text[j] == "'" and j + 1 < n and text[j + 1] == "'":
                    j += 2
                    continue
                if text[j] == "'":
                    j += 1
                    break
                j += 1
            pieces.append(Piece("string", i, j))
            sig.append(("string", i, j))
            i = j
            continue
        if c.isdigit():
            found = re.match(r"\d+(?:\.\d+)?", text[i:])
            j = i + (found.end() if found else 1)
            pieces.append(Piece("number", i, j))
            sig.append(("number", i, j))
            i = j
            continue
        found = re.match(r'[A-Za-z_][\w$]*|"[^"\n]*"|<>|!=|<=|>=|.', text[i:], re.S)
        j = i + (found.end() if found else 1)
        sig.append(("word", i, j))
        i = j
    words = [text[a:b].upper() for _k, a, b in sig]
    branches: list[Branch] = []
    for index, (kind, start, end) in enumerate(sig):
        if kind == "word":
            continue
        prev = words[index - 1] if index else ""
        nxt = words[index + 1] if index + 1 < len(sig) else ""
        if prev in ("=", "<>", "!=") or nxt in ("=", "<>", "!="):
            first = lines.line(sig[max(0, index - 2)][1])
            branches.append(Branch(start, end, first, lines.line(end), "comparison"))
            continue
        k, depth = index - 1, 0
        while k >= 0:
            if words[k] == ")":
                depth += 1
            elif words[k] == "(":
                if depth == 0:
                    break
                depth -= 1
            k -= 1
        if k >= 1 and words[k] == "(" and words[k - 1] == "IN":
            branches.append(Branch(start, end, lines.line(sig[k - 1][1]), lines.line(end), "membership test"))
    return pieces, branches


def lex(path: str, text: str) -> tuple[list[Piece], list[Branch], Lines, str | None]:
    """(pieces covering the whole text, branch operands, line table, a note when only the tokens were read) for a
    file this check has a parser for. ValueError or tokenize.TokenError: the file could not be parsed."""
    lines = Lines(text)
    note = None
    language = PARSERS.get(PurePosixPath(path.lower()).suffix)
    if language == "python":
        pieces, branches, note = _lex_python(text, lines)
    elif language in ("js", "markup"):
        if language == "markup":
            # Svelte and Vue: the <script> blocks are tokenized as JavaScript; the markup around them is blanked for
            # the tokenizer (line breaks kept, so offsets and line numbers hold) and searched as plain text.
            masked = [" " if ch != "\n" else "\n" for ch in text]
            for block in re.finditer(r"<script\b[^>]*>(.*?)</script\s*>", text, re.S | re.I):
                masked[block.start(1):block.end(1)] = list(block.group(1))
            text_js = "".join(masked)
            note = None
        else:
            text_js = text
        tokens = _lex_js(text_js)
        kinds = {"string": "string", "template": "string", "comment": "comment", "regex": "string", "number": "number"}
        pieces = [Piece(kinds[k], a, b) for k, a, b in tokens if k in kinds]
        branches = _js_branches(text, tokens, lines)
    elif language == "sql":
        pieces, branches = _lex_sql(text, lines)
    else:
        raise ValueError(f"no parser for {path}")
    return _fill_code(pieces, len(text)), branches, lines, note


# ── the detectors ────────────────────────────────────────────────────────────────────

def _allow_marks(text: str, pieces: list[Piece], lines: Lines) -> dict[int, tuple[str, int]]:
    """{line: (reason, offset of the marker)} for every allow marker inside a real comment token; reason "" is a
    bare marker, which allows nothing."""
    marks: dict[int, tuple[str, int]] = {}
    for piece in pieces:
        if piece.kind != "comment":
            continue
        body = text[piece.start:piece.end]
        found = ALLOW_MARK.search(body)
        if not found:
            continue
        reason = re.sub(r"\s+", " ", found.group(1)).strip()
        reason = re.sub(r"\*/\s*$", "", reason).strip().rstrip("*-> ").strip()
        for line in range(lines.line(piece.start), lines.line(max(piece.start, piece.end - 1)) + 1):
            if line not in marks or (reason and not marks[line][0]):
                marks[line] = (reason, piece.start + found.start())
    return marks


def _scan(path: str, text: str, registry: Registry, added: set[int] | None
          ) -> tuple[list[dict[str, Any]], str | None, str | None]:
    """(findings, why the file could not be parsed or None, a note when only its tokens were read). `added` None
    reads every line."""
    text = text.replace("\r\n", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]             # a UTF-8 byte order mark is not source (ast refuses it in a str)
    try:
        pieces, branches, lines, note = lex(path, text)
    except (SyntaxError, ValueError, tokenize.TokenError, RecursionError, IndentationError) as error:
        where = getattr(error, "lineno", None)
        return [], f"could not parse ({type(error).__name__}{' at line ' + str(where) if where else ''})", None
    marks = _allow_marks(text, pieces, lines)
    finder = registry.finder()

    def touched(first: int, last: int) -> bool:
        return added is None or any(line in added for line in range(first, last + 1))

    def branch_at(start: int, end: int) -> Branch | None:
        for branch in branches:
            if branch.start <= start and end <= branch.end:
                return branch
        return None

    rows: list[dict[str, Any]] = []
    listed_spans: list[tuple[int, int]] = []
    for piece in pieces:
        body = text[piece.start:piece.end]
        if finder is not None:
            matches: Iterable[tuple[int, int, str]]
            if piece.kind == "number":
                ident = registry.which(body.replace("_", ""))
                matches = [(piece.start, piece.end, body)] if ident else []
            else:
                matches = [(piece.start + m.start(), piece.start + m.end(), m.group(0)) for m in finder.finditer(body)]
            for start, end, value in matches:
                ident = registry.which(value.replace("_", "") if piece.kind == "number" else value)
                if ident is None:
                    continue
                line = lines.line(start)
                if piece.kind == "comment" and line in marks and start > marks[line][1]:
                    continue            # the identifier is part of the allow marker's own reason
                branch = branch_at(start, end) if piece.kind in ("string", "number") else None
                first, last = (branch.first_line, branch.last_line) if branch else (line, line)
                if not touched(first, last):
                    continue
                listed_spans.append((start, end))
                kind = "client-branch" if branch else "listed-client"
                why = (f"{branch.form} on the listed client value ({ident.where} in {registry.path}): {WHY_BRANCH}"
                       if branch else f"{ident.where} in {registry.path}: {WHY_LISTED}")
                rows.append({"line": line, "first_line": first, "last_line": last, "kind": kind, "value": value,
                             "why": why, "comment": piece.kind in ("comment", "doc")})
        if piece.kind == "string":
            for match in _UUID.finditer(body):
                start = piece.start + match.start()
                line = lines.line(start)
                if (match.group(0).lower() in RFC_UUIDS or not touched(line, line)
                        or any(a <= start < b for a, b in listed_spans)):
                    continue
                rows.append({"line": line, "first_line": line, "last_line": line, "kind": "uuid-literal",
                             "value": match.group(0), "why": WHY_UUID, "comment": False})
    out: list[dict[str, Any]] = []
    for row in sorted(rows, key=lambda r: (r["line"], r["kind"])):
        span = range(row["first_line"], row["last_line"] + 1)
        reasons = [marks[line][0] for line in span if line in marks]
        allowed = None
        if any(reasons):
            allowed = f"eg-allow-client in a comment: {next(r for r in reasons if r)}"
        else:
            line_text = lines.line_text(row["line"])
            for glob, value, reason, line_pattern in registry.allow:
                if (fnmatch.fnmatchcase(path, glob) and (not value or value.lower() in row["value"].lower())
                        and (line_pattern is None or line_pattern.search(line_text))):
                    allowed = f"allow list in {registry.path}: {reason}"
                    break
        out.append({"path": path, **row, "allowed": allowed, "bare_allow_mark": bool(reasons) and not any(reasons)})
    return out, None, note


def find_in_text(path: str, text: str, registry: Registry, added: set[int] | None = None) -> list[dict[str, Any]]:
    """Every finding in `text`, a whole file (`added`: the line numbers the change added or changed; None reads every
    line): [{path, line, first_line, last_line, kind, value, why, comment, allowed}]."""
    return _scan(path, text, registry, added)[0]


def severity(row: dict[str, Any], mode: str, gate: bool = False) -> str:
    """block or warn. A UUID and anything in a comment or docstring always warn; a listed value and a branch on one
    block in block mode and in the gate."""
    if row["kind"] == "uuid-literal" or row["comment"]:
        return "warn"
    return "block" if (gate or mode == "block") else "warn"


@dataclass
class Result:
    mode: str = "warn"
    registry: str | None = None
    identifiers: int = 0
    files_checked: int = 0
    files_skipped: dict[str, int] = field(default_factory=dict)
    not_read: dict[str, int] = field(default_factory=dict)       # file type -> changed files no parser here read
    blocking: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    allowed: list[dict[str, Any]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)            # a broken registry
    states: list[str] = field(default_factory=list)              # the inventory: missing, empty, no source, stale
    unparsed: list[str] = field(default_factory=list)            # files with a parser that could not be parsed
    notes: list[str] = field(default_factory=list)               # standing states (no inventory configured here)
    inventory: dict[str, Any] | None = None                      # the AI Space inventory's summary, when attached

    @property
    def failed(self) -> bool:
        return bool(self.blocking) or (self.mode == "block" and bool(self.problems))

    @property
    def verdict(self) -> str:
        """FAIL, else NOT CHECKED when the client inventory could not be read, else INCOMPLETE when a source of it
        failed, else PASS. Unchecked is never PASS."""
        if self.failed:
            return "FAIL"
        state = (self.inventory or {}).get("state")
        if state == NOT_CHECKED:
            return "NOT CHECKED"
        if state == INCOMPLETE:
            return "INCOMPLETE"
        return "PASS"


def check_texts(items: Iterable[tuple], registry: Registry, mode: str | None = None, gate: bool = False,
                today: _dt.date | None = None) -> Result:
    """Check (path, text) pairs (the whole text is new) or (path, text, added line numbers or None). `mode` None
    takes the registry's; `gate` makes listed values and branches block."""
    mode = mode or registry.mode
    result = Result(mode=mode, registry=registry.path, identifiers=len(registry.identifiers),
                    problems=list(registry.problems), states=inventory_states(registry, today),
                    notes=inventory_notes(registry),
                    inventory=registry.inventory.summary() if registry.inventory is not None else None)
    bare: list[str] = []
    for item in items:
        path, text = item[0], item[1]
        added = item[2] if len(item) > 2 else None
        if added is not None and not added:
            continue                # nothing added or changed in this file (only deletions)
        kind = classify(path, registry)
        if kind == "no parser":
            suffix = PurePosixPath(path.lower()).suffix or "(no extension)"
            result.not_read[suffix] = result.not_read.get(suffix, 0) + 1
            continue
        if kind != "code":
            result.files_skipped[kind] = result.files_skipped.get(kind, 0) + 1
            continue
        rows, unparsed, note = _scan(path, text, registry, added)
        if unparsed:
            label = f"{PurePosixPath(path.lower()).suffix} ({unparsed.split(' (')[0]})"
            result.not_read[label] = result.not_read.get(label, 0) + 1
            result.unparsed.append(f"{path} {unparsed}: its client identifiers were not checked")
            continue
        if note:
            result.unparsed.append(f"{path} {note}")
        result.files_checked += 1
        for row in rows:
            row["severity"] = severity(row, mode, gate)
            if row["bare_allow_mark"]:
                bare.append(f"{path}:{row['line']}")
            if row["allowed"]:
                result.allowed.append(row)
            elif row["severity"] == "block":
                result.blocking.append(row)
            else:
                result.warnings.append(row)
    if bare:
        result.problems.append("eg-allow-client without a reason allows nothing (write eg-allow-client: <why>): "
                               + ", ".join(sorted(set(bare))[:10]))
    if registry.too_short:
        result.problems.append(f"{registry.too_short} registry identifiers are shorter than {MIN_IDENTIFIER} "
                               "characters and were not checked (they would match ordinary words)")
    return result


# ── what a change added ─────────────────────────────────────────────────────────────

def added_line_numbers(before: str | None, after: str) -> set[int] | None:
    """The line numbers of `after` that a change added or changed against `before` (None: the file is new, every
    line is added). CRLF is read as LF."""
    if before is None:
        return None
    old = before.replace("\r\n", "\n").split("\n")
    new = after.replace("\r\n", "\n").split("\n")
    keep: set[int] = set()
    for tag, _i1, _i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if tag in ("replace", "insert"):
            keep.update(range(j1 + 1, j2 + 1))
    return keep


def added_text(before: str | None, after: str) -> str:
    """`after` with only the lines a change added kept at their own line numbers (others empty). Kept for callers
    that print the added lines; the check itself parses the whole file with added_line_numbers."""
    new = after.replace("\r\n", "\n").split("\n")
    numbers = added_line_numbers(before, after)
    if numbers is None:
        return "\n".join(new)
    return "\n".join(line if n in numbers else "" for n, line in enumerate(new, 1))


def _numbers(added: str) -> set[int]:
    return {n for n, line in enumerate(added.split("\n"), 1) if line != ""}


def _show(root: Path, spec: str) -> str | None:
    try:
        return secret_scan._git(root, "show", spec)
    except secret_scan.GitError:
        return None


def diff_items(root: Path, base: str, head: str = "HEAD", staged: bool = False) -> list[tuple[str, str, set[int]]]:
    """[(path, the whole text after the change, the line numbers it added)] for a range or the staged change."""
    items: list[tuple[str, str, set[int]]] = []
    for path, added in sorted(secret_scan.diff_texts(root, base, head, staged=staged).items()):
        whole = _show(root, f":{path}" if staged else f"{head}:{path}")
        items.append((path, whole if whole is not None else added, _numbers(added)))
    return items


def pre_push_items(root: Path, stdin: str) -> list[tuple[str, str, set[int]]]:
    items: list[tuple[str, str, set[int]]] = []
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4 or secret_scan.ZERO_SHA.match(parts[1]):
            continue
        local, remote = parts[1], parts[3]
        if secret_scan.ZERO_SHA.match(remote):
            known = secret_scan._git(root, "rev-list", "--reverse", local, "--not", "--remotes").split()
            if not known:
                continue
            parent = secret_scan._git(root, "rev-list", "--parents", "-n", "1", known[0]).split()
            base = parent[1] if len(parent) > 1 else secret_scan.EMPTY_TREE
        else:
            base = remote
        items += diff_items(root, base, local)
    return items


# ── CLI ──────────────────────────────────────────────────────────────────────────────

def _row_text(row: dict[str, Any]) -> str:
    where = " (in a comment)" if row["comment"] else ""
    return f"{row['path']}:{row['line']}: {row['kind']} {row['value']}{where}: {row['why']}"


def _annotation(row: dict[str, Any]) -> str:
    level = "error" if row["severity"] == "block" else "warning"
    message = f"{row['kind']} {row['value']}: {row['why']}".replace("%", "%25").replace("\r", "").replace("\n", " ")
    return f"::{level} file={row['path']},line={row['line']}::{message}"


def _command_text(level: str, message: str) -> str:
    """A GitHub Actions workflow command (::notice:: or ::warning::) on one line."""
    return f"::{level}::" + message.replace("%", "%25").replace("\r", "").replace("\n", " ")


def not_read_text(result: Result) -> str:
    return ", ".join(f"{kind} {count}" for kind, count in sorted(result.not_read.items()))


def summary_line(result: Result, mode_name: str) -> str:
    skipped = sum(result.files_skipped.values())
    unread = sum(result.not_read.values())
    inventory = f", client inventory {result.inventory['state']}" if result.inventory else ""
    return (f"client identifiers ({mode_name}): {result.files_checked} code files checked, {unread} changed files not "
            f"read (no parser), {skipped} left out by policy, {result.identifiers} listed identifiers, "
            f"{len(result.blocking)} blocking, {len(result.warnings)} warnings, {len(result.allowed)} allowed"
            f"{inventory}: {result.verdict} (enforcement {result.mode})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="client_identifiers.py", description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--diff", metavar="BASE", help="check what the commits after BASE change (to --head)")
    mode.add_argument("--staged", action="store_true", help="check what is staged for the next commit")
    mode.add_argument("--files", nargs="*", metavar="PATH", help="check whole files (none: every file git lists)")
    mode.add_argument("--pre-push", action="store_true", help="a git pre-push hook: read the refs on stdin")
    parser.add_argument("--head", default="HEAD", help="the last commit for --diff (default HEAD)")
    parser.add_argument("--root", help="the repository root (default: the git top level of this folder)")
    parser.add_argument("--registry", help=f"the client registry (default {DEFAULT_REGISTRY} and the other places)")
    parser.add_argument("--mode", choices=MODES, help="warn or block (default: the registry's enforcement, else warn)")
    parser.add_argument("--json", action="store_true", help="print one JSON report instead of lines")
    parser.add_argument("--offline", action="store_true",
                        help=f"never fetch the client inventory, use the dated cache only (also {OFFLINE_ENV}=1)")
    parser.add_argument("--refresh-inventory", action="store_true",
                        help="fetch the client inventory even while the cached copy is fresh")
    parser.add_argument("--inventory-max-age-hours", type=float, metavar="HOURS",
                        help=f"refuse a cached inventory older than this (default {MAX_AGE_ENV}, else "
                             f"{DEFAULT_INVENTORY_MAX_AGE_HOURS})")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        root = Path(args.root).resolve() if args.root else Path(
            secret_scan._git(Path.cwd(), "rev-parse", "--show-toplevel").strip()).resolve()
        registry = attach_inventory(load_registry(root, args.registry), load_inventory(
            refresh=args.refresh_inventory, offline=True if args.offline else None,
            max_age_hours=args.inventory_max_age_hours if (args.inventory_max_age_hours or 0) > 0 else None))
        if args.files is not None:
            mode_name = "files"
            items: list[tuple] = []
            for rel in secret_scan.listed_files(root, args.files):
                target = root / rel if not Path(rel).is_absolute() else Path(rel)
                try:
                    text, _cut = secret_scan.read_capped(target)
                except OSError:
                    continue
                if "\x00" in text[:8192]:
                    continue
                items.append((rel, text, None))
        elif args.pre_push:
            mode_name, items = "pre-push", pre_push_items(root, sys.stdin.read())
        elif args.staged:
            mode_name, items = "staged", diff_items(root, "", staged=True)
        else:
            mode_name, items = "diff", diff_items(root, args.diff, args.head)
        result = check_texts(items, registry, args.mode)
    except (secret_scan.GitError, CheckError) as error:
        message = f"client identifier check could not run: {error}"
        print(json.dumps({"schema_version": 1, "verdict": "ERROR", "reason": message}) if args.json else message,
              file=sys.stdout if args.json else sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"schema_version": 2, "mode": mode_name, "root": str(root), "enforcement": result.mode,
                          "registry": result.registry, "identifiers": result.identifiers,
                          "verdict": result.verdict, "files_checked": result.files_checked,
                          "client_inventory": result.inventory, "notes": result.notes,
                          "files_left_out": result.files_skipped, "not_read": result.not_read,
                          "blocking": result.blocking, "warnings": result.warnings, "allowed": result.allowed,
                          "problems": result.problems, "inventory": result.states,
                          "unparsed": result.unparsed, "rule": RULE}, indent=2))
    else:
        for row in result.blocking:
            print(f"BLOCK {_row_text(row)}")
        for row in result.warnings:
            print(f"WARN  {_row_text(row)}")
        for row in result.allowed:
            print(f"ALLOWED {row['path']}:{row['line']}: {row['kind']} {row['value']}: {row['allowed']}")
        for problem in result.problems:
            print(f"{'BLOCK' if result.mode == 'block' else 'WARN '} {problem}")
        for state in [*result.states, *result.unparsed]:
            print(f"WARN  {state}")
        for note in result.notes:
            print(f"NOTE  {note}")
        if result.not_read:
            print(f"NOTE  changed files not read by this check (no parser for their type, so client identifiers there "
                  f"are not checked): {not_read_text(result)}")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            for row in [*result.blocking, *result.warnings]:
                print(_annotation(row))
            for note in result.notes:
                print(_command_text("notice", f"Client identifiers: {note}"))
            for state in result.states:
                print(_command_text("warning", f"Client identifiers: {state}"))
        print(summary_line(result, mode_name))
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
